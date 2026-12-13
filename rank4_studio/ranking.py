"""Tie-aware Iterative Bradley-Terry solver and AI version scorecard for Rank4 Studio."""

from __future__ import annotations

from collections import defaultdict, deque
import math
from typing import Any, Iterable


def _valid_finite_rank(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f) or not (1.0 <= f <= 4.0):
        return None
    return f


def _extract_pairwise_graph(
    sessions: Iterable[dict[str, Any]],
    *,
    include_ai: bool = False,
) -> tuple[dict[str, float], dict[str, dict[str, float]], set[str]]:
    """Build validated pairwise wins/matches graph from submitted sessions."""
    wins: dict[str, float] = defaultdict(float)
    matches: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    items: set[str] = set()

    for sess in sessions:
        if sess.get("status") != "submitted":
            continue
        if sess.get("mode") == "blind_search":
            continue
        valid_cards: list[tuple[str, float]] = []
        seen_in_session: set[str] = set()
        duplicate_detected = False
        for card in sess.get("cards", []):
            if not include_ai and card.get("is_ai"):
                continue
            iid = str(card.get("item_id") or "").strip()
            rank = _valid_finite_rank(card.get("rank"))
            if not iid or rank is None:
                continue
            if iid in seen_in_session:
                duplicate_detected = True
                break
            seen_in_session.add(iid)
            valid_cards.append((iid, rank))

        if duplicate_detected or len(valid_cards) < 2:
            continue

        for i in range(len(valid_cards)):
            id_i, rank_i = valid_cards[i]
            items.add(id_i)
            for j in range(i + 1, len(valid_cards)):
                id_j, rank_j = valid_cards[j]
                items.add(id_j)
                matches[id_i][id_j] += 1.0
                matches[id_j][id_i] += 1.0
                if abs(rank_i - rank_j) < 1e-9:
                    wins[id_i] += 0.5
                    wins[id_j] += 0.5
                elif rank_i < rank_j:
                    wins[id_i] += 1.0
                else:
                    wins[id_j] += 1.0

    # Exclude isolated items with 0 comparisons
    connected_items = {iid for iid in items if matches.get(iid)}
    return wins, matches, connected_items


def _connected_components(items: set[str], matches: dict[str, dict[str, float]]) -> list[list[str]]:
    """Split comparison graph into sorted connected components."""
    visited: set[str] = set()
    components: list[list[str]] = []
    for start in sorted(items):
        if start in visited:
            continue
        comp: list[str] = []
        queue: deque[str] = deque([start])
        visited.add(start)
        while queue:
            node = queue.popleft()
            comp.append(node)
            for nxt in sorted(matches[node].keys()):
                if nxt in items and nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        components.append(sorted(comp))
    return components


def _solve_component_bt(
    comp_items: list[str],
    wins: dict[str, float],
    matches: dict[str, dict[str, float]],
    *,
    prior: float,
    max_iter: int,
    tol: float,
) -> dict[str, float]:
    """Solve regularized Bradley-Terry MM for one connected component.

    Uses a true symmetric prior against a fixed baseline strength of 1.0:
    `prior` pseudo-wins and `prior` pseudo-losses (`2 * prior` total pseudo-matches),
    so the log-likelihood is strictly concave and anchored at strength = 1.0 (score = 1000.0)
    without conflicting geometric-mean rescaling.
    """
    strength: dict[str, float] = {iid: 1.0 for iid in comp_items}
    for _ in range(max_iter):
        new_strength: dict[str, float] = {}
        max_diff = 0.0
        for iid in comp_items:
            w_i = wins[iid] + prior
            denom = (2.0 * prior) / (strength[iid] + 1.0)
            for opp, n_ij in matches[iid].items():
                if opp in strength:
                    denom += n_ij / (strength[iid] + strength[opp])
            val = max(w_i / denom if denom > 0 else 1.0, 1e-12)
            new_strength[iid] = val
            diff = abs(val - strength[iid])
            if diff > max_diff:
                max_diff = diff
        strength = new_strength
        if max_diff < tol:
            break
    return {iid: round(1000.0 + 100.0 * math.log(strength[iid]), 2) for iid in comp_items}


def compute_bradley_terry(
    sessions: Iterable[dict[str, Any]],
    *,
    max_iter: int = 1000,
    tol: float = 1e-8,
    prior: float = 0.5,
    include_ai: bool = False,
) -> dict[str, float]:
    """Compute tie-aware Iterative Bradley-Terry scores from submitted sessions.

    - Ties count as 0.5 wins for each item. Skipped sessions are ignored.
    - By default excludes ephemeral 1-shot AI items so they do not distort past-item BT rankings.
    - Uses a symmetric shrinkage prior (`prior` wins + `prior` losses against baseline 1.0)
      solved per connected component, returning Elo-like scores centered around 1000.0.
    """
    wins, matches, items = _extract_pairwise_graph(sessions, include_ai=include_ai)
    if not items:
        return {}

    scores: dict[str, float] = {}
    for comp in _connected_components(items, matches):
        scores.update(
            _solve_component_bt(comp, wins, matches, prior=prior, max_iter=max_iter, tol=tol)
        )
    return scores


def compute_item_stats(sessions: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Aggregate exposures, gem/trash flags, average rank, and BT score per item_id."""
    session_list = list(sessions)
    bt_scores = compute_bradley_terry(session_list, include_ai=False)

    agg: dict[str, dict[str, Any]] = {}
    for sess in session_list:
        if sess.get("status") != "submitted":
            continue
        if sess.get("mode") == "blind_search":
            continue
        for card in sess.get("cards", []):
            iid = card.get("item_id")
            rank = _valid_finite_rank(card.get("rank"))
            if not iid or rank is None:
                continue
            entry = agg.setdefault(
                iid,
                {
                    "item_id": iid,
                    "is_ai": bool(card.get("is_ai", False)),
                    "source_tier": card.get("source_tier", "AI" if card.get("is_ai") else "G1"),
                    "exposures": 0,
                    "gem_count": 0,
                    "trash_count": 0,
                    "_rank_sum": 0.0,
                },
            )
            entry["exposures"] += 1
            entry["_rank_sum"] += rank
            if card.get("flag") == "gem":
                entry["gem_count"] += 1
            elif card.get("flag") == "trash":
                entry["trash_count"] += 1

    out: dict[str, dict[str, Any]] = {}
    for iid, entry in agg.items():
        exposures = entry["exposures"]
        out[iid] = {
            "item_id": iid,
            "is_ai": entry["is_ai"],
            "source_tier": entry["source_tier"],
            "exposures": exposures,
            "gem_count": entry["gem_count"],
            "trash_count": entry["trash_count"],
            "avg_rank": round(entry["_rank_sum"] / exposures, 3) if exposures else 0.0,
            "bt_score": bt_scores.get(iid, 1000.0),
        }
    return out


def compute_ai_scorecard(sessions: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate AI performance by (prompt_version, model_id), excluding skipped sessions."""
    buckets: dict[tuple[str, str], dict[str, float]] = {}

    for sess in sessions:
        if sess.get("status") != "submitted":
            continue
        cards = [c for c in sess.get("cards", []) if _valid_finite_rank(c.get("rank")) is not None]
        ai_cards = [c for c in cards if c.get("is_ai")]
        past_cards = [c for c in cards if not c.get("is_ai")]
        if not ai_cards:
            continue

        for ai in ai_cards:
            pv = str(ai.get("prompt_version") or "unknown")
            mid = str(ai.get("model_id") or "unknown")
            key = (pv, mid)
            b = buckets.setdefault(
                key,
                {"n": 0.0, "rank_sum": 0.0, "top2": 0.0, "vs_past_wins": 0.0, "vs_past_total": 0.0},
            )
            r_ai = float(ai["rank"])
            b["n"] += 1.0
            b["rank_sum"] += r_ai
            if r_ai <= 2.0:
                b["top2"] += 1.0
            for past in past_cards:
                r_p = float(past["rank"])
                b["vs_past_total"] += 1.0
                if abs(r_ai - r_p) < 1e-9:
                    b["vs_past_wins"] += 0.5
                elif r_ai < r_p:
                    b["vs_past_wins"] += 1.0

    rows: list[dict[str, Any]] = []
    for (pv, mid), b in sorted(buckets.items()):
        n = int(b["n"])
        rows.append(
            {
                "prompt_version": pv,
                "model_id": mid,
                "n_sessions": n,
                "avg_rank": round(b["rank_sum"] / n, 3) if n else 0.0,
                "top2_rate": round(b["top2"] / n, 4) if n else 0.0,
                "vs_past_win_rate": round(b["vs_past_wins"] / b["vs_past_total"], 4)
                if b["vs_past_total"] > 0
                else 0.0,
            }
        )
    return rows
