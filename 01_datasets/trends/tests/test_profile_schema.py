"""Schema and grounding validator tests for Stage 2 qualitative synthesis."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from synthesize_profiles import (  # noqa: E402
    validate_cluster_labels,
    validate_profile_qualitative,
)


def _sample_valid_qualitative() -> dict:
    return {
        "material_format_patterns": {
            "recurring_combos": [
                {"pattern": "다축 꺾은선 그래프 + 탐구 과정", "evidence_ids": ["kice-2028-sample-06"]}
            ],
            "external_quantities_or_contexts": [
                {
                    "quantity_or_context": "상대 습도·기압 시계열",
                    "role": "빅데이터 전처리·경향 판독 소재",
                    "evidence_ids": ["kice-2028-sample-06"],
                }
            ],
            "summary": "기상 시계열 다축 그래프와 탐구 과정 결합이 핵심이다.",
        },
        "discrimination_and_masking": {
            "high_difficulty_mechanisms": [
                {"mechanism": "다중 세로축 계열 매칭 및 구간 변화량 비교", "evidence_ids": ["kice-2028-sample-06"]}
            ],
            "kice_vs_mock_contrast": "평가원은 다축 그래프 결합 해석 비중이 높다.",
            "summary": "자료 통합 해석으로 변별한다.",
        },
        "choice_and_statement_architecture": {
            "gnd_or_students": {
                "flexible_slot_roles": {
                    "giyeok_pool": ["데이터 전처리 목적 확인", "단일 시점 값 판독"],
                    "nieun_pool": ["구간별 변화량 대소 비교", "계열 매칭"],
                    "digeut_pool": ["두 변인 간 상관 경향 판독", "기준값 초과 빈도 비교"],
                },
                "typical_progressions": ["개념/전처리 → 수치 판독 → 변인 관계 추론"],
                "evidence_ids": ["kice-2028-sample-06"],
            },
            "single_5choice": None,
        },
        "curriculum_gap_and_boundaries": {
            "proposition_coverage": [
                {
                    "proposition": "기상 관측 데이터를 축적·분석하여 경향을 파악한다.",
                    "status": "tested",
                    "evidence_ids": ["kice-2028-sample-06"],
                },
                {
                    "proposition": "유전체 분석·신약 개발 분야 빅데이터 활용",
                    "status": "untested_gap",
                    "evidence_ids": [],
                },
            ],
            "forbidden_depth_proximity": "상관계수·표준편차 계산 없이 시각적 경향 판독에 머물러 안전하다.",
            "do_not_generate_guardrails": [
                "상관계수·표준편차·회귀식 등 고급 통계량 계산 출제 금지",
                "마이크로컨트롤러 회로 배선·코딩 문법 오류 판별 출제 금지",
            ],
        },
        "distractor_mechanisms": [
            {
                "pattern": "축 오독 유도",
                "example_summary": "오른쪽 보조축 눈금을 왼쪽 주축 기준으로 읽게 함",
                "evidence_ids": ["kice-2028-sample-06"],
            }
        ],
        "cross_standard_roles": {
            "co_primary_fusion": None,
            "secondary_borrowing": None,
        },
        "generation_headroom": {
            "mode": "conservative",
            "untested_angles": [
                {
                    "angle": "신약 개발/유전체 공공데이터 표·그래프 교차 판독",
                    "target_cluster_id": "CA_04",
                    "rationale": "미출제 핵심 명제이면서 CA_04 원형과 정합",
                }
            ],
            "compatible_borrow_clusters": ["CA_04", "CA_13"],
            "incompatible_clusters": [
                {"cluster_id": "CA_14", "reason": "3-hop 연립 방정식 계산은 quant_ceiling 초과"}
            ],
        },
        "blueprint_sampling_hints": {
            "patterns": ["data_trend"],
            "hops": [2],
            "puzzle_tiers": ["L0_공개", "L1_단일은닉"],
            "preferred_clusters": ["CA_04"],
            "compatible_borrow_clusters": ["CA_13"],
        },
        "blueprint_prompt_card": (
            "10통과2-03-02는 다계열·다축 시계열 그래프와 탐구 과정을 결합해 "
            "데이터 전처리 목적(ㄱ), 구간 변화량 비교(ㄴ), 두 계열 경향 판독(ㄷ)을 묻는다. "
            "상관계수·표준편차 계산이나 코딩 문법 판별은 절대 출제하지 않는다."
        ),
    }


def test_validate_profile_qualitative_passes_valid() -> None:
    sample = _sample_valid_qualitative()
    out = validate_profile_qualitative(
        sample,
        primary_item_ids=["kice-2028-sample-06"],
        secondary_item_ids=[],
        valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
        headroom_mode="conservative",
        has_single_5choice=False,
        has_gnd_or_students=True,
    )
    assert out["generation_headroom"]["mode"] == "conservative"
    assert out["choice_and_statement_architecture"]["single_5choice"] is None


def test_single_5choice_null_and_populated_enforcement() -> None:
    # 1. When has_single_5choice=False, non-null single_5choice MUST be rejected
    sample = _sample_valid_qualitative()
    sample["choice_and_statement_architecture"]["single_5choice"] = {
        "question_structures": [{"structure": "표 매칭 조합 고르기", "evidence_ids": ["kice-2028-sample-06"]}],
        "summary": "매칭형",
    }
    with pytest.raises(ValueError, match="MUST be null"):
        validate_profile_qualitative(
            sample,
            primary_item_ids=["kice-2028-sample-06"],
            secondary_item_ids=[],
            valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
            has_single_5choice=False,
        )

    # 2. When has_single_5choice=True, populated single_5choice passes and null fails
    out = validate_profile_qualitative(
        sample,
        primary_item_ids=["kice-2028-sample-06"],
        secondary_item_ids=[],
        valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
        has_single_5choice=True,
    )
    assert out["choice_and_statement_architecture"]["single_5choice"]["summary"] == "매칭형"

    sample_null = _sample_valid_qualitative()
    with pytest.raises(ValueError, match="must be populated"):
        validate_profile_qualitative(
            sample_null,
            primary_item_ids=["kice-2028-sample-06"],
            secondary_item_ids=[],
            valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
            has_single_5choice=True,
        )


def test_validate_profile_rejects_hallucinated_item_id() -> None:
    sample = _sample_valid_qualitative()
    sample["distractor_mechanisms"][0]["evidence_ids"] = ["kice-2028-sample-99"]
    with pytest.raises(ValueError, match="Hallucinated/disallowed evidence_ids"):
        validate_profile_qualitative(
            sample,
            primary_item_ids=["kice-2028-sample-06"],
            secondary_item_ids=[],
            valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
        )


def test_validate_profile_rejects_invalid_cluster_id() -> None:
    sample = _sample_valid_qualitative()
    sample["generation_headroom"]["compatible_borrow_clusters"] = ["CA_99"]
    with pytest.raises(ValueError, match="Invalid cluster_ids"):
        validate_profile_qualitative(
            sample,
            primary_item_ids=["kice-2028-sample-06"],
            secondary_item_ids=[],
            valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
        )


def test_zero_primary_standard_cannot_claim_tested_status() -> None:
    sample = copy.deepcopy(_sample_valid_qualitative())
    sample["material_format_patterns"]["recurring_combos"][0]["evidence_ids"] = []
    sample["material_format_patterns"]["external_quantities_or_contexts"][0]["evidence_ids"] = []
    sample["discrimination_and_masking"]["high_difficulty_mechanisms"][0]["evidence_ids"] = []
    sample["choice_and_statement_architecture"]["gnd_or_students"]["evidence_ids"] = []
    sample["distractor_mechanisms"][0]["evidence_ids"] = []
    sample["curriculum_gap_and_boundaries"]["proposition_coverage"][0]["evidence_ids"] = []
    sample["cross_standard_roles"]["secondary_borrowing"] = {
        "borrowing_roles": [
            {
                "host_primary_standard": "10통과2-03-04",
                "role": "인공지능 윤리·편향성 배경 소재로 차용",
                "evidence_ids": ["mock-2026-09-g2-20"],
            }
        ],
        "summary": "타 단원 배경 소재로 1건 차용됨.",
    }
    # Still marked "tested" despite 0 primary items -> must fail
    with pytest.raises(ValueError, match="Zero-primary standard cannot mark"):
        validate_profile_qualitative(
            sample,
            primary_item_ids=[],
            secondary_item_ids=["mock-2026-09-g2-20"],
            valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
        )

    # Changing to partial_or_secondary passes
    sample["curriculum_gap_and_boundaries"]["proposition_coverage"][0]["status"] = "partial_or_secondary"
    sample["curriculum_gap_and_boundaries"]["proposition_coverage"][0]["evidence_ids"] = [
        "mock-2026-09-g2-20"
    ]
    out = validate_profile_qualitative(
        sample,
        primary_item_ids=[],
        secondary_item_ids=["mock-2026-09-g2-20"],
        valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
    )
    assert out["curriculum_gap_and_boundaries"]["proposition_coverage"][0]["status"] == "partial_or_secondary"


def test_secondary_isolation_blocks_leak_into_core_axes_and_tested_status() -> None:
    sample = copy.deepcopy(_sample_valid_qualitative())
    sample["cross_standard_roles"]["secondary_borrowing"] = {
        "borrowing_roles": [
            {
                "host_primary_standard": "10통과1-02-03",
                "role": "선지 1개 보조 개념",
                "evidence_ids": ["mock-2026-09-g2-20"],
            }
        ],
        "summary": "타 단원 문항에서 보조 개념으로 차용됨.",
    }
    # 1. Clean isolation passes
    out = validate_profile_qualitative(
        sample,
        primary_item_ids=["kice-2028-sample-06"],
        secondary_item_ids=["mock-2026-09-g2-20"],
        valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
        fused_primary_item_ids=[],
        has_co_primary_fusion=False,
        has_secondary_borrowing=True,
    )
    assert out["cross_standard_roles"]["secondary_borrowing"] is not None

    # 2. Leaking secondary ID into a core primary trend axis MUST fail
    leaked_core = copy.deepcopy(sample)
    leaked_core["material_format_patterns"]["recurring_combos"][0]["evidence_ids"].append(
        "mock-2026-09-g2-20"
    )
    with pytest.raises(ValueError, match="Secondary-only item IDs leaked into core primary trend axes"):
        validate_profile_qualitative(
            leaked_core,
            primary_item_ids=["kice-2028-sample-06"],
            secondary_item_ids=["mock-2026-09-g2-20"],
            valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
            fused_primary_item_ids=[],
        )

    # 3. Citing secondary-only ID under proposition_coverage status='tested' MUST fail
    leaked_tested = copy.deepcopy(sample)
    leaked_tested["curriculum_gap_and_boundaries"]["proposition_coverage"][0]["evidence_ids"].append(
        "mock-2026-09-g2-20"
    )
    with pytest.raises(ValueError, match="status='tested' cannot cite secondary-only"):
        validate_profile_qualitative(
            leaked_tested,
            primary_item_ids=["kice-2028-sample-06"],
            secondary_item_ids=["mock-2026-09-g2-20"],
            valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
            fused_primary_item_ids=[],
        )


def test_cross_standard_roles_null_and_populated_enforcement() -> None:
    sample = copy.deepcopy(_sample_valid_qualitative())
    # Non-null co_primary_fusion when fused_primary_item_ids is empty MUST fail
    sample["cross_standard_roles"]["co_primary_fusion"] = {
        "fusion_patterns": [
            {
                "partner_standard": "10통과1-02-02",
                "mechanism": "융합 사례",
                "evidence_ids": ["kice-2028-sample-06"],
            }
        ],
        "summary": "융합 요약",
    }
    with pytest.raises(ValueError, match="co_primary_fusion MUST be null"):
        validate_profile_qualitative(
            sample,
            primary_item_ids=["kice-2028-sample-06"],
            secondary_item_ids=[],
            valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
            fused_primary_item_ids=[],
            has_co_primary_fusion=False,
        )

    # Populated co_primary_fusion passes when ID is actually in fused_primary_item_ids
    out = validate_profile_qualitative(
        sample,
        primary_item_ids=["kice-2028-sample-06"],
        secondary_item_ids=[],
        valid_cluster_ids=["CA_04", "CA_13", "CA_14"],
        fused_primary_item_ids=["kice-2028-sample-06"],
        has_co_primary_fusion=True,
    )
    assert out["cross_standard_roles"]["co_primary_fusion"]["summary"] == "융합 요약"


def test_validate_cluster_labels() -> None:
    valid = {
        "clusters": {
            "CA_01": {
                "label_ko": "공간모형 2-hop 다중은닉형",
                "borrowing_notes": {"fits_when": "비교 대상 다수", "avoid_when": "순수 텍스트 단원"},
            }
        }
    }
    assert validate_cluster_labels(valid, ["CA_01"]) == valid
    with pytest.raises(ValueError, match="Cluster IDs mismatch"):
        validate_cluster_labels(valid, ["CA_01", "CA_02"])
