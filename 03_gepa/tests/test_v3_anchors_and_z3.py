"""Tests for Task 2 (Train 4 / Val 4 similarity anchors + Stage 0 cache) and Task 3 (3-axis Z + hard_gate)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from anchor_extractor import build_or_update_anchor_cache, collect_batch_anchors, main as extractor_main  # noqa: E402
from data_loader import (  # noqa: E402
    build_topic_disjoint_splits,
    select_similarity_anchors,
)
from hard_gate import CURRICULUM_TERM_WHITELIST, run_hard_gate, validate_blueprint  # noqa: E402
from prompts import DEFAULT_GOLDEN_RULES_PROMPT, SEED_CANDIDATE, build_stage1_prompt, build_stage2_prompt  # noqa: E402
from schemas import BLUEPRINT_SCHEMA_V3  # noqa: E402


class MockAnchorLM:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, prompt: str, json_schema=None) -> str:
        self.calls.append(prompt)
        return json.dumps(
            {
                "z_core_past": {
                    "core_proposition": "핵심 명제",
                    "reasoning_skeleton": "단서 결합 → 역추론",
                    "masking_pattern": "빈칸 셀 ⓐ",
                    "trap_logic": "단위 혼동",
                },
                "z_nuisance_past": {
                    "surface_materials": ["구리선", "수조"],
                    "table_headers": ["실험 번호"],
                    "apparatus_names": ["전류계"],
                    "context_setting": "실험실 탐구",
                },
            },
            ensure_ascii=False,
        )


def test_train4_val4_split_with_similarity_anchors() -> None:
    train_tasks, val_tasks = build_topic_disjoint_splits(
        tasks_per_standard=1,
        use_similarity_anchors=True,
    )
    assert len(train_tasks) == 4
    assert len(val_tasks) == 4
    assert {t.standard_id for t in train_tasks}.isdisjoint({t.standard_id for t in val_tasks})
    for t in train_tasks + val_tasks:
        anchors = t.metadata.get("anchors") or []
        assert len(anchors) == 3
        slots = [a["slot"] for a in anchors]
        assert slots == ["main", "main", "sub"]
        assert len(t.reference_kice_snippets) == 3


def test_similarity_anchor_3tier_fallback_and_points_agnostic() -> None:
    std_idx = {
        "S1": {"domain_name": "D1", "subject": "통합과학1"},
        "S2": {"domain_name": "D1", "subject": "통합과학1"},
        "S3": {"domain_name": "D2", "subject": "통합과학2"},
    }
    # S1 has 1 kice item (low points) and 0 mocks; S2 is in same domain D1
    kice_items = [
        {
            "item_id": "k_s1_first",
            "source": "kice2028_37",
            "standard_ids": ["S1"],
            "snippet": "k_s1_first",
            "signature": ("NONE", True, False, True, False),
            "raw_item": {"score": 2.0},
        },
        {
            "item_id": "k_s2_domain",
            "source": "kice2028_37",
            "standard_ids": ["S2"],
            "snippet": "k_s2_domain",
            "signature": ("MEDIUM", False, False, True, True),
            "raw_item": {"score": 3.0},
        },
        {
            "item_id": "k_s3_other",
            "source": "kice2028_37",
            "standard_ids": ["S3"],
            "snippet": "k_s3_other",
            "signature": ("LOW", False, False, False, True),
            "raw_item": {"score": 3.0},
        },
    ]
    mock_items = [
        {
            "item_id": "m_s1_same_sig",
            "source": "mocks2022_250",
            "standard_ids": ["S1"],
            "snippet": "m_s1_same_sig",
            "signature": ("NONE", True, False, True, False),
            "raw_item": {"score": 3.0},
        },
        {
            "item_id": "m_s1_orthog",
            "source": "mocks2022_250",
            "standard_ids": ["S1"],
            "snippet": "m_s1_orthog",
            "signature": ("LOW", False, True, False, True),
            "raw_item": {"score": 2.0},
        },
    ]

    # S1: main[0]=k_s1_first (Tier 1), main[1]=m_s1_same_sig or m_s1_orthog (Tier 2),
    # sub[0]=remaining mock (Tier sub)
    selected = select_similarity_anchors("S1", std_idx, kice_items, mock_items)
    assert len(selected) == 3
    assert selected[0]["item_id"] == "k_s1_first"
    assert selected[0]["slot"] == "main"
    assert selected[1]["slot"] == "main"
    assert selected[1]["source"] == "mocks2022_250"
    assert selected[2]["slot"] == "sub"

    # Case where S1 has 0 mocks -> Tier 3 domain fallback picks k_s2_domain
    selected_tier3 = select_similarity_anchors("S1", std_idx, kice_items, [])
    assert [s["item_id"] for s in selected_tier3] == ["k_s1_first", "k_s2_domain"]

    # Sub orthogonality: when main has k_s1_first (NONE, table=True, dlg=False, bogi=True, fig=False)
    # and k_s2_domain, sub picks m_s1_orthog over m_s1_same_sig
    kice_two = [kice_items[0], {"item_id": "k_s1_second", "source": "kice2028_37", "standard_ids": ["S1"], "snippet": "s2", "signature": ("NONE", True, False, True, False), "raw_item": {"score": 2.0}}]
    selected_orth = select_similarity_anchors("S1", std_idx, kice_two, mock_items)
    assert selected_orth[2]["item_id"] == "m_s1_orthog"


def test_anchor_cache_incremental_and_batch_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache_path = tmp_path / "anchor_z_cache.json"
    lm = MockAnchorLM()
    anchors = [
        {"item_id": "a1", "source": "kice2028_37", "standard_ids": ["10통과1-01-02"], "snippet": "문항1"},
        {"item_id": "a2", "source": "mocks2022_250", "standard_ids": ["10통과1-01-02"], "snippet": "문항2"},
    ]

    cache1 = build_or_update_anchor_cache(anchors, cache_path=cache_path, lm=lm)
    assert len(lm.calls) == 2
    assert set(cache1.keys()) == {"a1", "a2"}
    assert cache_path.exists()

    # Second run hits cache: 0 LLM calls
    lm2 = MockAnchorLM()
    cache2 = build_or_update_anchor_cache(anchors, cache_path=cache_path, lm=lm2)
    assert len(lm2.calls) == 0
    assert set(cache2.keys()) == {"a1", "a2"}

    # CLI --batch-only test with monkeypatched AgyCLIModel
    mock_cli = MockAnchorLM()
    monkeypatch.setattr("anchor_extractor.AgyCLIModel", lambda model=None: mock_cli)
    out_cli = tmp_path / "cli_cache.json"
    rc = extractor_main(["--batch-only", "--out", str(out_cli), "--tasks-per-standard", "1"])
    assert rc == 0
    assert out_cli.exists()
    data = json.loads(out_cli.read_text(encoding="utf-8"))
    # Train 4 + Val 4 -> at most 24 unique anchors (much fewer than 287)
    assert 8 <= len(data) <= 24
    assert len(mock_cli.calls) == len(data)


def _sample_v3_blueprint() -> dict:
    return {
        "z_core_slots": [
            {
                "concept_id": "10통과1-02-05.a",
                "core_proposition": "규산염 사면체 공유 산소 수와 결합 구조",
                "masking_design": "광물 A~C와 특징 ㉠·㉡을 순서 없이 배치하고 '?' 결측",
                "reasoning_path": "단위체 비율과 공유 산소 수 교차 추론",
                "trap_logic": "단사슬과 복사슬 공유 산소 비율 혼동",
                "ablation_expectation": "제거 시 A/B 구분 불가",
            },
            {
                "concept_id": "10통과1-02-05.b",
                "core_proposition": "단백질 펩타이드 결합과 DNA 염기 상보성",
                "masking_design": "ⓐ를 미지 값으로 마스킹",
                "reasoning_path": "염기 비율 상보성으로 ⓐ 유일 결정",
                "trap_logic": "아미노산 종류 수와 염기 종류 수 혼동",
                "ablation_expectation": "제거 시 ㄷ 진술 판별 불가",
            },
        ],
        "z_new_slots": [
            {
                "mutation_type": "constraint_addition",
                "novel_delta": "공유 산소 비율 합계 제약 조건 추가",
                "linked_bogi": "ㄴ",
                "ablation_expectation": "제거 시 기출 단순 패러프레이징으로 회귀",
            }
        ],
        "z_nuisance": {
            "context_framing": "행성 지각 시료와 극한 생물체 분자 분석",
            "presentation_format": "부분 결측 O/X 매트릭스",
            "style_and_tone": "평가원 건조체",
        },
        "unknown_symbols_plan": [
            {"symbol": "㉠", "hidden_meaning": "단위체 수", "used_in_bogi": "ㄱ"},
            {"symbol": "ⓐ", "hidden_meaning": "O", "used_in_bogi": "ㄷ"},
        ],
        "numerical_verification": "유일 결정성 검산 완료",
    }


def test_v3_blueprint_schema_and_stage2_information_bottleneck() -> None:
    assert "z_new_slots" in BLUEPRINT_SCHEMA_V3["required"]
    bp = _sample_v3_blueprint()
    ok, errs, _ = validate_blueprint(json.dumps(bp, ensure_ascii=False), require_z_new=True)
    assert ok, f"Unexpected errors: {errs}"

    bad_bp = dict(bp)
    bad_bp.pop("z_new_slots")
    ok2, errs2, _ = validate_blueprint(json.dumps(bad_bp, ensure_ascii=False), require_z_new=True)
    assert not ok2
    assert any("STAGE1_ZNEW_MISSING" in e for e in errs2)

    bad_mut = json.loads(json.dumps(bp))
    bad_mut["z_new_slots"][0]["mutation_type"] = "invalid_type"
    ok3, errs3, _ = validate_blueprint(json.dumps(bad_mut, ensure_ascii=False), require_z_new=True)
    assert not ok3
    assert any("STAGE1_ZNEW_MUTATION_INVALID" in e for e in errs3)

    # Stage 2 physical information bottleneck: NO ablation_expectation, NO explanation, NO past snippets
    train_tasks, _ = build_topic_disjoint_splits(tasks_per_standard=1, use_similarity_anchors=True)
    t = train_tasks[0]
    p2 = build_stage2_prompt(SEED_CANDIDATE, t, bp)
    assert "ablation_expectation" not in p2
    if t.explanation:
        assert t.explanation not in p2
    for snip in t.reference_kice_snippets:
        assert snip[:40] not in p2
    assert str(t.points) in p2
    assert t.quant_ceiling in p2


def test_hard_gate_nuisance_whitelist_and_v3_cuts() -> None:
    _, val_tasks = build_topic_disjoint_splits(tasks_per_standard=1, use_similarity_anchors=True)
    ox_task = next(t for t in val_tasks if t.variant_id == "partial_ox_matrix")

    base_item = {
        "stem": "표는 규산염, 단백질, DNA에 대한 특징 ㉠, ㉡을 나타낸 것이다.",
        "material_markdown": "| 물질 | ㉠ | ㉡ |\n|---|---|---|\n| A | O | ? |\n| B | X | ⓐ |",
        "statements": {
            "ㄱ": "㉠은 규산염과 관련된 특징이다.",
            "ㄴ": "㉡은 단백질과 관련된 특징이다.",
            "ㄷ": "ⓐ는 O이다.",
        },
        "statement_truth": {"ㄱ": True, "ㄴ": False, "ㄷ": True},
        "choices": {"①": "ㄱ", "②": "ㄴ", "③": "ㄱ, ㄷ", "④": "ㄴ, ㄷ", "⑤": "ㄱ, ㄴ, ㄷ"},
        "answer": "③",
        "explanation": "단서를 결합하면 ㄱ, ㄷ이 옳다.",
        "targeted_propositions": ["규산염 및 단백질"],
        "points": ox_task.points,
    }
    z_nuisance_past = {
        "surface_materials": ["규산염", "단백질", "DNA", "구리코일"],
        "apparatus_names": ["분광광도계"],
        "table_headers": ["특수시료번호"],
    }
    # Whitelist terms ('규산염', '단백질', 'DNA') must NOT trigger false positive
    assert {"규산염", "단백질", "DNA"}.issubset(CURRICULUM_TERM_WHITELIST)
    ok, errs, _ = run_hard_gate(json.dumps(base_item, ensure_ascii=False), ox_task, z_nuisance_past=z_nuisance_past)
    assert ok, f"Unexpected errors: {errs}"

    # Non-whitelisted surface apparatus '구리코일' MUST trigger Z_NUISANCE_PAST_OVERLAP
    copied = json.loads(json.dumps(base_item))
    copied["stem"] = "표는 구리코일을 이용한 실험에서 물질 A, B의 특징을 나타낸 것이다."
    ok_copy, errs_copy, _ = run_hard_gate(json.dumps(copied, ensure_ascii=False), ox_task, z_nuisance_past=z_nuisance_past)
    assert not ok_copy
    assert any("Z_NUISANCE_PAST_OVERLAP" in e for e in errs_copy)

    # Master-Key & Boilerplate skeleton & length skew checks
    bad_item = json.loads(json.dumps(base_item))
    bad_item["stem"] = "다음은 어떤 학생이 수행한 탐구이다."
    bad_item["explanation"] = "하나만으로 나머지가 자동 결정된다."
    bad_item["statements"]["ㄱ"] = "가" * 140
    ok_bad, errs_bad, _ = run_hard_gate(json.dumps(bad_item, ensure_ascii=False), ox_task)
    assert not ok_bad
    assert any("BOILERPLATE_SKELETON" in e for e in errs_bad)
    assert any("MASTER_KEY_DETECTED" in e for e in errs_bad)
    assert any("CHOICE_LENGTH_SKEW" in e for e in errs_bad)


def test_prompts_v3_hygiene_and_golden_rules_budget() -> None:
    assert len(DEFAULT_GOLDEN_RULES_PROMPT) <= 1000
    assert len(SEED_CANDIDATE["z_core_design_prompt"]) <= 1500
    assert len(SEED_CANDIDATE["item_realization_prompt"]) <= 1400
    joined = SEED_CANDIDATE["z_core_design_prompt"] + SEED_CANDIDATE["item_realization_prompt"]
    for forbidden in ("kice2028_37", "mocks2022_250", "10통과1-", "10통과2-", "arXiv", "GEPA"):
        assert forbidden not in joined

