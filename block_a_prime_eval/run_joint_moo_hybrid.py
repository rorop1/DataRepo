import json
import os
import sys
from collections import Counter

import numpy as np
from sklearn.metrics import silhouette_samples

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Data\block_a_prime_eval")
import eval_modeb_v31 as ev

OUT_DIR = r"C:\Data\block_a_prime_eval"
champs = json.load(open(os.path.join(OUT_DIR, "moo_block_a_v2_champions.json"), encoding="utf-8"))
asgn = champs["best_topsis"]["assignments"]
retag = {r["id"]: r for r in json.load(open(r"C:\Data\retag_pilot\retagged_287_v23.json", encoding="utf-8"))}
fv = json.load(open(r"C:\Data\01_datasets\vectors\v2\fair_vectors_v2_287.json", encoding="utf-8"))
fv_map = {it["id"]: it for it in fv["items"]}
ca_map = ev.load_ca_map()

ids = sorted(retag.keys())
id_to_i = {iid: i for i, iid in enumerate(ids)}
N = len(ids)
X = ev.l2_norm_rows(np.array([fv_map[iid]["block_a"] for iid in ids], dtype=np.float64))
base_labels = np.array([int(asgn[iid][1:]) for iid in ids], dtype=int)
ca_list = [ca_map.get(iid, "?") for iid in ids]


def compute_centroids(X, labels):
    K = int(labels.max()) + 1
    C = np.zeros((K, X.shape[1]), dtype=np.float64)
    for c in range(K):
        idx = np.where(labels == c)[0]
        v = X[idx].mean(axis=0)
        C[c] = v / (np.linalg.norm(v) or 1.0)
    return C


def apply_centroid_1pass(X, labels):
    C = compute_centroids(X, labels)
    sims = X @ C.T
    new_l = np.argmax(sims, axis=1)
    moved = [(ids[i], int(labels[i]), int(new_l[i])) for i in range(len(labels)) if new_l[i] != labels[i]]
    return new_l, moved


def apply_manual(labels, moves_dict):
    new_l = labels.copy()
    moved = []
    for iid, target_c in moves_dict.items():
        i = id_to_i[iid]
        if new_l[i] != target_c:
            moved.append((iid, int(new_l[i]), target_c))
            new_l[i] = target_c
    return new_l, moved


# Build 5 Hard Policies
l_h0 = base_labels.copy()
m_h0 = []

l_h1_raw, _ = ev.greedy_neg_sil_fix(X, base_labels.copy(), max_rounds=4)
l_h1 = l_h1_raw.copy()
m_h1 = [(ids[i], int(base_labels[i]), int(l_h1[i])) for i in range(N) if l_h1[i] != base_labels[i]]

l_h2, m_h2 = apply_centroid_1pass(X, base_labels)

l_h3, m_h3 = apply_manual(base_labels, {
    "kice-2028-draft-09": 0,
    "mock-2026-06-g2-04": 19,
    "mock-2026-09-g2-17": 6,
    "mock-2026-10-g2-07": 9,
})

l_h4, m_h4 = apply_manual(base_labels, {
    "kice-2028-draft-09": 0,
    "mock-2026-06-g2-04": 19,
    "mock-2026-09-g2-17": 6,
    "mock-2026-10-g2-07": 9,
    "mock-2026-09-g2-05": 2,
    "mock-2026-09-g2-08": 4,
})

hard_policies = [
    ("H0_None(0)", l_h0, m_h0, True),
    (f"H1_AutoNegSwap({len(m_h1)})", l_h1, m_h1, True),
    (f"H2_AutoCentroid({len(m_h2)})", l_h2, m_h2, True),
    ("H3_HITL_4", l_h3, m_h3, False),
    ("H4_HITL_6", l_h4, m_h4, False),
]

print("=== HARD POLICY MOVES SUMMARY ===")
for hname, lbl, moved, is_auto in hard_policies:
    samps = silhouette_samples(X, lbl, metric="cosine")
    neg = int(np.sum(samps < 0))
    print(f"  {hname:22s} | auto={str(is_auto):5s} | moves={len(moved):2d} | sil={np.mean(samps):.4f} | neg_sil={neg:2d}")
    for iid, old_c, new_c in moved:
        m = retag[iid]
        pri = [s.replace("10통과", "") for s in m["primary_ordered"]]
        sec = [s.replace("10통과", "") for s in m["secondary"]]
        print(f"      {iid:22s}: C{old_c:02d} -> C{new_c:02d} | pri={pri} sec={sec}")

# Ground-truth multi-standard items (items with >=2 total standards: primary + secondary)
item_all_stds = []
is_multi_std = []
for iid in ids:
    m = retag[iid]
    st = set(s.replace("10통과", "") for s in m["primary_ordered"] + m["secondary"])
    item_all_stds.append(st)
    is_multi_std.append(len(st) >= 2)
is_multi_std = np.array(is_multi_std, dtype=bool)
n_multi_std = int(is_multi_std.sum())
print(f"\n[INFO] Total true multi-standard items (pri+sec >= 2): {n_multi_std} / {N} ({n_multi_std/N*100:.1f}%)")

# Grid of Soft Policies
soft_grid = [("Soft_OFF", 1.1, 1.1)]
for sim2_th in [0.35, 0.40, 0.45, 0.50, 0.55]:
    for ratio_th in [0.70, 0.75, 0.80, 0.85, 0.90]:
        soft_grid.append((f"s>={sim2_th:.2f}&r>={ratio_th:.2f}", sim2_th, ratio_th))

results = []
for hname, lbl, moved, is_auto in hard_policies:
    samps = silhouette_samples(X, lbl, metric="cosine")
    hard_sil = float(np.mean(samps))
    neg_cnt = int(np.sum(samps < 0))
    C = compute_centroids(X, lbl)
    sims = X @ C.T  # (N, K)

    # Cluster primary standards (all standards with >=2 occurrences or top-1 in cluster)
    K = int(lbl.max()) + 1
    c_std_sets = {}
    for c in range(K):
        cnt = Counter(retag[ids[i]]["primary_ordered"][0].replace("10통과", "") for i in np.where(lbl == c)[0])
        c_std_sets[c] = {s for s, v in cnt.items() if v >= 2} or {cnt.most_common(1)[0][0]}

    for sname, sim2_th, ratio_th in soft_grid:
        sec_assign = [None] * N
        for i in range(N):
            c1 = int(lbl[i])
            sim1 = float(sims[i, c1])
            # Best other cluster
            row = sims[i].copy()
            row[c1] = -999.0
            c2 = int(np.argmax(row))
            sim2 = float(row[c2])
            if sim2_th <= 1.0:
                # Attach if passes AND threshold OR if negative silhouette (always rescue boundary)
                if (sim2 >= sim2_th and (sim1 <= 0 or sim2 / sim1 >= ratio_th)) or (samps[i] < 0 and sim2 >= 0.35):
                    sec_assign[i] = c2

        soft_idx = [i for i in range(N) if sec_assign[i] is not None]
        soft_cnt = len(soft_idx)
        soft_rate = soft_cnt / N

        # J2: Multi-standard Recall — among true multi-std items, does {c1, c2} cover >=2 of its standards (or both primary & secondary)?
        # Specifically: does c2 add a NEW valid standard of item i not covered by c1, OR did item i get soft-tagged when it truly bridges 2 clusters?
        # Let's define bridgeable multi-std items: multi-std items whose standards span >=2 distinct clusters' core std sets
        bridge_total = 0
        bridge_hit = 0
        for i in range(N):
            if not is_multi_std[i]:
                continue
            c1 = int(lbl[i])
            matching_cs = [c for c in range(K) if len(item_all_stds[i] & c_std_sets[c]) > 0]
            if len(matching_cs) >= 2:
                bridge_total += 1
                if sec_assign[i] is not None and sec_assign[i] in matching_cs and sec_assign[i] != c1:
                    bridge_hit += 1
        j2_bridge_recall = bridge_hit / bridge_total if bridge_total > 0 else 0.0

        # J3: Soft Precision — among soft-assigned items, what fraction truly shares a standard with c2?
        if soft_cnt > 0:
            true_pos = sum(1 for i in soft_idx if len(item_all_stds[i] & c_std_sets[sec_assign[i]]) > 0)
            j3_soft_prec = true_pos / soft_cnt
        else:
            j3_soft_prec = 1.0  # vacuously 0 false positives

        # Soft F1 (harmonic mean of bridge recall & soft precision)
        soft_f1 = (2 * j2_bridge_recall * j3_soft_prec / (j2_bridge_recall + j3_soft_prec)) if (j2_bridge_recall + j3_soft_prec) > 0 else 0.0

        # J4: Effective Matrix Coverage (Block A x CA cells with >=3 items counting primary+secondary)
        cell_items = Counter()
        for i in range(N):
            cell_items[(int(lbl[i]), ca_list[i])] += 1
            if sec_assign[i] is not None:
                cell_items[(sec_assign[i], ca_list[i])] += 1
        eff_ge3_items = sum(
            1 for i in range(N)
            if cell_items[(int(lbl[i]), ca_list[i])] >= 3 or (sec_assign[i] is not None and cell_items[(sec_assign[i], ca_list[i])] >= 3)
        )
        j4_eff_cov = eff_ge3_items / N

        # J5: Parsimony (low duplication + no neg sil)
        j5_parsimony = 1.0 - soft_rate

        results.append({
            "hard": hname,
            "is_auto": is_auto,
            "moves": len(moved),
            "soft": sname,
            "sim2_th": sim2_th,
            "ratio_th": ratio_th,
            "j1_hard_sil": round(hard_sil, 4),
            "neg_sil": neg_cnt,
            "j2_bridge_recall": round(j2_bridge_recall, 4),
            "bridge_hit": bridge_hit,
            "bridge_total": bridge_total,
            "j3_soft_prec": round(j3_soft_prec, 4),
            "soft_f1": round(soft_f1, 4),
            "j4_eff_cov": round(j4_eff_cov, 4),
            "j5_parsimony": round(j5_parsimony, 4),
            "soft_cnt": soft_cnt,
            "soft_rate": round(soft_rate, 4),
        })

# 5-Objective Pareto Front on active soft policies (soft_cnt > 0)
active = [r for r in results if r["soft_cnt"] > 0]
KEYS = ["j1_hard_sil", "j2_bridge_recall", "j3_soft_prec", "j4_eff_cov", "j5_parsimony"]
objs = np.array([[r[k] for k in KEYS] for r in active], dtype=np.float64)
front = []
for i in range(len(active)):
    dom = False
    for j in range(len(active)):
        if i == j:
            continue
        if np.all(objs[j] >= objs[i]) and np.any(objs[j] > objs[i]):
            dom = True
            break
    if not dom:
        front.append(active[i])

# TOPSIS ranking on front
f_objs = np.array([[r[k] for k in KEYS] for r in front], dtype=np.float64)
lo, hi = f_objs.min(axis=0), f_objs.max(axis=0)
span = np.where(hi - lo > 1e-9, hi - lo, 1.0)
normed = (f_objs - lo) / span
d_pos = np.linalg.norm(1.0 - normed, axis=1)
d_neg = np.linalg.norm(normed, axis=1)
topsis = d_neg / (d_pos + d_neg + 1e-12)
cheb = np.max(1.0 - normed, axis=1)
for i, r in enumerate(front):
    r["topsis"] = round(float(topsis[i]), 4)
    r["cheb"] = round(float(cheb[i]), 4)

front_sorted = sorted(front, key=lambda x: -x["topsis"])
front_cheb = sorted(front, key=lambda x: x["cheb"])

print(f"\n=== JOINT HARD+SOFT 5-OBJ PARETO FRONT ({len(front)} / {len(active)}) — TOP 12 BY TOPSIS ===")
for rank, r in enumerate(front_sorted[:12], 1):
    print(
        f"  #{rank:2d} {r['hard']:20s} + {r['soft']:16s} | "
        f"J1_sil={r['j1_hard_sil']:.4f}(neg={r['neg_sil']}) J2_rec={r['j2_bridge_recall']:.3f}({r['bridge_hit']}/{r['bridge_total']}) "
        f"J3_prc={r['j3_soft_prec']:.3f} (F1={r['soft_f1']:.3f}) J4_cov={r['j4_eff_cov']:.3f} J5_prs={r['j5_parsimony']:.3f} "
        f"| soft={r['soft_cnt']:2d}({r['soft_rate']*100:4.1f}%) | TOPSIS={r['topsis']:.4f} Cheb={r['cheb']:.3f}"
    )

print("\n=== TOP 5 BY CHEBYSHEV MIN-REGRET ===")
for rank, r in enumerate(front_cheb[:5], 1):
    print(
        f"  #{rank:2d} {r['hard']:20s} + {r['soft']:16s} | "
        f"J1_sil={r['j1_hard_sil']:.4f}(neg={r['neg_sil']}) J2_rec={r['j2_bridge_recall']:.3f} "
        f"J3_prc={r['j3_soft_prec']:.3f} (F1={r['soft_f1']:.3f}) J4_cov={r['j4_eff_cov']:.3f} J5_prs={r['j5_parsimony']:.3f} "
        f"| soft={r['soft_cnt']:2d}({r['soft_rate']*100:4.1f}%) | Cheb={r['cheb']:.3f}"
    )

print("\n=== BEST SOFT SETTING PER HARD POLICY (BY TOPSIS) ===")
for hname, _, _, _ in hard_policies:
    sub = [r for r in front_sorted if r["hard"] == hname]
    if sub:
        r = sub[0]
        print(
            f"  {r['hard']:20s} -> {r['soft']:16s} | sil={r['j1_hard_sil']:.4f}(neg={r['neg_sil']}) "
            f"rec={r['j2_bridge_recall']:.3f} prc={r['j3_soft_prec']:.3f} F1={r['soft_f1']:.3f} "
            f"cov={r['j4_eff_cov']:.3f} soft={r['soft_cnt']:2d}({r['soft_rate']*100:4.1f}%) TOPSIS={r['topsis']:.4f}"
        )

with open(os.path.join(OUT_DIR, "joint_moo_hybrid_report.json"), "w", encoding="utf-8") as f:
    json.dump({"front_top15": front_sorted[:15], "front_cheb5": front_cheb[:5], "all_results": results}, f, ensure_ascii=False, indent=2)
