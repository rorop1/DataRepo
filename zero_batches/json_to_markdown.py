import json
import os
import re

QUESTIONS_JSON_PATH = os.path.join(
    "G:\\", "내 드라이브", "WorkspaceImage-pdfs", "jeongseokjun_zero_all_questions_final.json"
)
OCR_BLOCKS_JSON_PATH = os.path.join(
    "G:\\", "내 드라이브", "WorkspaceImage-pdfs", "jeongseokjun_zero_all_ocr_blocks_233p.json"
)
OUT_MD_PATH = r"C:\Workspace\정석준의생각zero_233p.md"


def escape_cell(val) -> str:
    s = "" if val is None else str(val)
    return s.replace("|", "\\|").replace("\n", " ").strip()


def render_dict_table(rows: list, title: str = "") -> str:
    if not rows:
        return ""
    lines = []
    if title:
        lines.append(f"**[표: {title}]**")
        lines.append("")

    if isinstance(rows[0], dict):
        # Preserve column order across all rows
        cols = []
        for r in rows:
            for k in r.keys():
                if k not in cols:
                    cols.append(k)
        lines.append("| " + " | ".join(escape_cell(c) for c in cols) + " |")
        lines.append("| " + " | ".join(["---"] * len(cols)) + " |")
        for r in rows:
            lines.append("| " + " | ".join(escape_cell(r.get(c, "")) for c in cols) + " |")
    elif isinstance(rows[0], list):
        ncols = max(len(r) for r in rows)
        norm = [r + [""] * (ncols - len(r)) for r in rows]
        lines.append("| " + " | ".join(escape_cell(c) for c in norm[0]) + " |")
        lines.append("| " + " | ".join(["---"] * ncols) + " |")
        for r in norm[1:]:
            lines.append("| " + " | ".join(escape_cell(c) for c in r) + " |")
    else:
        for r in rows:
            lines.append(f"- {r}")

    return "\n".join(lines)


def format_gfm_table_from_text(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not any("|" in ln for ln in lines):
        return text.strip()

    out_parts = []
    table_buf = []

    def flush(buf):
        if not buf:
            return
        rows = []
        for ln in buf:
            s = ln.strip()
            if s.startswith("|"):
                s = s[1:]
            if s.endswith("|"):
                s = s[:-1]
            cells = [c.strip() for c in s.split("|")]
            if all(re.fullmatch(r"[-:\s]+", c) for c in cells if c):
                continue
            rows.append(cells)
        if not rows:
            return
        ncols = max(len(r) for r in rows)
        norm = [r + [""] * (ncols - len(r)) for r in rows]
        md = [
            "| " + " | ".join(norm[0]) + " |",
            "| " + " | ".join(["---"] * ncols) + " |",
        ]
        for r in norm[1:]:
            md.append("| " + " | ".join(r) + " |")
        out_parts.append("\n".join(md))

    for ln in lines:
        if "|" in ln:
            table_buf.append(ln)
        else:
            flush(table_buf)
            table_buf = []
            out_parts.append(ln)
    flush(table_buf)
    return "\n\n".join(out_parts)


def format_blockquote(text: str, label: str = "") -> str:
    lines = [ln.rstrip() for ln in text.strip().splitlines()]
    if not lines:
        return ""
    if label:
        first = lines[0].strip()
        out = [f"> **[{label}]** {first}"]
        for ln in lines[1:]:
            out.append(f"> {ln}" if ln.strip() else ">")
        return "\n".join(out)
    return "\n".join(f"> {ln}" if ln.strip() else ">" for ln in lines)


def render_stimulus(stim: dict) -> str:
    if not isinstance(stim, dict):
        return str(stim).strip()

    kind = (stim.get("kind") or "").strip().lower()
    title = (stim.get("title") or "").strip()

    if kind == "table":
        return render_dict_table(stim.get("rows") or [], title=title)

    if kind == "dialogue":
        turns = stim.get("turns") or []
        lines = ["**[대화]**", ""]
        for t in turns:
            if isinstance(t, dict):
                sp = (t.get("speaker") or "").strip()
                tx = (t.get("text") or "").strip()
                lines.append(f"- **{sp}:** {tx}" if sp else f"- {tx}")
            else:
                lines.append(f"- {t}")
        return "\n".join(lines)

    if kind == "passage":
        txt = (stim.get("text") or stim.get("content") or "").strip()
        return format_blockquote(txt, label=title or "자료")

    if "lines" in stim and isinstance(stim["lines"], list):
        txt = "\n".join(str(x).strip() for x in stim["lines"] if str(x).strip())
        return format_blockquote(txt, label=title or "자료")

    content = (stim.get("content") or stim.get("text") or "").strip()
    if not content:
        return ""

    kind_kr = {
        "inquiry": "탐구 활동",
        "rules": "규칙",
        "experiment": "실험",
        "experiment_box": "실험",
        "box": "자료",
        "text": "자료",
    }.get(kind, "자료")
    label = title if title else kind_kr
    return format_blockquote(content, label=label)


def parse_page_num(image_path: str) -> int:
    if not image_path:
        return 9999
    m = re.search(r"page=(\d+)", image_path)
    return int(m.group(1)) if m else 9999


def render_question(q: dict) -> str:
    pno = parse_page_num(q.get("image_path", ""))
    q_num = q.get("q_num", "")
    qid = q.get("id", "")
    sub = q.get("sub_source", "")
    score = q.get("score")

    sub_kr = {
        "kice_sample": "평가원 예시문항",
        "variant": "변형문항",
        "concept_ox": "개념 O/X",
    }.get(sub, sub)

    meta_tags = [sub_kr] if sub_kr else []
    if score is not None:
        meta_tags.append(f"{score}점")
    if qid:
        meta_tags.append(f"`{qid}`")
    tag_str = f" ({', '.join(meta_tags)})" if meta_tags else ""

    lines = [
        "---",
        "",
        f"## [p.{pno}] 문항 {q_num}{tag_str}",
    ]

    qj = q.get("question_json") or {}
    stem = (qj.get("stem") or "").strip()
    if stem:
        lines.extend(["", stem])

    for stim in qj.get("stimuli") or []:
        rendered = render_stimulus(stim)
        if rendered:
            lines.extend(["", rendered])

    fig_desc = (qj.get("figure_description") or "").strip()
    if fig_desc:
        lines.extend(["", format_blockquote(fig_desc, label="그림/그래프 설명")])

    bogi = qj.get("bogi") or []
    if bogi:
        lines.extend(["", "**<보기>**"])
        for item in bogi:
            s = str(item).strip()
            if s:
                lines.append(f"- {s}")

    choices = qj.get("choices") or []
    if choices:
        lines.extend(["", "**선택지**"])
        for ch in choices:
            s = str(ch).strip()
            if s:
                lines.append(f"- {s}")

    ans = (q.get("answer_json") or "").strip()
    expl = (q.get("explanation") or "").strip()
    if ans or expl:
        lines.extend(["", f"### 정답 및 해설 — 문항 {q_num}"])
        if ans:
            lines.extend(["", f"- **정답:** {ans}"])
        if expl:
            lines.extend(["", expl])

    return "\n".join(lines)


def render_concept_page(pg: dict) -> str:
    pno = int(pg.get("page") or pg.get("book_page"))
    blocks = pg.get("blocks") or []

    header_txt = ""
    for b in blocks:
        if (b.get("type") or "").lower() == "header" and (b.get("text") or "").strip():
            header_txt = b["text"].strip()
            break

    heading = f"## [p.{pno}] 개념 — {header_txt}" if header_txt else f"## [p.{pno}] 개념"
    lines = ["---", "", heading]

    for b in blocks:
        btype = (b.get("type") or "").strip().lower()
        txt = (b.get("text") or "").strip()
        if not txt or btype in ("page_number", "footer"):
            continue
        if btype == "header" and txt == header_txt:
            continue

        if btype in ("heading", "section_heading"):
            rendered = f"### {txt}"
        elif btype in ("concept_section", "caution_section"):
            blines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
            if len(blines) >= 2 and len(blines[0]) <= 50:
                rendered = f"### {blines[0]}\n\n" + "\n".join(blines[1:])
            else:
                rendered = txt
        elif btype in ("table", "table_section") or (
            "|" in txt and sum(1 for ln in txt.splitlines() if "|" in ln) >= 2
        ):
            rendered = format_gfm_table_from_text(txt)
        elif btype in ("figure", "diagram", "figure_diagram", "figure_and_table", "passage_and_figure", "passage_figure"):
            rendered = format_blockquote(txt, label="그림/자료")
        elif btype in ("callout_box", "callout", "sidebox", "side_box", "note", "box"):
            rendered = format_blockquote(txt)
        elif btype in ("formula", "formula_box"):
            rendered = format_blockquote(txt, label="공식")
        else:
            rendered = txt

        if rendered:
            lines.extend(["", rendered])

    return "\n".join(lines)


def main():
    with open(QUESTIONS_JSON_PATH, "r", encoding="utf-8") as f:
        q_data = json.load(f)
    with open(OCR_BLOCKS_JSON_PATH, "r", encoding="utf-8") as f:
        ocr_data = json.load(f)

    q_meta = q_data.get("meta", {})
    questions = q_data.get("questions", [])
    ocr_pages = ocr_data.get("pages", [])

    # Build timeline items sorted by (page_num, order_in_page)
    items = []

    # 1. Cover page from OCR blocks
    for pg in ocr_pages:
        role = (pg.get("page_role") or "").strip().lower()
        pno = int(pg.get("page") or pg.get("book_page"))
        if role == "cover":
            cover_lines = ["---", "", f"## [p.{pno}] 표지"]
            for b in pg.get("blocks") or []:
                t = (b.get("text") or "").strip()
                if t:
                    cover_lines.append(f"- **{b.get('type', 'info')}:** {t}")
            items.append((pno, 0, "\n".join(cover_lines)))
        elif role == "concept" and (pg.get("blocks") or []):
            items.append((pno, 1, render_concept_page(pg)))

    # 2. All 91 structured questions (with answers & explanations attached)
    for idx, q in enumerate(questions):
        pno = parse_page_num(q.get("image_path", ""))
        items.append((pno, 2 + idx * 0.001, render_question(q)))

    items.sort(key=lambda x: (x[0], x[1]))

    frontmatter = "\n".join([
        "---",
        'title: "2028 SEASON ZERO 정석준의 생각 — 예시문항으로 미리보는 수능 통합과학"',
        f'source_pdf: "{q_meta.get("source_pdf", "정석준의생각zero.pdf")}"',
        'page_range: "1-233"',
        f'total_questions: {len(questions)}',
        f'kice_sample_count: {q_meta.get("kice_sample_count", 25)}',
        f'variant_count: {q_meta.get("variant_count", 65)}',
        f'concept_pages: {sum(1 for pg in ocr_pages if (pg.get("page_role") or "").lower() == "concept")}',
        f'with_figure_description_count: {q_meta.get("with_figure_description_count", 57)}',
        "---",
        "",
        "# 2028 SEASON ZERO 정석준의 생각 (통합과학)",
    ])

    full_md = "\n\n".join([frontmatter] + [it[2] for it in items]) + "\n"
    with open(OUT_MD_PATH, "w", encoding="utf-8") as f:
        f.write(full_md)

    print(f"Saved: {OUT_MD_PATH}")
    print(f"Questions    : {len(questions)} (with answers & explanations)")
    print(f"Concept pages: {sum(1 for pg in ocr_pages if (pg.get('page_role') or '').lower() == 'concept')}")
    print(f"Total sections: {len(items)}")
    print(f"File size    : {os.path.getsize(OUT_MD_PATH):,} bytes ({len(full_md):,} chars, {full_md.count(chr(10)):,} lines)")


if __name__ == "__main__":
    main()
