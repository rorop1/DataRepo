"""Build a self-contained visual inspection HTML viewer for kice2028_37 (37) + mocks2022_250 (250).

Output: C:/Data/01_datasets/db_visual_viewer_287.html
- Default visible (prioritized): Image + Question Body (stem/stimuli/bogi/choices) + Figure Description (자료모사)
- Other metadata fields: Off by default, toggleable via checkboxes in the sticky top bar.
- Works directly via file:// (embedded JSON snapshot) and links directly to relative image files.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

BASE_DIR = Path(__file__).resolve().parent.parent
KICE_JSON = BASE_DIR / "kice2028_37" / "processed" / "json" / "v2_2_kice_2028_samples.json"
MOCKS_JSON = BASE_DIR / "mocks2022_250" / "processed" / "json" / "v2_3_mocks_2022.json"
OUTPUT_HTML = Path(__file__).resolve().parent / "db_visual_viewer_287.html"


def encode_rel_path(rel_path: str) -> str:
    return "/".join(quote(part) for part in rel_path.replace("\\", "/").split("/"))


def load_dataset(json_path: Path, dataset_key: str, dataset_label: str, proc_rel: str) -> list[dict]:
    with json_path.open("r", encoding="utf-8") as f:
        items = json.load(f)

    records = []
    for idx, item in enumerate(items, start=1):
        q = item.get("question") or {}
        img_rel = q.get("question_image") or ""
        full_rel_img = f"{proc_rel}/{img_rel}".lstrip("/") if img_rel else ""
        records.append(
            {
                "dataset": dataset_key,
                "dataset_label": dataset_label,
                "seq": idx,
                "id": item.get("id", ""),
                "sub_source": item.get("sub_source") or "",
                "source_type": item.get("source_type") or "",
                "image_url": encode_rel_path(full_rel_img) if full_rel_img else "",
                "image_path": full_rel_img,
                "item": item,
            }
        )
    return records


HTML_TEMPLATE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>통합과학 문항 DB 시각 검수 뷰어 (250 + 37 = 287문항)</title>
<style>
  :root {
    --bg: #f3f5f8;
    --surface: #ffffff;
    --surface-sub: #f8fafc;
    --border: #d8dee6;
    --text: #1b222c;
    --muted: #5b6778;
    --accent: #0969da;
    --kice: #7c3aed;
    --mocks: #0969da;
    --grade-a: #15803d;
    --grade-b: #0369a1;
    --grade-none: #64748b;
    --desc-bg: #eefcf2;
    --desc-border: #a7e4b8;
    --radius: 10px;
  }

  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.55;
  }

  /* Sticky Header & Controls */
  .topbar {
    position: sticky;
    top: 0;
    z-index: 50;
    background: rgba(255, 255, 255, 0.96);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--border);
    padding: 10px 18px;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
  }
  .topbar-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 14px;
  }
  .topbar-row + .topbar-row {
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px dashed #e2e8f0;
  }
  .title-wrap {
    display: flex;
    align-items: baseline;
    gap: 10px;
    margin-right: auto;
  }
  .title-wrap h1 {
    font-size: 16px;
    margin: 0;
    font-weight: 800;
    letter-spacing: -0.02em;
  }
  .meta-links {
    font-size: 12px;
    color: var(--muted);
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
  }
  .meta-links a {
    color: var(--accent);
    text-decoration: none;
  }
  .meta-links a:hover { text-decoration: underline; }

  /* Filter controls */
  .seg-group {
    display: inline-flex;
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
    background: var(--surface-sub);
  }
  .seg-btn {
    border: 0;
    background: transparent;
    padding: 5px 10px;
    font-size: 12.5px;
    font-weight: 600;
    color: var(--muted);
    cursor: pointer;
    font-family: inherit;
  }
  .seg-btn + .seg-btn { border-left: 1px solid var(--border); }
  .seg-btn.active {
    background: var(--text);
    color: #fff;
  }
  .seg-btn.active[data-ds="kice2028_37"] { background: var(--kice); }
  .seg-btn.active[data-ds="mocks2022_250"] { background: var(--mocks); }

  select, input[type="search"] {
    font-family: inherit;
    font-size: 12.5px;
    padding: 5px 9px;
    border: 1px solid var(--border);
    border-radius: 7px;
    background: #fff;
    color: var(--text);
  }
  input[type="search"] { width: 220px; }

  .count-pill {
    font-size: 12.5px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 999px;
    background: #e2e8f0;
    color: #1e293b;
  }

  /* Checkbox Toggles */
  .toggle-group {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .toggle-label-title {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    margin-right: 2px;
  }
  .chk-chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 9px;
    border: 1px solid var(--border);
    border-radius: 999px;
    background: #fff;
    font-size: 12px;
    font-weight: 600;
    color: var(--muted);
    cursor: pointer;
    user-select: none;
    transition: all 0.12s ease;
  }
  .chk-chip:hover { border-color: #94a3b8; color: var(--text); }
  .chk-chip input { margin: 0; accent-color: var(--accent); cursor: pointer; }
  .chk-chip.primary { border-color: #bfdbfe; background: #eff6ff; color: #1d4ed8; }
  .chk-chip.checked-extra { border-color: #cbd5e1; background: #1e293b; color: #fff; }
  .chk-divider {
    width: 1px;
    height: 18px;
    background: var(--border);
    margin: 0 4px;
  }

  /* Visibility classes driven by body[data-show-*] */
  body:not([data-show-image="1"]) .sec-image { display: none !important; }
  body:not([data-show-body="1"]) .sec-body { display: none !important; }
  body:not([data-show-desc="1"]) .sec-desc { display: none !important; }
  body:not([data-show-answer="1"]) .sec-answer { display: none !important; }
  body:not([data-show-explain="1"]) .sec-explain { display: none !important; }
  body:not([data-show-standards="1"]) .sec-standards { display: none !important; }
  body:not([data-show-meta="1"]) .sec-meta { display: none !important; }
  body:not([data-show-raw="1"]) .sec-raw { display: none !important; }

  body:not([data-show-image="1"]) .card-grid {
    grid-template-columns: 1fr;
  }

  /* Main Container */
  .container {
    max-width: 1640px;
    margin: 16px auto 48px;
    padding: 0 18px;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  /* Item Card */
  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    content-visibility: auto;
    contain-intrinsic-size: 460px;
  }
  .card-header {
    background: var(--surface-sub);
    padding: 9px 14px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .item-num {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    min-width: 34px;
  }
  .badge {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    color: #fff;
  }
  .badge.kice2028_37 { background: var(--kice); }
  .badge.mocks2022_250 { background: var(--mocks); }
  .badge.grade-A { background: var(--grade-a); }
  .badge.grade-B { background: var(--grade-b); }
  .badge.grade-NONE { background: var(--grade-none); }
  .badge.subsrc {
    background: #e2e8f0;
    color: #334155;
    font-weight: 600;
  }
  .item-id {
    font-size: 14px;
    font-weight: 800;
    color: var(--text);
  }
  .header-right {
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
  }
  .header-right a {
    color: var(--accent);
    text-decoration: none;
    font-weight: 600;
  }
  .header-right a:hover { text-decoration: underline; }

  /* Two-column layout: Left Image, Right Text/Desc/Extra */
  .card-grid {
    display: grid;
    grid-template-columns: minmax(340px, 44%) 1fr;
    align-items: start;
  }
  @media (max-width: 960px) {
    .card-grid { grid-template-columns: 1fr; }
  }

  .sec-image {
    padding: 14px;
    border-right: 1px solid var(--border);
    background: #fcfdff;
  }
  @media (max-width: 960px) {
    .sec-image { border-right: 0; border-bottom: 1px solid var(--border); }
  }
  .sec-image img {
    width: 100%;
    height: auto;
    display: block;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: #fff;
    cursor: zoom-in;
  }
  .img-caption {
    margin-top: 6px;
    font-size: 11.5px;
    color: var(--muted);
    display: flex;
    justify-content: space-between;
    gap: 8px;
    word-break: break-all;
  }

  .right-pane {
    display: flex;
    flex-direction: column;
  }
  .block {
    padding: 12px 16px;
    border-bottom: 1px solid #e6ebf1;
  }
  .block:last-child { border-bottom: 0; }
  .block-title {
    font-size: 12px;
    font-weight: 800;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.02em;
    margin-bottom: 6px;
    display: flex;
    align-items: center;
    gap: 6px;
  }

  /* Question Body */
  .stem-box {
    font-weight: 700;
    font-size: 14px;
    margin-bottom: 8px;
    color: #0f172a;
  }
  .stim-item {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 7px;
    padding: 10px 12px;
    margin-bottom: 8px;
    font-size: 13.5px;
  }
  .stim-kind {
    display: inline-block;
    font-size: 10.5px;
    font-weight: 700;
    padding: 1px 6px;
    border-radius: 4px;
    background: #e2e8f0;
    color: #475569;
    margin-bottom: 4px;
  }
  .pre-text {
    white-space: pre-wrap;
    word-break: break-word;
    margin: 0;
    font-family: inherit;
  }
  .md-table {
    width: 100%;
    border-collapse: collapse;
    margin: 8px 0;
    font-size: 12.5px;
    background: #fff;
  }
  .md-table th, .md-table td {
    border: 1px solid #cbd5e1;
    padding: 5px 8px;
    text-align: left;
    vertical-align: top;
  }
  .md-table th {
    background: #f1f5f9;
    font-weight: 700;
  }
  .dialogue-list {
    margin: 4px 0 0;
    padding: 0;
    list-style: none;
  }
  .dialogue-list li { margin-bottom: 4px; }
  .speaker { font-weight: 700; color: #0f172a; margin-right: 4px; }

  .bogi-box {
    border: 1px solid #94a3b8;
    border-radius: 7px;
    padding: 8px 12px;
    margin: 8px 0;
    background: #fff;
    font-size: 13.5px;
  }
  .bogi-title {
    text-align: center;
    font-size: 12px;
    font-weight: 800;
    color: #334155;
    margin-bottom: 4px;
  }
  .bogi-line { margin: 2px 0; }

  .choices-list {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 16px;
    margin-top: 8px;
    font-size: 13.5px;
  }
  .choice-item { white-space: pre-wrap; }

  /* Figure Description (자료모사) */
  .sec-desc {
    background: var(--desc-bg);
    border-bottom: 1px solid var(--desc-border);
  }
  .sec-desc.empty-desc {
    background: #f8fafc;
    border-bottom: 1px solid #e6ebf1;
  }
  .desc-text {
    font-size: 13.5px;
    color: #14532d;
    white-space: pre-wrap;
    word-break: break-word;
  }
  .empty-desc .desc-text {
    color: var(--muted);
    font-style: italic;
  }

  /* Extra Toggleable Sections */
  .sec-answer { background: #fffbeb; }
  .sec-explain { background: #f0f9ff; }
  .sec-standards { background: #faf5ff; }
  .sec-meta { background: #f8fafc; }
  .sec-raw { background: #0f172a; color: #e2e8f0; }

  .kv-grid {
    display: grid;
    grid-template-columns: 120px 1fr;
    gap: 4px 10px;
    font-size: 13px;
  }
  .kv-k { font-weight: 700; color: var(--muted); }
  .kv-v { word-break: break-word; }
  .tag-pill {
    display: inline-block;
    font-size: 11.5px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 5px;
    background: #ede9fe;
    color: #5b21b6;
    margin: 0 4px 4px 0;
  }
  .tag-pill.sec {
    background: #f3e8ff;
    color: #7e22ce;
    font-weight: 600;
  }
  .raw-pre {
    margin: 0;
    font-family: Consolas, 'Courier New', monospace;
    font-size: 11.5px;
    white-space: pre-wrap;
    word-break: break-all;
    max-height: 420px;
    overflow: auto;
  }

  .empty-state {
    text-align: center;
    padding: 48px 20px;
    color: var(--muted);
    background: #fff;
    border: 1px solid var(--border);
    border-radius: var(--radius);
  }

  /* Lightbox Modal */
  .modal {
    position: fixed;
    inset: 0;
    z-index: 200;
    background: rgba(15, 23, 42, 0.82);
    display: none;
    align-items: center;
    justify-content: center;
    padding: 24px;
  }
  .modal.open { display: flex; }
  .modal-inner {
    max-width: 95vw;
    max-height: 92vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 10px;
  }
  .modal img {
    max-width: 92vw;
    max-height: 82vh;
    border-radius: 8px;
    background: #fff;
    box-shadow: 0 12px 40px rgba(0, 0, 0, 0.45);
  }
  .modal-bar {
    color: #f8fafc;
    font-size: 13px;
    display: flex;
    gap: 14px;
    align-items: center;
  }
  .modal-bar a { color: #93c5fd; }
  .modal-close {
    border: 1px solid rgba(255,255,255,0.35);
    background: rgba(255,255,255,0.12);
    color: #fff;
    padding: 4px 12px;
    border-radius: 6px;
    cursor: pointer;
    font-family: inherit;
  }
</style>
</head>
<body data-show-image="1" data-show-body="1" data-show-desc="1" data-show-answer="0" data-show-explain="0" data-show-standards="0" data-show-meta="0" data-show-raw="0">

<header class="topbar">
  <div class="topbar-row">
    <div class="title-wrap">
      <h1>통합과학 문항 DB 시각 검수 뷰어</h1>
      <div class="meta-links">
        <span>생성: __GENERATED_AT__</span>
        <span>·</span>
        <a href="../kice2028_37/processed/json/v2_2_kice_2028_samples.json" target="_blank">37문항 JSON</a>
        <span>·</span>
        <a href="../mocks2022_250/processed/json/v2_3_mocks_2022.json" target="_blank">250문항 JSON</a>
      </div>
    </div>

    <div class="seg-group" id="dsTabs">
      <button class="seg-btn active" data-ds="all">전체 (287)</button>
      <button class="seg-btn" data-ds="kice2028_37">평가원 37</button>
      <button class="seg-btn" data-ds="mocks2022_250">학평 250</button>
    </div>

    <select id="subSourceFilter" title="시험/세부 출처 필터">
      <option value="all">세부 출처: 전체</option>
    </select>

    <select id="gradeFilter" title="도식 등급 필터">
      <option value="all">자료등급: 전체</option>
      <option value="A">Grade A (충실)</option>
      <option value="B">Grade B (간략)</option>
      <option value="NONE">NONE (도식없음)</option>
    </select>

    <input type="search" id="searchInput" placeholder="ID, 성취기준, 본문/자료모사 검색...">
    <span class="count-pill" id="countPill">287 / 287</span>
  </div>

  <div class="topbar-row">
    <div class="toggle-group" id="toggleGroup">
      <span class="toggle-label-title">우선 표시:</span>
      <label class="chk-chip primary"><input type="checkbox" data-toggle="image" checked> 이미지</label>
      <label class="chk-chip primary"><input type="checkbox" data-toggle="body" checked> 문항본문</label>
      <label class="chk-chip primary"><input type="checkbox" data-toggle="desc" checked> 자료모사</label>

      <span class="chk-divider"></span>
      <span class="toggle-label-title">기타 정보 (클릭하여 켜기/끄기):</span>
      <label class="chk-chip"><input type="checkbox" data-toggle="answer"> 정답·배점</label>
      <label class="chk-chip"><input type="checkbox" data-toggle="explain"> 출제의도·해설</label>
      <label class="chk-chip"><input type="checkbox" data-toggle="standards"> 성취기준·태깅</label>
      <label class="chk-chip"><input type="checkbox" data-toggle="meta"> 출처·검증·노트</label>
      <label class="chk-chip"><input type="checkbox" data-toggle="raw"> 원본 JSON</label>
    </div>
  </div>
</header>

<main class="container" id="cardContainer"></main>

<div class="modal" id="imgModal">
  <div class="modal-inner">
    <img id="modalImg" src="" alt="">
    <div class="modal-bar">
      <span id="modalTitle"></span>
      <a id="modalLink" href="" target="_blank">새 탭에서 원본 열기</a>
      <button class="modal-close" id="modalClose">닫기 (ESC)</button>
    </div>
  </div>
</div>

<script id="db-data" type="application/json">__DB_JSON__</script>
<script>
(() => {
  const DATA = JSON.parse(document.getElementById('db-data').textContent);

  const state = {
    ds: 'all',
    subSource: 'all',
    grade: 'all',
    query: ''
  };

  const container = document.getElementById('cardContainer');
  const countPill = document.getElementById('countPill');
  const subSourceSelect = document.getElementById('subSourceFilter');
  const gradeSelect = document.getElementById('gradeFilter');
  const searchInput = document.getElementById('searchInput');
  const dsTabs = document.getElementById('dsTabs');

  function esc(str) {
    if (str === null || str === undefined) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  // Render passage text with lightweight markdown table support
  function renderPassageText(text) {
    if (!text) return '';
    const lines = String(text).split('\n');
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (line.trim().startsWith('|') && i + 1 < lines.length && /^\s*\|[\s\-:|]+\|\s*$/.test(lines[i + 1])) {
        const headers = line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim().startsWith('|')) {
          const cols = lines[i].trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
          rows.push(cols);
          i++;
        }
        let tbl = '<table class="md-table"><thead><tr>' + headers.map(h => `<th>${esc(h)}</th>`).join('') + '</tr></thead><tbody>';
        for (const r of rows) {
          tbl += '<tr>' + r.map(c => `<td>${esc(c)}</td>`).join('') + '</tr>';
        }
        tbl += '</tbody></table>';
        out.push(tbl);
      } else {
        const buf = [];
        while (i < lines.length && !(lines[i].trim().startsWith('|') && i + 1 < lines.length && /^\s*\|[\s\-:|]+\|\s*$/.test(lines[i + 1]))) {
          buf.push(lines[i]);
          i++;
        }
        const chunk = buf.join('\n').trim();
        if (chunk) {
          out.push(`<div class="pre-text">${esc(chunk)}</div>`);
        }
      }
    }
    return out.join('');
  }

  function renderStimuli(stimuli) {
    if (!Array.isArray(stimuli) || stimuli.length === 0) return '';
    return stimuli.map((s) => {
      const kind = s.kind || 'passage';
      if (kind === 'table' && Array.isArray(s.rows)) {
        const cols = s.rows.length ? Object.keys(s.rows[0]) : [];
        let html = `<div class="stim-item"><span class="stim-kind">table</span>`;
        if (s.title) html += `<div style="font-weight:700;margin-bottom:4px;">${esc(s.title)}</div>`;
        if (cols.length) {
          html += '<table class="md-table"><thead><tr>' + cols.map(c => `<th>${esc(c)}</th>`).join('') + '</tr></thead><tbody>';
          for (const row of s.rows) {
            html += '<tr>' + cols.map(c => `<td>${esc(row[c])}</td>`).join('') + '</tr>';
          }
          html += '</tbody></table>';
        }
        html += '</div>';
        return html;
      }
      if (kind === 'dialogue' && Array.isArray(s.lines)) {
        let html = `<div class="stim-item"><span class="stim-kind">dialogue</span><ul class="dialogue-list">`;
        for (const ln of s.lines) {
          html += `<li><span class="speaker">${esc(ln.speaker)}:</span>${esc(ln.text)}</li>`;
        }
        html += '</ul></div>';
        return html;
      }
      return `<div class="stim-item"><span class="stim-kind">${esc(kind)}</span>${renderPassageText(s.text || '')}</div>`;
    }).join('');
  }

  function renderCard(rec, displayIdx) {
    const it = rec.item;
    const q = it.question || {};
    const vgrade = q.visual_grade || 'NONE';
    const figDesc = (q.figure_description || '').trim();
    const bogi = Array.isArray(q.bogi) ? q.bogi : [];
    const choices = Array.isArray(q.choices) ? q.choices : [];
    const stds = Array.isArray(it.standard_ids) ? it.standard_ids : [];
    const secStds = Array.isArray(it.secondary_standard_ids) ? it.secondary_standard_ids : [];
    const domains = Array.isArray(it.domain_ids) ? it.domain_ids : [];
    const tagging = it.standard_tagging || {};
    const src = it.source || {};
    const figRefs = Array.isArray(q.figure_refs) ? q.figure_refs : [];
    const evalElems = Array.isArray(it.evaluation_elements) ? it.evaluation_elements : [];

    return `
      <article class="card" data-id="${esc(rec.id)}">
        <div class="card-header">
          <span class="item-num">#${displayIdx}</span>
          <span class="badge ${esc(rec.dataset)}">${esc(rec.dataset_label)}</span>
          <span class="badge grade-${esc(vgrade)}">자료 ${esc(vgrade)}</span>
          <span class="item-id">${esc(rec.id)}</span>
          ${rec.sub_source ? `<span class="badge subsrc">${esc(rec.sub_source)}</span>` : ''}
          <div class="header-right">
            ${rec.image_url ? `<a href="${rec.image_url}" target="_blank">원본 이미지 ↗</a>` : ''}
          </div>
        </div>

        <div class="card-grid">
          <!-- 1. 원본 이미지 (우선) -->
          <section class="sec-image">
            ${rec.image_url
              ? `<img src="${rec.image_url}" alt="${esc(rec.id)}" loading="lazy" data-zoom-src="${rec.image_url}" data-zoom-title="${esc(rec.id)} (${esc(rec.sub_source)})">`
              : `<div style="color:#94a3b8;padding:24px;text-align:center;">이미지 없음</div>`}
            <div class="img-caption">
              <span>${esc(rec.image_path)}</span>
            </div>
          </section>

          <div class="right-pane">
            <!-- 2. 문항 본문 (우선) -->
            <section class="block sec-body">
              <div class="block-title">문항 본문</div>
              ${q.stem ? `<div class="stem-box">${esc(q.stem)}</div>` : ''}
              ${renderStimuli(q.stimuli)}
              ${bogi.length ? `
                <div class="bogi-box">
                  <div class="bogi-title">&lt;보 기&gt;</div>
                  ${bogi.map(b => `<div class="bogi-line">${esc(b)}</div>`).join('')}
                </div>` : ''}
              ${choices.length ? `
                <div class="choices-list">
                  ${choices.map(c => `<div class="choice-item">${esc(c)}</div>`).join('')}
                </div>` : ''}
            </section>

            <!-- 3. 자료 모사 (우선) -->
            <section class="block sec-desc ${figDesc ? '' : 'empty-desc'}">
              <div class="block-title">자료 모사 (figure_description · Grade ${esc(vgrade)})</div>
              <div class="desc-text">${figDesc ? esc(figDesc) : '도식/자료 묘사 없음 (NONE)'}</div>
            </section>

            <!-- 4. 기타 정보 (체크박스 토글) -->
            <section class="block sec-answer">
              <div class="block-title">정답 · 배점 · 유형</div>
              <div class="kv-grid">
                <div class="kv-k">정답</div><div class="kv-v"><strong>${esc(it.answer || '-')}</strong></div>
                <div class="kv-k">배점 / 유형</div><div class="kv-v">${esc(it.score ?? '-')}점 / ${esc(it.item_type || '-')}</div>
                ${(it.content_area || it.behavior_area) ? `
                  <div class="kv-k">내용 / 행동영역</div><div class="kv-v">${esc(it.content_area || '-')} / ${esc(it.behavior_area || '-')}</div>` : ''}
              </div>
            </section>

            <section class="block sec-explain">
              <div class="block-title">출제의도 · 해설 · 평가요소</div>
              <div class="kv-grid">
                <div class="kv-k">출제의도</div><div class="kv-v"><div class="pre-text">${esc(it.intent || '-')}</div></div>
                <div class="kv-k">해설</div><div class="kv-v"><div class="pre-text">${esc(it.explanation || '-')}</div></div>
                ${evalElems.length ? `<div class="kv-k">평가요소</div><div class="kv-v">${evalElems.map(e => `• ${esc(typeof e === 'string' ? e : JSON.stringify(e))}`).join('<br>')}</div>` : ''}
              </div>
            </section>

            <section class="block sec-standards">
              <div class="block-title">성취기준 · 태깅 근거</div>
              <div class="kv-grid">
                <div class="kv-k">영역 (domain)</div><div class="kv-v">${domains.map(d => `<span class="tag-pill">${esc(d)}</span>`).join('') || '-'}</div>
                <div class="kv-k">주 성취기준</div><div class="kv-v">${stds.map(s => `<span class="tag-pill">${esc(s)}</span>`).join('') || '-'}</div>
                ${secStds.length ? `<div class="kv-k">부 성취기준</div><div class="kv-v">${secStds.map(s => `<span class="tag-pill sec">${esc(s)}</span>`).join('')}</div>` : ''}
                <div class="kv-k">태깅 방식/신뢰도</div><div class="kv-v">${esc(tagging.method || '-')} / ${esc(tagging.confidence || '-')}</div>
                <div class="kv-k">태깅 근거</div><div class="kv-v"><div class="pre-text">${esc(tagging.rationale || '-')}</div></div>
              </div>
            </section>

            <section class="block sec-meta">
              <div class="block-title">출처 · 검증 · 추출노트</div>
              <div class="kv-grid">
                <div class="kv-k">검증 상태</div><div class="kv-v">${esc(String(it.verified ?? '-'))} (has_figure: ${esc(String(q.has_figure ?? '-'))})</div>
                <div class="kv-k">출처 파일</div><div class="kv-v">${esc(src.exam_file || '-')} (p.${esc(src.exam_page ?? '-')})</div>
                ${src.guide_file ? `<div class="kv-k">안내자료</div><div class="kv-v">${esc(src.guide_file)} (p.${esc((src.guide_pages || []).join(', '))})</div>` : ''}
                ${q.extraction_notes ? `<div class="kv-k">추출 노트</div><div class="kv-v"><div class="pre-text">${esc(q.extraction_notes)}</div></div>` : ''}
                ${figRefs.length ? `<div class="kv-k">figure_refs</div><div class="kv-v">${figRefs.map(r => esc(r.image_path || JSON.stringify(r))).join('<br>')}</div>` : ''}
              </div>
            </section>

            <section class="block sec-raw">
              <div class="block-title" style="color:#94a3b8;">원본 JSON</div>
              <pre class="raw-pre">${esc(JSON.stringify(it, null, 2))}</pre>
            </section>
          </div>
        </div>
      </article>
    `;
  }

  function rebuildSubSourceOptions() {
    const prev = state.subSource;
    const pool = state.ds === 'all' ? DATA : DATA.filter(d => d.dataset === state.ds);
    const counts = new Map();
    for (const d of pool) {
      const k = d.sub_source || '(없음)';
      counts.set(k, (counts.get(k) || 0) + 1);
    }
    subSourceSelect.innerHTML = '<option value="all">세부 출처: 전체</option>' +
      Array.from(counts.entries()).map(([k, cnt]) => `<option value="${esc(k)}">${esc(k)} (${cnt})</option>`).join('');
    if (Array.from(counts.keys()).includes(prev)) {
      subSourceSelect.value = prev;
    } else {
      state.subSource = 'all';
      subSourceSelect.value = 'all';
    }
  }

  function getFiltered() {
    const q = state.query.trim().toLowerCase();
    return DATA.filter((rec) => {
      if (state.ds !== 'all' && rec.dataset !== state.ds) return false;
      if (state.subSource !== 'all' && (rec.sub_source || '(없음)') !== state.subSource) return false;
      const vg = (rec.item.question && rec.item.question.visual_grade) || 'NONE';
      if (state.grade !== 'all' && vg !== state.grade) return false;
      if (q) {
        const it = rec.item;
        const qu = it.question || {};
        const hay = [
          rec.id,
          rec.sub_source,
          (it.standard_ids || []).join(' '),
          (it.secondary_standard_ids || []).join(' '),
          qu.stem || '',
          qu.figure_description || '',
          JSON.stringify(qu.stimuli || ''),
          (qu.bogi || []).join(' '),
          (qu.choices || []).join(' '),
          it.intent || '',
          it.explanation || ''
        ].join(' ').toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function render() {
    const list = getFiltered();
    countPill.textContent = `${list.length} / ${DATA.length}문항`;
    if (!list.length) {
      container.innerHTML = '<div class="empty-state">조건에 맞는 문항이 없습니다.</div>';
      return;
    }
    container.innerHTML = list.map((rec, i) => renderCard(rec, i + 1)).join('');
  }

  // Dataset tabs
  dsTabs.addEventListener('click', (e) => {
    const btn = e.target.closest('.seg-btn');
    if (!btn) return;
    dsTabs.querySelectorAll('.seg-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    state.ds = btn.dataset.ds;
    rebuildSubSourceOptions();
    render();
  });

  subSourceSelect.addEventListener('change', () => {
    state.subSource = subSourceSelect.value;
    render();
  });

  gradeSelect.addEventListener('change', () => {
    state.grade = gradeSelect.value;
    render();
  });

  let searchTimer = null;
  searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.query = searchInput.value;
      render();
    }, 140);
  });

  // Checkbox toggles (instant CSS-driven show/hide, no DOM rebuild needed!)
  document.getElementById('toggleGroup').addEventListener('change', (e) => {
    const inp = e.target.closest('input[data-toggle]');
    if (!inp) return;
    const key = inp.dataset.toggle;
    document.body.setAttribute(`data-show-${key}`, inp.checked ? '1' : '0');
    const chip = inp.closest('.chk-chip');
    if (chip && !chip.classList.contains('primary')) {
      chip.classList.toggle('checked-extra', inp.checked);
    }
  });

  // Image Lightbox
  const modal = document.getElementById('imgModal');
  const modalImg = document.getElementById('modalImg');
  const modalTitle = document.getElementById('modalTitle');
  const modalLink = document.getElementById('modalLink');
  const closeModal = () => modal.classList.remove('open');

  container.addEventListener('click', (e) => {
    const img = e.target.closest('img[data-zoom-src]');
    if (!img) return;
    modalImg.src = img.dataset.zoomSrc;
    modalTitle.textContent = img.dataset.zoomTitle || '';
    modalLink.href = img.dataset.zoomSrc;
    modal.classList.add('open');
  });
  document.getElementById('modalClose').addEventListener('click', closeModal);
  modal.addEventListener('click', (e) => {
    if (e.target === modal) closeModal();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
  });

  rebuildSubSourceOptions();
  render();
})();
</script>
</body>
</html>
"""


def main() -> None:
    kice_records = load_dataset(
        KICE_JSON,
        dataset_key="kice2028_37",
        dataset_label="평가원 37",
        proc_rel="../kice2028_37/processed",
    )
    mocks_records = load_dataset(
        MOCKS_JSON,
        dataset_key="mocks2022_250",
        dataset_label="학평 250",
        proc_rel="../mocks2022_250/processed",
    )
    all_records = kice_records + mocks_records

    # Escape </script> defensively so embedded JSON never breaks the script tag
    db_json = json.dumps(all_records, ensure_ascii=False).replace("</", "<\\/")
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    html = (
        HTML_TEMPLATE
        .replace("__GENERATED_AT__", generated_at)
        .replace("__DB_JSON__", db_json)
    )

    OUTPUT_HTML.write_text(html, encoding="utf-8")
    print(f"Generated: {OUTPUT_HTML}")
    print(f"Total items: {len(all_records)} (kice2028_37={len(kice_records)}, mocks2022_250={len(mocks_records)})")
    print(f"File size: {OUTPUT_HTML.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
