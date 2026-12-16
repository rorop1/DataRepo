"""Active Sampling and 3-stage fallback matcher (same DCI + Block B/C similarity)."""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Iterable, Mapping

import numpy as np

from core_store import CoreStore, PastItem


@dataclass(frozen=True)
class SampledSet:
    dci_id: str
    dci_label: str
    item_ids: tuple[str, ...]
    anchor_id: str
    fallback_used: bool
    mean_bc_sim: float
    standard_id: str | None = None
    sp_id: str | None = None
    wildcard_id: str | None = None


def _item_matches_standard(item: PastItem, standard_id: str) -> bool:
    return item.primary_standard == standard_id or standard_id in item.standard_ids


def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    val = float(np.dot(a, b) / (na * nb))
    if not math.isfinite(val):
        return 0.0
    return val


def _sim_unit(sim: float) -> float:
    """Map cosine similarity into [0.0, 1.0] for scale-consistent blending."""
    return max(0.0, min(1.0, (sim + 1.0) * 0.5))


def _mean_pairwise_bc_sim(store: CoreStore, item_ids: list[str]) -> float:
    if len(item_ids) < 2:
        return 1.0
    sims: list[float] = []
    for i in range(len(item_ids)):
        vi = store.items[item_ids[i]].block_bc
        for j in range(i + 1, len(item_ids)):
            vj = store.items[item_ids[j]].block_bc
            sims.append(cosine_sim(vi, vj))
    return float(sum(sims) / len(sims)) if sims else 0.0


def _bt_competition_priority(
    item_id: str,
    same_dci_ids: list[str],
    exposure_counts: Mapping[str, int],
    bt_scores: Mapping[str, float],
) -> float:
    """Higher score = higher priority (low exposure + close same-DCI BT competitors)."""
    exp = exposure_counts.get(item_id, 0)
    exp_bonus = 1.0 / (1.0 + exp)
    if item_id not in bt_scores or len(same_dci_ids) < 2:
        return exp_bonus
    my_score = bt_scores[item_id]
    gaps = [abs(my_score - bt_scores[oid]) for oid in same_dci_ids if oid != item_id and oid in bt_scores]
    if not gaps:
        return exp_bonus
    # Average closeness to up to 3 closest rivals (captures competitive neighborhood, not just 1 pair)
    gaps.sort()
    nearest = gaps[:3]
    closeness = sum(math.exp(-g / 100.0) for g in nearest) / len(nearest)
    return exp_bonus + closeness


def _select_anchor(
    candidates: list[PastItem],
    all_items: list[PastItem],
    exposure_counts: Mapping[str, int],
    bt_scores: Mapping[str, float],
    recent_set: set[str],
    reeval_ratio: float,
    rng: random.Random,
) -> PastItem:
    if not candidates:
        raise ValueError("No eligible candidates available for anchor selection")

    non_recent = [it for it in candidates if it.item_id not in recent_set]
    pool = non_recent if non_recent else candidates

    unseen = [it for it in pool if exposure_counts.get(it.item_id, 0) == 0]
    seen = [it for it in pool if exposure_counts.get(it.item_id, 0) > 0]

    clamped_reeval = max(0.0, min(1.0, float(reeval_ratio)))
    use_seen = bool(seen) and (not unseen or rng.random() < clamped_reeval)
    if not use_seen and unseen:
        return rng.choice(unseen)

    active_pool = seen if seen else pool
    # Build same-DCI neighbor index from full eligible pool so recent rivals are not dropped
    by_dci: dict[str, list[str]] = {}
    for it in all_items:
        by_dci.setdefault(it.dci_primary, []).append(it.item_id)

    scored = [
        (
            _bt_competition_priority(it.item_id, by_dci.get(it.dci_primary, []), exposure_counts, bt_scores),
            rng.random(),
            it,
        )
        for it in active_pool
    ]
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    top_k = max(1, min(5, len(scored)))
    return rng.choice([t[2] for t in scored[:top_k]])


def sample_past_set(
    store: CoreStore,
    *,
    count: int = 4,
    dci_filter: str | None = None,
    standard_filter: str | None = None,
    sp_filter: str | None = None,
    exposure_counts: Mapping[str, int] | None = None,
    bt_scores: Mapping[str, float] | None = None,
    recent_item_ids: Iterable[str] | None = None,
    exclude_item_ids: Iterable[str] | None = None,
    reeval_ratio: float = 0.15,
    explore_mode: bool = False,
    rng: random.Random | None = None,
) -> SampledSet:
    """Sample `count` unique past items respecting standard / DCI / SP + Block B/C fallback."""
    if count < 1:
        raise ValueError("count must be >= 1")

    rng = rng or random.Random()
    exp_map: Mapping[str, int] = exposure_counts or {}
    bt_map: Mapping[str, float] = bt_scores or {}
    recent_set = set(recent_item_ids or ())
    exclude_set = set(exclude_item_ids or ())

    all_candidates = [it for it in store.items.values() if it.item_id not in exclude_set]
    if len(all_candidates) < count:
        raise ValueError(f"Not enough eligible items ({len(all_candidates)}) to sample {count}")

    if dci_filter:
        dci_candidates = [it for it in all_candidates if it.dci_primary == dci_filter]
        if not dci_candidates:
            raise ValueError(f"Unknown or empty DCI filter: {dci_filter}")
    else:
        dci_candidates = all_candidates

    if standard_filter:
        std_candidates = [it for it in dci_candidates if _item_matches_standard(it, standard_filter)]
        if not std_candidates:
            raise ValueError(f"Unknown or empty standard filter: {standard_filter}")
        anchor_pool = std_candidates
    else:
        anchor_pool = dci_candidates

    fallback_used = False
    if sp_filter:
        if sp_filter not in store.sp_meta and not any(it.sp_primary == sp_filter for it in all_candidates):
            raise ValueError(f"Unknown or empty SP filter: {sp_filter}")
        sp_matched = [it for it in anchor_pool if it.sp_primary == sp_filter]
        if sp_matched:
            anchor_pool = sp_matched
        else:
            # Sparse (standard/DCI, SP) pair with 0 direct intersection: fall back to closest Block B/C in anchor_pool
            fallback_used = True
            sp_vecs = [it.block_bc for it in all_candidates if it.sp_primary == sp_filter]
            if sp_vecs:
                sp_centroid = np.mean(np.stack(sp_vecs, axis=0), axis=0)
                ranked_by_sp = sorted(
                    anchor_pool,
                    key=lambda it: cosine_sim(sp_centroid, it.block_bc),
                    reverse=True,
                )
                anchor_pool = ranked_by_sp[: max(1, min(3, len(ranked_by_sp)))]

    explore_min_exp: int | None = None
    if explore_mode:
        explore_min_exp = min(exp_map.get(it.item_id, 0) for it in anchor_pool)
        deck_items = [it for it in anchor_pool if exp_map.get(it.item_id, 0) <= explore_min_exp]
        deck_non_recent = [it for it in deck_items if it.item_id not in recent_set]
        anchor = rng.choice(deck_non_recent if deck_non_recent else deck_items)
    else:
        anchor = _select_anchor(anchor_pool, all_candidates, exp_map, bt_map, recent_set, reeval_ratio, rng)
    target_dci = anchor.dci_primary
    selected: list[str] = [anchor.item_id]
    selected_set: set[str] = {anchor.item_id}
    wildcard_id: str | None = None

    def _partner_sort_key(cand: PastItem, use_full_vec: bool = False) -> tuple:
        is_recent = 1 if cand.item_id in recent_set else 0
        raw_sim = (
            cosine_sim(anchor.vector_839d, cand.vector_839d)
            if use_full_vec
            else cosine_sim(anchor.block_bc, cand.block_bc)
        )
        sim_n = _sim_unit(raw_sim)
        cand_exp = exp_map.get(cand.item_id, 0)
        if explore_mode and explore_min_exp is not None:
            # Deck coverage-first: current-round unseen items strictly precede already-seen items,
            # then non-recent, then closest Block B/C similarity.
            round_excess = 0 if cand_exp <= explore_min_exp else 1
            return (round_excess, is_recent, cand_exp, -sim_n, rng.random())
        # Scale-consistent scoring in [0, 1.25]:
        # - Both rated: 0.45 * sim + 0.55 * bt_closeness + small low-exp tie bonus
        # - Unrated partner (exposure == 0): gets explicit unseen priority boost while respecting similarity
        if anchor.item_id in bt_map and cand.item_id in bt_map:
            bt_gap = abs(bt_map[anchor.item_id] - bt_map[cand.item_id])
            bt_closeness = math.exp(-bt_gap / 100.0)
            combined = 0.45 * sim_n + 0.55 * bt_closeness + 0.05 / (1.0 + cand_exp)
        else:
            unseen_bonus = 0.25 if cand_exp == 0 else 0.05 / (1.0 + cand_exp)
            combined = 0.75 * sim_n + unseen_bonus
        return (is_recent, -combined, rng.random())

    def _wildcard_sort_key(cand: PastItem, use_full_vec: bool = False) -> tuple:
        is_recent = 1 if cand.item_id in recent_set else 0
        cand_exp = exp_map.get(cand.item_id, 0)
        round_excess = 0 if (explore_min_exp is not None and cand_exp <= explore_min_exp) else 1
        sims = [
            cosine_sim(store.items[sid].vector_839d, cand.vector_839d)
            if use_full_vec
            else cosine_sim(store.items[sid].block_bc, cand.block_bc)
            for sid in selected
        ]
        max_sim = max(sims) if sims else 0.0
        mean_sim = (sum(sims) / len(sims)) if sims else 0.0
        # Deck coverage-first, then non-recent, then farthest from already-selected cluster (lowest max_sim).
        return (round_excess, is_recent, cand_exp, max_sim, mean_sim, rng.random())

    def _build_stage_specs() -> list[tuple[list[PastItem], bool, bool]]:
        stages: list[tuple[list[PastItem], bool, bool]] = []
        if standard_filter:
            # 1) Same standard + same SP (if sp_filter specified)
            if sp_filter:
                stages.append((
                    [
                        it
                        for it in all_candidates
                        if it.item_id not in selected_set
                        and _item_matches_standard(it, standard_filter)
                        and it.sp_primary == sp_filter
                    ],
                    False,
                    False,
                ))
            # 2) Same standard + same DCI (respects both standard & DCI, ranked by Block B/C ≈ SP)
            stages.append((
                [
                    it
                    for it in all_candidates
                    if it.item_id not in selected_set
                    and _item_matches_standard(it, standard_filter)
                    and it.dci_primary == target_dci
                ],
                False,
                False,
            ))
            # 3) Same standard across other DCIs (if standard spans multiple DCIs)
            stages.append((
                [
                    it
                    for it in all_candidates
                    if it.item_id not in selected_set
                    and _item_matches_standard(it, standard_filter)
                ],
                False,
                False,
            ))
            # 4) DCI fallback: same DCI cluster across adjacent standards (Block B/C ≈ SP)
            stages.append((
                [
                    it
                    for it in all_candidates
                    if it.item_id not in selected_set and it.dci_primary == target_dci
                ],
                False,
                True,
            ))
        else:
            # Stage 1: same DCI (+ optional SP preference) ranked by Block B/C similarity
            if sp_filter:
                stages.append((
                    [
                        it
                        for it in all_candidates
                        if it.item_id not in selected_set
                        and it.dci_primary == target_dci
                        and it.sp_primary == sp_filter
                    ],
                    False,
                    False,
                ))
            stages.append((
                [
                    it
                    for it in all_candidates
                    if it.item_id not in selected_set and it.dci_primary == target_dci
                ],
                False,
                bool(sp_filter),
            ))
        # Same-discipline fallback via Block A+B+C (only when same-standard/DCI has fewer than `count` items)
        stages.append((
            [
                it
                for it in all_candidates
                if it.item_id not in selected_set and it.discipline == anchor.discipline
            ],
            True,
            True,
        ))
        # Emergency global fallback (only if synthetic mini-store has < count items in entire discipline)
        stages.append((
            [it for it in all_candidates if it.item_id not in selected_set],
            True,
            True,
        ))
        return stages

    def _append_from(
        pool: list[PastItem],
        *,
        limit: int,
        use_full_vec: bool = False,
        mark_fallback: bool = False,
        wildcard: bool = False,
    ) -> None:
        nonlocal fallback_used, wildcard_id
        if len(selected) >= limit or not pool:
            return
        key_fn = _wildcard_sort_key if wildcard else _partner_sort_key
        ordered = sorted(pool, key=lambda c: key_fn(c, use_full_vec=use_full_vec))
        added_any = False
        for cand in ordered:
            if len(selected) >= limit:
                break
            if cand.item_id in selected_set:
                continue
            selected.append(cand.item_id)
            selected_set.add(cand.item_id)
            if wildcard and wildcard_id is None:
                wildcard_id = cand.item_id
            added_any = True
        if added_any and mark_fallback:
            fallback_used = True

    similar_limit = (count - 1) if (explore_mode and count >= 4) else count
    for pool, use_full_vec, mark_fallback in _build_stage_specs():
        if len(selected) >= similar_limit:
            break
        _append_from(pool, limit=similar_limit, use_full_vec=use_full_vec, mark_fallback=mark_fallback)

    if len(selected) < count:
        for pool, use_full_vec, mark_fallback in _build_stage_specs():
            if len(selected) >= count:
                break
            _append_from(
                pool,
                limit=count,
                use_full_vec=use_full_vec,
                mark_fallback=mark_fallback,
                wildcard=explore_mode,
            )

    mean_sim = _mean_pairwise_bc_sim(store, selected)
    rng.shuffle(selected)

    base_dci_label = store.dci_meta.get(target_dci, {}).get("label", target_dci)
    if standard_filter:
        std_info = store.standards_enriched.get(standard_filter, {})
        std_domain = str(std_info.get("domain") or "").strip()
        std_head = f"{standard_filter} ({std_domain})" if std_domain else standard_filter
        display_label = f"{std_head} · {target_dci}"
    else:
        display_label = base_dci_label
    if sp_filter:
        sp_ko = store.sp_meta.get(sp_filter, {}).get("label_ko", "")
        sp_tag = f"{sp_filter} ({sp_ko})" if sp_ko else sp_filter
        display_label = f"{display_label} · {sp_tag}"

    return SampledSet(
        dci_id=target_dci,
        dci_label=display_label,
        item_ids=tuple(selected),
        anchor_id=anchor.item_id,
        fallback_used=fallback_used,
        mean_bc_sim=mean_sim,
        standard_id=standard_filter,
        sp_id=sp_filter,
        wildcard_id=wildcard_id,
    )


_TIER_RANK = {"KICE": 3, "G2": 2, "G1": 1}


def select_cross_unit_donors(
    store: CoreStore,
    *,
    target_dci: str,
    eval_item_ids: Iterable[str],
    count: int = 2,
    bt_scores: Mapping[str, float] | None = None,
    trash_item_ids: Iterable[str] | None = None,
    target_bc_vector: np.ndarray | None = None,
    rng: random.Random | None = None,
) -> tuple[str, ...]:
    """Select `count` cross-unit donors (different DCI, disjoint from eval_item_ids and trash).

    Priority hierarchy (per SPEC / Interview T14-15):
      1. Personal BT upper-tier rated items (shrunk within-DCI BT >= 1000.0):
         ranked by Block B/C similarity + shrunk BT strength (strictly above external labels).
      2. Unrated fallback: strict KICE -> G2 -> G1 tier preference blended with Block B/C similarity.
      3. Rated bottom-tier items (BT < 1000.0): deprioritized below good unrated KICE/G2 fallbacks
         so consistently low-ranked items are never promoted as positive donors.
    """
    eval_set = set(eval_item_ids)
    trash_set = set(trash_item_ids or ())
    bt_map: Mapping[str, float] = bt_scores or {}
    rng = rng or random.Random(0)

    if target_bc_vector is None:
        vecs = [store.items[iid].block_bc for iid in eval_set if iid in store.items]
        if vecs:
            target_bc_vector = np.mean(np.stack(vecs, axis=0), axis=0)
        else:
            any_item = next(iter(store.items.values()), None)
            bc_dim = any_item.block_bc.shape[0] if any_item is not None else 19
            target_bc_vector = np.zeros(bc_dim, dtype=np.float64)

    candidates = [
        it
        for it in store.items.values()
        if it.dci_primary != target_dci
        and it.item_id not in eval_set
        and it.item_id not in trash_set
    ]
    if not candidates:
        return ()

    def _donor_key(cand: PastItem) -> tuple[int, float, float]:
        sim_n = _sim_unit(cosine_sim(target_bc_vector, cand.block_bc))
        tier_rank = _TIER_RANK.get(cand.source_tier, 0)
        if cand.item_id in bt_map:
            bt_val = float(bt_map[cand.item_id])
            if bt_val >= 1000.0:
                # Bucket 3: Personal upper-tier rated donor (shrunk tanh quality in [0.5, 1.0))
                bt_q = 0.5 + 0.5 * math.tanh((bt_val - 1000.0) / 100.0)
                return (3, 0.55 * sim_n + 0.45 * bt_q, rng.random())
            # Bucket 0: Rated bottom-tier donor (below average in user's own blind rankings)
            bt_q = 0.5 + 0.5 * math.tanh((bt_val - 1000.0) / 100.0)
            return (0, 0.55 * sim_n + 0.45 * bt_q, rng.random())
        # Unrated fallback: strict KICE (bucket 2) -> G2/G1 (bucket 1) with similarity ranking
        if tier_rank == 3:
            return (2, sim_n, rng.random())
        return (1, 0.70 * sim_n + 0.30 * (tier_rank / 2.0), rng.random())

    candidates.sort(key=_donor_key, reverse=True)
    return tuple(c.item_id for c in candidates[:count])
