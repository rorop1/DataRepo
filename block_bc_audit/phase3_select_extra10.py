#!/usr/bin/env python3
"""
Select 10 additional high-value unseen items to expand the 65 blind-coded items
to a 75-item MOO validation pilot set (`pilot_75_v3_master.json`).

Selection buckets (10 items, strictly disjoint from the 65 existing items):
  1) 4 unseen KICE items (prioritizing inquiry_control, quant_calc, data_trend, hops_3)
  2) 3 unseen Phase 1 within-row local outliers (highest row_z_score)
  3) 3 unseen Phase 2 rule-contradiction items (prioritizing R6, R5B, R9, R10)
"""

import json
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
OUT_DIR = ROOT / "block_bc_audit"
DB_PATH = ROOT / r"01_datasets\vectors\v2\unified_v2_287.db"
FV_PATH = ROOT / r"01_datasets\vectors\v2\fair_vectors_v2_287.json"
BA_PATH = ROOT / r"block_a_prime_eval\block_a_final_clusters.json"
P1_PATH = OUT_DIR / "phase1_cross_axis_report.json"
P2_ANOM_PATH = OUT_DIR / "phase2_quantitative_anomalies.json"


def main():
    p2_v1 = json.loads((OUT_DIR / "phase2_blind_coding.json").read_text(encoding="utf-8"))
    p2_v2 = json.loads((OUT_DIR / "phase2_v2_blind_coding.json").read_text(encoding="utf-8"))
    existing_ids = {r["id"] for r in p2_v1} | {r["id"] for r in p2_v2}
    print(f"Existing blind-coded unique IDs: {len(existing_ids)}")

    fv = json.loads(FV_PATH.read_text(encoding="utf-8"))
    items = fv["items"]
    item_map = {it["id"]: it for it in items}
    ba = json.loads(BA_PATH.read_text(encoding="utf-8"))
    p1 = json.loads(P1_PATH.read_text(encoding="utf-8"))
    p2a = json.loads(P2_ANOM_PATH.read_text(encoding="utf-8"))

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    cur.execute("SELECT id, dataset, question_json, answer_json, intent, explanation FROM questions")
    q_rows = {}
    for iid, ds, qj, aj, intent, exp in cur.fetchall():
        q_rows[iid] = {
            "dataset": ds,
            "question_json": json.loads(qj) if qj else {},
            "answer_json": json.loads(aj) if aj else "",
            "intent": intent or "",
            "explanation": exp or "",
        }
    conn.close()

    selected = []
    sel_ids = set(existing_ids)

    # Bucket 1: 4 unseen KICE items (diverse patterns: inquiry_control, quant_calc, data_trend, hops=3)
    kice_cands = []
    for it in items:
        iid = it["id"]
        if iid in sel_ids or not iid.startswith("kice-"):
            continue
        pat = it.get("primary_pattern_4way", "concept")
        hops = it.get("reasoning_hops", 1)
        prio = {"inquiry_control": 10, "quant_calc": 9, "data_trend": 8, "concept": 3}.get(pat, 1)
        if hops == 3:
            prio += 4
        kice_cands.append((prio, iid, pat, hops))
    kice_cands.sort(key=lambda x: (-x[0], x[1]))

    seen_pats = set()
    for prio, iid, pat, hops in kice_cands:
        if len(selected) >= 4:
            break
        if pat not in seen_pats or len(seen_pats) >= 3:
            selected.append({"id": iid, "bucket": "KICE_UNSEEN", "reason": f"KICE unseen ({pat}, hops={hops})"})
            sel_ids.add(iid)
            seen_pats.add(pat)
    for prio, iid, pat, hops in kice_cands:
        if len(selected) >= 4:
            break
        if iid not in sel_ids:
            selected.append({"id": iid, "bucket": "KICE_UNSEEN", "reason": f"KICE unseen ({pat}, hops={hops})"})
            sel_ids.add(iid)

    # Bucket 2: 3 unseen Phase 1 within-row local outliers (sorted by row_z_score desc)
    p1_outliers = sorted(
        p1["task1c_local_outliers"]["items"],
        key=lambda x: -float(x.get("row_z_score", 0.0)),
    )
    p1_added = 0
    for o in p1_outliers:
        if p1_added >= 3:
            break
        iid = o["id"]
        if iid not in sel_ids:
            selected.append({
                "id": iid,
                "bucket": "P1_LOCAL_OUTLIER",
                "reason": f"P1 outlier {o['block_a']} z={o['row_z_score']}"
            })
            sel_ids.add(iid)
            p1_added += 1

    # Bucket 3: 3 unseen Phase 2 rule-contradiction items (R6, R5B, R9, R10 priority)
    target_rules = [
        "R6_HAS_FIGURE_NO_VISUAL_FMT",
        "R5B_CONCEPT_WITH_GRAPH",
        "R9_QUANT_CALC_NO_MATH_MARKERS",
        "R10_CONCEPT_WITH_STRONG_CALC_EXP",
        "R2_SINGLE_PANEL_MULTI_SYNTHESIS",
        "R3A_HOPS1_HIGH_PUZZLE",
    ]
    rule_items = p2a["rule_contradictions"]["items"]
    rule_by_flag = {}
    for ri in rule_items:
        for fl in ri["flags"]:
            rule_by_flag.setdefault(fl, []).append(ri["id"])

    for fl in target_rules:
        if len(selected) >= 10:
            break
        for iid in rule_by_flag.get(fl, []):
            if iid not in sel_ids:
                selected.append({"id": iid, "bucket": "P2_RULE_CONTRADICTION", "reason": f"RULE:{fl}"})
                sel_ids.add(iid)
                break

    # Build clean blind packets
    packets = []
    for idx, s in enumerate(selected, 1):
        iid = s["id"]
        qr = q_rows[iid]
        q = qr["question_json"]
        packets.append({
            "extra_no": idx,
            "id": iid,
            "dataset": qr["dataset"],
            "bucket": s["bucket"],
            "block_a": ba["items"][iid]["primary"],
            "stem": q.get("stem", ""),
            "stimuli": q.get("stimuli", []),
            "has_figure": q.get("has_figure", False),
            "figure_description": q.get("figure_description", ""),
            "bogi": q.get("bogi", []),
            "choices": q.get("choices", []),
            "answer": qr["answer_json"],
            "intent": qr["intent"],
            "explanation": qr["explanation"],
        })

    out_path = OUT_DIR / "phase3_pilot75_extra10_packets.json"
    out_path.write_text(json.dumps(packets, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Selected {len(packets)} extra items -> {out_path}")
    for p in packets:
        print("=" * 80)
        print(f"[{p['extra_no']}] {p['id']} | {p['bucket']} | ds={p['dataset']} | block_a={p['block_a']} | has_fig={p['has_figure']}")
        print("STEM:", p["stem"])
        if p["stimuli"]:
            print("STIMULI:", json.dumps(p["stimuli"], ensure_ascii=False)[:700])
        if p["figure_description"]:
            print("FIG_DESC:", str(p["figure_description"])[:500])
        if p["bogi"]:
            print("BOGI:", json.dumps(p["bogi"], ensure_ascii=False)[:400])
        if p["choices"]:
            print("CHOICES:", json.dumps(p["choices"], ensure_ascii=False)[:300])
        if p["intent"]:
            print("INTENT:", p["intent"][:250])
        if p["explanation"]:
            print("EXPL:", p["explanation"][:350])


if __name__ == "__main__":
    main()
