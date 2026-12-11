import json
import math
import os
import sqlite3

DB_PATH = r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db"
RETAG_PATH = r"C:\Data\retag_pilot\retagged_287_v22.json"
STD_PATH = r"C:\Data\02_curriculum\standards\standards_enriched.json"
OUT_DIR = r"C:\Data\retag_pilot\audit_v22"
os.makedirs(OUT_DIR, exist_ok=True)

with open(RETAG_PATH, encoding="utf-8") as f:
    retagged_list = json.load(f)
retagged_map = {item["id"]: item for item in retagged_list}

with open(STD_PATH, encoding="utf-8") as f:
    stds = json.load(f)

std_ref = []
for s in stds:
    ci = s.get("core_indicators") or {}
    props = [p.get("proposition", "") for p in (ci.get("core_propositions") or [])]
    std_ref.append({
        "code": s["standard_code"].strip().strip("[]"),
        "text": s.get("standard_text", ""),
        "keywords": ci.get("curriculum_keywords") or [],
        "core_propositions": props,
    })

std_ref_path = os.path.join(OUT_DIR, "standards_ref.json")
with open(std_ref_path, "w", encoding="utf-8") as f:
    json.dump(std_ref, f, ensure_ascii=False, indent=2)

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = conn.execute(
    "SELECT id, question_json, answer_json FROM v_items_full ORDER BY id"
).fetchall()

items = []
for r in rows:
    iid = r["id"]
    q_obj = json.loads(r["question_json"])
    try:
        a_obj = json.loads(r["answer_json"]) if r["answer_json"] else None
    except Exception:
        a_obj = r["answer_json"]
    items.append({
        "id": iid,
        "question_json": q_obj,
        "answer_json": a_obj,
        "current_tag": retagged_map.get(iid),
    })

num_batches = 8
batch_size = math.ceil(len(items) / num_batches)
summary = []
for b in range(num_batches):
    chunk = items[b * batch_size : (b + 1) * batch_size]
    bpath = os.path.join(OUT_DIR, f"batch_{b+1:02d}.json")
    with open(bpath, "w", encoding="utf-8") as f:
        json.dump(chunk, f, ensure_ascii=False, indent=2)
    size_kb = os.path.getsize(bpath) / 1024
    summary.append((b + 1, len(chunk), round(size_kb, 1), chunk[0]["id"], chunk[-1]["id"]))

print(f"Total items: {len(items)}, standards_ref.json: {os.path.getsize(std_ref_path)/1024:.1f} KB")
for idx, cnt, kb, first_id, last_id in summary:
    print(f"batch_{idx:02d}.json: {cnt} items, {kb} KB ({first_id} .. {last_id})")
