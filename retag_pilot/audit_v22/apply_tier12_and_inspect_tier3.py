import json
import os
import sqlite3
import sys

sys.path.insert(0, r"C:\Data\retag_pilot")
import step1_candidates as sc

DB_PATH = r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db"
STD_PATH = r"C:\Data\02_curriculum\standards\standards_enriched.json"
V22_PATH = r"C:\Data\retag_pilot\retagged_287_v22.json"
V23_PATH = r"C:\Data\retag_pilot\retagged_287_v23.json"
AUDIT_PATH = r"C:\Data\retag_pilot\audit_v22\audit_consolidated_287.json"
EVAL_OUT = r"C:\Data\retag_pilot\audit_v22\v23_eval_report.json"

TIER1_IDS = {
    "kice-2028-sample-21",
    "kice-2028-sample-06",
    "kice-2028-sample-09",
    "mock-2026-06-g2-25",
    "mock-2025-10-g1-01",
    "mock-2025-06-g1-04",
    "mock-2026-06-g1-06",
    "mock-2026-06-g1-23",
    "mock-2026-03-g2-11",
    "mock-2026-09-g2-22",
    "mock-2026-10-g2-13",
}

TIER2_IDS = {
    "mock-2025-06-g1-25",
    "mock-2026-06-g2-03",
    "mock-2026-10-g2-02",
    "mock-2026-06-g1-21",
    "mock-2026-10-g2-06",
    "mock-2026-10-g2-07",
    "kice-2028-draft-09",
    "mock-2026-03-g2-19",
    "mock-2026-06-g1-16",
    "kice-2028-sample-14",
    "mock-2025-06-g1-11",
}

APPLY_IDS = TIER1_IDS | TIER2_IDS

TIER3_IDS = [
    "mock-2026-06-g2-22",
    "mock-2026-09-g2-02",
    "kice-2028-draft-11",
    "mock-2026-09-g2-11",
]

with open(V22_PATH, encoding="utf-8") as f:
    v22_list = json.load(f)

with open(AUDIT_PATH, encoding="utf-8") as f:
    audit = json.load(f)

audit_map = {x["id"]: x for x in (audit["errors"] + audit["minors"])}

# Apply Tier 1 + Tier 2
v23_list = []
applied_changes = []
for item in v22_list:
    iid = item["id"]
    new_item = dict(item)
    if iid in APPLY_IDS:
        rec = audit_map[iid]["recommended_tag"]
        old_snap = {
            "primary_ordered": item["primary_ordered"],
            "secondary": item["secondary"],
            "discipline": item["discipline"],
        }
        new_item["primary_ordered"] = rec["primary_ordered"]
        new_item["secondary"] = rec["secondary"]
        new_item["discipline"] = rec["discipline"]
        new_item["evidence"] = audit_map[iid]["reason"]
        applied_changes.append({
            "id": iid,
            "tier": "Tier 1" if iid in TIER1_IDS else "Tier 2",
            "old": old_snap,
            "new": rec,
        })
    v23_list.append(new_item)

with open(V23_PATH, "w", encoding="utf-8") as f:
    json.dump(v23_list, f, ensure_ascii=False, indent=2)

# Validate V23
with open(STD_PATH, encoding="utf-8") as f:
    standards = json.load(f)
valid_codes = {sc.norm_std_id(s["standard_code"]) for s in standards}
valid_disc = {"물", "화", "생", "지", "2-03"}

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

schema_errors = []
borrowing_flags = []
hits_p0 = 0
hits_all_p = 0
hits_all_ps = 0
misses = []

for it in v23_list:
    iid = it["id"]
    p = it["primary_ordered"]
    s = it["secondary"]
    d = it["discipline"]
    if not p or any(c not in valid_codes for c in p + s) or set(p) & set(s) or not d or any(x not in valid_disc for x in d):
        schema_errors.append(iid)
    if len(p) == 1 and len(s) == 0 and len(d) >= 2:
        if p[0] not in ("10통과1-02-05", "10통과2-02-04") and not p[0].startswith("10통과2-03-"):
            borrowing_flags.append(iid)

    iv = vecs[iid]
    ft = item_texts[iid]
    scores = sorted(((sc.cosine_sim(iv, sv), sid) for sid, sv in std_vecs.items()), reverse=True)
    cands = [sid for _, sid in scores[:5]]
    for sid, kws in sc.TRIGGER_RULES.items():
        if any(kw in ft for kw in kws) and sid not in cands:
            cands.append(sid)

    if p[0] in cands:
        hits_p0 += 1
    if all(c in cands for c in p):
        hits_all_p += 1
    if all(c in cands for c in p + s):
        hits_all_ps += 1
    else:
        misses.append({"id": iid, "missed": [c for c in p + s if c not in cands], "cands": cands})

eval_report = {
    "total_items": len(v23_list),
    "applied_count": len(applied_changes),
    "tier1_applied": sum(1 for x in applied_changes if x["tier"] == "Tier 1"),
    "tier2_applied": sum(1 for x in applied_changes if x["tier"] == "Tier 2"),
    "schema_errors": schema_errors,
    "borrowing_flags": borrowing_flags,
    "stage1_capture": {
        "primary0": f"{hits_p0}/{len(v23_list)}",
        "all_primary": f"{hits_all_p}/{len(v23_list)}",
        "all_ps": f"{hits_all_ps}/{len(v23_list)}",
        "misses": misses,
    },
    "applied_changes": applied_changes,
}
with open(EVAL_OUT, "w", encoding="utf-8") as f:
    json.dump(eval_report, f, ensure_ascii=False, indent=2)

print("=== V2.3 BUILD & EVAL ===")
print(f"Saved: {V23_PATH} ({len(v23_list)} items)")
print(f"Applied: {len(applied_changes)} (Tier1={eval_report['tier1_applied']}, Tier2={eval_report['tier2_applied']})")
print(f"Schema errors: {len(schema_errors)}, Borrowing flags: {len(borrowing_flags)}")
print(f"Stage 1 capture: P[0]={hits_p0}/287, all_P={hits_all_p}/287, all_P+S={hits_all_ps}/287")
print(f"Stage 1 misses: {misses}")

print("\n=== TIER 3 FULL DETAILS ===")
for tid in TIER3_IDS:
    q = json.loads(rows[tid]["question_json"])
    a = rows[tid]["answer_json"]
    au = audit_map[tid]
    print(f"\n--- {tid} ---")
    print("STEM:", q.get("stem"))
    print("STIMULI:", json.dumps(q.get("stimuli"), ensure_ascii=False))
    print("FIG_DESC:", q.get("figure_description"))
    print("BOGI:", json.dumps(q.get("bogi"), ensure_ascii=False))
    print("ANSWER:", a)
    print("CURRENT:", au["current_tag"]["primary_ordered"], au["current_tag"]["secondary"], au["current_tag"]["discipline"])
    print("PROPOSED:", au["recommended_tag"]["primary_ordered"], au["recommended_tag"]["secondary"], au["recommended_tag"]["discipline"])
