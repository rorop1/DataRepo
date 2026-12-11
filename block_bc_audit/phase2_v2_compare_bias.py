#!/usr/bin/env python3
"""
Phase 2 v2 (Phase 1 완전 반영) 대조 및 통합(v1 30 + v2 35 = 65문항) Systematic Bias Matrix 생성
출력:
  - C:\Data\block_bc_audit\phase2_audit_report.json (v2 + 통합 65문항)
  - C:\Data\block_bc_audit\phase2_audit_report.md
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sklearn.metrics import cohen_kappa_score

sys.stdout.reconfigure(encoding="utf-8")

OUT_DIR = Path(r"C:\Data\block_bc_audit")

B_FIELDS = [
    "fmt_table", "is_numeric_table", "fmt_graph", "fmt_graph_complex",
    "fmt_exp_setup", "fmt_model_spatial", "fmt_photo_illust",
    "fmt_process_schema", "fmt_passage", "fmt_dialogue",
    "has_same_type_multi_panel",
]

C_BIN_MAP = [
    ("solve_multi_synthesis", "multi_synthesis"),
    ("demand_quant_compare", "demand_quant_compare"),
    ("demand_causal_predict", "demand_causal_predict"),
    ("unk_entity_cnt", "unk_entity"),
    ("unk_value_cnt", "unk_value"),
    ("unk_axis_cond_cnt", "unk_axis_cond"),
    ("unk_relation_cnt", "unk_relation"),
]


def safe_kappa(y1, y2) -> float:
    if len(set(y1)) <= 1 and len(set(y2)) <= 1:
        return 1.0 if y1 == y2 else 0.0
    try:
        k = float(cohen_kappa_score(y1, y2))
        return round(k, 4) if k == k else 0.0
    except Exception:
        return 0.0


def evaluate_set(blind_list, gt_map):
    n = len(blind_list)
    b_metrics = {}
    for fld in B_FIELDS:
        y_ex = [int(gt_map[r["id"]]["existing_block_b"][fld]) for r in blind_list]
        y_bl = [int(r["blind_b"][fld]) for r in blind_list]
        agree = sum(a == b for a, b in zip(y_ex, y_bl))
        b_metrics[fld] = {
            "agreement": round(agree / n, 4),
            "kappa": safe_kappa(y_ex, y_bl),
            "existing_pos": sum(y_ex),
            "blind_pos": sum(y_bl),
            "existing_overtag": sum(a == 1 and b == 0 for a, b in zip(y_ex, y_bl)),
            "existing_undertag": sum(a == 0 and b == 1 for a, b in zip(y_ex, y_bl)),
        }

    pat_ex = [gt_map[r["id"]]["existing_block_c"]["primary_pattern_4way"] for r in blind_list]
    pat_bl = [r["blind_c"]["pattern"] for r in blind_list]
    pat_conf = defaultdict(Counter)
    for a, b in zip(pat_ex, pat_bl):
        pat_conf[a][b] += 1

    hops_ex = [int(gt_map[r["id"]]["existing_block_c"]["reasoning_hops"]) for r in blind_list]
    hops_bl = [int(r["blind_c"]["hops"]) for r in blind_list]
    hops_conf = defaultdict(Counter)
    for a, b in zip(hops_ex, hops_bl):
        hops_conf[str(a)][str(b)] += 1

    c_bin_metrics = {}
    for ex_k, bl_k in C_BIN_MAP:
        y_ex = [int(gt_map[r["id"]]["existing_block_c"][ex_k] > 0) for r in blind_list]
        y_bl = [int(r["blind_c"][bl_k] > 0) for r in blind_list]
        agree = sum(a == b for a, b in zip(y_ex, y_bl))
        c_bin_metrics[ex_k] = {
            "agreement": round(agree / n, 4),
            "kappa": safe_kappa(y_ex, y_bl),
            "existing_pos": sum(y_ex),
            "blind_pos": sum(y_bl),
            "existing_overtag": sum(a == 1 and b == 0 for a, b in zip(y_ex, y_bl)),
            "existing_undertag": sum(a == 0 and b == 1 for a, b in zip(y_ex, y_bl)),
        }

    concept_subtypes = Counter()
    for r in blind_list:
        if gt_map[r["id"]]["existing_block_c"]["primary_pattern_4way"] == "concept":
            st = r["blind_c"]["concept_subtype"] or f"NON_CONCEPT:{r['blind_c']['pattern']}"
            concept_subtypes[st] += 1

    return {
        "n": n,
        "block_b": b_metrics,
        "pattern": {
            "agreement": round(sum(a == b for a, b in zip(pat_ex, pat_bl)) / n, 4),
            "kappa": safe_kappa(pat_ex, pat_bl),
            "confusion": {k: dict(v) for k, v in pat_conf.items()},
        },
        "hops": {
            "agreement": round(sum(a == b for a, b in zip(hops_ex, hops_bl)) / n, 4),
            "kappa": safe_kappa(hops_ex, hops_bl),
            "confusion": {k: dict(v) for k, v in hops_conf.items()},
        },
        "block_c_binary": c_bin_metrics,
        "existing_concept_heterogeneity": dict(concept_subtypes.most_common()),
    }


def main():
    with open(OUT_DIR / "phase2_v2_blind_coding.json", encoding="utf-8") as f:
        v2_blind = json.load(f)
    with open(OUT_DIR / "phase2_v2_groundtruth_key.json", encoding="utf-8") as f:
        v2_gt = json.load(f)
    with open(OUT_DIR / "phase2_blind_coding.json", encoding="utf-8") as f:
        v1_blind = json.load(f)
    with open(OUT_DIR / "phase2_blind_groundtruth_key.json", encoding="utf-8") as f:
        v1_gt = json.load(f)
    with open(OUT_DIR / "phase2_quantitative_anomalies.json", encoding="utf-8") as f:
        anom = json.load(f)

    # Evaluate v2 (35 items)
    v2_eval = evaluate_set(v2_blind, v2_gt)

    # Stratum breakdown for v2
    stratum_eval = {}
    for st in ["A_P1_ALARM_CORE", "B_CA_CORE_OVERSAT", "C_OUTLIER_RULE"]:
        sub = [r for r in v2_blind if v2_gt[r["id"]]["stratum"] == st]
        if sub:
            ev = evaluate_set(sub, v2_gt)
            b_any_diff = sum(
                1 for r in sub
                if any(int(v2_gt[r["id"]]["existing_block_b"][fld]) != int(r["blind_b"][fld]) for fld in B_FIELDS)
            )
            c_pat_or_hop_diff = sum(
                1 for r in sub
                if v2_gt[r["id"]]["existing_block_c"]["primary_pattern_4way"] != r["blind_c"]["pattern"]
                or int(v2_gt[r["id"]]["existing_block_c"]["reasoning_hops"]) != int(r["blind_c"]["hops"])
            )
            stratum_eval[st] = {
                "n": len(sub),
                "pattern_agree": ev["pattern"]["agreement"],
                "hops_agree": ev["hops"]["agreement"],
                "any_block_b_diff_rate": round(b_any_diff / len(sub), 4),
                "pat_or_hop_diff_rate": round(c_pat_or_hop_diff / len(sub), 4),
                "multi_synth_agree": ev["block_c_binary"]["solve_multi_synthesis"]["agreement"],
                "demand_qc_agree": ev["block_c_binary"]["demand_quant_compare"]["agreement"],
                "demand_cp_agree": ev["block_c_binary"]["demand_causal_predict"]["agreement"],
            }

    # Pooled v1 + v2 (65 unique items)
    pooled_gt = {**v1_gt, **v2_gt}
    seen = set()
    pooled_blind = []
    for r in v2_blind + v1_blind:
        if r["id"] not in seen:
            seen.add(r["id"])
            pooled_blind.append(r)
    pooled_eval = evaluate_set(pooled_blind, pooled_gt)

    # Detailed v2 discrepancy log
    v2_log = []
    for r in v2_blind:
        iid = r["id"]
        g = v2_gt[iid]
        ex_b, bl_b = g["existing_block_b"], r["blind_b"]
        ex_c, bl_c = g["existing_block_c"], r["blind_c"]
        b_diffs = [f"{fld}:{ex_b[fld]}->{bl_b[fld]}" for fld in B_FIELDS if int(ex_b[fld]) != int(bl_b[fld])]
        c_diffs = []
        if ex_c["primary_pattern_4way"] != bl_c["pattern"]:
            c_diffs.append(f"pat:{ex_c['primary_pattern_4way']}->{bl_c['pattern']}")
        if int(ex_c["reasoning_hops"]) != int(bl_c["hops"]):
            c_diffs.append(f"hops:{ex_c['reasoning_hops']}->{bl_c['hops']}")
        for ex_k, bl_k in C_BIN_MAP:
            ve, vb = int(ex_c[ex_k] > 0), int(bl_c[bl_k] > 0)
            if ve != vb:
                c_diffs.append(f"{ex_k}:{ve}->{vb}")
        v2_log.append({
            "sample_no": r["sample_no"],
            "id": iid,
            "stratum": g["stratum"],
            "stratum_details": g["stratum_details"],
            "block_a": g["block_a"],
            "ca": g["ca"],
            "existing": f"{ex_c['primary_pattern_4way']}+h{ex_c['reasoning_hops']}",
            "blind": f"{bl_c['pattern']}+h{bl_c['hops']}",
            "b_diffs": b_diffs,
            "c_diffs": c_diffs,
            "note": r["note"],
        })

    report = {
        "meta": {
            "phase": "Phase 2 v2 (Phase 1 완전 반영 재감사 + 통합 65문항 편향 매트릭스)",
            "v2_sample_n": len(v2_blind),
            "pooled_unique_n": len(pooled_blind),
            "dataset_coverage_pct": round(len(pooled_blind) / 287 * 100, 1),
        },
        "quantitative_anomalies": {
            "rule_contradictions_total": anom["rule_contradictions"]["total_flagged_items"],
            "rule_counts": anom["rule_contradictions"]["rule_counts"],
            "knn_outliers_count": anom["knn_outliers_z_ge_1_5"]["count"],
            "meta_tag_gaps_count": anom["meta_tag_gaps"]["count"],
        },
        "v2_stratum_breakdown": stratum_eval,
        "v2_eval_35": v2_eval,
        "pooled_eval_65": pooled_eval,
        "v2_item_log": v2_log,
    }

    with open(OUT_DIR / "phase2_audit_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # Markdown report
    md = []
    md.append("# Phase 2 (v2): Phase 1 반영 재감사 및 65문항 통합 Systematic Bias Matrix\n")
    md.append(f"- **v2 신규 블라인드 표본:** **35문항** (Phase 1 외눈박이 경보 14/14행 100% + CA 14/14 100% + Phase 1 로컬 이상치×규칙모순 10건)")
    md.append(f"- **누적 블라인드 감사 커버리지 (v1 30 + v2 35):** **65문항 / 287문항 ({len(pooled_blind)/287*100:.1f}%)**\n")

    md.append("## 1. v2 계층별 불일치율 (코어 vs 이상치·규칙모순)\n")
    md.append("| 계층 (Stratum) | n | Pattern 일치 | Hops 일치 | Block B 1개 이상 차이 | Multi-Synth 일치 | Demand QC 일치 | Demand CP 일치 |")
    md.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for st, sv in stratum_eval.items():
        md.append(
            f"| `{st}` | {sv['n']} | {sv['pattern_agree']*100:.1f}% | {sv['hops_agree']*100:.1f}% | {sv['any_block_b_diff_rate']*100:.1f}% | {sv['multi_synth_agree']*100:.1f}% | {sv['demand_qc_agree']*100:.1f}% | {sv['demand_cp_agree']*100:.1f}% |"
        )

    md.append("\n## 2. 통합 65문항 Systematic Bias Matrix (v1 30 + v2 35)\n")
    md.append(f"- **`primary_pattern_4way` 일치도:** `{v2_eval['pattern']['agreement']*100:.1f}%` (v2, $\\kappa={v2_eval['pattern']['kappa']:.3f}$) / **`{pooled_eval['pattern']['agreement']*100:.1f}%`** (통합 65건, $\\kappa={pooled_eval['pattern']['kappa']:.3f}$)")
    md.append(f"- **`reasoning_hops` 일치도:** `{v2_eval['hops']['agreement']*100:.1f}%` (v2, $\\kappa={v2_eval['hops']['kappa']:.3f}$) / **`{pooled_eval['hops']['agreement']*100:.1f}%`** (통합 65건, $\\kappa={pooled_eval['hops']['kappa']:.3f}$)\n")

    md.append("### 2.1 기존 `pat_concept` 내부 이질성 분해 (통합 65문항 중 기존 `concept` 문항)\n")
    md.append("| 블라인드 판정 하위 뼈대 | 문항 수 |")
    md.append("|---|---:|")
    for k, v in pooled_eval["existing_concept_heterogeneity"].items():
        md.append(f"| `{k}` | {v} |")

    md.append("\n### 2.2 `primary_pattern_4way` 혼동 행렬 (통합 65건, 기존 → 블라인드)\n")
    md.append("| 기존 태그 | 블라인드 판정 분포 |")
    md.append("|---|---|")
    for k, v in sorted(pooled_eval["pattern"]["confusion"].items()):
        md.append(f"| `{k}` | {', '.join(f'`{bk}`:{bv}' for bk, bv in sorted(v.items(), key=lambda x: -x[1]))} |")

    md.append("\n### 2.3 Block B (11D) 태그별 일치도 및 과잉/누락 편향 (통합 65건)\n")
    md.append("| Block B 태그 | v2 일치율 | 통합 일치율 | 통합 $\\kappa$ | 기존 활성 | 블라인드 활성 | 기존 과잉(+1) | 기존 누락(-1) |")
    md.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for fld in B_FIELDS:
        m2 = v2_eval["block_b"][fld]
        mp = pooled_eval["block_b"][fld]
        md.append(f"| `{fld}` | {m2['agreement']*100:.1f}% | {mp['agreement']*100:.1f}% | {mp['kappa']:.3f} | {mp['existing_pos']} | {mp['blind_pos']} | {mp['existing_overtag']} | {mp['existing_undertag']} |")

    md.append("\n### 2.4 Block C 이진·은닉 태그별 일치도 및 편향 (통합 65건)\n")
    md.append("| Block C 태그 | v2 일치율 | 통합 일치율 | 통합 $\\kappa$ | 기존 활성 | 블라인드 활성 | 기존 과잉(+1) | 기존 누락(-1) |")
    md.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for ex_k, _ in C_BIN_MAP:
        m2 = v2_eval["block_c_binary"][ex_k]
        mp = pooled_eval["block_c_binary"][ex_k]
        md.append(f"| `{ex_k}` | {m2['agreement']*100:.1f}% | {mp['agreement']*100:.1f}% | {mp['kappa']:.3f} | {mp['existing_pos']} | {mp['blind_pos']} | {mp['existing_overtag']} | {mp['existing_undertag']} |")

    md.append("\n### 2.5 v2 35문항 불일치 상세 로그\n")
    md.append("| # | 문항 ID | 계층 | BA/CA | 기존 → 블라인드 | Block B 차이 | Block C 차이 |")
    md.append("|---:|---|---|---|---|---|---|")
    for d in v2_log:
        md.append(
            f"| {d['sample_no']} | `{d['id']}` | `{d['stratum']}` | {d['block_a']}/{d['ca']} | `{d['existing']}` → `{d['blind']}` | {', '.join(d['b_diffs']) or '-'} | {', '.join(d['c_diffs']) or '-'} |"
        )

    with open(OUT_DIR / "phase2_audit_report.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print("=== Phase 2 v2 (35건) + 통합 (65건) 대조 완료 ===")
    print("v2 계층별 요약:")
    for st, sv in stratum_eval.items():
        print(f"  {st} (n={sv['n']}): pat={sv['pattern_agree']*100:.1f}%, hops={sv['hops_agree']*100:.1f}%, B_diff={sv['any_block_b_diff_rate']*100:.1f}%, multi_syn={sv['multi_synth_agree']*100:.1f}%, d_qc={sv['demand_qc_agree']*100:.1f}%")
    print(f"\n[통합 65건] Pattern: {pooled_eval['pattern']['agreement']*100:.1f}% (k={pooled_eval['pattern']['kappa']}), Hops: {pooled_eval['hops']['agreement']*100:.1f}% (k={pooled_eval['hops']['kappa']})")
    print("통합 pat_concept 분해:", pooled_eval["existing_concept_heterogeneity"])
    print("통합 Pattern 혼동:", pooled_eval["pattern"]["confusion"])
    print("\n[통합 65건] Block B 불일치 상위 5개:")
    for fld, m in sorted(pooled_eval["block_b"].items(), key=lambda x: x[1]["agreement"])[:5]:
        print(f"  {fld}: agree={m['agreement']*100:.1f}%, k={m['kappa']}, over={m['existing_overtag']}, under={m['existing_undertag']}")
    print("\n[통합 65건] Block C 이진 불일치 상위 5개:")
    for fld, m in sorted(pooled_eval["block_c_binary"].items(), key=lambda x: x[1]["agreement"])[:5]:
        print(f"  {fld}: agree={m['agreement']*100:.1f}%, k={m['kappa']}, over={m['existing_overtag']}, under={m['existing_undertag']}")


if __name__ == "__main__":
    main()
