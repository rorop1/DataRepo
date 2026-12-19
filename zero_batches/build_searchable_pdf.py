import argparse
import glob
import json
import os
import re
import time
import cv2
import numpy as np
import pymupdf

DPI = 150
SCALE = DPI / 72.0


def find_korean_font():
    windir = os.environ.get("WINDIR", "")
    candidates = [
        os.path.join(windir, "Fonts", "malgun.ttf"),
        os.path.join(windir, "Fonts", "NanumGothic.ttf"),
        os.path.join(windir, "Fonts", "gulim.ttc"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def get_page_ink_layers(page):
    """Render page once at 150 DPI and return gray, text_ink, h_lines, v_lines."""
    pix = page.get_pixmap(dpi=DPI, alpha=False)
    rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # Catch black AND colored ink (e.g., blue question numbers, blue square markers)
    min_ch = np.min(rgb, axis=2)
    raw_ink = (min_ch < 205).astype(np.uint8) * 255

    # Extract long thin horizontal & vertical lines (frames, table grids, rules)
    h_lines = cv2.morphologyEx(
        raw_ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (55, 1))
    )
    v_lines = cv2.morphologyEx(
        raw_ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 35))
    )
    h_mask = cv2.dilate(h_lines, np.ones((3, 1), np.uint8), iterations=1)
    v_mask = cv2.dilate(v_lines, np.ones((1, 3), np.uint8), iterations=1)
    text_ink = cv2.subtract(raw_ink, cv2.bitwise_or(h_mask, v_mask))
    return gray, text_ink, h_lines, v_lines


def px_rect_from_pt(rect, img_w, img_h):
    x0 = max(0, min(img_w - 1, int(round(rect.x0 * SCALE))))
    y0 = max(0, min(img_h - 1, int(round(rect.y0 * SCALE))))
    x1 = max(x0 + 1, min(img_w, int(round(rect.x1 * SCALE))))
    y1 = max(y0 + 1, min(img_h, int(round(rect.y1 * SCALE))))
    return x0, y0, x1, y1


def detect_visual_lines(text_ink, rect, min_h_px=6, merge_gap_px=2):
    """Detect visual text line bounding boxes (in PDF pt) inside rect."""
    img_h, img_w = text_ink.shape
    px0, py0, px1, py1 = px_rect_from_pt(rect, img_w, img_h)
    crop = text_ink[py0:py1, px0:px1]
    if crop.size == 0:
        return []

    row_counts = np.count_nonzero(crop, axis=1)
    active = row_counts >= 2

    bands = []
    in_band = False
    start = 0
    for i, val in enumerate(active):
        if val and not in_band:
            start = i
            in_band = True
        elif not val and in_band:
            bands.append([start, i])
            in_band = False
    if in_band:
        bands.append([start, len(active)])

    if not bands:
        return []

    merged = [bands[0]]
    for b in bands[1:]:
        if b[0] - merged[-1][1] <= merge_gap_px:
            merged[-1][1] = b[1]
        else:
            merged.append(b)

    lines = []
    for by0, by1 in merged:
        if by1 - by0 < min_h_px:
            continue
        sub = crop[by0:by1, :]
        col_counts = np.count_nonzero(sub, axis=0)
        cols = np.where(col_counts >= 1)[0]
        if len(cols) == 0:
            continue
        cx0, cx1 = int(cols[0]), int(cols[-1]) + 1
        if cx1 - cx0 < 3:
            continue
        ly0 = max(py0, py0 + by0 - 1) / SCALE
        ly1 = min(py1, py0 + by1 + 1) / SCALE
        lx0 = (px0 + cx0) / SCALE
        lx1 = (px0 + cx1) / SCALE
        lines.append(pymupdf.Rect(lx0, ly0, lx1, ly1))
    return lines


def detect_horizontal_segments(text_ink, line_rect, min_gap_px):
    """Split a single visual line horizontally into ink clusters separated by >= min_gap_px."""
    img_h, img_w = text_ink.shape
    px0, py0, px1, py1 = px_rect_from_pt(line_rect, img_w, img_h)
    crop = text_ink[py0:py1, px0:px1]
    if crop.size == 0:
        return []
    col_counts = np.count_nonzero(crop, axis=0)
    active = col_counts >= 1

    runs = []
    in_run = False
    start = 0
    for i, val in enumerate(active):
        if val and not in_run:
            start = i
            in_run = True
        elif not val and in_run:
            runs.append([start, i])
            in_run = False
    if in_run:
        runs.append([start, len(active)])
    if not runs:
        return []

    merged = [runs[0]]
    for r in runs[1:]:
        if r[0] - merged[-1][1] < min_gap_px:
            merged[-1][1] = r[1]
        else:
            merged.append(r)

    return [
        pymupdf.Rect((px0 + r[0]) / SCALE, line_rect.y0, (px0 + r[1]) / SCALE, line_rect.y1)
        for r in merged
    ]


def detect_tight_ink_box(text_ink, rect, inset_px=2):
    """Find tight bounding box of all ink inside rect (for header, q_num)."""
    img_h, img_w = text_ink.shape
    px0, py0, px1, py1 = px_rect_from_pt(rect, img_w, img_h)
    ix0 = min(px1 - 1, px0 + inset_px)
    iy0 = min(py1 - 1, py0 + inset_px)
    ix1 = max(ix0 + 1, px1 - inset_px)
    iy1 = max(iy0 + 1, py1 - inset_px)
    crop = text_ink[iy0:iy1, ix0:ix1]
    ys, xs = np.where(crop > 0)
    if len(xs) < 10:
        return rect
    x0 = (ix0 + int(xs.min())) / SCALE
    y0 = max(rect.y0, (iy0 + int(ys.min()) - 1) / SCALE)
    x1 = (ix0 + int(xs.max()) + 1) / SCALE
    y1 = min(rect.y1, (iy0 + int(ys.max()) + 2) / SCALE)
    return pymupdf.Rect(x0, y0, x1, y1)


def detect_grid_lines_1d(line_mask_crop, axis, min_span_ratio=0.78):
    """Find sorted center positions (in crop pixels) of grid lines along axis (0=horizontal, 1=vertical)."""
    h, w = line_mask_crop.shape
    if axis == 0:
        counts = np.count_nonzero(line_mask_crop, axis=1)
        thresh = w * min_span_ratio
    else:
        counts = np.count_nonzero(line_mask_crop, axis=0)
        thresh = h * min_span_ratio

    active = counts >= thresh
    centers = []
    in_run = False
    start = 0
    for i, val in enumerate(active):
        if val and not in_run:
            start = i
            in_run = True
        elif not val and in_run:
            centers.append((start + i) / 2.0)
            in_run = False
    if in_run:
        centers.append((start + len(active)) / 2.0)
    return centers


def split_text_by_weights(text, weights, font):
    """Split a single paragraph of text into len(weights) lines proportional to weights."""
    n = len(weights)
    if n <= 1:
        return [text]
    text = text.strip()
    if not text:
        return [""] * n

    total_w = sum(weights)
    if total_w <= 0:
        weights = [1.0] * n
        total_w = float(n)

    cum = [0.0]
    for ch in text:
        cum.append(cum[-1] + font.text_length(ch, fontsize=10.0))
    total_tw = cum[-1]
    if total_tw <= 0:
        return [text] + [""] * (n - 1)

    lines = []
    pos = 0
    cum_target_ratio = 0.0
    for i in range(n - 1):
        cum_target_ratio += weights[i] / total_w
        target_tw = cum_target_ratio * total_tw
        best_idx = min(len(text) - 1, pos + 1)
        best_diff = abs(cum[best_idx] - target_tw)
        for idx in range(pos + 1, len(text)):
            diff = abs(cum[idx] - target_tw)
            if diff < best_diff:
                best_diff = diff
                best_idx = idx

        space_candidates = [
            idx for idx in range(max(pos + 1, best_idx - 4), min(len(text), best_idx + 5))
            if text[idx] == " "
        ]
        if space_candidates:
            split_idx = min(space_candidates, key=lambda idx: abs(cum[idx] - target_tw))
            lines.append(text[pos:split_idx].strip())
            pos = split_idx + 1
        else:
            lines.append(text[pos:best_idx].strip())
            pos = best_idx

    lines.append(text[pos:].strip())
    return lines


def partition_lines_to_paras(paras, visual_lines, font):
    """Assign K visual_lines contiguously to P paragraphs (P <= K) via DP."""
    P = len(paras)
    K = len(visual_lines)
    if P == 1:
        return [visual_lines]
    if P == K:
        return [[vl] for vl in visual_lines]

    p_widths = [max(1.0, font.text_length(p, fontsize=10.0)) for p in paras]
    tot_p = sum(p_widths)
    p_fracs = [w / tot_p for w in p_widths]

    l_widths = [max(1.0, vl.width) for vl in visual_lines]
    tot_l = sum(l_widths)
    l_fracs = [w / tot_l for w in l_widths]

    pref = [0.0]
    for f in l_fracs:
        pref.append(pref[-1] + f)

    INF = 1e18
    dp = [[INF] * (K + 1) for _ in range(P + 1)]
    parent = [[0] * (K + 1) for _ in range(P + 1)]
    dp[0][0] = 0.0

    for i in range(1, P + 1):
        for j in range(i, K - (P - i) + 1):
            for prev in range(i - 1, j):
                group_frac = pref[j] - pref[prev]
                cost = (group_frac - p_fracs[i - 1]) ** 2
                if dp[i - 1][prev] + cost < dp[i][j]:
                    dp[i][j] = dp[i - 1][prev] + cost
                    parent[i][j] = prev

    groups = []
    cur = K
    for i in range(P, 0, -1):
        prev = parent[i][cur]
        groups.append(visual_lines[prev:cur])
        cur = prev
    groups.reverse()
    return groups


def place_line_in_rect(page, font, text, rect, max_sx=4.0, min_sx=0.25):
    """Place single line of invisible OCR text to fit rect exactly."""
    text = text.strip()
    if not text:
        return
    h = max(4.0, rect.height)
    w = max(4.0, rect.width)
    fs = h / (font.ascender - font.descender)
    fs = max(2.0, min(120.0, fs))
    nat_w = font.text_length(text, fontsize=fs)
    if nat_w <= 0:
        return
    sx = w / nat_w
    sx = max(min_sx, min(max_sx, sx))
    by = rect.y0 + font.ascender * fs

    tw = pymupdf.TextWriter(page.rect)
    tw.append((rect.x0, by), text, font=font, fontsize=fs)
    tw.write_text(
        page,
        render_mode=3,
        morph=(pymupdf.Point(rect.x0, by), pymupdf.Matrix(sx, 1.0)),
    )


def place_paragraph_fallback(page, font, paras, rect, max_line_h=11.0):
    """Fallback: evenly distribute paragraphs vertically inside rect with compact height."""
    n = len(paras)
    if n == 0:
        return
    slot_h = rect.height / n
    sub_h = min(slot_h * 0.85, max_line_h)
    sub_h = max(4.5, sub_h)
    for i, p in enumerate(paras):
        y0 = rect.y0 + i * slot_h + (slot_h - sub_h) * 0.5
        r = pymupdf.Rect(rect.x0, y0, rect.x1, y0 + sub_h)
        fs = sub_h / (font.ascender - font.descender)
        nat_w = font.text_length(p, fontsize=fs)
        if nat_w < rect.width:
            r.x1 = r.x0 + max(nat_w, min(rect.width, 8.0))
        place_line_in_rect(page, font, p, r)


def place_single_line_smart(page, font, text, line_rect, btype, text_ink):
    """Place single line, splitting across wide visual gaps for commentary_header / choices."""
    # 1. Commentary header: e.g. '■ COMMENTARY 01 정답 : ③'
    if btype == "commentary_header" and "정답" in text:
        idx = text.find("정답")
        left_txt = text[:idx].strip()
        right_txt = text[idx:].strip()
        if left_txt and right_txt:
            segs = detect_horizontal_segments(text_ink, line_rect, min_gap_px=25)
            if len(segs) == 2:
                place_line_in_rect(page, font, left_txt, segs[0])
                place_line_in_rect(page, font, right_txt, segs[1])
                return

    # 2. Single-line 5-choice row: '① ... ② ... ③ ... ④ ... ⑤ ...'
    if btype == "choices" and all(c in text for c in ("①", "②", "③", "④", "⑤")):
        parts = re.split(r"(?=[①②③④⑤])", text)
        parts = [p.strip() for p in parts if p.strip()]
        if len(parts) == 5:
            # Try decreasing gap thresholds to find 5 horizontal clusters
            for gap_px in (28, 22, 18, 14):
                segs = detect_horizontal_segments(text_ink, line_rect, min_gap_px=gap_px)
                if len(segs) == 5:
                    for part, seg in zip(parts, segs):
                        place_line_in_rect(page, font, part, seg)
                    return

    place_line_in_rect(page, font, text, line_rect)


def place_block(page, font, block, rect, gray, is_dark_page, text_ink, h_lines, v_lines):
    txt = (block.get("text") or "").strip()
    if not txt:
        return
    btype = (block.get("type") or "").lower()

    img_h, img_w = gray.shape
    px0, py0, px1, py1 = px_rect_from_pt(rect, img_w, img_h)

    # 1. Dark background page (e.g. cover page): JSON bbox is already tight
    if is_dark_page:
        paras = [p.strip() for p in txt.split("\n") if p.strip()]
        if len(paras) == 1:
            place_line_in_rect(page, font, paras[0], rect)
        else:
            place_paragraph_fallback(page, font, paras, rect)
        return

    # 2. Figures / Diagrams / Graphs: semantic descriptions -> clean compact fallback inside rect
    if btype in ("figure", "diagram", "graph", "chart", "image", "illustration"):
        paras = [p.strip() for p in txt.split("\n") if p.strip()]
        wrapped = []
        est_fs = 7.5
        for p in paras:
            nat_w = font.text_length(p, fontsize=est_fs)
            n_lines = max(1, int(np.ceil(nat_w / max(20.0, rect.width * 0.92))))
            wrapped.extend(split_text_by_weights(p, [1.0] * n_lines, font))
        place_paragraph_fallback(page, font, wrapped, rect, max_line_h=10.5)
        return

    # 3. Header and Q-num: single-line inside larger decorative frame
    if btype in ("header", "q_num"):
        tight = detect_tight_ink_box(text_ink, rect, inset_px=2)
        place_line_in_rect(page, font, " ".join(txt.split()), tight)
        return

    # 4. Table: try grid-cell placement using detected h_lines & v_lines
    if btype == "table" and "|" in txt:
        rows = [r.strip() for r in txt.split("\n") if r.strip()]
        gx0 = max(0, px0 - 4)
        gy0 = max(0, py0 - 4)
        gx1 = min(img_w, px1 + 4)
        gy1 = min(img_h, py1 + 4)
        h_crop = h_lines[gy0:gy1, gx0:gx1]
        v_crop = v_lines[gy0:gy1, gx0:gx1]
        h_pos = detect_grid_lines_1d(h_crop, axis=0, min_span_ratio=0.78)
        v_pos = detect_grid_lines_1d(v_crop, axis=1, min_span_ratio=0.78)

        if not h_pos or h_pos[0] > 12:
            h_pos = [0.0] + h_pos
        if (gy1 - gy0) - h_pos[-1] > 12:
            h_pos = h_pos + [float(gy1 - gy0)]
        if not v_pos or v_pos[0] > 12:
            v_pos = [0.0] + v_pos
        if (gx1 - gx0) - v_pos[-1] > 12:
            v_pos = v_pos + [float(gx1 - gx0)]

        n_grid_rows = len(h_pos) - 1
        n_grid_cols = len(v_pos) - 1
        if n_grid_rows == len(rows) and n_grid_cols >= 2:
            for r_idx, row_str in enumerate(rows):
                cells = [c.strip() for c in row_str.split("|")]
                ry0 = (gy0 + h_pos[r_idx] + 2) / SCALE
                ry1 = (gy0 + h_pos[r_idx + 1] - 2) / SCALE
                if len(cells) == n_grid_cols:
                    for c_idx, cell_txt in enumerate(cells):
                        if not cell_txt:
                            continue
                        cx0 = (gx0 + v_pos[c_idx] + 2) / SCALE
                        cx1 = (gx0 + v_pos[c_idx + 1] - 2) / SCALE
                        cell_rect = pymupdf.Rect(cx0, ry0, cx1, ry1)
                        cell_lines = detect_visual_lines(text_ink, cell_rect)
                        if len(cell_lines) == 1:
                            place_line_in_rect(page, font, cell_txt, cell_lines[0])
                        elif len(cell_lines) > 1:
                            parts = split_text_by_weights(
                                cell_txt, [cl.width for cl in cell_lines], font
                            )
                            for part, cl in zip(parts, cell_lines):
                                place_line_in_rect(page, font, part, cl)
                        else:
                            place_line_in_rect(page, font, cell_txt, cell_rect)
                else:
                    row_rect = pymupdf.Rect(rect.x0, ry0, rect.x1, ry1)
                    row_lines = detect_visual_lines(text_ink, row_rect)
                    if row_lines:
                        parts = split_text_by_weights(
                            row_str.replace("|", " "), [rl.width for rl in row_lines], font
                        )
                        for part, rl in zip(parts, row_lines):
                            place_line_in_rect(page, font, part, rl)
                    else:
                        place_line_in_rect(page, font, row_str.replace("|", " "), row_rect)
            return

    # 5. General text blocks: detect visual lines inside rect and map paragraphs
    paras = [p.strip() for p in txt.split("\n") if p.strip()]
    visual_lines = detect_visual_lines(text_ink, rect)

    if len(visual_lines) == 0:
        place_paragraph_fallback(page, font, paras, rect)
    elif len(visual_lines) == 1:
        place_single_line_smart(page, font, " ".join(paras), visual_lines[0], btype, text_ink)
    elif len(paras) == len(visual_lines):
        for p, vl in zip(paras, visual_lines):
            place_single_line_smart(page, font, p, vl, btype, text_ink)
    elif len(paras) < len(visual_lines):
        groups = partition_lines_to_paras(paras, visual_lines, font)
        for p, grp in zip(paras, groups):
            if len(grp) == 1:
                place_line_in_rect(page, font, p, grp[0])
            else:
                parts = split_text_by_weights(p, [vl.width for vl in grp], font)
                for part, vl in zip(parts, grp):
                    place_line_in_rect(page, font, part, vl)
    else:
        place_paragraph_fallback(page, font, paras, rect)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-pages", type=str, default="", help="Comma-separated page numbers to render visual test PNGs")
    parser.add_argument("--out-dir", type=str, default="", help="Directory for visual test PNGs")
    args = parser.parse_args()

    workspace = r"C:\Workspace"
    pdfs = [p for p in glob.glob(os.path.join(workspace, "*zero.pdf")) if "_ocr" not in os.path.basename(p).lower()]
    if not pdfs:
        raise FileNotFoundError("Original *zero.pdf not found in C:\\Workspace")
    src_pdf = pdfs[0]
    out_pdf = os.path.splitext(src_pdf)[0] + "_ocr_233p.pdf"

    ocr_json_path = os.path.join("G:\\", "내 드라이브", "WorkspaceImage-pdfs", "jeongseokjun_zero_all_ocr_blocks_233p.json")
    for _ in range(20):
        if os.path.isfile(ocr_json_path) and os.path.getsize(ocr_json_path) > 800000:
            break
        time.sleep(1.5)
    if not os.path.isfile(ocr_json_path):
        raise FileNotFoundError(f"OCR JSON not synced yet: {ocr_json_path}")

    with open(ocr_json_path, "r", encoding="utf-8") as f:
        ocr_data = json.load(f)

    pages_data = ocr_data.get("pages", [])
    font_path = find_korean_font()
    if not font_path:
        raise FileNotFoundError("Korean TTF font not found in Windows Fonts")
    font = pymupdf.Font(fontfile=font_path)

    print(f"Source PDF : {src_pdf}")
    print(f"OCR JSON   : {ocr_json_path} ({len(pages_data)} pages)")
    print(f"Output PDF : {out_pdf}")
    print(f"Korean font: {font_path}")

    t0 = time.time()
    doc = pymupdf.open(src_pdf)
    print(f"Total PDF pages: {len(doc)}")

    if args.test_pages:
        test_nums = [int(x.strip()) for x in args.test_pages.split(",") if x.strip()]
        pages_by_num = {int(p.get("page") or p.get("book_page")): p for p in pages_data}
        os.makedirs(args.out_dir, exist_ok=True)
        for pno in test_nums:
            tmp = pymupdf.open()
            tmp.insert_pdf(doc, from_page=pno - 1, to_page=pno - 1)
            page = tmp[0]
            pw, ph = page.rect.width, page.rect.height
            gray, text_ink, h_lines, v_lines = get_page_ink_layers(page)
            is_dark_page = float(np.median(gray)) < 128.0
            pg = pages_by_num.get(pno, {})
            for b in pg.get("blocks", []):
                bn = b.get("bbox_norm_1000")
                bpt = b.get("bbox_pt")
                if bn and len(bn) == 4:
                    rect = pymupdf.Rect(bn[0] / 1000.0 * pw, bn[1] / 1000.0 * ph, bn[2] / 1000.0 * pw, bn[3] / 1000.0 * ph)
                elif bpt and len(bpt) == 4:
                    rect = pymupdf.Rect(bpt[0] / 595.0 * pw, bpt[1] / 842.0 * ph, bpt[2] / 595.0 * pw, bpt[3] / 842.0 * ph)
                else:
                    continue
                place_block(page, font, b, rect, gray, is_dark_page, text_ink, h_lines, v_lines)

            pix = page.get_pixmap(dpi=150)
            vis = pymupdf.open()
            vp = vis.new_page(width=pw, height=ph)
            vp.insert_image(page.rect, pixmap=pix)
            sh = vp.new_shape()
            words = page.get_text("words")
            for w in words:
                sh.draw_rect(pymupdf.Rect(w[:4]))
            sh.finish(color=(1, 0, 0), width=0.7)
            sh.commit()
            out_png = os.path.join(args.out_dir, f"v2_page_{pno}.png")
            vp.get_pixmap(dpi=150).save(out_png)
            print(f"Test page {pno}: {len(words)} words -> {out_png}")
            tmp.close()
            vis.close()
        doc.close()
        return

    inserted_pages = 0
    inserted_blocks = 0

    for pg in pages_data:
        pno = int(pg.get("page") or pg.get("book_page"))
        if pno < 1 or pno > len(doc):
            continue
        blocks = pg.get("blocks", [])
        if not blocks:
            continue

        page = doc[pno - 1]
        pw, ph = page.rect.width, page.rect.height
        gray, text_ink, h_lines, v_lines = get_page_ink_layers(page)
        is_dark_page = float(np.median(gray)) < 128.0

        inserted_pages += 1
        for b in blocks:
            txt = (b.get("text") or "").strip()
            if not txt:
                continue

            bnorm = b.get("bbox_norm_1000")
            bpt = b.get("bbox_pt")
            if bnorm and len(bnorm) == 4:
                x0 = bnorm[0] / 1000.0 * pw
                y0 = bnorm[1] / 1000.0 * ph
                x1 = bnorm[2] / 1000.0 * pw
                y1 = bnorm[3] / 1000.0 * ph
            elif bpt and len(bpt) == 4:
                x0 = bpt[0] / 595.0 * pw
                y0 = bpt[1] / 842.0 * ph
                x1 = bpt[2] / 595.0 * pw
                y1 = bpt[3] / 842.0 * ph
            else:
                continue

            if x1 - x0 < 6:
                x1 = min(pw - 2, x0 + 6)
            if y1 - y0 < 6:
                y1 = min(ph - 2, y0 + 6)
            rect = pymupdf.Rect(x0, y0, x1, y1)

            place_block(page, font, b, rect, gray, is_dark_page, text_ink, h_lines, v_lines)
            inserted_blocks += 1

        if inserted_pages % 50 == 0:
            print(f"  Processed {inserted_pages} pages ({inserted_blocks} blocks) in {time.time() - t0:.1f}s...")

    doc.subset_fonts()
    tmp_out = out_pdf + ".tmp"
    doc.save(tmp_out, garbage=3, deflate=True)
    doc.close()
    os.replace(tmp_out, out_pdf)

    # Verification pass
    vdoc = pymupdf.open(out_pdf)
    text_pages = 0
    blank_verified = []
    total_chars = 0
    for i in range(len(vdoc)):
        t = vdoc[i].get_text("text").strip()
        if t:
            text_pages += 1
            total_chars += len(t)
        else:
            blank_verified.append(i + 1)

    hits_p1 = len(vdoc[0].search_for("SEASON"))
    hits_p13 = len(vdoc[12].search_for("열팽창"))
    hits_p222 = len(vdoc[221].search_for("엘니뇨"))
    vdoc.close()

    out_size = os.path.getsize(out_pdf)
    print(f"DONE in {time.time() - t0:.1f}s! Output size: {out_size:,} bytes")
    print(f"Inserted: {inserted_pages} pages, {inserted_blocks} blocks")
    print(f"Verified: {text_pages}/233 searchable pages, {total_chars:,} total chars")
    print(f"Blank pages ({len(blank_verified)}): {blank_verified}")
    print(f"Search tests: p.1('SEASON')={hits_p1}, p.13('열팽창')={hits_p13}, p.222('엘니뇨')={hits_p222}")


if __name__ == "__main__":
    main()
