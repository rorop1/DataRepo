# -*- coding: utf-8 -*-
import json
import re
import sys

MERGED_JSON = r"G:\내 드라이브\WorkspaceImage-pdfs\jeongseokjun_zero_variants_65_qa_merged.json"
BAK_MD = r"C:\Workspace\정석준의생각zero_233p.md.bak"
OUT_MD = r"C:\Workspace\정석준의생각zero_233p.md"

CIRCLED = ["①", "②", "③", "④", "⑤"]


def render_table(stim):
    title = (stim.get("title") or "").strip()
    rows = stim.get("rows") or []
    lines = []
    if title:
        lines.append(f"**[표: {title}]**")
    else:
        lines.append("**[표]**")
    lines.append("")
    if not rows:
        return "\n".join(lines)
    # normalize row lengths
    max_cols = max(len(r) if isinstance(r, list) else 1 for r in rows)
    def fmt_cell(c):
        if c is None:
            return ""
        s = str(c).replace("\r\n", " ").replace("\n", " ").strip()
        s = s.replace("|", "\\|")
        return s
    for idx, r in enumerate(rows):
        if not isinstance(r, list):
            r = [r]
        cells = [fmt_cell(c) for c in r] + [""] * (max_cols - len(r))
        lines.append("| " + " | ".join(cells) + " |")
        if idx == 0:
            lines.append("| " + " | ".join(["---"] * max_cols) + " |")
    # optional note/footnote
    note = (stim.get("note") or stim.get("footnote") or "").strip()
    if note:
        lines.append("")
        lines.append(note)
    return "\n".join(lines)


def render_stimulus(stim):
    kind = stim.get("kind", "")
    title = (stim.get("title") or "").strip()
    if kind == "table":
        return render_table(stim)
    text = (stim.get("text") or stim.get("content") or "").strip()
    label = "자료" if kind == "passage" else "대화"
    header = f"**[{label}: {title}]**" if title else f"**[{label}]**"
    if isinstance(text, list):
        body = "\n".join(str(x).strip() for x in text if str(x).strip())
    else:
        body = str(text).strip()
    return f"{header}\n\n{body}" if body else header


def render_variant_section(header_line, item, trailing_sep=True):
    q_num = item["q_num"]
    qj = json.loads(item["question_json"]) if isinstance(item["question_json"], str) else item["question_json"]
    ans_raw = item["answer_json"]
    ans = json.loads(ans_raw) if isinstance(ans_raw, str) and ans_raw.startswith('"') else ans_raw
    expl = (item.get("explanation") or "").strip()

    stem = (qj.get("stem") or "").strip()
    stimuli = qj.get("stimuli") or []
    fig_desc = (qj.get("figure_description") or "").strip()
    bogi = qj.get("bogi") or []
    choices = qj.get("choices") or []

    blocks = [header_line.strip()]
    if stem:
        blocks.append(stem)

    for stim in stimuli:
        blocks.append(render_stimulus(stim))

    if fig_desc:
        fig_lines = fig_desc.splitlines()
        quoted = f"> **[그림/그래프 설명]** {fig_lines[0].strip()}"
        for fl in fig_lines[1:]:
            if fl.strip():
                quoted += f"\n> {fl.strip()}"
            else:
                quoted += "\n>"
        blocks.append(quoted)

    if bogi:
        bogi_lines = ["**<보기>**"]
        for b in bogi:
            bs = str(b).strip()
            if bs:
                bogi_lines.append(f"- {bs}")
        blocks.append("\n".join(bogi_lines))

    if choices:
        ch_lines = ["**선택지**"]
        for i, c in enumerate(choices):
            cs = str(c).strip()
            if not any(cs.startswith(sym) for sym in CIRCLED):
                prefix = CIRCLED[i] if i < 5 else f"({i+1})"
                cs = f"{prefix} {cs}"
            ch_lines.append(f"- {cs}")
        blocks.append("\n".join(ch_lines))

    blocks.append(f"### 정답 및 해설 — 문항 {q_num}")
    blocks.append(f"- **정답:** {ans}")
    if expl:
        blocks.append(expl)

    section_text = "\n\n".join(blocks)
    if trailing_sep:
        section_text += "\n\n---"
    return section_text


def main():
    with open(MERGED_JSON, "r", encoding="utf-8") as fp:
        items = json.load(fp)
    by_qnum = {it["q_num"]: it for it in items}
    assert len(by_qnum) == 65, f"Expected 65 variants, got {len(by_qnum)}"

    with open(BAK_MD, "r", encoding="utf-8") as fp:
        md_text = fp.read()

    # Split into sections starting at "\n## " or beginning
    # Find all "## " header line positions
    lines = md_text.splitlines()
    h_indices = [i for i, l in enumerate(lines) if l.startswith("## ")]

    variant_re = re.compile(r"^## \[p\.(\d+)\] 문항 (\d{2}-\d) ")

    out_chunks = []
    # Everything before first ## header
    preamble = "\n".join(lines[:h_indices[0]])
    out_chunks.append(preamble)

    patched_qnums = []
    preserved_headers = []

    for idx, start_i in enumerate(h_indices):
        end_i = h_indices[idx + 1] if idx + 1 < len(h_indices) else len(lines)
        header_line = lines[start_i]
        raw_section_lines = lines[start_i:end_i]
        # check if trailing separator "---" exists
        non_empty = [l for l in raw_section_lines if l.strip()]
        has_trailing_sep = bool(non_empty and non_empty[-1].strip() == "---")

        m = variant_re.match(header_line)
        if m:
            q_num = m.group(2)
            if q_num in by_qnum:
                new_sec = render_variant_section(header_line, by_qnum[q_num], trailing_sep=has_trailing_sep)
                out_chunks.append(new_sec + "\n")
                patched_qnums.append(q_num)
                continue
        # Preserve untouched byte-for-byte
        out_chunks.append("\n".join(raw_section_lines))
        preserved_headers.append(header_line)

    assert len(patched_qnums) == 65, f"Patched {len(patched_qnums)} instead of 65!"
    missing = set(by_qnum.keys()) - set(patched_qnums)
    assert not missing, f"Missing q_nums: {missing}"

    final_md = "\n".join(out_chunks)
    # Clean excessive blank lines around replaced sections only? No, keep original intact except single blank line before ##
    # Let's normalize exact separator spacing cleanly: "\n\n---\n\n## " where needed
    # Wait: just ensure preamble ends with newline
    fig_count = len(re.findall(r"> \*\*\[그림/그래프 설명\]\*\*", final_md))
    final_md = re.sub(
        r"(with_figure_description_count:\s*)\d+",
        rf"\g<1>{fig_count}",
        final_md,
        count=1,
    )

    with open(OUT_MD, "w", encoding="utf-8") as fp:
        fp.write(final_md)

    print(f"SUCCESS: Patched {len(patched_qnums)} variant sections, preserved {len(preserved_headers)} non-variant sections.")
    print(f"Updated with_figure_description_count: {fig_count}")
    print(f"Original bytes: {len(md_text.encode('utf-8'))}, Patched bytes: {len(final_md.encode('utf-8'))}")
    print(f"Original lines: {len(lines)}, Patched lines: {len(final_md.splitlines())}")


if __name__ == "__main__":
    main()
