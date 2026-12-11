import json
import sqlite3
from collections import Counter

for fn in ["pilot50_step2_retagged.json", "pilot35_step2_retagged.json"]:
    with open(r"C:\Data\retag_pilot\\" + fn, encoding="utf-8") as f:
        data = json.load(f)
    multi = [x for x in data if len(x["discipline"]) >= 2]
    print(f"=== {fn}: {len(multi)}/{len(data)} multi-discipline ===")
    for x in multi:
        print(f"  {x['id']} | prim={x['primary_ordered']} sec={x['secondary']} | disc={x['discipline']} | {x['evidence']}")

conn = sqlite3.connect(r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db")
rows = conn.execute("SELECT id, standard_ids_json, block_a_json FROM v_items_full").fetchall()
disc_names = ["물", "화", "생", "지", "2-03"]
c = Counter()
for r in rows:
    ba = json.loads(r[2])
    d = tuple(disc_names[i] for i, v in enumerate(ba[-5:]) if v > 0)
    if len(d) >= 2:
        p = tuple(json.loads(r[1]))
        c[(p, d)] += 1
print("=== DB 287 multi-disc top patterns ===")
for (p, d), cnt in c.most_common(15):
    print(f"  {cnt:2d}x prim={list(p)} disc={list(d)}")
