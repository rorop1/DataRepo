"""KICE Phase 2 PanelCombiner Figures (Q16, Q17, Q19, Q20).

Note: Q05 (engine3_overlay cartoon/scene illustration) is intentionally omitted so it
remains a placeholder box until dedicated image generation is performed.
Q19(나) plots real NOAA Global Marine Surface Monthly CO2 data (1980-2020).
"""

from __future__ import annotations

import csv
import math
import sys
import tempfile
from pathlib import Path

AIGLAB_ROOT = Path(__file__).resolve().parents[3]
if str(AIGLAB_ROOT) not in sys.path:
    sys.path.insert(0, str(AIGLAB_ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, Polygon, Rectangle

from kice_mpl_font import setup_kice_fonts, jgt_prop
from panel_combiner import PanelCombiner

OUT_DIR = Path(__file__).resolve().parents[1] / "figures_exam01"
REAL_DATA_DIR = OUT_DIR / "real_data"
DPI = 450


def setup_fonts() -> tuple[fm.FontProperties, fm.FontProperties, fm.FontProperties]:
    return setup_kice_fonts()


def _style_axes(ax: plt.Axes) -> None:
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_linewidth(0.85)
        ax.spines[sp].set_color("#111111")
    ax.tick_params(direction="in", width=0.75, length=3.0, labelsize=7.5)


def build_q16(tmp: Path, out_path: Path, combiner: PanelCombiner, jgt, smj, bat) -> None:
    """Q16: (가) Test cars A (3v_0) and B (2v_0) approaching barrier; (나) Speed-time graph."""
    p1 = tmp / "q16_a.png"
    p2 = tmp / "q16_b.png"

    # (가) Schematic
    fig, ax = plt.subplots(figsize=(2.25, 1.85), dpi=DPI)
    ax.set_xlim(0, 5.0)
    ax.set_ylim(0, 3.8)
    ax.axis("off")

    for y0, lbl, v_txt in [(2.25, "A", "$3v_0$"), (0.65, "B", "$2v_0$")]:
        ax.plot([0.2, 4.65], [y0, y0], color="#111111", lw=0.9)
        ax.add_patch(Rectangle((4.15, y0), 0.45, 0.95, fc="#cccccc", ec="#111111", lw=0.85, hatch="///"))
        ax.add_patch(FancyBboxPatch((0.65, y0 + 0.16), 1.35, 0.55, boxstyle="round,pad=0.02,rounding_size=0.10",
                                    fc="#f0f0f0", ec="#111111", lw=0.85))
        ax.add_patch(Circle((0.95, y0 + 0.12), 0.12, fc="#333333", ec="#111111"))
        ax.add_patch(Circle((1.70, y0 + 0.12), 0.12, fc="#333333", ec="#111111"))
        ax.text(1.32, y0 + 0.44, lbl, fontproperties=smj, fontsize=9.0, ha="center", va="center")
        ax.annotate("", xy=(3.15, y0 + 0.44), xytext=(2.10, y0 + 0.44),
                    arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.0, mutation_scale=10))
        ax.text(2.62, y0 + 0.74, v_txt, fontsize=8.4, ha="center", va="center")

    ax.text(4.35, 3.45, "방호벽", fontproperties=jgt, fontsize=7.4, ha="center", va="center")

    fig.tight_layout(pad=0.18)
    fig.savefig(p1, dpi=DPI, facecolor="white")
    plt.close(fig)

    # (나) Speed-time graph
    fig, ax = plt.subplots(figsize=(2.25, 1.85), dpi=DPI)
    _style_axes(ax)
    ax.plot([0, 1, 3], [3, 3, 0], color="#111111", lw=1.25, ls="-", label="A")
    ax.plot([0, 1, 2], [2, 2, 0], color="#111111", lw=1.15, ls="--", label="B")
    ax.plot([1, 1], [0, 3], color="#777777", lw=0.65, ls=":")
    ax.text(2.15, 1.75, "A", fontproperties=smj, fontsize=8.5, ha="center")
    ax.text(1.32, 1.05, "B", fontproperties=smj, fontsize=8.5, ha="center")

    ax.set_xlim(0, 3.35)
    ax.set_ylim(0, 3.6)
    ax.set_xticks([0, 1, 2, 3])
    ax.set_xticklabels(["0", "$t_0$", "$2t_0$", "$3t_0$"], fontsize=7.8)
    ax.set_yticks([0, 2, 3])
    ax.set_yticklabels(["0", "$2v_0$", "$3v_0$"], fontsize=7.8)
    ax.set_xlabel("시간", fontproperties=jgt, fontsize=8.0, labelpad=2)
    ax.set_ylabel("속력", fontproperties=jgt, fontsize=8.0, labelpad=2)

    fig.tight_layout(pad=0.25)
    fig.savefig(p2, dpi=DPI, facecolor="white")
    plt.close(fig)

    combiner.combine([p1, p2], out_path, labels=["(가)", "(나)"], gap_px=34, pad_px=18, label_font_px=54)


def build_q17(tmp: Path, out_path: Path, combiner: PanelCombiner, jgt, smj, bat) -> None:
    """Q17: (가) Water cycle; (나) Realistic mid-latitude ocean temp vs depth profile."""
    p1 = tmp / "q17_a.png"
    p2 = tmp / "q17_b.png"

    # (가) Water cycle
    fig, ax = plt.subplots(figsize=(2.25, 1.95), dpi=DPI)
    ax.set_xlim(0, 5.0)
    ax.set_ylim(0, 4.1)
    ax.axis("off")

    ax.add_patch(Rectangle((0.15, 0.25), 2.55, 1.05, fc="#dcdcdc", ec="#111111", lw=0.85))
    land = Polygon([(2.70, 0.25), (4.85, 0.25), (4.85, 2.15), (3.85, 1.85), (2.70, 1.30)],
                   closed=True, fc="#ececec", ec="#111111", lw=0.85)
    ax.add_patch(land)
    ax.text(1.40, 0.68, "해양", fontproperties=jgt, fontsize=8.2, ha="center", va="center")
    ax.text(3.95, 0.78, "육지", fontproperties=jgt, fontsize=8.2, ha="center", va="center")

    for cx, cy in [(1.55, 3.35), (3.60, 3.40)]:
        ax.add_patch(Ellipse((cx, cy), 1.35, 0.55, fc="#f4f4f4", ec="#333333", lw=0.8))
    ax.text(2.58, 3.85, "대기", fontproperties=jgt, fontsize=7.6, ha="center", va="center")

    ax.annotate("", xy=(1.25, 2.95), xytext=(1.25, 1.42),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.1, mutation_scale=10))
    ax.text(0.85, 2.20, "㉠", fontproperties=bat, fontsize=9.5, ha="center", va="center")

    ax.annotate("", xy=(3.55, 1.95), xytext=(3.55, 3.05),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.1, ls="--", mutation_scale=10))
    ax.annotate("", xy=(2.05, 1.42), xytext=(2.05, 2.98),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.9, ls="--", mutation_scale=9))
    ax.text(3.95, 2.55, "㉡", fontproperties=bat, fontsize=9.5, ha="center", va="center")

    ax.annotate("", xy=(2.55, 1.32), xytext=(3.65, 1.65),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.95, mutation_scale=9))
    ax.text(3.15, 1.15, "유출", fontproperties=jgt, fontsize=7.0, ha="center", va="center")

    fig.tight_layout(pad=0.18)
    fig.savefig(p1, dpi=DPI, facecolor="white")
    plt.close(fig)

    # (나) Smooth realistic mid-latitude ocean temperature vs depth profile
    fig, ax = plt.subplots(figsize=(2.25, 1.95), dpi=DPI)
    ax.spines["bottom"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["top"].set_linewidth(0.85)
    ax.spines["left"].set_linewidth(0.85)
    ax.xaxis.tick_top()
    ax.xaxis.set_label_position("top")
    ax.tick_params(direction="in", width=0.75, length=2.8, labelsize=7.2)

    z = np.linspace(0, 1000, 400)

    def ocean_temp(depth: np.ndarray, mld: float) -> np.ndarray:
        t_surf, t_deep = 20.0, 4.0
        out = np.full_like(depth, t_surf)
        mask = depth > mld
        # Smooth exponential thermocline transition from mld to ~600m
        dz = depth[mask] - mld
        out[mask] = t_deep + (t_surf - t_deep) * np.exp(-dz / 165.0)
        # Keep deep layer (>600m) nearly constant (~4.0 - 3.8 C)
        deep_mask = depth > 600.0
        out[deep_mask] = 4.0 - 0.15 * (depth[deep_mask] - 600.0) / 400.0
        return out

    ax.plot(ocean_temp(z, 40.0), z, color="#111111", lw=1.2, ls="-", label="A 시기")
    ax.plot(ocean_temp(z, 80.0), z, color="#111111", lw=1.1, ls="--", label="B 시기")

    ax.axhline(80, color="#888888", lw=0.6, ls=":")
    ax.axhline(600, color="#888888", lw=0.6, ls=":")
    ax.text(2.5, 42, "ⓐ", fontproperties=bat, fontsize=8.4, ha="center", va="center")
    ax.text(2.5, 340, "ⓑ", fontproperties=bat, fontsize=8.4, ha="center", va="center")
    ax.text(2.5, 800, "ⓒ", fontproperties=bat, fontsize=8.4, ha="center", va="center")

    ax.set_xlim(0, 24)
    ax.set_ylim(1000, 0)
    ax.set_xticks([0, 10, 20])
    ax.set_yticks([0, 200, 600, 1000])
    ax.set_xlabel("수온(°C)", fontproperties=bat, fontsize=7.8, labelpad=4)
    ax.set_ylabel("깊이(m)", fontproperties=jgt, fontsize=7.8, labelpad=2)
    leg = ax.legend(loc="lower right", frameon=True, edgecolor="#888888", facecolor="white",
                    prop=jgt_prop(6.6), borderpad=0.25, handlelength=1.8)
    leg.get_frame().set_linewidth(0.5)

    fig.tight_layout(pad=0.25)
    fig.savefig(p2, dpi=DPI, facecolor="white")
    plt.close(fig)

    combiner.combine([p1, p2], out_path, labels=["(가)", "(나)"], gap_px=34, pad_px=18, label_font_px=54)


def _load_noaa_co2_1980_2020() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load real NOAA Global Marine Surface Monthly CO2 data (1980-2020)."""
    csv_path = REAL_DATA_DIR / "noaa_co2_mm_gl.csv"
    decs, avgs, trends = [], [], []
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.reader(ln for ln in f if ln.strip() and not ln.startswith("#"))
        header = next(reader, None)
        for row in reader:
            if len(row) < 6:
                continue
            yr = int(row[0])
            if 1980 <= yr <= 2020:
                decs.append(float(row[2]))
                avgs.append(float(row[3]))
                trends.append(float(row[5]))
    if not decs:
        raise RuntimeError(f"No 1980-2020 NOAA CO2 rows loaded from {csv_path}")
    return np.array(decs), np.array(avgs), np.array(trends)


def build_q19(tmp: Path, out_path: Path, combiner: PanelCombiner, jgt, smj, bat) -> None:
    """Q19: (가) Earth radiation budget; (나) Real NOAA Global Monthly CO2 (1980-2020)."""
    p1 = tmp / "q19_a.png"
    p2 = tmp / "q19_b.png"

    # (가) Heat budget
    fig, ax = plt.subplots(figsize=(2.5, 2.0), dpi=DPI)
    ax.set_xlim(0, 6.0)
    ax.set_ylim(0, 4.4)
    ax.axis("off")

    ax.add_patch(Rectangle((0.1, 0.15), 5.8, 0.90, fc="#d8d8d8", ec="#111111", lw=0.85))
    ax.add_patch(Rectangle((0.1, 1.55), 5.8, 1.25, fc="#f0f0f0", ec="#444444", lw=0.75, ls="--"))
    ax.text(0.45, 3.95, "우주", fontproperties=jgt, fontsize=7.2, ha="left", va="center")
    ax.text(0.45, 2.55, "대기", fontproperties=jgt, fontsize=7.2, ha="left", va="center")
    ax.text(0.45, 0.55, "지표", fontproperties=jgt, fontsize=7.2, ha="left", va="center")

    ax.annotate("", xy=(1.55, 2.85), xytext=(1.05, 4.10),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.1, mutation_scale=9))
    ax.text(0.88, 3.65, "100", fontproperties=smj, fontsize=7.5, ha="center")
    ax.annotate("", xy=(2.15, 4.05), xytext=(1.55, 2.85),
                arrowprops=dict(arrowstyle="-|>", color="#444444", lw=0.9, mutation_scale=8))
    ax.text(2.15, 3.65, "반사 30", fontproperties=jgt, fontsize=6.4, ha="center")
    ax.annotate("", xy=(1.85, 2.05), xytext=(1.55, 2.85),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.85, mutation_scale=8))
    ax.text(2.18, 2.15, "20", fontproperties=smj, fontsize=7.2, ha="center")
    ax.annotate("", xy=(1.55, 1.08), xytext=(1.55, 2.85),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.95, mutation_scale=9))
    ax.text(1.32, 1.32, "50", fontproperties=smj, fontsize=7.2, ha="center")

    ax.annotate("", xy=(3.25, 2.05), xytext=(3.25, 1.08),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.05, mutation_scale=9))
    ax.text(2.90, 1.32, "130", fontproperties=smj, fontsize=7.0, ha="center")
    ax.text(3.55, 1.85, "120", fontproperties=smj, fontsize=7.0, ha="center")
    ax.annotate("", xy=(4.05, 4.05), xytext=(3.65, 1.08),
                arrowprops=dict(arrowstyle="-|>", color="#444444", lw=0.8, ls="--", mutation_scale=8))
    ax.text(4.15, 3.55, "10", fontproperties=smj, fontsize=7.0, ha="center")

    ax.annotate("", xy=(5.15, 4.05), xytext=(5.15, 2.80),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.0, mutation_scale=9))
    ax.text(5.48, 3.45, "60", fontproperties=smj, fontsize=7.4, ha="center")
    ax.annotate("", xy=(5.15, 1.08), xytext=(5.15, 1.85),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.05, mutation_scale=9))
    ax.text(5.48, 1.42, "A", fontproperties=smj, fontsize=8.5, ha="center")

    fig.tight_layout(pad=0.15)
    fig.savefig(p1, dpi=DPI, facecolor="white")
    plt.close(fig)

    # (나) Real NOAA Global Monthly CO2 (1980-2020)
    decs, avgs, trends = _load_noaa_co2_1980_2020()
    fig, ax = plt.subplots(figsize=(2.25, 2.0), dpi=DPI)
    _style_axes(ax)
    ax.plot(decs, avgs, color="#555555", lw=0.75, label="월평균")
    ax.plot(decs, trends, color="#111111", lw=1.15, label="추세")
    ax.set_xlim(1979.5, 2021.2)
    ax.set_ylim(330, 422)
    ax.set_xticks([1980, 1990, 2000, 2010, 2020])
    ax.set_xticklabels(["1980", "1990", "2000", "2010", "2020"], fontproperties=jgt, fontsize=6.6)
    ax.set_yticks([340, 360, 380, 400, 420])
    ax.set_xlabel("연도(년)", fontproperties=jgt, fontsize=7.8, labelpad=2)
    ax.set_ylabel("대기 중 $\\mathrm{CO}_2$ 농도(ppm)", fontproperties=jgt, fontsize=7.3, labelpad=2)

    fig.tight_layout(pad=0.25)
    fig.savefig(p2, dpi=DPI, facecolor="white")
    plt.close(fig)

    combiner.combine([p1, p2], out_path, labels=["(가)", "(나)"], gap_px=32, pad_px=18, label_font_px=54)


def build_q20(tmp: Path, out_path: Path, combiner: PanelCombiner, jgt, smj, bat) -> None:
    """Q20: (가) Magnet + coil + current sensor; (나) Induced current vs time (I_1 < I_2)."""
    p1 = tmp / "q20_a.png"
    p2 = tmp / "q20_b.png"

    fig, ax = plt.subplots(figsize=(2.25, 1.85), dpi=DPI)
    ax.set_xlim(0, 5.4)
    ax.set_ylim(0, 3.6)
    ax.axis("off")

    ax.plot([0.2, 5.2], [0.95, 0.95], color="#111111", lw=0.9)
    ax.add_patch(Rectangle((0.45, 1.35), 0.75, 0.42, fc="#d0d0d0", ec="#111111", lw=0.85))
    ax.add_patch(Rectangle((1.20, 1.35), 0.75, 0.42, fc="white", ec="#111111", lw=0.85))
    ax.text(0.82, 1.56, "S", fontproperties=smj, fontsize=8.2, ha="center", va="center")
    ax.text(1.58, 1.56, "N", fontproperties=smj, fontsize=8.2, ha="center", va="center")
    ax.annotate("", xy=(2.05, 2.05), xytext=(0.55, 2.05),
                arrowprops=dict(arrowstyle="<->", color="#111111", lw=0.95))

    ax.add_patch(Rectangle((2.55, 1.15), 1.95, 0.85, fc="#f4f4f4", ec="#333333", lw=0.8))
    for kx in np.linspace(2.75, 4.30, 7):
        ax.plot([kx, kx], [1.15, 2.00], color="#111111", lw=1.1)
    ax.text(3.52, 0.72, "코일", fontproperties=jgt, fontsize=7.6, ha="center", va="top")

    ax.add_patch(FancyBboxPatch((2.90, 2.65), 1.30, 0.65, boxstyle="round,pad=0.04,rounding_size=0.10",
                                fc="white", ec="#111111", lw=0.85))
    ax.text(3.55, 2.98, "전류 센서", fontproperties=jgt, fontsize=7.2, ha="center", va="center")
    ax.plot([2.75, 2.75, 2.90], [2.00, 2.98, 2.98], color="#111111", lw=0.8)
    ax.plot([4.30, 4.30, 4.20], [2.00, 2.98, 2.98], color="#111111", lw=0.8)

    fig.tight_layout(pad=0.18)
    fig.savefig(p1, dpi=DPI, facecolor="white")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(2.25, 1.85), dpi=DPI)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["bottom"].set_position(("data", 0))
    ax.spines["left"].set_linewidth(0.85)
    ax.spines["bottom"].set_linewidth(0.85)
    ax.tick_params(direction="in", width=0.7, length=2.5, labelsize=7.2)

    t = np.linspace(0, 3.0, 400)
    y = np.zeros_like(t)
    m1 = (t >= 0.15) & (t <= 0.95)
    y[m1] = 0.58 * np.sin(math.pi * (t[m1] - 0.15) / 0.80) ** 1.3
    m3 = (t >= 2.05) & (t <= 2.75)
    y[m3] = -0.92 * np.sin(math.pi * (t[m3] - 2.05) / 0.70) ** 1.3

    ax.plot(t, y, color="#111111", lw=1.2)
    for xv in (1.0, 2.0):
        ax.axvline(xv, color="#888888", lw=0.65, ls=":")

    ax.text(0.55, 0.96, "구간 Ⅰ", fontproperties=jgt, fontsize=7.4, ha="center")
    ax.text(1.50, 0.96, "구간 Ⅱ", fontproperties=jgt, fontsize=7.4, ha="center")
    ax.text(2.45, 0.96, "구간 Ⅲ", fontproperties=jgt, fontsize=7.4, ha="center")

    ax.plot([0, 0.55], [0.58, 0.58], color="#777777", lw=0.6, ls="--")
    ax.plot([0, 2.40], [-0.92, -0.92], color="#777777", lw=0.6, ls="--")
    ax.text(-0.08, 0.58, "$I_1$", fontsize=8.0, ha="right", va="center")
    ax.text(-0.08, -0.92, "$-I_2$", fontsize=8.0, ha="right", va="center")
    ax.text(0.12, 0.85, "(+)", fontproperties=smj, fontsize=6.8, ha="left")
    ax.text(0.12, -0.78, "(-)", fontproperties=smj, fontsize=6.8, ha="left")

    ax.set_xlim(0, 3.05)
    ax.set_ylim(-1.12, 1.15)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.text(3.02, -0.18, "시간", fontproperties=jgt, fontsize=7.5, ha="right", va="top")
    ax.set_ylabel("유도 전류(상댓값)", fontproperties=jgt, fontsize=7.6, labelpad=14)

    fig.tight_layout(pad=0.22)
    fig.savefig(p2, dpi=DPI, facecolor="white")
    plt.close(fig)

    combiner.combine([p1, p2], out_path, labels=["(가)", "(나)"], gap_px=34, pad_px=18, label_font_px=54)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    jgt, smj, bat = setup_fonts()
    combiner = PanelCombiner(dpi=DPI)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        jobs = [
            ("q16.png", build_q16),
            # Q17 intentionally skipped (out of scope while question is being rewritten)
            ("q19.png", build_q19),
            ("q20.png", build_q20),
        ]
        for fname, fn in jobs:
            out = OUT_DIR / fname
            fn(tmp, out, combiner, jgt, smj, bat)
            print(f"[OK] {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
