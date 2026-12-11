#!/usr/bin/env python3
"""
Aggregate 4-batch (80-item) LLM Direct Evaluation Verdicts and produce:
  - C:\Data\block_bc_audit\phase4_llm_eval\llm_eval_80_report.json
  - C:\Data\block_bc_audit\phase4_llm_eval\llm_eval_80_report.md
Does NOT mutate master_287_v3_19d.json (awaits human approval before patching).
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
AUDIT_DIR = ROOT / "block_bc_audit"
EVAL_DIR = AUDIT_DIR / "phase4_llm_eval"
sys.path.insert(0, str(AUDIT_DIR))

from phase35_code_hints_v3 import repair_prediction_v3

MASTER_PATH = AUDIT_DIR / "master_287_v3_19d.json"
META_80_PATH = EVAL_DIR / "eval_80_meta.json"
OUT_JSON = EVAL_DIR / "llm_eval_80_report.json"
OUT_MD = EVAL_DIR / "llm_eval_80_report.md"


def main():
    master = {x["id"]: x for x in json.loads(MASTER_PATH.read_text(encoding="utf-8"))}
    meta_80 = json.loads(META_80_PATH.read_text(encoding="utf-8"))

    verdicts = {}
    for b_idx in range(1, 5):
        fp = EVAL_DIR / f"eval_batch_{b_idx:02d}_verdict.json"
        if not fp.exists():
            raise FileNotFoundError(f"Missing verdict file: {fp}")
        data = json.loads(fp.read_text(encoding="utf-8"))
        for it in data["items"]:
            verdicts[it["id"]] = it

    missing = sorted(set(meta_80.keys()) - set(verdicts.keys()))
    assert not missing, f"Missing {len(missing)} audited IDs: {missing}"

    by_tier = defaultdict(Counter)
    dim_errors = Counter()
    dim_minors = Counter()
    errors = []
    minors = []

    for iid, m in meta_80.items():
        v = verdicts[iid]
        tier = m["tier"]
        vd = v["verdict"].upper().strip()
        by_tier[tier][vd] += 1

        orig = master[iid]
        corr = v.get("corrected", {})
        # Validate corrected satisfies INV-1~5
        corr_repaired, corr_rep_logs = repair_prediction_v3(corr, has_figure=bool(orig.get("has_figure", True)))

        # Compute actual diffs vs original
        actual_diffs = []
        if set(corr_repaired["b_tags"]) != set(orig["b_tags"]):
            actual_diffs.append("b_tags")
        if corr_repaired["pat"] != orig["pat_6way"]:
            actual_diffs.append("pat")
        if int(corr_repaired["hops"]) != int(orig["hops"]):
            actual_diffs.append("hops")
        if int(corr_repaired["cross"]) != int(orig["cross_panel_link"]):
            actual_diffs.append("cross")
        if float(corr_repaired["mask"]) != float(orig["hidden_masking"]):
            actual_diffs.append("mask")

        rec = {
            "id": iid,
            "tier": tier,
            "batch": m["batch"],
            "verdict": vd,
            "diff_dims": actual_diffs,
            "orig": {
                "b_tags": orig["b_tags"],
                "pat": orig["pat_6way"],
                "hops": orig["hops"],
                "cross": orig["cross_panel_link"],
                "mask": orig["hidden_masking"],
            },
            "corrected": {
                "b_tags": corr_repaired["b_tags"],
                "pat": corr_repaired["pat"],
                "hops": corr_repaired["hops"],
                "cross": corr_repaired["cross"],
                "mask": corr_repaired["mask"],
            },
            "corr_repairs": corr_rep_logs,
            "reason": v.get("reason", ""),
        }
        if vd == "ERROR":
            for d in actual_diffs:
                dim_errors[d] += 1
            errors.append(rec)
        elif vd == "MINOR":
            for d in actual_diffs:
                dim_minors[d] += 1
            minors.append(rec)

    total_cnt = Counter()
    for t in ("Tier 1", "Tier 2", "Tier 3", "Clean"):
        total_cnt += by_tier[t]

    # Sort errors/minors by tier priority
    tier_ord = {"Tier 1": 0, "Tier 2": 1, "Tier 3": 2, "Clean": 3}
    errors.sort(key=lambda r: (tier_ord[r["tier"]], r["id"]))
    minors.sort(key=lambda r: (tier_ord[r["tier"]], r["id"]))

    report = {
        "summary": {
            "total_audited": len(verdicts),
            "overall": dict(total_cnt),
            "by_tier": {t: dict(by_tier[t]) for t in ("Tier 1", "Tier 2", "Tier 3", "Clean")},
            "error_dims": dict(dim_errors),
            "minor_dims": dict(dim_minors),
        },
        "errors": errors,
        "minors": minors,
    }
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# Phase 4 LLM 직접평가 리포트 (80문항 독립 감사)",
        "",
        f"- **감사 표본:** 총 **80문항** (Tier 1 전수 17 + Tier 2 전수 41 + Tier 3 층화 14 + Clean 대조군 8)",
        f"- **전체 판정:** **OK {total_cnt['OK']}건 ({total_cnt['OK']/80*100:.1f}%)** · **MINOR {total_cnt['MINOR']}건 ({total_cnt['MINOR']/80*100:.1f}%)** · **ERROR {total_cnt['ERROR']}건 ({total_cnt['ERROR']/80*100:.1f}%)**",
        "",
        "## 1. 계층별 판정 요약",
        "",
        "| 계층 | 감사 수 | OK | MINOR | ERROR | OK+MINOR율 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for t in ("Tier 1", "Tier 2", "Tier 3", "Clean"):
        c = by_tier[t]
        n = sum(c.values())
        ok, mn, er = c["OK"], c["MINOR"], c["ERROR"]
        md.append(f"| **{t}** | {n} | {ok} ({ok/n*100:.1f}%) | {mn} ({mn/n*100:.1f}%) | {er} ({er/n*100:.1f}%) | {(ok+mn)/n*100:.1f}% |")

    md += [
        "",
        "## 2. 차원별 불일치 집계",
        "",
        f"- **ERROR 차원:** {dict(dim_errors)}",
        f"- **MINOR 차원:** {dict(dim_minors)}",
        "",
        f"## 3. ERROR 수정 제안 목록 ({len(errors)}건)",
        "",
        "| # | 계층 | 문항 ID | 변경 차원 | 기존 → 수정 제안 | 근거 |",
        "|---:|---|---|---|---|---|",
    ]
    for i, e in enumerate(errors, 1):
        diff_str = ", ".join(e["diff_dims"])
        change_parts = []
        if "pat" in e["diff_dims"]:
            change_parts.append(f"pat:{e['orig']['pat'].replace('c_pat_','')}→{e['corrected']['pat'].replace('c_pat_','')}")
        if "hops" in e["diff_dims"]:
            change_parts.append(f"hops:{e['orig']['hops']}→{e['corrected']['hops']}")
        if "b_tags" in e["diff_dims"]:
            add = sorted(set(e['corrected']['b_tags']) - set(e['orig']['b_tags']))
            rem = sorted(set(e['orig']['b_tags']) - set(e['corrected']['b_tags']))
            change_parts.append(f"b:(+{add}/-{rem})")
        if "cross" in e["diff_dims"]:
            change_parts.append(f"cross:{e['orig']['cross']}→{e['corrected']['cross']}")
        if "mask" in e["diff_dims"]:
            change_parts.append(f"mask:{e['orig']['mask']}→{e['corrected']['mask']}")
        md.append(f"| {i} | {e['tier']} | `{e['id']}` | `{diff_str}` | {'; '.join(change_parts)} | {e['reason']} |")

    md += [
        "",
        f"## 4. MINOR 경계 조정 목록 ({len(minors)}건)",
        "",
        "| # | 계층 | 문항 ID | 변경 차원 | 기존 → 제안 | 근거 |",
        "|---:|---|---|---|---|---|",
    ]
    for i, e in enumerate(minors, 1):
        diff_str = ", ".join(e["diff_dims"])
        change_parts = []
        if "pat" in e["diff_dims"]:
            change_parts.append(f"pat:{e['orig']['pat'].replace('c_pat_','')}→{e['corrected']['pat'].replace('c_pat_','')}")
        if "hops" in e["diff_dims"]:
            change_parts.append(f"hops:{e['orig']['hops']}→{e['corrected']['hops']}")
        if "b_tags" in e["diff_dims"]:
            add = sorted(set(e['corrected']['b_tags']) - set(e['orig']['b_tags']))
            rem = sorted(set(e['orig']['b_tags']) - set(e['corrected']['b_tags']))
            change_parts.append(f"b:(+{add}/-{rem})")
        if "cross" in e["diff_dims"]:
            change_parts.append(f"cross:{e['orig']['cross']}→{e['corrected']['cross']}")
        if "mask" in e["diff_dims"]:
            change_parts.append(f"mask:{e['orig']['mask']}→{e['corrected']['mask']}")
        md.append(f"| {i} | {e['tier']} | `{e['id']}` | `{diff_str}` | {'; '.join(change_parts)} | {e['reason']} |")

    OUT_MD.write_text("\n".join(md), encoding="utf-8")
    print(f"LLM EVAL SUMMARY: OK={total_cnt['OK']}, MINOR={total_cnt['MINOR']}, ERROR={total_cnt['ERROR']} (Total=80)")
    for t in ("Tier 1", "Tier 2", "Tier 3", "Clean"):
        print(f"  {t}: {dict(by_tier[t])}")
    print(f"  Error dims: {dict(dim_errors)}")
    print(f"  Minor dims: {dict(dim_minors)}")


if __name__ == "__main__":
    main()
