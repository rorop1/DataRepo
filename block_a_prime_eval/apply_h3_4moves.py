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
CHAMPS_PATH = os.path.join(OUT_DIR, "moo_block_a_v2_champions.json")
RETAG_PATH = r"C:\Data\retag_pilot\retagged_287_v23.json"
FV_PATH = r"C:\Data\01_datasets\vectors\v2\fair_vectors_v2_287.json"

MOVES = {
    "kice-2028-draft-09": "C00",
    "mock-2026-06-g2-04": "C19",
    "mock-2026-09-g2-17": "C06",
    "mock-2026-10-g2-07": "C09",
}

champs = json.load(open(CHAMPS_PATH, encoding="utf-8"))
base_asgn = champs["best_topsis"]["assignments"]
retag = {r["id"]: r for r in json.load(open(RETAG_PATH, encoding="utf-8"))}
fv = json.load(open(FV_PATH, encoding="utf-8"))
fv_map = {it["id"]: it for it in fv["items"]}
ca_map = ev.load_ca_map()

ids = sorted(retag.keys())
N = len(ids)
X = ev.l2_norm_rows(np.array([fv_map[iid]["block_a"] for iid in ids], dtype=np.float64))

old_labels = np.array([int(base_asgn[iid][1:]) for iid in ids], dtype=int)
old_samps = silhouette_samples(X, old_labels, metric="cosine")

new_asgn = dict(base_asgn)
move_log = []
for iid, dst in MOVES.items():
    src = base_asgn[iid]
    new_asgn[iid] = dst
    move_log.append({"id": iid, "from": src, "to": dst})

new_labels = np.array([int(new_asgn[iid][1:]) for iid in ids], dtype=int)
new_samps = silhouette_samples(X, new_labels, metric="cosine")

# Compute frozen L2-normalized centroids (22 x 820) and medoids
K = 22
centroids = {}
cluster_meta = {}
S = X @ X.T
for c in range(K):
    cid = f"C{c:02d}"
    idx = np.where(new_labels == c)[0]
    v = X[idx].mean(axis=0)
    v = v / (np.linalg.norm(v) or 1.0)
    centroids[cid] = v.tolist()
    sub_S = S[np.ix_(idx, idx)]
    med_id = ids[idx[int(np.argmax(sub_S.mean(axis=1)))]]
    stds = Counter(retag[ids[i]]["primary_ordered"][0].replace("10통과", "") for i in idx)
    cluster_meta[cid] = {
        "n": int(len(idx)),
        "mean_sil": round(float(np.mean(new_samps[idx])), 4),
        "medoid": med_id,
        "top_stds": stds.most_common(3),
    }

# Verify moved items before vs after
id_to_i = {iid: i for i, iid in enumerate(ids)}
print("=== 4 ITEMS CLUSTER MOVE VERIFICATION (E06_Spec_nn15_k22 -> H3_HITL_4) ===")
print(f"Overall Cosine Silhouette: {np.mean(old_samps):.4f} -> {np.mean(new_samps):.4f} | neg_sil: {int(np.sum(old_samps < 0))} -> {int(np.sum(new_samps < 0))}")
for ml in move_log:
    i = id_to_i[ml["id"]]
    ml["old_sil"] = round(float(old_samps[i]), 4)
    ml["new_sil"] = round(float(new_samps[i]), 4)
    print(f"  {ml['id']:22s} | {ml['from']} -> {ml['to']} | sil: {ml['old_sil']:+.4f} -> {ml['new_sil']:+.4f}")

# Save finalized cluster assignments & frozen centroids
out_clusters = {
    "source_model": "E06_Spec_nn15_k22",
    "policy": "H3_HITL_4",
    "K": K,
    "N": N,
    "overall_silhouette": round(float(np.mean(new_samps)), 4),
    "neg_sil_cnt": int(np.sum(new_samps < 0)),
    "moves_applied": move_log,
    "cluster_meta": cluster_meta,
    "assignments": new_asgn,
}
out_centroids = {
    "source_model": "E06_Spec_nn15_k22",
    "policy": "H3_HITL_4",
    "vector_dim": int(X.shape[1]),
    "K": K,
    "centroids": centroids,
}

c_path = os.path.join(OUT_DIR, "block_a_clusters_k22_h3.json")
cen_path = os.path.join(OUT_DIR, "block_a_centroids_k22_h3.json")
with open(c_path, "w", encoding="utf-8") as f:
    json.dump(out_clusters, f, ensure_ascii=False, indent=2)
with open(cen_path, "w", encoding="utf-8") as f:
    json.dump(out_centroids, f, ensure_ascii=False, indent=2)

print(f"\n[SAVED] {c_path}")
print(f"[SAVED] {cen_path}")
