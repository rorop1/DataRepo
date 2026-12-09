"""Stage 2 qualitative synthesis via BareLM + strict schema & ID grounding validator.

Combines Stage 1 deterministic outputs (``deterministic_stats.json``, ``cluster_map.json``),
``standards_enriched.json``, and full item texts from ``unified_v2_287.db`` (Read-Only)
to synthesize:
  - Pilot mode (``--mode pilot``): ``pilot_profiles.json`` (default 4 representative standards)
  - Full mode (``--mode full``): ``standard_profiles.json`` (all 31 standards) +
    updates ``cluster_map.json`` with ``label_ko`` and ``borrowing_notes``.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tier_presets import classify_exam_tier  # noqa: E402

DEFAULT_DB_PATH = Path(r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db")
DEFAULT_STANDARDS_PATH = Path(r"C:\Data\02_curriculum\standards\standards_enriched.json")
DEFAULT_OUTPUTS_DIR = Path(r"C:\Data\01_datasets\trends\outputs")
DEFAULT_PILOT_STANDARDS: tuple[str, ...] = (
    "10통과1-02-03",
    "10통과2-03-01",
    "10통과2-03-02",
    "10통과2-03-03",
)
DEFAULT_MODEL = "gemini-4-hydrogen-low"

VALID_PATTERNS: frozenset[str] = frozenset(
    {"concept", "data_trend", "quant_calc", "inquiry_control"}
)
VALID_HOPS: frozenset[int] = frozenset({1, 2, 3})
VALID_PUZZLE_TIERS: frozenset[str] = frozenset(
    {"L0_공개", "L1_단일은닉", "L2_다중은닉", "L3_복합연쇄"}
)
VALID_PROP_STATUS: frozenset[str] = frozenset(
    {"tested", "partial_or_secondary", "untested_gap"}
)


def strip_std_code(code: str) -> str:
    return code.strip().strip("[]")


def _extract_stimuli_text(stimuli: Any) -> str:
    if not stimuli:
        return ""
    if isinstance(stimuli, str):
        return stimuli.strip()
    parts: list[str] = []
    if isinstance(stimuli, list):
        for s in stimuli:
            if isinstance(s, dict):
                txt = s.get("text") or s.get("content") or ""
                if txt:
                    parts.append(str(txt).strip())
            elif isinstance(s, str):
                parts.append(s.strip())
    return "\n".join(p for p in parts if p)


def load_item_texts_readonly(db_path: Path, item_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
    """Fetch full item texts & tags for the requested item IDs (Read-Only)."""
    if not item_ids:
        return {}
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        placeholders = ",".join("?" for _ in item_ids)
        rows = conn.execute(
            f"""
            SELECT
                q.id, q.dataset, q.sub_source, q.score,
                q.standard_ids_json,
                q.question_json, q.answer_json, q.intent, q.explanation,
                fv.primary_standard, fv.primary_pattern_4way,
                fv.reasoning_hops, fv.puzzle_tier, fv.masking_mode,
                fv.solve_multi_synthesis, fv.materials_list_json,
                fv.choice_format_cat
            FROM questions q
            JOIN fair_vectors fv ON q.id = fv.id
            WHERE q.id IN ({placeholders})
            """,
            list(item_ids),
        ).fetchall()
    finally:
        conn.close()

    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        qjson = json.loads(row["question_json"] or "{}")
        if (
            isinstance(qjson, dict)
            and "question" in qjson
            and isinstance(qjson["question"], dict)
            and "stem" not in qjson
        ):
            qjson = qjson["question"]
        mats = json.loads(row["materials_list_json"] or "[]")
        mat_labels = [
            f"{m.get('type')}({m.get('label', '')})"
            for m in mats
            if isinstance(m, dict)
        ]
        prim_raw = json.loads(row["standard_ids_json"] or "[]")
        prim_stds = [strip_std_code(s) for s in prim_raw if s]
        if not prim_stds and row["primary_standard"]:
            prim_stds = [strip_std_code(row["primary_standard"])]
        result[row["id"]] = {
            "id": row["id"],
            "dataset": row["dataset"],
            "sub_source": row["sub_source"],
            "tier": classify_exam_tier(row["dataset"], row["sub_source"]),
            "score": row["score"],
            "primary_standard": strip_std_code(row["primary_standard"]),
            "primary_standards": prim_stds,
            "is_fused_primary": len(prim_stds) >= 2,
            "primary_pattern_4way": row["primary_pattern_4way"],
            "reasoning_hops": row["reasoning_hops"],
            "puzzle_tier": row["puzzle_tier"],
            "masking_mode": row["masking_mode"],
            "solve_multi_synthesis": row["solve_multi_synthesis"],
            "choice_format_cat": row["choice_format_cat"],
            "materials": mat_labels,
            "stem": str(qjson.get("stem") or "").strip(),
            "stimuli": _extract_stimuli_text(qjson.get("stimuli")),
            "figure_description": str(qjson.get("figure_description") or "").strip(),
            "bogi": qjson.get("bogi") or [],
            "choices": qjson.get("choices") or [],
            "intent": str(row["intent"] or "").strip(),
            "explanation": str(row["explanation"] or "").strip(),
        }
    return result


_PUB_PAGE_RE = re.compile(
    r"(?:동아출판|미래엔|비상교육|지학사|천재교과서)\s*"
    r"(?:\(?p\.\s*\d+(?:\s*[-–~·,]\s*\d+)*\)?)?\s*:?\s*"
    r"|\(?p\.\s*\d+(?:\s*[-–~·,]\s*\d+)*\)?\s*:?\s*"
)


def _clean_visual_example(text: str) -> str:
    """Strip textbook publisher names and page numbers while preserving the full visual description."""
    cleaned = _PUB_PAGE_RE.sub("", str(text))
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" :;,·/")
    return cleaned


def _format_curriculum_rubric(std_enriched: Mapping[str, Any], standard_text: str) -> str:
    """Format sections 1-4 of standards_enriched losslessly (no audit_guards, no truncation)."""
    lines: list[str] = [f"- 성취기준 원문: {standard_text}"]
    explanation = str(std_enriched.get("explanation") or "").strip()
    if explanation:
        lines.append(f"- 성취기준 해설: {explanation}")

    # 1. Core indicators
    ci = std_enriched.get("core_indicators") or {}
    keywords = ci.get("curriculum_keywords") or []
    verbs = ci.get("allowed_verbs") or []
    props = [p for p in (ci.get("core_propositions") or []) if isinstance(p, dict) and p.get("proposition")]
    lines.append("\n#### 1-1. 핵심 지표")
    if keywords:
        lines.append(f"- 핵심어: {', '.join(str(k) for k in keywords)}")
    if verbs:
        lines.append(f"- 허용 동사: {', '.join(str(v) for v in verbs)}")
    lines.append(f"- 핵심 명제 ({len(props)}개):")
    for p in props:
        df_tag = f"({p.get('df')}/5) " if p.get("df") is not None else ""
        lines.append(f"  - {df_tag}{p['proposition']}")

    # 2. Ring concepts (all items, canonical_term + df + allowed_role, no publishers/aliases)
    ring_items = [r for r in (std_enriched.get("ring_concepts") or []) if isinstance(r, dict)]
    lines.append(f"\n#### 1-2. 주변 개념 ({len(ring_items)}개)")
    for r in ring_items:
        df_tag = f"({r.get('df')}/5)" if r.get("df") is not None else ""
        lines.append(f"- {r.get('canonical_term', '')}{df_tag}: {r.get('allowed_role', '')}")

    # 3. Consensus semi-verbs (all items + all cleaned example_visuals, no publisher/page/linked_terms)
    sv_items = [s for s in (std_enriched.get("consensus_semi_verbs") or []) if isinstance(s, dict)]
    lines.append(f"\n#### 1-3. 시각 자료 행위 ({len(sv_items)}개)")
    for sv in sv_items:
        kind = sv.get("visual_kind", "")
        df_tag = f"|{sv.get('df')}/5" if sv.get("df") is not None else ""
        exs = [_clean_visual_example(e) for e in (sv.get("example_visuals") or []) if str(e).strip()]
        exs = [e for e in exs if e]
        ex_part = f" | 예시: {' / '.join(exs)}" if exs else ""
        lines.append(f"- [{kind}{df_tag}] {sv.get('canonical_semi_verb', '')}{ex_part}")

    # 4. Generation scope (100% positive, no truncation)
    gs = std_enriched.get("generation_scope") or {}
    lines.append("\n#### 1-4. 허용 범위")
    if gs.get("quant_ceiling"):
        lines.append(f"- 정량 상한: {gs['quant_ceiling']}")
    amd = [m for m in (gs.get("allowed_material_depth") or []) if isinstance(m, dict)]
    if amd:
        lines.append("- 소재별 허용 깊이:")
        for m in amd:
            lines.append(f"  - [{m.get('material', '')}] {m.get('allowed', '')}")
    safe_a = [s for s in (gs.get("safe_A_facts") or []) if str(s).strip()]
    if safe_a:
        lines.append("- 원자료 예시:")
        for s in safe_a:
            lines.append(f"  - {s}")
    rules_a = [r for r in (gs.get("A_design_rules") or []) if str(r).strip()]
    if rules_a:
        lines.append("- 설계 원칙:")
        for r in rules_a:
            lines.append(f"  - {r}")

    return "\n".join(lines)


def load_standards_enriched_map(standards_path: Path) -> dict[str, dict[str, Any]]:
    with standards_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return {strip_std_code(entry["standard_code"]): entry for entry in raw}


def format_cluster_catalog(cluster_map: Mapping[str, Any]) -> str:
    """Compact summary of all Block B+C clusters for prompt grounding."""
    lines: list[str] = []
    for c in cluster_map["clusters"]:
        sig_b = ",".join(s["dim"].replace("fmt_", "") for s in c["signature_features"]["block_b"][:3])
        sig_c = ",".join(s["dim"].replace("pat_", "") for s in c["signature_features"]["block_c"][:3])
        dom_pat = ",".join(f"{k}:{v}" for k, v in list(c["dominant_patterns"].items())[:2])
        puz = ",".join(f"{k}:{v}" for k, v in list(c["puzzle_tier_dist"].items())[:2])
        tc = c["tier_counts"]
        lines.append(
            f"- {c['cluster_id']} (n={c['size']}, KICE={tc['kice']}/G2={tc['g2']}/G1={tc['g1']}, "
            f"pat=[{dom_pat}], hops={c['mean_hops']:.2f}, puz=[{puz}], B=[{sig_b}], C=[{sig_c}])"
        )
    return "\n".join(lines)


def _format_item_block(
    item: Mapping[str, Any],
    cluster_id: str,
    role_tag: str,
) -> str:
    lines = [
        f"### [{item['id']}] ({role_tag} | {item['sub_source']} | score={item['score']} | "
        f"cluster={cluster_id} | choice_fmt={item.get('choice_format_cat', 'unknown')} | "
        f"pat={item['primary_pattern_4way']} | hops={item['reasoning_hops']} | "
        f"puzzle={item['puzzle_tier']} | mask={item['masking_mode']} | mats={', '.join(item['materials'])})"
    ]
    if item["stem"] and not item["stimuli"].startswith(item["stem"][:40]):
        lines.append(f"발문: {item['stem']}")
    if item["stimuli"]:
        lines.append(f"제시자료: {item['stimuli'][:700]}")
    if item["figure_description"]:
        lines.append(f"도식묘사: {item['figure_description'][:500]}")
    if item["bogi"]:
        bogi_str = " / ".join(str(b).strip() for b in item["bogi"])
        lines.append(f"보기: {bogi_str}")
    if item["choices"]:
        ch_str = " | ".join(str(c).strip() for c in item["choices"])
        lines.append(f"선지: {ch_str[:300]}")
    if item["intent"]:
        lines.append(f"출제의도: {item['intent'][:250]}")
    if item["explanation"]:
        lines.append(f"해설요약: {item['explanation'][:350]}")
    return "\n".join(lines)


def build_standard_prompt(
    std_stat: Mapping[str, Any],
    std_enriched: Mapping[str, Any],
    cluster_map: Mapping[str, Any],
    item_texts: Mapping[str, dict[str, Any]],
    headroom_mode: str = "conservative",
) -> str:
    """Construct the structured BareLM prompt for a single standard."""
    sid = std_stat["standard_id"]
    counts = std_stat["counts"]
    item_to_cluster = cluster_map["item_to_cluster"]

    primary_sample_ids = std_stat["qualitative_sample"]["selected_ids"]
    secondary_ids = std_stat["secondary_item_ids"]

    # Build item text section (Option B-2: separate solo vs. co-primary fused items)
    solo_blocks: list[str] = []
    fused_blocks: list[str] = []
    for iid in primary_sample_ids:
        if iid in item_texts:
            it = item_texts[iid]
            p_stds = it.get("primary_standards") or [it["primary_standard"]]
            if len(p_stds) >= 2:
                partners = [s for s in p_stds if s != sid]
                role_tag = f"FUSED:{','.join(partners)}"
                fused_blocks.append(
                    _format_item_block(it, item_to_cluster[iid], role_tag=role_tag)
                )
            else:
                solo_blocks.append(
                    _format_item_block(it, item_to_cluster[iid], role_tag="SOLO")
                )

    # Include secondary items across ALL standards that have them:
    # - KICE & G2 (or sparse standard): full text in [4-C]
    # - G1 (non-sparse): compact 1-line index in [4-C-부록] (symmetric with primary G1 policy)
    tier_order = {"kice": 0, "g2": 1, "g1": 2}
    sorted_sec_ids = sorted(
        [iid for iid in secondary_ids if iid in item_texts],
        key=lambda x: (tier_order.get(item_texts[x].get("tier", "g1"), 2), x),
    )
    sec_full_included: list[str] = []
    sec_blocks: list[str] = []
    sec_g1_index_lines: list[str] = []
    for iid in sorted_sec_ids:
        it = item_texts[iid]
        host_prim = ", ".join(it.get("primary_standards") or [it["primary_standard"]])
        if it.get("tier") in ("kice", "g2") or std_stat["is_sparse"]:
            sec_full_included.append(iid)
            sec_blocks.append(
                _format_item_block(
                    it,
                    item_to_cluster[iid],
                    role_tag=f"SEC(host:{host_prim})",
                )
            )
        else:
            cid = item_to_cluster[iid]
            intent_snip = it["intent"][:100] if it["intent"] else it["stem"][:100]
            sec_g1_index_lines.append(
                f"- [{iid}] ({it['sub_source']} | 실제 주성취: {host_prim} | {cid} | "
                f"{it['primary_pattern_4way']} | hops={it['reasoning_hops']}) "
                f"발문: {it['stem'][:90]} / 의도: {intent_snip}"
            )

    section_parts: list[str] = []
    if solo_blocks:
        section_parts.append(
            f"#### [4-A. 단독 주성취 문항 ({len(solo_blocks)}개)]\n\n" + "\n\n".join(solo_blocks)
        )
    if fused_blocks:
        section_parts.append(
            f"#### [4-B. 공동 주성취 문항 ({len(fused_blocks)}개)]\n\n"
            + "\n\n".join(fused_blocks)
        )
    if sec_blocks:
        section_parts.append(
            f"#### [4-C. 부성취 참고 — KICE/G2 ({len(sec_blocks)}개)]\n\n"
            + "\n\n".join(sec_blocks)
        )
    if sec_g1_index_lines:
        section_parts.append(
            f"#### [4-C-부록. 부성취 참고 — G1 인덱스 ({len(sec_g1_index_lines)}개)]\n\n"
            + "\n".join(sec_g1_index_lines)
        )
    items_section = "\n\n".join(section_parts) if section_parts else "(주성취·부성취 기출 문항 없음)"

    # Compact 1-line coverage-check appendix for non-representative g1 items (prevents coverage blind spots without volume bias)
    primary_sample_set = set(primary_sample_ids)
    g1_extra_ids = [
        iid
        for iid in std_stat["primary_item_ids_by_tier"]["g1"]
        if iid not in primary_sample_set and iid in item_texts
    ]
    g1_index_section = ""
    if g1_extra_ids:
        idx_lines = []
        for iid in g1_extra_ids:
            it = item_texts[iid]
            cid = item_to_cluster[iid]
            intent_snip = it["intent"][:100] if it["intent"] else it["stem"][:100]
            idx_lines.append(
                f"- [{iid}] ({it['sub_source']} | {cid} | {it['primary_pattern_4way']} | "
                f"hops={it['reasoning_hops']}) 발문: {it['stem'][:90]} / 의도: {intent_snip}"
            )
        g1_index_section = (
            f"\n[4-부록. 주성취 G1 추가 인덱스 ({len(g1_extra_ids)}개, proposition_coverage 확인용)]\n"
            + "\n".join(idx_lines)
            + "\n"
        )

    # Curriculum rubric extract (sections 1-4 lossless compact, no audit_guards)
    rubric_block = _format_curriculum_rubric(std_enriched, std_stat["standard_text"])

    headroom_instruction = (
        "headroom_mode='conservative': 미출제 핵심 명제(untested_gap)와 "
        "기존 관측/인접 클러스터 조합 범위 안에서 실현 가능하고 안전한 신규 출제 여백을 제안하라."
        if headroom_mode == "conservative"
        else "headroom_mode='aggressive': 타 단원 고난도/킬러 클러스터의 구조 차용과 "
        "새로운 실생활·공공데이터 소재를 포함한 과감한 신규 출제 여백을 제안하라 (단, 1-4 허용 범위 초과 금지)."
    )

    sparse_rule = ""
    if counts["primary_total"] == 0:
        sparse_rule = (
            "\n[중요: 주성취 0문항 희소 성취기준 규칙]\n"
            "- 이 성취기준은 주성취 기출 문항이 0개이다. 주성취 관측 통계나 가짜 기출 사례를 절대 지어내지 마라.\n"
            "- `proposition_coverage`에서 어떤 명제도 status='tested'로 표기하지 마라 ('partial_or_secondary' 또는 'untested_gap'만 허용).\n"
            "- `evidence_ids`에는 아래 제공된 부성취(SEC) 문항 ID만 인용하거나 빈 배열 `[]`을 사용하라.\n"
        )

    allowed_ids_list = sorted(set(primary_sample_ids) | set(std_stat["primary_item_ids"]) | set(secondary_ids))
    fused_ids_list = list(std_stat.get("fused_primary_item_ids") or [])
    has_co_primary_fusion = len(fused_ids_list) > 0
    has_secondary_borrowing = len(secondary_ids) > 0

    eq_choice = std_stat["stats_by_preset"]["equal"]["choice_format_cat"]
    has_single_5choice = eq_choice.get("single_5choice_other", 0.0) > 0.0
    has_gnd_or_students = any(
        eq_choice.get(k, 0.0) > 0.0
        for k in ("bogi_gnd_only", "students_choice_only")
    )

    single5_rule = (
        "- `choice_and_statement_architecture.single_5choice`: `single_5choice_other` 기출이 존재하므로 "
        "해당 문항의 `evidence_ids`를 근거로 질문 구조를 기술하라."
        if has_single_5choice
        else "- `choice_and_statement_architecture.single_5choice`: `single_5choice_other` 기출이 0개이므로 "
        "반드시 `null`로 반환하라."
    )
    fusion_rule = (
        f"- `cross_standard_roles.co_primary_fusion`: 공동 주성취 문항이 {len(fused_ids_list)}개 존재하므로 "
        f"[4-B] 문항 ID({json.dumps(fused_ids_list, ensure_ascii=False)})만 근거로 융합 출제 방식을 기술하라."
        if has_co_primary_fusion
        else "- `cross_standard_roles.co_primary_fusion`: 공동 주성취 문항이 0개이므로 반드시 `null`로 반환하라."
    )
    secondary_rule = (
        f"- `cross_standard_roles.secondary_borrowing`: 부성취 문항이 {len(secondary_ids)}개 존재하므로 "
        f"[4-C]/[4-C-부록] 문항 ID({json.dumps(list(secondary_ids), ensure_ascii=False)})만 근거로 타 단원 차용 역할을 기술하라. "
        "주성취 문항이 1개 이상일 때 부성취 ID는 핵심 4축(`material_format_patterns`, `discrimination_and_masking`, "
        "`choice_and_statement_architecture`, `distractor_mechanisms`)과 `proposition_coverage`의 `status='tested'`에 인용하지 마라."
        if has_secondary_borrowing
        else "- `cross_standard_roles.secondary_borrowing`: 부성취 문항이 0개이므로 반드시 `null`로 반환하라."
    )

    prompt = f"""당신은 2022 개정 교육과정·2028 통합과학 수능 출제 경향 분석가이다.
아래의 [성취기준 루브릭], [결정론 통계], [클러스터 카탈로그], [기출 문항]을 근거로,
성취기준 `{sid}` ({std_stat['subject']} / {std_stat['domain_name']})의 출제 경향 프로파일을 **단일 JSON 객체**로 작성하라.

[언어 및 근거 원칙]
- 기본 한국어로 작성하라(기술 용어·식별자·스키마 키는 영어 허용).
- 모든 `evidence_ids`는 아래 허용 ID 목록에 있는 ID만 사용하라.
  허용 ID 목록: {json.dumps(allowed_ids_list, ensure_ascii=False)}
- 모든 `cluster_id` (`target_cluster_id`, `compatible_borrow_clusters`, `incompatible_clusters[].cluster_id`, `preferred_clusters`)는 아래 카탈로그의 ID(`CA_01`..`CA_14`)만 사용하라.
- `proposition_coverage[].status` 정의:
  - `tested`: 주성취 문항(SOLO/FUSED 또는 G1 추가 인덱스)에서 핵심 개념·자료로 직접 출제됨
  - `partial_or_secondary`: 주성취 문항에서 부수적·부분 언급에 그쳤거나, 부성취(SEC) 문항에만 등장함
  - `untested_gap`: 제공된 기출 문항에서 다루어지지 않은 미출제 공백
{single5_rule}
{fusion_rule}
{secondary_rule}
- `choice_and_statement_architecture.gnd_or_students`: ㄱ/ㄴ/ㄷ 또는 학생 A·B·C 문항을 특정 1가지 고정 역할에 가두지 말고, 슬롯별 유연 역할 풀(`giyeok_pool`, `nieun_pool`, `digeut_pool`, 각 1~3개)과 빈출 사고 전개 흐름(`typical_progressions`)으로 기술하라. (해당 형식 기출이 전혀 없으면 `null` 반환)
- {headroom_instruction}
{sparse_rule}
[1. 성취기준 루브릭]
{rubric_block}

[2. 결정론 통계 (`kice_anchor` = 3.0 : 1.5 : 0.5)]
- counts: {json.dumps(counts, ensure_ascii=False)}
- co_primary_partners: {json.dumps(std_stat.get('co_primary_partners', {}), ensure_ascii=False)}
- kice_anchor stats: {json.dumps(std_stat['stats_by_preset']['kice_anchor'], ensure_ascii=False)}
- kice_only stats: {json.dumps(std_stat['stats_by_preset']['kice_only'], ensure_ascii=False)}
- kice_vs_mock_divergence: {json.dumps(std_stat['kice_vs_mock_divergence'], ensure_ascii=False)}

[3. 클러스터 카탈로그 (k=14)]
{format_cluster_catalog(cluster_map)}

[4. 분석 대상 기출 문항 (주성취 전문 {len(primary_sample_ids)}개, 부성취 전문 {len(sec_full_included)}개 + G1 부성취 인덱스 {len(sec_g1_index_lines)}개)]
{items_section}
{g1_index_section}

[출력 JSON 스키마 — 정확히 이 키 구조를 따를 것, 마크다운 설명 없이 JSON만 출력]
{{
  "material_format_patterns": {{
    "recurring_combos": [
      {{"pattern": "반복되는 자료·시각·텍스트 조합 설명", "evidence_ids": ["..."]}}
    ],
    "external_quantities_or_contexts": [
      {{"quantity_or_context": "도입된 외부 물리량·실생활 소재", "role": "문항 내 역할", "evidence_ids": ["..."]}}
    ],
    "summary": "자료·형식 경향 1~2문장 요약"
  }},
  "discrimination_and_masking": {{
    "high_difficulty_mechanisms": [
      {{"mechanism": "2~2.5점 변별·은닉(masking)·역추론 방식", "evidence_ids": ["..."]}}
    ],
    "kice_vs_mock_contrast": "평가원(KICE) vs 학평(G2/G1) 스타일·난이도 차이 분석",
    "summary": "변별·은닉 경향 1~2문장 요약"
  }},
  "choice_and_statement_architecture": {{
    "gnd_or_students": {{
      "flexible_slot_roles": {{
        "giyeok_pool": ["ㄱ(또는 학생 A)에 자주 배치되는 질문 역할 1~3개"],
        "nieun_pool": ["ㄴ(또는 학생 B)에 자주 배치되는 질문 역할 1~3개"],
        "digeut_pool": ["ㄷ(또는 학생 C)에 자주 배치되는 질문 역할 1~3개"]
      }},
      "typical_progressions": ["빈출 사고 전개 흐름 1~2개 (고정 공식이 아닌 변형 포함)"],
      "evidence_ids": ["..."]
    }},
    "single_5choice": {("{\n      \"question_structures\": [\n        {\"structure\": \"단일 5지선다 질문 구조 (예: 표·매칭 조합 고르기, 그래프/모형 선택, 단일 진술 판별)\", \"evidence_ids\": [\"...\"]}\n      ],\n      \"summary\": \"단일 5지선다 출제 특징 1~2문장 요약\"\n    }" if has_single_5choice else "null")}
  }},
  "curriculum_gap_and_boundaries": {{
    "proposition_coverage": [
      {{"proposition": "위 핵심 명제 원문 또는 핵심 요약", "status": "tested|partial_or_secondary|untested_gap", "evidence_ids": ["..."]}}
    ],
    "forbidden_depth_proximity": "기출 문항들이 1-4번 generation_scope(quant_ceiling·allowed_material_depth) 허용 상한 경계에 얼마나 근접했는지 평가",
    "do_not_generate_guardrails": ["1-4번 generation_scope 허용 상한을 넘어 출제하면 안 되는 심화·오개념·규정 위반 가드레일 2~4개"]
  }},
  "distractor_mechanisms": [
    {{"pattern": "오답 선지 구성 패턴명", "example_summary": "구체적 변형·함정 방식", "evidence_ids": ["..."]}}
  ],
  "cross_standard_roles": {{
    "co_primary_fusion": {("{\n      \"fusion_patterns\": [\n        {\"partner_standard\": \"10통과...\", \"mechanism\": \"두 성취기준이 공동 주성취로 결합되는 방식\", \"evidence_ids\": [\"...\"]}\n      ],\n      \"summary\": \"공동 주성취 융합 출제 경향 1~2문장 요약\"\n    }" if has_co_primary_fusion else "null")},
    "secondary_borrowing": {("{\n      \"borrowing_roles\": [\n        {\"host_primary_standard\": \"10통과...\", \"role\": \"타 단원 문항에서 부성취로 차용되는 역할 (예: 배경 소재, 보기 1개 선지, 선행 개념 도구)\", \"evidence_ids\": [\"...\"]}\n      ],\n      \"summary\": \"타 단원 부성취 차용 역할 1~2문장 요약\"\n    }" if has_secondary_borrowing else "null")}
  }},
  "generation_headroom": {{
    "mode": "{headroom_mode}",
    "untested_angles": [
      {{"angle": "신규 출제 여백 아이디어", "target_cluster_id": "CA_XX", "rationale": "근거 및 교육과정 적합성"}}
    ],
    "compatible_borrow_clusters": ["CA_XX"],
    "incompatible_clusters": [
      {{"cluster_id": "CA_YY", "reason": "이 성취기준에 차용하면 부적합한 이유"}}
    ]
  }},
  "blueprint_sampling_hints": {{
    "patterns": ["concept", "data_trend"],
    "hops": [1, 2],
    "puzzle_tiers": ["L0_공개", "L1_단일은닉"],
    "preferred_clusters": ["CA_XX"],
    "compatible_borrow_clusters": ["CA_YY"]
  }},
  "blueprint_prompt_card": "다운스트림 문항 생성기 프롬프트에 바로 주입할 수 있는 300토큰 이내(약 600~900자) 한국어 핵심 설계 지침 카드"
}}
"""
    return prompt


def _collect_all_evidence_ids(data: Mapping[str, Any]) -> list[str]:
    found: list[str] = []

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "evidence_ids" and isinstance(v, list):
                    found.extend(str(x) for x in v)
                else:
                    _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(data)
    return found


def validate_profile_qualitative(
    data: Any,
    *,
    primary_item_ids: Sequence[str],
    secondary_item_ids: Sequence[str],
    valid_cluster_ids: Sequence[str],
    headroom_mode: str = "conservative",
    has_single_5choice: bool | None = None,
    has_gnd_or_students: bool | None = None,
    fused_primary_item_ids: Sequence[str] | None = None,
    has_co_primary_fusion: bool | None = None,
    has_secondary_borrowing: bool | None = None,
) -> dict[str, Any]:
    """Strict schema + item-ID + cluster-ID grounding & primary/secondary isolation validator.

    Raises ``ValueError`` with concrete correction instructions on any violation.
    """
    if not isinstance(data, dict):
        raise ValueError("Output must be a JSON object.")

    required_top = [
        "material_format_patterns",
        "discrimination_and_masking",
        "choice_and_statement_architecture",
        "curriculum_gap_and_boundaries",
        "distractor_mechanisms",
        "cross_standard_roles",
        "generation_headroom",
        "blueprint_sampling_hints",
        "blueprint_prompt_card",
    ]
    missing = [k for k in required_top if k not in data]
    if missing:
        raise ValueError(f"Missing required top-level keys: {missing}")

    primary_set = set(primary_item_ids)
    secondary_set = set(secondary_item_ids)
    secondary_only_set = secondary_set - primary_set
    fused_set = set(fused_primary_item_ids) if fused_primary_item_ids is not None else None
    allowed_ids = primary_set | secondary_set
    valid_clusters = set(valid_cluster_ids)

    # 1. Grounding check on ALL evidence_ids (zero hallucinated IDs)
    cited_ids = _collect_all_evidence_ids(data)
    invalid_ids = sorted(set(cited_ids) - allowed_ids)
    if invalid_ids:
        raise ValueError(
            f"Hallucinated/disallowed evidence_ids detected: {invalid_ids}. "
            f"Only cite IDs from: {sorted(allowed_ids)}"
        )

    # 2. Axis-specific structure checks
    mfp = data["material_format_patterns"]
    if not isinstance(mfp, dict) or not isinstance(mfp.get("recurring_combos"), list):
        raise ValueError("material_format_patterns.recurring_combos must be a list.")

    dm = data["discrimination_and_masking"]
    if not isinstance(dm, dict) or not isinstance(dm.get("high_difficulty_mechanisms"), list):
        raise ValueError("discrimination_and_masking.high_difficulty_mechanisms must be a list.")

    csa = data["choice_and_statement_architecture"]
    if not isinstance(csa, dict) or "gnd_or_students" not in csa or "single_5choice" not in csa:
        raise ValueError(
            "choice_and_statement_architecture must be a dict with 'gnd_or_students' and 'single_5choice' keys."
        )

    gnd = csa["gnd_or_students"]
    if has_gnd_or_students is True and gnd is None:
        raise ValueError("gnd_or_students items exist for this standard; gnd_or_students cannot be null.")
    if gnd is not None:
        if not isinstance(gnd, dict):
            raise ValueError("choice_and_statement_architecture.gnd_or_students must be a dict or null.")
        slots = gnd.get("flexible_slot_roles")
        if not isinstance(slots, dict) or not all(
            isinstance(slots.get(k), list) and len(slots[k]) > 0
            for k in ("giyeok_pool", "nieun_pool", "digeut_pool")
        ):
            raise ValueError(
                "gnd_or_students.flexible_slot_roles must contain non-empty lists: giyeok_pool, nieun_pool, digeut_pool."
            )
        if not isinstance(gnd.get("typical_progressions"), list) or not gnd["typical_progressions"]:
            raise ValueError("gnd_or_students.typical_progressions must be a non-empty list.")
        if not isinstance(gnd.get("evidence_ids"), list):
            raise ValueError("gnd_or_students.evidence_ids must be a list.")

    s5 = csa["single_5choice"]
    if has_single_5choice is False and s5 is not None:
        raise ValueError(
            "No single_5choice_other items exist for this standard; "
            "choice_and_statement_architecture.single_5choice MUST be null (do not fabricate)."
        )
    if has_single_5choice is True and s5 is None:
        raise ValueError(
            "single_5choice_other items exist for this standard; "
            "choice_and_statement_architecture.single_5choice must be populated (not null)."
        )
    if s5 is not None:
        if not isinstance(s5, dict) or not isinstance(s5.get("question_structures"), list) or not s5["question_structures"]:
            raise ValueError(
                "single_5choice must be a dict with non-empty question_structures list and summary."
            )
        if not any(x.get("evidence_ids") for x in s5["question_structures"] if isinstance(x, dict)):
            raise ValueError("single_5choice.question_structures must cite real evidence_ids.")
        if not isinstance(s5.get("summary"), str) or not s5["summary"].strip():
            raise ValueError("single_5choice.summary must be a non-empty string.")

    cgb = data["curriculum_gap_and_boundaries"]
    if not isinstance(cgb, dict) or not isinstance(cgb.get("proposition_coverage"), list):
        raise ValueError("curriculum_gap_and_boundaries.proposition_coverage must be a list.")
    if not isinstance(cgb.get("do_not_generate_guardrails"), list) or not cgb["do_not_generate_guardrails"]:
        raise ValueError("curriculum_gap_and_boundaries.do_not_generate_guardrails must be a non-empty list.")
    for entry in cgb["proposition_coverage"]:
        if not isinstance(entry, dict) or entry.get("status") not in VALID_PROP_STATUS:
            raise ValueError(
                f"proposition_coverage entry has invalid status: {entry!r}. "
                f"Expected one of {sorted(VALID_PROP_STATUS)}"
            )
        if len(primary_set) == 0 and entry.get("status") == "tested":
            raise ValueError(
                "Zero-primary standard cannot mark proposition_coverage status='tested'. "
                "Use 'partial_or_secondary' or 'untested_gap'."
            )
        if entry.get("status") == "tested":
            sec_in_tested = sorted(set(str(x) for x in (entry.get("evidence_ids") or [])) & secondary_only_set)
            if sec_in_tested:
                raise ValueError(
                    f"proposition_coverage status='tested' cannot cite secondary-only item IDs: {sec_in_tested}. "
                    "Use primary item IDs for 'tested', or change status to 'partial_or_secondary'."
                )

    dist = data["distractor_mechanisms"]
    if not isinstance(dist, list):
        raise ValueError("distractor_mechanisms must be a list.")

    # 2b. Primary-only isolation on the 4 core trend axes when primary items exist
    if len(primary_set) > 0 and secondary_only_set:
        core_axes = {
            "material_format_patterns": mfp,
            "discrimination_and_masking": dm,
            "choice_and_statement_architecture": csa,
            "distractor_mechanisms": dist,
        }
        leaked: dict[str, list[str]] = {}
        for ax_name, ax_obj in core_axes.items():
            bad = sorted(set(_collect_all_evidence_ids(ax_obj)) & secondary_only_set)
            if bad:
                leaked[ax_name] = bad
        if leaked:
            raise ValueError(
                f"Secondary-only item IDs leaked into core primary trend axes: {leaked}. "
                "Cite secondary-only IDs ONLY in cross_standard_roles.secondary_borrowing "
                "or curriculum_gap_and_boundaries.proposition_coverage (status='partial_or_secondary')."
            )

    # 2c. cross_standard_roles validation (co_primary_fusion & secondary_borrowing)
    csr = data["cross_standard_roles"]
    if not isinstance(csr, dict) or "co_primary_fusion" not in csr or "secondary_borrowing" not in csr:
        raise ValueError(
            "cross_standard_roles must be a dict with 'co_primary_fusion' and 'secondary_borrowing' keys."
        )

    eff_has_fusion = (
        has_co_primary_fusion
        if has_co_primary_fusion is not None
        else (len(fused_set) > 0 if fused_set is not None else None)
    )
    eff_has_sec = (
        has_secondary_borrowing
        if has_secondary_borrowing is not None
        else (len(secondary_set) > 0)
    )

    cpf = csr["co_primary_fusion"]
    if eff_has_fusion is False and cpf is not None:
        raise ValueError(
            "No fused co-primary items exist for this standard; "
            "cross_standard_roles.co_primary_fusion MUST be null."
        )
    if eff_has_fusion is True and cpf is None:
        raise ValueError(
            "Fused co-primary items exist for this standard; "
            "cross_standard_roles.co_primary_fusion must be populated (not null)."
        )
    if cpf is not None:
        if (
            not isinstance(cpf, dict)
            or not isinstance(cpf.get("fusion_patterns"), list)
            or not cpf["fusion_patterns"]
            or not isinstance(cpf.get("summary"), str)
            or not cpf["summary"].strip()
        ):
            raise ValueError(
                "cross_standard_roles.co_primary_fusion must be a dict with non-empty fusion_patterns and summary."
            )
        cpf_ids = _collect_all_evidence_ids(cpf)
        if not cpf_ids:
            raise ValueError("cross_standard_roles.co_primary_fusion must cite real fused evidence_ids.")
        if fused_set is not None:
            bad_cpf = sorted(set(cpf_ids) - fused_set)
            if bad_cpf:
                raise ValueError(
                    f"cross_standard_roles.co_primary_fusion cited non-fused IDs: {bad_cpf}. "
                    f"Allowed fused IDs: {sorted(fused_set)}"
                )

    sb = csr["secondary_borrowing"]
    if eff_has_sec is False and sb is not None:
        raise ValueError(
            "No secondary items exist for this standard; "
            "cross_standard_roles.secondary_borrowing MUST be null."
        )
    if eff_has_sec is True and sb is None:
        raise ValueError(
            "Secondary items exist for this standard; "
            "cross_standard_roles.secondary_borrowing must be populated (not null)."
        )
    if sb is not None:
        if (
            not isinstance(sb, dict)
            or not isinstance(sb.get("borrowing_roles"), list)
            or not sb["borrowing_roles"]
            or not isinstance(sb.get("summary"), str)
            or not sb["summary"].strip()
        ):
            raise ValueError(
                "cross_standard_roles.secondary_borrowing must be a dict with non-empty borrowing_roles and summary."
            )
        sb_ids = _collect_all_evidence_ids(sb)
        if not sb_ids:
            raise ValueError("cross_standard_roles.secondary_borrowing must cite real secondary evidence_ids.")
        bad_sb = sorted(set(sb_ids) - secondary_set)
        if bad_sb:
            raise ValueError(
                f"cross_standard_roles.secondary_borrowing cited non-secondary IDs: {bad_sb}. "
                f"Allowed secondary IDs: {sorted(secondary_set)}"
            )

    # Non-sparse standards must cite real primary/allowed evidence in core axes
    if len(primary_set) > 0:
        if not any(x.get("evidence_ids") for x in mfp["recurring_combos"] if isinstance(x, dict)):
            raise ValueError("Non-zero standard must provide evidence_ids in material_format_patterns.recurring_combos.")
        if not any(x.get("evidence_ids") for x in dm["high_difficulty_mechanisms"] if isinstance(x, dict)):
            raise ValueError("Non-zero standard must provide evidence_ids in discrimination_and_masking.high_difficulty_mechanisms.")
        if not any(x.get("evidence_ids") for x in dist if isinstance(x, dict)):
            raise ValueError("Non-zero standard must provide evidence_ids in distractor_mechanisms.")

    # 3. Generation headroom & cluster ID validation
    gh = data["generation_headroom"]
    if not isinstance(gh, dict):
        raise ValueError("generation_headroom must be a dict.")
    if gh.get("mode") != headroom_mode:
        gh["mode"] = headroom_mode

    referenced_clusters: list[str] = []
    for ang in gh.get("untested_angles") or []:
        if isinstance(ang, dict) and ang.get("target_cluster_id"):
            referenced_clusters.append(str(ang["target_cluster_id"]))
    for cid in gh.get("compatible_borrow_clusters") or []:
        referenced_clusters.append(str(cid))
    for inc in gh.get("incompatible_clusters") or []:
        if isinstance(inc, dict) and inc.get("cluster_id"):
            referenced_clusters.append(str(inc["cluster_id"]))

    # 4. Blueprint sampling hints validation
    bsh = data["blueprint_sampling_hints"]
    if not isinstance(bsh, dict):
        raise ValueError("blueprint_sampling_hints must be a dict.")
    bad_pats = [p for p in (bsh.get("patterns") or []) if p not in VALID_PATTERNS]
    if bad_pats:
        raise ValueError(f"Invalid blueprint_sampling_hints.patterns: {bad_pats}")
    bad_hops = [h for h in (bsh.get("hops") or []) if h not in VALID_HOPS]
    if bad_hops:
        raise ValueError(f"Invalid blueprint_sampling_hints.hops: {bad_hops}")
    bad_puz = [p for p in (bsh.get("puzzle_tiers") or []) if p not in VALID_PUZZLE_TIERS]
    if bad_puz:
        raise ValueError(f"Invalid blueprint_sampling_hints.puzzle_tiers: {bad_puz}")

    for cid in bsh.get("preferred_clusters") or []:
        referenced_clusters.append(str(cid))
    for cid in bsh.get("compatible_borrow_clusters") or []:
        referenced_clusters.append(str(cid))

    bad_clusters = sorted(set(referenced_clusters) - valid_clusters)
    if bad_clusters:
        raise ValueError(
            f"Invalid cluster_ids referenced: {bad_clusters}. "
            f"Valid cluster_ids: {sorted(valid_clusters)}"
        )

    # 5. Prompt card check
    card = data["blueprint_prompt_card"]
    if not isinstance(card, str) or len(card.strip()) < 40:
        raise ValueError("blueprint_prompt_card must be a non-empty Korean summary string (>= 40 chars).")
    if len(card) > 1500:
        raise ValueError(
            f"blueprint_prompt_card is too long ({len(card)} chars > 1500). Keep it compact (<= ~350 tokens)."
        )

    return data


def build_cluster_labeling_prompt(
    cluster_map: Mapping[str, Any],
    exemplar_texts: Mapping[str, dict[str, Any]],
) -> str:
    """Build single prompt to label all clusters (label_ko + borrowing_notes) in full mode."""
    blocks: list[str] = []
    for c in cluster_map["clusters"]:
        ex_lines = []
        for eid in c["exemplar_ids"]:
            it = exemplar_texts.get(eid)
            if it:
                ex_lines.append(
                    f"    * {eid} ({it['primary_standard']}, {it['sub_source']}): "
                    f"{it['stem'][:120]} | mats={','.join(it['materials'][:3])}"
                )
        blocks.append(
            f"- {c['cluster_id']} (n={c['size']}, KICE={c['tier_counts']['kice']}/"
            f"G2={c['tier_counts']['g2']}/G1={c['tier_counts']['g1']}, "
            f"pat={c['dominant_patterns']}, puz={c['puzzle_tier_dist']}, "
            f"hops={c['mean_hops']}, sig_B={c['signature_features']['block_b'][:3]}, "
            f"sig_C={c['signature_features']['block_c'][:3]})\n"
            + "\n".join(ex_lines)
        )

    return f"""당신은 2028 통합과학 수능 문항 원형(archetype) 분류 전문가이다.
아래 Block B+C (30:70) 교차 단원 클러스터 {len(cluster_map['clusters'])}개 각각에 대해
1) `label_ko`: 15~30자 내외의 직관적인 한국어 문항 원형 이름 (Default Korean, allow English)
2) `borrowing_notes`: `{{"fits_when": "...", "avoid_when": "..."}}` (언제 타 단원에 차용하기 좋고, 언제 피해야 하는지 각 1~2문장)
을 작성하여 JSON 객체로 반환하라.

[클러스터 목록]
{chr(10).join(blocks)}

[출력 JSON 스키마 — JSON만 출력]
{{
  "clusters": {{
    "CA_01": {{
      "label_ko": "...",
      "borrowing_notes": {{"fits_when": "...", "avoid_when": "..."}}
    }}
  }}
}}
"""


def validate_cluster_labels(data: Any, valid_cluster_ids: Sequence[str]) -> dict[str, Any]:
    if not isinstance(data, dict) or not isinstance(data.get("clusters"), dict):
        raise ValueError("Output must be a JSON object with a 'clusters' dict.")
    expected = set(valid_cluster_ids)
    got = set(data["clusters"].keys())
    if got != expected:
        raise ValueError(f"Cluster IDs mismatch. Missing={sorted(expected - got)}, Extra={sorted(got - expected)}")
    for cid, entry in data["clusters"].items():
        if not isinstance(entry, dict) or not entry.get("label_ko"):
            raise ValueError(f"{cid} missing non-empty label_ko.")
        bn = entry.get("borrowing_notes")
        if not isinstance(bn, dict) or not bn.get("fits_when") or not bn.get("avoid_when"):
            raise ValueError(f"{cid} borrowing_notes must have fits_when and avoid_when.")
    return data


def run_synthesis(
    *,
    mode: str,
    target_standards: Sequence[str] | None,
    headroom_mode: str,
    concurrency: int,
    model: str,
    db_path: Path,
    standards_path: Path,
    outputs_dir: Path,
) -> dict[str, Any]:
    from barelm import BareLM

    det_stats = json.loads((outputs_dir / "deterministic_stats.json").read_text(encoding="utf-8"))
    cluster_map = json.loads((outputs_dir / "cluster_map.json").read_text(encoding="utf-8"))
    enriched_map = load_standards_enriched_map(standards_path)

    valid_cluster_ids = [c["cluster_id"] for c in cluster_map["clusters"]]
    all_std_stats = det_stats["standards"]
    std_by_id = {s["standard_id"]: s for s in all_std_stats}

    if mode == "pilot":
        chosen_ids = list(target_standards) if target_standards else list(DEFAULT_PILOT_STANDARDS)
    else:
        chosen_ids = [s["standard_id"] for s in all_std_stats]

    missing_stds = [sid for sid in chosen_ids if sid not in std_by_id]
    if missing_stds:
        raise ValueError(f"Unknown standard_ids: {missing_stds}")

    # Collect all item IDs needed across chosen standards (primary + ALL secondary + exemplars)
    needed_item_ids: set[str] = set()
    for sid in chosen_ids:
        st = std_by_id[sid]
        needed_item_ids.update(st["primary_item_ids"])
        needed_item_ids.update(st["secondary_item_ids"])
    if mode == "full":
        for c in cluster_map["clusters"]:
            needed_item_ids.update(c["exemplar_ids"])

    item_texts = load_item_texts_readonly(db_path, sorted(needed_item_ids))

    prompts: list[str] = []
    validators: list[Any] = []
    for sid in chosen_ids:
        st = std_by_id[sid]
        prompts.append(
            build_standard_prompt(
                std_stat=st,
                std_enriched=enriched_map[sid],
                cluster_map=cluster_map,
                item_texts=item_texts,
                headroom_mode=headroom_mode,
            )
        )
        p_ids = list(st["primary_item_ids"])
        f_ids = list(st.get("fused_primary_item_ids") or [])
        s_ids = list(st["secondary_item_ids"])
        eq_choice = st["stats_by_preset"]["equal"]["choice_format_cat"]
        has_s5 = eq_choice.get("single_5choice_other", 0.0) > 0.0
        has_gnd = any(
            eq_choice.get(k, 0.0) > 0.0
            for k in ("bogi_gnd_only", "students_choice_only")
        )
        validators.append(
            lambda data, _p=p_ids, _f=f_ids, _s=s_ids, _s5=has_s5, _gnd=has_gnd: validate_profile_qualitative(
                data,
                primary_item_ids=_p,
                secondary_item_ids=_s,
                valid_cluster_ids=valid_cluster_ids,
                headroom_mode=headroom_mode,
                has_single_5choice=_s5,
                has_gnd_or_students=_gnd,
                fused_primary_item_ids=_f,
                has_co_primary_fusion=len(_f) > 0,
                has_secondary_borrowing=len(_s) > 0,
            )
        )

    qualitative_results: dict[str, dict[str, Any]] = {}
    with BareLM(model=model, concurrency=concurrency) as lm:
        # Use per-item validator cleanly via ThreadPoolExecutor inside BareLM or sequential/concurrent map
        # BareLM.map takes a single validator, so we pass a lightweight worker pool over lm.ask_json
        from concurrent.futures import ThreadPoolExecutor

        def _call_one(idx: int) -> tuple[str, dict[str, Any]]:
            sid = chosen_ids[idx]
            res = lm.ask_json(prompts[idx], validator=validators[idx])
            return sid, res

        with ThreadPoolExecutor(max_workers=max(1, min(concurrency, len(chosen_ids)))) as ex:
            for sid, res in ex.map(_call_one, range(len(chosen_ids))):
                qualitative_results[sid] = res

        if mode == "full":
            cl_prompt = build_cluster_labeling_prompt(cluster_map, item_texts)
            cl_res = lm.ask_json(
                cl_prompt,
                validator=lambda d: validate_cluster_labels(d, valid_cluster_ids),
            )
            for c in cluster_map["clusters"]:
                cid = c["cluster_id"]
                c["label_ko"] = cl_res["clusters"][cid]["label_ko"]
                c["borrowing_notes"] = cl_res["clusters"][cid]["borrowing_notes"]
            (outputs_dir / "cluster_map.json").write_text(
                json.dumps(cluster_map, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        print(lm.summary())

    # Assemble full standard profile records (deterministic layer + qualitative layer)
    profiles: list[dict[str, Any]] = []
    for sid in chosen_ids:
        st = std_by_id[sid]
        qual = qualitative_results[sid]
        profiles.append(
            {
                "standard_id": st["standard_id"],
                "standard_code": st["standard_code"],
                "subject": st["subject"],
                "domain_num": st["domain_num"],
                "domain_name": st["domain_name"],
                "standard_text": st["standard_text"],
                "counts": st["counts"],
                "is_sparse": st["is_sparse"],
                "has_kice": st["has_kice"],
                "primary_item_ids": st["primary_item_ids"],
                "secondary_item_ids": st["secondary_item_ids"],
                "qualitative_sample": st["qualitative_sample"],
                "stats_by_preset": st["stats_by_preset"],
                "kice_vs_mock_divergence": st["kice_vs_mock_divergence"],
                "qualitative": {
                    "material_format_patterns": qual["material_format_patterns"],
                    "discrimination_and_masking": qual["discrimination_and_masking"],
                    "choice_and_statement_architecture": qual["choice_and_statement_architecture"],
                    "curriculum_gap_and_boundaries": qual["curriculum_gap_and_boundaries"],
                    "distractor_mechanisms": qual["distractor_mechanisms"],
                    "cross_standard_roles": qual["cross_standard_roles"],
                    "generation_headroom": qual["generation_headroom"],
                },
                "blueprint_sampling_hints": qual["blueprint_sampling_hints"],
                "blueprint_prompt_card": qual["blueprint_prompt_card"],
            }
        )

    payload = {
        "meta": {
            "mode": mode,
            "headroom_mode": headroom_mode,
            "model": model,
            "active_cluster_method": cluster_map["meta"]["method"],
            "n_profiles": len(profiles),
            "default_tier_preset": det_stats["meta"]["default_tier_preset"],
        },
        "profiles": profiles,
    }

    out_name = "pilot_profiles.json" if mode == "pilot" else "standard_profiles.json"
    out_path = outputs_dir / out_name
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(profiles)} profiles to {out_path}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Stage 2: BareLM qualitative trend profile synthesis + grounding validator."
    )
    parser.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    parser.add_argument(
        "--standards",
        type=str,
        default=",".join(DEFAULT_PILOT_STANDARDS),
        help="Comma-separated standard IDs (used in pilot mode).",
    )
    parser.add_argument(
        "--headroom-mode",
        choices=["conservative", "aggressive"],
        default="conservative",
    )
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--standards-json", type=Path, default=DEFAULT_STANDARDS_PATH)
    parser.add_argument("--outputs-dir", type=Path, default=DEFAULT_OUTPUTS_DIR)
    args = parser.parse_args()

    target_stds = [strip_std_code(s) for s in args.standards.split(",") if s.strip()]
    run_synthesis(
        mode=args.mode,
        target_standards=target_stds,
        headroom_mode=args.headroom_mode,
        concurrency=args.concurrency,
        model=args.model,
        db_path=args.db,
        standards_path=args.standards_json,
        outputs_dir=args.outputs_dir,
    )


if __name__ == "__main__":
    main()
