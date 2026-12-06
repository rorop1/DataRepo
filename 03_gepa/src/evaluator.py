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

import json
import threading
import time
from typing import Any

from agy_lm import AgyCLIModel
from data_loader import BatchTask
from hard_gate import format_student_item, run_hard_gate, validate_blueprint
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
from trace_logger import RunTraceLogger, candidate_fingerprint

QUALITY_WEIGHTS: dict[str, float] = {
    "z_core_reasoning_depth": 0.35,
    "distractor_and_bogi_quality": 0.25,
    "archetype_and_visual_fidelity": 0.20,
    "kice_novelty_and_style": 0.20,
}

# Maps each quality dimension to the DD-GEPA prompt component primarily responsible.
# Note: Validity dimensions (curriculum_alignment, boundary_compliance, scientific_rigor)
# are shared across BOTH components because either stage can introduce science/boundary errors.
QUALITY_DIM_TO_COMPONENT: dict[str, str] = {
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


def _pareto_scores(
    overall: float,
    validity_passed: bool = False,
    judge_res: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Build Pareto-safe `side_info['scores']` for GEPA `frontier_type='hybrid'`.

    Only valid items (passing L1 + L2 + all 3 L3 validity gates) receive non-zero
    quality-dimension scores, preventing broken candidates from entering the Pareto frontier.
    """
    scores: dict[str, float] = {"overall": round(float(overall), 4)}
    for d in QUALITY_DIMS:
        if validity_passed and judge_res and judge_res.get(d, {}).get("pass") is True:
            scores[d] = 1.0
        else:
            scores[d] = 0.0
    return scores


def _truncate_trace(text: str, limit: int = 1800) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "\n...(truncated)"


def _summarize_blueprint(blueprint: dict[str, Any] | None, limit: int = 1800) -> str:
    if not blueprint:
        return "(청사진 미생성)"
    compact = json.dumps(blueprint, ensure_ascii=False, separators=(",", ":"))
    return _truncate_trace(compact, limit=limit)


def _summarize_item(item: dict[str, Any] | None, limit: int = 2000) -> str:
    if not item:
        return "(문항 미생성)"
    body = format_student_item(item)
    ans = item.get("answer", "")
    truth = item.get("statement_truth", {})
    expl = _truncate_trace(str(item.get("explanation", "")), limit=500)
    return _truncate_trace(f"{body}\n[출제정답={ans}, 진위={truth}]\n[해설] {expl}", limit=limit)


def make_gepa_evaluator(
    gen_lm: AgyCLIModel,
    solver_lm: AgyCLIModel,
    judge_lm: AgyCLIModel | None = None,
    record_store: list[dict[str, Any]] | None = None,
    trace_logger: RunTraceLogger | None = None,
):
    """Create a GEPA-compatible evaluator(candidate, example) -> (score, side_info).

    Follows GEPA `optimize_anything` native SideInfo conventions:
      - `scores`: Pareto-safe dict (`overall` + validity-gated 4 quality dims)
      - `z_core_design_prompt_specific_info`: isolated Stage 1 feedback + blueprint trace
      - `item_realization_prompt_specific_info`: isolated Stage 2 feedback + blueprint & item traces
    """
    active_judge_lm = judge_lm or solver_lm
    store_lock = threading.Lock()

    def _append_record(rec: dict[str, Any]) -> None:
        if record_store is not None:
            with store_lock:
                record_store.append(rec)

    def _log_trace(payload: dict[str, Any]) -> None:
        if trace_logger is not None:
            trace_logger.log_eval(payload)

    def evaluator(candidate: dict[str, str], example: BatchTask) -> tuple[float, dict[str, Any]]:
        cand_hash = candidate_fingerprint(candidate)
        durations: dict[str, float] = {}

        # ── Stage 1: Z_core / Z_nuisance Blueprint Generation ──
        t0 = time.perf_counter()
        stage1_prompt = build_stage1_prompt(candidate, example)
        raw_blueprint = gen_lm(stage1_prompt, json_schema=BLUEPRINT_SCHEMA)
        durations["stage1_s"] = round(time.perf_counter() - t0, 3)
        bp_ok, bp_errors, blueprint = validate_blueprint(raw_blueprint, task=example)

        if not bp_ok or blueprint is None:
            feedback = "Stage 1 청사진(z_core_design_prompt) 탈락:\n" + "\n".join(f"- {e}" for e in bp_errors)
            side_info = {
                "task_id": example.task_id,
                "standard_id": example.standard_id,
                "standard_code": example.standard_code,
                "variant_id": example.variant_id,
                "points": example.points,
                "stage_stopped": "stage1_blueprint",
                "validity_passed": False,
                "quality_ratio": 0.0,
                "scores": _pareto_scores(0.0, False, None),
                "failed_dimensions": ["stage1_blueprint"],
                "actionable_feedback": feedback,
                "z_core_design_prompt_specific_info": {
                    "feedback": feedback,
                    "generated_blueprint": _truncate_trace(raw_blueprint, 1200),
                },
                "item_realization_prompt_specific_info": {
                    "feedback": "Stage 1 청사진 탈락으로 Stage 2 미실행 (이번 사례는 Stage 1 책임).",
                },
            }
            _append_record(
                {
                    "task_id": example.task_id,
                    "standard_id": example.standard_id,
                    "score": 0.0,
                    "side_info": side_info,
                    "blueprint": blueprint,
                    "item": None,
                }
            )
            _log_trace(
                {
                    "candidate_hash": cand_hash,
                    "task_id": example.task_id,
                    "standard_id": example.standard_id,
                    "variant_id": example.variant_id,
                    "points": example.points,
                    "stage_stopped": "stage1_blueprint",
                    "score": 0.0,
                    "validity_passed": False,
                    "quality_ratio": 0.0,
                    "failed_dimensions": ["stage1_blueprint"],
                    "bp_errors": bp_errors,
                    "hard_errors": [],
                    "solver_match": False,
                    "solver_clarity": False,
                    "judge_parse_ok": None,
                    "stage1_raw": raw_blueprint,
                    "blueprint": blueprint,
                    "stage2_raw": None,
                    "item": None,
                    "solver_res": None,
                    "judge_res": None,
                    "durations_s": durations,
                }
            )
            return 0.0, side_info

        # ── Stage 2: Exam Item Realization from Blueprint ──
        t1 = time.perf_counter()
        stage2_prompt = build_stage2_prompt(candidate, example, blueprint)
        raw_item = gen_lm(stage2_prompt, json_schema=ITEM_SCHEMA)
        durations["stage2_s"] = round(time.perf_counter() - t1, 3)

        # ── Layer 1: Deterministic Task-Aware Hard Gate ($0) ──
        hard_ok, hard_errors, item = run_hard_gate(raw_item, example)
        if not hard_ok or item is None:
            feedback = "Layer 1 하드 게이트(item_realization_prompt) 탈락:\n" + "\n".join(
                f"- {e}" for e in hard_errors
            )
            side_info = {
                "task_id": example.task_id,
                "standard_id": example.standard_id,
                "standard_code": example.standard_code,
                "variant_id": example.variant_id,
                "points": example.points,
                "stage_stopped": "hard_gate",
                "validity_passed": False,
                "quality_ratio": 0.0,
                "scores": _pareto_scores(0.0, False, None),
                "failed_dimensions": ["hard_gate"],
                "actionable_feedback": feedback,
                "z_core_design_prompt_specific_info": {
                    "feedback": "Stage 1 청사진 통과. Stage 2 형식/하드게이트 오류로 탈락.",
                    "generated_blueprint": _summarize_blueprint(blueprint, 1200),
                },
                "item_realization_prompt_specific_info": {
                    "feedback": feedback,
                    "stage1_blueprint": _summarize_blueprint(blueprint, 1000),
                    "generated_item": _summarize_item(item, 1600) if item else _truncate_trace(raw_item, 1400),
                },
            }
            _append_record(
                {
                    "task_id": example.task_id,
                    "standard_id": example.standard_id,
                    "score": 0.0,
                    "side_info": side_info,
                    "blueprint": blueprint,
                    "item": item,
                }
            )
            _log_trace(
                {
                    "candidate_hash": cand_hash,
                    "task_id": example.task_id,
                    "standard_id": example.standard_id,
                    "variant_id": example.variant_id,
                    "points": example.points,
                    "stage_stopped": "hard_gate",
                    "score": 0.0,
                    "validity_passed": False,
                    "quality_ratio": 0.0,
                    "failed_dimensions": ["hard_gate"],
                    "bp_errors": [],
                    "hard_errors": hard_errors,
                    "solver_match": False,
                    "solver_clarity": False,
                    "judge_parse_ok": None,
                    "stage1_raw": raw_blueprint,
                    "blueprint": blueprint,
                    "stage2_raw": raw_item,
                    "item": item,
                    "solver_res": None,
                    "judge_res": None,
                    "durations_s": durations,
                }
            )
            return 0.0, side_info

        # ── Layer 2: CoT-First Independent Blind Solver ──
        t2 = time.perf_counter()
        solver_res = run_blind_solver(item, solver_lm, task=example)
        durations["solver_s"] = round(time.perf_counter() - t2, 3)
        solver_match, solver_clarity, solver_reasons = verify_solver_result(item, solver_res)

        if not (solver_match and solver_clarity):
            score, _, _ = compute_gated_score(True, True, solver_match, solver_clarity, None)
            failed_dims = []
            if not solver_match:
                failed_dims.append("solver_match")
            if not solver_clarity:
                failed_dims.append("solver_clarity")
            detail = "; ".join(solver_reasons)
            bogi_ver = solver_res.get("bogi_verification")
            bogi_brief = (
                " | ".join(
                    f"{k}={bogi_ver.get(k, {}).get('is_true')}: {str(bogi_ver.get(k, {}).get('reasoning', ''))[:140]}"
                    for k in ("ㄱ", "ㄴ", "ㄷ")
                    if isinstance(bogi_ver.get(k), dict)
                )
                if isinstance(bogi_ver, dict)
                else ""
            )
            feedback = (
                f"Layer 2 블라인드 솔버 탈락 ({detail}). "
                f"솔버 진단: {solver_res.get('diagnostic_summary', '')}"
            )
            detailed_solver_fb = f"{feedback}\n보기별 솔버 검산: {bogi_brief}" if bogi_brief else feedback
            side_info = {
                "task_id": example.task_id,
                "standard_id": example.standard_id,
                "standard_code": example.standard_code,
                "variant_id": example.variant_id,
                "points": example.points,
                "stage_stopped": "blind_solver",
                "validity_passed": False,
                "quality_ratio": 0.0,
                "scores": _pareto_scores(score, False, None),
                "failed_dimensions": failed_dims,
                "actionable_feedback": feedback,
                "solver_answer": solver_res.get("solved_answer", ""),
                "declared_answer": item.get("answer", ""),
                "z_core_design_prompt_specific_info": {
                    "feedback": f"[Stage 1 논리/수치 유일성 점검 필요] {detailed_solver_fb}",
                    "generated_blueprint": _summarize_blueprint(blueprint, 1600),
                    "realized_item_preview": _summarize_item(item, 1000),
                },
                "item_realization_prompt_specific_info": {
                    "feedback": f"[Stage 2 진술/선지/정답 정합성 점검 필요] {detailed_solver_fb}",
                    "stage1_blueprint": _summarize_blueprint(blueprint, 1000),
                    "generated_item": _summarize_item(item, 1800),
                },
            }
            _append_record(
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
            _log_trace(
                {
                    "candidate_hash": cand_hash,
                    "task_id": example.task_id,
                    "standard_id": example.standard_id,
                    "variant_id": example.variant_id,
                    "points": example.points,
                    "stage_stopped": "blind_solver",
                    "score": score,
                    "validity_passed": False,
                    "quality_ratio": 0.0,
                    "failed_dimensions": failed_dims,
                    "bp_errors": [],
                    "hard_errors": [],
                    "solver_match": solver_match,
                    "solver_clarity": solver_clarity,
                    "solver_reasons": solver_reasons,
                    "judge_parse_ok": None,
                    "stage1_raw": raw_blueprint,
                    "blueprint": blueprint,
                    "stage2_raw": raw_item,
                    "item": item,
                    "solver_res": solver_res,
                    "judge_res": None,
                    "durations_s": durations,
                }
            )
            return score, side_info

        # ── Layer 3: CoT-First Rubric Judge (Validity Gates + Quality Dims) ──
        t3 = time.perf_counter()
        human_golden_text = load_human_golden_rationales(standard_id=example.standard_id)
        judge_res = run_rubric_judge(
            item=item,
            task=example,
            blueprint=blueprint,
            solver_res=solver_res,
            lm=active_judge_lm,
            human_golden_text=human_golden_text,
        )
        durations["judge_s"] = round(time.perf_counter() - t3, 3)
        judge_parse_ok = bool(judge_res.get("judge_parse_ok", True))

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

        if not judge_parse_ok:
            parse_note = "[JUDGE_PARSE_ERROR] 평가 Judge JSON 파싱 실패(생성기 프롬프트 결함이 아닌 일시적 Judge 출력 오류)."
            z_core_lines.append(parse_note)
            realization_lines.append(parse_note)
        else:
            for d in VALIDITY_DIMS:
                if not judge_res[d]["pass"]:
                    line = f"[{d} FAIL] {judge_res[d]['rationale']}"
                    # Validity errors can originate from either Stage 1 blueprint or Stage 2 realization
                    z_core_lines.append(line)
                    realization_lines.append(line)

            for d in QUALITY_DIMS:
                if not judge_res[d]["pass"]:
                    line = f"[{d} FAIL] {judge_res[d]['rationale']}"
                    if QUALITY_DIM_TO_COMPONENT.get(d) == "z_core_design_prompt":
                        z_core_lines.append(line)
                    else:
                        realization_lines.append(line)

            if judge_res.get("z_core_fix_instruction"):
                z_core_lines.append(f"[Z_CORE FIX] {judge_res['z_core_fix_instruction']}")
            if judge_res.get("item_realization_fix_instruction"):
                realization_lines.append(f"[REALIZATION FIX] {judge_res['item_realization_fix_instruction']}")

        z_core_feedback = "\n".join(z_core_lines) or "Stage 1 귀속 차원 전원 PASS."
        item_realization_feedback = "\n".join(realization_lines) or "Stage 2 귀속 차원 전원 PASS."
        seen_lines: list[str] = []
        for ln in z_core_lines + realization_lines:
            if ln not in seen_lines:
                seen_lines.append(ln)
        actionable = "\n".join(seen_lines) if seen_lines else "전 차원 통과(PASS)."

        stage_stopped = (
            "passed_all"
            if not failed_dims
            else ("judge_parse_error" if not judge_parse_ok else ("validity_gate" if not validity_passed else "quality_eval"))
        )

        side_info = {
            "task_id": example.task_id,
            "standard_id": example.standard_id,
            "standard_code": example.standard_code,
            "variant_id": example.variant_id,
            "points": example.points,
            "stage_stopped": stage_stopped,
            "validity_passed": validity_passed,
            "quality_ratio": quality_ratio,
            "scores": _pareto_scores(score, validity_passed, judge_res),
            "failed_dimensions": failed_dims,
            "actionable_feedback": actionable,
            "solver_answer": solver_res.get("solved_answer", ""),
            "declared_answer": item.get("answer", ""),
            "z_core_design_prompt_specific_info": {
                "feedback": z_core_feedback,
                "generated_blueprint": _summarize_blueprint(blueprint, 1800),
            },
            "item_realization_prompt_specific_info": {
                "feedback": item_realization_feedback,
                "stage1_blueprint": _summarize_blueprint(blueprint, 1200),
                "generated_item": _summarize_item(item, 2000),
            },
        }
        _append_record(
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
        _log_trace(
            {
                "candidate_hash": cand_hash,
                "task_id": example.task_id,
                "standard_id": example.standard_id,
                "variant_id": example.variant_id,
                "points": example.points,
                "stage_stopped": stage_stopped,
                "score": score,
                "validity_passed": validity_passed,
                "quality_ratio": quality_ratio,
                "dims_pass": dims_pass,
                "failed_dimensions": failed_dims,
                "bp_errors": [],
                "hard_errors": [],
                "solver_match": True,
                "solver_clarity": True,
                "judge_parse_ok": judge_parse_ok,
                "stage1_raw": raw_blueprint,
                "blueprint": blueprint,
                "stage2_raw": raw_item,
                "item": item,
                "solver_res": solver_res,
                "judge_res": judge_res,
                "durations_s": durations,
            }
        )
        return score, side_info

    return evaluator
