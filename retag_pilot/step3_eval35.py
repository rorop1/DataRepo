import json
from collections import Counter

with open(r"C:\Data\retag_pilot\pilot35_step1_packets.json", encoding="utf-8") as f:
    packets = {p["id"]: p for p in json.load(f)}
with open(r"C:\Data\retag_pilot\pilot35_old_labels.json", encoding="utf-8") as f:
    old_labels = json.load(f)
with open(r"C:\Data\retag_pilot\pilot35_step2_retagged.json", encoding="utf-8") as f:
    retagged = json.load(f)
with open(r"C:\Data\02_curriculum\standards\standards_enriched.json", encoding="utf-8") as f:
    valid_stds = {s["standard_code"].strip().strip("[]") for s in json.load(f)}

diffs = []
stats = Counter()
stage1_hit_all_new_prim = 0
stage1_hit_new_p0 = 0
stage1_misses = []
schema_errors = []

for item in retagged:
    iid = item["id"]
    p_new = item["primary_ordered"]
    s_new = item["secondary"]
    d_new = set(item["discipline"])

    old = old_labels[iid]
    p_old = old["primary_old"]
    s_old = old["secondary_old"]
    d_old = set(old["discipline_old"])

    for code in p_new + s_new:
        if code not in valid_stds:
            schema_errors.append((iid, f"invalid_std:{code}"))
    if not p_new:
        schema_errors.append((iid, "empty_primary"))

    cand_ids = {c["std_id"] for c in packets[iid]["top5_candidates"]}
    if p_new[0] in cand_ids:
        stage1_hit_new_p0 += 1
    else:
        stage1_misses.append((iid, p_new[0], [c["std_id"] for c in packets[iid]["top5_candidates"]]))
    if all(c in cand_ids for c in p_new):
        stage1_hit_all_new_prim += 1

    old_p0 = p_old[0] if p_old else None
    new_p0 = p_new[0]
    tags = []
    if p_old == p_new and s_old == s_new and d_old == d_new:
        tags.append("EXACT_MATCH")
    else:
        if p_old != p_new:
            if set(p_old) == set(p_new):
                tags.append("PRIM_ORDER_FIX")
            elif old_p0 in s_new or new_p0 in s_old:
                tags.append("PRIM_SEC_SWAP")
            else:
                tags.append("PRIM_CHANGED")
        if set(s_old) != set(s_new) and "PRIM_SEC_SWAP" not in tags:
            tags.append("SEC_CHANGED")
        if d_old != d_new:
            tags.append("DISC_CHANGED")

    for t in tags:
        stats[t] += 1

    if tags != ["EXACT_MATCH"]:
        diffs.append({
            "id": iid,
            "tags": tags,
            "old": {"prim": p_old, "sec": s_old, "disc": sorted(d_old)},
            "new": {"prim": p_new, "sec": s_new, "disc": sorted(d_new)},
            "evidence": item["evidence"],
        })

report = {
    "total": len(retagged),
    "schema_errors": schema_errors,
    "stage1_capture_new_p0": f"{stage1_hit_new_p0}/{len(retagged)}",
    "stage1_capture_all_new_prim": f"{stage1_hit_all_new_prim}/{len(retagged)}",
    "stage1_misses": stage1_misses,
    "diff_stats": dict(stats),
    "changed_count": len(diffs),
    "diffs": diffs,
}

with open(r"C:\Data\retag_pilot\pilot35_eval_report.json", "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

print("TOTAL:", report["total"])
print("SCHEMA_ERRORS:", len(schema_errors))
print("STAGE1_CAPTURE_NEW_P0:", report["stage1_capture_new_p0"])
print("STAGE1_CAPTURE_ALL_NEW_PRIM:", report["stage1_capture_all_new_prim"])
print("STAGE1_MISSES:", stage1_misses)
print("DIFF_STATS:", report["diff_stats"])
print("CHANGED_COUNT:", report["changed_count"])
for d in diffs:
    print(f"- {d['id']} {d['tags']}: OLD={d['old']} -> NEW={d['new']} | {d['evidence']}")
