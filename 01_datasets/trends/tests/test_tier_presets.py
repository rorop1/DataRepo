"""Unit tests for exam-tier classification and tier preset weighting."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from tier_presets import (  # noqa: E402
    DEFAULT_TIER_PRESET,
    EXAM_TIER_PRESETS,
    classify_exam_tier,
    effective_sample_size,
    get_tier_weights,
    weighted_category_distribution,
    weighted_mean,
    weighted_multi_label_rates,
)

DB_PATH = Path(r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db")


def test_classify_exam_tier_all_287_items_in_db() -> None:
    """Verify all 287 DB items classify cleanly to kice(37) + g2(100) + g1(150)."""
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT dataset, sub_source FROM questions").fetchall()
    finally:
        conn.close()

    assert len(rows) == 287
    counts = {"kice": 0, "g2": 0, "g1": 0}
    for dataset, sub_source in rows:
        tier = classify_exam_tier(dataset, sub_source)
        counts[tier] += 1

    assert counts == {"kice": 37, "g2": 100, "g1": 150}


def test_classify_exam_tier_unknown_raises() -> None:
    with pytest.raises(ValueError, match="Unknown exam tier"):
        classify_exam_tier("other_dataset", "2026_03_고3_학평")


def test_presets_present_and_valid() -> None:
    assert DEFAULT_TIER_PRESET == "kice_anchor"
    assert set(EXAM_TIER_PRESETS.keys()) == {
        "kice_anchor",
        "fullrange_focus",
        "kice_only",
        "equal",
    }
    for name in EXAM_TIER_PRESETS:
        w = get_tier_weights(name)
        assert set(w.keys()) == {"kice", "g2", "g1"}
        assert sum(w.values()) > 0.0


def test_get_tier_weights_validation() -> None:
    with pytest.raises(ValueError):
        get_tier_weights("nonexistent")
    with pytest.raises(ValueError):
        get_tier_weights(custom_weights={"kice": -1.0, "g2": 1.0, "g1": 1.0})
    with pytest.raises(ValueError):
        get_tier_weights(custom_weights={"kice": 0.0, "g2": 0.0, "g1": 0.0})
    with pytest.raises(ValueError):
        get_tier_weights(custom_weights={"kice": 1.0, "unknown": 1.0})


def test_weighted_category_distribution_and_zero_weight_exclusion() -> None:
    items = [
        {"exam_tier": "kice", "pattern": "data_trend"},
        {"exam_tier": "g2", "pattern": "concept"},
        {"exam_tier": "g1", "pattern": "quant_calc"},
    ]

    # kice_anchor: kice=3.0, g2=1.5, g1=0.5 -> total=5.0
    d_anchor = weighted_category_distribution(items, "pattern", EXAM_TIER_PRESETS["kice_anchor"])
    assert d_anchor == {"data_trend": 0.6, "concept": 0.3, "quant_calc": 0.1}

    # fullrange_focus excludes g1: kice=2.0, g2=1.0 -> total=3.0
    d_full = weighted_category_distribution(items, "pattern", EXAM_TIER_PRESETS["fullrange_focus"])
    assert "quant_calc" not in d_full
    assert d_full["data_trend"] == pytest.approx(2.0 / 3.0, abs=1e-4)
    assert d_full["concept"] == pytest.approx(1.0 / 3.0, abs=1e-4)

    # kice_only excludes g2 and g1
    d_kice = weighted_category_distribution(items, "pattern", EXAM_TIER_PRESETS["kice_only"])
    assert d_kice == {"data_trend": 1.0}

    # Empty when no active tier items exist
    g1_only = [{"exam_tier": "g1", "pattern": "concept"}]
    assert weighted_category_distribution(g1_only, "pattern", EXAM_TIER_PRESETS["kice_only"]) == {}


def test_weighted_multi_label_rates_deduplicates_per_item() -> None:
    items = [
        {"exam_tier": "kice", "materials": ["graph", "graph", "table"]},
        {"exam_tier": "g2", "materials": ["table"]},
        {"exam_tier": "g1", "materials": []},
    ]
    # fullrange_focus: kice=2.0, g2=1.0, g1=0.0 -> total_w=3.0
    rates = weighted_multi_label_rates(items, "materials", EXAM_TIER_PRESETS["fullrange_focus"])
    assert rates["table"] == 1.0
    assert rates["graph"] == pytest.approx(2.0 / 3.0, abs=1e-4)


def test_weighted_mean_and_ess() -> None:
    items = [
        {"exam_tier": "kice", "hops": 3},
        {"exam_tier": "g2", "hops": 2},
        {"exam_tier": "g1", "hops": 1},
    ]
    # kice_anchor: (3*3.0 + 2*1.5 + 1*0.5) / 5.0 = 12.5 / 5.0 = 2.5
    assert weighted_mean(items, "hops", EXAM_TIER_PRESETS["kice_anchor"]) == 2.5
    assert weighted_mean(items, "hops", EXAM_TIER_PRESETS["kice_only"]) == 3.0

    ess = effective_sample_size(items, EXAM_TIER_PRESETS["kice_anchor"])
    # sum_w = 5.0, sum_w2 = 9 + 2.25 + 0.25 = 11.5 -> ess = 25 / 11.5 = 2.1739
    assert ess["active_items"] == 3
    assert ess["total_weight"] == 5.0
    assert ess["ess"] == pytest.approx(25.0 / 11.5, abs=1e-4)

    # Zero active weight
    g1_only = [{"exam_tier": "g1", "hops": 1}]
    assert weighted_mean(g1_only, "hops", EXAM_TIER_PRESETS["kice_only"]) is None
    assert effective_sample_size(g1_only, EXAM_TIER_PRESETS["kice_only"]) == {
        "active_items": 0,
        "total_weight": 0.0,
        "ess": 0.0,
    }
