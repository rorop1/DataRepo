"""
Read-only pre-render warning checker for KICE exam files (JSON canonical + HTML legacy).

Never modifies the input file. Surfaces known input/preprocessing anomalies
as concise warnings so an agent (or human) can inspect and fix the source
in-place before/after rendering with render_kice_pdf_py.py.

Usage:
  python warning.py exams/exam01/exam_25q_6pages_final_exam01.json
  python warning.py exams/exam01/exam_25q_6pages_final_exam01.json --body-only --strict
  python warning.py old/exam_25q_6pages_final_v4.html --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

UNICODE_SCRIPT_RE = re.compile(r"[₀₁₂₃₄₅₆₇₈₉₊₋⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ]+")
RAW_TEX_RE = re.compile(
    r"(?:\^[°℃])"
    r"|(?<![A-Za-z0-9_])[A-Za-z0-9]+_[A-Za-z0-9]+"
    r"|(?<![A-Za-z0-9_])[A-Za-z0-9]+\^[A-Za-z0-9+-]+"
    r"|\\(?:times|cdot|mu|alpha|beta|gamma)"
    r"|\$[^$\n]+\$"
)
RAW_TEX_OUTSIDE_MATH_RE = re.compile(
    r"(?:\^[°℃])"
    r"|(?<![A-Za-z0-9_])[A-Za-z0-9]+_[A-Za-z0-9]+"
    r"|(?<![A-Za-z0-9_])[A-Za-z0-9]+\^[A-Za-z0-9+-]+"
)
INLINE_MATH_RE = re.compile(r"\$[^$\n]+\$")
MD_STRONG_RE = re.compile(r"\*\*([^\n*]+)\*\*")
MD_BACKTICK_RE = re.compile(r"`([^`\n]+)`")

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


def _strip_inline_math(text: str) -> str:
    return INLINE_MATH_RE.sub(" ", text)


def _format_score(score: Any) -> str:
    if isinstance(score, (int, float)):
        val = float(score)
        if val.is_integer():
            return f"{int(val)}점"
        return f"{val:g}점"
    s = str(score or "").strip()
    s = re.sub(r"^(\d+)\.0(?=점?$)", r"\1", s)
    return s if s.endswith("점") else (f"{s}점" if s else "")


# =============================================================================
# JSON LINTER (Canonical Source of Truth)
# =============================================================================
def _scan_json_text(qnum: int, zone: str, text: str) -> list[WarningItem]:
    warns: list[WarningItem] = []
    if not text:
        return warns

    # 1. Unbalanced $ math delimiters
    if text.count("$") % 2 != 0:
        warns.append(WarningItem(qnum, zone, "UNBALANCED_MATH", "Odd number of '$' delimiters"))

    # 2. Malformed HTML sub/sup if present inside JSON text
    for m in SUSPECT_SCRIPT_TAG_RE.finditer(text):
        tag, inner = m.group(1).lower(), m.group(2).strip()
        if re.search(r"[A-Z]", inner) or len(inner) > 4:
            warns.append(WarningItem(qnum, zone, "SUSPECT_SCRIPT_TAG", f"<{tag}>{inner}</{tag}>"))

    # 3. Markdown bold outside bracketed subheadings like **[자료]**
    for m in MD_STRONG_RE.finditer(text):
        inner = m.group(1).strip()
        if not (inner.startswith("[") and inner.endswith("]")):
            sample = inner if len(inner) <= 36 else inner[:33] + "..."
            warns.append(WarningItem(qnum, zone, "UNEXPECTED_STRONG", f"**{sample}**"))

    # 4. Stray backticks (markdown inline code)
    bt_hits = MD_BACKTICK_RE.findall(text)
    if bt_hits:
        samples = ", ".join(s.strip()[:20] for s in bt_hits[:3])
        warns.append(WarningItem(qnum, zone, "STRAY_BACKTICK", f"{len(bt_hits)}x (e.g. {samples})"))

    # Checks outside $...$ math spans
    no_math = _strip_inline_math(text)

    # 5. Raw TeX scripts outside $...$ (e.g. XCl_a, ^°C)
    tex_hits = RAW_TEX_OUTSIDE_MATH_RE.findall(no_math)
    if tex_hits:
        uniq = list(dict.fromkeys(tex_hits))
        warns.append(WarningItem(qnum, zone, "RAW_TEX_SCRIPT", ", ".join(uniq)))

    # 6. Unicode sub/superscripts (cause Batang fullwidth spacing gaps)
    uni_hits = UNICODE_SCRIPT_RE.findall(text)
    if uni_hits:
        uniq = list(dict.fromkeys(uni_hits))
        warns.append(WarningItem(qnum, zone, "UNICODE_SCRIPT", f"{len(uni_hits)}x ({', '.join(uniq)})"))

    # 7. ASCII tilde '~' outside $...$ (should be KICE '∼')
    tilde_hits = ASCII_TILDE_RE.findall(no_math)
    if tilde_hits:
        ctxs = [m.group(0).strip() for m in re.finditer(r".{0,6}~.{0,6}", no_math)][:2]
        warns.append(WarningItem(qnum, zone, "ASCII_TILDE", f"{len(tilde_hits)}x ({' | '.join(ctxs)})"))

    # 8. Fullwidth 〈보기〉
    if FULLWIDTH_BOGI_RE.search(text):
        warns.append(WarningItem(qnum, zone, "FULLWIDTH_BOGI", "〈보기〉 found (use <보기>)"))

    # 9. Untagged algebraic variables outside $...$ (need LLM/context confirmation -> wrap in $...$)
    untagged_sub_vars = re.findall(r"<(?:sub|sup)>([a-z][+-]?)</(?:sub|sup)>", no_math)
    untagged_inline_vars = re.findall(
        r"(?<![0-9A-Za-z/μ<])([a-ce-z])(?=(?:\s*[:=,<>]|\s*,\s*[a-z]|[은는이가을를와의도]))",
        re.sub(r"<[^>]+>", " ", no_math),
    )
    untagged_hits = list(dict.fromkeys(untagged_sub_vars + untagged_inline_vars))
    if untagged_hits:
        warns.append(
            WarningItem(
                qnum,
                zone,
                "UNTAGGED_MATH_VAR",
                f"Suspect untagged variable(s) outside $...$: {', '.join(untagged_hits[:8])}",
            )
        )

    return warns


def lint_exam_json(data: dict[str, Any]) -> list[WarningItem]:
    warns: list[WarningItem] = []
    items = data.get("items")
    if not isinstance(items, list) or not items:
        warns.append(WarningItem(0, "body", "NO_QUESTIONS", "No items[] found in JSON"))
        return warns

    for it in sorted(items, key=lambda x: int(x.get("q_num", 0))):
        qnum = int(it.get("q_num", 0))
        meta_score = _format_score(it.get("score"))
        qj = it.get("question_json") or {}
        stem = str(qj.get("stem") or "")
        stimuli = qj.get("stimuli") or []
        bogi = qj.get("bogi") or []
        choices = qj.get("choices") or []
        fig_desc = str(qj.get("figure_description") or "")

        stim_texts = [str(s.get("text") or "") for s in stimuli if isinstance(s, dict)]
        body_combined = "\n".join(stim_texts + [stem] + [str(b) for b in bogi] + [str(c) for c in choices])

        # Score check against stem + stimuli
        score_m = SCORE_TAG_RE.search("\n".join(stim_texts + [stem]))
        if meta_score:
            if not score_m:
                warns.append(
                    WarningItem(qnum, "body", "SCORE_MISSING", f"meta={meta_score}, no [{meta_score}] in stem/stimuli")
                )
            elif score_m.group(1) != meta_score:
                warns.append(
                    WarningItem(qnum, "body", "SCORE_MISMATCH", f"meta={meta_score} vs body=[{score_m.group(1)}]")
                )

        # Figure anchor check: if figure_description exists, [fig1] should be placed in stimuli
        if fig_desc.strip() and not any("[fig" in t for t in stim_texts):
            warns.append(
                WarningItem(qnum, "body", "MISSING_FIG_ANCHOR", "figure_description exists but no [fig1] anchor in stimuli")
            )

        warns.extend(_scan_json_text(qnum, "body", body_combined))
        if fig_desc.strip():
            warns.extend(_scan_json_text(qnum, "fig-box", fig_desc))

    return warns


# =============================================================================
# HTML LINTER (Legacy / Derived Preview HTML)
# =============================================================================
def _scan_fragment(qnum: int, zone: str, frag: str) -> list[WarningItem]:
    warns: list[WarningItem] = []

    for m in SUSPECT_SCRIPT_TAG_RE.finditer(frag):
        tag, inner = m.group(1).lower(), m.group(2).strip()
        if re.search(r"[A-Z]", inner) or len(inner) > 4:
            warns.append(WarningItem(qnum, zone, "SUSPECT_SCRIPT_TAG", f"<{tag}>{inner}</{tag}>"))

    for m in STRONG_TAG_RE.finditer(frag):
        inner_txt = _strip_tags(m.group(1)).strip()
        if not (inner_txt.startswith("[") and inner_txt.endswith("]")):
            sample = inner_txt if len(inner_txt) <= 36 else inner_txt[:33] + "..."
            warns.append(WarningItem(qnum, zone, "UNEXPECTED_STRONG", f"<strong>{sample}</strong>"))

    code_matches = CODE_TAG_RE.findall(frag)
    if code_matches:
        samples = ", ".join(_strip_tags(s).strip()[:20] for s in code_matches[:3])
        warns.append(WarningItem(qnum, zone, "STRAY_CODE_TAG", f"{len(code_matches)}x (e.g. {samples})"))

    plain = _strip_tags(frag)

    tex_hits = RAW_TEX_RE.findall(plain)
    if tex_hits:
        uniq = list(dict.fromkeys(tex_hits))
        warns.append(WarningItem(qnum, zone, "RAW_TEX_SCRIPT", ", ".join(uniq)))

    uni_hits = UNICODE_SCRIPT_RE.findall(plain)
    if uni_hits:
        uniq = list(dict.fromkeys(uni_hits))
        warns.append(WarningItem(qnum, zone, "UNICODE_SCRIPT", f"{len(uni_hits)}x ({', '.join(uniq)})"))

    tilde_hits = ASCII_TILDE_RE.findall(plain)
    if tilde_hits:
        ctxs = [m.group(0).strip() for m in re.finditer(r".{0,6}~.{0,6}", plain)][:2]
        warns.append(WarningItem(qnum, zone, "ASCII_TILDE", f"{len(tilde_hits)}x ({' | '.join(ctxs)})"))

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


def lint_exam_file(path: Path) -> list[WarningItem]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return lint_exam_json(json.loads(text))
    return lint_exam_html(text)


def main() -> int:
    ap = argparse.ArgumentParser(description="Read-only pre-render warning checker for KICE exam JSON/HTML.")
    ap.add_argument("input", type=Path, help="Input exam file (.json canonical or .html legacy)")
    ap.add_argument("--json", action="store_true", help="Output warnings as JSON")
    ap.add_argument("--body-only", action="store_true", help="Ignore warnings inside figure_description / fig-box")
    ap.add_argument("--strict", action="store_true", help="Exit with code 1 when any warning is found")
    args = ap.parse_args()

    if not args.input.exists():
        print(f"ERROR: File not found: {args.input}", file=sys.stderr)
        return 2

    warns = lint_exam_file(args.input)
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
                print(f"  - {q_lbl} [{w.zone:7s}] {w.code:22s}: {w.detail}")

    return 1 if (args.strict and warns) else 0


if __name__ == "__main__":
    raise SystemExit(main())
