import json
import math
import os
import sqlite3
import sys
from collections import Counter, defaultdict

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import pdist
from sklearn.metrics import silhouette_score

sys.path.insert(0, r"C:\Data\retag_pilot")
import step1_candidates as s1

DB_PATH = r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db"
STD_PATH = r"C:\Data\02_curriculum\standards\standards_enriched.json"
RETAG_PATH = r"C:\Data\retag_pilot\retagged_287_v23.json"
CMAP_PATH = r"C:\Data\01_datasets\trends\outputs\cluster_map.json"
OUT_DIR = r"C:\Data\block_a_prime_eval"


def l2_norm_rows(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return mat / norms


def make_combined_vec(X_tfidf, X_std, X_disc, w_t, w_s, w_d):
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


def global_refine(X_ref: np.ndarray, labels: np.ndarray, max_iter: int = 2):
    labels = labels.copy()
    moved_history = []
    for it in range(max_iter):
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
        # Avoid emptying a cluster
        moved = []
        for i in range(len(labels)):
            if new_labels[i] != labels[i]:
                moved.append((i, int(labels[i]), int(new_labels[i])))
        if not moved:
            break
        labels = new_labels
        moved_history.append(moved)
    # Reindex 0..K-1
    remap = {old: idx for idx, old in enumerate(sorted(set(labels)))}
    labels = np.array([remap[c] for c in labels])
    return labels, moved_history


def classify_10205_subtopic(iid, item_meta, text):
    p = item_meta["primary_ordered"]
    s = item_meta["secondary"]
    disc = set(item_meta["discipline"])
    has_sil = any(k in text for k in ("규산염", "사면체", "감람석", "휘석", "각섬석", "흑운모", "석영", "장석"))
    has_pro = any(k in text for k in ("아미노산", "펩타이드", "단백질", "효소", "인슐린", "헤모글로빈"))
    has_nuc = any(k in text for k in ("뉴클레오타이드", "핵산", "DNA", "RNA", "염기", "이중나선", "상보적"))
    # Fusion check
    if "10통과1-02-06" in p or "10통과1-02-06" in s:
        return "융합(반도체1-02-06)"
    if "10통과2-03-01" in p or "10통과2-03-01" in s:
        return "융합(감염병2-03-01)"
    if "10통과1-03-06" in p or "10통과1-03-06" in s:
        return "융합(유전1-03-06)"
    if p[0] != "10통과1-02-05":
        return f"부성취({p[0]})"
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
    return f"기타({','.join(sorted(disc))})"


def eval_10205_separation(ids, labels, retag_map, texts):
    by_sub = defaultdict(Counter)
    details = []
    for i, iid in enumerate(ids):
        m = retag_map[iid]
        if "10통과1-02-05" in m["primary_ordered"] or "10통과1-02-05" in m["secondary"]:
            sub = classify_10205_subtopic(iid, m, texts[iid])
            by_sub[sub][int(labels[i])] += 1
            details.append((iid, sub, int(labels[i]), m["primary_ordered"], m["discipline"]))
    # Compute separation score for pure core axes: 규산염(지), 단백질(생), 핵산(생)
    sil_c = by_sub["규산염(지)"].most_common(1)[0][0] if by_sub["규산염(지)"] else -1
    pro_c = by_sub["단백질(생)"].most_common(1)[0][0] if by_sub["단백질(생)"] else -2
    nuc_c = by_sub["핵산(생)"].most_common(1)[0][0] if by_sub["핵산(생)"] else -3
    distinct_core = len({c for c in (sil_c, pro_c, nuc_c) if c >= 0})
    sil_vs_bio_sep = 1 if (sil_c != pro_c and sil_c != nuc_c) else 0
    pro_vs_nuc_sep = 1 if (pro_c != nuc_c) else 0
    return {
        "count": len(details),
        "by_sub": {k: dict(v) for k, v in by_sub.items()},
        "sil_vs_bio_sep": sil_vs_bio_sep,
        "pro_vs_nuc_sep": pro_vs_nuc_sep,
        "distinct_core_clusters": distinct_core,
    }


def summarize_clusters(ids, labels, X_base, X_tfidf, vocab_list, retag_map, ca_map):
    summary = []
    for c in sorted(set(labels)):
        idx = np.where(labels == c)[0]
        sub_X = X_base[idx]
        cent = sub_X.mean(axis=0)
        cent = cent / (np.linalg.norm(cent) or 1.0)
        med_local = int(np.argmax(sub_X @ cent))
        med_id = ids[idx[med_local]]

        std_cnt = Counter()
        disc_cnt = Counter()
        ca_cnt = Counter()
        for i in idx:
            m = retag_map[ids[i]]
            std_cnt[m["primary_ordered"][0]] += 1
            for d in m["discipline"]:
                disc_cnt[d] += 1
            ca_cnt[ca_map.get(ids[i], "?")] += 1

        mean_tf = X_tfidf[idx].mean(axis=0)
        top_kw_idx = np.argsort(mean_tf)[::-1][:4]
        top_kws = [vocab_list[j] for j in top_kw_idx if mean_tf[j] > 0]

        summary.append({
            "cluster": int(c),
            "n": int(len(idx)),
            "intra_tfidf": round(mean_intra_cos(X_tfidf[idx]), 3),
            "top_stds": std_cnt.most_common(3),
            "top_discs": disc_cnt.most_common(2),
            "top_kws": top_kws,
            "medoid": med_id,
            "top_cas": ca_cnt.most_common(2),
        })
    summary.sort(key=lambda x: -x["n"])
    return summary


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(STD_PATH, encoding="utf-8") as f:
        standards = json.load(f)
    term_to_canon, sorted_surface_terms, _ = s1.build_vocab(standards)
    all_stds = sorted(s1.norm_std_id(s["standard_code"]) for s in standards)
    std_to_idx = {sid: i for i, sid in enumerate(all_stds)}
    disc_list = ["물", "화", "생", "지", "2-03"]
    disc_to_idx = {d: i for i, d in enumerate(disc_list)}

    with open(RETAG_PATH, encoding="utf-8") as f:
        retagged = json.load(f)
    retag_map = {r["id"]: r for r in retagged}

    # Load CA map from cluster_map.json
    ca_map = {}
    with open(CMAP_PATH, encoding="utf-8") as f:
        cmap = json.load(f)
    clusters_obj = cmap.get("clusters", cmap) if isinstance(cmap, dict) else cmap
    if isinstance(clusters_obj, dict):
        for cid, info in clusters_obj.items():
            if isinstance(info, dict):
                for iid in info.get("item_ids", info.get("items", [])):
                    ca_map[iid] = cid
    elif isinstance(clusters_obj, list):
        for info in clusters_obj:
            cid = info.get("cluster_id") or info.get("id")
            for iid in info.get("item_ids", info.get("items", [])):
                ca_map[iid] = cid

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}
    ids = sorted(retag_map.keys())

    # Build V3.0 TF-IDF on 287 items
    item_counters = {}
    item_texts = {}
    for iid in ids:
        r = rows[iid]
        ft, _, _ = s1.extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
        item_counters[iid] = s1.span_consuming_match(ft, sorted_surface_terms, term_to_canon)
        item_texts[iid] = ft

    vecs_dict = s1.tfidf_vectors(item_counters)
    vocab_set = sorted({t for v in vecs_dict.values() for t in v.keys()})
    vocab_to_idx = {t: i for i, t in enumerate(vocab_set)}

    N = len(ids)
    X_tfidf = np.zeros((N, len(vocab_set)), dtype=np.float64)
    X_std = np.zeros((N, len(all_stds)), dtype=np.float64)
    X_disc = np.zeros((N, len(disc_list)), dtype=np.float64)

    for i, iid in enumerate(ids):
        for t, w in vecs_dict[iid].items():
            X_tfidf[i, vocab_to_idx[t]] = w
        m = retag_map[iid]
        for j, sid in enumerate(m["primary_ordered"]):
            X_std[i, std_to_idx[sid]] = 1.0 if j == 0 else 0.75
        for sid in m["secondary"]:
            X_std[i, std_to_idx[sid]] = max(X_std[i, std_to_idx[sid]], 0.40)
        for d in m["discipline"]:
            if d in disc_to_idx:
                X_disc[i, disc_to_idx[d]] = 1.0

    X_tfidf = l2_norm_rows(X_tfidf)
    X_std = l2_norm_rows(X_std)
    X_disc = l2_norm_rows(X_disc)
    X_base = make_combined_vec(X_tfidf, X_std, X_disc, 0.60, 0.20, 0.20)

    def eval_labels(name, labels, extra=None):
        sizes = Counter(labels)
        min_s, max_s = min(sizes.values()), max(sizes.values())
        std_s = float(np.std(list(sizes.values())))
        sil_base = cos_sil(X_base, labels)
        sil_tf = cos_sil(X_tfidf, labels)
        e10205 = eval_10205_separation(ids, labels, retag_map, item_texts)
        # 2-03 items placement
        e203 = defaultdict(Counter)
        for i, iid in enumerate(ids):
            m = retag_map[iid]
            p0 = m["primary_ordered"][0]
            if p0.startswith("10통과2-03"):
                e203[p0][int(labels[i])] += 1
        # Composite score for grid ranking
        bal_pen = 0.0
        if min_s < 5:
            bal_pen -= 0.10 * (5 - min_s)
        if max_s > 30:
            bal_pen -= 0.01 * (max_s - 30)
        comp = sil_base + 0.5 * sil_tf + 0.05 * e10205["distinct_core_clusters"] + bal_pen
        return {
            "name": name,
            "k": len(sizes),
            "min_size": min_s,
            "max_size": max_s,
            "size_std": round(std_s, 2),
            "sil_base": round(sil_base, 4),
            "sil_tfidf": round(sil_tf, 4),
            "composite": round(comp, 4),
            "eval_10205": e10205,
            "eval_203": {k: dict(v) for k, v in e203.items()},
            "extra": extra or {},
            "labels": labels,
        }

    # ==========================================================
    # MODE A: Proposal 1 ONLY (Asymmetric Stage Weights Grid, simple size/cohesion split, no 3-gate, no post-refine)
    # ==========================================================
    mode_a_runs = []
    for w1 in [(0.40, 0.35, 0.25), (0.50, 0.30, 0.20)]:
        X1 = make_combined_vec(X_tfidf, X_std, X_disc, *w1)
        for k1 in [10, 12, 14]:
            l1 = ward_cluster(X1, k1)
            for w2 in [(0.80, 0.00, 0.20), (1.00, 0.00, 0.00)]:
                X2 = make_combined_vec(X_tfidf, X_std, X_disc, *w2)
                final_l = np.zeros(N, dtype=int)
                next_cid = 0
                split_log = []
                for c in sorted(set(l1)):
                    idx = np.where(l1 == c)[0]
                    intra = mean_intra_cos(X_tfidf[idx])
                    # Simple split trigger (Proposal 1 without 3-gate): large or low cohesion
                    if len(idx) >= 20 or (len(idx) >= 16 and intra < 0.22):
                        sub_l = ward_cluster(X2[idx], 2)
                        for sc in sorted(set(sub_l)):
                            final_l[idx[sub_l == sc]] = next_cid
                            next_cid += 1
                        split_log.append((int(c), int(len(idx)), round(intra, 3), 2))
                    else:
                        final_l[idx] = next_cid
                        next_cid += 1
                res = eval_labels(
                    f"ModeA_w1={w1}_k1={k1}_w2={w2}",
                    final_l,
                    {"w1": w1, "k1": k1, "w2": w2, "splits": split_log},
                )
                mode_a_runs.append(res)
    mode_a_runs.sort(key=lambda x: -x["composite"])
    best_a = mode_a_runs[0]

    # ==========================================================
    # MODE B: Proposal 2 ONLY (Fixed 0.60:0.20:0.20 both stages + 3-Gate Split-Stop + Post-Split Global Refinement)
    # ==========================================================
    mode_b_runs = []
    for k1 in [10, 12, 14]:
        l1 = ward_cluster(X_base, k1)
        for sil_th in [0.15, 0.18, 0.22]:
            final_l = np.zeros(N, dtype=int)
            next_cid = 0
            split_log = []
            for c in sorted(set(l1)):
                idx = np.where(l1 == c)[0]
                chosen_k = 1
                best_sub_l = None
                best_sub_sil = -1.0
                if len(idx) >= 14:
                    for k2 in [2, 3]:
                        sl = ward_cluster(X_base[idx], k2)
                        scnts = Counter(sl)
                        if min(scnts.values()) < 5:
                            continue
                        ss = cos_sil(X_tfidf[idx], sl)
                        if ss >= sil_th and ss > best_sub_sil:
                            best_sub_sil = ss
                            chosen_k = k2
                            best_sub_l = sl
                if chosen_k > 1:
                    for sc in sorted(set(best_sub_l)):
                        final_l[idx[best_sub_l == sc]] = next_cid
                        next_cid += 1
                    split_log.append((int(c), int(len(idx)), chosen_k, round(best_sub_sil, 3)))
                else:
                    final_l[idx] = next_cid
                    next_cid += 1
            ref_l, moved_hist = global_refine(X_base, final_l, max_iter=2)
            moved_total = sum(len(m) for m in moved_hist)
            moved_items = [(ids[i], old, new) for m in moved_hist for (i, old, new) in m]
            res = eval_labels(
                f"ModeB_fixed06_k1={k1}_th={sil_th}",
                ref_l,
                {"k1": k1, "sil_th": sil_th, "splits": split_log, "moved_total": moved_total, "moved_sample": moved_items[:10]},
            )
            mode_b_runs.append(res)
    mode_b_runs.sort(key=lambda x: -x["composite"])
    best_b = mode_b_runs[0]

    # ==========================================================
    # MODE C: Proposal 1 + 2 COMBINED (Asymmetric Weights + 3-Gate Split-Stop + Post-Split Global Refinement)
    # ==========================================================
    mode_c_runs = []
    for w1 in [(0.40, 0.35, 0.25), (0.45, 0.35, 0.20), (0.50, 0.30, 0.20)]:
        X1 = make_combined_vec(X_tfidf, X_std, X_disc, *w1)
        for k1 in [10, 12, 14]:
            l1 = ward_cluster(X1, k1)
            for w2 in [(0.80, 0.00, 0.20), (1.00, 0.00, 0.00)]:
                X2 = make_combined_vec(X_tfidf, X_std, X_disc, *w2)
                for sil_th in [0.15, 0.18, 0.22]:
                    final_l = np.zeros(N, dtype=int)
                    next_cid = 0
                    split_log = []
                    for c in sorted(set(l1)):
                        idx = np.where(l1 == c)[0]
                        chosen_k = 1
                        best_sub_l = None
                        best_sub_sil = -1.0
                        if len(idx) >= 14:
                            for k2 in [2, 3]:
                                sl = ward_cluster(X2[idx], k2)
                                scnts = Counter(sl)
                                if min(scnts.values()) < 5:
                                    continue
                                ss = cos_sil(X_tfidf[idx], sl)
                                if ss >= sil_th and ss > best_sub_sil:
                                    best_sub_sil = ss
                                    chosen_k = k2
                                    best_sub_l = sl
                        if chosen_k > 1:
                            for sc in sorted(set(best_sub_l)):
                                final_l[idx[best_sub_l == sc]] = next_cid
                                next_cid += 1
                            split_log.append((int(c), int(len(idx)), chosen_k, round(best_sub_sil, 3)))
                        else:
                            final_l[idx] = next_cid
                            next_cid += 1
                    ref_l, moved_hist = global_refine(X_base, final_l, max_iter=2)
                    moved_total = sum(len(m) for m in moved_hist)
                    moved_items = [(ids[i], old, new) for m in moved_hist for (i, old, new) in m]
                    res = eval_labels(
                        f"ModeC_w1={w1}_k1={k1}_w2={w2}_th={sil_th}",
                        ref_l,
                        {"w1": w1, "k1": k1, "w2": w2, "sil_th": sil_th, "splits": split_log, "moved_total": moved_total, "moved_sample": moved_items[:10]},
                    )
                    mode_c_runs.append(res)
    mode_c_runs.sort(key=lambda x: -x["composite"])
    best_c = mode_c_runs[0]

    # Save JSON report and print readable summary
    report = {}
    for key, best, runs in [("ModeA", best_a, mode_a_runs), ("ModeB", best_b, mode_b_runs), ("ModeC", best_c, mode_c_runs)]:
        summ = summarize_clusters(ids, best["labels"], X_base, X_tfidf, vocab_set, retag_map, ca_map)
        report[key] = {
            "best": {k: v for k, v in best.items() if k != "labels"},
            "top3_grid": [{k: v for k, v in r.items() if k not in ("labels", "extra", "eval_203")} for r in runs[:3]],
            "clusters": summ,
        }
    out_json = os.path.join(OUT_DIR, "eval_3modes_report.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("=== 3-MODE COMPARISON SUMMARY ===")
    for key in ["ModeA", "ModeB", "ModeC"]:
        b = report[key]["best"]
        e5 = b["eval_10205"]
        print(
            f"\n[{key}] {b['name']}\n"
            f"  K={b['k']} | size={b['min_size']}~{b['max_size']} (std={b['size_std']}) | "
            f"sil_base={b['sil_base']} | sil_tfidf={b['sil_tfidf']} | comp={b['composite']}\n"
            f"  1-02-05 core_distinct={e5['distinct_core_clusters']}/3 (sil_vs_bio={e5['sil_vs_bio_sep']}, pro_vs_nuc={e5['pro_vs_nuc_sep']})\n"
            f"  1-02-05 dist={e5['by_sub']}\n"
            f"  2-03 dist={b['eval_203']}\n"
            f"  extra={b['extra']}"
        )
        print("  --- Clusters ---")
        for cl in report[key]["clusters"]:
            stds_str = ", ".join(f"{s.replace('10통과','')}({n})" for s, n in cl["top_stds"])
            discs_str = "/".join(d for d, _ in cl["top_discs"])
            kws_str = ", ".join(cl["top_kws"][:3])
            print(f"    C{cl['cluster']:02d} (n={cl['n']:2d}, intra={cl['intra_tfidf']:.2f}, {discs_str}): {stds_str} | kw=[{kws_str}] | med={cl['medoid']}")


if __name__ == "__main__":
    main()
