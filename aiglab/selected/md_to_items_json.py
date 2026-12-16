#!/usr/bin/env python3
"""Deterministic Markdown -> AIGLab v4 JSON converter, validator, and migrator.

Zero LLM involvement. Uses pure Python standard library so conversion is 100%
reproducible across environments. Follows `ITEM_PROTOCOL.md` in the same folder.
"""

from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

SELECTED_DIR = Path(__file__).resolve().parent
SELECTED_JSON_PATH = SELECTED_DIR / "selected_items_v4.json"
BLUEPRINT_JSON_PATH = SELECTED_DIR / "mock_blueprint_25q_v1.json"

CIRCLED_CHOICES = ("①", "②", "③", "④", "⑤")
VALID_SCORES = {1.5, 2.0, 2.5}
REQUIRED_FM_KEYS = (
    "id",
    "title",
    "created_at",
    "category",
    "expected_q_num",
    "actual_q_num",
    "score",
    "page",
    "slot_id",
    "primary_standard",
    "domain_num",
    "dci_primary",
    "seed_items",
    "target_profile",
    "intent",
    "audit_status",
)
REQUIRED_PROFILE_KEYS = (
    "sp_primary",
    "hops",
    "pat_6way",
    "cross_panel_link",
    "hidden_masking",
    "b_tags",
)


# ---------------------------------------------------------------------------
# Pure-Python deterministic YAML subset parser (frontmatter)
# ---------------------------------------------------------------------------

def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if val in ("null", "Null", "NULL", "~", ""):
        return None
    if val in ("true", "True"):
        return True
    if val in ("false", "False"):
        return False
    if val == "[]":
        return []
    if val == "{}":
        return {}
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    if re.fullmatch(r"-?\d+\.\d+", val):
        return float(val)
    return val


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split and parse YAML frontmatter from a Markdown document."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening '---' YAML frontmatter delimiter.")

    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError("Missing closing '---' YAML frontmatter delimiter.")

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")

    data: dict[str, Any] = {}
    i = 0
    while i < len(fm_lines):
        raw_line = fm_lines[i]
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent != 0:
            raise ValueError(f"Unexpected indentation at frontmatter line {i + 2}: {raw_line!r}")

        if ":" not in stripped:
            raise ValueError(f"Expected 'key: value' at frontmatter line {i + 2}: {raw_line!r}")
        key, rest = stripped.split(":", 1)
        key = key.strip()
        rest = rest.strip()

        if rest != "":
            data[key] = _parse_scalar(rest)
            i += 1
            continue

        # Block value (list or nested mapping)
        i += 1
        block_lines: list[tuple[int, str]] = []
        while i < len(fm_lines):
            nxt = fm_lines[i]
            nxt_stripped = nxt.strip()
            if not nxt_stripped or nxt_stripped.startswith("#"):
                i += 1
                continue
            nxt_indent = len(nxt) - len(nxt.lstrip(" "))
            if nxt_indent == 0:
                break
            block_lines.append((nxt_indent, nxt_stripped))
            i += 1

        if not block_lines:
            data[key] = None
        elif block_lines[0][1].startswith("- "):
            items: list[Any] = []
            for _, bl in block_lines:
                if not bl.startswith("- "):
                    raise ValueError(f"Invalid list item under '{key}': {bl!r}")
                items.append(_parse_scalar(bl[2:]))
            data[key] = items
        else:
            nested: dict[str, Any] = {}
            j = 0
            while j < len(block_lines):
                b_indent, bl = block_lines[j]
                if ":" not in bl:
                    raise ValueError(f"Invalid nested key under '{key}': {bl!r}")
                nk, nv = bl.split(":", 1)
                nk = nk.strip()
                nv = nv.strip()
                if nv != "":
                    nested[nk] = _parse_scalar(nv)
                    j += 1
                else:
                    j += 1
                    sub_list: list[Any] = []
                    while j < len(block_lines) and block_lines[j][0] > b_indent:
                        s_line = block_lines[j][1]
                        if not s_line.startswith("- "):
                            raise ValueError(f"Invalid nested list item under '{key}.{nk}': {s_line!r}")
                        sub_list.append(_parse_scalar(s_line[2:]))
                        j += 1
                    nested[nk] = sub_list
            data[key] = nested

    return data, body


# ---------------------------------------------------------------------------
# Deterministic Markdown body parser
# ---------------------------------------------------------------------------

def _split_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current_name: str | None = None
    buf: list[str] = []
    for line in body.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            if current_name is not None:
                sections[current_name] = "\n".join(buf).strip()
            current_name = m.group(1).strip()
            buf = []
        else:
            if current_name is not None:
                buf.append(line)
    if current_name is not None:
        sections[current_name] = "\n".join(buf).strip()
    return sections


def _parse_question_section(q_text: str) -> dict[str, Any]:
    lines = q_text.splitlines()

    # 1) Extract figure_description blockquotes (> **[그림 설명]** ...)
    fig_descs: list[str] = []
    cleaned_lines: list[str] = []
    for line in lines:
        m_fig = re.match(r"^>\s*\*\*\[그림 설명\]\*\*\s*(.+)$", line.strip())
        if m_fig:
            fig_descs.append(m_fig.group(1).strip())
        else:
            cleaned_lines.append(line)
    figure_description = "\n".join(fig_descs)

    # 2) Extract choices (① ~ ⑤) from the bottom
    choices: list[str] = []
    choice_start_idx: int | None = None
    for idx, line in enumerate(cleaned_lines):
        s = line.strip()
        if any(s.startswith(c) for c in CIRCLED_CHOICES):
            if choice_start_idx is None:
                choice_start_idx = idx
            # Handle either one-per-line or inline choices
            found = re.findall(r"([①②③④⑤][^①②③④⑤]+)", s)
            for f in found:
                choices.append(f.strip())

    if choice_start_idx is None:
        raise ValueError("Choices (①~⑤) not found in '## 문항' section.")
    if len(choices) != 5:
        raise ValueError(f"Expected exactly 5 choices (①~⑤), got {len(choices)}: {choices}")
    for expected_mark, ch in zip(CIRCLED_CHOICES, choices):
        if not ch.startswith(expected_mark):
            raise ValueError(f"Choice order mismatch: expected '{expected_mark}', got {ch!r}")

    before_choices = cleaned_lines[:choice_start_idx]

    # 3) Extract <보기> block if present
    bogi: list[str] = []
    bogi_header_idx: int | None = None
    for idx, line in enumerate(before_choices):
        if re.match(r"^\*\*`?<보기>`?\*\*$", line.strip()) or line.strip() in ("<보기>", "`<보기>`"):
            bogi_header_idx = idx
            break

    if bogi_header_idx is not None:
        for line in before_choices[bogi_header_idx + 1 :]:
            s = line.strip()
            if not s:
                continue
            bogi.append(s)
        if not bogi:
            raise ValueError("'<보기>' header found but no bogi items listed.")
        pre_bogi_lines = before_choices[:bogi_header_idx]
    else:
        pre_bogi_lines = before_choices

    # 4) Split stem (last non-empty paragraph before <보기>/choices) vs stimuli passage
    pre_text = "\n".join(pre_bogi_lines).strip()
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", pre_text) if p.strip()]
    if not paragraphs:
        raise ValueError("Empty question content before <보기>/choices.")

    if len(paragraphs) == 1:
        stem = paragraphs[0]
        passage_text = paragraphs[0]
    else:
        stem = paragraphs[-1]
        passage_text = "\n\n".join(paragraphs[:-1])

    # Normalize markdown bold/backtick artifacts in stem cleanly without altering scientific notation
    stem_clean = stem.replace("`<보기>`", "<보기>")

    return {
        "stem": stem_clean,
        "stimuli": [{"kind": "passage", "text": passage_text}],
        "bogi": bogi,
        "choices": choices,
        "figure_description": figure_description,
    }


def _parse_answer_section(a_text: str) -> tuple[str, str]:
    answer_mark: str | None = None
    expl_lines: list[str] = []
    in_expl = False

    for line in a_text.splitlines():
        s = line.strip()
        if not in_expl:
            m_ans = re.match(r"^-\s*\*\*정답:\*\*\s*(.+)$", s)
            if m_ans:
                marks = re.findall(r"[①②③④⑤]", m_ans.group(1))
                if len(marks) != 1:
                    raise ValueError(f"Expected exactly 1 circled answer mark in {s!r}, found {marks}")
                answer_mark = marks[0]
                continue
            if re.match(r"^-\s*\*\*해설:\*\*", s):
                in_expl = True
                rest = re.sub(r"^-\s*\*\*해설:\*\*\s*", "", s).strip()
                if rest:
                    expl_lines.append(rest)
                continue
        else:
            if not s:
                continue
            # Clean leading markdown bullet `- `
            cleaned = re.sub(r"^-\s+", "", s)
            cleaned = cleaned.replace("**", "")
            expl_lines.append(cleaned)

    if answer_mark is None:
        raise ValueError("Missing '- **정답:** ①~⑤' line in '## 정답 및 해설'.")
    if not expl_lines:
        raise ValueError("Missing '- **해설:**' content in '## 정답 및 해설'.")

    return answer_mark, "\n".join(expl_lines)


# ---------------------------------------------------------------------------
# Strict validator & canonical record builder
# ---------------------------------------------------------------------------

def validate_and_build_item(md_path: Path, dataset: str = "aiglab_candidate") -> dict[str, Any]:
    raw_text = md_path.read_text(encoding="utf-8")
    fm, body = parse_frontmatter(raw_text)

    # Check required frontmatter keys
    missing = [k for k in REQUIRED_FM_KEYS if k not in fm]
    if missing:
        raise ValueError(f"{md_path.name}: missing required frontmatter keys: {missing}")

    profile = fm["target_profile"]
    if not isinstance(profile, dict):
        raise ValueError(f"{md_path.name}: 'target_profile' must be a mapping.")
    missing_p = [k for k in REQUIRED_PROFILE_KEYS if k not in profile]
    if missing_p:
        raise ValueError(f"{md_path.name}: missing target_profile keys: {missing_p}")

    expected_q = fm["expected_q_num"]
    actual_q = fm["actual_q_num"]
    if not isinstance(expected_q, int) or not (1 <= expected_q <= 25):
        raise ValueError(f"{md_path.name}: expected_q_num must be int 1..25, got {expected_q!r}")
    if actual_q is not None and (not isinstance(actual_q, int) or not (1 <= actual_q <= 25)):
        raise ValueError(f"{md_path.name}: actual_q_num must be int 1..25 or null, got {actual_q!r}")

    score = float(fm["score"])
    if score not in VALID_SCORES:
        raise ValueError(f"{md_path.name}: score must be one of {sorted(VALID_SCORES)}, got {score!r}")

    sections = _split_sections(body)
    for req_sec in ("문항", "정답 및 해설"):
        if req_sec not in sections:
            raise ValueError(f"{md_path.name}: missing required section '## {req_sec}'")

    q_json = _parse_question_section(sections["문항"])
    answer_mark, explanation = _parse_answer_section(sections["정답 및 해설"])

    derived_q_num = actual_q if actual_q is not None else expected_q

    return {
        "id": fm["id"],
        "dataset": dataset,
        "sub_source": f"{fm['created_at']}_{dataset}",
        "exam_id": "mock-2028-aiglab-01",
        "expected_q_num": expected_q,
        "actual_q_num": actual_q,
        "q_num": derived_q_num,
        "score": score,
        "page": int(fm["page"]),
        "slot_id": fm["slot_id"],
        "alt_placements": [],
        "image_path": None,
        "source_md": md_path.name,
        "title": fm["title"],
        "category": fm["category"],
        "primary_standard": fm["primary_standard"],
        "secondary_standards": fm.get("secondary_standards") or [],
        "domain_num": int(fm["domain_num"]),
        "dci_primary": fm["dci_primary"],
        "dci_secondary": fm.get("dci_secondary") or [],
        "sp_primary": profile["sp_primary"],
        "hops": int(profile["hops"]),
        "pat_6way": profile["pat_6way"],
        "b_tags": profile["b_tags"],
        "cross_panel_link": int(profile["cross_panel_link"]),
        "hidden_masking": float(profile["hidden_masking"]),
        "question_json": q_json,
        "answer_json": answer_mark,
        "intent": fm["intent"],
        "explanation": explanation,
        "provenance": {
            "seed_items": fm["seed_items"],
            "reference_items": fm.get("reference_items") or [],
            "audit_status": fm["audit_status"],
        },
    }


# ---------------------------------------------------------------------------
# Migration & merge helpers for selected/ JSON files
# ---------------------------------------------------------------------------

def _reorder_item_keys(item: dict[str, Any]) -> dict[str, Any]:
    """Place expected_q_num, actual_q_num, q_num cleanly near top of item."""
    ordered: dict[str, Any] = {}
    lead_keys = (
        "id",
        "dataset",
        "sub_source",
        "exam_id",
        "expected_q_num",
        "actual_q_num",
        "q_num",
    )
    for k in lead_keys:
        if k in item:
            ordered[k] = item[k]
    for k, v in item.items():
        if k not in ordered:
            ordered[k] = v
    return ordered


def migrate_existing_jsons() -> dict[str, Any]:
    """Add expected_q_num and actual_q_num deterministically to selected JSONs."""
    summary: dict[str, Any] = {}

    # 1) selected_items_v4.json — items already merged into selected/ get expected == actual
    if SELECTED_JSON_PATH.exists():
        sel_data = json.loads(SELECTED_JSON_PATH.read_text(encoding="utf-8"))
        new_items = []
        for it in sel_data.get("items", []):
            q = it.get("actual_q_num") or it.get("q_num")
            exp_q = it.get("expected_q_num") or q
            it["expected_q_num"] = exp_q
            it["actual_q_num"] = q
            it["q_num"] = q
            new_items.append(_reorder_item_keys(it))
        sel_data["items"] = new_items
        sel_data["item_count"] = len(new_items)
        SELECTED_JSON_PATH.write_text(
            json.dumps(sel_data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        summary["selected_items_v4.json"] = [
            {
                "id": it["id"],
                "expected_q_num": it["expected_q_num"],
                "actual_q_num": it["actual_q_num"],
            }
            for it in new_items
        ]

    # 2) mock_blueprint_25q_v1.json — locked -> actual == expected, planned -> actual = null
    if BLUEPRINT_JSON_PATH.exists():
        bp_data = json.loads(BLUEPRINT_JSON_PATH.read_text(encoding="utf-8"))
        locked_count = 0
        planned_count = 0
        new_qs = []
        for q_entry in bp_data.get("questions", []):
            q_num = q_entry["q_num"]
            status = q_entry.get("status", "planned")
            exp_q = q_entry.get("expected_q_num", q_num)
            if status == "locked":
                act_q = q_entry.get("actual_q_num") or q_num
                locked_count += 1
            else:
                act_q = None
                planned_count += 1
            ordered_q: dict[str, Any] = {
                "q_num": q_num,
                "expected_q_num": exp_q,
                "actual_q_num": act_q,
            }
            for k, v in q_entry.items():
                if k not in ordered_q:
                    ordered_q[k] = v
            new_qs.append(ordered_q)
        bp_data["questions"] = new_qs
        BLUEPRINT_JSON_PATH.write_text(
            json.dumps(bp_data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        summary["mock_blueprint_25q_v1.json"] = {
            "total": len(new_qs),
            "locked (expected==actual)": locked_count,
            "planned (actual=null)": planned_count,
        }

    return summary


def merge_into_selected(md_path: Path, actual_q: int) -> dict[str, Any]:
    """Validate an .md file and deterministically merge it into selected_items_v4.json."""
    item = validate_and_build_item(md_path, dataset="aiglab_selected")
    item["actual_q_num"] = actual_q
    item["q_num"] = actual_q
    item = _reorder_item_keys(item)

    if SELECTED_JSON_PATH.exists():
        sel_data = json.loads(SELECTED_JSON_PATH.read_text(encoding="utf-8"))
    else:
        sel_data = {
            "schema_version": "aiglab_items_v4_compatible",
            "created_at": str(date.today()),
            "compatible_with": [
                "vector_toolkit/data/unified_v4_287.db",
                "vector_toolkit/data/slot_clusters_v1.json",
                "rank4_studio/canonical_item.py",
            ],
            "item_count": 0,
            "items": [],
        }

    existing_items = sel_data.get("items", [])
    for ex in existing_items:
        if ex["id"] == item["id"]:
            raise ValueError(f"Duplicate item id already in selected_items_v4.json: {item['id']}")
        if ex.get("actual_q_num") == actual_q:
            raise ValueError(f"actual_q_num={actual_q} is already occupied by {ex['id']}")

    existing_items.append(item)
    sel_data["items"] = existing_items
    sel_data["item_count"] = len(existing_items)
    SELECTED_JSON_PATH.write_text(
        json.dumps(sel_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return item


def _expand_paths(patterns: list[str]) -> list[Path]:
    paths: list[Path] = []
    for pat in patterns:
        matched = sorted(glob.glob(pat))
        if matched:
            paths.extend(Path(m) for m in matched)
        else:
            p = Path(pat)
            if not p.exists():
                raise FileNotFoundError(f"Path not found: {pat}")
            paths.append(p)
    return paths


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Deterministic Markdown -> AIGLab v4 JSON converter & validator."
    )
    parser.add_argument("--validate", nargs="+", metavar="MD", help="Validate .md files against ITEM_PROTOCOL.md")
    parser.add_argument("--convert", nargs="+", metavar="MD", help="Convert .md files to v4 JSON")
    parser.add_argument("--out", type=Path, default=None, help="Output JSON path for --convert (default: stdout)")
    parser.add_argument("--migrate-existing", action="store_true", help="Add expected_q_num/actual_q_num to existing selected JSONs")
    parser.add_argument("--merge-into-selected", type=Path, default=None, help="Merge one validated .md into selected_items_v4.json")
    parser.add_argument("--actual-q", type=int, default=None, help="Actual question number (1..25) for --merge-into-selected")

    args = parser.parse_args()

    if args.migrate_existing:
        summary = migrate_existing_jsons()
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.validate:
        paths = _expand_paths(args.validate)
        errors = 0
        for p in paths:
            try:
                it = validate_and_build_item(p)
                print(
                    f"[OK] {p.name} | id={it['id']} | expected_q={it['expected_q_num']} "
                    f"| actual_q={it['actual_q_num']} | std={it['primary_standard']} "
                    f"| ans={it['answer_json']} | bogi={len(it['question_json']['bogi'])} "
                    f"| choices={len(it['question_json']['choices'])}"
                )
            except Exception as exc:
                errors += 1
                print(f"[FAIL] {p.name}: {exc}", file=sys.stderr)
        return 1 if errors else 0

    if args.convert:
        paths = _expand_paths(args.convert)
        items = [validate_and_build_item(p) for p in paths]
        bundle = {
            "schema_version": "aiglab_items_v4_compatible",
            "created_at": str(date.today()),
            "compatible_with": [
                "vector_toolkit/data/unified_v4_287.db",
                "vector_toolkit/data/slot_clusters_v1.json",
                "rank4_studio/canonical_item.py",
            ],
            "item_count": len(items),
            "items": items,
        }
        payload = json.dumps(bundle, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            args.out.write_text(payload, encoding="utf-8")
            print(f"[WROTE] {args.out} ({len(items)} items)")
        else:
            print(payload)
        return 0

    if args.merge_into_selected:
        if args.actual_q is None:
            parser.error("--merge-into-selected requires --actual-q <1..25>")
        item = merge_into_selected(args.merge_into_selected, args.actual_q)
        print(f"[MERGED] {item['id']} -> actual_q_num={item['actual_q_num']} in {SELECTED_JSON_PATH}")
        return 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
