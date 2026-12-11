import json
import math
import os
import sqlite3
import sys
from collections import Counter, defaultdict

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from sklearn.metrics import adjusted_rand_score, silhouette_samples, silhouette_score

sys.path.insert(0, r"C:\Data\retag_pilot")
sys.path.insert(0, r"C:\Data\block_a_prime_eval")
import step1_candidates as s1
import eval_modeb_v31 as ev

OUT_DIR = r"C:\Data\block_a_prime_eval"


def spherical_kmeans(X: np.ndarray, k: int, n_init: int = 8, max_iter: int = 30, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    N = len(X)
    best_labels = None
    best_obj = -1e9
    for _ in range(n_init):
        # k-means++ like init on cosine
        idx0 = int(rng.integers(0, N))
        centers = [X[idx0]]
        for _c in range(1, k):
            C = np.vstack(centers)
            max_sim = (X @ C.T).max(axis=1)
            probs = np.clip(1.0 - max_sim, 0.0, None) ** 2
            s = probs.sum()
            if s <= 0:
                nxt = int(rng.integers(0, N))
            else:
                nxt = int(rng.choice(N, p=probs / s))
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


def evaluate_4obj(name, family, labels, ids, X_base, X_tfidf, retag_map, ca_map, item_texts):
    sizes = Counter(labels)
    K = len(sizes)
    min_s, max_s = min(sizes.values()), max(sizes.values())
    samps = silhouette_samples(X_base, labels, metric="cosine")
    f1_sil = float(np.mean(samps))
    # Weighted mean intra_tfidf
    w_intra = 0.0
    for c, cnt in sizes.items():
        idx = np.where(labels == c)[0]
        w_intra += cnt * ev.mean_intra_cos(X_tfidf[idx])
    f2_purity = w_intra / len(ids)
    # Matrix density: share of items in CA cells with >=3 items
    cell_cnts = Counter((int(labels[i]), ca_map.get(ids[i], "?")) for i in range(len(ids)))
    items_ge3 = sum(v for v in cell_cnts.values() if v >= 3)
    f3_density = items_ge3 / len(ids)
    # Boundary cleanliness: 1 - neg_sil_ratio
    neg_cnt = int(np.sum(samps < 0))
    f4_clean = 1.0 - (neg_cnt / len(ids))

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

    return {
        "name": name,
        "family": family,
        "K": K,
        "min_size": min_s,
        "max_size": max_s,
        "size_std": round(float(np.std(list(sizes.values()))), 2),
        "f1_sil": round(f1_sil, 4),
        "f2_purity": round(f2_purity, 4),
        "f3_density": round(f3_density, 4),
        "f4_clean": round(f4_clean, 4),
        "neg_sil_cnt": neg_cnt,
        "active_cells": len(cell_cnts),
        "cells_ge3": sum(1 for v in cell_cnts.values() if v >= 3),
        "core_10205_sep": core_sep,
        "labels": labels,
    }


def pareto_front(candidates):
    # Maximize (f1_sil, f2_purity, f3_density, f4_clean)
    front = []
    objs = np.array([[c["f1_sil"], c["f2_purity"], c["f3_density"], c["f4_clean"]] for c in candidates])
    for i in range(len(candidates)):
        dominated = False
        for j in range(len(candidates)):
            if i == j:
                continue
            if np.all(objs[j] >= objs[i]) and np.any(objs[j] > objs[i]):
                dominated = True
                break
        if not dominated:
            front.append(candidates[i])
    return front


def find_knee_point(front):
    objs = np.array([[c["f1_sil"], c["f2_purity"], c["f3_density"], c["f4_clean"]] for c in front])
    lo = objs.min(axis=0)
    hi = objs.max(axis=0)
    span = np.where(hi - lo > 1e-9, hi - lo, 1.0)
    normed = (objs - lo) / span
    dists = np.linalg.norm(1.0 - normed, axis=1)
    for c, d in zip(front, dists):
        c["knee_dist"] = round(float(d), 4)
    return int(np.argmin(dists))


def main():
    with open(ev.STD_PATH, encoding="utf-8") as f:
        standards = json.load(f)
    with open(ev.RETAG_PATH, encoding="utf-8") as f:
        retagged = json.load(f)
    retag_map = {r["id"]: r for r in retagged}
    ids = sorted(retag_map.keys())
    ca_map = ev.load_ca_map()

    conn = sqlite3.connect(ev.DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}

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
    X_std = ev.l2_norm_rows(X_std)
    X_disc = ev.l2_norm_rows(X_disc)

    t2c, surf = ev.build_vocab_v31(standards)
    counters = {iid: s1.span_consuming_match(item_texts[iid], surf, t2c) for iid in ids}
    vecs = s1.tfidf_vectors(counters)
    vocab = sorted({t for v in vecs.values() for t in v.keys()})
    v2i = {t: i for i, t in enumerate(vocab)}
    X_tfidf = np.zeros((N, len(vocab)), dtype=np.float64)
    for i, iid in enumerate(ids):
        for t, w in vecs[iid].items():
            X_tfidf[i, v2i[t]] = w
    X_tfidf = ev.l2_norm_rows(X_tfidf)
    X_base = ev.make_combined_vec(X_tfidf, X_std, X_disc, 0.60, 0.20, 0.20)

    weight_grid = [
        ("w60_20_20", (0.60, 0.20, 0.20)),
        ("w50_25_25", (0.50, 0.25, 0.25)),
        ("w70_15_15", (0.70, 0.15, 0.15)),
    ]
    X_by_w = {wn: ev.make_combined_vec(X_tfidf, X_std, X_disc, *w) for wn, w in weight_grid}

    # ==========================================================
    # METHOD 1: Generate diverse candidate pool & extract 4-Obj Pareto Front
    # ==========================================================
    candidates = []
    seen_partitions = set()

    def add_cand(name, family, labels):
        sizes = Counter(labels)
        if not (12 <= len(sizes) <= 28):
            return
        if min(sizes.values()) < 4 or max(sizes.values()) > 45:
            return
        sig = tuple(labels.tolist())
        if sig in seen_partitions:
            return
        seen_partitions.add(sig)
        candidates.append(evaluate_4obj(name, family, labels, ids, X_base, X_tfidf, retag_map, ca_map, item_texts))

    # 1) Flat Ward
    for wn, Xw in X_by_w.items():
        for k in [14, 16, 18, 20, 22, 24, 26]:
            add_cand(f"Ward_{wn}_k{k}", "Ward", ev.ward_cluster(Xw, k))

    # 2) Flat Spherical K-Means
    for wn, Xw in X_by_w.items():
        for k in [14, 16, 18, 20, 22, 24, 26]:
            add_cand(f"SphKM_{wn}_k{k}", "SphKM", spherical_kmeans(Xw, k, n_init=8, seed=42 + k))

    # 3) 2-Stage Hybrid Gate (with & without greedy neg-sil swap)
    for wn, Xw in X_by_w.items():
        for k1 in [10, 12, 14]:
            for th_tf in [0.14, 0.17, 0.20]:
                l_noswap = two_stage_hybrid(Xw, X_tfidf, k1, th_tf, th_tf + 0.03, do_swap=False)
                add_cand(f"Hybrid2S_{wn}_k1={k1}_th={th_tf}", "Hybrid2S", l_noswap)
                l_swap = two_stage_hybrid(Xw, X_tfidf, k1, th_tf, th_tf + 0.03, do_swap=True)
                add_cand(f"Hybrid2S_Swap_{wn}_k1={k1}_th={th_tf}", "Hybrid2S+Swap", l_swap)

    # 4) Cosine Average Linkage
    for wn, Xw in X_by_w.items():
        Z_avg = linkage(Xw, method="average", metric="cosine")
        for k in [16, 18, 20, 22, 24, 26]:
            add_cand(f"CosAvg_{wn}_k{k}", "CosAvg", fcluster(Z_avg, t=k, criterion="maxclust") - 1)

    front = pareto_front(candidates)
    knee_idx = find_knee_point(front)
    front_sorted = sorted(front, key=lambda x: x["knee_dist"])
    knee = front_sorted[0]

    print(f"=== METHOD 1: PARETO FRONTIER (valid_pool={len(candidates)}, pareto_front={len(front)}) ===")
    fam_cnt = Counter(c["family"] for c in front)
    print(f"  Front families: {dict(fam_cnt)}")
    for rank, c in enumerate(front_sorted[:10], 1):
        tag = " <-- KNEE POINT" if rank == 1 else ""
        print(
            f"  #{rank:2d} {c['name']:36s} | K={c['K']:2d} ({c['min_size']}~{c['max_size']}) | "
            f"f1_sil={c['f1_sil']:.4f} f2_pur={c['f2_purity']:.4f} f3_den={c['f3_density']:.4f} f4_cln={c['f4_clean']:.4f} "
            f"(neg={c['neg_sil_cnt']:2d}) | 10205={c['core_10205_sep']}/3 | kdist={c['knee_dist']:.3f}{tag}"
        )

    # ==========================================================
    # METHOD 2: Pareto Co-Association Consensus + Auto Multi-Membership
    # ==========================================================
    P = np.zeros((N, N), dtype=np.float64)
    for c in front:
        lbl = c["labels"]
        P += (lbl[:, None] == lbl[None, :]).astype(np.float64)
    P /= len(front)
    D_cons = np.clip(1.0 - P, 0.0, 1.0)
    np.fill_diagonal(D_cons, 0.0)
    Z_cons = linkage(squareform(D_cons), method="average")

    cons_cands = []
    for k in [16, 18, 20, 22, 24, 26]:
        l_cons = fcluster(Z_cons, t=k, criterion="maxclust") - 1
        # Also test with 1-pass gentle neg-sil fix? Keep pure consensus first
        ec = evaluate_4obj(f"Consensus_avg_k{k}", "ParetoConsensus", l_cons, ids, X_base, X_tfidf, retag_map, ca_map, item_texts)
        # Compute mean ARI against all Pareto front solutions (stability metric!)
        aris = [adjusted_rand_score(l_cons, fc["labels"]) for fc in front]
        ec["mean_ari_to_front"] = round(float(np.mean(aris)), 4)
        cons_cands.append(ec)

    # Compute mean ARI to front for Method 1 Knee Point as well
    knee_aris = [adjusted_rand_score(knee["labels"], fc["labels"]) for fc in front]
    knee["mean_ari_to_front"] = round(float(np.mean(knee_aris)), 4)

    # Pick consensus knee point among cons_cands using same normalized distance to front ideal
    cons_knee_idx = find_knee_point(cons_cands)
    best_cons = cons_cands[cons_knee_idx]

    print(f"\n=== METHOD 2: PARETO CO-ASSOCIATION CONSENSUS (built from {len(front)} front solutions) ===")
    for c in cons_cands:
        tag = " <-- BEST CONSENSUS" if c["name"] == best_cons["name"] else ""
        print(
            f"  {c['name']:22s} | K={c['K']:2d} ({c['min_size']}~{c['max_size']}) | "
            f"f1_sil={c['f1_sil']:.4f} f2_pur={c['f2_purity']:.4f} f3_den={c['f3_density']:.4f} f4_cln={c['f4_clean']:.4f} "
            f"(neg={c['neg_sil_cnt']:2d}) | 10205={c['core_10205_sep']}/3 | mean_ARI={c['mean_ari_to_front']:.4f}{tag}"
        )

    # Auto Multi-Membership Analysis on best_cons using P_ij!
    lbl_c = best_cons["labels"]
    uniq_c = sorted(set(lbl_c))
    multi_members = []
    for i, iid in enumerate(ids):
        affs = []
        for cid in uniq_c:
            members = np.where(lbl_c == cid)[0]
            # exclude self if in same cluster
            others = members[members != i]
            aff = float(P[i, others].mean()) if len(others) > 0 else 1.0
            affs.append((aff, int(cid)))
        affs.sort(reverse=True)
        top1_aff, top1_c = affs[0]
        sec = [(cid, round(a, 3)) for a, cid in affs[1:] if a >= 0.20]
        if sec:
            m = retag_map[iid]
            multi_members.append({
                "id": iid,
                "primary_c": int(lbl_c[i]),
                "primary_aff": round(top1_aff, 3),
                "secondary_cs": sec,
                "std": m["primary_ordered"][0].replace("10통과", ""),
                "sec_stds": [s.replace("10통과", "") for s in m["secondary"]],
                "disc": m["discipline"],
            })

    print(f"\n=== METHOD 2 AUTO MULTI-MEMBERSHIP (Consensus Affinity >= 0.20) ===")
    print(f"  Total multi-membership boundary items detected: {len(multi_members)} / {N} ({len(multi_members)/N*100:.1f}%)")
    # Show 1-02-05 and 2-03 items in multi_members
    print("  [1-02-05 & 2-03 boundary items detected automatically]:")
    for mm in multi_members:
        if mm["std"] == "1-02-05" or mm["std"].startswith("2-03") or "1-02-05" in mm["sec_stds"]:
            print(f"    {mm['id']:22s} | std={mm['std']} {mm['disc']} | C{mm['primary_c']:02d}({mm['primary_aff']:.2f}) -> sec={mm['secondary_cs']}")

    # Check if best_cons is Pareto-dominated by Method 1 front or enters the front!
    combined_front = pareto_front(front + [best_cons])
    cons_in_front = any(c["name"] == best_cons["name"] for c in combined_front)
    print(f"\n=== HEAD-TO-HEAD: METHOD 1 (KNEE) vs METHOD 2 (CONSENSUS) ===")
    print(f"  Does Consensus enter the combined Pareto Front? {cons_in_front}")
    print(f"  Method 1 Knee : {knee['name']} | K={knee['K']} | f1={knee['f1_sil']} f2={knee['f2_purity']} f3={knee['f3_density']} f4={knee['f4_clean']} (neg={knee['neg_sil_cnt']}) | 10205={knee['core_10205_sep']}/3 | ARI={knee['mean_ari_to_front']}")
    print(f"  Method 2 Cons : {best_cons['name']} | K={best_cons['K']} | f1={best_cons['f1_sil']} f2={best_cons['f2_purity']} f3={best_cons['f3_density']} f4={best_cons['f4_clean']} (neg={best_cons['neg_sil_cnt']}) | 10205={best_cons['core_10205_sep']}/3 | ARI={best_cons['mean_ari_to_front']}")

    # Save full report
    def strip_labels(d):
        return {k: v for k, v in d.items() if k != "labels"}

    save_obj = {
        "pool_size": len(candidates),
        "front_size": len(front),
        "front_top10": [strip_labels(c) for c in front_sorted[:10]],
        "method1_knee": strip_labels(knee),
        "method2_sweep": [strip_labels(c) for c in cons_cands],
        "method2_best": strip_labels(best_cons),
        "consensus_enters_pareto_front": cons_in_front,
        "multi_membership_count": len(multi_members),
        "multi_membership_items": multi_members,
    }
    with open(os.path.join(OUT_DIR, "pareto_both_report.json"), "w", encoding="utf-8") as f:
        json.dump(save_obj, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
