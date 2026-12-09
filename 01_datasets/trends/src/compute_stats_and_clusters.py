"""Stage 1 deterministic pipeline: exam-tier stratified stats + Block B+C clustering.

Reads ``unified_v2_287.db`` (strictly Read-Only) and ``standards_enriched.json``
to produce:
  1. ``deterministic_stats.json``: 31 standards x 4 EXAM_TIER_PRESETS + KICE-vs-Mock divergence
  2. ``cluster_map.json``: active Block B+C (30:70) cross-standard archetype clusters
  3. ``clustering_comparison.json`` & ``clustering_comparison.md``: side-by-side
     diagnostic comparison of Candidate A (unconstrained), Candidate A-capped
     (max cluster share <= 20%), and Candidate B (2-tier pattern-first split).
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics import silhouette_score

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tier_presets import (  # noqa: E402
    DEFAULT_TIER_PRESET,
    EXAM_TIER_PRESETS,
    classify_exam_tier,
    effective_sample_size,
    weighted_category_distribution,
    weighted_mean,
    weighted_multi_label_rates,
)

DEFAULT_DB_PATH = Path(r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db")
DEFAULT_STANDARDS_PATH = Path(r"C:\Data\02_curriculum\standards\standards_enriched.json")
DEFAULT_OUT_DIR = Path(r"C:\Data\01_datasets\trends\outputs")

BC_WEIGHTS: tuple[float, float] = (0.30, 0.70)
K_RANGE: tuple[int, int] = (8, 14)
DEFAULT_MAX_CLUSTER_SHARE: float = 0.20

BLOCK_B_NAMES: tuple[str, ...] = (
    "fmt_table_grp",
    "fmt_table_numeric_grp",
    "fmt_graph_grp",
    "fmt_graph_complex_grp",
    "fmt_exp_setup",
    "fmt_model_spatial",
    "fmt_photo_illust",
    "fmt_process_schema",
    "fmt_passage_d",
    "fmt_dialogue",
    "has_same_type_multi_panel_d",
)

BLOCK_C_NAMES: tuple[str, ...] = (
    "pat_concept",
    "pat_data_trend",
    "pat_quant_calc",
    "pat_inquiry_control",
    "solve_multi_synthesis",
    "hops_1_d",
    "hops_2_d",
    "hops_3_d",
    "demand_quant_compare_d",
    "demand_causal_predict_d",
    "unk_entity_nl_d",
    "unk_value_nl_d",
    "unk_axis_cond_nl_d",
    "unk_relation_nl_d",
)

PATTERN_ORDER: tuple[str, ...] = (
    "concept",
    "data_trend",
    "quant_calc",
    "inquiry_control",
)

PATTERN_SHORT: dict[str, str] = {
    "concept": "CONCEPT",
    "data_trend": "DATA",
    "quant_calc": "CALC",
    "inquiry_control": "INQ",
}

DOMAIN_PREFIX_MAP: dict[str, int] = {
    "10통과1-01": 1,
    "10통과1-02": 2,
    "10통과1-03": 3,
    "10통과2-01": 4,
    "10통과2-02": 5,
    "10통과2-03": 6,
}


def strip_std_code(code: str) -> str:
    return code.strip().strip("[]")


def std_to_domain_num(std_id: str) -> int:
    clean = strip_std_code(std_id)
    for prefix, num in DOMAIN_PREFIX_MAP.items():
        if clean.startswith(prefix):
            return num
    raise ValueError(f"Cannot infer domain_num from standard_id={std_id!r}")


def l2_normalize_vec(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    if norm <= 1e-12:
        return np.zeros_like(vec, dtype=np.float64)
    return (vec / norm).astype(np.float64)


def combine_bc(
    block_b: Sequence[float],
    block_c: Sequence[float],
    weights: tuple[float, float] = BC_WEIGHTS,
) -> np.ndarray:
    """Combine L2-normalized Block B (11D) and Block C (14D) with (w_b, w_c) energy."""
    wb, wc = weights
    vb = l2_normalize_vec(np.asarray(block_b, dtype=np.float64))
    vc = l2_normalize_vec(np.asarray(block_c, dtype=np.float64))
    raw = np.concatenate([vb * math.sqrt(wb), vc * math.sqrt(wc)])
    return l2_normalize_vec(raw)


def load_standards(standards_path: Path) -> list[dict[str, Any]]:
    """Load the 31 official standards from standards_enriched.json."""
    with standards_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    standards: list[dict[str, Any]] = []
    for entry in raw:
        std_code = entry["standard_code"]
        std_id = strip_std_code(std_code)
        standards.append(
            {
                "standard_id": std_id,
                "standard_code": std_code,
                "subject": entry["subject"],
                "domain_num": std_to_domain_num(std_id),
                "domain_name": entry["domain_name"],
                "standard_text": entry["standard_text"],
            }
        )
    return standards


def load_items_readonly(db_path: Path) -> list[dict[str, Any]]:
    """Load all 287 items and v2_67d Block B/C vectors strictly in Read-Only mode."""
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT
                q.id,
                q.dataset,
                q.sub_source,
                q.exam_id,
                q.q_num,
                q.score,
                q.standard_ids_json,
                q.secondary_standard_ids_json,
                fv.primary_standard,
                fv.domain_num,
                fv.has_secondary_std,
                fv.vector_schema,
                fv.block_b_json,
                fv.block_c_json,
                fv.materials_list_json,
                fv.panel_count,
                fv.is_multi_panel,
                fv.choice_format_cat,
                fv.primary_pattern_4way,
                fv.solve_multi_synthesis,
                fv.reasoning_hops,
                fv.demand_quant_compare,
                fv.demand_causal_predict,
                fv.masking_mode,
                fv.puzzle_tier,
                fv.unk_entity_cnt,
                fv.unk_value_cnt,
                fv.unk_axis_cond_cnt,
                fv.unk_relation_cnt
            FROM questions q
            JOIN fair_vectors fv ON q.id = fv.id
            ORDER BY q.id ASC
            """
        ).fetchall()
    finally:
        conn.close()

    items: list[dict[str, Any]] = []
    for row in rows:
        prim_raw = json.loads(row["standard_ids_json"] or "[]")
        prim_stds = [strip_std_code(s) for s in prim_raw if s]
        if not prim_stds and row["primary_standard"]:
            prim_stds = [strip_std_code(row["primary_standard"])]
        sec_raw = json.loads(row["secondary_standard_ids_json"] or "[]")
        sec_stds = [strip_std_code(s) for s in sec_raw if s]
        mat_raw = json.loads(row["materials_list_json"] or "[]")
        mat_types = [m["type"] for m in mat_raw if isinstance(m, dict) and m.get("type")]
        block_b = json.loads(row["block_b_json"])
        block_c = json.loads(row["block_c_json"])
        vec_bc = combine_bc(block_b, block_c, BC_WEIGHTS)
        exam_tier = classify_exam_tier(row["dataset"], row["sub_source"])

        items.append(
            {
                "id": row["id"],
                "dataset": row["dataset"],
                "sub_source": row["sub_source"],
                "exam_tier": exam_tier,
                "exam_id": row["exam_id"],
                "q_num": row["q_num"],
                "score": row["score"],
                "primary_standard": strip_std_code(row["primary_standard"]),
                "primary_standards": prim_stds,
                "is_fused_primary": len(prim_stds) >= 2,
                "secondary_standards": sec_stds,
                "domain_num": int(row["domain_num"]),
                "vector_schema": row["vector_schema"],
                "block_b": block_b,
                "block_c": block_c,
                "vec_bc": vec_bc,
                "materials": mat_types,
                "panel_count": int(row["panel_count"]),
                "is_multi_panel": int(row["is_multi_panel"]),
                "choice_format_cat": row["choice_format_cat"],
                "primary_pattern_4way": row["primary_pattern_4way"],
                "solve_multi_synthesis": int(row["solve_multi_synthesis"]),
                "reasoning_hops": int(row["reasoning_hops"]),
                "demand_quant_compare": int(row["demand_quant_compare"]),
                "demand_causal_predict": int(row["demand_causal_predict"]),
                "masking_mode": row["masking_mode"],
                "puzzle_tier": row["puzzle_tier"],
            }
        )
    return items


def _ward_cluster_labels(vectors: np.ndarray, k: int) -> np.ndarray:
    """Deterministic Ward clustering on L2-normalized vectors."""
    if k <= 1 or len(vectors) <= 1:
        return np.zeros(len(vectors), dtype=int)
    model = AgglomerativeClustering(n_clusters=k, metric="euclidean", linkage="ward")
    return model.fit_predict(vectors)


def _cosine_silhouette(vectors: np.ndarray, labels: np.ndarray) -> float:
    unique = set(int(x) for x in labels)
    if len(unique) < 2 or len(unique) >= len(vectors):
        return 0.0
    return float(silhouette_score(vectors, labels, metric="cosine"))


def _split_oversized_clusters(
    vectors: np.ndarray,
    labels: np.ndarray,
    max_size: int,
    max_k: int,
) -> np.ndarray:
    """Iteratively bisect the largest cluster if it exceeds max_size while k < max_k."""
    cur = labels.copy()
    next_label = int(cur.max()) + 1 if len(cur) > 0 else 0
    while True:
        counts = Counter(int(x) for x in cur)
        n_clusters = len(counts)
        largest_lbl, largest_sz = max(counts.items(), key=lambda kv: (kv[1], -kv[0]))
        if largest_sz <= max_size or n_clusters >= max_k:
            break
        idxs = np.where(cur == largest_lbl)[0]
        sub_labels = _ward_cluster_labels(vectors[idxs], 2)
        # Keep label 0 on largest_lbl, assign label 1 to next_label
        for idx, sl in zip(idxs, sub_labels):
            if sl == 1:
                cur[idx] = next_label
        next_label += 1
    return cur


def _cluster_candidate_a_free(
    items: Sequence[dict[str, Any]],
    vectors: np.ndarray,
    k_min: int = K_RANGE[0],
    k_max: int = K_RANGE[1],
) -> tuple[dict[str, str], dict[str, Any]]:
    """Candidate A (free): pure unsupervised Ward on 25D Block B+C, best cosine silhouette."""
    sweep: list[dict[str, Any]] = []
    best_score = -2.0
    best_labels: np.ndarray | None = None
    best_k = k_min

    for k in range(k_min, k_max + 1):
        labels = _ward_cluster_labels(vectors, k)
        sil = _cosine_silhouette(vectors, labels)
        counts = Counter(int(x) for x in labels)
        max_share = max(counts.values()) / len(items)
        sweep.append(
            {
                "k": k,
                "silhouette_cosine": round(sil, 4),
                "min_size": min(counts.values()),
                "max_size": max(counts.values()),
                "max_share": round(max_share, 4),
            }
        )
        if sil > best_score + 1e-9:
            best_score = sil
            best_labels = labels
            best_k = k

    assert best_labels is not None
    mapping = _canonicalize_cluster_ids(items, best_labels, prefix="CA")
    meta = {
        "method": "candidate_a_free",
        "description": "Pure unsupervised Ward on 25D Block B+C (30:70), best cosine silhouette in k=[8..14]",
        "selected_k": best_k,
        "k_sweep": sweep,
    }
    return mapping, meta


def _cluster_candidate_a_capped(
    items: Sequence[dict[str, Any]],
    vectors: np.ndarray,
    max_cluster_share: float = DEFAULT_MAX_CLUSTER_SHARE,
    k_min: int = K_RANGE[0],
    k_max: int = K_RANGE[1],
) -> tuple[dict[str, str], dict[str, Any]]:
    """Candidate A (capped): unsupervised Ward with max cluster share <= max_cluster_share."""
    max_size = int(math.floor(len(items) * max_cluster_share))
    sweep: list[dict[str, Any]] = []
    best_valid: tuple[float, int, np.ndarray] | None = None
    fallback: tuple[float, int, np.ndarray] | None = None

    for k in range(k_min, k_max + 1):
        raw_labels = _ward_cluster_labels(vectors, k)
        labels = _split_oversized_clusters(vectors, raw_labels, max_size=max_size, max_k=k_max)
        actual_k = len(set(int(x) for x in labels))
        sil = _cosine_silhouette(vectors, labels)
        counts = Counter(int(x) for x in labels)
        cur_max = max(counts.values())
        cur_min = min(counts.values())
        feasible = cur_max <= max_size and k_min <= actual_k <= k_max
        sweep.append(
            {
                "base_k": k,
                "actual_k": actual_k,
                "silhouette_cosine": round(sil, 4),
                "min_size": cur_min,
                "max_size": cur_max,
                "max_share": round(cur_max / len(items), 4),
                "feasible": feasible,
            }
        )
        if feasible:
            if best_valid is None or sil > best_valid[0] + 1e-9:
                best_valid = (sil, actual_k, labels)
        if fallback is None or sil > fallback[0] + 1e-9:
            fallback = (sil, actual_k, labels)

    chosen = best_valid if best_valid is not None else fallback
    assert chosen is not None
    mapping = _canonicalize_cluster_ids(items, chosen[2], prefix="CAC")
    meta = {
        "method": "candidate_a_capped",
        "description": (
            f"Unsupervised Ward on 25D Block B+C (30:70) with max cluster share <= {max_cluster_share:.0%} "
            f"(max_size={max_size}), best cosine silhouette in k=[8..14]"
        ),
        "max_cluster_share": max_cluster_share,
        "selected_k": chosen[1],
        "k_sweep": sweep,
    }
    return mapping, meta


def _cluster_candidate_b_2tier(
    items: Sequence[dict[str, Any]],
    vectors: np.ndarray,
    max_cluster_share: float = 0.22,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Candidate B (2-tier): split by primary_pattern_4way first, then Ward sub-clustering."""
    # Sub-cluster search bounds proportional to pattern size (total k in [9..13])
    bounds: dict[str, tuple[int, int]] = {
        "concept": (4, 6),
        "data_trend": (2, 3),
        "quant_calc": (2, 2),
        "inquiry_control": (1, 2),
    }
    max_size = int(math.floor(len(items) * max_cluster_share))
    item_to_cluster: dict[str, str] = {}
    per_pattern_meta: dict[str, Any] = {}

    for pat in PATTERN_ORDER:
        idxs = [i for i, it in enumerate(items) if it["primary_pattern_4way"] == pat]
        if not idxs:
            continue
        sub_vecs = vectors[idxs]
        k_lo, k_hi = bounds.get(pat, (1, 2))
        k_hi = min(k_hi, max(1, len(idxs) // 5))
        k_lo = min(k_lo, k_hi)

        best_k = k_lo
        best_sil = -2.0
        best_labels: np.ndarray | None = None

        for k in range(k_lo, k_hi + 1):
            labels = _ward_cluster_labels(sub_vecs, k)
            counts = Counter(int(x) for x in labels)
            if k > 1 and min(counts.values()) < 4:
                continue
            sil = _cosine_silhouette(sub_vecs, labels) if k > 1 else 0.0
            # Penalize oversized clusters if a larger k avoids them
            oversized = max(counts.values()) > max_size
            score = sil - (0.25 if oversized else 0.0)
            if best_labels is None or score > best_sil + 1e-9:
                best_sil = score
                best_k = k
                best_labels = labels

        if best_labels is None:
            best_labels = _ward_cluster_labels(sub_vecs, 1)
            best_k = 1

        # Canonicalize sub-cluster numbering deterministically by (-size, first_item_id)
        groups: dict[int, list[int]] = defaultdict(list)
        for local_i, lbl in enumerate(best_labels):
            groups[int(lbl)].append(idxs[local_i])
        ordered_groups = sorted(
            groups.values(),
            key=lambda g: (-len(g), items[g[0]]["id"]),
        )
        short = PATTERN_SHORT[pat]
        for rank, g in enumerate(ordered_groups, start=1):
            cid = f"CB_{short}_{rank:02d}"
            for global_i in g:
                item_to_cluster[items[global_i]["id"]] = cid

        per_pattern_meta[pat] = {
            "n_items": len(idxs),
            "selected_sub_k": len(ordered_groups),
            "sub_sizes": [len(g) for g in ordered_groups],
        }

    meta = {
        "method": "candidate_b_2tier",
        "description": "2-tier clustering: primary_pattern_4way split first, then Ward sub-clustering on 25D Block B+C",
        "selected_k": len(set(item_to_cluster.values())),
        "per_pattern": per_pattern_meta,
    }
    return item_to_cluster, meta


def _canonicalize_cluster_ids(
    items: Sequence[dict[str, Any]],
    labels: np.ndarray,
    prefix: str,
) -> dict[str, str]:
    """Assign deterministic cluster IDs ordered by (-size, first_member_id)."""
    groups: dict[int, list[str]] = defaultdict(list)
    for item, lbl in zip(items, labels):
        groups[int(lbl)].append(item["id"])
    ordered = sorted(groups.values(), key=lambda ids: (-len(ids), min(ids)))
    mapping: dict[str, str] = {}
    for rank, ids in enumerate(ordered, start=1):
        cid = f"{prefix}_{rank:02d}"
        for item_id in ids:
            mapping[item_id] = cid
    return mapping


def _top_signature_dims(
    centroid: np.ndarray,
    names: Sequence[str],
    top_n: int = 4,
    threshold: float = 0.15,
) -> list[dict[str, Any]]:
    pairs = [
        {"dim": name, "weight": round(float(val), 4)}
        for name, val in zip(names, centroid)
        if float(val) >= threshold
    ]
    pairs.sort(key=lambda d: (-d["weight"], d["dim"]))
    return pairs[:top_n]


def _select_exemplars(
    member_items: Sequence[dict[str, Any]],
    centroid_bc: np.ndarray,
    max_exemplars: int = 3,
) -> list[str]:
    """Pick up to 3 exemplar item IDs closest to centroid_bc, prioritizing KICE items."""
    scored = [
        (float(np.dot(it["vec_bc"], centroid_bc)), it["exam_tier"] == "kice", it["id"])
        for it in member_items
    ]
    # Sort KICE items by similarity desc, id asc
    kice_scored = sorted(
        [s for s in scored if s[1]],
        key=lambda x: (-x[0], x[2]),
    )
    all_scored = sorted(scored, key=lambda x: (-x[0], x[2]))

    chosen: list[str] = []
    # Prioritize up to 2 KICE exemplars if available
    for sim, _, item_id in kice_scored[: min(2, max_exemplars)]:
        chosen.append(item_id)
    for sim, _, item_id in all_scored:
        if len(chosen) >= max_exemplars:
            break
        if item_id not in chosen:
            chosen.append(item_id)
    return chosen


def build_cluster_records(
    items: Sequence[dict[str, Any]],
    item_to_cluster: Mapping[str, str],
    method_meta: Mapping[str, Any],
) -> dict[str, Any]:
    """Build full cluster_map structure + global diagnostic metrics for one clustering result."""
    by_cluster: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        by_cluster[item_to_cluster[it["id"]]].append(it)

    vectors = np.vstack([it["vec_bc"] for it in items])
    cluster_ids_ordered = sorted(
        by_cluster.keys(),
        key=lambda cid: (-len(by_cluster[cid]), cid),
    )
    cid_to_int = {cid: idx for idx, cid in enumerate(cluster_ids_ordered)}
    int_labels = np.array([cid_to_int[item_to_cluster[it["id"]]] for it in items], dtype=int)

    sil = _cosine_silhouette(vectors, int_labels)

    clusters_out: list[dict[str, Any]] = []
    purity_num = 0
    domain_entropies: list[float] = []

    for cid in cluster_ids_ordered:
        members = sorted(by_cluster[cid], key=lambda x: x["id"])
        n = len(members)
        mat_b = np.mean([m["block_b"] for m in members], axis=0)
        mat_c = np.mean([m["block_c"] for m in members], axis=0)
        cent_b = l2_normalize_vec(mat_b)
        cent_c = l2_normalize_vec(mat_c)
        cent_bc = l2_normalize_vec(np.mean([m["vec_bc"] for m in members], axis=0))

        tier_counts = {
            "kice": sum(1 for m in members if m["exam_tier"] == "kice"),
            "g2": sum(1 for m in members if m["exam_tier"] == "g2"),
            "g1": sum(1 for m in members if m["exam_tier"] == "g1"),
        }
        pat_counts = Counter(m["primary_pattern_4way"] for m in members)
        purity_num += max(pat_counts.values())

        puzzle_counts = Counter(m["puzzle_tier"] for m in members)
        mask_counts = Counter(m["masking_mode"] for m in members)
        domain_counts = Counter(m["domain_num"] for m in members)
        std_counts = Counter(m["primary_standard"] for m in members)

        # Normalized Shannon entropy over 6 domains (0..1)
        dom_probs = [c / n for c in domain_counts.values()]
        dom_entropy = -sum(p * math.log2(p) for p in dom_probs if p > 0) / math.log2(6)
        domain_entropies.append(dom_entropy)

        exemplar_ids = _select_exemplars(members, cent_bc, max_exemplars=3)

        clusters_out.append(
            {
                "cluster_id": cid,
                "label_ko": None,  # populated in Stage 2
                "size": n,
                "share": round(n / len(items), 4),
                "tier_counts": tier_counts,
                "centroid_b": [round(float(x), 4) for x in cent_b],
                "centroid_c": [round(float(x), 4) for x in cent_c],
                "signature_features": {
                    "block_b": _top_signature_dims(cent_b, BLOCK_B_NAMES, top_n=4),
                    "block_c": _top_signature_dims(cent_c, BLOCK_C_NAMES, top_n=5),
                },
                "dominant_patterns": dict(pat_counts.most_common()),
                "puzzle_tier_dist": dict(puzzle_counts.most_common()),
                "masking_mode_dist": dict(mask_counts.most_common()),
                "mean_hops": round(sum(m["reasoning_hops"] for m in members) / n, 4),
                "multi_synthesis_rate": round(
                    sum(m["solve_multi_synthesis"] for m in members) / n, 4
                ),
                "domain_spread": {
                    "n_domains": len(domain_counts),
                    "n_standards": len(std_counts),
                    "domain_entropy_norm": round(dom_entropy, 4),
                    "domains": {str(k): v for k, v in sorted(domain_counts.items())},
                },
                "exemplar_ids": exemplar_ids,
                "member_ids": [m["id"] for m in members],
                "borrowing_notes": None,  # populated in Stage 2
            }
        )

    sizes = [c["size"] for c in clusters_out]
    diagnostics = {
        "n_clusters": len(clusters_out),
        "silhouette_cosine": round(sil, 4),
        "min_size": min(sizes),
        "max_size": max(sizes),
        "max_share": round(max(sizes) / len(items), 4),
        "n_tiny_lt5": sum(1 for s in sizes if s < 5),
        "pattern_purity": round(purity_num / len(items), 4),
        "mean_domain_entropy_norm": round(sum(domain_entropies) / len(domain_entropies), 4),
    }

    return {
        "meta": dict(method_meta),
        "diagnostics": diagnostics,
        "bc_weights": {"block_b": BC_WEIGHTS[0], "block_c": BC_WEIGHTS[1]},
        "clusters": clusters_out,
        "item_to_cluster": dict(sorted(item_to_cluster.items())),
    }


def _total_variation_distance(dist_a: Mapping[str, float], dist_b: Mapping[str, float]) -> float:
    keys = set(dist_a.keys()) | set(dist_b.keys())
    return round(0.5 * sum(abs(dist_a.get(k, 0.0) - dist_b.get(k, 0.0)) for k in keys), 4)


def _compute_kice_vs_mock_divergence(primary_items: Sequence[dict[str, Any]]) -> dict[str, Any]:
    kice_items = [it for it in primary_items if it["exam_tier"] == "kice"]
    mock_items = [it for it in primary_items if it["exam_tier"] in ("g2", "g1")]
    if not kice_items or not mock_items:
        return {
            "comparable": False,
            "n_kice": len(kice_items),
            "n_mock": len(mock_items),
            "hops_delta": None,
            "pattern_tvd": None,
            "puzzle_tier_tvd": None,
            "multi_synthesis_delta": None,
            "kice_dominant_pattern": None,
            "mock_dominant_pattern": None,
            "is_divergent": False,
        }

    eq = EXAM_TIER_PRESETS["equal"]
    kice_hops = weighted_mean(kice_items, "reasoning_hops", eq)
    mock_hops = weighted_mean(mock_items, "reasoning_hops", eq)
    hops_delta = round(kice_hops - mock_hops, 4) if (kice_hops is not None and mock_hops is not None) else None

    kice_pat = weighted_category_distribution(kice_items, "primary_pattern_4way", eq)
    mock_pat = weighted_category_distribution(mock_items, "primary_pattern_4way", eq)
    pattern_tvd = _total_variation_distance(kice_pat, mock_pat)

    kice_puz = weighted_category_distribution(kice_items, "puzzle_tier", eq)
    mock_puz = weighted_category_distribution(mock_items, "puzzle_tier", eq)
    puzzle_tvd = _total_variation_distance(kice_puz, mock_puz)

    kice_ms = weighted_mean(kice_items, "solve_multi_synthesis", eq)
    mock_ms = weighted_mean(mock_items, "solve_multi_synthesis", eq)
    ms_delta = round(kice_ms - mock_ms, 4) if (kice_ms is not None and mock_ms is not None) else None

    is_divergent = bool(
        (hops_delta is not None and abs(hops_delta) >= 0.5)
        or pattern_tvd >= 0.35
        or puzzle_tvd >= 0.35
    )

    return {
        "comparable": True,
        "n_kice": len(kice_items),
        "n_mock": len(mock_items),
        "kice_mean_hops": kice_hops,
        "mock_mean_hops": mock_hops,
        "hops_delta": hops_delta,
        "pattern_tvd": pattern_tvd,
        "puzzle_tier_tvd": puzzle_tvd,
        "multi_synthesis_delta": ms_delta,
        "kice_dominant_pattern": next(iter(kice_pat.keys()), None),
        "mock_dominant_pattern": next(iter(mock_pat.keys()), None),
        "is_divergent": is_divergent,
    }


def _select_qualitative_sample_ids(
    primary_items: Sequence[dict[str, Any]],
    cluster_centroids_bc: Mapping[str, np.ndarray],
) -> dict[str, Any]:
    """Select Stage 2 qualitative input IDs: all kice + all g2 + 1 g1 rep per distinct cluster."""
    kice_ids = sorted(it["id"] for it in primary_items if it["exam_tier"] == "kice")
    g2_ids = sorted(it["id"] for it in primary_items if it["exam_tier"] == "g2")

    g1_by_cluster: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in primary_items:
        if it["exam_tier"] == "g1":
            g1_by_cluster[it["cluster_id"]].append(it)

    g1_rep_ids: list[str] = []
    for cid in sorted(g1_by_cluster.keys()):
        centroid = cluster_centroids_bc[cid]
        best = max(
            g1_by_cluster[cid],
            key=lambda it: (float(np.dot(it["vec_bc"], centroid)), it["id"]),
        )
        g1_rep_ids.append(best["id"])

    selected = kice_ids + g2_ids + g1_rep_ids
    return {
        "kice_ids": kice_ids,
        "g2_ids": g2_ids,
        "g1_cluster_rep_ids": g1_rep_ids,
        "selected_ids": selected,
        "total_selected": len(selected),
    }


def compute_deterministic_stats(
    standards: Sequence[dict[str, Any]],
    items: Sequence[dict[str, Any]],
    cluster_map: Mapping[str, Any],
) -> dict[str, Any]:
    """Compute per-standard deterministic stats across all 4 EXAM_TIER_PRESETS."""
    item_to_cluster = cluster_map["item_to_cluster"]
    # Reconstruct 25D cluster centroids for deterministic g1 representative selection
    cluster_centroids_bc: dict[str, np.ndarray] = {}
    for c in cluster_map["clusters"]:
        cluster_centroids_bc[c["cluster_id"]] = combine_bc(
            c["centroid_b"], c["centroid_c"], BC_WEIGHTS
        )

    enriched_items: list[dict[str, Any]] = []
    for it in items:
        copy = dict(it)
        copy["cluster_id"] = item_to_cluster[it["id"]]
        enriched_items.append(copy)

    # Option B-2 (full inclusion with solo/fused separation):
    # Every co-primary item (len(primary_standards) >= 2) is included at weight 1.0
    # in EACH of its primary standards, while solo vs. fused counts are tracked separately.
    by_primary: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_secondary: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in enriched_items:
        for ps in dict.fromkeys(it["primary_standards"]):
            by_primary[ps].append(it)
        for sec in set(it["secondary_standards"]):
            by_secondary[sec].append(it)

    records: list[dict[str, Any]] = []
    for std in standards:
        sid = std["standard_id"]
        p_items = sorted(by_primary.get(sid, []), key=lambda x: x["id"])
        s_items = sorted(by_secondary.get(sid, []), key=lambda x: x["id"])
        solo_items = [x for x in p_items if not x["is_fused_primary"]]
        fused_items = [x for x in p_items if x["is_fused_primary"]]

        partner_counts: Counter[str] = Counter()
        for x in fused_items:
            for other in x["primary_standards"]:
                if other != sid:
                    partner_counts[other] += 1

        counts = {
            "primary_total": len(p_items),
            "primary_solo": len(solo_items),
            "primary_fused": len(fused_items),
            "primary_kice": sum(1 for x in p_items if x["exam_tier"] == "kice"),
            "primary_g2": sum(1 for x in p_items if x["exam_tier"] == "g2"),
            "primary_g1": sum(1 for x in p_items if x["exam_tier"] == "g1"),
            "primary_fused_kice": sum(1 for x in fused_items if x["exam_tier"] == "kice"),
            "primary_fused_g2": sum(1 for x in fused_items if x["exam_tier"] == "g2"),
            "primary_fused_g1": sum(1 for x in fused_items if x["exam_tier"] == "g1"),
            "secondary_total": len(s_items),
            "secondary_kice": sum(1 for x in s_items if x["exam_tier"] == "kice"),
            "secondary_g2": sum(1 for x in s_items if x["exam_tier"] == "g2"),
            "secondary_g1": sum(1 for x in s_items if x["exam_tier"] == "g1"),
        }

        stats_by_preset: dict[str, Any] = {}
        for preset_name, tier_weights in EXAM_TIER_PRESETS.items():
            stats_by_preset[preset_name] = {
                "tier_weights": tier_weights,
                "ess": effective_sample_size(p_items, tier_weights),
                "primary_pattern_4way": weighted_category_distribution(
                    p_items, "primary_pattern_4way", tier_weights
                ),
                "puzzle_tier": weighted_category_distribution(
                    p_items, "puzzle_tier", tier_weights
                ),
                "masking_mode": weighted_category_distribution(
                    p_items, "masking_mode", tier_weights
                ),
                "reasoning_hops": {
                    "dist": weighted_category_distribution(
                        p_items, "reasoning_hops", tier_weights
                    ),
                    "mean": weighted_mean(p_items, "reasoning_hops", tier_weights),
                },
                "solve_multi_synthesis_rate": weighted_mean(
                    p_items, "solve_multi_synthesis", tier_weights
                ),
                "demand_quant_compare_rate": weighted_mean(
                    p_items, "demand_quant_compare", tier_weights
                ),
                "demand_causal_predict_rate": weighted_mean(
                    p_items, "demand_causal_predict", tier_weights
                ),
                "choice_format_cat": weighted_category_distribution(
                    p_items, "choice_format_cat", tier_weights
                ),
                "materials": weighted_multi_label_rates(
                    p_items, "materials", tier_weights
                ),
                "secondary_cooccurrence": weighted_multi_label_rates(
                    p_items, "secondary_standards", tier_weights
                ),
                "observed_clusters": weighted_category_distribution(
                    p_items, "cluster_id", tier_weights
                ),
            }

        records.append(
            {
                "standard_id": sid,
                "standard_code": std["standard_code"],
                "subject": std["subject"],
                "domain_num": std["domain_num"],
                "domain_name": std["domain_name"],
                "standard_text": std["standard_text"],
                "counts": counts,
                "is_sparse": counts["primary_total"] <= 3,
                "has_kice": counts["primary_kice"] > 0,
                "primary_item_ids": [x["id"] for x in p_items],
                "solo_primary_item_ids": [x["id"] for x in solo_items],
                "fused_primary_item_ids": [x["id"] for x in fused_items],
                "co_primary_partners": dict(partner_counts.most_common()),
                "primary_item_ids_by_tier": {
                    "kice": [x["id"] for x in p_items if x["exam_tier"] == "kice"],
                    "g2": [x["id"] for x in p_items if x["exam_tier"] == "g2"],
                    "g1": [x["id"] for x in p_items if x["exam_tier"] == "g1"],
                },
                "secondary_item_ids": [x["id"] for x in s_items],
                "qualitative_sample": _select_qualitative_sample_ids(
                    p_items, cluster_centroids_bc
                ),
                "stats_by_preset": stats_by_preset,
                "kice_vs_mock_divergence": _compute_kice_vs_mock_divergence(p_items),
            }
        )

    global_tier_counts = {
        "kice": sum(1 for x in enriched_items if x["exam_tier"] == "kice"),
        "g2": sum(1 for x in enriched_items if x["exam_tier"] == "g2"),
        "g1": sum(1 for x in enriched_items if x["exam_tier"] == "g1"),
    }

    return {
        "meta": {
            "vector_schema": enriched_items[0]["vector_schema"] if enriched_items else None,
            "co_primary_policy": "full_inclusion_b2",
            "total_items": len(enriched_items),
            "n_fused_items": sum(1 for x in enriched_items if x["is_fused_primary"]),
            "total_primary_assignments": sum(r["counts"]["primary_total"] for r in records),
            "total_standards": len(records),
            "global_tier_counts": global_tier_counts,
            "default_tier_preset": DEFAULT_TIER_PRESET,
            "tier_presets": EXAM_TIER_PRESETS,
            "active_cluster_method": cluster_map["meta"]["method"],
            "active_n_clusters": cluster_map["diagnostics"]["n_clusters"],
        },
        "standards": records,
    }


def render_comparison_markdown(candidates: Mapping[str, dict[str, Any]]) -> str:
    """Render a concise Korean/English comparison report for Stage 1 clustering gate."""
    lines: list[str] = [
        "# Stage 1 Clustering Candidate A/B Comparison (Block B+C = 30:70)",
        "",
        "## 1. Global Diagnostics Summary",
        "",
        "| Method | k | Cosine Silhouette | Min Size | Max Size (Share) | Tiny (<5) | Pattern Purity | Mean Domain Entropy |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, cmap in candidates.items():
        d = cmap["diagnostics"]
        lines.append(
            f"| `{name}` | {d['n_clusters']} | {d['silhouette_cosine']:.4f} | "
            f"{d['min_size']} | {d['max_size']} ({d['max_share']*100:.1f}%) | "
            f"{d['n_tiny_lt5']} | {d['pattern_purity']*100:.1f}% | "
            f"{d['mean_domain_entropy_norm']:.3f} |"
        )

    for name, cmap in candidates.items():
        lines.extend(
            [
                "",
                f"## 2. `{name}` Cluster Breakdown (k={cmap['diagnostics']['n_clusters']})",
                "",
                f"- **Description:** {cmap['meta']['description']}",
                "",
                "| Cluster | Size (%) | KICE/G2/G1 | Dominant Pattern | Top Puzzle Tier | Mean Hops | Domains | Top Block B & C Signatures | Exemplars (KICE-first) |",
                "|---|---:|---|---|---|---:|---:|---|---|",
            ]
        )
        for c in cmap["clusters"]:
            tc = c["tier_counts"]
            dom_pat = ", ".join(f"{k}:{v}" for k, v in list(c["dominant_patterns"].items())[:2])
            top_puz = ", ".join(f"{k}:{v}" for k, v in list(c["puzzle_tier_dist"].items())[:2])
            sig_b = ", ".join(s["dim"].replace("fmt_", "") for s in c["signature_features"]["block_b"][:2])
            sig_c = ", ".join(s["dim"].replace("pat_", "") for s in c["signature_features"]["block_c"][:3])
            ex = ", ".join(c["exemplar_ids"])
            lines.append(
                f"| `{c['cluster_id']}` | {c['size']} ({c['share']*100:.1f}%) | "
                f"{tc['kice']}/{tc['g2']}/{tc['g1']} | {dom_pat} | {top_puz} | "
                f"{c['mean_hops']:.2f} | {c['domain_spread']['n_domains']}/6 | "
                f"B:[{sig_b}] C:[{sig_c}] | `{ex}` |"
            )

    lines.append("")
    return "\n".join(lines)


def run_stage1(
    db_path: Path = DEFAULT_DB_PATH,
    standards_path: Path = DEFAULT_STANDARDS_PATH,
    out_dir: Path = DEFAULT_OUT_DIR,
    active_method: str = "candidate_a_capped",
    max_cluster_share: float = DEFAULT_MAX_CLUSTER_SHARE,
) -> dict[str, Any]:
    """Execute full Stage 1 pipeline and write deterministic outputs."""
    standards = load_standards(standards_path)
    items = load_items_readonly(db_path)
    vectors = np.vstack([it["vec_bc"] for it in items])

    map_a_free, meta_a_free = _cluster_candidate_a_free(items, vectors)
    map_a_cap, meta_a_cap = _cluster_candidate_a_capped(
        items, vectors, max_cluster_share=max_cluster_share
    )
    map_b, meta_b = _cluster_candidate_b_2tier(items, vectors)

    candidates = {
        "candidate_a_free": build_cluster_records(items, map_a_free, meta_a_free),
        "candidate_a_capped": build_cluster_records(items, map_a_cap, meta_a_cap),
        "candidate_b_2tier": build_cluster_records(items, map_b, meta_b),
    }

    if active_method not in candidates:
        raise ValueError(
            f"Unknown active_method={active_method!r}. Expected one of {sorted(candidates)}"
        )

    active_cluster_map = candidates[active_method]
    det_stats = compute_deterministic_stats(standards, items, active_cluster_map)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "cluster_map.json").write_text(
        json.dumps(active_cluster_map, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "deterministic_stats.json").write_text(
        json.dumps(det_stats, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "clustering_comparison.json").write_text(
        json.dumps(candidates, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "clustering_comparison.md").write_text(
        render_comparison_markdown(candidates),
        encoding="utf-8",
    )

    return {
        "deterministic_stats": det_stats,
        "cluster_map": active_cluster_map,
        "candidates": candidates,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Stage 1: Deterministic exam-tier stats + Block B+C clustering A/B comparison."
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--standards", type=Path, default=DEFAULT_STANDARDS_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--active-method",
        type=str,
        default="candidate_a_capped",
        choices=["candidate_a_free", "candidate_a_capped", "candidate_b_2tier"],
    )
    parser.add_argument("--max-cluster-share", type=float, default=DEFAULT_MAX_CLUSTER_SHARE)
    args = parser.parse_args()

    result = run_stage1(
        db_path=args.db,
        standards_path=args.standards,
        out_dir=args.out_dir,
        active_method=args.active_method,
        max_cluster_share=args.max_cluster_share,
    )

    print("Stage 1 completed successfully.")
    for name, cmap in result["candidates"].items():
        d = cmap["diagnostics"]
        print(
            f"  [{name}] k={d['n_clusters']}, sil={d['silhouette_cosine']:.4f}, "
            f"min={d['min_size']}, max={d['max_size']} ({d['max_share']*100:.1f}%), "
            f"purity={d['pattern_purity']*100:.1f}%, dom_ent={d['mean_domain_entropy_norm']:.3f}"
        )


if __name__ == "__main__":
    main()
