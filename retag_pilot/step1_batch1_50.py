import json
import os
import random
import sqlite3
from collections import defaultdict

from step1_candidates import (
    DB_PATH,
    STD_PATH,
    OUT_DIR,
    TURN22_IDS,
    TRIGGER_RULES,
    build_vocab,
    cosine_sim,
    extract_question_text,
    span_consuming_match,
    tfidf_vectors,
)


def main():
    excluded_ids = set(TURN22_IDS)
    for fn in ["pilot50_old_labels.json", "pilot35_old_labels.json"]:
        with open(os.path.join(OUT_DIR, fn), encoding="utf-8") as f:
            excluded_ids |= set(json.load(f).keys())
    with open(os.path.join(OUT_DIR, "pilot40_step1_packets.json"), encoding="utf-8") as f:
        excluded_ids |= {p["id"] for p in json.load(f)}

    with open(STD_PATH, encoding="utf-8") as f:
        standards = json.load(f)

    term_to_canon, sorted_surface_terms, std_profiles = build_vocab(standards)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM v_items_full").fetchall()

    item_counters = {}
    item_meta = {}
    for r in rows:
        iid = r["id"]
        full_text, q_clean, ans_text = extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
        cnt = span_consuming_match(full_text, sorted_surface_terms, term_to_canon)
        item_counters[iid] = cnt
        item_meta[iid] = {
            "row": dict(r),
            "full_text": full_text,
            "q_clean": q_clean,
            "ans_text": ans_text,
        }

    combined_counters = dict(item_counters)
    for sid, sp in std_profiles.items():
        sc = span_consuming_match(sp["profile_text"], sorted_surface_terms, term_to_canon)
        for t in sp["terms"]:
            sc[t] += 1
        combined_counters[f"STD::{sid}"] = sc

    vecs = tfidf_vectors(combined_counters)
    std_vecs = {sid: vecs[f"STD::{sid}"] for sid in std_profiles}

    pool = [r for r in rows if r["id"] not in excluded_ids]
    by_domain = defaultdict(list)
    for r in pool:
        by_domain[r["domain_num"]].append(r)

    rng = random.Random(20261211)
    total_pool = len(pool)
    target_n = 50
    quotas = {d: max(1, round(target_n * len(items) / total_pool)) for d, items in sorted(by_domain.items())}
    while sum(quotas.values()) > target_n:
        max_d = max(quotas, key=lambda k: quotas[k])
        quotas[max_d] -= 1
    while sum(quotas.values()) < target_n:
        min_d = min(quotas, key=lambda k: quotas[k])
        quotas[min_d] += 1

    selected = []
    for d, items in sorted(by_domain.items()):
        items_sorted = sorted(items, key=lambda x: x["id"])
        rng.shuffle(items_sorted)
        selected.extend(items_sorted[: quotas[d]])
    selected = sorted(selected, key=lambda x: (x["domain_num"], x["id"]))

    packets = []
    zero_hits = 0

    for r in selected:
        iid = r["id"]
        iv = vecs[iid]
        if not iv:
            zero_hits += 1

        scores = sorted(((cosine_sim(iv, sv), sid) for sid, sv in std_vecs.items()), reverse=True)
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

        packets.append({
            "id": iid,
            "dataset": r["dataset"],
            "raw_text": r["raw_text"] if r["raw_text"] not in (None, "None") else "",
            "question": item_meta[iid]["q_clean"],
            "answer": item_meta[iid]["ans_text"],
            "matched_concepts_top8": [t for t, _ in item_counters[iid].most_common(8)],
            "top5_candidates": top5,
        })

    with open(os.path.join(OUT_DIR, "batch1_50_step1_packets.json"), "w", encoding="utf-8") as f:
        json.dump(packets, f, ensure_ascii=False, indent=2)

    lines = []
    for i, p in enumerate(packets, 1):
        lines.append(f"=== [{i}] {p['id']} ({p['dataset']}) ===")
        if p["raw_text"]:
            lines.append("RAW: " + p["raw_text"][:1000].replace("\n", " "))
        q = p["question"]
        if q.get("stem"):
            lines.append("STEM: " + q["stem"].replace("\n", " "))
        if q.get("stimuli"):
            lines.append("STIMULI: " + json.dumps(q["stimuli"], ensure_ascii=False)[:1000])
        if q.get("bogi"):
            lines.append("BOGI: " + json.dumps(q["bogi"], ensure_ascii=False))
        if q.get("choices"):
            lines.append("CHOICES: " + json.dumps(q["choices"], ensure_ascii=False)[:400])
        lines.append("ANS: " + str(p["answer"])[:200])
        lines.append("CONCEPTS: " + ", ".join(p["matched_concepts_top8"]))
        cands = [f"{c['std_id']}({c['score']}{'*' if c['trigger_added'] else ''})" for c in p["top5_candidates"]]
        lines.append("CANDS: " + " | ".join(cands))
        lines.append("")

    with open(os.path.join(OUT_DIR, "batch1_50_step1_compact.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Excluded: {len(excluded_ids)}, Pool: {total_pool}, Sampled: {len(packets)}, Zero-hit: {zero_hits}, Quotas: {dict(sorted(quotas.items()))}, Lines: {len(lines)}")


if __name__ == "__main__":
    main()
