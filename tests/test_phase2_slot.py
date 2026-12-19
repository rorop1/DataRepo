"""Tests for Phase 2 Step 1: PanelCombiner + render_kice_pdf_py figure slot & fallback."""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw

AIGLAB_DIR = Path(__file__).resolve().parents[1] / "aiglab"
EXAM_JSON = AIGLAB_DIR / "exams" / "exam01" / "exam_25q_6pages_final_exam01.json"

if str(AIGLAB_DIR) not in sys.path:
    sys.path.insert(0, str(AIGLAB_DIR))

from panel_combiner import PanelCombiner, resolve_figure_path
from render_kice_pdf_py import render_exam_pdf


def _make_panel(color: tuple[int, int, int], size: tuple[int, int] = (320, 220)) -> Image.Image:
    im = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.rectangle((10, 10, size[0] - 10, size[1] - 10), outline=color, width=4)
    return im


def test_resolve_figure_path_priority(tmp_path: Path) -> None:
    assert resolve_figure_path(tmp_path, qnum=1, item_id="abc-01") is None
    q_file = tmp_path / "q01.png"
    q_file.write_bytes(b"fake")
    assert resolve_figure_path(tmp_path, qnum=1, item_id="abc-01") == q_file
    id_file = tmp_path / "abc-01.png"
    id_file.write_bytes(b"fake2")
    assert resolve_figure_path(tmp_path, qnum=1, item_id="abc-01") == id_file


def test_panel_combiner_horizontal(tmp_path: Path) -> None:
    p1 = _make_panel((30, 30, 30), (300, 200))
    p2 = _make_panel((80, 80, 80), (360, 240))
    out = tmp_path / "combined.png"
    combiner = PanelCombiner()
    res = combiner.combine([p1, p2], out, labels=["(가)", "(나)"], orientation="horizontal")
    assert res.is_file()
    with Image.open(res) as merged:
        assert merged.width > 300 + 360
        assert merged.height > 240


def test_render_fallback_and_embed_slot(tmp_path: Path) -> None:
    # 1) Empty figures dir -> all 24 placeholder boxes preserved
    empty_dir = tmp_path / "empty_figs"
    empty_dir.mkdir()
    pdf_fb = tmp_path / "fallback.pdf"
    render_exam_pdf(EXAM_JSON, pdf_fb, figures_dir=empty_dir)
    doc_fb = pymupdf.open(pdf_fb)
    assert len(doc_fb) == 6
    ph_count_fb = sum(page.get_text().count("PLACEHOLDER BOX") for page in doc_fb)
    img_count_fb = sum(len(page.get_images(full=True)) for page in doc_fb)
    doc_fb.close()
    assert ph_count_fb == 24
    assert img_count_fb == 0

    # 2) One mock figure for Q01 -> 1 embedded image + 23 placeholders
    figs_dir = tmp_path / "figs"
    figs_dir.mkdir()
    PanelCombiner().combine(
        [_make_panel((0, 0, 0), (360, 200)), _make_panel((60, 60, 60), (360, 200))],
        figs_dir / "q01.png",
        labels=["(가)", "(나)"],
    )
    pdf_emb = tmp_path / "embedded.pdf"
    render_exam_pdf(EXAM_JSON, pdf_emb, figures_dir=figs_dir)
    doc_emb = pymupdf.open(pdf_emb)
    assert len(doc_emb) == 6
    ph_count_emb = sum(page.get_text().count("PLACEHOLDER BOX") for page in doc_emb)
    img_count_emb = sum(len(page.get_images(full=True)) for page in doc_emb)
    doc_emb.close()
    assert ph_count_emb == 23
    assert img_count_emb == 1
