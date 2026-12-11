#!/usr/bin/env python3
"""
Prepare 91-item Full Tier 1/2/3 LLM Audit Packets for Finalized CA' (E_G4_15_sphe_K11)
======================================================================================
- Tier 1: 20 items
- Tier 2: 29 items
- Tier 3: 42 items
Total = 91 items -> 4 balanced batches (23, 23, 23, 22 items) with clean item text + CA' metadata.
"""

import json
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
CA_DIR = ROOT / "ca_prime_eval"
AUDIT_DIR = ROOT / "block_bc_audit"
OUT_DIR = CA_DIR / "llm_audit_91"
OUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(AUDIT_DIR))
from phase35_prepare_bench import extract_clean_fields, format_item_clean

TIER_PATH = CA_DIR / "ca_prime_tiered_anomalies.json"
FC_PATH = CA_DIR / "ca_prime_final_clusters.json"
MASTER_PATH = AUDIT_DIR / "master_287_v3_19d.json"
DB_PATH = ROOT / r"01_datasets\vectors\v3\unified_v3_287.db"


def main():
    tiered = json.loads(TIER_PATH.read_text(encoding="utf-8"))
    fc = json.loads(FC_PATH.read_text(encoding="utf-8"))
    master = {r["id"]: r for r in json.loads(MASTER_PATH.read_text(encoding="utf-8"))}
    cm = fc["cluster_meta"]

    all_items = tiered["tiers"]["Tier1"] + tiered["tiers"]["Tier2"] + tiered["tiers"]["Tier3"]
    assert len(all_items) == 91, f"Expected 91 items, got {len(all_items)}"

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}
    conn.close()

    # Round-robin distribute across 4 batches so every batch has balanced Tier 1 / 2 / 3
    batches = [[] for _ in range(4)]
    for idx, item in enumerate(all_items):
        batches[idx % 4].append(item)

    ca_ref_header = ["=== CA' 11개 열 축 정의 (E_G4_15_sphe_K11) ==="]
    for c in range(1, 12):
        cid = f"CA_{c:02d}"
        m = cm[cid]
        ca_ref_header.append(
            f"- {cid}: {m['label_ko']} | pat={m['dominant_pat'].replace('c_pat_','')} | hops={m['hops_dist']} | top_B={m['top_b_rates']}"
        )
    header_str = "\n".join(ca_ref_header) + "\n\n"

    manifest = []
    for b_idx, b_items in enumerate(batches, start=1):
        blocks = [header_str, f"=== AUDIT BATCH {b_idx:02d} ({len(b_items)} items) ===\n"]
        for k, it in enumerate(b_items, start=1):
            iid = it["id"]
            db_r = rows[iid]
            clean = extract_clean_fields(db_r)
            txt = format_item_clean(clean, include_expl=True)
            m = master[iid]
            meta_line = (
                f"[{k:02d}/{len(b_items)}] ID={iid} | TIER={it['tier']} | REASONS={it['reasons']}\n"
                f"  CURRENT_CA={it['ca_primary']} ({cm[it['ca_primary']]['label_ko']}) | "
                f"NEAREST_OTHER={it['ca_nearest']} ({cm[it['ca_nearest']]['label_ko']})\n"
                f"  METRICS: sil_cand={it['sil_cand']:+.3f}, sil_canon={it['sil_canon']:+.3f}, "
                f"margin={it['margin']:.3f}, b7_sim={it['b7_sim']:.2f}\n"
                f"  V3_TAGS: pat={it['pat_6way']}, hops={it['hops']}, "
                f"cross={m['cross_panel_link']}, mask={m['hidden_masking']}, b_tags={it['b_tags']}\n"
            )
            blocks.append(meta_line + txt + "\n" + "=" * 72 + "\n")

        out_txt = OUT_DIR / f"audit_batch_{b_idx:02d}.txt"
        out_txt.write_text("\n".join(blocks), encoding="utf-8")
        manifest.append({
            "batch": b_idx,
            "file": str(out_txt),
            "count": len(b_items),
            "tiers": {
                "Tier1": sum(1 for x in b_items if x["tier"] == "Tier1"),
                "Tier2": sum(1 for x in b_items if x["tier"] == "Tier2"),
                "Tier3": sum(1 for x in b_items if x["tier"] == "Tier3"),
            },
            "ids": [x["id"] for x in b_items],
        })
        print(f"Saved {out_txt} ({len(b_items)} items, {out_txt.stat().st_size:,} B)")

    (OUT_DIR / "audit_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Manifest saved.")


if __name__ == "__main__":
    main()
