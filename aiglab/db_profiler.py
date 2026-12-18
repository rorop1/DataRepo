#!/usr/bin/env python3
"""Standalone 2-Step DB Profiler & Inspector over unified_v4_287.db (Read-Only).

Zero dependency on vector_toolkit Python modules — all similarity, bundling,
Farthest-Point anchor, H4 residual, and cross-subset BC transfer math live
here with tunable constants at the top so this tool can evolve independently.

Two commands only:
  1) profile : Free-filter dynamic 4-block statistical profile (A*BC, B*C,
               D*E2, E1*E2) + H4 difficulty residual + cross-subset BC transfer
               + full standard spec (when 1..3 --std given) + 1-line item table.
  2) inspect : Non-omittable full column dump for chosen item IDs (stem,
               stimuli, bogi, choices, answer, intent, explanation, E1, E2,
               choice shares, BC tags, optional standard full spec).
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

# Ensure UTF-8 stdout on Windows PowerShell
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# =============================================================================
# TUNABLE CONSTANTS (Edit freely without affecting vector_toolkit)
# =============================================================================
DEFAULT_DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "vector_toolkit"
    / "data"
    / "unified_v4_287.db"
)

# Block B weighted Jaccard weights
B_CORE_TAGS: frozenset[str] = frozenset(
    {
        "b_table",
        "b_graph",
        "b_exp_setup",
        "b_model_spatial",
        "b_process_schema",
        "b_photo_illust",
        "b_text_narrative",
    }
)
B_CORE_WEIGHT: float = 1.0
B_PANEL_WEIGHT: float = 0.2
B_PRES_WEIGHT: float = 0.1

# Block C linear Gower weights
C_W_PAT: float = 0.35
C_W_HOPS: float = 0.25
C_W_MASK: float = 0.25
C_W_CROSS: float = 0.15

# B+C fusion weights
BC_W_B: float = 0.40
BC_W_C: float = 0.60

# Dynamic analysis & verbalization thresholds
ANCHOR_K: int = 3
H4_RIDGE_LAMBDA: float = 10.0
RESIDUAL_HIGH_TH: float = 0.25
RESIDUAL_LOW_TH: float = -0.25
TRANSFER_K: int = 2
TRANSFER_EZ_RANGE: tuple[float, float] = (0.30, 1.30)
TRANSFER_EZ_CENTER: float = 0.70
LOCKIN_HIGH_PCT: float = 70.0
LOCKIN_LOW_PCT: float = 30.0
COUPLE_HIGH_R: float = 0.45
COUPLE_LOW_R: float = 0.20
AUTO_STD_SPEC_MAX: int = 3

ALL_B_TAGS: tuple[str, ...] = (
    "b_graph",
    "b_table",
    "b_exp_setup",
    "b_model_spatial",
    "b_process_schema",
    "b_photo_illust",
    "b_text_narrative",
    "b_multi_panel",
)
ALL_PATS: tuple[str, ...] = (
    "c_pat_direct_concept",
    "c_pat_entity_matching",
    "c_pat_causal_mech",
    "c_pat_quant_calc",
    "c_pat_data_trend",
    "c_pat_inquiry_design",
)
PAT_SHORT: dict[str, str] = {
    "c_pat_direct_concept": "직접개념",
    "c_pat_entity_matching": "대상매칭",
    "c_pat_causal_mech": "인과·메커니즘",
    "c_pat_quant_calc": "정량계산",
    "c_pat_data_trend": "자료경향",
    "c_pat_inquiry_design": "탐구설계",
}
POS_KO: dict[int, str] = {1: "ㄱ", 2: "ㄴ", 3: "ㄷ"}


# =============================================================================
# DATA MODEL & READ-ONLY SQLITE LOADER
# =============================================================================
@dataclass(frozen=True)
class ItemRecord:
    item_id: str
    dataset: str
    exam_id: str
    q_num: int | None
    score: float | None
    image_path: str
    primary_standard: str
    secondary_standards: tuple[str, ...]
    subject: str
    domain: str
    # A (semantic & DCI/SP)
    block_a: np.ndarray
    dci_primary: str
    dci_secondary: tuple[str, ...]
    sp_primary: str
    # B & C
    b_tags: tuple[str, ...]
    hops: int
    pat_6way: str
    cross_panel_link: int
    hidden_masking: float
    # E1
    presentation_type: str
    e1_class: str
    subset_pattern_mask: str
    answer_num: int | None
    true_count: int | None
    # E2
    error_rate: float | None
    error_z: float | None
    concentration: float | None
    margin: float | None
    low_reliability: bool
    max_dist_choice: int | None
    max_dist_pct: float | None
    max_dist_hamming: int | None
    max_dist_pos: int | None
    max_dist_dir: str | None
    # E2 source diagnostics (EBSi vs Megastudy)
    ebsi_error_rate: float | None
    ebsi_minus_mega_pp: float | None
    ebsi_max_dist_choice: int | None
    max_dist_agree: int | None
    # Text
    question_json: dict[str, Any]
    answer_json: Any
    intent: str
    explanation: str

    @property
    def v_group(self) -> str:
        s = set(self.b_tags)
        if "b_graph" in s:
            return "V1(그래프)"
        if "b_table" in s:
            return "V2(표)"
        if s & {"b_model_spatial", "b_process_schema", "b_exp_setup"}:
            return "V3(모형·실험)"
        return "V4(글·사진)"

    @property
    def t_tier(self) -> str:
        if self.hops <= 1:
            return "T1(1h)"
        if self.hops >= 3:
            return "T4(3h+)"
        return "T3(2h+은닉)" if self.hidden_masking >= 0.5 else "T2(2h비은닉)"

    @property
    def e1_short(self) -> str:
        if not self.e1_class:
            return "other"
        return self.e1_class.split("_")[0]

    @property
    def searchable_text(self) -> str:
        qj = self.question_json
        parts = [
            str(qj.get("stem") or ""),
            str(qj.get("figure_description") or ""),
            str(qj.get("bogi") or ""),
            str(self.intent or ""),
            str(self.explanation or ""),
        ]
        return " ".join(parts).lower()


def _jloads(val: str | None, default: Any) -> Any:
    if not val:
        return default
    try:
        return json.loads(val)
    except Exception:
        return default


def open_readonly(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def load_db(db_path: Path) -> tuple[list[ItemRecord], dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    conn = open_readonly(db_path)
    try:
        stds = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM standards")}
        e1_map = {r["item_id"]: dict(r) for r in conn.execute("SELECT * FROM e1_choice_structure")}
        e2_map = {r["item_id"]: dict(r) for r in conn.execute("SELECT * FROM e2_item_metrics")}
        diag_map = {r["item_id"]: dict(r) for r in conn.execute("SELECT * FROM e2_source_diagnostics")}
        obs_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in conn.execute(
            "SELECT item_id, source, choice_num, is_key, share_pct, hamming_dist_to_key, flipped_pos, flip_dir "
            "FROM e2_choice_observations WHERE source='megastudy' ORDER BY item_id, choice_num"
        ):
            obs_map[r["item_id"]].append(dict(r))

        rows = conn.execute(
            """
            SELECT q.id, q.dataset, q.exam_id, q.q_num, q.score, q.image_path,
                   q.secondary_standard_ids_json, q.question_json, q.answer_json,
                   q.intent, q.explanation,
                   f.primary_standard, f.block_a_json, f.dci_primary, f.dci_secondary_json,
                   f.sp_primary, f.b_tags_json,
                   f.hops, f.pat_6way, f.cross_panel_link, f.hidden_masking
            FROM questions q
            JOIN fair_vectors f ON q.id = f.id
            ORDER BY q.id
            """
        ).fetchall()
    finally:
        conn.close()

    items: list[ItemRecord] = []
    for r in rows:
        iid = r["id"]
        sid = r["primary_standard"] or ""
        st = stds.get(sid, {})
        e1 = e1_map.get(iid, {})
        e2 = e2_map.get(iid, {})
        dg = diag_map.get(iid, {})
        ba_raw = _jloads(r["block_a_json"], [])
        ba = np.asarray(ba_raw, dtype=np.float64)
        norm = float(np.linalg.norm(ba))
        if norm > 1e-12:
            ba = ba / norm

        dci_sec_raw = _jloads(r["dci_secondary_json"], [])
        dci_sec: list[str] = []
        for entry in dci_sec_raw:
            if isinstance(entry, dict) and entry.get("cluster"):
                dci_sec.append(str(entry["cluster"]))
            elif isinstance(entry, str):
                dci_sec.append(entry)

        km = e1.get("key_subset_bitmask")
        true_cnt = bin(int(km)).count("1") if km is not None else None

        items.append(
            ItemRecord(
                item_id=iid,
                dataset=r["dataset"] or "",
                exam_id=r["exam_id"] or "",
                q_num=r["q_num"],
                score=float(r["score"]) if r["score"] is not None else None,
                image_path=r["image_path"] or "",
                primary_standard=sid,
                secondary_standards=tuple(_jloads(r["secondary_standard_ids_json"], [])),
                subject=st.get("subject") or "",
                domain=st.get("domain") or "",
                block_a=ba,
                dci_primary=r["dci_primary"] or "",
                dci_secondary=tuple(dci_sec),
                sp_primary=r["sp_primary"] or "",
                b_tags=tuple(_jloads(r["b_tags_json"], [])),
                hops=int(r["hops"] or 1),
                pat_6way=r["pat_6way"] or "",
                cross_panel_link=int(r["cross_panel_link"] or 0),
                hidden_masking=float(r["hidden_masking"] or 0.0),
                presentation_type=e1.get("presentation_type") or "other",
                e1_class=e1.get("canonical_equiv_class") or "",
                subset_pattern_mask=e1.get("subset_pattern_mask") or "",
                answer_num=e1.get("answer_num"),
                true_count=true_cnt,
                error_rate=float(e2["raw_error_rate"]) if e2.get("raw_error_rate") is not None else None,
                error_z=float(e2["within_exam_error_z"]) if e2.get("within_exam_error_z") is not None else None,
                concentration=float(e2["cond_distractor_concentration"]) if e2.get("cond_distractor_concentration") is not None else None,
                margin=float(e2["correct_vs_max_distractor_margin"]) if e2.get("correct_vs_max_distractor_margin") is not None else None,
                low_reliability=bool(e2.get("low_error_reliability_flag")),
                max_dist_choice=e2.get("max_distractor_choice"),
                max_dist_pct=float(e2["max_distractor_pct"]) if e2.get("max_distractor_pct") is not None else None,
                max_dist_hamming=e2.get("max_distractor_hamming"),
                max_dist_pos=e2.get("max_distractor_flipped_pos"),
                max_dist_dir=e2.get("max_distractor_flip_dir"),
                ebsi_error_rate=float(dg["ebsi_error_rate"]) if dg.get("ebsi_error_rate") is not None else None,
                ebsi_minus_mega_pp=float(dg["ebsi_minus_mega_error_pp"]) if dg.get("ebsi_minus_mega_error_pp") is not None else None,
                ebsi_max_dist_choice=dg.get("ebsi_max_distractor_choice"),
                max_dist_agree=dg.get("max_distractor_agree"),
                question_json=_jloads(r["question_json"], {}),
                answer_json=_jloads(r["answer_json"], r["answer_json"]),
                intent=r["intent"] or "",
                explanation=r["explanation"] or "",
            )
        )
    return items, stds, dict(obs_map)


# =============================================================================
# STANDALONE SIMILARITY & STATISTICAL ENGINE
# =============================================================================
def sim_b(it1: ItemRecord, it2: ItemRecord) -> float:
    s1, s2 = set(it1.b_tags), set(it2.b_tags)
    num, den = 0.0, 0.0
    for t in (s1 | s2):
        w = B_PANEL_WEIGHT if t == "b_multi_panel" else B_CORE_WEIGHT
        den += w
        if t in s1 and t in s2:
            num += w
    if it1.presentation_type and it2.presentation_type:
        den += B_PRES_WEIGHT
        if it1.presentation_type == it2.presentation_type:
            num += B_PRES_WEIGHT
    return (num / den) if den > 0 else 0.0


def sim_c(it1: ItemRecord, it2: ItemRecord) -> float:
    s_pat = 1.0 if it1.pat_6way == it2.pat_6way else 0.0
    s_hops = max(0.0, 1.0 - abs(it1.hops - it2.hops) / 2.0)
    s_mask = max(0.0, 1.0 - abs(it1.hidden_masking - it2.hidden_masking))
    s_cross = 1.0 if it1.cross_panel_link == it2.cross_panel_link else 0.0
    return C_W_PAT * s_pat + C_W_HOPS * s_hops + C_W_MASK * s_mask + C_W_CROSS * s_cross


def pairwise_matrices(items: list[ItemRecord]) -> tuple[np.ndarray, np.ndarray]:
    n = len(items)
    sa = np.ones((n, n), dtype=np.float64)
    sbc = np.ones((n, n), dtype=np.float64)
    if n < 2:
        return sa, sbc
    A = np.vstack([it.block_a for it in items])
    sa = np.clip(A @ A.T, 0.0, 1.0)
    np.fill_diagonal(sa, 1.0)
    for i in range(n):
        for j in range(i + 1, n):
            bc = BC_W_B * sim_b(items[i], items[j]) + BC_W_C * sim_c(items[i], items[j])
            sbc[i, j] = sbc[j, i] = bc
    return sa, sbc


def fixed_norm_entropy(counter: Counter[str], k_total: int) -> float:
    tot = sum(counter.values())
    if tot == 0 or k_total <= 1:
        return 0.0
    ps = [c / tot for c in counter.values() if c > 0]
    val = -sum(p * math.log(p) for p in ps) / math.log(k_total)
    return 0.0 if abs(val) < 1e-12 else val


def farthest_point_anchors(items: list[ItemRecord], sbc: np.ndarray, k: int = ANCHOR_K) -> list[dict[str, Any]]:
    n = len(items)
    if n == 0:
        return []
    if n <= k:
        return [{"item_id": it.item_id, "role": "전체포함", "sim": None} for it in items]
    mean_sim = (sbc.sum(axis=1) - 1.0) / (n - 1)
    med = int(np.argmax(mean_sim))
    sel = [med]
    out = [{"item_id": items[med].item_id, "role": "대표전형(medoid)", "sim": round(float(mean_sim[med]), 2)}]
    while len(sel) < k:
        max_s = sbc[:, sel].max(axis=1)
        for s in sel:
            max_s[s] = 999.0
        nxt = int(np.argmin(max_s))
        out.append({"item_id": items[nxt].item_id, "role": f"최대변주#{len(sel)}", "sim": round(float(max_s[nxt]), 2)})
        sel.append(nxt)
    return out


def fit_global_h4_ridge(all_items: list[ItemRecord]) -> tuple[np.ndarray, Any, float]:
    def feat(it: ItemRecord) -> list[float]:
        return [
            1.0,
            float(it.hops),
            float(it.hidden_masking),
            float(it.cross_panel_link),
            float(it.score if it.score is not None else 2.0),
            float(it.true_count if it.true_count is not None else 2.0),
            1.0 if it.presentation_type == "gnd_combo" else 0.0,
            *[1.0 if t in it.b_tags else 0.0 for t in ALL_B_TAGS],
            *[1.0 if it.pat_6way == p else 0.0 for p in ALL_PATS],
        ]

    X_rows, y_rows = [], []
    for it in all_items:
        if it.error_z is not None:
            X_rows.append(feat(it))
            y_rows.append(it.error_z)
    X = np.asarray(X_rows, dtype=np.float64)
    y = np.asarray(y_rows, dtype=np.float64)
    reg = np.eye(X.shape[1]) * H4_RIDGE_LAMBDA
    reg[0, 0] = 0.0
    w = np.linalg.solve(X.T @ X + reg, X.T @ y)
    preds = X @ w
    r2 = float(1.0 - np.sum((y - preds) ** 2) / np.sum((y - y.mean()) ** 2))
    return w, feat, r2


def compute_global_std_baselines(all_items: list[ItemRecord]) -> dict[str, list[float]]:
    by_std: dict[str, list[ItemRecord]] = defaultdict(list)
    for it in all_items:
        by_std[it.primary_standard].append(it)
    in_a_list, in_bc_list, ez_list = [], [], []
    for its in by_std.values():
        if len(its) >= 2:
            sa, sbc = pairwise_matrices(its)
            iu = np.triu_indices(len(its), k=1)
            in_a_list.append(float(sa[iu].mean()))
            in_bc_list.append(float(sbc[iu].mean()))
        ezs = [i.error_z for i in its if i.error_z is not None]
        if ezs:
            ez_list.append(float(np.mean(ezs)))
    return {"in_a": in_a_list, "in_bc": in_bc_list, "ez": ez_list}


def pct_rank(val: float, dist: list[float]) -> float:
    if not dist:
        return 50.0
    return float(np.mean(np.asarray(dist) <= val) * 100.0)


def verbalize_regime(p_bc: float, r_a_bc: float) -> str:
    lock = "고착형" if p_bc >= LOCKIN_HIGH_PCT else ("다변화형" if p_bc <= LOCKIN_LOW_PCT else "균형형")
    if r_a_bc >= COUPLE_HIGH_R:
        coup = "개념-구조 강연동(소재가 틀을 결정)"
    elif r_a_bc <= COUPLE_LOW_R:
        coup = "개념-구조 독립(같은 개념에 다양한 틀 적용 가능)"
    else:
        coup = "개념-구조 부분 연동"
    return f"{lock} · {coup}"


def find_cross_subset_bc_donors(
    subset: list[ItemRecord],
    all_items: list[ItemRecord],
    top_k: int = TRANSFER_K,
) -> list[dict[str, Any]]:
    sub_ids = {it.item_id for it in subset}
    sub_stds = {it.primary_standard for it in subset}
    seen_vt = {(it.v_group, it.t_tier) for it in subset}
    lo_ez, hi_ez = TRANSFER_EZ_RANGE

    cands = []
    for it in all_items:
        if it.item_id in sub_ids or (len(sub_stds) <= 3 and it.primary_standard in sub_stds):
            continue
        vt = (it.v_group, it.t_tier)
        if vt in seen_vt or vt[0] == "V4(글·사진)" or vt[1] == "T1(1h)":
            continue
        if it.error_z is None or not (lo_ez <= it.error_z <= hi_ez):
            continue
        cands.append((abs(it.error_z - TRANSFER_EZ_CENTER), it, vt))

    cands.sort(key=lambda x: x[0])
    out, used_vt = [], set()
    for _, it, vt in cands:
        if vt in used_vt:
            continue
        out.append(
            {
                "item_id": it.item_id,
                "std": it.primary_standard,
                "vt": f"{vt[0]}×{vt[1]}",
                "pat": PAT_SHORT.get(it.pat_6way, it.pat_6way),
                "score": it.score,
                "error_z": round(it.error_z, 2) if it.error_z is not None else None,
            }
        )
        used_vt.add(vt)
        if len(out) >= top_k:
            break
    return out


# =============================================================================
# FILTERING
# =============================================================================
def _flatten_csv(vals: list[str] | None) -> list[str]:
    if not vals:
        return []
    out: list[str] = []
    for v in vals:
        for tok in v.split(","):
            t = tok.strip()
            if t:
                out.append(t)
    return out


def filter_items(all_items: list[ItemRecord], args: argparse.Namespace) -> list[ItemRecord]:
    stds = set(_flatten_csv(args.std))
    subjects = set(_flatten_csv(args.subject))
    domains = _flatten_csv(args.domain)
    datasets = _flatten_csv(args.dataset)
    exam_ids = _flatten_csv(args.exam_id)
    dcis = {d.upper() for d in _flatten_csv(args.dci)}
    sps = {s.upper() for s in _flatten_csv(args.sp)}
    b_tags = set(_flatten_csv(args.b_tag))
    v_groups = [v.upper() for v in _flatten_csv(args.v_group)]
    pats = _flatten_csv(args.pat)
    e1s = [e.upper() for e in _flatten_csv(args.e1)]
    scores = {float(s) for s in _flatten_csv(args.score)} if args.score else set()
    q_lo, q_hi = None, None
    if args.q_range:
        parts = args.q_range.split("-")
        q_lo = int(parts[0])
        q_hi = int(parts[1]) if len(parts) > 1 else q_lo
    kw = (args.search or "").strip().lower()

    matched: list[ItemRecord] = []
    for it in all_items:
        if stds:
            item_stds = {it.primary_standard} if args.primary_only else ({it.primary_standard} | set(it.secondary_standards))
            if not (stds & item_stds):
                continue
        if subjects and it.subject not in subjects:
            continue
        if domains and not any(d in it.domain for d in domains):
            continue
        if datasets and not any(ds.lower() in it.dataset.lower() for ds in datasets):
            continue
        if exam_ids and not any(ex.lower() in it.exam_id.lower() for ex in exam_ids):
            continue
        if dcis:
            item_dcis = {it.dci_primary.upper()} | {d.upper() for d in it.dci_secondary}
            if not (dcis & item_dcis):
                continue
        if sps and it.sp_primary.upper() not in sps:
            continue
        if scores and (it.score is None or it.score not in scores):
            continue
        if q_lo is not None and (it.q_num is None or not (q_lo <= it.q_num <= q_hi)):
            continue
        if b_tags and not b_tags.issubset(set(it.b_tags)):
            continue
        if v_groups and not any(it.v_group.startswith(v) for v in v_groups):
            continue
        if pats and not any(p in it.pat_6way or p in PAT_SHORT.get(it.pat_6way, "") for p in pats):
            continue
        if args.hops is not None and it.hops != args.hops:
            continue
        if args.min_hops is not None and it.hops < args.min_hops:
            continue
        if args.min_mask is not None and it.hidden_masking < args.min_mask:
            continue
        if args.max_mask is not None and it.hidden_masking > args.max_mask:
            continue
        if e1s and it.e1_short.upper() not in e1s:
            continue
        if args.min_ez is not None and (it.error_z is None or it.error_z < args.min_ez):
            continue
        if args.max_ez is not None and (it.error_z is None or it.error_z > args.max_ez):
            continue
        if kw and kw not in it.searchable_text:
            continue
        matched.append(it)
    return matched


# =============================================================================
# STEP 1: PROFILE
# =============================================================================
def build_profile_payload(
    subset: list[ItemRecord],
    all_items: list[ItemRecord],
    stds_map: dict[str, dict[str, Any]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    n = len(subset)
    e2_its = [it for it in subset if it.error_z is not None]
    baselines = compute_global_std_baselines(all_items)
    w_h4, feat_fn, h4_r2 = fit_global_h4_ridge(all_items)

    payload: dict[str, Any] = {
        "n_items": n,
        "n_e2": len(e2_its),
        "target_score": args.target_score,
        "h4_global_r2": round(h4_r2, 3),
    }

    if n >= 2:
        sa, sbc = pairwise_matrices(subset)
        iu = np.triu_indices(n, k=1)
        in_a = float(sa[iu].mean())
        in_bc = float(sbc[iu].mean())
        r_a_bc = float(np.corrcoef(sa[iu], sbc[iu])[0, 1]) if (sa[iu].std() > 1e-9 and sbc[iu].std() > 1e-9) else 0.0
        p_a = pct_rank(in_a, baselines["in_a"])
        p_bc = pct_rank(in_bc, baselines["in_bc"])
        payload["a_bc_landscape"] = {
            "in_a": round(in_a, 3),
            "in_a_pct": round(p_a, 0),
            "in_bc": round(in_bc, 3),
            "in_bc_pct": round(p_bc, 0),
            "r_a_bc": round(r_a_bc, 2),
            "h_v": round(fixed_norm_entropy(Counter(it.v_group for it in subset), 4), 2),
            "h_t": round(fixed_norm_entropy(Counter(it.t_tier for it in subset), 4), 2),
            "h_pat": round(fixed_norm_entropy(Counter(it.pat_6way for it in subset), 6), 2),
            "regime": verbalize_regime(p_bc, r_a_bc),
        }
        payload["bc_anchors"] = farthest_point_anchors(subset, sbc, k=ANCHOR_K)
    else:
        payload["a_bc_landscape"] = None
        payload["bc_anchors"] = [{"item_id": it.item_id, "role": "단일표본", "sim": None} for it in subset]

    # B x C observed cells & white space
    vt_counts = Counter((it.v_group, it.t_tier) for it in subset)
    vt_ez: dict[tuple[str, str], list[float]] = defaultdict(list)
    for it in e2_its:
        vt_ez[(it.v_group, it.t_tier)].append(it.error_z)
    payload["bc_cells"] = [
        {
            "cell": f"{v}×{t}",
            "n": c,
            "mean_ez": round(float(np.mean(vt_ez[(v, t)])), 2) if vt_ez[(v, t)] else None,
        }
        for (v, t), c in vt_counts.most_common()
    ]
    ws = [
        f"{v}×{t}"
        for v in ("V1(그래프)", "V2(표)", "V3(모형·실험)")
        for t in ("T2(2h비은닉)", "T3(2h+은닉)")
        if vt_counts[(v, t)] == 0
    ]
    payload["bc_white_space"] = ws[:2] if n <= 5 else ws

    # D x E2
    by_score: dict[float, list[float]] = defaultdict(list)
    for it in e2_its:
        if it.score is not None:
            by_score[it.score].append(it.error_z)
    mean_ez = float(np.mean([it.error_z for it in e2_its])) if e2_its else None
    mean_err = float(np.mean([it.error_rate for it in e2_its if it.error_rate is not None])) if e2_its else None
    contrast = None
    if len(e2_its) >= 4:
        s_e2 = sorted(e2_its, key=lambda i: i.error_z)
        kg = max(2, len(s_e2) // 3)
        lo_g, hi_g = s_e2[:kg], s_e2[-kg:]
        contrast = {
            "hi_ez": round(float(np.mean([i.error_z for i in hi_g])), 2),
            "lo_ez": round(float(np.mean([i.error_z for i in lo_g])), 2),
            "hi_hops": round(float(np.mean([i.hops for i in hi_g])), 1),
            "lo_hops": round(float(np.mean([i.hops for i in lo_g])), 1),
            "hi_mask": round(float(np.mean([i.hidden_masking for i in hi_g])), 2),
            "lo_mask": round(float(np.mean([i.hidden_masking for i in lo_g])), 2),
            "hi_v": Counter(i.v_group for i in hi_g).most_common(1)[0][0],
            "lo_v": Counter(i.v_group for i in lo_g).most_common(1)[0][0],
        }
    payload["d_e2"] = {
        "mean_err_pct": round(mean_err, 1) if mean_err is not None else None,
        "mean_ez": round(mean_ez, 2) if mean_ez is not None else None,
        "mean_ez_pct": round(pct_rank(mean_ez, baselines["ez"]), 0) if mean_ez is not None else None,
        "by_score": {
            str(sc): {"n": len(vs), "mean_ez": round(float(np.mean(vs)), 2)}
            for sc, vs in sorted(by_score.items())
        },
        "hi_lo_contrast": contrast,
        "low_reliability_ids": [it.item_id for it in e2_its if it.low_reliability],
    }
    payload["dci_sp"] = {
        "dci_primary": dict(Counter(it.dci_primary for it in subset if it.dci_primary).most_common(5)),
        "sp_primary": dict(Counter(it.sp_primary for it in subset if it.sp_primary).most_common(5)),
    }

    # E1 x E2
    e1_masks = dict(Counter(it.e1_short for it in subset).most_common())
    true_cnts = dict(sorted(Counter(it.true_count for it in subset if it.true_count is not None).items()))
    flips = Counter(
        f"{POS_KO.get(it.max_dist_pos, '?')}-{'FA' if it.max_dist_dir == 'false_accept' else 'FR'}"
        for it in e2_its
        if it.max_dist_hamming == 1 and it.max_dist_pos
    )
    concs = [it.concentration for it in e2_its if it.concentration is not None]
    payload["e1_e2"] = {
        "masks": e1_masks,
        "true_counts": true_cnts,
        "mean_concentration": round(float(np.mean(concs)), 2) if concs else None,
        "dist1_killers": dict(flips.most_common(4)),
    }

    # Proposal 2 Extensions: H4 Residual + Cross-Subset BC Transfer
    if e2_its:
        res_vals = [it.error_z - float(np.dot(w_h4, feat_fn(it))) for it in e2_its]
        mean_res = float(np.mean(res_vals))
        if mean_res >= RESIDUAL_HIGH_TH:
            res_msg = "개념·오개념 자체가 외형 이상으로 난도를 끌어올림(과도한 계산·복잡도 자제)"
        elif mean_res <= RESIDUAL_LOW_TH:
            res_msg = "외형(표·그래프·홉수) 대비 실제 체감 난도가 낮음(은닉·함정 진술 강화 필요)"
        else:
            res_msg = "구조(B+C+E1+D)와 실제 난도가 정직하게 비례"
        payload["h4_residual"] = {"mean": round(mean_res, 2), "interpretation": res_msg}
    else:
        payload["h4_residual"] = None

    payload["bc_transfer_hints"] = (
        [] if args.no_transfer or n == 0 else find_cross_subset_bc_donors(subset, all_items, top_k=TRANSFER_K)
    )

    # Standard spec auto-branching
    req_stds = _flatten_csv(args.std)
    payload["std_distribution"] = dict(Counter(it.primary_standard for it in subset).most_common(8))
    if not args.no_std_spec and 1 <= len(req_stds) <= AUTO_STD_SPEC_MAX:
        payload["standard_specs"] = [
            _format_standard_dict(stds_map[s]) for s in req_stds if s in stds_map
        ]
    else:
        payload["standard_specs"] = []

    # Compact 1-line item table (ALL matched items so LLM never misses anything)
    payload["items_table"] = [
        {
            "item_id": it.item_id,
            "std": it.primary_standard,
            "q": it.q_num,
            "score": it.score,
            "err": round(it.error_rate, 1) if it.error_rate is not None else None,
            "ez": round(it.error_z, 2) if it.error_z is not None else None,
            "vt": f"{it.v_group}×{it.t_tier}",
            "pat": PAT_SHORT.get(it.pat_6way, it.pat_6way),
            "e1": it.e1_short,
            "tk": it.true_count,
            "stem_preview": str(it.question_json.get("stem") or "").replace("\n", " "),
        }
        for it in sorted(subset, key=lambda x: (x.error_z is None, -(x.error_z or 0.0), x.item_id))
    ]
    return payload


def _format_standard_dict(st: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": st["id"],
        "subject": st["subject"],
        "domain": st["domain"],
        "standard_text": st["standard_text"],
        "explanation": st["explanation"],
        "inquiry_activities": _jloads(st.get("inquiry_activities_json"), []),
        "core_indicators": _jloads(st.get("core_indicators_json"), {}),
        "generation_scope": _jloads(st.get("generation_scope_json"), {}),
        "ring_concepts": _jloads(st.get("ring_concepts_json"), {}),
        "consensus_semi_verbs": _jloads(st.get("consensus_semi_verbs_json"), {}),
        "audit_guards": _jloads(st.get("audit_guards_json"), {}),
    }


def render_profile_md(p: dict[str, Any], filter_desc: str) -> str:
    lines = [f"# DB 동적 프로파일 (`{filter_desc}`) — N={p['n_items']} (E2={p['n_e2']})"]
    if p["target_score"]:
        lines[0] += f" | 목표={p['target_score']}점"

    if p["n_items"] == 0:
        lines.append("\n> 조건에 일치하는 문항이 없습니다. 필터를 완화해 다시 조회하세요.")
        return "\n".join(lines)

    lines.append("\n## 1. 4-블록 결합 통계 + 동적 확장 (안1 + 안2)")
    ab = p["a_bc_landscape"]
    if ab:
        lines.append(
            f"- **A×BC 지형:** `in_A={ab['in_a']:.2f}`(p{ab['in_a_pct']:.0f}) | "
            f"`in_BC={ab['in_bc']:.2f}`(p{ab['in_bc_pct']:.0f}) | "
            f"`r(A,BC)={ab['r_a_bc']:+.2f}` | `H_V={ab['h_v']:.2f}, H_T={ab['h_t']:.2f}, H_pat={ab['h_pat']:.2f}` "
            f"→ **{ab['regime']}**"
        )
    else:
        lines.append("- **A×BC 지형:** 표본 부족(`N<2`)으로 쌍대 통계 생략")
    ds = p["dci_sp"]
    lines.append(f"- **A·C 언어 태그(DCI/SP):** `DCI={ds['dci_primary']}` | `SP={ds['sp_primary']}`")

    cells_str = ", ".join(
        f"{c['cell']}:{c['n']}({c['mean_ez']:+.2f})" if c["mean_ez"] is not None else f"{c['cell']}:{c['n']}"
        for c in p["bc_cells"]
    )
    lines.append(f"- **B×C 뼈대(V×T, 평균ez):** {cells_str}")
    ws_str = ", ".join(p["bc_white_space"]) if p["bc_white_space"] else "없음"
    lines.append(f"- **B×C 공백(추천 변주):** {ws_str}")
    anc_str = " | ".join(
        f"`{a['item_id']}`({a['role']}" + (f" {a['sim']:.2f})" if a["sim"] is not None else ")")
        for a in p["bc_anchors"]
    )
    lines.append(f"- **BC 스팬 3-앵커(2단계 inspect 추천):** {anc_str}")

    de = p["d_e2"]
    sc_str = ", ".join(f"{sc}점:ez={v['mean_ez']:+.2f}(n={v['n']})" for sc, v in de["by_score"].items()) or "E2 없음"
    ez_head = f"평균 오답률 {de['mean_err_pct']}% (ez={de['mean_ez']:+.2f}, p{de['mean_ez_pct']:.0f})" if de["mean_ez"] is not None else "E2 실측 없음"
    lines.append(f"- **D×E2 난도 현실:** {ez_head} | {sc_str}")
    if de["hi_lo_contrast"]:
        ct = de["hi_lo_contrast"]
        lines.append(
            f"  - 고난도({ct['hi_ez']:+.2f}) vs 저난도({ct['lo_ez']:+.2f}): "
            f"hops {ct['hi_hops']} vs {ct['lo_hops']} | mask {ct['hi_mask']} vs {ct['lo_mask']} | "
            f"표상 {ct['hi_v']} vs {ct['lo_v']}"
        )
    if de["low_reliability_ids"]:
        lines.append(f"  - ⚠️ E2 저신뢰 플래그 문항: {', '.join(f'`{x}`' for x in de['low_reliability_ids'])}")

    ee = p["e1_e2"]
    conc_s = f" | 집중도 {ee['mean_concentration']:.2f}" if ee["mean_concentration"] is not None else ""
    lines.append(
        f"- **E1×E2 선지·킬러진술:** 마스크={ee['masks']} | 참진술수={ee['true_counts']}{conc_s} | dist=1 킬러={ee['dist1_killers']}"
    )

    if p["h4_residual"]:
        hr = p["h4_residual"]
        lines.append(f"- **[확장1] H4 구조기대난도 잔차(실측-기대):** `{hr['mean']:+.2f}` → **{hr['interpretation']}**")
    if p["bc_transfer_hints"]:
        tr_str = " | ".join(
            f"`{d['item_id']}`({d['std']}, {d['vt']}, {d['pat']}, ez={d['error_z']:+.2f})"
            for d in p["bc_transfer_hints"]
        )
        lines.append(f"- **[확장2] 타 영역 BC 공백 이식 힌트:** {tr_str}")

    if not p["standard_specs"] and len(p["std_distribution"]) > 1:
        lines.append(f"- **포함 성취기준 분포(상위):** {p['std_distribution']}")

    # Standard full spec (if 1..3 --std given)
    if p["standard_specs"]:
        lines.append("\n## 2. 성취기준 출제·검수 핵심 스펙 (누락 방지 자동 포함)")
        for st in p["standard_specs"]:
            lines.append(f"\n### `{st['id']}` ({st['subject']} · {st['domain']})")
            lines.append(f"- **성취기준 원문:** {st['standard_text']}")
            lines.append(f"- **해설:** {st['explanation']}")
            if st["inquiry_activities"]:
                lines.append(f"- **`inquiry_activities`:** {json.dumps(st['inquiry_activities'], ensure_ascii=False)}")
            lines.append(f"- **`core_indicators`:** {json.dumps(st['core_indicators'], ensure_ascii=False)}")
            lines.append(f"- **`generation_scope`:** {json.dumps(st['generation_scope'], ensure_ascii=False)}")
            lines.append(f"- **`ring_concepts`:** {json.dumps(st['ring_concepts'], ensure_ascii=False)}")
            lines.append(f"- **`consensus_semi_verbs`:** {json.dumps(st['consensus_semi_verbs'], ensure_ascii=False)}")
            lines.append(f"- **`audit_guards` (검수 필수):** {json.dumps(st['audit_guards'], ensure_ascii=False)}")

    # Compact 1-line table of ALL matched items
    sec_num = 3 if p["standard_specs"] else 2
    lines.append(f"\n## {sec_num}. 매칭 문항 전체 목록 (N={p['n_items']}, `error_z` 내림차순)")
    lines.append("| item_id | 성취기준 | 번호/배점 | 오답률(ez) | V×T | 추론 | E1(참수) | 발문 미리보기 |")
    lines.append("|---|---|---|---:|---|---|---|---|")
    for row in p["items_table"]:
        q_sc = f"Q{row['q']}/{row['score']}" if row["q"] is not None else f"-/{row['score']}"
        er = f"{row['err']}%({row['ez']:+.2f})" if row["err"] is not None else "-"
        e1_s = f"{row['e1']}({row['tk']})" if row["tk"] is not None else row["e1"]
        lines.append(
            f"| `{row['item_id']}` | `{row['std']}` | {q_sc} | {er} | {row['vt']} | {row['pat']} | {e1_s} | {row['stem_preview']} |"
        )
    return "\n".join(lines)


# =============================================================================
# STEP 2: INSPECT (NON-OMITTABLE FULL COLUMN DUMP)
# =============================================================================
def build_inspect_payload(
    item_ids: list[str],
    all_items: list[ItemRecord],
    stds_map: dict[str, dict[str, Any]],
    obs_map: dict[str, list[dict[str, Any]]],
    with_std: bool,
) -> dict[str, Any]:
    by_id = {it.item_id: it for it in all_items}
    found, missing = [], []
    std_seen: set[str] = set()
    std_specs: list[dict[str, Any]] = []

    for iid in item_ids:
        it = by_id.get(iid)
        if not it:
            missing.append(iid)
            continue
        found.append(
            {
                "item_id": it.item_id,
                "meta": {
                    "dataset": it.dataset,
                    "exam_id": it.exam_id,
                    "q_num": it.q_num,
                    "score": it.score,
                    "image_path": it.image_path,
                    "primary_standard": it.primary_standard,
                    "secondary_standards": list(it.secondary_standards),
                    "subject": it.subject,
                    "domain": it.domain,
                },
                "a_semantic": {
                    "dci_primary": it.dci_primary,
                    "dci_secondary": list(it.dci_secondary),
                    "sp_primary": it.sp_primary,
                },
                "bc_structure": {
                    "v_group": it.v_group,
                    "t_tier": it.t_tier,
                    "b_tags": list(it.b_tags),
                    "hops": it.hops,
                    "pat_6way": it.pat_6way,
                    "pat_ko": PAT_SHORT.get(it.pat_6way, it.pat_6way),
                    "hidden_masking": it.hidden_masking,
                    "cross_panel_link": it.cross_panel_link,
                },
                "e1_structure": {
                    "presentation_type": it.presentation_type,
                    "canonical_equiv_class": it.e1_class,
                    "e1_short": it.e1_short,
                    "subset_pattern_mask": it.subset_pattern_mask,
                    "answer_num": it.answer_num,
                    "true_count": it.true_count,
                },
                "e2_metrics": {
                    "raw_error_rate": it.error_rate,
                    "within_exam_error_z": it.error_z,
                    "cond_distractor_concentration": it.concentration,
                    "correct_vs_max_distractor_margin": it.margin,
                    "low_error_reliability_flag": it.low_reliability,
                    "max_distractor_choice": it.max_dist_choice,
                    "max_distractor_pct": it.max_dist_pct,
                    "max_distractor_hamming": it.max_dist_hamming,
                    "max_distractor_flipped_pos": POS_KO.get(it.max_dist_pos) if it.max_dist_pos else None,
                    "max_distractor_flip_dir": it.max_dist_dir,
                    "source_diagnostics": (
                        {
                            "ebsi_error_rate": it.ebsi_error_rate,
                            "ebsi_minus_mega_error_pp": it.ebsi_minus_mega_pp,
                            "ebsi_max_distractor_choice": it.ebsi_max_dist_choice,
                            "max_distractor_agree": it.max_dist_agree,
                        }
                        if it.ebsi_error_rate is not None
                        else None
                    ),
                    "choice_shares": obs_map.get(it.item_id, []),
                },
                "content": {
                    "stem": it.question_json.get("stem"),
                    "stimuli": it.question_json.get("stimuli"),
                    "figure_description": it.question_json.get("figure_description"),
                    "bogi": it.question_json.get("bogi"),
                    "choices": it.question_json.get("choices"),
                    "answer": it.answer_json,
                    "intent": it.intent,
                    "explanation": it.explanation,
                },
            }
        )
        if with_std and it.primary_standard in stds_map and it.primary_standard not in std_seen:
            std_specs.append(_format_standard_dict(stds_map[it.primary_standard]))
            std_seen.add(it.primary_standard)

    return {"items": found, "missing_ids": missing, "standard_specs": std_specs}


def render_inspect_md(data: dict[str, Any]) -> str:
    lines: list[str] = [f"# 문항 풀셋 조회 (`inspect`, N={len(data['items'])})"]
    if data["missing_ids"]:
        lines.append(f"> 누락/미존재 ID: {', '.join(data['missing_ids'])}")

    for obj in data["items"]:
        m, a_sem, bc, e1, e2, c = (
            obj["meta"],
            obj["a_semantic"],
            obj["bc_structure"],
            obj["e1_structure"],
            obj["e2_metrics"],
            obj["content"],
        )
        lines.append(f"\n---\n## `{obj['item_id']}` ({m['exam_id']} · Q{m['q_num']} · {m['score']}점 · `{m['primary_standard']}`)")
        if m["secondary_standards"]:
            lines.append(f"- **부성취기준:** {m['secondary_standards']}")
        if m["image_path"]:
            lines.append(f"- **이미지 경로:** `{m['image_path']}`")
        dci_sec_s = f" (+{','.join(a_sem['dci_secondary'])})" if a_sem["dci_secondary"] else ""
        lines.append(f"- **A·C 언어 태그:** `DCI={a_sem['dci_primary']}{dci_sec_s}` | `SP={a_sem['sp_primary']}`")
        lines.append(
            f"- **BC 구조:** `{bc['v_group']} × {bc['t_tier']}` | `pat={bc['pat_ko']}` | `hops={bc['hops']}` | "
            f"`mask={bc['hidden_masking']}` | `cross={bc['cross_panel_link']}` | `b_tags={bc['b_tags']}`"
        )
        mask_bits = f" (`{e1['subset_pattern_mask']}`)" if e1["subset_pattern_mask"] else ""
        lines.append(
            f"- **E1 선지:** `{e1['presentation_type']}` | `{e1['e1_short']}`{mask_bits} | "
            f"정답번호={e1['answer_num']} | 참진술수={e1['true_count']}"
        )
        if e2["raw_error_rate"] is not None:
            share_parts = []
            for ch in e2["choice_shares"]:
                tag = ""
                if (
                    not ch["is_key"]
                    and ch.get("hamming_dist_to_key") == 1
                    and ch.get("flipped_pos")
                    and (ch.get("share_pct") or 0.0) >= 10.0
                ):
                    fdir = "FA" if ch.get("flip_dir") == "false_accept" else "FR"
                    tag = f"({POS_KO.get(ch['flipped_pos'], '?')}-{fdir})"
                share_parts.append(f"{'★' if ch['is_key'] else ''}{ch['choice_num']}번:{ch['share_pct']:.1f}%{tag}")
            shares = " / ".join(share_parts)
            flip_info = (
                f", {e2['max_distractor_flipped_pos']}-{e2['max_distractor_flip_dir']}"
                if e2["max_distractor_flipped_pos"]
                else ""
            )
            conc_s = f"{e2['cond_distractor_concentration']:.2f}" if e2["cond_distractor_concentration"] is not None else "-"
            margin_s = f"{e2['correct_vs_max_distractor_margin']:+.1f}%p" if e2["correct_vs_max_distractor_margin"] is not None else "-"
            rel_warn = " | ⚠️ 저신뢰(low_reliability)" if e2["low_error_reliability_flag"] else ""
            lines.append(
                f"- **E2 실측:** 오답률 `{e2['raw_error_rate']:.1f}%` (`ez={e2['within_exam_error_z']:+.2f}`) | "
                f"집중도 `{conc_s}` · 정답격차 `{margin_s}` | "
                f"1위오답 `{e2['max_distractor_choice']}번({e2['max_distractor_pct']}%, dist={e2['max_distractor_hamming']}{flip_info})`{rel_warn}"
            )
            if shares:
                lines.append(f"  - 선지별 선택률: {shares}")
            sd = e2.get("source_diagnostics")
            if sd and (sd["max_distractor_agree"] == 0 or abs(sd["ebsi_minus_mega_error_pp"]) >= 10.0):
                agree_txt = f"1위오답 불일치(EBSi={sd['ebsi_max_distractor_choice']}번)" if sd["max_distractor_agree"] == 0 else "1위오답 일치"
                lines.append(
                    f"  - ⚠️ **출처 편차 주의(EBSi vs Mega):** EBSi 오답률 `{sd['ebsi_error_rate']:.1f}%` "
                    f"(차이 `{sd['ebsi_minus_mega_error_pp']:+.1f}%p`, {agree_txt})"
                )
        else:
            lines.append("- **E2 실측:** 없음(시안/예시 등)")

        lines.append(f"\n**발문:** {c['stem']}")
        if c["stimuli"]:
            lines.append(f"\n**제시문/자료:**\n{json.dumps(c['stimuli'], ensure_ascii=False)}")
        if c["figure_description"]:
            lines.append(f"\n**그림/표 설명:** {c['figure_description']}")
        if c["bogi"]:
            lines.append(f"\n**보기:** {json.dumps(c['bogi'], ensure_ascii=False)}")
        if c["choices"]:
            lines.append(f"\n**선지:** {json.dumps(c['choices'], ensure_ascii=False)}")
        lines.append(f"\n**정답:** `{c['answer']}`")
        if c["intent"]:
            lines.append(f"**출제의도:** {c['intent']}")
        if c["explanation"]:
            lines.append(f"**해설:** {c['explanation']}")

    if data["standard_specs"]:
        lines.append("\n---\n## 첨부 성취기준 스펙 (`--with-std`)")
        for st in data["standard_specs"]:
            lines.append(f"\n### `{st['id']}` ({st['subject']} · {st['domain']})")
            lines.append(f"- **원문:** {st['standard_text']}")
            if st["inquiry_activities"]:
                lines.append(f"- **`inquiry_activities`:** {json.dumps(st['inquiry_activities'], ensure_ascii=False)}")
            lines.append(f"- **`core_indicators`:** {json.dumps(st['core_indicators'], ensure_ascii=False)}")
            lines.append(f"- **`generation_scope`:** {json.dumps(st['generation_scope'], ensure_ascii=False)}")
            lines.append(f"- **`audit_guards`:** {json.dumps(st['audit_guards'], ensure_ascii=False)}")
    return "\n".join(lines)


# =============================================================================
# CLI ENTRYPOINT
# =============================================================================
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Standalone 2-Step DB Profiler & Inspector (unified_v4_287.db)")
    p.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Read-only SQLite DB path")
    sub = p.add_subparsers(dest="cmd", required=True)

    # Step 1: profile
    sp = sub.add_parser("profile", help="Step 1: Dynamic 4-block statistical profile + standard spec + item table")
    sp.add_argument("--std", nargs="+", help="성취기준 ID (복수/CSV 가능)")
    sp.add_argument("--primary-only", action="store_true", help="주성취기준만 일치")
    sp.add_argument("--subject", nargs="+", help="과목 (통합과학1, 통합과학2)")
    sp.add_argument("--domain", nargs="+", help="대단원 부분일치 (예: 시스템, 에너지)")
    sp.add_argument("--dataset", nargs="+", help="데이터셋 부분일치 (예: kice, mock)")
    sp.add_argument("--exam-id", nargs="+", help="시험 회차 ID 부분일치 (예: 2026_09, 2025_06_고1)")
    sp.add_argument("--dci", nargs="+", help="DCI 개념 클러스터 (예: DCI_13, DCI_05)")
    sp.add_argument("--sp", nargs="+", help="SP 과학적 실천 태그 (예: SP_04, SP_05)")
    sp.add_argument("--score", nargs="+", help="배점 (1.5, 2.0, 2.5)")
    sp.add_argument("--q-range", help="문항번호 범위 (예: 16-25)")
    sp.add_argument("--b-tag", nargs="+", help="Block B 태그 AND 필터 (예: b_graph b_table)")
    sp.add_argument("--v-group", nargs="+", help="표상 그룹 (V1, V2, V3, V4)")
    sp.add_argument("--pat", nargs="+", help="Block C 추론유형 (예: quant_calc, 대상매칭)")
    sp.add_argument("--hops", type=int, help="정확한 추론 단계 (1, 2, 3)")
    sp.add_argument("--min-hops", type=int, help="최소 추론 단계")
    sp.add_argument("--min-mask", type=float, help="최소 은닉도 (0.0, 0.5, 1.0)")
    sp.add_argument("--max-mask", type=float, help="최대 은닉도")
    sp.add_argument("--e1", nargs="+", help="E1 생략유형 (C2, C4, C5, C6)")
    sp.add_argument("--min-ez", type=float, help="최소 within_exam_error_z")
    sp.add_argument("--max-ez", type=float, help="최대 within_exam_error_z")
    sp.add_argument("--search", help="발문·보기·해설 키워드 검색")
    sp.add_argument("--target-score", type=float, help="목표 배점 표기 (예: 2.5)")
    sp.add_argument("--no-transfer", action="store_true", help="타 영역 BC 공백 이식 힌트 생략")
    sp.add_argument("--no-std-spec", action="store_true", help="성취기준 풀 스펙 자동 출력 생략")
    sp.add_argument("--format", choices=("md", "json"), default="md")

    # Step 2: inspect
    si = sub.add_parser("inspect", help="Step 2: Non-omittable full column dump for chosen item IDs")
    si.add_argument("--items", nargs="+", required=True, help="조회할 item_id 목록 (공백/CSV 가능)")
    si.add_argument("--with-std", action="store_true", help="각 문항의 주성취기준 핵심 스펙 동봉")
    si.add_argument("--format", choices=("md", "json"), default="md")
    return p


def describe_filters(args: argparse.Namespace) -> str:
    parts = []
    for k in ("std", "subject", "domain", "dataset", "exam_id", "dci", "sp", "score", "q_range", "b_tag", "v_group", "pat", "hops", "min_hops", "min_mask", "max_mask", "e1", "min_ez", "max_ez", "search"):
        v = getattr(args, k, None)
        if v is not None:
            parts.append(f"{k}={','.join(v) if isinstance(v, list) else v}")
    return " & ".join(parts) if parts else "ALL(287)"


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    all_items, stds_map, obs_map = load_db(args.db)

    if args.cmd == "profile":
        subset = filter_items(all_items, args)
        payload = build_profile_payload(subset, all_items, stds_map, args)
        if args.format == "json":
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(render_profile_md(payload, describe_filters(args)))
    elif args.cmd == "inspect":
        ids = _flatten_csv(args.items)
        payload = build_inspect_payload(ids, all_items, stds_map, obs_map, args.with_std)
        if args.format == "json":
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(render_inspect_md(payload))


if __name__ == "__main__":
    main()
