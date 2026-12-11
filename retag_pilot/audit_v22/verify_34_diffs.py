import json
import os
import sqlite3
import sys

sys.path.insert(0, r"C:\Data\retag_pilot")
import step1_candidates as sc

DB_PATH = r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db"
STD_PATH = r"C:\Data\02_curriculum\standards\standards_enriched.json"
AUDIT_PATH = r"C:\Data\retag_pilot\audit_v22\audit_consolidated_287.json"
OUT_PATH = r"C:\Data\retag_pilot\audit_v22\verify_34_diffs_report.json"

with open(STD_PATH, encoding="utf-8") as f:
    standards = json.load(f)
std_map = {sc.norm_std_id(s["standard_code"]): s for s in standards}

term_to_canon, sorted_surface_terms, std_profiles = sc.build_vocab(standards)

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}

item_counters = {}
item_texts = {}
for iid, r in rows.items():
    ft, _, _ = sc.extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
    item_counters[iid] = sc.span_consuming_match(ft, sorted_surface_terms, term_to_canon)
    item_texts[iid] = ft

combined = dict(item_counters)
for sid, sp in std_profiles.items():
    c = sc.span_consuming_match(sp["profile_text"], sorted_surface_terms, term_to_canon)
    for t in sp["terms"]:
        c[t] += 1
    combined[f"STD::{sid}"] = c

vecs = sc.tfidf_vectors(combined)
std_vecs = {sid: vecs[f"STD::{sid}"] for sid in std_profiles}

with open(AUDIT_PATH, encoding="utf-8") as f:
    audit = json.load(f)

flagged = audit["errors"] + audit["minors"]
report = []

for x in flagged:
    iid = x["id"]
    iv = vecs[iid]
    ft = item_texts[iid]
    scores = sorted(((sc.cosine_sim(iv, sv), sid) for sid, sv in std_vecs.items()), reverse=True)
    rank_map = {sid: (rank + 1, round(score, 4)) for rank, (score, sid) in enumerate(scores)}

    # Trigger hits
    trig_hits = {}
    for sid, kws in sc.TRIGGER_RULES.items():
        hits = [kw for kw in kws if kw in ft]
        if hits:
            trig_hits[sid] = hits

    cur = x["current_tag"]
    rec = x["recommended_tag"]
    involved = []
    for s in (cur["primary_ordered"] + cur["secondary"] + rec["primary_ordered"] + rec["secondary"]):
        if s not in involved:
            involved.append(s)

    std_evidence = {}
    for sid in involved:
        sv = std_vecs.get(sid, {})
        shared_terms = sorted(
            ((iv[t] * sv[t], t) for t in iv if t in sv),
            reverse=True
        )[:8]
        s_obj = std_map.get(sid, {})
        props = [p.get("proposition", "") for p in ((s_obj.get("core_indicators") or {}).get("core_propositions") or [])]
        std_evidence[sid] = {
            "tfidf_rank": rank_map[sid][0],
            "tfidf_score": rank_map[sid][1],
            "trigger_hits": trig_hits.get(sid, []),
            "shared_terms": [t for _, t in shared_terms],
            "standard_text": s_obj.get("standard_text", ""),
            "discipline_meta": s_obj.get("discipline") or s_obj.get("domain") or "",
            "core_propositions": props,
        }

    q_obj = json.loads(rows[iid]["question_json"])
    entry = {
        "id": iid,
        "verdict": x["verdict"],
        "issue_types": x.get("issue_types", []),
        "cur": {"P": cur["primary_ordered"], "S": cur["secondary"], "D": cur["discipline"]},
        "rec": {"P": rec["primary_ordered"], "S": rec["secondary"], "D": rec["discipline"]},
        "audit_reason": x.get("reason", ""),
        "top5_tfidf": [(sid, round(sc_val, 4)) for sc_val, sid in scores[:5]],
        "involved_standards": std_evidence,
        "bogi": q_obj.get("bogi") or [],
        "stem": q_obj.get("stem") or "",
        "fig_desc": (q_obj.get("figure_description") or "")[:300],
    }
    report.append(entry)

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

# Print compact diagnostic summary
for e in report:
    print(f"[{e['verdict']}] {e['id']}")
    print(f"  CUR: P={e['cur']['P']} S={e['cur']['S']} D={e['cur']['D']}")
    print(f"  REC: P={e['rec']['P']} S={e['rec']['S']} D={e['rec']['D']}")
    print(f"  TOP5 TF-IDF: {e['top5_tfidf']}")
    for sid, ev in e["involved_standards"].items():
        print(f"    {sid}: rank={ev['tfidf_rank']}, score={ev['tfidf_score']}, trig={ev['trigger_hits']}, terms={ev['shared_terms'][:5]}")
    print(f"  WHY: {e['audit_reason']}")
