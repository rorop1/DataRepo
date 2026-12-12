#!/usr/bin/env python3
"""Lossless Canonical Item Serializer (Single Source of Truth).

Guarantees zero silent drops when reading DB `question_json` or generated `b2_draft.json`.
Instead of a brittle read-whitelist that silently ignores new keys (e.g. table `rows`,
dialogue `lines`, `notes`), this module uses an explicit metadata/answer drop-list and
automatically preserves ALL remaining content fields.
"""

from __future__ import annotations

import json
import unicodedata
from typing import Any

# Non-content metadata keys intentionally excluded from prompts/blind-judge
META_DROP_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "exam_id",
        "q_num",
        "score",
        "dataset",
        "sub_source",
        "source_pdf",
        "source_file",
        "page",
        "question_image",
        "image_path",
        "figure_refs",
        "visual_grade",
        "has_figure",
        "verified",
        "source_meta_json",
        "extraction_notes",
    }
)

# Answer / solution / self-tag keys stripped in blind mode (include_answer=False)
ANSWER_AND_TAG_DROP_KEYS: frozenset[str] = frozenset(
    {
        "answer",
        "answer_json",
        "correct_choice",
        "correct_option",
        "key",
        "solution_steps",
        "distractor_mechanisms",
        "explanation",
        "rationale",
        "intent",
        "intended_solution_path",
        "target_misconceptions",
        "v3_19d",
        "pat_6way",
        "pat",
        "hops",
        "b_tags",
        "b_multi_panel",
        "multi_panel",
        "cross_panel_link",
        "cross",
        "hidden_masking",
        "mask",
        "assigned_sp",
        "primary_standard",
        "dci_row",
        "sp_col",
    }
)

_KNOWN_CONTENT_KEYS: frozenset[str] = frozenset(
    {
        "stem",
        "stimuli",
        "stimulus_blocks",
        "stimulus",
        "figure_description",
        "figure_specs",
        "bogi",
        "choices",
    }
)


def _format_table_rows(rows: list[Any], title: str = "") -> str:
    cols: list[str] = []
    for r in rows:
        if isinstance(r, dict):
            for k in r.keys():
                if k not in cols:
                    cols.append(k)
    if not cols:
        body = "\n".join(str(r) for r in rows if str(r).strip())
    else:
        lines = [
            "| " + " | ".join(str(c) for c in cols) + " |",
            "| " + " | ".join(["---"] * len(cols)) + " |",
        ]
        for r in rows:
            if isinstance(r, dict):
                lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
            else:
                lines.append(str(r))
        body = "\n".join(lines)
    return f"[{title}]\n{body}" if title else body


def _format_dialogue_lines(lines: list[Any], title: str = "") -> str:
    out: list[str] = []
    for ln in lines:
        if isinstance(ln, dict):
            spk = str(ln.get("speaker") or "").strip()
            ut = str(ln.get("text") or "").strip()
            extra = {k: v for k, v in ln.items() if k not in ("speaker", "text") and v not in (None, "", [], {})}
            base = f"{spk}: {ut}" if spk else ut
            if extra:
                base = f"{base} ({json.dumps(extra, ensure_ascii=False)})"
            if base.strip():
                out.append(base)
        elif str(ln).strip():
            out.append(str(ln).strip())
    body = "\n".join(out)
    return f"[{title}]\n{body}" if title else body


def serialize_stimulus_block(block: Any) -> str:
    """Losslessly serialize a single stimulus/figure block (str, table, dialogue, or arbitrary dict)."""
    if block is None:
        return ""
    if isinstance(block, str):
        return block.strip()
    if isinstance(block, list):
        parts = [serialize_stimulus_block(x) for x in block]
        return "\n".join(p for p in parts if p)
    if not isinstance(block, dict):
        return str(block).strip()

    title = str(block.get("title") or "").strip()
    consumed: set[str] = {"kind", "title"}
    parts: list[str] = []

    if block.get("text") not in (None, ""):
        txt = str(block["text"]).strip()
        parts.append(f"[{title}]\n{txt}" if title else txt)
        consumed.add("text")

    if isinstance(block.get("rows"), list) and block["rows"]:
        parts.append(_format_table_rows(block["rows"], title="" if parts else title))
        consumed.add("rows")

    if isinstance(block.get("lines"), list) and block["lines"]:
        parts.append(_format_dialogue_lines(block["lines"], title="" if parts else title))
        consumed.add("lines")

    # Catch-all for ANY other unexpected keys (e.g. markdown, caption, headers, cells, content)
    for k, v in block.items():
        if k in consumed or k in META_DROP_KEYS:
            continue
        if v in (None, "", [], {}):
            continue
        val_str = serialize_stimulus_block(v) if isinstance(v, (dict, list)) else str(v).strip()
        if val_str:
            parts.append(f"[{k}] {val_str}")

    return "\n".join(p for p in parts if p)


def _normalize_list_field(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [raw.strip()] if raw.strip() else []
    if isinstance(raw, list):
        out: list[str] = []
        for x in raw:
            s = serialize_stimulus_block(x)
            if s:
                out.append(s)
        return out
    if isinstance(raw, dict):
        s = serialize_stimulus_block(raw)
        return [s] if s else []
    s = str(raw).strip()
    return [s] if s else []


def extract_canonical_item(
    item: dict[str, Any],
    *,
    include_answer: bool = False,
    exclude_fields: set[str] | frozenset[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Convert any DB `question_json` or generated `b2_draft.json` into a single lossless schema.

    - Useless DB/file metadata (`META_DROP_KEYS`) is always excluded.
    - Answer/solution/tag keys (`ANSWER_AND_TAG_DROP_KEYS`) are excluded when `include_answer=False`.
    - Callers can mask any additional fields via `exclude_fields` (e.g. `("choices",)` or `("extra_fields",)`).
    - Any unrecognized meaningful content key is preserved in `extra_fields` rather than silently dropped.
    """
    if not isinstance(item, dict):
        return {"stimulus": [], "figure_specs": [], "stem": "", "bogi": [], "choices": []}

    extra_drop = frozenset(exclude_fields)
    drop_set = (META_DROP_KEYS if include_answer else (META_DROP_KEYS | ANSWER_AND_TAG_DROP_KEYS)) | extra_drop

    # 1. Stimuli (supports DB `stimuli`, draft `stimulus_blocks`, or normalized `stimulus`)
    stimulus: list[str] = []
    if "stimulus" not in extra_drop:
        for k in ("stimuli", "stimulus_blocks", "stimulus"):
            if k in item and item[k] and k not in extra_drop:
                stimulus.extend(_normalize_list_field(item[k]))

    # 2. Figure specs / descriptions
    figure_specs: list[str] = []
    if "figure_specs" not in extra_drop:
        for k in ("figure_description", "figure_specs"):
            if k in item and item[k] and k not in extra_drop:
                figure_specs.extend(_normalize_list_field(item[k]))

    stem = "" if "stem" in extra_drop else str(item.get("stem") or "").strip()
    bogi = [] if "bogi" in extra_drop else _normalize_list_field(item.get("bogi"))
    choices = [] if "choices" in extra_drop else _normalize_list_field(item.get("choices"))

    # 3. Residual Catch-All: preserve ANY non-dropped meaningful key not already handled above
    extra_fields: dict[str, Any] = {}
    if "extra_fields" not in extra_drop:
        for k, v in item.items():
            if k in _KNOWN_CONTENT_KEYS or k in drop_set:
                continue
            if v in (None, "", [], {}):
                continue
            extra_fields[k] = v

    out: dict[str, Any] = {
        "stimulus": stimulus,
        "figure_specs": figure_specs,
        "stem": stem,
        "bogi": bogi,
        "choices": choices,
    }
    if extra_fields:
        out["extra_fields"] = extra_fields
    for k in extra_drop:
        out.pop(k, None)
    return out


def to_blind_dict(item: dict[str, Any]) -> dict[str, Any]:
    """Lossless blind-judge / blind-solve dict with identical schema for DB and generated items."""
    return extract_canonical_item(item, include_answer=False)


def to_donor_dict(card: dict[str, Any]) -> dict[str, Any]:
    """Lossless donor card for Author prompt injection (NO truncation, full stimuli/figures)."""
    q = card.get("question_json") if isinstance(card.get("question_json"), dict) else card
    canon = extract_canonical_item(q, include_answer=False)
    out: dict[str, Any] = {
        "tier": card.get("source_tier", "unknown"),
        **canon,
    }
    if card.get("id"):
        out["id"] = str(card["id"])
    return out


def to_plain_text(item: dict[str, Any], *, normalize_nfkc: bool = False) -> str:
    """Lossless human-readable plain text (no dict key noise) for Jaccard/keyword/symbol checks."""
    canon = extract_canonical_item(item, include_answer=False)
    parts: list[str] = []
    if canon["stem"]:
        parts.append(canon["stem"])
    parts.extend(canon["stimulus"])
    parts.extend(canon["figure_specs"])
    parts.extend(canon["bogi"])
    parts.extend(canon["choices"])
    for k, v in (canon.get("extra_fields") or {}).items():
        parts.append(f"{k}: {serialize_stimulus_block(v)}")
    text = "\n".join(p for p in parts if p)
    return unicodedata.normalize("NFKC", text) if normalize_nfkc else text
