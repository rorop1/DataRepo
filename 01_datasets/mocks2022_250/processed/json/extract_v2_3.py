#!/usr/bin/env python3
"""V2-3 Extraction, Tag Merge & Verification Pipeline for 03_mocks_2022 (250 items).

Reads:
  G:\\내 드라이브\\Data\\processed\\db\\questions.db (exam_id NOT LIKE '2028%')
  G:\\내 드라이브\\Data\\processed\\rubric\\v1\\domains.json
  G:\\내 드라이브\\Data\\processed\\rubric\\v1\\standards.json
  G:\\내 드라이브\\Data\\processed\\rubric\\v2\\v2_3_standard_tags.json
Writes:
  G:\\내 드라이브\\Data\\processed\\rubric\\v2\\v2_3_mocks_2022.json
  G:\\내 드라이브\\Data\\processed\\rubric\\v2\\v2_3_review_queue.md
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import quote

BASE_DIR = Path(__file__).resolve().parents[4]
PROCESSED_DIR = BASE_DIR / "01_datasets" / "mocks2022_250" / "processed"
DB_PATH = PROCESSED_DIR / "db" / "mocks250.db"
V1_DIR = BASE_DIR / "02_curriculum" / "standards"
V2_DIR = PROCESSED_DIR / "json"
FIGURES_SUBDIR = Path("figures")
FIGURES_DIR = PROCESSED_DIR / FIGURES_SUBDIR

TAGS_JSON = V2_DIR / "v2_3_standard_tags.json"
OUT_JSON = V2_DIR / "v2_3_mocks_2022.json"
REVIEW_MD = V2_DIR / "v2_3_review_queue.md"
SCRATCH_DIR = Path(
    r"C:\Users\rorop1\.gemini\antigravity\brain\18844cec-4d77-4322-9f28-2ab237198d8a\scratch"
)

# HWP / PDF math Unicode normalization map (aligned with extract_v2_2.py)
UNICODE_REPLACEMENTS = str.maketrans({
    "": ",",
    "": ".",
    "": "/",
    "": "<",
    "": ">",
    "": "=",
    "": "+",
    "": "-",
    "×": "×",
    "÷": "÷",
    "⋅": "·",
    "∙": "·",
    "󰠐": "|",
    "󰋯": "•",
    "": "•",
    "": "(",
    "": ")",
    "": "l",
    "": "x",
    "": "y",
    "": "z",
    "": "d",
    "": "t",
    "": "v",
    "": "g",
    "": "n",
    "": "p",
    "": "q",
    "": "A",
    "": "B",
    "": "C",
    "": "D",
    "": "E",
    "": "F",
    "": "G",
    "": "H",
    "": "I",
    "": "J",
    "": "K",
    "": "L",
    "": "M",
    "": "N",
    "": "O",
    "": "P",
    "": "Q",
    "": "R",
    "": "S",
    "": "T",
    "": "U",
    "": "V",
    "": "W",
    "": "X",
    "": "Y",
    "": "Z",
    "": "0",
    "": "1",
    "": "2",
    "": "3",
    "": "4",
    "": "5",
    "": "6",
    "": "7",
    "": "8",
    "": "9",
})


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    cleaned = text.translate(UNICODE_REPLACEMENTS)
    lines = [line.rstrip() for line in cleaned.replace("\r\n", "\n").split("\n")]
    return "\n".join(lines).strip()


def make_item_id(exam_id: str, q_num: int) -> str:
    m = re.match(r"^(\d{4})_(\d{2})_고([12])_", exam_id)
    if not m:
        raise ValueError(f"Unexpected exam_id format: {exam_id}")
    return f"mock-{m.group(1)}-{m.group(2)}-g{m.group(3)}-{q_num:02d}"


def parse_raw_text(raw_text: str) -> tuple[str, str, list[str], list[str]]:
    """Return (stem, passage_text, bogi_list, choices_list)."""
    text = normalize_text(raw_text)

    # Split off choices starting at the first ①
    choice_idx = text.find("①")
    if choice_idx != -1:
        before_choices = text[:choice_idx].strip()
        choices_block = text[choice_idx:].strip()
        raw_choices = re.split(r"(?=[①②③④⑤])", choices_block)
        choices = [
            re.sub(r"\s+", " ", c).strip()
            for c in raw_choices
            if c.strip() and c.strip()[0] in "①②③④⑤"
        ]
    else:
        before_choices = text
        choices = []

    # Split off <보기> section if present
    bogi_match = re.search(r"<\s*보\s*기\s*>", before_choices)
    if bogi_match:
        passage_part = before_choices[: bogi_match.start()].strip()
        bogi_block = before_choices[bogi_match.end() :].strip()
        raw_bogi = re.split(r"(?:^|\n)\s*(?=[ㄱㄴㄷㄹ]\.\s)", bogi_block)
        bogi = [
            re.sub(r"\s+", " ", b).strip()
            for b in raw_bogi
            if re.match(r"^[ㄱㄴㄷㄹ]\.\s", b.strip())
        ]
    else:
        passage_part = before_choices
        bogi = []

    # Stem: first line with leading question number removed
    passage_lines = [ln.strip() for ln in passage_part.split("\n") if ln.strip()]
    if passage_lines:
        stem = re.sub(r"^\d+\.\s*", "", passage_lines[0]).strip()
    else:
        stem = ""

    return stem, passage_part, bogi, choices


def load_v1_maps() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    with open(V1_DIR / "standards.json", encoding="utf-8") as f:
        standards = json.load(f)
    std_map = {s["id"]: s for s in standards}
    return std_map, standards


def load_db_rows() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    ctx_rows = cur.execute("SELECT * FROM shared_contexts").fetchall()
    ctx_map = {r["id"]: dict(r) for r in ctx_rows}

    q_rows = cur.execute(
        """
        SELECT * FROM questions
        WHERE exam_id NOT LIKE '2028%'
        ORDER BY exam_id, q_num
        """
    ).fetchall()
    questions = [dict(r) for r in q_rows]
    conn.close()
    return questions, ctx_map


def find_figure_refs(db_id: str, source_pdf: str, page_num: int) -> list[dict[str, Any]]:
    exam_file = Path(source_pdf).name
    matches = sorted(
        p for p in FIGURES_DIR.glob(f"{db_id}_fig*.png") if p.is_file()
    )
    refs: list[dict[str, Any]] = []
    for p in matches:
        rel_path = f"figures/{FIGURES_SUBDIR.name}/{p.name}"
        refs.append({
            "image_path": rel_path,
            "source_file": exam_file,
            "page": page_num,
        })
    return refs


def build_s1_items() -> list[dict[str, Any]]:
    questions, ctx_map = load_db_rows()
    items: list[dict[str, Any]] = []

    for row in questions:
        db_id = row["id"]
        exam_id = row["exam_id"]
        q_num = int(row["q_num"])
        item_id = make_item_id(exam_id, q_num)

        stem, passage_text, bogi, choices = parse_raw_text(row["raw_text"] or "")
        stimuli: list[dict[str, Any]] = []

        shared_ctx_id = row["shared_context_id"]
        if shared_ctx_id and shared_ctx_id in ctx_map:
            ctx = ctx_map[shared_ctx_id]
            stimuli.append({
                "kind": "shared_context",
                "text": normalize_text(ctx["raw_text"]),
                "image_path": ctx["image_path"],
            })

        if passage_text:
            stimuli.append({
                "kind": "passage",
                "text": passage_text,
            })

        fig_refs = find_figure_refs(db_id, row["source_pdf"], int(row["page_num"]))
        exam_file = Path(row["source_pdf"]).name

        item = {
            "id": item_id,
            "type": "assessment",
            "source_type": "edu_office_exam",
            "sub_source": exam_id,
            "domain_ids": [],
            "standard_ids": [],
            "secondary_standard_ids": [],
            "content_area": None,
            "behavior_area": None,
            "item_type": "선다형",
            "score": float(row["points"]) if row["points"] is not None else None,
            "question": {
                "stem": stem,
                "stimuli": stimuli,
                "bogi": bogi,
                "choices": choices,
                "question_image": row["image_path"],
                "has_figure": len(fig_refs) > 0,
                "figure_refs": fig_refs,
            },
            "answer": normalize_text(row["answer"]),
            "intent": normalize_text(row["intent"]),
            "explanation": normalize_text(row["explanation"]),
            "evaluation_elements": [],
            "standard_tagging": None,
            "verified": False,
            "source": {
                "db_id": db_id,
                "exam_id": exam_id,
                "exam_file": exam_file,
                "exam_page": int(row["page_num"]),
                "shared_context_id": shared_ctx_id,
            },
        }
        items.append(item)

    return items


def dump_batches() -> None:
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    _, standards = load_v1_maps()

    std_ref = [
        {
            "id": s["id"],
            "parent_id": s["parent_id"],
            "subject": s["subject"],
            "domain_name": s["domain_name"],
            "standard_text": s["standard_text"],
            "explanation": s["explanation"],
        }
        for s in standards
    ]
    with open(SCRATCH_DIR / "v1_standards_ref.json", "w", encoding="utf-8") as f:
        json.dump(std_ref, f, ensure_ascii=False, indent=2)

    items = build_s1_items()
    choice_issues = [it["id"] for it in items if len(it["question"]["choices"]) != 5]
    missing_fields = [
        it["id"]
        for it in items
        if not it["answer"] or not it["intent"] or not it["explanation"]
    ]
    missing_imgs = []
    for it in items:
        qimg = PROCESSED_DIR / it["question"]["question_image"]
        if not qimg.exists():
            missing_imgs.append(it["question"]["question_image"])
        for fg in it["question"]["figure_refs"]:
            if not (PROCESSED_DIR / fg["image_path"]).exists():
                missing_imgs.append(fg["image_path"])
        for st in it["question"]["stimuli"]:
            if st.get("image_path") and not (PROCESSED_DIR / st["image_path"]).exists():
                missing_imgs.append(st["image_path"])

    print(f"S1 total items: {len(items)}")
    print(f"Choice != 5 issues ({len(choice_issues)}): {choice_issues[:10]}")
    print(f"Missing answer/intent/explanation ({len(missing_fields)}): {missing_fields[:10]}")
    print(f"Missing images ({len(missing_imgs)}): {missing_imgs[:10]}")

    batch_size = 50
    for b_idx in range(5):
        chunk = items[b_idx * batch_size : (b_idx + 1) * batch_size]
        compact = [
            {
                "id": it["id"],
                "db_id": it["source"]["db_id"],
                "exam_id": it["source"]["exam_id"],
                "q_num": int(it["id"].split("-")[-1]),
                "intent": it["intent"],
                "explanation": it["explanation"],
                "stem": it["question"]["stem"],
                "stimuli_text": "\n\n".join(
                    st["text"] for st in it["question"]["stimuli"] if st.get("text")
                ),
                "bogi": it["question"]["bogi"],
                "choices": it["question"]["choices"],
            }
            for it in chunk
        ]
        out_path = SCRATCH_DIR / f"v2_3_batch_{b_idx + 1}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(compact, f, ensure_ascii=False, indent=2)
        print(f"Wrote {out_path.name}: {len(compact)} items")


def build_final_and_review() -> None:
    std_map, _ = load_v1_maps()
    if not TAGS_JSON.exists():
        raise FileNotFoundError(f"Missing tags file: {TAGS_JSON}")

    with open(TAGS_JSON, encoding="utf-8") as f:
        tags_list = json.load(f)
    tags_map = {t["id"]: t for t in tags_list}

    items = build_s1_items()
    for it in items:
        t = tags_map.get(it["id"])
        if not t:
            raise KeyError(f"Missing tag entry for {it['id']}")
        std_ids = t["standard_ids"]
        dom_ids: list[str] = []
        for sid in std_ids:
            if sid not in std_map:
                raise ValueError(f"Invalid standard_id {sid} on {it['id']}")
            pid = std_map[sid]["parent_id"]
            if pid not in dom_ids:
                dom_ids.append(pid)

        it["standard_ids"] = std_ids
        it["secondary_standard_ids"] = t.get("secondary_standard_ids", [])
        it["domain_ids"] = dom_ids
        it["standard_tagging"] = {
            "method": "llm_grounded",
            "confidence": t["confidence"],
            "rationale": t["rationale"],
        }

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    print(f"Wrote {OUT_JSON} ({len(items)} items)")

    review_items = [
        it
        for it in items
        if it["standard_tagging"]["confidence"] in {"medium", "low"}
    ]
    lines = [
        "# V2-3 학평 250문항 성취기준 매핑 검수 큐 (`medium` / `low`)",
        "",
        f"- 전체 문항: {len(items)}건",
        f"- 검수 대상(`medium`/`low`): **{len(review_items)}건**",
        "",
        "---",
        "",
    ]
    for idx, it in enumerate(review_items, start=1):
        st = it["standard_tagging"]
        stds = ", ".join(f"`{s}`" for s in it["standard_ids"])
        secs = ", ".join(f"`{a}`" for a in it["secondary_standard_ids"])
        intent_clean = it["intent"].replace("\n", " ")
        rat_clean = st["rationale"].replace("\n", " ")

        rel_qimg = f"../../{it['question']['question_image']}"
        encoded_qimg = quote(rel_qimg, safe="/")
        abs_qimg_uri = "file:///" + quote(
            (PROCESSED_DIR / it["question"]["question_image"]).as_posix(), safe="/:"
        )

        lines.extend([
            f"### {idx}. `{it['id']}` (`{it['source']['db_id']}`)",
            "",
            f"- **출제의도(`intent`):** {intent_clean}",
            f"- **1차 매핑(`standard_ids`):** {stds} · **확신도:** `{st['confidence']}`",
            f"- **부 성취기준(`secondary_standard_ids`):** {secs}",
            f"- **판단 근거:** {rat_clean}",
            f"- **원본 파일:** [{it['source']['db_id']}.png]({abs_qimg_uri})",
            "",
            f"![{it['id']}]({encoded_qimg})",
            "",
        ])

        for stim in it["question"]["stimuli"]:
            if stim.get("kind") == "shared_context" and stim.get("image_path"):
                rel_ctx = f"../../{stim['image_path']}"
                encoded_ctx = quote(rel_ctx, safe="/")
                lines.extend([
                    f"**공통 지문 이미지 (`{it['source']['shared_context_id']}`):**",
                    "",
                    f"![{it['source']['shared_context_id']}]({encoded_ctx})",
                    "",
                ])

        lines.extend(["---", ""])

    with open(REVIEW_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {REVIEW_MD} ({len(review_items)} review items)")


def verify_output() -> None:
    std_map, _ = load_v1_maps()
    with open(OUT_JSON, encoding="utf-8") as f:
        items = json.load(f)

    assert len(items) == 250, f"Expected 250 items, got {len(items)}"
    ids = [it["id"] for it in items]
    assert len(set(ids)) == 250, "Duplicate item IDs found"

    conf_counter: Counter[str] = Counter()
    for it in items:
        assert it["behavior_area"] is None, f"{it['id']}: behavior_area must be None"
        assert it["content_area"] is None, f"{it['id']}: content_area must be None"
        assert it["verified"] is False, f"{it['id']}: verified must be False"
        assert it["answer"], f"{it['id']}: empty answer"
        assert it["intent"], f"{it['id']}: empty intent"
        assert it["explanation"], f"{it['id']}: empty explanation"
        assert len(it["question"]["choices"]) == 5, (
            f"{it['id']}: expected 5 choices, got {len(it['question']['choices'])}"
        )

        std_ids = it["standard_ids"]
        assert len(std_ids) >= 1, f"{it['id']}: empty standard_ids"
        expected_doms: list[str] = []
        for sid in std_ids:
            assert sid in std_map, f"{it['id']}: invalid standard_id {sid}"
            pid = std_map[sid]["parent_id"]
            if pid not in expected_doms:
                expected_doms.append(pid)
        assert set(it["domain_ids"]) == set(expected_doms), (
            f"{it['id']}: domain_ids mismatch {it['domain_ids']} != {expected_doms}"
        )

        tagging = it["standard_tagging"]
        conf = tagging["confidence"]
        assert conf in {"high", "medium", "low"}, f"{it['id']}: invalid confidence {conf}"
        conf_counter[conf] += 1
        secs = it["secondary_standard_ids"]
        assert isinstance(secs, list), f"{it['id']}: secondary_standard_ids must be list"
        if conf in {"medium", "low"}:
            assert len(secs) >= 1, f"{it['id']}: medium/low requires secondary_standard_ids"
        for sid in secs:
            assert sid in std_map, f"{it['id']}: invalid secondary standard_id {sid}"
            assert sid not in std_ids, f"{it['id']}: secondary {sid} overlaps standard_ids"

        qimg = PROCESSED_DIR / it["question"]["question_image"]
        assert qimg.exists(), f"{it['id']}: missing question_image {qimg}"
        for fg in it["question"]["figure_refs"]:
            fpath = PROCESSED_DIR / fg["image_path"]
            assert fpath.exists(), f"{it['id']}: missing figure {fpath}"
        for st in it["question"]["stimuli"]:
            if st.get("image_path"):
                spath = PROCESSED_DIR / st["image_path"]
                assert spath.exists(), f"{it['id']}: missing shared_context image {spath}"

    print(
        f"VERIFICATION PASSED: {len(items)} items, 100% V1 ID match, "
        f"all image files present, confidence={dict(conf_counter)}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="V2-3 Mocks 2022 pipeline")
    parser.add_argument("--dump-batches", action="store_true", help="Dump S1 batches")
    parser.add_argument("--verify-only", action="store_true", help="Verify final JSON")
    args = parser.parse_args()

    if args.dump_batches:
        dump_batches()
    elif args.verify_only:
        verify_output()
    else:
        build_final_and_review()
        verify_output()


if __name__ == "__main__":
    main()
