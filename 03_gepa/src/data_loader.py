"""Data loader for the overhauled 2-Stage Lean GEPA pipeline.

Key improvements over Round 1:
  - Relative workspace root resolution (no hardcoded drive paths)
  - Dynamic support for all 31 enriched standards in `standards_enriched.json`
  - Topic-agnostic Presentation Archetypes (zero hardcoded cross-topic pink elephants)
  - Clean KICE 2028 (`kice2028_37`) + cleaned `mocks2022_250` snippets by default
    (`include_mocks=True`), preserving original wording, Markdown tables, [도식 묘사], & <보기>
  - Diverse KICE + Mock snippet pairing across sibling archetypes of the same standard
  - Balanced Topic-Disjoint 4-train / 4-val default split across 통합과학1 & 통합과학2
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
STANDARDS_PATH = WORKSPACE_ROOT / "02_curriculum" / "standards" / "standards_enriched.json"
PILOT_SAMPLES_PATH = (
    WORKSPACE_ROOT / "01_datasets" / "kice2028_37" / "processed" / "json" / "v2_2_kice_2028_samples.json"
)
MOCKS_2022_PATH = (
    WORKSPACE_ROOT / "01_datasets" / "mocks2022_250" / "processed" / "json" / "v2_3_mocks_2022.json"
)

# Balanced Topic-Disjoint 4-train / 4-val split across 통합과학1 & 통합과학2
# Every default standard has 2-3 clean items in kice2028_37.
DEFAULT_TRAIN_STANDARDS = [
    "10통과1-01-02",  # 통합과학1 · 과학의 기초 (기본량과 단위)
    "10통과1-03-03",  # 통합과학1 · 시스템과 상호작용 (지구 시스템 상호작용)
    "10통과2-01-04",  # 통합과학2 · 변화와 다양성 (산화환원·중화반응)
    "10통과2-02-03",  # 통합과학2 · 환경과 에너지 (지구 환경 변화와 에너지)
]

DEFAULT_VAL_STANDARDS = [
    "10통과1-02-05",  # 통합과학1 · 물질과 규칙성 (규산염 광물, 단백질·핵산)
    "10통과1-03-05",  # 통합과학1 · 시스템과 상호작용 (세포막 물질 이동·효소)
    "10통과2-01-02",  # 통합과학2 · 변화와 다양성 (변이, 자연선택, 생물다양성)
    "10통과2-02-05",  # 통합과학2 · 환경과 에너지 (전력 수송·에너지 효율)
]

# 5 empirical Presentation Archetypes (100% topic-agnostic, positive-only)
ARCHETYPES: dict[str, dict[str, Any]] = {
    "partial_ox_matrix": {
        "variant_id": "partial_ox_matrix",
        "material_type": "부분 결측 O/X 특징 매트릭스 (대상·특징 순서 없이 + '?' 결측 셀 포함)",
        "archetype_guide": (
            "대상 A~C와 특징 ㉠·㉡을 순서 없이 배치하고, 표 일부 셀을 '?' 또는 'ⓐ'로 비워 "
            "두 가지 이상의 단서를 교차 추론해야만 각 대상을 유일하게 특정할 수 있게 설계하라."
        ),
        "visual_complexity": "none",
        "difficulty_target": "중상 (2.5점, 교차 추론 및 부분 정보 복원)",
        "points": 2.5,
    },
    "constraint_puzzle": {
        "variant_id": "constraint_puzzle",
        "material_type": "수량·조건 제약 역추론 표 (일부 조건·셀 의도적 생략)",
        "archetype_guide": (
            "수량 제약이나 실험 조건 일부를 의도적으로 생략해, 제시된 2개 이상의 단서를 결합해야만 "
            "미지수나 대소·최대/최소 조건을 역추론할 수 있게 설계하라. 모든 미지 기호는 반드시 <보기> 풀이에 사용되도록 연결하라."
        ),
        "visual_complexity": "none",
        "difficulty_target": "중상 (2.5점, 수량·조건 제약 다단계 역추론)",
        "points": 2.5,
    },
    "cross_unit_fusion": {
        "variant_id": "cross_unit_fusion",
        "material_type": "인접 개념·실생활 탐구 융합 자료 (복합 변인 조건 적용)",
        "archetype_guide": (
            "대상 성취기준의 핵심 명제를 인접한 통합과학 개념 또는 실생활 탐구 사례와 하나의 일관된 자료로 결합해, "
            "두 개념의 인과·조건 연결을 통해 결론을 도출하도록 설계하라. 시각 자료가 필요하면 [도식 묘사]와 수치 표로 건조하게 제시하라."
        ),
        "visual_complexity": "medium",
        "difficulty_target": "중상 (2.5점, 개념 융합 및 조건 적용)",
        "points": 2.5,
    },
    "verbalized_visual": {
        "variant_id": "verbalized_visual",
        "material_type": "복잡도별 텍스트 도식·그래프 묘사 ([도식 묘사] + 선형화 수치 표)",
        "archetype_guide": (
            "시각 자료는 [도식 묘사] 블록과 선형화 표로 텍스트화하라.\n"
            "  · Low(구조 모형): 관찰 가능한 구성 요소와 연결 위치만 건조하게 서술하라.\n"
            "  · Medium(2D 그래프·실험): 축 이름·단위와 핵심 구간의 원시 수치 표만 제시하라."
        ),
        "visual_complexity": "medium",
        "difficulty_target": "중 (2.0점, 도식·그래프 텍스트 해석 및 추론)",
        "points": 2.0,
    },
    "unified_realworld_spec": {
        "variant_id": "unified_realworld_spec",
        "material_type": "단일 실생활 기기·시스템 스펙/현상 자료 (복수 조건 상호작용)",
        "archetype_guide": (
            "하나의 통합된 실생활 시스템(측정 장치, 에너지 변환 기기, 탐사·실험 자료 등) 안에서 "
            "여러 물리량·조건·단위가 서로 연결·비교되도록 구성하라."
        ),
        "visual_complexity": "low",
        "difficulty_target": "중 (2.0점, 단일 맥락 내 자료 해석 및 추론)",
        "points": 2.0,
    },
}

# Standard-specific curated archetype pairings (2 distinct archetypes per standard)
STANDARD_ARCHETYPE_MAP: dict[str, list[str]] = {
    "10통과1-01-02": ["unified_realworld_spec", "constraint_puzzle"],
    "10통과1-02-05": ["partial_ox_matrix", "verbalized_visual"],
    "10통과1-03-03": ["verbalized_visual", "cross_unit_fusion"],
    "10통과1-03-05": ["partial_ox_matrix", "constraint_puzzle"],
    "10통과2-01-02": ["verbalized_visual", "cross_unit_fusion"],
    "10통과2-01-04": ["constraint_puzzle", "partial_ox_matrix"],
    "10통과2-02-02": ["verbalized_visual", "cross_unit_fusion"],
    "10통과2-02-03": ["verbalized_visual", "unified_realworld_spec"],
    "10통과2-02-05": ["unified_realworld_spec", "constraint_puzzle"],
}

_FALLBACK_ARCHETYPE_PAIRS: list[list[str]] = [
    ["partial_ox_matrix", "verbalized_visual"],
    ["constraint_puzzle", "unified_realworld_spec"],
    ["verbalized_visual", "cross_unit_fusion"],
    ["partial_ox_matrix", "constraint_puzzle"],
]


def select_archetypes_for_standard(
    standard_id: str,
    archetype_map: dict[str, list[str]] | None = None,
) -> list[str]:
    """Return 2 distinct archetype names for any of the 31 standards."""
    amap = archetype_map or STANDARD_ARCHETYPE_MAP
    if standard_id in amap:
        return list(amap[standard_id])
    # Deterministic fallback across pairs so all 31 standards get diverse archetypes
    idx = sum(ord(ch) for ch in standard_id) % len(_FALLBACK_ARCHETYPE_PAIRS)
    return list(_FALLBACK_ARCHETYPE_PAIRS[idx])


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

    def _scope_block(self) -> str:
        props = "\n".join(f"- {p}" for p in self.core_propositions[:8])
        verbs = ", ".join(self.allowed_verbs[:12])
        mat_rules = "\n".join(f"- {r}" for r in self.allowed_material_rules[:6]) or "- (성취기준 핵심 명제 범위 내에서 설계)"
        a_rules = "\n".join(f"- {r}" for r in self.a_design_rules[:5]) or "- (관찰 사실·수치·기호로 추론 여지 확보)"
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
            f"(텍스트 기반 [도식 묘사]와 Markdown 표만으로 완결)\n"
            f"- 목표 난도 및 배점: {self.difficulty_target} ([{self.points}점])"
        )

    def to_generation_context(self) -> str:
        """Positive-only context for Stage 1 generation (includes structural KICE benchmarks)."""
        refs = "\n\n".join(
            f"[기출 참고 {i+1} — 출제 장치·추론 깊이 벤치마크용(새 소재로 창작)]\n{s}"
            for i, s in enumerate(self.reference_kice_snippets[:2])
        ) or "(해당 성취기준 기출 예시 없음)"
        return f"{self._scope_block()}\n\n[동일 성취기준 기출 참고 (추론 깊이 대조용)]\n{refs}"

    def to_stage2_context(self) -> str:
        """Compact positive-only context for Stage 2 realization (no redundant past snippets)."""
        return self._scope_block()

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


def _format_stimulus(st: Any) -> str:
    """Serialize a stimulus dict (text, table, or dialogue) into clean verbatim text."""
    if not isinstance(st, dict):
        return str(st or "").strip()
    txt = str(st.get("text") or "").strip()
    if txt:
        return txt
    kind = str(st.get("kind") or "").lower()
    if kind == "table" or isinstance(st.get("rows"), list):
        rows = st.get("rows") or []
        lines: list[str] = []
        title = str(st.get("title") or "").strip()
        if title:
            lines.append(title)
        if rows and isinstance(rows[0], dict):
            headers = list(st.get("columns") or rows[0].keys())
            lines.append("| " + " | ".join(str(h).strip() for h in headers) + " |")
            lines.append("| " + " | ".join("---" for _ in headers) + " |")
            for row in rows:
                if isinstance(row, dict):
                    cells = [str(row.get(h, "")).strip() for h in headers]
                    lines.append("| " + " | ".join(cells) + " |")
                else:
                    lines.append(str(row).strip())
        else:
            for r_idx, row in enumerate(rows):
                if isinstance(row, list):
                    cells = [str(c).strip() for c in row]
                    lines.append("| " + " | ".join(cells) + " |")
                    if r_idx == 0:
                        lines.append("| " + " | ".join("---" for _ in cells) + " |")
                else:
                    lines.append(str(row).strip())
        return "\n".join(lines)
    if kind == "dialogue" or isinstance(st.get("lines"), list):
        d_lines: list[str] = []
        for entry in st.get("lines") or []:
            if isinstance(entry, dict):
                spk = str(entry.get("speaker") or "").strip()
                uttr = str(entry.get("text") or entry.get("utterance") or "").strip()
                d_lines.append(f"{spk}: {uttr}" if spk else uttr)
            else:
                d_lines.append(str(entry).strip())
        return "\n".join(ln for ln in d_lines if ln)
    return ""


def _extract_kice_snippet(item: dict[str, Any], max_chars: int = 1400) -> str | None:
    """Extract a verbatim, structure-preserving snippet (text + tables + dialogue + [도식 묘사] + <보기>) from a past item.

    Preserves original past-exam text verbatim and returns None for non-verbalizable C-grade items.
    """
    q = item.get("question")
    parts: list[str] = []
    if isinstance(q, dict):
        if str(q.get("visual_grade") or "").upper() == "C":
            return None
        stem = str(q.get("stem") or "").strip()
        stimuli = q.get("stimuli") or []
        stim_texts = [s for s in (_format_stimulus(st) for st in stimuli) if s]
        # Avoid duplicating stem when stimuli[0] already begins with stem
        if stem and (not stim_texts or not stim_texts[0].startswith(stem[:25])):
            parts.append(stem)
        parts.extend(stim_texts)
        fig_desc = str(q.get("figure_description") or "").strip()
        if fig_desc:
            parts.append(f"[도식 묘사]\n{fig_desc}")
        bogi = q.get("bogi") or []
        if isinstance(bogi, list) and bogi:
            parts.append("<보기>\n" + "\n".join(str(b).strip() for b in bogi if str(b).strip()))
        else:
            raw_choices = q.get("choices")
            if isinstance(raw_choices, list) and raw_choices:
                parts.append("선지: " + " / ".join(str(c).strip() for c in raw_choices if str(c).strip()))
            elif isinstance(raw_choices, dict) and raw_choices:
                parts.append("선지: " + " / ".join(f"{k} {v}" for k, v in raw_choices.items()))
    else:
        parts.append(str(q or "").strip())

    body = "\n".join(p for p in parts if p)
    # Collapse excessive blank lines while preserving Markdown table linebreaks
    lines = [ln.rstrip() for ln in body.splitlines()]
    cleaned = "\n".join(ln for ln in lines if ln.strip())
    score_val = item.get("score")
    score_label = f"{score_val}" if score_val is not None and str(score_val).strip() else "?"
    prefix = f"[{score_label}점 기출]\n"
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip() + "\n..."
    return prefix + cleaned


def _stringify_list(items: Any) -> list[str]:
    out: list[str] = []
    if not items:
        return out
    for x in items:
        if isinstance(x, str):
            out.append(x.strip())
        elif isinstance(x, dict):
            if x.get("term_or_topic"):
                term = str(x["term_or_topic"]).strip()
                risk = str(x.get("risk") or x.get("warning") or "").strip()
                out.append(f"{term}: {risk}" if risk else term)
            else:
                val = (
                    x.get("proposition")
                    or x.get("warning")
                    or x.get("text")
                    or x.get("description")
                    or json.dumps(x, ensure_ascii=False)
                )
                out.append(str(val).strip())
    return out


def _item_score_float(item: dict[str, Any]) -> float:
    try:
        v = item.get("score")
        return float(v) if v is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def load_standards_index(path: Path = STANDARDS_PATH) -> dict[str, dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: item for item in raw}


def load_past_items_by_standard(
    pilot_path: Path = PILOT_SAMPLES_PATH,
    mocks_path: Path = MOCKS_2022_PATH,
    include_mocks: bool = True,
) -> dict[str, list[str]]:
    """Load clean KICE 37 + cleaned mocks2022_250 items indexed by standard_id.

    Sorts higher-point items first within each source (reducing downward difficulty
    anchoring) and interleaves KICE and Mock pools so both sources are represented.
    """
    kice_by_std: dict[str, list[tuple[float, str]]] = {}
    mock_by_std: dict[str, list[tuple[float, str]]] = {}

    if pilot_path.exists():
        for it in json.loads(pilot_path.read_text(encoding="utf-8")):
            snippet = _extract_kice_snippet(it)
            if not snippet:
                continue
            sc = _item_score_float(it)
            for sid in it.get("standard_ids", []):
                kice_by_std.setdefault(sid, []).append((sc, snippet))

    if include_mocks and mocks_path.exists():
        for it in json.loads(mocks_path.read_text(encoding="utf-8")):
            snippet = _extract_kice_snippet(it)
            if not snippet:
                continue
            sc = _item_score_float(it)
            for sid in it.get("standard_ids", []):
                mock_by_std.setdefault(sid, []).append((sc, snippet))

    by_std: dict[str, list[str]] = {}
    all_sids = set(kice_by_std.keys()) | set(mock_by_std.keys())
    for sid in all_sids:
        k_list = [sn for _, sn in sorted(kice_by_std.get(sid, []), key=lambda x: -x[0])]
        m_list = [sn for _, sn in sorted(mock_by_std.get(sid, []), key=lambda x: -x[0])]
        interleaved: list[str] = []
        for idx in range(max(len(k_list), len(m_list))):
            if idx < len(k_list):
                interleaved.append(k_list[idx])
            if idx < len(m_list):
                interleaved.append(m_list[idx])
        by_std[sid] = interleaved
    return by_std


def _select_snippets_for_archetype(pool: list[str], archetype_index: int, count: int = 2) -> list[str]:
    """Select distinct reference snippets for sibling archetypes of the same standard."""
    if not pool:
        return []
    if len(pool) <= count:
        return list(pool)
    start = (archetype_index * count) % len(pool)
    return [pool[(start + offset) % len(pool)] for offset in range(count)]


def build_topic_disjoint_splits(
    train_standards: list[str] | None = None,
    val_standards: list[str] | None = None,
    archetype_map: dict[str, list[str]] | None = None,
    include_mocks: bool = True,
) -> tuple[list[BatchTask], list[BatchTask]]:
    """Build topic-disjoint train and validation BatchTask lists with curated/dynamic archetypes."""
    std_idx = load_standards_index()
    past_map = load_past_items_by_standard(include_mocks=include_mocks)

    tr_ids = train_standards or DEFAULT_TRAIN_STANDARDS
    va_ids = val_standards or DEFAULT_VAL_STANDARDS
    overlap = set(tr_ids) & set(va_ids)
    if overlap:
        raise ValueError(f"Topic-disjoint violation: shared standards {sorted(overlap)}")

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
            arch_names = select_archetypes_for_standard(sid, archetype_map=archetype_map)
            std_pool = past_map.get(sid, [])
            for arch_idx, aname in enumerate(arch_names):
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
                        reference_kice_snippets=_select_snippets_for_archetype(std_pool, arch_idx, count=2),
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
