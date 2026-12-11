#!/usr/bin/env python3
"""
Phase 2 v2 (Phase 1 결과 완전 반영): 35문항 층화 블라인드 표본 추출
- Stratum A (14문항): Phase 1 외눈박이 마을 경보 14개 Block A 행 전체 100% 커버 (C10, C08 포함, 기존 v1 미감사 문항 우선)
- Stratum B (11문항): 기존 CA 중심부(Medoid/근접 코어) 및 Phase 0 과포화 태그 포켓
- Stratum C (10문항): Phase 1 로컬 이상치 × Phase 2 규칙 모순 교차 표본 (R6, R2, R3A, R5A, R5B, R9 등)

출력:
  - phase2_v2_blind_packets.json (완전 블라인드: 기존 B·C 태그, CA, Block A, 계층 사유 전부 제거)
  - phase2_v2_groundtruth_key.json (대조용 키 — 블라인드 코딩 완료 후에만 사용)
"""

import json
import math
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.metrics.pairwise import cosine_distances

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
FV_PATH = ROOT / r"01_datasets\vectors\v2\fair_vectors_v2_287.json"
DB_PATH = ROOT / r"01_datasets\vectors\v2\unified_v2_287.db"
CM_PATH = ROOT / r"01_datasets\trends\outputs\cluster_map.json"
BA_PATH = ROOT / r"block_a_prime_eval\block_a_final_clusters.json"
OUT_DIR = ROOT / "block_bc_audit"
P1_PATH = OUT_DIR / "phase1_cross_axis_report.json"
P2_ANOM_PATH = OUT_DIR / "phase2_quantitative_anomalies.json"
P2_V1_KEY = OUT_DIR / "phase2_blind_groundtruth_key.json"


def main():
    with open(FV_PATH, encoding="utf-8") as f:
        fv = json.load(f)
    with open(CM_PATH, encoding="utf-8") as f:
        cm = json.load(f)
    with open(BA_PATH, encoding="utf-8") as f:
        ba = json.load(f)
    with open(P1_PATH, encoding="utf-8") as f:
        p1 = json.load(f)
    with open(P2_ANOM_PATH, encoding="utf-8") as f:
        p2a = json.load(f)

    v1_seen = set()
    if P2_V1_KEY.exists():
        with open(P2_V1_KEY, encoding="utf-8") as f:
            v1_seen = set(json.load(f).keys())

    items = fv["items"]
    item_map = {it["id"]: it for it in items}
    item_to_ca = cm["item_to_cluster"]
    bc_weights = cm.get("bc_weights", {"block_b": 0.30, "block_c": 0.70})
    w_b, w_c = float(bc_weights["block_b"]), float(bc_weights["block_c"])

    Xb = np.array([it["block_b"] for it in items], dtype=float)
    Xc = np.array([it["block_c"] for it in items], dtype=float)
    Xbc_w = np.hstack([Xb * math.sqrt(w_b), Xc * math.sqrt(w_c)])
    id_to_idx = {it["id"]: i for i, it in enumerate(items)}

    conn = sqlite3.connect(DB_PATH)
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
    reasons = {}

    def add(iid: str, stratum: str, detail: str):
        if iid not in reasons:
            selected.append(iid)
            reasons[iid] = {"stratum": stratum, "details": [detail]}
        else:
            reasons[iid]["details"].append(detail)

    # -------------------------------------------------------------------------
    # Stratum A: ALL 14 Phase 1 Low-Entropy Alarm Rows (1 fresh core item each)
    # -------------------------------------------------------------------------
    alarm_rows = [r for r in p1["task1b_low_entropy_rows"]["all_22_rows"] if r["one_eyed_alarms"]]
    for row in alarm_rows:
        ba_c = row["block_a"]
        top_pat = row["top_pat"]
        # Find items in this Block A row matching dominant pattern, prefer NOT seen in v1
        cands = [
            it for it in items
            if ba["items"][it["id"]]["primary"] == ba_c
            and it["primary_pattern_4way"] == top_pat
            and it["id"] not in reasons
        ]
        fresh = [it for it in cands if it["id"] not in v1_seen]
        pool = fresh if fresh else cands
        if pool:
            # Pick item closest to row's B+C centroid (true core of the one-eyed village)
            p_idxs = [id_to_idx[it["id"]] for it in pool]
            all_ba_idxs = [i for i, it in enumerate(items) if ba["items"][it["id"]]["primary"] == ba_c]
            cent = Xbc_w[all_ba_idxs].mean(axis=0, keepdims=True)
            dists = cosine_distances(Xbc_w[p_idxs], cent).ravel()
            pick = pool[int(np.argmin(dists))]
            add(pick["id"], "A_P1_ALARM_CORE", f"{ba_c}:{row['top_combo']}({row['top_combo_share']*100:.0f}%)")

    # -------------------------------------------------------------------------
    # Stratum B: CA Core / Oversaturated Pockets (11 items, covering uncovered CAs & fresh cores)
    # -------------------------------------------------------------------------
    covered_cas = {item_to_ca[iid] for iid in selected}
    all_cas = sorted(set(item_to_ca.values()))
    uncovered_cas = [ca for ca in all_cas if ca not in covered_cas]
    # Add 1 core item from each uncovered CA first
    for ca in uncovered_cas:
        if len(selected) >= 25:
            break
        ca_idxs = [i for i, it in enumerate(items) if item_to_ca[it["id"]] == ca and it["id"] not in reasons]
        if not ca_idxs:
            continue
        cent = Xbc_w[ca_idxs].mean(axis=0, keepdims=True)
        dists = cosine_distances(Xbc_w[ca_idxs], cent).ravel()
        order = np.argsort(dists)
        # prefer unseen in v1 among top-3 closest to centroid
        pick_idx = ca_idxs[order[0]]
        for o in order[:3]:
            if items[ca_idxs[o]]["id"] not in v1_seen:
                pick_idx = ca_idxs[o]
                break
        add(items[pick_idx]["id"], "B_CA_CORE_OVERSAT", f"CA_CORE:{ca}")

    # Fill Stratum B up to 25 total with fresh oversaturated pockets
    extra_pockets = [
        ("OVERSAT_CONCEPT_H2_UNK2", lambda it: it["primary_pattern_4way"] == "concept" and int(it["reasoning_hops"]) == 2 and (it["unk_entity_cnt"] + it["unk_value_cnt"] + it["unk_axis_cond_cnt"] + it["unk_relation_cnt"]) >= 2),
        ("OVERSAT_DEMAND_QC_CONCEPT", lambda it: it["primary_pattern_4way"] == "concept" and it["demand_quant_compare"] == 1 and it["fmt_table"] == 1),
        ("OVERSAT_MULTI_SYNTH_H2", lambda it: it["solve_multi_synthesis"] == 1 and int(it["reasoning_hops"]) == 2 and it["fmt_graph"] == 1),
        ("OVERSAT_DIALOGUE_CORE", lambda it: it["fmt_dialogue"] == 1),
        ("OVERSAT_KICE_H3_CORE", lambda it: it["id"].startswith("kice") and int(it["reasoning_hops"]) == 3),
        ("OVERSAT_PROCESS_CAUSAL", lambda it: it["fmt_process_schema"] == 1 and it["demand_causal_predict"] == 1),
        ("OVERSAT_MODEL_H2_MULTI", lambda it: it["fmt_model_spatial"] == 1 and int(it["reasoning_hops"]) == 2 and it["has_same_type_multi_panel"] == 1),
    ]
    for pname, pred in extra_pockets:
        if len(selected) >= 25:
            break
        cands = [it for it in items if pred(it) and it["id"] not in reasons and it["id"] not in v1_seen]
        if cands:
            add(cands[0]["id"], "B_CA_CORE_OVERSAT", pname)

    # -------------------------------------------------------------------------
    # Stratum C: Phase 1 Local Outliers x Phase 2 Rule Contradictions (10 items -> total 35)
    # -------------------------------------------------------------------------
    rule_items = p2a["rule_contradictions"]["items"]
    rule_by_flag = {}
    for ri in rule_items:
        for fl in ri["flags"]:
            rule_by_flag.setdefault(fl, []).append(ri["id"])

    # Priority 1: Phase 1 local outliers that ALSO overlap with Phase 2 rules (pick 4)
    p1_overlap = [x for x in p1["task1c_local_outliers"]["items"] if x["also_flagged_in_phase2_rules"]]
    for x in p1_overlap[:4]:
        if len(selected) >= 35:
            break
        add(x["id"], "C_OUTLIER_RULE", f"P1_OUTLIER_OVERLAP:{x['block_a']}(z={x['row_z_score']})")

    # Priority 2: 1 representative from each distinct critical rule flag
    target_rules = [
        "R6_HAS_FIGURE_NO_VISUAL_FMT",
        "R2_SINGLE_PANEL_MULTI_SYNTHESIS",
        "R3A_HOPS1_HIGH_PUZZLE",
        "R5B_CONCEPT_WITH_GRAPH",
        "R9_QUANT_CALC_NO_MATH_MARKERS",
        "R5A_CONCEPT_HIGH_PUZZLE",
        "R10_CONCEPT_WITH_STRONG_CALC_EXP",
    ]
    for fl in target_rules:
        if len(selected) >= 35:
            break
        cands = [iid for iid in rule_by_flag.get(fl, []) if iid not in reasons and iid not in v1_seen]
        if not cands:
            cands = [iid for iid in rule_by_flag.get(fl, []) if iid not in reasons]
        if cands:
            add(cands[0], "C_OUTLIER_RULE", f"RULE:{fl}")

    # Build strictly blind packets (shuffle order deterministically so sample_no doesn't leak stratum!)
    rng = np.random.default_rng(20261212)
    perm = rng.permutation(len(selected))
    shuffled_ids = [selected[i] for i in perm]

    blind_packets = []
    gt_key = {}
    for idx, iid in enumerate(shuffled_ids, 1):
        qr = q_rows[iid]
        q = qr["question_json"]
        blind_packets.append({
            "sample_no": idx,
            "id": iid,
            "dataset": qr["dataset"],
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

        it = item_map[iid]
        gt_key[iid] = {
            "sample_no": idx,
            "stratum": reasons[iid]["stratum"],
            "stratum_details": reasons[iid]["details"],
            "ca": item_to_ca[iid],
            "block_a": ba["items"][iid]["primary"],
            "existing_block_b": {
                "fmt_table": int(it["fmt_table"]),
                "is_numeric_table": int(it["is_numeric_table"]),
                "fmt_graph": int(it["fmt_graph"]),
                "fmt_graph_complex": int(it["fmt_graph_complex"]),
                "fmt_exp_setup": int(it["fmt_exp_setup"]),
                "fmt_model_spatial": int(it["fmt_model_spatial"]),
                "fmt_photo_illust": int(it["fmt_photo_illust"]),
                "fmt_process_schema": int(it["fmt_process_schema"]),
                "fmt_passage": int(it["fmt_passage"]),
                "fmt_dialogue": int(it["fmt_dialogue"]),
                "panel_count": int(it["panel_count"]),
                "has_same_type_multi_panel": int(it["has_same_type_multi_panel"]),
            },
            "existing_block_c": {
                "primary_pattern_4way": it["primary_pattern_4way"],
                "solve_multi_synthesis": int(it["solve_multi_synthesis"]),
                "reasoning_hops": int(it["reasoning_hops"]),
                "demand_quant_compare": int(it["demand_quant_compare"]),
                "demand_causal_predict": int(it["demand_causal_predict"]),
                "masking_mode": it["masking_mode"],
                "puzzle_tier": it["puzzle_tier"],
                "unk_entity_cnt": int(it["unk_entity_cnt"]),
                "unk_value_cnt": int(it["unk_value_cnt"]),
                "unk_axis_cond_cnt": int(it["unk_axis_cond_cnt"]),
                "unk_relation_cnt": int(it["unk_relation_cnt"]),
            },
        }

    with open(OUT_DIR / "phase2_v2_blind_packets.json", "w", encoding="utf-8") as f:
        json.dump(blind_packets, f, ensure_ascii=False, indent=2)
    with open(OUT_DIR / "phase2_v2_groundtruth_key.json", "w", encoding="utf-8") as f:
        json.dump(gt_key, f, ensure_ascii=False, indent=2)

    strat_cnt = Counter(v["stratum"] for v in gt_key.values())
    fresh_cnt = sum(1 for iid in shuffled_ids if iid not in v1_seen)
    print(f"=== Phase 2 v2 블라인드 표본 추출 완료: {len(blind_packets)}문항 (신규 미감사 {fresh_cnt}건) ===")
    print("계층 분포:", dict(strat_cnt))
    print("커버된 CA 수:", len({gt_key[iid]["ca"] for iid in shuffled_ids}), "/ 14")
    print("커버된 Phase 1 경보 행 수:", len({gt_key[iid]["block_a"] for iid in shuffled_ids if gt_key[iid]["stratum"] == "A_P1_ALARM_CORE"}), "/ 14")


if __name__ == "__main__":
    main()
