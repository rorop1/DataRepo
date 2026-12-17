"""
Read-only pre-render warning checker for KICE exam HTML files.

Never modifies the input HTML. Surfaces known input/preprocessing anomalies
as concise warnings so an agent (or human) can inspect and fix the source HTML
in-place before/after rendering with render_kice_pdf_py.py.

Usage:
  python warning.py exam_25q_6pages_final_v4.html
  python warning.py exam_25q_6pages_final_v4.html --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

UNICODE_SCRIPT_RE = re.compile(r"[₀₁₂₃₄₅₆₇₈₉₊₋⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ]+")
RAW_TEX_RE = re.compile(
    r"(?:\^[°℃])"
    r"|(?<![A-Za-z0-9_])[A-Za-z0-9]+_[A-Za-z0-9]+"
    r"|(?<![A-Za-z0-9_])[A-Za-z0-9]+\^[A-Za-z0-9+-]+"
    r"|\\(?:times|cdot|mu|alpha|beta|gamma)"
    r"|\$[^$\n]+\$"
)
SUSPECT_SCRIPT_TAG_RE = re.compile(r"<(sub|sup)>([^<]+)</\1>", re.I)
STRONG_TAG_RE = re.compile(r"<strong>(.*?)</strong>", re.S | re.I)
FIG_BOX_RE = re.compile(r'<div class="fig-box">.*?</div>', re.S | re.I)
SCORE_TAG_RE = re.compile(r"\[(\d(?:\.\d)?점)\]")
ASCII_TILDE_RE = re.compile(r"~")
FULLWIDTH_BOGI_RE = re.compile(r"〈\s*보\s*기\s*〉")
CODE_TAG_RE = re.compile(r"<code>(.*?)</code>", re.S | re.I)


@dataclass
class WarningItem:
    qnum: int
    zone: str  # "body" or "fig-box"
    code: str
    detail: str


def _strip_tags(html_frag: str) -> str:
    return re.sub(r"<[^>]+>", " ", html_frag)


def _scan_fragment(qnum: int, zone: str, frag: str) -> list[WarningItem]:
    warns: list[WarningItem] = []

    # 1. Malformed <sub>/<sup> (e.g. H<sub>2O</sub> capturing uppercase element symbol)
    for m in SUSPECT_SCRIPT_TAG_RE.finditer(frag):
        tag, inner = m.group(1).lower(), m.group(2).strip()
        if re.search(r"[A-Z]", inner) or len(inner) > 4:
            warns.append(WarningItem(qnum, zone, "SUSPECT_SCRIPT_TAG", f"<{tag}>{inner}</{tag}>"))

    # 2. Unexpected <strong> outside bracketed subheadings like [자료], [그림 설명]
    for m in STRONG_TAG_RE.finditer(frag):
        inner_txt = _strip_tags(m.group(1)).strip()
        if not (inner_txt.startswith("[") and inner_txt.endswith("]")):
            sample = inner_txt if len(inner_txt) <= 36 else inner_txt[:33] + "..."
            warns.append(WarningItem(qnum, zone, "UNEXPECTED_STRONG", f"<strong>{sample}</strong>"))

    # 3. Stray <code> tags (markdown conversion remnant)
    code_matches = CODE_TAG_RE.findall(frag)
    if code_matches:
        samples = ", ".join(_strip_tags(s).strip()[:20] for s in code_matches[:3])
        warns.append(WarningItem(qnum, zone, "STRAY_CODE_TAG", f"{len(code_matches)}x (e.g. {samples})"))

    # Plain-text checks (strip HTML tags to avoid matching attributes)
    plain = _strip_tags(frag)

    # 4. Raw TeX / caret / underscore scripts (e.g. XCl_a, ^°C)
    tex_hits = RAW_TEX_RE.findall(plain)
    if tex_hits:
        uniq = list(dict.fromkeys(tex_hits))
        warns.append(WarningItem(qnum, zone, "RAW_TEX_SCRIPT", ", ".join(uniq)))

    # 5. Unicode sub/superscripts (cause Batang fullwidth spacing gaps)
    uni_hits = UNICODE_SCRIPT_RE.findall(plain)
    if uni_hits:
        uniq = list(dict.fromkeys(uni_hits))
        warns.append(WarningItem(qnum, zone, "UNICODE_SCRIPT", f"{len(uni_hits)}x ({', '.join(uniq)})"))

    # 6. ASCII tilde '~' (should be KICE range operator '∼', including across tag boundaries)
    tilde_hits = ASCII_TILDE_RE.findall(plain)
    if tilde_hits:
        # Capture short surrounding context for first 2 occurrences
        ctxs = [m.group(0).strip() for m in re.finditer(r".{0,6}~.{0,6}", plain)][:2]
        warns.append(WarningItem(qnum, zone, "ASCII_TILDE", f"{len(tilde_hits)}x ({' | '.join(ctxs)})"))

    # 7. Fullwidth 〈보기〉 instead of <보기>
    if FULLWIDTH_BOGI_RE.search(plain):
        warns.append(WarningItem(qnum, zone, "FULLWIDTH_BOGI", "〈보기〉 found (use <보기>)"))

    return warns


def lint_exam_html(html_text: str) -> list[WarningItem]:
    warns: list[WarningItem] = []
    articles = re.findall(r'<article class="q-item" data-q="(\d+)">(.*?)</article>', html_text, re.S)
    if not articles:
        warns.append(WarningItem(0, "body", "NO_QUESTIONS", 'No <article class="q-item"> blocks found'))
        return warns

    for qnum_str, art in articles:
        qnum = int(qnum_str)
        m_score = re.search(r'<span class="m-score">(.*?)</span>', art)
        meta_score = m_score.group(1).strip() if m_score else ""

        m_body = re.search(
            r'<div class="q-body">(.*?)</div>\s*(?:<div class="q-extra|$)',
            art,
            re.S,
        )
        if not m_body:
            warns.append(WarningItem(qnum, "body", "MISSING_Q_BODY", "Could not locate .q-body"))
            continue

        qbody = m_body.group(1)
        fig_boxes = FIG_BOX_RE.findall(qbody)
        main_body = FIG_BOX_RE.sub("", qbody)

        # Score tag check on main printed body
        score_m = SCORE_TAG_RE.search(main_body)
        if meta_score:
            if not score_m:
                warns.append(WarningItem(qnum, "body", "SCORE_MISSING", f"meta={meta_score}, no [{meta_score}] in body"))
            elif score_m.group(1) != meta_score:
                warns.append(
                    WarningItem(qnum, "body", "SCORE_MISMATCH", f"meta={meta_score} vs body=[{score_m.group(1)}]")
                )

        warns.extend(_scan_fragment(qnum, "body", main_body))
        for qb_m in re.finditer(r'<div class="quote-box">(.*?)</div>', main_body, re.S | re.I):
            if not re.search(r"<(p|li)\b", qb_m.group(1), re.I):
                warns.append(
                    WarningItem(qnum, "body", "UNSTRUCTURED_QUOTE_BOX", ".quote-box lacks <p>/<li> (renders blank!)")
                )
        for fb in fig_boxes:
            warns.extend(_scan_fragment(qnum, "fig-box", fb))

    return warns


def main() -> int:
    ap = argparse.ArgumentParser(description="Read-only pre-render warning checker for KICE exam HTML.")
    ap.add_argument("input", type=Path, help="Input exam HTML file")
    ap.add_argument("--json", action="store_true", help="Output warnings as JSON")
    ap.add_argument("--body-only", action="store_true", help="Ignore warnings inside [그림 설명] fig-box")
    ap.add_argument("--strict", action="store_true", help="Exit with code 1 when any warning is found")
    args = ap.parse_args()

    if not args.input.exists():
        print(f"ERROR: File not found: {args.input}", file=sys.stderr)
        return 2

    html_text = args.input.read_text(encoding="utf-8")
    warns = lint_exam_html(html_text)
    if args.body_only:
        warns = [w for w in warns if w.zone == "body"]

    if args.json:
        print(json.dumps([asdict(w) for w in warns], ensure_ascii=False, indent=2))
    else:
        if not warns:
            print(f"[OK] {args.input.name}: 0 warnings")
        else:
            body_cnt = sum(1 for w in warns if w.zone == "body")
            fig_cnt = len(warns) - body_cnt
            print(f"[WARN] {args.input.name}: {len(warns)} warnings (body={body_cnt}, fig-box={fig_cnt})")
            for w in warns:
                q_lbl = f"Q{w.qnum:02d}" if w.qnum else "DOC"
                print(f"  - {q_lbl} [{w.zone:7s}] {w.code:18s}: {w.detail}")

    return 1 if (args.strict and warns) else 0


if __name__ == "__main__":
    raise SystemExit(main())
