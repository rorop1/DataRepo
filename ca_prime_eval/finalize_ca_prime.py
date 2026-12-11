#!/usr/bin/env python3
"""
Phase 5 Finalization: Freeze E_G4_15_sphe_K11 (K=11) CA' Axis & 2-Axis Cross Matrix
===================================================================================
Produces:
  1. C:\Data\ca_prime_eval\ca_prime_final_clusters.json
  2. C:\Data\ca_prime_eval\ca_prime_centroids.json
  3. C:\Data\ca_prime_eval\block_a_x_ca_prime_matrix.json
  4. C:\Data\ca_prime_eval\block_a_x_ca_prime_matrix.md
"""

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import normalized_mutual_info_score, silhouette_samples

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
OUT_DIR = ROOT / "ca_prime_eval"
CHAMPS_PATH = OUT_DIR / "moo_ca_prime_champions.json"
MASTER_PATH = ROOT / r"block_bc_audit\master_287_v3_19d.json"
BLOCK_A_PATH = ROOT / r"block_a_prime_eval\block_a_final_clusters.json"

sys.path.insert(0, str(OUT_DIR))
import run_moo_ca_prime as moo

# Human-readable semantic labels for E_G4_15_sphe_K11 (verified from cluster profiles)
CLUSTER_LABELS = {
    "CA_01": ("인과·메커니즘 추론 (2~3홉)", "causal_mech_2_3hop"),
    "CA_02": ("직접 개념·지문/대화형 (1홉)", "direct_concept_text_1hop"),
    "CA_03": ("개체 매칭·표/복합형 (2홉)", "entity_matching_table_2hop"),
    "CA_04": ("개체 매칭·공간모형형 (2홉)", "entity_matching_model_2hop"),
    "CA_05": ("직접 개념·공간모형형 (1홉)", "direct_concept_model_1hop"),
    "CA_06": ("직접 개념·사진/표형 (1홉)", "direct_concept_photo_table_1hop"),
    "CA_07": ("정량 계산·수치 추론 (2~3홉)", "quant_calc_2_3hop"),
    "CA_08": ("자료 경향·그래프 해석 (2~3홉)", "data_trend_graph_2_3hop"),
    "CA_09": ("직접 개념·과정도식형 (1홉)", "direct_concept_process_1hop"),
    "CA_10": ("탐구 설계·실험/표형 (2~3홉)", "inquiry_design_exp_table_2_3hop"),
    "CA_11": ("고난도 복합 개체 퍼즐 (3홉)", "entity_matching_puzzle_3hop"),
}


def main():
    champs = json.load(open(CHAMPS_PATH, encoding="utf-8"))
    bt = champs["best_topsis"]
    assert bt["name"] == "E_G4_15_sphe_K11", f"Unexpected champion: {bt['name']}"

    master_list = json.load(open(MASTER_PATH, encoding="utf-8"))
    master = {r["id"]: r for r in master_list}
    ba_full = json.load(open(BLOCK_A_PATH, encoding="utf-8"))
    ba_items = ba_full["items"]
    ba_meta = ba_full["cluster_meta"]

    ids = sorted(master.keys())
    N = len(ids)
    K = bt["K"]
    cfg = bt["cfg"]
    assert N == 287 and K == 11

    Xb_raw = np.array([master[iid]["v3_block_b"] for iid in ids], dtype=np.float64)
    Xc_raw = np.array([master[iid]["v3_block_c"] for iid in ids], dtype=np.float64)
    X_cand = moo.build_feature_matrix(Xb_raw, Xc_raw, cfg)
    S_cand = X_cand @ X_cand.T

    ca_names = [f"CA_{c+1:02d}" for c in range(K)]
    ba_names = [f"C{r:02d}" for r in range(ba_full["K"])]

    asgn = bt["assignments"]
    labels = np.array([int(asgn[iid].split("_")[1]) - 1 for iid in ids], dtype=int)
    samps = silhouette_samples(X_cand, labels, metric="cosine")

    # 1. Compute frozen L2-normalized centroids (11 x 19) & raw mean profiles
    C_mat = np.zeros((K, X_cand.shape[1]), dtype=np.float64)
    centroids_dict = {}
    raw_profiles = {}
    cluster_meta = {}

    for c in range(K):
        cid = ca_names[c]
        idx = np.where(labels == c)[0]
        v = X_cand[idx].mean(axis=0)
        v = v / (np.linalg.norm(v) or 1.0)
        C_mat[c] = v
        centroids_dict[cid] = [round(float(x), 8) for x in v.tolist()]

        raw_b_mean = Xb_raw[idx].mean(axis=0)
        raw_c_mean = Xc_raw[idx].mean(axis=0)
        raw_profiles[cid] = {
            "block_b_mean": {moo.B_NAMES[j]: round(float(raw_b_mean[j]), 4) for j in range(8)},
            "block_c_mean": {
                (moo.C_PAT_NAMES + moo.C_HOP_NAMES + moo.C_AUX_NAMES)[j]: round(float(raw_c_mean[j]), 4)
                for j in range(11)
            },
        }

        sub_S = S_cand[np.ix_(idx, idx)]
        med_local = int(np.argmax(sub_S.mean(axis=1)))
        med_id = ids[idx[med_local]]

        pats = Counter(master[ids[i]]["pat_6way"] for i in idx)
        hops = Counter(int(master[ids[i]]["hops"]) for i in idx)
        kice_ids = [ids[i] for i in idx if master[ids[i]]["dataset"] == "kice2028_37"]
        dom_pat, dom_cnt = pats.most_common(1)[0]
        lbl_ko, lbl_en = CLUSTER_LABELS[cid]

        cluster_meta[cid] = {
            "label_ko": lbl_ko,
            "label_en": lbl_en,
            "n": int(len(idx)),
            "kice_n": int(len(kice_ids)),
            "dominant_pat": dom_pat,
            "pat_purity": round(float(dom_cnt / len(idx)), 4),
            "hops_dist": {str(k): int(v) for k, v in sorted(hops.items())},
            "top_b_rates": {
                moo.B_NAMES[j]: round(float(raw_b_mean[j]), 3)
                for j in np.argsort(raw_b_mean)[::-1]
                if raw_b_mean[j] >= 0.20
            },
            "mean_sil_cand": round(float(np.mean(samps[idx])), 4),
            "neg_sil_cnt": int(np.sum(samps[idx] < 0)),
            "medoid": med_id,
            "kice_anchors": kice_ids[:5],
        }

    # Centroid similarity matrix (for nearest CA' fallback)
    C_sim = C_mat @ C_mat.T
    nearest_ca_map = {}
    for c in range(K):
        row = C_sim[c].copy()
        row[c] = -999.0
        top2 = np.argsort(row)[::-1][:2]
        nearest_ca_map[ca_names[c]] = [
            {"ca": ca_names[int(j)], "centroid_cos": round(float(row[j]), 4)} for j in top2
        ]

    # Verify nearest-centroid re-projection agreement
    sims_item_c = X_cand @ C_mat.T
    reproj_labels = np.argmax(sims_item_c, axis=1)
    reproj_match = int(np.sum(reproj_labels == labels))

    # Build item-level assignments with boundary & secondary hint metadata
    items_out = {}
    boundary_items = []
    for i, iid in enumerate(ids):
        c1 = int(labels[i])
        sim1 = float(sims_item_c[i, c1])
        row = sims_item_c[i].copy()
        row[c1] = -999.0
        c2 = int(np.argmax(row))
        sim2 = float(row[c2])
        margin = sim1 - sim2
        is_neg = bool(samps[i] < 0)
        if is_neg:
            boundary_items.append({
                "id": iid,
                "primary": ca_names[c1],
                "sil_cand": round(float(samps[i]), 4),
                "sim_primary": round(sim1, 4),
                "nearest_other": ca_names[c2],
                "sim_other": round(sim2, 4),
                "pat_6way": master[iid]["pat_6way"],
                "hops": int(master[iid]["hops"]),
                "b_tags": master[iid]["b_tags"],
            })
        items_out[iid] = {
            "primary": ca_names[c1],
            "block_a_primary": ba_items[iid]["primary"],
            "sil_cand": round(float(samps[i]), 4),
            "sim_primary": round(sim1, 4),
            "secondary_hint": {
                "ca": ca_names[c2],
                "sim": round(sim2, 4),
                "margin": round(margin, 4),
            },
            "is_boundary_neg_sil": is_neg,
        }

    projection_spec = {
        "schema": "v3_19d",
        "b_dims": moo.B_NAMES,
        "c_dims": moo.C_PAT_NAMES + moo.C_HOP_NAMES + moo.C_AUX_NAMES,
        "sub_weights": {
            "w_b": cfg["w_b"],
            "w_c": round(1.0 - cfg["w_b"], 6),
            "w_pat": cfg["w_pat"],
            "w_hops": cfg["w_hops"],
            "w_multi_panel": cfg["w_multi_panel"],
            "w_cross": cfg["w_cross"],
            "w_mask": cfg["w_mask"],
        },
        "normalization": "L2_normalize(Xb * b_w) * sqrt(w_b) || L2_normalize(Xc * c_w) * sqrt(1 - w_b), then global L2_normalize",
        "metric": "cosine",
    }

    # Save 1: ca_prime_final_clusters.json
    final_clusters = {
        "status": "FINALIZED",
        "finalized_at": "2026-12-12",
        "source_model": bt["name"],
        "algorithm": f"{cfg['method']} (swap={cfg.get('swap', False)})",
        "centroids_file": "ca_prime_centroids.json",
        "K": K,
        "N": N,
        "projection_spec": projection_spec,
        "metrics": bt["metrics"],
        "diagnostics": bt["diagnostics"],
        "centroid_reprojection_agreement": f"{reproj_match}/{N} ({reproj_match/N*100:.2f}%)",
        "boundary_neg_sil_items": boundary_items,
        "nearest_ca_neighbors": nearest_ca_map,
        "cluster_meta": cluster_meta,
        "items": items_out,
    }
    p_clusters = OUT_DIR / "ca_prime_final_clusters.json"
    with open(p_clusters, "w", encoding="utf-8") as f:
        json.dump(final_clusters, f, ensure_ascii=False, indent=2)

    # Save 2: ca_prime_centroids.json
    final_centroids = {
        "status": "FINALIZED",
        "finalized_at": "2026-12-12",
        "source_model": bt["name"],
        "K": K,
        "vector_dim": int(X_cand.shape[1]),
        "projection_spec": projection_spec,
        "centroids": centroids_dict,
        "raw_mean_profiles": raw_profiles,
        "nearest_ca_neighbors": nearest_ca_map,
    }
    p_centroids = OUT_DIR / "ca_prime_centroids.json"
    with open(p_centroids, "w", encoding="utf-8") as f:
        json.dump(final_centroids, f, ensure_ascii=False, indent=2)

    # 2. Build Block A (22 rows) x CA' (11 cols) 2-Axis Cross Matrix
    id_to_i = {iid: i for i, iid in enumerate(ids)}
    cell_primary = defaultdict(list)
    cell_secondary = defaultdict(list)

    for iid in ids:
        row_ba = ba_items[iid]["primary"]
        col_ca = asgn[iid]
        cell_primary[(row_ba, col_ca)].append(iid)
        for sec in ba_items[iid].get("secondary", []):
            cell_secondary[(sec["cluster"], col_ca)].append({
                "id": iid,
                "from_primary_block_a": row_ba,
                "weight": sec["weight"],
            })

    total_cells = len(ba_names) * len(ca_names)
    active_cells = 0
    dense_cells = 0
    sparse_cells = 0
    empty_cells = 0
    dense_items = 0
    sparse_list = []

    matrix_cells = {}
    row_totals = {}
    col_totals = Counter()

    for r in ba_names:
        matrix_cells[r] = {}
        r_tot = 0
        for c_idx, c in enumerate(ca_names):
            p_ids = sorted(cell_primary[(r, c)])
            s_items = cell_secondary[(r, c)]
            cnt = len(p_ids)
            r_tot += cnt
            col_totals[c] += cnt

            if cnt >= 3:
                tier = "dense"
                dense_cells += 1
                active_cells += 1
                dense_items += cnt
            elif cnt >= 1:
                tier = "sparse"
                sparse_cells += 1
                active_cells += 1
                sparse_list.append({"row": r, "col": c, "count": cnt, "items": p_ids, "secondary_bridges": len(s_items)})
            else:
                tier = "empty"
                empty_cells += 1

            # Cell representative anchor medoid
            anchor_medoid = None
            kice_anchors = [iid for iid in p_ids if master[iid]["dataset"] == "kice2028_37"]
            if cnt == 1:
                anchor_medoid = p_ids[0]
            elif cnt >= 2:
                idxs = [id_to_i[iid] for iid in p_ids]
                sub_S = S_cand[np.ix_(idxs, idxs)]
                mean_in = sub_S.mean(axis=1)
                sim_c = sims_item_c[idxs, c_idx]
                # Primary criterion: mean intra-cell similarity; tie-breaker: similarity to CA' centroid
                best_local = int(np.lexsort((-sim_c, -mean_in))[0])
                anchor_medoid = p_ids[best_local]

            matrix_cells[r][c] = {
                "count": cnt,
                "density_tier": tier,
                "kice_count": len(kice_anchors),
                "mock_count": cnt - len(kice_anchors),
                "anchor_medoid": anchor_medoid,
                "kice_anchors": kice_anchors,
                "items": p_ids,
                "secondary_bridge_items": s_items,
                "nearest_ca_fallbacks": nearest_ca_map[c],
            }
        row_totals[r] = r_tot

    nmi_val = float(normalized_mutual_info_score([ba_items[iid]["primary"] for iid in ids], labels))

    matrix_out = {
        "status": "FINALIZED",
        "finalized_at": "2026-12-12",
        "row_axis": {"name": "Block A", "K": len(ba_names), "source": "block_a_prime_eval/block_a_final_clusters.json"},
        "col_axis": {"name": "CA'", "K": len(ca_names), "source": "ca_prime_eval/ca_prime_final_clusters.json", "model": bt["name"]},
        "summary": {
            "N_primary": N,
            "N_secondary_block_a_links": sum(len(v) for v in cell_secondary.values()),
            "total_cells": total_cells,
            "active_cells": active_cells,
            "dense_cells_ge3": dense_cells,
            "sparse_cells_1_2": sparse_cells,
            "empty_cells": empty_cells,
            "dense_item_coverage": round(dense_items / N, 4),
            "nmi_block_a_ca_prime": round(nmi_val, 4),
            "orthogonality_1_minus_nmi": round(1.0 - nmi_val, 4),
        },
        "row_meta": {
            r: {
                "n": row_totals[r],
                "top_stds": ba_meta[r]["top_stds"],
                "medoid": ba_meta[r]["medoid"],
            }
            for r in ba_names
        },
        "col_meta": {
            c: {
                "n": int(col_totals[c]),
                "label_ko": cluster_meta[c]["label_ko"],
                "dominant_pat": cluster_meta[c]["dominant_pat"],
                "medoid": cluster_meta[c]["medoid"],
            }
            for c in ca_names
        },
        "sparse_cells_list": sparse_list,
        "cells": matrix_cells,
    }
    p_matrix = OUT_DIR / "block_a_x_ca_prime_matrix.json"
    with open(p_matrix, "w", encoding="utf-8") as f:
        json.dump(matrix_out, f, ensure_ascii=False, indent=2)

    # Save 4: Readable Markdown summary of the 2-axis cross matrix
    md_lines = [
        "# Block A (22행) × CA' (11열) 2축 교차 매트릭스 (`E_G4_15_sphe_K11`)",
        "",
        f"- **확정일**: 2026-12-12 | **총 문항**: {N}문항 (Primary) + {matrix_out['summary']['N_secondary_block_a_links']}건 (Block A Secondary 참고 연결)",
        f"- **매트릭스 밀도**: 전체 {total_cells}셀 중 활성 **{active_cells}셀** (밀집 ≥3: **{dense_cells}셀**, 문항 커버리지 **{dense_items}/{N} = {dense_items/N*100:.1f}%** · 희소 1~2: **{sparse_cells}셀** · 공백: **{empty_cells}셀**)",
        f"- **축 직교성**: `NMI(Block A, CA') = {nmi_val:.4f}` (`1 - NMI = {1.0 - nmi_val:.4f}`)",
        f"- **중심 벡터 재투영 일치율**: `{reproj_match}/{N} ({reproj_match/N*100:.2f}%)`",
        "",
        "## 1. 열 축 (`CA_01 ~ CA_11`) 정의",
        "| 열 ID | 레이블 | 문항(KICE) | 추론 원형 (100%) | 홉 | 대표 Medoid |",
        "|---|---|---:|---|---|---|",
    ]
    for c in ca_names:
        cm = cluster_meta[c]
        hops_s = ", ".join(f"{k}홉:{v}" for k, v in cm["hops_dist"].items())
        md_lines.append(
            f"| `{c}` | {cm['label_ko']} | {cm['n']} ({cm['kice_n']}) | `{cm['dominant_pat'].replace('c_pat_', '')}` | {hops_s} | `{cm['medoid']}` |"
        )

    md_lines += [
        "",
        "## 2. 22 × 11 셀별 Primary 문항 수 (괄호: `+Secondary 참고`)",
        "| Block A (대표 성취기준) | " + " | ".join(ca_names) + " | 합계 |",
        "|---|" + "|".join(["---:"] * len(ca_names)) + "|---:|",
    ]
    for r in ba_names:
        top_std = ba_meta[r]["top_stds"][0][0]
        row_cells = []
        for c in ca_names:
            cell = matrix_cells[r][c]
            cnt = cell["count"]
            sec_n = len(cell["secondary_bridge_items"])
            if cnt == 0 and sec_n == 0:
                row_cells.append("·")
            elif cnt == 0:
                row_cells.append(f"0(+{sec_n})")
            elif sec_n > 0:
                row_cells.append(f"**{cnt}**(+{sec_n})" if cnt >= 3 else f"{cnt}(+{sec_n})")
            else:
                row_cells.append(f"**{cnt}**" if cnt >= 3 else f"{cnt}")
        md_lines.append(f"| `{r}` ({top_std}) | " + " | ".join(row_cells) + f" | **{row_totals[r]}** |")
    md_lines.append("| **합계** | " + " | ".join(f"**{col_totals[c]}**" for c in ca_names) + f" | **{N}** |")

    p_md = OUT_DIR / "block_a_x_ca_prime_matrix.md"
    with open(p_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    print("=== FINALIZATION COMPLETE ===")
    print(f"  [1] {p_clusters}")
    print(f"  [2] {p_centroids}")
    print(f"  [3] {p_matrix}")
    print(f"  [4] {p_md}")
    print(f"  Centroid re-projection agreement: {reproj_match}/{N} ({reproj_match/N*100:.2f}%)")
    print(f"  Matrix: {active_cells}/{total_cells} active | {dense_cells} dense (>=3, {dense_items}/{N}={dense_items/N*100:.1f}%) | {sparse_cells} sparse (1~2) | {empty_cells} empty")
    print(f"  NMI(Block A, CA') = {nmi_val:.4f} (Orthogonality = {1.0 - nmi_val:.4f})")


if __name__ == "__main__":
    main()
