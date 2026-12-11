#!/usr/bin/env python3
"""
Phase 0: Block B (11D) & Block C (14D) 25D 현황 X-ray (정량 스냅샷)
- 대상: C:\Data\01_datasets\vectors\v2\fair_vectors_v2_287.json, unified_v2_287.db
- 기준 클러스터: C:\Data\01_datasets\trends\outputs\cluster_map.json (CA_01~CA_14)
- 출력:
    1. C:\Data\block_bc_audit\phase0_xray_25d_report.json
    2. C:\Data\block_bc_audit\phase0_xray_25d_report.md
"""

import json
import math
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import stats
from sklearn.metrics import normalized_mutual_info_score, silhouette_score

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
FV_PATH = ROOT / r"01_datasets\vectors\v2\fair_vectors_v2_287.json"
DB_PATH = ROOT / r"01_datasets\vectors\v2\unified_v2_287.db"
CM_PATH = ROOT / r"01_datasets\trends\outputs\cluster_map.json"
OUT_DIR = ROOT / "block_bc_audit"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_JSON = OUT_DIR / "phase0_xray_25d_report.json"
OUT_MD = OUT_DIR / "phase0_xray_25d_report.md"


def cramers_v(x_bin: np.ndarray, y_cat: np.ndarray) -> float:
    """Cramér's V between a binary/discrete array and categorical labels."""
    x_vals = np.unique(x_bin)
    y_vals = np.unique(y_cat)
    if len(x_vals) < 2 or len(y_vals) < 2:
        return 0.0
    table = np.zeros((len(x_vals), len(y_vals)), dtype=float)
    x_idx = {v: i for i, v in enumerate(x_vals)}
    y_idx = {v: i for i, v in enumerate(y_vals)}
    for xi, yi in zip(x_bin, y_cat):
        table[x_idx[xi], y_idx[yi]] += 1.0
    chi2, _, _, _ = stats.chi2_contingency(table, correction=False)
    n = table.sum()
    k = min(table.shape) - 1
    if n == 0 or k <= 0:
        return 0.0
    return float(math.sqrt(max(0.0, chi2 / (n * k))))


def dataset_bucket(item: dict) -> str:
    ds = item.get("dataset", "")
    item_id = item.get("id", "")
    if ds.startswith("kice") or item_id.startswith("kice"):
        return "kice"
    if "-g2-" in item_id:
        return "g2"
    if "-g1-" in item_id:
        return "g1"
    return ds or "other"


def classify_structural_pair(d1: str, d2: str) -> str:
    """Distinguish encoded/structural pairs (same one-hot or parent-child) from empirical pairs."""
    one_hot_groups = [
        {"primary_concept", "primary_data_trend", "primary_quant_calc", "primary_inquiry_control"},
        {"hops_1", "hops_2", "hops_3"},
    ]
    for grp in one_hot_groups:
        if d1 in grp and d2 in grp:
            return "structural_onehot_mutex"
    # Check prefix-based one-hot in case dim names differ
    if (d1.startswith("pat_") and d2.startswith("pat_")) or (
        d1.startswith("primary_") and d2.startswith("primary_")
    ):
        return "structural_onehot_mutex"
    if d1.startswith("hops_") and d2.startswith("hops_"):
        return "structural_onehot_mutex"
    parent_child_pairs = [
        ("table", "numeric"),
        ("graph", "complex"),
    ]
    for a, b in parent_child_pairs:
        if (a in d1 and b in d2) or (b in d1 and a in d2):
            return "structural_parent_child"
    return "empirical"


def main():
    # 1. Load data
    with open(FV_PATH, encoding="utf-8") as f:
        fv = json.load(f)
    with open(CM_PATH, encoding="utf-8") as f:
        cm = json.load(f)

    items = fv["items"]
    n_items = len(items)
    slices = fv["slices"]
    dim_names = fv["dim_names"]

    b_start, b_end = slices["block_b"]
    c_start, c_end = slices["block_c"]
    b_dims = dim_names[b_start:b_end]
    c_dims = dim_names[c_start:c_end]
    bc_dims = b_dims + c_dims
    n_b, n_c = len(b_dims), len(c_dims)
    n_bc = len(bc_dims)

    # DB integrity verification
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, block_b_json, block_c_json FROM fair_vectors")
    db_rows = {r[0]: (json.loads(r[1]), json.loads(r[2])) for r in cur.fetchall()}
    conn.close()

    db_match_count = 0
    max_abs_diff = 0.0
    for it in items:
        iid = it["id"]
        if iid in db_rows:
            db_b, db_c = db_rows[iid]
            diff = max(
                np.max(np.abs(np.array(it["block_b"]) - np.array(db_b))),
                np.max(np.abs(np.array(it["block_c"]) - np.array(db_c))),
            )
            max_abs_diff = max(max_abs_diff, float(diff))
            if diff < 1e-9:
                db_match_count += 1

    item_to_ca = cm["item_to_cluster"]
    ca_labels = np.array([item_to_ca[it["id"]] for it in items])
    ca_unique = sorted(set(ca_labels))
    bc_weights = cm.get("bc_weights", {"block_b": 0.30, "block_c": 0.70})
    w_b = float(bc_weights.get("block_b", 0.30))
    w_c = float(bc_weights.get("block_c", 0.70))

    # Build matrices
    Xb = np.array([it["block_b"] for it in items], dtype=float)  # (287, 11), each row L2=1
    Xc = np.array([it["block_c"] for it in items], dtype=float)  # (287, 14), each row L2=1
    Xbc_raw = np.hstack([Xb, Xc])  # (287, 25)
    Xbc_weighted = np.hstack([Xb * math.sqrt(w_b), Xc * math.sqrt(w_c)])  # (287, 25), each row L2=1
    B_bin = (Xbc_raw > 1e-9).astype(int)  # binary activation

    buckets = [dataset_bucket(it) for it in items]
    bucket_counts = Counter(buckets)

    # Unique profiles (4dp)
    uniq_b = len({tuple(np.round(r, 4)) for r in Xb})
    uniq_c = len({tuple(np.round(r, 4)) for r in Xc})
    uniq_bc = len({tuple(np.round(r, 4)) for r in Xbc_raw})

    # Active cardinality per item
    active_b_per_item = B_bin[:, :n_b].sum(axis=1)
    active_c_per_item = B_bin[:, n_b:].sum(axis=1)
    active_bc_per_item = B_bin.sum(axis=1)

    # =========================================================================
    # Task 1: Per-Tag Activation & Energy Distribution
    # =========================================================================
    tag_stats = []
    for j, name in enumerate(bc_dims):
        block = "B" if j < n_b else "C"
        act = B_bin[:, j]
        vals = Xbc_raw[:, j]
        cnt = int(act.sum())
        rate = cnt / n_items

        # Dataset breakdown
        ds_rates = {}
        for bk in ["kice", "g2", "g1"]:
            idx = [i for i, b in enumerate(buckets) if b == bk]
            if idx:
                bk_cnt = int(act[idx].sum())
                ds_rates[bk] = {"count": bk_cnt, "total": len(idx), "rate": round(bk_cnt / len(idx), 4)}

        # Energy share within its own block (mean of v_j^2; sums to 1.0 across block)
        block_energy_share = float(np.mean(vals ** 2))
        mean_val = float(np.mean(vals))
        std_val = float(np.std(vals))
        mean_when_active = float(np.mean(vals[act == 1])) if cnt > 0 else 0.0

        if rate < 0.03:
            freq_flag = "LOW_FREQ (<3%)"
        elif rate < 0.10:
            freq_flag = "BORDERLINE_LOW (3-10%)"
        elif rate > 0.50:
            freq_flag = "OVERSATURATED (>50%)"
        else:
            freq_flag = "NORMAL (10-50%)"

        tag_stats.append({
            "idx": j,
            "dim_name": name,
            "block": block,
            "active_count": cnt,
            "active_rate": round(rate, 4),
            "freq_flag": freq_flag,
            "block_energy_share": round(block_energy_share, 4),
            "mean_val": round(mean_val, 4),
            "std_val": round(std_val, 4),
            "mean_when_active": round(mean_when_active, 4),
            "dataset_breakdown": ds_rates,
        })

    # Supplementary SQL-only categorical metadata distributions
    sql_meta_dist = {}
    for field in ["primary_pattern_4way", "reasoning_hops", "masking_mode", "puzzle_tier", "choice_format_cat", "visual_grade", "is_multi_panel", "panel_count"]:
        c = Counter(str(it.get(field)) for it in items)
        sql_meta_dist[field] = {k: {"count": v, "rate": round(v / n_items, 4)} for k, v in c.most_common()}

    # =========================================================================
    # Task 2: 25x25 Pairwise Jaccard, Containment, Pearson r, Phi
    # =========================================================================
    jaccard_mat = np.zeros((n_bc, n_bc), dtype=float)
    containment_max_mat = np.zeros((n_bc, n_bc), dtype=float)
    pearson_mat = np.zeros((n_bc, n_bc), dtype=float)
    phi_mat = np.zeros((n_bc, n_bc), dtype=float)

    for i in range(n_bc):
        for j in range(n_bc):
            if i == j:
                jaccard_mat[i, j] = 1.0
                containment_max_mat[i, j] = 1.0
                pearson_mat[i, j] = 1.0
                phi_mat[i, j] = 1.0
                continue
            inter = int(np.sum((B_bin[:, i] == 1) & (B_bin[:, j] == 1)))
            union = int(np.sum((B_bin[:, i] == 1) | (B_bin[:, j] == 1)))
            jaccard_mat[i, j] = inter / union if union > 0 else 0.0
            ci = int(B_bin[:, i].sum())
            cj = int(B_bin[:, j].sum())
            p_j_given_i = inter / ci if ci > 0 else 0.0
            p_i_given_j = inter / cj if cj > 0 else 0.0
            containment_max_mat[i, j] = max(p_j_given_i, p_i_given_j)

            if np.std(Xbc_raw[:, i]) > 0 and np.std(Xbc_raw[:, j]) > 0:
                pearson_mat[i, j] = float(np.corrcoef(Xbc_raw[:, i], Xbc_raw[:, j])[0, 1])
            if np.std(B_bin[:, i]) > 0 and np.std(B_bin[:, j]) > 0:
                phi_mat[i, j] = float(np.corrcoef(B_bin[:, i], B_bin[:, j])[0, 1])

    pairwise_highlights = []
    for i in range(n_bc):
        for j in range(i + 1, n_bc):
            d1, d2 = bc_dims[i], bc_dims[j]
            jac = float(jaccard_mat[i, j])
            r_val = float(pearson_mat[i, j])
            phi_val = float(phi_mat[i, j])
            inter = int(np.sum((B_bin[:, i] == 1) & (B_bin[:, j] == 1)))
            ci, cj = int(B_bin[:, i].sum()), int(B_bin[:, j].sum())
            p_j_given_i = inter / ci if ci > 0 else 0.0
            p_i_given_j = inter / cj if cj > 0 else 0.0
            max_cont = max(p_j_given_i, p_i_given_j)
            pair_type = classify_structural_pair(d1, d2)

            if jac >= 0.30 or abs(r_val) >= 0.30 or (max_cont >= 0.85 and inter >= 5):
                pairwise_highlights.append({
                    "dim_1": d1,
                    "dim_2": d2,
                    "block_pair": f"{'B' if i < n_b else 'C'}-{'B' if j < n_b else 'C'}",
                    "pair_type": pair_type,
                    "co_count": inter,
                    "jaccard": round(jac, 4),
                    "pearson_r": round(r_val, 4),
                    "phi": round(phi_val, 4),
                    "p_2_given_1": round(p_j_given_i, 4),
                    "p_1_given_2": round(p_i_given_j, 4),
                })

    pairwise_highlights.sort(key=lambda x: (-x["jaccard"], -abs(x["pearson_r"])))

    # =========================================================================
    # Task 3: CA_01~CA_14 Cluster Separation Contribution Decomposition
    # =========================================================================
    base_sil = float(silhouette_score(Xbc_weighted, ca_labels, metric="cosine"))

    # Exact ANOVA SS decomposition on Xbc_weighted
    grand_mean = Xbc_weighted.mean(axis=0)
    total_ss_per_dim = np.sum((Xbc_weighted - grand_mean) ** 2, axis=0)
    between_ss_per_dim = np.zeros(n_bc, dtype=float)
    within_ss_per_dim = np.zeros(n_bc, dtype=float)

    for ca in ca_unique:
        mask = ca_labels == ca
        sub = Xbc_weighted[mask]
        c_mean = sub.mean(axis=0)
        between_ss_per_dim += len(sub) * ((c_mean - grand_mean) ** 2)
        within_ss_per_dim += np.sum((sub - c_mean) ** 2, axis=0)

    total_between_ss = float(between_ss_per_dim.sum())
    total_all_ss = float(total_ss_per_dim.sum())
    overall_r2 = total_between_ss / total_all_ss if total_all_ss > 0 else 0.0

    block_b_bss_share = float(between_ss_per_dim[:n_b].sum() / total_between_ss) if total_between_ss > 0 else 0.0
    block_c_bss_share = float(between_ss_per_dim[n_b:].sum() / total_between_ss) if total_between_ss > 0 else 0.0

    ca_contrib = []
    for j, name in enumerate(bc_dims):
        block = "B" if j < n_b else "C"
        tss = float(total_ss_per_dim[j])
        bss = float(between_ss_per_dim[j])
        eta2 = bss / tss if tss > 0 else 0.0
        bss_share = bss / total_between_ss if total_between_ss > 0 else 0.0

        # F-stat & p-value across 14 clusters
        groups = [Xbc_weighted[ca_labels == ca, j] for ca in ca_unique]
        if tss > 1e-12:
            f_stat, p_val = stats.f_oneway(*groups)
            f_stat = float(f_stat) if np.isfinite(f_stat) else 0.0
            p_val = float(p_val) if np.isfinite(p_val) else 1.0
        else:
            f_stat, p_val = 0.0, 1.0

        # Binary NMI & Cramér's V with CA
        nmi_ca = float(normalized_mutual_info_score(B_bin[:, j], ca_labels))
        cv_ca = cramers_v(B_bin[:, j], ca_labels)

        # Leave-One-Dimension-Out Silhouette (cosine)
        keep_cols = [c for c in range(n_bc) if c != j]
        X_lodo = Xbc_weighted[:, keep_cols]
        # Avoid zero rows
        row_norms = np.linalg.norm(X_lodo, axis=1)
        if np.all(row_norms > 1e-9):
            lodo_sil = float(silhouette_score(X_lodo, ca_labels, metric="cosine"))
            # Positive drop_impact means removing this dim HURTS silhouette -> dim is helpful
            sil_drop_impact = base_sil - lodo_sil
        else:
            lodo_sil = base_sil
            sil_drop_impact = 0.0

        # Classify role
        if bss_share >= 0.04 or (eta2 >= 0.45 and tag_stats[j]["active_rate"] >= 0.05):
            role = "CORE_SEPARATOR"
        elif bss_share >= 0.015 or eta2 >= 0.25 or sil_drop_impact >= 0.005:
            role = "SECONDARY_SEPARATOR"
        else:
            role = "NOISE_OR_LOW_CONTRIB"

        ca_contrib.append({
            "idx": j,
            "dim_name": name,
            "block": block,
            "active_rate": tag_stats[j]["active_rate"],
            "freq_flag": tag_stats[j]["freq_flag"],
            "eta2": round(eta2, 4),
            "bss_share": round(bss_share, 4),
            "f_stat": round(f_stat, 2),
            "p_val": float(f"{p_val:.3e}"),
            "nmi_with_ca": round(nmi_ca, 4),
            "cramers_v_with_ca": round(cv_ca, 4),
            "lodo_silhouette": round(lodo_sil, 4),
            "sil_drop_impact": round(sil_drop_impact, 4),
            "separation_role": role,
        })

    ca_contrib_sorted = sorted(ca_contrib, key=lambda x: -x["bss_share"])

    # Per-CA cluster signature summary
    cm_meta_map = {c["cluster_id"]: c for c in cm["clusters"]}
    ca_profiles = []
    for ca in ca_unique:
        mask = ca_labels == ca
        sz = int(mask.sum())
        b_rates = B_bin[mask, :n_b].mean(axis=0)
        c_rates = B_bin[mask, n_b:].mean(axis=0)
        all_rates = B_bin[mask].mean(axis=0)
        global_rates = B_bin.mean(axis=0)
        # Top distinguishing tags by (cluster_rate - global_rate) where cluster_rate >= 0.30
        diffs = []
        for j, name in enumerate(bc_dims):
            if all_rates[j] >= 0.30:
                diffs.append((name, round(float(all_rates[j]), 3), round(float(all_rates[j] - global_rates[j]), 3)))
        diffs.sort(key=lambda x: (-x[2], -x[1]))

        c_info = cm_meta_map.get(ca, {})
        ca_profiles.append({
            "cluster_id": ca,
            "label_ko": c_info.get("label_ko", ""),
            "size": sz,
            "share": round(sz / n_items, 4),
            "tier_counts": c_info.get("tier_counts", {}),
            "top_signature_tags": [{"dim": d, "rate": r, "lift_diff": ld} for d, r, ld in diffs[:6]],
        })

    # =========================================================================
    # Build Summary & Save JSON
    # =========================================================================
    low_freq_tags = [t for t in tag_stats if t["freq_flag"] == "LOW_FREQ (<3%)"]
    borderline_low_tags = [t for t in tag_stats if t["freq_flag"] == "BORDERLINE_LOW (3-10%)"]
    oversat_tags = [t for t in tag_stats if t["freq_flag"] == "OVERSATURATED (>50%)"]

    report = {
        "meta": {
            "phase": "Phase 0 - 25D 현황 X-ray (정량 스냅샷)",
            "source_json": str(FV_PATH),
            "source_db": str(DB_PATH),
            "source_cluster_map": str(CM_PATH),
            "n_items": n_items,
            "dataset_counts": dict(bucket_counts),
            "db_json_exact_match": f"{db_match_count}/{n_items} (max_abs_diff={max_abs_diff:.2e})",
            "block_b_dims": b_dims,
            "block_c_dims": c_dims,
            "unique_profiles_4dp": {
                "block_b": uniq_b,
                "block_c": uniq_c,
                "block_bc_combined": uniq_bc,
            },
            "active_cardinality": {
                "block_b_mean": round(float(active_b_per_item.mean()), 2),
                "block_b_min_max": [int(active_b_per_item.min()), int(active_b_per_item.max())],
                "block_c_mean": round(float(active_c_per_item.mean()), 2),
                "block_c_min_max": [int(active_c_per_item.min()), int(active_c_per_item.max())],
                "block_bc_mean": round(float(active_bc_per_item.mean()), 2),
            },
            "ca_baseline": {
                "n_clusters": len(ca_unique),
                "bc_weights": bc_weights,
                "silhouette_cosine": round(base_sil, 4),
                "overall_r2_explained": round(overall_r2, 4),
                "block_b_bss_share": round(block_b_bss_share, 4),
                "block_c_bss_share": round(block_c_bss_share, 4),
            },
        },
        "task1_activation_distribution": {
            "low_freq_candidates_lt_3pct": [t["dim_name"] for t in low_freq_tags],
            "borderline_low_3_to_10pct": [t["dim_name"] for t in borderline_low_tags],
            "oversaturated_candidates_gt_50pct": [t["dim_name"] for t in oversat_tags],
            "per_tag_stats": tag_stats,
            "sql_meta_distributions": sql_meta_dist,
        },
        "task2_pairwise_redundancy": {
            "dim_order": bc_dims,
            "highlights": pairwise_highlights,
            "jaccard_matrix": np.round(jaccard_mat, 4).tolist(),
            "pearson_matrix": np.round(pearson_mat, 4).tolist(),
            "phi_matrix": np.round(phi_mat, 4).tolist(),
        },
        "task3_ca_separation_contribution": {
            "core_separators": [x["dim_name"] for x in ca_contrib_sorted if x["separation_role"] == "CORE_SEPARATOR"],
            "secondary_separators": [x["dim_name"] for x in ca_contrib_sorted if x["separation_role"] == "SECONDARY_SEPARATOR"],
            "noise_or_low_contrib": [x["dim_name"] for x in ca_contrib_sorted if x["separation_role"] == "NOISE_OR_LOW_CONTRIB"],
            "per_tag_contribution": ca_contrib_sorted,
            "ca_cluster_profiles": ca_profiles,
        },
    }

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # =========================================================================
    # Generate Markdown Report
    # =========================================================================
    lines = []
    lines.append("# Phase 0: Block B(11D)·Block C(14D) 25D 현황 X-ray 보고서\n")
    lines.append(f"- **대상 데이터:** `fair_vectors_v2_287.json` / `unified_v2_287.db` (`N={n_items}`, KICE={bucket_counts['kice']}, 고2={bucket_counts['g2']}, 고1={bucket_counts['g1']})")
    lines.append(f"- **DB↔JSON 정합성:** `{db_match_count}/{n_items}` 완전 일치 (`max_abs_diff={max_abs_diff:.2e}`)")
    lines.append(f"- **유니크 벡터 프로필(4dp):** Block B `{uniq_b}종` / Block C `{uniq_c}종` / B+C 결합 `{uniq_bc}종` (전체 287문항)")
    lines.append(f"- **문항당 활성 차원 수:** Block B 평균 `{active_b_per_item.mean():.2f}`개 ({active_b_per_item.min()}~{active_b_per_item.max()}) / Block C 평균 `{active_c_per_item.mean():.2f}`개 ({active_c_per_item.min()}~{active_c_per_item.max()})")
    lines.append(f"- **기존 CA 기준선 (`CA_01~CA_14`, 가중치 B:{w_b:.2f} / C:{w_c:.2f}):** Cosine Silhouette = `{base_sil:.4f}`, 전체 분산 설명률($R^2$) = `{overall_r2*100:.1f}%` (분리 기여 비중: **Block B `{block_b_bss_share*100:.1f}%`** vs **Block C `{block_c_bss_share*100:.1f}%`**)\n")

    lines.append("## 1. 태그별 활성도 및 에너지 분포 (Task 1)\n")
    lines.append(f"- **극저빈도 (`< 3%`, 축소·폐기 후보):** {', '.join(f'`{x}`' for x in report['task1_activation_distribution']['low_freq_candidates_lt_3pct']) or '없음'}")
    lines.append(f"- **경계 저빈도 (`3% ~ 10%`, 주의 관찰):** {', '.join(f'`{x}`' for x in report['task1_activation_distribution']['borderline_low_3_to_10pct']) or '없음'}")
    lines.append(f"- **과포화 (`> 50%`, 세분화 후보):** {', '.join(f'`{x}`' for x in report['task1_activation_distribution']['oversaturated_candidates_gt_50pct']) or '없음'}\n")

    lines.append("| Block | 차원명 | 활성 문항 | 출현율 | 상태 | 블록 에너지 비중 | KICE | 고2 | 고1 |")
    lines.append("|---|---|---:|---:|---|---:|---:|---:|---:|")
    for t in tag_stats:
        k_r = t["dataset_breakdown"].get("kice", {}).get("rate", 0) * 100
        g2_r = t["dataset_breakdown"].get("g2", {}).get("rate", 0) * 100
        g1_r = t["dataset_breakdown"].get("g1", {}).get("rate", 0) * 100
        lines.append(
            f"| {t['block']} | `{t['dim_name']}` | {t['active_count']} | {t['active_rate']*100:.1f}% | {t['freq_flag']} | {t['block_energy_share']*100:.1f}% | {k_r:.1f}% | {g2_r:.1f}% | {g1_r:.1f}% |"
        )

    lines.append("\n## 2. 25×25 쌍별 중복·공출현 주요 쌍 (Task 2)\n")
    lines.append("### 2.1 구조적 결합 쌍 (Parent-Child / One-Hot 상호배타 제외 전 참고)\n")
    lines.append("| 차원 1 | 차원 2 | 유형 | 동시출현 | Jaccard | Pearson r | P(2\|1) | P(1\|2) |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|")
    for p in pairwise_highlights:
        if p["pair_type"] != "empirical":
            lines.append(
                f"| `{p['dim_1']}` | `{p['dim_2']}` | {p['pair_type']} | {p['co_count']} | {p['jaccard']:.3f} | {p['pearson_r']:+.3f} | {p['p_2_given_1']:.2f} | {p['p_1_given_2']:.2f} |"
            )

    lines.append("\n### 2.2 경험적 공출현·상관 주요 쌍 (`Jaccard ≥ 0.30` 또는 `|r| ≥ 0.30` 또는 `포함률 ≥ 0.85`)\n")
    lines.append("| 차원 1 | 차원 2 | 블록 | 동시출현 | Jaccard | Pearson r | Phi | P(2\|1) | P(1\|2) |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|")
    for p in pairwise_highlights:
        if p["pair_type"] == "empirical":
            lines.append(
                f"| `{p['dim_1']}` | `{p['dim_2']}` | {p['block_pair']} | {p['co_count']} | {p['jaccard']:.3f} | {p['pearson_r']:+.3f} | {p['phi']:+.3f} | {p['p_2_given_1']:.2f} | {p['p_1_given_2']:.2f} |"
            )

    lines.append("\n## 3. 기존 `CA_01~CA_14` 클러스터 분리 기여도 분해 (Task 3)\n")
    lines.append("| 순위 | Block | 차원명 | 출현율 | Between-SS 비중 | $\\eta^2$ | F-stat | NMI(CA) | Cramér's V | LODO $\\Delta$Sil | 역할 분류 |")
    lines.append("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for rank, x in enumerate(ca_contrib_sorted, 1):
        lines.append(
            f"| {rank} | {x['block']} | `{x['dim_name']}` | {x['active_rate']*100:.1f}% | {x['bss_share']*100:.2f}% | {x['eta2']:.3f} | {x['f_stat']:.1f} | {x['nmi_with_ca']:.3f} | {x['cramers_v_with_ca']:.3f} | {x['sil_drop_impact']:+.4f} | {x['separation_role']} |"
        )

    lines.append("\n### 3.1 `CA_01~CA_14` 클러스터별 지배 태그 시그니처\n")
    lines.append("| CA ID | 크기 | 비중 | 기존 라벨 | 지배 활성 태그 (클러스터 내 출현율 / 전체 대비 +편차) |")
    lines.append("|---|---:|---:|---|---|")
    for cp in ca_profiles:
        sigs = ", ".join(f"`{s['dim']}` ({s['rate']*100:.0f}%, {s['lift_diff']*100:+.0f}%p)" for s in cp["top_signature_tags"][:4])
        lines.append(f"| {cp['cluster_id']} | {cp['size']} | {cp['share']*100:.1f}% | {cp['label_ko']} | {sigs} |")

    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # Print concise stdout summary
    print("=== Phase 0 X-ray 완료 ===")
    print(f"JSON: {OUT_JSON}")
    print(f"MD:   {OUT_MD}")
    print(f"DB/JSON match: {db_match_count}/{n_items} (max_diff={max_abs_diff:.2e})")
    print(f"Block B dims ({n_b}): {b_dims}")
    print(f"Block C dims ({n_c}): {c_dims}")
    print(f"Low freq (<3%): {report['task1_activation_distribution']['low_freq_candidates_lt_3pct']}")
    print(f"Borderline low (3-10%): {report['task1_activation_distribution']['borderline_low_3_to_10pct']}")
    print(f"Oversaturated (>50%): {report['task1_activation_distribution']['oversaturated_candidates_gt_50pct']}")
    print(f"CA baseline sil={base_sil:.4f}, R2={overall_r2*100:.1f}%, B_share={block_b_bss_share*100:.1f}%, C_share={block_c_bss_share*100:.1f}%")
    print(f"Core separators ({len(report['task3_ca_separation_contribution']['core_separators'])}): {report['task3_ca_separation_contribution']['core_separators']}")
    print(f"Noise/Low contrib ({len(report['task3_ca_separation_contribution']['noise_or_low_contrib'])}): {report['task3_ca_separation_contribution']['noise_or_low_contrib']}")


if __name__ == "__main__":
    main()
