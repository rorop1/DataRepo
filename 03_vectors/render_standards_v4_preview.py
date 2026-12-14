"""Render all remaining `standards` fields in unified_v4_287.db to Markdown preview files."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3

DB_PATH = Path(r"C:\Data\03_vectors\unified_v4_287.db")
OUT_DIR = Path(r"C:\Data\02_curriculum\standards\preview_v4")


def _esc(val: object) -> str:
    return str(val).replace("|", r"\|").replace("\n", " ")


def render_all() -> dict[str, object]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM standards ORDER BY id").fetchall()]
    conn.close()

    total_bytes = 0
    for r in rows:
        sid = r["id"]
        subj = r["subject"]
        pid = r["parent_id"]
        dom = r["domain"]
        stxt = r["standard_text"]
        expl = r["explanation"]
        ia = json.loads(r["inquiry_activities_json"])
        ci = json.loads(r["core_indicators_json"])
        rc = json.loads(r["ring_concepts_json"])
        sv = json.loads(r["consensus_semi_verbs_json"])
        gs = json.loads(r["generation_scope_json"])
        ag = json.loads(r["audit_guards_json"])

        lines: list[str] = []
        lines.append(f"# [{sid}] {dom} — v4 DB 전체 필드 프리뷰")
        lines.append("")
        lines.append("## 0. 기본 메타 (`standards` 스칼라 컬럼 + `inquiry_activities`)")
        lines.append(f"- **id:** `{sid}`")
        lines.append(f"- **subject:** `{subj}`")
        lines.append(f"- **parent_id:** `{pid}`")
        lines.append(f"- **domain:** {dom}")
        lines.append(f"- **standard_text:** {stxt}")
        lines.append(f"- **explanation:** {expl if expl is not None else '(null)'}")
        lines.append(f"- **inquiry_activities (`{len(ia)}`건):**")
        if ia:
            for item in ia:
                if isinstance(item, dict):
                    sw = ", ".join(item.get("shared_with") or []) or "[]"
                    lines.append(f"  - `{item.get('id', '')}` {item.get('text', '')} (shared_with: {sw})")
                else:
                    lines.append(f"  - {item}")
        else:
            lines.append("  - (빈 배열 `[]`)")
        lines.append("")

        lines.append("## 1. Core 지표 (`core_indicators`)")
        kws = ci.get("curriculum_keywords") or []
        lines.append(f"- **핵심어 (`curriculum_keywords`, {len(kws)}개):** " + (", ".join(kws) if kws else "(없음)"))
        props = ci.get("core_propositions") or []
        lines.append(f"- **핵심 명제 (`core_propositions`, {len(props)}개):**")
        for p in props:
            lines.append(f"  - ({p.get('df', '?')}/5종) {p.get('proposition', '')}")
        extra_ci = {k: v for k, v in ci.items() if k not in ("curriculum_keywords", "core_propositions")}
        if extra_ci:
            lines.append(f"- **기타 잔여 키 (`core_indicators`):** `{json.dumps(extra_ci, ensure_ascii=False)}`")
        lines.append("")

        lines.append(f"## 2. 주변 개념 (`ring_concepts`, {len(rc)}개)")
        lines.append("| 개념 (`canonical_term`) | 유의어/표기 (`aliases`) | 출판사 수 (`df`) | 허용 역할 (`allowed_role`) | 기타 키 (`visual_kind`/`visual_hint` 등) |")
        lines.append("|---|---|---|---|---|")
        for c in rc:
            al = ", ".join(c.get("aliases") or []) or "-"
            extras = {k: v for k, v in c.items() if k not in ("canonical_term", "aliases", "df", "allowed_role")}
            ex_str = json.dumps(extras, ensure_ascii=False) if extras else "-"
            lines.append(
                f"| {_esc(c.get('canonical_term', ''))} | {_esc(al)} | {c.get('df', '?')}/5 | {_esc(c.get('allowed_role', ''))} | {_esc(ex_str)} |"
            )
        lines.append("")

        lines.append(f"## 3. 시각 자료 Semi-Verbs (`consensus_semi_verbs`, {len(sv)}개)")
        lines.append("| 유형 (`visual_kind`) | Semi-Verb (`canonical_semi_verb`) | 출판사 수 (`df`) | 대표 자료 예시 (`example_visuals`) | 연결 개념 (`linked_terms`) |")
        lines.append("|---|---|---|---|---|")
        for v in sv:
            evs = ", ".join(v.get("example_visuals") or []) or "-"
            lts = ", ".join(v.get("linked_terms") or []) or "-"
            lines.append(
                f"| `{_esc(v.get('visual_kind', ''))}` | {_esc(v.get('canonical_semi_verb', ''))} | {v.get('df', '?')}/5 | {_esc(evs)} | {_esc(lts)} |"
            )
        lines.append("")

        lines.append("## 4. 생성기 허용 범위 (`generation_scope`)")
        lines.append(f"- **허용 정량 상한 (`quant_ceiling`):** {gs.get('quant_ceiling', '(없음)')}")
        amd = gs.get("allowed_material_depth") or []
        lines.append(f"- **소재별 허용 깊이 (`allowed_material_depth`, {len(amd)}개):**")
        for m in amd:
            lines.append(f"  - **{m.get('material', '')}** — ✅ {m.get('allowed', '')}")
        saf = gs.get("safe_A_facts") or []
        lines.append(f"- **안전한 `A` 원자료 (`safe_A_facts`, {len(saf)}개):**")
        for f in saf:
            lines.append(f"  - {f}")
        adr = gs.get("A_design_rules") or []
        lines.append(f"- **`A` 설계 원칙 (`A_design_rules`, {len(adr)}개):**")
        for d in adr:
            lines.append(f"  - {d}")
        extra_gs = {
            k: v
            for k, v in gs.items()
            if k not in ("quant_ceiling", "allowed_material_depth", "safe_A_facts", "A_design_rules")
        }
        if extra_gs:
            lines.append(f"- **기타 잔여 키 (`generation_scope`):** `{json.dumps(extra_gs, ensure_ascii=False)}`")
        lines.append("")

        lines.append("## 5. 검수기 전용 경계 (`audit_guards`)")
        deb = ag.get("depth_exceeds_boundaries") or []
        lines.append(f"- **소재별 심화 초과 경계 (`depth_exceeds_boundaries`, {len(deb)}개):**")
        for b in deb:
            lines.append(f"  - **{b.get('material', '')}** — 🔍 초과 경계: {b.get('exceeds', '')}")
        fd = ag.get("forbidden_depth") or []
        lines.append(f"- **심화 초과 항목 (`forbidden_depth`, {len(fd)}개):** " + (" / ".join(fd) if fd else "(없음)"))
        fsst = ag.get("forbidden_single_subject_tools") or []
        lines.append(
            f"- **본 성취기준 직결 단과 도구 (`forbidden_single_subject_tools`, {len(fsst)}개):** "
            + (", ".join(fsst) if fsst else "(없음)")
        )
        tew = ag.get("textbook_exceeds_warnings") or []
        lines.append(f"- **교과서 출제선 초과 주의 (`textbook_exceeds_warnings`, {len(tew)}개):**")
        for w in tew:
            lines.append(f"  - **{w.get('term_or_topic', '')}** → *{w.get('risk', '')}*")
        extra_ag = {
            k: v
            for k, v in ag.items()
            if k not in ("depth_exceeds_boundaries", "forbidden_depth", "forbidden_single_subject_tools", "textbook_exceeds_warnings")
        }
        if extra_ag:
            lines.append(f"- **기타 잔여 키 (`audit_guards`):** `{json.dumps(extra_ag, ensure_ascii=False)}`")
        lines.append("")

        content = "\n".join(lines)
        out_file = OUT_DIR / f"{sid}.md"
        out_file.write_text(content, encoding="utf-8")
        total_bytes += len(content.encode("utf-8"))

    return {"count": len(rows), "out_dir": str(OUT_DIR), "total_bytes": total_bytes}


if __name__ == "__main__":
    print(json.dumps(render_all(), ensure_ascii=False, indent=2))
