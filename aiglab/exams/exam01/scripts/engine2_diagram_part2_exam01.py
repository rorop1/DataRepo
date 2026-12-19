"""KICE Phase 2 Engine 2 (Part 2): Vector Schematic Diagrams (Q10, Q12, Q13, Q15, Q18, Q22, Q23).

Generates official KICE-style grayscale 450-DPI PNG schematics into figures_exam01/.
"""

from __future__ import annotations

import math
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
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle, Wedge

from kice_mpl_font import setup_kice_fonts

OUT_DIR = Path(__file__).resolve().parents[1] / "figures_exam01"
DPI = 450


def setup_fonts() -> tuple[fm.FontProperties, fm.FontProperties, fm.FontProperties]:
    return setup_kice_fonts()


def _draw_energy_flow(
    ax: plt.Axes,
    title: str,
    in_lbl: str,
    work_lbl: str,
    heat_lbl: str,
    panel_lbl: str,
    jgt: fm.FontProperties,
    smj: fm.FontProperties,
    bat: fm.FontProperties,
) -> None:
    ax.set_xlim(0, 6.4)
    ax.set_ylim(-0.6, 3.8)
    ax.axis("off")

    # Center device box
    box = FancyBboxPatch((2.15, 1.35), 2.1, 1.35, boxstyle="round,pad=0.05,rounding_size=0.14",
                         fc="#f2f2f2", ec="#111111", lw=1.0)
    ax.add_patch(box)
    ax.text(3.2, 2.02, title, fontproperties=jgt, fontsize=8.0, ha="center", va="center")

    # Input arrow (left -> box)
    ax.annotate("", xy=(2.10, 2.02), xytext=(0.45, 2.02),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.3, mutation_scale=12))
    ax.text(1.22, 2.65, in_lbl, fontproperties=jgt, fontsize=7.0, ha="center", va="center")

    # Useful work arrow (box -> right)
    ax.annotate("", xy=(6.05, 2.02), xytext=(4.30, 2.02),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.3, mutation_scale=12))
    ax.text(5.20, 2.65, work_lbl, fontproperties=jgt, fontsize=7.0, ha="center", va="center")

    # Waste heat arrow (box -> down)
    ax.annotate("", xy=(3.2, 0.25), xytext=(3.2, 1.30),
                arrowprops=dict(arrowstyle="-|>", color="#333333", lw=1.1, ls="--", mutation_scale=11))
    ax.text(4.65, 0.68, heat_lbl, fontproperties=jgt, fontsize=7.2, ha="center", va="center")

    ax.text(3.2, -0.35, panel_lbl, fontproperties=smj, fontsize=9.0, ha="center", va="center")


def build_q10(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q10: Energy flow diagrams for ICE car A and EV B."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(4.4, 1.95), dpi=DPI)
    _draw_energy_flow(
        ax1, "내연 기관\n자동차 A", "화학 에너지\n$100E_0$", "바퀴 주행\n$25E_0$", "버려지는\n열에너지 ㉠",
        "(가)", jgt, smj, bat,
    )
    _draw_energy_flow(
        ax2, "전기\n자동차 B", "전기 에너지\n$40E_0$", "바퀴 주행\n$30E_0$", "버려지는\n열에너지 $10E_0$",
        "(나)", jgt, smj, bat,
    )
    fig.tight_layout(pad=0.25, w_pad=0.4)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q12(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q12: Concentric stellar core shells (가) H->He->C, (나) H->He->C->O->Si->Fe."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(4.3, 2.15), dpi=DPI)
    for ax in (ax1, ax2):
        ax.set_xlim(-1.5, 2.2)
        ax.set_ylim(-1.65, 1.45)
        ax.set_aspect("equal")
        ax.axis("off")

    # (가) 3 layers: H, He, C
    layers_a = [(1.25, "#f4f4f4", "수소"), (0.82, "#dcdcdc", "헬륨"), (0.40, "#b8b8b8", "탄소")]
    for rad, col, _ in layers_a:
        ax1.add_patch(Circle((0, 0), rad, fc=col, ec="#111111", lw=0.8))
    ax1.text(0, 0.0, "탄소", fontproperties=jgt, fontsize=7.6, ha="center", va="center")
    ax1.text(0, 0.60, "헬륨", fontproperties=jgt, fontsize=7.6, ha="center", va="center")
    ax1.text(0, 1.03, "수소", fontproperties=jgt, fontsize=7.6, ha="center", va="center")
    ax1.text(0, -1.48, "(가)", fontproperties=smj, fontsize=9.2, ha="center", va="center")

    # (나) 6 layers: H, He, C, O, Si, Fe
    layers_b = [
        (1.30, "#f8f8f8", "수소"),
        (1.08, "#e9e9e9", "헬륨"),
        (0.86, "#d9d9d9", "탄소"),
        (0.64, "#c6c6c6", "산소"),
        (0.42, "#b0b0b0", "규소"),
        (0.22, "#8f8f8f", "철"),
    ]
    for rad, col, _ in layers_b:
        ax2.add_patch(Circle((0, 0), rad, fc=col, ec="#111111", lw=0.72))

    # Leader lines to the right for clarity
    callouts = [
        (1.19, 0.95, "수소"),
        (0.97, 0.56, "헬륨"),
        (0.75, 0.18, "탄소"),
        (0.53, -0.20, "산소"),
        (0.32, -0.58, "규소"),
        (0.05, -0.96, "철"),
    ]
    for rx, ty, lbl in callouts:
        ang = math.radians(max(-50, min(50, ty * 45)))
        px = rx * math.cos(ang)
        py = rx * math.sin(ang)
        ax2.plot([px, 1.55], [py, ty], color="#222222", lw=0.65)
        ax2.text(1.62, ty, lbl, fontproperties=jgt, fontsize=7.4, ha="left", va="center")

    ax2.text(0, -1.48, "(나)", fontproperties=smj, fontsize=9.2, ha="center", va="center")

    fig.tight_layout(pad=0.25, w_pad=0.3)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q13(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q13: Newton's cannonball on Earth with trajectories A, B, and circular orbit C."""
    fig, ax = plt.subplots(figsize=(3.8, 2.35), dpi=DPI)
    ax.set_xlim(-2.2, 2.2)
    ax.set_ylim(-1.95, 2.05)
    ax.set_aspect("equal")
    ax.axis("off")

    R = 1.15
    # Earth circle
    ax.add_patch(Circle((0, 0), R, fc="#e6e6e6", ec="#111111", lw=1.0, zorder=2))
    ax.text(0, -0.1, "지구", fontproperties=jgt, fontsize=9.0, ha="center", va="center", zorder=3)

    # Tall mountain at top
    mtn = Polygon([(-0.24, R - 0.04), (0.0, R + 0.42), (0.24, R - 0.04)],
                  closed=True, fc="#cccccc", ec="#111111", lw=0.9, zorder=3)
    ax.add_patch(mtn)
    top_y = R + 0.42

    # Launch arrow
    ax.annotate("", xy=(0.45, top_y), xytext=(0.0, top_y),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.0, mutation_scale=9), zorder=6)

    # Path C: circular orbit at radius top_y
    th_c = np.linspace(math.pi / 2, math.pi / 2 - 2 * math.pi, 300)
    ax.plot(top_y * np.cos(th_c), top_y * np.sin(th_c), color="#111111", lw=1.05, ls="--", zorder=4)
    ax.text(1.75, 0.35, "C", fontproperties=smj, fontsize=9.5, ha="center", va="center")

    # Path A: short arc hitting surface around 48 deg
    t_a = np.linspace(0, 1, 60)
    ang_a = math.pi / 2 - t_a * (math.pi * 0.25)
    r_a = top_y - (top_y - R) * (t_a ** 1.8)
    ax.plot(r_a * np.cos(ang_a), r_a * np.sin(ang_a), color="#111111", lw=1.15, zorder=5)
    ax.text(0.55, 1.24, "A", fontproperties=smj, fontsize=9.2, ha="center", va="center")

    # Path B: longer arc hitting surface around -15 deg
    t_b = np.linspace(0, 1, 80)
    ang_b = math.pi / 2 - t_b * (math.pi * 0.58)
    r_b = top_y - (top_y - R) * (t_b ** 1.7)
    ax.plot(r_b * np.cos(ang_b), r_b * np.sin(ang_b), color="#111111", lw=1.15, zorder=5)
    ax.text(1.22, 0.85, "B", fontproperties=smj, fontsize=9.2, ha="center", va="center")

    fig.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def _draw_bohr(ax: plt.Axes, counts: list[int], panel_lbl: str, smj: fm.FontProperties) -> None:
    ax.set_xlim(-1.25, 1.25)
    ax.set_ylim(-1.42, 1.22)
    ax.set_aspect("equal")
    ax.axis("off")

    ax.add_patch(Circle((0, 0), 0.16, fc="#d6d6d6", ec="#111111", lw=0.9, zorder=3))
    ax.text(0, 0, "+", fontproperties=smj, fontsize=8.5, ha="center", va="center", zorder=4)

    radii = [0.38, 0.70, 1.02]
    for r, n in zip(radii, counts):
        ax.add_patch(Circle((0, 0), r, fc="none", ec="#444444", lw=0.75, zorder=1))
        for k in range(n):
            a = math.radians(90 - 360 * k / n)
            ax.add_patch(Circle((r * math.cos(a), r * math.sin(a)), 0.048, fc="#111111", zorder=5))

    ax.text(0, -1.25, panel_lbl, fontproperties=smj, fontsize=9.2, ha="center", va="center")


def build_q15(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q15: Classroom activity worksheet (<활동지>) + 6 remaining number cards (<남은 숫자 카드>)."""
    fig, ax = plt.subplots(figsize=(4.35, 2.45), dpi=DPI)
    ax.set_xlim(0, 10.0)
    ax.set_ylim(0, 5.65)
    ax.axis("off")

    # ---- Top section: <활동지> ----
    ax.text(5.0, 5.42, "<활동지>", fontproperties=jgt, fontsize=8.4, ha="center", va="center")

    x_cols = [0.25, 4.85, 6.08, 7.31, 8.54, 9.77]
    y_rows = [5.15, 4.45, 3.25, 2.30]  # top, after header, after row1, bottom

    # Header shading
    ax.add_patch(Rectangle((x_cols[0], y_rows[1]), x_cols[-1] - x_cols[0], y_rows[0] - y_rows[1],
                           fc="#efefef", ec="none", zorder=1))
    # Table grid lines
    for y in y_rows:
        lw = 1.05 if y in (y_rows[0], y_rows[-1]) else 0.75
        ax.plot([x_cols[0], x_cols[-1]], [y, y], color="#111111", lw=lw, zorder=3)
    for x in x_cols:
        lw = 0.9 if x in (x_cols[0], x_cols[-1]) else 0.65
        ax.plot([x, x], [y_rows[-1], y_rows[0]], color="#111111", lw=lw, zorder=3)

    # Header labels
    ax.text((x_cols[0] + x_cols[1]) / 2, (y_rows[0] + y_rows[1]) / 2, "원소",
            fontproperties=jgt, fontsize=8.0, ha="center", va="center", zorder=4)
    for idx, lbl in enumerate(("W", "X", "Y", "Z")):
        cx = (x_cols[idx + 1] + x_cols[idx + 2]) / 2
        ax.text(cx, (y_rows[0] + y_rows[1]) / 2, lbl,
                fontproperties=smj, fontsize=8.8, ha="center", va="center", zorder=4)

    # Row labels
    ax.text((x_cols[0] + x_cols[1]) / 2, (y_rows[1] + y_rows[2]) / 2,
            "(전자가 들어 있는 전자 껍질 수)\n+ (전자가 모두 채워진 전자 껍질 수)",
            fontproperties=jgt, fontsize=6.8, ha="center", va="center", linespacing=1.35, zorder=4)
    ax.text((x_cols[0] + x_cols[1]) / 2, (y_rows[2] + y_rows[3]) / 2,
            "원자가 전자 수",
            fontproperties=jgt, fontsize=7.6, ha="center", va="center", zorder=4)

    def _draw_card(cx: float, cy: float, val: str | None, w: float = 0.62, h: float = 0.58) -> None:
        if val is not None:
            box = FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                                 boxstyle="round,pad=0.02,rounding_size=0.08",
                                 fc="#ffffff", ec="#111111", lw=0.95, zorder=5)
            ax.add_patch(box)
            ax.text(cx, cy, val, fontproperties=smj, fontsize=8.8, ha="center", va="center", zorder=6)
        else:
            box = FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                                 boxstyle="round,pad=0.02,rounding_size=0.08",
                                 fc="none", ec="#999999", lw=0.7, ls="--", zorder=4)
            ax.add_patch(box)

    # Cells: Row 1 (W=3, others blank), Row 2 (Z=1, others blank)
    row1_vals = ["3", None, None, None]
    row2_vals = [None, None, None, "1"]
    for idx in range(4):
        cx = (x_cols[idx + 1] + x_cols[idx + 2]) / 2
        _draw_card(cx, (y_rows[1] + y_rows[2]) / 2, row1_vals[idx])
        _draw_card(cx, (y_rows[2] + y_rows[3]) / 2, row2_vals[idx])

    # ---- Bottom section: <남은 숫자 카드> ----
    ax.text(5.0, 1.82, "<남은 숫자 카드>", fontproperties=jgt, fontsize=8.2, ha="center", va="center")
    tray = FancyBboxPatch((1.05, 0.42), 7.90, 1.08,
                          boxstyle="round,pad=0.04,rounding_size=0.14",
                          fc="#fafafa", ec="#555555", lw=0.85, zorder=2)
    ax.add_patch(tray)

    cards = ["0", "1", "3", "4", "5", "7"]
    xs_cards = np.linspace(1.85, 8.15, len(cards))
    for cx, val in zip(xs_cards, cards):
        _draw_card(cx, 0.96, val, w=0.70, h=0.64)

    fig.tight_layout(pad=0.18)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q18(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q18: Exothermic (가) and endothermic (나) qualitative energy level diagrams."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(4.2, 1.95), dpi=DPI)

    specs = [
        (ax1, 0.76, 0.28, "에너지 방출", "(가)"),
        (ax2, 0.28, 0.76, "에너지 흡수", "(나)"),
    ]
    for ax, y_r, y_p, lbl, plbl in specs:
        ax.set_xlim(0, 1.05)
        ax.set_ylim(-0.22, 1.05)
        ax.axis("off")

        # Axes with arrows
        ax.annotate("", xy=(0.08, 1.00), xytext=(0.08, 0.06),
                    arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.9, mutation_scale=9))
        ax.annotate("", xy=(1.02, 0.06), xytext=(0.08, 0.06),
                    arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.9, mutation_scale=9))
        ax.text(0.02, 0.55, "에너지", fontproperties=jgt, fontsize=7.6, rotation=90, ha="center", va="center")
        ax.text(0.55, -0.02, "변화 진행", fontproperties=jgt, fontsize=7.6, ha="center", va="top")

        # Reactant & product horizontal bars
        ax.plot([0.16, 0.44], [y_r, y_r], color="#111111", lw=1.6)
        ax.plot([0.62, 0.90], [y_p, y_p], color="#111111", lw=1.6)
        ax.text(0.30, y_r + 0.06, "반응물", fontproperties=jgt, fontsize=7.6, ha="center", va="bottom")
        ax.text(0.76, y_p + 0.06, "생성물", fontproperties=jgt, fontsize=7.6, ha="center", va="bottom")

        # Dashed reference lines + vertical arrow
        ax.plot([0.44, 0.62], [y_r, y_r], color="#777777", lw=0.65, ls="--")
        ax.plot([0.44, 0.62], [y_p, y_p], color="#777777", lw=0.65, ls="--")
        ax.annotate("", xy=(0.53, y_p), xytext=(0.53, y_r),
                    arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.1, mutation_scale=10))
        ax.text(0.53, (y_r + y_p) / 2, lbl, fontproperties=jgt, fontsize=6.9, ha="center", va="center",
                bbox=dict(boxstyle="square,pad=0.12", fc="white", ec="none"))

        ax.text(0.55, -0.17, plbl, fontproperties=smj, fontsize=9.0, ha="center", va="center")

    fig.tight_layout(pad=0.25, w_pad=0.5)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q22(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q22: Transcription & translation schematic (DNA -> RNA -> amino acids ◆-▲-●-□)."""
    fig, ax = plt.subplots(figsize=(4.35, 1.85), dpi=DPI)
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 4.2)
    ax.axis("off")

    # 3 horizontal tracks: DNA (top), RNA (middle), Amino acid chain (bottom)
    # Left labels
    ax.text(1.15, 3.35, "DNA\n전사 가닥", fontproperties=jgt, fontsize=7.5, ha="center", va="center")
    ax.text(1.15, 2.05, "RNA", fontproperties=smj, fontsize=8.5, ha="center", va="center")
    ax.text(1.15, 0.72, "아미노산\n서열", fontproperties=jgt, fontsize=7.5, ha="center", va="center")

    xs = [3.1, 5.0, 6.9, 8.8]
    dna_triplets = ["TAC", "AAG", "㉠", "CCG"]
    aa_syms = ["◆", "▲", "●", "□"]

    # DNA backbone line + triplet boxes
    ax.plot([2.2, 9.8], [3.35, 3.35], color="#333333", lw=1.0, zorder=1)
    for x, txt in zip(xs, dna_triplets):
        fc = "#e5e5e5" if txt == "㉠" else "white"
        ax.add_patch(FancyBboxPatch((x - 0.65, 3.05), 1.30, 0.60, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    fc=fc, ec="#111111", lw=0.85, zorder=2))
        ax.text(x, 3.35, txt, fontproperties=bat if txt == "㉠" else smj, fontsize=8.4, ha="center", va="center", zorder=3)

    # Transcription arrow
    ax.annotate("", xy=(5.95, 2.40), xytext=(5.95, 2.95),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.0, mutation_scale=10))
    ax.text(6.65, 2.68, "(전사)", fontproperties=jgt, fontsize=7.2, ha="left", va="center")

    # RNA backbone + 4 codon slots
    ax.plot([2.2, 9.8], [2.05, 2.05], color="#333333", lw=1.0, zorder=1)
    for x in xs:
        ax.add_patch(FancyBboxPatch((x - 0.65, 1.78), 1.30, 0.54, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    fc="#f7f7f7", ec="#555555", lw=0.75, ls="--", zorder=2))
        ax.text(x, 2.05, "코돈", fontproperties=jgt, fontsize=6.8, color="#555555", ha="center", va="center", zorder=3)

    # Translation arrow
    ax.annotate("", xy=(5.95, 1.10), xytext=(5.95, 1.68),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.0, mutation_scale=10))
    ax.text(6.65, 1.40, "(번역)", fontproperties=jgt, fontsize=7.2, ha="left", va="center")

    # Amino acid chain
    ax.plot([3.1, 8.8], [0.72, 0.72], color="#111111", lw=1.0, zorder=1)
    for x, sym in zip(xs, aa_syms):
        ax.add_patch(Circle((x, 0.72), 0.34, fc="white", ec="#111111", lw=0.9, zorder=2))
        ax.text(x, 0.72, sym, fontproperties=bat, fontsize=9.5, ha="center", va="center", zorder=3)

    fig.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q23(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q23: Top-down plate map with plates A, B, C, D and boundaries ㉠, ㉡, ㉢."""
    fig, ax = plt.subplots(figsize=(4.2, 2.05), dpi=DPI)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4.8)
    ax.axis("off")

    # Map frame
    ax.add_patch(Rectangle((0.4, 0.45), 9.2, 3.65, fc="#f8f8f8", ec="#111111", lw=1.0))

    # Vertical plate boundaries at x=2.7, 5.0, 7.3
    bx = [2.7, 5.0, 7.3]
    b_lbls = ["㉠", "㉡", "㉢"]
    for x, lbl in zip(bx, b_lbls):
        ax.plot([x, x], [0.45, 4.10], color="#111111", lw=1.35)
        ax.text(x, 4.35, lbl, fontproperties=bat, fontsize=9.5, ha="center", va="center")

    # Plate labels and velocity arrows (eastward: B longest, A medium, C shortest, D hidden)
    plates = [
        (1.55, "판 A", 1.15),
        (3.85, "판 B", 1.65),
        (6.15, "판 C", 0.70),
        (8.45, "판 D", None),
    ]
    for cx, plbl, alen in plates:
        ax.text(cx, 3.55, plbl, fontproperties=jgt, fontsize=8.5, ha="center", va="center")
        if alen is not None:
            ax.annotate("", xy=(cx + alen / 2, 1.95), xytext=(cx - alen / 2, 1.95),
                        arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.4, mutation_scale=12))
        else:
            ax.add_patch(Rectangle((cx - 0.75, 1.55), 1.50, 0.80, fc="#d8d8d8", ec="#555555", lw=0.75, hatch="///"))
            ax.text(cx, 1.95, "?", fontproperties=smj, fontsize=10.5, ha="center", va="center",
                    bbox=dict(boxstyle="square,pad=0.08", fc="white", ec="none"))

    # North arrow at top-left inside frame
    ax.annotate("", xy=(0.75, 3.92), xytext=(0.75, 3.35),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.95, mutation_scale=9))
    ax.text(0.75, 3.20, "북", fontproperties=jgt, fontsize=7.2, ha="center", va="top")

    fig.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    jgt, smj, bat = setup_fonts()
    jobs = [
        ("q10.png", build_q10),
        ("q12.png", build_q12),
        ("q13.png", build_q13),
        ("q15.png", build_q15),
        ("q18.png", build_q18),
        ("q22.png", build_q22),
        ("q23.png", build_q23),
    ]
    for fname, fn in jobs:
        out = OUT_DIR / fname
        fn(out, jgt, smj, bat)
        print(f"[OK] {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
