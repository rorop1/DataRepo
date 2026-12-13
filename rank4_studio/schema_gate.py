"""Deterministic JSON schema gate for AI-generated items (NO forbidden-keyword checks)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

STUDIO_ROOT = Path(__file__).resolve().parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import core_store  # noqa: E402

VALID_ANSWER_MAP: dict[str, str] = dict(core_store.VALID_ANSWER_MAP)


def validate_ai_item(item: dict[str, Any]) -> tuple[bool, list[str], dict[str, Any]]:
    """Validate deterministic structural schema only (stem, 5 choices, valid answer, canonicalizable).

    Explicitly excludes curriculum `forbidden` checks and 3-item diagnostic matching per SPEC.
    Enforces strict string types and strict blind-safe canonical allowlist (no extra_fields leak).
    """
    errors: list[str] = []
    if not isinstance(item, dict):
        return False, ["AI item must be a JSON object"], {}

    raw_stem = item.get("stem")
    if not isinstance(raw_stem, str) or not raw_stem.strip():
        errors.append("Missing or empty string 'stem'")

    choices = item.get("choices")
    if not isinstance(choices, list) or len(choices) != 5:
        errors.append("'choices' must be a list of exactly 5 string options")
    elif any(not isinstance(c, str) or not c.strip() for c in choices):
        errors.append("All 5 'choices' entries must be non-empty strings")

    raw_ak = item.get("answer_key")
    raw_ans = raw_ak if (isinstance(raw_ak, (str, int)) and not isinstance(raw_ak, bool) and str(raw_ak).strip()) else item.get("answer")
    if isinstance(raw_ans, bool) or not isinstance(raw_ans, (str, int)):
        answer_key = ""
    else:
        ans_str = str(raw_ans).strip()
        if ans_str.endswith("번") and len(ans_str) == 2:
            ans_str = ans_str[0]
        answer_key = VALID_ANSWER_MAP.get(ans_str, "")
    if not answer_key:
        errors.append(f"Invalid answer key: {raw_ans!r} (expected 1-5 or ①-⑤)")

    canonical: dict[str, Any] = {}
    if not errors:
        try:
            raw_canonical = core_store.to_blind_dict(item)
            canonical = core_store.sanitize_blind_canonical(raw_canonical)
            if not canonical.get("stem") or len(canonical.get("choices") or []) != 5:
                errors.append("canonical_item serialization lost stem or choices")
        except Exception as exc:  # pragma: no cover
            errors.append(f"canonical_item serialization failed: {exc}")

    if errors:
        return False, errors, {}

    normalized = {
        "item_id": str(item.get("item_id") or "").strip(),
        "answer_key": answer_key,
        "canonical": canonical,
    }
    return True, [], normalized
