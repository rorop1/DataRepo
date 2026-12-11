import json
import math
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import pdist
from sklearn.metrics import silhouette_samples, silhouette_score

sys.path.insert(0, r"C:\Data\retag_pilot")
import step1_candidates as s1

DB_PATH = r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db"
STD_PATH = r"C:\Data\02_curriculum\standards\standards_enriched.json"
RETAG_PATH = r"C:\Data\retag_pilot\retagged_287_v23.json"
CMAP_PATH = r"C:\Data\01_datasets\trends\outputs\cluster_map.json"
OUT_DIR = r"C:\Data\block_a_prime_eval"

EXTRA_STOP_TERMS_V31 = {
    "시간", "구조", "인간", "사람", "지구", "방향", "크기", "물질",
    "두께", "가로", "세로", "변화", "현상", "작용", "원리", "성질",
    "종류", "관계", "영향", "이용", "활용", "경우", "상태", "정도", "방법",
}


def build_vocab_v31(standards):
    stop_terms = set(s1.STOP_TERMS) | EXTRA_STOP_TERMS_V31
    term_to_canon = {}

    for s in standards:
        ci = s.get("core_indicators") or {}
        rc_list = s.get("ring_concepts") or []
        kw_list = ci.get("curriculum_keywords") or []

        for rc in rc_list:
            canon = (rc.get("canonical_term") or "").strip()
            aliases = rc.get("aliases") or []
            # V3.1 rule: do NOT collapse short aliases into compound/multi-concept canonical terms
            is_compound = (
                canon.count(" ") >= 3
                or "·" in canon
                or "/" in canon
                or "(" in canon
            )
            if canon and canon not in stop_terms and len(canon) >= 2:
                term_to_canon[canon] = canon
            for al in aliases:
                al = (al or "").strip()
                if not al or al in stop_terms or len(al) < 2:
                    continue
                # If compound canonical or short generic alias (<=3 chars) differing from canon, keep atomic
                if is_compound or (len(al) <= 3 and al not in canon):
                    target = al
                else:
                    target = canon
                if target and target not in stop_terms:
                    # Prefer keeping atomic term if already mapped as atomic
                    if al in term_to_canon and term_to_canon[al] == al:
                        continue
                    term_to_canon[al] = target

        for kw in kw_list:
            kw = (kw or "").strip()
            clean_kw = re.sub(r"\([^)]*\)", "", kw).strip()
            for cand in (kw, clean_kw):
                if cand and cand not in stop_terms and len(cand) >= 2:
                    term_to_canon.setdefault(cand, cand)

    sorted_surface_terms = sorted(term_to_canon.keys(), key=len, reverse=True)
    return term_to_canon, sorted_surface_terms


def l2_norm_rows(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return mat / norms


def make_combined_vec(X_tfidf, X_std, X_disc, w_t=0.60, w_s=0.20, w_d=0.20):
    parts = []
    if w_t > 0:
        parts.append(math.sqrt(w_t) * X_tfidf)
    if w_s > 0:
        parts.append(math.sqrt(w_s) * X_std)
    if w_d > 0:
        parts.append(math.sqrt(w_d) * X_disc)
    return l2_norm_rows(np.hstack(parts))


def ward_cluster(X: np.ndarray, k: int) -> np.ndarray:
    if len(X) <= k:
        return np.arange(len(X))
    Z = linkage(X, method="ward")
    return fcluster(Z, t=k, criterion="maxclust") - 1


def cos_sil(X: np.ndarray, labels: np.ndarray) -> float:
    uniq = set(labels)
    if len(uniq) < 2 or len(uniq) >= len(X):
        return -1.0
    return float(silhouette_score(X, labels, metric="cosine"))


def mean_intra_cos(X_sub: np.ndarray) -> float:
    if len(X_sub) < 2:
        return 1.0
    sim = X_sub @ X_sub.T
    n = len(X_sub)
    return float((sim.sum() - n) / (n * (n - 1)))


def reindex_labels(labels: np.ndarray) -> np.ndarray:
    remap = {old: idx for idx, old in enumerate(sorted(set(labels)))}
    return np.array([remap[c] for c in labels], dtype=int)


def global_refine(X_ref: np.ndarray, labels: np.ndarray, max_iter: int = 2):
    labels = labels.copy()
    moved_total = 0
    for _ in range(max_iter):
        uniq = sorted(set(labels))
        centroids = []
        for c in uniq:
            idx = np.where(labels == c)[0]
            cent = X_ref[idx].mean(axis=0)
            nrm = np.linalg.norm(cent)
            centroids.append(cent / (nrm if nrm > 0 else 1.0))
        C = np.vstack(centroids)
        sims = X_ref @ C.T
        new_labels = np.array([uniq[i] for i in np.argmax(sims, axis=1)])
        # Ensure no cluster drops below size 3
        cnts = Counter(new_labels)
        moved = 0
        for i in range(len(labels)):
            if new_labels[i] != labels[i] and cnts[labels[i]] >= 4:
                labels[i] = new_labels[i]
                moved += 1
        moved_total += moved
        if moved == 0:
            break
    return reindex_labels(labels), moved_total


def greedy_neg_sil_fix(X_ref: np.ndarray, labels: np.ndarray, max_rounds: int = 5):
    labels = labels.copy()
    swaps = 0
    for _ in range(max_rounds):
        samps = silhouette_samples(X_ref, labels, metric="cosine")
        neg_idx = [i for i in np.argsort(samps) if samps[i] < 0]
        if not neg_idx:
            break
        changed = False
        cur_sil = float(np.mean(samps))
        uniq = sorted(set(labels))
        centroids = {}
        for c in uniq:
            idx = np.where(labels == c)[0]
            cent = X_ref[idx].mean(axis=0)
            centroids[c] = cent / (np.linalg.norm(cent) or 1.0)
        cnts = Counter(labels)
        for i in neg_idx:
            old_c = int(labels[i])
            if cnts[old_c] <= 4:
                continue
            # Try top-2 nearest alternative centroids
            cands = sorted(
                ((float(X_ref[i] @ centroids[c]), c) for c in uniq if c != old_c),
                reverse=True,
            )[:2]
            best_c = old_c
            best_sil = cur_sil
            for _, cand_c in cands:
                labels[i] = cand_c
                new_sil = cos_sil(X_ref, labels)
                if new_sil > best_sil + 1e-4:
                    best_sil = new_sil
                    best_c = cand_c
            labels[i] = best_c
            if best_c != old_c:
                cnts[old_c] -= 1
                cnts[best_c] += 1
                cur_sil = best_sil
                swaps += 1
                changed = True
        if not changed:
            break
    return reindex_labels(labels), swaps


def load_ca_map():
    with open(CMAP_PATH, encoding="utf-8") as f:
        cmap = json.load(f)
    ca_map = {}
    # Recursively find CA_xx -> list of item ids or item_id -> CA_xx
    def walk(obj, parent_key=""):
        if isinstance(obj, dict):
            if "cluster_id" in obj and isinstance(obj["cluster_id"], str) and obj["cluster_id"].startswith("CA_"):
                cid = obj["cluster_id"]
                for k in ("item_ids", "items", "members", "all_item_ids"):
                    if k in obj and isinstance(obj[k], list):
                        for x in obj[k]:
                            if isinstance(x, str):
                                ca_map[x] = cid
                            elif isinstance(x, dict) and "id" in x:
                                ca_map[x["id"]] = cid
            for k, v in obj.items():
                if isinstance(k, str) and k.startswith("CA_") and isinstance(v, list):
                    for x in v:
                        if isinstance(x, str):
                            ca_map[x] = k
                elif isinstance(v, str) and v.startswith("CA_") and (k.startswith("mock-") or k.startswith("kice-")):
                    ca_map[k] = v
                else:
                    walk(v, k)
        elif isinstance(obj, list):
            for el in obj:
                walk(el, parent_key)
    walk(cmap)
    return ca_map


def classify_10205_subtopic(iid, item_meta, text):
    p = item_meta["primary_ordered"]
    s = item_meta["secondary"]
    has_sil = any(k in text for k in ("규산염", "사면체", "감람석", "휘석", "각섬석", "흑운모", "석영", "장석"))
    has_pro = any(k in text for k in ("아미노산", "펩타이드", "단백질", "효소", "인슐린", "헤모글로빈"))
    has_nuc = any(k in text for k in ("뉴클레오타이드", "핵산", "DNA", "RNA", "염기", "이중나선", "상보적"))
    if "10통과1-02-06" in p or "10통과1-02-06" in s:
        return "융합(반도체)"
    if "10통과2-03-01" in p or "10통과2-03-01" in s:
        return "융합(감염병)"
    if "10통과1-03-06" in p or "10통과1-03-06" in s:
        return "융합(유전)"
    if p[0] != "10통과1-02-05":
        return f"부성취({p[0].replace('10통과','')})"
    if has_sil and (has_pro or has_nuc):
        return "통합(지+생)"
    if has_sil:
        return "규산염(지)"
    if has_pro and has_nuc:
        return "단백질+핵산(생)"
    if has_pro:
        return "단백질(생)"
    if has_nuc:
        return "핵산(생)"
    return "기타"


def strict_eval(name, ids, labels, X_base, X_tfidf, vocab_list, retag_map, ca_map, item_texts, extra=None):
    sizes = Counter(labels)
    samps = silhouette_samples(X_base, labels, metric="cosine")
    neg_items = []
    for i in np.argsort(samps):
        if samps[i] < 0:
            m = retag_map[ids[i]]
            neg_items.append({
                "id": ids[i],
                "cluster": int(labels[i]),
                "sil": round(float(samps[i]), 3),
                "std": m["primary_ordered"][0].replace("10통과", ""),
                "disc": m["discipline"],
            })

    # Per-cluster stats
    low_cohesion = 0
    oversized = 0
    clusters_summary = []
    for c in sorted(set(labels)):
        idx = np.where(labels == c)[0]
        intra = mean_intra_cos(X_tfidf[idx])
        if intra < 0.15:
            low_cohesion += 1
        if len(idx) > 25:
            oversized += 1

        sub_X = X_base[idx]
        cent = sub_X.mean(axis=0)
        cent = cent / (np.linalg.norm(cent) or 1.0)
        med_id = ids[idx[int(np.argmax(sub_X @ cent))]]

        std_cnt = Counter(retag_map[ids[i]]["primary_ordered"][0].replace("10통과", "") for i in idx)
        disc_cnt = Counter(d for i in idx for d in retag_map[ids[i]]["discipline"])
        ca_cnt = Counter(ca_map.get(ids[i], "?") for i in idx)
        mean_tf = X_tfidf[idx].mean(axis=0)
        top_kws = [vocab_list[j] for j in np.argsort(mean_tf)[::-1][:4] if mean_tf[j] > 0]
        clusters_summary.append({
            "cluster": int(c),
            "n": int(len(idx)),
            "intra_tfidf": round(intra, 3),
            "mean_sil": round(float(samps[idx].mean()), 3),
            "top_stds": std_cnt.most_common(3),
            "top_discs": disc_cnt.most_common(2),
            "top_kws": top_kws,
            "medoid": med_id,
            "top_cas": ca_cnt.most_common(2),
        })
    clusters_summary.sort(key=lambda x: -x["n"])

    # 1-02-05 eval
    by_sub = defaultdict(Counter)
    for i, iid in enumerate(ids):
        m = retag_map[iid]
        if "10통과1-02-05" in m["primary_ordered"] or "10통과1-02-05" in m["secondary"]:
            by_sub[classify_10205_subtopic(iid, m, item_texts[iid])][int(labels[i])] += 1
    sil_c = by_sub["규산염(지)"].most_common(1)[0][0] if by_sub["규산염(지)"] else -1
    pro_c = by_sub["단백질(생)"].most_common(1)[0][0] if by_sub["단백질(생)"] else -2
    nuc_c = by_sub["핵산(생)"].most_common(1)[0][0] if by_sub["핵산(생)"] else -3
    core_sep = len({c for c in (sil_c, pro_c, nuc_c) if c >= 0})

    # Block A' x CA cell density
    cell_cnts = Counter((int(labels[i]), ca_map.get(ids[i], "?")) for i in range(len(ids)))
    active_cells = len(cell_cnts)
    cells_ge3 = sum(1 for v in cell_cnts.values() if v >= 3)
    cells_1_2 = sum(1 for v in cell_cnts.values() if v <= 2)
    items_in_ge3 = sum(v for v in cell_cnts.values() if v >= 3)

    return {
        "name": name,
        "K": len(sizes),
        "min_size": min(sizes.values()),
        "max_size": max(sizes.values()),
        "size_std": round(float(np.std(list(sizes.values()))), 2),
        "sil_base": round(cos_sil(X_base, labels), 4),
        "sil_tfidf": round(cos_sil(X_tfidf, labels), 4),
        "neg_sil_count": len(neg_items),
        "neg_sil_pct": round(len(neg_items) / len(ids) * 100, 1),
        "neg_sil_worst5": neg_items[:5],
        "low_cohesion_cnt": low_cohesion,
        "oversized_cnt": oversized,
        "core_10205_sep": core_sep,
        "dist_10205": {k: dict(v) for k, v in by_sub.items()},
        "matrix_cells": {
            "active_cells": active_cells,
            "avg_items_per_cell": round(len(ids) / active_cells, 2),
            "cells_ge3": cells_ge3,
            "cells_1_2": cells_1_2,
            "items_in_ge3_pct": round(items_in_ge3 / len(ids) * 100, 1),
        },
        "extra": extra or {},
        "clusters": clusters_summary,
    }


def main():
    with open(STD_PATH, encoding="utf-8") as f:
        standards = json.load(f)
    with open(RETAG_PATH, encoding="utf-8") as f:
        retagged = json.load(f)
    retag_map = {r["id"]: r for r in retagged}
    ids = sorted(retag_map.keys())
    ca_map = load_ca_map()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}
    # Fallback CA map from DB if cluster_map.json didn't have item ids
    if len(ca_map) < 200:
        for iid, r in rows.items():
            for col in ("cluster_id", "ca_cluster", "ca_id", "cluster"):
                if col in r and r[col] and str(r[col]).startswith("CA_"):
                    ca_map[iid] = str(r[col])
                    break

    all_stds = sorted(s1.norm_std_id(s["standard_code"]) for s in standards)
    std_to_idx = {sid: i for i, sid in enumerate(all_stds)}
    disc_list = ["물", "화", "생", "지", "2-03"]
    disc_to_idx = {d: i for i, d in enumerate(disc_list)}

    N = len(ids)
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
    X_std = l2_norm_rows(X_std)
    X_disc = l2_norm_rows(X_disc)

    # Build V3.1 TF-IDF
    t2c_v31, surf_v31 = build_vocab_v31(standards)
    counters_v31 = {iid: s1.span_consuming_match(item_texts[iid], surf_v31, t2c_v31) for iid in ids}
    vecs_v31 = s1.tfidf_vectors(counters_v31)
    vocab_v31 = sorted({t for v in vecs_v31.values() for t in v.keys()})
    v2i = {t: i for i, t in enumerate(vocab_v31)}
    X_tfidf = np.zeros((N, len(vocab_v31)), dtype=np.float64)
    for i, iid in enumerate(ids):
        for t, w in vecs_v31[iid].items():
            X_tfidf[i, v2i[t]] = w
    X_tfidf = l2_norm_rows(X_tfidf)
    X_base = make_combined_vec(X_tfidf, X_std, X_disc, 0.60, 0.20, 0.20)

    # Quick V3.1 TF-IDF quality check (1-NN same std/disc, 0-hit)
    zero_hits = sum(1 for i in range(N) if np.linalg.norm(X_tfidf[i]) == 0)
    sim_mat = X_tfidf @ X_tfidf.T
    np.fill_diagonal(sim_mat, -1.0)
    nn1 = np.argmax(sim_mat, axis=1)
    nn_same_std = sum(1 for i in range(N) if retag_map[ids[i]]["primary_ordered"][0] == retag_map[ids[nn1[i]]]["primary_ordered"][0])
    nn_same_disc = sum(1 for i in range(N) if set(retag_map[ids[i]]["discipline"]) & set(retag_map[ids[nn1[i]]]["discipline"]))
    print(f"=== TF-IDF V3.1 HEALTH CHECK ===")
    print(f"  vocab={len(vocab_v31)} | 0-hit={zero_hits} | 1-NN same_std={nn_same_std}/{N} ({nn_same_std/N*100:.1f}%) | same_disc={nn_same_disc}/{N} ({nn_same_disc/N*100:.1f}%) | ca_mapped={len(ca_map)}/{N}")

    # ==========================================================
    # BASELINE B0: Original Mode B on TF-IDF V3.1 (k1=14, th=0.15 on X_tfidf, refine=2)
    # ==========================================================
    l1 = ward_cluster(X_base, 14)
    l_b0 = np.zeros(N, dtype=int)
    nc = 0
    for c in sorted(set(l1)):
        idx = np.where(l1 == c)[0]
        ck, bsl, bs = 1, None, -1.0
        if len(idx) >= 14:
            for k2 in [2, 3]:
                sl = ward_cluster(X_base[idx], k2)
                if min(Counter(sl).values()) < 5:
                    continue
                ss = cos_sil(X_tfidf[idx], sl)
                if ss >= 0.15 and ss > bs:
                    bs, ck, bsl = ss, k2, sl
        if ck > 1:
            for sc in sorted(set(bsl)):
                l_b0[idx[bsl == sc]] = nc
                nc += 1
        else:
            l_b0[idx] = nc
            nc += 1
    l_b0, mv0 = global_refine(X_base, l_b0, max_iter=2)
    res_b0 = strict_eval("B0_Baseline_V31", ids, l_b0, X_base, X_tfidf, vocab_v31, retag_map, ca_map, item_texts, {"moved": mv0})

    # ==========================================================
    # B1: Hybrid Split Gate (allow X_base sub-sil >= 0.18 for large low-cohesion clusters n>=20 & intra<0.13)
    # ==========================================================
    l_b1 = np.zeros(N, dtype=int)
    nc = 0
    b1_splits = []
    for c in sorted(set(l1)):
        idx = np.where(l1 == c)[0]
        intra = mean_intra_cos(X_tfidf[idx])
        is_large_loose = (len(idx) >= 20 and intra < 0.13)
        ck, bsl, bs = 1, None, -1.0
        if len(idx) >= 14:
            for k2 in [2, 3]:
                sl = ward_cluster(X_base[idx], k2)
                if min(Counter(sl).values()) < 5:
                    continue
                ss = cos_sil(X_base[idx], sl) if is_large_loose else cos_sil(X_tfidf[idx], sl)
                th = 0.18 if is_large_loose else 0.15
                if ss >= th and ss > bs:
                    bs, ck, bsl = ss, k2, sl
        if ck > 1:
            for sc in sorted(set(bsl)):
                l_b1[idx[bsl == sc]] = nc
                nc += 1
            b1_splits.append((int(c), int(len(idx)), "X_base" if is_large_loose else "X_tfidf", ck, round(bs, 3)))
        else:
            l_b1[idx] = nc
            nc += 1
    l_b1, mv1 = global_refine(X_base, l_b1, max_iter=2)
    res_b1 = strict_eval("B1_HybridGate_V31", ids, l_b1, X_base, X_tfidf, vocab_v31, retag_map, ca_map, item_texts, {"splits": b1_splits, "moved": mv1})

    # ==========================================================
    # B2: Balanced Matrix-Ready (Stricter split + Smart Merge of tiny over-split siblings while preserving 1-02-05 core)
    # ==========================================================
    l1_12 = ward_cluster(X_base, 12)
    l_b2 = np.zeros(N, dtype=int)
    nc = 0
    b2_splits = []
    for c in sorted(set(l1_12)):
        idx = np.where(l1_12 == c)[0]
        intra = mean_intra_cos(X_tfidf[idx])
        is_large_loose = (len(idx) >= 20 and intra < 0.13)
        ck, bsl, bs = 1, None, -1.0
        if len(idx) >= 16:
            for k2 in [2, 3]:
                sl = ward_cluster(X_base[idx], k2)
                if min(Counter(sl).values()) < 5:
                    continue
                ss = cos_sil(X_base[idx], sl) if is_large_loose else cos_sil(X_tfidf[idx], sl)
                th = 0.20 if is_large_loose else 0.18
                if ss >= th and ss > bs:
                    bs, ck, bsl = ss, k2, sl
        if ck > 1:
            for sc in sorted(set(bsl)):
                l_b2[idx[bsl == sc]] = nc
                nc += 1
            b2_splits.append((int(c), int(len(idx)), "X_base" if is_large_loose else "X_tfidf", ck, round(bs, 3)))
        else:
            l_b2[idx] = nc
            nc += 1
    # Smart merge: merge small clusters (n <= 6) into nearest centroid if centroid sim >= 0.50 (avoids over-splitting single stds)
    merges = []
    while True:
        uniq = sorted(set(l_b2))
        cnts = Counter(l_b2)
        smalls = [c for c in uniq if cnts[c] <= 6]
        if not smalls:
            break
        cents = {}
        for c in uniq:
            v = X_base[l_b2 == c].mean(axis=0)
            cents[c] = v / (np.linalg.norm(v) or 1.0)
        best_pair = None
        best_sim = 0.50
        for sc in smalls:
            for tc in uniq:
                if tc == sc:
                    continue
                sim = float(cents[sc] @ cents[tc])
                if sim > best_sim:
                    best_sim = sim
                    best_pair = (sc, tc)
        if not best_pair:
            break
        sc, tc = best_pair
        l_b2[l_b2 == sc] = tc
        merges.append((int(sc), int(tc), round(best_sim, 3)))
    l_b2, mv2 = global_refine(X_base, l_b2, max_iter=3)
    res_b2 = strict_eval("B2_BalancedMatrix_V31", ids, l_b2, X_base, X_tfidf, vocab_v31, retag_map, ca_map, item_texts, {"splits": b2_splits, "merges": merges, "moved": mv2})

    # ==========================================================
    # B3: HybridGate + Converged Spherical Refine + Greedy Negative-Silhouette Swap
    # ==========================================================
    l_b3, mv3 = global_refine(X_base, l_b1.copy(), max_iter=10)
    l_b3, swaps3 = greedy_neg_sil_fix(X_base, l_b3, max_rounds=5)
    res_b3 = strict_eval("B3_CosineOpt_NegSilFix_V31", ids, l_b3, X_base, X_tfidf, vocab_v31, retag_map, ca_map, item_texts, {"moved": mv3, "neg_sil_swaps": swaps3})

    all_res = {"B0": res_b0, "B1": res_b1, "B2": res_b2, "B3": res_b3}
    out_path = os.path.join(OUT_DIR, "eval_modeb_v31_report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_res, f, ensure_ascii=False, indent=2)

    print("\n=== STRICT 4-WAY EVAL (B0 Baseline vs B1 / B2 / B3 on TF-IDF V3.1) ===")
    for k in ["B0", "B1", "B2", "B3"]:
        r = all_res[k]
        mc = r["matrix_cells"]
        print(
            f"\n[{k}] {r['name']}\n"
            f"  K={r['K']} | size={r['min_size']}~{r['max_size']} (std={r['size_std']}) | "
            f"sil_base={r['sil_base']} | sil_tfidf={r['sil_tfidf']}\n"
            f"  neg_sil={r['neg_sil_count']} ({r['neg_sil_pct']}%) | low_cohesion(<0.15)={r['low_cohesion_cnt']} | oversized(>25)={r['oversized_cnt']}\n"
            f"  1-02-05 core_sep={r['core_10205_sep']}/3 | dist={r['dist_10205']}\n"
            f"  matrix_cells: active={mc['active_cells']}, avg={mc['avg_items_per_cell']}, >=3_cells={mc['cells_ge3']} ({mc['items_in_ge3_pct']}% items), 1-2_cells={mc['cells_1_2']}\n"
            f"  worst_neg_sil={r['neg_sil_worst5']}\n"
            f"  extra={r['extra']}"
        )


if __name__ == "__main__":
    main()
