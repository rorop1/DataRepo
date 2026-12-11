import json
import sqlite3
import sys
from collections import Counter, defaultdict

import numpy as np
from sklearn.metrics import silhouette_samples

sys.path.insert(0, r"C:\Data\retag_pilot")
import step1_candidates as s1

STD_PATH = r"C:\Data\02_curriculum\standards\standards_enriched.json"
DB_PATH = r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db"
RETAG_PATH = r"C:\Data\retag_pilot\retagged_287_v23.json"
REPORT_PATH = r"C:\Data\block_a_prime_eval\eval_3modes_report.json"

with open(STD_PATH, encoding="utf-8") as f:
    standards = json.load(f)
term_to_canon, sorted_surface_terms, _ = s1.build_vocab(standards)

# 1. Audit Alias Hijacking: short/generic alias mapped to unrelated compound canonical_term
hijacks = []
for al, canon in term_to_canon.items():
    if al != canon and ("·" in canon or "(" in canon or len(canon) >= len(al) + 5):
        if len(al) <= 4:
            hijacks.append((al, canon))

# Count how often each hijacked canonical_term fires across different domains/disciplines
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}
with open(RETAG_PATH, encoding="utf-8") as f:
    retagged = json.load(f)
retag_map = {r["id"]: r for r in retagged}

canon_to_stds = defaultdict(Counter)
canon_to_discs = defaultdict(Counter)
canon_df = Counter()
for iid, m in retag_map.items():
    r = rows[iid]
    ft, _, _ = s1.extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
    cnts = s1.span_consuming_match(ft, sorted_surface_terms, term_to_canon)
    for t in cnts:
        canon_df[t] += 1
        canon_to_stds[t][m["primary_ordered"][0]] += 1
        for d in m["discipline"]:
            canon_to_discs[t][d] += 1

print("=== 1. TF-IDF ALIAS HIJACKING / CROSS-DISCIPLINE LEAKAGE AUDIT ===")
suspicious = []
for al, canon in hijacks:
    df = canon_df[canon]
    n_discs = len(canon_to_discs[canon])
    n_stds = len(canon_to_stds[canon])
    if df >= 10 and n_discs >= 2:
        suspicious.append((df, n_discs, n_stds, al, canon, dict(canon_to_discs[canon])))
suspicious.sort(reverse=True)
seen_c = set()
shown = 0
for df, nd, ns, al, canon, ddist in suspicious:
    if canon in seen_c:
        continue
    seen_c.add(canon)
    als = [a for a, c in term_to_canon.items() if c == canon and a != canon]
    print(f"  df={df:3d} | discs={nd} {ddist} | stds={ns:2d} | canon='{canon}' <- aliases={als[:6]}")
    shown += 1
    if shown >= 20:
        break

print("\n=== 2. HIGH-DF GENERIC TERMS SURVIVING (<35% cutoff, df >= 35) ===")
for t, df in canon_df.most_common(30):
    if df / 287 <= 0.35 and df >= 30:
        print(f"  df={df:3d} ({df/287*100:4.1f}%) | discs={len(canon_to_discs[t])} {dict(canon_to_discs[t])} | term='{t}'")

# 3. Check specific Mode B clusters (C02, C25, C17, C15) and negative silhouette items
print("\n=== 3. MODE B LOW-COHESION CLUSTERS BREAKDOWN ===")
with open(REPORT_PATH, encoding="utf-8") as f:
    rep = json.load(f)
for cl in rep["ModeB"]["clusters"]:
    if cl["intra_tfidf"] < 0.20 or cl["n"] >= 20:
        print(f"  C{cl['cluster']:02d} (n={cl['n']:2d}, intra={cl['intra_tfidf']:.3f}): stds={cl['top_stds']} | kws={cl['top_kws']}")
