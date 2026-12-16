#!/usr/bin/env python3
"""
Stage 1: Dual-Bridge Slot-MOO + Continuous Position-Score Kernel Field
=======================================================================
Operates strictly on the 125 unpolluted full-range items:
  - KICE25 (25 items): 2028학년도_수능_예시문항_평가원 (draft_12 excluded)
  - G2 (100 items):    2026_03/06/09/10 고2 학평 4회

Zero-Contamination Guarantee:
  - unified_v4_287.db (Block A/B/C) is opened strictly Read-Only and never modified.
  - Primary clustering space is strictly (page, q_num, score).
  - Block A (DCI/domain/discipline) and Block B+C (stimulus/reasoning) are pulled
    strictly as external MOO evaluators, dual-bridge transfer benchmarks, and
    on-the-fly kernel scoring axes.
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import pdist, squareform
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    adjusted_rand_score,
    f1_score,
    normalized_mutual_info_score,
    silhouette_samples,
)
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import StratifiedKFold, cross_val_predict

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vector_toolkit.v4_search import V4SearchEngine, _l2  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

OUT_DIR = ROOT / "vector_toolkit" / "slot_eval"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PDFS: dict[str, Path] = {
    "2028학년도_수능_예시문항_평가원": ROOT / "corpus/datasets/kice2028_37/raw/2028학년도_수능_예시문항_평가원_통합과학_문제지.pdf",
    "2026_03_고2_학평(서울)": ROOT / "corpus/datasets/mocks2022_250/raw/g2_2026/2026_03_고2_학평(서울)_통합과학_문제지.pdf",
    "2026_06_고2_학평(부산)": ROOT / "corpus/datasets/mocks2022_250/raw/g2_2026/2026_06_고2_학평(부산)_통합과학_문제지.pdf",
    "2026_09_고2_학평(인천)": ROOT / "corpus/datasets/mocks2022_250/raw/g2_2026/2026_09_고2_학평(인천)_통합과학_문제지.pdf",
    "2026_10_고2_학평(경기)": ROOT / "corpus/datasets/mocks2022_250/raw/g2_2026/2026_10_고2_학평(경기)_통합과학_문제지.pdf",
}

OBJ_KEYS = [
    "O1_Sil_canon",
    "O2_Sil_cand",
    "O3_Contig_Score",
    "O4_Ext_BC_Sep",
    "O5_Ext_A_Signal",
    "O6_Dual_Transfer",
    "O7_Bal_KICE",
]

TOPSIS_WEIGHTS = {
    "O1_Sil_canon": 0.14,
    "O2_Sil_cand": 0.10,
    "O3_Contig_Score": 0.18,
    "O4_Ext_BC_Sep": 0.15,
    "O5_Ext_A_Signal": 0.13,
    "O6_Dual_Transfer": 0.18,
    "O7_Bal_KICE": 0.12,
}


def extract_page_map() -> dict[tuple[str, int], int]:
    page_map: dict[tuple[str, int], int] = {}
    for exam_id, pdf_path in PDFS.items():
        doc = pymupdf.open(str(pdf_path))
        for pno in range(len(doc)):
            for b in doc[pno].get_text("blocks"):
                m = re.match(r"^(\d{1,2})\.\s", b[4].strip())
                if m:
                    qn = int(m.group(1))
                    if 1 <= qn <= 25:
                        page_map[(exam_id, qn)] = pno + 1
        doc.close()
    assert len(page_map) == 125, f"Expected 125 page mappings, got {len(page_map)}"
    return page_map


def gini_coeff(counts: list[int] | np.ndarray) -> float:
    arr = np.sort(np.asarray(counts, dtype=np.float64))
    n = len(arr)
    if n == 0 or arr.sum() == 0:
        return 0.0
    idx = np.arange(1, n + 1)
    return float((2.0 * np.sum(idx * arr)) / (n * np.sum(arr)) - (n + 1.0) / n)


def reindex_by_position(labels: np.ndarray, scores: np.ndarray, q_nums: np.ndarray) -> np.ndarray:
    """Deterministic reindexing ordered by (mean_score, mean_q_num) ascending."""
    uniq = sorted(set(int(x) for x in labels))
    order = sorted(
        uniq,
        key=lambda c: (float(scores[labels == c].mean()), float(q_nums[labels == c].mean())),
    )
    mapping = {old: new for new, old in enumerate(order)}
    return np.array([mapping[int(x)] for x in labels], dtype=int)


def build_pos_matrix(q_norm: np.ndarray, p_norm: np.ndarray, s_norm: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    wq = float(cfg["w_q"])
    wp = float(cfg["w_p"])
    ws = float(cfg["w_s"])
    tot = max(wq + wp + ws, 1e-12)
    wq, wp, ws = wq / tot, wp / tot, ws / tot
    return np.column_stack([q_norm * math.sqrt(wq), p_norm * math.sqrt(wp), s_norm * math.sqrt(ws)])


# ---------------------------------------------------------------------------
# Clustering Algorithm Families (strictly in (page, q_num, score) space)
# ---------------------------------------------------------------------------
def _dp_1d_partition(vals: np.ndarray, k: int, min_size: int = 5) -> np.ndarray:
    """Exact optimal 1D contiguous K-means (variance minimization) via DP."""
    n = len(vals)
    order = np.argsort(vals, kind="mergesort")
    sv = vals[order]
    if k <= 1:
        return np.zeros(n, dtype=int)
    # Prefix sums for O(1) segment SSE
    ps = np.concatenate([[0.0], np.cumsum(sv)])
    ps2 = np.concatenate([[0.0], np.cumsum(sv * sv)])

    def seg_cost(l: int, r: int) -> float:
        cnt = r - l
        s = ps[r] - ps[l]
        s2 = ps2[r] - ps2[l]
        return float(max(0.0, s2 - (s * s) / cnt))

    INF = 1e18
    dp = np.full((k + 1, n + 1), INF, dtype=np.float64)
    parent = np.full((k + 1, n + 1), -1, dtype=int)
    dp[0, 0] = 0.0
    for c in range(1, k + 1):
        for r in range(c * min_size, n - (k - c) * min_size + 1):
            for l in range((c - 1) * min_size, r - min_size + 1):
                if dp[c - 1, l] >= INF:
                    continue
                # Avoid splitting identical values across adjacent clusters if possible
                tie_pen = 0.05 if (l > 0 and abs(sv[l] - sv[l - 1]) < 1e-9) else 0.0
                cost = dp[c - 1, l] + seg_cost(l, r) + tie_pen
                if cost < dp[c, r]:
                    dp[c, r] = cost
                    parent[c, r] = l

    if dp[k, n] >= INF:
        # Fallback quantile split
        out = np.zeros(n, dtype=int)
        for idx_i, orig_i in enumerate(order):
            out[orig_i] = min(k - 1, int(idx_i * k / n))
        return out

    cuts = []
    cur = n
    for c in range(k, 0, -1):
        prev = int(parent[c, cur])
        cuts.append((prev, cur))
        cur = prev
    cuts.reverse()
    out = np.zeros(n, dtype=int)
    for cid, (l, r) in enumerate(cuts):
        out[order[l:r]] = cid
    return out


def cluster_score_lane_dp(
    q_norm: np.ndarray,
    p_norm: np.ndarray,
    scores: np.ndarray,
    cfg: dict[str, Any],
) -> np.ndarray:
    """Contiguous 1D position partitioning inside each score lane (1.5 / 2.0 / 2.5)."""
    wq = float(cfg["w_q"])
    wp = float(cfg["w_p"])
    tot = max(wq + wp, 1e-12)
    pos_1d = (wq / tot) * q_norm + (wp / tot) * p_norm

    lane_ks = cfg.get("lane_ks")
    if lane_ks is None:
        K = int(cfg["K"])
        # Default lane allocations for K=6..9
        defaults = {
            6: (2, 2, 2),
            7: (2, 3, 2),
            8: (2, 3, 3),
            9: (3, 3, 3),
        }
        lane_ks = defaults.get(K, (2, 3, 2))

    labels = np.zeros(len(scores), dtype=int)
    offset = 0
    for sc_val, lk in zip((1.5, 2.0, 2.5), lane_ks):
        idx = np.where(np.isclose(scores, sc_val))[0]
        sub_lbl = _dp_1d_partition(pos_1d[idx], int(lk), min_size=5)
        labels[idx] = sub_lbl + offset
        offset += int(lk)
    return reindex_by_position(labels, scores, q_norm)


def cluster_score_lane_cuts(
    q_norm: np.ndarray,
    p_norm: np.ndarray,
    scores: np.ndarray,
    cfg: dict[str, Any],
) -> np.ndarray:
    """Evolutionary custom cutpoints inside each score lane."""
    wq = float(cfg["w_q"])
    wp = float(cfg["w_p"])
    tot = max(wq + wp, 1e-12)
    pos_1d = (wq / tot) * q_norm + (wp / tot) * p_norm
    cuts_by_lane = cfg["cuts"]  # dict {"1.5": [c1,...], "2.0": [...], "2.5": [...]}

    labels = np.zeros(len(scores), dtype=int)
    offset = 0
    for sc_key, sc_val in (("1.5", 1.5), ("2.0", 2.0), ("2.5", 2.5)):
        idx = np.where(np.isclose(scores, sc_val))[0]
        cuts = sorted(float(c) for c in cuts_by_lane.get(sc_key, []))
        sub_lbl = np.digitize(pos_1d[idx], cuts)
        labels[idx] = sub_lbl + offset
        offset += len(cuts) + 1
    return reindex_by_position(labels, scores, q_norm)


def cluster_kmeans(X: np.ndarray, k: int, scores: np.ndarray, q_norm: np.ndarray, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = len(X)
    best_lbl = None
    best_sse = 1e18
    for _ in range(15):
        centers = [X[int(rng.integers(0, n))]]
        for _c in range(1, k):
            C = np.vstack(centers)
            d2 = ((X[:, None, :] - C[None, :, :]) ** 2).sum(axis=2).min(axis=1)
            s = d2.sum()
            nxt = int(rng.integers(0, n)) if s <= 1e-12 else int(rng.choice(n, p=d2 / s))
            centers.append(X[nxt])
        C = np.vstack(centers)
        lbl = np.zeros(n, dtype=int)
        for _it in range(40):
            d2 = ((X[:, None, :] - C[None, :, :]) ** 2).sum(axis=2)
            new_lbl = np.argmin(d2, axis=1)
            if np.array_equal(new_lbl, lbl):
                break
            lbl = new_lbl
            for c in range(k):
                m = X[lbl == c]
                if len(m) > 0:
                    C[c] = m.mean(axis=0)
        sse = float(((X - C[lbl]) ** 2).sum())
        if sse < best_sse:
            best_sse = sse
            best_lbl = lbl.copy()
    return reindex_by_position(best_lbl, scores, q_norm)


def cluster_pam(X: np.ndarray, k: int, scores: np.ndarray, q_norm: np.ndarray, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    D = squareform(pdist(X, metric="euclidean"))
    n = len(X)
    best_lbl = None
    best_cost = 1e18
    for _ in range(10):
        meds = [int(rng.integers(0, n))]
        for _c in range(1, k):
            d2 = D[:, meds].min(axis=1) ** 2
            s = d2.sum()
            nxt = int(rng.integers(0, n)) if s <= 1e-12 else int(rng.choice(n, p=d2 / s))
            meds.append(nxt)
        meds = np.array(meds, dtype=int)
        for _it in range(25):
            lbl = np.argmin(D[:, meds], axis=1)
            new_meds = meds.copy()
            for c in range(k):
                mem = np.where(lbl == c)[0]
                if len(mem) > 0:
                    new_meds[c] = mem[int(np.argmin(D[np.ix_(mem, mem)].sum(axis=1)))]
            if np.array_equal(new_meds, meds):
                break
            meds = new_meds
        lbl = np.argmin(D[:, meds], axis=1)
        cost = float(D[np.arange(n), meds[lbl]].sum())
        if cost < best_cost:
            best_cost = cost
            best_lbl = lbl.copy()
    return reindex_by_position(best_lbl, scores, q_norm)


def cluster_dispatch(
    X: np.ndarray,
    q_norm: np.ndarray,
    p_norm: np.ndarray,
    scores: np.ndarray,
    cfg: dict[str, Any],
    seed: int = 42,
) -> np.ndarray:
    method = cfg["method"]
    K = int(cfg["K"])
    if method == "score_lane_dp":
        return cluster_score_lane_dp(q_norm, p_norm, scores, cfg)
    if method == "score_lane_cuts":
        return cluster_score_lane_cuts(q_norm, p_norm, scores, cfg)
    if method == "ward":
        Z = linkage(X, method="ward")
        lbl = fcluster(Z, t=K, criterion="maxclust") - 1
        return reindex_by_position(lbl, scores, q_norm)
    if method == "kmeans":
        return cluster_kmeans(X, K, scores, q_norm, seed=seed)
    if method == "pam":
        return cluster_pam(X, K, scores, q_norm, seed=seed)
    if method == "gmm":
        gm = GaussianMixture(n_components=K, covariance_type="diag", n_init=5, random_state=seed)
        lbl = gm.fit_predict(X)
        return reindex_by_position(lbl, scores, q_norm)
    raise ValueError(f"Unknown method: {method}")


# ---------------------------------------------------------------------------
# 7-Objective Evaluation (Dual-Space + External Block A & Block BC)
# ---------------------------------------------------------------------------
def compute_pos_contiguity(labels: np.ndarray, scores: np.ndarray, q_nums: np.ndarray, pages: np.ndarray) -> float:
    """Measures score purity + monotonic non-overlapping (page, q_num) interval quality."""
    n = len(labels)
    # 1) Score purity
    sc_pur = sum(Counter(scores[labels == c]).most_common(1)[0][1] for c in set(labels.tolist())) / n
    # 2) Within each score, check pair inversion rate across clusters ordered by mean q_num
    pos = pages * 100.0 + q_nums
    inversions = 0
    total_pairs = 0
    for sc_val in (1.5, 2.0, 2.5):
        idx = np.where(np.isclose(scores, sc_val))[0]
        c_vals = sorted(set(labels[idx].tolist()), key=lambda c: float(pos[idx][labels[idx] == c].mean()))
        rank_map = {c: r for r, c in enumerate(c_vals)}
        for a in range(len(idx)):
            for b in range(a + 1, len(idx)):
                ia, ib = idx[a], idx[b]
                if labels[ia] == labels[ib]:
                    continue
                total_pairs += 1
                ra, rb = rank_map[int(labels[ia])], rank_map[int(labels[ib])]
                if (pos[ia] < pos[ib] and ra > rb) or (pos[ia] > pos[ib] and ra < rb):
                    inversions += 1
    contig = 1.0 - (inversions / max(total_pairs, 1))
    return 0.5 * sc_pur + 0.5 * contig


def evaluate_candidate(
    name: str,
    phase: str,
    family: str,
    cfg: dict[str, Any],
    X_cand: np.ndarray,
    labels: np.ndarray,
    data: dict[str, Any],
) -> dict[str, Any]:
    N = data["N"]
    K = len(set(labels.tolist()))
    sizes = Counter(labels.tolist())

    # O1 & O2: Dual-space Silhouette (shifted to [0, 1] via (s+1)/2 for clean TOPSIS)
    sil_canon_raw = float(silhouette_samples(data["X_canon"], labels).mean())
    sil_cand_raw = float(silhouette_samples(X_cand, labels).mean())
    o1 = 0.5 * (sil_canon_raw + 1.0)
    o2 = 0.5 * (sil_cand_raw + 1.0)

    # O3: Score Purity + Monotonic Position Contiguity
    o3 = compute_pos_contiguity(labels, data["scores"], data["q_nums"], data["pages"])

    # O4: External Block B+C Separation (Within - Between cosine)
    iu = data["iu"]
    same = (labels[:, None] == labels[None, :])[iu]
    c_delta = float(data["sim_C"][iu][same].mean() - data["sim_C"][iu][~same].mean())
    b_delta = float(data["sim_B"][iu][same].mean() - data["sim_B"][iu][~same].mean())
    bc_sep_raw = 0.75 * c_delta + 0.25 * b_delta
    o4 = float(np.clip(bc_sep_raw / 0.15, 0.0, 1.0))

    # O5: External Block A Signal (DCI/Domain slot preference WITHOUT single-DCI monopoly)
    nmi_dci = float(normalized_mutual_info_score(data["dci_labels"], labels))
    nmi_dom = float(normalized_mutual_info_score(data["dom_labels"], labels))
    # Guard against any slot being >50% dominated by a single DCI
    max_dci_share = max(
        Counter(data["dci_labels"][i] for i in np.where(labels == c)[0]).most_common(1)[0][1] / sizes[c]
        for c in sizes
    )
    diversity_guard = float(np.clip(1.0 - max(0.0, max_dci_share - 0.35) / 0.65, 0.0, 1.0))
    o5 = float(0.65 * np.clip((0.65 * nmi_dci + 0.35 * nmi_dom) / 0.40, 0.0, 1.0) + 0.35 * diversity_guard)

    # O6: Dual-Bridge Transfer (Block A_compact + Block B+C -> Slot)
    # 5-fold CV Top-1/Top-2 + G2->KICE25 Top-1/Top-2
    X_dual = data["X_dual"]
    is_kice = data["is_kice"]
    clf = LogisticRegression(max_iter=600, C=0.8)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    probs_cv = cross_val_predict(clf, X_dual, labels, cv=cv, method="predict_proba")
    classes_all = np.arange(K)
    top1_cv = float((np.argmax(probs_cv, axis=1) == labels).mean())
    top2_cv = float(np.mean([labels[i] in np.argsort(-probs_cv[i])[:2] for i in range(N)]))

    g2_mask = ~is_kice
    if len(set(labels[g2_mask].tolist())) == K:
        clf.fit(X_dual[g2_mask], labels[g2_mask])
        probs_k = clf.predict_proba(X_dual[is_kice])
        k_true = labels[is_kice]
        top1_kice = float((clf.classes_[np.argmax(probs_k, axis=1)] == k_true).mean())
        top2_kice = float(
            np.mean([k_true[i] in clf.classes_[np.argsort(-probs_k[i])[:2]] for i in range(len(k_true))])
        )
    else:
        top1_kice, top2_kice = 0.0, 0.0

    # Baseline-adjusted lift so larger K isn't unfairly penalized vs smaller K
    cv_blend = 0.55 * top1_cv + 0.45 * top2_cv
    kice_blend = 0.55 * top1_kice + 0.45 * top2_kice
    o6 = float(0.50 * cv_blend + 0.50 * kice_blend)

    # O7: Size Fairness + KICE25 Coverage
    fair = 1.0 - gini_coeff(list(sizes.values()))
    kice_cnts = Counter(labels[is_kice].tolist())
    kice_cov = sum(1 for c in sizes if kice_cnts[c] >= 1) / K
    kice_ge2 = sum(1 for c in sizes if kice_cnts[c] >= 2) / K
    o7 = float(0.50 * fair + 0.30 * kice_cov + 0.20 * kice_ge2)

    return {
        "name": name,
        "phase": phase,
        "family": family,
        "K": K,
        "min_size": min(sizes.values()),
        "max_size": max(sizes.values()),
        "cfg": cfg,
        "labels": labels,
        "metrics": {
            "O1_Sil_canon": o1,
            "O2_Sil_cand": o2,
            "O3_Contig_Score": o3,
            "O4_Ext_BC_Sep": o4,
            "O5_Ext_A_Signal": o5,
            "O6_Dual_Transfer": o6,
            "O7_Bal_KICE": o7,
        },
        "raw": {
            "sil_canon": sil_canon_raw,
            "sil_cand": sil_cand_raw,
            "c_delta": c_delta,
            "b_delta": b_delta,
            "nmi_dci": nmi_dci,
            "nmi_dom": nmi_dom,
            "nmi_sp": float(normalized_mutual_info_score(data["sp_labels"], labels)),
            "top1_cv": top1_cv,
            "top2_cv": top2_cv,
            "top1_kice": top1_kice,
            "top2_kice": top2_kice,
            "fair": fair,
            "kice_cov": kice_cov,
        },
    }


def pareto_front(cands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mat = np.array([[c["metrics"][k] for k in OBJ_KEYS] for c in cands], dtype=np.float64)
    n = len(cands)
    keep = np.ones(n, dtype=bool)
    for i in range(n):
        if not keep[i]:
            continue
        dom = np.all(mat >= mat[i] - 1e-12, axis=1) & np.any(mat > mat[i] + 1e-12, axis=1)
        dom[i] = False
        if np.any(dom):
            keep[i] = False
    return [cands[i] for i in range(n) if keep[i]]


def score_moo_rankings(front: list[dict[str, Any]]) -> None:
    if not front:
        return
    mat = np.array([[c["metrics"][k] for k in OBJ_KEYS] for c in front], dtype=np.float64)
    lo = mat.min(axis=0)
    hi = mat.max(axis=0)
    span = np.where(hi - lo < 1e-12, 1.0, hi - lo)
    norm = (mat - lo) / span
    w = np.array([TOPSIS_WEIGHTS[k] for k in OBJ_KEYS], dtype=np.float64)
    wn = norm * w
    d_pos = np.linalg.norm(wn - w, axis=1)
    d_neg = np.linalg.norm(wn - 0.0, axis=1)
    topsis = d_neg / np.maximum(d_pos + d_neg, 1e-12)
    cheb = np.max((1.0 - norm) * (w / w.max()), axis=1)

    # Approximate Exclusive Hypervolume contribution via Monte Carlo
    rng = np.random.default_rng(20261215)
    samples = rng.uniform(0.0, 1.0, size=(12000, len(OBJ_KEYS)))
    # dom_mask[s, i] = True if candidate i dominates sample s
    dom_counts = np.zeros(len(samples), dtype=int)
    dom_owner = np.full(len(samples), -1, dtype=int)
    for i in range(len(front)):
        d = np.all(norm[i] >= samples, axis=1)
        dom_counts += d.astype(int)
        dom_owner[d & (dom_counts == 1)] = i
    excl_hv = np.array([float(np.mean((dom_counts == 1) & (dom_owner == i))) for i in range(len(front))])

    for i, c in enumerate(front):
        c["topsis"] = float(topsis[i])
        c["cheb_regret"] = float(cheb[i])
        c["hv_contrib"] = float(excl_hv[i])


# ---------------------------------------------------------------------------
# Part 2: Continuous Position-Score Kernel Field LOEO Optimization
# ---------------------------------------------------------------------------
def evaluate_kernel_field(
    items: list[Any],
    q_norm: np.ndarray,
    p_norm: np.ndarray,
    s_norm: np.ndarray,
    A_mat: np.ndarray,
    BC_mat: np.ndarray,
    sigma_q: float,
    sigma_p: float,
    sigma_s: float,
    alpha_a: float,
) -> dict[str, float]:
    """5-Exam Leave-One-Exam-Out retrieval benchmark for (target_q, target_page, target_score)."""
    exams = sorted(set(it.exam_id for it in items))
    ex_arr = np.array([it.exam_id for it in items])
    q_raw = np.array([it.q_num for it in items], dtype=float)
    s_raw = np.array([it.score for it in items], dtype=float)

    top3_all, top5_all, mrr_all, qerr_all, sc_match_all = [], [], [], [], []
    top3_kice, top5_kice, mrr_kice, qerr_kice = [], [], [], []

    for ex in exams:
        test_idx = np.where(ex_arr == ex)[0]
        train_idx = np.where(ex_arr != ex)[0]
        is_k = ex.startswith("2028")

        A_test = A_mat[test_idx]
        BC_test = BC_mat[test_idx]
        A_tr = A_mat[train_idx]
        BC_tr = BC_mat[train_idx]

        for local_i, global_i in enumerate(test_idx):
            dq = (q_norm[train_idx] - q_norm[global_i]) / max(sigma_q, 1e-4)
            dp = (p_norm[train_idx] - p_norm[global_i]) / max(sigma_p, 1e-4)
            ds = (s_norm[train_idx] - s_norm[global_i]) / max(sigma_s, 1e-4)
            w = np.exp(-0.5 * (dq * dq + dp * dp + ds * ds))
            w_sum = w.sum()
            if w_sum <= 1e-12:
                w = np.ones_like(w) / len(w)
            else:
                w = w / w_sum

            t_a = _l2((w[:, None] * A_tr).sum(axis=0))
            t_bc = _l2((w[:, None] * BC_tr).sum(axis=0))

            sim_a = A_test @ t_a
            sim_bc = BC_test @ t_bc
            dual = alpha_a * sim_a + (1.0 - alpha_a) * sim_bc

            order = np.argsort(-dual)
            rank = int(np.where(order == local_i)[0][0]) + 1
            best_global = test_idx[order[0]]
            top3_q_err = float(np.mean(np.abs(q_raw[test_idx[order[:3]]] - q_raw[global_i])))
            top3_sc_hit = float(np.mean(np.isclose(s_raw[test_idx[order[:3]]], s_raw[global_i])))

            top3_all.append(1.0 if rank <= 3 else 0.0)
            top5_all.append(1.0 if rank <= 5 else 0.0)
            mrr_all.append(1.0 / rank)
            qerr_all.append(top3_q_err)
            sc_match_all.append(top3_sc_hit)
            if is_k:
                top3_kice.append(1.0 if rank <= 3 else 0.0)
                top5_kice.append(1.0 if rank <= 5 else 0.0)
                mrr_kice.append(1.0 / rank)
                qerr_kice.append(top3_q_err)

    return {
        "loeo_top3": float(np.mean(top3_all)),
        "loeo_top5": float(np.mean(top5_all)),
        "loeo_mrr": float(np.mean(mrr_all)),
        "loeo_top3_qerr": float(np.mean(qerr_all)),
        "loeo_top3_sc_hit": float(np.mean(sc_match_all)),
        "kice_top3": float(np.mean(top3_kice)),
        "kice_top5": float(np.mean(top5_kice)),
        "kice_mrr": float(np.mean(mrr_kice)),
        "kice_top3_qerr": float(np.mean(qerr_kice)),
    }


def main() -> None:
    t0 = time.time()
    engine = V4SearchEngine()
    page_map = extract_page_map()

    items = [it for it in engine.items.values() if (it.exam_id, it.q_num) in page_map]
    items.sort(key=lambda x: (x.exam_id, x.q_num))
    N = len(items)
    assert N == 125

    q_nums = np.array([it.q_num for it in items], dtype=float)
    pages = np.array([page_map[(it.exam_id, it.q_num)] for it in items], dtype=float)
    scores = np.array([it.score for it in items], dtype=float)
    q_norm = (q_nums - 1.0) / 24.0
    p_norm = (pages - 1.0) / 5.0
    s_norm = (scores - 1.5) / 1.0
    is_kice = np.array([it.exam_id.startswith("2028") for it in items], dtype=bool)

    X_canon = build_pos_matrix(q_norm, p_norm, s_norm, {"w_q": 0.25, "w_p": 0.25, "w_s": 0.50})

    # External Block A / B / C representations (read-only)
    A_full = np.vstack([_l2(it.block_a) for it in items])
    B_mat = np.vstack([_l2(it.block_b) for it in items])
    C_mat = np.vstack([_l2(it.block_c) for it in items])

    dci_vocab = sorted(set(it.dci_primary for it in items))
    dci_idx = {d: i for i, d in enumerate(dci_vocab)}
    A_dci = np.zeros((N, len(dci_vocab)), dtype=np.float64)
    A_dom = np.zeros((N, 6), dtype=np.float64)
    A_disc = np.zeros((N, 5), dtype=np.float64)
    for i, it in enumerate(items):
        A_dci[i, dci_idx[it.dci_primary]] = 1.0
        if it.domain_num and 1 <= it.domain_num <= 6:
            A_dom[i, it.domain_num - 1] = 1.0
        A_disc[i] = it.block_a[815:820]

    # Compact Block A (DCI + Domain + Discipline) + Block B + Block C + complexity scalars
    A_compact = np.vstack([_l2(np.concatenate([A_dci[i] * 1.2, A_dom[i] * 0.7, A_disc[i] * 0.7])) for i in range(N)])
    BC_compact = np.vstack([_l2(np.concatenate([B_mat[i] * math.sqrt(0.30), C_mat[i] * math.sqrt(0.70)])) for i in range(N)])
    extra_c = np.array([[it.hops / 3.0, it.hidden_masking, float(it.cross_panel_link)] for it in items])
    X_dual = np.hstack([A_compact * math.sqrt(0.40), B_mat * math.sqrt(0.20), C_mat * math.sqrt(0.40), extra_c * 0.5])

    data = {
        "N": N,
        "items": items,
        "q_nums": q_nums,
        "pages": pages,
        "scores": scores,
        "X_canon": X_canon,
        "sim_B": B_mat @ B_mat.T,
        "sim_C": C_mat @ C_mat.T,
        "iu": np.triu_indices(N, k=1),
        "dci_labels": [it.dci_primary for it in items],
        "dom_labels": [it.domain_num for it in items],
        "sp_labels": [it.sp_primary for it in items],
        "X_dual": X_dual,
        "is_kice": is_kice,
    }

    candidates: list[dict[str, Any]] = []
    seen: set[tuple[int, ...]] = set()
    rejected = 0

    def try_add(name: str, phase: str, family: str, cfg: dict[str, Any], labels: np.ndarray, force: bool = False) -> dict[str, Any] | None:
        nonlocal rejected
        lbl = reindex_by_position(labels, scores, q_nums)
        cnts = Counter(lbl.tolist())
        k_eff = len(cnts)
        if not force:
            if not (6 <= k_eff <= 9) or min(cnts.values()) < 5 or max(cnts.values()) > 35:
                rejected += 1
                return None
        sig = tuple(lbl.tolist())
        if sig in seen:
            return None
        seen.add(sig)
        Xc = build_pos_matrix(q_norm, p_norm, s_norm, cfg)
        rec = evaluate_candidate(name, phase, family, cfg, Xc, lbl, data)
        candidates.append(rec)
        return rec

    # =========================================================================
    # PHASE A: PARALLEL BENCHMARK (Rules + 5 Families + Family-Balanced Consensus)
    # =========================================================================
    print("=== PART 1 / PHASE A: PARALLEL BENCHMARK ===")

    # A0: Domain Rule Baselines
    def make_rule_7slot() -> np.ndarray:
        out = []
        for i in range(N):
            p, s = pages[i], scores[i]
            if s == 1.5:
                out.append(0 if p <= 2 else 1)
            elif s == 2.0:
                out.append(2 if p <= 2 else (3 if p <= 4 else 4))
            else:
                out.append(5 if p <= 4 else 6)
        return np.array(out, dtype=int)

    def make_rule_zone3_k8() -> np.ndarray:
        out = []
        for i in range(N):
            p, s = pages[i], scores[i]
            z = 0 if p <= 2 else (1 if p <= 4 else 2)
            si = 0 if s == 1.5 else (1 if s == 2.0 else 2)
            if z == 2 and si == 0:
                z = 1
            out.append(z * 3 + si)
        return np.array(out, dtype=int)

    def make_rule_p1p6_k8() -> np.ndarray:
        out = []
        for i in range(N):
            p, s = pages[i], scores[i]
            if s == 1.5:
                out.append(0 if p == 1 else 1)
            elif s == 2.0:
                out.append(2 if p <= 2 else (3 if p <= 4 else 4))
            else:
                out.append(5 if p <= 4 else (6 if p == 5 else 7))
        return np.array(out, dtype=int)

    base_w = {"w_q": 0.25, "w_p": 0.25, "w_s": 0.50}
    try_add("R01_Rule_7Slot_Merged25", "PhaseA_Parallel", "Rule", dict(base_w, K=7, method="rule"), make_rule_7slot(), force=True)
    try_add("R02_Rule_Zone3xScore_K8", "PhaseA_Parallel", "Rule", dict(base_w, K=8, method="rule"), make_rule_zone3_k8(), force=True)
    try_add("R03_Rule_P1P6Anchor_K8", "PhaseA_Parallel", "Rule", dict(base_w, K=8, method="rule"), make_rule_p1p6_k8(), force=True)

    # A1: Score-Lane 1D DP across all valid (k15, k20, k25) lane splits + weight regimes
    regimes = [
        ("Bal",     {"w_q": 0.25, "w_p": 0.25, "w_s": 0.50}),
        ("PageHi",  {"w_q": 0.15, "w_p": 0.35, "w_s": 0.50}),
        ("QNumHi",  {"w_q": 0.35, "w_p": 0.15, "w_s": 0.50}),
        ("ScoreHi", {"w_q": 0.15, "w_p": 0.15, "w_s": 0.70}),
    ]
    lane_combos = [
        (2, 2, 2), (2, 3, 2), (3, 2, 2), (2, 2, 3),
        (2, 3, 3), (3, 3, 2), (3, 2, 3), (3, 3, 3),
    ]
    for rname, rcfg in regimes:
        for lks in lane_combos:
            K = sum(lks)
            c = dict(rcfg, K=K, method="score_lane_dp", lane_ks=lks)
            lbl = cluster_score_lane_dp(q_norm, p_norm, scores, c)
            try_add(f"P01_LaneDP_{rname}_{lks[0]}{lks[1]}{lks[2]}", "PhaseA_Parallel", "score_lane_dp", c, lbl)

    # A2: 4 General Clustering Families across regimes & K=6..9
    for rname, rcfg in regimes:
        Xr = build_pos_matrix(q_norm, p_norm, s_norm, rcfg)
        for m in ("ward", "kmeans", "pam", "gmm"):
            for K in (6, 7, 8, 9):
                c = dict(rcfg, K=K, method=m)
                lbl = cluster_dispatch(Xr, q_norm, p_norm, scores, c, seed=42 + K)
                try_add(f"P02_{m}_{rname}_K{K}", "PhaseA_Parallel", m, c, lbl)

    # A3: Family-Balanced Pareto Consensus from Phase A front
    pa_front = pareto_front(candidates)
    fam_cnts = Counter(c["family"] for c in pa_front)
    P_bal = np.zeros((N, N), dtype=np.float64)
    tot_w = 0.0
    for c in pa_front:
        w = 1.0 / fam_cnts[c["family"]]
        lbl = c["labels"]
        P_bal += w * (lbl[:, None] == lbl[None, :]).astype(np.float64)
        tot_w += w
    P_bal /= max(tot_w, 1e-12)
    D_bal = np.clip(1.0 - P_bal, 0.0, 1.0)
    np.fill_diagonal(D_bal, 0.0)
    Z_cons = linkage(squareform(D_bal), method="ward")
    for K in (6, 7, 8, 9):
        lbl = fcluster(Z_cons, t=K, criterion="maxclust") - 1
        try_add(f"P03_BalCons_Ward_K{K}", "PhaseA_Parallel", "BalConsensus", dict(base_w, K=K, method="consensus"), lbl)

    pa_front = pareto_front(candidates)
    score_moo_rankings(pa_front)
    print(f"  Phase A valid unique partitions: {len(candidates)} (rejected={rejected}), Pareto front={len(pa_front)}")

    # =========================================================================
    # PHASE B: SEQUENTIAL EVOLUTIONARY MOO (4 Gens x 16 Offspring = 64 Evals)
    # =========================================================================
    print("\n=== PART 1 / PHASE B: SEQUENTIAL EVOLUTIONARY MOO ===")
    rng = np.random.default_rng(20261215)
    sigmas = [0.22, 0.14, 0.08, 0.04]
    n_offspring = 16
    EVO_METHODS = ["score_lane_dp", "score_lane_cuts", "ward", "kmeans", "pam"]

    def get_elites(pool: list[dict[str, Any]], top_n: int = 6) -> list[dict[str, Any]]:
        fr = pareto_front(pool)
        score_moo_rankings(fr)
        fr.sort(key=lambda c: -(0.6 * c["topsis"] + 0.4 * (1.0 - c["cheb_regret"])))
        return fr[:top_n]

    def extract_lane_cuts(lbl: np.ndarray, wq: float, wp: float) -> dict[str, list[float]]:
        tot = max(wq + wp, 1e-12)
        pos_1d = (wq / tot) * q_norm + (wp / tot) * p_norm
        out: dict[str, list[float]] = {}
        for sk, sv in (("1.5", 1.5), ("2.0", 2.0), ("2.5", 2.5)):
            idx = np.where(np.isclose(scores, sv))[0]
            cs = sorted(set(lbl[idx].tolist()), key=lambda c: float(pos_1d[idx][lbl[idx] == c].mean()))
            cuts = []
            for a, b in zip(cs[:-1], cs[1:]):
                m_a = float(pos_1d[idx][lbl[idx] == a].max())
                m_b = float(pos_1d[idx][lbl[idx] == b].min())
                cuts.append(round(0.5 * (m_a + m_b), 4))
            out[sk] = cuts
        return out

    gen_logs = []
    for gen_idx, sigma in enumerate(sigmas, start=1):
        elites = get_elites(candidates, top_n=6)
        added = 0
        off_id = 0
        attempts = 0
        while off_id < n_offspring and attempts < n_offspring * 5:
            attempts += 1
            e1 = elites[int(rng.integers(0, len(elites)))]
            e2 = elites[int(rng.integers(0, len(elites)))]
            p1, p2 = e1["cfg"], e2["cfg"]

            wq = float(np.clip(0.5 * (p1["w_q"] + p2["w_q"]) + rng.normal(0, sigma * 0.40), 0.05, 0.55))
            wp = float(np.clip(0.5 * (p1["w_p"] + p2["w_p"]) + rng.normal(0, sigma * 0.40), 0.05, 0.55))
            ws = float(np.clip(0.5 * (p1["w_s"] + p2["w_s"]) + rng.normal(0, sigma * 0.40), 0.30, 0.80))
            s_tot = wq + wp + ws
            wq, wp, ws = round(wq / s_tot, 3), round(wp / s_tot, 3), round(ws / s_tot, 3)

            m_choice = EVO_METHODS[int(rng.integers(0, len(EVO_METHODS)))] if rng.random() < 0.35 else (
                p1["method"] if p1["method"] in EVO_METHODS else "score_lane_cuts"
            )
            child: dict[str, Any] = {"w_q": wq, "w_p": wp, "w_s": ws, "method": m_choice}

            if m_choice == "score_lane_cuts":
                base_cuts = extract_lane_cuts(e1["labels"], wq, wp)
                mut_cuts: dict[str, list[float]] = {}
                for sk, clist in base_cuts.items():
                    new_c = [round(float(np.clip(c + rng.normal(0, sigma * 0.25), 0.05, 0.95)), 4) for c in clist]
                    mut_cuts[sk] = sorted(new_c)
                child["cuts"] = mut_cuts
                child["K"] = sum(len(v) + 1 for v in mut_cuts.values())
            elif m_choice == "score_lane_dp":
                lks = lane_combos[int(rng.integers(0, len(lane_combos)))]
                child["lane_ks"] = lks
                child["K"] = sum(lks)
            else:
                k_base = int(p1["K"]) if rng.random() < 0.5 else int(p2["K"])
                if rng.random() < 0.40:
                    k_base += int(rng.choice([-1, 1]))
                child["K"] = int(np.clip(k_base, 6, 9))

            Xc = build_pos_matrix(q_norm, p_norm, s_norm, child)
            lbl = cluster_dispatch(Xc, q_norm, p_norm, scores, child, seed=2000 + gen_idx * 100 + attempts)
            off_id += 1
            rec = try_add(
                f"E_G{gen_idx}_{off_id:02d}_{m_choice[:6]}_K{child['K']}",
                f"PhaseB_Gen{gen_idx}",
                f"Evo_{m_choice}",
                child,
                lbl,
            )
            if rec is not None:
                added += 1

        cur_front = pareto_front(candidates)
        score_moo_rankings(cur_front)
        gen_in = [c for c in cur_front if c["phase"] == f"PhaseB_Gen{gen_idx}"]
        best_g = max(gen_in, key=lambda c: c["topsis"]) if gen_in else None
        gen_logs.append((gen_idx, sigma, added, len(gen_in), best_g["name"] if best_g else "N/A", best_g["topsis"] if best_g else 0.0))
        print(f"  Gen {gen_idx} (sigma={sigma:.2f}): added={added:2d}, in_pareto={len(gen_in):2d}, best={gen_logs[-1][4]} (TOPSIS={gen_logs[-1][5]:.4f})")

    # Final Pareto Front & Rankings
    final_front = pareto_front(candidates)
    score_moo_rankings(final_front)
    by_topsis = sorted(final_front, key=lambda c: (-c["topsis"], c["cheb_regret"]))
    by_cheb = sorted(final_front, key=lambda c: (c["cheb_regret"], -c["topsis"]))
    by_hv = sorted(final_front, key=lambda c: (-c["hv_contrib"], -c["topsis"]))

    print(f"\n=== PART 1 FINAL PARETO (Unique valid={len(candidates)}, Pareto={len(final_front)}) ===")
    print("--- TOP 10 BY WEIGHTED TOPSIS ---")
    for r, c in enumerate(by_topsis[:10], 1):
        m, rw = c["metrics"], c["raw"]
        print(
            f"  #{r:2d} {c['name']:32s} | K={c['K']} ({c['min_size']:2d}~{c['max_size']:2d}) | "
            f"SilC={rw['sil_canon']:.3f} Ctg={m['O3_Contig_Score']:.3f} CΔ={rw['c_delta']:+.3f} "
            f"NMI_A={rw['nmi_dci']:.3f} TrCV={rw['top1_cv']:.2f}/{rw['top2_cv']:.2f} "
            f"TrK={rw['top1_kice']:.2f}/{rw['top2_kice']:.2f} Fair={rw['fair']:.2f} | "
            f"TOP={c['topsis']:.4f} Cheb={c['cheb_regret']:.3f} HV={c['hv_contrib']:.4f}"
        )

    champ = by_topsis[0]
    print(f"\n=== CHAMPION SLOT BREAKDOWN ({champ['name']}, K={champ['K']}) ===")
    print("  cfg:", champ["cfg"])
    lbl_ch = champ["labels"]
    for c_id in range(champ["K"]):
        idx = np.where(lbl_ch == c_id)[0]
        scs = Counter(scores[idx].tolist())
        pgs = Counter(int(p) for p in pages[idx])
        q_lo, q_hi = int(q_nums[idx].min()), int(q_nums[idx].max())
        k_cnt = int(is_kice[idx].sum())
        avg_hp = float(np.mean([items[i].hops for i in idx]))
        avg_mk = float(np.mean([items[i].hidden_masking for i in idx]))
        top_dci = Counter(items[i].dci_primary for i in idx).most_common(3)
        top_sp = Counter(items[i].sp_primary for i in idx).most_common(3)
        print(
            f"  SLOT_{c_id+1:02d} (n={len(idx):2d}, KICE={k_cnt}) | Q{q_lo:02d}-Q{q_hi:02d} | P={dict(sorted(pgs.items()))} | "
            f"Sc={dict(scs)} | hops={avg_hp:.2f} mask={avg_mk:.2f} | DCI={top_dci} | SP={top_sp}"
        )

    # =========================================================================
    # PHASE C: TIER 1/2/3 ANOMALY STRATIFICATION ON CHAMPION
    # =========================================================================
    print("\n=== PHASE C: TIER 1/2/3 ANOMALY STRATIFICATION (CHAMPION) ===")
    samps_canon = silhouette_samples(X_canon, lbl_ch)
    clf_full = LogisticRegression(max_iter=600, C=0.8)
    probs_oof = cross_val_predict(clf_full, X_dual, lbl_ch, cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42), method="predict_proba")
    pred_oof = np.argmax(probs_oof, axis=1)

    t1, t2, t3 = [], [], []
    boundary_qs = {5, 9, 10, 14, 18, 22}
    for i, it in enumerate(items):
        p = int(pages[i])
        q = int(q_nums[i])
        s = float(scores[i])
        slot = int(lbl_ch[i]) + 1
        pslot = int(pred_oof[i]) + 1
        pconf = float(probs_oof[i, pred_oof[i]])
        # Tier 1: Position-Score Tension (P1 2.5, P5 1.5, or negative canonical silhouette)
        if (p == 1 and s == 2.5) or (p >= 5 and s == 1.5) or samps_canon[i] < 0.0:
            t1.append((it.item_id, f"P{p}/Q{q:02d}/{s:.1f}", f"SLOT_{slot:02d}", f"sil={samps_canon[i]:.2f}", f"pred=SLOT_{pslot:02d}({pconf:.2f})"))
        elif q in boundary_qs and samps_canon[i] < 0.35:
            t2.append((it.item_id, f"P{p}/Q{q:02d}/{s:.1f}", f"SLOT_{slot:02d}", f"sil={samps_canon[i]:.2f}", f"pred=SLOT_{pslot:02d}({pconf:.2f})"))
        elif abs(pslot - slot) >= 3 and pconf >= 0.35:
            t3.append((it.item_id, f"P{p}/Q{q:02d}/{s:.1f}", f"SLOT_{slot:02d}", f"hops={it.hops}/{it.dci_primary}", f"pred=SLOT_{pslot:02d}({pconf:.2f})"))

    print(f"  Tier 1 (Position-Score Tension / Neg Sil): {len(t1)} items")
    for row in t1[:12]:
        print("   ", row)
    print(f"  Tier 2 (Page-Boundary Jitter): {len(t2)} items")
    for row in t2[:8]:
        print("   ", row)
    print(f"  Tier 3 (A/BC Upgrade-Downgrade Tension, |Δslot|>=3): {len(t3)} items")
    for row in t3[:10]:
        print("   ", row)

    # =========================================================================
    # PART 2: CONTINUOUS POSITION-SCORE KERNEL FIELD (LOEO OPTIMIZATION)
    # =========================================================================
    print("\n=== PART 2: CONTINUOUS KERNEL FIELD (5-EXAM LOEO OPTIMIZATION) ===")
    # Phase A Grid
    kf_results = []
    for sq in (0.08, 0.14, 0.22):
        for sp in (0.15, 0.25, 0.40):
            for ss in (0.15, 0.30, 0.50):
                for alpha in (0.0, 0.25, 0.40, 0.55, 0.70, 1.0):
                    res = evaluate_kernel_field(items, q_norm, p_norm, s_norm, A_compact, BC_compact, sq, sp, ss, alpha)
                    score_kf = 0.35 * res["loeo_top5"] + 0.25 * res["kice_top5"] + 0.20 * res["loeo_mrr"] + 0.20 * res["loeo_top3_sc_hit"]
                    kf_results.append((score_kf, sq, sp, ss, alpha, res))
    kf_results.sort(key=lambda x: -x[0])
    print("--- TOP 6 KERNEL CONFIGS (A_compact + BC_compact) ---")
    for rank, (sc, sq, sp, ss, al, r) in enumerate(kf_results[:6], 1):
        print(
            f"  #{rank} σq={sq:.2f} σp={sp:.2f} σs={ss:.2f} αA={al:.2f} | "
            f"LOEO Top3={r['loeo_top3']:.3f} Top5={r['loeo_top5']:.3f} MRR={r['loeo_mrr']:.3f} Qerr={r['loeo_top3_qerr']:.2f} ScHit={r['loeo_top3_sc_hit']:.3f} | "
            f"KICE Top3={r['kice_top3']:.3f} Top5={r['kice_top5']:.3f} Qerr={r['kice_top3_qerr']:.2f}"
        )
    # Compare pure BC (α=0) vs pure A (α=1) vs best Dual
    best_bc = max([x for x in kf_results if x[4] == 0.0], key=lambda x: x[0])
    best_a = max([x for x in kf_results if x[4] == 1.0], key=lambda x: x[0])
    best_dual = kf_results[0]
    print("\n--- ABLATION: Pure A vs Pure BC vs Dual (A+BC) ---")
    for tag, x in (("Pure_A (α=1.0)", best_a), ("Pure_BC(α=0.0)", best_bc), ("Best_Dual     ", best_dual)):
        r = x[5]
        print(f"  {tag} (αA={x[4]:.2f}) | LOEO Top5={r['loeo_top5']:.3f} MRR={r['loeo_mrr']:.3f} Qerr={r['loeo_top3_qerr']:.2f} ScHit={r['loeo_top3_sc_hit']:.3f} | KICE Top5={r['kice_top5']:.3f}")

    # Save structured JSON summary for inspection
    def _ser_cand(c: dict[str, Any]) -> dict[str, Any]:
        return {
            "name": c["name"],
            "phase": c["phase"],
            "family": c["family"],
            "K": c["K"],
            "min_size": c["min_size"],
            "max_size": c["max_size"],
            "cfg": c["cfg"],
            "metrics": c["metrics"],
            "raw": c["raw"],
            "topsis": c.get("topsis"),
            "cheb_regret": c.get("cheb_regret"),
            "hv_contrib": c.get("hv_contrib"),
            "assignments": {items[i].item_id: f"SLOT_{int(c['labels'][i])+1:02d}" for i in range(N)},
        }

    report = {
        "n_items": N,
        "unique_valid": len(candidates),
        "pareto_count": len(final_front),
        "elapsed_sec": round(time.time() - t0, 2),
        "gen_logs": gen_logs,
        "top_topsis": [_ser_cand(c) for c in by_topsis[:5]],
        "top_cheb": [_ser_cand(c) for c in by_cheb[:3]],
        "top_hv": [_ser_cand(c) for c in by_hv[:3]],
        "anomalies": {"tier1": t1, "tier2": t2, "tier3": t3},
        "kernel_field_top5": [
            {"score": sc, "sigma_q": sq, "sigma_p": sp, "sigma_s": ss, "alpha_a": al, "metrics": r}
            for sc, sq, sp, ss, al, r in kf_results[:5]
        ],
    }
    out_json = OUT_DIR / "moo_slot_stage1_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved report -> {out_json} (elapsed {time.time()-t0:.1f}s)")


if __name__ == "__main__":
    main()
