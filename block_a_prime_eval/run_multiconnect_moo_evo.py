import concurrent.futures
import json
import os
import sqlite3
import sys
import time
from collections import Counter

import numpy as np
from sklearn.decomposition import NMF, TruncatedSVD
from sklearn.mixture import GaussianMixture

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Data\retag_pilot")
sys.path.insert(0, r"C:\Data\block_a_prime_eval")
import step1_candidates as s1
import eval_modeb_v31 as ev

OUT_DIR = r"C:\Data\block_a_prime_eval"
H3_PATH = os.path.join(OUT_DIR, "block_a_clusters_k22_h3.json")
CEN_PATH = os.path.join(OUT_DIR, "block_a_centroids_k22_h3.json")
RETAG_PATH = r"C:\Data\retag_pilot\retagged_287_v23.json"
FV_PATH = r"C:\Data\01_datasets\vectors\v2\fair_vectors_v2_287.json"

OBJ_KEYS = [
    "m1_bridge_recall",
    "m2_multi_prec",
    "m3_eff_cov",
    "m4_w_purity",
    "m5_parsimony",
    "m6_size_fair",
]


def gini_coeff(vals):
    arr = np.sort(np.asarray(vals, dtype=np.float64))
    n = len(arr)
    if n == 0 or arr.sum() == 0:
        return 0.0
    idx = np.arange(1, n + 1)
    return float((2.0 * np.sum(idx * arr)) / (n * np.sum(arr)) - (n + 1.0) / n)


def load_data():
    h3 = json.load(open(H3_PATH, encoding="utf-8"))
    cen = json.load(open(CEN_PATH, encoding="utf-8"))
    retag = {r["id"]: r for r in json.load(open(RETAG_PATH, encoding="utf-8"))}
    fv = json.load(open(FV_PATH, encoding="utf-8"))
    fv_map = {it["id"]: it for it in fv["items"]}
    ca_map = ev.load_ca_map()

    ids = sorted(retag.keys())
    N = len(ids)
    K = h3["K"]
    primary = np.array([int(h3["assignments"][iid][1:]) for iid in ids], dtype=int)
    X = ev.l2_norm_rows(np.array([fv_map[iid]["block_a"] for iid in ids], dtype=np.float64))
    C = np.array([cen["centroids"][f"C{c:02d}"] for c in range(K)], dtype=np.float64)
    ca_list = [ca_map.get(iid, "?") for iid in ids]

    # Slice TF-IDF (first 784 dims of block_a) and re-normalize for purity & pure TF-IDF bridge
    X_tfidf = ev.l2_norm_rows(X[:, :784])
    C_tfidf = np.zeros((K, 784), dtype=np.float64)
    for c in range(K):
        v = X_tfidf[primary == c].mean(axis=0)
        C_tfidf[c] = v / (np.linalg.norm(v) or 1.0)

    # Medoid vectors
    S_xx = X @ X.T
    M_vecs = np.zeros_like(C)
    for c in range(K):
        idx = np.where(primary == c)[0]
        med_local = int(np.argmax(S_xx[np.ix_(idx, idx)].mean(axis=1)))
        M_vecs[c] = X[idx[med_local]]

    # Cluster core standards (standards appearing >=2 times as primary[0] or top-1)
    c_std_sets = {}
    for c in range(K):
        cnt = Counter(retag[ids[i]]["primary_ordered"][0].replace("10통과", "") for i in np.where(primary == c)[0])
        c_std_sets[c] = {s for s, v in cnt.items() if v >= 2} or {cnt.most_common(1)[0][0]}

    # Item all standards & bridgeable multi-std ground truth
    item_all_stds = []
    item_pri_stds = []
    item_sec_stds = []
    bridge_clusters = []
    for i, iid in enumerate(ids):
        m = retag[iid]
        ps = set(s.replace("10통과", "") for s in m["primary_ordered"])
        ss = set(s.replace("10통과", "") for s in m["secondary"])
        alls = ps | ss
        item_pri_stds.append(ps)
        item_sec_stds.append(ss)
        item_all_stds.append(alls)
        if len(alls) >= 2:
            mcs = [c for c in range(K) if len(alls & c_std_sets[c]) > 0]
            bridge_clusters.append(set(mcs) if len(mcs) >= 2 else set())
        else:
            bridge_clusters.append(set())

    return {
        "ids": ids, "N": N, "K": K, "primary": primary, "X": X, "C": C,
        "X_tfidf": X_tfidf, "C_tfidf": C_tfidf, "M_vecs": M_vecs,
        "S_xx": S_xx, "S_tf": X_tfidf @ X_tfidf.T, "ca_list": ca_list,
        "retag": retag, "c_std_sets": c_std_sets,
        "item_all_stds": item_all_stds, "item_pri_stds": item_pri_stds,
        "item_sec_stds": item_sec_stds, "bridge_clusters": bridge_clusters,
    }


def evaluate_multiconnect(name, exp_id, phase, memberships, data):
    """
    memberships: list of length N, each element is dict {cluster_id: weight}
    Must contain primary[i] with weight > 0.
    """
    N, K = data["N"], data["K"]
    primary = data["primary"]
    ca_list = data["ca_list"]
    S_tf = data["S_tf"]
    item_all_stds = data["item_all_stds"]
    c_std_sets = data["c_std_sets"]
    bridge_clusters = data["bridge_clusters"]

    # Normalize weights per item so sum_c w_ic = 1
    W = np.zeros((N, K), dtype=np.float64)
    extra_pairs = []
    multi_item_cnt = 0
    for i in range(N):
        md = memberships[i]
        tot = sum(md.values()) or 1.0
        for c, w in md.items():
            W[i, c] = w / tot
        others = [c for c in md.keys() if c != primary[i]]
        if others:
            multi_item_cnt += 1
            for c in others:
                extra_pairs.append((i, c))

    # M1: Bridge Recall (true multi-cluster items whose extra connections hit at least 1 other matching cluster)
    bridge_total = sum(1 for bc in bridge_clusters if len(bc) >= 2)
    bridge_hit = 0
    for i, bc in enumerate(bridge_clusters):
        if len(bc) >= 2:
            c1 = int(primary[i])
            others = {c for c in memberships[i].keys() if c != c1}
            if len(others & (bc - {c1})) > 0:
                bridge_hit += 1
    m1_bridge_recall = bridge_hit / bridge_total if bridge_total > 0 else 0.0

    # M2: Multi-connection Precision (fraction of extra (i, c) pairs that share a true standard with cluster c)
    if len(extra_pairs) > 0:
        tp = sum(1 for i, c in extra_pairs if len(item_all_stds[i] & c_std_sets[c]) > 0)
        m2_multi_prec = tp / len(extra_pairs)
    else:
        m2_multi_prec = 0.0

    # F1 of M1 and M2
    f1_bridge = (2 * m1_bridge_recall * m2_multi_prec / (m1_bridge_recall + m2_multi_prec)) if (m1_bridge_recall + m2_multi_prec) > 0 else 0.0

    # M3: Effective Matrix Coverage (Block A x CA cells with >=3 items)
    cell_cnt = Counter()
    for i in range(N):
        for c in memberships[i].keys():
            cell_cnt[(c, ca_list[i])] += 1
    eff_ge3 = sum(1 for i in range(N) if any(cell_cnt[(c, ca_list[i])] >= 3 for c in memberships[i].keys()))
    m3_eff_cov = eff_ge3 / N

    # M4: Weighted Intra-Cluster TF-IDF Purity
    w_pur_sum = 0.0
    w_tot_sum = 0.0
    for c in range(K):
        wc = W[:, c]
        idx = np.where(wc > 0)[0]
        if len(idx) < 2:
            continue
        sub_w = wc[idx]
        sub_S = S_tf[np.ix_(idx, idx)]
        # Weighted average off-diagonal similarity
        outer_w = np.outer(sub_w, sub_w)
        np.fill_diagonal(outer_w, 0.0)
        denom = outer_w.sum()
        if denom > 0:
            pur_c = float((outer_w * sub_S).sum() / denom)
            mass_c = float(sub_w.sum())
            w_pur_sum += mass_c * pur_c
            w_tot_sum += mass_c
    m4_w_purity = w_pur_sum / w_tot_sum if w_tot_sum > 0 else 0.0

    # M5: Parsimony (1 - extra_connections / N, clipped >= 0)
    avg_mem = (N + len(extra_pairs)) / N
    m5_parsimony = max(0.0, 1.0 - len(extra_pairs) / N)

    # M6: Effective Size Fairness (1 - Gini of effective cluster masses)
    eff_sizes = W.sum(axis=0)
    m6_size_fair = 1.0 - gini_coeff(eff_sizes)

    return {
        "name": name,
        "exp_id": exp_id,
        "phase": phase,
        "m1_bridge_recall": round(m1_bridge_recall, 4),
        "m2_multi_prec": round(m2_multi_prec, 4),
        "f1_bridge": round(f1_bridge, 4),
        "m3_eff_cov": round(m3_eff_cov, 4),
        "m4_w_purity": round(m4_w_purity, 4),
        "m5_parsimony": round(m5_parsimony, 4),
        "m6_size_fair": round(m6_size_fair, 4),
        "bridge_hit": bridge_hit,
        "bridge_total": bridge_total,
        "extra_links": len(extra_pairs),
        "multi_items": multi_item_cnt,
        "avg_memberships": round(avg_mem, 3),
        "memberships": memberships,
    }


def score_matrix_to_memberships(S_mat, primary, abs_th, ratio_th, max_k=2):
    N, K = S_mat.shape
    mems = []
    for i in range(N):
        c1 = int(primary[i])
        s1 = float(S_mat[i, c1])
        md = {c1: max(s1, 1e-4)}
        order = np.argsort(S_mat[i])[::-1]
        added = 0
        for c in order:
            c = int(c)
            if c == c1:
                continue
            sc = float(S_mat[i, c])
            if sc >= abs_th and (s1 <= 1e-6 or sc / s1 >= ratio_th):
                md[c] = sc
                added += 1
                if added >= max_k - 1:
                    break
        mems.append(md)
    return mems


# === Build Normalized Affinity Score Matrices for 10 Diverse Parallel Families ===
def build_score_matrices(data):
    N, K = data["N"], data["K"]
    X, C = data["X"], data["C"]
    primary = data["primary"]
    S_xx = data["S_xx"]

    scores = {}

    # 1. Centroid Cosine
    S_cen = np.clip(X @ C.T, 0.0, 1.0)
    scores["centroid"] = S_cen

    # 2. Cosine Fuzzy C-Means memberships (m=1.8 and m=2.2)
    D_cen = np.clip(1.0 - S_cen, 1e-4, 2.0)
    for m in [1.6, 2.0]:
        exp = 2.0 / (m - 1.0)
        inv = D_cen ** (-exp)
        scores[f"fcm_m{m}"] = inv / inv.sum(axis=1, keepdims=True)

    # 3. NMF Topic Projection (fit NMF=22, align topics to clusters via max overlap)
    nmf = NMF(n_components=K, init="nndsvda", max_iter=300, random_state=42)
    W_nmf = nmf.fit_transform(np.clip(X, 0.0, None))
    # Map each NMF component to best cluster by mean weight on primary
    comp_to_c = np.zeros((K, K), dtype=np.float64)
    for c in range(K):
        comp_to_c[:, c] = W_nmf[primary == c].mean(axis=0)
    # Project W_nmf onto cluster space via soft column alignment
    comp_norm = comp_to_c / (comp_to_c.sum(axis=1, keepdims=True) + 1e-9)
    S_nmf = W_nmf @ comp_norm
    S_nmf = S_nmf / (S_nmf.max(axis=1, keepdims=True) + 1e-9)
    scores["nmf"] = S_nmf

    # 4. k-NN Neighbor Vote (k=10, 15)
    for knn in [10, 15]:
        S_knn = np.zeros((N, K), dtype=np.float64)
        for i in range(N):
            row = S_xx[i].copy()
            row[i] = -1.0
            top = np.argsort(row)[-knn:]
            for j in top:
                S_knn[i, primary[j]] += max(float(row[j]), 0.0)
            s = S_knn[i].sum()
            if s > 0:
                S_knn[i] /= s
        scores[f"knn_{knn}"] = S_knn

    # 5. Bipartite 1-Hop Standard Graph Score (primary=1.0, secondary=0.6)
    S_std = np.zeros((N, K), dtype=np.float64)
    for i in range(N):
        for c in range(K):
            p_hit = len(data["item_pri_stds"][i] & data["c_std_sets"][c])
            s_hit = len(data["item_sec_stds"][i] & data["c_std_sets"][c])
            if p_hit > 0:
                S_std[i, c] = 1.0
            elif s_hit > 0:
                S_std[i, c] = 0.65
    scores["graph_1hop"] = S_std

    # 6. Link / Edge-Bridge Score (top-12 edges weighted squared similarity to cluster)
    S_edge = np.zeros((N, K), dtype=np.float64)
    for i in range(N):
        row = np.clip(S_xx[i], 0.0, 1.0).copy()
        row[i] = 0.0
        top = np.argsort(row)[-12:]
        for j in top:
            S_edge[i, primary[j]] += float(row[j]) ** 2
        mx = S_edge[i].max()
        if mx > 0:
            S_edge[i] /= mx
    scores["edge_bridge"] = S_edge

    # 7. SVD-24 + GMM posterior probability (initialized with cluster means)
    X_svd = TruncatedSVD(n_components=24, random_state=42).fit_transform(X)
    means_init = np.array([X_svd[primary == c].mean(axis=0) for c in range(K)])
    gmm = GaussianMixture(n_components=K, covariance_type="diag", means_init=means_init, reg_covar=1e-2, random_state=42)
    gmm.fit(X_svd)
    scores["svd_gmm"] = gmm.predict_proba(X_svd)

    # 8. Medoid Cosine Similarity
    scores["medoid"] = np.clip(X @ data["M_vecs"].T, 0.0, 1.0)

    # 9. Pure TF-IDF Centroid Similarity
    scores["tfidf_bridge"] = np.clip(data["X_tfidf"] @ data["C_tfidf"].T, 0.0, 1.0)

    # 10. Multi-Scale Spectral / Diffusion 2-Step Random Walk (P^2)
    A = np.zeros((N, N), dtype=np.float64)
    for i in range(N):
        row = np.clip(S_xx[i], 0.0, 1.0).copy()
        row[i] = 0.0
        top = np.argsort(row)[-12:]
        A[i, top] = row[top]
    A = 0.5 * (A + A.T)
    P_rw = A / (A.sum(axis=1, keepdims=True) + 1e-9)
    P2 = 0.5 * P_rw + 0.5 * (P_rw @ P_rw)
    Y_oh = np.eye(K)[primary]
    S_diff = P2 @ Y_oh
    scores["diffusion"] = S_diff / (S_diff.max(axis=1, keepdims=True) + 1e-9)

    return scores


def run_parallel_exp(exp_spec, scores, data):
    exp_id, score_key, grid = exp_spec
    S_mat = scores[score_key]
    primary = data["primary"]
    out = []
    for abs_th, ratio_th, max_k in grid:
        mems = score_matrix_to_memberships(S_mat, primary, abs_th, ratio_th, max_k=max_k)
        name = f"{exp_id}_a{abs_th:.2f}_r{ratio_th:.2f}_k{max_k}"
        out.append(evaluate_multiconnect(name, exp_id, "Phase1_Parallel", mems, data))
    return out


def pareto_front(cands):
    objs = np.array([[c[k] for k in OBJ_KEYS] for c in cands], dtype=np.float64)
    front = []
    for i in range(len(cands)):
        dom = False
        for j in range(len(cands)):
            if i == j:
                continue
            if np.all(objs[j] >= objs[i]) and np.any(objs[j] > objs[i]):
                dom = True
                break
        if not dom:
            front.append(cands[i])
    return front


def compute_hv_and_rankings(front, seed=42):
    objs = np.array([[c[k] for k in OBJ_KEYS] for c in front], dtype=np.float64)
    # Fixed reference bounds [0, 1] for fair cross-generation HV comparison!
    rng = np.random.default_rng(seed)
    pts = rng.uniform(0.0, 1.0, size=(30000, len(OBJ_KEYS)))
    dom = np.all(objs[:, None, :] >= pts[None, :, :], axis=2)
    total_hv = float(np.mean(np.any(dom, axis=0)))

    # Normalized TOPSIS & Chebyshev within front
    lo, hi = objs.min(axis=0), objs.max(axis=0)
    span = np.where(hi - lo > 1e-9, hi - lo, 1.0)
    normed = (objs - lo) / span
    d_pos = np.linalg.norm(1.0 - normed, axis=1)
    d_neg = np.linalg.norm(normed, axis=1)
    topsis = d_neg / (d_pos + d_neg + 1e-12)
    cheb = np.max(1.0 - normed, axis=1)
    for i, c in enumerate(front):
        c["topsis"] = round(float(topsis[i]), 4)
        c["cheb"] = round(float(cheb[i]), 4)
    return total_hv


def eval_genome(genome, base_mats, data, gen_tag, idx):
    w_vec, abs_th, ratio_th, max_k, use_1hop_gate = genome
    w_norm = w_vec / (np.sum(w_vec) + 1e-12)
    S_ens = np.zeros_like(base_mats[0])
    for w, M in zip(w_norm, base_mats):
        S_ens += w * M
    # Normalize each row by max for consistent ratio/abs scale
    S_ens = S_ens / (S_ens.max(axis=1, keepdims=True) + 1e-9)
    mems = score_matrix_to_memberships(S_ens, data["primary"], abs_th, ratio_th, max_k=max_k)
    if use_1hop_gate:
        # Optional hybrid boost: if 1-hop primary standard overlap exists (score == 1.0), ensure connected
        S_1h = base_mats[2]  # graph_1hop is index 2
        for i in range(data["N"]):
            c1 = int(data["primary"][i])
            if len(mems[i]) < max_k:
                for c in range(data["K"]):
                    if c != c1 and S_1h[i, c] >= 0.99 and c not in mems[i]:
                        mems[i][c] = max(float(S_ens[i, c]), 0.5)
                        if len(mems[i]) >= max_k:
                            break
    name = f"{gen_tag}_g{idx:02d}_a{abs_th:.2f}_r{ratio_th:.2f}_k{max_k}_h{int(use_1hop_gate)}"
    res = evaluate_multiconnect(name, gen_tag, "Phase2_Evolution", mems, data)
    res["genome"] = {
        "weights": [round(float(x), 3) for x in w_norm],
        "abs_th": round(float(abs_th), 3),
        "ratio_th": round(float(ratio_th), 3),
        "max_k": int(max_k),
        "use_1hop_gate": bool(use_1hop_gate),
    }
    return res


def main():
    t0 = time.time()
    data = load_data()
    scores = build_score_matrices(data)

    # ==========================================================
    # PHASE 1: PARALLEL TESTING OF 10 DIVERSE MULTI-CONNECT FAMILIES
    # ==========================================================
    exp_specs = [
        ("E01_CentroidSoft", "centroid", [(a, r, k) for a in [0.40, 0.45, 0.50] for r in [0.70, 0.78, 0.85] for k in [2, 3]]),
        ("E02_CosineFCM", "fcm_m1.6", [(a, r, 2) for a in [0.06, 0.10, 0.15, 0.22] for r in [0.20, 0.35, 0.50]]),
        ("E03_NMF_Topic", "nmf", [(a, r, 2) for a in [0.25, 0.35, 0.45, 0.55] for r in [0.35, 0.50, 0.65]]),
        ("E04_kNN_Vote", "knn_15", [(a, r, 2) for a in [0.15, 0.22, 0.30, 0.38] for r in [0.25, 0.40, 0.55]]),
        ("E05_Graph_1Hop", "graph_1hop", [(0.60, 0.50, 2), (0.60, 0.50, 3), (0.95, 0.80, 2), (0.95, 0.80, 3)]),
        ("E06_EdgeBridge", "edge_bridge", [(a, r, 2) for a in [0.20, 0.30, 0.40, 0.50] for r in [0.25, 0.40, 0.55]]),
        ("E07_SVD_GMM", "svd_gmm", [(a, r, 2) for a in [0.05, 0.12, 0.20, 0.30] for r in [0.10, 0.25, 0.40]]),
        ("E08_MedoidSim", "medoid", [(a, r, 2) for a in [0.35, 0.42, 0.50] for r in [0.65, 0.75, 0.85]]),
        ("E09_TFIDF_Bridge", "tfidf_bridge", [(a, r, 2) for a in [0.25, 0.32, 0.40] for r in [0.65, 0.75, 0.85]]),
        ("E10_DiffusionRW", "diffusion", [(a, r, 2) for a in [0.20, 0.30, 0.40, 0.50] for r in [0.25, 0.40, 0.55]]),
    ]

    phase1_all = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(run_parallel_exp, spec, scores, data) for spec in exp_specs]
        for fut in concurrent.futures.as_completed(futs):
            phase1_all.extend(fut.result())

    # Filter out degenerate zero-link solutions for Pareto
    p1_valid = [c for c in phase1_all if c["extra_links"] > 0]
    p1_front = pareto_front(p1_valid)
    hv_p1 = compute_hv_and_rankings(p1_front)
    p1_sorted = sorted(p1_front, key=lambda x: -x["topsis"])

    print(f"=== PHASE 1: 10 PARALLEL EXPERIMENTS ({len(p1_valid)} valid configs, Front={len(p1_front)}, HV={hv_p1:.5f}) ===")
    for eid, _, _ in exp_specs:
        sub = [c for c in p1_valid if c["exp_id"] == eid]
        inf = sum(1 for c in p1_front if c["exp_id"] == eid)
        best = max(sub, key=lambda x: x["f1_bridge"])
        print(
            f"  {eid:18s} | n={len(sub):2d} (Front={inf:2d}) | best_F1={best['f1_bridge']:.3f} "
            f"(rec={best['m1_bridge_recall']:.3f}, prc={best['m2_multi_prec']:.3f}) | "
            f"cov={best['m3_eff_cov']:.3f} pur={best['m4_w_purity']:.3f} links={best['extra_links']:3d}"
        )

    # ==========================================================
    # PHASE 2: SEQUENTIAL EVOLUTIONARY MOO (Gen 1 -> Gen 2 -> Gen 3)
    # ==========================================================
    # Ensemble of 6 complementary normalized score matrices
    ens_keys = ["centroid", "knn_15", "graph_1hop", "edge_bridge", "diffusion", "tfidf_bridge"]
    base_mats = [scores[k] / (scores[k].max(axis=1, keepdims=True) + 1e-9) for k in ens_keys]
    rng = np.random.default_rng(2026)

    def random_genome():
        w = rng.dirichlet(np.ones(len(ens_keys)))
        abs_th = float(rng.uniform(0.35, 0.72))
        ratio_th = float(rng.uniform(0.35, 0.78))
        max_k = int(rng.choice([2, 3], p=[0.7, 0.3]))
        use_1h = bool(rng.choice([True, False], p=[0.6, 0.4]))
        return (w, abs_th, ratio_th, max_k, use_1h)

    def crossover_mutate(g1, g2, mut_scale=0.12):
        alpha = float(rng.uniform(0.2, 0.8))
        w = alpha * g1[0] + (1 - alpha) * g2[0] + rng.normal(0, mut_scale, size=len(ens_keys))
        w = np.clip(w, 0.0, None)
        if w.sum() <= 0:
            w = np.ones(len(ens_keys))
        abs_th = float(np.clip(alpha * g1[1] + (1 - alpha) * g2[1] + rng.normal(0, mut_scale * 0.5), 0.28, 0.85))
        ratio_th = float(np.clip(alpha * g1[2] + (1 - alpha) * g2[2] + rng.normal(0, mut_scale * 0.5), 0.25, 0.88))
        max_k = g1[3] if rng.random() < 0.8 else (3 if g1[3] == 2 else 2)
        use_1h = g1[4] if rng.random() < 0.85 else (not g1[4])
        return (w, abs_th, ratio_th, max_k, use_1h)

    archive = list(p1_valid)
    gen_history = [{"stage": "Phase1_Parallel", "front_size": len(p1_front), "hv": round(hv_p1, 5), "best_f1": round(max(c["f1_bridge"] for c in p1_front), 4), "best_topsis_name": p1_sorted[0]["name"]}]

    # Seed Gen 1 with domain-informed + random genomes (28 candidates)
    gen_genomes = [
        (np.array([0.35, 0.15, 0.35, 0.05, 0.05, 0.05]), 0.48, 0.55, 2, False),
        (np.array([0.30, 0.15, 0.40, 0.05, 0.05, 0.05]), 0.52, 0.58, 3, False),
        (np.array([0.45, 0.15, 0.25, 0.05, 0.05, 0.05]), 0.55, 0.60, 2, True),
        (np.array([0.25, 0.20, 0.35, 0.10, 0.05, 0.05]), 0.45, 0.50, 3, True),
    ] + [random_genome() for _ in range(24)]

    evo_pool = []
    for gen_idx, mut_s in [(1, 0.14), (2, 0.09), (3, 0.05)]:
        gen_tag = f"Evo_Gen{gen_idx}"
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            futs = [ex.submit(eval_genome, g, base_mats, data, gen_tag, i) for i, g in enumerate(gen_genomes)]
            gen_res = [f.result() for f in futs if f.result()["extra_links"] > 0]
        evo_pool.extend(gen_res)
        archive.extend(gen_res)

        cur_front = pareto_front(archive)
        cur_hv = compute_hv_and_rankings(cur_front)
        cur_sorted = sorted(cur_front, key=lambda x: -x["topsis"])
        gen_history.append({
            "stage": gen_tag,
            "evaluated": len(gen_res),
            "front_size": len(cur_front),
            "hv": round(cur_hv, 5),
            "best_f1": round(max(c["f1_bridge"] for c in cur_front), 4),
            "best_topsis_name": cur_sorted[0]["name"],
        })

        # Select top evolutionary elites for next generation
        evo_elites = sorted([c for c in cur_front if "genome" in c], key=lambda x: (-x["topsis"], -x["f1_bridge"]))
        if len(evo_elites) < 4:
            evo_elites = sorted(evo_pool, key=lambda x: -x["f1_bridge"])[:8]
        else:
            evo_elites = evo_elites[:10]

        next_genomes = []
        for _ in range(24):
            p1, p2 = rng.choice(len(evo_elites), size=2, replace=True)
            g1 = (
                np.array(evo_elites[p1]["genome"]["weights"]),
                evo_elites[p1]["genome"]["abs_th"],
                evo_elites[p1]["genome"]["ratio_th"],
                evo_elites[p1]["genome"]["max_k"],
                evo_elites[p1]["genome"]["use_1hop_gate"],
            )
            g2 = (
                np.array(evo_elites[p2]["genome"]["weights"]),
                evo_elites[p2]["genome"]["abs_th"],
                evo_elites[p2]["genome"]["ratio_th"],
                evo_elites[p2]["genome"]["max_k"],
                evo_elites[p2]["genome"]["use_1hop_gate"],
            )
            next_genomes.append(crossover_mutate(g1, g2, mut_scale=mut_s))
        gen_genomes = next_genomes

    # Final Pareto Front across Phase 1 + Phase 2
    final_front = pareto_front(archive)
    final_hv = compute_hv_and_rankings(final_front)
    final_by_topsis = sorted(final_front, key=lambda x: -x["topsis"])
    final_by_cheb = sorted(final_front, key=lambda x: x["cheb"])
    final_by_f1 = sorted(final_front, key=lambda x: -x["f1_bridge"])

    print("\n=== SEQUENTIAL EVOLUTION PROGRESSION (Hypervolume & Best F1) ===")
    for h in gen_history:
        print(f"  {h['stage']:16s} | Front={h['front_size']:3d} | HV={h['hv']:.5f} | best_F1={h['best_f1']:.4f} | top_TOPSIS={h['best_topsis_name']}")

    print(f"\n=== FINAL 6-OBJ PARETO FRONT ({len(final_front)} solutions) — TOP 10 BY TOPSIS ===")
    for rank, c in enumerate(final_by_topsis[:10], 1):
        print(
            f"  #{rank:2d} {c['name']:32s} | M1_rec={c['m1_bridge_recall']:.3f}({c['bridge_hit']:2d}/{c['bridge_total']}) "
            f"M2_prc={c['m2_multi_prec']:.3f} (F1={c['f1_bridge']:.3f}) M3_cov={c['m3_eff_cov']:.3f} "
            f"M4_pur={c['m4_w_purity']:.3f} M5_prs={c['m5_parsimony']:.3f} M6_fair={c['m6_size_fair']:.3f} | "
            f"multi={c['multi_items']:2d}({c['extra_links']:2d}L) | TOPSIS={c['topsis']:.4f} Cheb={c['cheb']:.3f}"
        )

    best_top = final_by_topsis[0]
    best_cheb = final_by_cheb[0]
    best_f1 = final_by_f1[0]
    print("\n=== CHAMPIONS COMPARISON ===")
    for label, ch in [("TOPSIS #1", best_top), ("Chebyshev #1", best_cheb), ("Bridge F1 #1", best_f1)]:
        print(
            f"  [{label:12s}] {ch['name']} | rec={ch['m1_bridge_recall']:.3f} prc={ch['m2_multi_prec']:.3f} "
            f"F1={ch['f1_bridge']:.3f} cov={ch['m3_eff_cov']:.3f} pur={ch['m4_w_purity']:.3f} "
            f"prs={ch['m5_parsimony']:.3f} fair={ch['m6_size_fair']:.3f} | multi={ch['multi_items']} ({ch['extra_links']} links)"
        )
        if "genome" in ch:
            print(f"      genome: {dict(zip(ens_keys, ch['genome']['weights']))} | abs={ch['genome']['abs_th']} rat={ch['genome']['ratio_th']} max_k={ch['genome']['max_k']} 1hop_gate={ch['genome']['use_1hop_gate']}")

    # Inspect the 4 moved items + sample multi-linked items in TOPSIS #1
    print(f"\n=== 4 MOVED ITEMS MULTI-CONNECTION CHECK IN {best_top['name']} ===")
    id_to_i = {iid: i for i, iid in enumerate(data["ids"])}
    for iid in ["kice-2028-draft-09", "mock-2026-06-g2-04", "mock-2026-09-g2-17", "mock-2026-10-g2-07"]:
        i = id_to_i[iid]
        md = best_top["memberships"][i]
        tot = sum(md.values()) or 1.0
        fmt = [(f"C{c:02d}", round(w / tot, 3)) for c, w in sorted(md.items(), key=lambda x: -x[1])]
        print(f"  {iid:22s} | pri=C{data['primary'][i]:02d} | links={fmt}")

    # Save report & best multi-connection assignments
    def strip(c):
        return {k: v for k, v in c.items() if k != "memberships"}

    report = {
        "elapsed_sec": round(time.time() - t0, 2),
        "phase1_parallel_families": len(exp_specs),
        "phase1_configs": len(p1_valid),
        "phase2_evo_configs": len(evo_pool),
        "total_evaluated": len(archive),
        "objectives": OBJ_KEYS,
        "evolution_history": gen_history,
        "final_front_size": len(final_front),
        "top10_topsis": [strip(c) for c in final_by_topsis[:10]],
        "best_topsis": strip(best_top),
        "best_chebyshev": strip(best_cheb),
        "best_f1": strip(best_f1),
        "ensemble_keys": ens_keys,
    }
    rep_path = os.path.join(OUT_DIR, "multiconnect_moo_evo_report.json")
    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # Save best multi-connection mapping (TOPSIS #1)
    best_map = {}
    for i, iid in enumerate(data["ids"]):
        md = best_top["memberships"][i]
        tot = sum(md.values()) or 1.0
        c1 = int(data["primary"][i])
        secs = [
            {"cluster": f"C{c:02d}", "weight": round(w / tot, 4)}
            for c, w in sorted(md.items(), key=lambda x: -x[1])
            if c != c1
        ]
        best_map[iid] = {
            "primary": f"C{c1:02d}",
            "primary_weight": round(md[c1] / tot, 4),
            "secondary": secs,
        }
    best_path = os.path.join(OUT_DIR, "block_a_multiconnect_best.json")
    with open(best_path, "w", encoding="utf-8") as f:
        json.dump({"champion": strip(best_top), "items": best_map}, f, ensure_ascii=False, indent=2)

    print(f"\n[SAVED] {rep_path}")
    print(f"[SAVED] {best_path} (elapsed={time.time()-t0:.2f}s)")


if __name__ == "__main__":
    main()
