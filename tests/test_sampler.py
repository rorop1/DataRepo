"""Tests for sampler.py: 3-stage fallback, Active Sampling, and DCI matching."""

from __future__ import annotations

import random
import sys
from pathlib import Path

import numpy as np
import pytest

STUDIO_ROOT = Path(r"C:\Workspace\rank4_studio")
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import core_store
import sampler


@pytest.fixture(scope="module")
def store() -> core_store.CoreStore:
    return core_store.CoreStore.load()


def test_all_22_dcis_produce_4_unique_items_without_failure(store: core_store.CoreStore) -> None:
    rng = random.Random(42)
    for dci_id in sorted(store.dci_meta.keys()):
        result = sampler.sample_past_set(store, count=4, dci_filter=dci_id, rng=rng)
        assert result.dci_id == dci_id
        assert len(result.item_ids) == 4
        assert len(set(result.item_ids)) == 4
        # Every real DCI in the 287 DB has >= 6 items, so no cross-DCI fallback should be needed
        assert all(store.items[iid].dci_primary == dci_id for iid in result.item_ids)
        assert not result.fallback_used
        assert 0.0 <= result.mean_bc_sim <= 1.0001


def test_sparse_dci_falls_back_to_same_discipline_block_abc(store: core_store.CoreStore) -> None:
    # Build a synthetic store where DCI_SPARSE has only 2 items of disc_물
    phys_items = [it for it in store.items.values() if it.discipline == "disc_물"]
    chem_items = [it for it in store.items.values() if it.discipline == "disc_화"]
    assert len(phys_items) >= 6 and len(chem_items) >= 4

    subset: dict[str, core_store.PastItem] = {}
    # Put 2 items into DCI_SPARSE
    for it in phys_items[:2]:
        subset[it.item_id] = core_store.PastItem(**{**it.__dict__, "dci_primary": "DCI_SPARSE"})
    # Put 4 other phys items into DCI_OTHER_PHYS and 4 chem items into DCI_OTHER_CHEM
    for it in phys_items[2:6]:
        subset[it.item_id] = core_store.PastItem(**{**it.__dict__, "dci_primary": "DCI_OTHER_PHYS"})
    for it in chem_items[:4]:
        subset[it.item_id] = core_store.PastItem(**{**it.__dict__, "dci_primary": "DCI_OTHER_CHEM"})

    mini_store = core_store.CoreStore(
        items=subset,
        dci_meta={
            "DCI_SPARSE": {"dci_id": "DCI_SPARSE", "label": "DCI_SPARSE"},
            "DCI_OTHER_PHYS": {"dci_id": "DCI_OTHER_PHYS", "label": "DCI_OTHER_PHYS"},
            "DCI_OTHER_CHEM": {"dci_id": "DCI_OTHER_CHEM", "label": "DCI_OTHER_CHEM"},
        },
        sp_meta=store.sp_meta,
        standards_refined=store.standards_refined,
    )

    res = sampler.sample_past_set(mini_store, count=4, dci_filter="DCI_SPARSE", rng=random.Random(7))
    assert len(res.item_ids) == 4
    assert len(set(res.item_ids)) == 4
    assert res.fallback_used is True
    # Must include both sparse items and fill remaining 2 from same discipline (disc_물), not disc_화
    sparse_ids = {it.item_id for it in phys_items[:2]}
    assert sparse_ids.issubset(set(res.item_ids))
    assert all(mini_store.items[iid].discipline == "disc_물" for iid in res.item_ids)


def test_active_sampling_prioritizes_unseen_and_avoids_recent_sessions(store: core_store.CoreStore) -> None:
    dci_id = "DCI_02"  # 26 items
    dci_items = [it.item_id for it in store.items.values() if it.dci_primary == dci_id]
    unseen_target = dci_items[0]
    seen_all_others = {iid: 3 for iid in dci_items if iid != unseen_target}

    res = sampler.sample_past_set(
        store,
        count=4,
        dci_filter=dci_id,
        exposure_counts=seen_all_others,
        reeval_ratio=0.0,
        rng=random.Random(1),
    )
    assert unseen_target in res.item_ids

    # Recent session avoidance: exclude 4 recent items when plenty of alternatives exist
    recent = set(dci_items[:4])
    res2 = sampler.sample_past_set(
        store,
        count=4,
        dci_filter=dci_id,
        recent_item_ids=recent,
        rng=random.Random(2),
    )
    assert set(res2.item_ids).isdisjoint(recent)


def test_active_sampling_bt_close_competition_when_all_seen(store: core_store.CoreStore) -> None:
    dci_id = "DCI_02"  # 26 items
    dci_items = [it.item_id for it in store.items.values() if it.dci_primary == dci_id]
    # Make all items seen, and give 4 items nearly identical BT scores (~1000) while others are far away (~1500/500)
    exposure = {iid: 2 for iid in dci_items}
    close_group = dci_items[:4]
    bt_scores: dict[str, float] = {}
    for idx, iid in enumerate(dci_items):
        if iid in close_group:
            bt_scores[iid] = 1000.0 + idx * 1.0
        else:
            bt_scores[iid] = 1500.0 + idx * 40.0 if idx % 2 == 0 else 500.0 - idx * 40.0

    # Even with random seeds, BT-close rivals should be matched together much more often than distant items
    close_hits = 0
    for seed in range(10):
        res = sampler.sample_past_set(
            store,
            count=4,
            dci_filter=dci_id,
            exposure_counts=exposure,
            bt_scores=bt_scores,
            rng=random.Random(seed),
        )
        assert len(res.item_ids) == 4
        assert len(set(res.item_ids)) == 4
        close_hits += len(set(res.item_ids) & set(close_group))

    # Out of 40 total slots across 10 trials, BT-close group (only 4/26 = 15% of DCI) should dominate (>= 24/40)
    assert close_hits >= 24, f"Expected BT-close rivals to be matched frequently, got {close_hits}/40"


def test_reeval_ratio_samples_seen_items_for_consistency_check(store: core_store.CoreStore) -> None:
    dci_id = "DCI_02"
    dci_items = [it.item_id for it in store.items.values() if it.dci_primary == dci_id]
    # Half seen, half unseen
    exposure = {iid: 2 for iid in dci_items[:10]}

    # With reeval_ratio=1.0, anchor MUST come from seen items
    res = sampler.sample_past_set(
        store,
        count=4,
        dci_filter=dci_id,
        exposure_counts=exposure,
        reeval_ratio=1.0,
        rng=random.Random(5),
    )
    assert res.anchor_id in exposure


def test_cross_unit_donors_disjoint_from_eval_and_exclude_same_dci_and_trash(store: core_store.CoreStore) -> None:
    rng = random.Random(101)
    for dci_id in sorted(store.dci_meta.keys())[:5]:
        eval_set = sampler.sample_past_set(store, count=3, dci_filter=dci_id, rng=rng)
        # Pick 3 arbitrary cross-unit items as trash
        cross_candidates = [it.item_id for it in store.items.values() if it.dci_primary != dci_id]
        trash_ids = set(cross_candidates[:3])

        donors = sampler.select_cross_unit_donors(
            store,
            target_dci=dci_id,
            eval_item_ids=eval_set.item_ids,
            count=2,
            trash_item_ids=trash_ids,
        )
        assert len(donors) == 2
        assert len(set(donors)) == 2
        assert set(donors).isdisjoint(set(eval_set.item_ids))
        assert set(donors).isdisjoint(trash_ids)
        assert all(store.items[d].dci_primary != dci_id for d in donors)


def test_cross_unit_donors_personal_bt_beats_unrated_kice(store: core_store.CoreStore) -> None:
    target_dci = "DCI_02"
    eval_set = sampler.sample_past_set(store, count=3, dci_filter=target_dci, rng=random.Random(11))
    # Find cross-unit G1/G2 items with decent Block B/C similarity and assign them high personal BT scores
    target_bc = np.mean(np.stack([store.items[i].block_bc for i in eval_set.item_ids], axis=0), axis=0)
    non_kice = [
        it for it in store.items.values()
        if it.dci_primary != target_dci and it.source_tier != "KICE"
    ]
    non_kice.sort(key=lambda it: sampler.cosine_sim(target_bc, it.block_bc), reverse=True)
    top_user_picks = [non_kice[0].item_id, non_kice[1].item_id]
    bt_scores = {top_user_picks[0]: 1250.0, top_user_picks[1]: 1240.0, non_kice[2].item_id: 800.0}

    donors = sampler.select_cross_unit_donors(
        store,
        target_dci=target_dci,
        eval_item_ids=eval_set.item_ids,
        count=2,
        bt_scores=bt_scores,
    )
    assert set(donors) == set(top_user_picks)


def test_all_31_standards_sample_4_unique_items_with_dci_and_sp_respect(store: core_store.CoreStore) -> None:
    rng = random.Random(2026)
    assert len(store.standards_refined) == 31
    for std_id in sorted(store.standards_refined.keys()):
        matching = [
            it for it in store.items.values()
            if it.primary_standard == std_id or std_id in it.standard_ids
        ]
        res = sampler.sample_past_set(store, count=4, standard_filter=std_id, rng=rng)
        assert len(res.item_ids) == 4
        assert len(set(res.item_ids)) == 4
        assert res.standard_id == std_id
        anchor = store.items[res.anchor_id]
        assert anchor.primary_standard == std_id or std_id in anchor.standard_ids
        if len(matching) >= 4:
            assert res.fallback_used is False
            for iid in res.item_ids:
                it = store.items[iid]
                assert it.primary_standard == std_id or std_id in it.standard_ids
        else:
            assert res.fallback_used is True
            # Sparse standard fallback must respect anchor's DCI cluster
            for iid in res.item_ids:
                assert store.items[iid].dci_primary == anchor.dci_primary


def test_standard_plus_sp_filter_respects_sp_and_falls_back_cleanly(store: core_store.CoreStore) -> None:
    rng = random.Random(77)
    std_id = "10통과1-02-05"
    std_items = [
        it for it in store.items.values()
        if it.primary_standard == std_id or std_id in it.standard_ids
    ]
    present_sps = sorted({it.sp_primary for it in std_items})
    assert present_sps
    target_sp = present_sps[0]

    res = sampler.sample_past_set(
        store,
        count=4,
        standard_filter=std_id,
        sp_filter=target_sp,
        rng=rng,
    )
    assert len(res.item_ids) == 4
    assert len(set(res.item_ids)) == 4
    assert store.items[res.anchor_id].sp_primary == target_sp
    assert res.sp_id == target_sp

    # Non-intersecting (standard, sp) pair must not crash and must fall back cleanly
    missing_sps = sorted(set(store.sp_meta.keys()) - set(present_sps))
    if missing_sps:
        res_fb = sampler.sample_past_set(
            store,
            count=4,
            standard_filter=std_id,
            sp_filter=missing_sps[0],
            rng=rng,
        )
        assert len(res_fb.item_ids) == 4
        assert len(set(res_fb.item_ids)) == 4
        assert res_fb.fallback_used is True


def test_explore_mode_deck_and_wildcard_cover_standard_in_minimal_sessions(store: core_store.CoreStore) -> None:
    std_id = "10통과2-01-02"
    std_items = {
        it.item_id
        for it in store.items.values()
        if it.primary_standard == std_id or std_id in it.standard_ids
    }
    assert len(std_items) == 14
    assert "kice-2028-sample-08" in std_items

    rng = random.Random(2026)
    exposure: dict[str, int] = {}
    recent: set[str] = set()
    seen_all: set[str] = set()

    # 14 items / 4 slots -> ceil(14/4) = 4 sessions must cover 100% of items
    for step in range(4):
        res = sampler.sample_past_set(
            store,
            count=4,
            standard_filter=std_id,
            exposure_counts=exposure,
            recent_item_ids=recent,
            reeval_ratio=0.5,  # must be ignored in explore_mode
            explore_mode=True,
            rng=rng,
        )
        assert len(res.item_ids) == 4
        assert len(set(res.item_ids)) == 4
        assert res.fallback_used is False
        assert res.wildcard_id in res.item_ids
        assert res.wildcard_id != res.anchor_id

        # On step 0 (all unseen), verify wildcard is genuinely farthest from the 3 similar items
        if step == 0:
            others = [iid for iid in res.item_ids if iid != res.wildcard_id]
            w_max_sim = max(
                sampler.cosine_sim(store.items[o].block_bc, store.items[res.wildcard_id].block_bc)
                for o in others
            )
            remaining = [iid for iid in std_items if iid not in set(res.item_ids)]
            for cand_id in remaining:
                cand_max_sim = max(
                    sampler.cosine_sim(store.items[o].block_bc, store.items[cand_id].block_bc)
                    for o in others
                )
                assert w_max_sim <= cand_max_sim + 1e-9

        for iid in res.item_ids:
            exposure[iid] = exposure.get(iid, 0) + 1
        seen_all.update(res.item_ids)
        recent = set(res.item_ids)

    assert seen_all == std_items
    assert "kice-2028-sample-08" in seen_all


