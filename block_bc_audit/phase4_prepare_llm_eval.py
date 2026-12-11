#!/usr/bin/env python3
"""
Prepare 80-item Stratified + Tiered Audit Packets for Phase 4 LLM Direct Evaluation:
  - Tier 1: ALL 17 items (100%)
  - Tier 2: ALL 41 items (100%)
  - Tier 3: Stratified 14 items (covering AUTO_MULTI_PANEL, HOPS_SHIFT_1, MASK_V2_GAP, HINT_MISS)
  - Clean Control: 8 items (evenly spread across batches 1..9, negative control)
Total = 80 items -> split into 4 balanced audit batches of 20 items each.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
AUDIT_DIR = ROOT / "block_bc_audit"
OUT_DIR = AUDIT_DIR / "phase4_llm_eval"
OUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(AUDIT_DIR))
from phase35_code_hints_v3 import extract_code_hints_v3
from phase35_prepare_bench import extract_clean_fields, format_item_clean

MASTER_PATH = AUDIT_DIR / "master_287_v3_19d.json"
TIERED_PATH = AUDIT_DIR / "phase4_tiered_anomalies.json"
DB_PATH = ROOT / r"01_datasets\vectors\v2\unified_v2_287.db"


def main():
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    tiered = json.loads(TIERED_PATH.read_text(encoding="utf-8"))
    master_map = {x["id"]: x for x in master}

    t1 = tiered["tier1"]  # 17
    t2 = tiered["tier2"]  # 41
    t3_all = tiered["tier3"]  # 42

    # Stratified pick 14 from Tier 3: prioritize multi-reason + diverse trigger types
    t3_selected = []
    seen_t3 = set()
    # Pick up to 4 per primary reason category
    for prefix, quota in [
        ("HINT_MISS:b_graph", 3),
        ("HINT_MISS:b_exp_setup", 1),
        ("MASK_V2_GAP", 3),
        ("POST_REPAIR:AUTO_MULTI_PANEL", 3),
        ("HOPS_SHIFT_1", 4),
    ]:
        cnt = 0
        for r in t3_all:
            if r["id"] in seen_t3:
                continue
            if any(rs.startswith(prefix) for rs in r["t3_reasons"]):
                t3_selected.append(r)
                seen_t3.add(r["id"])
                cnt += 1
                if cnt >= quota:
                    break
    # Fill if under 14
    for r in t3_all:
        if len(t3_selected) >= 14:
            break
        if r["id"] not in seen_t3:
            t3_selected.append(r)
            seen_t3.add(r["id"])

    # Pick 8 Clean negative-control items (spread across batches)
    anom_ids = {r["id"] for r in (t1 + t2 + t3_all)}
    clean_pool = [
        x for x in master
        if x["source_batch"].startswith("phase4_") and x["id"] not in anom_ids
    ]
    clean_selected = []
    used_batches = set()
    for x in sorted(clean_pool, key=lambda z: z["id"]):
        bn = x["source_batch"]
        if bn not in used_batches and len(clean_selected) < 8:
            used_batches.add(bn)
            clean_selected.append({
                "id": x["id"],
                "tier": "Clean",
                "batch": bn.replace("phase4_", ""),
                "dataset": x["dataset"],
                "v2": {},
                "v3": {
                    "b_tags": x["b_tags"],
                    "pat": x["pat_6way"],
                    "hops": x["hops"],
                    "cross": x["cross_panel_link"],
                    "mask": x["hidden_masking"],
                    "chk": x["chk"],
                },
                "all_reasons": ["CLEAN_NEGATIVE_CONTROL"],
            })

    eval_items = t1 + t2 + t3_selected + clean_selected
    assert len(eval_items) == 80, f"Expected 80, got {len(eval_items)}"

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT q.id, q.dataset, q.raw_text, q.question_json, q.answer_json, q.explanation,
               fv.has_figure, fv.primary_pattern_4way, fv.reasoning_hops
        FROM questions q
        JOIN fair_vectors fv ON q.id = fv.id
        """
    ).fetchall()
    conn.close()
    db_map = {r["id"]: dict(r) for r in rows}

    # Interleave across 4 batches of 20 items so every auditor sees mixed Tier 1/2/3/Clean
    batches = [[] for _ in range(4)]
    for idx, item in enumerate(eval_items):
        batches[idx % 4].append(item)

    manifest = []
    for b_idx, batch in enumerate(batches, 1):
        blocks = []
        ids = []
        for i, item in enumerate(batch, 1):
            iid = item["id"]
            ids.append(iid)
            cf = extract_clean_fields(db_map[iid])
            hints = extract_code_hints_v3(cf)
            m = master_map[iid]
            v3_pred = {
                "b_tags": m["b_tags"],
                "pat": m["pat_6way"],
                "hops": m["hops"],
                "cross": m["cross_panel_link"],
                "mask": m["hidden_masking"],
                "chk": m["chk"],
                "repairs": m.get("repairs", []),
            }
            v2_ref = {
                "pat_4way": db_map[iid]["primary_pattern_4way"],
                "hops": int(db_map[iid]["reasoning_hops"] or 2),
            }
            header = (
                f"=== AUDIT [{i}/{len(batch)}] | {iid} | TIER={item['tier']} | BATCH={item['batch']} ===\n"
                f"[AUDIT_TRIGGERS] {json.dumps(item['all_reasons'], ensure_ascii=False)}\n"
                f"[PHASE4_PRED_V3] {json.dumps(v3_pred, ensure_ascii=False)}\n"
                f"[OLD_V2_REF] {json.dumps(v2_ref, ensure_ascii=False)}"
            )
            blocks.append(header + "\n" + format_item_clean(cf, include_expl=True, hints=hints))

        out_txt = OUT_DIR / f"eval_batch_{b_idx:02d}.txt"
        content = "\n\n".join(blocks)
        out_txt.write_text(content, encoding="utf-8")
        manifest.append({
            "eval_batch": f"eval_batch_{b_idx:02d}",
            "count": len(batch),
            "chars": len(content),
            "tiers": dict(Counter(x["tier"] for x in batch)),
            "ids": ids,
        })

    (OUT_DIR / "eval_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "eval_80_meta.json").write_text(
        json.dumps({x["id"]: {"tier": x["tier"], "batch": x["batch"], "reasons": x["all_reasons"]} for x in eval_items}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("Prepared 80-item LLM Direct Eval across 4 batches:")
    for m in manifest:
        print(f"  {m['eval_batch']}: n={m['count']}, tiers={m['tiers']}, {m['chars']:,} chars")


if __name__ == "__main__":
    main()
