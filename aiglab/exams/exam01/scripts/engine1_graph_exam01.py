"""KICE Phase 2 Engine 1: Quantitative Matplotlib Graph Generator (exam01).

Generates official KICE-style grayscale 450-DPI PNG figures for the 5 pure-graph
questions in exam_25q_6pages_final_exam01.json:
  - Q08 (10통과2-01-01): Marine family diversity / 5 mass extinctions
  - Q14 (10통과2-03-01): Dual-axis wastewater virus vs. new cases (weeks 1-12)
  - Q21 (10통과2-03-03): Dual-axis IoT cumulative data vs. prediction error (2020-2025)
  - Q24 (10통과1-03-05): Endothermic reaction energy profile (enzyme X vs. Y)
  - Q25 (10통과2-01-03): Stacked bar chart (beaker I / II ion counts)

Usage:
    python C:\\Workspace\\aiglab\\exams\\exam01\\scripts\\engine1_graph_exam01.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

AIGLAB_ROOT = Path(__file__).resolve().parents[3]
if str(AIGLAB_ROOT) not in sys.path:
    sys.path.insert(0, str(AIGLAB_ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from matplotlib.patches import FancyArrowPatch

from kice_mpl_font import setup_kice_fonts, jgt_prop

OUT_DIR = Path(__file__).resolve().parents[1] / "figures_exam01"
REAL_DATA_DIR = OUT_DIR / "real_data"
DPI = 450


def _setup_fonts() -> tuple[fm.FontProperties, fm.FontProperties, fm.FontProperties]:
    return setup_kice_fonts()


def _style_axes(ax: plt.Axes) -> None:
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_linewidth(0.85)
        ax.spines[spine].set_color("#111111")
    ax.tick_params(direction="in", width=0.75, length=3.2, colors="#111111", labelsize=8.0)


def _load_sepkoski_real() -> tuple[np.ndarray, np.ndarray]:
    """Load real 639-point Sepkoski (2002) Phanerozoic marine diversity curve."""
    csv_path = REAL_DATA_DIR / "sepkoski_real_curve.csv"
    ages, vals = [], []
    with csv_path.open("r", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            ages.append(float(row["age_100ma"]))
            vals.append(float(row["rel_diversity"]))
    if not ages:
        raise RuntimeError(f"Empty Sepkoski CSV: {csv_path}")
    # Prepend low Precambrian Ediacaran baseline (6.0 -> 5.39 hundred million years ago)
    pre_x = [6.0, 5.75, 5.55, 5.42]
    pre_y = [1.5, 2.0, 2.8, 3.8]
    return np.array(pre_x + ages), np.array(pre_y + vals)


def build_q08(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q08: Real Sepkoski (2002) Phanerozoic marine diversity curve (6 to 0 x 10^8 yr ago)."""
    fig, ax = plt.subplots(figsize=(4.2, 2.2), dpi=DPI)
    _style_axes(ax)

    xs, ys = _load_sepkoski_real()

    # Subtle shaded era bands
    ax.axvspan(5.40, 2.52, color="#f4f4f4", zorder=0)
    ax.axvspan(2.52, 0.66, color="#e8e8e8", zorder=0)
    ax.axvspan(0.66, 0.00, color="#f7f7f7", zorder=0)

    ax.fill_between(xs, 0, ys, color="#d6d6d6", alpha=0.45, zorder=2)
    ax.plot(xs, ys, color="#111111", linewidth=0.95, zorder=3)

    # Vertical dashed boundaries for A (5.4~2.52), B (2.52~0.66), C (0.66~0)
    for xv in (5.40, 2.52, 0.66):
        ax.axvline(xv, color="#444444", linestyle="--", linewidth=0.75, ymax=0.89, zorder=2)

    # Era labels at top
    ax.text((5.40 + 2.52) / 2, 108, "A", fontproperties=smj, fontsize=9.5, ha="center", va="bottom")
    ax.text((2.52 + 0.66) / 2, 108, "B", fontproperties=smj, fontsize=9.5, ha="center", va="bottom")
    ax.text((0.66 + 0.00) / 2, 108, "C", fontproperties=smj, fontsize=9.5, ha="center", va="bottom")

    for x1, x2 in ((5.40, 2.52), (2.52, 0.66), (0.66, 0.00)):
        ax.annotate(
            "", xy=(x2, 106), xytext=(x1, 106),
            arrowprops=dict(arrowstyle="<->", color="#333333", lw=0.65, shrinkA=1.5, shrinkB=1.5),
        )

    # Extinction arrows ㉠ (End-Permian 2.512, y~11.0) and ㉡ (End-Cretaceous 0.62, y~35.7)
    ax.annotate(
        "㉠", xy=(2.512, 11.0), xytext=(2.85, 36.0),
        fontproperties=bat, fontsize=9.2, ha="center", va="center",
        arrowprops=dict(arrowstyle="->", color="#111111", lw=0.8),
        zorder=5,
    )
    ax.annotate(
        "㉡", xy=(0.616, 35.7), xytext=(1.12, 18.0),
        fontproperties=bat, fontsize=9.2, ha="center", va="center",
        arrowprops=dict(arrowstyle="->", color="#111111", lw=0.8),
        zorder=5,
    )

    ax.set_xlim(6.0, 0.0)
    ax.set_ylim(0, 120)
    ax.set_xticks([6, 5, 4, 3, 2, 1, 0])
    ax.set_xticklabels(["6", "5", "4", "3", "2", "1", "0\n(현재)"], fontproperties=jgt, fontsize=7.8)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_xlabel("시간(억 년 전)", fontproperties=jgt, fontsize=8.5, labelpad=3)
    ax.set_ylabel("해양 생물 과의 수(상댓값)", fontproperties=jgt, fontsize=8.4, labelpad=4)

    fig.tight_layout(pad=0.6)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q14(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q14: Dual-axis wastewater virus concentration vs. weekly new cases."""
    fig, ax1 = plt.subplots(figsize=(4.2, 2.25), dpi=DPI)
    ax2 = ax1.twinx()

    weeks = np.arange(1, 13)
    virus = np.array([10, 12, 15, 38, 72, 92, 74, 52, 34, 22, 15, 11])
    cases = np.array([8, 9, 10, 14, 28, 52, 75, 88, 66, 44, 26, 16])

    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)
    for sp in ("left", "bottom"):
        ax1.spines[sp].set_linewidth(0.85)
    ax2.spines["right"].set_linewidth(0.85)
    ax1.tick_params(direction="in", width=0.75, length=3.0, labelsize=7.6)
    ax2.tick_params(direction="in", width=0.75, length=3.0, labelsize=7.6)

    l1, = ax1.plot(
        weeks, virus, color="#111111", linestyle="-", linewidth=1.15,
        marker="o", markersize=4.0, markerfacecolor="#111111", markeredgecolor="#111111",
        label="생활하수 바이러스 농도",
    )
    l2, = ax2.plot(
        weeks, cases, color="#333333", linestyle="--", linewidth=1.15,
        marker="^", markersize=4.4, markerfacecolor="white", markeredgecolor="#111111",
        markeredgewidth=0.9, label="주간 신규 확진자 수",
    )

    # Highlight 6~8 week phase-lag zone subtly
    ax1.axvspan(6, 8, color="#ededed", zorder=0)
    ax1.axvline(6, color="#777777", linestyle=":", linewidth=0.75)
    ax1.axvline(8, color="#777777", linestyle=":", linewidth=0.75)

    ax1.annotate("92", xy=(6, 92), xytext=(5.55, 98), fontproperties=jgt, fontsize=7.2, ha="center")
    ax2.annotate("88", xy=(8, 88), xytext=(8.5, 94), fontproperties=jgt, fontsize=7.2, ha="center")

    ax1.set_xlim(0.6, 12.4)
    ax1.set_ylim(0, 110)
    ax2.set_ylim(0, 110)
    ax1.set_xticks(weeks)
    ax1.set_xticklabels([str(w) for w in weeks], fontproperties=jgt, fontsize=7.5)
    ax1.set_yticks([0, 20, 40, 60, 80, 100])
    ax2.set_yticks([0, 20, 40, 60, 80, 100])

    ax1.set_xlabel("관측 기간(주)", fontproperties=jgt, fontsize=8.3, labelpad=3)
    ax1.set_ylabel("생활하수 바이러스 농도(상댓값)", fontproperties=jgt, fontsize=7.8, labelpad=3)
    ax2.set_ylabel("주간 신규 확진자 수(상댓값)", fontproperties=jgt, fontsize=7.8, labelpad=4)

    leg = ax1.legend(
        handles=[l1, l2], loc="upper left", frameon=True, edgecolor="#888888",
        facecolor="white", framealpha=0.95, prop=jgt_prop(7.1),
        borderpad=0.35, handlelength=2.2,
    )
    leg.get_frame().set_linewidth(0.55)

    fig.tight_layout(pad=0.6)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q21(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q21: Dual-axis ㉠ (cumulative data) vs. ㉡ (prediction error) with spike at T."""
    fig, ax1 = plt.subplots(figsize=(4.2, 2.25), dpi=DPI)
    ax2 = ax1.twinx()

    # 2020.0 .. 2025.9
    x = np.array([2020.0, 2021.0, 2022.0, 2023.0, 2024.0, 2025.0, 2025.5, 2026.0])
    y_a = np.array([12, 29.5, 47, 64.5, 82, 99.5, 108.25, 117])  # Linear increase 12 -> 117
    y_b = np.array([18, 13.5, 9.5, 6.2, 4.0, 4.8, 14.5, 5.0])

    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)
    for sp in ("left", "bottom"):
        ax1.spines[sp].set_linewidth(0.85)
    ax2.spines["right"].set_linewidth(0.85)
    ax1.tick_params(direction="in", width=0.75, length=3.0, labelsize=7.5)
    ax2.tick_params(direction="in", width=0.75, length=3.0, labelsize=7.5)

    l1, = ax1.plot(
        x, y_a, color="#111111", linestyle="-", linewidth=1.15,
        marker="o", markersize=3.8, markerfacecolor="#111111", label="㉠",
    )
    l2, = ax2.plot(
        x, y_b, color="#222222", linestyle="--", linewidth=1.15,
        marker="s", markersize=3.7, markerfacecolor="white", markeredgecolor="#111111",
        markeredgewidth=0.9, label="㉡",
    )

    # Vertical dashed line at T (2025.5)
    ax1.axvline(2025.5, color="#333333", linestyle=":", linewidth=0.85, ymax=0.88)
    ax1.text(2025.5, 118, "T", fontproperties=smj, fontsize=8.2, ha="center", va="bottom")
    ax1.text(
        2024.95, 127, "[이상 폭염 발생]", fontproperties=jgt, fontsize=7.0,
        ha="center", va="bottom",
        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#666666", lw=0.55),
    )

    ax1.set_xlim(2019.7, 2026.3)
    ax1.set_ylim(0, 140)
    ax2.set_ylim(0, 22)
    ax1.set_xticks([2020, 2021, 2022, 2023, 2024, 2025])
    ax1.set_xticklabels(["2020", "2021", "2022", "2023", "2024", "2025"], fontproperties=jgt, fontsize=7.5)
    ax1.set_yticks([0, 30, 60, 90, 120])
    ax2.set_yticks([0, 5, 10, 15, 20])

    ax1.set_xlabel("시기(년)", fontproperties=jgt, fontsize=8.3, labelpad=3)
    ax1.set_ylabel("㉠ (상댓값)", fontproperties=jgt, fontsize=8.2, labelpad=3)
    ax2.set_ylabel("㉡ (상댓값)", fontproperties=jgt, fontsize=8.2, labelpad=4)

    leg = ax1.legend(
        handles=[l1, l2], loc="upper left", frameon=True, edgecolor="#888888",
        facecolor="white", prop=jgt_prop(8.0),
        borderpad=0.32, handlelength=2.2,
    )
    leg.get_frame().set_linewidth(0.55)

    fig.tight_layout(pad=0.6)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q24(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q24: Endothermic reaction coordinate-energy graph (X dashed lower, Y solid higher)."""
    fig, ax = plt.subplots(figsize=(3.9, 2.05), dpi=DPI)
    _style_axes(ax)

    y_react, y_prod = 0.24, 0.52
    x_l0, x_l1 = 0.06, 0.22   # Left flat plateau (반응물)
    x_r0, x_r1 = 0.78, 0.94   # Right flat plateau (생성물)

    # Smooth C1 transition on [x_l1, x_r0] using raised-cosine window so endpoints match plateau exactly
    t_mid = np.linspace(x_l1, x_r0, 300)
    u = (t_mid - x_l1) / (x_r0 - x_l1)  # 0 -> 1
    # S-curve from y_react to y_prod with zero slope at u=0 and u=1
    base_mid = y_react + (y_prod - y_react) * (3 * u**2 - 2 * u**3)
    # Bump with zero value and zero slope at u=0 and u=1: sin^2(pi * u) * exp(...)
    bump = np.sin(np.pi * u) ** 2
    peak_y_mid = base_mid + 0.56 * bump
    peak_x_mid = base_mid + 0.31 * bump

    # Shared solid horizontal plateaus (no double-line overlap!)
    ax.plot([x_l0, x_l1], [y_react, y_react], color="#111111", linewidth=1.25, solid_capstyle="butt")
    ax.plot([x_r0, x_r1], [y_prod, y_prod], color="#111111", linewidth=1.25, solid_capstyle="butt")

    # Middle curves: Y (solid) and X (dashed) smoothly joining the plateaus
    ax.plot(t_mid, peak_y_mid, color="#111111", linestyle="-", linewidth=1.25)
    ax.plot(t_mid, peak_x_mid, color="#111111", linestyle="--", linewidth=1.15)

    ax.text((x_l0 + x_l1) / 2, y_react - 0.08, "반응물", fontproperties=jgt, fontsize=8.2, ha="center", va="top")
    ax.text((x_r0 + x_r1) / 2, y_prod - 0.08, "생성물", fontproperties=jgt, fontsize=8.2, ha="center", va="top")

    i_py = int(np.argmax(peak_y_mid))
    i_px = int(np.argmax(peak_x_mid))
    ax.annotate(
        "Y 있음", xy=(float(t_mid[i_py]), float(peak_y_mid[i_py])), xytext=(0.74, 0.96),
        fontproperties=jgt, fontsize=7.8, va="center",
        arrowprops=dict(arrowstyle="->", color="#111111", lw=0.7),
    )
    ax.annotate(
        "X 있음", xy=(float(t_mid[i_px]) + 0.02, float(peak_x_mid[i_px])), xytext=(0.74, 0.72),
        fontproperties=jgt, fontsize=7.8, va="center",
        arrowprops=dict(arrowstyle="->", color="#111111", lw=0.7),
    )

    ax.set_xlim(0.0, 1.02)
    ax.set_ylim(0.0, 1.12)
    ax.set_xticks([])
    ax.set_yticks([])

    # Arrow heads on axes
    ax.annotate("", xy=(1.04, 0.0), xytext=(0.95, 0.0), annotation_clip=False,
                arrowprops=dict(arrowstyle="->", color="#111111", lw=0.85))
    ax.annotate("", xy=(0.0, 1.14), xytext=(0.0, 1.05), annotation_clip=False,
                arrowprops=dict(arrowstyle="->", color="#111111", lw=0.85))

    ax.set_xlabel("반응의 진행", fontproperties=jgt, fontsize=8.4, labelpad=4)
    ax.set_ylabel("에너지", fontproperties=jgt, fontsize=8.4, labelpad=5)

    fig.tight_layout(pad=0.6)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q25(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q25: Stacked bar chart of ion counts in beaker I (A:6, B:1, C:4) and II (A:6, D:2)."""
    fig, ax = plt.subplots(figsize=(3.4, 2.15), dpi=DPI)
    _style_axes(ax)

    xs = np.array([0, 1])
    w = 0.44

    # Beaker I: A(0~6), B(6~7), C(7~11); Beaker II: A(0~6), D(6~8)
    ax.bar(xs, [6, 6], width=w, color="#d9d9d9", edgecolor="#111111", linewidth=0.8, hatch="///")
    ax.bar([0], [1], bottom=[6], width=w, color="#8c8c8c", edgecolor="#111111", linewidth=0.8)
    ax.bar([0], [4], bottom=[7], width=w, color="white", edgecolor="#111111", linewidth=0.8)
    ax.bar([1], [2], bottom=[6], width=w, color="#f0f0f0", edgecolor="#111111", linewidth=0.8, hatch="...")

    # Segment labels (inside or right next to thin B segment)
    ax.text(0, 3.0, "A", fontproperties=smj, fontsize=9.0, ha="center", va="center",
            bbox=dict(boxstyle="square,pad=0.1", fc="white", ec="none", alpha=0.85))
    ax.text(1, 3.0, "A", fontproperties=smj, fontsize=9.0, ha="center", va="center",
            bbox=dict(boxstyle="square,pad=0.1", fc="white", ec="none", alpha=0.85))
    ax.text(0.27, 6.5, "B", fontproperties=smj, fontsize=8.4, ha="left", va="center")
    ax.text(0, 9.0, "C", fontproperties=smj, fontsize=9.0, ha="center", va="center")
    ax.text(1, 7.0, "D", fontproperties=smj, fontsize=9.0, ha="center", va="center",
            bbox=dict(boxstyle="square,pad=0.08", fc="white", ec="none", alpha=0.85))

    # Light horizontal guide lines at key integer levels
    for yv in (6, 7, 8, 11):
        ax.axhline(yv, color="#bbbbbb", linestyle=":", linewidth=0.6, zorder=0)

    ax.set_xlim(-0.55, 1.55)
    ax.set_ylim(0, 12.6)
    ax.set_xticks(xs)
    ax.set_xticklabels(["비커 Ⅰ", "비커 Ⅱ"], fontproperties=jgt, fontsize=8.6)
    ax.set_yticks([0, 2, 4, 6, 7, 8, 10, 11, 12])
    ax.set_ylabel("이온 수(상댓값)", fontproperties=jgt, fontsize=8.4, labelpad=4)

    fig.tight_layout(pad=0.6)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    jgt, smj, bat = _setup_fonts()
    jobs = [
        ("q08.png", build_q08),
        ("q14.png", build_q14),
        ("q21.png", build_q21),
        ("q24.png", build_q24),
        ("q25.png", build_q25),
    ]
    for fname, fn in jobs:
        out = OUT_DIR / fname
        fn(out, jgt, smj, bat)
        print(f"[OK] {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
