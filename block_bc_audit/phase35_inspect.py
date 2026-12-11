import json, sqlite3
from pathlib import Path
from collections import Counter

DB = Path(r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db")
MASTER = Path(r"C:\Data\block_bc_audit\pilot_75_v3_master.json")

conn = sqlite3.connect(DB)
cur = conn.cursor()
tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print("TABLES:", tables)
for t in tables:
    cols = [r[1] for r in cur.execute(f"PRAGMA table_info({t})").fetchall()]
    print(f"  {t}: {cols}")

with open(MASTER, encoding="utf-8") as f:
    m = json.load(f)
print("MASTER count:", len(m))
print("Pat dist:", Counter(r["gold_pat_6way"] for r in m))
print("Hops dist:", Counter(r["gold_hops"] for r in m))

sample_id = m[0]["id"]
row = cur.execute("SELECT * FROM items WHERE id = ?", (sample_id,)).fetchone()
cols = [r[1] for r in cur.execute("PRAGMA table_info(items)").fetchall()]
rec = dict(zip(cols, row))
for k, v in rec.items():
    s = str(v)
    print(f"  {k}: {s[:180]!r}")
