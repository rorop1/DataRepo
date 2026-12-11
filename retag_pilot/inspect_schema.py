import sqlite3, json

db_path = r'C:\Data\01_datasets\vectors\v2\unified_v2_287.db'
conn = sqlite3.connect(db_path)
cur = conn.cursor()
tables = cur.execute("SELECT name, type FROM sqlite_master").fetchall()
print("TABLES:", tables)
for t, typ in tables:
    if typ in ('table', 'view'):
        cols = [r[1] for r in cur.execute(f"PRAGMA table_info({t})").fetchall()]
        cnt = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"{typ.upper()} {t} ({cnt} rows): {cols}")

row = cur.execute("SELECT * FROM v_items_full LIMIT 1").fetchone()
cols = [r[1] for r in cur.execute("PRAGMA table_info(v_items_full)").fetchall()]
for c, v in zip(cols, row):
    s = str(v)
    print(f"  {c}: {s[:120]!r}")

std_path = r'C:\Data\02_curriculum\standards\standards_enriched.json'
std = json.load(open(std_path, encoding='utf-8'))
print("STD_TYPE:", type(std).__name__, "LEN:", len(std))
if isinstance(std, dict):
    k0 = list(std.keys())[0]
    print("STD_FIRST_KEY:", k0, "TYPE:", type(std[k0]).__name__)
    if isinstance(std[k0], dict):
        print("STD_KEYS:", list(std[k0].keys()))
        if 'ring_concepts' in std[k0]:
            print("RING_CONCEPTS_SAMPLE:", std[k0]['ring_concepts'][:2])
        if 'core_propositions' in std[k0]:
            print("CORE_PROPS_SAMPLE:", std[k0]['core_propositions'][:2])
elif isinstance(std, list):
    print("STD_KEYS:", list(std[0].keys()))
