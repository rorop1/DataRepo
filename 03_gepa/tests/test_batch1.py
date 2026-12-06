"""Unit tests for the overhauled 2-Stage Lean GEPA pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_loader import build_topic_disjoint_splits, load_standards_index
from evaluator import compute_gated_score
from hard_gate import format_student_item, run_hard_gate, validate_blueprint
from judges import ALL_JUDGE_DIMS, load_human_golden_rationales, verify_solver_result
from prompts import SEED_CANDIDATE, build_stage1_prompt, build_stage2_prompt


def _sample_valid_blueprint() -> dict:
    return {
        "z_core_slots": [
            {
                "concept_id": "10통과1-02-05.a",
                "core_proposition": "규산염 광물과 단백질·핵산의 기본 단위체 비교",
                "masking_design": "물질 A~C와 특징 ㉠·㉡을 순서 없이 배치하고 일부 셀을 '?'로 결측",
                "reasoning_path": "단위체 종류 수와 원소 조합 2개 단서를 교차 추론해 A~C 유일 결정",
                "trap_logic": "아미노산 배열 순서와 입체 구조 관계를 역전한 오개념 선지",
            },
            {
                "concept_id": "10통과1-02-05.b",
                "core_proposition": "DNA 염기 상보 결합과 이중나선 구조",
                "masking_design": "염기 쌍 조건 일부를 ⓐ로 마스킹",
                "reasoning_path": "A-T, G-C 상보 결합과 인산-당 골격 단서 결합으로 ⓐ 확정",
                "trap_logic": "A-C 결합으로 오인 유도",
            },
        ],
        "z_nuisance": {
            "context_framing": "지각과 생명체 구성 물질 비교 탐구 자료",
            "presentation_format": "부분 결측 O/X 특징 매트릭스 표",
            "style_and_tone": "평가원 정성·추론형 문체, 말미 괄호 단서",
        },
        "unknown_symbols_plan": [
            {"symbol": "㉠", "hidden_meaning": "단위체 종류 수 4", "used_in_bogi": "ㄱ"},
            {"symbol": "ⓐ", "hidden_meaning": "O", "used_in_bogi": "ㄷ"},
        ],
        "numerical_verification": "O/X 개수와 염기 종류 4종 정합성 확인 완료",
    }


def _sample_valid_item(points: float = 2.5, with_ox_matrix: bool = True, with_visual: bool = False) -> dict:
    if with_visual:
        mat = "[도식 묘사]\n가로축은 시간(세대), 세로축은 형질 비율(%)이다.\n| 세대 | ㉠ 비율(%) |\n|---|---|\n| 1 | 20 |\n| 10 | 80 |"
    elif with_ox_matrix:
        mat = "| 물질 | 특징 ㉠ | 특징 ㉡ |\n|---|---|---|\n| A | O | ? |\n| B | X | O |\n| C | ⓐ | X |"
    else:
        mat = "| 물리량 | 기본량 여부 | SI 단위 |\n|---|---|---|\n| A | 기본량 | kg |\n| B | 유도량 | m/s |\n| C | 기본량 | s |"

    return {
        "stem": "표는 세 가지 대상 A~C의 특징을 나타낸 것이다. 이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?",
        "material_markdown": mat,
        "statements": {
            "ㄱ": "㉠은 질량과 관련된 특징이다.",
            "ㄴ": "㉡은 유도량과 관련된 특징이다.",
            "ㄷ": "ⓐ는 O이다.",
        },
        "statement_truth": {"ㄱ": True, "ㄴ": True, "ㄷ": False},
        "choices": {
            "①": "ㄱ",
            "②": "ㄷ",
            "③": "ㄱ, ㄴ",
            "④": "ㄴ, ㄷ",
            "⑤": "ㄱ, ㄴ, ㄷ",
        },
        "answer": "③",
        "explanation": "자료의 단서를 교차 추론하면 ㄱ, ㄴ만 옳다.",
        "targeted_propositions": ["핵심 명제 1"],
        "points": points,
    }


def test_topic_disjoint_splits_and_31_standards_support():
    train_tasks, val_tasks = build_topic_disjoint_splits()
    assert len(train_tasks) == 8
    assert len(val_tasks) == 8
    train_stds = {t.standard_id for t in train_tasks}
    val_stds = {t.standard_id for t in val_tasks}
    assert train_stds.isdisjoint(val_stds)
    # Verify all 31 standards can be built dynamically
    all_stds = list(load_standards_index().keys())
    assert len(all_stds) == 31
    tr_all, va_all = build_topic_disjoint_splits(train_standards=all_stds[:20], val_standards=all_stds[20:])
    assert len(tr_all) == 40
    assert len(va_all) == 22


def test_stage1_blueprint_validation():
    bp = _sample_valid_blueprint()
    ok, errs, parsed = validate_blueprint(json.dumps(bp, ensure_ascii=False))
    assert ok, f"Unexpected errors: {errs}"
    assert parsed is not None

    bad_bp = {"z_core_slots": [{"concept_id": "only_one"}], "z_nuisance": {}}
    ok2, errs2, _ = validate_blueprint(json.dumps(bad_bp, ensure_ascii=False))
    assert not ok2
    assert any("STAGE1_SLOTS_INSUFFICIENT" in e for e in errs2)


def test_hard_gate_task_aware_checks():
    _, val_tasks = build_topic_disjoint_splits()
    ox_task = next(t for t in val_tasks if t.variant_id == "partial_ox_matrix")
    vis_task = next(t for t in val_tasks if t.variant_id == "verbalized_visual")

    # Valid partial_ox_matrix
    item = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), ox_task)
    assert ok, f"Unexpected errors: {errs}"

    # Points mismatch caught
    item_bad_pts = _sample_valid_item(points=1.5, with_ox_matrix=True)
    ok, errs, _ = run_hard_gate(json.dumps(item_bad_pts, ensure_ascii=False), ox_task)
    assert not ok
    assert any("POINTS_MISMATCH" in e for e in errs)

    # Missing [도식 묘사] in verbalized_visual caught
    item_no_vis = _sample_valid_item(points=vis_task.points, with_ox_matrix=True, with_visual=False)
    ok, errs, _ = run_hard_gate(json.dumps(item_no_vis, ensure_ascii=False), vis_task)
    assert not ok
    assert any("ARCHETYPE_STRUCTURE_MISSING" in e for e in errs)


def test_hard_gate_catches_dead_clue_and_formatting():
    _, val_tasks = build_topic_disjoint_splits()
    ox_task = next(t for t in val_tasks if t.variant_id == "partial_ox_matrix")
    item = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    item["material_markdown"] += "\n| D | ⓑ | ? |"
    item["stem"] = "**강조** " + item["stem"]
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), ox_task)
    assert not ok
    assert any("DEAD_CLUE_UNUSED_SYMBOL" in e for e in errs)
    assert any("RAW_MARKDOWN_BOLD" in e for e in errs)


def test_verify_solver_checks_both_answer_and_individual_truths():
    item = _sample_valid_item()
    # Matching answer AND matching truth
    good_solver = {
        "parse_ok": True,
        "solved_answer": "③",
        "solved_truth": {"ㄱ": True, "ㄴ": True, "ㄷ": False},
        "ambiguous_or_multi_answer": False,
        "requires_single_subject_formula": False,
    }
    match, clarity, reasons = verify_solver_result(item, good_solver)
    assert match and clarity and not reasons

    # Matching answer symbol but wrong individual truth -> FAIL
    inconsistent_solver = dict(good_solver, solved_truth={"ㄱ": True, "ㄴ": False, "ㄷ": True})
    match2, _, reasons2 = verify_solver_result(item, inconsistent_solver)
    assert not match2
    assert len(reasons2) >= 1


def test_gated_scoring_prevents_score_inflation():
    # L1 fail -> 0.0
    sc, valid, _ = compute_gated_score(True, False, False, False, None)
    assert sc == 0.0 and not valid

    # L2 solver mismatch -> 0.05 (NOT 0.80!)
    sc, valid, _ = compute_gated_score(True, True, False, True, None)
    assert sc == 0.05 and not valid

    # L3 validity fail (e.g. boundary_compliance False) -> capped <= 0.15
    bad_boundary = {d: {"pass": True, "rationale": "ok"} for d in ALL_JUDGE_DIMS}
    bad_boundary["boundary_compliance"]["pass"] = False
    sc, valid, _ = compute_gated_score(True, True, True, True, bad_boundary)
    assert sc == 0.15 and not valid

    # Valid item, but shallow 1:1 matching (fails z_core_reasoning_depth & kice_novelty_and_style)
    shallow = {d: {"pass": True, "rationale": "ok"} for d in ALL_JUDGE_DIMS}
    shallow["z_core_reasoning_depth"]["pass"] = False
    shallow["kice_novelty_and_style"]["pass"] = False
    sc, valid, qratio = compute_gated_score(True, True, True, True, shallow)
    assert valid and qratio == 0.45 and sc == 0.56  # NOT 0.900!

    # Perfect item -> 1.0
    perfect = {d: {"pass": True, "rationale": "ok"} for d in ALL_JUDGE_DIMS}
    sc, valid, qratio = compute_gated_score(True, True, True, True, perfect)
    assert valid and qratio == 1.0 and sc == 1.0


def test_seed_candidate_2_components_and_prompt_hygiene():
    assert set(SEED_CANDIDATE.keys()) == {"z_core_design_prompt", "item_realization_prompt"}
    train_tasks, val_tasks = build_topic_disjoint_splits()
    leak_tokens = [
        "New Atlas", "Lundgard", "DePlot", "DIAGRAM Center", "MLR 10",
        "mock-202", "kice-2028", "금지", "하지 마세요", "쓰지 마세요", "consensus_semi_verbs",
    ]
    bp = _sample_valid_blueprint()
    for t in train_tasks + val_tasks:
        p1 = build_stage1_prompt(SEED_CANDIDATE, t)
        p2 = build_stage2_prompt(SEED_CANDIDATE, t, bp)
        assert "[검수 전용" not in p1
        assert "[검수 전용" not in p2
        for tok in leak_tokens:
            assert tok not in p1, f"Leak '{tok}' in Stage 1 prompt for {t.task_id}"
            assert tok not in p2, f"Leak '{tok}' in Stage 2 prompt for {t.task_id}"


def test_human_golden_rationales_and_format_student_item():
    txt = load_human_golden_rationales()
    assert "인간 검수자 확정 기준" in txt
    assert "예시문항 24번" not in txt
    item = _sample_valid_item(points=2.0)
    item["stem"] = item["stem"] + " [2.0점]"
    rendered = format_student_item(item)
    assert rendered.count("[2.0점]") == 1


def test_extract_json_object_handles_duplicate_schema_output():
    from schemas import extract_json_object

    raw = '{"ok": true, "echo": "draft"}\n{"echo":"gepa_ready","ok":true}'
    parsed = extract_json_object(raw)
    assert parsed == {"echo": "gepa_ready", "ok": True}
