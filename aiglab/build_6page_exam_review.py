import html
import json
import re
from pathlib import Path

BASE = Path(r"C:\Workspace\aiglab")
OUT_HTML = BASE / "exam_25q_6pages_review.html"

# Exact 25 items: 20 ★ 북마크 + 4 확정(selected) + 1 ◆ 예비북마크(q24_nonmainstream_1)
# 순서 조정: 6쪽 킬러 구성을 지1·생2·화1로 맞추기 위해 4↔22, 8↔23, 16↔24 번호 이동
ITEMS_SPEC = [
    (1,  "generated_25q/q01_nonmainstream_1.md", "★북마크"),
    (2,  "generated_25q/q02_nonmainstream_1.md", "★북마크"),
    (3,  "generated_25q/q03_nonmainstream_1.md", "★북마크"),
    (4,  "generated_25q/q22_mainstream.md",      "★북마크"),
    (5,  "generated_25q/q05_mainstream.md",      "★북마크"),
    (6,  "generated_25q/q06_nonmainstream_1.md", "★북마크"),
    (7,  "generated_25q/q07_nonmainstream_2.md", "★북마크"),
    (8,  "generated_25q/q23_mainstream.md",      "★북마크"),
    (9,  "generated_25q/q09_mainstream.md",      "★북마크"),
    (10, "generated_25q/q10_nonmainstream_2.md", "★북마크"),
    (11, "generated_25q/q11_nonmainstream_2.md", "★북마크"),
    (12, "selected/2026-12-15_0104_nonmainstream_litmus_ion_migration.md", "확정"),
    (13, "generated_25q/q13_nonmainstream_2.md", "★북마크"),
    (14, "generated_25q/q14_mainstream.md",      "★북마크"),
    (15, "generated_25q/q15_mainstream.md",      "★북마크"),
    (16, "generated_25q/q24_nonmainstream_1.md", "◆예비"),
    (17, "generated_25q/q17_nonmainstream_2.md", "★북마크"),
    (18, "generated_25q/q18_mainstream.md",      "★북마크"),
    (19, "generated_25q/q19_nonmainstream_1.md", "★북마크"),
    (20, "generated_25q/q20_mainstream.md",      "★북마크"),
    (21, "generated_25q/q21_nonmainstream_1.md", "★북마크"),
    (22, "generated_25q/q04_nonmainstream_2.md", "★북마크"),
    (23, "selected/2026-12-15_nonmainstream_natural_selection_foodchain_B.md", "확정"),
    (24, "selected/2026-12-15_mainstream_starch_enzyme_chain_graph_v2.md", "확정"),
    (25, "selected/2026-12-15_0103_nonmainstream_redox_stacked_bar.md", "확정"),
]

# Exact question placement from 2028학년도_수능_예시문항_평가원_통합과학_문제지.pdf
PAGE_LAYOUT = [
    (1, [1, 2],       [3, 4]),
    (2, [5, 6],       [7, 8]),
    (3, [9, 10],      [11, 12, 13]),
    (4, [14, 15],     [16, 17]),
    (5, [18, 19],     [20, 21]),
    (6, [22, 23],     [24, 25]),
]

SCORE_FALLBACK = {
    1: 1.5, 2: 1.5, 3: 1.5, 4: 2.0, 5: 1.5,
    6: 2.0, 7: 2.0, 8: 2.5, 9: 2.5, 10: 1.5,
    11: 1.5, 12: 2.0, 13: 2.5, 14: 2.0, 15: 2.5,
    16: 2.5, 17: 2.0, 18: 1.5, 19: 2.5, 20: 2.5,
    21: 2.0, 22: 1.5, 23: 2.0, 24: 2.0, 25: 2.5,
}


def parse_frontmatter(text: str):
    meta = {}
    body = text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not m:
        return meta, body
    fm, body = m.group(1), m.group(2)
    cur_list_key = None
    for line in fm.splitlines():
        if not line.strip():
            continue
        if re.match(r"^\s+-\s+", line) and cur_list_key:
            val = re.sub(r"^\s+-\s+", "", line).strip().strip('"').strip("'")
            meta.setdefault(cur_list_key, []).append(val)
            continue
        km = re.match(r"^(\s*)([A-Za-z0-9_]+):\s*(.*)$", line)
        if km:
            indent, key, val = len(km.group(1)), km.group(2), km.group(3).strip()
            if val == "":
                cur_list_key = key
                continue
            cur_list_key = None
            if val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                if not inner:
                    meta[key] = []
                else:
                    meta[key] = [v.strip().strip('"').strip("'") for v in inner.split(",")]
            else:
                meta[key] = val.strip('"').strip("'")
    return meta, body


def render_math(expr: str) -> str:
    s = expr.strip()
    s = s.replace(r"\,", " ").replace(r"\;", " ").replace(r"\:", " ")
    s = s.replace(r"\times", "×").replace(r"\cdot", "·").replace(r"\rightarrow", "→").replace(r"\to", "→")
    s = s.replace(r"\circ", "°").replace(r"\mu", "μ").replace(r"\Delta", "Δ").replace(r"\sim", "~")
    s = s.replace(r"\le", "≤").replace(r"\ge", "≥").replace(r"\neq", "≠")
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\mathrm\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\d?frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", s)
    s = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", s)
    s = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", s)
    s = re.sub(r"\^([A-Za-z0-9+\-'])", r"<sup>\1</sup>", s)
    s = re.sub(r"_([A-Za-z0-9]+)", r"<sub>\1</sub>", s)
    return f'<span class="math">{s}</span>'


def inline_md(text: str) -> str:
    # Protect inline math first
    maths = []
    def save_math(m):
        maths.append(render_math(m.group(1)))
        return f"@@MATH{len(maths)-1}@@"

    t = re.sub(r"\$([^$\n]+)\$", save_math, text)
    t = html.escape(t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    for i, mh in enumerate(maths):
        t = t.replace(f"@@MATH{i}@@", mh)
    return t


def md_to_html(md: str) -> str:
    lines = md.strip().splitlines()
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped == "[fig1]" or stripped == "[fig2]":
            i += 1
            continue

        # Blockquote (figure description or quote box)
        if stripped.startswith(">"):
            bq = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                bq.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            joined = "<br>".join(inline_md(x) for x in bq)
            cls = "fig-box" if "그림 설명" in joined else "quote-box"
            out.append(f'<div class="{cls}">{joined}</div>')
            continue

        # Markdown table
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            header_cells = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th = "".join(f"<th>{inline_md(c)}</th>" for c in header_cells)
            trs = "".join("<tr>" + "".join(f"<td>{inline_md(c)}</td>" for c in r) + "</tr>" for r in rows)
            out.append(f'<div class="tbl-wrap"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>')
            continue

        # <보기> block
        if re.match(r"^(\*\*)?`?<보기>`?(\*\*)?$", stripped):
            i += 1
            bogi_lines = []
            while i < len(lines):
                s2 = lines[i].strip()
                if not s2 or re.match(r"^[①②③④⑤]", s2):
                    break
                bogi_lines.append(inline_md(s2))
                i += 1
            out.append(
                '<div class="bogi-box"><div class="bogi-title">&lt;보 기&gt;</div>'
                + "<div class='bogi-body'>" + "<br>".join(bogi_lines) + "</div></div>"
            )
            continue

        # Choices block ①~⑤
        if re.match(r"^①\s", stripped):
            ch = []
            while i < len(lines) and re.match(r"^[①②③④⑤]\s", lines[i].strip()):
                ch.append(inline_md(lines[i].strip()))
                i += 1
            out.append('<div class="choices">' + "".join(f"<span>{c}</span>" for c in ch) + "</div>")
            continue

        # Bullet list
        if re.match(r"^[-*]\s+", stripped):
            lis = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                sub = lines[i].startswith("  ")
                txt = re.sub(r"^\s*[-*]\s+", "", lines[i]).strip()
                cls = ' class="sub-li"' if sub else ""
                lis.append(f"<li{cls}>{inline_md(txt)}</li>")
                i += 1
            out.append("<ul>" + "".join(lis) + "</ul>")
            continue

        # Paragraph (collect consecutive text lines)
        para = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(">")
                or nxt.startswith("|")
                or nxt in ("[fig1]", "[fig2]")
                or re.match(r"^(\*\*)?`?<보기>`?(\*\*)?$", nxt)
                or re.match(r"^[①②③④⑤]\s", nxt)
                or re.match(r"^[-*]\s+", nxt)
            ):
                break
            para.append(nxt)
            i += 1
        out.append("<p>" + "<br>".join(inline_md(x) for x in para) + "</p>")

    return "\n".join(out)


def extract_sections(body: str):
    sec_q, sec_ans, sec_memo = "", "", ""
    m_q = re.search(r"##\s*문항\s*\n(.*?)(?=\n##\s*정답 및 해설|\Z)", body, re.S)
    if m_q:
        sec_q = m_q.group(1).strip()
    m_a = re.search(r"##\s*정답 및 해설\s*\n(.*?)(?=\n##\s*출제|\Z)", body, re.S)
    if m_a:
        sec_ans = m_a.group(1).strip()
    m_m = re.search(r"##\s*출제.*?\n(.*)$", body, re.S)
    if m_m:
        sec_memo = m_m.group(1).strip()

    ans_short = ""
    ma = re.search(r"정답:\*\*?\s*\*?\*?([^\n]+)", sec_ans)
    if ma:
        ans_short = re.sub(r"\*+", "", ma.group(1)).strip()
    return sec_q, sec_ans, sec_memo, ans_short


def load_all_items():
    items = {}
    for qnum, relpath, status in ITEMS_SPEC:
        p = BASE / relpath
        raw = p.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        sec_q, sec_ans, sec_memo, ans_short = extract_sections(body)
        score = float(meta.get("score", SCORE_FALLBACK[qnum]))
        std = meta.get("primary_standard", "")
        sec_stds = meta.get("secondary_standards", [])
        if isinstance(sec_stds, str):
            sec_stds = [sec_stds] if sec_stds else []
        sp = meta.get("sp_primary", "")
        hops = meta.get("hops", "")
        items[qnum] = {
            "qnum": qnum,
            "file": Path(relpath).name,
            "status": status,
            "title": meta.get("title", ""),
            "score": score,
            "std": std,
            "sec_stds": sec_stds,
            "sp": sp,
            "hops": hops,
            "ans_short": ans_short,
            "q_html": md_to_html(sec_q),
            "ans_html": md_to_html(sec_ans),
            "memo_html": md_to_html(sec_memo),
        }
    return items


def render_question(it: dict) -> str:
    st = it["status"]
    st_cls = "st-bm" if st == "★북마크" else ("st-fix" if st == "확정" else "st-res")
    sec_badge = f' <span class="m-sec">+{",".join(it["sec_stds"])}</span>' if it["sec_stds"] else ""
    sp_txt = f' · {it["sp"]}' if it["sp"] else ""
    hop_txt = f'({it["hops"]}홉)' if it["hops"] else ""
    score_str = f'{it["score"]:.1f}점'

    # Prepend question number cleanly inside first <p>
    q_html = it["q_html"]
    q_num_span = f'<span class="q-num">{it["qnum"]}.</span> '
    if q_html.startswith("<p>"):
        q_html = "<p>" + q_num_span + q_html[3:]
    else:
        q_html = f"<p>{q_num_span}</p>" + q_html

    return f"""
    <article class="q-item" data-q="{it['qnum']}">
      <div class="q-meta">
        <span class="m-badge {st_cls}">{html.escape(st)}</span>
        <span class="m-std">{html.escape(it['std'])}</span>{sec_badge}
        <span class="m-score">{score_str}</span>
        <span class="m-sp">{html.escape(sp_txt + hop_txt)}</span>
        <span class="m-ans">정답 {html.escape(it['ans_short'])}</span>
        <span class="m-file" title="{html.escape(it['title'])}">{html.escape(it['file'])}</span>
      </div>
      <div class="q-body">
        {q_html}
      </div>
      <div class="q-extra ans-block">
        <div class="ex-label">정답 및 해설</div>
        {it['ans_html']}
      </div>
      <div class="q-extra memo-block">
        <div class="ex-label">출제·검수 메모</div>
        {it['memo_html']}
      </div>
    </article>
    """


def build_html(items: dict) -> str:
    total_score = sum(it["score"] for it in items.values())
    pages_html = []
    for pno, left_qs, right_qs in PAGE_LAYOUT:
        all_qs = left_qs + right_qs
        q_range = f"Q{all_qs[0]:02d}~Q{all_qs[-1]:02d}"
        left_html = "\n".join(render_question(items[q]) for q in left_qs)
        right_html = "\n".join(render_question(items[q]) for q in right_qs)

        if pno == 1:
            hdr = """
            <div class="p-head p1-head">
              <div class="p1-left">제4교시 · 검수용</div>
              <div class="p1-center">통합과학 25문항 6페이지 검수지 (총 50.0점)</div>
              <div class="p1-right">1 / 6 (Q01~Q04)</div>
            </div>
            """
        else:
            hdr = f"""
            <div class="p-head">
              <span class="p-title">통합과학 검수지</span>
              <span class="p-num">Page {pno} / 6 ({q_range})</span>
            </div>
            """

        pages_html.append(f"""
        <section class="exam-page" id="page-{pno}">
          {hdr}
          <div class="cols">
            <div class="col col-left">{left_html}</div>
            <div class="col col-right">{right_html}</div>
          </div>
          <div class="p-foot">Page {pno} / 6 · 배치 기준: 2028 평가원 예시문항 문제지 ({','.join(f'Q{q}' for q in left_qs)} | {','.join(f'Q{q}' for q in right_qs)})</div>
        </section>
        """)

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>통합과학 25문항 6페이지 검수지</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: #e5e7eb;
    color: #111827;
    font-family: "Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif;
    line-height: 1.42;
  }}
  .toolbar {{
    position: sticky;
    top: 0;
    z-index: 30;
    background: #1f2937;
    color: #f9fafb;
    padding: 8px 14px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-size: 12.5px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.2);
  }}
  .tb-title {{ font-weight: 700; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .tb-pill {{
    background: #374151;
    color: #e5e7eb;
    padding: 2px 7px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
  }}
  .tb-warn {{ background: #0f766e; color: #fff; }}
  .tb-controls {{ display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }}
  .btn {{
    padding: 4px 9px;
    border: 1px solid #4b5563;
    border-radius: 5px;
    background: #374151;
    color: #f9fafb;
    font-size: 12px;
    cursor: pointer;
  }}
  .btn.active {{ background: #2563eb; border-color: #3b82f6; }}
  .btn-print {{ background: #059669; border-color: #10b981; font-weight: 600; }}

  /* Layout modes */
  .pages-wrap {{
    padding: 14px;
    display: grid;
    gap: 14px;
    margin: 0 auto;
  }}
  body.mode-grid .pages-wrap {{
    grid-template-columns: repeat(3, minmax(0, 1fr));
    max-width: 1920px;
  }}
  body.mode-spread .pages-wrap {{
    grid-template-columns: repeat(2, minmax(0, 1fr));
    max-width: 1680px;
  }}
  body.mode-single .pages-wrap {{
    grid-template-columns: 1fr;
    max-width: 980px;
  }}

  .exam-page {{
    background: #ffffff;
    border: 1px solid #cbd5e1;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    padding: 12px 14px 10px;
    display: flex;
    flex-direction: column;
    min-width: 0;
  }}
  body.mode-grid .exam-page {{ font-size: 9.8px; line-height: 1.35; }}
  body.mode-spread .exam-page {{ font-size: 11px; line-height: 1.38; }}
  body.mode-single .exam-page {{ font-size: 12.5px; line-height: 1.45; }}

  .p-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 2px solid #111827;
    padding-bottom: 4px;
    margin-bottom: 8px;
    font-weight: 700;
    font-size: 1.05em;
  }}
  .p1-head {{
    display: grid;
    grid-template-columns: auto 1fr auto;
    gap: 8px;
    align-items: center;
  }}
  .p1-left {{
    border: 1px solid #111827;
    border-radius: 999px;
    padding: 1px 7px;
    font-size: 0.85em;
  }}
  .p1-center {{ text-align: center; font-size: 1.15em; }}
  .p1-right {{ font-size: 0.9em; color: #374151; }}

  .cols {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    flex: 1;
    min-width: 0;
  }}
  .col {{
    display: flex;
    flex-direction: column;
    gap: 10px;
    min-width: 0;
  }}
  .col-left {{
    border-right: 1px solid #9ca3af;
    padding-right: 10px;
  }}
  .col-right {{
    padding-left: 2px;
  }}

  .q-item {{
    padding-bottom: 8px;
    border-bottom: 1px dashed #e5e7eb;
    break-inside: avoid;
  }}
  .q-item:last-child {{ border-bottom: none; padding-bottom: 0; }}

  .q-meta {{
    display: flex;
    flex-wrap: wrap;
    gap: 3px;
    align-items: center;
    background: #f3f4f6;
    border: 1px solid #e5e7eb;
    border-radius: 4px;
    padding: 2px 5px;
    margin-bottom: 4px;
    font-size: 0.82em;
    color: #374151;
  }}
  body.hide-meta .q-meta {{ display: none; }}
  .m-badge {{
    font-weight: 700;
    padding: 0 4px;
    border-radius: 3px;
  }}
  .st-bm {{ background: #fef3c7; color: #92400e; }}
  .st-fix {{ background: #dbeafe; color: #1e40af; }}
  .st-res {{ background: #ccfbf1; color: #115e59; }}
  .m-std {{ font-weight: 700; color: #111827; }}
  .m-sec {{ background: #dcfce7; color: #166534; padding: 0 3px; border-radius: 2px; font-weight: 600; }}
  .m-score {{ font-weight: 700; color: #4b5563; }}
  .m-ans {{ background: #fee2e2; color: #991b1b; padding: 0 4px; border-radius: 2px; font-weight: 700; }}
  .m-file {{ color: #6b7280; margin-left: auto; font-family: ui-monospace, Consolas, monospace; font-size: 0.92em; }}

  .q-num {{ font-weight: 800; font-size: 1.08em; }}
  .q-body p {{ margin: 0 0 4px; }}
  .q-body ul {{ margin: 3px 0 5px; padding-left: 16px; }}
  .q-body code {{
    background: #f3f4f6;
    padding: 0 3px;
    border-radius: 2px;
    font-family: ui-monospace, Consolas, monospace;
    font-size: 0.92em;
  }}
  .fig-box {{
    margin: 4px 0;
    padding: 4px 6px;
    background: #f8fafc;
    border: 1px dashed #64748b;
    border-radius: 3px;
    font-size: 0.9em;
    color: #334155;
  }}
  .quote-box {{
    margin: 4px 0;
    padding: 4px 6px;
    background: #fafafa;
    border: 1px solid #cbd5e1;
    border-radius: 3px;
    font-size: 0.94em;
  }}
  .tbl-wrap {{ overflow-x: auto; margin: 4px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.9em; }}
  th, td {{ border: 1px solid #9ca3af; padding: 2px 4px; text-align: left; }}
  th {{ background: #f1f5f9; font-weight: 700; text-align: center; }}

  .bogi-box {{
    position: relative;
    border: 1px solid #374151;
    padding: 6px 7px 5px;
    margin: 7px 0 5px;
  }}
  .bogi-title {{
    position: absolute;
    top: -0.7em;
    left: 50%;
    transform: translateX(-50%);
    background: #ffffff;
    padding: 0 6px;
    font-weight: 700;
    font-size: 0.92em;
  }}
  .bogi-body {{ margin-top: 2px; }}

  .choices {{
    display: flex;
    flex-wrap: wrap;
    gap: 2px 10px;
    margin-top: 4px;
    font-size: 0.96em;
  }}
  .math {{ font-family: "Times New Roman", Georgia, serif; }}

  .q-extra {{
    margin-top: 5px;
    padding: 4px 6px;
    border-radius: 3px;
    font-size: 0.86em;
    display: none;
  }}
  .ans-block {{ background: #fefce8; border: 1px solid #fde047; }}
  .memo-block {{ background: #f0f9ff; border: 1px solid #bae6fd; }}
  body.show-ans .ans-block {{ display: block; }}
  body.show-memo .memo-block {{ display: block; }}
  .ex-label {{ font-weight: 700; margin-bottom: 2px; }}
  .q-extra ul {{ margin: 2px 0; padding-left: 15px; }}
  .q-extra li.sub-li {{ margin-left: 10px; list-style-type: circle; }}

  .p-foot {{
    margin-top: 6px;
    padding-top: 4px;
    border-top: 1px solid #d1d5db;
    text-align: center;
    font-size: 0.82em;
    color: #6b7280;
  }}

  @media (max-width: 1200px) {{
    body.mode-grid .pages-wrap {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 800px) {{
    body.mode-grid .pages-wrap,
    body.mode-spread .pages-wrap {{ grid-template-columns: 1fr; }}
  }}
  @media print {{
    @page {{ size: A3 portrait; margin: 8mm; }}
    body {{ background: #fff; }}
    .toolbar {{ display: none !important; }}
    .pages-wrap {{
      display: block !important;
      padding: 0 !important;
      max-width: none !important;
    }}
    .exam-page {{
      box-shadow: none;
      border: none;
      page-break-after: always;
      break-after: page;
      height: 100%;
      font-size: 10.5pt !important;
      line-height: 1.38 !important;
      padding: 4mm 2mm;
    }}
    .exam-page:last-child {{ page-break-after: auto; break-after: auto; }}
  }}
</style>
</head>
<body class="mode-spread">
  <div class="toolbar">
    <div class="tb-title">
      <span>통합과학 25문항 6페이지 검수지</span>
      <span class="tb-pill">총 25문항 · {total_score:.1f}점</span>
      <span class="tb-pill">★북마크 20 + 확정 4 (Q12·23·24·25)</span>
      <span class="tb-pill tb-warn">Q16: ◆예비북마크(q24_nonmainstream_1) 반영</span>
      <span class="tb-pill">6쪽: 지1(Q22)·생2(Q23·24)·화1(Q25)</span>
    </div>
    <div class="tb-controls">
      <button class="btn" data-mode="mode-grid">6페이지 한눈에 (3×2)</button>
      <button class="btn active" data-mode="mode-spread">2쪽 펼침 (2×3)</button>
      <button class="btn" data-mode="mode-single">1쪽 크게</button>
      <button class="btn active" id="toggleMeta">메타 표시</button>
      <button class="btn" id="toggleAns">정답·해설</button>
      <button class="btn" id="toggleMemo">검수 메모</button>
      <button class="btn btn-print" onclick="window.print()">인쇄 / PDF</button>
    </div>
  </div>
  <main class="pages-wrap">
    {"".join(pages_html)}
  </main>
<script>
  const modeBtns = document.querySelectorAll('[data-mode]');
  modeBtns.forEach(btn => {{
    btn.addEventListener('click', () => {{
      document.body.classList.remove('mode-grid', 'mode-spread', 'mode-single');
      document.body.classList.add(btn.dataset.mode);
      modeBtns.forEach(b => b.classList.toggle('active', b === btn));
    }});
  }});
  document.getElementById('toggleMeta').addEventListener('click', (e) => {{
    document.body.classList.toggle('hide-meta');
    e.currentTarget.classList.toggle('active', !document.body.classList.contains('hide-meta'));
  }});
  document.getElementById('toggleAns').addEventListener('click', (e) => {{
    document.body.classList.toggle('show-ans');
    e.currentTarget.classList.toggle('active', document.body.classList.contains('show-ans'));
  }});
  document.getElementById('toggleMemo').addEventListener('click', (e) => {{
    document.body.classList.toggle('show-memo');
    e.currentTarget.classList.toggle('active', document.body.classList.contains('show-memo'));
  }});
</script>
</body>
</html>
"""


if __name__ == "__main__":
    items = load_all_items()
    assert len(items) == 25, f"Expected 25 items, got {len(items)}"
    html_out = build_html(items)
    OUT_HTML.write_text(html_out, encoding="utf-8")
    print(f"OK: wrote {OUT_HTML} ({len(html_out):,} bytes, {len(items)} items)")
