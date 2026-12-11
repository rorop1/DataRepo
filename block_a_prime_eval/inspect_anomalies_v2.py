import json
import sqlite3
import sys
from collections import Counter

import numpy as np
from sklearn.metrics import silhouette_samples

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Data\retag_pilot")
sys.path.insert(0, r"C:\Data\block_a_prime_eval")
import step1_candidates as s1
import eval_modeb_v31 as ev

champs = json.load(open(r"C:\Data\block_a_prime_eval\moo_block_a_v2_champions.json", encoding="utf-8"))
asgn = champs["best_topsis"]["assignments"]
retag = {r["id"]: r for r in json.load(open(r"C:\Data\retag_pilot\retagged_287_v23.json", encoding="utf-8"))}
fv = json.load(open(r"C:\Data\01_datasets\vectors\v2\fair_vectors_v2_287.json", encoding="utf-8"))
fv_map = {it["id"]: it for it in fv["items"]}
ca_map = ev.load_ca_map()

conn = sqlite3.connect(ev.DB_PATH)
conn.row_factory = sqlite3.Row
rows = {r["id"]: dict(r) for r in conn.execute("SELECT id, raw_text, question_json, answer_json FROM v_items_full").fetchall()}

ids = sorted(retag.keys())
X = ev.l2_norm_rows(np.array([fv_map[i]["block_a"] for i in ids], dtype=np.float64))
labels = np.array([int(asgn[i][1:]) for i in ids])
D = np.clip(1.0 - (X @ X.T), 0.0, 2.0)
np.fill_diagonal(D, 0.0)
samps = silhouette_samples(X, labels, metric="cosine")

c_stds = {c: Counter(retag[ids[i]]["primary_ordered"][0].replace("10통과", "") for i in np.where(labels == c)[0]) for c in set(labels)}
c_top_std = {c: c_stds[c].most_common(1)[0][0] for c in set(labels)}


def snippet(iid):
    r = rows[iid]
    ft, _, _ = s1.extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
    return " ".join(ft.split())[:110]


def item_info(i):
    iid = ids[i]
    c = int(labels[i])
    own = np.where(labels == c)[0]
    own_o = own[own != i]
    ai = float(D[i, own_o].mean()) if len(own_o) else 0.0
    bi, nc = 999.0, -1
    for oc in sorted(set(labels)):
        if oc == c:
            continue
        d = float(D[i, np.where(labels == oc)[0]].mean())
        if d < bi:
            bi, nc = d, int(oc)
    m = retag[iid]
    pri = [s.replace("10통과", "") for s in m["primary_ordered"]]
    sec = [s.replace("10통과", "") for s in m["secondary"]]
    return dict(
        id=iid, c=f"C{c:02d}", nc=f"C{nc:02d}",
        ai=round(ai, 4), bi=round(bi, 4), si=round(float(samps[i]), 4),
        pri=pri, sec=sec, disc=m["discipline"], ca=ca_map.get(iid, "?"),
        c_main=c_top_std[c], nc_main=c_top_std[nc], snip=snippet(iid),
    )


def show(d):
    print(f"  {d['id']:22s} | {d['c']}({d['c_main']}) -> {d['nc']}({d['nc_main']}) | a={d['ai']:.4f} b={d['bi']:.4f} s={d['si']:+.4f} | pri={d['pri']} sec={d['sec']} disc={d['disc']} | {d['ca']}")
    print(f"    -> {d['snip']}")


print("=== 1. NEGATIVE SILHOUETTE (s < 0) ===")
for i in np.argsort(samps):
    if samps[i] < 0:
        show(item_info(i))

print("\n=== 2. NEAR-ZERO BOUNDARY (0 <= s < 0.05) ===")
for i in np.argsort(samps):
    if 0 <= samps[i] < 0.05:
        show(item_info(i))

print("\n=== 3. MINORITY-STANDARD OUTLIERS (primary[0] count == 1 in cluster, s >= 0) ===")
for i in range(len(ids)):
    c = int(labels[i])
    p0 = retag[ids[i]]["primary_ordered"][0].replace("10통과", "")
    if c_stds[c][p0] == 1 and samps[i] >= 0:
        show(item_info(i))

print("\n=== 4. HIGHEST INTRA-CLUSTER DISTANCE (a(i) >= 0.85, s >= 0) ===")
for i in np.argsort(samps):
    d = item_info(i)
    if d["ai"] >= 0.85 and samps[i] >= 0:
        show(d)
