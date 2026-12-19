"""KICE Phase 2 Engine 2 (Part 1): Vector Schematic Diagrams (Q01, Q02, Q03, Q04, Q06, Q07, Q09).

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
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle, FancyArrowPatch

from kice_mpl_font import setup_kice_fonts

OUT_DIR = Path(__file__).resolve().parents[1] / "figures_exam01"
DPI = 450


def setup_fonts() -> tuple[fm.FontProperties, fm.FontProperties, fm.FontProperties]:
    return setup_kice_fonts()


def _draw_si_lattice(ax: plt.Axes, doped: bool, jgt: fm.FontProperties, smj: fm.FontProperties) -> None:
    ax.set_xlim(-0.55, 2.55)
    ax.set_ylim(-0.65, 2.55)
    ax.set_aspect("equal")
    ax.axis("off")

    # 3x3 lattice of Si atoms; center (1,1) is P when doped
    r_atom = 0.20
    # Draw covalent bond electron pairs between neighbors
    for ix in range(3):
        for iy in range(3):
            if ix < 2:
                mx, my = ix + 0.5, iy
                ax.plot([ix + r_atom, ix + 1 - r_atom], [iy, iy], color="#999999", lw=0.65, zorder=1)
                ax.add_patch(Circle((mx, my + 0.055), 0.036, fc="#111111", ec="#111111", zorder=4))
                ax.add_patch(Circle((mx, my - 0.055), 0.036, fc="#111111", ec="#111111", zorder=4))
            if iy < 2:
                mx, my = ix, iy + 0.5
                ax.plot([ix, ix], [iy + r_atom, iy + 1 - r_atom], color="#999999", lw=0.65, zorder=1)
                ax.add_patch(Circle((mx - 0.055, my), 0.036, fc="#111111", ec="#111111", zorder=4))
                ax.add_patch(Circle((mx + 0.055, my), 0.036, fc="#111111", ec="#111111", zorder=4))

    # Short stubs on outer edges
    for k in range(3):
        ax.plot([-0.38, -r_atom], [k, k], color="#bbbbbb", lw=0.6, ls="--")
        ax.plot([2 + r_atom, 2.38], [k, k], color="#bbbbbb", lw=0.6, ls="--")
        ax.plot([k, k], [-0.38, -r_atom], color="#bbbbbb", lw=0.6, ls="--")
        ax.plot([k, k], [2 + r_atom, 2.38], color="#bbbbbb", lw=0.6, ls="--")

    # Atoms
    for ix in range(3):
        for iy in range(3):
            is_p = doped and ix == 1 and iy == 1
            fc = "#d0d0d0" if is_p else "#f5f5f5"
            lw = 1.2 if is_p else 0.9
            ax.add_patch(Circle((ix, iy), r_atom, fc=fc, ec="#111111", lw=lw, zorder=5))
            ax.text(ix, iy, "P" if is_p else "Si", fontproperties=smj, fontsize=8.8,
                    ha="center", va="center", zorder=6)

    if doped:
        # Extra free electron near P(1,1)
        ex, ey = 1.32, 1.32
        ax.add_patch(Circle((ex, ey), 0.048, fc="white", ec="#111111", lw=1.1, zorder=7))
        ax.text(ex, ey, "-", fontproperties=smj, fontsize=7.5, ha="center", va="center", zorder=8)
        ax.annotate(
            "여분의 전자", xy=(ex + 0.04, ey + 0.04), xytext=(1.95, 1.62),
            fontproperties=jgt, fontsize=7.2, ha="center", va="bottom",
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="#777777", lw=0.5),
            arrowprops=dict(arrowstyle="->", ls="--", color="#111111", lw=0.75),
            zorder=9,
        )

    ax.text(1.0, -0.58, "(나)" if doped else "(가)", fontproperties=smj, fontsize=9.2, ha="center", va="center")


def build_q01(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(4.3, 2.15), dpi=DPI)
    _draw_si_lattice(ax1, False, jgt, smj)
    _draw_si_lattice(ax2, True, jgt, smj)
    fig.tight_layout(pad=0.35, w_pad=0.6)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q02(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q02: Ecosystem abiotic <-> biotic interaction boxes with ㉠, ㉡ arrows."""
    fig, ax = plt.subplots(figsize=(4.2, 1.45), dpi=DPI)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3.3)
    ax.axis("off")

    # Left box
    b1 = FancyBboxPatch((0.3, 0.55), 3.65, 2.2, boxstyle="round,pad=0.08,rounding_size=0.16",
                        fc="#f6f6f6", ec="#111111", lw=1.0)
    b2 = FancyBboxPatch((6.05, 0.55), 3.65, 2.2, boxstyle="round,pad=0.08,rounding_size=0.16",
                        fc="#f6f6f6", ec="#111111", lw=1.0)
    ax.add_patch(b1)
    ax.add_patch(b2)

    ax.text(2.125, 1.98, "비생물 요소", fontproperties=jgt, fontsize=9.2, ha="center", va="center")
    ax.text(2.125, 1.25, "(빛, 온도, 물, 공기,\n토양 등)", fontproperties=jgt, fontsize=7.6, ha="center", va="center")

    ax.text(7.875, 1.98, "생물 요소", fontproperties=jgt, fontsize=9.2, ha="center", va="center")
    ax.text(7.875, 1.25, "(생산자, 소비자,\n분해자)", fontproperties=jgt, fontsize=7.6, ha="center", va="center")

    # Top arrow: left -> right (㉠)
    ax.annotate("", xy=(5.95, 2.02), xytext=(4.05, 2.02),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.1, mutation_scale=12))
    ax.text(5.0, 2.38, "㉠", fontproperties=bat, fontsize=10.0, ha="center", va="center")

    # Bottom arrow: right -> left (㉡)
    ax.annotate("", xy=(4.05, 1.22), xytext=(5.95, 1.22),
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.1, mutation_scale=12))
    ax.text(5.0, 0.82, "㉡", fontproperties=bat, fontsize=10.0, ha="center", va="center")

    fig.tight_layout(pad=0.25)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q03(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q03: Handheld weather/PM meter LCD screen with 2x2 info cards."""
    fig, ax = plt.subplots(figsize=(4.2, 2.05), dpi=DPI)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4.9)
    ax.axis("off")

    # Outer device frame
    outer = FancyBboxPatch((0.25, 0.2), 9.5, 4.5, boxstyle="round,pad=0.05,rounding_size=0.35",
                           fc="#e8e8e8", ec="#111111", lw=1.2)
    screen = FancyBboxPatch((0.55, 0.45), 8.9, 3.85, boxstyle="round,pad=0.04,rounding_size=0.20",
                            fc="white", ec="#333333", lw=0.85)
    ax.add_patch(outer)
    ax.add_patch(screen)
    ax.text(5.0, 4.48, "휴대용 기상 · 미세먼지 측정기", fontproperties=jgt, fontsize=7.6, ha="center", va="center")

    cards = [
        (0.80, 2.45, "㉠ 기온 (온도)", "20 °C"),
        (5.15, 2.45, "㉡ 풍속 (속력)", "4 m/s"),
        (0.80, 0.70, "㉢ 초미세먼지 입자 지름 기준 (길이)", "2.5 μm 이하"),
        (5.15, 0.70, "㉣ 초미세먼지 농도 (단위 부피당 질량)", "15 μg/m³"),
    ]
    for cx, cy, title, val in cards:
        box = FancyBboxPatch((cx, cy), 4.05, 1.55, boxstyle="round,pad=0.04,rounding_size=0.14",
                             fc="#f9f9f9", ec="#555555", lw=0.75)
        ax.add_patch(box)
        ax.text(cx + 2.025, cy + 1.12, title, fontproperties=jgt, fontsize=6.6, ha="center", va="center")
        ax.plot([cx + 0.25, cx + 3.8], [cy + 0.80, cy + 0.80], color="#cccccc", lw=0.55)
        ax.text(cx + 2.025, cy + 0.40, val, fontproperties=jgt, fontsize=9.8, ha="center", va="center")

    fig.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q04(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q04: Sun schematic with core (~15M K, 4H -> He + energy) and surface (~6,000 K) radiating light."""
    fig, ax = plt.subplots(figsize=(4.1, 2.15), dpi=DPI)
    ax.set_xlim(-3.2, 3.6)
    ax.set_ylim(-1.85, 1.85)
    ax.set_aspect("equal")
    ax.axis("off")

    # Outer sun sphere
    ax.add_patch(Circle((0, 0), 1.38, fc="#e2e2e2", ec="#111111", lw=1.1, zorder=1))
    # Bright inner core
    ax.add_patch(Circle((0, 0), 0.72, fc="white", ec="#333333", lw=0.9, ls="--", zorder=2))

    # Core fusion mini-diagram
    ax.text(0, 0.36, "중심부", fontproperties=jgt, fontsize=7.6, ha="center", va="center", zorder=4)
    ax.text(0, 0.14, "(약 1,500만 K)", fontproperties=jgt, fontsize=6.6, ha="center", va="center", zorder=4)
    ax.text(0, -0.20, "4H → He", fontproperties=bat, fontsize=7.8, ha="center", va="center", zorder=4)
    ax.text(0, -0.44, "+ 에너지 생성", fontproperties=jgt, fontsize=6.5, ha="center", va="center", zorder=4)

    # Surface callout
    ax.annotate(
        "표면\n(약 6,000 K)", xy=(-1.12, 0.80), xytext=(-2.45, 1.15),
        fontproperties=jgt, fontsize=7.6, ha="center", va="center",
        arrowprops=dict(arrowstyle="->", color="#111111", lw=0.8),
    )

    # Outward light energy rays
    for ang_deg in (-35, 0, 35, 155, 205):
        ang = math.radians(ang_deg)
        x0, y0 = 1.44 * math.cos(ang), 1.44 * math.sin(ang)
        x1, y1 = 2.12 * math.cos(ang), 2.12 * math.sin(ang)
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                    arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.9, mutation_scale=9))

    ax.text(2.85, 0.0, "빛에너지\n방출", fontproperties=jgt, fontsize=7.8, ha="center", va="center")

    fig.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def _draw_tetrahedron(ax: plt.Axes, cx: float, cy: float, r: float = 0.28, angle_deg: float = 90.0) -> None:
    """Draw a top-view silicate tetrahedron (triangle + 3 corner O + 1 center Si/O)."""
    angles = [math.radians(angle_deg + 120 * k) for k in range(3)]
    pts = [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angles]
    ax.add_patch(Polygon(pts, closed=True, fc="#e4e4e4", ec="#111111", lw=0.8, zorder=2))
    for px, py in pts:
        ax.plot([cx, px], [cy, py], color="#555555", lw=0.55, zorder=3)
        ax.add_patch(Circle((px, py), r * 0.24, fc="white", ec="#111111", lw=0.7, zorder=4))
    ax.add_patch(Circle((cx, cy), r * 0.22, fc="#333333", ec="#111111", lw=0.6, zorder=5))


def build_q06(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q06: Three silicate structures (가) independent, (나) sheet (hex rings), (다) 3D framework."""
    fig, axes = plt.subplots(1, 3, figsize=(4.35, 1.85), dpi=DPI)
    for ax in axes:
        ax.set_xlim(-1.25, 1.25)
        ax.set_ylim(-1.35, 1.15)
        ax.set_aspect("equal")
        ax.axis("off")

    # (가) Independent tetrahedra (olivine)
    for cx, cy, ang in [(-0.55, 0.45, 90), (0.50, 0.50, 30), (-0.45, -0.45, 210), (0.55, -0.40, 150)]:
        _draw_tetrahedron(axes[0], cx, cy, r=0.28, angle_deg=ang)
    axes[0].text(0, -1.18, "(가)", fontproperties=smj, fontsize=9.0, ha="center", va="center")

    # (나) Sheet structure (hexagonal ring of corner-sharing tetrahedra)
    r = 0.26
    ring_r = 0.56
    for k in range(6):
        a = math.radians(60 * k)
        cx, cy = ring_r * math.cos(a), ring_r * math.sin(a)
        ang = 60 * k if k % 2 == 0 else 60 * k + 60
        _draw_tetrahedron(axes[1], cx, cy, r=r, angle_deg=ang)
    # Connect shared corners around ring
    ring_pts = [(ring_r * math.cos(math.radians(60 * k + 30)), ring_r * math.sin(math.radians(60 * k + 30))) for k in range(6)]
    for k in range(6):
        x1, y1 = ring_pts[k]
        x2, y2 = ring_pts[(k + 1) % 6]
        axes[1].plot([x1, x2], [y1, y2], color="#222222", lw=0.6, ls=":", zorder=1)
    axes[1].text(0, -1.18, "(나)", fontproperties=smj, fontsize=9.0, ha="center", va="center")

    # (다) 3D Framework (interconnected 3D network of tetrahedra)
    nodes = [
        (0.0, 0.0, 90), (-0.62, 0.48, 30), (0.62, 0.48, 150),
        (-0.62, -0.45, 210), (0.62, -0.45, 330), (0.0, 0.72, 270), (0.0, -0.68, 90),
    ]
    edges = [(0, 1), (0, 2), (0, 3), (0, 4), (1, 5), (2, 5), (3, 6), (4, 6), (1, 3), (2, 4)]
    for i, j in edges:
        axes[2].plot([nodes[i][0], nodes[j][0]], [nodes[i][1], nodes[j][1]], color="#444444", lw=0.95, zorder=1)
    for cx, cy, ang in nodes:
        _draw_tetrahedron(axes[2], cx, cy, r=0.22, angle_deg=ang)
    axes[2].text(0, -1.18, "(다)", fontproperties=smj, fontsize=9.0, ha="center", va="center")

    fig.tight_layout(pad=0.25, w_pad=0.3)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def _draw_shell_electrons(ax: plt.Axes, cx: float, cy: float, r: float, angles_deg: list[float]) -> None:
    ax.add_patch(Circle((cx, cy), r, fc="none", ec="#444444", lw=0.7, zorder=1))
    for ad in angles_deg:
        a = math.radians(ad)
        ax.add_patch(Circle((cx + r * math.cos(a), cy + r * math.sin(a)), 0.042, fc="#111111", ec="#111111", zorder=4))


def build_q07(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q07: 2D shell models (가) O2, (나) H2O, (다) NaCl."""
    fig, axes = plt.subplots(1, 3, figsize=(4.4, 1.85), dpi=DPI)
    for ax in axes:
        ax.set_xlim(-1.45, 1.45)
        ax.set_ylim(-1.25, 1.05)
        ax.set_aspect("equal")
        ax.axis("off")

    # (가) O2: two overlapping 2-shell atoms sharing 2 pairs (4 electrons)
    ax = axes[0]
    for cx in (-0.48, 0.48):
        ax.add_patch(Circle((cx, 0), 0.14, fc="#d9d9d9", ec="#111111", lw=0.8, zorder=3))
        ax.text(cx, 0, "+", fontproperties=smj, fontsize=7.5, ha="center", va="center", zorder=4)
        _draw_shell_electrons(ax, cx, 0, 0.34, [90, 270])
        ax.add_patch(Circle((cx, 0), 0.68, fc="none", ec="#444444", lw=0.7, zorder=1))
    # 4 unshared electrons on each O + 4 shared in middle
    for ad in (120, 155, 205, 240):
        a = math.radians(ad)
        ax.add_patch(Circle((-0.48 + 0.68 * math.cos(a), 0.68 * math.sin(a)), 0.042, fc="#111111", zorder=4))
    for ad in (60, 25, -25, -60):
        a = math.radians(ad)
        ax.add_patch(Circle((0.48 + 0.68 * math.cos(a), 0.68 * math.sin(a)), 0.042, fc="#111111", zorder=4))
    for ey in (-0.28, -0.10, 0.10, 0.28):
        ax.add_patch(Circle((0.0, ey), 0.042, fc="#111111", zorder=5))
    ax.text(0, -1.06, "(가)", fontproperties=smj, fontsize=9.0, ha="center", va="center")

    # (나) H2O: central O (2 shells) + 2 H (1 shell), each sharing 1 pair
    ax = axes[1]
    ax.add_patch(Circle((0, 0.05), 0.14, fc="#d9d9d9", ec="#111111", lw=0.8, zorder=3))
    ax.text(0, 0.05, "+", fontproperties=smj, fontsize=7.5, ha="center", va="center", zorder=4)
    _draw_shell_electrons(ax, 0, 0.05, 0.32, [90, 270])
    ax.add_patch(Circle((0, 0.05), 0.64, fc="none", ec="#444444", lw=0.7, zorder=1))
    # 4 unshared electrons on top/bottom of O
    for ad in (70, 110, 250, 290):
        a = math.radians(ad)
        ax.add_patch(Circle((0.64 * math.cos(a), 0.05 + 0.64 * math.sin(a)), 0.042, fc="#111111", zorder=4))
    # Two H atoms at left & right
    for sx in (-1, 1):
        hx, hy = sx * 0.82, 0.05
        ax.add_patch(Circle((hx, hy), 0.10, fc="#ededed", ec="#111111", lw=0.75, zorder=3))
        ax.text(hx, hy, "+", fontproperties=smj, fontsize=6.5, ha="center", va="center", zorder=4)
        ax.add_patch(Circle((hx, hy), 0.34, fc="none", ec="#444444", lw=0.7, zorder=1))
        ax.add_patch(Circle((sx * 0.56, hy + 0.09), 0.042, fc="#111111", zorder=5))
        ax.add_patch(Circle((sx * 0.56, hy - 0.09), 0.042, fc="#111111", zorder=5))
    ax.text(0, -1.06, "(나)", fontproperties=smj, fontsize=9.0, ha="center", va="center")

    # (다) Na+ (2, 8) and Cl- (2, 8, 8) side by side with brackets and 1+ / 1-
    ax = axes[2]
    # Na+ on left
    nx = -0.68
    ax.add_patch(Circle((nx, 0), 0.13, fc="#d9d9d9", ec="#111111", lw=0.8, zorder=3))
    ax.text(nx, 0, "+", fontproperties=smj, fontsize=7.0, ha="center", va="center", zorder=4)
    _draw_shell_electrons(ax, nx, 0, 0.28, [90, 270])
    _draw_shell_electrons(ax, nx, 0, 0.46, [k * 45 for k in range(8)])
    ax.text(nx + 0.42, 0.54, "1+", fontproperties=smj, fontsize=7.2, ha="left", va="bottom")

    # Cl- on right
    cx = 0.55
    ax.add_patch(Circle((cx, 0), 0.13, fc="#d9d9d9", ec="#111111", lw=0.8, zorder=3))
    ax.text(cx, 0, "+", fontproperties=smj, fontsize=7.0, ha="center", va="center", zorder=4)
    _draw_shell_electrons(ax, cx, 0, 0.24, [90, 270])
    _draw_shell_electrons(ax, cx, 0, 0.42, [k * 45 for k in range(8)])
    _draw_shell_electrons(ax, cx, 0, 0.60, [k * 45 for k in range(8)])
    ax.text(cx + 0.56, 0.58, "1-", fontproperties=smj, fontsize=7.2, ha="left", va="bottom")

    ax.text(0, -1.06, "(다)", fontproperties=smj, fontsize=9.0, ha="center", va="center")

    fig.tight_layout(pad=0.2, w_pad=0.25)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def build_q09(out_path: Path, jgt: fm.FontProperties, smj: fm.FontProperties, bat: fm.FontProperties) -> None:
    """Q09: Two litmus strips on glass slides with electrodes A (left) and B (right)."""
    fig, ax = plt.subplots(figsize=(4.2, 2.0), dpi=DPI)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4.7)
    ax.axis("off")

    strips = [
        (2.85, "푸른색 리트머스 종이 (X 적신 실)", "left", "붉은색 띠 이동"),
        (0.75, "붉은색 리트머스 종이 (Y 적신 실)", "right", "푸른색 띠 이동"),
    ]
    for y0, title, direction, move_txt in strips:
        # Glass plate
        ax.add_patch(Rectangle((1.2, y0), 7.6, 1.25, fc="#f8f8f8", ec="#555555", lw=0.8))
        # Litmus strip
        strip_fc = "#e2e2e2" if direction == "left" else "#ededed"
        ax.add_patch(Rectangle((1.8, y0 + 0.30), 6.4, 0.65, fc=strip_fc, ec="#111111", lw=0.8))
        # Color migration band
        if direction == "left":
            ax.add_patch(Rectangle((3.2, y0 + 0.31), 1.8, 0.63, fc="#9e9e9e", ec="none", alpha=0.85))
            ax.annotate("", xy=(3.05, y0 + 0.625), xytext=(4.85, y0 + 0.625),
                        arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.95, mutation_scale=10))
            ax.text(3.95, y0 + 0.12, move_txt, fontproperties=jgt, fontsize=6.6, ha="center", va="center")
        else:
            ax.add_patch(Rectangle((5.0, y0 + 0.31), 1.8, 0.63, fc="#787878", ec="none", alpha=0.85))
            ax.annotate("", xy=(6.95, y0 + 0.625), xytext=(5.15, y0 + 0.625),
                        arrowprops=dict(arrowstyle="-|>", color="#111111", lw=0.95, mutation_scale=10))
            ax.text(6.05, y0 + 0.12, move_txt, fontproperties=jgt, fontsize=6.6, ha="center", va="center")

        # Thread at center
        ax.plot([5.0, 5.0], [y0 + 0.25, y0 + 1.00], color="#111111", lw=1.6)
        # Alligator clips (left = A, right = B)
        ax.add_patch(Rectangle((1.35, y0 + 0.45), 0.55, 0.35, fc="#555555", ec="#111111", lw=0.7))
        ax.add_patch(Rectangle((8.10, y0 + 0.45), 0.55, 0.35, fc="#555555", ec="#111111", lw=0.7))
        ax.plot([0.85, 1.35], [y0 + 0.625, y0 + 0.625], color="#111111", lw=0.9)
        ax.plot([8.65, 9.15], [y0 + 0.625, y0 + 0.625], color="#111111", lw=0.9)

        ax.text(5.0, y0 + 1.42, title, fontproperties=jgt, fontsize=7.6, ha="center", va="center")

    # Electrode labels A and B
    ax.plot([0.85, 0.85], [1.375, 3.475], color="#111111", lw=0.9)
    ax.plot([9.15, 9.15], [1.375, 3.475], color="#111111", lw=0.9)
    ax.text(0.45, 2.42, "전극\nA", fontproperties=jgt, fontsize=8.0, ha="center", va="center")
    ax.text(9.55, 2.42, "전극\nB", fontproperties=jgt, fontsize=8.0, ha="center", va="center")

    fig.tight_layout(pad=0.2)
    fig.savefig(out_path, dpi=DPI, facecolor="white")
    plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    jgt, smj, bat = setup_fonts()
    jobs = [
        ("q01.png", build_q01),
        ("q02.png", build_q02),
        ("q03.png", build_q03),
        ("q04.png", build_q04),
        ("q06.png", build_q06),
        ("q07.png", build_q07),
        ("q09.png", build_q09),
    ]
    for fname, fn in jobs:
        out = OUT_DIR / fname
        fn(out, jgt, smj, bat)
        print(f"[OK] {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
