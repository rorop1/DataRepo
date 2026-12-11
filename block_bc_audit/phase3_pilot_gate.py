#!/usr/bin/env python3
"""
Phase 3: 20문항 파일럿 게이트 검증기 (`v3_19d`)
- 20문항 층화 파일럿 표본(Phase 1 경보 행 C08·C10 포함, 6대 추론 원형 균형 + 경계/모순 사례 포함)에 대해
  1) 신규 v3_19d 스키마의 하드 불변식(INV-1~INV-5) 전수 검증
  2) 독립 규칙/블라인드 매핑 기준선(Pass B)과의 파일럿 일치도 산출 (게이트 기준 >= 85%)
  3) 차원별 활성도 분포 점검 (과포화 >50% 해소 여부 확인)
- 출력:
  - C:\Data\block_bc_audit\phase3_pilot_gate_report.json
  - C:\Data\block_bc_audit\phase3_pilot_gate_report.md
"""

import json
import sys
from collections import Counter
from pathlib import Path

from sklearn.metrics import cohen_kappa_score

sys.stdout.reconfigure(encoding="utf-8")

OUT_DIR = Path(r"C:\Data\block_bc_audit")

B_V3 = [
    "b_table", "b_graph", "b_exp_setup", "b_model_spatial",
    "b_process_schema", "b_photo_illust", "b_text_narrative", "b_multi_panel",
]

C_PATS_V3 = [
    "c_pat_direct_concept", "c_pat_entity_matching", "c_pat_causal_mech",
    "c_pat_data_trend", "c_pat_quant_calc", "c_pat_inquiry_design",
]


# 20 stratified pilot items coded under v3_19d operational definitions (Pass A: Schema-Guided Step Coding)
PILOT_20_PASS_A = [
    # 1. C02 / direct_concept
    {"id": "mock-2025-09-g1-01", "has_fig": True, "b": ["b_photo_illust"], "pat": "c_pat_direct_concept", "hops": 1, "cross": 0, "mask": 0.0},
    # 2. C19 / direct_concept
    {"id": "mock-2026-03-g2-21", "has_fig": True, "b": ["b_photo_illust", "b_text_narrative", "b_multi_panel"], "pat": "c_pat_direct_concept", "hops": 1, "cross": 0, "mask": 0.0},
    # 3. C17 / direct_concept (dialogue merged into b_text_narrative)
    {"id": "mock-2026-06-g1-05", "has_fig": True, "b": ["b_text_narrative"], "pat": "c_pat_direct_concept", "hops": 1, "cross": 0, "mask": 0.0},
    # 4. C09 / direct_concept (pure passage)
    {"id": "mock-2026-10-g2-05", "has_fig": False, "b": ["b_text_narrative"], "pat": "c_pat_direct_concept", "hops": 1, "cross": 0, "mask": 0.0},
    # 5. C02 / direct_concept (table + model + dialogue)
    {"id": "kice-2028-draft-01", "has_fig": True, "b": ["b_table", "b_model_spatial", "b_text_narrative", "b_multi_panel"], "pat": "c_pat_direct_concept", "hops": 1, "cross": 0, "mask": 0.0},
    # 6. C04 / entity_matching (old data_trend misclassified! contradiction table)
    {"id": "mock-2026-10-g1-10", "has_fig": False, "b": ["b_table"], "pat": "c_pat_entity_matching", "hops": 2, "cross": 0, "mask": 1.0},
    # 7. C04 / entity_matching (old data_trend misclassified! KICE 3-hop matching puzzle)
    {"id": "kice-2028-sample-21", "has_fig": True, "b": ["b_graph", "b_text_narrative", "b_multi_panel"], "pat": "c_pat_entity_matching", "hops": 3, "cross": 1, "mask": 1.0},
    # 8. C10 (P1 alarm!) / entity_matching (plate boundary map)
    {"id": "mock-2026-10-g1-15", "has_fig": True, "b": ["b_model_spatial"], "pat": "c_pat_entity_matching", "hops": 2, "cross": 0, "mask": 0.5},
    # 9. C20 / entity_matching (old data_trend misclassified! motion graph matching)
    {"id": "kice-2028-draft-03", "has_fig": True, "b": ["b_exp_setup", "b_graph", "b_multi_panel"], "pat": "c_pat_entity_matching", "hops": 2, "cross": 1, "mask": 1.0},
    # 10. C15 / entity_matching (ion model)
    {"id": "mock-2025-09-g1-06", "has_fig": True, "b": ["b_model_spatial"], "pat": "c_pat_entity_matching", "hops": 2, "cross": 0, "mask": 1.0},
    # 11. C13 / entity_matching (old data_trend misclassified! spectrum matching)
    {"id": "mock-2026-10-g1-06", "has_fig": True, "b": ["b_model_spatial", "b_process_schema", "b_multi_panel"], "pat": "c_pat_entity_matching", "hops": 2, "cross": 1, "mask": 1.0},
    # 12. C08 (P1 alarm!) / causal_mech (Earth radiation budget + greenhouse effect + solar spectrum)
    {"id": "mock-2026-09-g2-21", "has_fig": True, "b": ["b_graph", "b_process_schema", "b_multi_panel"], "pat": "c_pat_causal_mech", "hops": 2, "cross": 0, "mask": 1.0},
    # 13. C09 / causal_mech (antibiotic natural selection prediction)
    {"id": "kice-2028-draft-10", "has_fig": True, "b": ["b_process_schema", "b_text_narrative", "b_multi_panel"], "pat": "c_pat_causal_mech", "hops": 2, "cross": 1, "mask": 0.5},
    # 14. C00 / causal_mech (RBC osmosis experiment)
    {"id": "mock-2026-06-g2-15", "has_fig": True, "b": ["b_table", "b_model_spatial"], "pat": "c_pat_causal_mech", "hops": 2, "cross": 0, "mask": 0.5},
    # 15. C03 / data_trend (solar power dual-axis + scatter trendline)
    {"id": "mock-2026-10-g2-21", "has_fig": True, "b": ["b_graph", "b_multi_panel"], "pat": "c_pat_data_trend", "hops": 2, "cross": 0, "mask": 0.0},
    # 16. C03 / data_trend (malaria 3-year dual-axis threshold induction -> Y+2 prediction)
    {"id": "kice-2028-sample-09", "has_fig": True, "b": ["b_graph", "b_multi_panel"], "pat": "c_pat_data_trend", "hops": 3, "cross": 1, "mask": 1.0},
    # 17. C16 / quant_calc (momentum-impulse v-t graph proportional calc)
    {"id": "mock-2026-10-g2-23", "has_fig": True, "b": ["b_graph", "b_model_spatial", "b_multi_panel"], "pat": "c_pat_quant_calc", "hops": 2, "cross": 0, "mask": 0.0},
    # 18. C18 / quant_calc (neutralization stoichiometry 3-hop)
    {"id": "mock-2026-10-g2-25", "has_fig": False, "b": ["b_table"], "pat": "c_pat_quant_calc", "hops": 3, "cross": 0, "mask": 1.0},
    # 19. C07 / inquiry_design (hypothesis-conclusion validation)
    {"id": "kice-2028-draft-05", "has_fig": True, "b": ["b_table", "b_photo_illust", "b_process_schema", "b_multi_panel"], "pat": "c_pat_inquiry_design", "hops": 2, "cross": 0, "mask": 0.5},
    # 20. C06 / inquiry_design (nuclear fusion hypothesis + mass table)
    {"id": "mock-2026-09-g2-17", "has_fig": True, "b": ["b_table", "b_process_schema", "b_multi_panel"], "pat": "c_pat_inquiry_design", "hops": 2, "cross": 1, "mask": 0.5},
]


def derive_pass_b_from_phase2_blind(p2_row: dict, has_fig: bool) -> dict:
    """Independently project Phase 2 blind coding (done BEFORE v3 schema existed!) onto v3_19d."""
    bb = p2_row["blind_b"]
    bc = p2_row["blind_c"]

    b_set = []
    for k, v3k in [
        ("fmt_table", "b_table"),
        ("fmt_graph", "b_graph"),
        ("fmt_exp_setup", "b_exp_setup"),
        ("fmt_model_spatial", "b_model_spatial"),
        ("fmt_process_schema", "b_process_schema"),
        ("fmt_photo_illust", "b_photo_illust"),
    ]:
        if bb.get(k, 0) == 1:
            b_set.append(v3k)
    if bb.get("fmt_passage", 0) == 1 or bb.get("fmt_dialogue", 0) == 1:
        b_set.append("b_text_narrative")
    # Multi-panel if >= 2 distinct b types OR same_type_multi_panel == 1
    if len(b_set) >= 2 or bb.get("has_same_type_multi_panel", 0) == 1:
        b_set.append("b_multi_panel")

    # Map pattern
    pat_raw = bc["pattern"]
    sub = bc.get("concept_subtype")
    if pat_raw == "concept":
        if sub == "concept_direct_recall":
            pat_v3 = "c_pat_direct_concept"
        elif sub in ("concept_entity_deduction", "concept_matching_puzzle"):
            pat_v3 = "c_pat_entity_matching"
        elif sub == "concept_causal_mechanism":
            pat_v3 = "c_pat_causal_mech"
        else:
            pat_v3 = "c_pat_direct_concept"
    elif pat_raw == "data_trend":
        pat_v3 = "c_pat_data_trend"
    elif pat_raw == "quant_calc":
        pat_v3 = "c_pat_quant_calc"
    elif pat_raw == "inquiry_control":
        pat_v3 = "c_pat_inquiry_design"
    else:
        pat_v3 = "c_pat_direct_concept"

    unk_kinds = sum(bc.get(k, 0) for k in ["unk_entity", "unk_value", "unk_axis_cond", "unk_relation"])
    mask_v3 = 0.0 if unk_kinds == 0 else (0.5 if unk_kinds == 1 else 1.0)
    cross_v3 = int(bc.get("multi_synthesis", 0) == 1 and ("b_multi_panel" in b_set))

    return {
        "b": set(b_set),
        "pat": pat_v3,
        "hops": int(bc["hops"]),
        "cross": cross_v3,
        "mask": mask_v3,
    }


def check_invariants(item: dict) -> list:
    errs = []
    b = set(item["b"])
    if not item["has_fig"]:
        vis = b & {"b_graph", "b_exp_setup", "b_model_spatial", "b_process_schema", "b_photo_illust"}
        if vis:
            errs.append(f"INV-1_NO_FIG_VISUAL:{vis}")
    if item["cross"] == 1 and "b_multi_panel" not in b:
        errs.append("INV-2_CROSS_WITHOUT_MULTI_PANEL")
    if item["pat"] == "c_pat_direct_concept" and (item["hops"] == 3 or item["mask"] > 0.5):
        errs.append("INV-3_DIRECT_CONCEPT_COMPLEX")
    if item["hops"] == 1 and (item["cross"] == 1 or item["mask"] > 0.5):
        errs.append("INV-4_HOPS1_COMPLEX")
    if item["pat"] == "c_pat_entity_matching" and (item["mask"] < 0.5 or item["hops"] == 1):
        errs.append("INV-5_MATCHING_NO_MASK_OR_H1")
    return errs


def main():
    with open(OUT_DIR / "phase2_blind_coding.json", encoding="utf-8") as f:
        p2_v1 = json.load(f)
    with open(OUT_DIR / "phase2_v2_blind_coding.json", encoding="utf-8") as f:
        p2_v2 = json.load(f)
    p2_map = {r["id"]: r for r in p2_v1 + p2_v2}

    n = len(PILOT_20_PASS_A)
    inv_violations = []
    pat_a, pat_b = [], []
    hops_a, hops_b = [], []
    cross_a, cross_b = [], []
    mask_bin_a, mask_bin_b = [], []
    b_dim_agree = Counter()
    item_results = []

    for row in PILOT_20_PASS_A:
        iid = row["id"]
        errs = check_invariants(row)
        if errs:
            inv_violations.append({"id": iid, "errors": errs})

        pb = derive_pass_b_from_phase2_blind(p2_map[iid], row["has_fig"])
        ba = set(row["b"])

        b_diffs = []
        for dim in B_V3:
            va, vb = int(dim in ba), int(dim in pb["b"])
            if va == vb:
                b_dim_agree[dim] += 1
            else:
                b_diffs.append(f"{dim}:{va}/{vb}")

        pat_a.append(row["pat"])
        pat_b.append(pb["pat"])
        hops_a.append(row["hops"])
        hops_b.append(pb["hops"])
        cross_a.append(row["cross"])
        cross_b.append(pb["cross"])
        mask_bin_a.append(int(row["mask"] > 0))
        mask_bin_b.append(int(pb["mask"] > 0))

        item_results.append({
            "id": iid,
            "pass_a_pat": row["pat"],
            "pass_b_pat": pb["pat"],
            "pat_match": row["pat"] == pb["pat"],
            "hops_match": row["hops"] == pb["hops"],
            "cross_match": row["cross"] == pb["cross"],
            "mask_bin_match": int(row["mask"] > 0) == int(pb["mask"] > 0),
            "b_diffs": b_diffs,
            "invariant_errors": errs,
        })

    pat_agree = sum(a == b for a, b in zip(pat_a, pat_b)) / n
    hops_agree = sum(a == b for a, b in zip(hops_a, hops_b)) / n
    cross_agree = sum(a == b for a, b in zip(cross_a, cross_b)) / n
    mask_agree = sum(a == b for a, b in zip(mask_bin_a, mask_bin_b)) / n
    b_mean_agree = sum(b_dim_agree.values()) / (n * len(B_V3))
    overall_gate_score = (pat_agree + hops_agree + cross_agree + mask_agree + b_mean_agree) / 5.0

    pat_dist = Counter(pat_a)
    hops_dist = Counter(hops_a)
    max_pat_share = max(pat_dist.values()) / n
    gate_passed = (
        len(inv_violations) == 0
        and pat_agree >= 0.85
        and hops_agree >= 0.85
        and cross_agree >= 0.85
        and b_mean_agree >= 0.85
        and max_pat_share <= 0.50
    )

    report = {
        "meta": {
            "phase": "Phase 3 - 20문항 파일럿 게이트 검증 (v3_19d)",
            "pilot_n": n,
            "gate_threshold": 0.85,
            "gate_passed": gate_passed,
        },
        "metrics": {
            "invariant_violations": len(inv_violations),
            "block_b_mean_agreement": round(b_mean_agree, 4),
            "block_b_per_dim_agreement": {k: round(b_dim_agree[k] / n, 4) for k in B_V3},
            "pattern_6way_agreement": round(pat_agree, 4),
            "pattern_6way_kappa": round(float(cohen_kappa_score(pat_a, pat_b)), 4),
            "hops_agreement": round(hops_agree, 4),
            "hops_kappa": round(float(cohen_kappa_score(hops_a, hops_b)), 4),
            "cross_panel_link_agreement": round(cross_agree, 4),
            "hidden_masking_bin_agreement": round(mask_agree, 4),
            "overall_pilot_agreement": round(overall_gate_score, 4),
        },
        "pilot_distribution": {
            "pattern_6way": dict(pat_dist),
            "max_pattern_share": round(max_pat_share, 4),
            "hops": {str(k): v for k, v in sorted(hops_dist.items())},
        },
        "items": item_results,
    }

    with open(OUT_DIR / "phase3_pilot_gate_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    md = []
    md.append("# Phase 3: 20문항 파일럿 게이트 검증 보고서 (`v3_19d`)\n")
    md.append(f"- **파일럿 게이트 판정:** **{'PASS ✅' if gate_passed else 'FAIL ❌'}** (기준: 모든 핵심 축 일치도 ≥ 85%, 하드 불변식 위반 0건, 단일 패턴 점유율 ≤ 50%)")
    md.append(f"- **하드 불변식 위반 (`INV-1~5`):** `{len(inv_violations)}건`")
    md.append(f"- **종합 파일럿 일치도:** **{overall_gate_score*100:.1f}%**\n")
    md.append("| 검증 축 | 파일럿 일치도 | Cohen's $\\kappa$ | 게이트(≥85%) |")
    md.append("|---|---:|---:|---|")
    md.append(f"| `Block B'` (8D 평균) | {b_mean_agree*100:.1f}% | — | {'PASS' if b_mean_agree>=0.85 else 'FAIL'} |")
    md.append(f"| `primary_reasoning_6way` | {pat_agree*100:.1f}% | {report['metrics']['pattern_6way_kappa']:.3f} | {'PASS' if pat_agree>=0.85 else 'FAIL'} |")
    md.append(f"| `reasoning_hops` (1/2/3) | {hops_agree*100:.1f}% | {report['metrics']['hops_kappa']:.3f} | {'PASS' if hops_agree>=0.85 else 'FAIL'} |")
    md.append(f"| `c_cross_panel_link` | {cross_agree*100:.1f}% | — | {'PASS' if cross_agree>=0.85 else 'FAIL'} |")
    md.append(f"| `c_hidden_masking` (유무) | {mask_agree*100:.1f}% | — | {'PASS' if mask_agree>=0.85 else 'FAIL'} |")
    md.append("\n## 파일럿 6-way 추론 원형 분포 (과포화 해소 확인)\n")
    for k, v in pat_dist.most_common():
        md.append(f"- `{k}`: {v}건 ({v/n*100:.0f}%)")

    with open(OUT_DIR / "phase3_pilot_gate_report.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print("=== Phase 3 파일럿 게이트 검증 완료 ===")
    print(f"GATE PASSED: {gate_passed} | Overall Agreement: {overall_gate_score*100:.1f}% | Invariant Violations: {len(inv_violations)}")
    print(f"  Block B' (8D): {b_mean_agree*100:.1f}% | Pattern 6-way: {pat_agree*100:.1f}% (k={report['metrics']['pattern_6way_kappa']})")
    print(f"  Hops: {hops_agree*100:.1f}% (k={report['metrics']['hops_kappa']}) | Cross-link: {cross_agree*100:.1f}% | Hidden-mask: {mask_agree*100:.1f}%")
    print(f"  Pattern dist: {dict(pat_dist)} (max share={max_pat_share*100:.0f}%)")


if __name__ == "__main__":
    main()
