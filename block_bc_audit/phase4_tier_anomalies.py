#!/usr/bin/env python3
"""
Phase 4 Expanded Anomaly Stratification (Tier 1 / Tier 2 / Tier 3)
Prepares prioritized, non-overlapping anomaly tiers across the 212 Phase 4 items
for targeted LLM Direct Evaluation + Human Eval.

Outputs:
  - C:\Data\block_bc_audit\phase4_tiered_anomalies.json
  - C:\Data\block_bc_audit\phase4_tiered_anomalies.md
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
AUDIT_DIR = ROOT / "block_bc_audit"
sys.path.insert(0, str(AUDIT_DIR))

from phase35_code_hints_v3 import extract_code_hints_v3
from phase35_prepare_bench import extract_clean_fields

MASTER_PATH = AUDIT_DIR / "master_287_v3_19d.json"
DB_PATH = ROOT / r"01_datasets\vectors\v2\unified_v2_287.db"
OUT_JSON = AUDIT_DIR / "phase4_tiered_anomalies.json"
OUT_MD = AUDIT_DIR / "phase4_tiered_anomalies.md"


def main():
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    p4_212 = [x for x in master if x["source_batch"].startswith("phase4_")]
    assert len(p4_212) == 212

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT q.id, q.dataset, q.raw_text, q.question_json, q.answer_json, q.explanation,
               fv.has_figure, fv.fmt_table, fv.fmt_graph, fv.fmt_exp_setup,
               fv.fmt_model_spatial, fv.fmt_photo_illust, fv.fmt_process_schema,
               fv.fmt_passage, fv.fmt_dialogue, fv.is_multi_panel,
               fv.primary_pattern_4way, fv.reasoning_hops, fv.solve_multi_synthesis,
               fv.unk_entity_cnt, fv.unk_value_cnt, fv.unk_axis_cond_cnt, fv.unk_relation_cnt
        FROM questions q
        JOIN fair_vectors fv ON q.id = fv.id
        """
    ).fetchall()
    conn.close()
    db_map = {r["id"]: dict(r) for r in rows}

    # Check batch cross rates to identify which batches drove p=0.0600
    batch_cross = {}
    for b_idx in range(1, 10):
        bn = f"phase4_batch_{b_idx:02d}"
        sub = [x for x in p4_212 if x["source_batch"] == bn]
        c1 = sum(1 for x in sub if x["cross_panel_link"] == 1)
        batch_cross[f"batch_{b_idx:02d}"] = {"n": len(sub), "cross1": c1, "pct": round(c1 / len(sub) * 100, 1)}

    tier1: List[Dict[str, Any]] = []
    tier2: List[Dict[str, Any]] = []
    tier3: List[Dict[str, Any]] = []
    clean: List[str] = []

    for x in p4_212:
        iid = x["id"]
        db = db_map[iid]
        cf = extract_clean_fields(db)
        h = extract_code_hints_v3(cf)

        v2_pat = str(db["primary_pattern_4way"])
        v2_hops = int(db["reasoning_hops"] or 2)
        v2_syn = int(db["solve_multi_synthesis"] or 0)
        v2_unk_sum = sum(int(db[k] or 0) for k in ("unk_entity_cnt", "unk_value_cnt", "unk_axis_cond_cnt", "unk_relation_cnt"))

        t1_reasons = []
        t2_reasons = []
        t3_reasons = []

        # --- Tier 1 triggers (Critical structural / high-value / core-pat shock) ---
        if abs(x["hops"] - v2_hops) >= 2:
            t1_reasons.append(f"HOPS_JUMP_2({v2_hops}->{x['hops']})")
        if v2_pat == "quant_calc" and x["pat_6way"] != "c_pat_quant_calc":
            t1_reasons.append(f"PAT_DROP_CALC(v2=quant_calc->v3={x['pat_6way']})")
        if v2_pat == "inquiry_control" and x["pat_6way"] != "c_pat_inquiry_design":
            t1_reasons.append(f"PAT_DROP_INQ(v2=inquiry_control->v3={x['pat_6way']})")
        if v2_pat == "concept" and x["pat_6way"] in ("c_pat_quant_calc", "c_pat_inquiry_design"):
            t1_reasons.append(f"PAT_SURPRISE_UPGRADE(v2=concept->v3={x['pat_6way']})")
        for b_v3, b_v2 in (("b_table", "fmt_table"), ("b_graph", "fmt_graph"), ("b_exp_setup", "fmt_exp_setup")):
            v2v = int(db[b_v2] or 0)
            v3v = 1 if b_v3 in x["b_tags"] else 0
            if v2v != v3v:
                t1_reasons.append(f"CORE_VIS_DIFF:{b_v3}(v2={v2v}->v3={v3v})")
        if h["b_table_hint"] and "b_table" not in x["b_tags"]:
            t1_reasons.append("HINT_MISS:b_table")
        if x["dataset"] == "kice2028_37" and (x["hops"] == 3 or x["hops"] != v2_hops or bool(x.get("repairs"))):
            t1_reasons.append(f"KICE_PRIORITY(h={v2_hops}->{x['hops']},rep={len(x.get('repairs',[]))})")

        # --- Tier 2 triggers (Systematic signals from Turn 1 numeric eval) ---
        if v2_pat == "data_trend" and x["pat_6way"] != "c_pat_data_trend":
            t2_reasons.append(f"DATA_TREND_MIGR(->v3={x['pat_6way'].replace('c_pat_','')})")
        for b_v3, b_v2 in (("b_photo_illust", "fmt_photo_illust"), ("b_model_spatial", "fmt_model_spatial"), ("b_process_schema", "fmt_process_schema")):
            v2v = int(db[b_v2] or 0)
            v3v = 1 if b_v3 in x["b_tags"] else 0
            if v2v != v3v:
                t2_reasons.append(f"SEC_VIS_DIFF:{b_v3}(v2={v2v}->v3={v3v})")
        if "b_multi_panel" in x["b_tags"] and v2_syn != x["cross_panel_link"]:
            # Only flag strong cross/syn inversion when paired with another signal or in extreme batches
            bn = x["source_batch"].replace("phase4_", "")
            if batch_cross[bn]["pct"] >= 35.0 or batch_cross[bn]["pct"] <= 10.0:
                t2_reasons.append(f"CROSS_BATCH_EDGE({bn}:v2_syn={v2_syn},v3_cross={x['cross_panel_link']})")

        # --- Tier 3 triggers (Borderline / post-repair / 1-hop shift / mask gap / single hint diff) ---
        if x.get("repairs"):
            t3_reasons.append("POST_REPAIR:" + ",".join(x["repairs"]))
        if abs(x["hops"] - v2_hops) == 1:
            t3_reasons.append(f"HOPS_SHIFT_1({v2_hops}->{x['hops']})")
        if h["b_graph_hint"] and "b_graph" not in x["b_tags"]:
            t3_reasons.append("HINT_MISS:b_graph")
        if h["b_exp_setup_hint"] and "b_exp_setup" not in x["b_tags"]:
            t3_reasons.append("HINT_MISS:b_exp_setup")
        if (v2_unk_sum == 0 and x["hidden_masking"] >= 0.5) or (v2_unk_sum >= 2 and x["hidden_masking"] == 0.0):
            t3_reasons.append(f"MASK_V2_GAP(v2_unk={v2_unk_sum},v3_mask={x['hidden_masking']})")

        rec = {
            "id": iid,
            "batch": x["source_batch"].replace("phase4_", ""),
            "dataset": x["dataset"],
            "v2": {"pat_4way": v2_pat, "hops": v2_hops, "multi_syn": v2_syn, "unk_sum": v2_unk_sum},
            "v3": {
                "b_tags": x["b_tags"],
                "pat": x["pat_6way"],
                "hops": x["hops"],
                "cross": x["cross_panel_link"],
                "mask": x["hidden_masking"],
                "chk": x["chk"],
            },
            "t1_reasons": t1_reasons,
            "t2_reasons": t2_reasons,
            "t3_reasons": t3_reasons,
            "all_reasons": t1_reasons + t2_reasons + t3_reasons,
        }

        if t1_reasons:
            rec["tier"] = "Tier 1"
            tier1.append(rec)
        elif t2_reasons:
            rec["tier"] = "Tier 2"
            tier2.append(rec)
        elif t3_reasons:
            rec["tier"] = "Tier 3"
            tier3.append(rec)
        else:
            clean.append(iid)

    tier1.sort(key=lambda r: (-len(r["all_reasons"]), r["id"]))
    tier2.sort(key=lambda r: (-len(r["all_reasons"]), r["id"]))
    tier3.sort(key=lambda r: (-len(r["all_reasons"]), r["id"]))

    out = {
        "summary": {
            "total_phase4": len(p4_212),
            "tier1_count": len(tier1),
            "tier2_count": len(tier2),
            "tier3_count": len(tier3),
            "total_anomalies": len(tier1) + len(tier2) + len(tier3),
            "clean_count": len(clean),
            "batch_cross_rates": batch_cross,
        },
        "tier1": tier1,
        "tier2": tier2,
        "tier3": tier3,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    # Reason breakdown helper
    def reason_prefix(r: str) -> str:
        return r.split("(")[0]

    t1_cnt = Counter(reason_prefix(r) for x in tier1 for r in x["t1_reasons"])
    t2_cnt = Counter(reason_prefix(r) for x in tier2 for r in x["t2_reasons"])
    t3_cnt = Counter(reason_prefix(r) for x in tier3 for r in x["t3_reasons"])

    md = [
        "# Phase 4 이상치 확장 및 Tier 1 / 2 / 3 분류 리포트",
        "",
        f"- **대상:** Phase 4 신규 태깅 **212문항** (비중복 계층 분류)",
        f"- **전체 이상치 집합:** **{len(tier1) + len(tier2) + len(tier3)}문항 ({(len(tier1)+len(tier2)+len(tier3))/212*100:.1f}%)** / 무신호 청정군 **{len(clean)}문항 ({len(clean)/212*100:.1f}%)**",
        f"  - **Tier 1 (Critical, 전수 LLM 감사 필수):** **{len(tier1)}건**",
        f"  - **Tier 2 (Systematic Signal, 체계 편향 감사):** **{len(tier2)}건**",
        f"  - **Tier 3 (Borderline, 경계·보정 표본 감사):** **{len(tier3)}건**",
        "",
        "## 1. 배치별 `cross=1` 비율 진단 (`O7` p=0.0600 원인 파악)",
        "",
        "| 배치 | 문항 수 | `cross=1` 건수 | 비율 | 비고 |",
        "|---|---:|---:|---:|---|",
    ]
    for bn, info in batch_cross.items():
        note = "고비율 주의" if info["pct"] >= 35.0 else ("저비율 주의" if info["pct"] <= 10.0 else "정상 범위")
        md.append(f"| `{bn}` | {info['n']} | {info['cross1']} | {info['pct']:.1f}% | {note} |")

    md += [
        "",
        "## 2. Tier별 트리거 기준 및 건수 분포",
        "",
        f"### Tier 1 ({len(tier1)}건) — 핵심 구조 충돌 · `pat` 급변 · KICE 고가치",
        "- 주요 사유: " + ", ".join(f"`{k}`({v})" for k, v in t1_cnt.most_common()),
        "",
        "| # | 문항 ID | 배치 | v2 → v3 | 핵심 사유 |",
        "|---:|---|---|---|---|",
    ]
    for i, r in enumerate(tier1, 1):
        md.append(
            f"| {i} | `{r['id']}` | {r['batch']} | `{r['v2']['pat_4way']}+h{r['v2']['hops']}` → `{r['v3']['pat'].replace('c_pat_','')}+h{r['v3']['hops']}` | {', '.join(r['all_reasons'])} |"
        )

    md += [
        "",
        f"### Tier 2 ({len(tier2)}건) — 체계적 편향 신호 (`data_trend` 이동 · 시각 경계 · `cross` 극단 배치)",
        "- 주요 사유: " + ", ".join(f"`{k}`({v})" for k, v in t2_cnt.most_common()),
        "",
        "| # | 문항 ID | 배치 | v2 → v3 | 핵심 사유 |",
        "|---:|---|---|---|---|",
    ]
    for i, r in enumerate(tier2, 1):
        md.append(
            f"| {i} | `{r['id']}` | {r['batch']} | `{r['v2']['pat_4way']}+h{r['v2']['hops']}` → `{r['v3']['pat'].replace('c_pat_','')}+h{r['v3']['hops']}` | {', '.join(r['all_reasons'])} |"
        )

    md += [
        "",
        f"### Tier 3 ({len(tier3)}건) — 경계선 · 후처리 보정 · 1홉 이동 · `mask` 괴리",
        "- 주요 사유: " + ", ".join(f"`{k}`({v})" for k, v in t3_cnt.most_common()),
        "",
        "| # | 문항 ID | 배치 | v2 → v3 | 핵심 사유 |",
        "|---:|---|---|---|---|",
    ]
    for i, r in enumerate(tier3, 1):
        md.append(
            f"| {i} | `{r['id']}` | {r['batch']} | `{r['v2']['pat_4way']}+h{r['v2']['hops']}` → `{r['v3']['pat'].replace('c_pat_','')}+h{r['v3']['hops']}` | {', '.join(r['all_reasons'])} |"
        )

    OUT_MD.write_text("\n".join(md), encoding="utf-8")

    print(f"Tier 1: {len(tier1)}, Tier 2: {len(tier2)}, Tier 3: {len(tier3)}, Total Anomalies: {len(tier1)+len(tier2)+len(tier3)}, Clean: {len(clean)}")
    print("Batch cross rates:", {k: v["pct"] for k, v in batch_cross.items()})
    print("T1 counts:", dict(t1_cnt))
    print("T2 counts:", dict(t2_cnt))
    print("T3 counts:", dict(t3_cnt))


if __name__ == "__main__":
    main()
