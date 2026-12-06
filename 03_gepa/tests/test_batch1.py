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

    # Fenced draft followed by schema-enforced final JSON must return the final JSON
    fenced_then_final = '```json\n{"ok": false, "echo": "draft"}\n```\n{"ok": true, "echo": "final"}'
    assert extract_json_object(fenced_then_final) == {"ok": True, "echo": "final"}


def test_hard_gate_blank_underscores_ghost_symbol_and_graph_ref():
    _, val_tasks = build_topic_disjoint_splits()
    ox_task = next(t for t in val_tasks if t.variant_id == "partial_ox_matrix")
    vis_task = next(t for t in val_tasks if t.variant_id == "verbalized_visual")

    # Fill-in-the-blank '___' must NOT trigger RAW_MARKDOWN_BOLD
    item_blank = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    item_blank["stem"] = "표의 빈칸 ___에 들어갈 내용으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?"
    ok, errs, _ = run_hard_gate(json.dumps(item_blank, ensure_ascii=False), ox_task)
    assert ok, f"Unexpected errors for '___' blank: {errs}"

    # Actual '__bold__' MUST still trigger RAW_MARKDOWN_BOLD
    item_bold = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    item_bold["stem"] = "__강조__ " + item_bold["stem"]
    ok, errs, _ = run_hard_gate(json.dumps(item_bold, ensure_ascii=False), ox_task)
    assert not ok and any("RAW_MARKDOWN_BOLD" in e for e in errs)

    # Ghost symbol in <보기> not defined in material or stem must fail
    item_ghost = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    item_ghost["statements"]["ㄷ"] = "ⓐ와 ⓒ는 모두 O이다."
    ok, errs, _ = run_hard_gate(json.dumps(item_ghost, ensure_ascii=False), ox_task)
    assert not ok and any("GHOST_SYMBOL_IN_BOGI" in e for e in errs)

    # '그래프는 ... 나타낸' allowed when [도식 묘사] is present, blocked when absent
    item_vis = _sample_valid_item(points=vis_task.points, with_visual=True)
    item_vis["statements"] = {"ㄱ": "㉠은 증가한다.", "ㄴ": "1세대 비율은 20%이다.", "ㄷ": "10세대 비율은 80%이다."}
    item_vis["stem"] = "다음 그래프는 나타낸 자료이다. 옳은 것만을 <보기>에서 있는 대로 고른 것은?"
    ok, errs, _ = run_hard_gate(json.dumps(item_vis, ensure_ascii=False), vis_task)
    assert ok, f"Unexpected errors for verbalized graph ref: {errs}"


def test_verify_solver_handles_none_answer():
    item = _sample_valid_item()
    none_solver = {
        "parse_ok": True,
        "solved_answer": "NONE",
        "solved_truth": {"ㄱ": False, "ㄴ": False, "ㄷ": False},
        "ambiguous_or_multi_answer": True,
        "requires_single_subject_formula": False,
    }
    match, clarity, reasons = verify_solver_result(item, none_solver)
    assert not match and not clarity
    assert any("NONE" in r for r in reasons)


def test_sibling_archetypes_get_distinct_interleaved_snippets():
    train_tasks, _ = build_topic_disjoint_splits(include_mocks=True)
    # First two tasks share the same standard_id (10통과1-01-02)
    t0, t1 = train_tasks[0], train_tasks[1]
    assert t0.standard_id == t1.standard_id
    assert len(t0.reference_kice_snippets) == 2
    assert len(t1.reference_kice_snippets) == 2
    assert t0.reference_kice_snippets != t1.reference_kice_snippets


def test_gepa_native_side_info_and_component_isolation():
    from evaluator import make_gepa_evaluator
    from gepa.adapters.optimize_anything_adapter.optimize_anything_adapter import OptimizeAnythingAdapter
    from gepa.core.adapter import EvaluationBatch

    _, val_tasks = build_topic_disjoint_splits()
    ox_task = next(t for t in val_tasks if t.variant_id == "partial_ox_matrix")
    bp = _sample_valid_blueprint()
    item = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)

    solver_resp = {
        "step_by_step_reasoning": "풀이 완료",
        "bogi_verification": {
            "ㄱ": {"reasoning": "참", "is_true": True},
            "ㄴ": {"reasoning": "참", "is_true": True},
            "ㄷ": {"reasoning": "거짓", "is_true": False},
        },
        "solved_truth": {"ㄱ": True, "ㄴ": True, "ㄷ": False},
        "solved_answer": "③",
        "ambiguous_or_multi_answer": False,
        "requires_single_subject_formula": False,
        "diagnostic_summary": "명확함",
    }
    judge_resp = {d: {"rationale": "ok", "pass": True} for d in ALL_JUDGE_DIMS}
    judge_resp["z_core_reasoning_depth"] = {"rationale": "추론 단계 부족", "pass": False}
    judge_resp["z_core_fix_instruction"] = "결측 셀 교차 추론을 추가하라."
    judge_resp["item_realization_fix_instruction"] = ""

    gen_calls = iter([json.dumps(bp, ensure_ascii=False), json.dumps(item, ensure_ascii=False)])
    gen_lm = lambda prompt, json_schema=None: next(gen_calls)
    solver_lm = lambda prompt, json_schema=None: json.dumps(solver_resp, ensure_ascii=False)
    judge_lm = lambda prompt, json_schema=None: json.dumps(judge_resp, ensure_ascii=False)

    ev = make_gepa_evaluator(gen_lm, solver_lm, judge_lm)
    score, side_info = ev(SEED_CANDIDATE, ox_task)

    assert score == 0.72  # 0.20 + 0.80 * (1 - 0.35)
    assert "scores" in side_info
    assert "z_core_design_prompt_specific_info" in side_info
    assert "item_realization_prompt_specific_info" in side_info

    # Verify GEPA adapter extracts Pareto-safe objective_scores and isolates component reflection datasets
    adapter = OptimizeAnythingAdapter(evaluator=ev, parallel=False)
    obj_scores = adapter._extract_objective_scores(SEED_CANDIDATE, side_info)
    assert obj_scores.get("overall") == 0.72
    assert obj_scores.get("z_core_reasoning_depth") == 0.0
    assert obj_scores.get("distractor_and_bogi_quality") == 1.0
    assert "stage1_blueprint" not in obj_scores  # binary gates must NOT pollute hybrid Pareto frontier

    batch = EvaluationBatch(outputs=[None], scores=[score], trajectories=[side_info])
    refl = adapter.make_reflective_dataset(
        SEED_CANDIDATE, batch, ["z_core_design_prompt", "item_realization_prompt"]
    )
    z_row = refl["z_core_design_prompt"][0]
    i_row = refl["item_realization_prompt"][0]
    assert z_row["points"] == ox_task.points
    assert "generated_blueprint" in z_row and "generated_item" not in z_row
    assert "generated_item" in i_row and "stage1_blueprint" in i_row
    assert "Z_CORE FIX" in z_row["feedback"]
    assert "Z_CORE FIX" not in i_row["feedback"]


def test_kice_draft_table_dialogue_and_null_score_extraction():
    from data_loader import _extract_kice_snippet, _stringify_list

    fake_draft = {
        "score": None,
        "question": {
            "stem": "중화 반응 실험이다.",
            "stimuli": [
                {"kind": "table", "title": "[실험 결과]", "rows": [["구분", "부피(mL)"], ["(가)", "10"]]},
                {"kind": "dialogue", "lines": [{"speaker": "학생 A", "text": "중성이다."}]},
            ],
            "bogi": [],
            "choices": ["① 학생 A", "② 학생 B"],
        },
    }
    sn = _extract_kice_snippet(fake_draft)
    assert sn is not None
    assert "[?점 기출]" in sn and "[None점 기출]" not in sn
    assert "| 구분 | 부피(mL) |" in sn
    assert "학생 A: 중성이다." in sn
    assert "선지: ① 학생 A / ② 학생 B" in sn

    # textbook_exceeds_warnings dict must format cleanly without raw JSON dump
    warn_strs = _stringify_list([{"term_or_topic": "산화수", "risk": "화1 심화 초과", "publishers": ["A"]}])
    assert warn_strs == ["산화수: 화1 심화 초과"]


def test_stage2_cot_first_and_dynamic_points():
    from schemas import ITEM_SCHEMA

    req = ITEM_SCHEMA["required"]
    assert req.index("explanation") < req.index("statement_truth")
    assert req.index("explanation") < req.index("answer")

    _, val_tasks = build_topic_disjoint_splits()
    vis_task = next(t for t in val_tasks if t.points == 2.0)
    p2 = build_stage2_prompt(SEED_CANDIDATE, vis_task, _sample_valid_blueprint())
    assert '"points": 2.0' in p2 and '"points": 2.5' not in p2


def test_dead_clue_stem_bypass_blocked_and_graph_ref_with_distance():
    _, val_tasks = build_topic_disjoint_splits()
    ox_task = next(t for t in val_tasks if t.variant_id == "partial_ox_matrix")

    # Mentioning ㉡ only in stem (not in <보기>) must FAIL DEAD_CLUE_UNUSED_SYMBOL
    item = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    item["stem"] = "표는 특징 ㉠과 ㉡을 나타낸 것이다. 옳은 것만을 <보기>에서 있는 대로 고른 것은?"
    item["statements"]["ㄴ"] = "물질 B는 고체이다."  # ㉡ removed from <보기>
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), ox_task)
    assert not ok and any("DEAD_CLUE_UNUSED_SYMBOL" in e for e in errs)

    # Natural Korean "그래프는 시간에 따른 ~ 나타낸" without [도식 묘사] must FAIL
    item2 = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    item2["stem"] = "그래프는 시간에 따른 온도 변화를 나타낸 것이다. 옳은 것은?"
    ok2, errs2, _ = run_hard_gate(json.dumps(item2, ensure_ascii=False), ox_task)
    assert not ok2 and any("ORPHAN_FIGURE_REF" in e for e in errs2)

    # Raw [fig1] placeholder leak must always FAIL
    item3 = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    item3["material_markdown"] += "\n[fig1]"
    ok3, errs3, _ = run_hard_gate(json.dumps(item3, ensure_ascii=False), ox_task)
    assert not ok3 and any("ORPHAN_FIGURE_REF" in e for e in errs3)


def test_judges_as_bool_golden_filter_and_validity_shared_attribution(tmp_path: Path):
    from evaluator import make_gepa_evaluator
    from judges import _as_bool
    from trace_logger import RunTraceLogger

    assert _as_bool("false") is False
    assert _as_bool("true") is True
    assert _as_bool("0") is False

    # Golden rationales must exclude unrelated standard_ids and prioritize exact match over ALL
    golden_file = tmp_path / "golden.json"
    golden_file.write_text(
        json.dumps(
            [
                {"standard_id": "ALL", "human_pass": False, "human_rationale": "GLOBAL_RULE"},
                {"standard_id": "10통과1-02-05", "human_pass": False, "human_rationale": "EXACT_RULE"},
                {"standard_id": "99타단원-99-99", "human_pass": False, "human_rationale": "OTHER_STD_RULE"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    txt = load_human_golden_rationales(path=golden_file, standard_id="10통과1-02-05")
    assert "OTHER_STD_RULE" not in txt
    assert txt.index("EXACT_RULE") < txt.index("GLOBAL_RULE")

    # Validity gate failure must zero out Pareto quality scores AND notify BOTH components + write traces
    _, val_tasks = build_topic_disjoint_splits()
    ox_task = next(t for t in val_tasks if t.variant_id == "partial_ox_matrix")
    bp = _sample_valid_blueprint()
    item = _sample_valid_item(points=ox_task.points, with_ox_matrix=True)
    solver_resp = {
        "step_by_step_reasoning": "단계적 풀이",
        "bogi_verification": {
            "ㄱ": {"reasoning": "참", "is_true": True},
            "ㄴ": {"reasoning": "참", "is_true": True},
            "ㄷ": {"reasoning": "거짓", "is_true": False},
        },
        "solved_truth": {"ㄱ": True, "ㄴ": True, "ㄷ": False},
        "solved_answer": "③",
        "ambiguous_or_multi_answer": False,
        "requires_single_subject_formula": False,
        "diagnostic_summary": "ok",
    }
    judge_resp = {d: {"rationale": "ok", "pass": True} for d in ALL_JUDGE_DIMS}
    judge_resp["scientific_rigor"] = {"rationale": "보기 ㄴ 수치 오류", "pass": False}
    judge_resp["z_core_fix_instruction"] = ""
    judge_resp["item_realization_fix_instruction"] = "보기 ㄴ 수치를 수정하라."

    logger = RunTraceLogger(tmp_path / "run_test")
    gen_calls = iter([json.dumps(bp, ensure_ascii=False), json.dumps(item, ensure_ascii=False)])
    ev = make_gepa_evaluator(
        lambda p, json_schema=None: next(gen_calls),
        lambda p, json_schema=None: json.dumps(solver_resp, ensure_ascii=False),
        lambda p, json_schema=None: json.dumps(judge_resp, ensure_ascii=False),
        trace_logger=logger,
    )
    sc, si = ev(SEED_CANDIDATE, ox_task)
    assert sc == 0.15
    assert si["scores"]["overall"] == 0.15
    assert si["scores"]["z_core_reasoning_depth"] == 0.0  # gated by validity_passed=False!
    assert "scientific_rigor FAIL" in si["z_core_design_prompt_specific_info"]["feedback"]
    assert "scientific_rigor FAIL" in si["item_realization_prompt_specific_info"]["feedback"]

    logger.log_reflection({"model": "test", "prompt": "p", "response": "r", "duration_s": 0.1})
    cand_path = logger.write_candidates_history([SEED_CANDIDATE], [sc])
    audit_path = logger.write_audit_summary()
    assert logger.eval_path.exists() and len(logger.load_eval_traces()) == 1
    assert logger.reflection_path.exists()
    assert cand_path.exists() and audit_path.exists()
    assert "솔버 통과 후 저득점" in audit_path.read_text(encoding="utf-8")
