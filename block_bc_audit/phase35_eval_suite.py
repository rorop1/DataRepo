#!/usr/bin/env python3
"""
Phase 3.5: End-to-End `Code + LLM + Prompt` Multi-Objective Evaluation Suite (6 Objectives)
Evaluates any set of candidate algorithm runs in `phase35_runs/*.json` against `bench_24_gold.json`.

6 Objective Functions (all in [0, 1], higher = better):
  O1_Pat6_MacroF1  (0.25): 6-way primary reasoning Macro-F1 (end-to-end)
  O2_BlockB_F1     (0.20): Block B' 8D micro-F1 (end-to-end)
  O3_Hops_Acc      (0.15): Reasoning hops (1/2/3) exact accuracy (end-to-end)
  O4_Aux_Struct    (0.10): 0.5 * Acc(c_cross_panel_link) + 0.5 * (1 - MAE(c_hidden_masking))
  O5_Inv_Clean     (0.15): Raw LLM pre-repair INV-1~5 clean item ratio (measures native Prompt+LLM fidelity)
  O6_Downstream_CA (0.15): Downstream CA' clustering quality on predicted v3_19d vectors
                           (0.5 * Gold 6-way Purity + 0.5 * normalized Cosine Silhouette, ward_l2 K=6)
"""

import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from sklearn.metrics import cohen_kappa_score, f1_score, silhouette_score

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
AUDIT_DIR = ROOT / "block_bc_audit"
BENCH_DIR = AUDIT_DIR / "phase35_bench"
RUNS_DIR = AUDIT_DIR / "phase35_runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = ROOT / r"01_datasets\vectors\v2\unified_v2_287.db"
GOLD_PATH = BENCH_DIR / "bench_24_gold.json"

B_V3 = [
    "b_table", "b_graph", "b_exp_setup", "b_model_spatial",
    "b_process_schema", "b_photo_illust", "b_text_narrative", "b_multi_panel",
]
C_PATS_V3 = [
    "c_pat_direct_concept", "c_pat_entity_matching", "c_pat_causal_mech",
    "c_pat_data_trend", "c_pat_quant_calc", "c_pat_inquiry_design",
]
VIS_TAGS = {"b_graph", "b_exp_setup", "b_model_spatial", "b_process_schema", "b_photo_illust"}

OBJ_KEYS = [
    "O1_Pat6_MacroF1",
    "O2_BlockB_F1",
    "O3_Hops_Acc",
    "O4_Aux_Struct",
    "O5_Inv_Clean",
    "O6_Downstream_CA",
]
TOPSIS_WEIGHTS = np.array([0.25, 0.20, 0.15, 0.10, 0.15, 0.15], dtype=float)


def load_has_figure_map() -> dict:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, has_figure FROM fair_vectors").fetchall()
    return {r[0]: bool(r[1]) for r in rows}


def normalize_pred_record(rec: dict) -> dict:
    b_raw = rec.get("b_tags", rec.get("b", []))
    if isinstance(b_raw, dict):
        b_set = {k for k, v in b_raw.items() if v and k in B_V3}
    else:
        b_set = {k for k in b_raw if k in B_V3}
    pat = rec.get("pat", rec.get("primary_reasoning_6way", "c_pat_direct_concept"))
    if pat not in C_PATS_V3:
        pat = "c_pat_direct_concept"
    hops = int(rec.get("hops", rec.get("reasoning_hops", 2)))
    hops = max(1, min(3, hops))
    cross = int(bool(rec.get("cross", rec.get("c_cross_panel_link", 0))))
    mask = float(rec.get("mask", rec.get("c_hidden_masking", 0.0)))
    if mask < 0.25:
        mask = 0.0
    elif mask < 0.75:
        mask = 0.5
    else:
        mask = 1.0
    return {
        "id": rec["id"],
        "b": b_set,
        "pat": pat,
        "hops": hops,
        "cross": cross,
        "mask": mask,
    }


def check_invariants(rec: dict, has_fig: bool) -> list:
    errs = []
    b = rec["b"]
    if not has_fig:
        vis = b & VIS_TAGS
        if vis:
            errs.append(f"INV-1:{sorted(vis)}")
    if rec["cross"] == 1 and "b_multi_panel" not in b:
        errs.append("INV-2")
    if rec["pat"] == "c_pat_direct_concept" and (rec["hops"] == 3 or rec["mask"] > 0.5):
        errs.append("INV-3")
    if rec["hops"] == 1 and (rec["cross"] == 1 or rec["mask"] > 0.5):
        errs.append("INV-4")
    if rec["pat"] == "c_pat_entity_matching" and (rec["mask"] < 0.5 or rec["hops"] == 1):
        errs.append("INV-5")
    return errs


def apply_code_post_repair(rec: dict, has_fig: bool) -> dict:
    r = {
        "id": rec["id"],
        "b": set(rec["b"]),
        "pat": rec["pat"],
        "hops": rec["hops"],
        "cross": rec["cross"],
        "mask": rec["mask"],
    }
    # INV-1
    if not has_fig:
        r["b"] -= VIS_TAGS
    # Ensure at least one core B tag
    core_b = r["b"] - {"b_multi_panel"}
    if not core_b:
        r["b"].add("b_text_narrative")
        core_b = {"b_text_narrative"}
    if len(core_b) >= 2:
        r["b"].add("b_multi_panel")
    # INV-2
    if r["cross"] == 1 and "b_multi_panel" not in r["b"]:
        r["cross"] = 0
    # INV-3
    if r["pat"] == "c_pat_direct_concept":
        if r["hops"] == 3:
            r["hops"] = 2
        if r["mask"] > 0.5:
            r["mask"] = 0.5
    # INV-5
    if r["pat"] == "c_pat_entity_matching":
        if r["mask"] < 0.5:
            r["mask"] = 0.5
        if r["hops"] == 1:
            r["hops"] = 2
    # INV-4
    if r["hops"] == 1:
        r["cross"] = 0
        if r["mask"] > 0.5:
            r["mask"] = 0.5
    return r


def to_weighted_v3_matrix(records: list) -> np.ndarray:
    """Build E_G1_12 weighted v3_19d matrix for downstream CA' clustering."""
    # E_G1_12 weights: w_b=0.15, w_pat=0.961, w_hops=1.069, w_cross=0.0, w_mask=0.0, w_multi_panel=0.051
    rows = []
    for r in records:
        b_core = [1.0 if k in r["b"] else 0.0 for k in B_V3[:7]]
        b_mp = [1.0 if "b_multi_panel" in r["b"] else 0.0]
        b_vec = np.array(b_core + [b_mp[0] * 0.051], dtype=float)
        bn = np.linalg.norm(b_vec)
        if bn > 0:
            b_vec = b_vec / bn
        b_vec = b_vec * np.sqrt(0.15)

        pat_vec = np.array([1.0 if r["pat"] == p else 0.0 for p in C_PATS_V3], dtype=float) * 0.961
        hops_vec = np.array([1.0 if r["hops"] == h else 0.0 for h in (1, 2, 3)], dtype=float) * 1.069
        c_vec = np.concatenate([pat_vec, hops_vec, [0.0, 0.0]])
        cn = np.linalg.norm(c_vec)
        if cn > 0:
            c_vec = c_vec / cn
        c_vec = c_vec * np.sqrt(0.85)
        rows.append(np.concatenate([b_vec, c_vec]))
    return np.vstack(rows)


def eval_run(run_path: Path, gold_list: list, has_fig_map: dict) -> dict:
    data = json.loads(run_path.read_text(encoding="utf-8"))
    meta = data.get("meta", {})
    post_repair = bool(meta.get("post_repair", False))
    preds_raw = {r["id"]: normalize_pred_record(r) for r in data["items"]}

    gold_pats, pred_pats = [], []
    gold_hops, pred_hops = [], []
    gold_cross, pred_cross = [], []
    gold_mask, pred_mask = [], []
    gold_b_flat, pred_b_flat = [], []

    raw_inv_viol = 0
    final_inv_viol = 0
    final_recs = []
    errors = []
    b_dim_err = Counter()
    pat_conf = Counter()

    for g in gold_list:
        iid = g["id"]
        hf = has_fig_map[iid]
        raw_p = preds_raw.get(iid)
        if raw_p is None:
            raw_p = {"id": iid, "b": set(), "pat": "c_pat_direct_concept", "hops": 2, "cross": 0, "mask": 0.0}

        raw_errs = check_invariants(raw_p, hf)
        if raw_errs:
            raw_inv_viol += 1

        fin_p = apply_code_post_repair(raw_p, hf) if post_repair else raw_p
        fin_errs = check_invariants(fin_p, hf)
        if fin_errs:
            final_inv_viol += 1
        final_recs.append(fin_p)

        gb = [int(x > 0) for x in g["v3_block_b"]]
        pb = [int(k in fin_p["b"]) for k in B_V3]
        gold_b_flat.extend(gb)
        pred_b_flat.extend(pb)
        for k, gv, pv in zip(B_V3, gb, pb):
            if gv != pv:
                b_dim_err[f"{k}:{'FN' if gv==1 else 'FP'}"] += 1

        gp = g["gold_pat_6way"]
        pp = fin_p["pat"]
        gold_pats.append(gp)
        pred_pats.append(pp)
        if gp != pp:
            pat_conf[f"{gp} -> {pp}"] += 1

        gh = int(g["gold_hops"])
        ph = int(fin_p["hops"])
        gold_hops.append(gh)
        pred_hops.append(ph)

        gc = int(g["v3_block_c"][9] > 0)
        pc = int(fin_p["cross"])
        gold_cross.append(gc)
        pred_cross.append(pc)

        gm = float(g["v3_block_c"][10])
        pm = float(fin_p["mask"])
        gold_mask.append(gm)
        pred_mask.append(pm)

        if gp != pp or gh != ph or gc != pc or abs(gm - pm) > 1e-6 or gb != pb or raw_errs:
            errors.append({
                "id": iid,
                "pat": f"{gp} vs {pp}" if gp != pp else "OK",
                "hops": f"{gh} vs {ph}" if gh != ph else "OK",
                "cross": f"{gc} vs {pc}" if gc != pc else "OK",
                "mask": f"{gm} vs {pm}" if abs(gm - pm) > 1e-6 else "OK",
                "b_diffs": [f"{k}:{gv}->{pv}" for k, gv, pv in zip(B_V3, gb, pb) if gv != pv],
                "raw_inv_errs": raw_errs,
            })

    n = len(gold_list)
    o1 = float(f1_score(gold_pats, pred_pats, labels=C_PATS_V3, average="macro", zero_division=0))
    o2 = float(f1_score(gold_b_flat, pred_b_flat, average="binary", zero_division=0))
    o3 = sum(a == b for a, b in zip(gold_hops, pred_hops)) / n
    cross_acc = sum(a == b for a, b in zip(gold_cross, pred_cross)) / n
    mask_mae = sum(abs(a - b) for a, b in zip(gold_mask, pred_mask)) / n
    o4 = 0.5 * cross_acc + 0.5 * max(0.0, 1.0 - mask_mae)
    o5 = 1.0 - (raw_inv_viol / n)

    # O6: Downstream CA' clustering on predicted v3_19d
    X = to_weighted_v3_matrix(final_recs)
    Z = linkage(X, method="ward")
    labels = fcluster(Z, t=6, criterion="maxclust")
    # Purity against gold_pat_6way
    cl_map = defaultdict(list)
    for lbl, gp in zip(labels, gold_pats):
        cl_map[lbl].append(gp)
    purity = sum(Counter(v).most_common(1)[0][1] for v in cl_map.values()) / n
    try:
        sil = float(silhouette_score(X, labels, metric="cosine")) if len(set(labels)) > 1 else 0.0
    except Exception:
        sil = 0.0
    sil_norm = max(0.0, min(1.0, (sil + 1.0) / 2.0))
    o6 = 0.5 * purity + 0.5 * sil_norm

    pat_acc = sum(a == b for a, b in zip(gold_pats, pred_pats)) / n
    pat_kappa = float(cohen_kappa_score(gold_pats, pred_pats))

    return {
        "run_id": meta.get("run_id", run_path.stem),
        "stage": meta.get("stage", "unknown"),
        "description": meta.get("description", ""),
        "post_repair": post_repair,
        "objectives": {
            "O1_Pat6_MacroF1": round(o1, 4),
            "O2_BlockB_F1": round(o2, 4),
            "O3_Hops_Acc": round(o3, 4),
            "O4_Aux_Struct": round(o4, 4),
            "O5_Inv_Clean": round(o5, 4),
            "O6_Downstream_CA": round(o6, 4),
        },
        "diagnostics": {
            "pat_acc": round(pat_acc, 4),
            "pat_kappa": round(pat_kappa, 4),
            "cross_acc": round(cross_acc, 4),
            "mask_mae": round(mask_mae, 4),
            "raw_inv_violations": raw_inv_viol,
            "final_inv_violations": final_inv_viol,
            "ca_purity": round(purity, 4),
            "ca_sil_cos": round(sil, 4),
            "top_pat_confusions": pat_conf.most_common(6),
            "top_b_errors": b_dim_err.most_common(8),
        },
        "error_count": len(errors),
        "errors": errors,
    }


def compute_pareto_and_topsis(results: list):
    M = np.array([[r["objectives"][k] for k in OBJ_KEYS] for r in results], dtype=float)
    n = len(results)
    # Pareto front (maximization)
    pareto = [True] * n
    for i in range(n):
        for j in range(n):
            if i != j and np.all(M[j] >= M[i] - 1e-9) and np.any(M[j] > M[i] + 1e-9):
                pareto[i] = False
                break
    # TOPSIS (fixed ideal [1..1] vs nadir [0..0] OR min-max; use fixed [0,1] bounds so scores are stable across generations!)
    # Plus also compute relative TOPSIS
    w = TOPSIS_WEIGHTS
    d_pos = np.sqrt(np.sum((w * (1.0 - M)) ** 2, axis=1))
    d_neg = np.sqrt(np.sum((w * (M - 0.0)) ** 2, axis=1))
    topsis = d_neg / (d_pos + d_neg + 1e-12)

    for i, r in enumerate(results):
        r["pareto"] = pareto[i]
        r["topsis"] = round(float(topsis[i]), 4)
    results.sort(key=lambda x: (-x["topsis"], -x["objectives"]["O1_Pat6_MacroF1"]))
    return results


def main():
    gold_list = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    has_fig_map = load_has_figure_map()
    run_files = sorted(RUNS_DIR.glob("*.json"))
    if not run_files:
        print("No runs found in", RUNS_DIR)
        return
    results = [eval_run(p, gold_list, has_fig_map) for p in run_files]
    results = compute_pareto_and_topsis(results)

    print(f"=== Evaluated {len(results)} Code+LLM+Prompt Runs on Bench-24 ===")
    print(f"{'Rank':<4} {'Run ID':<28} {'Stage':<9} {'Par':<4} {'TOPSIS':<7} {'O1_Pat':<7} {'O2_B8':<7} {'O3_Hop':<7} {'O4_Aux':<7} {'O5_Inv':<7} {'O6_CA':<7}")
    for idx, r in enumerate(results, 1):
        o = r["objectives"]
        print(
            f"{idx:<4} {r['run_id']:<28} {r['stage']:<9} {'Y' if r['pareto'] else 'N':<4} "
            f"{r['topsis']:<7.4f} {o['O1_Pat6_MacroF1']:<7.4f} {o['O2_BlockB_F1']:<7.4f} "
            f"{o['O3_Hops_Acc']:<7.4f} {o['O4_Aux_Struct']:<7.4f} {o['O5_Inv_Clean']:<7.4f} {o['O6_Downstream_CA']:<7.4f}"
        )

    out_json = AUDIT_DIR / "phase35_algo_moo_report.json"
    out_json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nSaved:", out_json)


if __name__ == "__main__":
    main()
