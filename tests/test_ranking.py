"""Tests for ranking.py: tie-aware Iterative Bradley-Terry and AI version scorecard."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

STUDIO_ROOT = Path(r"C:\Workspace\rank4_studio")
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import ranking


def _make_session(sid: str, cards: list[dict], status: str = "submitted", mode: str = "past4") -> dict:
    return {
        "session_id": sid,
        "mode": mode,
        "dci_id": "DCI_02",
        "status": status,
        "cards": cards,
    }


def test_bradley_terry_handles_ties_converges_and_ignores_skipped() -> None:
    sessions = [
        _make_session(
            "s1",
            [
                {"slot": "A", "item_id": "i1", "is_ai": False, "source_tier": "KICE", "rank": 1.0, "flag": "gem"},
                {"slot": "B", "item_id": "i2", "is_ai": False, "source_tier": "G2", "rank": 2.5, "flag": None},
                {"slot": "C", "item_id": "i3", "is_ai": False, "source_tier": "G1", "rank": 2.5, "flag": None},
                {"slot": "D", "item_id": "i4", "is_ai": False, "source_tier": "G1", "rank": 4.0, "flag": "trash"},
            ],
        ),
        _make_session(
            "s2",
            [
                {"slot": "A", "item_id": "i1", "is_ai": False, "source_tier": "KICE", "rank": 1.0, "flag": None},
                {"slot": "B", "item_id": "i2", "is_ai": False, "source_tier": "G2", "rank": 2.0, "flag": None},
                {"slot": "C", "item_id": "i3", "is_ai": False, "source_tier": "G1", "rank": 3.0, "flag": None},
                {"slot": "D", "item_id": "i4", "is_ai": False, "source_tier": "G1", "rank": 4.0, "flag": None},
            ],
        ),
        # Skipped session with reversed ranks MUST be ignored
        _make_session(
            "s3_skip",
            [
                {"slot": "A", "item_id": "i4", "is_ai": False, "source_tier": "G1", "rank": 1.0},
                {"slot": "B", "item_id": "i1", "is_ai": False, "source_tier": "KICE", "rank": 4.0},
            ],
            status="skipped",
        ),
    ]

    scores = ranking.compute_bradley_terry(sessions)
    assert set(scores.keys()) == {"i1", "i2", "i3", "i4"}
    assert scores["i1"] > scores["i2"] > scores["i3"] > scores["i4"]

    stats = ranking.compute_item_stats(sessions)
    assert stats["i1"]["exposures"] == 2
    assert stats["i1"]["gem_count"] == 1
    assert stats["i4"]["trash_count"] == 1


def test_ai_scorecard_aggregates_by_prompt_version_and_model_id() -> None:
    sessions = [
        _make_session(
            "m1",
            [
                {
                    "slot": "A",
                    "item_id": "ai_1",
                    "is_ai": True,
                    "source_tier": "AI",
                    "prompt_version": "v1",
                    "model_id": "gemini-pro",
                    "rank": 1.0,
                },
                {"slot": "B", "item_id": "p1", "is_ai": False, "source_tier": "KICE", "rank": 2.0},
                {"slot": "C", "item_id": "p2", "is_ai": False, "source_tier": "G2", "rank": 3.0},
                {"slot": "D", "item_id": "p3", "is_ai": False, "source_tier": "G1", "rank": 4.0},
            ],
            mode="mixed31",
        ),
        _make_session(
            "m2",
            [
                {
                    "slot": "A",
                    "item_id": "ai_2",
                    "is_ai": True,
                    "source_tier": "AI",
                    "prompt_version": "v1",
                    "model_id": "gemini-pro",
                    "rank": 2.5,
                },
                {"slot": "B", "item_id": "p4", "is_ai": False, "source_tier": "KICE", "rank": 1.0},
                {"slot": "C", "item_id": "p5", "is_ai": False, "source_tier": "G2", "rank": 2.5},
                {"slot": "D", "item_id": "p6", "is_ai": False, "source_tier": "G1", "rank": 4.0},
            ],
            mode="mixed31",
        ),
        _make_session(
            "m3_skip",
            [
                {
                    "slot": "A",
                    "item_id": "ai_3",
                    "is_ai": True,
                    "source_tier": "AI",
                    "prompt_version": "v1",
                    "model_id": "gemini-pro",
                    "rank": 4.0,
                },
            ],
            status="skipped",
            mode="mixed31",
        ),
    ]

    scorecard = ranking.compute_ai_scorecard(sessions)
    assert len(scorecard) == 1
    row = scorecard[0]
    assert row["prompt_version"] == "v1"
    assert row["model_id"] == "gemini-pro"
    assert row["n_sessions"] == 2
    assert row["avg_rank"] == pytest.approx(1.75)
    assert row["top2_rate"] == pytest.approx(0.5)
    # m1: beat 3/3 = 3.0 wins; m2: lost to p4 (0), tied p5 (0.5), beat p6 (1.0) = 1.5 wins -> 4.5 / 6 = 0.75
    assert row["vs_past_win_rate"] == pytest.approx(0.75)


def test_bradley_terry_symmetric_prior_excludes_ai_and_validates_ranks() -> None:
    # Single tied pair (0.5/1) must stay exactly at 1000.0 under symmetric prior
    tie_sess = [
        _make_session(
            "t1",
            [
                {"slot": "A", "item_id": "p1", "is_ai": False, "source_tier": "KICE", "rank": 1.5},
                {"slot": "B", "item_id": "p2", "is_ai": False, "source_tier": "G2", "rank": 1.5},
                {"slot": "C", "item_id": "ai_ephemeral", "is_ai": True, "source_tier": "AI", "rank": 4.0},
            ],
            mode="mixed31",
        )
    ]
    scores = ranking.compute_bradley_terry(tie_sess)
    assert "ai_ephemeral" not in scores
    assert scores["p1"] == pytest.approx(1000.0, abs=0.05)
    assert scores["p2"] == pytest.approx(1000.0, abs=0.05)

    # NaN / duplicate item_id sessions are safely ignored
    bad_sess = [
        _make_session(
            "bad1",
            [
                {"slot": "A", "item_id": "x1", "is_ai": False, "rank": float("nan")},
                {"slot": "B", "item_id": "x2", "is_ai": False, "rank": 2.0},
            ],
        ),
        _make_session(
            "bad2",
            [
                {"slot": "A", "item_id": "dup", "is_ai": False, "rank": 1.0},
                {"slot": "B", "item_id": "dup", "is_ai": False, "rank": 4.0},
            ],
        ),
    ]
    assert ranking.compute_bradley_terry(bad_sess) == {}


def test_bradley_terry_and_item_stats_exclude_blind_search_mode() -> None:
    sessions = [
        _make_session(
            "p1",
            [
                {"slot": "A", "item_id": "item_a", "is_ai": False, "source_tier": "KICE", "rank": 1.0},
                {"slot": "B", "item_id": "item_b", "is_ai": False, "source_tier": "G2", "rank": 2.0},
            ],
            mode="past4",
        ),
        _make_session(
            "bs1",
            [
                {"slot": "A", "item_id": "item_b", "is_ai": False, "source_tier": "G2", "rank": 1.0},
                {"slot": "B", "item_id": "item_a", "is_ai": False, "source_tier": "KICE", "rank": 4.0},
                {"slot": "C", "item_id": "item_only_search", "is_ai": False, "source_tier": "G1", "rank": 2.0},
            ],
            mode="blind_search",
        ),
    ]
    scores = ranking.compute_bradley_terry(sessions)
    assert "item_only_search" not in scores
    assert scores["item_a"] > scores["item_b"]

    stats = ranking.compute_item_stats(sessions)
    assert "item_only_search" not in stats
    assert stats["item_a"]["exposures"] == 1

