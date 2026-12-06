"""Data loader for Phase 2 Lean GEPA Pipeline (Round 2: 5 Archetypes + Verbalized Visuals).

Loads enriched 2022 curriculum standards (`standards_enriched.json`) and
250+37 past items (`v2_2_kice_2028_samples.json` + `v2_3_mocks_2022.json`) to
construct topic-disjoint train/val task bundles with:
  - Axis 1: 5 empirical Presentation Archetypes mined from 52 past items
  - Axis 2: Complexity-adaptive Graph/Diagram-to-Text protocol (MLR 10 docs:
            Lundgard 4-Level + DePlot + DIAGRAM Center Poet no-spoiler rules)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(r"C:\Data")
STANDARDS_PATH = WORKSPACE_ROOT / "02_curriculum" / "standards" / "standards_enriched.json"
PILOT_SAMPLES_PATH = WORKSPACE_ROOT / "01_datasets" / "kice2028_37" / "processed" / "json" / "v2_2_kice_2028_samples.json"
MOCKS_2022_PATH = WORKSPACE_ROOT / "01_datasets" / "mocks2022_250" / "processed" / "json" / "v2_3_mocks_2022.json"

# Topic-disjoint split (no standard shared between train and val)
DEFAULT_TRAIN_STANDARDS = [
    "10통과1-01-02",  # 통합과학1 · 과학의 기초 (기본량과 단위)
    "10통과2-02-02",  # 통합과학2 · 환경과 에너지 (생태계 평형과 환경 변화)
]

DEFAULT_VAL_STANDARDS = [
    "10통과1-02-05",  # 통합과학1 · 물질과 규칙성 (규산염 광물, 단백질·핵산 기본 단위체)
    "10통과2-01-02",  # 통합과학2 · 변화와 다양성 (변이, 자연선택, 진화와 생물다양성)
]

# Axis 1: 5 empirical Presentation Archetypes mined from 52 past items (250+37)
ARCHETYPES: dict[str, dict[str, Any]] = {
    "partial_ox_matrix": {
        "variant_id": "partial_ox_matrix",
        "material_type": "부분 결측 O/X 특징 매트릭스 (대상·특징 순서 없이 + '?' 결측 셀 포함)",
        "archetype_guide": (
            "기출 패턴(mock-2025-06-g1-17, mock-2026-06-g1-23): 대상 A~C뿐만 아니라 특징 ㉠·㉡도 "
            "순서 없이 제시하고, 표 일부 셀을 '?' 또는 'ⓐ'로 비워 교차 추론해야만 각 대상을 특정할 수 있게 설계하라. "
            "교과서 정의 문장이나 핵심 용어를 그대로 나열하는 단순 짝짓기 표는 금지."
        ),
        "visual_complexity": "none",
        "difficulty_target": "중상 (2.5점, 교차 추론 및 부분 정보 복원)",
        "points": 2.5,
    },
    "constraint_puzzle": {
        "variant_id": "constraint_puzzle",
        "material_type": "수량·조건 제약 역추론 표 (일부 조건·셀 의도적 생략)",
        "archetype_guide": (
            "기출 패턴(kice-2028-sample-19, kice-2028-sample-24, mock-2025-06-g1-18): "
            "부품 수량 제약이나 실험 조건 일부를 의도적으로 생략해, 제시된 2개 이상의 단서를 결합해야만 "
            "미지수나 최대/최소 조건을 역추론할 수 있게 설계하라. 모든 미지 기호는 반드시 <보기> 풀이에 사용되어야 한다."
        ),
        "visual_complexity": "none",
        "difficulty_target": "중상 (2.5점, 수량·조건 제약 다단계 역추론)",
        "points": 2.5,
    },
    "cross_unit_fusion": {
        "variant_id": "cross_unit_fusion",
        "material_type": "인접 단원·실생활 융합 자료 (예: 환경 변화×자연선택, 진단법×생체분자)",
        "archetype_guide": (
            "기출 패턴(kice-2028-sample-04, mock-2026-09-g2-23, mock-2026-09-g2-22): "
            "단일 교과서 예제에서 벗어나 통합과학 내 인접 개념(예: 엘니뇨×자연선택, PCR/신속항원×핵산/단백질, "
            "발전 효율×단위 접두어)을 하나의 자연스러운 탐구/사례로 엮어 출제하라."
        ),
        "visual_complexity": "medium",
        "difficulty_target": "중상 (2.5점, 개념 융합 및 조건 적용)",
        "points": 2.5,
    },
    "verbalized_visual": {
        "variant_id": "verbalized_visual",
        "material_type": "복잡도별 텍스트 도식·그래프 묘사 ([도식 묘사] + 선형화 수치 표)",
        "archetype_guide": (
            "MLR 10편(Lundgard 4-Level + DePlot + DIAGRAM Center Poet 무스포일러 원칙) 적용: "
            "실제 그림/그래프 이미지 대신 [도식 묘사] 블록으로 시각 자료를 텍스트화하라.\n"
            "  · Low(구조 모형: 사면체·DNA 가닥): Lundgard L1(구성 요소·연결 위상)만 건조하게 서술(정답 개념어 스포일러 금지).\n"
            "  · Medium(2D 그래프: 세대별 빈도·분포 변화): DePlot 방식으로 축·단위 + 핵심 구간 수치 표로 선형화하되, "
            "L3/L4 추세 해석은 절대 미리 써주지 말라.\n"
            "  · High(복합 실험 장치): W3C/DAISY 2단 구조(전체 배치 요약 + 조건별 변화 표)."
        ),
        "visual_complexity": "medium",
        "difficulty_target": "중 (2.0점, 도식·그래프 텍스트 해석 및 추론)",
        "points": 2.0,
    },
    "unified_realworld_spec": {
        "variant_id": "unified_realworld_spec",
        "material_type": "단일 실생활 기기·시스템 스펙/현상 자료 (복수 물리량·단위 상호작용)",
        "archetype_guide": (
            "기출 패턴(mock-2026-06-g2-06, mock-2026-09-g2-02): 서로 무관한 3가지 상황을 나열하지 말고, "
            "하나의 실생활 시스템(구간 단속, 전기차/전자기기, 탐사선, 측정 실험 등) 안에서 여러 물리량·단위가 "
            "서로 연결·환산되도록 구성하라."
        ),
        "visual_complexity": "low",
        "difficulty_target": "중 (2.0점, 단일 맥락 내 자료 해석 및 단위 추론)",
        "points": 2.0,
    },
}

# Standard-specific curated archetype pairings (2 distinct archetypes per standard)
STANDARD_ARCHETYPE_MAP: dict[str, list[str]] = {
    "10통과1-01-02": ["unified_realworld_spec", "constraint_puzzle"],
    "10통과2-02-02": ["verbalized_visual", "cross_unit_fusion"],
    "10통과1-02-05": ["partial_ox_matrix", "verbalized_visual"],
    "10통과2-01-02": ["verbalized_visual", "cross_unit_fusion"],
}

DEFAULT_FALLBACK_ARCHETYPES = ["partial_ox_matrix", "verbalized_visual"]


@dataclass
class BatchTask:
    task_id: str
    split: str
    standard_id: str
    subject: str
    domain_name: str
    standard_code: str
    standard_text: str
    explanation: str
    core_propositions: list[str]
    allowed_verbs: list[str]
    quant_ceiling: str
    allowed_material_rules: list[str]
    a_design_rules: list[str]
    forbidden_depth: list[str]
    forbidden_single_subject_tools: list[str]
    textbook_exceeds_warnings: list[str]
    reference_kice_snippets: list[str]
    variant_id: str
    material_type: str
    archetype_guide: str
    visual_complexity: str
    difficulty_target: str
    points: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_generation_context(self) -> str:
        """Positive-only context for item generation (avoids negation blindness & pink elephants)."""
        props = "\n".join(f"- {p}" for p in self.core_propositions[:8])
        verbs = ", ".join(self.allowed_verbs[:12])
        mat_rules = "\n".join(f"- {r}" for r in self.allowed_material_rules[:6]) or "- (성취기준 핵심 명제 범위 내에서 설계)"
        a_rules = "\n".join(f"- {r}" for r in self.a_design_rules[:5]) or "- (관찰 사실·수치·기호로 추론 여지 확보)"
        refs = "\n\n".join(
            f"[기출 참고 {i+1} — 출제 장치·추론 깊이 벤치마크용(새 소재로 창작)]\n{s}"
            for i, s in enumerate(self.reference_kice_snippets[:3])
        ) or "(해당 성취기준 기출 예시 없음)"

        return (
            f"[대상 성취기준]\n"
            f"- 코드: {self.standard_code} ({self.subject} / {self.domain_name})\n"
            f"- 성취기준: {self.standard_text}\n"
            f"- 해설: {self.explanation}\n"
            f"- 허용 행동 동사: {verbs}\n\n"
            f"[핵심 명제 (교과서 5종 공통)]\n{props}\n\n"
            f"[허용 출제 범위 및 정량 상한]\n"
            f"* 허용 정량 상한: {self.quant_ceiling}\n"
            f"* 소재별 허용 깊이:\n{mat_rules}\n"
            f"* 원자료 A 설계 원칙:\n{a_rules}\n\n"
            f"[이번 문항 아키타입 및 조건]\n"
            f"- 아키타입: `{self.variant_id}` — {self.material_type}\n"
            f"- 아키타입 설계 지침: {self.archetype_guide}\n"
            f"- 시각 자료 텍스트 묘사 복잡도: `{self.visual_complexity}` "
            f"(이미지 파일 없이 [도식 묘사] 텍스트 또는 Markdown 표만으로 완결)\n"
            f"- 목표 난도 및 배점: {self.difficulty_target} ([{self.points}점])\n\n"
            f"[동일 성취기준 기출 참고 (추론 깊이 대조용)]\n{refs}"
        )

    def to_audit_context(self) -> str:
        """Full context for Layer 3 Judge/Auditor, including scoped boundary blocklists."""
        base = self.to_generation_context()
        forb_depth = "\n".join(f"- {x}" for x in self.forbidden_depth[:6]) or "- (해당 없음)"
        forb_tools = "\n".join(f"- {x}" for x in self.forbidden_single_subject_tools[:6]) or "- (본 성취기준 직결 단과 도구 없음)"
        exceeds = "\n".join(f"- {x}" for x in self.textbook_exceeds_warnings[:5]) or "- (특이 초과 경고 없음)"
        return (
            f"{base}\n\n"
            f"[검수 전용 — 출제선 초과 판별 기준 (Audit Only)]\n"
            f"* 심화 초과 항목(forbidden_depth):\n{forb_depth}\n"
            f"* 본 성취기준 직결 단과 도구(forbidden_single_subject_tools):\n{forb_tools}\n"
            f"* 교과서 초과 주의(textbook_exceeds_warnings):\n{exceeds}"
        )

    def to_prompt_context(self) -> str:
        """Backward-compatible alias defaulting to positive-only generation context."""
        return self.to_generation_context()


def _extract_kice_snippet(item: dict[str, Any], max_chars: int = 380) -> str:
    q = item.get("question")
    if isinstance(q, dict):
        stimuli = q.get("stimuli") or []
        parts = []
        if q.get("stem"):
            parts.append(str(q["stem"]))
        for st in stimuli:
            if isinstance(st, dict) and st.get("text"):
                parts.append(str(st["text"]))
        text = "\n".join(parts)
    else:
        text = str(q or "")
    text = " ".join(text.split())
    prefix = f"({item.get('id', '')}, {item.get('score', '?')}점) "
    return prefix + text[:max_chars] + ("..." if len(text) > max_chars else "")


def _stringify_list(items: Any) -> list[str]:
    out: list[str] = []
    if not items:
        return out
    for x in items:
        if isinstance(x, str):
            out.append(x.strip())
        elif isinstance(x, dict):
            val = (
                x.get("proposition")
                or x.get("warning")
                or x.get("text")
                or x.get("description")
                or json.dumps(x, ensure_ascii=False)
            )
            out.append(str(val).strip())
    return out


def load_standards_index(path: Path = STANDARDS_PATH) -> dict[str, dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: item for item in raw}


def load_past_items_by_standard(
    pilot_path: Path = PILOT_SAMPLES_PATH,
    mocks_path: Path = MOCKS_2022_PATH,
) -> dict[str, list[str]]:
    """Load both KICE 37 pilot samples and 250 mock items indexed by primary standard_id."""
    by_std: dict[str, list[str]] = {}
    for p in (pilot_path, mocks_path):
        if not p.exists():
            continue
        raw = json.loads(p.read_text(encoding="utf-8"))
        for it in raw:
            snippet = _extract_kice_snippet(it)
            for sid in it.get("standard_ids", []):
                by_std.setdefault(sid, []).append(snippet)
    return by_std


def build_topic_disjoint_splits(
    train_standards: list[str] | None = None,
    val_standards: list[str] | None = None,
    archetype_map: dict[str, list[str]] | None = None,
) -> tuple[list[BatchTask], list[BatchTask]]:
    """Build topic-disjoint train and validation BatchTask lists with curated archetypes."""
    std_idx = load_standards_index()
    past_map = load_past_items_by_standard()

    tr_ids = train_standards or DEFAULT_TRAIN_STANDARDS
    va_ids = val_standards or DEFAULT_VAL_STANDARDS
    overlap = set(tr_ids) & set(va_ids)
    if overlap:
        raise ValueError(f"Topic-disjoint violation: shared standards {sorted(overlap)}")

    amap = archetype_map or STANDARD_ARCHETYPE_MAP

    def _make_split(ids: list[str], split_name: str) -> list[BatchTask]:
        tasks: list[BatchTask] = []
        for sid in ids:
            if sid not in std_idx:
                raise KeyError(f"Unknown standard id: {sid}")
            st = std_idx[sid]
            ci = st.get("core_indicators") or {}
            gs = st.get("generation_scope") or {}
            ag = st.get("audit_guards") or {}
            allowed_mat_rules = [
                f"{r['material']}: {r['allowed']}"
                for r in (gs.get("allowed_material_depth") or [])
                if isinstance(r, dict) and r.get("material") and r.get("allowed")
            ]
            arch_names = amap.get(sid, DEFAULT_FALLBACK_ARCHETYPES)
            for aname in arch_names:
                arch = ARCHETYPES[aname]
                tasks.append(
                    BatchTask(
                        task_id=f"{split_name}_{sid}_{arch['variant_id']}",
                        split=split_name,
                        standard_id=sid,
                        subject=st.get("subject", ""),
                        domain_name=st.get("domain_name", ""),
                        standard_code=st.get("standard_code", f"[{sid}]"),
                        standard_text=st.get("standard_text", ""),
                        explanation=st.get("explanation", ""),
                        core_propositions=_stringify_list(ci.get("core_propositions")),
                        allowed_verbs=_stringify_list(ci.get("allowed_verbs")),
                        quant_ceiling=str(gs.get("quant_ceiling", "")).strip(),
                        allowed_material_rules=allowed_mat_rules,
                        a_design_rules=_stringify_list(gs.get("A_design_rules")),
                        forbidden_depth=_stringify_list(ag.get("forbidden_depth")),
                        forbidden_single_subject_tools=_stringify_list(ag.get("forbidden_single_subject_tools")),
                        textbook_exceeds_warnings=_stringify_list(ag.get("textbook_exceeds_warnings")),
                        reference_kice_snippets=past_map.get(sid, []),
                        variant_id=arch["variant_id"],
                        material_type=arch["material_type"],
                        archetype_guide=arch["archetype_guide"],
                        visual_complexity=arch["visual_complexity"],
                        difficulty_target=arch["difficulty_target"],
                        points=float(arch["points"]),
                    )
                )
        return tasks

    return _make_split(tr_ids, "train"), _make_split(va_ids, "val")
