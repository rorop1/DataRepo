#!/usr/bin/env python3
"""
Phase 5: 287-Item Full CA' Sub-Weight Multi-Objective Optimization (MOO)
========================================================================
Reference architecture: Block A MOO (`run_moo_block_a_v2.py`) + Phase 3 CA' MOO (`phase3_moo_validation.py`).

Key Design Principles:
  1. Dual-Space Evaluation (Canonical Fixed Space + Candidate Weighted Space):
     Prevents weight-collapse reward hacking (e.g., w_b -> 0 inflating candidate silhouette).
  2. 8 Objective Functions (all higher = better):
     O1_Sil_canon : Cosine Silhouette on fixed canonical v3_19d space (B30:C70, unit sub-weights)
     O2_Sil_cand  : Cosine Silhouette on weighted candidate space X_cand
     O3_Pur_C6    : 6-way cognitive reasoning pattern Purity
     O4_Coh_B     : Gold Block B' (core 7D) within-cluster cosine coherence
     O5_Orth_A    : Cross-axis independence from Block A (1 - NMI(Block A, CA'))
     O6_Mat_Dens  : 2-Axis Matrix Effective Coverage (Block A 22 x CA' K cells with n >= 3)
     O7_Clean     : Boundary cleanliness on X_cand (1 - neg_sil_rate)
     O8_Bal_Fair  : Size balance & fairness (0.5 * H(CA')/log(K) + 0.5 * (1 - Gini))
  3. Two-Phase Testing Paradigm:
     - Phase A: Parallel Benchmark across 6 algorithm families (Ward, CosAvg, CosComp,
       Spherical K-Means, K-Medoids PAM, Spectral k-NN) + Family-Balanced Pareto Consensus.
     - Phase B: Sequential Evolutionary MOO (4 generations x 16 offspring = 64 evals)
       over continuous sub-weights (w_b, w_pat, w_hops, w_multi_panel, w_cross, w_mask),
       K, and clustering method with NSGA-II Pareto + TOPSIS/Chebyshev elitism.
  4. Multi-Criteria Selection:
     TOPSIS, Chebyshev Min-Regret, Exclusive Hypervolume Contribution, Stability ARI,
     plus domain guards (minority pattern preservation & direct_concept splitting).
"""

import json
import math
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import pdist, squareform
from sklearn.cluster import SpectralClustering
from sklearn.metrics import (
    adjusted_rand_score,
    normalized_mutual_info_score,
    silhouette_samples,
)
from sklearn.metrics.pairwise import cosine_similarity

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
MASTER_PATH = ROOT / r"block_bc_audit\master_287_v3_19d.json"
BLOCK_A_PATH = ROOT / r"block_a_prime_eval\block_a_final_clusters.json"
FV3_PATH = ROOT / r"01_datasets\vectors\v3\fair_vectors_v3_287.json"
OUT_DIR = ROOT / "ca_prime_eval"
OUT_DIR.mkdir(parents=True, exist_ok=True)

B_NAMES = [
    "b_table", "b_graph", "b_exp_setup", "b_model_spatial",
    "b_process_schema", "b_photo_illust", "b_text_narrative", "b_multi_panel",
]
C_PAT_NAMES = [
    "c_pat_direct_concept", "c_pat_entity_matching", "c_pat_causal_mech",
    "c_pat_data_trend", "c_pat_quant_calc", "c_pat_inquiry_design",
]
C_HOP_NAMES = ["c_hops_1", "c_hops_2", "c_hops_3"]
C_AUX_NAMES = ["c_cross_panel_link", "c_hidden_masking"]

OBJ_KEYS = [
    "O1_Sil_canon",
    "O2_Sil_cand",
    "O3_Pur_C6",
    "O4_Coh_B",
    "O5_Orth_A",
    "O6_Mat_Dens",
    "O7_Clean",
    "O8_Bal_Fair",
]

TOPSIS_WEIGHTS = {
    "O1_Sil_canon": 0.14,
    "O2_Sil_cand": 0.12,
    "O3_Pur_C6": 0.20,
    "O4_Coh_B": 0.14,
    "O5_Orth_A": 0.12,
    "O6_Mat_Dens": 0.10,
    "O7_Clean": 0.10,
    "O8_Bal_Fair": 0.08,
}


def l2_norm_rows(M: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(M, axis=1, keepdims=True)
    norms = np.where(norms < 1e-12, 1.0, norms)
    return M / norms


def gini_coeff(counts) -> float:
    arr = np.sort(np.asarray(counts, dtype=np.float64))
    n = len(arr)
    if n == 0 or arr.sum() == 0:
        return 0.0
    idx = np.arange(1, n + 1)
    return float((2.0 * np.sum(idx * arr)) / (n * np.sum(arr)) - (n + 1.0) / n)


def reindex_labels(labels: np.ndarray) -> np.ndarray:
    # Deterministic reindexing by cluster size descending, then smallest item index
    counts = Counter(labels.tolist())
    first_pos = {}
    for i, l in enumerate(labels.tolist()):
        if l not in first_pos:
            first_pos[l] = i
    order = sorted(counts.keys(), key=lambda c: (-counts[c], first_pos[c]))
    mapping = {old: new for new, old in enumerate(order)}
    return np.array([mapping[int(x)] for x in labels], dtype=int)


def build_feature_matrix(Xb_raw: np.ndarray, Xc_raw: np.ndarray, cfg: dict) -> np.ndarray:
    b_w = np.ones(8, dtype=np.float64)
    b_w[7] = float(cfg.get("w_multi_panel", 1.0))
    Xb = Xb_raw * b_w

    c_w = np.ones(11, dtype=np.float64)
    c_w[0:6] = float(cfg.get("w_pat", 1.0))
    c_w[6:9] = float(cfg.get("w_hops", 1.0))
    c_w[9] = float(cfg.get("w_cross", 1.0))
    c_w[10] = float(cfg.get("w_mask", 1.0))
    Xc = Xc_raw * c_w

    w_b = float(cfg.get("w_b", 0.30))
    w_c = 1.0 - w_b
    X = np.hstack([l2_norm_rows(Xb) * math.sqrt(w_b), l2_norm_rows(Xc) * math.sqrt(w_c)])
    return l2_norm_rows(X)


# ---------------------------------------------------------------------------
# Clustering Algorithm Families
# ---------------------------------------------------------------------------
def spherical_kmeans(X: np.ndarray, k: int, n_init: int = 15, max_iter: int = 40, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    N = len(X)
    best_labels = None
    best_obj = -1e18
    for _ in range(n_init):
        idx0 = int(rng.integers(0, N))
        centers = [X[idx0]]
        for _c in range(1, k):
            C = np.vstack(centers)
            max_sim = (X @ C.T).max(axis=1)
            probs = np.clip(1.0 - max_sim, 0.0, None) ** 2
            s = probs.sum()
            nxt = int(rng.integers(0, N)) if s <= 1e-12 else int(rng.choice(N, p=probs / s))
            centers.append(X[nxt])
        C = np.vstack(centers)
        labels = np.zeros(N, dtype=int)
        for _it in range(max_iter):
            sims = X @ C.T
            new_labels = np.argmax(sims, axis=1)
            if np.array_equal(new_labels, labels):
                break
            labels = new_labels
            new_C = []
            for c in range(k):
                members = X[labels == c]
                if len(members) == 0:
                    new_C.append(X[int(rng.integers(0, N))])
                else:
                    v = members.mean(axis=0)
                    nrm = np.linalg.norm(v)
                    new_C.append(v / (nrm if nrm > 1e-12 else 1.0))
            C = np.vstack(new_C)
        obj = float(np.sum((X * C[labels]).sum(axis=1)))
        if obj > best_obj:
            best_obj = obj
            best_labels = labels.copy()
    return reindex_labels(best_labels)


def kmedoids_pam(X: np.ndarray, k: int, n_init: int = 12, max_iter: int = 30, seed: int = 42) -> np.ndarray:
    D = np.clip(1.0 - (X @ X.T), 0.0, 2.0)
    np.fill_diagonal(D, 0.0)
    rng = np.random.default_rng(seed)
    N = D.shape[0]
    best_labels = None
    best_cost = 1e18
    for _ in range(n_init):
        medoids = [int(rng.integers(0, N))]
        for _c in range(1, k):
            min_d = D[:, medoids].min(axis=1)
            probs = np.clip(min_d, 0.0, None) ** 2
            s = probs.sum()
            nxt = int(rng.integers(0, N)) if s <= 1e-12 else int(rng.choice(N, p=probs / s))
            medoids.append(nxt)
        medoids = np.array(medoids, dtype=int)
        for _it in range(max_iter):
            labels = np.argmin(D[:, medoids], axis=1)
            new_medoids = medoids.copy()
            for c in range(k):
                members = np.where(labels == c)[0]
                if len(members) == 0:
                    continue
                sub_D = D[np.ix_(members, members)]
                new_medoids[c] = members[int(np.argmin(sub_D.sum(axis=1)))]
            if np.array_equal(new_medoids, medoids):
                break
            medoids = new_medoids
        labels = np.argmin(D[:, medoids], axis=1)
        cost = float(D[np.arange(N), medoids[labels]].sum())
        if cost < best_cost:
            best_cost = cost
            best_labels = labels.copy()
    return reindex_labels(best_labels)


def spectral_knn_cluster(X: np.ndarray, k: int, k_nn: int = 15, seed: int = 42) -> np.ndarray:
    S = np.clip(X @ X.T, 0.0, 1.0)
    np.fill_diagonal(S, 0.0)
    N = len(X)
    A = np.zeros_like(S)
    for i in range(N):
        top_idx = np.argsort(S[i])[-k_nn:]
        A[i, top_idx] = S[i, top_idx]
    A = 0.5 * (A + A.T) + 1e-6
    np.fill_diagonal(A, 0.0)
    sc = SpectralClustering(
        n_clusters=k,
        affinity="precomputed",
        assign_labels="kmeans",
        random_state=seed,
        n_init=10,
    )
    return reindex_labels(sc.fit_predict(A))


def cluster_dispatch(X: np.ndarray, k: int, method: str, seed: int = 42) -> np.ndarray:
    if method == "ward_l2":
        Z = linkage(X, method="ward")
        return reindex_labels(fcluster(Z, t=k, criterion="maxclust") - 1)
    elif method == "average_cosine":
        d = np.clip(np.nan_to_num(pdist(X, metric="cosine"), nan=0.0), 0.0, 2.0)
        Z = linkage(d, method="average")
        return reindex_labels(fcluster(Z, t=k, criterion="maxclust") - 1)
    elif method == "complete_cosine":
        d = np.clip(np.nan_to_num(pdist(X, metric="cosine"), nan=0.0), 0.0, 2.0)
        Z = linkage(d, method="complete")
        return reindex_labels(fcluster(Z, t=k, criterion="maxclust") - 1)
    elif method == "spherical_kmeans":
        return spherical_kmeans(X, k, n_init=15, seed=seed)
    elif method == "kmedoids_pam":
        return kmedoids_pam(X, k, n_init=12, seed=seed)
    elif method == "spectral_knn":
        return spectral_knn_cluster(X, k, k_nn=15, seed=seed)
    else:
        raise ValueError(f"Unknown method: {method}")


def greedy_neg_sil_fix(X: np.ndarray, labels: np.ndarray, max_rounds: int = 4) -> np.ndarray:
    lbl = labels.copy()
    K = int(lbl.max()) + 1
    for _ in range(max_rounds):
        samps = silhouette_samples(X, lbl, metric="cosine")
        neg_idx = np.where(samps < 0)[0]
        if len(neg_idx) == 0:
            break
        # Compute centroids
        C = np.zeros((K, X.shape[1]), dtype=np.float64)
        for c in range(K):
            idx = np.where(lbl == c)[0]
            if len(idx) > 0:
                v = X[idx].mean(axis=0)
                C[c] = v / (np.linalg.norm(v) or 1.0)
        sims = X @ C.T
        changed = False
        for i in neg_idx:
            cur_c = lbl[i]
            if np.sum(lbl == cur_c) <= 6:
                continue
            best_c = int(np.argmax(sims[i]))
            if best_c != cur_c:
                lbl[i] = best_c
                changed = True
        if not changed:
            break
    return reindex_labels(lbl)


# ---------------------------------------------------------------------------
# 8-Objective Evaluation + Domain Guards
# ---------------------------------------------------------------------------
def anova_r2(X: np.ndarray, labels: np.ndarray) -> float:
    mu = X.mean(axis=0, keepdims=True)
    tss = float(np.sum((X - mu) ** 2))
    if tss <= 1e-12:
        return 0.0
    bss = 0.0
    for c in np.unique(labels):
        idx = np.where(labels == c)[0]
        c_mu = X[idx].mean(axis=0, keepdims=True)
        bss += len(idx) * float(np.sum((c_mu - mu) ** 2))
    return float(bss / tss)


def evaluate_candidate(
    name: str,
    phase: str,
    family: str,
    cfg: dict,
    X_cand: np.ndarray,
    labels: np.ndarray,
    data: dict,
) -> dict:
    N = data["N"]
    X_canon = data["X_canon"]
    S_b7 = data["S_b7"]
    S_canon = data["S_canon"]
    block_a = data["block_a"]
    pat6 = data["pat6"]
    hops = data["hops"]

    sizes = Counter(labels.tolist())
    k_eff = len(sizes)
    min_s = min(sizes.values())
    max_s = max(sizes.values())

    # O1: Canonical fixed-space cosine silhouette
    samps_canon = silhouette_samples(X_canon, labels, metric="cosine")
    o1 = float(np.mean(samps_canon))

    # O2: Candidate-space cosine silhouette
    samps_cand = silhouette_samples(X_cand, labels, metric="cosine")
    o2 = float(np.mean(samps_cand))

    # O3: 6-way cognitive reasoning pattern purity
    pat_correct = 0
    hop_correct = 0
    dom_pats = {}
    pat_purities = {}
    for c in range(k_eff):
        idx = np.where(labels == c)[0]
        pc = Counter(pat6[i] for i in idx)
        hc = Counter(hops[i] for i in idx)
        top_p, top_cnt = pc.most_common(1)[0]
        pat_correct += top_cnt
        hop_correct += hc.most_common(1)[0][1]
        dom_pats[c] = top_p
        pat_purities[c] = top_cnt / len(idx)
    o3 = float(pat_correct / N)
    pur_hops = float(hop_correct / N)

    # O4: Gold Block B' (core 7D) within-cluster cosine coherence
    coh_sum = 0.0
    for c in range(k_eff):
        idx = np.where(labels == c)[0]
        m = len(idx)
        if m >= 2:
            sub = S_b7[np.ix_(idx, idx)]
            coh_sum += ((sub.sum() - m) / (m * (m - 1))) * m
        else:
            coh_sum += 0.5
    o4 = float(coh_sum / N)

    # O5: Block A Orthogonality = 1 - NMI(Block A, CA')
    nmi_a = float(normalized_mutual_info_score(block_a, labels))
    o5 = 1.0 - nmi_a

    # O6: 2-Axis Matrix Effective Coverage (Block A 22 x CA' K cells with >=3 items)
    cell_cnts = Counter((block_a[i], int(labels[i])) for i in range(N))
    items_ge3 = sum(v for v in cell_cnts.values() if v >= 3)
    o6 = float(items_ge3 / N)
    cells_ge3 = sum(1 for v in cell_cnts.values() if v >= 3)
    sparse_1_2 = sum(1 for v in cell_cnts.values() if 1 <= v <= 2)

    # O7: Boundary Cleanliness on X_cand (1 - neg_sil_rate)
    neg_cand = int(np.sum(samps_cand < 0))
    neg_canon = int(np.sum(samps_canon < 0))
    o7 = 1.0 - (neg_cand / N)

    # O8: Size Balance & Fairness (0.5 * norm_entropy + 0.5 * (1 - Gini))
    cnt_arr = np.array([sizes[c] for c in range(k_eff)], dtype=np.float64)
    probs = cnt_arr / cnt_arr.sum()
    ent_norm = float(-np.sum(probs * np.log(probs + 1e-12)) / math.log(max(2, k_eff)))
    fair = 1.0 - gini_coeff(cnt_arr)
    o8 = 0.5 * ent_norm + 0.5 * fair

    # Diagnostics & Domain Guards
    r2_canon = anova_r2(X_canon, labels)
    r2_cand = anova_r2(X_cand, labels)

    # Medoid representativeness on canonical space
    med_sims = []
    for c in range(k_eff):
        idx = np.where(labels == c)[0]
        sub_S = S_canon[np.ix_(idx, idx)]
        med_local = int(np.argmax(sub_S.mean(axis=1)))
        med_sims.extend(sub_S[med_local].tolist())
    medoid_rep = float(np.mean(med_sims))

    # Minority pattern preservation: inquiry_design(13), data_trend(18), quant_calc(23)
    minority_pats = ["c_pat_inquiry_design", "c_pat_data_trend", "c_pat_quant_calc"]
    min_pat_pure = 0
    for mp in minority_pats:
        mp_clusters = [c for c, dp in dom_pats.items() if dp == mp and pat_purities[c] >= 0.75]
        if mp_clusters:
            min_pat_pure += 1

    dc_splits = sum(1 for dp in dom_pats.values() if dp == "c_pat_direct_concept")
    em_splits = sum(1 for dp in dom_pats.values() if dp == "c_pat_entity_matching")

    return {
        "name": name,
        "phase": phase,
        "family": family,
        "cfg": cfg,
        "K": k_eff,
        "min_size": int(min_s),
        "max_size": int(max_s),
        "metrics": {
            "O1_Sil_canon": round(o1, 4),
            "O2_Sil_cand": round(o2, 4),
            "O3_Pur_C6": round(o3, 4),
            "O4_Coh_B": round(o4, 4),
            "O5_Orth_A": round(o5, 4),
            "O6_Mat_Dens": round(o6, 4),
            "O7_Clean": round(o7, 4),
            "O8_Bal_Fair": round(o8, 4),
        },
        "diagnostics": {
            "pur_hops": round(pur_hops, 4),
            "r2_canon": round(r2_canon, 4),
            "r2_cand": round(r2_cand, 4),
            "nmi_block_a": round(nmi_a, 4),
            "neg_sil_cand": neg_cand,
            "neg_sil_canon": neg_canon,
            "medoid_rep_canon": round(medoid_rep, 4),
            "active_cells": len(cell_cnts),
            "cells_ge3": cells_ge3,
            "sparse_cells_1_2": sparse_1_2,
            "minority_pat_pure_of_3": min_pat_pure,
            "direct_concept_splits": dc_splits,
            "entity_matching_splits": em_splits,
            "ent_norm": round(ent_norm, 4),
            "fair_1_gini": round(fair, 4),
        },
        "labels": labels,
    }


def pareto_front(candidates: list[dict]) -> list[dict]:
    M = np.array([[c["metrics"][k] for k in OBJ_KEYS] for c in candidates], dtype=np.float64)
    front = []
    for i in range(len(candidates)):
        dom = False
        for j in range(len(candidates)):
            if i == j:
                continue
            if np.all(M[j] >= M[i]) and np.any(M[j] > M[i]):
                dom = True
                break
        if not dom:
            front.append(candidates[i])
    return front


def score_moo_rankings(front: list[dict], seed: int = 42) -> None:
    if not front:
        return
    M = np.array([[c["metrics"][k] for k in OBJ_KEYS] for c in front], dtype=np.float64)
    lo = M.min(axis=0)
    hi = M.max(axis=0)
    span = np.where(hi - lo > 1e-9, hi - lo, 1.0)
    Mn = (M - lo) / span

    # 1) Weighted TOPSIS
    w = np.array([TOPSIS_WEIGHTS[k] for k in OBJ_KEYS], dtype=np.float64)
    Mw = Mn * w
    ideal_best = Mw.max(axis=0)
    ideal_worst = Mw.min(axis=0)
    d_pos = np.linalg.norm(Mw - ideal_best, axis=1)
    d_neg = np.linalg.norm(Mw - ideal_worst, axis=1)
    topsis = d_neg / (d_pos + d_neg + 1e-12)

    # 2) Unweighted TOPSIS (reference check)
    d_pos_u = np.linalg.norm(1.0 - Mn, axis=1)
    d_neg_u = np.linalg.norm(Mn, axis=1)
    topsis_unw = d_neg_u / (d_pos_u + d_neg_u + 1e-12)

    # 3) Chebyshev Min-Max Regret (max distance from ideal across any single objective)
    cheb_regret = np.max(1.0 - Mn, axis=1)

    # 4) Monte Carlo Exclusive Hypervolume Contribution
    rng = np.random.default_rng(seed)
    pts = rng.uniform(0.0, 1.0, size=(30000, len(OBJ_KEYS)))
    dom_matrix = np.all(Mn[:, None, :] >= pts[None, :, :], axis=2)
    dom_counts = dom_matrix.sum(axis=0)
    excl_hv = np.array([float(np.mean(dom_matrix[i] & (dom_counts == 1))) for i in range(len(front))])

    # 5) Stability ARI against the Pareto front
    for i, c in enumerate(front):
        aris = [adjusted_rand_score(c["labels"], fc["labels"]) for fc in front]
        c["topsis"] = round(float(topsis[i]), 4)
        c["topsis_unw"] = round(float(topsis_unw[i]), 4)
        c["cheb_regret"] = round(float(cheb_regret[i]), 4)
        c["hv_contrib"] = round(float(excl_hv[i]), 5)
        c["stability_ari"] = round(float(np.mean(aris)), 4)


def describe_clusters(cand: dict, data: dict) -> list[dict]:
    labels = cand["labels"]
    X_cand = build_feature_matrix(data["Xb_raw"], data["Xc_raw"], cand["cfg"])
    S_cand = X_cand @ X_cand.T
    samps = silhouette_samples(X_cand, labels, metric="cosine")
    ids = data["ids"]
    pat6 = data["pat6"]
    hops = data["hops"]
    Xb_raw = data["Xb_raw"]
    datasets = data["datasets"]

    desc = []
    for c in range(cand["K"]):
        idx = np.where(labels == c)[0]
        sub_S = S_cand[np.ix_(idx, idx)]
        med_local = int(np.argmax(sub_S.mean(axis=1)))
        med_id = ids[idx[med_local]]

        pc = Counter(pat6[i].replace("c_pat_", "") for i in idx)
        hc = Counter(hops[i] for i in idx)
        dc = Counter(datasets[i] for i in idx)
        b_rates = Xb_raw[idx].mean(axis=0)
        top_b = sorted(
            [(B_NAMES[j].replace("b_", ""), round(float(b_rates[j]), 2)) for j in range(8) if b_rates[j] >= 0.25],
            key=lambda x: -x[1],
        )[:4]
        desc.append({
            "cluster": f"CA_{c+1:02d}",
            "n": int(len(idx)),
            "kice_n": int(dc.get("kice2028_37", 0)),
            "mean_sil_cand": round(float(np.mean(samps[idx])), 3),
            "neg_sil": int(np.sum(samps[idx] < 0)),
            "top_pats": pc.most_common(2),
            "hops_dist": dict(sorted(hc.items())),
            "top_b_rates": top_b,
            "medoid": med_id,
        })
    return desc


def main():
    t0 = time.time()
    master = json.load(open(MASTER_PATH, encoding="utf-8"))
    ba_data = json.load(open(BLOCK_A_PATH, encoding="utf-8"))["items"]
    fv3 = json.load(open(FV3_PATH, encoding="utf-8"))

    # Sort deterministically by ID
    master_map = {r["id"]: r for r in master}
    fv3_ids = {it["id"] for it in fv3["items"]}
    ids = sorted(master_map.keys())
    assert len(ids) == 287, f"Expected 287 items, got {len(ids)}"
    assert set(ids) == set(ba_data.keys()) == fv3_ids, "ID mismatch across master/block_a/fv3!"

    N = len(ids)
    Xb_raw = np.array([master_map[iid]["v3_block_b"] for iid in ids], dtype=np.float64)
    Xc_raw = np.array([master_map[iid]["v3_block_c"] for iid in ids], dtype=np.float64)
    block_a = [ba_data[iid]["primary"] for iid in ids]
    pat6 = [master_map[iid]["pat_6way"] for iid in ids]
    hops = [int(master_map[iid]["hops"]) for iid in ids]
    datasets = [master_map[iid]["dataset"] for iid in ids]

    # Canonical fixed evaluation space: standard B30:C70 with unit sub-weights
    X_canon = build_feature_matrix(
        Xb_raw, Xc_raw,
        {"w_b": 0.30, "w_pat": 1.0, "w_hops": 1.0, "w_multi_panel": 1.0, "w_cross": 1.0, "w_mask": 1.0},
    )
    S_canon = X_canon @ X_canon.T
    S_b7 = cosine_similarity(l2_norm_rows(Xb_raw[:, :7]))

    data = {
        "ids": ids, "N": N, "Xb_raw": Xb_raw, "Xc_raw": Xc_raw,
        "X_canon": X_canon, "S_canon": S_canon, "S_b7": S_b7,
        "block_a": block_a, "pat6": pat6, "hops": hops, "datasets": datasets,
    }

    candidates = []
    seen = set()
    rejected = 0

    def try_add(name, phase, family, cfg, labels, force_accept=False):
        nonlocal rejected
        sizes = Counter(labels.tolist())
        k_eff = len(sizes)
        min_s, max_s = min(sizes.values()), max(sizes.values())
        if not force_accept:
            if not (8 <= k_eff <= 15) or min_s < 6 or max_s > 65:
                rejected += 1
                return None
        sig = tuple(labels.tolist())
        if sig in seen:
            return None
        seen.add(sig)
        X_cand = build_feature_matrix(Xb_raw, Xc_raw, cfg)
        rec = evaluate_candidate(name, phase, family, cfg, X_cand, labels, data)
        candidates.append(rec)
        return rec

    # =========================================================================
    # PHASE A: PARALLEL BENCHMARK (Structured Grid Across Regimes & 6 Families)
    # =========================================================================
    print("=== PHASE A: PARALLEL BENCHMARK ===")

    # A1: Default v3_19d baseline (no sub-weight tuning)
    cfg_def = {"w_b": 0.30, "w_pat": 1.0, "w_hops": 1.0, "w_multi_panel": 1.0, "w_cross": 1.0, "w_mask": 1.0, "method": "ward_l2"}
    X_def = build_feature_matrix(Xb_raw, Xc_raw, cfg_def)
    for k in [9, 10, 11, 12]:
        c = dict(cfg_def, K=k)
        try_add(f"P00_Default_v3_Ward_K{k}", "PhaseA_Parallel", "Default_Ward", c, cluster_dispatch(X_def, k, "ward_l2"), force_accept=(k == 10))

    # A2: Phase 3 E_G1_12 exact parameters (w_b=0.15, aux ~ 0)
    cfg_eg1 = {"w_b": 0.15, "w_pat": 0.961, "w_hops": 1.069, "w_multi_panel": 0.051, "w_cross": 0.0, "w_mask": 0.0, "method": "ward_l2"}
    X_eg1 = build_feature_matrix(Xb_raw, Xc_raw, cfg_eg1)
    for k in [8, 9, 10, 11, 12, 13]:
        c = dict(cfg_eg1, K=k)
        try_add(f"P01_EG1_12_Ward_K{k}", "PhaseA_Parallel", "EG1_Ward", c, cluster_dispatch(X_eg1, k, "ward_l2"), force_accept=(k == 10))

    # A3: E_G1_12 family with stronger Block B' balance (w_b = 0.22, 0.28, 0.35; aux suppressed 0.0~0.2)
    regimes = [
        ("B22_Aux0",   {"w_b": 0.22, "w_pat": 1.20, "w_hops": 1.05, "w_multi_panel": 0.05, "w_cross": 0.00, "w_mask": 0.00}),
        ("B28_Aux10",  {"w_b": 0.28, "w_pat": 1.25, "w_hops": 1.05, "w_multi_panel": 0.10, "w_cross": 0.10, "w_mask": 0.10}),
        ("B35_Aux15",  {"w_b": 0.35, "w_pat": 1.35, "w_hops": 1.00, "w_multi_panel": 0.15, "w_cross": 0.15, "w_mask": 0.15}),
        ("B25_PatHi",  {"w_b": 0.25, "w_pat": 1.50, "w_hops": 0.90, "w_multi_panel": 0.05, "w_cross": 0.05, "w_mask": 0.10}),
        ("B30_HopHi",  {"w_b": 0.30, "w_pat": 1.15, "w_hops": 1.30, "w_multi_panel": 0.05, "w_cross": 0.10, "w_mask": 0.10}),
    ]
    for rname, rcfg in regimes:
        Xr = build_feature_matrix(Xb_raw, Xc_raw, rcfg)
        for k in [9, 10, 11, 12, 13]:
            c = dict(rcfg, K=k, method="ward_l2")
            try_add(f"P02_{rname}_Ward_K{k}", "PhaseA_Parallel", f"Ward_{rname}", c, cluster_dispatch(Xr, k, "ward_l2"))

    # A4: 6 Algorithm Families on balanced E_G1_12-like space (w_b=0.25, w_pat=1.25, w_hops=1.05, aux=0.08)
    base_algo_cfg = {"w_b": 0.25, "w_pat": 1.25, "w_hops": 1.05, "w_multi_panel": 0.08, "w_cross": 0.08, "w_mask": 0.08}
    X_algo = build_feature_matrix(Xb_raw, Xc_raw, base_algo_cfg)
    methods = ["ward_l2", "average_cosine", "complete_cosine", "spherical_kmeans", "kmedoids_pam", "spectral_knn"]
    for m in methods:
        for k in [9, 10, 11, 12, 13]:
            c = dict(base_algo_cfg, K=k, method=m)
            lbl = cluster_dispatch(X_algo, k, m, seed=42 + k)
            try_add(f"P03_{m}_K{k}", "PhaseA_Parallel", m, c, lbl)

    # A5: Family-Balanced Pareto Consensus from Phase A front
    phase_a_front = pareto_front(candidates)
    fam_cnts = Counter(c["family"] for c in phase_a_front)
    P_bal = np.zeros((N, N), dtype=np.float64)
    tot_w = 0.0
    for c in phase_a_front:
        w = 1.0 / fam_cnts[c["family"]]
        lbl = c["labels"]
        P_bal += w * (lbl[:, None] == lbl[None, :]).astype(np.float64)
        tot_w += w
    P_bal /= max(tot_w, 1e-12)
    D_bal = np.clip(1.0 - P_bal, 0.0, 1.0)
    np.fill_diagonal(D_bal, 0.0)
    Z_bal_avg = linkage(squareform(D_bal), method="average")
    Z_bal_ward = linkage(squareform(D_bal), method="ward")
    cons_cfg = dict(base_algo_cfg, method="bal_consensus")
    for k in [9, 10, 11, 12, 13]:
        l_avg = reindex_labels(fcluster(Z_bal_avg, t=k, criterion="maxclust") - 1)
        try_add(f"P04_BalCons_Avg_K{k}", "PhaseA_Parallel", "BalConsensus", dict(cons_cfg, K=k, cons="avg"), l_avg)
        l_wrd = reindex_labels(fcluster(Z_bal_ward, t=k, criterion="maxclust") - 1)
        try_add(f"P04_BalCons_Ward_K{k}", "PhaseA_Parallel", "BalConsensus", dict(cons_cfg, K=k, cons="ward"), l_wrd)
        l_swp = greedy_neg_sil_fix(X_algo, l_wrd.copy(), max_rounds=4)
        try_add(f"P04_BalCons_WardSwap_K{k}", "PhaseA_Parallel", "BalCons+Swap", dict(cons_cfg, K=k, cons="ward_swap"), l_swp)

    phase_a_cnt = len(candidates)
    phase_a_front = pareto_front(candidates)
    score_moo_rankings(phase_a_front)
    print(f"  Phase A valid unique partitions: {phase_a_cnt} (rejected={rejected}), Pareto front={len(phase_a_front)}")

    # =========================================================================
    # PHASE B: SEQUENTIAL EVOLUTIONARY MOO (4 Gens x 16 Offspring = 64 Evals)
    # =========================================================================
    print("\n=== PHASE B: SEQUENTIAL EVOLUTIONARY MOO ===")
    rng = np.random.default_rng(20261212)
    EVO_METHODS = ["ward_l2", "average_cosine", "spherical_kmeans", "kmedoids_pam", "spectral_knn"]
    BOUNDS = {
        "w_b": (0.15, 0.40),
        "w_pat": (0.80, 1.80),
        "w_hops": (0.60, 1.60),
        "w_multi_panel": (0.00, 0.30),
        "w_cross": (0.00, 0.30),
        "w_mask": (0.00, 0.30),
    }

    gen_summary = []
    sigmas = [0.22, 0.14, 0.08, 0.04]
    n_offspring = 16

    # Pick initial elites (top 6 by combined TOPSIS + (1 - Cheb) from Phase A front, excluding consensus)
    def get_elites(pool, top_n=6):
        fr = pareto_front(pool)
        score_moo_rankings(fr)
        valid_fr = [c for c in fr if c["cfg"].get("method") in EVO_METHODS]
        if not valid_fr:
            valid_fr = fr
        valid_fr.sort(key=lambda c: -(0.6 * c["topsis"] + 0.4 * (1.0 - c["cheb_regret"])))
        return valid_fr[:top_n]

    for gen_idx, sigma in enumerate(sigmas, start=1):
        elites = get_elites(candidates, top_n=6)
        gen_added = []
        attempts = 0
        offspring_id = 0
        while offspring_id < n_offspring and attempts < n_offspring * 4:
            attempts += 1
            p1 = elites[int(rng.integers(0, len(elites)))]["cfg"]
            p2 = elites[int(rng.integers(0, len(elites)))]["cfg"]
            child = {}
            for key, (lo, hi) in BOUNDS.items():
                base_val = 0.5 * (float(p1.get(key, 0.1)) + float(p2.get(key, 0.1)))
                span = hi - lo
                mut = base_val + float(rng.normal(0.0, sigma * span))
                child[key] = round(float(np.clip(mut, lo, hi)), 3)
            # Discrete K mutation
            k_base = int(p1.get("K", 10)) if rng.random() < 0.5 else int(p2.get("K", 10))
            if rng.random() < 0.45:
                k_base += int(rng.choice([-1, 1]))
            child["K"] = int(np.clip(k_base, 8, 14))
            # Method crossover / mutation
            m_base = p1.get("method", "ward_l2") if rng.random() < 0.5 else p2.get("method", "ward_l2")
            if rng.random() < 0.25:
                m_base = EVO_METHODS[int(rng.integers(0, len(EVO_METHODS)))]
            child["method"] = m_base

            Xc = build_feature_matrix(Xb_raw, Xc_raw, child)
            lbl = cluster_dispatch(Xc, child["K"], child["method"], seed=1000 + gen_idx * 100 + attempts)
            # Optional greedy neg-sil refinement on 30% of offspring
            use_swap = bool(rng.random() < 0.30)
            if use_swap:
                lbl = greedy_neg_sil_fix(Xc, lbl, max_rounds=3)
                child["swap"] = True
            else:
                child["swap"] = False

            offspring_id += 1
            rec = try_add(
                f"E_G{gen_idx}_{offspring_id:02d}_{child['method'][:4]}_K{child['K']}",
                f"PhaseB_Gen{gen_idx}",
                f"Evo_{child['method']}",
                child,
                lbl,
            )
            if rec is not None:
                gen_added.append(rec)

        cur_front = pareto_front(candidates)
        score_moo_rankings(cur_front)
        gen_in_front = [c for c in cur_front if c["phase"] == f"PhaseB_Gen{gen_idx}"]
        best_gen = max(gen_in_front, key=lambda c: c["topsis"]) if gen_in_front else None
        gen_summary.append({
            "gen": gen_idx,
            "sigma": sigma,
            "unique_valid_added": len(gen_added),
            "entered_global_pareto": len(gen_in_front),
            "best_name": best_gen["name"] if best_gen else None,
            "best_topsis": best_gen["topsis"] if best_gen else None,
            "best_cheb": best_gen["cheb_regret"] if best_gen else None,
        })
        print(
            f"  Gen {gen_idx} (sigma={sigma:.2f}): added={len(gen_added):2d}, "
            f"in_pareto={len(gen_in_front):2d}, best={best_gen['name'] if best_gen else 'N/A'} "
            f"(TOPSIS={best_gen['topsis'] if best_gen else 0:.4f})"
        )

    # =========================================================================
    # FINAL 8-OBJECTIVE PARETO FRONT & MULTI-CRITERIA RANKING
    # =========================================================================
    final_front = pareto_front(candidates)
    score_moo_rankings(final_front)

    by_topsis = sorted(final_front, key=lambda c: (-c["topsis"], c["cheb_regret"]))
    by_cheb = sorted(final_front, key=lambda c: (c["cheb_regret"], -c["topsis"]))
    by_hv = sorted(final_front, key=lambda c: (-c["hv_contrib"], -c["topsis"]))
    # Domain-guarded Top-1: minority_pat_pure == 3 & direct_concept_splits >= 2
    guarded = [
        c for c in by_topsis
        if c["diagnostics"]["minority_pat_pure_of_3"] == 3 and c["diagnostics"]["direct_concept_splits"] >= 2
    ]

    print(f"\n=== FINAL SUMMARY (Total unique valid partitions: {len(candidates)}, Pareto front: {len(final_front)}, elapsed: {time.time()-t0:.1f}s) ===")
    print("\n--- TOP 12 BY WEIGHTED TOPSIS ---")
    for rank, c in enumerate(by_topsis[:12], 1):
        m = c["metrics"]
        d = c["diagnostics"]
        print(
            f"  #{rank:2d} {c['name']:30s} | K={c['K']:2d} ({c['min_size']:2d}~{c['max_size']:2d}) | "
            f"O1c={m['O1_Sil_canon']:.3f} O2w={m['O2_Sil_cand']:.3f} O3p={m['O3_Pur_C6']:.3f} "
            f"O4b={m['O4_Coh_B']:.3f} O5o={m['O5_Orth_A']:.3f} O6d={m['O6_Mat_Dens']:.3f} "
            f"O7cl={m['O7_Clean']:.3f} O8bf={m['O8_Bal_Fair']:.3f} | "
            f"TOP={c['topsis']:.4f} Cheb={c['cheb_regret']:.3f} HV={c['hv_contrib']:.4f} ARI={c['stability_ari']:.3f} | "
            f"minP={d['minority_pat_pure_of_3']}/3 dcS={d['direct_concept_splits']}"
        )

    print("\n--- TOP 5 BY CHEBYSHEV MIN-REGRET ---")
    for rank, c in enumerate(by_cheb[:5], 1):
        m = c["metrics"]
        d = c["diagnostics"]
        print(
            f"  #{rank} {c['name']:30s} | K={c['K']:2d} ({c['min_size']:2d}~{c['max_size']:2d}) | "
            f"Cheb={c['cheb_regret']:.3f} TOP={c['topsis']:.4f} | "
            f"O1c={m['O1_Sil_canon']:.3f} O2w={m['O2_Sil_cand']:.3f} O3p={m['O3_Pur_C6']:.3f} "
            f"O4b={m['O4_Coh_B']:.3f} O5o={m['O5_Orth_A']:.3f} O6d={m['O6_Mat_Dens']:.3f} "
            f"O7cl={m['O7_Clean']:.3f} O8bf={m['O8_Bal_Fair']:.3f} | minP={d['minority_pat_pure_of_3']}/3"
        )

    best_topsis = by_topsis[0]
    best_cheb = by_cheb[0]
    best_guarded = guarded[0] if guarded else best_topsis

    print(f"\n=== CLUSTER BREAKDOWN: TOPSIS CHAMPION ({best_topsis['name']}) ===")
    print("  cfg:", best_topsis["cfg"])
    best_desc = describe_clusters(best_topsis, data)
    for row in best_desc:
        print(
            f"  {row['cluster']} (n={row['n']:2d}, kice={row['kice_n']:2d}) | sil={row['mean_sil_cand']:+.3f} (neg={row['neg_sil']}) | "
            f"pats={row['top_pats']} | hops={row['hops_dist']} | B'={row['top_b_rates']} | med={row['medoid']}"
        )

    if best_cheb["name"] != best_topsis["name"]:
        print(f"\n=== CLUSTER BREAKDOWN: CHEBYSHEV CHAMPION ({best_cheb['name']}) ===")
        print("  cfg:", best_cheb["cfg"])
        cheb_desc = describe_clusters(best_cheb, data)
        for row in cheb_desc:
            print(
                f"  {row['cluster']} (n={row['n']:2d}, kice={row['kice_n']:2d}) | sil={row['mean_sil_cand']:+.3f} (neg={row['neg_sil']}) | "
                f"pats={row['top_pats']} | hops={row['hops_dist']} | B'={row['top_b_rates']} | med={row['medoid']}"
            )
    else:
        cheb_desc = best_desc

    # Save JSON report & champions
    def strip(c):
        return {k: v for k, v in c.items() if k != "labels"}

    report = {
        "N": N,
        "objectives": OBJ_KEYS,
        "topsis_weights": TOPSIS_WEIGHTS,
        "phase_a_valid": phase_a_cnt,
        "total_valid_unique": len(candidates),
        "rejected_by_size_filter": rejected,
        "pareto_front_size": len(final_front),
        "gen_summary": gen_summary,
        "top15_by_topsis": [strip(c) for c in by_topsis[:15]],
        "top5_by_chebyshev": [strip(c) for c in by_cheb[:5]],
        "top5_by_hypervolume": [strip(c) for c in by_hv[:5]],
        "best_topsis": strip(best_topsis),
        "best_chebyshev": strip(best_cheb),
        "best_guarded": strip(best_guarded),
        "best_topsis_clusters": best_desc,
        "best_cheb_clusters": cheb_desc,
    }
    report_path = OUT_DIR / "moo_ca_prime_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    champs = {}
    for tag, cand in [
        ("best_topsis", best_topsis),
        ("best_chebyshev", best_cheb),
        ("best_guarded", best_guarded),
    ]:
        champs[tag] = {
            "name": cand["name"],
            "K": cand["K"],
            "cfg": cand["cfg"],
            "metrics": cand["metrics"],
            "diagnostics": cand["diagnostics"],
            "assignments": {ids[i]: f"CA_{int(cand['labels'][i])+1:02d}" for i in range(N)},
        }
    champs_path = OUT_DIR / "moo_ca_prime_champions.json"
    with open(champs_path, "w", encoding="utf-8") as f:
        json.dump(champs, f, ensure_ascii=False, indent=2)

    print(f"\n[SAVED] {report_path}")
    print(f"[SAVED] {champs_path}")


if __name__ == "__main__":
    main()
