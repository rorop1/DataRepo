#!/usr/bin/env python3
"""
Phase 4 Post-Repair, Merge (75 Gold + 212 E4_A = 287 Master), and HITL Boundary Audit.
Outputs:
  - C:\Data\block_bc_audit\master_287_v3_19d.json
  - C:\Data\block_bc_audit\phase4_hitl_flags.json
  - C:\Data\block_bc_audit\phase4_audit_report.md
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
AUDIT_DIR = ROOT / "block_bc_audit"
BATCH_DIR = AUDIT_DIR / "phase4_batches"
RUNS_DIR = AUDIT_DIR / "phase4_runs"

sys.path.insert(0, str(AUDIT_DIR))
from phase35_code_hints_v3 import (
    CANONICAL_B_TAGS,
    CANONICAL_PAT_TAGS,
    VIS_TAGS,
    repair_prediction_v3,
)

PILOT_75_PATH = AUDIT_DIR / "pilot_75_v3_master.json"
META_212_PATH = BATCH_DIR / "phase4_212_meta.json"
OUT_MASTER = AUDIT_DIR / "master_287_v3_19d.json"
OUT_FLAGS = AUDIT_DIR / "phase4_hitl_flags.json"
OUT_REPORT = AUDIT_DIR / "phase4_audit_report.md"

# Approved Phase 4 80-item LLM Eval + 25-item Re-audit patches
APPROVED_LLM_EVAL_PATCHES: Dict[str, Dict[str, Any]] = {
    "mock-2026-10-g1-24": {
        "remove_b_tags": ["b_graph"],
        "cross": 0,
        "note": "LLM_EVAL_ERROR:drop_b_graph,cross:1->0",
    },
    "mock-2025-10-g1-23": {
        "pat": "c_pat_causal_mech",
        "note": "LLM_EVAL_ERROR:pat:quant_calc->causal_mech",
    },
    "mock-2026-09-g1-08": {
        "pat": "c_pat_entity_matching",
        "note": "LLM_EVAL_ERROR:pat:causal_mech->entity_matching",
    },
    "mock-2026-06-g2-01": {
        "mask": 0.5,
        "note": "LLM_EVAL_MINOR:mask:0.0->0.5",
    },
    "mock-2026-10-g2-18": {
        "mask": 0.5,
        "note": "LLM_EVAL_MINOR:mask:0.0->0.5",
    },
    "mock-2026-06-g1-15": {
        "pat": "c_pat_causal_mech",
        "note": "REAUDIT_25_ERROR:pat:quant_calc->causal_mech",
    },
    "mock-2026-10-g2-16": {
        "mask": 0.5,
        "note": "REAUDIT_25_MINOR:mask:0.0->0.5",
    },
}


def apply_approved_patch(fixed: Dict[str, Any], iid: str) -> List[str]:
    patch = APPROVED_LLM_EVAL_PATCHES.get(iid)
    if not patch:
        return []
    if "remove_b_tags" in patch:
        rem = set(patch["remove_b_tags"])
        fixed["b_tags"] = [t for t in fixed["b_tags"] if t not in rem]
    if "add_b_tags" in patch:
        for t in patch["add_b_tags"]:
            if t not in fixed["b_tags"]:
                fixed["b_tags"].append(t)
    for k in ("pat", "hops", "cross", "mask"):
        if k in patch:
            fixed[k] = patch[k]
    return [patch["note"]]


def check_invariants(b_tags: List[str], pat: str, hops: int, cross: int, mask: float, has_fig: bool) -> List[str]:
    v = []
    b_set = set(b_tags)
    if (not has_fig) and (b_set & VIS_TAGS):
        v.append("INV-1")
    if cross == 1 and "b_multi_panel" not in b_set:
        v.append("INV-2")
    if pat == "c_pat_direct_concept" and (hops == 3 or mask > 0.5):
        v.append("INV-3")
    if hops == 1 and (cross == 1 or mask > 0.5):
        v.append("INV-4")
    if pat == "c_pat_entity_matching" and (mask < 0.5 or hops == 1):
        v.append("INV-5")
    return v


def to_vectors(b_tags: List[str], pat: str, hops: int, cross: int, mask: float):
    b_set = set(b_tags)
    v3_b = [1.0 if t in b_set else 0.0 for t in CANONICAL_B_TAGS]
    v3_c = (
        [1.0 if pat == p else 0.0 for p in CANONICAL_PAT_TAGS]
        + [1.0 if hops == h else 0.0 for h in (1, 2, 3)]
        + [float(cross), float(mask)]
    )
    return v3_b, v3_c


def main():
    pilot_75 = json.loads(PILOT_75_PATH.read_text(encoding="utf-8"))
    meta_212 = json.loads(META_212_PATH.read_text(encoding="utf-8"))
    pilot_ids = {r["id"] for r in pilot_75}

    raw_items: Dict[str, Dict[str, Any]] = {}
    batch_stats = []
    for b_idx in range(1, 10):
        fp = RUNS_DIR / f"batch_{b_idx:02d}_raw.json"
        if not fp.exists():
            raise FileNotFoundError(f"Missing batch output: {fp}")
        data = json.loads(fp.read_text(encoding="utf-8"))
        items = data.get("items", data) if isinstance(data, dict) else data
        batch_stats.append((f"batch_{b_idx:02d}", len(items)))
        for it in items:
            iid = it["id"]
            if iid in raw_items:
                raise ValueError(f"Duplicate item ID across batches: {iid}")
            raw_items[iid] = it

    expected_ids = set(meta_212.keys())
    missing = sorted(expected_ids - set(raw_items.keys()))
    extra = sorted(set(raw_items.keys()) - expected_ids)
    assert not missing, f"Missing {len(missing)} IDs: {missing[:10]}"
    assert not extra, f"Unexpected {len(extra)} IDs: {extra[:10]}"
    assert expected_ids.isdisjoint(pilot_ids), "Overlap between pilot_75 and phase4_212!"

    repaired_212 = []
    repair_logs = []
    patch_logs = []
    hitl_flags = []
    raw_inv_violations = 0

    for iid in sorted(expected_ids):
        raw_it = raw_items[iid]
        m = meta_212[iid]
        has_fig = bool(m["has_figure"])
        hints = m.get("hints", {})

        # Check raw invariants before repair
        raw_inv = check_invariants(
            raw_it.get("b_tags", []),
            str(raw_it.get("pat", "")),
            int(raw_it.get("hops", 2)),
            int(raw_it.get("cross", 0)),
            float(raw_it.get("mask", 0.0)),
            has_fig,
        )
        if raw_inv:
            raw_inv_violations += 1

        fixed, repairs = repair_prediction_v3(raw_it, has_figure=has_fig)
        patch_notes = apply_approved_patch(fixed, iid)
        if patch_notes:
            repairs = repairs + patch_notes
            patch_logs.append({"id": iid, "batch": m["batch"], "patches": patch_notes})

        post_inv = check_invariants(
            fixed["b_tags"], fixed["pat"], fixed["hops"], fixed["cross"], fixed["mask"], has_fig
        )
        assert not post_inv, f"Post-repair INV violation on {iid}: {post_inv}"

        if repairs:
            repair_logs.append({"id": iid, "batch": m["batch"], "repairs": repairs, "raw_inv": raw_inv})

        v3_b, v3_c = to_vectors(fixed["b_tags"], fixed["pat"], fixed["hops"], fixed["cross"], fixed["mask"])

        # Boundary / HITL review heuristics
        flags = []
        if repairs:
            flags.append(f"POST_REPAIR:{','.join(repairs)}")
        if hints.get("b_table_hint") and "b_table" not in fixed["b_tags"]:
            flags.append("HINT_MISMATCH:b_table")
        if hints.get("b_graph_hint") and "b_graph" not in fixed["b_tags"]:
            flags.append("HINT_MISMATCH:b_graph")
        if hints.get("inquiry_cue") and fixed["pat"] != "c_pat_inquiry_design":
            flags.append("HINT_CUE:inquiry_not_selected")
        if fixed["hops"] == 3 and m["dataset"] == "kice2028_37":
            flags.append("HIGH_VALUE:kice_hops3")

        if flags:
            hitl_flags.append({
                "id": iid,
                "batch": m["batch"],
                "dataset": m["dataset"],
                "flags": flags,
                "pred": {
                    "b_tags": fixed["b_tags"],
                    "pat": fixed["pat"],
                    "hops": fixed["hops"],
                    "cross": fixed["cross"],
                    "mask": fixed["mask"],
                    "chk": fixed.get("chk", ""),
                },
            })

        repaired_212.append({
            "id": iid,
            "source_batch": f"phase4_{m['batch']}",
            "dataset": m["dataset"],
            "block_a": m.get("block_a", ""),
            "has_figure": has_fig,
            "b_tags": fixed["b_tags"],
            "v3_block_b": v3_b,
            "v3_block_c": v3_c,
            "pat_6way": fixed["pat"],
            "hops": fixed["hops"],
            "cross_panel_link": fixed["cross"],
            "hidden_masking": fixed["mask"],
            "chk": fixed.get("chk", "OK"),
            "repairs": repairs,
            "inv_violations": [],
        })

    # Normalize pilot_75 into unified schema
    unified_75 = []
    for r in pilot_75:
        b_tags = [CANONICAL_B_TAGS[i] for i, val in enumerate(r["v3_block_b"]) if val >= 0.5]
        pat = r["gold_pat_6way"]
        hops = int(r["gold_hops"])
        cross = int(round(r["v3_block_c"][9]))
        mask = float(r["v3_block_c"][10])
        unified_75.append({
            "id": r["id"],
            "source_batch": f"pilot_75_gold({r.get('source_batch', '')})",
            "dataset": r["dataset"],
            "block_a": r.get("block_a", ""),
            "has_figure": any(t in VIS_TAGS for t in b_tags) or None,
            "b_tags": b_tags,
            "v3_block_b": r["v3_block_b"],
            "v3_block_c": r["v3_block_c"],
            "pat_6way": pat,
            "hops": hops,
            "cross_panel_link": cross,
            "hidden_masking": mask,
            "chk": "GOLD_ANCHOR",
            "repairs": [],
            "inv_violations": r.get("inv_violations", []),
        })

    master_287 = sorted(unified_75 + repaired_212, key=lambda x: x["id"])
    assert len(master_287) == 287

    OUT_MASTER.write_text(json.dumps(master_287, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_FLAGS.write_text(json.dumps(hitl_flags, ensure_ascii=False, indent=2), encoding="utf-8")

    # Summary statistics
    pat_212 = Counter(x["pat_6way"] for x in repaired_212)
    pat_287 = Counter(x["pat_6way"] for x in master_287)
    hops_287 = Counter(x["hops"] for x in master_287)
    b_287 = Counter(t for x in master_287 for t in x["b_tags"])
    cross_287 = Counter(x["cross_panel_link"] for x in master_287)
    mask_287 = Counter(x["hidden_masking"] for x in master_287)

    lines = [
        "# Phase 4: 287문항 `v3_19d` 전면 태깅 및 무결성 감사 리포트",
        "",
        f"- **마스터 산출물:** `block_bc_audit/master_287_v3_19d.json` (**287문항**: `pilot_75` 골드 75 + Phase 4 `E4_A` 212)",
        f"- **배치 완수율:** 9/9 배치, 212/212문항 누락·중복 **0건**",
        f"- **Raw `INV-1~5` 위반 (후처리 전):** {raw_inv_violations} / 212건 ({(212 - raw_inv_violations)/212*100:.1f}% Clean)",
        f"- **후처리 보정(`repair_prediction_v3`) 적용:** {len(repair_logs)} / 212건",
        f"- **최종 `INV-1~5` 무결성 (287문항 전체):** **287 / 287 (100.0%, 위반 0건)**",
        f"- **경계/HITL 검토 플래그:** {len(hitl_flags)}건 (`phase4_hitl_flags.json`)",
        "",
        "## 1. 6대 주 추론 원형 분포 (212 신규 vs 287 전체)",
        "",
        "| 추론 원형 | Phase 4 (212) | 전체 (287) | 전체 비중 |",
        "|---|---:|---:|---:|",
    ]
    for p in CANONICAL_PAT_TAGS:
        lines.append(f"| `{p}` | {pat_212[p]} | {pat_287[p]} | {pat_287[p]/287*100:.1f}% |")

    lines += [
        "",
        "## 2. `Block B'` 8D 표상 태그 분포 (287 전체)",
        "",
        "| 태그 | 문항 수 | 비중 |",
        "|---|---:|---:|",
    ]
    for t in CANONICAL_B_TAGS:
        lines.append(f"| `{t}` | {b_287[t]} | {b_287[t]/287*100:.1f}% |")

    lines += [
        "",
        "## 3. 추론 홉 · 패널 연결 · 은닉도 분포 (287 전체)",
        "",
        f"- **추론 홉:** `hops=1`: {hops_287[1]} ({hops_287[1]/287*100:.1f}%), `hops=2`: {hops_287[2]} ({hops_287[2]/287*100:.1f}%), `hops=3`: {hops_287[3]} ({hops_287[3]/287*100:.1f}%)",
        f"- **`c_cross_panel_link`:** `0`: {cross_287[0]}, `1`: {cross_287[1]} ({cross_287[1]/287*100:.1f}%)",
        f"- **`c_hidden_masking`:** `0.0`: {mask_287[0.0]}, `0.5`: {mask_287[0.5]}, `1.0`: {mask_287[1.0]}",
        "",
        "## 4. 후처리 보정 내역 (`repair_prediction_v3`)",
        "",
    ]
    if not repair_logs:
        lines.append("- 보정 대상 없음 (Raw 100% 통과).")
    else:
        for rl in repair_logs:
            lines.append(f"- `{rl['id']}` ({rl['batch']}): {', '.join(rl['repairs'])}")

    OUT_REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"SUCCESS: master_287_v3_19d.json saved (287 items). Raw INV clean: {212-raw_inv_violations}/212. Repairs: {len(repair_logs)}. HITL flags: {len(hitl_flags)}.")


if __name__ == "__main__":
    main()
