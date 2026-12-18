#!/usr/bin/env python3
"""Deterministic 2nd-order empirical statistics & AI playground guide builder.

Reads `vector_toolkit/data/unified_v4_287.db` (strictly Read-Only) and
`vector_toolkit/data/slot_clusters_v1.json`, computes Tier 1 + Tier 2
empirical statistics across Block A/B/C, Slot D, E1 (choice structure), and
E2 (empirical response & distractor dynamics), and emits:
  - vector_toolkit/data/empirical_stats_v1.json
  - vector_toolkit/guide.md

Zero LLM calls, zero DB writes, zero search-engine modifications.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from scipy.stats import spearmanr
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.preprocessing import OneHotEncoder, StandardScaler

TOOLKIT_DIR = Path(__file__).resolve().parent
DATA_DIR = TOOLKIT_DIR / "data"
DEFAULT_DB_PATH = DATA_DIR / "unified_v4_287.db"
DEFAULT_SLOTS_PATH = DATA_DIR / "slot_clusters_v1.json"
DEFAULT_JSON_OUT = DATA_DIR / "empirical_stats_v1.json"
DEFAULT_ABC_JSON = DATA_DIR / "vector_abc_stats_v1.json"
DEFAULT_GUIDE_OUT = TOOLKIT_DIR / "guide.md"

SCHEMA_VERSION = "empirical_guide_v1.0"

CANONICAL_EQUIV_ORDER: tuple[str, ...] = (
    "C1_omit_2_singletons",
    "C2_omit_2_pairs",
    "C3_omit_single_and_containing_pair",
    "C4_omit_single_and_disjoint_pair",
    "C5_omit_single_and_triple",
    "C6_omit_pair_and_triple",
)

CANONICAL_EQUIV_CLASS_MEAN_STMTS: dict[str, float] = {
    "C1_omit_2_singletons": 2.0,
    "C2_omit_2_pairs": 1.6,
    "C3_omit_single_and_containing_pair": 1.8,
    "C4_omit_single_and_disjoint_pair": 1.8,
    "C5_omit_single_and_triple": 1.6,
    "C6_omit_pair_and_triple": 1.4,
}

CANONICAL_EQUIV_KO: dict[str, str] = {
    "C1_omit_2_singletons": "**C1** 단독2 제외 (예: `ㄴ,ㄷ` 제외 → ①ㄱ ②ㄱㄴ ③ㄱㄷ ④ㄴㄷ ⑤ㄱㄴㄷ)",
    "C2_omit_2_pairs": "**C2** 2조합2 제외 (예: `ㄱㄷ,ㄴㄷ` 제외 → ①ㄱ ②ㄴ ③ㄷ ④ㄱㄴ ⑤ㄱㄴㄷ)",
    "C3_omit_single_and_containing_pair": "**C3** 단독1+포함2조합 제외 (예: `ㄷ,ㄴㄷ` 제외 → ①ㄱ ②ㄴ ③ㄱㄴ ④ㄱㄷ ⑤ㄱㄴㄷ)",
    "C4_omit_single_and_disjoint_pair": "**C4** 단독1+비포함2조합 제외 (예: `ㄷ,ㄱㄴ` 제외 → ①ㄱ ②ㄴ ③ㄱㄷ ④ㄴㄷ ⑤ㄱㄴㄷ)",
    "C5_omit_single_and_triple": "**C5** 단독1+ㄱㄴㄷ 제외 (예: `ㄷ,ㄱㄴㄷ` 제외 → ①ㄱ ②ㄴ ③ㄱㄴ ④ㄱㄷ ⑤ㄴㄷ)",
    "C6_omit_pair_and_triple": "**C6** 2조합1+ㄱㄴㄷ 제외 (예: `ㄴㄷ,ㄱㄴㄷ` 제외 → ①ㄱ ②ㄴ ③ㄷ ④ㄱㄴ ⑤ㄱㄷ)",
}

COGNITIVE_TIER_KO: dict[str, str] = {
    "T1_Direct": "`T1` 직접 (1hop)",
    "T2_Inference_Plain": "`T2` 추론 (2hop, 비은닉)",
    "T3_Inference_Masked": "`T3` 은닉 (2hop+은닉)",
    "T4_Deep_MultiHop": "`T4` 심층 (3hop+)",
}

VISUAL_GROUP_KO: dict[str, str] = {
    "V1_Graph_Data": "`V1` 그래프",
    "V2_Table_Matrix": "`V2` 표",
    "V3_Model_Process_Exp": "`V3` 모형·과정·실험",
    "V4_Text_Photo_Only": "`V4` 글·사진",
}

PAT_6WAY_KO: dict[str, str] = {
    "c_pat_direct_concept": "직접 개념",
    "c_pat_entity_matching": "대상 매칭",
    "c_pat_causal_mech": "인과·메커니즘",
    "c_pat_quant_calc": "정량 계산",
    "c_pat_data_trend": "자료 경향",
    "c_pat_inquiry_design": "탐구 설계",
}

FEATURE_SET_KO: dict[str, str] = {
    "H1_Struct_C": "`H1` C(추론)",
    "H2_Domain+C": "`H2` 단원+C",
    "H3_Domain+B+C": "`H3` 단원+B+C",
    "H4_Domain+B+C+E1": "`H4` 단원+B+C+E1",
    "S0_Slot_Only": "`S0` 슬롯(D)",
    "S3_Struct_C+Slot": "`S3` C+슬롯",
    "S2_H4+Slot": "`S2` H4+슬롯",
}

FEATURE_NAME_KO: dict[str, str] = {
    "score": "배점",
    "q_num": "문항번호",
    "hops": "추론단계(hops)",
    "hidden_masking": "은닉도",
    "cross_panel_link": "다중패널 연계",
    "b_tag_count": "자료태그 수",
    "has_multi_panel": "다중패널",
    "is_gnd": "ㄱㄴㄷ형",
    "is_combo_applicable": "조합형",
    "mean_statements_per_choice": "선지당 진술수",
    "key_cardinality": "정답 진술수",
    "b_model_spatial": "공간·입자모형",
    "b_photo_illust": "사진·삽화",
    "b_text_narrative": "줄글·대화문",
    "b_graph": "그래프",
    "b_table": "표",
    "b_exp_setup": "실험장치",
    "b_process_schema": "과정도",
    "b_multi_panel": "복합패널",
    "pat6=c_pat_data_trend": "자료 경향",
    "pat6=c_pat_direct_concept": "직접 개념",
    "pat6=c_pat_quant_calc": "정량 계산",
    "pat6=c_pat_entity_matching": "대상 매칭",
}

COGNITIVE_TIER_ORDER: tuple[str, ...] = (
    "T1_Direct",
    "T2_Inference_Plain",
    "T3_Inference_Masked",
    "T4_Deep_MultiHop",
)

VISUAL_GROUP_ORDER: tuple[str, ...] = (
    "V1_Graph_Data",
    "V2_Table_Matrix",
    "V3_Model_Process_Exp",
    "V4_Text_Photo_Only",
)

PAT_6WAY_ORDER: tuple[str, ...] = (
    "c_pat_direct_concept",
    "c_pat_entity_matching",
    "c_pat_causal_mech",
    "c_pat_quant_calc",
    "c_pat_data_trend",
    "c_pat_inquiry_design",
)

PRES_ORDER: tuple[str, ...] = ("gnd_combo", "student_abc_combo", "other")

POS_LABELS: dict[int, str] = {1: "ㄱ/A", 2: "ㄴ/B", 3: "ㄷ/C"}

Q_BANDS: tuple[tuple[str, int, int], ...] = (
    ("Q01-05", 1, 5),
    ("Q06-10", 6, 10),
    ("Q11-15", 11, 15),
    ("Q16-20", 16, 20),
    ("Q21-25", 21, 25),
)

DISC_SHORT: tuple[str, ...] = ("물", "화", "생", "지", "2-03")

OBSERVED_5_EXAMS: tuple[tuple[str, str], ...] = (
    ("2026_03_고2_학평(서울)", "26.03 고2(서울)"),
    ("2026_06_고2_학평(부산)", "26.06 고2(부산)"),
    ("2026_09_고2_학평(인천)", "26.09 고2(인천)"),
    ("2026_10_고2_학평(경기)", "26.10 고2(경기)"),
    ("2028학년도_수능_예시문항_평가원", "2028 평가원 예시 (KICE)"),
)

STANDARD_MATRIX_3_EXAMS: tuple[tuple[str, str], ...] = (
    ("2026_10_고2_학평(경기)", "26.10 고2(경기)"),
    ("2026_03_고2_학평(서울)", "26.03 고2(서울)"),
    ("2028학년도_수능_예시문항_평가원", "2028 평가원 예시 (KICE)"),
)


# ---------------------------------------------------------------------------
# Restored Deterministic Classifiers & Metrics (from Dec 16-17 commits)
# ---------------------------------------------------------------------------
def classify_partition(dataset: str, exam_id: str) -> str:
    if dataset == "kice2028_37":
        return "kice_draft" if exam_id == "kice-2028-draft" else "kice_sample"
    if "고2" in exam_id:
        return "official_mock_g2"
    return "official_mock_g1"


def classify_cognitive_tier(hops: int, hidden_masking: float) -> str:
    """Restored from Archive/vector_toolkit_pipeline_20261217/build_hybrid_v2_layer.py."""
    if hops <= 1:
        return "T1_Direct"
    if hops >= 3:
        return "T4_Deep_MultiHop"
    return "T3_Inference_Masked" if hidden_masking > 0.0 else "T2_Inference_Plain"


def classify_visual_group(b_tags: Sequence[str]) -> tuple[str, int, int]:
    """Restored from Archive/vector_toolkit_pipeline_20261217/build_hybrid_v2_layer.py."""
    tag_set = set(b_tags)
    has_mp = 1 if "b_multi_panel" in tag_set else 0
    if "b_graph" in tag_set:
        vg = "V1_Graph_Data"
    elif "b_table" in tag_set:
        vg = "V2_Table_Matrix"
    elif tag_set & {"b_model_spatial", "b_process_schema", "b_exp_setup"}:
        vg = "V3_Model_Process_Exp"
    else:
        vg = "V4_Text_Photo_Only"
    return vg, has_mp, len(tag_set)


def gini_coeff(counts: Sequence[float]) -> float:
    """Restored from vector_toolkit/slot_eval/run_moo_slot.py."""
    arr = np.asarray(counts, dtype=float)
    total = float(np.sum(arr))
    if arr.size == 0 or total <= 0.0:
        return 0.0
    s = np.sort(arr)
    n = arr.size
    idx = np.arange(1, n + 1, dtype=float)
    return float((2.0 * np.sum(idx * s) / (n * total)) - (n + 1.0) / n)


def sim_block_e1(e1_a: dict[str, Any], e1_b: dict[str, Any]) -> float | None:
    """Restored permutation-invariant E1 choice-structure similarity (commit de83ce6)."""
    p_a = e1_a.get("presentation_type")
    p_b = e1_b.get("presentation_type")
    c_a = e1_a.get("is_combo_applicable")
    c_b = e1_b.get("is_combo_applicable")
    if c_a is None and p_a is not None:
        c_a = 0 if p_a == "other" else 1
    if c_b is None and p_b is not None:
        c_b = 0 if p_b == "other" else 1
    if c_a is None or c_b is None:
        return None
    if int(c_a) != int(c_b):
        return 0.0
    if int(c_a) == 0:
        if p_a is None or p_b is None:
            return 1.0
        return 1.0 if p_a == p_b else 0.5

    canon_a = e1_a.get("canonical_equiv_class")
    canon_b = e1_b.get("canonical_equiv_class")
    m1 = e1_a.get("mean_statements_per_choice")
    m2 = e1_b.get("mean_statements_per_choice")
    if m1 is None and canon_a in CANONICAL_EQUIV_CLASS_MEAN_STMTS:
        m1 = CANONICAL_EQUIV_CLASS_MEAN_STMTS[canon_a]
    if m2 is None and canon_b in CANONICAL_EQUIV_CLASS_MEAN_STMTS:
        m2 = CANONICAL_EQUIV_CLASS_MEAN_STMTS[canon_b]

    w_sum = 0.0
    total = 0.0
    if p_a is not None and p_b is not None:
        total += 0.40 * (1.0 if p_a == p_b else 0.0)
        w_sum += 0.40
    if canon_a is not None and canon_b is not None:
        total += 0.35 * (1.0 if canon_a == canon_b else 0.0)
        w_sum += 0.35
    if m1 is not None and m2 is not None:
        total += 0.25 * max(0.0, 1.0 - abs(float(m1) - float(m2)) / 0.6)
        w_sum += 0.25
    return (total / w_sum) if w_sum > 0.0 else None


def _mean_or_none(vals: Sequence[float | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
    return round(float(np.mean(clean)), 4) if clean else None


def _median_or_none(vals: Sequence[float | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
    return round(float(np.median(clean)), 4) if clean else None


def _sd_or_none(vals: Sequence[float | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
    return round(float(np.std(clean, ddof=0)), 4) if clean else None


def _pct(num: int, den: int) -> float:
    return round(100.0 * num / den, 2) if den > 0 else 0.0


def summarize_e2_group(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    e2_rows = [r for r in rows if r["raw_error_rate"] is not None]
    rel_rows = [r for r in e2_rows if r["low_error_reliability_flag"] == 0]
    gnd_cnt = sum(1 for r in rows if r["presentation_type"] == "gnd_combo")
    sabc_cnt = sum(1 for r in rows if r["presentation_type"] == "student_abc_combo")
    return {
        "n_total": len(rows),
        "n_e2": len(e2_rows),
        "n_e2_reliable": len(rel_rows),
        "gnd_pct": _pct(gnd_cnt, len(rows)),
        "student_abc_pct": _pct(sabc_cnt, len(rows)),
        "mean_error_rate": _mean_or_none([r["raw_error_rate"] for r in e2_rows]),
        "median_error_rate": _median_or_none([r["raw_error_rate"] for r in e2_rows]),
        "mean_error_z": _mean_or_none([r["within_exam_error_z"] for r in e2_rows]),
        "mean_cond_concentration": _mean_or_none(
            [r["cond_distractor_concentration"] for r in rel_rows]
        ),
        "mean_cond_entropy": _mean_or_none([r["cond_distractor_entropy"] for r in rel_rows]),
        "mean_margin": _mean_or_none([r["correct_vs_max_distractor_margin"] for r in e2_rows]),
    }


def _open_db_ro(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# Data Loading
# ---------------------------------------------------------------------------
def load_corpus(db_path: Path, slots_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    slot_data = json.loads(slots_path.read_text(encoding="utf-8"))
    slot_items: dict[str, dict[str, Any]] = slot_data.get("items", {})

    conn = _open_db_ro(db_path)
    try:
        rows_raw = conn.execute(
            """
            SELECT
                q.id AS item_id, q.dataset, q.exam_id, q.q_num, q.score,
                fv.primary_standard, fv.domain_num,
                COALESCE(st.domain, '') AS domain,
                fv.block_a_json, fv.block_b_json, fv.block_c_json,
                fv.hops, fv.pat_6way, fv.b_tags_json,
                fv.cross_panel_link, fv.hidden_masking,
                e1.presentation_type, e1.is_gnd, e1.is_student_abc, e1.is_other,
                e1.is_combo_applicable, e1.subset_pattern_mask,
                e1.canonical_equiv_class, e1.mean_statements_per_choice,
                e1.answer_num, e1.key_subset_bitmask,
                e2.raw_error_rate, e2.sum_distractor_pct, e2.within_exam_error_z,
                e2.cond_distractor_concentration, e2.cond_distractor_entropy,
                e2.correct_vs_max_distractor_margin,
                e2.max_distractor_choice, e2.max_distractor_pct,
                e2.max_distractor_hamming, e2.max_distractor_flipped_pos,
                e2.max_distractor_flip_dir, e2.low_error_reliability_flag
            FROM questions q
            JOIN fair_vectors fv ON q.id = fv.id
            LEFT JOIN standards st ON fv.primary_standard = st.id
            JOIN e1_choice_structure e1 ON q.id = e1.item_id
            LEFT JOIN e2_item_metrics e2 ON q.id = e2.item_id AND e2.source = 'megastudy'
            ORDER BY q.id
            """
        ).fetchall()

        obs_raw = conn.execute(
            """
            SELECT
                o.item_id, o.exam_id, o.source, o.choice_num, o.subset_bitmask,
                o.is_key, o.share_pct, o.hamming_dist_to_key, o.flipped_pos, o.flip_dir,
                e1.presentation_type, e1.canonical_equiv_class,
                e2.sum_distractor_pct, e2.low_error_reliability_flag
            FROM e2_choice_observations o
            JOIN e1_choice_structure e1 ON o.item_id = e1.item_id
            LEFT JOIN e2_item_metrics e2 ON o.item_id = e2.item_id AND e2.source = 'megastudy'
            ORDER BY o.item_id, o.source, o.choice_num
            """
        ).fetchall()

        diag_raw = conn.execute(
            """
            SELECT * FROM e2_source_diagnostics ORDER BY exam_id, ebsi_rank
            """
        ).fetchall()
    finally:
        conn.close()

    items: list[dict[str, Any]] = []
    for r in rows_raw:
        d = dict(r)
        iid = d["item_id"]
        b_tags = json.loads(d["b_tags_json"]) if d["b_tags_json"] else []
        vg, has_mp, b_cnt = classify_visual_group(b_tags)
        d["b_tags"] = b_tags
        d["visual_group"] = vg
        d["has_multi_panel"] = has_mp
        d["b_tag_count"] = b_cnt
        d["cognitive_tier"] = classify_cognitive_tier(int(d["hops"]), float(d["hidden_masking"]))
        d["partition"] = classify_partition(d["dataset"], d["exam_id"])
        d["block_b_vec"] = np.array(json.loads(d["block_b_json"]), dtype=float)
        d["block_c_vec"] = np.array(json.loads(d["block_c_json"]), dtype=float)
        ba_disc = json.loads(d["block_a_json"])[815:820]
        d["active_disciplines"] = tuple(
            DISC_SHORT[i] for i, v in enumerate(ba_disc) if float(v) > 1e-6
        )
        k_mask = d["key_subset_bitmask"]
        d["key_cardinality"] = bin(int(k_mask)).count("1") if k_mask is not None else None

        sl = slot_items.get(iid)
        if sl and sl.get("slot_source") == "observed":
            d["slot_id"] = sl["slot_id"]
            d["slot_source"] = "observed"
            d["page_num"] = int(sl["page"])
        elif sl:
            d["slot_id"] = sl["slot_id"]
            d["slot_source"] = "projected"
            d["page_num"] = None
        else:
            d["slot_id"] = None
            d["slot_source"] = "none"
            d["page_num"] = None

        items.append(d)

    return items, [dict(r) for r in obs_raw], [dict(r) for r in diag_raw], slot_data


# ---------------------------------------------------------------------------
# Tier 2 #7: Leak-Free Nested LOEO Ridge & Spearman Benchmark
# ---------------------------------------------------------------------------
def _build_feature_matrix(
    rows: list[dict[str, Any]],
    feature_set: str,
    fit_state: dict[str, Any] | None = None,
) -> tuple[np.ndarray, list[str], dict[str, Any]]:
    is_fit = fit_state is None
    state = {} if is_fit else fit_state
    parts: list[np.ndarray] = []
    names: list[str] = []

    def encode_cat(key: str, vals: Sequence[Any]) -> None:
        arr = np.array([[str(v) if v is not None else "MISSING"] for v in vals])
        if is_fit:
            enc = OneHotEncoder(sparse_output=False, handle_unknown="ignore")
            mat = enc.fit_transform(arr)
            state[f"cat_{key}"] = enc
        else:
            enc = state[f"cat_{key}"]
            mat = enc.transform(arr)
        parts.append(mat)
        for cat in enc.categories_[0]:
            names.append(f"{key}={cat}")

    def scale_num(key: str, col_names: list[str], mat_in: np.ndarray) -> None:
        arr = np.asarray(mat_in, dtype=float)
        if arr.ndim == 1:
            arr = arr.reshape(-1, 1)
        if is_fit:
            sc = StandardScaler()
            mat = sc.fit_transform(arr)
            state[f"num_{key}"] = sc
        else:
            mat = state[f"num_{key}"].transform(arr)
        parts.append(mat)
        names.extend(col_names)

    def add_domain() -> None:
        encode_cat("domain", [r["domain_num"] for r in rows])

    def add_block_b() -> None:
        b_cols = [
            "b_table",
            "b_graph",
            "b_exp_setup",
            "b_model_spatial",
            "b_process_schema",
            "b_photo_illust",
            "b_text_narrative",
            "b_multi_panel",
        ]
        b_mat = np.vstack([r["block_b_vec"] for r in rows])
        scale_num("block_b", b_cols, b_mat)

    def add_struct_c() -> None:
        # Deduplicated Block C (c_hops_1 duplicate omitted)
        encode_cat("pat6", [r["pat_6way"] for r in rows])
        num_c = np.array(
            [
                [float(r["hops"]), float(r["hidden_masking"]), float(r["cross_panel_link"])]
                for r in rows
            ]
        )
        scale_num("num_c", ["hops", "hidden_masking", "cross_panel_link"], num_c)

    def add_e1() -> None:
        encode_cat("e1_pres", [r["presentation_type"] for r in rows])
        encode_cat("e1_canon", [r["canonical_equiv_class"] for r in rows])
        m_stmt = np.array(
            [
                [
                    float(r["is_combo_applicable"]),
                    float(r["mean_statements_per_choice"])
                    if r["mean_statements_per_choice"] is not None
                    else 0.0,
                ]
                for r in rows
            ]
        )
        scale_num("e1_num", ["is_combo_applicable", "mean_statements_per_choice"], m_stmt)

    def add_slot() -> None:
        slot_mat = np.array([[float(r["q_num"]) / 25.0, float(r["score"])] for r in rows])
        scale_num("slot", ["q_num", "score"], slot_mat)

    if feature_set == "H1_Struct_C":
        add_struct_c()
    elif feature_set == "H2_Domain+C":
        add_domain()
        add_struct_c()
    elif feature_set == "H3_Domain+B+C":
        add_domain()
        add_block_b()
        add_struct_c()
    elif feature_set == "H4_Domain+B+C+E1":
        add_domain()
        add_block_b()
        add_struct_c()
        add_e1()
    elif feature_set == "S0_Slot_Only":
        add_slot()
    elif feature_set == "S2_H4+Slot":
        add_domain()
        add_block_b()
        add_struct_c()
        add_e1()
        add_slot()
    elif feature_set == "S3_Struct_C+Slot":
        add_struct_c()
        add_slot()
    else:
        raise ValueError(f"Unknown feature_set: {feature_set}")

    return np.hstack(parts), names, state


def _fit_predict_nested_ridge(
    train_rows: list[dict[str, Any]],
    train_y: np.ndarray,
    test_rows: list[dict[str, Any]],
    feature_set: str,
) -> tuple[np.ndarray, float]:
    alphas = (0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0)
    train_exams = sorted({r["exam_id"] for r in train_rows})
    best_alpha = 10.0
    best_mse = float("inf")

    if len(train_exams) >= 2:
        inner_folds = []
        for ex in train_exams:
            in_tr = [i for i, r in enumerate(train_rows) if r["exam_id"] != ex]
            in_va = [i for i, r in enumerate(train_rows) if r["exam_id"] == ex]
            X_tr, _, st = _build_feature_matrix([train_rows[i] for i in in_tr], feature_set)
            X_va, _, _ = _build_feature_matrix([train_rows[i] for i in in_va], feature_set, st)
            inner_folds.append((in_tr, in_va, X_tr, X_va))

        for alpha in alphas:
            preds = np.zeros(len(train_rows), dtype=float)
            for in_tr, in_va, X_tr, X_va in inner_folds:
                mdl = Ridge(alpha=alpha)
                mdl.fit(X_tr, train_y[in_tr])
                preds[in_va] = mdl.predict(X_va)
            mse = float(np.mean((train_y - preds) ** 2))
            if mse < best_mse:
                best_mse = mse
                best_alpha = alpha

    X_full, _, st_full = _build_feature_matrix(train_rows, feature_set)
    X_te, _, _ = _build_feature_matrix(test_rows, feature_set, st_full)
    mdl = Ridge(alpha=best_alpha)
    mdl.fit(X_full, train_y)
    return mdl.predict(X_te), best_alpha


def eval_loeo_ridge(
    rows: list[dict[str, Any]],
    target_col: str,
    feature_sets: Sequence[str],
) -> dict[str, dict[str, Any]]:
    exams = sorted({r["exam_id"] for r in rows})
    y_all = np.array([float(r[target_col]) for r in rows], dtype=float)
    out: dict[str, dict[str, Any]] = {}

    for fs in feature_sets:
        preds = np.zeros(len(rows), dtype=float)
        alphas_used: list[float] = []
        for ex in exams:
            tr_idx = [i for i, r in enumerate(rows) if r["exam_id"] != ex]
            te_idx = [i for i, r in enumerate(rows) if r["exam_id"] == ex]
            p, a = _fit_predict_nested_ridge(
                [rows[i] for i in tr_idx],
                y_all[tr_idx],
                [rows[i] for i in te_idx],
                fs,
            )
            preds[te_idx] = p
            alphas_used.append(a)
        rho, pval = spearmanr(y_all, preds)
        out[fs] = {
            "n": len(rows),
            "r2": round(float(r2_score(y_all, preds)), 4),
            "spearman_rho": round(float(rho), 4) if math.isfinite(float(rho)) else None,
            "spearman_p": round(float(pval), 6) if math.isfinite(float(pval)) else None,
            "mae": round(float(mean_absolute_error(y_all, preds)), 4),
            "median_alpha": round(float(np.median(alphas_used)), 2),
        }
    return out


def compute_top_ridge_drivers(
    rows: list[dict[str, Any]],
    target_col: str,
    feature_set: str,
    alpha: float,
    top_n: int = 8,
) -> dict[str, list[dict[str, Any]]]:
    y = np.array([float(r[target_col]) for r in rows], dtype=float)
    X, names, _ = _build_feature_matrix(rows, feature_set)
    mdl = Ridge(alpha=alpha)
    mdl.fit(X, y)
    pairs = [(names[i], round(float(mdl.coef_[i]), 4)) for i in range(len(names))]
    pos = sorted([p for p in pairs if p[1] > 0], key=lambda kv: -kv[1])[:top_n]
    neg = sorted([p for p in pairs if p[1] < 0], key=lambda kv: kv[1])[:top_n]
    return {
        "positive_drivers": [{"feature": f, "coef": c} for f, c in pos],
        "negative_drivers": [{"feature": f, "coef": c} for f, c in neg],
    }


def compute_univariate_spearman(
    rows: list[dict[str, Any]],
    target_col: str,
) -> list[dict[str, Any]]:
    specs = [
        ("q_num", lambda r: r["q_num"]),
        ("score", lambda r: r["score"]),
        ("hops", lambda r: r["hops"]),
        ("hidden_masking", lambda r: r["hidden_masking"]),
        ("cross_panel_link", lambda r: r["cross_panel_link"]),
        ("b_tag_count", lambda r: r["b_tag_count"]),
        ("has_multi_panel", lambda r: r["has_multi_panel"]),
        ("is_gnd", lambda r: r["is_gnd"]),
        ("mean_statements_per_choice", lambda r: r["mean_statements_per_choice"]),
        ("key_cardinality", lambda r: r["key_cardinality"]),
    ]
    out: list[dict[str, Any]] = []
    for name, fn in specs:
        xs: list[float] = []
        ys: list[float] = []
        for r in rows:
            xv = fn(r)
            yv = r[target_col]
            if xv is not None and yv is not None:
                xs.append(float(xv))
                ys.append(float(yv))
        if len(xs) < 10 or len(set(xs)) < 2:
            continue
        rho, pval = spearmanr(xs, ys)
        out.append(
            {
                "feature": name,
                "n": len(xs),
                "spearman_rho": round(float(rho), 4),
                "p_value": round(float(pval), 6),
            }
        )
    out.sort(key=lambda d: -abs(d["spearman_rho"]))
    return out


# ---------------------------------------------------------------------------
# Main Aggregator
# ---------------------------------------------------------------------------
def build_stats(db_path: Path = DEFAULT_DB_PATH, slots_path: Path = DEFAULT_SLOTS_PATH) -> dict[str, Any]:
    items, obs_rows, diag_rows, slot_data = load_corpus(db_path, slots_path)
    e2_all = [r for r in items if r["raw_error_rate"] is not None]
    e2_rel = [r for r in e2_all if r["low_error_reliability_flag"] == 0]
    e2_g2 = [r for r in e2_all if r["partition"] == "official_mock_g2"]
    e2_g2_rel = [r for r in e2_g2 if r["low_error_reliability_flag"] == 0]

    # Partition counts
    part_counts = Counter(r["partition"] for r in items)

    # ------------------------------------------------------------------
    # Section 1: E1 Choice Structure
    # ------------------------------------------------------------------
    pres_by_part: dict[str, dict[str, Any]] = {}
    for label, sub in [
        ("all_287", items),
        ("kice_37", [r for r in items if r["dataset"] == "kice2028_37"]),
        ("kice_sample_25", [r for r in items if r["partition"] == "kice_sample"]),
        ("official_mock_g2_100", [r for r in items if r["partition"] == "official_mock_g2"]),
        ("official_mock_g1_150", [r for r in items if r["partition"] == "official_mock_g1"]),
    ]:
        cnt = Counter(r["presentation_type"] for r in sub)
        pres_by_part[label] = {
            "n": len(sub),
            **{
                p: {"count": cnt[p], "pct": _pct(cnt[p], len(sub))}
                for p in PRES_ORDER
            },
        }

    # Answer number (1..5) distribution
    ans_overall: dict[str, Any] = {}
    for a in range(1, 6):
        sub = [r for r in items if r["answer_num"] == a]
        ans_overall[str(a)] = {
            "count": len(sub),
            "pct": _pct(len(sub), len(items)),
            "gnd_count": sum(1 for r in sub if r["presentation_type"] == "gnd_combo"),
            **summarize_e2_group(sub),
        }
    ans_gini = round(gini_coeff([ans_overall[str(a)]["count"] for a in range(1, 6)]), 4)

    # Canonical equivalence classes C1~C6
    combo_items = [r for r in items if r["is_combo_applicable"] == 1]
    equiv_stats: dict[str, Any] = {}
    for eq in CANONICAL_EQUIV_ORDER:
        sub = [r for r in combo_items if r["canonical_equiv_class"] == eq]
        sub_kice = [r for r in sub if r["dataset"] == "kice2028_37"]
        equiv_stats[eq] = {
            "label_ko": CANONICAL_EQUIV_KO[eq],
            "mean_statements_per_choice": CANONICAL_EQUIV_CLASS_MEAN_STMTS[eq],
            "count_all": len(sub),
            "pct_of_combo": _pct(len(sub), len(combo_items)),
            "count_kice": len(sub_kice),
            **summarize_e2_group(sub),
        }

    # Top exact 7-bit subset_pattern_mask patterns
    pat_mask_cnt = Counter(r["subset_pattern_mask"] for r in combo_items if r["subset_pattern_mask"])
    top_subset_masks = [
        {
            "mask_7bit": m,
            "count": c,
            "pct_of_combo": _pct(c, len(combo_items)),
            "equiv_class": next(
                r["canonical_equiv_class"] for r in combo_items if r["subset_pattern_mask"] == m
            ),
        }
        for m, c in pat_mask_cnt.most_common(10)
    ]

    # Key cardinality (1, 2, 3 statements true) & statement inclusion rate
    key_card_stats: dict[str, Any] = {}
    for k in (1, 2, 3):
        sub = [r for r in combo_items if r["key_cardinality"] == k]
        key_card_stats[str(k)] = {
            "count": len(sub),
            "pct_of_combo": _pct(len(sub), len(combo_items)),
            **summarize_e2_group(sub),
        }

    stmt_true_in_key: dict[str, Any] = {}
    for pos, lbl in POS_LABELS.items():
        bit = 1 << (pos - 1)
        cnt_t = sum(
            1 for r in combo_items if r["key_subset_bitmask"] is not None and (int(r["key_subset_bitmask"]) & bit)
        )
        stmt_true_in_key[lbl] = {"true_count": cnt_t, "true_pct": _pct(cnt_t, len(combo_items))}

    # Restored sim_block_e1 cohesion summary
    def _mean_pairwise_e1(sub: Sequence[dict[str, Any]]) -> float | None:
        vals: list[float] = []
        n = len(sub)
        for i in range(n):
            for j in range(i + 1, n):
                s = sim_block_e1(sub[i], sub[j])
                if s is not None:
                    vals.append(s)
        return round(float(np.mean(vals)), 4) if vals else None

    e1_cohesion = {
        "all_287_mean_sim_e1": _mean_pairwise_e1(items),
        "combo_only_mean_sim_e1": _mean_pairwise_e1(combo_items),
        "by_cognitive_tier": {
            t: _mean_pairwise_e1([r for r in items if r["cognitive_tier"] == t])
            for t in COGNITIVE_TIER_ORDER
        },
    }

    # ------------------------------------------------------------------
    # Section 2: E2 Empirical Error, Distractor & Hamming Flip Analysis
    # ------------------------------------------------------------------
    e2_overview = {
        "n_megastudy": len(e2_all),
        "n_reliable": len(e2_rel),
        "n_low_reliability": len(e2_all) - len(e2_rel),
        "low_reliability_pct": _pct(len(e2_all) - len(e2_rel), len(e2_all)),
        "mean_error_rate": _mean_or_none([r["raw_error_rate"] for r in e2_all]),
        "sd_error_rate": _sd_or_none([r["raw_error_rate"] for r in e2_all]),
        "median_error_rate": _median_or_none([r["raw_error_rate"] for r in e2_all]),
        "reliable_mean_cond_concentration": _mean_or_none(
            [r["cond_distractor_concentration"] for r in e2_rel]
        ),
        "reliable_median_cond_concentration": _median_or_none(
            [r["cond_distractor_concentration"] for r in e2_rel]
        ),
        "reliable_mean_cond_entropy": _mean_or_none(
            [r["cond_distractor_entropy"] for r in e2_rel]
        ),
        "mean_margin": _mean_or_none([r["correct_vs_max_distractor_margin"] for r in e2_all]),
    }

    e2_by_pres = {
        p: summarize_e2_group([r for r in items if r["presentation_type"] == p])
        for p in PRES_ORDER
    }

    # Hamming Flip analysis (Megastudy combo items, reliable vs all)
    mega_obs_distractors = [
        o
        for o in obs_rows
        if o["source"] == "megastudy" and o["is_key"] == 0 and o["hamming_dist_to_key"] is not None
    ]
    mega_obs_rel_dist = [o for o in mega_obs_distractors if o["low_error_reliability_flag"] == 0]

    hamming_by_dist: dict[str, Any] = {}
    for dval in (1, 2, 3):
        sub_obs = [o for o in mega_obs_rel_dist if o["hamming_dist_to_key"] == dval]
        cond_shares = [
            float(o["share_pct"]) / float(o["sum_distractor_pct"])
            for o in sub_obs
            if o["sum_distractor_pct"] and float(o["sum_distractor_pct"]) > 0
        ]
        hamming_by_dist[str(dval)] = {
            "n_distractor_choices": len(sub_obs),
            "mean_raw_share_pct": _mean_or_none([o["share_pct"] for o in sub_obs]),
            "mean_cond_share_of_errors": _mean_or_none(cond_shares),
        }

    # #1 killer distractor hamming & flip_pos x flip_dir (reliable combo items)
    combo_e2_rel = [r for r in e2_rel if r["is_combo_applicable"] == 1]
    max_d_hamming_cnt = Counter(
        r["max_distractor_hamming"] for r in combo_e2_rel if r["max_distractor_hamming"] is not None
    )
    max_d_hamming_dist = {
        str(dval): {
            "count": max_d_hamming_cnt[dval],
            "pct": _pct(max_d_hamming_cnt[dval], len(combo_e2_rel)),
        }
        for dval in (1, 2, 3)
    }

    # Dist==1 single-statement flip breakdown (both choice-level & #1-distractor-level)
    dist1_obs = [o for o in mega_obs_rel_dist if o["hamming_dist_to_key"] == 1]
    dist1_max_items = [r for r in combo_e2_rel if r["max_distractor_hamming"] == 1]

    flip_pos_dir_matrix: dict[str, Any] = {}
    for pos, lbl in POS_LABELS.items():
        pos_obs = [o for o in dist1_obs if o["flipped_pos"] == pos]
        pos_max = [r for r in dist1_max_items if r["max_distractor_flipped_pos"] == pos]
        entry: dict[str, Any] = {
            "as_max_distractor_count": len(pos_max),
            "as_max_distractor_pct": _pct(len(pos_max), len(dist1_max_items)),
            "choice_obs_count": len(pos_obs),
            "choice_mean_cond_share": _mean_or_none(
                [
                    float(o["share_pct"]) / float(o["sum_distractor_pct"])
                    for o in pos_obs
                    if o["sum_distractor_pct"] and float(o["sum_distractor_pct"]) > 0
                ]
            ),
            "by_direction": {},
        }
        for fdir in ("false_accept", "false_reject"):
            sub_o = [o for o in pos_obs if o["flip_dir"] == fdir]
            sub_m = [r for r in pos_max if r["max_distractor_flip_dir"] == fdir]
            entry["by_direction"][fdir] = {
                "as_max_distractor_count": len(sub_m),
                "as_max_distractor_pct": _pct(len(sub_m), len(dist1_max_items)),
                "choice_obs_count": len(sub_o),
                "choice_mean_raw_share_pct": _mean_or_none([o["share_pct"] for o in sub_o]),
                "choice_mean_cond_share": _mean_or_none(
                    [
                        float(o["share_pct"]) / float(o["sum_distractor_pct"])
                        for o in sub_o
                        if o["sum_distractor_pct"] and float(o["sum_distractor_pct"]) > 0
                    ]
                ),
            }
        flip_pos_dir_matrix[lbl] = entry

    flip_dir_totals: dict[str, Any] = {}
    for fdir in ("false_accept", "false_reject"):
        sub_o = [o for o in dist1_obs if o["flip_dir"] == fdir]
        sub_m = [r for r in dist1_max_items if r["max_distractor_flip_dir"] == fdir]
        flip_dir_totals[fdir] = {
            "as_max_distractor_count": len(sub_m),
            "as_max_distractor_pct": _pct(len(sub_m), len(dist1_max_items)),
            "choice_obs_count": len(sub_o),
            "choice_mean_raw_share_pct": _mean_or_none([o["share_pct"] for o in sub_o]),
            "choice_mean_cond_share": _mean_or_none(
                [
                    float(o["share_pct"]) / float(o["sum_distractor_pct"])
                    for o in sub_o
                    if o["sum_distractor_pct"] and float(o["sum_distractor_pct"]) > 0
                ]
            ),
        }

    # Megastudy vs EBSi cross-source diagnostics (N=150)
    agree_cnt = sum(1 for d in diag_rows if d["max_distractor_agree"] == 1)
    ebsi_diffs = [float(d["ebsi_minus_mega_error_pp"]) for d in diag_rows]
    ebsi_err_rho, _ = spearmanr(
        [float(d["mega_error_rate"]) for d in diag_rows],
        [float(d["ebsi_error_rate"]) for d in diag_rows],
    )
    source_diag_summary = {
        "n_overlap": len(diag_rows),
        "max_distractor_agree_count": agree_cnt,
        "max_distractor_agree_pct": _pct(agree_cnt, len(diag_rows)),
        "mean_ebsi_minus_mega_pp": _mean_or_none(ebsi_diffs),
        "sd_ebsi_minus_mega_pp": _sd_or_none(ebsi_diffs),
        "error_rate_spearman_rho": round(float(ebsi_err_rho), 4),
    }

    # ------------------------------------------------------------------
    # Section 3: Block A / B / C x E1 / E2 Cross-Tabulations
    # ------------------------------------------------------------------
    by_cognitive_tier = {
        t: summarize_e2_group([r for r in items if r["cognitive_tier"] == t])
        for t in COGNITIVE_TIER_ORDER
    }
    by_visual_group = {
        vg: summarize_e2_group([r for r in items if r["visual_group"] == vg])
        for vg in VISUAL_GROUP_ORDER
    }
    by_pat_6way = {
        p: summarize_e2_group([r for r in items if r["pat_6way"] == p])
        for p in PAT_6WAY_ORDER
    }
    by_multi_panel = {
        str(v): summarize_e2_group([r for r in items if r["has_multi_panel"] == v])
        for v in (0, 1)
    }
    by_cross_panel = {
        str(v): summarize_e2_group([r for r in items if int(r["cross_panel_link"]) == v])
        for v in (0, 1)
    }

    domain_keys = sorted({(r["domain_num"], r["domain"]) for r in items if r["domain_num"] is not None})
    by_domain: dict[str, Any] = {}
    for dnum, dname in domain_keys:
        sub = [r for r in items if r["domain_num"] == dnum]
        t_cnt = Counter(r["cognitive_tier"] for r in sub)
        by_domain[f"{dnum}_{dname}"] = {
            "domain_num": dnum,
            "domain": dname,
            "t3_t4_pct": _pct(t_cnt["T3_Inference_Masked"] + t_cnt["T4_Deep_MultiHop"], len(sub)),
            **summarize_e2_group(sub),
        }

    # ------------------------------------------------------------------
    # Section 4: Slot D, Page x Tier x Score x Presentation Profiles
    # ------------------------------------------------------------------
    obs_slot_items = [r for r in items if r["slot_source"] == "observed"]
    by_slot: dict[str, Any] = {}
    slot_meta = slot_data.get("slots", {})
    for sid in sorted(slot_meta.keys()):
        sub = [r for r in obs_slot_items if r["slot_id"] == sid]
        q_nums = [int(r["q_num"]) for r in sub if r["q_num"] is not None]
        pages = [int(r["page_num"]) for r in sub if r["page_num"] is not None]
        sc_cnt = Counter(float(r["score"]) for r in sub if r["score"] is not None)
        t_cnt = Counter(r["cognitive_tier"] for r in sub)
        by_slot[sid] = {
            "q_min": min(q_nums) if q_nums else None,
            "q_max": max(q_nums) if q_nums else None,
            "q_mean": _mean_or_none(q_nums),
            "page_min": min(pages) if pages else None,
            "page_max": max(pages) if pages else None,
            "score_dist": {str(k): sc_cnt[k] for k in (1.5, 2.0, 2.5) if sc_cnt[k]},
            "t3_t4_pct": _pct(t_cnt["T3_Inference_Masked"] + t_cnt["T4_Deep_MultiHop"], len(sub)),
            **summarize_e2_group(sub),
        }

    by_page: dict[str, Any] = {}
    score_by_page: dict[str, dict[str, float]] = {}
    pres_by_page_tier: dict[str, dict[str, Any]] = {}
    for pnum in range(1, 7):
        sub = [r for r in obs_slot_items if r["page_num"] == pnum]
        t_cnt = Counter(r["cognitive_tier"] for r in sub)
        sc_cnt = Counter(float(r["score"]) for r in sub if r["score"] is not None)
        by_page[f"P{pnum}"] = {
            "t3_t4_pct": _pct(t_cnt["T3_Inference_Masked"] + t_cnt["T4_Deep_MultiHop"], len(sub)),
            "tier_counts": {t: t_cnt[t] for t in COGNITIVE_TIER_ORDER},
            **summarize_e2_group(sub),
        }
        score_by_page[f"P{pnum}"] = {
            str(s): _pct(sc_cnt[s], len(sub)) for s in (1.5, 2.0, 2.5)
        }
        for t in COGNITIVE_TIER_ORDER:
            sub_pt = [r for r in sub if r["cognitive_tier"] == t]
            if not sub_pt:
                continue
            p_cnt = Counter(r["presentation_type"] for r in sub_pt)
            pres_by_page_tier[f"P{pnum}|{t}"] = {
                "n": len(sub_pt),
                "gnd_pct": _pct(p_cnt["gnd_combo"], len(sub_pt)),
                "student_abc_pct": _pct(p_cnt["student_abc_combo"], len(sub_pt)),
                "other_pct": _pct(p_cnt["other"], len(sub_pt)),
            }

    by_score = {
        str(sc): summarize_e2_group([r for r in items if r["score"] == sc])
        for sc in (1.5, 2.0, 2.5)
    }

    by_q_band: dict[str, Any] = {}
    for b_lbl, q_lo, q_hi in Q_BANDS:
        sub = [r for r in items if r["q_num"] is not None and q_lo <= int(r["q_num"]) <= q_hi]
        t_cnt = Counter(r["cognitive_tier"] for r in sub)
        by_q_band[b_lbl] = {
            "t3_t4_pct": _pct(t_cnt["T3_Inference_Masked"] + t_cnt["T4_Deep_MultiHop"], len(sub)),
            **summarize_e2_group(sub),
        }

    # Section 4.2 extension: 5-exam discipline x page distribution (N=125, 0.5 overlap split)
    def _disc_split_counts(rows_sub: Sequence[dict[str, Any]]) -> tuple[dict[str, float], int]:
        counts = {d: 0.0 for d in DISC_SHORT}
        overlaps = 0
        for r in rows_sub:
            act = r["active_disciplines"]
            if len(act) > 1:
                overlaps += 1
            w = 1.0 / len(act) if act else 0.0
            for a in act:
                counts[a] += w
        return {d: round(counts[d], 2) for d in DISC_SHORT}, overlaps

    exam_disc_summary_5: list[dict[str, Any]] = []
    for eid, label in OBSERVED_5_EXAMS:
        sub_e = sorted(
            [r for r in obs_slot_items if r["exam_id"] == eid],
            key=lambda r: int(r["q_num"]),
        )
        dc, n_ov = _disc_split_counts(sub_e)
        n_e = len(sub_e)
        p_counts = [sum(1 for r in sub_e if r["page_num"] == p) for p in range(1, 7)]
        u203_by_page: dict[int, list[int]] = defaultdict(list)
        for r in sub_e:
            if "2-03" in r["active_disciplines"]:
                u203_by_page[int(r["page_num"])].append(int(r["q_num"]))
        u203_desc = ", ".join(
            f"`P{p}({', '.join(f'Q{q:02d}' for q in qs)})`"
            for p, qs in sorted(u203_by_page.items())
        )
        four_sci = round(sum(dc[d] for d in ("물", "화", "생", "지")), 2)
        exam_disc_summary_5.append(
            {
                "exam_id": eid,
                "label": label,
                "n": n_e,
                "counts": dc,
                "pcts": {d: round(dc[d] / n_e * 100.0, 1) for d in DISC_SHORT},
                "four_sci_count": four_sci,
                "four_sci_pct": round(four_sci / n_e * 100.0, 1),
                "n_overlap": n_ov,
                "page_counts": p_counts,
                "u203_pages_md": u203_desc,
                "u203_page_counts": {f"P{p}": len(qs) for p, qs in sorted(u203_by_page.items())},
            }
        )

    page_by_discipline_125: dict[str, Any] = {}
    for pnum in range(1, 7):
        sub_p = [r for r in obs_slot_items if r["page_num"] == pnum]
        dc, n_ov = _disc_split_counts(sub_p)
        n_p = len(sub_p)
        q_nums = [int(r["q_num"]) for r in sub_p]
        page_by_discipline_125[f"P{pnum}"] = {
            "n": n_p,
            "q_min": min(q_nums) if q_nums else None,
            "q_max": max(q_nums) if q_nums else None,
            "counts": dc,
            "pcts": {d: round(dc[d] / n_p * 100.0, 1) for d in DISC_SHORT},
            "n_overlap": n_ov,
        }

    standard_exam_page_matrices_3: list[dict[str, Any]] = []
    for eid, label in STANDARD_MATRIX_3_EXAMS:
        sub_e = sorted(
            [r for r in obs_slot_items if r["exam_id"] == eid],
            key=lambda r: int(r["q_num"]),
        )
        p_counts = [sum(1 for r in sub_e if r["page_num"] == p) for p in range(1, 7)]
        page_rows: list[dict[str, Any]] = []
        for pnum in range(1, 7):
            sub_ep = [r for r in sub_e if r["page_num"] == pnum]
            dc, _ = _disc_split_counts(sub_ep)
            q_nums = [int(r["q_num"]) for r in sub_ep]
            ov_notes = [
                f"`Q{int(r['q_num']):02d}` {'+'.join(r['active_disciplines'])}"
                for r in sub_ep
                if len(r["active_disciplines"]) > 1
            ]
            page_rows.append(
                {
                    "page": f"P{pnum}",
                    "q_min": min(q_nums) if q_nums else None,
                    "q_max": max(q_nums) if q_nums else None,
                    "n": len(sub_ep),
                    "counts": dc,
                    "overlap_notes": ov_notes,
                }
            )
        tot_dc, _ = _disc_split_counts(sub_e)
        standard_exam_page_matrices_3.append(
            {
                "exam_id": eid,
                "label": label,
                "page_pattern": "-".join(str(x) for x in p_counts),
                "pages": page_rows,
                "totals": tot_dc,
                "n": len(sub_e),
            }
        )

    # ------------------------------------------------------------------
    # Section 5: LOEO Ridge / Spearman Explanatory Power & Signal Strength
    # ------------------------------------------------------------------
    fs_list = (
        "H1_Struct_C",
        "H2_Domain+C",
        "H3_Domain+B+C",
        "H4_Domain+B+C+E1",
        "S0_Slot_Only",
        "S3_Struct_C+Slot",
        "S2_H4+Slot",
    )
    loeo_all_z = eval_loeo_ridge(e2_all, "within_exam_error_z", fs_list)
    loeo_all_raw = eval_loeo_ridge(e2_all, "raw_error_rate", fs_list)
    loeo_rel_conc = eval_loeo_ridge(e2_rel, "cond_distractor_concentration", fs_list)
    loeo_g2_z = eval_loeo_ridge(e2_g2, "within_exam_error_z", fs_list)

    drivers_intrinsic_z = compute_top_ridge_drivers(
        e2_all,
        "within_exam_error_z",
        "H4_Domain+B+C+E1",
        alpha=float(loeo_all_z["H4_Domain+B+C+E1"]["median_alpha"]),
        top_n=6,
    )
    drivers_slotted_z = compute_top_ridge_drivers(
        e2_all,
        "within_exam_error_z",
        "S2_H4+Slot",
        alpha=float(loeo_all_z["S2_H4+Slot"]["median_alpha"]),
        top_n=6,
    )

    univar_z = compute_univariate_spearman(e2_all, "within_exam_error_z")
    univar_conc = compute_univariate_spearman(e2_rel, "cond_distractor_concentration")

    return {
        "schema_version": SCHEMA_VERSION,
        "sources": {
            "db": str(db_path.relative_to(TOOLKIT_DIR.parent)).replace("\\", "/"),
            "slots": str(slots_path.relative_to(TOOLKIT_DIR.parent)).replace("\\", "/"),
        },
        "corpus_summary": {
            "total_items": len(items),
            "partitions": dict(sorted(part_counts.items())),
            "e2_megastudy_core": len(e2_all),
            "e2_megastudy_reliable": len(e2_rel),
            "e2_ebsi_overlap": len(diag_rows),
            "observed_slot_items": len(obs_slot_items),
        },
        "e1_choice_structure": {
            "presentation_by_partition": pres_by_part,
            "answer_num_distribution": ans_overall,
            "answer_num_gini": ans_gini,
            "canonical_equiv_classes": equiv_stats,
            "top_subset_masks": top_subset_masks,
            "key_cardinality": key_card_stats,
            "statement_true_rate_in_key": stmt_true_in_key,
            "sim_block_e1_cohesion": e1_cohesion,
        },
        "e2_empirical_dynamics": {
            "overview": e2_overview,
            "by_presentation_type": e2_by_pres,
            "hamming_distance_distractor_share": hamming_by_dist,
            "max_distractor_hamming_dist": max_d_hamming_dist,
            "hamming1_flip_direction_totals": flip_dir_totals,
            "hamming1_flip_pos_x_dir": flip_pos_dir_matrix,
            "megastudy_vs_ebsi_diagnostics": source_diag_summary,
        },
        "block_abc_cross": {
            "by_cognitive_tier": by_cognitive_tier,
            "by_visual_group": by_visual_group,
            "by_pat_6way": by_pat_6way,
            "by_multi_panel": by_multi_panel,
            "by_cross_panel_link": by_cross_panel,
            "by_domain": by_domain,
        },
        "slot_d_profile": {
            "by_slot_observed_125": by_slot,
            "by_page_observed_125": by_page,
            "score_pct_by_page_observed_125": score_by_page,
            "pres_by_page_tier_observed_125": pres_by_page_tier,
            "exam_discipline_summary_5": exam_disc_summary_5,
            "page_by_discipline_125": page_by_discipline_125,
            "standard_exam_page_matrices_3": standard_exam_page_matrices_3,
            "by_score_all_287": by_score,
            "by_q_band_all_287": by_q_band,
        },
        "signal_strength_loeo": {
            "all_250_within_exam_error_z": loeo_all_z,
            "all_250_raw_error_rate": loeo_all_raw,
            "reliable_cond_distractor_concentration": loeo_rel_conc,
            "g2_100_within_exam_error_z": loeo_g2_z,
            "ridge_drivers_intrinsic_error_z": drivers_intrinsic_z,
            "ridge_drivers_slotted_error_z": drivers_slotted_z,
            "univariate_spearman_error_z": univar_z,
            "univariate_spearman_cond_concentration": univar_conc,
        },
    }


# ---------------------------------------------------------------------------
# Compact High-SNR AI Playground Guide Renderer (~240 lines)
# ---------------------------------------------------------------------------
def _f(v: float | None, digits: int = 1, suffix: str = "") -> str:
    if v is None:
        return "-"
    return f"{v:.{digits}f}{suffix}"


def _fmt_feature_ko(feat: str, domain_map: dict[str, str]) -> str:
    if feat in FEATURE_NAME_KO:
        return FEATURE_NAME_KO[feat]
    if feat.startswith("domain="):
        dnum = feat.split("=", 1)[1]
        dname = domain_map.get(dnum, f"{dnum}단원")
        return f"대단원 {dnum}({dname})"
    if feat.startswith("pat6="):
        p = feat.split("=", 1)[1]
        return PAT_6WAY_KO.get(p, feat)
    return feat


def render_guide_md(stats: dict[str, Any], abc_stats: dict[str, Any] | None = None) -> str:
    cs = stats["corpus_summary"]
    e1 = stats["e1_choice_structure"]
    e2 = stats["e2_empirical_dynamics"]
    abc = stats["block_abc_cross"]
    sd = stats["slot_d_profile"]
    sig = stats["signal_strength_loeo"]

    domain_map = {
        str(v["domain_num"]): v["domain"]
        for v in abc["by_domain"].values()
        if v.get("domain_num") is not None
    }

    lines: list[str] = [
        "# 통합과학 기출 통합 2차 통계 가이드 (`D · E1 · E2 · Block A/B/C`)",
        "",
        f"> 표본: 총 {cs['total_items']}문항 (평가원 예시 25 · 시안 12 · 고2 전범위 100 · 고1 150) | E2 코어 {cs['e2_megastudy_core']}건 (Megastudy, 저신뢰 제외 {cs['e2_megastudy_reliable']}건) | EBSi 교차진단 {cs['e2_ebsi_overlap']}건",
        "> 정형 데이터: `vector_toolkit/data/empirical_stats_v1.json` · `vector_toolkit/data/vector_abc_stats_v1.json` (`python vector_toolkit/build_empirical_guide.py` 재현)",
        "",
        "### 지표 정의 (비자명 항목만)",
        "- **`error_z`**: 시험지 내 오답률 Z-점수(시험 간 난이도 차 제거). `+`는 평균보다 어려움.",
        "- **오답 집중도 / 엔트로피**: 오답자 합(`sum_d`)을 분모로 한 1위 오답 점유율(`0.25~1.0`) / 4지 오답 정규화 분산(`0~1`). 오답률 `<5%` 저신뢰 3건 제외.",
        "- **`C1~C6`**: ㄱ·ㄴ·ㄷ 7개 조합 중 생략한 2개 조합의 동치 구조(표 1.2에 예시 병기).",
        "- **`dist=1` · `FA`/`FR`**: 정답과 진술 1개만 다른 오답. `FA`(거짓수락)=틀린 진술 포함, `FR`(거짓기각)=맞는 진술 누락.",
        "- **유효차원 `PR`**: SVD 특잇값 참여비율 `(Σs²)²/Σs⁴`. 명목 차원 중 실제 정보가 퍼진 유효 축 수.",
        "- **`hub_skew` / 고립문항**: 10-NN 검색 시 동점 쏠림(`>2`면 심각) / 어떤 문항의 10-NN에도 안 잡히는 문항 수.",
        "- **`Lift` / `in_BC`**: 자료 태그 동반 배수(`>1` 시너지, `<1` 배타) / 동일 성취기준 내 평균 `0.4·B + 0.6·C` 유사도(높을수록 구조 고착).",
        "",
        "---",
        "",
        "## 1. E1 — 선지 구성",
        "",
        "### 1.1 선지 형식",
        "| 표본 | N | ㄱㄴㄷ | 학생ABC | 일반 5지 |",
        "|---|---:|---:|---:|---:|",
    ]

    for lbl, key in [
        ("전체 기출", "all_287"),
        ("평가원 (예시+시안)", "kice_37"),
        ("고2 전범위", "official_mock_g2_100"),
        ("고1 학평", "official_mock_g1_150"),
    ]:
        p = e1["presentation_by_partition"][key]
        lines.append(
            f"| {lbl} | {p['n']} | {p['gnd_combo']['count']} ({p['gnd_combo']['pct']}%) "
            f"| {p['student_abc_combo']['count']} ({p['student_abc_combo']['pct']}%) "
            f"| {p['other']['count']} ({p['other']['pct']}%) |"
        )

    lines.extend(
        [
            "",
            "### 1.2 조합형 6개 생략 유형 (`C1~C6`, 7개 조합 중 2개 생략)",
            "| 생략 유형 | 평균 진술수 | 전체 N (비중) | 평가원 N | 오답률 | `error_z` | 집중도 | 엔트로피 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for eq in CANONICAL_EQUIV_ORDER:
        r = e1["canonical_equiv_classes"][eq]
        lines.append(
            f"| {CANONICAL_EQUIV_KO[eq]} | {r['mean_statements_per_choice']:.1f} | {r['count_all']} ({r['pct_of_combo']}%) "
            f"| {r['count_kice']} | {_f(r['mean_error_rate'], 1, '%')} | {_f(r['mean_error_z'], 2)} "
            f"| {_f(r['mean_cond_concentration'], 3)} | {_f(r['mean_cond_entropy'], 3)} |"
        )

    st_true = e1["statement_true_rate_in_key"]
    lines.extend(
        [
            "",
            "### 1.3 정답 번호 · 참 진술 수 · 구조 응집도",
            f"- **정답 번호 ①~⑤** (Gini `{e1['answer_num_gini']}`): "
            + " · ".join(
                f"{'①②③④⑤'[i-1]} {e1['answer_num_distribution'][str(i)]['pct']}% ({_f(e1['answer_num_distribution'][str(i)]['mean_error_rate'], 1, '%')})"
                for i in range(1, 6)
            ),
            "- **조합형 참 진술 수:** "
            + " · ".join(
                f"{k}개 {e1['key_cardinality'][k]['pct_of_combo']}% (오답률 {_f(e1['key_cardinality'][k]['mean_error_rate'], 1, '%')}, `z`={_f(e1['key_cardinality'][k]['mean_error_z'], 2)})"
                for k in ("1", "2", "3")
            ),
            "- **진술별 참 비율:** "
            + " · ".join(f"{lbl} `{st_true[lbl]['true_pct']}%`" for lbl in ("ㄱ/A", "ㄴ/B", "ㄷ/C")),
            f"- **`sim_block_e1` 응집도**(형식 0.40 + C1~C6 0.35 + 진술수 0.25): 전체 `{e1['sim_block_e1_cohesion']['all_287_mean_sim_e1']}`, 조합형 `{e1['sim_block_e1_cohesion']['combo_only_mean_sim_e1']}`",
            "",
            "---",
            "",
            "## 2. E2 — 오답률 · 해밍 플립 · 매력도",
            "",
            f"- **Megastudy (N={e2['overview']['n_megastudy']}):** 오답률 평균 `{_f(e2['overview']['mean_error_rate'], 1, '%')}` (SD `{_f(e2['overview']['sd_error_rate'], 1)}`, 중앙값 `{_f(e2['overview']['median_error_rate'], 1, '%')}`), 정답-1위오답 격차 `{_f(e2['overview']['mean_margin'], 1, '%p')}` | 신뢰 N={e2['overview']['n_reliable']} 평균 집중도 `{_f(e2['overview']['reliable_mean_cond_concentration'], 3)}`, 엔트로피 `{_f(e2['overview']['reliable_mean_cond_entropy'], 3)}`",
            f"- **EBSi 교차진단 (N={e2['megastudy_vs_ebsi_diagnostics']['n_overlap']}):** 1위 오답 일치율 `{e2['megastudy_vs_ebsi_diagnostics']['max_distractor_agree_pct']}%`, 오답률 `ρ={e2['megastudy_vs_ebsi_diagnostics']['error_rate_spearman_rho']}`, EBSi-Mega 평균 `{_f(e2['megastudy_vs_ebsi_diagnostics']['mean_ebsi_minus_mega_pp'], 1, '%p')}`",
            "",
            "### 2.1 해밍 거리별 오답 비중 (신뢰 조합형)",
            "| 해밍 거리 | 1위 오답 비중 | 선지당 원선택률 | 오답자 내 점유율 |",
            "|---:|---:|---:|---:|",
        ]
    )
    for dval in ("1", "2", "3"):
        md = e2["max_distractor_hamming_dist"][dval]
        hs = e2["hamming_distance_distractor_share"][dval]
        lines.append(
            f"| `dist={dval}` | {md['count']} ({md['pct']}%) | {_f(hs['mean_raw_share_pct'], 1, '%')} "
            f"| {_f(hs['mean_cond_share_of_errors'], 3)} |"
        )

    ft = e2["hamming1_flip_direction_totals"]
    lines.extend(
        [
            "",
            f"### 2.2 `dist=1` 위치 × 방향 (`FA` {ft['false_accept']['as_max_distractor_pct']}% / 점유 `{_f(ft['false_accept']['choice_mean_cond_share'], 3)}` vs `FR` {ft['false_reject']['as_max_distractor_pct']}% / 점유 `{_f(ft['false_reject']['choice_mean_cond_share'], 3)}`)",
            "| 위치 | 1위 오답 비중 | `FA` 거짓수락 (건수 / 점유율) | `FR` 거짓기각 (건수 / 점유율) |",
            "|---|---:|---:|---:|",
        ]
    )
    for lbl in ("ㄱ/A", "ㄴ/B", "ㄷ/C"):
        row = e2["hamming1_flip_pos_x_dir"][lbl]
        fa = row["by_direction"]["false_accept"]
        fr = row["by_direction"]["false_reject"]
        lines.append(
            f"| `{lbl}` | {row['as_max_distractor_count']} ({row['as_max_distractor_pct']}%) "
            f"| {fa['as_max_distractor_count']} ({_f(fa['choice_mean_cond_share'], 3)}) "
            f"| {fr['as_max_distractor_count']} ({_f(fr['choice_mean_cond_share'], 3)}) |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Block B/C × E1/E2",
            "",
            "### 3.1 인지 티어 (`T1~T4`)",
            "| 티어 | N (E2) | ㄱㄴㄷ | 오답률 | `error_z` | 집중도 | 엔트로피 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for t in COGNITIVE_TIER_ORDER:
        r = abc["by_cognitive_tier"][t]
        lines.append(
            f"| {COGNITIVE_TIER_KO[t]} | {r['n_total']} ({r['n_e2']}) | {r['gnd_pct']}% | {_f(r['mean_error_rate'], 1, '%')} "
            f"| {_f(r['mean_error_z'], 2)} | {_f(r['mean_cond_concentration'], 3)} | {_f(r['mean_cond_entropy'], 3)} |"
        )

    lines.extend(
        [
            "",
            "### 3.2 표상 그룹 (`V1>V2>V3>V4` 우선분류) · 추론 유형",
            "| 분류 | N (E2) | ㄱㄴㄷ | 오답률 | `error_z` | 집중도 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for vg in VISUAL_GROUP_ORDER:
        r = abc["by_visual_group"][vg]
        lines.append(
            f"| {VISUAL_GROUP_KO[vg]} | {r['n_total']} ({r['n_e2']}) | {r['gnd_pct']}% | {_f(r['mean_error_rate'], 1, '%')} "
            f"| {_f(r['mean_error_z'], 2)} | {_f(r['mean_cond_concentration'], 3)} |"
        )
    for p in PAT_6WAY_ORDER:
        r = abc["by_pat_6way"][p]
        lines.append(
            f"| {PAT_6WAY_KO[p]} | {r['n_total']} ({r['n_e2']}) | {r['gnd_pct']}% | {_f(r['mean_error_rate'], 1, '%')} "
            f"| {_f(r['mean_error_z'], 2)} | {_f(r['mean_cond_concentration'], 3)} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. D축 — 번호대 · 배점 · 페이지 · 슬롯",
            "",
            "### 4.1 번호대 & 배점 (전체 287 / E2 250)",
            "| 구분 | N (E2) | `T3+T4` | ㄱㄴㄷ | 오답률 | `error_z` | 집중도 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for b_lbl, _, _ in Q_BANDS:
        r = sd["by_q_band_all_287"][b_lbl]
        lines.append(
            f"| `{b_lbl}` | {r['n_total']} ({r['n_e2']}) | {r['t3_t4_pct']}% | {r['gnd_pct']}% "
            f"| {_f(r['mean_error_rate'], 1, '%')} | {_f(r['mean_error_z'], 2)} | {_f(r['mean_cond_concentration'], 3)} |"
        )
    for sc in ("1.5", "2.0", "2.5"):
        r = sd["by_score_all_287"][sc]
        lines.append(
            f"| `{sc}점` | {r['n_total']} ({r['n_e2']}) | - | {r['gnd_pct']}% "
            f"| {_f(r['mean_error_rate'], 1, '%')} | {_f(r['mean_error_z'], 2)} | {_f(r['mean_cond_concentration'], 3)} |"
        )

    lines.extend(
        [
            "",
            "### 4.2 전범위 실측 페이지 (`P1~P6`, N=125)",
            "| 페이지 | N (E2) | 배점 (1.5/2.0/2.5) | `T3+T4` | ㄱㄴㄷ | 오답률 | `error_z` |",
            "|---|---:|---|---:|---:|---:|---:|",
        ]
    )
    for pnum in range(1, 7):
        pk = f"P{pnum}"
        r = sd["by_page_observed_125"][pk]
        sp = sd["score_pct_by_page_observed_125"][pk]
        lines.append(
            f"| `{pk}` | {r['n_total']} ({r['n_e2']}) | {sp['1.5']}/{sp['2.0']}/{sp['2.5']}% "
            f"| {r['t3_t4_pct']}% | {r['gnd_pct']}% | {_f(r['mean_error_rate'], 1, '%')} | {_f(r['mean_error_z'], 2)} |"
        )

    def _fmt_num(v: float) -> str:
        return str(int(v)) if float(v).is_integer() else f"{v:g}"

    def _fmt_pct_int(v: float) -> str:
        return f"{int(round(v))}%" if abs(v - round(v)) < 1e-6 else f"{v:.1f}%"

    exams5 = sd["exam_discipline_summary_5"]
    lines.extend(
        [
            "",
            "### 전범위 5시험지 물·화·생·지 + `2-03` 배분 및 페이지 정보",
            "",
            "*(DB 영역 벡터 기준, 두 영역 겹침 문항은 각 `0.5`씩 배분)*",
            "",
            "| 시험지 | 물 | 화 | 생 | 지 | 물화생지 소계 | 2-03 | 합계 | 페이지 문항수 (`P1~P6`) | `2-03` 배치 페이지 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
    )
    for ex in exams5:
        c = ex["counts"]
        p = ex["pcts"]
        pat = "-".join(str(x) for x in ex["page_counts"])
        lines.append(
            f"| **{ex['label']}** "
            f"| {c['물']:.1f} ({_fmt_pct_int(p['물'])}) "
            f"| {c['화']:.1f} ({_fmt_pct_int(p['화'])}) "
            f"| {c['생']:.1f} ({_fmt_pct_int(p['생'])}) "
            f"| {c['지']:.1f} ({_fmt_pct_int(p['지'])}) "
            f"| **{_fmt_num(ex['four_sci_count'])} ({_fmt_pct_int(ex['four_sci_pct'])})** "
            f"| **{_fmt_num(c['2-03'])} ({_fmt_pct_int(p['2-03'])})** "
            f"| **{ex['n']}** | `{pat}` | {ex['u203_pages_md']} |"
        )

    g2_rows = [ex for ex in exams5 if "고2" in ex["label"]]
    for grp_label, grp_rows, show_zero_p in (
        ("G2 4회 합계 (100)", g2_rows, False),
        ("5시험지 전체 (125)", exams5, True),
    ):
        tot_n = sum(ex["n"] for ex in grp_rows)
        tot_c = {d: round(sum(ex["counts"][d] for ex in grp_rows), 2) for d in DISC_SHORT}
        tot_4 = round(sum(ex["four_sci_count"] for ex in grp_rows), 2)
        avg_p = "-".join(
            _fmt_num(round(sum(ex["page_counts"][i] for ex in grp_rows) / len(grp_rows), 2))
            for i in range(6)
        )
        u203_p = {
            f"P{p}": sum(ex["u203_page_counts"].get(f"P{p}", 0) for ex in grp_rows)
            for p in range(1, 7)
        }
        nz_str = " · ".join(f"`{k}` {v}" for k, v in u203_p.items() if v > 0)
        z_keys = [k for k, v in u203_p.items() if v == 0]
        if show_zero_p and z_keys:
            u203_summary = f"`{'·'.join(z_keys)}` 0 / {nz_str}"
        else:
            u203_summary = nz_str
        lines.append(
            f"| **{grp_label}** "
            f"| **{tot_c['물']:.1f} ({tot_c['물'] / tot_n * 100:.1f}%)** "
            f"| **{tot_c['화']:.1f} ({tot_c['화'] / tot_n * 100:.1f}%)** "
            f"| **{tot_c['생']:.1f} ({tot_c['생'] / tot_n * 100:.1f}%)** "
            f"| **{tot_c['지']:.1f} ({tot_c['지'] / tot_n * 100:.1f}%)** "
            f"| **{_fmt_num(tot_4)} ({tot_4 / tot_n * 100:.1f}%)** "
            f"| **{_fmt_num(tot_c['2-03'])} ({tot_c['2-03'] / tot_n * 100:.1f}%)** "
            f"| **{tot_n}** | 평균 `{avg_p}` | {u203_summary} |"
        )

    lines.extend(
        [
            "",
            "#### 페이지별(`P1~P6`) 영역 분포 (5시험지 합계, N=125)",
            "",
            "| 페이지 | N (문항 범위) | 물 | 화 | 생 | 지 | `2-03` | 겹침 |",
            "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for pnum in range(1, 7):
        pk = f"P{pnum}"
        pr = sd["page_by_discipline_125"][pk]
        c = pr["counts"]
        p = pr["pcts"]
        q_rng = f"`Q{pr['q_min']:02d}~{pr['q_max']:02d}`"
        cells = []
        for d in DISC_SHORT:
            cell = f"{c[d]:.1f} ({p[d]:.1f}%)"
            if (
                (pk == "P1" and d in ("물", "지", "2-03"))
                or (pk == "P2" and d == "생")
                or (pk == "P3" and d == "화")
                or (pk == "P4" and d == "2-03")
                or (pk == "P5" and d == "2-03")
            ):
                cell = f"**{cell}**"
            cells.append(cell)
        lines.append(
            f"| **`{pk}`** | {pr['n']} ({q_rng}) | {' | '.join(cells)} | {pr['n_overlap']} |"
        )

    lines.extend(
        [
            "",
            "- **페이지별 특징:** `P1`은 **물+지 77.3%** 편중(화 6.8%, `2-03` 0%) · `P2`는 **생명 피크(34.8%)** · `P3`은 **화학 피크(33.3%, 생 4.8%)** · `P4~P5`는 전 시험지 **4문항 고정** · `P6`은 **4과목 균등(18~26%)**.",
            "- **`2-03` 배치:** `P1`·`P4`에서는 0건이며, **KICE는 전반부(`P2, P3`)**, **고2 학평은 후반부(`P5~P6` 5/7건)** 비중이 높음.",
            "",
            "#### 표준 분포 3개 시험지 `Page(P1~P6)` × `물·화·생·지·2-03` 매트릭스",
        ]
    )
    for idx, mx in enumerate(sd["standard_exam_page_matrices_3"], start=1):
        lines.extend(
            [
                "",
                f"**{idx}. {mx['label']} (`{mx['page_pattern']}`)**",
                "| Page | 물 | 화 | 생 | 지 | 2-03 | 합계 | 비고(겹침) |",
                "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
            ]
        )
        for pr in mx["pages"]:
            c = pr["counts"]
            q_rng = f"`Q{pr['q_min']:02d}~{pr['q_max']:02d}`"
            note = ", ".join(pr["overlap_notes"])
            lines.append(
                f"| **{pr['page']}** ({q_rng}) "
                f"| {_fmt_num(c['물'])} | {_fmt_num(c['화'])} | {_fmt_num(c['생'])} | {_fmt_num(c['지'])} | {_fmt_num(c['2-03'])} "
                f"| **{pr['n']}** | {note} |"
            )
        tc = mx["totals"]
        lines.append(
            f"| **합계** "
            f"| **{_fmt_num(tc['물'])}** | **{_fmt_num(tc['화'])}** | **{_fmt_num(tc['생'])}** | **{_fmt_num(tc['지'])}** | **{_fmt_num(tc['2-03'])}** "
            f"| **{mx['n']}** | |"
        )

    lines.extend(
        [
            "",
            "### 4.3 전범위 실측 슬롯 (`SLOT_01~08`, N=125)",
            "| 슬롯 | 번호 | 페이지 | 배점(N) | `T3+T4` | ㄱㄴㄷ | 오답률 | `error_z` |",
            "|---|---|---|---|---:|---:|---:|---:|",
        ]
    )
    for sid, r in sd["by_slot_observed_125"].items():
        q_rng = f"Q{r['q_min']:02d}~{r['q_max']:02d}" if r["q_min"] is not None else "-"
        p_rng = f"P{r['page_min']}~{r['page_max']}" if r["page_min"] is not None else "-"
        sc_str = "/".join(f"{k}({v})" for k, v in r["score_dist"].items())
        lines.append(
            f"| `{sid}` | `{q_rng}` | `{p_rng}` | `{sc_str}` | {r['t3_t4_pct']}% | {r['gnd_pct']}% "
            f"| {_f(r['mean_error_rate'], 1, '%')} | {_f(r['mean_error_z'], 2)} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 5. 신호 강도 진단 (Nested LOEO Ridge, `c_hops_1` 중복 제거)",
            "",
            "| 변수 조합 | `error_z` (250) `R²/ρ` | 오답률 (250) `R²/ρ` | 고2 `error_z` (100) `R²/ρ` | 집중도 (247) `R²/ρ` |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for fs in (
        "H1_Struct_C",
        "H2_Domain+C",
        "H3_Domain+B+C",
        "H4_Domain+B+C+E1",
        "S0_Slot_Only",
        "S3_Struct_C+Slot",
        "S2_H4+Slot",
    ):
        a = sig["all_250_within_exam_error_z"][fs]
        b = sig["all_250_raw_error_rate"][fs]
        g = sig["g2_100_within_exam_error_z"][fs]
        c = sig["reliable_cond_distractor_concentration"][fs]
        lines.append(
            f"| {FEATURE_SET_KO[fs]} | `{a['r2']:.3f}` / `{a['spearman_rho']:.3f}` "
            f"| `{b['r2']:.3f}` / `{b['spearman_rho']:.3f}` "
            f"| `{g['r2']:.3f}` / `{g['spearman_rho']:.3f}` "
            f"| `{c['r2']:.3f}` / `{c['spearman_rho']:.3f}` |"
        )

    top_uni_z = sig["univariate_spearman_error_z"][:6]
    pos_drv = sig["ridge_drivers_intrinsic_error_z"]["positive_drivers"][:4]
    neg_drv = sig["ridge_drivers_intrinsic_error_z"]["negative_drivers"][:4]
    lines.extend(
        [
            "",
            "- **`error_z` 단변량 `ρ` 상위:** "
            + " · ".join(
                f"{_fmt_feature_ko(u['feature'], domain_map)} `{u['spearman_rho']:+.3f}`"
                for u in top_uni_z
            ),
            "- **내재 난도(`H4`) `+` 드라이버:** "
            + " · ".join(
                f"{_fmt_feature_ko(d['feature'], domain_map)} `+{d['coef']:.3f}`"
                for d in pos_drv
            ),
            "- **내재 난도(`H4`) `-` 드라이버:** "
            + " · ".join(
                f"{_fmt_feature_ko(d['feature'], domain_map)} `{d['coef']:.3f}`"
                for d in neg_drv
            ),
            "",
            "### 해석 요점",
            "- **난도는 구조+슬롯 신호가 유효(`R²=0.228`, 내재 `H4`만으로도 `0.176`)**하지만, **오답 집중도는 외형 설명력이 약함(`R²=0.088~0.106`)** → 매력 오답 쏠림은 포맷보다 문항 내부 오개념 설계에 달림.",
            "- **1위 오답의 82%가 `dist=1`**, `FA`(56.7%) > `FR`(43.3%), 특히 `ㄴ/ㄷ` 집중 → 킬러 진술 1개의 거짓수락/기각 대칭이 오답 매력도의 핵심 레버.",
            "",
        ]
    )

    if abc_stats is not None:
        dim = abc_stats["dimensionality"]
        geo = abc_stats["geometry_and_bandpass"]
        orth = abc_stats["orthogonality"]
        disc = abc_stats["discipline_geometry"]
        bsyn = abc_stats["block_b_tag_synergy"]
        arch = abc_stats["block_c_natural_archetypes"]
        stds = [
            s for s in abc_stats["standard_cohesion_map"] if s["n"] >= 6 and s["in_BC"] is not None
        ]
        stds_by_bc = sorted(stds, key=lambda x: -x["in_BC"])

        a_d = dim["svd_effective_rank"]["block_a_820"]
        at_d = dim["svd_effective_rank"]["block_a_tfidf_784"]
        b_d = dim["svd_effective_rank"]["block_b_8"]
        c_d = dim["svd_effective_rank"]["block_c_10_dedup"]
        a_g = geo["single_blocks"]["block_a_cos"]
        b_g = geo["single_blocks"]["block_b_wjaccard"]
        c_g = geo["single_blocks"]["block_c_gower"]
        bal_g = geo["presets"]["balanced"]

        lines.extend(
            [
                "---",
                "",
                "## 6. Block A/B/C 벡터 기하 (`SP/DCI` 대체 연속 벡터 통계)",
                "",
                "### 6.1 유효 차원 · `k=10` 허브 진단 · 블록 간 직교성",
                "| 공간 | 명목차원 | 유효차원 `PR` | 80%분산 축수 | 평균 유사도 | `hub_skew` | 고립문항 |",
                "|---|---:|---:|---:|---:|---:|---:|",
                f"| Block A (TF-IDF 60%·성취 20%·과목 20%) | {a_d['raw_dim']} | **{a_d['participation_ratio']}** (TF-IDF {at_d['participation_ratio']}) | {a_d['k_var80']} | {a_g['mean']:.3f} | {a_g['hubness_skew']} | {a_g['orphan_count']} |",
                f"| Block B (제시자료 8D) | {b_d['raw_dim']} | **{b_d['participation_ratio']}** | {b_d['k_var80']} | {b_g['mean']:.3f} | {b_g['hubness_skew']} | {b_g['orphan_count']} |",
                f"| Block C (10D, `c_hops_1` 중복 제거) | {c_d['raw_dim']} | **{c_d['participation_ratio']}** | {c_d['k_var80']} | {c_g['mean']:.3f} | **{c_g['hubness_skew']}** | **{c_g['orphan_count']}** |",
                f"| `balanced` (40:30:30 결합) | - | - | - | {bal_g['mean']:.3f} | {bal_g['hubness_skew']} | **{bal_g['orphan_count']}** |",
                "",
                f"- **직교성 (Mantel 300회):** `A↔B` `{orth['mantel_permutation_tests']['A_vs_B']['spearman_rho']:+.3f}` · `A↔C` `{orth['mantel_permutation_tests']['A_vs_C']['spearman_rho']:+.3f}` · `B↔C` `{orth['mantel_permutation_tests']['B_vs_C']['spearman_rho']:+.3f}` (모두 `<0.10`, 사실상 직교). `A↔E2`는 `{orth['mantel_permutation_tests']['A_vs_E2_prox']['spearman_rho']:+.3f}` (`p={orth['mantel_permutation_tests']['A_vs_E2_prox']['perm_p']}`, 비유의).",
                f"- **축별 분리력 (`Cohen's d`):** 성취기준 `A={orth['within_vs_between_cohen_d']['primary_standard']['A']['cohen_d']:+.2f}` | 과목 `A={orth['within_vs_between_cohen_d']['discipline']['A']['cohen_d']:+.2f}` | 추론유형 `C={orth['within_vs_between_cohen_d']['pat_6way']['C']['cohen_d']:+.2f}`. Block C 단독(`solving_only`)은 동점 쏠림(`hub_skew=3.67`, 고립 110건)이 심하므로 B/A와 결합 사용.",
                "",
                "### 6.2 프리셋별 적정 거리 대역 (Band-Pass 보정치)",
                "| 프리셋 (A:B:C) | `p50` | 변형 스윗스팟 (`p75~p95`) | 복붙 경계 (`p99`) |",
                "|---|---:|---:|---:|",
            ]
        )
        for pkey, plbl in [
            ("balanced", "`balanced` (40:30:30)"),
            ("concept", "`concept` (60:20:20)"),
            ("structure", "`structure` (20:40:40)"),
            ("cross_unit_structure", "`cross_unit_structure` (0:30:70)"),
            ("same_std_variant", "`same_std_variant` (0:40:60)"),
        ]:
            q = geo["presets"][pkey]["quantiles"]
            lines.append(f"| {plbl} | {q['p50']:.3f} | **{q['p75']:.3f} ~ {q['p95']:.3f}** | {q['p99']:.3f} |")

        disc_order = ("물리", "화학", "생명", "지구", "융합(2-03)")
        m = disc["inter_discipline_bc_matrix"]
        lines.extend(
            [
                "",
                f"### 6.3 과목별 프로파일 & 과목 간 `BC` 구조 이식 행렬 (반분 안정성 `ρ={disc['four_science_split_half_median_rho']}`)",
                "| 과목 (N) | hops / 은닉 / 오답률 | 물리 | 화학 | 생명 | 지구 | 융합 |",
                "|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        for n1 in disc_order:
            pr = disc["profiles"][n1]
            cells = " | ".join(f"{m[n1][n2]:.3f}" for n2 in disc_order)
            lines.append(
                f"| {n1} ({pr['n']}) | {pr['mean_hops']:.2f} / {pr['mean_masking']:.2f} / {pr['mean_error_rate']}% | {cells} |"
            )

        lines.extend(
            [
                "",
                "- **이종 과목 구조 쌍둥이:** 물리↔지구(`0.395`), 화학↔생명(`0.391`)이 가장 가깝고, 물리↔화학(`0.338`)이 가장 이질적 → 화학·생명의 고은닉 뼈대(`mask 0.51~0.62`)를 물리·지구에 이식하면 강한 변주.",
                "",
                "### 6.4 Block B 태그 시너지 · Block C 자연 원형 · 성취기준 구조 편중",
                "- **Block B 시너지 (`Lift>1`, 단 2쌍):** "
                + " · ".join(
                    f"{p['pair_ko']} (`{p['lift']}`, N={p['count']})"
                    for p in bsyn["cooccurrence_lift"]
                    if p["lift"] > 1.0
                ),
                "- **Block B 배타 조합 (`Lift<0.7`, 비주류 융합 레버):** "
                + " · ".join(
                    f"{p['pair_ko']} (`{p['lift']}`, N={p['count']})"
                    for p in [x for x in reversed(bsyn["cooccurrence_lift"]) if x["lift"] < 0.7][:4]
                ),
                f"- **Block C 상위 6개 자연 원형 (총 {arch['total_unique_tuples']}개 중 64.1%):** "
                + " · ".join(
                    f"{r['pat_ko']}({r['hops']}h/m{r['hidden_masking']:.1f}/x{r['cross_panel_link']}, N={r['count']}, 오답 {r['mean_error_rate']}%)"
                    for r in arch["top_archetypes"][:6]
                ),
                "- **성취기준 구조 고착 상위 (`in_BC`, N≥6):** "
                + " · ".join(f"`{s['standard_id']}` (`{s['in_BC']}`)" for s in stds_by_bc[:5]),
                "- **성취기준 구조 다변화 상위 (`in_BC`, N≥6):** "
                + " · ".join(f"`{s['standard_id']}` (`{s['in_BC']}`)" for s in reversed(stds_by_bc[-5:])),
                "",
            ]
        )

    return "\n".join(lines)


def main() -> None:
    stats = build_stats(DEFAULT_DB_PATH, DEFAULT_SLOTS_PATH)
    DEFAULT_JSON_OUT.write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    abc_stats = (
        json.loads(DEFAULT_ABC_JSON.read_text(encoding="utf-8"))
        if DEFAULT_ABC_JSON.exists()
        else None
    )
    guide_md = render_guide_md(stats, abc_stats)
    DEFAULT_GUIDE_OUT.write_text(guide_md, encoding="utf-8")
    print(f"Wrote {DEFAULT_JSON_OUT} ({DEFAULT_JSON_OUT.stat().st_size:,} bytes)")
    print(f"Wrote {DEFAULT_GUIDE_OUT} ({len(guide_md.splitlines())} lines)")


if __name__ == "__main__":
    main()
