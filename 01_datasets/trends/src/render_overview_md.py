"""Render human-reviewable Markdown reports from Stage 1 / Stage 2 outputs.

Supports:
  - ``--mode stage1``: renders ``stage1_summary.md`` from ``deterministic_stats.json`` & ``cluster_map.json``
  - ``--mode pilot``:  renders ``pilot_review.md`` from ``pilot_profiles.json``
  - ``--mode full``:   renders ``trend_overview.md`` + 31 ``standards_md/<std_id>.md``
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

DEFAULT_OUTPUTS_DIR = Path(r"C:\Data\01_datasets\trends\outputs")


def _fmt_dist(dist: Mapping[str, float], top_n: int = 4) -> str:
    if not dist:
        return "-"
    items = list(dist.items())[:top_n]
    return ", ".join(f"`{k}` {v*100:.0f}%" for k, v in items)


def _fmt_ids(ids: Sequence[str]) -> str:
    if not ids:
        return "-"
    return ", ".join(f"`{x}`" for x in ids)


def render_standard_section(profile: Mapping[str, Any], cluster_lookup: Mapping[str, Mapping[str, Any]]) -> str:
    """Render one standard profile into clean, readable Markdown."""
    sid = profile["standard_id"]
    c = profile["counts"]
    q = profile["qualitative"]
    st_anchor = profile["stats_by_preset"]["kice_anchor"]
    st_kice = profile["stats_by_preset"]["kice_only"]
    div = profile["kice_vs_mock_divergence"]
    bsh = profile["blueprint_sampling_hints"]

    def _cl_label(cid: str) -> str:
        cl = cluster_lookup.get(cid)
        if cl and cl.get("label_ko"):
            return f"`{cid}` ({cl['label_ko']})"
        if cl:
            pat = next(iter(cl["dominant_patterns"].keys()), "")
            return f"`{cid}` ({pat}, hops={cl['mean_hops']:.1f})"
        return f"`{cid}`"

    lines: list[str] = [
        f"## {profile['standard_code']} — {profile['subject']} / {profile['domain_name']}",
        "",
        f"> **성취기준:** {profile['standard_text']}",
        "",
        "### 1. 표본 및 결정론 통계 (`kice_anchor` = 3.0 : 1.5 : 0.5)",
        f"- **표본 수:** 주성취 **{c['primary_total']}** (단독 `{c.get('primary_solo', c['primary_total'])}` / 공동주성취 `{c.get('primary_fused', 0)}` | `KICE {c['primary_kice']}` / `G2 {c['primary_g2']}` / `G1 {c['primary_g1']}`) | 부성취 **{c['secondary_total']}** | 희소여부: `{profile['is_sparse']}` | 평가원 유무: `{profile['has_kice']}`",
        f"- **정성분석 입력:** 전문 {profile['qualitative_sample']['total_selected']}문항 (KICE {len(profile['qualitative_sample']['kice_ids'])}, G2 {len(profile['qualitative_sample']['g2_ids'])}, G1 대표 {len(profile['qualitative_sample']['g1_cluster_rep_ids'])}) + G1 커버리지 인덱스 {max(0, c['primary_g1'] - len(profile['qualitative_sample']['g1_cluster_rep_ids']))}문항",
        f"- **풀이유형 (`kice_anchor`):** {_fmt_dist(st_anchor['primary_pattern_4way'])} | **평가원 단독:** {_fmt_dist(st_kice['primary_pattern_4way'])}",
        f"- **퍼즐 티어 (`kice_anchor`):** {_fmt_dist(st_anchor['puzzle_tier'])} | **평균 홉:** `{st_anchor['reasoning_hops']['mean']}` (평가원 `{st_kice['reasoning_hops']['mean']}`)",
        f"- **관측 클러스터 (`kice_anchor`):** {_fmt_dist(st_anchor['observed_clusters'], top_n=5)}",
        f"- **평가원 vs 학평 괴리:** `comparable={div['comparable']}`, `is_divergent={div['is_divergent']}`, `hops_delta={div['hops_delta']}`, `pattern_tvd={div['pattern_tvd']}`, `puzzle_tier_tvd={div['puzzle_tier_tvd']}`",
        "",
        "### 2. 자료·형식 패턴 (`material_format_patterns`)",
        f"- **요약:** {q['material_format_patterns']['summary']}",
    ]
    for rc in q["material_format_patterns"].get("recurring_combos", []):
        lines.append(f"- **반복 조합:** {rc['pattern']} ({_fmt_ids(rc.get('evidence_ids', []))})")
    for eq in q["material_format_patterns"].get("external_quantities_or_contexts", []):
        lines.append(
            f"- **외부 물리량·소재:** **{eq['quantity_or_context']}** — {eq['role']} ({_fmt_ids(eq.get('evidence_ids', []))})"
        )

    lines.extend(
        [
            "",
            "### 3. 변별·은닉 메커니즘 (`discrimination_and_masking`)",
            f"- **요약:** {q['discrimination_and_masking']['summary']}",
            f"- **평가원 vs 학평 대비:** {q['discrimination_and_masking']['kice_vs_mock_contrast']}",
        ]
    )
    for hm in q["discrimination_and_masking"].get("high_difficulty_mechanisms", []):
        lines.append(f"- **고변별 장치:** {hm['mechanism']} ({_fmt_ids(hm.get('evidence_ids', []))})")

    csa = q["choice_and_statement_architecture"]
    lines.extend(["", "### 4. 선지·질문 구조 (`choice_and_statement_architecture`)"])
    gnd = csa.get("gnd_or_students")
    if gnd:
        slots = gnd["flexible_slot_roles"]
        lines.extend(
            [
                "- **[ㄱ/ㄴ/ㄷ · 학생 A·B·C 트랙]**",
                f"  - **ㄱ 풀:** {' / '.join(slots['giyeok_pool'])}",
                f"  - **ㄴ 풀:** {' / '.join(slots['nieun_pool'])}",
                f"  - **ㄷ 풀:** {' / '.join(slots['digeut_pool'])}",
                f"  - **빈출 전개 흐름:** {' ; '.join(gnd['typical_progressions'])} ({_fmt_ids(gnd.get('evidence_ids', []))})",
            ]
        )
    else:
        lines.append("- **[ㄱ/ㄴ/ㄷ · 학생 A·B·C 트랙]:** `null` (해당 형식 기출 없음)")

    s5 = csa.get("single_5choice")
    if s5:
        lines.append(f"- **[단일 5지선다 트랙]** {s5['summary']}")
        for qs in s5.get("question_structures", []):
            lines.append(f"  - {qs['structure']} ({_fmt_ids(qs.get('evidence_ids', []))})")
    else:
        lines.append("- **[단일 5지선다 트랙]:** `null` (해당 형식 기출 없음)")

    lines.extend(
        [
            "",
            "### 5. 교육과정 커버리지 공백 및 금지 경계 (`curriculum_gap_and_boundaries`)",
            "",
            "| 상태 | 핵심 명제 (`standards_enriched`) | 근거 문항 ID |",
            "|---|---|---|",
        ]
    )
    cgb = q["curriculum_gap_and_boundaries"]
    status_badge = {
        "tested": "`tested`",
        "partial_or_secondary": "`partial_or_secondary`",
        "untested_gap": "**`untested_gap`**",
    }
    for prop in cgb.get("proposition_coverage", []):
        st_lbl = status_badge.get(prop["status"], f"`{prop['status']}`")
        lines.append(f"| {st_lbl} | {prop['proposition']} | {_fmt_ids(prop.get('evidence_ids', []))} |")

    lines.extend(
        [
            "",
            f"- **금지 심화 경계 근접도:** {cgb['forbidden_depth_proximity']}",
            "- **출제 금지 가드레일 (`do_not_generate_guardrails`):**",
        ]
    )
    for g in cgb.get("do_not_generate_guardrails", []):
        lines.append(f"  - {g}")

    lines.extend(["", "### 6. 오답 선지 구성 패턴 (`distractor_mechanisms`)"])
    for dm in q.get("distractor_mechanisms", []):
        lines.append(
            f"- **{dm['pattern']}:** {dm['example_summary']} ({_fmt_ids(dm.get('evidence_ids', []))})"
        )

    csr = q.get("cross_standard_roles") or {}
    lines.extend(["", "### 7. 타 단원 융합 및 부성취 차용 역할 (`cross_standard_roles`)"])
    cpf = csr.get("co_primary_fusion")
    if cpf:
        lines.append(f"- **[공동 주성취 융합 (`co_primary_fusion`)]** {cpf['summary']}")
        for fp in cpf.get("fusion_patterns", []):
            lines.append(
                f"  - 파트너 `{fp.get('partner_standard', '-')}`: {fp.get('mechanism', '')} ({_fmt_ids(fp.get('evidence_ids', []))})"
            )
    else:
        lines.append("- **[공동 주성취 융합 (`co_primary_fusion`)]:** `null` (공동 주성취 문항 없음)")

    sb = csr.get("secondary_borrowing")
    if sb:
        lines.append(f"- **[부성취 타 단원 차용 (`secondary_borrowing`)]** {sb['summary']}")
        for br in sb.get("borrowing_roles", []):
            lines.append(
                f"  - 주성취 `{br.get('host_primary_standard', '-')}` 문항 내 역할: {br.get('role', '')} ({_fmt_ids(br.get('evidence_ids', []))})"
            )
    else:
        lines.append("- **[부성취 타 단원 차용 (`secondary_borrowing`)]:** `null` (부성취 차용 문항 없음)")

    gh = q["generation_headroom"]
    lines.extend(
        [
            "",
            f"### 8. 신규 출제 여백 및 클러스터 호환성 (`generation_headroom`, mode=`{gh['mode']}`)",
            f"- **차용 호환 클러스터:** {', '.join(_cl_label(cid) for cid in gh.get('compatible_borrow_clusters', [])) or '-'}",
        ]
    )
    for ang in gh.get("untested_angles", []):
        lines.append(
            f"- **신규 여백 ({_cl_label(ang['target_cluster_id'])}):** {ang['angle']} — *{ang['rationale']}*"
        )
    for inc in gh.get("incompatible_clusters", []):
        lines.append(f"- **차용 비추천 ({_cl_label(inc['cluster_id'])}):** {inc['reason']}")

    lines.extend(
        [
            "",
            "### 9. 다운스트림 블루프린트 힌트 & 프롬프트 카드",
            f"- **Sampling Hints:** `patterns={bsh['patterns']}`, `hops={bsh['hops']}`, `puzzle_tiers={bsh['puzzle_tiers']}`, `preferred={bsh['preferred_clusters']}`, `borrow={bsh['compatible_borrow_clusters']}`",
            "",
            "```text",
            profile["blueprint_prompt_card"].strip(),
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def render_pilot_review(outputs_dir: Path, out_name: str = "pilot_review.md") -> Path:
    pilot = json.loads((outputs_dir / "pilot_profiles.json").read_text(encoding="utf-8"))
    cmap = json.loads((outputs_dir / "cluster_map.json").read_text(encoding="utf-8"))
    cluster_lookup = {c["cluster_id"]: c for c in cmap["clusters"]}

    meta = pilot["meta"]
    n_pilot = len(pilot["profiles"])
    lines: list[str] = [
        f"# Stage 2a Pilot Review Report ({n_pilot} Representative Standards)",
        "",
        f"- **Model:** `{meta['model']}` | **Headroom Mode:** `{meta['headroom_mode']}` | **Cluster Method:** `{meta['active_cluster_method']}` (k={len(cmap['clusters'])})",
        "- **Status 정의:** `tested` (주성취 핵심 직접 출제) / `partial_or_secondary` (주성취 부분·부수 언급 또는 부성취 전용) / `untested_gap` (미출제 공백)",
        "- **입력 & 격리 정책 (방안 A):** 주성취(`kice`·`g2` 전체 + `g1` 클러스터 대표 전문 + 나머지 `g1` 1줄 인덱스) / 부성취(`kice`·`g2` 전문 + `g1` 1줄 인덱스, 핵심 4축 Validator 격리)",
        "",
        "## 요약 비교표",
        "",
        "| 성취기준 | 주성취 (단+융 / K·G2·G1) | 부성취 (K·G2·G1) | 융합/부성취 축 | 5지선다 축 | 명제 (T/P·S/Gap) | 괴리 | 대표 여백 클러스터 |",
        "|---|---:|---:|:---:|:---:|---:|:---:|---|",
    ]
    for p in pilot["profiles"]:
        c = p["counts"]
        props = p["qualitative"]["curriculum_gap_and_boundaries"]["proposition_coverage"]
        n_t = sum(1 for x in props if x["status"] == "tested")
        n_ps = sum(1 for x in props if x["status"] == "partial_or_secondary")
        n_g = sum(1 for x in props if x["status"] == "untested_gap")
        div_flag = "YES" if p["kice_vs_mock_divergence"]["is_divergent"] else ("N/A" if not p["kice_vs_mock_divergence"]["comparable"] else "no")
        ang_cids = ", ".join(
            dict.fromkeys(a["target_cluster_id"] for a in p["qualitative"]["generation_headroom"]["untested_angles"])
        )
        csr = p["qualitative"].get("cross_standard_roles") or {}
        csr_str = f"{'O' if csr.get('co_primary_fusion') else 'null'} / {'O' if csr.get('secondary_borrowing') else 'null'}"
        s5_str = "O" if p["qualitative"]["choice_and_statement_architecture"].get("single_5choice") else "null"
        lines.append(
            f"| `{p['standard_id']}` | {c['primary_total']} ({c.get('primary_solo', c['primary_total'])}+{c.get('primary_fused', 0)} / {c['primary_kice']}·{c['primary_g2']}·{c['primary_g1']}) | "
            f"{c['secondary_total']} ({c['secondary_kice']}·{c['secondary_g2']}·{c['secondary_g1']}) | "
            f"`{csr_str}` | `{s5_str}` | {n_t}/{n_ps}/**{n_g}** | {div_flag} | `{ang_cids}` |"
        )

    lines.append("\n---\n")
    for p in pilot["profiles"]:
        lines.append(render_standard_section(p, cluster_lookup))
        lines.append("---\n")

    out_path = outputs_dir / out_name
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def render_full_overview(outputs_dir: Path) -> Path:
    full = json.loads((outputs_dir / "standard_profiles.json").read_text(encoding="utf-8"))
    cmap = json.loads((outputs_dir / "cluster_map.json").read_text(encoding="utf-8"))
    cluster_lookup = {c["cluster_id"]: c for c in cmap["clusters"]}

    std_md_dir = outputs_dir / "standards_md"
    std_md_dir.mkdir(parents=True, exist_ok=True)
    for p in full["profiles"]:
        content = render_standard_section(p, cluster_lookup)
        (std_md_dir / f"{p['standard_id']}.md").write_text(content, encoding="utf-8")

    # Domain x Cluster matrix
    cluster_ids = [c["cluster_id"] for c in cmap["clusters"]]
    dom_names: dict[int, str] = {}
    dom_cl_counts: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for p in full["profiles"]:
        dnum = p["domain_num"]
        dom_names[dnum] = p["domain_name"]
        # Use raw equal counts via cluster_map member mapping? Use primary_item_ids -> item_to_cluster
        for iid in p["primary_item_ids"]:
            cid = cmap["item_to_cluster"][iid]
            dom_cl_counts[dnum][cid] += 1

    lines: list[str] = [
        "# 2028 통합과학 출제 경향 통합 개요 (`trend_overview.md`)",
        "",
        f"- **Model:** `{full['meta']['model']}` | **Headroom Mode:** `{full['meta']['headroom_mode']}` | **Active Clustering:** `{cmap['meta']['method']}` (k={len(cluster_ids)})",
        "",
        "## 1. 6대단원 × Block B+C 클러스터 분포 매트릭스 (N=287)",
        "",
        "| 대단원 | " + " | ".join(cluster_ids) + " | 합계 |",
        "|---|" + "|".join(["---:"] * len(cluster_ids)) + "|---:|",
    ]
    for dnum in sorted(dom_names.keys()):
        row_vals = [dom_cl_counts[dnum].get(cid, 0) for cid in cluster_ids]
        lines.append(
            f"| {dnum}. {dom_names[dnum]} | "
            + " | ".join(str(v) if v > 0 else "." for v in row_vals)
            + f" | **{sum(row_vals)}** |"
        )

    lines.extend(
        [
            "",
            "## 2. 14개 Block B+C 문항 원형 클러스터 카탈로그",
            "",
            "| ID | 한국어 원형 라벨 | 문항수 (K/G2/G1) | 주요 풀이 | 평균 홉 | 차용 적합 / 비추천 |",
            "|---|---|---:|---|---:|---|",
        ]
    )
    for c in cmap["clusters"]:
        tc = c["tier_counts"]
        bn = c.get("borrowing_notes") or {}
        bn_str = f"적합: {bn.get('fits_when', '-')} / 회피: {bn.get('avoid_when', '-')}"
        dom_pat = next(iter(c["dominant_patterns"].keys()), "-")
        lines.append(
            f"| `{c['cluster_id']}` | {c.get('label_ko') or '-'} | {c['size']} ({tc['kice']}/{tc['g2']}/{tc['g1']}) | "
            f"`{dom_pat}` | {c['mean_hops']:.2f} | {bn_str} |"
        )

    lines.extend(
        [
            "",
            "## 3. 31개 성취기준 1줄 요약표 (클릭하여 상세 보기)",
            "",
            "| 성취기준 | 대단원 | 주(K/G2/G1) / 부 | 주요 풀이 (`kice_anchor`) | 명제 (T/P·S/Gap) | 괴리 | 핵심 요약 |",
            "|---|---|---:|---|---|---|",
        ]
    )
    for p in full["profiles"]:
        c = p["counts"]
        st_a = p["stats_by_preset"]["kice_anchor"]
        top_pat = next(iter(st_a["primary_pattern_4way"].keys()), "-")
        props = p["qualitative"]["curriculum_gap_and_boundaries"]["proposition_coverage"]
        n_t = sum(1 for x in props if x["status"] == "tested")
        n_ps = sum(1 for x in props if x["status"] == "partial_or_secondary")
        n_g = sum(1 for x in props if x["status"] == "untested_gap")
        div_flag = "YES" if p["kice_vs_mock_divergence"]["is_divergent"] else "-"
        summary = p["qualitative"]["material_format_patterns"]["summary"].replace("\n", " ")[:90]
        lines.append(
            f"| [{p['standard_id']}](standards_md/{p['standard_id']}.md) | {p['domain_num']}.{p['domain_name']} | "
            f"{c['primary_total']}({c['primary_kice']}/{c['primary_g2']}/{c['primary_g1']}) / {c['secondary_total']} | "
            f"`{top_pat}` | {n_t}/{n_ps}/**{n_g}** | {div_flag} | {summary} |"
        )

    out_path = outputs_dir / "trend_overview.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def render_stage1_summary(outputs_dir: Path, out_name: str = "stage1_summary.md") -> Path:
    """Render a readable Markdown report directly from Stage 1 deterministic outputs."""
    ds = json.loads((outputs_dir / "deterministic_stats.json").read_text(encoding="utf-8"))
    cm = json.loads((outputs_dir / "cluster_map.json").read_text(encoding="utf-8"))

    meta = ds["meta"]
    standards = ds["standards"]
    clusters = cm["clusters"]
    diag = cm["diagnostics"]
    cluster_ids = [c["cluster_id"] for c in clusters]

    sparse_sids = [s["standard_id"] for s in standards if s["is_sparse"]]
    no_kice_sids = [s["standard_id"] for s in standards if not s["has_kice"]]
    divergent_stds = [s for s in standards if s["kice_vs_mock_divergence"]["is_divergent"]]

    def _fmt_choice_short(dist: Mapping[str, float]) -> str:
        if not dist:
            return "-"
        b = dist.get("bogi_gnd_only", 0.0) * 100
        st = dist.get("students_choice_only", 0.0) * 100
        s5 = dist.get("single_5choice_other", 0.0) * 100
        parts = []
        if b > 0:
            parts.append(f"ㄱㄴㄷ {b:.0f}%")
        if st > 0:
            parts.append(f"학생 {st:.0f}%")
        if s5 > 0:
            parts.append(f"5지 {s5:.0f}%")
        return " / ".join(parts) if parts else "-"

    def _top_kv(dist: Mapping[str, float], top_n: int = 2) -> str:
        if not dist:
            return "-"
        items = list(dist.items())[:top_n]
        return ", ".join(f"`{k}` {v*100:.0f}%" for k, v in items)

    def _top_counts(counts_map: Mapping[str, int], total: int, top_n: int = 2) -> str:
        if not counts_map or total <= 0:
            return "-"
        items = list(counts_map.items())[:top_n]
        return ", ".join(f"`{k}` {v}건({v/total*100:.0f}%)" for k, v in items)

    def _fmt_f2(val: float | None) -> str:
        return f"{val:.2f}" if val is not None else "-"

    tc_g = meta["global_tier_counts"]
    lines: list[str] = [
        "# Stage 1 결정론 통계 & Block B+C 클러스터링 리포트",
        "",
        "## 0. 글로벌 요약",
        "",
        "| 항목 | 값 |",
        "|---|---|",
        f"| 벡터 스키마 / 공동주성취 정책 | `{meta['vector_schema']}` / `{meta['co_primary_policy']}` (단독 + 융합 모두 1.0 반영) |",
        f"| 전체 문항 수 / 주성취 총 배정 수 | **{meta['total_items']}문항** (단독 `{meta['total_items'] - meta['n_fused_items']}` + 공동주성취 `{meta['n_fused_items']}`) → 총 주성취 배정 **{meta['total_primary_assignments']}건** |",
        f"| 시험 티어 분포 | `KICE {tc_g['kice']}` / `G2 {tc_g['g2']}` / `G1 {tc_g['g1']}` |",
        f"| 기본 가중 프리셋 | `kice_anchor` (`3.0 : 1.5 : 0.5`) |",
        f"| 활성 클러스터링 | `{cm['meta']['method']}` (k={len(clusters)}, cosine sil=`{diag['silhouette_cosine']:.4f}`, min={diag['min_size']}, max={diag['max_size']} [{diag['max_share']*100:.1f}%], purity=`{diag['pattern_purity']*100:.1f}%`) |",
        f"| 희소 성취기준 (`primary <= 3`) | {len(sparse_sids)}개: {_fmt_ids(sparse_sids)} |",
        f"| 평가원 미출제 성취기준 (`KICE = 0`) | {len(no_kice_sids)}개: {_fmt_ids(no_kice_sids)} |",
        f"| 평가원 vs 학평 괴리 감지 | {len(divergent_stds)}개: {_fmt_ids([s['standard_id'] for s in divergent_stds])} |",
        "",
        "---",
        "",
        "## 1. 31개 성취기준별 결정론 통계 요약 (`kice_anchor` 기준)",
        "",
        "> **표기:** `주(단독+융합)` = 주성취 총합(단독/공동주성취) | `선지(equal)` = 원표본 선지형식 비율 | `홉(전/K)` = `kice_anchor` 평균 홉 / `kice_only` 평균 홉",
        "",
        "| 성취기준 | 대단원 | 주(단+융) | K/G2/G1 | 부 | 선지형식 (`equal`) | 주요 풀이 (`kice_anchor`) | 퍼즐 (`kice_anchor`) | 홉(전/K) | 괴리 | 주요 클러스터 |",
        "|---|---|---:|---:|---:|---|---|---|---:|:---:|---|",
    ]

    for s in standards:
        c = s["counts"]
        st_a = s["stats_by_preset"]["kice_anchor"]
        st_k = s["stats_by_preset"]["kice_only"]
        st_e = s["stats_by_preset"]["equal"]
        div = s["kice_vs_mock_divergence"]
        h_all = st_a["reasoning_hops"]["mean"]
        h_kice = st_k["reasoning_hops"]["mean"]
        h_str = f"{_fmt_f2(h_all)} / {_fmt_f2(h_kice)}"
        div_flag = "**YES**" if div["is_divergent"] else ("-" if div["comparable"] else "N/A")
        fused_str = f"{c['primary_total']} ({c['primary_solo']}+{c['primary_fused']})"
        lines.append(
            f"| `{s['standard_id']}` | {s['domain_num']}.{s['domain_name']} | {fused_str} | "
            f"{c['primary_kice']}/{c['primary_g2']}/{c['primary_g1']} | {c['secondary_total']} | "
            f"{_fmt_choice_short(st_e['choice_format_cat'])} | "
            f"{_top_kv(st_a['primary_pattern_4way'], 2)} | "
            f"{_top_kv(st_a['puzzle_tier'], 2)} | {h_str} | {div_flag} | "
            f"{_top_kv(st_a['observed_clusters'], 2)} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. 평가원 vs 학평 괴리 감지 성취기준 (`is_divergent = True`)",
            "",
            "| 성취기준 | 대단원 | K/G2/G1 | `hops_delta` (KICE-Mock) | `pattern_tvd` | `puzzle_tier_tvd` | 평가원 주요 풀이 | 학평 주요 풀이 (`equal`) |",
            "|---|---|---:|---:|---:|---:|---|---|",
        ]
    )
    for s in divergent_stds:
        c = s["counts"]
        div = s["kice_vs_mock_divergence"]
        st_k = s["stats_by_preset"]["kice_only"]
        st_e = s["stats_by_preset"]["equal"]
        lines.append(
            f"| `{s['standard_id']}` | {s['domain_num']}.{s['domain_name']} | "
            f"{c['primary_kice']}/{c['primary_g2']}/{c['primary_g1']} | "
            f"{div['hops_delta']:+.2f} | {div['pattern_tvd']:.2f} | {div['puzzle_tier_tvd']:.2f} | "
            f"{_top_kv(st_k['primary_pattern_4way'], 2)} | {_top_kv(st_e['primary_pattern_4way'], 2)} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            f"## 3. Block B+C 문항 원형 클러스터 카탈로그 (`{cm['meta']['method']}`, k={len(clusters)})",
            "",
            "| ID | 문항수 (비중) | K/G2/G1 | 주요 풀이유형 | 퍼즐 티어 분포 | 평균 홉 | 복합종합 | 핵심 시그니처 피처 | 대표 문항 ID |",
            "|---|---:|---:|---|---|---:|---:|---|---|",
        ]
    )
    for cl in clusters:
        tc = cl["tier_counts"]
        sf = cl["signature_features"]
        sig_b = ", ".join(f"`{x['dim']}`" for x in sf.get("block_b", [])[:2])
        sig_c = ", ".join(f"`{x['dim']}`" for x in sf.get("block_c", [])[:2])
        sigs = f"B: {sig_b or '-'} / C: {sig_c or '-'}"
        ex = ", ".join(f"`{x}`" for x in cl["exemplar_ids"][:3])
        lines.append(
            f"| `{cl['cluster_id']}` | {cl['size']} ({cl['share']*100:.1f}%) | "
            f"{tc['kice']}/{tc['g2']}/{tc['g1']} | "
            f"{_top_counts(cl['dominant_patterns'], cl['size'], 2)} | "
            f"{_top_counts(cl['puzzle_tier_dist'], cl['size'], 2)} | "
            f"{cl['mean_hops']:.2f} | {cl['multi_synthesis_rate']*100:.0f}% | "
            f"{sigs} | {ex} |"
        )

    # Domain x Cluster matrix from cluster.domain_spread
    dom_names: dict[int, str] = {}
    for s in standards:
        dom_names[s["domain_num"]] = s["domain_name"]
    dom_cl_counts: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for cl in clusters:
        cid = cl["cluster_id"]
        for dkey, cnt in cl["domain_spread"].get("domains", {}).items():
            dnum = int(str(dkey).split(".")[0])
            dom_cl_counts[dnum][cid] += int(cnt)

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. 6대단원 × 14클러스터 분포 매트릭스 (N=287)",
            "",
            "| 대단원 | " + " | ".join(cluster_ids) + " | 합계 |",
            "|---|" + "|".join(["---:"] * len(cluster_ids)) + "|---:|",
        ]
    )
    for dnum in sorted(dom_names.keys()):
        row_vals = [dom_cl_counts[dnum].get(cid, 0) for cid in cluster_ids]
        lines.append(
            f"| {dnum}. {dom_names[dnum]} | "
            + " | ".join(str(v) if v > 0 else "." for v in row_vals)
            + f" | **{sum(row_vals)}** |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 5. 31개 성취기준 상세 통계 (프리셋 비교 · 자료형식 · 융합/부성취 파트너)",
            "",
        ]
    )
    for s in standards:
        c = s["counts"]
        st_a = s["stats_by_preset"]["kice_anchor"]
        st_f = s["stats_by_preset"]["fullrange_focus"]
        st_k = s["stats_by_preset"]["kice_only"]
        st_e = s["stats_by_preset"]["equal"]
        partners = s.get("co_primary_partners") or {}
        partners_str = (
            ", ".join(f"`{k}` ({v}문항)" for k, v in partners.items()) if partners else "없음"
        )
        sec_co = st_a.get("secondary_cooccurrence") or {}
        sec_str = _top_kv(sec_co, 4) if sec_co else "없음"
        mats = st_a.get("materials") or {}
        mats_str = _top_kv(mats, 5) if mats else "-"
        qs = s["qualitative_sample"]

        def _fmt_pct(val: float | None) -> str:
            return f"{val*100:.0f}%" if val is not None else "-"

        lines.extend(
            [
                f"### {s['standard_code']} — {s['subject']} / {s['domain_name']}",
                f"> {s['standard_text']}",
                "",
                f"- **표본:** 주성취 **{c['primary_total']}** (단독 `{c['primary_solo']}` / 공동주성취 `{c['primary_fused']}` | `KICE {c['primary_kice']}` / `G2 {c['primary_g2']}` / `G1 {c['primary_g1']}`) | 부성취 **{c['secondary_total']}** | `is_sparse={s['is_sparse']}`, `has_kice={s['has_kice']}`",
                f"- **Stage 2 정성입력 샘플:** 전문 `{qs['total_selected']}`문항 (KICE `{len(qs['kice_ids'])}`, G2 `{len(qs['g2_ids'])}`, G1 클러스터 대표 `{len(qs['g1_cluster_rep_ids'])}`)",
                f"- **공동주성취 융합 파트너:** {partners_str}",
                f"- **주요 자료형식 (`kice_anchor`):** {mats_str}",
                f"- **선지형식 (`equal`):** {_fmt_choice_short(st_e['choice_format_cat'])} | **은닉모드 (`kice_anchor`):** {_top_kv(st_a['masking_mode'], 3)}",
                f"- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `{_fmt_pct(st_a['solve_multi_synthesis_rate'])}` / 정량 `{_fmt_pct(st_a['demand_quant_compare_rate'])}` / 인과 `{_fmt_pct(st_a['demand_causal_predict_rate'])}`",
                f"- **부성취 동시출현 (`kice_anchor`):** {sec_str}",
                f"- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={st_a['ess']}, hops={st_a['reasoning_hops']['mean']}) | `fullrange_focus` (ESS={st_f['ess']}, hops={st_f['reasoning_hops']['mean']}) | `kice_only` (ESS={st_k['ess']}, hops={st_k['reasoning_hops']['mean']}) | `equal` (ESS={st_e['ess']}, hops={st_e['reasoning_hops']['mean']})",
                "",
            ]
        )

    out_path = outputs_dir / out_name
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Markdown review reports from Stage 1 / Stage 2 outputs.")
    parser.add_argument("--outputs-dir", type=Path, default=DEFAULT_OUTPUTS_DIR)
    parser.add_argument("--mode", choices=["stage1", "pilot", "full"], default="full")
    parser.add_argument("--pilot-out-name", type=str, default="pilot_review.md")
    parser.add_argument("--stage1-out-name", type=str, default="stage1_summary.md")
    args = parser.parse_args()

    if args.mode == "stage1":
        out = render_stage1_summary(args.outputs_dir, out_name=args.stage1_out_name)
        print(f"Wrote Stage 1 summary Markdown to {out}")
    elif args.mode == "pilot":
        out = render_pilot_review(args.outputs_dir, out_name=args.pilot_out_name)
        print(f"Wrote pilot review Markdown to {out}")
    else:
        out = render_full_overview(args.outputs_dir)
        print(f"Wrote full overview Markdown to {out}")


if __name__ == "__main__":
    main()
