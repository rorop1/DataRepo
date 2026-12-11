import json
import sqlite3

DB_PATH = r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db"
STD_PATH = r"C:\Data\02_curriculum\standards\standards_enriched.json"
PKT_PATH = r"C:\Data\retag_pilot\batch1_50_step1_packets.json"
RET_PATH = r"C:\Data\retag_pilot\batch1_50_step2_retagged.json"
OUT_PATH = r"C:\Data\retag_pilot\batch1_50_eval_report.json"

with open(STD_PATH, "r", encoding="utf-8") as f:
    stds = {s["id"]: s for s in json.load(f)}
valid_stds = set(stds.keys())
valid_discs = {"물", "화", "생", "지", "2-03"}

with open(PKT_PATH, "r", encoding="utf-8") as f:
    packets = {p["id"]: p for p in json.load(f)}

with open(RET_PATH, "r", encoding="utf-8") as f:
    retagged = json.load(f)

schema_errors = []
for r in retagged:
    qid = r.get("id")
    po = r.get("primary_ordered", [])
    sec = r.get("secondary", [])
    disc = r.get("discipline", [])
    ev = r.get("evidence", "")
    if not qid or qid not in packets:
        schema_errors.append(f"{qid}: missing or unknown id")
    if not po or not all(c in valid_stds for c in po):
        schema_errors.append(f"{qid}: invalid primary_ordered {po}")
    if not all(c in valid_stds for c in sec):
        schema_errors.append(f"{qid}: invalid secondary {sec}")
    if set(po) & set(sec):
        schema_errors.append(f"{qid}: overlap between primary and secondary")
    if not disc or not all(d in valid_discs for d in disc):
        schema_errors.append(f"{qid}: invalid discipline {disc}")
    if not ev or len(ev) < 5:
        schema_errors.append(f"{qid}: missing/short evidence")

p0_hit = 0
all_p_hit = 0
all_ps_hit = 0
misses = []
multi_disc = []
borrowing_flags = []

for r in retagged:
    qid = r["id"]
    pkt = packets[qid]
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
        missing_p = [c for c in po if c not in cand_codes]
        missing_s = [c for c in sec if c not in cand_codes]
        misses.append({
            "id": qid,
            "missing_primary": missing_p,
            "missing_secondary": missing_s,
            "cands": [f"{c['std_id']}({c['score']}{'*' if c.get('trigger_added') else ''})" for c in pkt["top5_candidates"]],
            "evidence": r["evidence"]
        })

    if len(r["discipline"]) >= 2:
        multi_disc.append({
            "id": qid,
            "discipline": r["discipline"],
            "primary_ordered": po,
            "secondary": sec,
            "evidence": r["evidence"]
        })
        if len(po) == 1 and not sec and po[0] not in ("10통과1-02-05", "10통과2-02-04") and not po[0].startswith("10통과2-03-"):
            borrowing_flags.append(qid)

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
diffs = []
for r in retagged:
    qid = r["id"]
    row = cur.execute(
        "SELECT standard_ids_json, secondary_standard_ids_json, block_a_json FROM v_items_full WHERE id = ?",
        (qid,)
    ).fetchone()
    old_p = json.loads(row[0]) if row[0] else []
    old_s = json.loads(row[1]) if row[1] else []
    old_ba = json.loads(row[2]) if row[2] else {}
    if isinstance(old_ba, dict):
        old_d = old_ba.get("discipline", [])
    else:
        old_d = None
    disc_changed = (old_d is not None and set(old_d) != set(r["discipline"]))
    if old_p != r["primary_ordered"] or set(old_s) != set(r["secondary"]) or disc_changed:
        diffs.append({
            "id": qid,
            "old_p": old_p, "new_p": r["primary_ordered"],
            "old_s": old_s, "new_s": r["secondary"],
            "old_d": old_d, "new_d": r["discipline"],
            "evidence": r["evidence"]
        })
conn.close()

report = {
    "total_items": len(retagged),
    "schema_errors": schema_errors,
    "stage1_primary0_capture": f"{p0_hit}/{len(retagged)} ({p0_hit/len(retagged)*100:.1f}%)",
    "stage1_all_primary_capture": f"{all_p_hit}/{len(retagged)} ({all_p_hit/len(retagged)*100:.1f}%)",
    "stage1_all_primary_and_secondary_capture": f"{all_ps_hit}/{len(retagged)} ({all_ps_hit/len(retagged)*100:.1f}%)",
    "stage1_misses": misses,
    "multi_discipline_items": multi_disc,
    "borrowing_flags": borrowing_flags,
    "old_db_diff_count": len(diffs),
    "old_db_diffs": diffs
}

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

print("=== BATCH 1 (50 ITEMS) EVAL SUMMARY ===")
print("Total:", len(retagged))
print("Schema errors:", len(schema_errors))
print("Stage1 primary[0] capture:", report["stage1_primary0_capture"])
print("Stage1 all primary capture:", report["stage1_all_primary_capture"])
print("Stage1 all primary+secondary capture:", report["stage1_all_primary_and_secondary_capture"])
print("Stage1 misses:", len(misses))
for m in misses:
    print("  MISS:", m["id"], "P:", m["missing_primary"], "S:", m["missing_secondary"], "| CANDS:", m["cands"])
print("Multi-discipline count:", len(multi_disc), "| Borrowing flags:", borrowing_flags)
for md in multi_disc:
    print("  MULTI-DISC:", md["id"], md["discipline"], md["primary_ordered"], md["secondary"])
print("Diffs vs old DB:", len(diffs))
for d in diffs:
    print(f"  DIFF {d['id']}: P {d['old_p']}->{d['new_p']} | S {d['old_s']}->{d['new_s']} | D {d['old_d']}->{d['new_d']}")
