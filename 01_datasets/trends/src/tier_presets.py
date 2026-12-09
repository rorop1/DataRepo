"""Exam-tier classification (kice / g2 / g1) and configurable tier weighting presets.

Derived deterministically from ``questions.dataset`` and ``questions.sub_source``
without modifying ``unified_v2_287.db``.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Mapping, Sequence

EXAM_TIERS: tuple[str, ...] = ("kice", "g2", "g1")
DEFAULT_TIER_PRESET: str = "kice_anchor"

EXAM_TIER_PRESETS: dict[str, dict[str, float]] = {
    "kice_anchor": {"kice": 3.0, "g2": 1.5, "g1": 0.5},      # default
    "fullrange_focus": {"kice": 2.0, "g2": 1.0, "g1": 0.0},  # excludes g1
    "kice_only": {"kice": 1.0, "g2": 0.0, "g1": 0.0},        # KICE 37 only
    "equal": {"kice": 1.0, "g2": 1.0, "g1": 1.0},            # raw unweighted
}


def classify_exam_tier(dataset: str, sub_source: str) -> str:
    """Classify an item into 'kice', 'g2', or 'g1' deterministically."""
    if dataset == "kice2028_37":
        return "kice"
    if "고2" in sub_source:
        return "g2"
    if "고1" in sub_source:
        return "g1"
    raise ValueError(
        f"Unknown exam tier: dataset={dataset!r}, sub_source={sub_source!r}"
    )


def get_tier_weights(
    preset: str = DEFAULT_TIER_PRESET,
    custom_weights: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """Return validated tier weight mapping for a named preset or custom override."""
    if custom_weights is not None:
        weights = {t: float(custom_weights.get(t, 0.0)) for t in EXAM_TIERS}
        extra = set(custom_weights.keys()) - set(EXAM_TIERS)
        if extra:
            raise ValueError(f"Unknown exam tier keys in custom_weights: {sorted(extra)}")
    else:
        if preset not in EXAM_TIER_PRESETS:
            raise ValueError(
                f"Unknown tier preset {preset!r}. Expected one of {sorted(EXAM_TIER_PRESETS)}"
            )
        weights = dict(EXAM_TIER_PRESETS[preset])

    for tier, w in weights.items():
        if not math.isfinite(w) or w < 0.0:
            raise ValueError(f"Tier weight for {tier!r} must be finite and >= 0, got {w!r}")
    if sum(weights.values()) <= 0.0:
        raise ValueError("At least one exam tier weight must be strictly positive")
    return weights


def _item_weight(
    item: Mapping[str, Any],
    tier_weights: Mapping[str, float],
    tier_key: str = "exam_tier",
) -> float:
    tier = item[tier_key]
    if tier not in tier_weights:
        raise ValueError(f"Item has unknown tier {tier!r}")
    return float(tier_weights[tier])


def effective_sample_size(
    items: Sequence[Mapping[str, Any]],
    tier_weights: Mapping[str, float],
    tier_key: str = "exam_tier",
) -> dict[str, float | int]:
    """Compute active item count, total weight, and Kish effective sample size (ESS)."""
    weights = [
        w
        for item in items
        if (w := _item_weight(item, tier_weights, tier_key)) > 0.0
    ]
    if not weights:
        return {"active_items": 0, "total_weight": 0.0, "ess": 0.0}
    sum_w = sum(weights)
    sum_w2 = sum(w * w for w in weights)
    ess = (sum_w * sum_w) / sum_w2 if sum_w2 > 0.0 else 0.0
    return {
        "active_items": len(weights),
        "total_weight": round(sum_w, 4),
        "ess": round(ess, 4),
    }


def weighted_category_distribution(
    items: Sequence[Mapping[str, Any]],
    key: str,
    tier_weights: Mapping[str, float],
    tier_key: str = "exam_tier",
    digits: int = 4,
) -> dict[str, float]:
    """Compute normalized weighted distribution for a categorical item field.

    Items with zero tier weight or ``None`` value are excluded.
    """
    totals: dict[str, float] = defaultdict(float)
    total_w = 0.0
    for item in items:
        w = _item_weight(item, tier_weights, tier_key)
        if w <= 0.0:
            continue
        val = item.get(key)
        if val is None:
            continue
        totals[str(val)] += w
        total_w += w

    if total_w <= 0.0:
        return {}

    dist = {k: round(v / total_w, digits) for k, v in totals.items()}
    return dict(sorted(dist.items(), key=lambda kv: (-kv[1], kv[0])))


def weighted_multi_label_rates(
    items: Sequence[Mapping[str, Any]],
    key: str,
    tier_weights: Mapping[str, float],
    tier_key: str = "exam_tier",
    digits: int = 4,
) -> dict[str, float]:
    """Compute weighted presence rate (0..1) for each label in a multi-label field.

    Each item contributes at most once per unique label in ``item[key]``.
    Denominator is total active item weight (including items with an empty label list).
    """
    label_w: dict[str, float] = defaultdict(float)
    total_w = 0.0
    for item in items:
        w = _item_weight(item, tier_weights, tier_key)
        if w <= 0.0:
            continue
        total_w += w
        vals = item.get(key) or ()
        for label in set(str(v) for v in vals if v is not None):
            label_w[label] += w

    if total_w <= 0.0:
        return {}

    rates = {k: round(v / total_w, digits) for k, v in label_w.items()}
    return dict(sorted(rates.items(), key=lambda kv: (-kv[1], kv[0])))


def weighted_mean(
    items: Sequence[Mapping[str, Any]],
    key: str,
    tier_weights: Mapping[str, float],
    tier_key: str = "exam_tier",
    digits: int = 4,
) -> float | None:
    """Compute weighted arithmetic mean for a numeric field, or None if no active weight."""
    weighted_sum = 0.0
    total_w = 0.0
    for item in items:
        w = _item_weight(item, tier_weights, tier_key)
        if w <= 0.0:
            continue
        val = item.get(key)
        if val is None:
            continue
        weighted_sum += w * float(val)
        total_w += w

    if total_w <= 0.0:
        return None
    return round(weighted_sum / total_w, digits)
