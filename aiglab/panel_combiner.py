"""KICE Phase 2 PanelCombiner & Figure Slot Resolver.

Combines multi-panel sub-figures (e.g., (가)/(나)/(다)) into a single high-DPI
grayscale-friendly PNG matching official KICE figure layout rules, and provides
deterministic figure file lookup for render_kice_pdf_py.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

DEFAULT_FONT_PATH = Path(__file__).resolve().parent / "kice_render_assets" / "fonts" / "hft_ttf" / "SMJ.ttf"
SUPPORTED_IMAGE_EXTS = (".png", ".jpg", ".jpeg")


def resolve_figure_path(
    figures_dir: Path | None,
    qnum: int | None = None,
    item_id: str | None = None,
) -> Path | None:
    """Resolve a rendered figure image for a question inside figures_dir.

    Lookup priority:
      1. {item_id}.{ext}
      2. q{qnum:02d}.{ext} / Q{qnum:02d}.{ext}
      3. q{qnum}.{ext} / Q{qnum}.{ext}
    Returns None if no matching file exists (triggering placeholder box fallback).
    """
    if not figures_dir:
        return None
    base_dir = Path(figures_dir)
    if not base_dir.is_dir():
        return None

    stems: list[str] = []
    if item_id:
        stems.append(str(item_id).strip())
    if qnum is not None and int(qnum) > 0:
        qn = int(qnum)
        stems.extend([f"q{qn:02d}", f"Q{qn:02d}", f"q{qn}", f"Q{qn}"])

    for stem in stems:
        for ext in SUPPORTED_IMAGE_EXTS:
            cand = base_dir / f"{stem}{ext}"
            if cand.is_file():
                return cand
    return None


def _load_label_font(font_path: Path | None, size_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in (font_path, DEFAULT_FONT_PATH):
        if p and Path(p).is_file():
            try:
                return ImageFont.truetype(str(p), size=size_px)
            except OSError:
                continue
    return ImageFont.load_default()


class PanelCombiner:
    """Combine multiple sub-panel images into a single KICE-style composite PNG."""

    def __init__(
        self,
        font_path: Path | None = None,
        bg_color: tuple[int, int, int] = (255, 255, 255),
        fg_color: tuple[int, int, int] = (0, 0, 0),
        dpi: int = 300,
    ) -> None:
        self.font_path = Path(font_path) if font_path else DEFAULT_FONT_PATH
        self.bg_color = bg_color
        self.fg_color = fg_color
        self.dpi = dpi

    def combine(
        self,
        panels: Sequence[Path | str | Image.Image],
        output_path: Path | str,
        labels: Iterable[str] | None = None,
        orientation: str = "horizontal",
        gap_px: int = 48,
        pad_px: int = 24,
        label_pad_top_px: int = 16,
        label_font_px: int = 44,
        align_cross: str = "center",
    ) -> Path:
        """Merge panels horizontally or vertically with optional bottom KICE labels.

        Parameters
        ----------
        panels : sequence of Path | str | PIL.Image
            Sub-panel images in display order.
        output_path : Path | str
            Destination PNG path.
        labels : iterable of str, optional
            Labels drawn centered beneath each panel (e.g. ["(가)", "(나)"]).
        orientation : {"horizontal", "vertical"}
            Layout direction.
        """
        if not panels:
            raise ValueError("PanelCombiner.combine() requires at least one panel.")
        if orientation not in ("horizontal", "vertical"):
            raise ValueError(f"Unsupported orientation: {orientation!r}")

        loaded: list[Image.Image] = []
        for p in panels:
            if isinstance(p, Image.Image):
                loaded.append(p.convert("RGBA"))
            else:
                with Image.open(Path(p)) as im:
                    loaded.append(im.convert("RGBA"))

        label_list = list(labels) if labels is not None else []
        if label_list and len(label_list) != len(loaded):
            raise ValueError(
                f"labels count ({len(label_list)}) must match panels count ({len(loaded)})."
            )

        font = _load_label_font(self.font_path, label_font_px) if label_list else None
        dummy_draw = ImageDraw.Draw(Image.new("RGB", (10, 10), self.bg_color))
        label_heights: list[int] = []
        label_widths: list[int] = []
        if label_list and font is not None:
            for txt in label_list:
                bbox = dummy_draw.textbbox((0, 0), txt, font=font)
                label_widths.append(bbox[2] - bbox[0])
                label_heights.append(bbox[3] - bbox[1])
            label_band = label_pad_top_px + max(label_heights) + 6
        else:
            label_band = 0

        if orientation == "horizontal":
            max_h = max(im.height for im in loaded)
            slot_ws = [
                max(im.width, (label_widths[i] if label_widths else 0))
                for i, im in enumerate(loaded)
            ]
            total_w = pad_px * 2 + sum(slot_ws) + gap_px * (len(loaded) - 1)
            total_h = pad_px * 2 + max_h + label_band
        else:
            max_w = max(
                max(im.width, (label_widths[i] if label_widths else 0))
                for i, im in enumerate(loaded)
            )
            total_w = pad_px * 2 + max_w
            total_h = (
                pad_px * 2
                + sum(im.height + label_band for im in loaded)
                + gap_px * (len(loaded) - 1)
            )

        canvas = Image.new("RGB", (total_w, total_h), self.bg_color)
        draw = ImageDraw.Draw(canvas)

        if orientation == "horizontal":
            cur_x = pad_px
            for i, im in enumerate(loaded):
                sw = slot_ws[i]
                px = cur_x + (sw - im.width) // 2
                if align_cross == "top":
                    py = pad_px
                elif align_cross == "bottom":
                    py = pad_px + (max_h - im.height)
                else:
                    py = pad_px + (max_h - im.height) // 2
                canvas.paste(im, (px, py), mask=im)

                if label_list and font is not None:
                    txt = label_list[i]
                    bbox = draw.textbbox((0, 0), txt, font=font)
                    tw = bbox[2] - bbox[0]
                    lx = cur_x + (sw - tw) // 2 - bbox[0]
                    ly = pad_px + max_h + label_pad_top_px - bbox[1]
                    draw.text((lx, ly), txt, fill=self.fg_color, font=font)

                cur_x += sw + gap_px
        else:
            cur_y = pad_px
            for i, im in enumerate(loaded):
                px = pad_px + (max_w - im.width) // 2
                py = cur_y
                canvas.paste(im, (px, py), mask=im)
                cur_y += im.height

                if label_list and font is not None:
                    txt = label_list[i]
                    bbox = draw.textbbox((0, 0), txt, font=font)
                    tw = bbox[2] - bbox[0]
                    lx = pad_px + (max_w - tw) // 2 - bbox[0]
                    ly = cur_y + label_pad_top_px - bbox[1]
                    draw.text((lx, ly), txt, fill=self.fg_color, font=font)
                    cur_y += label_band

                cur_y += gap_px

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out, format="PNG", dpi=(self.dpi, self.dpi))
        return out
