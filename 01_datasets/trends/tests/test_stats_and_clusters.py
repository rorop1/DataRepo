"""Deterministic pipeline tests for Stage 1 stats and Block B+C clustering."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from compute_stats_and_clusters import (  # noqa: E402
    DEFAULT_DB_PATH,
    DEFAULT_STANDARDS_PATH,
    run_stage1,
)


def test_stage1_invariants_and_determinism(tmp_path: Path) -> None:
    """Verify 31 standards, 287 single-primary invariant, cluster bounds, and determinism."""
    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"

    res1 = run_stage1(
        db_path=DEFAULT_DB_PATH,
        standards_path=DEFAULT_STANDARDS_PATH,
        out_dir=out1,
        active_method="candidate_a_capped",
    )
    res2 = run_stage1(
        db_path=DEFAULT_DB_PATH,
        standards_path=DEFAULT_STANDARDS_PATH,
        out_dir=out2,
        active_method="candidate_a_capped",
    )

    # 1. Exact determinism across repeat runs
    for fname in ("deterministic_stats.json", "cluster_map.json", "clustering_comparison.json"):
        assert (out1 / fname).read_text(encoding="utf-8") == (out2 / fname).read_text(
            encoding="utf-8"
        )

    det = res1["deterministic_stats"]
    cmap = res1["cluster_map"]
    candidates = res1["candidates"]

    # 2. All 31 standards present and Option B-2 full-inclusion co-primary invariants
    assert det["meta"]["total_standards"] == 31
    assert det["meta"]["total_items"] == 287
    assert det["meta"]["co_primary_policy"] == "full_inclusion_b2"
    assert det["meta"]["n_fused_items"] == 35
    assert det["meta"]["global_tier_counts"] == {"kice": 37, "g2": 100, "g1": 150}
    assert len(det["standards"]) == 31

    primary_sum = sum(s["counts"]["primary_total"] for s in det["standards"])
    solo_sum = sum(s["counts"]["primary_solo"] for s in det["standards"])
    fused_sum = sum(s["counts"]["primary_fused"] for s in det["standards"])
    kice_sum = sum(s["counts"]["primary_kice"] for s in det["standards"])
    g2_sum = sum(s["counts"]["primary_g2"] for s in det["standards"])
    g1_sum = sum(s["counts"]["primary_g1"] for s in det["standards"])
    unique_primary_ids = {iid for s in det["standards"] for iid in s["primary_item_ids"]}
    assert len(unique_primary_ids) == 287
    assert solo_sum + fused_sum == primary_sum
    assert solo_sum == 252
    assert fused_sum == 70  # 35 co-primary items x 2 standards each
    assert primary_sum == 322
    assert kice_sum == 48   # 37 + 11 co-primary KICE
    assert g2_sum == 116    # 100 + 16 co-primary G2
    assert g1_sum == 158    # 150 + 8 co-primary G1

    # 3. Sparse / zero-primary edge case (10통과2-03-03)
    by_id = {s["standard_id"]: s for s in det["standards"]}
    s_20303 = by_id["10통과2-03-03"]
    assert s_20303["counts"]["primary_total"] == 0
    assert s_20303["is_sparse"] is True
    assert s_20303["has_kice"] is False
    assert s_20303["stats_by_preset"]["kice_anchor"]["ess"]["active_items"] == 0
    assert s_20303["stats_by_preset"]["kice_anchor"]["primary_pattern_4way"] == {}

    # 4. Every clustering candidate assigns all 287 items to exactly 1 cluster in k=[8..14]
    for name, cdata in candidates.items():
        k = cdata["diagnostics"]["n_clusters"]
        assert 8 <= k <= 14, f"{name} produced k={k} outside [8, 14]"
        assert len(cdata["item_to_cluster"]) == 287
        member_ids = [mid for c in cdata["clusters"] for mid in c["member_ids"]]
        assert len(member_ids) == 287
        assert len(set(member_ids)) == 287
        for c in cdata["clusters"]:
            assert 1 <= len(c["exemplar_ids"]) <= 3
            assert all(eid in c["member_ids"] for eid in c["exemplar_ids"])
            # If cluster has KICE items, at least one exemplar must be KICE
            if c["tier_counts"]["kice"] > 0:
                assert any(eid.startswith("kice-") for eid in c["exemplar_ids"])

    # 5. Candidate A capped respects max cluster share <= 20%
    assert candidates["candidate_a_capped"]["diagnostics"]["max_share"] <= 0.20

    # 6. Cluster IDs in deterministic_stats match cluster_map
    valid_cids = {c["cluster_id"] for c in cmap["clusters"]}
    for std in det["standards"]:
        for preset_stats in std["stats_by_preset"].values():
            for cid in preset_stats["observed_clusters"]:
                assert cid in valid_cids


def test_candidate_b_2tier_has_100_percent_pattern_purity(tmp_path: Path) -> None:
    """Candidate B splits by primary_pattern_4way first, so pattern purity must be 1.0."""
    res = run_stage1(
        db_path=DEFAULT_DB_PATH,
        standards_path=DEFAULT_STANDARDS_PATH,
        out_dir=tmp_path,
        active_method="candidate_b_2tier",
    )
    assert res["candidates"]["candidate_b_2tier"]["diagnostics"]["pattern_purity"] == 1.0
    # Verify JSON is valid UTF-8 on disk
    loaded = json.loads((tmp_path / "cluster_map.json").read_text(encoding="utf-8"))
    assert loaded["meta"]["method"] == "candidate_b_2tier"


def test_v2_db_question_json_and_choice_format_invariants() -> None:
    """Every item in unified_v2_287.db must have unwrapped top-level stem/choices and accurate choice_format_cat."""
    import sqlite3

    conn = sqlite3.connect(f"file:{DEFAULT_DB_PATH.resolve().as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT q.id, q.question_json, fv.is_bogi_gnd, fv.is_students_choice, fv.choice_format_cat
            FROM questions q
            JOIN fair_vectors fv ON q.id = fv.id
            """
        ).fetchall()
    finally:
        conn.close()

    assert len(rows) == 287
    cat_counts: dict[str, int] = {}
    for r in rows:
        qj = json.loads(r["question_json"])
        assert "stem" in qj and str(qj["stem"]).strip(), f"{r['id']} missing top-level stem"
        assert "choices" in qj and len(qj["choices"]) == 5, f"{r['id']} missing 5 choices"
        cat = r["choice_format_cat"]
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        ch_str = " ".join(str(c) for c in qj["choices"])
        if cat == "single_5choice_other":
            assert not qj.get("bogi"), f"{r['id']} has bogi but classified as single_5choice_other"
            assert "A, B, C" not in ch_str, f"{r['id']} is student ABC choice but classified as single_5choice_other"
        if cat == "students_choice_only":
            assert not qj.get("bogi"), f"{r['id']} has bogi but classified as students_choice_only"

    assert cat_counts == {
        "bogi_gnd_only": 250,
        "students_choice_only": 12,
        "single_5choice_other": 25,
    }
