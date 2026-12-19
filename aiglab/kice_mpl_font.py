"""Canonical KICE Matplotlib Font Helper for Phase 2 Figures.

Fixes all 4 Matplotlib typography issues with HWP-extracted KICE fonts:
  1. Patches JGT.ttf & SMJ.ttf space (U+0020) advance width from 0.0em -> 0.50 * han
     into kice_render_assets/fonts/mpl_patched/{JGT_mpl.ttf, SMJ_mpl.ttf}.
  2. Configures per-glyph fallback ['KiceJGT', 'Batang', 'DejaVu Sans'] so Korean
     labels stay pure KICE Gothic while circled Hangul (㉠~㉣), Roman numerals (Ⅰ~Ⅲ),
     middle dot (·), micro (μ), degree (°), and geometric shapes fall back cleanly.
  3. Routes all axis tick numbers to KiceJGT (eliminating DejaVu Sans ticks).
  4. Routes all mathtext ($...$) to KiceSMJ (eliminating Computer Modern mismatch).
"""

from __future__ import annotations

from pathlib import Path

from fontTools.ttLib import TTFont
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

FONTS_ROOT = Path(__file__).resolve().parent / "kice_render_assets" / "fonts"
PATCHED_DIR = FONTS_ROOT / "mpl_patched"
SRC_JGT = FONTS_ROOT / "hft_ttf" / "JGT.ttf"
SRC_SMJ = FONTS_ROOT / "hft_ttf" / "SMJ.ttf"
SRC_BATANG = FONTS_ROOT / "native_ttf" / "batang.ttf"

PATCHED_JGT = PATCHED_DIR / "JGT_mpl.ttf"
PATCHED_SMJ = PATCHED_DIR / "SMJ_mpl.ttf"

FAMILY_JGT = "KiceJGT"
FAMILY_SMJ = "KiceSMJ"
FAMILY_BAT = "Batang"


def _ensure_patched_font(src: Path, dst: Path, new_family: str) -> Path:
    if dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime:
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    tt = TTFont(src)
    cmap = tt.getBestCmap()
    sp_g = cmap.get(0x20)
    ga_g = cmap.get(ord("가"))
    if sp_g and ga_g:
        han_w = tt["hmtx"][ga_g][0]
        tt["hmtx"][sp_g] = (round(han_w * 0.50), 0)
    for rec in tt["name"].names:
        if rec.nameID in (1, 4, 6, 16):
            rec.string = new_family
    tt.save(dst)
    return dst


def setup_kice_fonts() -> tuple[fm.FontProperties, fm.FontProperties, fm.FontProperties]:
    """Patch (if needed), register, and configure Matplotlib for KICE figure typography."""
    jgt_ttf = _ensure_patched_font(SRC_JGT, PATCHED_JGT, FAMILY_JGT)
    smj_ttf = _ensure_patched_font(SRC_SMJ, PATCHED_SMJ, FAMILY_SMJ)

    for p in (jgt_ttf, smj_ttf, SRC_BATANG):
        if p.is_file():
            fm.fontManager.addfont(str(p))

    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = [FAMILY_JGT, FAMILY_BAT, "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    plt.rcParams["mathtext.fontset"] = "custom"
    plt.rcParams["mathtext.rm"] = FAMILY_SMJ
    plt.rcParams["mathtext.it"] = FAMILY_SMJ
    plt.rcParams["mathtext.bf"] = FAMILY_JGT
    plt.rcParams["mathtext.default"] = "rm"

    jgt = fm.FontProperties(family=[FAMILY_JGT, FAMILY_BAT])
    smj = fm.FontProperties(family=[FAMILY_SMJ, FAMILY_BAT])
    bat = fm.FontProperties(family=[FAMILY_BAT])
    return jgt, smj, bat


def jgt_prop(size: float) -> fm.FontProperties:
    """Return a sized KICE Gothic FontProperties with Batang symbol fallback."""
    return fm.FontProperties(family=[FAMILY_JGT, FAMILY_BAT], size=size)
