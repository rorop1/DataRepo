"""Build v2 67D fair vectors (42D content + 11D format + 14D solving) and unified_v2_287.db.

Implements:
  - Block A (42D — 3-Tier Hierarchical Content Encoding, 50:25:25 energy):
    * 31D official standards (`primary=1.0, secondary=0.5`, L2-normed, 50% energy)
    * 6D domains `domain_fair_1..6` (`primary=1.0, secondary=0.5`, L2-normed, 25% energy)
    * 5D disciplines `disc_fair_물/화/생/지/2-03` (`primary=1.0, secondary=0.5`, L2-normed, 25% energy;
      `2-03` is set deterministically whenever any `10통과2-03-*` standard is present)
    * `has_secondary_std` stored strictly as SQL metadata/filter column (no double-counting).
  - Block B (11D — Domain-Agnostic Visual Grammar + Table/Graph Group-Norm + Multi-Panel, List-First v2):
    * Loaded from `format_tags_v2_287.jsonl` (`tag_format_v2.py`).
    * 11 dims: `fmt_table_grp`, `fmt_table_numeric_grp`, `fmt_graph_grp`, `fmt_graph_complex_grp`,
      `fmt_exp_setup`, `fmt_model_spatial`, `fmt_photo_illust`, `fmt_process_schema`,
      `fmt_passage_d`, `fmt_dialogue`, `has_same_type_multi_panel_d`.
    * Group-normalizes `(fmt_table, is_numeric_table)` (1.0 energy total: qual `(1.0, 0.0)`,
      numeric `(sqrt(0.75), 0.5)`) and `(fmt_graph, fmt_graph_complex)` (1.0 energy total); damps
      `fmt_passage` and `has_same_type_multi_panel` by 1/sqrt(2).
    * Exposes `has_figure`, `visual_grade`, `figure_count`, `panel_count`, `is_multi_panel`,
      `has_same_type_multi_panel`, `is_numeric_table`, binary `fmt_*` flags,
      `materials_list_json`, and `format_reason` as SQL metadata/filter columns.
  - Block C (14D — Pure Solving Mechanism, Balanced Independent Weights `BalInd`):
    * `is_bogi_gnd` and `is_students_choice` stored strictly as SQL metadata/filter columns.
    * `pattern` (4D, `0.85`), `solve_multi_synthesis` (1D, `1/sqrt(2)`), `hops` (3D, `1/sqrt(2)`),
      `demand` (2D, `0.60` each), `unk` (4D, `nonlinear_scale` `0 / 0.5 / 0.8 / 1.0`, no double shrinkage).
  - Stores independently L2-normalized `block_a_json` (42D), `block_b_json` (11D),
    `block_c_json` (14D) alongside default 40:30:30 `vector_json` (67D),
    plus `search_knn`, `search_by_spec`, and `ensure_kice_min` floor.

Reads v1 files strictly Read-Only. Writes only under C:\\Data\\01_datasets\\vectors\\v2\\.
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
from pathlib import Path

V2_DIR = Path(__file__).resolve().parent
VECTORS_DIR = V2_DIR.parent
V1_DB = VECTORS_DIR / "unified_287.db"
V1_RAW_JSON = VECTORS_DIR / "feature_vectors_287.json"
V2_FMT_TAGS_JSONL = V2_DIR / "format_tags_v2_287.jsonl"

DAMP = 1.0 / math.sqrt(2.0)
PATTERNS = ("concept", "data_trend", "quant_calc", "inquiry_control")

STD_CODES_31: tuple[str, ...] = (
    "10통과1-01-01", "10통과1-01-02", "10통과1-01-03", "10통과1-01-04",
    "10통과1-02-01", "10통과1-02-02", "10통과1-02-03", "10통과1-02-04", "10통과1-02-05", "10통과1-02-06",
    "10통과1-03-01", "10통과1-03-02", "10통과1-03-03", "10통과1-03-04", "10통과1-03-05", "10통과1-03-06",
    "10통과2-01-01", "10통과2-01-02", "10통과2-01-03", "10통과2-01-04", "10통과2-01-05",
    "10통과2-02-01", "10통과2-02-02", "10통과2-02-03", "10통과2-02-04", "10통과2-02-05", "10통과2-02-06",
    "10통과2-03-01", "10통과2-03-02", "10통과2-03-03", "10통과2-03-04",
)
STD_INDEX: dict[str, int] = {code: idx for idx, code in enumerate(STD_CODES_31)}
DISCIPLINES: tuple[str, ...] = ("물", "화", "생", "지", "2-03")
STD_TO_DISC: dict[str, tuple[str, ...]] = {
    "10통과1-01-01": ("물",),
    "10통과1-01-02": ("물",),
    "10통과1-01-03": ("물",),
    "10통과1-01-04": ("물",),
    "10통과1-02-01": ("지",),
    "10통과1-02-02": ("지",),
    "10통과1-02-03": ("화",),
    "10통과1-02-04": ("화",),
    "10통과1-02-05": ("지", "생"),
    "10통과1-02-06": ("물",),
    "10통과1-03-01": ("지",),
    "10통과1-03-02": ("지",),
    "10통과1-03-03": ("물",),
    "10통과1-03-04": ("물",),
    "10통과1-03-05": ("생",),
    "10통과1-03-06": ("생",),
    "10통과2-01-01": ("지",),
    "10통과2-01-02": ("생",),
    "10통과2-01-03": ("화",),
    "10통과2-01-04": ("화",),
    "10통과2-01-05": ("화",),
    "10통과2-02-01": ("생",),
    "10통과2-02-02": ("생",),
    "10통과2-02-03": ("지",),
    "10통과2-02-04": ("물",),
    "10통과2-02-05": ("물",),
    "10통과2-02-06": ("물",),
    "10통과2-03-01": ("생", "2-03"),
    "10통과2-03-02": ("2-03",),
    "10통과2-03-03": ("2-03",),
    "10통과2-03-04": ("2-03",),
}
BLOCK_A_SUB_WEIGHTS: tuple[float, float, float] = (0.50, 0.25, 0.25)

BLOCK_A_NAMES = (
    [f"std_{c}" for c in STD_CODES_31]
    + [
        "domain_fair_1",
        "domain_fair_2",
        "domain_fair_3",
        "domain_fair_4",
        "domain_fair_5",
        "domain_fair_6",
        "disc_fair_물",
        "disc_fair_화",
        "disc_fair_생",
        "disc_fair_지",
        "disc_fair_2-03",
    ]
)
BLOCK_B_NAMES = [
    "fmt_table_grp",
    "fmt_table_numeric_grp",
    "fmt_graph_grp",
    "fmt_graph_complex_grp",
    "fmt_exp_setup",
    "fmt_model_spatial",
    "fmt_photo_illust",
    "fmt_process_schema",
    "fmt_passage_d",
    "fmt_dialogue",
    "has_same_type_multi_panel_d",
]
BLOCK_C_NAMES = [
    "pat_concept",
    "pat_data_trend",
    "pat_quant_calc",
    "pat_inquiry_control",
    "solve_multi_synthesis",
    "hops_1_d",
    "hops_2_d",
    "hops_3_d",
    "demand_quant_compare_d",
    "demand_causal_predict_d",
    "unk_entity_nl_d",
    "unk_value_nl_d",
    "unk_axis_cond_nl_d",
    "unk_relation_nl_d",
]
ALL_DIM_NAMES = BLOCK_A_NAMES + BLOCK_B_NAMES + BLOCK_C_NAMES

PRESETS: dict[str, tuple[float, float, float]] = {
    "default": (0.40, 0.30, 0.30),
    "same_std_variant": (0.00, 0.40, 0.60),
    "cross_unit_structure": (0.00, 0.30, 0.70),
    "solving_only": (0.00, 0.00, 1.00),
}


def nonlinear_scale(cnt: int) -> float:
    if cnt <= 0:
        return 0.0
    if cnt == 1:
        return 0.50
    if cnt == 2:
        return 0.80
    return 1.00


def nonlinear_scale_energy(cnt: int) -> float:
    """Energy-calibrated nonlinear scale for L2 space: squared energy = 0.50 / 0.80 / 1.00."""
    if cnt <= 0:
        return 0.0
    if cnt == 1:
        return math.sqrt(0.50)
    if cnt == 2:
        return math.sqrt(0.80)
    return 1.00


def standard_to_domain_num(std_id: str | None) -> int | None:
    """Map 2022 curriculum standard id (e.g. '10통과1-02-03') to domain_num 1..6."""
    if not std_id:
        return None
    s = std_id.strip().strip("[]")
    prefix_map = {
        "10통과1-01": 1,
        "10통과1-02": 2,
        "10통과1-03": 3,
        "10통과2-01": 4,
        "10통과2-02": 5,
        "10통과2-03": 6,
    }
    for prefix, num in prefix_map.items():
        if s.startswith(prefix):
            return num
    return None


def encode_block_a(
    primary_standard: str | list[str] | tuple[str, ...] | None,
    secondary_standards: list[str] | tuple[str, ...] | None,
    domain_raw: list[float],
    disc_raw: list[float],
    sub_weights: tuple[float, float, float] = BLOCK_A_SUB_WEIGHTS,
) -> list[float]:
    """Encode Block A (42D) as 3-tier hierarchy: standards(50%) + domain(25%) + discipline(25%).

    Option A-1 (symmetric co-primary): every primary standard in ``primary_standard``
    (single string or sequence of co-primary codes) receives weight ``1.0``; every
    secondary standard receives ``0.5`` (without lowering an existing primary ``1.0``).
    """
    std_raw = [0.0] * len(STD_CODES_31)
    if isinstance(primary_standard, str):
        p_list: list[str] = [primary_standard]
    elif primary_standard:
        p_list = [str(p) for p in primary_standard]
    else:
        p_list = []
    for p in p_list:
        p_code = p.strip().strip("[]")
        if p_code in STD_INDEX:
            std_raw[STD_INDEX[p_code]] = 1.0
    for s in secondary_standards or ():
        s_code = str(s).strip().strip("[]")
        if s_code in STD_INDEX:
            std_raw[STD_INDEX[s_code]] = max(std_raw[STD_INDEX[s_code]], 0.5)

    u_std = l2_normalize(std_raw)
    u_dom = l2_normalize(domain_raw)
    u_disc = l2_normalize(disc_raw)
    ws, wd, wc = (math.sqrt(w) for w in sub_weights)
    combined = (
        [x * ws for x in u_std]
        + [x * wd for x in u_dom]
        + [x * wc for x in u_disc]
    )
    return l2_normalize(combined)


def encode_block_b(
    fmt_table: float,
    fmt_graph: float,
    fmt_graph_complex: float,
    fmt_exp_setup: float,
    fmt_model_spatial: float,
    fmt_photo_illust: float,
    fmt_process_schema: float,
    fmt_passage: float,
    fmt_dialogue: float,
    has_same_type_multi_panel: float = 0.0,
    is_numeric_table: float = 0.0,
) -> list[float]:
    """Encode Block B (11D) with table & graph group normalization and L2 normalization."""
    has_t = fmt_table > 0.0
    has_nt = is_numeric_table > 0.0
    if has_t and has_nt:
        t_val, nt_val = math.sqrt(0.75), 0.5
    elif has_t:
        t_val, nt_val = 1.0, 0.0
    elif has_nt:
        t_val, nt_val = math.sqrt(0.75), 0.5
    else:
        t_val, nt_val = 0.0, 0.0

    has_g = fmt_graph > 0.0
    has_cg = fmt_graph_complex > 0.0
    if has_g and has_cg:
        g_val, cg_val = DAMP, DAMP
    elif has_g:
        g_val, cg_val = 1.0, 0.0
    elif has_cg:
        g_val, cg_val = DAMP, DAMP
    else:
        g_val, cg_val = 0.0, 0.0

    raw_b = [
        t_val,
        nt_val,
        g_val,
        cg_val,
        float(fmt_exp_setup),
        float(fmt_model_spatial),
        float(fmt_photo_illust),
        float(fmt_process_schema),
        float(fmt_passage) * DAMP,
        float(fmt_dialogue),
        float(has_same_type_multi_panel) * DAMP,
    ]
    return l2_normalize(raw_b)


def encode_block_c(
    primary_pattern_4way: str | None,
    solve_multi_synthesis: float,
    reasoning_hops: int | None,
    demand_quant_compare: float,
    demand_causal_predict: float,
    unk_entity_cnt: int,
    unk_value_cnt: int,
    unk_axis_cond_cnt: int,
    unk_relation_cnt: int,
) -> list[float]:
    """Encode Block C (14D) with Balanced Independent Weights (`BalInd`, C-Opt1).

    Preserves 4-way pattern & multi-synthesis clustering while removing double shrinkage on unknowns:
      - pattern (4D): 0.85
      - solve_multi_synthesis (1D): 1/sqrt(2) (independent)
      - hops (3D): 1/sqrt(2)
      - demand (2D): 0.60 each (independent)
      - unknowns (4D): nonlinear_scale (0 / 0.5 / 0.8 / 1.0, un-damped)
    """
    pat_vec = [0.85 if primary_pattern_4way == p else 0.0 for p in PATTERNS]
    hops_vec = [DAMP if reasoning_hops == k else 0.0 for k in (1, 2, 3)]
    s_val = float(solve_multi_synthesis) * DAMP
    q_val = float(demand_quant_compare) * 0.60
    c_val = float(demand_causal_predict) * 0.60
    unk_vec = [
        nonlinear_scale(int(unk_entity_cnt)),
        nonlinear_scale(int(unk_value_cnt)),
        nonlinear_scale(int(unk_axis_cond_cnt)),
        nonlinear_scale(int(unk_relation_cnt)),
    ]
    raw_c = pat_vec + [s_val] + hops_vec + [q_val, c_val] + unk_vec
    return l2_normalize(raw_c)


def encode_spec_to_blocks(spec: dict) -> tuple[list[float], list[float], list[float]]:
    """Encode a target item design specification dict into L2-normalized (va, vb, vc).

    Allows query-time retrieval (`search_by_spec`) without needing an existing query_id.
    """
    # Block A (42D): 3-tier hierarchy (standards 50% : domain 25% : discipline 25%)
    # Option A-1: supports both single `primary_standard` and multi `primary_standards`
    p_stds_raw = spec.get("primary_standards")
    if p_stds_raw is None:
        p_stds_raw = [spec["primary_standard"]] if spec.get("primary_standard") else []
    elif isinstance(p_stds_raw, str):
        p_stds_raw = [p_stds_raw]
    p_codes = [str(p).strip().strip("[]") for p in p_stds_raw if str(p).strip()]

    sec_stds_raw = spec.get("secondary_standards")
    if sec_stds_raw is None:
        sec_stds_raw = [spec["secondary_standard"]] if spec.get("secondary_standard") else []
    elif isinstance(sec_stds_raw, str):
        sec_stds_raw = [sec_stds_raw]
    sec_codes = [str(s).strip().strip("[]") for s in sec_stds_raw if str(s).strip()]

    prim_doms: set[int] = set()
    if spec.get("domain_num"):
        prim_doms.add(int(spec["domain_num"]))
    for p in p_codes:
        pd = standard_to_domain_num(p)
        if pd:
            prim_doms.add(pd)
    sec_doms: set[int] = set()
    if spec.get("secondary_domain_num"):
        sec_doms.add(int(spec["secondary_domain_num"]))
    for s in sec_codes:
        sd = standard_to_domain_num(s)
        if sd:
            sec_doms.add(sd)
    if spec.get("disciplines") is not None:
        discs = set(spec.get("disciplines") or ())
    else:
        discs = {d for p in p_codes for d in STD_TO_DISC.get(p, ())}
    if any(p.startswith("10통과2-03") for p in p_codes):
        discs.add("2-03")
    if spec.get("secondary_disciplines") is not None:
        sec_discs = set(spec.get("secondary_disciplines") or ())
    else:
        sec_discs = {d for s in sec_codes for d in STD_TO_DISC.get(s, ())}
    if any(s.startswith("10통과2-03") for s in sec_codes):
        sec_discs.add("2-03")
    dom_raw = [
        (1.0 if i in prim_doms else 0.0) + (0.5 if i in sec_doms else 0.0)
        for i in range(1, 7)
    ]
    disc_raw = [
        (1.0 if d in discs else 0.0) + (0.5 if d in sec_discs else 0.0)
        for d in DISCIPLINES
    ]
    va = encode_block_a(p_codes, sec_codes, dom_raw, disc_raw)

    # Block B (11D): supports both v2 English keys and Korean aliases in `formats`
    fmts = set(spec.get("formats") or ())
    vb = encode_block_b(
        fmt_table=float(spec.get("fmt_table", spec.get("fmt_표", int(bool(fmts & {"table", "표", "numeric_table", "수치표"}))))),
        is_numeric_table=float(
            spec.get(
                "is_numeric_table",
                spec.get("fmt_table_numeric", int(bool(fmts & {"numeric_table", "수치표"}))),
            )
        ),
        fmt_graph=float(spec.get("fmt_graph", spec.get("fmt_그래프", int(bool(fmts & {"graph", "그래프"}))))),
        fmt_graph_complex=float(
            spec.get(
                "fmt_graph_complex",
                spec.get(
                    "is_multi_axis_graph",
                    int(bool(fmts & {"graph_complex", "복합그래프", "다축그래프", "is_multi_axis_graph"})),
                ),
            )
        ),
        fmt_exp_setup=float(spec.get("fmt_exp_setup", spec.get("fmt_실험도", int(bool(fmts & {"exp_setup", "실험도"}))))),
        fmt_model_spatial=float(
            spec.get("fmt_model_spatial", spec.get("fmt_모식도", int(bool(fmts & {"model_spatial", "모식도"}))))
        ),
        fmt_photo_illust=float(
            spec.get("fmt_photo_illust", int(bool(fmts & {"photo_illust", "사진", "삽화"})))
        ),
        fmt_process_schema=float(
            spec.get("fmt_process_schema", int(bool(fmts & {"process_schema", "흐름도"})))
        ),
        fmt_passage=float(
            spec.get("fmt_passage", spec.get("fmt_글", int(bool(fmts & {"passage", "지문", "글"}))))
        ),
        fmt_dialogue=float(spec.get("fmt_dialogue", spec.get("fmt_대화", int(bool(fmts & {"dialogue", "대화"}))))),
        has_same_type_multi_panel=float(spec.get("has_same_type_multi_panel", 0)),
    )

    # Block C (14D): Sub-Block Quota energy balancing (Option 1-2)
    hops = int(spec["reasoning_hops"]) if spec.get("reasoning_hops") is not None else None
    vc = encode_block_c(
        primary_pattern_4way=spec.get("primary_pattern_4way"),
        solve_multi_synthesis=float(spec.get("solve_multi_synthesis", 0)),
        reasoning_hops=hops,
        demand_quant_compare=float(spec.get("demand_quant_compare", 0)),
        demand_causal_predict=float(spec.get("demand_causal_predict", 0)),
        unk_entity_cnt=int(spec.get("unk_entity_cnt", 0)),
        unk_value_cnt=int(spec.get("unk_value_cnt", 0)),
        unk_axis_cond_cnt=int(spec.get("unk_axis_cond_cnt", 0)),
        unk_relation_cnt=int(spec.get("unk_relation_cnt", 0)),
    )
    return va, vb, vc


def _apply_kice_floor(
    scored: list[tuple[float, dict]], top_k: int, ensure_kice_min: int
) -> list[tuple[float, dict]]:
    """Ensure at least `ensure_kice_min` kice2028 items appear in top_k when available."""
    top = list(scored[:top_k])
    if ensure_kice_min <= 0 or not top:
        return top
    kice_in_top = [x for x in top if str(x[1].get("dataset", "")).startswith("kice")]
    need = min(ensure_kice_min, top_k) - len(kice_in_top)
    if need <= 0:
        return top
    extra_kice = [
        x for x in scored[top_k:] if str(x[1].get("dataset", "")).startswith("kice")
    ][:need]
    if not extra_kice:
        return top
    # Replace lowest-scoring non-kice entries in top
    non_kice_idxs = [
        idx
        for idx, x in enumerate(top)
        if not str(x[1].get("dataset", "")).startswith("kice")
    ]
    for kice_item, rep_idx in zip(extra_kice, reversed(non_kice_idxs)):
        top[rep_idx] = kice_item
    top.sort(key=lambda x: x[0], reverse=True)
    return top


def l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return [0.0 for _ in vec]
    return [round(x / norm, 6) for x in vec]


def combine_blocks(
    va: list[float], vb: list[float], vc: list[float], weights: tuple[float, float, float]
) -> list[float]:
    wa, wb, wc = (math.sqrt(w) for w in weights)
    return [
        *(round(x * wa, 6) for x in va),
        *(round(x * wb, 6) for x in vb),
        *(round(x * wc, 6) for x in vc),
    ]


def unwrap_question_obj(raw_q: dict) -> dict:
    """Unwrap nested item wrapper dicts so question_json always has top-level stem/bogi/choices."""
    if (
        isinstance(raw_q, dict)
        and "question" in raw_q
        and isinstance(raw_q["question"], dict)
        and "stem" not in raw_q
    ):
        return raw_q["question"]
    return raw_q


def classify_choice_format(q: dict) -> tuple[int, int, str]:
    q = unwrap_question_obj(q)
    stem = q.get("stem") or ""
    ch_str = " ".join(str(c) for c in (q.get("choices") or []))
    is_bogi = int(bool(q.get("bogi")))
    is_stu = int(
        (not is_bogi)
        and (
            "옳은 학생" in stem
            or "A, B, C" in ch_str
            or "학생 A" in ch_str
        )
    )
    if is_bogi:
        cat = "bogi_gnd_only"
    elif is_stu:
        cat = "students_choice_only"
    else:
        cat = "single_5choice_other"
    return is_bogi, is_stu, cat


def build_vectors_and_db(
    tags_jsonl: Path,
    format_tags_jsonl: Path,
    out_json: Path,
    out_db: Path,
) -> None:
    raw_fv = json.loads(V1_RAW_JSON.read_text(encoding="utf-8"))
    raw_map = {item["id"]: item["features"] for item in raw_fv["items"]}

    fmt_tags_map: dict[str, dict] = {}
    with format_tags_jsonl.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            fmt_tags_map[rec["id"]] = rec

    tags_map: dict[str, dict] = {}
    with tags_jsonl.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            tags_map[rec["id"]] = rec

    con_ro = sqlite3.connect(f"file:{V1_DB}?mode=ro", uri=True)
    con_ro.row_factory = sqlite3.Row
    standards = [dict(r) for r in con_ro.execute("SELECT * FROM standards ORDER BY id").fetchall()]
    questions = [dict(r) for r in con_ro.execute("SELECT * FROM questions ORDER BY id").fetchall()]
    v1_fv_meta = {
        r["id"]: dict(r)
        for r in con_ro.execute(
            "SELECT id, primary_standard FROM fair_vectors"
        ).fetchall()
    }
    con_ro.close()

    missing_c = [q["id"] for q in questions if q["id"] not in tags_map]
    if missing_c:
        raise ValueError(f"Missing {len(missing_c)} items in {tags_jsonl}: {missing_c[:5]}")
    missing_b = [q["id"] for q in questions if q["id"] not in fmt_tags_map]
    if missing_b:
        raise ValueError(f"Missing {len(missing_b)} items in {format_tags_jsonl}: {missing_b[:5]}")

    db_std_ids = tuple(r["id"] for r in standards)
    if db_std_ids != STD_CODES_31:
        raise ValueError(f"STD_CODES_31 mismatch with standards table: {len(db_std_ids)} vs {len(STD_CODES_31)}")

    items_out: list[dict] = []
    for q_row in questions:
        qid = q_row["id"]
        rf = raw_map[qid]
        tg = tags_map[qid]
        tf = tg["features"]
        q_obj = unwrap_question_obj(json.loads(q_row["question_json"]))
        q_row["question_json"] = json.dumps(q_obj, ensure_ascii=False)
        is_bogi, is_stu, ch_cat = classify_choice_format(q_obj)
        meta = v1_fv_meta[qid]

        # Block A (42D — 3-tier hierarchy: standards 50% : domain 25% : discipline 25%)
        # Option A-1 (symmetric co-primary): all standards in standard_ids_json receive 1.0
        # across 31D standards, 6D domains, and 5D disciplines.
        prim_stds: list[str] = []
        if q_row.get("standard_ids_json"):
            prim_stds = [
                str(s).strip().strip("[]")
                for s in json.loads(q_row["standard_ids_json"])
                if str(s).strip()
            ]
        if not prim_stds and meta["primary_standard"]:
            prim_stds = [meta["primary_standard"].strip().strip("[]")]

        sec_stds: list[str] = []
        if q_row.get("secondary_standard_ids_json"):
            sec_stds = [
                str(s).strip().strip("[]")
                for s in json.loads(q_row["secondary_standard_ids_json"])
                if str(s).strip()
            ]
        has_secondary_std = int(bool(sec_stds) or float(rf["has_secondary_std"]) > 0.0)
        prim_doms = {d for p in prim_stds if (d := standard_to_domain_num(p)) is not None}
        sec_doms = {d for s in sec_stds if (d := standard_to_domain_num(s)) is not None}
        dom_raw = [
            (1.0 if i in prim_doms else 0.0) + (0.5 if i in sec_doms else 0.0)
            for i in range(1, 7)
        ]
        p_is_203 = 1.0 if any(p.startswith("10통과2-03") for p in prim_stds) else 0.0
        s_is_203 = 1.0 if any(s.startswith("10통과2-03") for s in sec_stds) else 0.0
        disc_raw = [
            float(rf[f"disc_{d}"]) + 0.5 * float(rf[f"sec_disc_{d}"])
            for d in ("물", "화", "생", "지")
        ] + [p_is_203 + 0.5 * s_is_203]
        va = encode_block_a(prim_stds, sec_stds, dom_raw, disc_raw)

        # Block B (11D — Domain-Agnostic Visual Grammar + Table/Graph Group-Norm + Multi-Panel, List-First v2)
        ft = fmt_tags_map[qid]
        vb = encode_block_b(
            fmt_table=float(ft["fmt_table"]),
            is_numeric_table=float(ft["is_numeric_table"]),
            fmt_graph=float(ft["fmt_graph"]),
            fmt_graph_complex=float(ft["fmt_graph_complex"]),
            fmt_exp_setup=float(ft["fmt_exp_setup"]),
            fmt_model_spatial=float(ft["fmt_model_spatial"]),
            fmt_photo_illust=float(ft["fmt_photo_illust"]),
            fmt_process_schema=float(ft["fmt_process_schema"]),
            fmt_passage=float(ft["fmt_passage"]),
            fmt_dialogue=float(ft["fmt_dialogue"]),
            has_same_type_multi_panel=float(ft["has_same_type_multi_panel"]),
        )
        has_figure = int(bool(q_obj.get("has_figure")))
        visual_grade = str(q_obj.get("visual_grade") or "NONE")
        figure_count = len(q_obj.get("figure_refs") or [])

        # Block C (14D — Sub-Block Quota energy balancing, Option 1-2)
        vc = encode_block_c(
            primary_pattern_4way=tg["primary_pattern_4way"],
            solve_multi_synthesis=float(tg["solve_multi_synthesis"]),
            reasoning_hops=int(tg["reasoning_hops"]),
            demand_quant_compare=float(tg["demand_quant_compare"]),
            demand_causal_predict=float(tg["demand_causal_predict"]),
            unk_entity_cnt=int(tg["unk_entity_cnt"]),
            unk_value_cnt=int(tg["unk_value_cnt"]),
            unk_axis_cond_cnt=int(tg["unk_axis_cond_cnt"]),
            unk_relation_cnt=int(tg["unk_relation_cnt"]),
        )
        vec_default = combine_blocks(va, vb, vc, PRESETS["default"])

        dom_num = next((i for i in range(1, 7) if float(rf[f"domain_oh_{i}"]) > 0), None)
        items_out.append(
            {
                "id": qid,
                "dataset": q_row["dataset"],
                "primary_standard": meta["primary_standard"],
                "domain_num": dom_num,
                "has_secondary_std": has_secondary_std,
                "vector_schema": "v2_67d",
                "vector": vec_default,
                "block_a": va,
                "block_b": vb,
                "block_c": vc,
                "has_figure": has_figure,
                "visual_grade": visual_grade,
                "figure_count": figure_count,
                "fmt_table": int(ft["fmt_table"]),
                "fmt_graph": int(ft["fmt_graph"]),
                "fmt_graph_complex": int(ft["fmt_graph_complex"]),
                "fmt_exp_setup": int(ft["fmt_exp_setup"]),
                "fmt_model_spatial": int(ft["fmt_model_spatial"]),
                "fmt_photo_illust": int(ft["fmt_photo_illust"]),
                "fmt_process_schema": int(ft["fmt_process_schema"]),
                "fmt_passage": int(ft["fmt_passage"]),
                "fmt_dialogue": int(ft["fmt_dialogue"]),
                "panel_count": int(ft["panel_count"]),
                "is_multi_panel": int(ft["is_multi_panel"]),
                "has_same_type_multi_panel": int(ft["has_same_type_multi_panel"]),
                "is_numeric_table": int(ft["is_numeric_table"]),
                "materials_list": ft["materials_list"],
                "format_reason": ft.get("reason", ""),
                "is_bogi_gnd": is_bogi,
                "is_students_choice": is_stu,
                "choice_format_cat": ch_cat,
                "primary_pattern_4way": tg["primary_pattern_4way"],
                "solve_multi_synthesis": tg["solve_multi_synthesis"],
                "reasoning_hops": tg["reasoning_hops"],
                "demand_quant_compare": tg["demand_quant_compare"],
                "demand_causal_predict": tg["demand_causal_predict"],
                "masking_mode": tg["masking_mode"],
                "puzzle_tier": tg["puzzle_tier"],
                "unk_entity_cnt": tg["unk_entity_cnt"],
                "unk_value_cnt": tg["unk_value_cnt"],
                "unk_axis_cond_cnt": tg["unk_axis_cond_cnt"],
                "unk_relation_cnt": tg["unk_relation_cnt"],
                "unk_diversity_norm": tg["unk_diversity_norm"],
                "matching_strength": tg["matching_strength"],
                "unk_details": tg["unk_details"],
                "solving_reason": tg["reason"],
            }
        )

    out_json.write_text(
        json.dumps(
            {
                "schema": "v2_67d",
                "default_weights": {"content": 0.40, "format": 0.30, "solving": 0.30},
                "block_a_sub_weights": {"standard": 0.50, "domain": 0.25, "discipline": 0.25},
                "presets": PRESETS,
                "slices": {"block_a": [0, 42], "block_b": [42, 53], "block_c": [53, 67]},
                "dim_names": ALL_DIM_NAMES,
                "count": len(items_out),
                "items": items_out,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    if out_db.exists():
        out_db.unlink()
    con = sqlite3.connect(out_db)
    con.execute("PRAGMA foreign_keys = ON")

    # Copy standards and questions schemas verbatim from v1
    con_ro = sqlite3.connect(f"file:{V1_DB}?mode=ro", uri=True)
    for tbl in ("standards", "questions"):
        ddl = con_ro.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (tbl,)
        ).fetchone()[0]
        con.execute(ddl)
    con_ro.close()

    std_cols = list(standards[0].keys())
    con.executemany(
        f"INSERT INTO standards ({','.join(std_cols)}) VALUES ({','.join('?'*len(std_cols))})",
        [[r[c] for c in std_cols] for r in standards],
    )
    q_cols = list(questions[0].keys())
    con.executemany(
        f"INSERT INTO questions ({','.join(q_cols)}) VALUES ({','.join('?'*len(q_cols))})",
        [[r[c] for c in q_cols] for r in questions],
    )

    con.execute(
        """
        CREATE TABLE fair_vectors (
            id TEXT PRIMARY KEY REFERENCES questions(id),
            dataset TEXT NOT NULL,
            primary_standard TEXT REFERENCES standards(id),
            domain_num INTEGER,
            has_secondary_std INTEGER NOT NULL,
            vector_schema TEXT NOT NULL,
            vector_json TEXT NOT NULL,
            block_a_json TEXT NOT NULL,
            block_b_json TEXT NOT NULL,
            block_c_json TEXT NOT NULL,
            has_figure INTEGER NOT NULL,
            visual_grade TEXT NOT NULL,
            figure_count INTEGER NOT NULL,
            fmt_table INTEGER NOT NULL,
            fmt_graph INTEGER NOT NULL,
            fmt_graph_complex INTEGER NOT NULL,
            fmt_exp_setup INTEGER NOT NULL,
            fmt_model_spatial INTEGER NOT NULL,
            fmt_photo_illust INTEGER NOT NULL,
            fmt_process_schema INTEGER NOT NULL,
            fmt_passage INTEGER NOT NULL,
            fmt_dialogue INTEGER NOT NULL,
            panel_count INTEGER NOT NULL,
            is_multi_panel INTEGER NOT NULL,
            has_same_type_multi_panel INTEGER NOT NULL,
            is_numeric_table INTEGER NOT NULL,
            materials_list_json TEXT NOT NULL,
            format_reason TEXT,
            is_bogi_gnd INTEGER NOT NULL,
            is_students_choice INTEGER NOT NULL,
            choice_format_cat TEXT NOT NULL,
            primary_pattern_4way TEXT NOT NULL,
            solve_multi_synthesis INTEGER NOT NULL,
            reasoning_hops INTEGER NOT NULL,
            demand_quant_compare INTEGER NOT NULL,
            demand_causal_predict INTEGER NOT NULL,
            masking_mode TEXT NOT NULL,
            puzzle_tier TEXT NOT NULL,
            unk_entity_cnt INTEGER NOT NULL,
            unk_value_cnt INTEGER NOT NULL,
            unk_axis_cond_cnt INTEGER NOT NULL,
            unk_relation_cnt INTEGER NOT NULL,
            unk_diversity_norm REAL NOT NULL,
            matching_strength REAL NOT NULL,
            unk_details_json TEXT NOT NULL,
            solving_reason TEXT
        )
        """
    )
    con.executemany(
        f"INSERT INTO fair_vectors VALUES ({','.join('?' * 46)})",
        [
            (
                x["id"],
                x["dataset"],
                x["primary_standard"],
                x["domain_num"],
                x["has_secondary_std"],
                x["vector_schema"],
                json.dumps(x["vector"]),
                json.dumps(x["block_a"]),
                json.dumps(x["block_b"]),
                json.dumps(x["block_c"]),
                x["has_figure"],
                x["visual_grade"],
                x["figure_count"],
                x["fmt_table"],
                x["fmt_graph"],
                x["fmt_graph_complex"],
                x["fmt_exp_setup"],
                x["fmt_model_spatial"],
                x["fmt_photo_illust"],
                x["fmt_process_schema"],
                x["fmt_passage"],
                x["fmt_dialogue"],
                x["panel_count"],
                x["is_multi_panel"],
                x["has_same_type_multi_panel"],
                x["is_numeric_table"],
                json.dumps(x["materials_list"], ensure_ascii=False),
                x["format_reason"],
                x["is_bogi_gnd"],
                x["is_students_choice"],
                x["choice_format_cat"],
                x["primary_pattern_4way"],
                x["solve_multi_synthesis"],
                x["reasoning_hops"],
                x["demand_quant_compare"],
                x["demand_causal_predict"],
                x["masking_mode"],
                x["puzzle_tier"],
                x["unk_entity_cnt"],
                x["unk_value_cnt"],
                x["unk_axis_cond_cnt"],
                x["unk_relation_cnt"],
                x["unk_diversity_norm"],
                x["matching_strength"],
                json.dumps(x["unk_details"], ensure_ascii=False),
                x["solving_reason"],
            )
            for x in items_out
        ],
    )

    con.execute(
        """
        CREATE VIEW v_items_full AS
        SELECT
            q.*,
            fv.primary_standard,
            fv.domain_num,
            fv.has_secondary_std,
            fv.vector_schema,
            fv.vector_json,
            fv.block_a_json,
            fv.block_b_json,
            fv.block_c_json,
            fv.has_figure,
            fv.visual_grade,
            fv.figure_count,
            fv.fmt_table,
            fv.fmt_graph,
            fv.fmt_graph_complex,
            fv.fmt_exp_setup,
            fv.fmt_model_spatial,
            fv.fmt_photo_illust,
            fv.fmt_process_schema,
            fv.fmt_passage,
            fv.fmt_dialogue,
            fv.panel_count,
            fv.is_multi_panel,
            fv.has_same_type_multi_panel,
            fv.is_numeric_table,
            fv.materials_list_json,
            fv.format_reason,
            fv.is_bogi_gnd,
            fv.is_students_choice,
            fv.choice_format_cat,
            fv.primary_pattern_4way,
            fv.solve_multi_synthesis,
            fv.reasoning_hops,
            fv.demand_quant_compare,
            fv.demand_causal_predict,
            fv.masking_mode,
            fv.puzzle_tier,
            fv.unk_entity_cnt,
            fv.unk_value_cnt,
            fv.unk_axis_cond_cnt,
            fv.unk_relation_cnt,
            fv.unk_diversity_norm,
            fv.matching_strength,
            fv.unk_details_json,
            fv.solving_reason,
            s.domain_name AS standard_domain_name,
            s.standard_text AS standard_description
        FROM questions q
        JOIN fair_vectors fv ON q.id = fv.id
        LEFT JOIN standards s ON fv.primary_standard = s.id
        """
    )
    con.commit()
    fk_err = con.execute("PRAGMA foreign_key_check").fetchall()
    con.close()
    if fk_err:
        raise RuntimeError(f"FK check failed: {fk_err}")
    print(f"Built {out_json} & {out_db} ({len(items_out)} items, FK check OK)")


def _score_candidates(
    qa: list[float],
    qb: list[float],
    qc: list[float],
    cand_rows: list[dict],
    weights: tuple[float, float, float],
    top_k: int,
    ensure_kice_min: int = 0,
) -> list[tuple[float, dict]]:
    q_vec = combine_blocks(qa, qb, qc, weights)
    q_norm = math.sqrt(sum(x * x for x in q_vec)) or 1.0
    scored: list[tuple[float, dict]] = []
    for r in cand_rows:
        ca, cb, cc = (json.loads(r[c]) for c in ("block_a_json", "block_b_json", "block_c_json"))
        c_vec = combine_blocks(ca, cb, cc, weights)
        c_norm = math.sqrt(sum(x * x for x in c_vec)) or 1.0
        cos = sum(x * y for x, y in zip(q_vec, c_vec)) / (q_norm * c_norm)
        scored.append((round(cos, 4), r))
    scored.sort(key=lambda x: x[0], reverse=True)
    return _apply_kice_floor(scored, top_k, ensure_kice_min)


def search_knn(
    db_path: Path,
    query_id: str,
    top_k: int = 3,
    preset: str = "default",
    weights: tuple[float, float, float] | None = None,
    where_sql: str = "",
    params: tuple = (),
    ensure_kice_min: int = 0,
) -> list[tuple[float, dict]]:
    """Query-time block-weighted cosine k-NN search by existing item ID."""
    w = weights if weights is not None else PRESETS[preset]
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    q_row = con.execute(
        "SELECT block_a_json, block_b_json, block_c_json FROM fair_vectors WHERE id = ?",
        (query_id,),
    ).fetchone()
    if not q_row:
        con.close()
        raise KeyError(f"Query ID not found: {query_id}")
    qa, qb, qc = (json.loads(q_row[c]) for c in ("block_a_json", "block_b_json", "block_c_json"))

    sql = "SELECT * FROM v_items_full WHERE id != ?"
    if where_sql:
        sql += f" AND ({where_sql})"
    cand_rows = [dict(r) for r in con.execute(sql, (query_id, *params)).fetchall()]
    con.close()
    return _score_candidates(qa, qb, qc, cand_rows, w, top_k, ensure_kice_min)


def search_by_spec(
    db_path: Path,
    spec: dict,
    top_k: int = 3,
    preset: str = "default",
    weights: tuple[float, float, float] | None = None,
    where_sql: str = "",
    params: tuple = (),
    ensure_kice_min: int = 0,
) -> list[tuple[float, dict]]:
    """Query-time block-weighted cosine k-NN search from a virtual target design spec.

    Provides soft-fallback retrieval even when strict SQL filters would return 0 rows.
    """
    w = weights if weights is not None else PRESETS[preset]
    qa, qb, qc = encode_spec_to_blocks(spec)
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    sql = "SELECT * FROM v_items_full"
    if where_sql:
        sql += f" WHERE ({where_sql})"
    cand_rows = [dict(r) for r in con.execute(sql, params).fetchall()]
    con.close()
    return _score_candidates(qa, qb, qc, cand_rows, w, top_k, ensure_kice_min)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build v2 66D vectors and unified_v2_287.db")
    parser.add_argument("--tags", default=str(V2_DIR / "solving_tags_v2_287.jsonl"))
    parser.add_argument("--format-tags", default=str(V2_FMT_TAGS_JSONL))
    parser.add_argument("--out-json", default=str(V2_DIR / "fair_vectors_v2_287.json"))
    parser.add_argument("--out-db", default=str(V2_DIR / "unified_v2_287.db"))
    args = parser.parse_args()
    build_vectors_and_db(
        Path(args.tags), Path(args.format_tags), Path(args.out_json), Path(args.out_db)
    )


if __name__ == "__main__":
    main()
