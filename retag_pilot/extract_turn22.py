import json
import os
import sqlite3
from step1_candidates import (
    DB_PATH, STD_PATH, OUT_DIR, TURN22_IDS, TRIGGER_RULES,
    build_vocab, cosine_sim, extract_question_text, span_consuming_match, tfidf_vectors
)

with open(STD_PATH, encoding="utf-8") as f:
    standards = json.load(f)
term_to_canon, sorted_surface_terms, std_profiles = build_vocab(standards)

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT * FROM v_items_full").fetchall()

item_counters, item_meta = {}, {}
for r in rows:
    iid = r["id"]
    ft, q_clean, ans_text = extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
    item_counters[iid] = span_consuming_match(ft, sorted_surface_terms, term_to_canon)
    item_meta[iid] = {"row": dict(r), "full_text": ft, "q_clean": q_clean, "ans_text": ans_text}

combined = dict(item_counters)
for sid, sp in std_profiles.items():
    sc = span_consuming_match(sp["profile_text"], sorted_surface_terms, term_to_canon)
    for t in sp["terms"]:
        sc[t] += 1
    combined[f"STD::{sid}"] = sc

vecs = tfidf_vectors(combined)
std_vecs = {sid: vecs[f"STD::{sid}"] for sid in std_profiles}

selected = sorted([r for r in rows if r["id"] in TURN22_IDS], key=lambda x: (x["domain_num"], x["id"]))
packets, lines = [], []
for i, r in enumerate(selected, 1):
    iid = r["id"]
    scores = sorted(((cosine_sim(vecs[iid], sv), sid) for sid, sv in std_vecs.items()), reverse=True)
    top5 = [{"std_id": sid, "score": round(sc, 4), "trigger_added": False} for sc, sid in scores[:5]]
    top5_ids = {x["std_id"] for x in top5}
    ft = item_meta[iid]["full_text"]
    for sid_trig, kws in TRIGGER_RULES.items():
        if any(kw in ft for kw in kws) and sid_trig not in top5_ids:
            sc_val = dict((sid, sc) for sc, sid in scores).get(sid_trig, 0.0)
            top5.append({"std_id": sid_trig, "score": round(sc_val, 4), "trigger_added": True})
            top5_ids.add(sid_trig)
    for cand in top5:
        cand["standard_text"] = std_profiles[cand["std_id"]]["standard_text"]
        cand["core_propositions"] = std_profiles[cand["std_id"]]["core_propositions"]
    p = {
        "id": iid,
        "dataset": r["dataset"],
        "raw_text": r["raw_text"] if r["raw_text"] not in (None, "None") else "",
        "question": item_meta[iid]["q_clean"],
        "answer": item_meta[iid]["ans_text"],
        "top5_candidates": top5,
    }
    packets.append(p)
    lines.append(f"=== [{i}] {iid} ===")
    if p["raw_text"]:
        lines.append("RAW: " + p["raw_text"][:800].replace("\n", " "))
    q = p["question"]
    if q.get("stem"):
        lines.append("STEM: " + q["stem"].replace("\n", " "))
    if q.get("stimuli"):
        lines.append("STIMULI: " + json.dumps(q["stimuli"], ensure_ascii=False)[:800])
    if q.get("bogi"):
        lines.append("BOGI: " + json.dumps(q["bogi"], ensure_ascii=False))
    if q.get("choices"):
        lines.append("CHOICES: " + json.dumps(q["choices"], ensure_ascii=False)[:300])
    lines.append("CANDS: " + " | ".join(f"{c['std_id']}({c['score']}{'*' if c['trigger_added'] else ''})" for c in top5))
    lines.append("")

with open(os.path.join(OUT_DIR, "turn22_step1_packets.json"), "w", encoding="utf-8") as f:
    json.dump(packets, f, ensure_ascii=False, indent=2)
with open(os.path.join(OUT_DIR, "turn22_step1_compact.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("Wrote turn22:", len(packets), "lines:", len(lines))
