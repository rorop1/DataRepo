"""Unit and CLI tests for 3rd-axis Exam-Slot & Continuous Kernel Field search."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from vector_toolkit import llm_search
from vector_toolkit.v4_search import (
    DEFAULT_DB_PATH,
    DEFAULT_RECIPES_PATH,
    DEFAULT_SLOT_CLUSTERS_PATH,
    V4SearchEngine,
)


@pytest.fixture(scope="module")
def engine() -> V4SearchEngine:
    return V4SearchEngine(
        db_path=DEFAULT_DB_PATH,
        recipes_path=DEFAULT_RECIPES_PATH,
        slot_clusters_path=DEFAULT_SLOT_CLUSTERS_PATH,
    )


def test_slot_sidecar_integrity_and_clean_qnum_cuts(engine: V4SearchEngine) -> None:
    info = engine.list_slots()
    assert info["champion_name"] == "P02_kmeans_QNumHi_K8"
    assert info["observed_count"] == 125
    assert info["projected_count"] == 162
    assert len(info["slots"]) == 8

    # Verify clean non-overlapping q_num boundaries inside each score lane
    by_score: dict[float, list[tuple[int, int]]] = {}
    for s in info["slots"]:
        by_score.setdefault(float(s["score"]), []).append((s["q_min"], s["q_max"]))
    for sc, ranges in by_score.items():
        ranges.sort()
        for (_, hi_prev), (lo_next, _) in zip(ranges[:-1], ranges[1:]):
            assert hi_prev < lo_next, f"Overlapping q_num range in score {sc}: {ranges}"


def test_normalize_slot_id(engine: V4SearchEngine) -> None:
    assert engine.normalize_slot_id("8") == "SLOT_08"
    assert engine.normalize_slot_id("slot_01") == "SLOT_01"
    with pytest.raises(ValueError):
        engine.normalize_slot_id("SLOT_99")


def test_discrete_slot_search_observed_vs_projected(engine: V4SearchEngine) -> None:
    meta, obs_hits = engine.search_by_slot("SLOT_08", include_projected=False, top_k=30)
    assert meta["slot_id"] == "SLOT_08"
    assert len(obs_hits) == 15
    assert all(h.slot_source == "observed" for h in obs_hits)
    assert all(h.item.score == 2.5 and 22 <= h.item.q_num <= 25 for h in obs_hits)

    _, all_hits = engine.search_by_slot("SLOT_08", include_projected=True, min_prob=0.15, top_k=50)
    assert len(all_hits) > len(obs_hits)
    assert any(h.slot_source == "projected_dual" for h in all_hits)


def test_continuous_kernel_field_q1_vs_q24(engine: V4SearchEngine) -> None:
    meta1, hits1 = engine.search_by_kernel(1, target_score=1.5, top_k=10)
    assert meta1["nearest_slot"] == "SLOT_01"
    assert meta1["target_page"] == 1
    assert len(hits1) == 10
    assert all(h.slot_source == "observed" for h in hits1)

    meta24, hits24 = engine.search_by_kernel(24, target_score=2.5, include_projected=True, top_k=15)
    assert meta24["nearest_slot"] == "SLOT_08"
    assert meta24["target_page"] == 6
    assert len(hits24) == 15
    # Verify orthogonal --std filter works cleanly
    _, std_hits = engine.search_by_kernel(24, target_score=2.5, stds=["2-01-04"], include_projected=True, top_k=10)
    assert len(std_hits) >= 1
    assert all("10통과2-01-04" in h.item.all_standards for h in std_hits)


def test_cli_slot_subcommand(capsys: pytest.CaptureFixture[str]) -> None:
    rc = llm_search.main(["slot", "--list", "--format", "json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "list"
    assert len(out["slots"]) == 8

    rc = llm_search.main(["slot", "--target-q", "24", "--target-score", "2.5", "--top-k", "5", "--format", "md"])
    assert rc == 0
    md = capsys.readouterr().out
    assert "Kernel Field Search: `Q24`" in md
    assert "SLOT_08" in md

    # Invalid usage: neither --list nor --slot nor --target-q -> exit code 2
    rc = llm_search.main(["slot"])
    assert rc == 2


def test_kernel_field_g1_crowding_out_protection(
    engine: V4SearchEngine, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify Option-A Balanced Champion (G5_25_polish) prevents G1 crowding-out at Q01 1.5pt."""
    meta, hits = engine.search_by_kernel(1, target_score=1.5, include_projected=True, top_k=10)
    assert len(hits) == 10
    assert meta["max_proj_ratio"] == pytest.approx(0.40)
    assert meta["w_pos"] == pytest.approx(0.13)
    assert meta["alpha_a"] == pytest.approx(0.45)

    obs_hits = [h for h in hits if h.slot_source == "observed"]
    proj_hits = [h for h in hits if h.slot_source != "observed"]
    assert len(proj_hits) <= 4
    assert len(obs_hits) >= 6
    # Top-2 observed anchor guaranteed
    assert hits[0].slot_source == "observed"
    assert hits[1].slot_source == "observed"
    # Genuine Q01 observed items must appear prominently in Top-5
    exact_q1_in_top5 = [h for h in hits[:5] if h.slot_source == "observed" and h.item.q_num == 1]
    assert len(exact_q1_in_top5) >= 2

    # CLI --max-proj-ratio override
    rc = llm_search.main(
        [
            "slot",
            "--target-q",
            "1",
            "--target-score",
            "1.5",
            "--include-projected",
            "--max-proj-ratio",
            "0.2",
            "--top-k",
            "10",
            "--format",
            "json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    proj_cnt = sum(1 for h in payload["hits"] if h["slot_source"] != "observed")
    assert proj_cnt <= 2
