"""TDD tests for Track A multi-objective optimizations (A1, A2, A3-v2)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_loader import BatchTask, build_topic_disjoint_splits
from prompts import SEED_CANDIDATE, build_stage2_prompt
from schemas import BLUEPRINT_SCHEMA_V3, ITEM_SCHEMA


def _sample_valid_blueprint_v3() -> dict[str, Any]:
    return {
        "z_core_slots": [
            {
                "concept_id": "10통과1-02-05.a",
                "core_proposition": "이온 결합과 공유 결합의 전자 이동/공유 차이",
                "masking_design": "표 일부 셀을 ㉠, ㉡으로 비워 교차 추론 유도",
                "reasoning_path": "단서 1과 단서 2를 결합해 A~C를 유일 결정",
                "trap_logic": "금속-비금속과 비금속-비금속 혼동 유도",
                "ablation_expectation": "제거 시 ㉠ 판별 불가",
            },
            {
                "concept_id": "10통과1-02-05.b",
                "core_proposition": "수용액 전기 전도성 차이",
                "masking_design": "전기 전도성 셀을 '?'로 결측",
                "reasoning_path": "결합 종류 결정 후 전기 전도성 역추론",
                "trap_logic": "고체 상태 전도성 오개념",
                "ablation_expectation": "제거 시 ㄴ 진위 판별 불가",
            },
        ],
        "z_new_slots": [
            {
                "mutation_type": "clue_inversion",
                "novel_delta": "상태별 전기 전도성으로부터 결합 종류를 역추론",
                "linked_bogi": "ㄴ",
                "ablation_expectation": "제거 시 단순 암기 문항으로 회귀",
            }
        ],
        "z_nuisance": {
            "context_framing": "미지 시료 A~C의 전기 전도성 탐구 실험",
            "presentation_format": "부분 결측 O/X 매트릭스 표",
            "style_and_tone": "평가원 건조 문체",
        },
        "unknown_symbols_plan": [
            {"symbol": "㉠", "hidden_meaning": "이온 결합", "used_in_bogi": "ㄱ"},
            {"symbol": "㉡", "hidden_meaning": "공유 결합", "used_in_bogi": "ㄴ"},
        ],
        "numerical_verification": "시료 3종, 단서 2개 결합 시 유일 결정 확인",
    }


def _sample_valid_item() -> dict[str, Any]:
    return {
        "stem": "표는 세 가지 물질 A~C의 성질을 나타낸 것이다. 이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?",
        "material_markdown": "| 물질 | 결합 종류 | 수용액 전기 전도성 |\n| --- | --- | --- |\n| A | ㉠ | 있음 |\n| B | ㉡ | 없음 |\n| C | ㉠ | ? |\n(단, A~C는 염화 나트륨, 설탕, 염화 칼슘 중 하나이다.)",
        "statements": {
            "ㄱ": "㉠은 이온 결합이다.",
            "ㄴ": "B는 ㉡에 해당하며 고체 상태에서 전기 전도성이 없다.",
            "ㄷ": "C의 수용액 전기 전도성은 없다.",
        },
        "explanation": "ㄱ: 수용액에서 전류가 흐르는 ㉠은 이온 결합이다(참). ㄴ: B는 공유 결합 물질(㉡)로 고체 전기 전도성이 없다(참). ㄷ: C도 이온 결합(㉠)이므로 수용액 전도성이 있다(거짓).",
        "statement_truth": {"ㄱ": True, "ㄴ": True, "ㄷ": False},
        "choices": {"①": "ㄱ", "②": "ㄷ", "③": "ㄱ, ㄴ", "④": "ㄴ, ㄷ", "⑤": "ㄱ, ㄴ, ㄷ"},
        "answer": "③",
        "targeted_propositions": ["이온 결합과 공유 결합의 성질 비교"],
        "points": 2.5,
    }


def test_validate_json_schema_catches_missing_and_wrong_types() -> None:
    from schemas import validate_json_schema

    bp = _sample_valid_blueprint_v3()
    assert validate_json_schema(bp, BLUEPRINT_SCHEMA_V3) == []

    bad_bp = dict(bp)
    bad_bp["z_new_slots"] = [{"mutation_type": "invalid_enum", "novel_delta": "x", "linked_bogi": "ㄱ", "ablation_expectation": "y"}]
    errs = validate_json_schema(bad_bp, BLUEPRINT_SCHEMA_V3)
    assert any("enum" in e for e in errs)

    bad_item = _sample_valid_item()
    del bad_item["answer"]
    item_errs = validate_json_schema(bad_item, ITEM_SCHEMA)
    assert any("answer" in e for e in item_errs)


def test_call_lm_json_prefers_no_cli_schema_and_falls_back_on_invalid_json() -> None:
    from schemas import call_lm_json

    valid_bp = _sample_valid_blueprint_v3()
    seen_schemas: list[dict[str, Any] | None] = []

    class FakeHappyLM:
        def __call__(self, prompt: str, json_schema: dict[str, Any] | None = None) -> str:
            seen_schemas.append(json_schema)
            return json.dumps(valid_bp, ensure_ascii=False)

    raw, parsed, errs = call_lm_json(FakeHappyLM(), "p1", BLUEPRINT_SCHEMA_V3)
    assert errs == []
    assert parsed == valid_bp
    assert seen_schemas == [None]

    # Failure on first attempt triggers exactly 1 fallback with json_schema=schema
    fallback_schemas: list[dict[str, Any] | None] = []

    class FakeFallbackLM:
        def __call__(self, prompt: str, json_schema: dict[str, Any] | None = None) -> str:
            fallback_schemas.append(json_schema)
            if json_schema is None:
                return '{"z_core_slots": []}'  # invalid: missing required keys & minItems
            return json.dumps(valid_bp, ensure_ascii=False)

    raw2, parsed2, errs2 = call_lm_json(FakeFallbackLM(), "p1", BLUEPRINT_SCHEMA_V3)
    assert errs2 == []
    assert parsed2 == valid_bp
    assert len(fallback_schemas) == 2
    assert fallback_schemas[0] is None
    assert fallback_schemas[1] == BLUEPRINT_SCHEMA_V3


def test_stage2_prompt_uses_compact_blueprint_and_static_prefix() -> None:
    _, val_tasks = build_topic_disjoint_splits(include_mocks=True, tasks_per_standard=1)
    t_a = val_tasks[0]
    t_b = BatchTask(**{**t_a.__dict__, "points": 2.0 if t_a.points != 2.0 else 3.0})
    bp = _sample_valid_blueprint_v3()

    p_a = build_stage2_prompt(SEED_CANDIDATE, t_a, bp)
    p_b = build_stage2_prompt(SEED_CANDIDATE, t_b, bp)

    # Compact JSON (no indent=2 whitespace inside blueprint)
    assert '"z_core_slots":[{' in p_a
    # Static prefix before '---' must be 100% identical regardless of task.points
    prefix_a = p_a.split("---", 1)[0]
    prefix_b = p_b.split("---", 1)[0]
    assert prefix_a == prefix_b


def test_evaluator_stage1_and_stage2_use_local_schema_first() -> None:
    from evaluator import make_gepa_evaluator

    _, val_tasks = build_topic_disjoint_splits(include_mocks=True, tasks_per_standard=1)
    task = val_tasks[0]
    bp = _sample_valid_blueprint_v3()
    item = _sample_valid_item()

    gen_schemas: list[dict[str, Any] | None] = []

    class FakeGenLM:
        model = "fake-gen"
        agent = "barelm"

        def __call__(self, prompt: str, json_schema: dict[str, Any] | None = None) -> str:
            gen_schemas.append(json_schema)
            if len(gen_schemas) == 1:
                return json.dumps(bp, ensure_ascii=False)
            return json.dumps(item, ensure_ascii=False)

    class FakeSolverLM:
        model = "fake-solver"
        agent = "barelm"

        def __call__(self, prompt: str, json_schema: dict[str, Any] | None = None) -> str:
            if "문항 A" in prompt and "문항 B" in prompt:
                return json.dumps(
                    {
                        "rationale": "A가 추론 깊이가 높음",
                        "reasoning_depth_winner": "A",
                        "novelty_winner": "A",
                        "overall_winner": "A",
                    },
                    ensure_ascii=False,
                )
            return json.dumps(
                {
                    "step_by_step_reasoning": "ㄱ 참, ㄴ 참, ㄷ 거짓 -> ③",
                    "bogi_verification": {
                        "ㄱ": {"reasoning": "이온 결합", "is_true": True},
                        "ㄴ": {"reasoning": "공유 결합", "is_true": True},
                        "ㄷ": {"reasoning": "이온 결합 수용액 전도성 있음", "is_true": False},
                    },
                    "solved_truth": {"ㄱ": True, "ㄴ": True, "ㄷ": False},
                    "solved_answer": "③",
                    "ambiguous_or_multi_answer": False,
                    "requires_single_subject_formula": False,
                    "diagnostic_summary": "정상 유일 정답",
                },
                ensure_ascii=False,
            )

    class FakeJudgeLM:
        model = "fake-judge"
        agent = "barelm"

        def __call__(self, prompt: str, json_schema: dict[str, Any] | None = None) -> str:
            if "문항 A" in prompt and "문항 B" in prompt:
                return json.dumps(
                    {
                        "rationale": "A가 추론 깊이가 높음",
                        "reasoning_depth_winner": "A",
                        "novelty_winner": "A",
                        "overall_winner": "A",
                    },
                    ensure_ascii=False,
                )
            return json.dumps(
                {
                    d: {"rationale": "ok", "pass": True}
                    for d in (
                        "curriculum_alignment",
                        "boundary_compliance",
                        "scientific_rigor",
                        "z_core_reasoning_depth",
                        "distractor_and_bogi_quality",
                        "archetype_and_visual_fidelity",
                        "kice_novelty_and_style",
                    )
                }
                | {"z_core_fix_instruction": "", "item_realization_fix_instruction": ""},
                ensure_ascii=False,
            )

    evaluator = make_gepa_evaluator(FakeGenLM(), FakeSolverLM(), FakeJudgeLM(), use_v3=True)
    score, _ = evaluator(SEED_CANDIDATE, task)
    assert score > 0.0
    assert gen_schemas == [None, None]


def test_blind_solver_uses_local_schema_first_with_explicit_contract() -> None:
    from judges import run_blind_solver

    _, val_tasks = build_topic_disjoint_splits(include_mocks=True, tasks_per_standard=1)
    task = val_tasks[0]
    item = _sample_valid_item()
    seen: list[tuple[str, Any]] = []

    class FakeSolver:
        def __call__(self, prompt: str, json_schema: dict[str, Any] | None = None) -> str:
            seen.append((prompt, json_schema))
            return json.dumps(
                {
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
                    "diagnostic_summary": "정상",
                },
                ensure_ascii=False,
            )

    res = run_blind_solver(item, FakeSolver(), task=task)
    assert res["parse_ok"] is True
    assert len(seen) == 1
    assert seen[0][1] is None
    assert '"bogi_verification"' in seen[0][0]
    assert '"solved_answer"' in seen[0][0]


def test_rubric_judge_uses_local_schema_first_with_explicit_contract() -> None:
    from judges import ALL_JUDGE_DIMS, run_rubric_judge

    _, val_tasks = build_topic_disjoint_splits(include_mocks=True, tasks_per_standard=1)
    task = val_tasks[0]
    item = _sample_valid_item()
    solver_res = {
        "solved_answer": "③",
        "solved_truth": {"ㄱ": True, "ㄴ": True, "ㄷ": False},
        "step_by_step_reasoning": "풀이",
        "diagnostic_summary": "정상",
    }
    seen: list[tuple[str, Any]] = []

    class FakeJudge:
        def __call__(self, prompt: str, json_schema: dict[str, Any] | None = None) -> str:
            seen.append((prompt, json_schema))
            return json.dumps(
                {d: {"rationale": "ok", "pass": True} for d in ALL_JUDGE_DIMS}
                | {"z_core_fix_instruction": "", "item_realization_fix_instruction": ""},
                ensure_ascii=False,
            )

    res = run_rubric_judge(item, task, None, solver_res, FakeJudge(), context_blind=True)
    assert res["judge_parse_ok"] is True
    assert len(seen) == 1
    assert seen[0][1] is None
    assert '"curriculum_alignment"' in seen[0][0]
    assert '"z_core_fix_instruction"' in seen[0][0]


def test_two_way_bpc_uses_local_schema_first_with_explicit_contract() -> None:
    from judges import run_two_way_bpc

    _, val_tasks = build_topic_disjoint_splits(include_mocks=True, tasks_per_standard=1)
    task = val_tasks[0]
    item = _sample_valid_item()
    seen: list[tuple[str, Any]] = []

    class FakeBpcLM:
        def __call__(self, prompt: str, json_schema: dict[str, Any] | None = None) -> str:
            seen.append((prompt, json_schema))
            return json.dumps(
                {
                    "rationale": "비교 완료",
                    "reasoning_depth_winner": "A",
                    "novelty_winner": "A",
                    "overall_winner": "A",
                },
                ensure_ascii=False,
            )

    res = run_two_way_bpc(item, task, FakeBpcLM())
    assert res["bpc_ran"] is True
    assert len(seen) == 2
    assert all(s[1] is None for s in seen)
    assert '"overall_winner"' in seen[0][0]


def test_to_audit_context_role_scoped_replaces_kice_refs_and_preserves_bounds() -> None:
    from anchor_extractor import DEFAULT_CACHE_PATH, load_anchor_cache

    _, val_tasks = build_topic_disjoint_splits(
        include_mocks=True, tasks_per_standard=1, use_similarity_anchors=True
    )
    task = val_tasks[0]
    cache = load_anchor_cache(DEFAULT_CACHE_PATH)
    anchors = (task.metadata or {}).get("anchors") or []
    anchor_z = [cache[a["item_id"]] for a in anchors if isinstance(a, dict) and a.get("item_id") in cache]
    assert len(anchor_z) >= 2

    full_ctx = task.to_audit_context()
    compact_ctx = task.to_audit_context(anchor_z_past=anchor_z)

    assert len(compact_ctx) < len(full_ctx)
    # Audit boundary lists MUST be 100% preserved
    for bound in task.forbidden_depth[:6]:
        assert bound in compact_ctx
    for prop in task.core_propositions[:8]:
        assert prop in compact_ctx
    # Raw past-exam full snippets replaced by anchor summary when covered
    assert "[기출 참고 1" not in compact_ctx
    assert "[원자료 A 설계 원칙]" not in compact_ctx

