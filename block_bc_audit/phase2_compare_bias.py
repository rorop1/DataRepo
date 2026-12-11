#!/usr/bin/env python3
"""
Phase 2 (Step 2C): 블라인드 코어 감사 대조 및 체계적 편향 리포트 생성
- 입력:
    1. phase2_blind_coding.json
    2. phase2_blind_groundtruth_key.json
    3. phase2_quantitative_anomalies.json
- 출력:
    1. C:\Data\block_bc_audit\phase2_audit_report.json
    2. C:\Data\block_bc_audit\phase2_audit_report.md
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sklearn.metrics import cohen_kappa_score

sys.stdout.reconfigure(encoding="utf-8")

OUT_DIR = Path(r"C:\Data\block_bc_audit")


def safe_kappa(y1, y2) -> float:
    if len(set(y1)) <= 1 and len(set(y2)) <= 1:
        return 1.0 if y1 == y2 else 0.0
    try:
        k = float(cohen_kappa_score(y1, y2))
        return round(k, 4) if k == k else 0.0
    except Exception:
        return 0.0


def main():
    with open(OUT_DIR / "phase2_blind_coding.json", encoding="utf-8") as f:
        blind = json.load(f)
    with open(OUT_DIR / "phase2_blind_groundtruth_key.json", encoding="utf-8") as f:
        gt = json.load(f)
    with open(OUT_DIR / "phase2_quantitative_anomalies.json", encoding="utf-8") as f:
        anom = json.load(f)

    n = len(blind)
    assert n == len(gt), f"Mismatch {n} vs {len(gt)}"

    # Compare Block B binary flags
    b_fields = [
        "fmt_table", "is_numeric_table", "fmt_graph", "fmt_graph_complex",
        "fmt_exp_setup", "fmt_model_spatial", "fmt_photo_illust",
        "fmt_process_schema", "fmt_passage", "fmt_dialogue",
        "has_same_type_multi_panel",
    ]
    b_metrics = {}
    for fld in b_fields:
        y_ex = [int(gt[row["id"]]["existing_block_b"][fld]) for row in blind]
        y_bl = [int(row["blind_b"][fld]) for row in blind]
        agree = sum(a == b for a, b in zip(y_ex, y_bl))
        ex_only = sum(a == 1 and b == 0 for a, b in zip(y_ex, y_bl))  # existing over-tag
        bl_only = sum(a == 0 and b == 1 for a, b in zip(y_ex, y_bl))  # existing under-tag
        b_metrics[fld] = {
            "agreement": round(agree / n, 4),
            "kappa": safe_kappa(y_ex, y_bl),
            "existing_pos": sum(y_ex),
            "blind_pos": sum(y_bl),
            "existing_overtag": ex_only,
            "existing_undertag": bl_only,
        }

    # Compare Block C categorical & binary fields
    pat_ex = [gt[row["id"]]["existing_block_c"]["primary_pattern_4way"] for row in blind]
    pat_bl = [row["blind_c"]["pattern"] for row in blind]
    pat_agree = sum(a == b for a, b in zip(pat_ex, pat_bl))
    pat_conf = defaultdict(Counter)
    for a, b in zip(pat_ex, pat_bl):
        pat_conf[a][b] += 1

    hops_ex = [int(gt[row["id"]]["existing_block_c"]["reasoning_hops"]) for row in blind]
    hops_bl = [int(row["blind_c"]["hops"]) for row in blind]
    hops_agree = sum(a == b for a, b in zip(hops_ex, hops_bl))
    hops_conf = defaultdict(Counter)
    for a, b in zip(hops_ex, hops_bl):
        hops_conf[str(a)][str(b)] += 1

    c_bin_map = [
        ("solve_multi_synthesis", "multi_synthesis"),
        ("demand_quant_compare", "demand_quant_compare"),
        ("demand_causal_predict", "demand_causal_predict"),
        ("unk_entity_cnt", "unk_entity"),
        ("unk_value_cnt", "unk_value"),
        ("unk_axis_cond_cnt", "unk_axis_cond"),
        ("unk_relation_cnt", "unk_relation"),
    ]
    c_bin_metrics = {}
    for ex_k, bl_k in c_bin_map:
        y_ex = [int(gt[row["id"]]["existing_block_c"][ex_k] > 0) for row in blind]
        y_bl = [int(row["blind_c"][bl_k] > 0) for row in blind]
        agree = sum(a == b for a, b in zip(y_ex, y_bl))
        ex_only = sum(a == 1 and b == 0 for a, b in zip(y_ex, y_bl))
        bl_only = sum(a == 0 and b == 1 for a, b in zip(y_ex, y_bl))
        c_bin_metrics[ex_k] = {
            "agreement": round(agree / n, 4),
            "kappa": safe_kappa(y_ex, y_bl),
            "existing_pos": sum(y_ex),
            "blind_pos": sum(y_bl),
            "existing_overtag": ex_only,
            "existing_undertag": bl_only,
        }

    # Concept subtype decomposition (how heterogeneous is existing pat_concept?)
    concept_subtypes = Counter()
    for row in blind:
        iid = row["id"]
        if gt[iid]["existing_block_c"]["primary_pattern_4way"] == "concept":
            st = row["blind_c"]["concept_subtype"] or f"NON_CONCEPT:{row['blind_c']['pattern']}"
            concept_subtypes[st] += 1

    # Item-level discrepancy log
    discrepancies = []
    for row in blind:
        iid = row["id"]
        g = gt[iid]
        ex_b = g["existing_block_b"]
        bl_b = row["blind_b"]
        ex_c = g["existing_block_c"]
        bl_c = row["blind_c"]

        b_diffs = []
        for fld in b_fields:
            if int(ex_b[fld]) != int(bl_b[fld]):
                b_diffs.append(f"{fld}:{ex_b[fld]}->{bl_b[fld]}")

        c_diffs = []
        if ex_c["primary_pattern_4way"] != bl_c["pattern"]:
            c_diffs.append(f"pat:{ex_c['primary_pattern_4way']}->{bl_c['pattern']}")
        if int(ex_c["reasoning_hops"]) != int(bl_c["hops"]):
            c_diffs.append(f"hops:{ex_c['reasoning_hops']}->{bl_c['hops']}")
        for ex_k, bl_k in c_bin_map:
            v_ex = int(ex_c[ex_k] > 0)
            v_bl = int(bl_c[bl_k] > 0)
            if v_ex != v_bl:
                c_diffs.append(f"{ex_k}:{v_ex}->{v_bl}")

        discrepancies.append({
            "sample_no": row["sample_no"],
            "id": iid,
            "ca": g["ca"],
            "block_a": g["block_a"],
            "stratum_reasons": g["stratum_reasons"],
            "existing_pat_hops": f"{ex_c['primary_pattern_4way']}+h{ex_c['reasoning_hops']}",
            "blind_pat_hops": f"{bl_c['pattern']}+h{bl_c['hops']}",
            "blind_concept_subtype": bl_c["concept_subtype"],
            "b_diffs": b_diffs,
            "c_diffs": c_diffs,
            "note": row["note"],
        })

    report = {
        "meta": {
            "phase": "Phase 2 - Block B·C 자체 감사 및 층화 블라인드 코어 감사",
            "blind_sample_n": n,
        },
        "part1_quantitative_anomalies": {
            "rule_contradictions_total": anom["rule_contradictions"]["total_flagged_items"],
            "rule_counts": anom["rule_contradictions"]["rule_counts"],
            "knn_outliers_count": anom["knn_outliers_z_ge_1_5"]["count"],
            "meta_tag_gaps_count": anom["meta_tag_gaps"]["count"],
            "exp_len_by_hops": anom["meta"]["exp_len_by_hops"],
        },
        "part2_blind_core_systematic_bias": {
            "block_b_agreement": b_metrics,
            "block_c_pattern": {
                "agreement": round(pat_agree / n, 4),
                "kappa": safe_kappa(pat_ex, pat_bl),
                "confusion_existing_to_blind": {k: dict(v) for k, v in pat_conf.items()},
            },
            "block_c_hops": {
                "agreement": round(hops_agree / n, 4),
                "kappa": safe_kappa(hops_ex, hops_bl),
                "confusion_existing_to_blind": {k: dict(v) for k, v in hops_conf.items()},
            },
            "block_c_binary_agreement": c_bin_metrics,
            "existing_concept_heterogeneity": dict(concept_subtypes.most_common()),
        },
        "item_level_audit": discrepancies,
    }

    with open(OUT_DIR / "phase2_audit_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # Markdown report
    md = []
    md.append("# Phase 2: Block B·C 자체 감사 및 블라인드 코어 감사 보고서\n")
    md.append("## 1. 정량·규칙 기반 모순 및 메타 괴리 탐지 (287문항 전수)\n")
    md.append(f"- **규칙 모순 플래그 문항:** 총 **{anom['rule_contradictions']['total_flagged_items']}건** / 287건")
    for rk, rv in anom["rule_contradictions"]["rule_counts"].items():
        md.append(f"  - `{rk}`: **{rv}건**")
    md.append(f"- **Block B+C k-NN 이상치 ($z \ge 1.5$):** **{anom['knn_outliers_z_ge_1_5']['count']}건**")
    eh = anom["meta"]["exp_len_by_hops"]
    md.append(f"- **해설 길이-홉 괴리:** **{anom['meta_tag_gaps']['count']}건** (해설 중앙 길이: 1홉 `{eh['1']['median_exp_len']}자`, 2홉 `{eh['2']['median_exp_len']}자`, 3홉 `{eh['3']['median_exp_len']}자`)\n")

    md.append("## 2. 층화 블라인드 코어 감사 — Systematic Bias Matrix (30문항)\n")
    md.append(f"- **`primary_pattern_4way` 일치도:** `{pat_agree}/{n}` (**{pat_agree/n*100:.1f}%**, Cohen's $\\kappa = {safe_kappa(pat_ex, pat_bl):.3f}$)")
    md.append(f"- **`reasoning_hops` 일치도:** `{hops_agree}/{n}` (**{hops_agree/n*100:.1f}%**, Cohen's $\\kappa = {safe_kappa(hops_ex, hops_bl):.3f}$)\n")

    md.append("### 2.1 기존 `pat_concept` 내부 이질성 분해 (블라인드 코어 기준)\n")
    md.append("| 블라인드 판정 하위 뼈대 | 문항 수 |")
    md.append("|---|---:|")
    for k, v in concept_subtypes.most_common():
        md.append(f"| `{k}` | {v} |")

    md.append("\n### 2.2 `primary_pattern_4way` 혼동 행렬 (기존 → 블라인드)\n")
    md.append("| 기존 태그 | 블라인드 판정 분포 |")
    md.append("|---|---|")
    for k, v in sorted(pat_conf.items()):
        md.append(f"| `{k}` | {', '.join(f'`{bk}`:{bv}' for bk, bv in v.most_common())} |")

    md.append("\n### 2.3 `reasoning_hops` 혼동 행렬 (기존 → 블라인드)\n")
    md.append("| 기존 홉 | 블라인드 홉 분포 |")
    md.append("|---|---|")
    for k, v in sorted(hops_conf.items()):
        md.append(f"| `{k}홉` | {', '.join(f'`{bk}홉`:{bv}' for bk, bv in v.most_common())} |")

    md.append("\n### 2.4 Block B (11D) 태그별 블라인드 일치도 및 과잉/과소 태깅 편향\n")
    md.append("| Block B 태그 | 일치율 | $\\kappa$ | 기존 활성 | 블라인드 활성 | 기존 과잉(+1) | 기존 누락(-1) |")
    md.append("|---|---:|---:|---:|---:|---:|---:|")
    for fld, m in b_metrics.items():
        md.append(f"| `{fld}` | {m['agreement']*100:.1f}% | {m['kappa']:.3f} | {m['existing_pos']} | {m['blind_pos']} | {m['existing_overtag']} | {m['existing_undertag']} |")

    md.append("\n### 2.5 Block C 이진·은닉 태그별 블라인드 일치도 및 편향\n")
    md.append("| Block C 태그 | 일치율 | $\\kappa$ | 기존 활성 | 블라인드 활성 | 기존 과잉(+1) | 기존 누락(-1) |")
    md.append("|---|---:|---:|---:|---:|---:|---:|")
    for fld, m in c_bin_metrics.items():
        md.append(f"| `{fld}` | {m['agreement']*100:.1f}% | {m['kappa']:.3f} | {m['existing_pos']} | {m['blind_pos']} | {m['existing_overtag']} | {m['existing_undertag']} |")

    md.append("\n### 2.6 표본별 주요 불일치 로그 (30문항)\n")
    md.append("| # | 문항 ID | CA | 기존 → 블라인드 | Block B 차이 | Block C 차이 |")
    md.append("|---:|---|---|---|---|---|")
    for d in discrepancies:
        md.append(
            f"| {d['sample_no']} | `{d['id']}` | {d['ca']} | `{d['existing_pat_hops']}` → `{d['blind_pat_hops']}` | {', '.join(d['b_diffs']) or '-'} | {', '.join(d['c_diffs']) or '-'} |"
        )

    with open(OUT_DIR / "phase2_audit_report.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print("=== Phase 2C (블라인드 대조 및 편향 매트릭스) 완료 ===")
    print(f"Pattern agreement: {pat_agree}/{n} ({pat_agree/n*100:.1f}%), kappa={safe_kappa(pat_ex, pat_bl)}")
    print(f"Hops agreement:    {hops_agree}/{n} ({hops_agree/n*100:.1f}%), kappa={safe_kappa(hops_ex, hops_bl)}")
    print("Existing pat_concept breakdown:", dict(concept_subtypes.most_common()))
    print("Pattern confusion:", {k: dict(v) for k, v in pat_conf.items()})
    print("Hops confusion:", {k: dict(v) for k, v in hops_conf.items()})
    print("\nTop Block B disagreements:")
    for fld, m in sorted(b_metrics.items(), key=lambda x: x[1]["agreement"])[:6]:
        print(f"  {fld}: agree={m['agreement']*100:.1f}%, kappa={m['kappa']}, over={m['existing_overtag']}, under={m['existing_undertag']}")
    print("\nTop Block C binary disagreements:")
    for fld, m in sorted(c_bin_metrics.items(), key=lambda x: x[1]["agreement"])[:6]:
        print(f"  {fld}: agree={m['agreement']*100:.1f}%, kappa={m['kappa']}, over={m['existing_overtag']}, under={m['existing_undertag']}")


if __name__ == "__main__":
    main()
