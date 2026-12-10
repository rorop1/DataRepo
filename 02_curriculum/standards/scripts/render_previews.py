"""Render Markdown preview files in C:/Data/02_curriculum/standards/preview from standards_enriched.json."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(r"C:\Data\02_curriculum\standards")
ENRICHED_PATH = ROOT / "standards_enriched.json"
PREVIEW_DIR = ROOT / "preview"


def _esc_cell(text: str) -> str:
    return str(text).replace("|", r"\|").replace("\n", " ").strip()


def render_standard_md(rec: dict) -> str:
    sid = rec["id"]
    ci = rec.get("core_indicators", {})
    gs = rec.get("generation_scope", {})
    ag = rec.get("audit_guards", {})

    md = [
        f"# [{sid}] {rec['domain_name']} — 보강 루브릭 프리뷰",
        "",
        f"- **성취기준:** {rec['standard_text']}",
        f"- **해설:** {rec['explanation']}",
        "",
        "## 1. Core 지표 (`core_indicators`)",
        f"- **핵심어:** {', '.join(ci.get('curriculum_keywords', []))}",
        f"- **허용 동사:** {', '.join(ci.get('allowed_verbs', []))}",
        "- **핵심 명제:**",
    ]
    for cp in ci.get("core_propositions", []):
        pubs = cp.get("publishers")
        suffix = f" — *{', '.join(pubs)}*" if pubs else ""
        md.append(f"  - ({cp['df']}/5종) {cp['proposition']}{suffix}")

    md += [
        "",
        "## 2. 주변 개념 (`ring_concepts`, `df ≥ 2`)",
        "| 개념 | 유의어/표기 | 출판사 수 | 허용 역할 |",
        "|---|---|---|---|",
    ]
    for rc in rec.get("ring_concepts", []):
        aliases = ", ".join(rc.get("aliases") or []) or "-"
        pubs = rc.get("publishers")
        df_col = f"{rc['df']}/5 ({', '.join(pubs)})" if pubs else f"{rc['df']}/5"
        md.append(
            f"| {_esc_cell(rc['canonical_term'])} | {_esc_cell(aliases)} | "
            f"{_esc_cell(df_col)} | {_esc_cell(rc['allowed_role'])} |"
        )

    md += [
        "",
        "## 3. 시각 자료 Semi-Verbs (`consensus_semi_verbs`, `df ≥ 2`)",
        "| 유형 | Semi-Verb (자료 해석 행위) | 출판사 수 | 대표 자료 예시 | 연결 개념 |",
        "|---|---|---|---|---|",
    ]
    for sv in rec.get("consensus_semi_verbs", []):
        pubs = sv.get("publishers")
        df_col = f"{sv['df']}/5 ({', '.join(pubs)})" if pubs else f"{sv['df']}/5"
        examples = ", ".join(sv.get("example_visuals", [])[:3])
        linked = ", ".join(sv.get("linked_terms", []))
        md.append(
            f"| `{sv['visual_kind']}` | {_esc_cell(sv['canonical_semi_verb'])} | "
            f"{_esc_cell(df_col)} | {_esc_cell(examples)} | {_esc_cell(linked)} |"
        )

    md += [
        "",
        "## 4. 생성기 허용 범위 (`generation_scope` — 100% 긍정, Generator 주입)",
        f"- **허용 정량 상한 (`quant_ceiling`):** {gs.get('quant_ceiling', '')}",
        "- **소재별 허용 깊이 (`allowed_material_depth`):**",
    ]
    for r in gs.get("allowed_material_depth", []):
        md.append(f"  - **{r['material']}** — ✅ {r['allowed']}")
    md += ["- **안전한 `A` 원자료 (`safe_A_facts`):**"]
    md += [f"  - {x}" for x in gs.get("safe_A_facts", [])]
    md += ["- **`A` 설계 원칙 (`A_design_rules`):**"]
    md += [f"  - {x}" for x in gs.get("A_design_rules", [])]

    md += [
        "",
        "## 5. 검수기 전용 경계 (`audit_guards` — Audit/Judge Only, 생성기 미주입)",
        "- **소재별 심화 초과 경계 (`depth_exceeds_boundaries`):**",
    ]
    for r in ag.get("depth_exceeds_boundaries", []):
        md.append(f"  - **{r['material']}** — 🔍 초과 경계: {r['exceeds']}")
    forbidden_depth = ag.get("forbidden_depth", [])
    forbidden_tools = ag.get("forbidden_single_subject_tools", [])
    md += [
        "- **심화 초과 항목 (`forbidden_depth`):** "
        + (" / ".join(forbidden_depth) if forbidden_depth else "(해당 없음)"),
        "- **본 성취기준 직결 단과 도구 (`forbidden_single_subject_tools`):** "
        + (", ".join(forbidden_tools) if forbidden_tools else "(본 성취기준 직결 단과 도구 없음)"),
        "- **교과서 출제선 초과 주의 (`textbook_exceeds_warnings`):**",
    ]
    warnings = ag.get("textbook_exceeds_warnings", [])
    if warnings:
        for w in warnings:
            pubs = ", ".join(w.get("publishers", []))
            md.append(
                f'  - **{w["term_or_topic"]}** ({pubs}): "{w["snippet"]}" → *{w["risk"]}*'
            )
    else:
        md.append("  - (특이 초과 서술 없음)")

    return "\n".join(md) + "\n"


def main() -> None:
    records = json.loads(ENRICHED_PATH.read_text(encoding="utf-8"))
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    before_bytes = 0
    after_bytes = 0
    for rec in records:
        out_path = PREVIEW_DIR / f"{rec['id']}.md"
        if out_path.exists():
            before_bytes += out_path.stat().st_size
        content = render_standard_md(rec)
        out_path.write_text(content, encoding="utf-8")
        after_bytes += out_path.stat().st_size
    delta = after_bytes - before_bytes
    pct = (delta / before_bytes * 100) if before_bytes else 0.0
    print(
        f"Rendered {len(records)} preview files in {PREVIEW_DIR}\n"
        f"Total size: {before_bytes:,}B -> {after_bytes:,}B ({delta:+,}B, {pct:+.1f}%)"
    )


if __name__ == "__main__":
    main()
