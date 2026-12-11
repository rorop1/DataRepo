#!/usr/bin/env python3
"""
Phase 4 Batch Preparation:
  - Loads all 287 items from unified_v2_287.db (Read-Only)
  - Excludes the 75 gold items already in pilot_75_v3_master.json
  - Extracts clean fields + v3 code hints (zero label leakage) for remaining 212 items
  - Interleaves KICE and mock items deterministically across 9 batches (23-24 items each)
  - Writes batch_01.txt .. batch_09.txt + phase4_212_meta.json under block_bc_audit/phase4_batches/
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
OUT_DIR = AUDIT_DIR / "phase4_batches"
OUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(AUDIT_DIR))
from phase35_prepare_bench import extract_clean_fields, format_item_clean
from phase35_code_hints_v3 import extract_code_hints_v3

DB_PATH = ROOT / r"01_datasets\vectors\v2\unified_v2_287.db"
PILOT_75_PATH = AUDIT_DIR / "pilot_75_v3_master.json"
BLOCK_A_PATH = ROOT / r"block_a_prime_eval\block_a_final_clusters.json"
NUM_BATCHES = 9


def load_block_a_map() -> dict[str, str]:
    if not BLOCK_A_PATH.exists():
        return {}
    data = json.loads(BLOCK_A_PATH.read_text(encoding="utf-8"))
    mapping: dict[str, str] = {}
    if isinstance(data, dict):
        if "clusters" in data and isinstance(data["clusters"], dict):
            for cid, cinfo in data["clusters"].items():
                items = cinfo.get("primary_items") or cinfo.get("items") or []
                for it in items:
                    iid = it["id"] if isinstance(it, dict) else str(it)
                    mapping[iid] = cid
        elif "item_to_primary" in data and isinstance(data["item_to_primary"], dict):
            mapping.update(data["item_to_primary"])
        else:
            for k, v in data.items():
                if isinstance(v, str) and v.startswith("C"):
                    mapping[k] = v
                elif isinstance(v, dict) and "primary_cluster" in v:
                    mapping[k] = v["primary_cluster"]
    return mapping


def main():
    pilot_75 = json.loads(PILOT_75_PATH.read_text(encoding="utf-8"))
    pilot_ids = {r["id"] for r in pilot_75}
    assert len(pilot_ids) == 75, f"Expected 75 pilot items, got {len(pilot_ids)}"

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT q.id, q.dataset, q.raw_text, q.question_json, q.answer_json, q.explanation,
               fv.has_figure
        FROM questions q
        JOIN fair_vectors fv ON q.id = fv.id
        ORDER BY q.id
        """
    ).fetchall()
    conn.close()

    assert len(rows) == 287, f"Expected 287 DB items, got {len(rows)}"
    rem_rows = [dict(r) for r in rows if r["id"] not in pilot_ids]
    assert len(rem_rows) == 212, f"Expected 212 remaining items, got {len(rem_rows)}"

    # Deterministic interleave: KICE items spread evenly among mock items
    kice_rows = sorted([r for r in rem_rows if r["dataset"] == "kice2028_37"], key=lambda x: x["id"])
    mock_rows = sorted([r for r in rem_rows if r["dataset"] != "kice2028_37"], key=lambda x: x["id"])

    # Assign round-robin to 9 batches so each batch gets balanced KICE + mock distribution
    batches: list[list[dict]] = [[] for _ in range(NUM_BATCHES)]
    idx = 0
    for r in kice_rows:
        batches[idx % NUM_BATCHES].append(r)
        idx += 1
    for r in mock_rows:
        batches[idx % NUM_BATCHES].append(r)
        idx += 1

    block_a_map = load_block_a_map()
    meta_out = {}
    summary = []

    for b_idx, batch in enumerate(batches, 1):
        blocks = []
        batch_ids = []
        for item_i, r in enumerate(batch, 1):
            cf = extract_clean_fields(r)
            hints = extract_code_hints_v3(cf)
            blocks.append(f"--- [{item_i}/{len(batch)}] ---\n" + format_item_clean(cf, include_expl=True, hints=hints))
            batch_ids.append(r["id"])
            meta_out[r["id"]] = {
                "batch": f"batch_{b_idx:02d}",
                "dataset": r["dataset"],
                "has_figure": bool(r["has_figure"]),
                "block_a": block_a_map.get(r["id"], ""),
                "hints": hints,
            }
        out_txt = OUT_DIR / f"batch_{b_idx:02d}.txt"
        content = "\n\n".join(blocks)
        out_txt.write_text(content, encoding="utf-8")
        ds_cnt = Counter(r["dataset"] for r in batch)
        summary.append({
            "batch": f"batch_{b_idx:02d}",
            "count": len(batch),
            "chars": len(content),
            "kice": ds_cnt.get("kice2028_37", 0),
            "mock": ds_cnt.get("mocks2022_250", 0),
            "ids": batch_ids,
        })

    (OUT_DIR / "phase4_212_meta.json").write_text(
        json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "phase4_batches_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"Prepared {len(rem_rows)} items into {NUM_BATCHES} batches:")
    for s in summary:
        print(f"  {s['batch']}: n={s['count']} (kice={s['kice']}, mock={s['mock']}), {s['chars']:,} chars")


if __name__ == "__main__":
    main()
