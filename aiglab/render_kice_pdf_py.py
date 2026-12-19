"""
Pure-Python KICE (평가원) Direct PDF Typesetting Engine (Approach B — Zero Chromium).

Reverse-engineered from 15+ official KICE PDFs (2021~2028 수능 / 6·9월 모평 / 2028 예시문항):
  - Page: B4 (841.92 x 1191.12 pt), L_x0=87.90pt, R_x0=436.56pt, col_w=317.52pt, gutter=15.57pt
  - Typography: 11.21pt body, 95% horizontal scale (95 Tz), natural Hangul adv=10.320pt,
    space adv=5.160pt (0.500 * han), circled ㉠/ⓐ adv=10.320pt, '('=4.086pt, ')'=3.835pt(han)/4.086pt(sp)
  - HWP Per-Line Compression + Justification:
      Compresses word spaces down to ~4.0pt and gentle negative tracking when an extra word fits,
      and distributes positive slack uniformly per line (d_ch / d_sp = 0.15) so spacing inside
      every line (e.g. ㉠은, ㉡과, ㉢은, (가)의, A 시기, B 시기) is 100% consistent.
  - Native TTF subset embedding via ReportLab (zero Type3 fonts, 100% selectable text).

Usage:
  python render_kice_pdf_py.py --input exams/exam01/exam_25q_6pages_final_exam01.json --output exams/exam01/exam_25q_6pages_final_exam01_kice.pdf
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont as FTFont
from PIL import Image as PILImage
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as RLTTFont
from reportlab.pdfgen import canvas as rl_canvas

from panel_combiner import resolve_figure_path

# =============================================================================
# 1. OFFICIAL KICE GEOMETRY & TYPOGRAPHY CONSTANTS (15-PDF Reverse-Engineered)
# =============================================================================
PAGE_W = 841.92
PAGE_H = 1191.12
MARGIN_X = 87.90
COL_W = 317.52
CENTER_X = PAGE_W / 2.0  # 420.96
L_COL_X = MARGIN_X       # 87.90
R_COL_X = PAGE_W - MARGIN_X - COL_W  # 436.50 (~436.56)

# Vertical bounds (top-down coordinates, converted to ReportLab bottom-up via PAGE_H - y)
P1_BODY_TOP = 212.0   # Official 2028 KICE P1 header ends at y=198pt
PN_BODY_TOP = 160.0   # Official 2028 KICE P2~N header rule at y=147.4pt
BODY_BOTTOM = 1074.0  # Official KICE bottom above 1083.5pt diagonal page box

# Unified vertical alignment axis (official KICE: +11.28pt from column left)
INDENT_AXIS = 11.28
BOX_LEFT_REL = 11.20
BOX_W = COL_W - BOX_LEFT_REL  # 306.32 pt

# Typography (15-PDF empirical median: 11.21pt, 95% Tz, han=10.320pt, sp=5.160pt)
BODY_FS = 11.21
HORIZ_SCALE = 0.95        # 95% 장평 (PDF 95 Tz)
HAN_TRACK_EM = -0.0294    # 1.00 * 0.95 - 0.0294 = 0.9206 em -> 10.320pt at 11.21pt
HAN_ADV_EM = 0.9206
SP_ADV_EM = 0.4603        # exact 0.500 * HAN_ADV_EM -> 5.160pt at 11.21pt
STEM_DY = 16.75           # official 16.68~17.28pt
BOGI_DY = 16.75
CHOICE_DY = 17.10

# Choice tab stops relative to INDENT_AXIS (11.28pt)
# Official 5-col tabs: 11.3 / 72.5 / 133.8 / 195.1 / 256.3 pt
CHOICE_5_TABS = [0.0, 61.2, 122.5, 183.8, 245.0]
CHOICE_32_TABS = [0.0, 104.0, 208.0]

DEFAULT_ASSETS_DIR = Path(__file__).resolve().parent / "kice_render_assets"

# =============================================================================
# 2. FONT REGISTRY & EXACT GLYPH METRIC ENGINE
# =============================================================================
class KiceFontMetrics:
    """Loads native/HFT TTFs into ReportLab and computes exact KICE glyph advances."""

    def __init__(self, assets_dir: Path):
        hft = assets_dir / "fonts" / "hft_ttf"
        nat = assets_dir / "fonts" / "native_ttf"
        self.paths = {
            "SMJ": hft / "SMJ.ttf",
            "ENSMJI": hft / "ENSMJI.ttf",
            "JGT": hft / "JGT.ttf",
            "GMJ": hft / "GMJ.ttf",
            "TEJMJ": hft / "TEJMJ.ttf",
            "TEJGT": hft / "TEJGT.ttf",
            "TEDNR": hft / "TEDNR.ttf",
            "TESGR": hft / "TESGR.ttf",
            "HYHWPEQ": nat / "HYHWPEQ.TTF",
            "BATANG": nat / "batang.ttf",
        }
        self.cmaps: dict[str, dict[int, str]] = {}
        self.adv_em: dict[str, dict[int, float]] = {}
        self.ink_box: dict[str, dict[int, tuple[float, float]]] = {}

        for name, path in self.paths.items():
            if not path.exists():
                raise FileNotFoundError(f"Missing required font: {path}")
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(RLTTFont(name, str(path)))
            tt = FTFont(str(path))
            upm = tt["head"].unitsPerEm
            cmap = tt.getBestCmap() or {}
            hmtx = tt["hmtx"]
            glyf = tt["glyf"] if "glyf" in tt else None
            self.cmaps[name] = cmap
            adv_map: dict[int, float] = {}
            box_map: dict[int, tuple[float, float]] = {}
            for cp, gname in cmap.items():
                w, _lsb = hmtx[gname]
                adv_map[cp] = w / upm
                if glyf is not None and gname in glyf:
                    gl = glyf[gname]
                    if hasattr(gl, "xMin"):
                        box_map[cp] = (gl.xMin / upm, gl.xMax / upm)
            self.adv_em[name] = adv_map
            self.ink_box[name] = box_map
            tt.close()

    def has_char(self, font: str, ch: str) -> bool:
        return ord(ch) in self.cmaps[font]

    def resolve_font(
        self,
        ch: str,
        base_font: str = "SMJ",
        is_math: bool = False,
        in_table: bool = False,
    ) -> str:
        """Select authentic KICE font slot for a character."""
        cp = ord(ch)
        if ch == " ":
            return base_font
        # Circled Hangul/Latin/Numbers & Roman numerals -> BATANG
        if ch in "㉠㉡㉢㉣㉤㉥㉦㉧ⓐⓑⓒⓓⓔⓕⓖ①②③④⑤ⅠⅡⅢⅣⅤ":
            return "BATANG"
        # Math symbols / arrows / tilde / degree / Celsius / minus / multiply / dot
        if ch in "→←↔℃∼·×÷±≤≥≠≈∞°−‐–—":
            if cp in self.cmaps["HYHWPEQ"]:
                return "HYHWPEQ"
            if cp in self.cmaps["BATANG"]:
                return "BATANG"
        # Math-tagged Latin variables -> ENSMJI (authentic KICE italic serif math slot)
        if is_math and (("A" <= ch <= "Z") or ("a" <= ch <= "z")):
            if cp in self.cmaps["ENSMJI"]:
                return "ENSMJI"
            if cp in self.cmaps["HYHWPEQ"]:
                return "HYHWPEQ"
        # Official KICE tables: Korean in JGT, Latin/digits in SMJ serif
        if in_table and base_font == "JGT":
            if ("0" <= ch <= "9") or ("A" <= ch <= "Z") or ("a" <= ch <= "z"):
                if cp in self.cmaps["SMJ"]:
                    return "SMJ"
        if cp in self.cmaps[base_font]:
            return base_font
        if cp in self.cmaps["SMJ"]:
            return "SMJ"
        if cp in self.cmaps["HYHWPEQ"]:
            return "HYHWPEQ"
        if cp in self.cmaps["BATANG"]:
            return "BATANG"
        return "BATANG"

    def glyph_metrics(
        self,
        ch: str,
        next_ch: str,
        font: str,
        fs: float,
        scale_x: float = HORIZ_SCALE,
    ) -> tuple[float, float, float]:
        """
        Return (advance_pt, x_draw_offset_pt, y_baseline_offset_pt) for a single glyph
        calibrated directly against 15 official KICE PDFs.
        """
        if ch == " ":
            return (SP_ADV_EM * fs, 0.0, 0.0)

        cp = ord(ch)
        # Baseline correction for HYHWPEQ (asc=0.801 vs SMJ asc=0.860 -> lift +0.064em)
        y_off = 0.064 * fs if font == "HYHWPEQ" else 0.0

        # 1. Hangul syllables & Jamo (exact KICE: 0.9206 em = 10.320pt @ 11.21pt)
        if "\uac00" <= ch <= "\ud7a3" or "\u3131" <= ch <= "\u3163":
            return (HAN_ADV_EM * fs, 0.0, y_off)

        # 2. Circled Hangul/Latin/Numbers (exact KICE: 1.000 * HAN_ADV = 10.320pt @ 11.21pt)
        if ch in "㉠㉡㉢㉣㉤㉥㉦㉧ⓐⓑⓒⓓⓔⓕⓖ①②③④⑤":
            return (HAN_ADV_EM * fs, 0.0, y_off)

        # 3. Roman numerals Ⅰ, Ⅱ: strip excess full-width Batang dead sidebearings
        if ch in ("Ⅰ", "Ⅱ", "Ⅲ"):
            box = self.ink_box["BATANG"].get(cp)
            if box:
                xmin, xmax = box
                ink_w = xmax - xmin
                pad = 0.06
                x_off = -(xmin - pad) * fs * scale_x
                adv = (ink_w + 2 * pad) * fs * scale_x
                return (adv, x_off, y_off)

        # 4. Parentheses '(' and ')' — exact 15-PDF KICE measurements:
        #    '(' = 4.086pt (0.3645em), ')' before Hangul = 3.835pt (0.3421em), ')' before space = 4.086pt
        if ch == "(":
            return (0.3645 * fs, -0.015 * fs, y_off)
        if ch == ")":
            if next_ch and ("\uac00" <= next_ch <= "\ud7a3"):
                return (0.3421 * fs, -0.010 * fs, y_off)
            return (0.3645 * fs, -0.010 * fs, y_off)

        # 5. Punctuation & symbols
        if ch == ".":
            return (0.245 * fs, 0.0, y_off)
        if ch == ",":
            return (0.245 * fs, 0.0, y_off)
        if ch == "?":
            return (0.490 * fs, 0.0, y_off)
        if ch == ":":
            return (0.260 * fs, 0.0, y_off)
        if ch in ("~", "∼"):
            return (0.720 * fs, -0.10 * fs, y_off)
        if ch == "→":
            return (0.920 * fs, 0.0, y_off)
        if ch == "℃":
            return (0.880 * fs, -0.04 * fs, y_off)

        # 6. Digits (exact KICE: 5.16pt = 0.4603em at 11.21pt)
        if "0" <= ch <= "9":
            raw = self.adv_em[font].get(cp, 0.50)
            return (raw * fs * scale_x * 0.968, 0.0, y_off)

        # 7. Latin & general glyphs: use actual TTF advance * scale_x * gentle KICE tracking
        raw = self.adv_em[font].get(cp, 0.55)
        adv = raw * fs * scale_x * 0.965
        return (adv, 0.0, y_off)


# =============================================================================
# 3. INLINE RUN & HWP PER-LINE TYPESETTER (COMPRESSION + JUSTIFICATION)
# =============================================================================
@dataclass
class GlyphItem:
    ch: str
    font: str
    fs: float
    adv: float
    x_off: float
    y_off: float
    scale_x: float = HORIZ_SCALE
    is_space: bool = False
    is_sub: bool = False
    is_sup: bool = False
    color: tuple[float, float, float] = (0.0, 0.0, 0.0)


@dataclass
class InlineRun:
    text: str
    font: str = "SMJ"
    is_math: bool = False
    is_sub: bool = False
    is_sup: bool = False
    is_qnum: bool = False
    color: tuple[float, float, float] = (0.0, 0.0, 0.0)


def normalize_plain_text(text: str) -> str:
    """Normalize plain text artifacts before tokenization."""
    # Collapse internal whitespace/newlines to single space
    text = re.sub(r"\s+", " ", text)
    text = text.replace("^°C", "℃").replace("^℃", "℃")
    text = text.replace("〈보기〉", "<보기>")
    # Official KICE integer point notation: [2.0점] -> [2점], [3.0점] -> [3점] (keep [1.5점], [2.5점])
    text = re.sub(r"\[(\d+)\.0점\]", r"[\1점]", text)
    # ASCII tilde between tokens -> KICE centered range operator ∼
    text = re.sub(
        r"(?<=[0-9A-Za-z가-힣ⅠⅡⅢⅣⅤ㉠-㉣\)])\s*~\s*(?=[0-9A-Za-z가-힣ⅠⅡⅢⅣⅤ㉠-㉣\(])",
        "∼",
        text,
    )
    return text


def expand_unicode_scripts(runs: list[InlineRun]) -> list[InlineRun]:
    """Convert Unicode sub/superscripts (₀~₉, ⁰~⁹, XCl_a) into explicit sub/sup InlineRuns."""
    sub_map = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")
    sup_map = str.maketrans(
        "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ",
        "0123456789+-abcdefghijklmnoprstuvwxyz",
    )
    pat = re.compile(
        r"([₀₁₂₃₄₅₆₇₈₉₊₋]+)|([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ]+)|(?<=[A-Za-z0-9])_([a-z0-9]+)\b"
    )
    out: list[InlineRun] = []
    for r in runs:
        if r.is_sub or r.is_sup:
            out.append(r)
            continue
        pos = 0
        for m in pat.finditer(r.text):
            if m.start() > pos:
                out.append(InlineRun(
                    text=r.text[pos:m.start()], font=r.font, is_math=r.is_math,
                    is_qnum=r.is_qnum, color=r.color
                ))
            if m.group(1):
                out.append(InlineRun(
                    text=m.group(1).translate(sub_map), font=r.font, is_math=r.is_math,
                    is_sub=True, color=r.color
                ))
            elif m.group(2):
                out.append(InlineRun(
                    text=m.group(2).translate(sup_map), font=r.font, is_math=r.is_math,
                    is_sup=True, color=r.color
                ))
            elif m.group(3):
                out.append(InlineRun(
                    text=m.group(3), font=r.font, is_math=r.is_math,
                    is_sub=True, color=r.color
                ))
            pos = m.end()
        if pos < len(r.text):
            out.append(InlineRun(
                text=r.text[pos:], font=r.font, is_math=r.is_math,
                is_qnum=r.is_qnum, color=r.color
            ))
    return out


_UNIT_AFTER_SPACE_RE = re.compile(
    r"^(mL|mol|atm|kJ|mmHg|nm|μm|cm|mm|kg|mg|μg|ppm|m/s|℃|°C|K|M|L|g|m|s|J|V|A|N|W|Pa|Hz|Ω)(?=$|[^A-Za-z])"
)


def runs_to_glyphs(
    runs: list[InlineRun],
    fm: KiceFontMetrics,
    base_fs: float = BODY_FS,
    scale_x: float = HORIZ_SCALE,
    in_table: bool = False,
) -> list[GlyphItem]:
    """Convert InlineRuns into measured GlyphItems."""
    runs = expand_unicode_scripts(runs)
    # Flatten to (ch, run) pairs so we can peek next_ch for ')' context kerning
    flat: list[tuple[str, InlineRun]] = []
    for r in runs:
        for ch in r.text:
            flat.append((ch, r))

    # Collapse consecutive spaces & strip leading/trailing spaces
    cleaned: list[tuple[str, InlineRun]] = []
    for ch, r in flat:
        if ch == " ":
            if not cleaned or cleaned[-1][0] == " ":
                continue
        cleaned.append((ch, r))
    while cleaned and cleaned[-1][0] == " ":
        cleaned.pop()

    full_str = "".join(c for c, _ in cleaned)
    glyphs: list[GlyphItem] = []
    n = len(cleaned)
    for i, (ch, r) in enumerate(cleaned):
        next_ch = cleaned[i + 1][0] if i + 1 < n else ""
        # Official KICE thin non-breaking space between number and unit (2021 화학Ⅱ 2.46pt / 2028 통합과학 1.50pt)
        if ch == " " and i > 0 and cleaned[i - 1][0].isdigit() and not (r.is_sub or r.is_sup or r.is_qnum):
            um = _UNIT_AFTER_SPACE_RE.match(full_str[i + 1 :])
            if um:
                unit_tok = um.group(1)
                thin_adv = (0.072 * base_fs) if unit_tok in ("℃", "°C") else (0.175 * base_fs)
                glyphs.append(GlyphItem(
                    ch=" ", font="BATANG", fs=base_fs, adv=thin_adv, x_off=0.0, y_off=0.0,
                    scale_x=scale_x, is_space=False, color=r.color,
                ))
                continue
        if r.is_sub or r.is_sup:
            fs = base_fs * 0.68
            fnt = fm.resolve_font(ch, base_font=r.font, is_math=r.is_math, in_table=in_table)
            adv, x_off, y_off = fm.glyph_metrics(ch, next_ch, fnt, fs, scale_x)
            y_off += (-0.21 * base_fs) if r.is_sub else (0.36 * base_fs)
            # Slightly tighter sub/sup kerning
            adv *= 0.96
            glyphs.append(GlyphItem(
                ch=ch, font=fnt, fs=fs, adv=adv, x_off=x_off, y_off=y_off,
                scale_x=scale_x, is_space=False, is_sub=r.is_sub, is_sup=r.is_sup,
                color=r.color,
            ))
        elif r.is_qnum:
            fs = base_fs * 1.12
            fnt = "GMJ"
            adv, x_off, y_off = fm.glyph_metrics(ch, next_ch, fnt, fs, 0.95)
            glyphs.append(GlyphItem(
                ch=ch, font=fnt, fs=fs, adv=adv, x_off=x_off, y_off=y_off,
                scale_x=0.95, is_space=(ch == " "), color=r.color,
            ))
        else:
            fs = base_fs
            fnt = fm.resolve_font(ch, base_font=r.font, is_math=r.is_math, in_table=in_table)
            adv, x_off, y_off = fm.glyph_metrics(ch, next_ch, fnt, fs, scale_x)
            glyphs.append(GlyphItem(
                ch=ch, font=fnt, fs=fs, adv=adv, x_off=x_off, y_off=y_off,
                scale_x=scale_x, is_space=(ch == " "), color=r.color,
            ))
    return glyphs


def _split_words(glyphs: list[GlyphItem]) -> list[list[GlyphItem]]:
    """Split glyph list into words (어절), keeping spaces as single-item lists."""
    words: list[list[GlyphItem]] = []
    cur: list[GlyphItem] = []
    for g in glyphs:
        if g.is_space:
            if cur:
                words.append(cur)
                cur = []
            words.append([g])
        else:
            cur.append(g)
    if cur:
        words.append(cur)
    return words


def _is_breakable_gap(g1: GlyphItem, g2: GlyphItem) -> bool:
    """True if inter-character justification adjustment applies between g1 and g2."""
    if g1.is_space or g2.is_space or g1.ch == " " or g2.ch == " ":
        return False
    # Never stretch between base char and its sub/superscript, or inside sub/sup
    if g2.is_sub or g2.is_sup:
        return False
    # Never stretch inside opening/closing paren tightly bound to content: '(' + X or X + ')'
    if g1.ch == "(" or g2.ch == ")":
        return False
    # Never stretch before sentence punctuation
    if g2.ch in ".,?:;":
        return False
    return True


def _line_width(glyphs: list[GlyphItem]) -> float:
    return sum(g.adv for g in glyphs)


def _count_spaces_and_gaps(glyphs: list[GlyphItem]) -> tuple[int, int]:
    n_sp = sum(1 for g in glyphs if g.is_space)
    n_gaps = 0
    for i in range(len(glyphs) - 1):
        if _is_breakable_gap(glyphs[i], glyphs[i + 1]):
            n_gaps += 1
    return n_sp, n_gaps


def _line_badness(glyphs: list[GlyphItem], target_w: float) -> float:
    """Compute perceptual distortion cost of justifying `glyphs` to `target_w`."""
    w = _line_width(glyphs)
    slack = target_w - w
    n_sp, n_gaps = _count_spaces_and_gaps(glyphs)
    if abs(slack) < 0.05:
        return 0.0
    if slack < 0:
        # Compression: allowed up to -1.15pt/space + -0.55pt/gap (reverse-engineered KICE p10!)
        need = -slack
        max_comp = n_sp * 1.15 + n_gaps * 0.55
        if need > max_comp:
            return 1e9
        # Gentle cost for mild compression, rises quadratically near limit
        frac = need / max(max_comp, 1e-6)
        return (frac * 2.2) ** 2
    else:
        # Stretch: spaces up to +1.40pt, gaps up to +0.25pt
        eff_denom = max(n_sp + 0.15 * n_gaps, 0.5)
        d_sp = slack / eff_denom
        return (d_sp / 1.15) ** 2


@dataclass
class TypesetLine:
    glyphs: list[GlyphItem]
    x_start: float
    target_w: float
    justify: bool
    d_sp: float = 0.0
    d_ch: float = 0.0


def layout_paragraph(
    glyphs: list[GlyphItem],
    first_line_w: float,
    cont_line_w: float,
    first_x: float,
    cont_x: float,
    justify: bool = True,
) -> list[TypesetLine]:
    """
    HWP-calibrated word-level line breaker with compression-aware lookahead
    and exact per-line Tc+Tw justification.
    """
    if not glyphs:
        return []

    tokens = _split_words(glyphs)
    # Build word list (non-space words) and keep the space glyph template
    words: list[list[GlyphItem]] = []
    sp_glyph: GlyphItem | None = None
    for tok in tokens:
        if len(tok) == 1 and tok[0].is_space:
            sp_glyph = tok[0]
        else:
            words.append(tok)

    if sp_glyph is None:
        sp_glyph = GlyphItem(
            ch=" ", font="SMJ", fs=glyphs[0].fs,
            adv=SP_ADV_EM * glyphs[0].fs, x_off=0.0, y_off=0.0, is_space=True
        )

    lines_raw: list[tuple[list[GlyphItem], float, float]] = []
    idx = 0
    n_words = len(words)
    line_idx = 0

    while idx < n_words:
        target_w = first_line_w if line_idx == 0 else cont_line_w
        x_start = first_x if line_idx == 0 else cont_x

        cur: list[GlyphItem] = list(words[idx])
        idx += 1

        # Handle single ultra-long word wider than target_w: force char wrap
        if _line_width(cur) > target_w * 1.08 and len(cur) > 4:
            split_at = len(cur) - 1
            while split_at > 1 and _line_width(cur[:split_at]) > target_w:
                split_at -= 1
            rem_word = cur[split_at:]
            cur = cur[:split_at]
            words.insert(idx, rem_word)
            n_words += 1
            lines_raw.append((cur, x_start, target_w))
            line_idx += 1
            continue

        while idx < n_words:
            cand = cur + [sp_glyph] + words[idx]
            w_cand = _line_width(cand)
            if w_cand <= target_w:
                cur = cand
                idx += 1
            else:
                # HWP COMPRESSION CHECK:
                # Can we compress `cand` to fit cleanly instead of leaving `cur` overly stretched?
                if justify:
                    cost_pull = _line_badness(cand, target_w)
                    cost_wrap = _line_badness(cur, target_w)
                    # Pull word onto line if compression is legal and cleaner than stretching `cur`
                    if cost_pull < 1e8 and (cost_pull <= cost_wrap * 1.15 or (w_cand - target_w) <= 6.5):
                        cur = cand
                        idx += 1
                        continue
                break

        lines_raw.append((cur, x_start, target_w))
        line_idx += 1

    # Compute exact per-line (d_sp, d_ch) justification deltas
    result: list[TypesetLine] = []
    for i, (lg, x_s, tw) in enumerate(lines_raw):
        is_last = (i == len(lines_raw) - 1)
        do_just = justify and (not is_last)
        w = _line_width(lg)
        slack = tw - w
        # Also compress last line slightly if it slightly overflowed via compression
        if is_last and slack < -0.1:
            do_just = True

        d_sp = 0.0
        d_ch = 0.0
        if do_just and abs(slack) > 0.05:
            n_sp, n_gaps = _count_spaces_and_gaps(lg)
            if slack < 0:
                # EXACT 15-PDF KICE COMPRESSION LAW:
                # 1) Absorb up to -0.55pt per space first (d_ch = 0)
                # 2) Remaining compression split 3:1 (d_ch / d_sp = 0.333)
                need = -slack
                if n_sp > 0:
                    sp_first = min(need / n_sp, 0.55)
                    d_sp = -sp_first
                    rem = need - sp_first * n_sp
                else:
                    rem = need
                if rem > 0.01:
                    denom = n_sp * 1.0 + n_gaps * 0.333
                    if denom > 0:
                        step = rem / denom
                        extra_sp = min(step, 0.65)  # total d_sp >= -1.20pt
                        d_sp -= extra_sp
                        rem2 = rem - extra_sp * n_sp
                        if n_gaps > 0 and rem2 > 0:
                            d_ch = -(rem2 / n_gaps)
            else:
                # EXACT 15-PDF KICE STRETCH LAW:
                # 1) Absorb up to +0.35pt per space first (d_ch = 0)
                # 2) Remaining stretch split with d_ch / d_sp = 0.15
                if n_sp > 0:
                    sp_first = min(slack / n_sp, 0.35)
                    d_sp = sp_first
                    rem = slack - sp_first * n_sp
                else:
                    rem = slack
                if rem > 0.01:
                    denom = n_sp * 1.0 + n_gaps * 0.15
                    if denom > 0:
                        step = rem / denom
                        # Cap d_sp so spaces never balloon (KICE p90 <= 6.2pt)
                        extra_sp = min(step, 1.15)
                        d_sp += extra_sp
                        rem2 = rem - extra_sp * n_sp
                        if n_gaps > 0 and rem2 > 0:
                            d_ch = rem2 / n_gaps
                    elif n_gaps > 0:
                        d_ch = rem / n_gaps

        result.append(TypesetLine(
            glyphs=lg, x_start=x_s, target_w=tw,
            justify=do_just, d_sp=d_sp, d_ch=d_ch
        ))
    return result


def draw_typeset_line(c: rl_canvas.Canvas, line: TypesetLine, y_top: float) -> None:
    """Render a TypesetLine onto ReportLab canvas at top-down baseline coordinate `y_top`."""
    y_rl = PAGE_H - y_top
    x = line.x_start
    gs = line.glyphs
    n = len(gs)

    # Batch consecutive glyphs? No — placing each glyph at exact (x, y) guarantees
    # 0.001pt accuracy for every font slot, Tz=95%, and exact KICE kerning!
    # Emit real space glyph in SMJ/BATANG so PDF text extraction & search preserve spaces!
    c.saveState()
    prev_color = None
    for i, g in enumerate(gs):
        if g.is_space:
            to = c.beginText()
            to.setTextOrigin(x, y_rl)
            to.setFont("BATANG", g.fs)
            to.textOut(" ")
            c.drawText(to)
        else:
            if g.color != prev_color:
                c.setFillColorRGB(*g.color)
                prev_color = g.color
            to = c.beginText()
            to.setTextOrigin(x + g.x_off, y_rl + g.y_off)
            to.setFont(g.font, g.fs)
            to.setHorizScale(g.scale_x * 100.0)
            to.textOut(g.ch)
            c.drawText(to)

        # Advance x
        x += g.adv
        if g.is_space:
            x += line.d_sp
        elif i + 1 < n and _is_breakable_gap(g, gs[i + 1]):
            x += line.d_ch
    c.restoreState()


# =============================================================================
# 4. STRUCTURED HTML PARSER (Exam HTML -> Clean Document AST)
# =============================================================================
class InlineHTMLParser(HTMLParser):
    """Parses inline HTML fragment into a list of InlineRun objects."""

    def __init__(self, base_font: str = "SMJ", color: tuple[float, float, float] = (0.0, 0.0, 0.0)):
        super().__init__(convert_charrefs=True)
        self.base_font = base_font
        self.color = color
        self.runs: list[InlineRun] = []
        self.stack: list[tuple[str, str]] = []

    def _current_style(self) -> tuple[str, bool, bool, bool, bool]:
        font = self.base_font
        is_math = False
        is_sub = False
        is_sup = False
        is_qnum = False
        for tag, cls in self.stack:
            if tag == "sub":
                is_sub = True
            elif tag == "sup":
                is_sup = True
            elif tag == "span" and "math" in cls:
                is_math = True
            elif tag == "span" and "rm" in cls:
                is_math = False
            elif tag == "span" and "q-num" in cls:
                is_qnum = True
            elif tag == "span" and "box-subhead" in cls:
                font = "JGT"
        return font, is_math, is_sub, is_sup, is_qnum

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        cls = dict(attrs).get("class", "") or ""
        self.stack.append((tag.lower(), cls))

    def handle_endtag(self, tag: str):
        t = tag.lower()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == t:
                self.stack.pop(i)
                break

    def handle_data(self, data: str):
        if not data:
            return
        txt = normalize_plain_text(data)
        if not txt:
            return
        font, is_math, is_sub, is_sup, is_qnum = self._current_style()
        self.runs.append(InlineRun(
            text=txt, font=font, is_math=is_math,
            is_sub=is_sub, is_sup=is_sup, is_qnum=is_qnum, color=self.color
        ))


def parse_inline(
    frag: str,
    base_font: str = "SMJ",
    color: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> list[InlineRun]:
    # Pure inline HTML parser — math variables must be explicitly tagged via $...$ in canonical JSON
    frag = re.sub(r"<strong>(\[[^\]]+\])</strong>", r'<span class="box-subhead">\1</span>', frag)
    p = InlineHTMLParser(base_font=base_font, color=color)
    p.feed(frag)
    p.close()
    return p.runs


@dataclass
class Block:
    kind: str  # 'stem', 'p', 'placeholder', 'table', 'quote', 'bogi', 'choices', 'ul'
    data: Any


def parse_q_body_blocks(qnum: int, body_html: str) -> list[Block]:
    """Parse a question's q-body HTML into ordered semantic Blocks."""
    # Tokenize top-level blocks inside q-body
    blocks: list[Block] = []
    # Match top-level <p>...</p>, <div class="...">...</div> (handling nested divs!), <ul>...</ul>
    pos = 0
    n = len(body_html)

    def _find_matching_close(s: str, start: int, tag: str) -> int:
        depth = 1
        i = start
        open_pat = re.compile(rf"<{tag}\b[^>]*>", re.I)
        close_pat = re.compile(rf"</{tag}\s*>", re.I)
        while i < len(s) and depth > 0:
            mo = open_pat.search(s, i)
            mc = close_pat.search(s, i)
            if not mc:
                return len(s)
            if mo and mo.start() < mc.start():
                depth += 1
                i = mo.end()
            else:
                depth -= 1
                i = mc.end()
        return i

    first_p = True
    while pos < n:
        m = re.search(r"<(p|div|ul|table)\b([^>]*)>", body_html[pos:], re.I)
        if not m:
            break
        tag = m.group(1).lower()
        attrs = m.group(2)
        inner_start = pos + m.end()
        block_end = _find_matching_close(body_html, inner_start, tag)
        close_m = re.search(rf"</{tag}\s*>$", body_html[inner_start:block_end], re.I)
        inner = body_html[inner_start : inner_start + close_m.start()] if close_m else body_html[inner_start:block_end]
        pos = block_end

        cls_m = re.search(r'class=["\']([^"\']+)["\']', attrs)
        cls = cls_m.group(1) if cls_m else ""

        if tag == "p":
            if first_p and "q-num" in inner:
                # Extract qnum text and rest
                qm = re.match(r'\s*<span class="q-num">(.*?)</span>\s*(.*)', inner, re.S)
                if qm:
                    blocks.append(Block("stem", {"qnum_str": qm.group(1).strip(), "rest_html": qm.group(2).strip()}))
                else:
                    blocks.append(Block("stem", {"qnum_str": f"{qnum}.", "rest_html": inner.strip()}))
                first_p = False
            else:
                # Respect explicit <br> inside <p> (e.g. [실험 과정 및 결과]<br>그림과 같이...)
                sub_ps = [s.strip() for s in re.split(r"<br\s*/?>", inner, flags=re.I) if s.strip()]
                for sp_html in sub_ps:
                    blocks.append(Block("p", {"html": sp_html}))
        elif tag == "div" and "fig-box" in cls:
            desc = re.sub(r"^\s*<strong>\s*\[그림\s*설명\]\s*</strong>\s*", "", inner.strip())
            blocks.append(Block("placeholder", {"html": desc, "qnum": qnum}))
        elif tag == "div" and "bogi-box" in cls:
            bm = re.search(r'<div class=["\']bogi-body["\']>(.*?)</div>', inner, re.S)
            raw_body = bm.group(1).strip() if bm else inner.strip()
            parts = [p.strip() for p in re.split(r"<br\s*/?>", raw_body) if p.strip()]
            bogi_items = []
            for pt in parts:
                pm = re.match(r"^([ㄱㄴㄷㄹ]\.)\s*(.*)$", pt, re.S)
                if pm:
                    bogi_items.append((pm.group(1), pm.group(2).strip()))
                else:
                    bogi_items.append(("", pt))
            blocks.append(Block("bogi", {"items": bogi_items}))
        elif tag == "div" and "choices" in cls:
            spans = [s.strip() for s in re.findall(r"<span>(.*?)</span>", inner, re.S)]
            blocks.append(Block("choices", {"options": spans}))
        elif tag == "div" and "tbl-wrap" in cls:
            rows = []
            for tr_m in re.finditer(r"<tr[^>]*>(.*?)</tr>", inner, re.S):
                tr_inner = tr_m.group(1)
                cells = []
                is_hdr = False
                for cm in re.finditer(r"<(th|td)([^>]*)>(.*?)</\1>", tr_inner, re.S):
                    if cm.group(1).lower() == "th":
                        is_hdr = True
                    cells.append(cm.group(3).strip())
                if cells:
                    rows.append((is_hdr, cells))
            blocks.append(Block("table", {"rows": rows}))
        elif tag == "div" and "quote-box" in cls:
            # Parse internal paragraphs and ul/li
            sub_blocks = []
            for sm in re.finditer(r"<(p|li)[^>]*>(.*?)</\1>", inner, re.S):
                sub_blocks.append((sm.group(1).lower(), sm.group(2).strip()))
            blocks.append(Block("quote", {"items": sub_blocks}))
        elif tag == "ul":
            lis = [li.strip() for li in re.findall(r"<li[^>]*>(.*?)</li>", inner, re.S)]
            blocks.append(Block("ul", {"items": lis}))

    return blocks


def _is_subhead_block(blk: Block) -> bool:
    return blk.kind == "p" and bool(
        re.fullmatch(r'\s*<span class="box-subhead">\[[^\]]+\]</span>\s*', blk.data["html"])
    )


def _is_closing_prompt(blk: Block) -> bool:
    if blk.kind in ("bogi", "choices"):
        return True
    if blk.kind == "p":
        plain = re.sub(r"<[^>]+>", "", blk.data["html"]).strip()
        if "?" in plain or re.search(r"\[\d(?:\.\d)?점\]", plain):
            return True
    return False


def _auto_box_material_blocks(blocks: list[Block]) -> list[Block]:
    """
    General KICE material-box grouping rule:
      1) If a question contains any bracketed subheading ([자료], [실험 과정], [실험 과정 및 결과],
         [탐구 과정], [원자 모형] 등), wrap the entire contiguous material slice after the intro stem
         and before the closing question prompt / <보기> / choices in ONE unified 0.36pt composite_box.
      2) Otherwise, wrap any standalone (가)/(나)/(다) phenomenon/reaction bullet list in a composite_box.
    """
    if any(_is_subhead_block(b) for b in blocks):
        start = 1 if (blocks and blocks[0].kind == "stem") else 0
        end = len(blocks)
        for idx in range(start, len(blocks)):
            if _is_closing_prompt(blocks[idx]):
                end = idx
                break
        if end > start:
            return (
                blocks[:start]
                + [Block("composite_box", {"blocks": blocks[start:end]})]
                + blocks[end:]
            )

    out: list[Block] = []
    for blk in blocks:
        if blk.kind == "ul" and blk.data["items"]:
            first_plain = re.sub(r"<[^>]+>", "", blk.data["items"][0]).strip()
            if re.match(r"^\([가나다라]\)", first_plain):
                out.append(Block("composite_box", {"blocks": [blk]}))
                continue
        out.append(blk)
    return out


def extract_pages_from_html(html_text: str) -> list[dict]:
    page_matches = re.findall(
        r'<section class="exam-page" id="page-(\d+)">(.*?)</section>',
        html_text,
        re.S,
    )
    if not page_matches:
        raise ValueError("No <section class='exam-page'> blocks found.")
    pages = []
    for pnum_str, pbody in page_matches:
        m = re.search(
            r'<div class="col col-left">(.*?)</div>\s*<div class="col col-right">(.*?)</div>\s*</div>\s*<div class="p-foot">',
            pbody,
            re.S,
        )
        if not m:
            raise ValueError(f"Could not parse columns on page {pnum_str}.")

        def _extract_items(col_html: str) -> list[dict]:
            items = []
            for qnum, qbody in re.findall(
                r'<article class="q-item" data-q="(\d+)">.*?<div class="q-body">(.*?)</div>\s*(?:<div class="q-extra|</article>)',
                col_html,
                re.S,
            ):
                items.append({
                    "qnum": int(qnum),
                    "blocks": _auto_box_material_blocks(parse_q_body_blocks(int(qnum), qbody.strip())),
                })
            return items

        pages.append({
            "page": int(pnum_str),
            "left": _extract_items(m.group(1)),
            "right": _extract_items(m.group(2)),
        })
    return pages


def _latex_to_html(expr: str) -> str:
    """Convert lightweight inline LaTeX math (e.g. \\text{H}_2\\text{O}, 20^\\circ\\text{C}) to inline HTML."""
    s = expr.strip()
    s = re.sub(r"\^\\circ\s*\\text\{C\}|\^\\circ\s*\\mathrm\{C\}|\^\\circ\s*C", "℃", s)
    s = s.replace(r"\circ", "°")
    s = s.replace(r"\sim", "∼")
    s = s.replace(r"\mu", "μ")
    s = s.replace(r"\times", "×").replace(r"\cdot", "·")
    s = s.replace(r"\,", " ")
    # Preserve \text{...} and \mathrm{...} as upright (<span class="rm">) inside math spans
    rm_tokens: list[str] = []
    def _stash_rm(m: re.Match) -> str:
        idx = len(rm_tokens)
        rm_tokens.append(f'<span class="rm">{html_lib.escape(m.group(1), quote=False)}</span>')
        return f"\x01R{idx}\x01"
    s = re.sub(r"\\(?:text|mathrm)\{([^{}]*)\}", _stash_rm, s)
    s = html_lib.escape(s, quote=False)
    # Braced & single-char sub/superscripts
    s = re.sub(r"_\{([^{}]+)\}", r"<sub>\1</sub>", s)
    s = re.sub(r"\^\{([^{}]+)\}", r"<sup>\1</sup>", s)
    s = re.sub(r"_([A-Za-z0-9+-])", r"<sub>\1</sub>", s)
    s = re.sub(r"\^([A-Za-z0-9+-])", r"<sup>\1</sup>", s)
    for idx, tok in enumerate(rm_tokens):
        s = s.replace(f"\x01R{idx}\x01", tok)
    return f'<span class="math">{s}</span>'


def _md_inline_to_html(text: str) -> str:
    """Convert inline Markdown + $...$ LaTeX from canonical JSON into inline HTML for parse_inline()."""
    if not text:
        return ""
    tokens: list[str] = []

    def _stash(html_snip: str) -> str:
        idx = len(tokens)
        tokens.append(html_snip)
        return f"\x00T{idx}\x00"

    # 1. Stash $...$ math spans first
    s = re.sub(r"\$([^$\n]+)\$", lambda m: _stash(_latex_to_html(m.group(1))), text)
    # 2. Stash explicit HTML <sub>/<sup> if already present in JSON
    s = re.sub(
        r"<(sub|sup)>(.*?)</\1>",
        lambda m: _stash(f"<{m.group(1).lower()}>{html_lib.escape(m.group(2), quote=False)}</{m.group(1).lower()}>"),
        s,
        flags=re.I,
    )
    # 3. Stash bracketed subheadings **[자료]**, **[실험 과정]**
    s = re.sub(
        r"\*\*(\[[^\]\n]+\])\*\*",
        lambda m: _stash(f'<span class="box-subhead">{html_lib.escape(m.group(1), quote=False)}</span>'),
        s,
    )
    # 4. Strip stray **bold** and `code` spans (KICE body has no inline bold/code styling)
    s = re.sub(r"\*\*([^\n*]+)\*\*", r"\1", s)
    s = re.sub(r"`([^`\n]+)`", r"\1", s)
    # 5. Escape raw text and restore stashed HTML tokens
    s = html_lib.escape(s, quote=False)
    for idx, tok in enumerate(tokens):
        s = s.replace(f"\x00T{idx}\x00", tok)
    return s


def _parse_md_blocks(text: str, fig_desc: str, fig_used: list[bool]) -> list[Block]:
    """Parse a Markdown stimulus/stem string into ordered semantic Blocks."""
    blocks: list[Block] = []
    if not text or not text.strip():
        return blocks

    chunks = [c.strip() for c in re.split(r"\n\s*\n", text.strip()) if c.strip()]
    for chunk in chunks:
        lines = [ln.rstrip() for ln in chunk.splitlines() if ln.strip()]
        if not lines:
            continue

        # Standalone [fig1] anchor
        if len(lines) == 1 and re.fullmatch(r"\[fig\d*\]", lines[0].strip(), re.I):
            desc_clean = re.sub(r"^\s*\[fig\d*\]\s*", "", fig_desc.strip(), flags=re.I)
            blocks.append(Block("placeholder", {"html": _md_inline_to_html(desc_clean)}))
            fig_used[0] = True
            continue

        # Markdown pipe table
        if len(lines) >= 2 and lines[0].lstrip().startswith("|") and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[1]):
            rows = []
            for r_idx, ln in enumerate(lines):
                if r_idx == 1:
                    continue  # separator row
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                rows.append((r_idx == 0, [_md_inline_to_html(c) for c in cells]))
            blocks.append(Block("table", {"rows": rows}))
            continue

        # Blockquote (> ...)
        if all(ln.lstrip().startswith(">") for ln in lines):
            q_items = []
            for ln in lines:
                body = re.sub(r"^\s*>\s*", "", ln)
                if re.match(r"^[-◦•]\s+", body):
                    q_items.append(("li", _md_inline_to_html(re.sub(r"^[-◦•]\s+", "", body))))
                else:
                    q_items.append(("p", _md_inline_to_html(body)))
            blocks.append(Block("quote", {"items": q_items}))
            continue

        # Bullet list (- ... or ◦ ...)
        if all(re.match(r"^\s*[-◦•]\s+", ln) for ln in lines):
            ul_items = [_md_inline_to_html(re.sub(r"^\s*[-◦•]\s+", "", ln)) for ln in lines]
            blocks.append(Block("ul", {"items": ul_items}))
            continue

        # Mixed subheading + bullets or multi-line paragraph (e.g. **[실험 과정]**\n◦ ...)
        if len(lines) >= 2 and re.match(r"^(?:\*\*\[[^\]]+\]\*\*|\[[^\]]+\])$", lines[0].strip()):
            subhead = lines[0].strip()
            if not subhead.startswith("**"):
                subhead = f"**{subhead}**"
            blocks.append(Block("p", {"html": _md_inline_to_html(subhead)}))
            rest_lines = lines[1:]
            if all(re.match(r"^\s*[-◦•]\s+", ln) for ln in rest_lines):
                blocks.append(Block("ul", {"items": [_md_inline_to_html(re.sub(r"^\s*[-◦•]\s+", "", ln)) for ln in rest_lines]}))
            else:
                for rl in rest_lines:
                    blocks.append(Block("p", {"html": _md_inline_to_html(rl)}))
            continue

        # Regular paragraph (join soft-wrapped lines unless trailing two spaces / explicit line breaks)
        if len(lines) == 1:
            txt = lines[0].strip()
            if re.fullmatch(r"\[[^\]]+\]", txt):
                txt = f"**{txt}**"
            blocks.append(Block("p", {"html": _md_inline_to_html(txt)}))
        else:
            for ln in lines:
                blocks.append(Block("p", {"html": _md_inline_to_html(ln.strip())}))

    return blocks


def extract_pages_from_json(json_data: dict[str, Any]) -> list[dict]:
    """Convert canonical exam JSON (selected_items_v4 schema) into KICE renderer pages."""
    items = json_data.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("No items[] found in exam JSON.")

    by_page: dict[int, list[dict]] = {}
    for it in sorted(items, key=lambda x: (int(x.get("page", 1)), int(x.get("q_num", 0)))):
        pnum = int(it.get("page", 1))
        qnum = int(it.get("q_num", 0))
        qj = it.get("question_json") or {}
        fig_desc = str(qj.get("figure_description") or "")
        fig_used = [False]

        blocks: list[Block] = []
        for s in qj.get("stimuli") or []:
            if isinstance(s, dict) and s.get("text"):
                blocks.extend(_parse_md_blocks(str(s["text"]), fig_desc, fig_used))

        # If figure_description exists without an explicit [fig1] anchor, insert after first "그림" paragraph
        if fig_desc.strip() and not fig_used[0]:
            desc_clean = re.sub(r"^\s*\[fig\d*\]\s*", "", fig_desc.strip(), flags=re.I)
            ph_blk = Block("placeholder", {"html": _md_inline_to_html(desc_clean)})
            ins_idx = len(blocks)
            for idx, b in enumerate(blocks):
                if b.kind == "p" and "그림" in str(b.data.get("html", "")):
                    ins_idx = idx + 1
                    break
            blocks.insert(ins_idx, ph_blk)

        # Tag all placeholder blocks with question metadata for Phase 2 figure lookup
        item_id = str(it.get("id") or "").strip()
        for b in blocks:
            if b.kind == "placeholder":
                b.data.setdefault("qnum", qnum)
                b.data.setdefault("item_id", item_id)

        # Stem block(s)
        stem_txt = str(qj.get("stem") or "").strip()
        if stem_txt:
            blocks.extend(_parse_md_blocks(stem_txt, fig_desc, fig_used))

        # Promote first paragraph to "stem" (carries question number)
        for idx, b in enumerate(blocks):
            if b.kind == "p":
                blocks[idx] = Block("stem", {"qnum_str": f"{qnum}.", "rest_html": b.data["html"]})
                break

        # <보기>
        bogi_list = qj.get("bogi") or []
        if bogi_list:
            bogi_items = []
            for raw in bogi_list:
                s = str(raw).strip()
                pm = re.match(r"^([ㄱㄴㄷㄹ]\.)\s*(.*)$", s, re.S)
                if pm:
                    bogi_items.append((pm.group(1), _md_inline_to_html(pm.group(2).strip())))
                else:
                    bogi_items.append(("", _md_inline_to_html(s)))
            blocks.append(Block("bogi", {"items": bogi_items}))

        # Choices
        choices_list = qj.get("choices") or []
        if choices_list:
            blocks.append(Block("choices", {"options": [_md_inline_to_html(str(c).strip()) for c in choices_list]}))

        blocks = _auto_box_material_blocks(blocks)
        by_page.setdefault(pnum, []).append({"qnum": qnum, "item_id": item_id, "col": it.get("col"), "blocks": blocks})

    pages: list[dict] = []
    for pnum in sorted(by_page):
        p_items = by_page[pnum]
        if any(it.get("col") in ("left", "right") for it in p_items):
            left = [it for it in p_items if it.get("col") != "right"]
            right = [it for it in p_items if it.get("col") == "right"]
        else:
            mid = len(p_items) // 2
            left, right = p_items[:mid], p_items[mid:]
        pages.append({"page": pnum, "left": left, "right": right})
    return pages


# =============================================================================
# 5. BLOCK MEASUREMENT & RENDERING ENGINE
# =============================================================================
def _shift_ops_y(ops: list[tuple[str, Any]], dy: float) -> list[tuple[str, Any]]:
    """Vertically shift all draw operations by `dy` (for recursive composite_box layout)."""
    shifted: list[tuple[str, Any]] = []
    for kind, data in ops:
        if kind == "line":
            ln, ly = data
            shifted.append((kind, (ln, ly + dy)))
        elif kind in ("placeholder_rect", "quote_rect"):
            bx, by, bw, bh = data
            shifted.append((kind, (bx, by + dy, bw, bh)))
        elif kind == "bogi_box":
            bx, by, bw, bh, bfs = data
            shifted.append((kind, (bx, by + dy, bw, bh, bfs)))
        elif kind == "figure_image":
            img_path, fx, fy, fw, fh = data
            shifted.append((kind, (img_path, fx, fy + dy, fw, fh)))
        elif kind == "table":
            tx, tw, col_ws, row_layouts, t_fs, t_dy, pad_x = data
            new_rows = [(ry + dy, rh, is_hdr, cl) for (ry, rh, is_hdr, cl) in row_layouts]
            shifted.append((kind, (tx, tw, col_ws, new_rows, t_fs, t_dy, pad_x)))
        else:
            shifted.append((kind, data))
    return shifted


class KiceBlockRenderer:
    """Measures and renders every KICE question block with 0.01pt coordinate accuracy."""

    def __init__(self, fm: KiceFontMetrics, figures_dir: Path | None = None):
        self.fm = fm
        self.figures_dir = Path(figures_dir) if figures_dir else None

    def layout_question(
        self,
        q: dict,
        col_x: float,
        fs: float = BODY_FS,
        dy: float = STEM_DY,
        ph_fs: float = 8.4,
        ph_dy: float = 11.4,
        block_gap: float = 5.5,
        max_fig_w_ratio: float = 0.92,
        max_fig_h: float = 175.0,
    ) -> tuple[float, list[tuple[str, Any]]]:
        """
        Pre-layout all blocks of a question starting at local y=0.
        Returns (total_height, draw_ops) where draw_ops are relative to local y=0.
        """
        return self._layout_blocks(
            q["blocks"],
            col_x=col_x,
            text_x=col_x + INDENT_AXIS,
            text_w=COL_W - INDENT_AXIS,
            box_x_default=col_x + BOX_LEFT_REL,
            box_w_default=BOX_W,
            fs=fs,
            dy=dy,
            ph_fs=ph_fs,
            ph_dy=ph_dy,
            block_gap=block_gap,
            max_fig_w_ratio=max_fig_w_ratio,
            max_fig_h=max_fig_h,
        )

    def _layout_blocks(
        self,
        blocks: list[Block],
        col_x: float,
        text_x: float,
        text_w: float,
        box_x_default: float,
        box_w_default: float,
        fs: float = BODY_FS,
        dy: float = STEM_DY,
        ph_fs: float = 8.4,
        ph_dy: float = 11.4,
        block_gap: float = 5.5,
        max_fig_w_ratio: float = 0.92,
        max_fig_h: float = 175.0,
    ) -> tuple[float, list[tuple[str, Any]]]:
        ops: list[tuple[str, Any]] = []
        y = 0.0

        for b_idx, blk in enumerate(blocks):
            if b_idx > 0:
                y += block_gap

            if blk.kind == "stem":
                qnum_str = blk.data["qnum_str"]
                rest_html = blk.data["rest_html"]
                # Question number placed at col_x, text starts at col_x + qnum_w + gap
                q_glyphs = runs_to_glyphs(
                    [InlineRun(text=qnum_str, font="GMJ", is_qnum=True)],
                    self.fm, base_fs=fs
                )
                q_w = _line_width(q_glyphs)
                first_text_offset = max(q_w + 4.2, INDENT_AXIS + 4.5)
                rest_glyphs = runs_to_glyphs(parse_inline(rest_html), self.fm, base_fs=fs)
                lines = layout_paragraph(
                    rest_glyphs,
                    first_line_w=COL_W - first_text_offset,
                    cont_line_w=COL_W - INDENT_AXIS,
                    first_x=col_x + first_text_offset,
                    cont_x=col_x + INDENT_AXIS,
                    justify=True,
                )
                # Draw qnum on first line's baseline
                y += fs * 0.86
                ops.append(("line", (TypesetLine(q_glyphs, col_x, q_w, False), y)))
                for li, ln in enumerate(lines):
                    if li > 0:
                        y += dy
                    ops.append(("line", (ln, y)))
                y += fs * 0.24

            elif blk.kind == "p":
                p_glyphs = runs_to_glyphs(parse_inline(blk.data["html"]), self.fm, base_fs=fs)
                # Official KICE: indent closing question prompt ("이에 대한 설명으로...") by 1 Hangul char
                is_top_level = abs(text_x - (col_x + INDENT_AXIS)) < 0.5
                first_indent = (HAN_ADV_EM * fs) if (is_top_level and _is_closing_prompt(blk)) else 0.0
                lines = layout_paragraph(
                    p_glyphs,
                    first_line_w=text_w - first_indent,
                    cont_line_w=text_w,
                    first_x=text_x + first_indent,
                    cont_x=text_x,
                    justify=True,
                )
                y += fs * 0.86
                for li, ln in enumerate(lines):
                    if li > 0:
                        y += dy
                    ops.append(("line", (ln, y)))
                y += fs * 0.24

            elif blk.kind == "placeholder":
                box_x = box_x_default
                box_w = box_w_default
                fig_path = resolve_figure_path(
                    self.figures_dir,
                    qnum=blk.data.get("qnum"),
                    item_id=blk.data.get("item_id"),
                )
                if fig_path is not None:
                    with PILImage.open(fig_path) as im:
                        img_w, img_h = im.size
                    if img_w > 0 and img_h > 0:
                        max_fig_w = (box_w - 4.0) * max_fig_w_ratio
                        scale = min(max_fig_w / img_w, max_fig_h / img_h)
                        draw_w = img_w * scale
                        draw_h = img_h * scale
                        draw_x = box_x + (box_w - draw_w) / 2.0
                        draw_y = y + 2.0
                        ops.append(("figure_image", (fig_path, draw_x, draw_y, draw_w, draw_h)))
                        y = draw_y + draw_h + 2.0
                        continue

                pad_x = 7.0
                pad_top = 5.0
                pad_bot = 5.0
                inner_w = box_w - 2 * pad_x

                lbl_glyphs = runs_to_glyphs(
                    [InlineRun(text="[PLACEHOLDER BOX · 도판 미구현]", font="JGT", color=(0.35, 0.35, 0.35))],
                    self.fm, base_fs=ph_fs * 0.92
                )
                desc_glyphs = runs_to_glyphs(
                    parse_inline(blk.data["html"], base_font="SMJ", color=(0.20, 0.20, 0.20)),
                    self.fm, base_fs=ph_fs
                )
                desc_lines = layout_paragraph(
                    desc_glyphs,
                    first_line_w=inner_w,
                    cont_line_w=inner_w,
                    first_x=box_x + pad_x,
                    cont_x=box_x + pad_x,
                    justify=True,
                )
                box_top = y
                cur_y = y + pad_top + ph_fs * 0.85
                lbl_y = cur_y
                cur_y += ph_dy * 0.95
                line_ops = []
                for li, ln in enumerate(desc_lines):
                    if li > 0:
                        cur_y += ph_dy
                    line_ops.append((ln, cur_y))
                box_bot = cur_y + ph_fs * 0.28 + pad_bot
                ops.append(("placeholder_rect", (box_x, box_top, box_w, box_bot - box_top)))
                ops.append(("line", (TypesetLine(lbl_glyphs, box_x + pad_x, inner_w, False), lbl_y)))
                for ln, ly in line_ops:
                    ops.append(("line", (ln, ly)))
                y = box_bot

            elif blk.kind == "bogi":
                box_x = col_x + BOX_LEFT_REL
                box_w = BOX_W
                pad_l = 8.2
                pad_r = 8.2
                pad_top = 10.5
                pad_bot = 5.5
                key_indent = 18.5  # Official 15-PDF KICE ㄱ. hanging indent = 18.50pt!
                text_x = box_x + pad_l + key_indent
                text_w = box_w - pad_l - pad_r - key_indent

                box_top = y + 3.0  # room for top <보 기> label
                cur_y = box_top + pad_top + fs * 0.86
                item_ops = []
                for idx_i, (key, val_html) in enumerate(blk.data["items"]):
                    if idx_i > 0:
                        cur_y += dy * 1.04
                    if key:
                        k_glyphs = runs_to_glyphs([InlineRun(text=key, font="SMJ")], self.fm, base_fs=fs)
                        item_ops.append((TypesetLine(k_glyphs, box_x + pad_l, key_indent, False), cur_y))
                        v_glyphs = runs_to_glyphs(parse_inline(val_html), self.fm, base_fs=fs)
                        v_lines = layout_paragraph(
                            v_glyphs, first_line_w=text_w, cont_line_w=text_w,
                            first_x=text_x, cont_x=text_x, justify=True
                        )
                    else:
                        v_glyphs = runs_to_glyphs(parse_inline(val_html), self.fm, base_fs=fs)
                        v_lines = layout_paragraph(
                            v_glyphs, first_line_w=box_w - pad_l - pad_r, cont_line_w=box_w - pad_l - pad_r,
                            first_x=box_x + pad_l, cont_x=box_x + pad_l, justify=True
                        )
                    for li, ln in enumerate(v_lines):
                        if li > 0:
                            cur_y += dy
                        item_ops.append((ln, cur_y))
                box_bot = cur_y + fs * 0.25 + pad_bot
                ops.append(("bogi_box", (box_x, box_top, box_w, box_bot - box_top, fs)))
                for ln, ly in item_ops:
                    ops.append(("line", (ln, ly)))
                y = box_bot

            elif blk.kind == "table":
                rows = blk.data["rows"]
                if not rows:
                    continue
                n_cols = max(len(r[1]) for r in rows)
                box_x = box_x_default
                box_w = box_w_default
                # Official 12-PDF KICE tables: JGT 10.02pt for Korean + SMJ/HYHWPEQ for Latin/digits
                t_fs = min(10.02, fs * 0.90)
                t_dy = t_fs * 1.38
                pad_y = 5.6
                pad_x = 6.0

                # Pre-measure every cell (glyphs, natural width, plain text length)
                cell_meta: list[tuple[bool, list[tuple[list[GlyphItem], float, int]]]] = []
                col_nat_ws = [0.0] * n_cols
                col_scores = [0.0] * n_cols
                for is_hdr, cells in rows:
                    row_meta = []
                    for ci, cell_html in enumerate(cells):
                        cg = runs_to_glyphs(
                            parse_inline(cell_html, base_font="JGT"),
                            self.fm, base_fs=t_fs, in_table=True
                        )
                        gw = _line_width(cg)
                        plain_len = len(re.sub(r"<[^>]+>", "", cell_html).strip())
                        row_meta.append((cg, gw, plain_len))
                        w_nat = gw + 2 * pad_x + 12.0
                        col_nat_ws[ci] = max(col_nat_ws[ci], w_nat)
                        col_scores[ci] = max(col_scores[ci], min(gw + 2 * pad_x + 4.0, box_w * 0.72))
                    cell_meta.append((is_hdr, row_meta))

                # Compact centered table width for short-content tables (official KICE style)
                min_compact_col = 42.0
                compact_ws = [max(min_compact_col, w) for w in col_nat_ws]
                if sum(compact_ws) < box_w * 0.90:
                    # Equalize value columns (1..n-1) when their natural widths are similar
                    if n_cols >= 3:
                        val_ws = compact_ws[1:]
                        if max(val_ws) <= min(val_ws) * 1.45:
                            eq_w = max(val_ws)
                            compact_ws = [compact_ws[0]] + [eq_w] * (n_cols - 1)
                    # Keep compact tables stately (74% ~ 90% of box_w) and centered
                    sum_c = sum(compact_ws)
                    min_tbl_w = box_w * 0.74
                    if sum_c < min_tbl_w:
                        sc = min_tbl_w / sum_c
                        col_ws = [w * sc for w in compact_ws]
                    elif sum_c <= box_w * 0.92:
                        col_ws = compact_ws
                    else:
                        sc = (box_w * 0.90) / sum_c
                        col_ws = [w * sc for w in compact_ws]
                    tbl_w = sum(col_ws)
                    tbl_x = box_x + (box_w - tbl_w) / 2.0
                else:
                    # Full-width table with proportional column widths
                    min_w = min(46.0, box_w / n_cols)
                    raw_sum = sum(col_scores) or 1.0
                    col_ws = [max(min_w, box_w * (s / raw_sum)) for s in col_scores]
                    w_scale = box_w / sum(col_ws)
                    col_ws = [w * w_scale for w in col_ws]
                    tbl_w = box_w
                    tbl_x = box_x

                # Column-wide horizontal alignment: if ANY body cell in a column is descriptive/long,
                # left-align all body cells in that column (except standalone 1~2 char symbols like ㉠).
                col_is_text = [False] * n_cols
                for is_hdr, row_meta in cell_meta:
                    if is_hdr:
                        continue
                    for ci, (_cg, gw, plain_len) in enumerate(row_meta):
                        cw = col_ws[ci] - 2 * pad_x
                        if gw > cw * 0.92 or plain_len > 15:
                            col_is_text[ci] = True

                row_layouts = []
                cur_y = y
                for is_hdr, row_meta in cell_meta:
                    cell_lines_list = []
                    max_h = 0.0
                    for ci, (cg, _gw, plain_len) in enumerate(row_meta):
                        cw = col_ws[ci] - 2 * pad_x
                        if is_hdr:
                            align_left = False
                        elif col_is_text[ci]:
                            align_left = (plain_len > 2)
                        else:
                            align_left = False
                        clines = layout_paragraph(
                            cg, first_line_w=cw, cont_line_w=cw,
                            first_x=0.0, cont_x=0.0, justify=align_left
                        )
                        # Actual ink block height: (N-1)*t_dy + 0.82*t_fs (top=0.78em, bot=0.04em)
                        ink_h = max(0, len(clines) - 1) * t_dy + 0.82 * t_fs
                        ch_h = ink_h + 2 * pad_y
                        max_h = max(max_h, ch_h)
                        cell_lines_list.append((clines, align_left))
                    row_layouts.append((cur_y, max_h, is_hdr, cell_lines_list))
                    cur_y += max_h
                ops.append(("table", (tbl_x, tbl_w, col_ws, row_layouts, t_fs, t_dy, pad_x)))
                y = cur_y

            elif blk.kind == "composite_box":
                box_x = box_x_default
                box_w = box_w_default
                pad_x = 8.2
                pad_y = 6.5
                inner_x = box_x + pad_x
                inner_w = box_w - 2 * pad_x
                box_top = y
                inner_h, inner_ops = self._layout_blocks(
                    blk.data["blocks"],
                    col_x=col_x,
                    text_x=inner_x,
                    text_w=inner_w,
                    box_x_default=inner_x,
                    box_w_default=inner_w,
                    fs=fs,
                    dy=dy,
                    ph_fs=ph_fs,
                    ph_dy=ph_dy,
                    block_gap=max(3.5, block_gap * 0.85),
                    max_fig_w_ratio=max_fig_w_ratio,
                    max_fig_h=max_fig_h,
                )
                box_h = inner_h + 2 * pad_y
                ops.append(("quote_rect", (box_x, box_top, box_w, box_h)))
                ops.extend(_shift_ops_y(inner_ops, box_top + pad_y))
                y = box_top + box_h

            elif blk.kind == "quote":
                box_x = box_x_default
                box_w = box_w_default
                pad_x = 8.2
                pad_y = 6.5
                inner_w = box_w - 2 * pad_x
                # Official KICE 자료 box: same font & size as body (SMJ 11.21pt), 0.36pt border, ◦ bullet
                q_fs = fs
                q_dy = dy
                box_top = y
                cur_y = y + pad_y + q_fs * 0.86
                q_ops = []
                for idx_i, (stag, shtml) in enumerate(blk.data["items"]):
                    if idx_i > 0:
                        cur_y += q_dy
                    if stag == "li":
                        bul = runs_to_glyphs([InlineRun(text="◦", font="BATANG")], self.fm, base_fs=q_fs)
                        q_ops.append((TypesetLine(bul, box_x + pad_x, 10.0, False), cur_y))
                        lg = runs_to_glyphs(parse_inline(shtml), self.fm, base_fs=q_fs)
                        llines = layout_paragraph(
                            lg, first_line_w=inner_w - 11.5, cont_line_w=inner_w - 11.5,
                            first_x=box_x + pad_x + 11.5, cont_x=box_x + pad_x + 11.5, justify=True
                        )
                    else:
                        lg = runs_to_glyphs(parse_inline(shtml), self.fm, base_fs=q_fs)
                        llines = layout_paragraph(
                            lg, first_line_w=inner_w, cont_line_w=inner_w,
                            first_x=box_x + pad_x, cont_x=box_x + pad_x, justify=True
                        )
                    for li, ln in enumerate(llines):
                        if li > 0:
                            cur_y += q_dy
                        q_ops.append((ln, cur_y))
                box_bot = cur_y + q_fs * 0.25 + pad_y
                ops.append(("quote_rect", (box_x, box_top, box_w, box_bot - box_top)))
                for ln, ly in q_ops:
                    ops.append(("line", (ln, ly)))
                y = box_bot

            elif blk.kind == "ul":
                cur_y = y + fs * 0.86
                for idx_i, shtml in enumerate(blk.data["items"]):
                    if idx_i > 0:
                        cur_y += dy
                    bul = runs_to_glyphs([InlineRun(text="◦", font="BATANG")], self.fm, base_fs=fs)
                    ops.append(("line", (TypesetLine(bul, text_x, 10.0, False), cur_y)))
                    lg = runs_to_glyphs(parse_inline(shtml), self.fm, base_fs=fs)
                    llines = layout_paragraph(
                        lg, first_line_w=text_w - 11.5, cont_line_w=text_w - 11.5,
                        first_x=text_x + 11.5, cont_x=text_x + 11.5, justify=True
                    )
                    for li, ln in enumerate(llines):
                        if li > 0:
                            cur_y += dy
                        ops.append(("line", (ln, cur_y)))
                y = cur_y + fs * 0.24

            elif blk.kind == "choices":
                opts = blk.data["options"]
                opt_glyphs = [runs_to_glyphs(parse_inline(o), self.fm, base_fs=fs) for o in opts]
                opt_ws = [_line_width(g) for g in opt_glyphs]
                max_w = max(opt_ws, default=0.0)
                base_x = col_x + INDENT_AXIS
                c_dy = CHOICE_DY * (dy / STEM_DY)

                y += fs * 0.86
                if len(opt_glyphs) == 5 and max(opt_ws[:4]) <= 58.0 and opt_ws[4] <= 63.0:
                    # 5-column official KICE grid (11.3 / 72.5 / 133.8 / 195.1 / 256.3 pt)
                    for i, g in enumerate(opt_glyphs):
                        ops.append(("line", (TypesetLine(g, base_x + CHOICE_5_TABS[i], 60.0, False), y)))
                    y += fs * 0.24
                elif len(opt_glyphs) == 5 and max_w <= 98.0:
                    # 3 + 2 official KICE grid
                    for i in range(3):
                        ops.append(("line", (TypesetLine(opt_glyphs[i], base_x + CHOICE_32_TABS[i], 102.0, False), y)))
                    y += c_dy
                    for i in range(3, 5):
                        ops.append(("line", (TypesetLine(opt_glyphs[i], base_x + CHOICE_32_TABS[i - 3], 102.0, False), y)))
                    y += fs * 0.24
                else:
                    # 1-column vertical list with circled-number hanging indent
                    for i, g in enumerate(opt_glyphs):
                        if i > 0:
                            y += c_dy
                        if g and g[0].ch in "①②③④⑤":
                            cnum = [g[0]]
                            rest = g[1:]
                            while rest and rest[0].is_space:
                                rest.pop(0)
                            ops.append(("line", (TypesetLine(cnum, base_x, 12.0, False), y)))
                            r_lines = layout_paragraph(
                                rest,
                                first_line_w=COL_W - INDENT_AXIS - 14.5,
                                cont_line_w=COL_W - INDENT_AXIS - 14.5,
                                first_x=base_x + 14.5,
                                cont_x=base_x + 14.5,
                                justify=True,
                            )
                            for li, ln in enumerate(r_lines):
                                if li > 0:
                                    y += dy
                                ops.append(("line", (ln, y)))
                        else:
                            r_lines = layout_paragraph(
                                g, first_line_w=COL_W - INDENT_AXIS, cont_line_w=COL_W - INDENT_AXIS,
                                first_x=base_x, cont_x=base_x, justify=True
                            )
                            for li, ln in enumerate(r_lines):
                                if li > 0:
                                    y += dy
                                ops.append(("line", (ln, y)))
                    y += fs * 0.24

        return y, ops

    def execute_ops(self, c: rl_canvas.Canvas, ops: list[tuple[str, Any]], y_offset: float) -> None:
        for op_kind, payload in ops:
            if op_kind == "line":
                ln, ly = payload
                draw_typeset_line(c, ln, y_offset + ly)
            elif op_kind == "figure_image":
                fig_path, fx, fy, fw, fh = payload
                c.drawImage(
                    str(fig_path),
                    fx,
                    PAGE_H - (y_offset + fy + fh),
                    width=fw,
                    height=fh,
                    preserveAspectRatio=True,
                    mask="auto",
                )
            elif op_kind == "placeholder_rect":
                bx, bt, bw, bh = payload
                c.saveState()
                c.setFillColorRGB(0.985, 0.985, 0.985)
                c.setStrokeColorRGB(0.45, 0.45, 0.45)
                c.setLineWidth(0.50)
                c.setDash(2.5, 2.0)
                c.rect(bx, PAGE_H - (y_offset + bt + bh), bw, bh, stroke=1, fill=1)
                c.restoreState()
            elif op_kind == "quote_rect":
                bx, bt, bw, bh = payload
                c.saveState()
                c.setStrokeColorRGB(0.0, 0.0, 0.0)
                c.setLineWidth(0.52)  # Matches official KICE 2028 visual weight (0.36pt x2 overdrawn)
                c.rect(bx, PAGE_H - (y_offset + bt + bh), bw, bh, stroke=1, fill=0)
                c.restoreState()
            elif op_kind == "bogi_box":
                bx, bt, bw, bh, fs = payload
                top_rl = PAGE_H - (y_offset + bt)
                bot_rl = PAGE_H - (y_offset + bt + bh)
                # Measure exact '<보 기>' title (ASCII half-width angle brackets, tight KICE border gap)
                title_g = runs_to_glyphs([InlineRun(text="<보 기>", font="SMJ")], self.fm, base_fs=fs)
                tw = _line_width(title_g)
                cx = bx + bw / 2.0
                gap_half = tw / 2.0 + 1.2
                c.saveState()
                c.setStrokeColorRGB(0.0, 0.0, 0.0)
                c.setLineWidth(0.52)  # Matches official KICE 2028 <보 기> visual weight (0.36pt x2 overdrawn)
                # Top-left segment
                c.line(bx, top_rl, cx - gap_half, top_rl)
                # Top-right segment
                c.line(cx + gap_half, top_rl, bx + bw, top_rl)
                # Left, Right, Bottom
                c.line(bx, top_rl, bx, bot_rl)
                c.line(bx + bw, top_rl, bx + bw, bot_rl)
                c.line(bx, bot_rl, bx + bw, bot_rl)
                c.restoreState()
                # Draw <보 기> centered on top border
                draw_typeset_line(c, TypesetLine(title_g, cx - tw / 2.0, tw, False), y_offset + bt + fs * 0.28)
            elif op_kind == "table":
                bx, bw, col_ws, row_layouts, t_fs, t_dy, pad_x = payload
                c.saveState()
                c.setStrokeColorRGB(0.0, 0.0, 0.0)
                c.setLineWidth(0.48)  # Crisp single-pass table stroke matching KICE visual weight
                t_top = y_offset + row_layouts[0][0]
                t_bot = y_offset + row_layouts[-1][0] + row_layouts[-1][1]
                # Draw outer border ONCE
                c.rect(bx, PAGE_H - t_bot, bw, t_bot - t_top, stroke=1, fill=0)
                # Draw internal horizontal dividers ONCE
                for ry, rh, _is_hdr, _cl in row_layouts[:-1]:
                    ly_rl = PAGE_H - (y_offset + ry + rh)
                    c.line(bx, ly_rl, bx + bw, ly_rl)
                # Draw internal vertical dividers ONCE
                vx = bx
                for cw in col_ws[:-1]:
                    vx += cw
                    c.line(vx, PAGE_H - t_top, vx, PAGE_H - t_bot)
                c.restoreState()

                # Draw cell text with exact 50:50 optical vertical centering (ink center = baseline - 0.37*t_fs)
                for ry, rh, _is_hdr, cell_lines_list in row_layouts:
                    cx = bx
                    for ci, cw in enumerate(col_ws):
                        if ci < len(cell_lines_list):
                            clines, align_left = cell_lines_list[ci]
                            if not clines:
                                cx += cw
                                continue
                            span_h = (len(clines) - 1) * t_dy
                            start_y = ry + (rh - span_h) / 2.0 + 0.37 * t_fs
                            for li, ln in enumerate(clines):
                                if align_left:
                                    placed = TypesetLine(
                                        ln.glyphs, cx + pad_x, ln.target_w,
                                        ln.justify, ln.d_sp, ln.d_ch
                                    )
                                else:
                                    lw = _line_width(ln.glyphs)
                                    placed = TypesetLine(ln.glyphs, cx + (cw - lw) / 2.0, lw, False)
                                draw_typeset_line(c, placed, y_offset + start_y + li * t_dy)
                        cx += cw


# =============================================================================
# 6. OFFICIAL KICE PAGE CHROME (HEADER, DIVIDER, DIAGONAL PAGE BOX, FOOTER)
# =============================================================================
def draw_text_simple(
    c: rl_canvas.Canvas,
    fm: KiceFontMetrics,
    text: str,
    x: float,
    y_top: float,
    font: str,
    fs: float,
    scale_x: float = 1.0,
    align: str = "left",
):
    glyphs = runs_to_glyphs([InlineRun(text=text, font=font)], fm, base_fs=fs, scale_x=scale_x)
    w = _line_width(glyphs)
    if align == "center":
        x = x - w / 2.0
    elif align == "right":
        x = x - w
    draw_typeset_line(c, TypesetLine(glyphs, x, w, False), y_top)


def draw_page_chrome(
    c: rl_canvas.Canvas,
    fm: KiceFontMetrics,
    page_num: int,
    total_pages: int,
    exam_title: str,
    subject_area: str,
    subject_name: str,
    period_label: str,
):
    c.saveState()
    c.setStrokeColorRGB(0.0, 0.0, 0.0)
    c.setFillColorRGB(0.0, 0.0, 0.0)

    if page_num == 1:
        # Exact 2028 KICE 통합과학 Page 1 Header:
        # Row 1: Page number '1' top-left (31pt TEJMJ) + exam_title center (19.5pt TEDNR)
        draw_text_simple(c, fm, str(page_num), MARGIN_X, 134.0, "TEJMJ", 31.0, 0.95, align="left")
        draw_text_simple(c, fm, exam_title, CENTER_X, 132.0, "TEDNR", 19.5, 0.95, align="center")

        # Row 2 left: Pill/capsule rounded rectangle for '제 4 교시' (GMJ 18.5pt)
        pill_x = MARGIN_X
        pill_top = 156.0
        pill_w = 98.0
        pill_h = 30.0
        c.setLineWidth(0.65)
        c.roundRect(pill_x, PAGE_H - (pill_top + pill_h), pill_w, pill_h, radius=pill_h / 2.0, stroke=1, fill=0)
        draw_text_simple(c, fm, period_label, pill_x + pill_w / 2.0, pill_top + 21.5, "GMJ", 18.0, 0.92, align="center")

        # Row 2 center: '과학탐구 영역' (TESGR 36pt) + '(통합과학)' (TESGR 25pt)
        g_main = runs_to_glyphs([InlineRun(text=subject_area, font="TESGR")], fm, base_fs=36.0, scale_x=0.95)
        g_sub = runs_to_glyphs([InlineRun(text=f"({subject_name})", font="TESGR")], fm, base_fs=25.0, scale_x=0.95)
        w_main = _line_width(g_main)
        w_sub = _line_width(g_sub)
        tot_w = w_main + 3.0 + w_sub
        title_x = CENTER_X - tot_w / 2.0 + 18.0
        draw_typeset_line(c, TypesetLine(g_main, title_x, w_main, False), 185.0)
        draw_typeset_line(c, TypesetLine(g_sub, title_x + w_main + 3.0, w_sub, False), 184.0)

        # Single crisp 1.14pt header divider rule (official KICE = 1.14pt)
        c.setLineWidth(1.14)
        c.line(MARGIN_X, PAGE_H - 199.0, PAGE_W - MARGIN_X, PAGE_H - 199.0)
        div_top = 199.0
    else:
        # Exact 2028 KICE Pages 2~N Running Header:
        # Center: '과학탐구 영역' (TESGR 26pt)
        draw_text_simple(c, fm, subject_area, CENTER_X, 134.0, "TESGR", 26.0, 0.95, align="center")
        if page_num % 2 == 0:
            # Even page: right side '(통합과학)  2'
            g_num = runs_to_glyphs([InlineRun(text=str(page_num), font="TEJMJ")], fm, base_fs=30.0, scale_x=0.95)
            g_sub = runs_to_glyphs([InlineRun(text=f"({subject_name})", font="TESGR")], fm, base_fs=19.5, scale_x=0.95)
            w_num = _line_width(g_num)
            w_sub = _line_width(g_sub)
            x_num = PAGE_W - MARGIN_X - w_num
            draw_typeset_line(c, TypesetLine(g_num, x_num, w_num, False), 137.0)
            draw_typeset_line(c, TypesetLine(g_sub, x_num - w_sub - 7.0, w_sub, False), 135.5)
        else:
            # Odd page: left side '3  (통합과학)'
            g_num = runs_to_glyphs([InlineRun(text=str(page_num), font="TEJMJ")], fm, base_fs=30.0, scale_x=0.95)
            g_sub = runs_to_glyphs([InlineRun(text=f"({subject_name})", font="TESGR")], fm, base_fs=19.5, scale_x=0.95)
            w_num = _line_width(g_num)
            draw_typeset_line(c, TypesetLine(g_num, MARGIN_X, w_num, False), 137.0)
            draw_typeset_line(c, TypesetLine(g_sub, MARGIN_X + w_num + 7.0, _line_width(g_sub), False), 135.5)

        c.setLineWidth(1.14)
        c.line(MARGIN_X, PAGE_H - 147.4, PAGE_W - MARGIN_X, PAGE_H - 147.4)
        div_top = 147.4

    # Center vertical column divider (official 2028 KICE = 1.14pt, legacy 2021 = 0.96pt)
    c.setLineWidth(1.14)
    c.line(CENTER_X, PAGE_H - div_top, CENTER_X, PAGE_H - BODY_BOTTOM)

    # Official KICE bottom-center diagonal-split page box (50.5pt x 22pt, GMJ 11.7pt bold-serif numerals)
    bx = CENTER_X - 25.25
    by_top = 1083.5
    bw, bh = 50.5, 22.0
    c.setLineWidth(0.52)
    c.rect(bx, PAGE_H - (by_top + bh), bw, bh, stroke=1, fill=0)
    c.setLineWidth(0.42)
    c.line(bx, PAGE_H - (by_top + bh), bx + bw, PAGE_H - by_top)
    draw_text_simple(c, fm, str(page_num), bx + 11.5, by_top + 12.2, "GMJ", 11.7, 0.95, align="center")
    draw_text_simple(c, fm, str(total_pages), bx + 39.0, by_top + 19.6, "GMJ", 11.7, 0.95, align="center")

    c.restoreState()


def draw_confirm_box(c: rl_canvas.Canvas, fm: KiceFontMetrics, col_x: float, y_bottom: float) -> float:
    """Official KICE '* 확인 사항' box at bottom of final page right column (full col width, 0.52pt, JGT 10.6pt)."""
    bh = 62.0
    bt = y_bottom - bh
    c.saveState()
    c.setStrokeColorRGB(0.0, 0.0, 0.0)
    c.setLineWidth(0.52)
    c.rect(col_x, PAGE_H - (bt + bh), COL_W, bh, stroke=1, fill=0)
    c.restoreState()
    fs = 10.6
    # Line 1: * 확인 사항
    draw_text_simple(c, fm, "* 확인 사항", col_x + 9.0, bt + 18.5, "JGT", fs, 0.95)
    # Line 2~3: ◦ 답안지의 해당란에 필요한 내용을 정확히 기입(표기)했는지 확인 / 하시오.
    bul = runs_to_glyphs([InlineRun(text="◦", font="BATANG")], fm, base_fs=fs)
    draw_typeset_line(c, TypesetLine(bul, col_x + 9.0, 10.0, False), bt + 38.0)
    msg_g = runs_to_glyphs(
        [InlineRun(text="답안지의 해당란에 필요한 내용을 정확히 기입(표기)했는지 확인하시오.", font="JGT")],
        fm, base_fs=fs
    )
    msg_lines = layout_paragraph(
        msg_g, first_line_w=COL_W - 28.0, cont_line_w=COL_W - 28.0,
        first_x=col_x + 20.5, cont_x=col_x + 20.5, justify=True
    )
    for li, ln in enumerate(msg_lines):
        draw_typeset_line(c, ln, bt + 38.0 + li * 16.0)
    return bh + 10.0


# =============================================================================
# 7. COLUMN FITTER, QUESTION AUTO-CROPPER & MAIN PDF GENERATOR
# =============================================================================
@dataclass(frozen=True)
class RenderedQuestionBox:
    """Exact render-time coarse bounding box (top-down PDF points) for a laid-out question."""

    q_num: int
    page: int
    column: str  # "left" | "right"
    coarse_bbox_pt: tuple[float, float, float, float]


def render_column(
    c: rl_canvas.Canvas,
    br: KiceBlockRenderer,
    questions: list[dict],
    col_x: float,
    y_top: float,
    y_bottom: float,
    page_num: int,
    side: str,
) -> list[RenderedQuestionBox]:
    if not questions:
        return []
    avail_h = y_bottom - y_top

    # Try authentic KICE 11.21pt first; only if overflowing, tighten placeholder boxes first,
    # then gently scale spacing/font (keeping body text 11.21pt wherever possible!)
    configs = [
        # (fs, dy, ph_fs, ph_dy, block_gap, min_q_gap, fig_w_ratio, fig_max_h)
        (11.21, 16.75, 8.3, 11.2, 5.5, 14.0, 0.92, 175.0),
        (11.21, 16.50, 7.6, 10.2, 4.5, 10.0, 0.84, 152.0),
        (11.21, 16.20, 7.0,  9.2, 3.8,  7.0, 0.76, 132.0),
        (11.00, 15.80, 6.7,  8.8, 3.4,  6.0, 0.68, 116.0),
        (10.70, 15.20, 6.4,  8.4, 3.0,  5.0, 0.62, 102.0),
        (10.30, 14.50, 6.1,  8.0, 2.8,  4.0, 0.56,  90.0),
    ]
    chosen = None
    for cfg in configs:
        fs, dy, ph_fs, ph_dy, bgap, min_qgap, fw_ratio, fmax_h = cfg
        layouts = [
            br.layout_question(q, col_x, fs, dy, ph_fs, ph_dy, bgap, fw_ratio, fmax_h)
            for q in questions
        ]
        sum_h = sum(h for h, _ in layouts)
        total_min = sum_h + min_qgap * max(len(questions) - 1, 0)
        if total_min <= avail_h:
            chosen = (cfg, layouts, sum_h)
            break

    if chosen is None:
        cfg = configs[-1]
        fs, dy, ph_fs, ph_dy, bgap, min_qgap, fw_ratio, fmax_h = cfg
        layouts = [
            br.layout_question(q, col_x, fs, dy, ph_fs, ph_dy, bgap, fw_ratio, fmax_h)
            for q in questions
        ]
        sum_h = sum(h for h, _ in layouts)
        chosen = (cfg, layouts, sum_h)
        print(f"[WARN] P{page_num} {side}: tight column ({sum_h:.1f}pt / {avail_h:.1f}pt)")
    else:
        cfg, layouts, sum_h = chosen
        if cfg[0] < 11.21:
            print(f"[INFO] P{page_num} {side}: fitted at fs={cfg[0]:.2f}pt (sum_h={sum_h:.1f}/{avail_h:.1f}pt)")

    n_q = len(questions)
    if n_q > 1:
        # Distribute available vertical breathing room like KICE (capped so questions don't float too far apart)
        q_gap = min((avail_h - sum_h) / (n_q - 1), 42.0)
        q_gap = max(q_gap, 4.0)
    else:
        q_gap = 0.0

    # Safe column horizontal bounds (strictly clearing center vertical divider at CENTER_X)
    col_name = "left" if side == "L" else "right"
    if side == "L":
        box_x0 = max(0.0, col_x - 3.0)
        box_x1 = min(CENTER_X - 2.5, col_x + COL_W + 3.0)
    else:
        box_x0 = max(CENTER_X + 2.5, col_x - 3.0)
        box_x1 = min(PAGE_W, col_x + COL_W + 3.0)

    header_rule_y = 199.0 if page_num == 1 else 147.4
    rendered_boxes: list[RenderedQuestionBox] = []

    cur_y = y_top
    for idx, (q, (h, ops)) in enumerate(zip(questions, layouts)):
        br.execute_ops(c, ops, cur_y)

        pad_top = min(3.0, q_gap * 0.45) if idx > 0 else 3.0
        pad_bot = min(3.0, q_gap * 0.45) if idx < n_q - 1 else 3.0
        box_y0 = max(header_rule_y + 2.0, cur_y - pad_top)
        box_y1 = min(y_bottom + 2.0, cur_y + h + pad_bot)

        rendered_boxes.append(
            RenderedQuestionBox(
                q_num=int(q.get("qnum", idx + 1)),
                page=page_num,
                column=col_name,
                coarse_bbox_pt=(round(box_x0, 2), round(box_y0, 2), round(box_x1, 2), round(box_y1, 2)),
            )
        )
        cur_y += h + q_gap

    return rendered_boxes


def crop_rendered_questions(
    pdf_path: Path,
    boxes: list[RenderedQuestionBox],
    crop_dir: Path,
    dpi: int = 300,
    pad_pt: float = 4.5,
    ink_threshold: int = 248,
) -> list[dict[str, Any]]:
    """Crop each rendered question using exact layout coordinates + pixel ink-trim + uniform white padding."""
    import numpy as np
    import pymupdf

    crop_dir.mkdir(parents=True, exist_ok=True)
    pad_px = max(1, round(pad_pt * dpi / 72.0))
    scale = 72.0 / float(dpi)

    records: list[dict[str, Any]] = []
    verify_errors: list[str] = []

    with pymupdf.open(str(pdf_path)) as doc:
        for qbox in sorted(boxes, key=lambda b: b.q_num):
            page = doc[qbox.page - 1]
            cx0, cy0, cx1, cy1 = qbox.coarse_bbox_pt
            clip = pymupdf.Rect(cx0, cy0, cx1, cy1)
            pix = page.get_pixmap(clip=clip, dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)

            ys, xs = np.where(arr < ink_threshold)
            if len(xs) == 0 or len(ys) == 0:
                verify_errors.append(f"Q{qbox.q_num:02d}: no ink pixels in coarse_bbox {qbox.coarse_bbox_pt}")
                continue

            px_x0, px_x1 = int(xs.min()), int(xs.max()) + 1
            px_y0, px_y1 = int(ys.min()), int(ys.max()) + 1

            tight_bbox_pt = [
                round(cx0 + px_x0 * scale, 2),
                round(cy0 + px_y0 * scale, 2),
                round(cx0 + px_x1 * scale, 2),
                round(cy0 + px_y1 * scale, 2),
            ]

            cropped = arr[px_y0:px_y1, px_x0:px_x1]
            padded = np.pad(cropped, pad_width=pad_px, mode="constant", constant_values=255)

            border_min = min(
                int(padded[0, :].min()),
                int(padded[-1, :].min()),
                int(padded[:, 0].min()),
                int(padded[:, -1].min()),
            )
            if border_min < 250:
                verify_errors.append(f"Q{qbox.q_num:02d}: non-white outer border (min={border_min})")

            filename = f"Q{qbox.q_num:02d}.png"
            out_path = crop_dir / filename
            PILImage.fromarray(padded, mode="L").save(out_path, format="PNG")

            records.append(
                {
                    "q_num": qbox.q_num,
                    "file": filename,
                    "page": qbox.page,
                    "column": qbox.column,
                    "coarse_bbox_pt": list(qbox.coarse_bbox_pt),
                    "tight_bbox_pt": tight_bbox_pt,
                    "width_px": int(padded.shape[1]),
                    "height_px": int(padded.shape[0]),
                }
            )

    manifest = {
        "source_pdf": str(pdf_path),
        "dpi": dpi,
        "pad_pt": pad_pt,
        "pad_px": pad_px,
        "ink_threshold": ink_threshold,
        "mode": "L",
        "total_questions": len(records),
        "verify_errors": verify_errors,
        "questions": records,
    }
    (crop_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    status = "PASS" if not verify_errors else f"WARN({len(verify_errors)})"
    print(
        f"[OK] Cropped {len(records)} question images -> {crop_dir} "
        f"({dpi} DPI, pad={pad_pt}pt/{pad_px}px, mode=L, verify={status})"
    )
    for err in verify_errors:
        print(f"  [CROP-WARN] {err}")
    return records


def render_exam_pdf(
    input_path: Path,
    output_pdf: Path,
    assets_dir: Path = DEFAULT_ASSETS_DIR,
    figures_dir: Path | None = None,
    exam_title: str = "2028학년도 대학수학능력시험 모의평가 문제지",
    subject_area: str = "과학탐구 영역",
    subject_name: str = "통합과학",
    period_label: str = "제 4 교시",
    crop_dir: Path | None = None,
    enable_crops: bool = True,
    crop_dpi: int = 300,
    crop_pad_pt: float = 4.5,
) -> None:
    raw_text = input_path.read_text(encoding="utf-8")
    if input_path.suffix.lower() == ".json":
        json_obj = json.loads(raw_text)
        try:
            import warning as _warn_mod
            _pre_warns = [w for w in _warn_mod.lint_exam_json(json_obj) if w.zone == "body"]
            if _pre_warns:
                print(
                    f"[PRE-RENDER-WARN] {input_path.name}: {len(_pre_warns)} body warning(s) "
                    f"(run `python preprocess.py {input_path.name}` first)"
                )
        except Exception:
            pass
        pages = extract_pages_from_json(json_obj)
    else:
        pages = extract_pages_from_html(raw_text)
    if figures_dir is not None:
        resolved_figures_dir = figures_dir
    else:
        _fig_candidates = [
            input_path.parent / f"figures_{input_path.parent.name}",
            input_path.parent / "figures",
            input_path.parent / "figures_exam01",
        ]
        resolved_figures_dir = next((c for c in _fig_candidates if c.is_dir()), _fig_candidates[0])
    fm = KiceFontMetrics(assets_dir)
    br = KiceBlockRenderer(fm, figures_dir=resolved_figures_dir)

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    c = rl_canvas.Canvas(str(output_pdf), pagesize=(PAGE_W, PAGE_H))
    c.setTitle(f"{exam_title} - {subject_name}")

    total_pages = len(pages)
    rendered_boxes: list[RenderedQuestionBox] = []
    for pg in pages:
        pnum = pg["page"]
        draw_page_chrome(c, fm, pnum, total_pages, exam_title, subject_area, subject_name, period_label)
        y_top = P1_BODY_TOP if pnum == 1 else PN_BODY_TOP

        # Left column
        rendered_boxes.extend(render_column(c, br, pg["left"], L_COL_X, y_top, BODY_BOTTOM, pnum, "L"))

        # Right column (reserve bottom space for * 확인 사항 on last page)
        r_bottom = BODY_BOTTOM
        if pnum == total_pages:
            reserved = draw_confirm_box(c, fm, R_COL_X, BODY_BOTTOM)
            r_bottom = BODY_BOTTOM - reserved
        rendered_boxes.extend(render_column(c, br, pg["right"], R_COL_X, y_top, r_bottom, pnum, "R"))

        c.showPage()

    c.save()
    print(f"[OK] Pure-Python KICE PDF generated: {output_pdf} ({total_pages} pages, B4 {PAGE_W}x{PAGE_H}pt)")

    if enable_crops:
        resolved_crop_dir = crop_dir if crop_dir is not None else (output_pdf.parent / f"{output_pdf.stem}_crops")
        crop_rendered_questions(
            output_pdf,
            rendered_boxes,
            resolved_crop_dir,
            dpi=crop_dpi,
            pad_pt=crop_pad_pt,
        )


def main():
    ap = argparse.ArgumentParser(description="Pure-Python KICE Direct PDF Typesetting Engine")
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--assets-dir", type=Path, default=DEFAULT_ASSETS_DIR)
    ap.add_argument("--figures-dir", type=Path, default=None, help="Directory with rendered figure images (default: <input_dir>/figures_<exam> or <input_dir>/figures)")
    ap.add_argument("--crop-dir", type=Path, default=None, help="Directory for auto-cropped question PNGs (default: <output_stem>_crops)")
    ap.add_argument("--no-crops", action="store_true", help="Disable automatic per-question PNG cropping")
    ap.add_argument("--crop-dpi", type=int, default=300, help="DPI for cropped question PNGs (default: 300)")
    ap.add_argument("--crop-pad-pt", type=float, default=4.5, help="Uniform white margin in pt for cropped PNGs (default: 4.5)")
    args = ap.parse_args()
    render_exam_pdf(
        args.input,
        args.output,
        args.assets_dir,
        figures_dir=args.figures_dir,
        crop_dir=args.crop_dir,
        enable_crops=not args.no_crops,
        crop_dpi=args.crop_dpi,
        crop_pad_pt=args.crop_pad_pt,
    )


if __name__ == "__main__":
    main()
