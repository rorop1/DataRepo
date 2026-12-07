"""Tests for Task 6 (BPC/BPDE, Trip-Wire, Judge Coevolution, Decayed Pool) and Tasks 7-8 integration."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_loader import build_topic_disjoint_splits  # noqa: E402
from dynamic_qd_archive import DynamicQDArchive  # noqa: E402
from evaluator import make_gepa_evaluator  # noqa: E402
from judge_coevolution import (  # noqa: E402
    MAX_GOLDEN_RULES_CHARS,
    build_tripwire_bank,
    compute_decayed_weight,
    maybe_coevolve_judge,
)
from judges import ALL_JUDGE_DIMS, normalize_anchor_for_bpc, run_two_way_bpc, select_representative_bpc_anchor  # noqa: E402
from moo_strategies import SCORE_AXES  # noqa: E402
from prompts import SEED_CANDIDATE  # noqa: E402
from run_gepa import run_coevolve  # noqa: E402
from trace_logger import RunTraceLogger  # noqa: E402


def test_bpc_normalization_and_two_way_bpde() -> None:
    raw = "[2.5점 기출]\n자료 [fig1]은 세포막 이동을 나타낸 것이다.\n<보기>\nㄱ. 확산"
    norm = normalize_anchor_for_bpc(raw)
    assert "[fig1]" not in norm
    assert "2.5점" not in norm
    assert "<보기>" in norm

    _, val_tasks = build_topic_disjoint_splits(tasks_per_standard=1, use_similarity_anchors=True)
    task = val_tasks[0]
    task.reference_kice_snippets = ["[3점 기출]\n단순 스니펫", "[2.5점 기출]\n[fig2] 표\n<보기>\nㄱ. 참"]
    rep = select_representative_bpc_anchor(task)
    assert rep is not None
    assert "<보기>" in rep
    assert "[fig2]" not in rep

    item = {
        "stem": "표에 대한 설명으로 옳은 것은?",
        "material_markdown": "| A | B |\n|---|---|\n| 1 | 2 |",
        "statements": {"ㄱ": "참", "ㄴ": "거짓", "ㄷ": "참"},
        "choices": {"①": "ㄱ", "②": "ㄴ", "③": "ㄱ, ㄷ", "④": "ㄴ, ㄷ", "⑤": "ㄱ, ㄴ, ㄷ"},
        "points": task.points,
    }

    # Consistent win for generated item: AB -> B, BA -> A
    class ConsistentLM:
        def __init__(self) -> None:
            self.n = 0

        def __call__(self, prompt: str, json_schema=None) -> str:
            self.n += 1
            winner = "B" if self.n == 1 else "A"
            return json.dumps({"reasoning_depth_winner": winner, "novelty_winner": winner, "overall_winner": winner, "rationale": "ok"})

    res_ok = run_two_way_bpc(item, task, ConsistentLM())
    assert res_ok["bpc_ran"] is True
    assert res_ok["bpc_score"] == 1.0
    assert res_ok["bpde"] == 0.0
    assert res_ok["position_conflict"] is False

    # Pure position bias: both AB and BA pick A
    class BiasedLM:
        def __call__(self, prompt: str, json_schema=None) -> str:
            return json.dumps({"reasoning_depth_winner": "A", "novelty_winner": "A", "overall_winner": "A", "rationale": "pos"})

    res_bias = run_two_way_bpc(item, task, BiasedLM())
    assert res_bias["position_conflict"] is True
    assert res_bias["bpde"] == 1.0
    assert res_bias["bpc_score"] == 0.5


def test_decayed_weight_and_retirement() -> None:
    assert compute_decayed_weight(current_round=0, labeled_round=0) == 1.0
    w_half = compute_decayed_weight(current_round=16, labeled_round=0, half_life_rounds=16.0)
    assert abs(w_half - 0.5) < 1e-5
    w_drift = compute_decayed_weight(current_round=16, labeled_round=0, drift_revisions=1)
    assert abs(w_drift - 0.25) < 1e-5
    # Very old or heavily drifted case retires (< 0.10 -> 0.0)
    assert compute_decayed_weight(current_round=60, labeled_round=0) == 0.0
    assert compute_decayed_weight(current_round=16, labeled_round=0, drift_revisions=3) == 0.0


def test_tripwire_bank_and_round_boundary_coevolution() -> None:
    anchors = [
        {"item_id": f"a{i}", "snippet": f"문항 {i} 본문\n<보기>\nㄱ. 진술"}
        for i in range(4)
    ]
    tw = build_tripwire_bank(anchors, max_items=4)
    assert len(tw) == 4
    assert all(x["expected_valid"] is False for x in tw)

    # Case 1: Healthy judge -> no reflection triggered
    def healthy_judge(prompt: str, json_schema=None) -> str:
        is_anchor = "문항 " in prompt and "자동 결정" not in prompt and "동시에 작다" not in prompt
        return json.dumps({"is_valid_kice_item": is_anchor, "failure_reason": "" if is_anchor else "defect"})

    refl_calls = {"n": 0}

    def mock_refl(prompt: str, json_schema=None) -> str:
        refl_calls["n"] += 1
        return json.dumps({"diagnosis": "ok", "golden_rules_prompt": "STRICT_V2 " + ("규칙 " * 10)})

    rules, updated, rep = maybe_coevolve_judge(
        current_rules="BASE_RULES",
        tripwires=tw,
        anchor_items=anchors[:2],
        human_cases=[],
        judge_lm=healthy_judge,
        reflection_lm=mock_refl,
        current_round=3,
    )
    assert updated is False
    assert rules == "BASE_RULES"
    assert refl_calls["n"] == 0

    # Case 2: Broken baseline judge (FPR > 2% on Trip-Wires) -> triggers RART + From-Scratch
    def adaptive_judge(prompt: str, json_schema=None) -> str:
        if "STRICT_V2" in prompt:
            is_anchor = "문항 " in prompt and "자동 결정" not in prompt and "동시에 작다" not in prompt
            return json.dumps({"is_valid_kice_item": is_anchor, "failure_reason": "strict"})
        # Baseline rules let trip-wires pass (high FPR)
        return json.dumps({"is_valid_kice_item": True, "failure_reason": ""})

    new_rules, updated2, rep2 = maybe_coevolve_judge(
        current_rules="WEAK_RULES",
        tripwires=tw,
        anchor_items=anchors[:2],
        human_cases=[],
        judge_lm=adaptive_judge,
        reflection_lm=mock_refl,
        current_round=3,
        call_budget=40,
    )
    assert updated2 is True
    assert "STRICT_V2" in new_rules
    assert len(new_rules) <= MAX_GOLDEN_RULES_CHARS
    assert refl_calls["n"] == 2
    assert rep2["calls_used"] <= 40


def _make_mock_lms(valid_item: bool = True, points: float = 2.0):
    counts = {"gen": 0, "solver": 0, "judge": 0, "refl": 0}

    def gen_lm(prompt: str, json_schema=None) -> str:
        counts["gen"] += 1
        if "Stage 1:" in prompt:
            return json.dumps(
                {
                    "z_core_slots": [
                        {
                            "concept_id": "c1",
                            "core_proposition": "핵심 명제 1",
                            "masking_design": "표 결측 '?' 및 ㉠ 마스킹",
                            "reasoning_path": "단서 교차 추론",
                            "trap_logic": "단위 혼동",
                            "ablation_expectation": "제거 시 추론 불가",
                        },
                        {
                            "concept_id": "c2",
                            "core_proposition": "핵심 명제 2",
                            "masking_design": "ⓐ 마스킹",
                            "reasoning_path": "조건 역추론",
                            "trap_logic": "인과 역전",
                            "ablation_expectation": "제거 시 ㄷ 불가",
                        },
                    ],
                    "z_new_slots": [
                        {
                            "mutation_type": "constraint_addition",
                            "novel_delta": "신규 제약 조건 추가",
                            "linked_bogi": "ㄴ",
                            "ablation_expectation": "제거 시 단순 복제",
                        }
                    ],
                    "z_nuisance": {
                        "context_framing": "새로운 행성 탐사 자료",
                        "presentation_format": "표 + [도식 묘사]",
                        "style_and_tone": "평가원 건조체",
                    },
                    "unknown_symbols_plan": [
                        {"symbol": "㉠", "hidden_meaning": "값1", "used_in_bogi": "ㄱ"},
                        {"symbol": "ⓐ", "hidden_meaning": "값2", "used_in_bogi": "ㄷ"},
                    ],
                    "numerical_verification": "유일 결정성 검산 완료",
                },
                ensure_ascii=False,
            )
        # Stage 2
        pts = 2.5 if "2.5점" in prompt else (2.0 if "2.0점" in prompt else points)
        mat = (
            "[도식 묘사]\n가로축은 시간, 세로축은 에너지이다. 표의 ㉠과 ⓐ를 비교한다.\n"
            "| 구분 | ㉠ | ⓐ |\n|---|---|---|\n| A | O | ? |\n| B | X | ⓐ |"
        )
        if not valid_item:
            mat = "잘못된 자료"  # Fails hard_gate
        return json.dumps(
            {
                "stem": "자료에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?",
                "material_markdown": mat,
                "statements": {"ㄱ": "㉠은 증가한다.", "ㄴ": "추가 제약 조건을 만족한다.", "ㄷ": "ⓐ는 일정하다."},
                "explanation": "단서를 결합하면 ㄱ, ㄷ이 옳다.",
                "statement_truth": {"ㄱ": True, "ㄴ": False, "ㄷ": True},
                "choices": {"①": "ㄱ", "②": "ㄴ", "③": "ㄱ, ㄷ", "④": "ㄴ, ㄷ", "⑤": "ㄱ, ㄴ, ㄷ"},
                "answer": "③",
                "targeted_propositions": ["핵심 명제 1"],
                "points": pts,
            },
            ensure_ascii=False,
        )

    def solver_lm(prompt: str, json_schema=None) -> str:
        counts["solver"] += 1
        return json.dumps(
            {
                "step_by_step_reasoning": "ㄱ과 ㄷ이 참이고 ㄴ은 거짓이다.",
                "bogi_verification": {
                    "ㄱ": {"reasoning": "참", "is_true": True},
                    "ㄴ": {"reasoning": "거짓", "is_true": False},
                    "ㄷ": {"reasoning": "참", "is_true": True},
                },
                "solved_truth": {"ㄱ": True, "ㄴ": False, "ㄷ": True},
                "solved_answer": "③",
                "ambiguous_or_multi_answer": False,
                "requires_single_subject_formula": False,
                "diagnostic_summary": "유일 결정",
            },
            ensure_ascii=False,
        )

    def judge_lm(prompt: str, json_schema=None) -> str:
        counts["judge"] += 1
        if "문항 A" in prompt and "문항 B" in prompt:
            return json.dumps(
                {
                    "reasoning_depth_winner": "B",
                    "novelty_winner": "B",
                    "overall_winner": "B",
                    "rationale": "B가 우수",
                },
                ensure_ascii=False,
            )
        if "is_valid_kice_item" in str(json_schema):
            is_tw = "자동 결정" in prompt or "동시에 작다" in prompt
            return json.dumps({"is_valid_kice_item": not is_tw, "failure_reason": "tw" if is_tw else ""})
        res = {
            d: {"rationale": "충족", "pass": True}
            for d in ALL_JUDGE_DIMS
        }
        res["z_core_fix_instruction"] = ""
        res["item_realization_fix_instruction"] = ""
        return json.dumps(res, ensure_ascii=False)

    def refl_lm(prompt: str, json_schema=None) -> str:
        counts["refl"] += 1
        if "golden_rules_prompt" in str(json_schema):
            return json.dumps({"diagnosis": "ok", "golden_rules_prompt": "개정된 판정 규칙"})
        return "```\n개선된 보편 규칙 프롬프트\n```"

    return gen_lm, solver_lm, judge_lm, refl_lm, counts


def test_evaluator_v3_early_cut_val_qd_isolation_and_selective_bpc(tmp_path: Path) -> None:
    train_tasks, val_tasks = build_topic_disjoint_splits(tasks_per_standard=1, use_similarity_anchors=True)
    # 1) hard_gate fail -> 0 solver & 0 judge calls
    gen_bad, solver_bad, judge_bad, _, cnt_bad = _make_mock_lms(valid_item=False)
    qd = DynamicQDArchive(d_min=0.1, embed_fn=lambda texts: [[float(len(t) % 7 + 1)] * 16 for t in texts])
    ev_bad = make_gepa_evaluator(gen_bad, solver_bad, judge_bad, qd_archive=qd, use_v3=True)
    sc_bad, si_bad = ev_bad(SEED_CANDIDATE, train_tasks[0])
    assert sc_bad == 0.0
    assert cnt_bad["solver"] == 0
    assert cnt_bad["judge"] == 0
    assert si_bad["stage_stopped"] == "hard_gate"
    assert set(si_bad["scores"].keys()) == set(SCORE_AXES)
    assert all(v == 0.0 for v in si_bad["scores"].values())

    # 2) Valid Train eval -> 0 BPC calls, QD archive grows
    gen_ok, solver_ok, judge_ok, _, cnt_ok = _make_mock_lms(valid_item=True)
    logger = RunTraceLogger(tmp_path)
    ev_ok = make_gepa_evaluator(gen_ok, solver_ok, judge_ok, trace_logger=logger, qd_archive=qd, use_v3=True)
    sc_tr, si_tr = ev_ok(SEED_CANDIDATE, train_tasks[0])
    assert sc_tr == 1.0
    assert cnt_ok["judge"] == 1  # No BPC on Train
    assert len(qd.niches) == 1
    assert len(json.dumps(si_tr, ensure_ascii=False)) <= 24000

    # 3) Valid Val eval -> +2 BPC calls, QD archive count unchanged (read-only)
    before_judge = cnt_ok["judge"]
    before_niches = len(qd.niches)
    sc_va, si_va = ev_ok(SEED_CANDIDATE, val_tasks[0])
    assert sc_va == 1.0
    assert cnt_ok["judge"] - before_judge == 3  # 1 rubric judge + 2-way BPC
    assert si_va["bpc"]["bpc_ran"] is True
    assert len(qd.niches) == before_niches


def test_run_coevolve_2rounds_and_resume_with_mocks(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("run_gepa.RUNS_ROOT", tmp_path)
    gen_lm, solver_lm, judge_lm, refl_lm, _ = _make_mock_lms(valid_item=True)

    res1 = run_coevolve(
        rounds=2,
        max_metric_calls_per_round=6,
        run_name="mock_cycle1",
        gen_lm=gen_lm,
        solver_lm=solver_lm,
        judge_lm=judge_lm,
        refl_lm=refl_lm,
    )
    run_dir = Path(res1["run_dir"])
    assert (run_dir / "checkpoint.json").exists()
    assert (run_dir / "qd_archive.json").exists()
    assert (run_dir / "golden_rules_history.json").exists()
    assert (run_dir / "human_review_sheet.json").exists()
    assert (run_dir / "coevolve_exam.md").exists()
    assert (run_dir / "traces" / "audit_summary.md").exists()

    # Label one item in human_review_sheet.json and resume for 1 more round
    sheet_path = run_dir / "human_review_sheet.json"
    sheet = json.loads(sheet_path.read_text(encoding="utf-8"))
    assert len(sheet) >= 1
    sheet[0]["human_pass"] = True
    sheet_path.write_text(json.dumps(sheet, ensure_ascii=False, indent=2), encoding="utf-8")

    res2 = run_coevolve(
        rounds=1,
        max_metric_calls_per_round=6,
        run_name="mock_cycle2",
        resume_from=str(run_dir),
        human_review_path=str(sheet_path),
        gen_lm=gen_lm,
        solver_lm=solver_lm,
        judge_lm=judge_lm,
        refl_lm=refl_lm,
    )
    run_dir2 = Path(res2["run_dir"])
    ckpt2 = json.loads((run_dir2 / "checkpoint.json").read_text(encoding="utf-8"))
    assert ckpt2["round"] == 3
    assert len(ckpt2["human_cases"]) == 1

