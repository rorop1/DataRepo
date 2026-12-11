import glob
import json
import os
from collections import Counter

OUT_DIR = r"C:\Data\retag_pilot\audit_v22"
RETAG_PATH = r"C:\Data\retag_pilot\retagged_287_v22.json"

with open(RETAG_PATH, encoding="utf-8") as f:
    retagged_ids = {x["id"] for x in json.load(f)}

files = sorted(glob.glob(os.path.join(OUT_DIR, "audit_result_*.json")))
print(f"Found {len(files)} result files:")

all_items = []
batch_stats = []
for fp in files:
    with open(fp, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", [])
    vc = Counter(x.get("verdict") for x in items)
    batch_stats.append((os.path.basename(fp), len(items), vc["OK"], vc["MINOR"], vc["ERROR"]))
    for it in items:
        it["_batch"] = data.get("batch")
        all_items.append(it)

for fn, n, ok, mn, er in batch_stats:
    print(f"  {fn}: total={n} | OK={ok}, MINOR={mn}, ERROR={er}")

seen_ids = {x["id"] for x in all_items}
missing = sorted(retagged_ids - seen_ids)
extra = sorted(seen_ids - retagged_ids)
print(f"\nTotal audited: {len(all_items)} (unique={len(seen_ids)}), missing={len(missing)}, extra={len(extra)}")
if missing:
    print("Missing IDs:", missing)

vc_total = Counter(x.get("verdict") for x in all_items)
print(f"TOTAL VERDICTS: OK={vc_total['OK']}, MINOR={vc_total['MINOR']}, ERROR={vc_total['ERROR']}")

issue_counts = Counter()
for x in all_items:
    if x.get("verdict") in ("ERROR", "MINOR"):
        for itype in (x.get("issue_types") or []):
            issue_counts[itype] += 1
print("Issue types:", dict(issue_counts.most_common()))

# Save consolidated JSON
consolidated = {
    "total_reviewed": len(all_items),
    "unique_ids": len(seen_ids),
    "summary": {
        "OK": vc_total["OK"],
        "MINOR": vc_total["MINOR"],
        "ERROR": vc_total["ERROR"],
        "issue_type_counts": dict(issue_counts.most_common()),
    },
    "errors": [x for x in all_items if x.get("verdict") == "ERROR"],
    "minors": [x for x in all_items if x.get("verdict") == "MINOR"],
    "all_items": all_items,
}
cons_path = os.path.join(OUT_DIR, "audit_consolidated_287.json")
with open(cons_path, "w", encoding="utf-8") as f:
    json.dump(consolidated, f, ensure_ascii=False, indent=2)

print("\n=== ERRORS ===")
for x in consolidated["errors"]:
    cur = x.get("current_tag") or {}
    rec = x.get("recommended_tag") or {}
    print(f"[B{x['_batch']:02d}] {x['id']} | types={x.get('issue_types')}")
    print(f"  CUR: P={cur.get('primary_ordered')} S={cur.get('secondary')} D={cur.get('discipline')}")
    print(f"  REC: P={rec.get('primary_ordered')} S={rec.get('secondary')} D={rec.get('discipline')}")
    print(f"  WHY: {x.get('reason')}")

print("\n=== MINORS ===")
for x in consolidated["minors"]:
    cur = x.get("current_tag") or {}
    rec = x.get("recommended_tag") or {}
    print(f"[B{x['_batch']:02d}] {x['id']} | types={x.get('issue_types')}")
    print(f"  CUR: P={cur.get('primary_ordered')} S={cur.get('secondary')} D={cur.get('discipline')}")
    print(f"  REC: P={rec.get('primary_ordered')} S={rec.get('secondary')} D={rec.get('discipline')}")
    print(f"  WHY: {x.get('reason')}")
