#!/usr/bin/env python3
"""
Phase 2 (Step 2A): Block B·C 자체 감사 (정량·규칙 모순 + k-NN 이상치 + 메타 괴리)
및 층화 블라인드 코어 감사 표본 추출 (30문항)

출력:
  1. C:\Data\block_bc_audit\phase2_quantitative_anomalies.json
  2. C:\Data\block_bc_audit\phase2_blind_packets.json          (블라인드 감사 입력 — 기존 B·C 태그 완전 제거)
  3. C:\Data\block_bc_audit\phase2_blind_groundtruth_key.json  (대조용 정답 키 — 블라인드 코딩 완료 후에만 사용)
"""

import json
import math
import re
import sqlite3
import sys
from collections import Counter, defaultdict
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
OUT_DIR.mkdir(parents=True, exist_ok=True)


def extract_text_meta(q_json: dict, explanation: str, intent: str) -> dict:
    stem = q_json.get("stem", "") or ""
    stimuli = q_json.get("stimuli") or []
    bogi = q_json.get("bogi") or []
    choices = q_json.get("choices") or []
    fig_desc = q_json.get("figure_description", "") or ""

    stim_text = json.dumps(stimuli, ensure_ascii=False)
    bogi_text = json.dumps(bogi, ensure_ascii=False)
    full_q_text = f"{stem}\n{stim_text}\n{bogi_text}\n{fig_desc}"
    exp_text = explanation or ""

    # Formula / quantitative calculation markers
    calc_pat = re.compile(
        r"([×÷=]|\d+\s*/\s*\d+|\d+\s*[+\-]\s*\d+|배\b|비율|비례|농도|질량비|속력|가속도|운동량|충격량|전력|효율|반감기|몰\b|pH|J\b|W\b|m/s|km/s|Hz|Ω)"
    )
    eq_pat = re.compile(r"([=×÷]|\\frac|\d+\s*:\s*\d+|\d+\s*%)")

    calc_hits_exp = len(calc_pat.findall(exp_text))
    eq_hits_exp = len(eq_pat.findall(exp_text))
    calc_hits_q = len(calc_pat.findall(full_q_text))
    eq_hits_q = len(eq_pat.findall(full_q_text))

    # Bogi gnd count
    bogi_cnt = len(bogi) if isinstance(bogi, list) else (len(bogi.keys()) if isinstance(bogi, dict) else 0)
    has_gnd = bool(bogi_cnt >= 2 or ("ㄱ" in bogi_text and "ㄴ" in bogi_text))

    # Causal / prediction markers
    causal_pat = re.compile(r"(때문|원인|결과|증가하면|감소하면|높아지면|낮아지면|변화하면|만약|~하면|따라서|영향)")
    causal_hits = len(causal_pat.findall(full_q_text + "\n" + exp_text))

    # Inquiry / experiment markers
    exp_kw_pat = re.compile(r"(가설|대조군|실험군|조작\s*변인|통제\s*변인|종속\s*변인|탐구\s*과정|실험\s*과정|실험\s*결과)")
    inquiry_hits = len(exp_kw_pat.findall(full_q_text + "\n" + exp_text))

    # Number density in stimuli
    num_tokens = re.findall(r"\b\d+(?:\.\d+)?\b", stim_text + " " + fig_desc)

    return {
        "exp_len": len(exp_text),
        "has_explanation": len(exp_text) > 0,
        "q_text_len": len(full_q_text),
        "bogi_cnt": bogi_cnt,
        "has_gnd": has_gnd,
        "calc_hits_exp": calc_hits_exp,
        "eq_hits_exp": eq_hits_exp,
        "calc_hits_q": calc_hits_q,
        "eq_hits_q": eq_hits_q,
        "causal_hits": causal_hits,
        "inquiry_hits": inquiry_hits,
        "stim_num_count": len(num_tokens),
    }


def main():
    with open(FV_PATH, encoding="utf-8") as f:
        fv = json.load(f)
    with open(CM_PATH, encoding="utf-8") as f:
        cm = json.load(f)
    with open(BA_PATH, encoding="utf-8") as f:
        ba = json.load(f)

    items = fv["items"]
    n_items = len(items)
    item_map = {it["id"]: it for it in items}
    item_to_ca = cm["item_to_cluster"]
    bc_weights = cm.get("bc_weights", {"block_b": 0.30, "block_c": 0.70})
    w_b, w_c = float(bc_weights["block_b"]), float(bc_weights["block_c"])

    # Load full questions from SQLite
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

    # =========================================================================
    # 1. Block B <-> Block C Logical Contradiction Detection (Rule-Based)
    # =========================================================================
    rule_hits = []
    rule_counts = Counter()

    meta_by_id = {}
    for it in items:
        iid = it["id"]
        qr = q_rows[iid]
        m = extract_text_meta(qr["question_json"], qr["explanation"], qr["intent"])
        meta_by_id[iid] = m

        pat = it["primary_pattern_4way"]
        hops = int(it["reasoning_hops"])
        tier = it["puzzle_tier"]
        total_unk = (
            int(it["unk_entity_cnt"])
            + int(it["unk_value_cnt"])
            + int(it["unk_axis_cond_cnt"])
            + int(it["unk_relation_cnt"])
        )
        has_fig = int(it["has_figure"])
        panel_cnt = int(it["panel_count"])
        multi_syn = int(it["solve_multi_synthesis"])
        same_multi = int(it["has_same_type_multi_panel"])

        fmt_visual_any = int(
            it["fmt_graph"]
            or it["fmt_exp_setup"]
            or it["fmt_model_spatial"]
            or it["fmt_photo_illust"]
            or it["fmt_process_schema"]
        )
        fmt_data_any = int(it["fmt_table"] or it["fmt_graph"] or fmt_visual_any)

        flags = []

        # R1: Pure text (no figure, no table) tagged as data_trend
        if fmt_data_any == 0 and pat == "data_trend":
            flags.append("R1_PURE_TEXT_DATA_TREND")

        # R2: Single panel (panel_count <= 1) tagged as solve_multi_synthesis or has_same_type_multi_panel
        if panel_cnt <= 1 and multi_syn == 1:
            flags.append("R2_SINGLE_PANEL_MULTI_SYNTHESIS")
        if panel_cnt <= 1 and same_multi == 1:
            flags.append("R2B_SINGLE_PANEL_SAME_TYPE_MULTI")

        # R3: hops == 1 with high puzzle tier (L2/L3) or total_unk >= 2 or multi_synthesis == 1
        if hops == 1 and (tier in ("L2_다중은닉", "L3_복합연쇄") or total_unk >= 2):
            flags.append("R3A_HOPS1_HIGH_PUZZLE")
        if hops == 1 and multi_syn == 1:
            flags.append("R3B_HOPS1_MULTI_SYNTHESIS")

        # R4: hops == 3 with L0_공개 (total_unk == 0) AND multi_synthesis == 0
        if hops == 3 and total_unk == 0 and multi_syn == 0:
            flags.append("R4_HOPS3_NO_UNK_NO_SYNTH")

        # R5: pat_concept with L2/L3 puzzle or total_unk >= 2
        if pat == "concept" and (tier in ("L2_다중은닉", "L3_복합연쇄") or total_unk >= 2):
            flags.append("R5A_CONCEPT_HIGH_PUZZLE")

        # R5B: pat_concept with fmt_graph == 1 (graph usually implies data_trend or quant_calc)
        if pat == "concept" and int(it["fmt_graph"]) == 1:
            flags.append("R5B_CONCEPT_WITH_GRAPH")

        # R6: has_figure == 1 but NO visual format tag at all
        if has_fig == 1 and fmt_visual_any == 0:
            flags.append("R6_HAS_FIGURE_NO_VISUAL_FMT")

        # R7: inquiry_control without exp_setup and without inquiry keywords
        if pat == "inquiry_control" and int(it["fmt_exp_setup"]) == 0 and m["inquiry_hits"] == 0:
            flags.append("R7_INQUIRY_NO_EXP_OR_KW")

        # R8: Strong inquiry keywords (>=3) + fmt_exp_setup == 1 but NOT pat_inquiry_control
        if int(it["fmt_exp_setup"]) == 1 and m["inquiry_hits"] >= 3 and pat != "inquiry_control":
            flags.append("R8_EXP_SETUP_INQUIRY_KW_NOT_INQUIRY")

        # R9: pat_quant_calc == 1 but zero numeric/equation markers in both question & explanation
        if pat == "quant_calc" and m["eq_hits_exp"] == 0 and m["calc_hits_exp"] == 0 and m["eq_hits_q"] == 0:
            flags.append("R9_QUANT_CALC_NO_MATH_MARKERS")

        # R10: pat_concept == 1 but strong math/equation markers in explanation (>=3 eq_hits_exp or >=5 calc_hits_exp)
        if pat == "concept" and (m["eq_hits_exp"] >= 3 or m["calc_hits_exp"] >= 5):
            flags.append("R10_CONCEPT_WITH_STRONG_CALC_EXP")

        if flags:
            for fl in flags:
                rule_counts[fl] += 1
            rule_hits.append({
                "id": iid,
                "dataset": qr["dataset"],
                "ca": item_to_ca[iid],
                "block_a": ba["items"][iid]["primary"],
                "flags": flags,
                "pattern": pat,
                "hops": hops,
                "puzzle_tier": tier,
                "total_unk": total_unk,
                "panel_count": panel_cnt,
                "solve_multi_synthesis": multi_syn,
                "fmt_summary": [k for k in ["fmt_table", "fmt_graph", "fmt_exp_setup", "fmt_model_spatial", "fmt_photo_illust", "fmt_process_schema", "fmt_passage", "fmt_dialogue"] if it[k]],
                "exp_len": m["exp_len"],
                "eq_hits_exp": m["eq_hits_exp"],
                "calc_hits_exp": m["calc_hits_exp"],
            })

    # =========================================================================
    # 2. Block B+C Space k-NN Outliers + Meta-Tag Gap Detection
    # =========================================================================
    Xb = np.array([it["block_b"] for it in items], dtype=float)
    Xc = np.array([it["block_c"] for it in items], dtype=float)
    Xbc_w = np.hstack([Xb * math.sqrt(w_b), Xc * math.sqrt(w_c)])

    D = cosine_distances(Xbc_w)
    np.fill_diagonal(D, np.inf)
    k = 5
    knn_mean_dist = np.sort(D, axis=1)[:, :k].mean(axis=1)
    knn_mean = float(knn_mean_dist.mean())
    knn_std = float(knn_mean_dist.std())
    knn_z = (knn_mean_dist - knn_mean) / (knn_std + 1e-9)

    knn_outliers = []
    for idx in np.argsort(-knn_mean_dist)[:25]:
        it = items[idx]
        iid = it["id"]
        if knn_z[idx] >= 1.5:
            knn_outliers.append({
                "id": iid,
                "ca": item_to_ca[iid],
                "block_a": ba["items"][iid]["primary"],
                "knn5_mean_dist": round(float(knn_mean_dist[idx]), 4),
                "z_score": round(float(knn_z[idx]), 2),
                "pattern": it["primary_pattern_4way"],
                "hops": int(it["reasoning_hops"]),
                "puzzle_tier": it["puzzle_tier"],
                "fmt_summary": [k for k in ["fmt_table", "fmt_graph", "fmt_exp_setup", "fmt_model_spatial", "fmt_photo_illust", "fmt_process_schema", "fmt_passage", "fmt_dialogue"] if it[k]],
            })

    # Explanation length vs hops gap (only on mocks with explanation)
    exp_items = [it for it in items if meta_by_id[it["id"]]["has_explanation"]]
    exp_lens = np.array([meta_by_id[it["id"]]["exp_len"] for it in exp_items], dtype=float)
    p85_exp = float(np.percentile(exp_lens, 85))
    p15_exp = float(np.percentile(exp_lens, 15))
    med_by_hops = {}
    for h in [1, 2, 3]:
        h_lens = [meta_by_id[it["id"]]["exp_len"] for it in exp_items if int(it["reasoning_hops"]) == h]
        med_by_hops[str(h)] = {
            "count": len(h_lens),
            "median_exp_len": round(float(np.median(h_lens)), 1) if h_lens else 0.0,
            "mean_exp_len": round(float(np.mean(h_lens)), 1) if h_lens else 0.0,
        }

    meta_gap_items = []
    for it in exp_items:
        iid = it["id"]
        m = meta_by_id[iid]
        h = int(it["reasoning_hops"])
        gap_flags = []
        if h == 1 and m["exp_len"] >= p85_exp:
            gap_flags.append(f"HOPS1_LONG_EXP(>={int(p85_exp)}ch)")
        if h == 3 and m["exp_len"] <= p15_exp:
            gap_flags.append(f"HOPS3_SHORT_EXP(<={int(p15_exp)}ch)")
        if h == 1 and (m["eq_hits_exp"] >= 2 or m["calc_hits_exp"] >= 4):
            gap_flags.append("HOPS1_HEAVY_CALC_EXP")
        if gap_flags:
            meta_gap_items.append({
                "id": iid,
                "ca": item_to_ca[iid],
                "pattern": it["primary_pattern_4way"],
                "hops": h,
                "exp_len": m["exp_len"],
                "eq_hits_exp": m["eq_hits_exp"],
                "calc_hits_exp": m["calc_hits_exp"],
                "gap_flags": gap_flags,
            })

    # =========================================================================
    # 3. Stratified Blind Core Sample (30 items)
    # =========================================================================
    # 3a. Identify 14 CA medoids (closest to centroid in Xbc_w)
    ca_medoids = {}
    for ca in sorted(set(item_to_ca.values())):
        idxs = [i for i, it in enumerate(items) if item_to_ca[it["id"]] == ca]
        sub = Xbc_w[idxs]
        centroid = sub.mean(axis=0, keepdims=True)
        dists = cosine_distances(sub, centroid).ravel()
        best_local = int(np.argmin(dists))
        ca_medoids[ca] = items[idxs[best_local]]["id"]

    # 3b. Identify lowest-entropy Block A clusters (using pat_concept + hops dominance)
    ba_groups = defaultdict(list)
    for it in items:
        ba_c = ba["items"][it["id"]]["primary"]
        ba_groups[ba_c].append(it)

    ba_entropy_rows = []
    for ba_c, grp in sorted(ba_groups.items()):
        sz = len(grp)
        combo_cnt = Counter((it["primary_pattern_4way"], int(it["reasoning_hops"])) for it in grp)
        top_combo, top_n = combo_cnt.most_common(1)[0]
        top_share = top_n / sz
        probs = np.array([v / sz for v in combo_cnt.values()])
        ent = float(-np.sum(probs * np.log2(probs + 1e-12)))
        pat_top, pat_n = Counter(it["primary_pattern_4way"] for it in grp).most_common(1)[0]
        ba_entropy_rows.append({
            "block_a": ba_c,
            "size": sz,
            "top_pat_hops": f"{top_combo[0]}+h{top_combo[1]}",
            "top_combo_share": round(top_share, 4),
            "top_pat": pat_top,
            "top_pat_share": round(pat_n / sz, 4),
            "entropy_bits": round(ent, 4),
            "medoid": ba["cluster_meta"][ba_c]["medoid"],
        })
    ba_entropy_rows.sort(key=lambda x: (x["entropy_bits"], -x["top_pat_share"]))

    # Select 30 stratified blind core items
    selected_ids = []
    selected_reasons = {}

    def add_sample(iid: str, reason: str):
        if iid not in selected_reasons:
            selected_ids.append(iid)
            selected_reasons[iid] = [reason]
        else:
            selected_reasons[iid].append(reason)

    # Stratum 1: All 14 CA Medoids (14 items)
    for ca, iid in sorted(ca_medoids.items()):
        add_sample(iid, f"CA_MEDOID:{ca}")

    # Stratum 2: Low-entropy Block A cores (up to 8 new items, prioritizing mocks with explanations + KICE mix)
    low_ent_added = 0
    for row in ba_entropy_rows:
        if low_ent_added >= 8:
            break
        ba_c = row["block_a"]
        grp = ba_groups[ba_c]
        # Pick an item matching the dominant (pat, hops) of that Block A cluster, not already selected
        top_pat = row["top_pat"]
        candidates = [
            it for it in grp
            if it["primary_pattern_4way"] == top_pat and it["id"] not in selected_reasons
        ]
        # Prefer item closest to Block A medoid or with explanation
        if candidates:
            med_id = row["medoid"]
            pick = next((it for it in candidates if it["id"] == med_id), candidates[0])
            add_sample(pick["id"], f"LOW_ENTROPY_BLOCK_A:{ba_c}(ent={row['entropy_bits']},top={row['top_pat']}:{row['top_pat_share']*100:.0f}%)")
            low_ent_added += 1

    # Stratum 3: Oversaturated / Suspect One-Eyed Village Pockets (fill to 30 items = 8 items)
    pockets = [
        ("OVERSAT_PHOTO_CONCEPT_H1", lambda it: it["fmt_photo_illust"] == 1 and it["primary_pattern_4way"] == "concept" and int(it["reasoning_hops"]) == 1),
        ("OVERSAT_PASSAGE_CONCEPT_H1", lambda it: it["fmt_passage"] == 1 and it["primary_pattern_4way"] == "concept" and int(it["reasoning_hops"]) == 1),
        ("OVERSAT_MODEL_CONCEPT_H2_DEMANDQC", lambda it: it["fmt_model_spatial"] == 1 and it["primary_pattern_4way"] == "concept" and int(it["reasoning_hops"]) == 2 and it["demand_quant_compare"] == 1),
        ("OVERSAT_PROCESS_CONCEPT_H2", lambda it: it["fmt_process_schema"] == 1 and it["primary_pattern_4way"] == "concept" and int(it["reasoning_hops"]) == 2),
        ("OVERSAT_TABLE_CONCEPT_H2_UNK", lambda it: it["fmt_table"] == 1 and it["primary_pattern_4way"] == "concept" and int(it["reasoning_hops"]) == 2 and int(it["unk_entity_cnt"]) >= 1),
        ("OVERSAT_KICE_CONCEPT_H2", lambda it: it["id"].startswith("kice") and it["primary_pattern_4way"] == "concept" and int(it["reasoning_hops"]) == 2),
        ("OVERSAT_KICE_DATATREND_H2", lambda it: it["id"].startswith("kice") and it["primary_pattern_4way"] == "data_trend" and int(it["reasoning_hops"]) == 2),
        ("OVERSAT_CONCEPT_HEAVY_CALC_RULE", lambda it: it["primary_pattern_4way"] == "concept" and (meta_by_id[it["id"]]["eq_hits_exp"] >= 2 or meta_by_id[it["id"]]["calc_hits_exp"] >= 4)),
    ]
    for pname, pred in pockets:
        if len(selected_ids) >= 30:
            break
        cands = [it for it in items if pred(it) and it["id"] not in selected_reasons]
        if cands:
            # Pick middle item deterministically
            pick = cands[len(cands) // 2]
            add_sample(pick["id"], pname)

    # Build strictly blind packets (ZERO Block B/C tags, ZERO CA/Block A labels)
    blind_packets = []
    groundtruth_key = {}
    for idx, iid in enumerate(selected_ids, 1):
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
        groundtruth_key[iid] = {
            "sample_no": idx,
            "stratum_reasons": selected_reasons[iid],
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
                "materials_list": it.get("materials_list", []),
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

    anomalies_out = {
        "meta": {
            "n_items": n_items,
            "n_items_with_explanation": len(exp_items),
            "p15_exp_len": round(p15_exp, 1),
            "p85_exp_len": round(p85_exp, 1),
            "exp_len_by_hops": med_by_hops,
            "knn5_dist_mean": round(knn_mean, 4),
            "knn5_dist_std": round(knn_std, 4),
        },
        "rule_contradictions": {
            "total_flagged_items": len(rule_hits),
            "rule_counts": dict(rule_counts.most_common()),
            "items": rule_hits,
        },
        "knn_outliers_z_ge_1_5": {
            "count": len(knn_outliers),
            "items": knn_outliers,
        },
        "meta_tag_gaps": {
            "count": len(meta_gap_items),
            "items": meta_gap_items,
        },
        "low_entropy_block_a_preview": ba_entropy_rows[:10],
        "blind_sample_summary": {
            "total_samples": len(blind_packets),
            "ca_medoids_count": len(ca_medoids),
            "low_entropy_block_a_added": low_ent_added,
            "oversat_pockets_added": len(blind_packets) - len(ca_medoids) - low_ent_added,
        },
    }

    with open(OUT_DIR / "phase2_quantitative_anomalies.json", "w", encoding="utf-8") as f:
        json.dump(anomalies_out, f, ensure_ascii=False, indent=2)
    with open(OUT_DIR / "phase2_blind_packets.json", "w", encoding="utf-8") as f:
        json.dump(blind_packets, f, ensure_ascii=False, indent=2)
    with open(OUT_DIR / "phase2_blind_groundtruth_key.json", "w", encoding="utf-8") as f:
        json.dump(groundtruth_key, f, ensure_ascii=False, indent=2)

    print("=== Phase 2A (정량·규칙 모순 탐지 + 30문항 블라인드 표본 추출) 완료 ===")
    print(f"규칙 모순 플래그 문항: {len(rule_hits)}건")
    for k_r, v_r in rule_counts.most_common():
        print(f"  - {k_r}: {v_r}건")
    print(f"k-NN 이상치 (z>=1.5): {len(knn_outliers)}건")
    print(f"해설 메타-홉 괴리: {len(meta_gap_items)}건 (해설 중앙 길이: 1홉={med_by_hops['1']['median_exp_len']}자, 2홉={med_by_hops['2']['median_exp_len']}자, 3홉={med_by_hops['3']['median_exp_len']}자)")
    print(f"블라인드 코어 표본: {len(blind_packets)}문항 -> phase2_blind_packets.json")


if __name__ == "__main__":
    main()
