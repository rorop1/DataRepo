import json, os, sys

STANDARDS_PATH = r"C:\Data\work\reference\rubric_json\v1\standards.json"
SHARDS_DIR = r"C:\Data\work\reference\rubric_json\v1\enriched_shards"
OUT_PATH = r"C:\Data\work\reference\rubric_json\v1\standards_enriched.json"

with open(STANDARDS_PATH, encoding="utf-8") as f:
    stds = json.load(f)

merged = []
missing = []
for s in stds:
    sid = s["id"]
    sp = os.path.join(SHARDS_DIR, f"{sid}.json")
    if not os.path.exists(sp):
        missing.append(sid)
        continue
    with open(sp, encoding="utf-8") as f:
        merged.append(json.load(f))

if missing:
    print(f"ERROR: Missing {len(missing)} shards: {missing}")
    sys.exit(1)

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(merged, f, ensure_ascii=False, indent=2)
print(f"Merged {len(merged)} standards -> {OUT_PATH}")
