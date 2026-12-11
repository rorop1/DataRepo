import json
import sqlite3
import sys
import numpy as np

sys.path.insert(0, r"C:\Data\retag_pilot")
sys.path.insert(0, r"C:\Data\block_a_prime_eval")
import step1_candidates as s1
import eval_modeb_v31 as ev

with open(ev.STD_PATH, encoding="utf-8") as f:
    standards = json.load(f)
with open(ev.RETAG_PATH, encoding="utf-8") as f:
    retagged = json.load(f)
retag_map = {r["id"]: r for r in retagged}
ids = sorted(retag_map.keys())
conn = sqlite3.connect(ev.DB_PATH)
conn.row_factory = sqlite3.Row
rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}

all_stds = sorted(s1.norm_std_id(s["standard_code"]) for s in standards)
std_to_idx = {sid: i for i, sid in enumerate(all_stds)}
disc_list = ["물", "화", "생", "지", "2-03"]
disc_to_idx = {d: i for i, d in enumerate(disc_list)}

N = len(ids)
X_std = np.zeros((N, len(all_stds)))
X_disc = np.zeros((N, len(disc_list)))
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
cnts = {iid: s1.span_consuming_match(item_texts[iid], surf, t2c) for iid in ids}
vecs = s1.tfidf_vectors(cnts)
vocab = sorted({t for v in vecs.values() for t in v.keys()})
v2i = {t: i for i, t in enumerate(vocab)}
X_tfidf = np.zeros((N, len(vocab)))
for i, iid in enumerate(ids):
    for t, w in vecs[iid].items():
        X_tfidf[i, v2i[t]] = w
X_tfidf = ev.l2_norm_rows(X_tfidf)
X_base = ev.make_combined_vec(X_tfidf, X_std, X_disc, 0.60, 0.20, 0.20)

# Reproduce B3 labels
l1 = ev.ward_cluster(X_base, 14)
l_b1 = np.zeros(N, dtype=int)
nc = 0
for c in sorted(set(l1)):
    idx = np.where(l1 == c)[0]
    intra = ev.mean_intra_cos(X_tfidf[idx])
    is_ll = len(idx) >= 20 and intra < 0.13
    ck, bsl, bs = 1, None, -1.0
    if len(idx) >= 14:
        for k2 in [2, 3]:
            sl = ev.ward_cluster(X_base[idx], k2)
            if min(np.bincount(sl)) < 5:
                continue
            ss = ev.cos_sil(X_base[idx], sl) if is_ll else ev.cos_sil(X_tfidf[idx], sl)
            th = 0.18 if is_ll else 0.15
            if ss >= th and ss > bs:
                bs, ck, bsl = ss, k2, sl
    if ck > 1:
        for sc in sorted(set(bsl)):
            l_b1[idx[bsl == sc]] = nc
            nc += 1
    else:
        l_b1[idx] = nc
        nc += 1
l_b1, _ = ev.global_refine(X_base, l_b1, max_iter=2)
l_b3, _ = ev.global_refine(X_base, l_b1.copy(), max_iter=10)
l_b3, _ = ev.greedy_neg_sil_fix(X_base, l_b3, max_rounds=5)

# Centroids for C23 (규산염), C24 (핵산), C25 (단백질)
cents = {}
for c in [23, 24, 25]:
    v = X_base[l_b3 == c].mean(axis=0)
    cents[c] = v / (np.linalg.norm(v) or 1.0)

print("=== 1-02-05 통합(지+생) 및 단백질+핵산 문항의 B3 배정 & 3개 군집 유사도 ===")
for i, iid in enumerate(ids):
    m = retag_map[iid]
    if "10통과1-02-05" not in m["primary_ordered"]:
        continue
    sub = ev.classify_10205_subtopic(iid, m, item_texts[iid])
    if sub in ("통합(지+생)", "단백질+핵산(생)"):
        s23 = float(X_base[i] @ cents[23])
        s24 = float(X_base[i] @ cents[24])
        s25 = float(X_base[i] @ cents[25])
        top_terms = sorted(vecs[iid].items(), key=lambda x: -x[1])[:5]
        t_str = ", ".join(f"{t}({w:.2f})" for t, w in top_terms)
        print(f"  {iid} | sub={sub} | assigned=C{l_b3[i]} | disc={m['discipline']} | sim(C23규산염={s23:.3f}, C24핵산={s24:.3f}, C25단백질={s25:.3f})")
        print(f"    top_tfidf: {t_str}")
        print(f"    evidence: {m['evidence']}")
