import json
import os
import re
from collections import defaultdict
from pathlib import Path
import pdfplumber

BASE_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = str(BASE_DIR / "02_curriculum" / "official_pdfs")
CURRICULUM_PDF = os.path.join(RAW_DIR, "[별책9]22개정과학과교육과정.pdf")
LEVELS_PDF = os.path.join(RAW_DIR, "(고)2022개정_11_과학과_성취수준.pdf")
OUT_DIR = str(BASE_DIR / "02_curriculum" / "standards")

DOMAIN_META = [
    {"id": "10통과1-01", "parent_id": "10통과1", "subject": "통합과학1", "domain_number": 1, "domain_name": "과학의 기초"},
    {"id": "10통과1-02", "parent_id": "10통과1", "subject": "통합과학1", "domain_number": 2, "domain_name": "물질과 규칙성"},
    {"id": "10통과1-03", "parent_id": "10통과1", "subject": "통합과학1", "domain_number": 3, "domain_name": "시스템과 상호작용"},
    {"id": "10통과2-01", "parent_id": "10통과2", "subject": "통합과학2", "domain_number": 1, "domain_name": "변화와 다양성"},
    {"id": "10통과2-02", "parent_id": "10통과2", "subject": "통합과학2", "domain_number": 2, "domain_name": "환경과 에너지"},
    {"id": "10통과2-03", "parent_id": "10통과2", "subject": "통합과학2", "domain_number": 3, "domain_name": "과학과 미래 사회"},
]

DOMAIN_BY_SUBJECT_NAME = {
    (d["subject"], d["domain_name"]): d for d in DOMAIN_META
}

# Mapping of 핵심 아이디어 bullet indices (0-based per subject) to domain IDs
CORE_IDEA_DOMAIN_MAP = {
    "통합과학1": [
        "10통과1-01",  # 0: 자연 세계는 시간과 공간을 배경으로...
        "10통과1-02",  # 1: 우주 초기 원소 형성...
        "10통과1-02",  # 2: 자연계에 존재하는 원소에는 규칙성이...
        "10통과1-03",  # 3: 자연계에서 물체의 운동 변화는...
        "10통과1-03",  # 4: 지구계는 기권, 수권...
        "10통과1-03",  # 5: 생명체는 생명 시스템의 기본 단위인...
    ],
    "통합과학2": [
        "10통과2-01",  # 0: 지구와 생명의 역사에 포함된 화학 반응...
        "10통과2-01",  # 1: 지질시대를 통해 지질 구조를 포함한...
        "10통과2-02",  # 2: 생태계 구성 요소 사이의 균형적인...
        "10통과2-02",  # 3: 지구의 기후시스템은...
        "10통과2-02",  # 4: 에너지는 여러 형태로 존재하면서...
        "10통과2-03",  # 5: 인공지능과 로봇이 미래 사회에서...
    ],
}

CURRICULUM_HEADERS = {
    "과학과 교육과정",
    "선택 중심 교육과정 – 공통 과목 -",
    "선택 중심 교육과정 - 공통 과목 -",
}


def clean_ws(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def expand_code_range(code_expr: str) -> list[str]:
    """Expand '[10통과1-03-01∼02]' or '10통과1-03-01' into list of standard IDs."""
    code_expr = code_expr.strip().strip("[]")
    m = re.match(r"^(\d+통과\d+-\d+-)(\d+)[∼~](\d+)$", code_expr)
    if m:
        prefix, start, end = m.group(1), int(m.group(2)), int(m.group(3))
        return [f"{prefix}{i:02d}" for i in range(start, end + 1)]
    return [code_expr]


def strip_curriculum_page_noise(raw_text: str) -> list[str]:
    """Return non-empty content lines with running headers and bare page numbers removed."""
    lines = []
    for line in (raw_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if s in CURRICULUM_HEADERS:
            continue
        if re.fullmatch(r"\d{1,3}", s):
            continue
        lines.append(s)
    return lines


def parse_bullets(lines: list[str]) -> list[str]:
    """Join lines into bullet items starting with '•' or '⋅'."""
    items = []
    cur = []
    for s in lines:
        if s.startswith("•") or s.startswith("⋅"):
            if cur:
                items.append(clean_ws(" ".join(cur)))
            cur = [s[1:].strip()]
        else:
            if cur:
                cur.append(s)
            else:
                cur = [s]
    if cur:
        items.append(clean_ws(" ".join(cur)))
    return [x for x in items if x]


def parse_curriculum_pdf():
    """Extract content systems, domains, standards, inquiry activities, explanations, and considerations."""
    content_systems = {}
    domain_sections = {}
    standards_map = {}

    subject_ranges = [
        ("통합과학1", range(82, 88)),
        ("통합과학2", range(88, 93)),
    ]

    with pdfplumber.open(CURRICULUM_PDF) as pdf:
        for subject, page_nums in subject_ranges:
            # Collect lines tagged with pdf_page
            tagged_lines = []
            for pno in page_nums:
                txt = pdf.pages[pno - 1].extract_text() or ""
                for s in strip_curriculum_page_noise(txt):
                    tagged_lines.append((pno, s))

            # Find start of '<통합과학X>'
            start_idx = 0
            for idx, (_, s) in enumerate(tagged_lines):
                if s == f"<{subject}>":
                    start_idx = idx + 1
                    break
            tagged_lines = tagged_lines[start_idx:]

            # Split between '가. 내용 체계' and '나. 성취기준'
            split_idx = len(tagged_lines)
            for idx, (_, s) in enumerate(tagged_lines):
                if s.startswith("나. 성취기준"):
                    split_idx = idx
                    break

            cs_lines = tagged_lines[:split_idx]
            std_lines = tagged_lines[split_idx + 1 :]

            # --- Parse 가. 내용 체계 ---
            cs_pages = sorted(set(p for p, _ in cs_lines))
            # Extract tables on content system pages for clean knowledge_understanding per domain
            cs_raw_lines = [s for _, s in cs_lines]
            # Parse 핵심 아이디어, 과정·기능, 가치·태도 from text lines
            # Find markers
            core_ideas_lines = []
            proc_lines = []
            val_lines = []
            mode = None
            for s in cs_raw_lines:
                if s.startswith("가. 내용 체계") or s in ("구분", "내용 요소", "범주"):
                    continue
                if "핵심 아이디어" in s:
                    # Sometimes '핵심 아이디어' is in the middle of the bullet list due to vertical centering
                    rest = s.replace("핵심 아이디어", "").strip()
                    if rest:
                        core_ideas_lines.append(rest)
                    mode = "core"
                    continue
                # Stop core_ideas when we hit knowledge/understanding table
                if s.startswith("지식⋅이해") or s.startswith("지식·이해") or any(
                    s.startswith(d["domain_name"]) for d in DOMAIN_META if d["subject"] == subject
                ):
                    mode = "know"
                elif s.startswith("과정⋅기능") or s.startswith("과정·기능"):
                    rest = re.sub(r"^과정[⋅·]기능\s*", "", s).strip()
                    if rest:
                        proc_lines.append(rest)
                    mode = "proc"
                    continue
                elif s.startswith("가치⋅태도") or s.startswith("가치·태도"):
                    rest = re.sub(r"^가치[⋅·]태도\s*", "", s).strip()
                    if rest:
                        val_lines.append(rest)
                    mode = "val"
                    continue

                if mode in (None, "core"):
                    core_ideas_lines.append(s)
                elif mode == "proc":
                    proc_lines.append(s)
                elif mode == "val":
                    val_lines.append(s)

            # In pdfplumber, '핵심 아이디어' label appears halfway down, so lines before '지식⋅이해' are all core_ideas
            core_ideas = parse_bullets(core_ideas_lines)
            # Filter out stray table column headers if any
            core_ideas = [c for c in core_ideas if c not in ("구분 내용 요소 범주",)]
            process_skills = parse_bullets(proc_lines)
            values_attitudes = parse_bullets(val_lines)

            # Extract 지식·이해 per domain using pdfplumber table extraction on cs_pages
            ku_by_domain = defaultdict(list)
            for pno in cs_pages:
                for tbl in pdf.pages[pno - 1].extract_tables({"explicit_vertical_lines": [70.8, 484.5]}):
                    for row in tbl:
                        cells = [clean_ws(c or "") for c in row]
                        for d in DOMAIN_META:
                            if d["subject"] != subject:
                                continue
                            d_compact = d["domain_name"].replace(" ", "")
                            for ci, cell in enumerate(cells):
                                if d_compact in cell.replace(" ", "") and ci + 1 < len(cells):
                                    content_cell = cells[ci + 1]
                                    if content_cell:
                                        for item in content_cell.split("⋅"):
                                            item_c = clean_ws(item)
                                            if item_c:
                                                ku_by_domain[d["id"]].append(item_c)

            content_systems[subject] = {
                "core_ideas": core_ideas,
                "process_skills": process_skills,
                "values_attitudes": values_attitudes,
                "ku_by_domain": dict(ku_by_domain),
                "pages": cs_pages,
            }

            # --- Parse 나. 성취기준 ---
            # Split into domains by '(1) ...', '(2) ...', '(3) ...'
            domain_blocks = []
            cur_dom_name = None
            cur_dom_lines = []
            dom_header_re = re.compile(r"^\((\d+)\)\s+(.+)$")
            for pno, s in std_lines:
                m = dom_header_re.match(s)
                if m and (subject, m.group(2).strip()) in DOMAIN_BY_SUBJECT_NAME:
                    if cur_dom_name is not None:
                        domain_blocks.append((cur_dom_name, cur_dom_lines))
                    cur_dom_name = m.group(2).strip()
                    cur_dom_lines = []
                else:
                    if cur_dom_name is not None:
                        cur_dom_lines.append((pno, s))
            if cur_dom_name is not None:
                domain_blocks.append((cur_dom_name, cur_dom_lines))

            for dom_name, d_lines in domain_blocks:
                dom_meta = DOMAIN_BY_SUBJECT_NAME[(subject, dom_name)]
                dom_id = dom_meta["id"]

                # Split into subsections: standards, <탐구 활동>, (가) 성취기준 해설, (나) 성취기준 적용 시 고려 사항
                sec_mode = "std"
                sec_lines = defaultdict(list)
                for pno, s in d_lines:
                    if s.startswith("<탐구 활동>"):
                        sec_mode = "inquiry"
                        continue
                    elif s.startswith("(가) 성취기준 해설"):
                        sec_mode = "expl"
                        continue
                    elif s.startswith("(나) 성취기준 적용 시 고려 사항"):
                        sec_mode = "cons"
                        continue
                    sec_lines[sec_mode].append((pno, s))

                # 1. Standards
                std_code_re = re.compile(r"^\[(10통과\d+-\d+-\d+)\]\s*(.+)$")
                cur_std_id = None
                cur_std_page = None
                cur_std_parts = []
                dom_std_ids = []

                def flush_std():
                    if cur_std_id:
                        dom_std_ids.append(cur_std_id)
                        standards_map[cur_std_id] = {
                            "id": cur_std_id,
                            "type": "standard",
                            "parent_id": dom_id,
                            "curriculum": "2022 개정",
                            "subject": subject,
                            "domain_name": dom_name,
                            "standard_code": f"[{cur_std_id}]",
                            "standard_text": clean_ws(" ".join(cur_std_parts)),
                            "explanation": None,
                            "standard_pdf_page": cur_std_page,
                            "explanation_pdf_page": None,
                        }

                for pno, s in sec_lines["std"]:
                    m = std_code_re.match(s)
                    if m:
                        flush_std()
                        cur_std_id = m.group(1)
                        cur_std_page = pno
                        cur_std_parts = [m.group(2)]
                    else:
                        if cur_std_id:
                            cur_std_parts.append(s)
                flush_std()

                # 2. Inquiry activities
                inquiry_pages = sorted(set(p for p, _ in sec_lines["inquiry"]))
                inquiry_activities = parse_bullets([s for _, s in sec_lines["inquiry"]])

                # 3. Explanations
                expl_bullets = []
                cur_expl_page = None
                cur_expl_parts = []
                for pno, s in sec_lines["expl"]:
                    if s.startswith("•"):
                        if cur_expl_parts:
                            expl_bullets.append((cur_expl_page, clean_ws(" ".join(cur_expl_parts))))
                        cur_expl_page = pno
                        cur_expl_parts = [s[1:].strip()]
                    else:
                        if cur_expl_parts:
                            cur_expl_parts.append(s)
                if cur_expl_parts:
                    expl_bullets.append((cur_expl_page, clean_ws(" ".join(cur_expl_parts))))

                expl_code_re = re.compile(r"^\[([^\]]+)\]\s*(.+)$")
                for pno, text in expl_bullets:
                    m = expl_code_re.match(text)
                    if not m:
                        continue
                    targets = expand_code_range(m.group(1))
                    expl_body = clean_ws(m.group(2))
                    for tid in targets:
                        if tid in standards_map:
                            standards_map[tid]["explanation"] = expl_body
                            standards_map[tid]["explanation_pdf_page"] = pno
                            if len(targets) > 1:
                                standards_map[tid]["explanation_shared_with"] = targets

                # 4. Considerations
                cons_pages = sorted(set(p for p, _ in sec_lines["cons"]))
                considerations = parse_bullets([s for _, s in sec_lines["cons"]])

                domain_sections[dom_id] = {
                    "standard_ids": dom_std_ids,
                    "inquiry_activities": inquiry_activities,
                    "considerations": considerations,
                    "inquiry_pdf_page": inquiry_pages[0] if len(inquiry_pages) == 1 else inquiry_pages,
                    "considerations_pdf_page": cons_pages[0] if len(cons_pages) == 1 else cons_pages,
                }

    return content_systems, domain_sections, standards_map


def get_table_vertical_bounds(page) -> list[float]:
    """Return left/right table bounds, ignoring full-page decorative banners."""
    xs0 = []
    xs1 = []
    for r in page.rects + page.lines:
        if 70 <= r["x0"] <= 90 and 460 <= r["x1"] <= 485:
            xs0.append(r["x0"])
            xs1.append(r["x1"])
    if xs0 and xs1:
        return [round(min(xs0), 1), round(min(xs1), 1)]
    return [76.1, 472.4]


def parse_levels_pdf():
    """Extract standard-level and domain-level achievement descriptions from 11_과학과_성취수준.pdf."""
    std_levels = defaultdict(dict)
    std_pages = defaultdict(set)
    dom_levels = defaultdict(lambda: defaultdict(dict))
    dom_pages = defaultdict(set)

    cat_map = {
        "지식･이해": "knowledge_understanding",
        "지식·이해": "knowledge_understanding",
        "과정･기능": "process_skills",
        "과정·기능": "process_skills",
        "가치･태도": "values_attitudes",
        "가치·태도": "values_attitudes",
    }

    with pdfplumber.open(LEVELS_PDF) as pdf:
        # 1. 성취기준별 성취수준
        for subject, p_range in [("통합과학1", range(31, 37)), ("통합과학2", range(125, 130))]:
            cur_std_id = None
            cur_lvl = None
            for pno in p_range:
                page = pdf.pages[pno - 1]
                bounds = get_table_vertical_bounds(page)
                for tbl in page.extract_tables({"explicit_vertical_lines": bounds}):
                    if not tbl or len(tbl[0]) < 3:
                        continue
                    for row in tbl:
                        c0 = clean_ws(row[0] or "")
                        c1 = clean_ws(row[1] or "")
                        c2 = clean_ws(row[2] or "")
                        if c0 == "성취기준" or "성취수준" in c0:
                            continue
                        if c0:
                            m = re.search(r"\[(10통과\d+-\d+-\d+)\]", c0)
                            if m:
                                cur_std_id = m.group(1)
                                std_pages[cur_std_id].add(pno)
                        if c1 in ("A", "B", "C", "D", "E"):
                            cur_lvl = c1
                        if cur_std_id and cur_lvl and c2:
                            std_pages[cur_std_id].add(pno)
                            prev = std_levels[cur_std_id].get(cur_lvl, "")
                            std_levels[cur_std_id][cur_lvl] = clean_ws(f"{prev} {c2}") if prev else c2

        # 2. 영역별 성취수준
        for subject, p_range in [("통합과학1", range(37, 45)), ("통합과학2", range(130, 137))]:
            cur_dom_id = None
            cur_lvl = None
            cur_cat = None
            for pno in p_range:
                page = pdf.pages[pno - 1]
                bounds = get_table_vertical_bounds(page)
                for tbl in page.extract_tables({"explicit_vertical_lines": bounds}):
                    if not tbl or len(tbl[0]) < 4:
                        continue
                    for row in tbl:
                        c0 = clean_ws(row[0] or "")
                        c1 = clean_ws(row[1] or "")
                        c2 = clean_ws(row[2] or "")
                        c3 = clean_ws(row[3] or "")
                        if c0 == "영역" or "성취수준" in c1:
                            continue
                        if c0:
                            # Match domain name
                            c0_compact = c0.replace(" ", "")
                            for d in DOMAIN_META:
                                if d["subject"] == subject and d["domain_name"].replace(" ", "") == c0_compact:
                                    cur_dom_id = d["id"]
                                    break
                        if c1 in ("A", "B", "C", "D", "E"):
                            cur_lvl = c1
                        if c2 in cat_map:
                            cur_cat = cat_map[c2]
                        if cur_dom_id and cur_lvl and cur_cat and c3:
                            dom_pages[cur_dom_id].add(pno)
                            prev = dom_levels[cur_dom_id][cur_lvl].get(cur_cat, "")
                            dom_levels[cur_dom_id][cur_lvl][cur_cat] = clean_ws(f"{prev} {c3}") if prev else c3

    return std_levels, std_pages, dom_levels, dom_pages


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    content_systems, domain_sections, standards_map = parse_curriculum_pdf()
    std_levels, std_pages, dom_levels, dom_pages = parse_levels_pdf()

    # Build domains.json
    domains_out = []
    for d in DOMAIN_META:
        did = d["id"]
        subj = d["subject"]
        cs = content_systems[subj]
        sec = domain_sections[did]

        # Map core ideas for this domain
        core_map = CORE_IDEA_DOMAIN_MAP[subj]
        dom_core_ideas = [
            idea for idx, idea in enumerate(cs["core_ideas"])
            if idx < len(core_map) and core_map[idx] == did
        ]

        domains_out.append({
            "id": did,
            "type": "domain",
            "parent_id": d["parent_id"],
            "curriculum": "2022 개정",
            "subject": subj,
            "domain_number": d["domain_number"],
            "domain_name": d["domain_name"],
            "standard_ids": sec["standard_ids"],
            "content_system": {
                "core_ideas": dom_core_ideas,
                "knowledge_understanding": cs["ku_by_domain"].get(did, []),
                "subject_common_process_skills": cs["process_skills"],
                "subject_common_values_attitudes": cs["values_attitudes"],
            },
            "inquiry_activities": sec["inquiry_activities"],
            "considerations": sec["considerations"],
            "domain_achievement_levels": dict(dom_levels[did]),
            "sources": {
                "curriculum": {
                    "file": "[별책9]22개정과학과교육과정.pdf",
                    "content_system_pdf_pages": cs["pages"],
                    "inquiry_pdf_page": sec["inquiry_pdf_page"],
                    "considerations_pdf_page": sec["considerations_pdf_page"],
                },
                "achievement_levels": {
                    "file": "(고)2022개정_11_과학과_성취수준.pdf",
                    "pdf_pages": sorted(dom_pages[did]),
                },
            },
        })

    # Build standards.json
    standards_out = []
    for d in DOMAIN_META:
        for sid in domain_sections[d["id"]]["standard_ids"]:
            s = standards_map[sid]
            lvls = std_levels.get(sid, {})
            pages = sorted(std_pages.get(sid, []))
            item = {
                "id": s["id"],
                "type": "standard",
                "parent_id": s["parent_id"],
                "curriculum": s["curriculum"],
                "subject": s["subject"],
                "domain_name": s["domain_name"],
                "standard_code": s["standard_code"],
                "standard_text": s["standard_text"],
                "explanation": s["explanation"],
                "level_scale": len(lvls),
                "achievement_levels": lvls,
                "sources": {
                    "curriculum": {
                        "file": "[별책9]22개정과학과교육과정.pdf",
                        "standard_pdf_page": s["standard_pdf_page"],
                        "explanation_pdf_page": s["explanation_pdf_page"],
                    },
                    "achievement_levels": {
                        "file": "(고)2022개정_11_과학과_성취수준.pdf",
                        "pdf_page": pages[0] if len(pages) == 1 else pages,
                    },
                },
            }
            if "explanation_shared_with" in s:
                item["explanation_shared_with"] = s["explanation_shared_with"]
            standards_out.append(item)

    domains_path = os.path.join(OUT_DIR, "domains.json")
    standards_path = os.path.join(OUT_DIR, "standards.json")
    with open(domains_path, "w", encoding="utf-8") as f:
        json.dump(domains_out, f, ensure_ascii=False, indent=2)
    with open(standards_path, "w", encoding="utf-8") as f:
        json.dump(standards_out, f, ensure_ascii=False, indent=2)

    print(f"Wrote {len(domains_out)} domains -> {domains_path}")
    print(f"Wrote {len(standards_out)} standards -> {standards_path}")


if __name__ == "__main__":
    main()
