#!/usr/bin/env python3
"""
Phase 1: 렌즈 1 — Block A(22개 군집 + 31개 성취기준) 기준 Block B·C 교차 감사 (Cross-Axis Audit)
- 수행 항목:
  1. 내용 종속 태그 색출 (Block A의 그림자): Cramér's V, NMI, Top-1/Top-2 Block A 편중도
  2. 행 내 외눈박이 마을 경보: 단일 Block A 군집 내 Block B·C 엔트로피/동질성 경보
  3. 행 내 로컬 이상치 추출: 동일 Block A 군집 내 B·C 거리 기반 개별 오태깅 후보 큐
- 출력:
  1. C:\Data\block_bc_audit\phase1_cross_axis_report.json
  2. C:\Data\block_bc_audit\phase1_cross_axis_report.md
"""

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import stats
from sklearn.metrics import normalized_mutual_info_score
from sklearn.metrics.pairwise import cosine_distances, cosine_similarity

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
FV_PATH = ROOT / r"01_datasets\vectors\v2\fair_vectors_v2_287.json"
BA_PATH = ROOT / r"block_a_prime_eval\block_a_final_clusters.json"
CM_PATH = ROOT / r"01_datasets\trends\outputs\cluster_map.json"
P2_ANOM_PATH = ROOT / r"block_bc_audit\phase2_quantitative_anomalies.json"
P2_BLIND_PATH = ROOT / r"block_bc_audit\phase2_blind_groundtruth_key.json"
OUT_DIR = ROOT / "block_bc_audit"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def cramers_v(x, y) -> float:
    x_vals = list(dict.fromkeys(x))
    y_vals = list(dict.fromkeys(y))
    if len(x_vals) < 2 or len(y_vals) < 2:
        return 0.0
    xi = {v: i for i, v in enumerate(x_vals)}
    yi = {v: i for i, v in enumerate(y_vals)}
    tab = np.zeros((len(x_vals), len(y_vals)), dtype=float)
    for a, b in zip(x, y):
        tab[xi[a], yi[b]] += 1.0
    chi2, _, _, _ = stats.chi2_contingency(tab, correction=False)
    n = tab.sum()
    k = min(tab.shape) - 1
    if n == 0 or k <= 0:
        return 0.0
    return float(math.sqrt(max(0.0, chi2 / (n * k))))


def shannon_entropy(labels) -> float:
    if not labels:
        return 0.0
    c = Counter(labels)
    n = len(labels)
    probs = np.array([v / n for v in c.values()], dtype=float)
    return float(-np.sum(probs * np.log2(probs + 1e-12)))


def main():
    with open(FV_PATH, encoding="utf-8") as f:
        fv = json.load(f)
    with open(BA_PATH, encoding="utf-8") as f:
        ba = json.load(f)
    with open(CM_PATH, encoding="utf-8") as f:
        cm = json.load(f)

    p2_rule_ids = set()
    if P2_ANOM_PATH.exists():
        with open(P2_ANOM_PATH, encoding="utf-8") as f:
            p2a = json.load(f)
        p2_rule_ids = {x["id"] for x in p2a.get("rule_contradictions", {}).get("items", [])}

    p2_blind_ids = set()
    if P2_BLIND_PATH.exists():
        with open(P2_BLIND_PATH, encoding="utf-8") as f:
            p2b = json.load(f)
        p2_blind_ids = set(p2b.keys())

    items = fv["items"]
    n_items = len(items)
    slices = fv["slices"]
    dim_names = fv["dim_names"]
    b_dims = dim_names[slices["block_b"][0]:slices["block_b"][1]]
    c_dims = dim_names[slices["block_c"][0]:slices["block_c"][1]]
    bc_dims = b_dims + c_dims
    n_b, n_c = len(b_dims), len(c_dims)

    bc_weights = cm.get("bc_weights", {"block_b": 0.30, "block_c": 0.70})
    w_b, w_c = float(bc_weights["block_b"]), float(bc_weights["block_c"])
    item_to_ca = cm["item_to_cluster"]
    ba_meta = ba["cluster_meta"]

    Xb = np.array([it["block_b"] for it in items], dtype=float)
    Xc = np.array([it["block_c"] for it in items], dtype=float)
    Xbc_raw = np.hstack([Xb, Xc])
    Xbc_w = np.hstack([Xb * math.sqrt(w_b), Xc * math.sqrt(w_c)])
    B_bin = (Xbc_raw > 1e-9).astype(int)

    ba_labels = [ba["items"][it["id"]]["primary"] for it in items]
    std_labels = [it["primary_standard"] for it in items]
    dom_labels = [str(it["domain_num"]) for it in items]
    ca_labels = [item_to_ca[it["id"]] for it in items]

    # Baseline 2-axis orthogonality: Block A (22) vs CA (14)
    nmi_ba_ca = float(normalized_mutual_info_score(ba_labels, ca_labels))
    cv_ba_ca = cramers_v(ba_labels, ca_labels)

    # =========================================================================
    # Task 1A: 내용 종속 태그 색출 (Block A의 그림자)
    # =========================================================================
    tag_dep_rows = []
    for j, name in enumerate(bc_dims):
        block = "B" if j < n_b else "C"
        act = B_bin[:, j]
        cnt = int(act.sum())
        rate = cnt / n_items

        cv_ba = cramers_v(act, ba_labels)
        nmi_ba = float(normalized_mutual_info_score(act, ba_labels))
        cv_std = cramers_v(act, std_labels)
        nmi_std = float(normalized_mutual_info_score(act, std_labels))
        cv_dom = cramers_v(act, dom_labels)

        # Distribution of active items across Block A clusters
        active_ba = [ba_labels[i] for i in range(n_items) if act[i] == 1]
        ba_cnts = Counter(active_ba)
        top_ba = ba_cnts.most_common(3)
        top1_share = top_ba[0][1] / cnt if cnt > 0 else 0.0
        top2_share = sum(v for _, v in top_ba[:2]) / cnt if cnt > 0 else 0.0
        n_active_ba = len(ba_cnts)
        ba_ent = shannon_entropy(active_ba)
        max_ent = math.log2(22)
        norm_ent = ba_ent / max_ent if max_ent > 0 else 0.0

        # Also check chi2 p-value with Block A
        ba_unique = sorted(set(ba_labels))
        tab = np.zeros((2, len(ba_unique)), dtype=float)
        ba_idx = {v: i for i, v in enumerate(ba_unique)}
        for a, b in zip(act, ba_labels):
            tab[int(a), ba_idx[b]] += 1.0
        _, p_ba, _, _ = stats.chi2_contingency(tab, correction=False)

        # Classify content dependency
        if cv_ba >= 0.45 or (top2_share >= 0.45 and cv_ba >= 0.35):
            dep_flag = "HIGH_CONTENT_SHADOW"
        elif cv_ba >= 0.35 or top2_share >= 0.38:
            dep_flag = "MODERATE_CONTENT_BIAS"
        else:
            dep_flag = "CONTENT_INDEPENDENT"

        top_ba_fmt = []
        for bc_id, bc_n in top_ba:
            stds = [s[0] for s in ba_meta[bc_id].get("top_stds", [])[:2]]
            top_ba_fmt.append({
                "block_a": bc_id,
                "count": bc_n,
                "share_of_tag": round(bc_n / cnt, 4) if cnt > 0 else 0.0,
                "top_stds": stds,
            })

        tag_dep_rows.append({
            "dim_name": name,
            "block": block,
            "active_count": cnt,
            "active_rate": round(rate, 4),
            "cramers_v_block_a": round(cv_ba, 4),
            "p_val_block_a": float(f"{p_ba:.3e}"),
            "nmi_block_a": round(nmi_ba, 4),
            "cramers_v_std31": round(cv_std, 4),
            "nmi_std31": round(nmi_std, 4),
            "cramers_v_domain6": round(cv_dom, 4),
            "active_block_a_clusters": n_active_ba,
            "norm_entropy_block_a": round(norm_ent, 4),
            "top1_ba_share": round(top1_share, 4),
            "top2_ba_share": round(top2_share, 4),
            "top_block_a_clusters": top_ba_fmt,
            "dependency_flag": dep_flag,
        })

    tag_dep_rows.sort(key=lambda x: (-x["cramers_v_block_a"], -x["top2_ba_share"]))

    # =========================================================================
    # Task 1B: 행 내 외눈박이 마을 경보 (Low-Entropy Block A Rows)
    # =========================================================================
    ba_to_idxs = defaultdict(list)
    for i, bc_id in enumerate(ba_labels):
        ba_to_idxs[bc_id].append(i)

    row_entropy_report = []
    for bc_id in sorted(ba_to_idxs.keys()):
        idxs = ba_to_idxs[bc_id]
        sz = len(idxs)
        sub_items = [items[i] for i in idxs]
        sub_X = Xbc_w[idxs]

        # Intra-row pairwise cosine similarity of Block B+C
        if sz >= 2:
            sim_mat = cosine_similarity(sub_X)
            iu = np.triu_indices(sz, k=1)
            intra_bc_sim = float(sim_mat[iu].mean())
        else:
            intra_bc_sim = 1.0

        pats = [it["primary_pattern_4way"] for it in sub_items]
        combos = [f"{it['primary_pattern_4way']}+h{it['reasoning_hops']}" for it in sub_items]
        cas = [item_to_ca[it["id"]] for it in sub_items]

        top_pat, top_pat_n = Counter(pats).most_common(1)[0]
        top_combo, top_combo_n = Counter(combos).most_common(1)[0]
        top_ca, top_ca_n = Counter(cas).most_common(1)[0]

        pat_share = top_pat_n / sz
        combo_share = top_combo_n / sz
        ca_share = top_ca_n / sz

        ent_pat = shannon_entropy(pats)
        ent_combo = shannon_entropy(combos)
        ent_ca = shannon_entropy(cas)

        # Dominant Block B format inside row
        b_act_rates = B_bin[idxs, :n_b].mean(axis=0)
        top_b_j = int(np.argmax(b_act_rates))
        top_b_name = b_dims[top_b_j]
        top_b_rate = float(b_act_rates[top_b_j])

        # Alarm flags
        alarms = []
        if pat_share >= 0.85:
            alarms.append(f"PAT_DOMINANCE>={pat_share*100:.0f}%")
        if combo_share >= 0.65:
            alarms.append(f"COMBO_DOMINANCE>={combo_share*100:.0f}%")
        if ca_share >= 0.50:
            alarms.append(f"CA_DOMINANCE>={ca_share*100:.0f}%")
        if intra_bc_sim >= 0.72:
            alarms.append(f"HIGH_INTRA_BC_SIM({intra_bc_sim:.2f})")

        audited_in_p2 = [it["id"] for it in sub_items if it["id"] in p2_blind_ids]
        top_stds = [f"{s[0]}({s[1]})" for s in ba_meta[bc_id].get("top_stds", [])[:3]]

        row_entropy_report.append({
            "block_a": bc_id,
            "size": sz,
            "top_stds": top_stds,
            "top_pat": top_pat,
            "top_pat_share": round(pat_share, 4),
            "top_combo": top_combo,
            "top_combo_share": round(combo_share, 4),
            "top_ca": top_ca,
            "top_ca_share": round(ca_share, 4),
            "top_b_format": top_b_name,
            "top_b_rate": round(top_b_rate, 4),
            "entropy_combo_bits": round(ent_combo, 4),
            "entropy_ca_bits": round(ent_ca, 4),
            "intra_bc_cos_sim": round(intra_bc_sim, 4),
            "one_eyed_alarms": alarms,
            "p2_blind_audited_count": len(audited_in_p2),
            "p2_blind_audited_ids": audited_in_p2,
        })

    row_entropy_report.sort(key=lambda x: (-len(x["one_eyed_alarms"]), x["entropy_combo_bits"], -x["intra_bc_cos_sim"]))

    # =========================================================================
    # Task 1C: 행 내 로컬 이상치 추출 (Within-Block A Local B·C Outliers)
    # =========================================================================
    local_outliers = []
    for bc_id, idxs in sorted(ba_to_idxs.items()):
        sz = len(idxs)
        if sz < 4:
            continue
        sub_X = Xbc_w[idxs]
        centroid = sub_X.mean(axis=0, keepdims=True)
        dists_c = cosine_distances(sub_X, centroid).ravel()
        mean_d = float(dists_c.mean())
        std_d = float(dists_c.std())
        z_scores = (dists_c - mean_d) / (std_d + 1e-9)

        # Row dominant pattern & hops
        sub_items = [items[i] for i in idxs]
        dom_pat = Counter(it["primary_pattern_4way"] for it in sub_items).most_common(1)[0][0]
        dom_hops = Counter(int(it["reasoning_hops"]) for it in sub_items).most_common(1)[0][0]
        b_rates = B_bin[idxs, :n_b].mean(axis=0)
        dom_b = b_dims[int(np.argmax(b_rates))]

        for local_i, global_i in enumerate(idxs):
            it = items[global_i]
            iid = it["id"]
            d_c = float(dists_c[local_i])
            z_c = float(z_scores[local_i])
            if z_c >= 1.5 and d_c >= 0.40:
                fmts = [k.replace("fmt_", "") for k in ["fmt_table", "fmt_graph", "fmt_exp_setup", "fmt_model_spatial", "fmt_photo_illust", "fmt_process_schema", "fmt_passage", "fmt_dialogue"] if it[k]]
                local_outliers.append({
                    "id": iid,
                    "block_a": bc_id,
                    "row_size": sz,
                    "ca": item_to_ca[iid],
                    "dist_to_row_bc_centroid": round(d_c, 4),
                    "row_z_score": round(z_c, 2),
                    "item_pat_hops": f"{it['primary_pattern_4way']}+h{it['reasoning_hops']}",
                    "row_dom_pat_hops": f"{dom_pat}+h{dom_hops}",
                    "item_formats": fmts,
                    "row_dom_format": dom_b,
                    "puzzle_tier": it["puzzle_tier"],
                    "also_flagged_in_phase2_rules": iid in p2_rule_ids,
                })

    local_outliers.sort(key=lambda x: (-x["row_z_score"], -x["dist_to_row_bc_centroid"]))

    # =========================================================================
    # Save JSON & Markdown
    # =========================================================================
    high_shadow = [x["dim_name"] for x in tag_dep_rows if x["dependency_flag"] == "HIGH_CONTENT_SHADOW"]
    mod_shadow = [x["dim_name"] for x in tag_dep_rows if x["dependency_flag"] == "MODERATE_CONTENT_BIAS"]
    alarm_rows = [r for r in row_entropy_report if r["one_eyed_alarms"]]

    report = {
        "meta": {
            "phase": "Phase 1 - Block A 기준 Block B·C 교차 감사 (Cross-Axis Audit)",
            "n_items": n_items,
            "n_block_a_clusters": len(ba_to_idxs),
            "baseline_orthogonality_ba22_vs_ca14": {
                "nmi": round(nmi_ba_ca, 4),
                "cramers_v": round(cv_ba_ca, 4),
            },
        },
        "task1a_content_shadow_tags": {
            "high_content_shadow": high_shadow,
            "moderate_content_bias": mod_shadow,
            "per_tag_dependency": tag_dep_rows,
        },
        "task1b_low_entropy_rows": {
            "alarm_row_count": len(alarm_rows),
            "alarm_rows": [r["block_a"] for r in alarm_rows],
            "all_22_rows": row_entropy_report,
        },
        "task1c_local_outliers": {
            "count": len(local_outliers),
            "overlap_with_phase2_rules": sum(1 for x in local_outliers if x["also_flagged_in_phase2_rules"]),
            "items": local_outliers,
        },
    }

    with open(OUT_DIR / "phase1_cross_axis_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    md = []
    md.append("# Phase 1: `Block A` 기준 `Block B·C` 교차 감사 보고서 (Cross-Axis Audit)\n")
    md.append(f"- **기준 닻:** 확정 `Block A` 22개 군집 (`C00~C21`, `N=287`) + 31개 성취기준")
    md.append(f"- **기존 2축 직교성 기준선 (`Block A 22` × `CA 14`):** NMI = `{nmi_ba_ca:.4f}`, Cramér's V = `{cv_ba_ca:.4f}`\n")

    md.append("## 1. 내용 종속 태그 색출 (`Block A`의 그림자)\n")
    md.append(f"- **고종속 그림자 후보 (`HIGH_CONTENT_SHADOW`, {len(high_shadow)}개):** {', '.join(f'`{x}`' for x in high_shadow) or '없음'}")
    md.append(f"- **중등도 내용 편중 (`MODERATE_CONTENT_BIAS`, {len(mod_shadow)}개):** {', '.join(f'`{x}`' for x in mod_shadow) or '없음'}\n")
    md.append("| Block | 차원명 | 활성 | Cramér's V (BA22) | NMI (BA22) | Cramér's V (Std31) | Top-2 BA 비중 | 주요 편중 Block A (성취기준) | 판정 |")
    md.append("|---|---|---:|---:|---:|---:|---:|---|---|")
    for r in tag_dep_rows:
        top2_str = ", ".join(f"{t['block_a']}({t['count']}건/{t['share_of_tag']*100:.0f}%, {'/'.join(t['top_stds'])})" for t in r["top_block_a_clusters"][:2])
        md.append(
            f"| {r['block']} | `{r['dim_name']}` | {r['active_count']} | {r['cramers_v_block_a']:.3f} | {r['nmi_block_a']:.3f} | {r['cramers_v_std31']:.3f} | {r['top2_ba_share']*100:.1f}% | {top2_str} | {r['dependency_flag']} |"
        )

    md.append("\n## 2. 행 내 외눈박이 마을 경보 (`Block A` 22개 행 엔트로피 진단)\n")
    md.append(f"- **경보 플래그 행:** 총 **{len(alarm_rows)}개** / 22개 행\n")
    md.append("| Block A | n | 주요 성취기준 | 지배 Pattern (비중) | 지배 Pat+Hop (비중) | 지배 CA (비중) | 행내 B·C 유사도 | 경보 플래그 | P2 블라인드 감사 |")
    md.append("|---|---:|---|---|---|---|---:|---|---|")
    for r in row_entropy_report:
        al = ", ".join(r["one_eyed_alarms"]) if r["one_eyed_alarms"] else "-"
        p2s = f"{r['p2_blind_audited_count']}건" if r["p2_blind_audited_count"] else "미감사"
        md.append(
            f"| {r['block_a']} | {r['size']} | {', '.join(r['top_stds'][:2])} | `{r['top_pat']}` ({r['top_pat_share']*100:.0f}%) | `{r['top_combo']}` ({r['top_combo_share']*100:.0f}%) | {r['top_ca']} ({r['top_ca_share']*100:.0f}%) | {r['intra_bc_cos_sim']:.3f} | {al} | {p2s} |"
        )

    md.append("\n## 3. 행 내 로컬 이상치 큐 (개별 오태깅 후보, `row_z ≥ 1.5` & `dist ≥ 0.40`)\n")
    md.append(f"- **검출 문항 수:** 총 **{len(local_outliers)}건** (이 중 Phase 2 규칙 모순과 중첩: **{report['task1c_local_outliers']['overlap_with_phase2_rules']}건**)\n")
    md.append("| 문항 ID | Block A | CA | 행내 z | 중심 거리 | 문항 Pat+Hop (vs 행 지배) | 문항 포맷 (vs 행 지배) | 퍼즐 | P2 규칙중첩 |")
    md.append("|---|---|---|---:|---:|---|---|---|---|")
    for x in local_outliers:
        md.append(
            f"| `{x['id']}` | {x['block_a']}({x['row_size']}) | {x['ca']} | {x['row_z_score']:.2f} | {x['dist_to_row_bc_centroid']:.3f} | `{x['item_pat_hops']}` (vs `{x['row_dom_pat_hops']}`) | {','.join(x['item_formats'])} (vs `{x['row_dom_format']}`) | {x['puzzle_tier']} | {'Y' if x['also_flagged_in_phase2_rules'] else '-'} |"
        )

    with open(OUT_DIR / "phase1_cross_axis_report.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print("=== Phase 1 (Block A 기준 교차 감사) 완료 ===")
    print(f"Baseline Block A(22) vs CA(14): NMI={nmi_ba_ca:.4f}, Cramér's V={cv_ba_ca:.4f}")
    print(f"HIGH_CONTENT_SHADOW ({len(high_shadow)}): {high_shadow}")
    print(f"MODERATE_CONTENT_BIAS ({len(mod_shadow)}): {mod_shadow}")
    print(f"One-eyed village alarm rows ({len(alarm_rows)}/22): {[r['block_a'] for r in alarm_rows]}")
    print(f"Within-row local outliers: {len(local_outliers)}건 (P2 규칙 중첩 {report['task1c_local_outliers']['overlap_with_phase2_rules']}건)")


if __name__ == "__main__":
    main()
