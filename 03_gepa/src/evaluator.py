"""2-Stage Generation + 3-Layer Gated Funnel Evaluator for GEPA.

Scoring Curve (eliminates score inflation on broken or shallow items):
  - Stage 1 Blueprint fail or Layer 1 Hard Gate fail -> 0.0000 (short-circuit)
  - Layer 2 Blind Solver fail:
      * answer/truth mismatch                        -> 0.0500 (short-circuit L3)
      * answer matched, but ambiguous/single-subject -> 0.0800 (short-circuit L3)
  - Layer 3 Validity Gate fail (any of curriculum_alignment, boundary_compliance,
    scientific_rigor is False):
      * 0.1000 + 0.0250 * num_validity_passed        -> 0.1000 ~ 0.1500
  - Layer 3 All 3 Validity Gates pass:
      * 0.2000 + 0.8000 * weighted_quality           -> 0.2000 ~ 1.0000
        where weighted_quality =
          0.35 * z_core_reasoning_depth
        + 0.25 * distractor_and_bogi_quality
        + 0.20 * archetype_and_visual_fidelity
        + 0.20 * kice_novelty_and_style
"""

from __future__ import annotations

from typing import Any

from agy_lm import AgyCLIModel
from data_loader import BatchTask
from hard_gate import run_hard_gate, validate_blueprint
from judges import (
    ALL_JUDGE_DIMS,
    QUALITY_DIMS,
    VALIDITY_DIMS,
    load_human_golden_rationales,
    run_blind_solver,
    run_rubric_judge,
    verify_solver_result,
)
from prompts import build_stage1_prompt, build_stage2_prompt
from schemas import BLUEPRINT_SCHEMA, ITEM_SCHEMA

QUALITY_WEIGHTS: dict[str, float] = {
    "z_core_reasoning_depth": 0.35,
    "distractor_and_bogi_quality": 0.25,
    "archetype_and_visual_fidelity": 0.20,
    "kice_novelty_and_style": 0.20,
}

# Maps each evaluation dimension to the DD-GEPA prompt component primarily responsible
DIM_TO_COMPONENT: dict[str, str] = {
    "stage1_blueprint": "z_core_design_prompt",
    "hard_gate": "item_realization_prompt",
    "solver_match": "item_realization_prompt",
    "solver_clarity": "z_core_design_prompt",
    "curriculum_alignment": "z_core_design_prompt",
    "boundary_compliance": "z_core_design_prompt",
    "scientific_rigor": "z_core_design_prompt",
    "z_core_reasoning_depth": "z_core_design_prompt",
    "distractor_and_bogi_quality": "item_realization_prompt",
    "archetype_and_visual_fidelity": "item_realization_prompt",
    "kice_novelty_and_style": "item_realization_prompt",
}


def compute_gated_score(
    stage1_ok: bool,
    hard_ok: bool,
    solver_match: bool,
    solver_clarity: bool,
    judge_res: dict[str, Any] | None,
) -> tuple[float, bool, float]:
    """Compute non-inflated gated score.

    Returns (final_score, validity_passed, quality_ratio).
    """
    if not stage1_ok or not hard_ok:
        return 0.0, False, 0.0

    if not solver_match:
        return 0.05, False, 0.0
    if not solver_clarity:
        return 0.08, False, 0.0

    if not judge_res:
        return 0.10, False, 0.0

    validity_passed_count = sum(1 for d in VALIDITY_DIMS if judge_res.get(d, {}).get("pass") is True)
    if validity_passed_count < len(VALIDITY_DIMS):
        return round(0.10 + 0.025 * validity_passed_count, 4), False, 0.0

    quality_ratio = sum(
        QUALITY_WEIGHTS[d] for d in QUALITY_DIMS if judge_res.get(d, {}).get("pass") is True
    )
    final_score = round(0.20 + 0.80 * quality_ratio, 4)
    return final_score, True, round(quality_ratio, 4)


def _zero_dim_scores() -> dict[str, float]:
    base = {
        "stage1_blueprint": 0.0,
        "hard_gate": 0.0,
        "solver_match": 0.0,
        "solver_clarity": 0.0,
    }
    for d in ALL_JUDGE_DIMS:
        base[d] = 0.0
    return base


def make_gepa_evaluator(
    gen_lm: AgyCLIModel,
    solver_lm: AgyCLIModel,
    judge_lm: AgyCLIModel | None = None,
    record_store: list[dict[str, Any]] | None = None,
):
    """Create a GEPA-compatible evaluator(candidate, example) -> (score, side_info)."""
    active_judge_lm = judge_lm or solver_lm

    def evaluator(candidate: dict[str, str], example: BatchTask) -> tuple[float, dict[str, Any]]:
        # ── Stage 1: Z_core / Z_nuisance Blueprint Generation ──
        stage1_prompt = build_stage1_prompt(candidate, example)
        raw_blueprint = gen_lm(stage1_prompt, json_schema=BLUEPRINT_SCHEMA)
        bp_ok, bp_errors, blueprint = validate_blueprint(raw_blueprint)

        if not bp_ok or blueprint is None:
            scores_by_dim = _zero_dim_scores()
            feedback = "Stage 1 청사진(z_core_design_prompt) 탈락:\n" + "\n".join(f"- {e}" for e in bp_errors)
            side_info = {
                "task_id": example.task_id,
                "standard_id": example.standard_id,
                "variant_id": example.variant_id,
                "stage_stopped": "stage1_blueprint",
                "validity_passed": False,
                "quality_ratio": 0.0,
                "scores_by_dim": scores_by_dim,
                "failed_dimensions": ["stage1_blueprint"],
                "z_core_feedback": feedback,
                "item_realization_feedback": "",
                "actionable_feedback": feedback,
                "raw_preview": raw_blueprint[:400],
            }
            if record_store is not None:
                record_store.append(
                    {
                        "task_id": example.task_id,
                        "standard_id": example.standard_id,
                        "score": 0.0,
                        "side_info": side_info,
                        "blueprint": blueprint,
                        "item": None,
                    }
                )
            return 0.0, side_info

        # ── Stage 2: Exam Item Realization from Blueprint ──
        stage2_prompt = build_stage2_prompt(candidate, example, blueprint)
        raw_item = gen_lm(stage2_prompt, json_schema=ITEM_SCHEMA)

        # ── Layer 1: Deterministic Task-Aware Hard Gate ($0) ──
        hard_ok, hard_errors, item = run_hard_gate(raw_item, example)
        if not hard_ok or item is None:
            scores_by_dim = _zero_dim_scores()
            scores_by_dim["stage1_blueprint"] = 1.0
            feedback = "Layer 1 하드 게이트(item_realization_prompt) 탈락:\n" + "\n".join(
                f"- {e}" for e in hard_errors
            )
            side_info = {
                "task_id": example.task_id,
                "standard_id": example.standard_id,
                "variant_id": example.variant_id,
                "stage_stopped": "hard_gate",
                "validity_passed": False,
                "quality_ratio": 0.0,
                "scores_by_dim": scores_by_dim,
                "failed_dimensions": ["hard_gate"],
                "z_core_feedback": "",
                "item_realization_feedback": feedback,
                "actionable_feedback": feedback,
                "raw_preview": raw_item[:400],
            }
            if record_store is not None:
                record_store.append(
                    {
                        "task_id": example.task_id,
                        "standard_id": example.standard_id,
                        "score": 0.0,
                        "side_info": side_info,
                        "blueprint": blueprint,
                        "item": item,
                    }
                )
            return 0.0, side_info

        # ── Layer 2: CoT-First Independent Blind Solver ──
        solver_res = run_blind_solver(item, solver_lm)
        solver_match, solver_clarity, solver_reasons = verify_solver_result(item, solver_res)

        if not (solver_match and solver_clarity):
            score, _, _ = compute_gated_score(True, True, solver_match, solver_clarity, None)
            scores_by_dim = _zero_dim_scores()
            scores_by_dim["stage1_blueprint"] = 1.0
            scores_by_dim["hard_gate"] = 1.0
            scores_by_dim["solver_match"] = 1.0 if solver_match else 0.0
            scores_by_dim["solver_clarity"] = 1.0 if solver_clarity else 0.0
            failed_dims = []
            if not solver_match:
                failed_dims.append("solver_match")
            if not solver_clarity:
                failed_dims.append("solver_clarity")
            detail = "; ".join(solver_reasons)
            feedback = (
                f"Layer 2 블라인드 솔버 탈락 ({detail}). "
                f"솔버 진단: {solver_res.get('diagnostic_summary', '')}"
            )
            side_info = {
                "task_id": example.task_id,
                "standard_id": example.standard_id,
                "variant_id": example.variant_id,
                "stage_stopped": "blind_solver",
                "validity_passed": False,
                "quality_ratio": 0.0,
                "scores_by_dim": scores_by_dim,
                "failed_dimensions": failed_dims,
                "z_core_feedback": feedback if not solver_clarity else "",
                "item_realization_feedback": feedback if not solver_match else "",
                "actionable_feedback": feedback,
                "solver_answer": solver_res.get("solved_answer", ""),
                "declared_answer": item.get("answer", ""),
            }
            if record_store is not None:
                record_store.append(
                    {
                        "task_id": example.task_id,
                        "standard_id": example.standard_id,
                        "score": score,
                        "side_info": side_info,
                        "blueprint": blueprint,
                        "item": item,
                        "solver_res": solver_res,
                        "judge_res": None,
                    }
                )
            return score, side_info

        # ── Layer 3: CoT-First Rubric Judge (Validity Gates + Quality Dims) ──
        human_golden_text = load_human_golden_rationales(standard_id=example.standard_id)
        judge_res = run_rubric_judge(
            item=item,
            task=example,
            blueprint=blueprint,
            solver_res=solver_res,
            lm=active_judge_lm,
            human_golden_text=human_golden_text,
        )

        score, validity_passed, quality_ratio = compute_gated_score(True, True, True, True, judge_res)

        dims_pass: dict[str, bool] = {
            "stage1_blueprint": True,
            "hard_gate": True,
            "solver_match": True,
            "solver_clarity": True,
        }
        for d in ALL_JUDGE_DIMS:
            dims_pass[d] = bool(judge_res[d]["pass"])

        failed_dims = [k for k, ok in dims_pass.items() if not ok]
        z_core_lines: list[str] = []
        realization_lines: list[str] = []

        for d in ALL_JUDGE_DIMS:
            if not judge_res[d]["pass"]:
                line = f"[{d} FAIL] {judge_res[d]['rationale']}"
                if DIM_TO_COMPONENT.get(d) == "z_core_design_prompt":
                    z_core_lines.append(line)
                else:
                    realization_lines.append(line)

        if judge_res.get("z_core_fix_instruction"):
            z_core_lines.append(f"[Z_CORE FIX] {judge_res['z_core_fix_instruction']}")
        if judge_res.get("item_realization_fix_instruction"):
            realization_lines.append(f"[REALIZATION FIX] {judge_res['item_realization_fix_instruction']}")

        z_core_feedback = "\n".join(z_core_lines)
        item_realization_feedback = "\n".join(realization_lines)
        combined_lines = z_core_lines + realization_lines
        actionable = "\n".join(combined_lines) if combined_lines else "전 차원 통과(PASS)."

        side_info = {
            "task_id": example.task_id,
            "standard_id": example.standard_id,
            "variant_id": example.variant_id,
            "stage_stopped": "passed_all" if not failed_dims else ("validity_gate" if not validity_passed else "quality_eval"),
            "validity_passed": validity_passed,
            "quality_ratio": quality_ratio,
            "scores_by_dim": {k: (1.0 if ok else 0.0) for k, ok in dims_pass.items()},
            "failed_dimensions": failed_dims,
            "z_core_feedback": z_core_feedback,
            "item_realization_feedback": item_realization_feedback,
            "actionable_feedback": actionable,
            "solver_answer": solver_res.get("solved_answer", ""),
            "declared_answer": item.get("answer", ""),
        }
        if record_store is not None:
            record_store.append(
                {
                    "task_id": example.task_id,
                    "standard_id": example.standard_id,
                    "score": score,
                    "side_info": side_info,
                    "blueprint": blueprint,
                    "item": item,
                    "solver_res": solver_res,
                    "judge_res": judge_res,
                }
            )
        return score, side_info

    return evaluator
