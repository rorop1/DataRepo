import json
import os
import sqlite3
from collections import Counter

from step1_candidates import (
    DB_PATH, STD_PATH, OUT_DIR, TRIGGER_RULES,
    build_vocab, cosine_sim, extract_question_text, span_consuming_match, tfidf_vectors
)

with open(STD_PATH, encoding="utf-8") as f:
    standards = json.load(f)
term_to_canon, sorted_surface_terms, std_profiles = build_vocab(standards)

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}

item_counters, item_texts = {}, {}
for iid, r in rows.items():
    ft, _, _ = extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
    item_counters[iid] = span_consuming_match(ft, sorted_surface_terms, term_to_canon)
    item_texts[iid] = ft

combined = dict(item_counters)
for sid, sp in std_profiles.items():
    sc = span_consuming_match(sp["profile_text"], sorted_surface_terms, term_to_canon)
    for t in sp["terms"]:
        sc[t] += 1
    combined[f"STD::{sid}"] = sc

vecs = tfidf_vectors(combined)
std_vecs = {sid: vecs[f"STD::{sid}"] for sid in std_profiles}


def eval_split(name, items, topk=5, margin_expand=False):
    p0 = ap = aps = 0
    cand_lens = []
    misses = []
    for item in items:
        iid = item["id"]
        scores = sorted(((cosine_sim(vecs[iid], sv), sid) for sid, sv in std_vecs.items()), reverse=True)
        cands = [sid for _, sid in scores[:topk]]
        if margin_expand and len(scores) > topk:
            k_score = scores[topk - 1][0]
            for sc, sid in scores[topk : topk + 2]:
                if k_score > 0 and sc >= k_score * 0.85 and sid not in cands:
                    cands.append(sid)
        ft = item_texts[iid]
        for sid_trig, kws in TRIGGER_RULES.items():
            if any(kw in ft for kw in kws) and sid_trig not in cands:
                cands.append(sid_trig)
        cand_lens.append(len(cands))
        p, s = item["primary_ordered"], item.get("secondary", [])
        if p[0] in cands:
            p0 += 1
        if all(c in cands for c in p):
            ap += 1
        if all(c in cands for c in p + s):
            aps += 1
        else:
            misses.append((iid, p, s))
    n = len(items)
    print(f"[{name} | topk={topk}, margin={margin_expand}] N={n} | P0={p0}/{n} ({p0/n*100:.1f}%) | AllP={ap}/{n} ({ap/n*100:.1f}%) | AllPS={aps}/{n} ({aps/n*100:.1f}%) | avg_cands={sum(cand_lens)/n:.2f} | misses={misses}")


train_143 = []
for fn in ["turn22_step2_retagged.json", "pilot50_step2_retagged.json", "pilot35_step2_retagged.json", "pilot40_step2_retagged.json"]:
    with open(os.path.join(OUT_DIR, fn), encoding="utf-8") as f:
        train_143.extend(json.load(f))

with open(os.path.join(OUT_DIR, "batch1_50_step2_retagged.json"), encoding="utf-8") as f:
    holdout_50 = json.load(f)

eval_split("Train-143", train_143, topk=5, margin_expand=False)
eval_split("Holdout-50", holdout_50, topk=5, margin_expand=False)
eval_split("Train-143", train_143, topk=6, margin_expand=False)
eval_split("Holdout-50", holdout_50, topk=6, margin_expand=False)
eval_split("All-193", train_143 + holdout_50, topk=5, margin_expand=True)

# Also check candidate length distribution across all 287 items
all287_lens = []
for iid in rows:
    scores = sorted(((cosine_sim(vecs[iid], sv), sid) for sid, sv in std_vecs.items()), reverse=True)
    cands = [sid for _, sid in scores[:5]]
    ft = item_texts[iid]
    for sid_trig, kws in TRIGGER_RULES.items():
        if any(kw in ft for kw in kws) and sid_trig not in cands:
            cands.append(sid_trig)
    all287_lens.append(len(cands))
print(f"287 DB with V2.2 Top-5+trig: avg_cands={sum(all287_lens)/287:.2f}, max={max(all287_lens)}, dist={Counter(all287_lens)}")
