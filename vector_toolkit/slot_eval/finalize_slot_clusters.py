#!/usr/bin/env python3
"""
Stage 2: Freeze #1 Champion (P02_kmeans_QNumHi_K8) & Project 162 Non-Full-Range Items
=====================================================================================
Outputs:
  - vector_toolkit/data/slot_clusters_v1.json (Read-Only sidecar; unified_v4_287.db untouched)

Structure:
  - 125 full-range items (G2 100 + KICE25 25): slot_source = "observed"
      Exact (page, q_num, score) -> deterministic #1 champion slot assignment (SLOT_01..SLOT_08)
  - 162 partial-range/draft items (G1 150 + draft_12 12): slot_source = "projected_dual"
      Polluted raw q_num/score are NOT used for slot assignment.
      Instead, Dual (Block A_compact + Block B+C) calibrated logistic classifiers trained on
      the 125 observed items output:
        - probs_dual (top1_slot, top2_slot, confidence)
        - probs_a    (top1_slot_a: Block A DCI/domain/discipline slot affinity)
        - probs_bc   (top1_slot_bc: Block B+C stimulus/reasoning slot affinity)
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vector_toolkit.v4_search import V4SearchEngine, _l2  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

STAGE1_REPORT = ROOT / "vector_toolkit" / "slot_eval" / "moo_slot_stage1_report.json"
OUT_JSON = ROOT / "vector_toolkit" / "data" / "slot_clusters_v1.json"

PDFS: dict[str, Path] = {
    "2028학년도_수능_예시문항_평가원": ROOT / "corpus/datasets/kice2028_37/raw/2028학년도_수능_예시문항_평가원_통합과학_문제지.pdf",
    "2026_03_고2_학평(서울)": ROOT / "corpus/datasets/mocks2022_250/raw/g2_2026/2026_03_고2_학평(서울)_통합과학_문제지.pdf",
    "2026_06_고2_학평(부산)": ROOT / "corpus/datasets/mocks2022_250/raw/g2_2026/2026_06_고2_학평(부산)_통합과학_문제지.pdf",
    "2026_09_고2_학평(인천)": ROOT / "corpus/datasets/mocks2022_250/raw/g2_2026/2026_09_고2_학평(인천)_통합과학_문제지.pdf",
    "2026_10_고2_학평(경기)": ROOT / "corpus/datasets/mocks2022_250/raw/g2_2026/2026_10_고2_학평(경기)_통합과학_문제지.pdf",
}

SLOT_LABELS_KO = {
    "SLOT_01": "도입 1.5점 (Q01~Q08 · P1~P2)",
    "SLOT_02": "중반 1.5점 (Q09~Q18 · P2~P5)",
    "SLOT_03": "초반 2.0점 (Q02~Q08 · P1~P2)",
    "SLOT_04": "중반 2.0점 (Q10~Q17 · P3~P4)",
    "SLOT_05": "후반 2.0점 (Q18~Q24 · P5~P6)",
    "SLOT_06": "초·중반 2.5점 스파이크 (Q04~Q13 · P1~P3)",
    "SLOT_07": "준킬러 2.5점 (Q14~Q21 · P4~P5)",
    "SLOT_08": "최종 킬러 2.5점 (Q22~Q25 · P6 중심)",
}


def extract_page_map() -> dict[tuple[str, int], int]:
    page_map: dict[tuple[str, int], int] = {}
    for exam_id, pdf_path in PDFS.items():
        doc = pymupdf.open(str(pdf_path))
        for pno in range(len(doc)):
            for b in doc[pno].get_text("blocks"):
                m = re.match(r"^(\d{1,2})\.\s", b[4].strip())
                if m:
                    qn = int(m.group(1))
                    if 1 <= qn <= 25:
                        page_map[(exam_id, qn)] = pno + 1
        doc.close()
    assert len(page_map) == 125
    return page_map


def build_feature_views(items: list[Any], dci_vocab: list[str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build read-only A_compact, BC_view, and Dual (A+BC) matrices for any list of SearchItems."""
    n = len(items)
    dci_idx = {d: i for i, d in enumerate(dci_vocab)}
    A_comp = np.zeros((n, len(dci_vocab) + 6 + 5), dtype=np.float64)
    B_mat = np.zeros((n, 8), dtype=np.float64)
    C_mat = np.zeros((n, 11), dtype=np.float64)
    extra = np.zeros((n, 3), dtype=np.float64)

    for i, it in enumerate(items):
        a_dci = np.zeros(len(dci_vocab), dtype=np.float64)
        if it.dci_primary in dci_idx:
            a_dci[dci_idx[it.dci_primary]] = 1.0
        a_dom = np.zeros(6, dtype=np.float64)
        if it.domain_num and 1 <= it.domain_num <= 6:
            a_dom[it.domain_num - 1] = 1.0
        a_disc = np.asarray(it.block_a[815:820], dtype=np.float64)
        A_comp[i] = _l2(np.concatenate([a_dci * 1.2, a_dom * 0.7, a_disc * 0.7]))
        B_mat[i] = _l2(it.block_b)
        C_mat[i] = _l2(it.block_c)
        extra[i] = [it.hops / 3.0, float(it.hidden_masking), float(it.cross_panel_link)]

    BC_view = np.hstack([B_mat * math.sqrt(0.30), C_mat * math.sqrt(0.70), extra * 0.5])
    Dual_view = np.hstack([A_comp * math.sqrt(0.40), B_mat * math.sqrt(0.20), C_mat * math.sqrt(0.40), extra * 0.5])
    return A_comp, BC_view, Dual_view


def main() -> None:
    report = json.loads(STAGE1_REPORT.read_text(encoding="utf-8"))
    champ = report["top_topsis"][0]
    assert champ["name"] == "P02_kmeans_QNumHi_K8", f"Unexpected #1 champion: {champ['name']}"
    obs_assignments: dict[str, str] = champ["assignments"]
    assert len(obs_assignments) == 125

    engine = V4SearchEngine()
    page_map = extract_page_map()

    all_items = [engine.items[iid] for iid in sorted(engine.items.keys())]
    obs_items = [it for it in all_items if it.item_id in obs_assignments]
    proj_items = [it for it in all_items if it.item_id not in obs_assignments]
    assert len(obs_items) == 125
    assert len(proj_items) == 162

    slot_ids = [f"SLOT_{i:02d}" for i in range(1, 9)]
    slot_to_idx = {s: i for i, s in enumerate(slot_ids)}
    y_obs = np.array([slot_to_idx[obs_assignments[it.item_id]] for it in obs_items], dtype=int)

    dci_vocab = sorted(set(it.dci_primary for it in all_items if it.dci_primary))
    A_obs, BC_obs, Dual_obs = build_feature_views(obs_items, dci_vocab)
    A_proj, BC_proj, Dual_proj = build_feature_views(proj_items, dci_vocab)

    # Fit 3 classifiers on 125 unpolluted observed items
    clf_dual = LogisticRegression(max_iter=800, C=0.8)
    clf_a = LogisticRegression(max_iter=800, C=0.8)
    clf_bc = LogisticRegression(max_iter=800, C=0.8)

    # Out-of-fold probabilities for 125 observed items (for honest diagnostics)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof_dual = cross_val_predict(clf_dual, Dual_obs, y_obs, cv=cv, method="predict_proba")
    oof_a = cross_val_predict(clf_a, A_obs, y_obs, cv=cv, method="predict_proba")
    oof_bc = cross_val_predict(clf_bc, BC_obs, y_obs, cv=cv, method="predict_proba")

    # Fit full 125-item models to project the 162 non-full-range items
    clf_dual.fit(Dual_obs, y_obs)
    clf_a.fit(A_obs, y_obs)
    clf_bc.fit(BC_obs, y_obs)

    p_dual = clf_dual.predict_proba(Dual_proj)
    p_a = clf_a.predict_proba(A_proj)
    p_bc = clf_bc.predict_proba(BC_proj)

    def _prob_dict(row: np.ndarray) -> dict[str, float]:
        return {slot_ids[j]: round(float(row[j]), 4) for j in range(len(slot_ids))}

    items_out: dict[str, dict[str, Any]] = {}

    for i, it in enumerate(obs_items):
        sid = obs_assignments[it.item_id]
        pg = page_map[(it.exam_id, it.q_num)]
        order_d = np.argsort(-oof_dual[i])
        top1_a = slot_ids[int(np.argmax(oof_a[i]))]
        top1_bc = slot_ids[int(np.argmax(oof_bc[i]))]
        items_out[it.item_id] = {
            "slot_id": sid,
            "slot_source": "observed",
            "page": pg,
            "q_num": int(it.q_num),
            "score": float(it.score),
            "top1_projected_dual": slot_ids[int(order_d[0])],
            "top2_projected_dual": slot_ids[int(order_d[1])],
            "confidence": round(float(oof_dual[i, order_d[0]]), 4),
            "top1_slot_a": top1_a,
            "top1_slot_bc": top1_bc,
            "a_bc_gap": abs(slot_to_idx[top1_bc] - slot_to_idx[top1_a]),
            "probs_dual": _prob_dict(oof_dual[i]),
            "probs_a": _prob_dict(oof_a[i]),
            "probs_bc": _prob_dict(oof_bc[i]),
        }

    for i, it in enumerate(proj_items):
        order_d = np.argsort(-p_dual[i])
        top1_d = slot_ids[int(order_d[0])]
        top2_d = slot_ids[int(order_d[1])]
        top1_a = slot_ids[int(np.argmax(p_a[i]))]
        top1_bc = slot_ids[int(np.argmax(p_bc[i]))]
        items_out[it.item_id] = {
            "slot_id": top1_d,
            "slot_source": "projected_dual",
            "page": None,
            "q_num": int(it.q_num) if it.q_num is not None else None,
            "score": float(it.score) if it.score is not None else None,
            "top1_projected_dual": top1_d,
            "top2_projected_dual": top2_d,
            "confidence": round(float(p_dual[i, order_d[0]]), 4),
            "top1_slot_a": top1_a,
            "top1_slot_bc": top1_bc,
            "a_bc_gap": abs(slot_to_idx[top1_bc] - slot_to_idx[top1_a]),
            "probs_dual": _prob_dict(p_dual[i]),
            "probs_a": _prob_dict(p_a[i]),
            "probs_bc": _prob_dict(p_bc[i]),
        }

    # Build slot metadata summaries
    slots_meta: dict[str, dict[str, Any]] = {}
    for sid in slot_ids:
        obs_sub = [it for it in obs_items if items_out[it.item_id]["slot_id"] == sid]
        proj_sub = [it for it in proj_items if items_out[it.item_id]["slot_id"] == sid]
        qns = [int(it.q_num) for it in obs_sub]
        pgs = Counter(items_out[it.item_id]["page"] for it in obs_sub)
        scs = sorted(set(float(it.score) for it in obs_sub))
        slots_meta[sid] = {
            "slot_id": sid,
            "label_ko": SLOT_LABELS_KO[sid],
            "score": scs[0] if len(scs) == 1 else scs,
            "q_min": min(qns),
            "q_max": max(qns),
            "pages_dist": {str(k): int(v) for k, v in sorted(pgs.items())},
            "n_observed": len(obs_sub),
            "n_kice": sum(1 for it in obs_sub if it.exam_id.startswith("2028")),
            "n_projected": len(proj_sub),
            "avg_hops": round(float(np.mean([it.hops for it in obs_sub])), 2),
            "avg_masking": round(float(np.mean([it.hidden_masking for it in obs_sub])), 2),
            "cross_panel_rate": round(float(np.mean([it.cross_panel_link for it in obs_sub])), 2),
            "top_dci": [[k, int(v)] for k, v in Counter(it.dci_primary for it in obs_sub).most_common(4)],
            "top_sp": [[k, int(v)] for k, v in Counter(it.sp_primary for it in obs_sub).most_common(4)],
        }

    payload = {
        "schema_version": "slot_v1.0.0",
        "champion_name": champ["name"],
        "champion_cfg": champ["cfg"],
        "observed_count": len(obs_items),
        "projected_count": len(proj_items),
        "total_items": len(items_out),
        "dci_vocab": dci_vocab,
        "kernel_field_default": {
            "sigma_q": 0.14,
            "sigma_p": 0.25,
            "sigma_s": 0.15,
            "alpha_a": 0.40,
            "note": "Optimized via 5-exam LOEO (KICE25 Top-5 = 0.480, 2.4x random); Block A/B/C read-only.",
        },
        "slots": slots_meta,
        "items": items_out,
    }

    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print("\n=== SLOT SUMMARY (Observed 125 + Projected 162 = 287) ===")
    for sid in slot_ids:
        m = slots_meta[sid]
        print(
            f"  {sid} | {m['label_ko']:34s} | obs={m['n_observed']:2d} (KICE={m['n_kice']}) | "
            f"proj={m['n_projected']:2d} | hops={m['avg_hops']:.2f} mask={m['avg_masking']:.2f}"
        )


if __name__ == "__main__":
    main()
