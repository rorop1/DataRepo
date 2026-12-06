"""Unit tests for Phase 2 Lean GEPA data loader and deterministic hard gates."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_loader import build_topic_disjoint_splits
from evaluator import SEED_CANDIDATE, format_student_item, load_human_golden_rationales, run_hard_gate


def _sample_valid_item() -> dict:
    return {
        "stem": "표는 물리량 A~C의 기본량 여부와 단위를 나타낸 것이다. 이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?",
        "material_markdown": "| 물리량 | 기본량 여부 | SI 단위 |\n|---|---|---|\n| A | 기본량 | kg |\n| B | 유도량 | m/s |\n| C | 기본량 | s |",
        "statements": {
            "ㄱ": "A는 질량이다.",
            "ㄴ": "B의 단위는 길이와 시간의 기본 단위로 표현된다.",
            "ㄷ": "C는 유도량이다.",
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
        "explanation": "A는 질량(kg), B는 속력(m/s), C는 시간(s, 기본량)이므로 ㄱ, ㄴ만 옳다.",
        "targeted_propositions": ["기본량과 유도량의 구분"],
        "points": 2.0,
    }


def test_topic_disjoint_splits():
    train_tasks, val_tasks = build_topic_disjoint_splits()
    assert len(train_tasks) == 4
    assert len(val_tasks) == 4
    train_stds = {t.standard_id for t in train_tasks}
    val_stds = {t.standard_id for t in val_tasks}
    assert train_stds.isdisjoint(val_stds)
    for t in train_tasks + val_tasks:
        ctx = t.to_prompt_context()
        assert t.standard_code in ctx
        assert len(t.core_propositions) > 0


def test_hard_gate_passes_valid_item():
    _, val_tasks = build_topic_disjoint_splits()
    raw = "```json\n" + json.dumps(_sample_valid_item(), ensure_ascii=False) + "\n```"
    ok, errs, parsed = run_hard_gate(raw, val_tasks[0])
    assert ok, f"Unexpected errors: {errs}"
    assert parsed is not None


def test_hard_gate_catches_truth_answer_mismatch():
    _, val_tasks = build_topic_disjoint_splits()
    item = _sample_valid_item()
    item["answer"] = "④"  # ㄴ, ㄷ != ㄱ, ㄴ
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), val_tasks[0])
    assert not ok
    assert any("TRUTH_ANSWER_MISMATCH" in e for e in errs)


def test_hard_gate_catches_orphan_figure_ref():
    _, val_tasks = build_topic_disjoint_splits()
    item = _sample_valid_item()
    item["stem"] = "그림과 같이 장치한 실험이다. 옳은 것은?"
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), val_tasks[0])
    assert not ok
    assert any("ORPHAN_FIGURE_REF" in e for e in errs)


def test_hard_gate_catches_forbidden_formula():
    _, val_tasks = build_topic_disjoint_splits()
    item = _sample_valid_item()
    item["explanation"] = "산화수 변화를 계산하면 알 수 있다."
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), val_tasks[0])
    assert not ok
    assert any("FORBIDDEN_FORMULA" in e for e in errs)


def test_seed_candidate_has_three_components():
    assert set(SEED_CANDIDATE.keys()) == {"design_prompt", "item_and_options_prompt", "output_contract"}


def test_hard_gate_catches_duplicate_bogi_and_bold():
    _, val_tasks = build_topic_disjoint_splits()
    item = _sample_valid_item()
    item["material_markdown"] += "\n<보기>\nㄱ. 중복"
    item["stem"] = "**강조** " + item["stem"]
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), val_tasks[0])
    assert not ok
    assert any("DUPLICATE_BOGI_IN_MATERIAL" in e for e in errs)
    assert any("RAW_MARKDOWN_BOLD" in e for e in errs)


def test_format_student_item_no_duplicate_points():
    item = _sample_valid_item()
    item["stem"] = item["stem"] + " [2.0점]"
    rendered = format_student_item(item)
    assert rendered.count("[2.0점]") == 1


def test_human_golden_rationales_loaded():
    txt = load_human_golden_rationales()
    assert "인간 검수자 확정 기준" in txt
    assert "예시문항 24번" in txt


def test_hard_gate_catches_dead_clue_unused_symbol():
    _, val_tasks = build_topic_disjoint_splits()
    item = _sample_valid_item()
    item["material_markdown"] += "\n| D | 기본량 | ⓐ |"
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), val_tasks[0])
    assert not ok
    assert any("DEAD_CLUE_UNUSED_SYMBOL" in e for e in errs)


def test_archetypes_and_past_items_attached():
    train_tasks, val_tasks = build_topic_disjoint_splits()
    all_vids = {t.variant_id for t in train_tasks + val_tasks}
    assert "partial_ox_matrix" in all_vids
    assert "verbalized_visual" in all_vids
    assert "cross_unit_fusion" in all_vids
    for t in train_tasks + val_tasks:
        assert len(t.reference_kice_snippets) >= 2
        ctx = t.to_prompt_context()
        assert t.variant_id in ctx


def test_generation_vs_audit_context_separation():
    from evaluator import build_generation_prompt

    train_tasks, val_tasks = build_topic_disjoint_splits()
    leak_tokens = [
        "New Atlas", "Lundgard", "DePlot", "DIAGRAM Center", "MLR 10",
        "mock-202", "kice-2028", "금지", "하지 마세요", "쓰지 마세요", "consensus_semi_verbs",
    ]
    instruction_only_pink_elephants = ["그림과 같이", "오른쪽 그림은"]
    for t in train_tasks + val_tasks:
        gen_ctx = t.to_generation_context()
        audit_ctx = t.to_audit_context()
        full_gen_prompt = build_generation_prompt(SEED_CANDIDATE, t)
        prompt_without_past_quotes = full_gen_prompt.split("[동일 성취기준 기출 참고")[0]
        assert "[허용 출제 범위 및 정량 상한]" in gen_ctx
        assert "[검수 전용 — 출제선 초과 판별 기준 (Audit Only)]" not in gen_ctx
        assert "forbidden_single_subject_tools" not in gen_ctx
        assert "[검수 전용 — 출제선 초과 판별 기준 (Audit Only)]" in audit_ctx
        for tok in leak_tokens:
            assert tok not in full_gen_prompt, f"Attention leak / pink elephant '{tok}' found in generation prompt for {t.task_id}"
        for tok in instruction_only_pink_elephants:
            assert tok not in prompt_without_past_quotes, f"Pink elephant '{tok}' found in generator instructions for {t.task_id}"
