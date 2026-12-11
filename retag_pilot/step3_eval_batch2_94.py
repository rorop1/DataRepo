import json
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, r"C:\Data\retag_pilot")
from step1_candidates import (
    DB_PATH, STD_PATH, TRIGGER_RULES,
    build_vocab, cosine_sim, extract_question_text, span_consuming_match, tfidf_vectors
)

PKT_PATH = r"C:\Data\retag_pilot\batch2_94_step1_packets.json"
RET94_PATH = r"C:\Data\retag_pilot\batch2_94_step2_retagged.json"
RET193_PATH = r"C:\Data\retag_pilot\retagged_193_v21.json"
OUT94_PATH = r"C:\Data\retag_pilot\batch2_94_eval_report.json"
MASTER287_PATH = r"C:\Data\retag_pilot\retagged_287_v22.json"
MASTER_EVAL_PATH = r"C:\Data\retag_pilot\master_287_eval_report.json"

with open(STD_PATH, "r", encoding="utf-8") as f:
    standards = json.load(f)
valid_stds = {s["id"] for s in standards}
valid_discs = {"물", "화", "생", "지", "2-03"}

with open(PKT_PATH, "r", encoding="utf-8") as f:
    packets94 = {p["id"]: p for p in json.load(f)}

with open(RET94_PATH, "r", encoding="utf-8") as f:
    ret94 = json.load(f)

with open(RET193_PATH, "r", encoding="utf-8") as f:
    ret193 = json.load(f)


def validate_records(records, expected_ids=None):
    errors = []
    seen = set()
    for r in records:
        qid = r.get("id")
        po = r.get("primary_ordered", [])
        sec = r.get("secondary", [])
        disc = r.get("discipline", [])
        ev = r.get("evidence", "")
        if not qid:
            errors.append("missing id")
        if qid in seen:
            errors.append(f"{qid}: duplicate id")
        seen.add(qid)
        if expected_ids is not None and qid not in expected_ids:
            errors.append(f"{qid}: unexpected id")
        if not po or not all(c in valid_stds for c in po):
            errors.append(f"{qid}: invalid primary_ordered {po}")
        if not all(c in valid_stds for c in sec):
            errors.append(f"{qid}: invalid secondary {sec}")
        if set(po) & set(sec):
            errors.append(f"{qid}: overlap between primary and secondary")
        if not disc or not all(d in valid_discs for d in disc):
            errors.append(f"{qid}: invalid discipline {disc}")
        if not ev or len(ev) < 5:
            errors.append(f"{qid}: missing/short evidence")
    if expected_ids is not None:
        missing = set(expected_ids) - seen
        if missing:
            errors.append(f"missing expected ids: {sorted(missing)}")
    return errors


# --- LOAD DB ---
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}
conn.close()

# --- PART 1: BATCH 2 (94 ITEMS) EVAL ---
schema_errors_94 = validate_records(ret94, set(packets94.keys()))

p0_hit = 0
all_p_hit = 0
all_ps_hit = 0
misses_94 = []
multi_disc_94 = []
borrowing_flags_94 = []

for r in ret94:
    qid = r["id"]
    pkt = packets94[qid]
    cand_codes = {c["std_id"] for c in pkt["top5_candidates"]}
    po = r["primary_ordered"]
    sec = r["secondary"]

    if po[0] in cand_codes:
        p0_hit += 1
    if all(c in cand_codes for c in po):
        all_p_hit += 1
    if all(c in cand_codes for c in po + sec):
        all_ps_hit += 1
    else:
        misses_94.append({
            "id": qid,
            "missing_primary": [c for c in po if c not in cand_codes],
            "missing_secondary": [c for c in sec if c not in cand_codes],
            "cands": [f"{c['std_id']}({c['score']}{'*' if c.get('trigger_added') else ''})" for c in pkt["top5_candidates"]],
            "evidence": r["evidence"]
        })

    if len(r["discipline"]) >= 2:
        multi_disc_94.append({
            "id": qid,
            "discipline": r["discipline"],
            "primary_ordered": po,
            "secondary": sec,
            "evidence": r["evidence"]
        })
        if len(po) == 1 and not sec and po[0] not in ("10통과1-02-05", "10통과2-02-04") and not po[0].startswith("10통과2-03-"):
            borrowing_flags_94.append(qid)

diffs_94 = []
for r in ret94:
    qid = r["id"]
    row = rows[qid]
    old_p = json.loads(row["standard_ids_json"]) if row["standard_ids_json"] else []
    old_s = json.loads(row["secondary_standard_ids_json"]) if row["secondary_standard_ids_json"] else []
    old_ba = json.loads(row["block_a_json"]) if row["block_a_json"] else {}
    old_d = old_ba.get("discipline", []) if isinstance(old_ba, dict) else None
    disc_changed = (old_d is not None and set(old_d) != set(r["discipline"]))
    if old_p != r["primary_ordered"] or set(old_s) != set(r["secondary"]) or disc_changed:
        diffs_94.append({
            "id": qid,
            "old_p": old_p, "new_p": r["primary_ordered"],
            "old_s": old_s, "new_s": r["secondary"],
            "old_d": old_d, "new_d": r["discipline"],
            "evidence": r["evidence"]
        })

report_94 = {
    "total_items": len(ret94),
    "schema_errors": schema_errors_94,
    "stage1_primary0_capture": f"{p0_hit}/{len(ret94)} ({p0_hit/len(ret94)*100:.1f}%)",
    "stage1_all_primary_capture": f"{all_p_hit}/{len(ret94)} ({all_p_hit/len(ret94)*100:.1f}%)",
    "stage1_all_primary_and_secondary_capture": f"{all_ps_hit}/{len(ret94)} ({all_ps_hit/len(ret94)*100:.1f}%)",
    "stage1_misses": misses_94,
    "multi_discipline_items": multi_disc_94,
    "borrowing_flags": borrowing_flags_94,
    "old_db_diff_count": len(diffs_94),
    "old_db_diffs": diffs_94
}

with open(OUT94_PATH, "w", encoding="utf-8") as f:
    json.dump(report_94, f, ensure_ascii=False, indent=2)

# --- PART 2: MERGE & FULL 287-ITEM MASTER AUDIT ---
master_287 = sorted(ret193 + ret94, key=lambda x: x["id"])
with open(MASTER287_PATH, "w", encoding="utf-8") as f:
    json.dump(master_287, f, ensure_ascii=False, indent=2)

schema_errors_287 = validate_records(master_287, set(rows.keys()))

term_to_canon, sorted_surface_terms, std_profiles = build_vocab(standards)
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

m_p0 = 0
m_all_p = 0
m_all_ps = 0
m_misses = []
m_borrowing = []
m_diffs = 0
m_cand_counts = []
disc_counter = Counter()
p0_counter = Counter()
multi_p_count = 0
sec_count = 0

for r in master_287:
    qid = r["id"]
    row = rows[qid]
    scores = sorted(((cosine_sim(vecs[qid], sv), sid) for sid, sv in std_vecs.items()), reverse=True)
    cands = [sid for _, sid in scores[:5]]
    ft = item_texts[qid]
    for sid_trig, kws in TRIGGER_RULES.items():
        if any(kw in ft for kw in kws) and sid_trig not in cands:
            cands.append(sid_trig)
    m_cand_counts.append(len(cands))
    cand_codes = set(cands)

    po = r["primary_ordered"]
    sec = r["secondary"]
    if len(po) >= 2:
        multi_p_count += 1
    if sec:
        sec_count += 1
    p0_counter[po[0]] += 1
    for d in r["discipline"]:
        disc_counter[d] += 1

    if po[0] in cand_codes:
        m_p0 += 1
    if all(c in cand_codes for c in po):
        m_all_p += 1
    if all(c in cand_codes for c in po + sec):
        m_all_ps += 1
    else:
        m_misses.append({
            "id": qid,
            "missing_primary": [c for c in po if c not in cand_codes],
            "missing_secondary": [c for c in sec if c not in cand_codes],
            "cands": cands,
            "evidence": r["evidence"]
        })

    if len(r["discipline"]) >= 2 and len(po) == 1 and not sec:
        if po[0] not in ("10통과1-02-05", "10통과2-02-04") and not po[0].startswith("10통과2-03-"):
            m_borrowing.append(qid)

    old_p = json.loads(row["standard_ids_json"]) if row["standard_ids_json"] else []
    old_s = json.loads(row["secondary_standard_ids_json"]) if row["secondary_standard_ids_json"] else []
    old_ba = json.loads(row["block_a_json"]) if row["block_a_json"] else {}
    old_d = old_ba.get("discipline", []) if isinstance(old_ba, dict) else None
    disc_changed = (old_d is not None and set(old_d) != set(r["discipline"]))
    if old_p != po or set(old_s) != set(sec) or disc_changed:
        m_diffs += 1

master_report = {
    "total_items": len(master_287),
    "unique_ids": len({r["id"] for r in master_287}),
    "schema_errors": schema_errors_287,
    "borrowing_flags": m_borrowing,
    "stage1_v22_primary0_capture": f"{m_p0}/{len(master_287)} ({m_p0/len(master_287)*100:.1f}%)",
    "stage1_v22_all_primary_capture": f"{m_all_p}/{len(master_287)} ({m_all_p/len(master_287)*100:.1f}%)",
    "stage1_v22_all_ps_capture": f"{m_all_ps}/{len(master_287)} ({m_all_ps/len(master_287)*100:.1f}%)",
    "stage1_v22_avg_cands": round(sum(m_cand_counts) / len(m_cand_counts), 2),
    "stage1_v22_misses": m_misses,
    "multi_primary_items": multi_p_count,
    "has_secondary_items": sec_count,
    "old_db_diff_count": m_diffs,
    "discipline_counts": dict(disc_counter.most_common()),
    "primary0_standard_counts": dict(sorted(p0_counter.items()))
}

with open(MASTER_EVAL_PATH, "w", encoding="utf-8") as f:
    json.dump(master_report, f, ensure_ascii=False, indent=2)

print("=== BATCH 2 (94 ITEMS) EVAL SUMMARY ===")
print("Total:", len(ret94), "| Schema errors:", len(schema_errors_94))
if schema_errors_94:
    print("  Errors:", schema_errors_94)
print("Stage1 V2.2 primary[0]:", report_94["stage1_primary0_capture"])
print("Stage1 V2.2 all primary:", report_94["stage1_all_primary_capture"])
print("Stage1 V2.2 all P+S:", report_94["stage1_all_primary_and_secondary_capture"])
print("Stage1 misses:", len(misses_94))
for m in misses_94:
    print("  MISS:", m["id"], "P:", m["missing_primary"], "S:", m["missing_secondary"], "| CANDS:", m["cands"])
print("Multi-discipline:", len(multi_disc_94), "| Borrowing flags:", borrowing_flags_94)
print("Old DB diffs (94):", len(diffs_94))
for d in diffs_94:
    print(f"  DIFF {d['id']}: P {d['old_p']}->{d['new_p']} | S {d['old_s']}->{d['new_s']}")

print("\n=== MASTER 287-ITEM AUDIT (V2.2) ===")
print("Total:", master_report["total_items"], "| Unique:", master_report["unique_ids"], "| Schema errors:", len(schema_errors_287))
print("Borrowing flags:", m_borrowing)
print("Stage1 V2.2 primary[0]:", master_report["stage1_v22_primary0_capture"])
print("Stage1 V2.2 all primary:", master_report["stage1_v22_all_primary_capture"])
print("Stage1 V2.2 all P+S:", master_report["stage1_v22_all_ps_capture"])
print("Stage1 V2.2 avg cands:", master_report["stage1_v22_avg_cands"], "| Total misses:", len(m_misses))
print("Multi-primary items:", multi_p_count, "| Has secondary items:", sec_count)
print("Total Old DB diffs (287):", m_diffs)
print("Discipline counts:", master_report["discipline_counts"])
