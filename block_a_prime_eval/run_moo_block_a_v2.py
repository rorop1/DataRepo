import json
import math
import os
import sqlite3
import sys
from collections import Counter, defaultdict

import networkx as nx
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import cdist, squareform
from sklearn.cluster import SpectralClustering
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics import (
    adjusted_rand_score,
    normalized_mutual_info_score,
    silhouette_samples,
    v_measure_score,
)

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Data\retag_pilot")
sys.path.insert(0, r"C:\Data\block_a_prime_eval")
import step1_candidates as s1
import eval_modeb_v31 as ev

OUT_DIR = r"C:\Data\block_a_prime_eval"
FV_PATH = r"C:\Data\01_datasets\vectors\v2\fair_vectors_v2_287.json"
RETAG_4_IDS = [
    "mock-2026-06-g2-10",
    "kice-2028-draft-12",
    "mock-2026-09-g2-22",
    "mock-2026-10-g2-18",
]


def gini_coeff(counts):
    arr = np.sort(np.asarray(counts, dtype=np.float64))
    n = len(arr)
    if n == 0 or arr.sum() == 0:
        return 0.0
    idx = np.arange(1, n + 1)
    return float((2.0 * np.sum(idx * arr)) / (n * np.sum(arr)) - (n + 1.0) / n)


def spherical_kmeans(X: np.ndarray, k: int, n_init: int = 10, max_iter: int = 35, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    N = len(X)
    best_labels = None
    best_obj = -1e9
    for _ in range(n_init):
        idx0 = int(rng.integers(0, N))
        centers = [X[idx0]]
        for _c in range(1, k):
            C = np.vstack(centers)
            max_sim = (X @ C.T).max(axis=1)
            probs = np.clip(1.0 - max_sim, 0.0, None) ** 2
            s = probs.sum()
            nxt = int(rng.integers(0, N)) if s <= 0 else int(rng.choice(N, p=probs / s))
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
                    new_C.append(v / (np.linalg.norm(v) or 1.0))
            C = np.vstack(new_C)
        obj = float(np.sum((X * C[labels]).sum(axis=1)))
        if obj > best_obj:
            best_obj = obj
            best_labels = labels.copy()
    return ev.reindex_labels(best_labels)


def kmedoids_pam(D: np.ndarray, k: int, n_init: int = 8, max_iter: int = 25, seed: int = 42) -> np.ndarray:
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
            nxt = int(rng.integers(0, N)) if s <= 0 else int(rng.choice(N, p=probs / s))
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
    return ev.reindex_labels(best_labels)


def spectral_cosine_cluster(X: np.ndarray, k: int, k_nn: int = 12, seed: int = 42) -> np.ndarray:
    S = np.clip(X @ X.T, 0.0, 1.0)
    np.fill_diagonal(S, 0.0)
    N = len(X)
    A = np.zeros_like(S)
    for i in range(N):
        top_idx = np.argsort(S[i])[-k_nn:]
        A[i, top_idx] = S[i, top_idx]
    A = 0.5 * (A + A.T)
    sc = SpectralClustering(
        n_clusters=k,
        affinity="precomputed",
        assign_labels="kmeans",
        random_state=seed,
        n_init=10,
    )
    return ev.reindex_labels(sc.fit_predict(A))


def knn_louvain_cluster(X: np.ndarray, k_nn: int = 10, resolution: float = 1.5, seed: int = 42) -> np.ndarray:
    S = np.clip(X @ X.T, 0.0, 1.0)
    np.fill_diagonal(S, 0.0)
    N = len(X)
    G = nx.Graph()
    G.add_nodes_from(range(N))
    for i in range(N):
        top_idx = np.argsort(S[i])[-k_nn:]
        for j in top_idx:
            w = float(S[i, j])
            if w > 0:
                if G.has_edge(i, j):
                    G[i][j]["weight"] = max(G[i][j]["weight"], w)
                else:
                    G.add_edge(i, j, weight=w)
    comms = nx.community.louvain_communities(G, weight="weight", resolution=resolution, seed=seed)
    labels = np.zeros(N, dtype=int)
    for cid, comm in enumerate(comms):
        for node in comm:
            labels[node] = cid
    return ev.reindex_labels(labels)


def two_stage_hybrid(X_vec, X_tfidf, k1, th_tf, th_base, do_swap=False):
    N = len(X_vec)
    l1 = ev.ward_cluster(X_vec, k1)
    out = np.zeros(N, dtype=int)
    nc = 0
    for c in sorted(set(l1)):
        idx = np.where(l1 == c)[0]
        intra = ev.mean_intra_cos(X_tfidf[idx])
        is_ll = len(idx) >= 20 and intra < 0.13
        ck, bsl, bs = 1, None, -1.0
        if len(idx) >= 14:
            for k2 in [2, 3]:
                sl = ev.ward_cluster(X_vec[idx], k2)
                if min(Counter(sl).values()) < 5:
                    continue
                ss = ev.cos_sil(X_vec[idx], sl) if is_ll else ev.cos_sil(X_tfidf[idx], sl)
                th = th_base if is_ll else th_tf
                if ss >= th and ss > bs:
                    bs, ck, bsl = ss, k2, sl
        if ck > 1:
            for sc in sorted(set(bsl)):
                out[idx[bsl == sc]] = nc
                nc += 1
        else:
            out[idx] = nc
            nc += 1
    out, _ = ev.global_refine(X_vec, out, max_iter=5 if do_swap else 2)
    if do_swap:
        out, _ = ev.greedy_neg_sil_fix(X_vec, out, max_rounds=4)
    return ev.reindex_labels(out)


def orthogonalize_block_a(X_a: np.ndarray, X_bc: np.ndarray, strength: float = 1.0) -> np.ndarray:
    # Remove linear projection of Block A onto Block B+C (ridge-regularized)
    X_bc_c = X_bc - X_bc.mean(axis=0, keepdims=True)
    X_a_c = X_a - X_a.mean(axis=0, keepdims=True)
    reg = 1e-2 * np.eye(X_bc_c.shape[1])
    W = np.linalg.solve(X_bc_c.T @ X_bc_c + reg, X_bc_c.T @ X_a_c)
    proj = X_bc_c @ W
    X_res = X_a - strength * proj
    return ev.l2_norm_rows(X_res)


def medoid_representativeness(X_base: np.ndarray, labels: np.ndarray) -> float:
    S = X_base @ X_base.T
    N = len(X_base)
    sims = []
    for c in set(labels):
        idx = np.where(labels == c)[0]
        if len(idx) == 1:
            sims.append(1.0)
            continue
        sub_S = S[np.ix_(idx, idx)]
        med_local = int(np.argmax(sub_S.mean(axis=1)))
        sims.extend(sub_S[med_local].tolist())
    return float(np.mean(sims))


def evaluate_candidate(
    name, exp_id, family, labels, ids, X_base, X_tfidf, retag_map, ca_list, primary_std_list, item_texts
):
    sizes = Counter(labels)
    K = len(sizes)
    min_s, max_s = min(sizes.values()), max(sizes.values())
    samps = silhouette_samples(X_base, labels, metric="cosine")
    o1_sil = float(np.mean(samps))

    w_intra = 0.0
    for c, cnt in sizes.items():
        idx = np.where(labels == c)[0]
        w_intra += cnt * ev.mean_intra_cos(X_tfidf[idx])
    o2_purity = w_intra / len(ids)

    cell_cnts = Counter((int(labels[i]), ca_list[i]) for i in range(len(ids)))
    items_ge3 = sum(v for v in cell_cnts.values() if v >= 3)
    o3_density = items_ge3 / len(ids)

    neg_cnt = int(np.sum(samps < 0))
    o4_clean = 1.0 - (neg_cnt / len(ids))

    # NEW Objective 5: Size Fairness (1 - Gini)
    o5_fairness = 1.0 - gini_coeff(list(sizes.values()))

    # NEW Objective 6: Cross-Block Orthogonality (1 - NMI(Block A cluster, CA))
    nmi_ca = float(normalized_mutual_info_score(ca_list, labels))
    o6_ortho_ca = 1.0 - nmi_ca

    # Additional diagnostic objectives
    o7_medoid_rep = medoid_representativeness(X_base, labels)
    v_meas_std = float(v_measure_score(primary_std_list, labels))

    # 1-02-05 core sep
    by_sub = defaultdict(Counter)
    for i, iid in enumerate(ids):
        m = retag_map[iid]
        if "10통과1-02-05" in m["primary_ordered"] or "10통과1-02-05" in m["secondary"]:
            by_sub[ev.classify_10205_subtopic(iid, m, item_texts[iid])][int(labels[i])] += 1
    sil_c = by_sub["규산염(지)"].most_common(1)[0][0] if by_sub["규산염(지)"] else -1
    pro_c = by_sub["단백질(생)"].most_common(1)[0][0] if by_sub["단백질(생)"] else -2
    nuc_c = by_sub["핵산(생)"].most_common(1)[0][0] if by_sub["핵산(생)"] else -3
    core_sep = len({c for c in (sil_c, pro_c, nuc_c) if c >= 0})

    # Check the 4 retagged items' silhouette
    id_to_i = {iid: i for i, iid in enumerate(ids)}
    retag4_sil = {iid: round(float(samps[id_to_i[iid]]), 4) for iid in RETAG_4_IDS}
    retag4_neg = sum(1 for v in retag4_sil.values() if v < 0)

    return {
        "name": name,
        "exp_id": exp_id,
        "family": family,
        "K": K,
        "min_size": min_s,
        "max_size": max_s,
        "size_std": round(float(np.std(list(sizes.values()))), 2),
        "o1_sil": round(o1_sil, 4),
        "o2_purity": round(o2_purity, 4),
        "o3_density": round(o3_density, 4),
        "o4_clean": round(o4_clean, 4),
        "o5_fairness": round(o5_fairness, 4),
        "o6_ortho_ca": round(o6_ortho_ca, 4),
        "o7_medoid_rep": round(o7_medoid_rep, 4),
        "v_meas_std": round(v_meas_std, 4),
        "neg_sil_cnt": neg_cnt,
        "active_cells": len(cell_cnts),
        "cells_ge3": sum(1 for v in cell_cnts.values() if v >= 3),
        "core_10205_sep": core_sep,
        "retag4_sil": retag4_sil,
        "retag4_neg": retag4_neg,
        "labels": labels,
    }


OBJ_KEYS = ["o1_sil", "o2_purity", "o3_density", "o4_clean", "o5_fairness", "o6_ortho_ca"]


def pareto_front(candidates, obj_keys=OBJ_KEYS):
    objs = np.array([[c[k] for k in obj_keys] for c in candidates], dtype=np.float64)
    front = []
    for i in range(len(candidates)):
        dom = False
        for j in range(len(candidates)):
            if i == j:
                continue
            if np.all(objs[j] >= objs[i]) and np.any(objs[j] > objs[i]):
                dom = True
                break
        if not dom:
            front.append(candidates[i])
    return front


def score_moo_rankings(front, obj_keys=OBJ_KEYS, seed=42):
    objs = np.array([[c[k] for k in obj_keys] for c in front], dtype=np.float64)
    lo = objs.min(axis=0)
    hi = objs.max(axis=0)
    span = np.where(hi - lo > 1e-9, hi - lo, 1.0)
    normed = (objs - lo) / span

    # 1) TOPSIS / Ideal Knee distance
    d_pos = np.linalg.norm(1.0 - normed, axis=1)
    d_neg = np.linalg.norm(normed, axis=1)
    topsis = d_neg / (d_pos + d_neg + 1e-12)

    # 2) Chebyshev min-max regret (max distance from ideal across any single objective)
    cheb_regret = np.max(1.0 - normed, axis=1)

    # 3) Monte Carlo Hypervolume Contribution in [0, 1]^D (ref = -0.05)
    rng = np.random.default_rng(seed)
    M = 25000
    pts = rng.uniform(0.0, 1.0, size=(M, len(obj_keys)))
    # For each random point, count how many front solutions dominate it
    dom_matrix = np.all(normed[:, None, :] >= pts[None, :, :], axis=2)  # (F, M)
    dom_counts = dom_matrix.sum(axis=0)
    # Exclusive hypervolume: points dominated ONLY by solution i
    excl_hv = np.array([float(np.mean(dom_matrix[i] & (dom_counts == 1))) for i in range(len(front))])

    for i, c in enumerate(front):
        c["knee_dist"] = round(float(d_pos[i]), 4)
        c["topsis"] = round(float(topsis[i]), 4)
        c["cheb_regret"] = round(float(cheb_regret[i]), 4)
        c["hv_contrib"] = round(float(excl_hv[i]), 5)


def describe_clusters(labels, ids, X_base, X_tfidf, vocab, retag_map, ca_list, P=None):
    S = X_base @ X_base.T
    samps = silhouette_samples(X_base, labels, metric="cosine")
    desc = []
    for cid in sorted(set(labels)):
        idx = np.where(labels == cid)[0]
        sub_S = S[np.ix_(idx, idx)]
        med_local = int(np.argmax(sub_S.mean(axis=1)))
        med_id = ids[idx[med_local]]

        stds = Counter()
        discs = Counter()
        cas = Counter()
        for i in idx:
            m = retag_map[ids[i]]
            stds[m["primary_ordered"][0].replace("10통과", "")] += 1
            for d in m["discipline"]:
                discs[d] += 1
            cas[ca_list[i]] += 1

        mean_tf = X_tfidf[idx].mean(axis=0)
        top_kw = [vocab[j] for j in np.argsort(mean_tf)[::-1][:5] if mean_tf[j] > 0]

        desc.append({
            "cluster": f"C{cid:02d}",
            "n": int(len(idx)),
            "intra_tfidf": round(float(ev.mean_intra_cos(X_tfidf[idx])), 3),
            "mean_sil": round(float(np.mean(samps[idx])), 3),
            "top_stds": stds.most_common(3),
            "discs": discs.most_common(3),
            "top_ca": cas.most_common(2),
            "keywords": top_kw,
            "medoid": med_id,
        })
    return desc


def main():
    with open(ev.STD_PATH, encoding="utf-8") as f:
        standards = json.load(f)
    with open(ev.RETAG_PATH, encoding="utf-8") as f:
        retagged = json.load(f)
    retag_map = {r["id"]: r for r in retagged}
    ids = sorted(retag_map.keys())
    ca_map = ev.load_ca_map()
    ca_list = [ca_map.get(iid, "?") for iid in ids]
    primary_std_list = [retag_map[iid]["primary_ordered"][0] for iid in ids]

    # Load fair_vectors_v2_287.json to get official updated Block A (820D), Block B (11D), Block C (14D)
    with open(FV_PATH, encoding="utf-8") as f:
        fv = json.load(f)
    fv_map = {it["id"]: it for it in fv["items"]}

    N = len(ids)
    X_block_a_fv = np.array([fv_map[iid]["block_a"] for iid in ids], dtype=np.float64)
    X_block_b = np.array([fv_map[iid]["block_b"] for iid in ids], dtype=np.float64)
    X_block_c = np.array([fv_map[iid]["block_c"] for iid in ids], dtype=np.float64)
    X_bc = np.hstack([X_block_b, X_block_c])

    # Rebuild sub-blocks from updated retagged_287_v23.json for ablation & TF-IDF purity
    conn = sqlite3.connect(ev.DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}

    all_stds = sorted(s1.norm_std_id(s["standard_code"]) for s in standards)
    std_to_idx = {sid: i for i, sid in enumerate(all_stds)}
    disc_list = ["물", "화", "생", "지", "2-03"]
    disc_to_idx = {d: i for i, d in enumerate(disc_list)}

    X_std = np.zeros((N, len(all_stds)), dtype=np.float64)
    X_disc = np.zeros((N, len(disc_list)), dtype=np.float64)
    item_texts = {}
    for i, iid in enumerate(ids):
        r = rows[iid]
        ft, _, _ = s1.extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
        item_texts[iid] = ft
        m = retag_map[iid]
        for j, sid in enumerate(m["primary_ordered"]):
            X_std[i, std_to_idx[sid]] = 1.0 if j == 0 else 0.75
        for sid in m["secondary"]:
            X_std[i, std_to_idx[sid]] = max(X_std[i, std_to_idx[sid]], 0.40)
        for d in m["discipline"]:
            if d in disc_to_idx:
                X_disc[i, disc_to_idx[d]] = 1.0
    X_std_n = ev.l2_norm_rows(X_std)
    X_disc_n = ev.l2_norm_rows(X_disc)

    t2c, surf = ev.build_vocab_v31(standards)
    counters = {iid: s1.span_consuming_match(item_texts[iid], surf, t2c) for iid in ids}
    vecs = s1.tfidf_vectors(counters)
    vocab = sorted({t for v in vecs.values() for t in v.keys()})
    v2i = {t: i for i, t in enumerate(vocab)}
    X_tfidf = np.zeros((N, len(vocab)), dtype=np.float64)
    for i, iid in enumerate(ids):
        for t, w in vecs[iid].items():
            X_tfidf[i, v2i[t]] = w
    X_tfidf_n = ev.l2_norm_rows(X_tfidf)
    X_base = ev.make_combined_vec(X_tfidf_n, X_std_n, X_disc_n, 0.60, 0.20, 0.20)

    # Verify exact match between fair_vectors_v2_287.json block_a and rebuilt X_base
    max_diff = float(np.max(np.abs(X_block_a_fv - X_base)))
    print(f"[CHECK] Official Block A (820D) vs Rebuilt X_base max abs diff: {max_diff:.2e}")
    # Use official X_block_a_fv as canonical evaluation space
    X_eval = ev.l2_norm_rows(X_block_a_fv)
    D_cos = np.clip(1.0 - (X_eval @ X_eval.T), 0.0, 2.0)
    np.fill_diagonal(D_cos, 0.0)

    # Alternative Block A representations
    X_w50 = ev.make_combined_vec(X_tfidf_n, X_std_n, X_disc_n, 0.50, 0.25, 0.25)
    X_w70 = ev.make_combined_vec(X_tfidf_n, X_std_n, X_disc_n, 0.70, 0.15, 0.15)

    # Inverse-frequency fairness weighted std+disc
    std_freq = np.maximum(X_std.sum(axis=0), 1.0)
    disc_freq = np.maximum(X_disc.sum(axis=0), 1.0)
    X_std_inv = ev.l2_norm_rows(X_std * (1.0 / np.sqrt(std_freq)))
    X_disc_inv = ev.l2_norm_rows(X_disc * (1.0 / np.sqrt(disc_freq)))
    X_inv = ev.make_combined_vec(X_tfidf_n, X_std_inv, X_disc_inv, 0.55, 0.25, 0.20)

    # TruncatedSVD denoised representations
    X_svd32 = ev.l2_norm_rows(TruncatedSVD(n_components=32, random_state=42).fit_transform(X_eval))
    X_svd64 = ev.l2_norm_rows(TruncatedSVD(n_components=64, random_state=42).fit_transform(X_eval))

    # Block B/C Orthogonalized Block A
    X_ortho = orthogonalize_block_a(X_eval, X_bc, strength=1.0)

    candidates = []
    seen = set()
    exp_counts = Counter()

    def add_cand(name, exp_id, family, labels):
        sizes = Counter(labels)
        if not (14 <= len(sizes) <= 28):
            return
        if min(sizes.values()) < 4 or max(sizes.values()) > 42:
            return
        sig = tuple(labels.tolist())
        if sig in seen:
            return
        seen.add(sig)
        exp_counts[exp_id] += 1
        candidates.append(
            evaluate_candidate(
                name, exp_id, family, labels, ids, X_eval, X_tfidf_n, retag_map, ca_list, primary_std_list, item_texts
            )
        )

    # === 14 Distinct Base Experiments ===
    # Exp 01: Ward on official Block A
    for k in [16, 18, 20, 22, 24, 26]:
        add_cand(f"E01_Ward_k{k}", "Exp01_Ward", "Ward", ev.ward_cluster(X_eval, k))

    # Exp 02: Cosine Average Linkage
    Z_avg = linkage(X_eval, method="average", metric="cosine")
    for k in [16, 18, 20, 22, 24, 26]:
        add_cand(f"E02_CosAvg_k{k}", "Exp02_CosAvg", "CosAvg", ev.reindex_labels(fcluster(Z_avg, t=k, criterion="maxclust") - 1))

    # Exp 03: Cosine Complete Linkage
    Z_comp = linkage(X_eval, method="complete", metric="cosine")
    for k in [16, 18, 20, 22, 24, 26]:
        add_cand(f"E03_CosComp_k{k}", "Exp03_CosComp", "CosComp", ev.reindex_labels(fcluster(Z_comp, t=k, criterion="maxclust") - 1))

    # Exp 04: Spherical K-Means
    for k in [16, 18, 20, 22, 24, 26]:
        add_cand(f"E04_SphKM_k{k}", "Exp04_SphKM", "SphKM", spherical_kmeans(X_eval, k, n_init=12, seed=42 + k))

    # Exp 05: K-Medoids (PAM) on Cosine Distance
    for k in [16, 18, 20, 22, 24, 26]:
        add_cand(f"E05_PAM_k{k}", "Exp05_PAM", "PAM", kmedoids_pam(D_cos, k, n_init=10, seed=100 + k))

    # Exp 06: Spectral Clustering on k-NN Cosine Affinity
    for knn in [10, 15]:
        for k in [18, 20, 22, 24]:
            add_cand(f"E06_Spec_nn{knn}_k{k}", "Exp06_Spectral", "Spectral", spectral_cosine_cluster(X_eval, k, k_nn=knn, seed=42))

    # Exp 07: TruncatedSVD-32 + Ward
    for k in [16, 18, 20, 22, 24, 26]:
        add_cand(f"E07_SVD32_Ward_k{k}", "Exp07_SVD32_Ward", "SVD+Ward", ev.ward_cluster(X_svd32, k))

    # Exp 08: TruncatedSVD-64 + Spherical K-Means
    for k in [16, 18, 20, 22, 24, 26]:
        add_cand(f"E08_SVD64_SphKM_k{k}", "Exp08_SVD64_SphKM", "SVD+SphKM", spherical_kmeans(X_svd64, k, n_init=10, seed=77 + k))

    # Exp 09: k-NN Graph Louvain Community Detection
    for knn in [8, 12]:
        for res in [1.0, 1.3, 1.6, 1.9, 2.2, 2.5]:
            add_cand(f"E09_Louvain_nn{knn}_r{res}", "Exp09_Louvain", "Louvain", knn_louvain_cluster(X_eval, k_nn=knn, resolution=res, seed=42))

    # Exp 10: 2-Stage Hybrid Gate (no swap)
    for k1 in [10, 12, 14]:
        for th in [0.14, 0.17, 0.20]:
            add_cand(f"E10_Hyb2S_k1={k1}_th{th}", "Exp10_Hybrid2S", "Hybrid2S", two_stage_hybrid(X_eval, X_tfidf_n, k1, th, th + 0.03, do_swap=False))

    # Exp 11: 2-Stage Hybrid Gate + Greedy Neg-Sil Swap
    for k1 in [10, 12, 14]:
        for th in [0.14, 0.17, 0.20]:
            add_cand(f"E11_Hyb2S_Swap_k1={k1}_th{th}", "Exp11_Hybrid2S_Swap", "Hybrid2S+Swap", two_stage_hybrid(X_eval, X_tfidf_n, k1, th, th + 0.03, do_swap=True))

    # Exp 12: Sub-weight Shift (0.50:0.25:0.25 & 0.70:0.15:0.15) + Ward & Hybrid2S+Swap
    for wn, Xw in [("w50", X_w50), ("w70", X_w70)]:
        for k in [18, 20, 22, 24]:
            add_cand(f"E12_Ward_{wn}_k{k}", "Exp12_SubWeight", "SubWeight", ev.ward_cluster(Xw, k))
        for k1 in [12, 14]:
            add_cand(f"E12_HybSwap_{wn}_k1={k1}", "Exp12_SubWeight", "SubWeight", two_stage_hybrid(Xw, X_tfidf_n, k1, 0.16, 0.19, do_swap=True))

    # Exp 13: Inverse-Frequency Fairness-Weighted Block A + Ward / SphKM
    for k in [18, 20, 22, 24, 26]:
        add_cand(f"E13_InvFreq_Ward_k{k}", "Exp13_InvFreq", "InvFreq", ev.ward_cluster(X_inv, k))
        add_cand(f"E13_InvFreq_SphKM_k{k}", "Exp13_InvFreq", "InvFreq", spherical_kmeans(X_inv, k, n_init=10, seed=55 + k))

    # Exp 14: Block B/C Orthogonalized Block A + Ward / SphKM
    for k in [18, 20, 22, 24, 26]:
        add_cand(f"E14_OrthoBC_Ward_k{k}", "Exp14_OrthoBC", "OrthoBC", ev.ward_cluster(X_ortho, k))
        add_cand(f"E14_OrthoBC_SphKM_k{k}", "Exp14_OrthoBC", "OrthoBC", spherical_kmeans(X_ortho, k, n_init=10, seed=88 + k))

    # Extract Base 6-Objective Pareto Front
    base_front = pareto_front(candidates, OBJ_KEYS)

    # === Exp 15: Family-Balanced Pareto Consensus (Fixes Ward Majority Bias!) ===
    # Weight each Pareto front solution inversely to its family's count in base_front
    fam_cnts = Counter(c["family"] for c in base_front)
    P_bal = np.zeros((N, N), dtype=np.float64)
    total_w = 0.0
    for c in base_front:
        w = 1.0 / fam_cnts[c["family"]]
        lbl = c["labels"]
        P_bal += w * (lbl[:, None] == lbl[None, :]).astype(np.float64)
        total_w += w
    P_bal /= total_w
    D_bal = np.clip(1.0 - P_bal, 0.0, 1.0)
    np.fill_diagonal(D_bal, 0.0)
    Z_bal_avg = linkage(squareform(D_bal), method="average")
    Z_bal_ward = linkage(squareform(D_bal), method="ward")

    for k in [18, 20, 22, 24, 26]:
        l_avg = ev.reindex_labels(fcluster(Z_bal_avg, t=k, criterion="maxclust") - 1)
        add_cand(f"E15_BalCons_Avg_k{k}", "Exp15_BalConsensus", "BalConsensus", l_avg)
        l_wrd = ev.reindex_labels(fcluster(Z_bal_ward, t=k, criterion="maxclust") - 1)
        add_cand(f"E15_BalCons_Ward_k{k}", "Exp15_BalConsensus", "BalConsensus", l_wrd)

    # === Exp 16: Balanced Consensus + Greedy Neg-Sil Refinement ===
    for k in [18, 20, 22, 24, 26]:
        l_avg = ev.reindex_labels(fcluster(Z_bal_avg, t=k, criterion="maxclust") - 1)
        l_ref, _ = ev.greedy_neg_sil_fix(X_eval, l_avg.copy(), max_rounds=4)
        add_cand(f"E16_BalCons_Avg_Swap_k{k}", "Exp16_BalCons_Swap", "BalCons+Swap", ev.reindex_labels(l_ref))
        l_wrd = ev.reindex_labels(fcluster(Z_bal_ward, t=k, criterion="maxclust") - 1)
        l_wref, _ = ev.greedy_neg_sil_fix(X_eval, l_wrd.copy(), max_rounds=4)
        add_cand(f"E16_BalCons_Ward_Swap_k{k}", "Exp16_BalCons_Swap", "BalCons+Swap", ev.reindex_labels(l_wref))

    # Final 6-Objective Pareto Front across ALL 16 experiments
    final_front = pareto_front(candidates, OBJ_KEYS)
    score_moo_rankings(final_front, OBJ_KEYS)

    # Compute mean ARI to base_front for stability
    for c in final_front:
        aris = [adjusted_rand_score(c["labels"], fc["labels"]) for fc in base_front]
        c["stability_ari"] = round(float(np.mean(aris)), 4)

    front_by_topsis = sorted(final_front, key=lambda x: (-x["topsis"], x["knee_dist"]))
    front_by_cheb = sorted(final_front, key=lambda x: (x["cheb_regret"], x["knee_dist"]))
    front_by_hv = sorted(final_front, key=lambda x: -x["hv_contrib"])

    print(f"\n=== 16 EXPERIMENTS SUMMARY (Total valid unique partitions: {len(candidates)}) ===")
    for eid in sorted(exp_counts.keys()):
        sub = [c for c in candidates if c["exp_id"] == eid]
        in_f = sum(1 for c in final_front if c["exp_id"] == eid)
        best_s = max(c["o1_sil"] for c in sub)
        best_p = max(c["o2_purity"] for c in sub)
        best_d = max(c["o3_density"] for c in sub)
        best_f = max(c["o5_fairness"] for c in sub)
        best_o = max(c["o6_ortho_ca"] for c in sub)
        min_neg = min(c["neg_sil_cnt"] for c in sub)
        print(
            f"  {eid:20s} | n={len(sub):2d} (Front={in_f:2d}) | "
            f"max_sil={best_s:.4f} max_pur={best_p:.4f} max_den={best_d:.4f} "
            f"min_neg={min_neg:2d} max_fair={best_f:.4f} max_orth={best_o:.4f}"
        )

    print(f"\n=== FINAL 6-OBJECTIVE PARETO FRONT ({len(final_front)} solutions) — TOP 12 BY TOPSIS ===")
    for rank, c in enumerate(front_by_topsis[:12], 1):
        print(
            f"  #{rank:2d} {c['name']:28s} | K={c['K']:2d} ({c['min_size']:2d}~{c['max_size']:2d}) | "
            f"O1_sil={c['o1_sil']:.4f} O2_pur={c['o2_purity']:.4f} O3_den={c['o3_density']:.4f} "
            f"O4_cln={c['o4_clean']:.4f}({c['neg_sil_cnt']:2d}) O5_fair={c['o5_fairness']:.4f} O6_orth={c['o6_ortho_ca']:.4f} | "
            f"TOPSIS={c['topsis']:.4f} Cheb={c['cheb_regret']:.3f} HV={c['hv_contrib']:.4f} | "
            f"10205={c['core_10205_sep']}/3 ARI={c['stability_ari']:.3f} Vstd={c['v_meas_std']:.3f} Med={c['o7_medoid_rep']:.3f}"
        )

    print("\n=== TOP 3 BY EACH MOO CRITERION ===")
    print("  [TOPSIS / Knee Best] :", [(c["name"], c["topsis"], c["K"]) for c in front_by_topsis[:3]])
    print("  [Chebyshev Min-Regret]:", [(c["name"], c["cheb_regret"], c["K"]) for c in front_by_cheb[:3]])
    print("  [Hypervolume Contrib] :", [(c["name"], c["hv_contrib"], c["K"]) for c in front_by_hv[:3]])

    # Inspect Top-1 TOPSIS, Top-1 Chebyshev, and best 1-02-05=3/3 solution
    best_topsis = front_by_topsis[0]
    best_cheb = front_by_cheb[0]
    best_10205 = next((c for c in front_by_topsis if c["core_10205_sep"] == 3), None)

    print(f"\n=== 4 RETAGGED ITEMS CHECK IN BEST SOLUTION ({best_topsis['name']}) ===")
    id_to_i = {iid: i for i, iid in enumerate(ids)}
    for iid in RETAG_4_IDS:
        i = id_to_i[iid]
        print(
            f"  {iid:22s} | std={retag_map[iid]['primary_ordered']} disc={retag_map[iid]['discipline']} | "
            f"C{best_topsis['labels'][i]:02d} | sil={best_topsis['retag4_sil'][iid]:+.4f}"
        )

    best_desc = describe_clusters(best_topsis["labels"], ids, X_eval, X_tfidf_n, vocab, retag_map, ca_list, P_bal)
    print(f"\n=== CLUSTER BREAKDOWN OF TOP-1 SOLUTION: {best_topsis['name']} (K={best_topsis['K']}) ===")
    for d in best_desc:
        stds_s = ", ".join(f"{k}({v})" for k, v in d["top_stds"])
        ca_s = ", ".join(f"{k}({v})" for k, v in d["top_ca"])
        kw_s = ", ".join(d["keywords"][:4])
        print(f"  {d['cluster']} (n={d['n']:2d}) | intra={d['intra_tfidf']:.3f} sil={d['mean_sil']:.3f} | {stds_s:28s} | {ca_s:16s} | {kw_s}")

    # Save full report & labels for top candidates
    def strip(d):
        return {k: v for k, v in d.items() if k != "labels"}

    report = {
        "total_valid_candidates": len(candidates),
        "experiments_run": 16,
        "experiment_counts": dict(exp_counts),
        "objectives": OBJ_KEYS,
        "pareto_front_size": len(final_front),
        "top12_by_topsis": [strip(c) for c in front_by_topsis[:12]],
        "top5_by_chebyshev": [strip(c) for c in front_by_cheb[:5]],
        "top5_by_hypervolume": [strip(c) for c in front_by_hv[:5]],
        "best_topsis": strip(best_topsis),
        "best_chebyshev": strip(best_cheb),
        "best_10205_3of3": strip(best_10205) if best_10205 else None,
        "best_topsis_clusters": best_desc,
        "best_10205_clusters": describe_clusters(best_10205["labels"], ids, X_eval, X_tfidf_n, vocab, retag_map, ca_list, P_bal) if best_10205 else None,
    }
    with open(os.path.join(OUT_DIR, "moo_block_a_v2_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # Also save label assignments of top 3 champions for easy reuse
    champs = {}
    for tag, cand in [("best_topsis", best_topsis), ("best_chebyshev", best_cheb), ("best_10205_3of3", best_10205)]:
        if cand is not None:
            champs[tag] = {
                "name": cand["name"],
                "K": cand["K"],
                "assignments": {ids[i]: f"C{int(cand['labels'][i]):02d}" for i in range(N)},
            }
    with open(os.path.join(OUT_DIR, "moo_block_a_v2_champions.json"), "w", encoding="utf-8") as f:
        json.dump(champs, f, ensure_ascii=False, indent=2)

    print(f"\n[SAVED] {os.path.join(OUT_DIR, 'moo_block_a_v2_report.json')}")


if __name__ == "__main__":
    main()
