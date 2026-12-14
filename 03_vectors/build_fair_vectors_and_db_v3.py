#!/usr/bin/env python3
"""Build v3 839D fair vectors (820D Block A' + 8D Block B' + 11D Block C') and unified_v3_287.db.

Reads v2 files (C:\\Data\\Archive\\datasets_history\\vectors_legacy_20261212\\v2\\) and Phase 4 master
(C:\\Data\\block_bc_audit\\master_287_v3_19d.json) strictly Read-Only.
Writes only under C:\\Data\\03_vectors\\.
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

V3_DIR = Path(__file__).resolve().parent
DATA_ROOT = V3_DIR.parent
V2_DIR = DATA_ROOT / "Archive" / "datasets_history" / "vectors_legacy_20261212" / "v2"

V2_DB = V2_DIR / "unified_v2_287.db"
V2_JSON = V2_DIR / "fair_vectors_v2_287.json"
MASTER_V3_JSON = DATA_ROOT / "block_bc_audit" / "master_287_v3_19d.json"
DCI_CLUSTERS_JSON = DATA_ROOT / "block_a_prime_eval" / "block_a_final_clusters.json"
SP_CLUSTERS_JSON = DATA_ROOT / "sp_eval" / "sp_final_clusters.json"

OUT_JSON = V3_DIR / "fair_vectors_v3_287.json"
OUT_DB = V3_DIR / "unified_v3_287.db"

BLOCK_B_V3_NAMES: list[str] = [
    "b_table",
    "b_graph",
    "b_exp_setup",
    "b_model_spatial",
    "b_process_schema",
    "b_photo_illust",
    "b_text_narrative",
    "b_multi_panel",
]

BLOCK_C_V3_NAMES: list[str] = [
    "c_pat_direct_concept",
    "c_pat_entity_matching",
    "c_pat_causal_mech",
    "c_pat_data_trend",
    "c_pat_quant_calc",
    "c_pat_inquiry_design",
    "c_hops_1",
    "c_hops_2",
    "c_hops_3",
    "c_cross_panel_link",
    "c_hidden_masking",
]

PRESETS: dict[str, tuple[float, float, float]] = {
    "default": (0.40, 0.30, 0.30),
    "same_std_variant": (0.00, 0.40, 0.60),
    "cross_unit_structure": (0.00, 0.30, 0.70),
    "solving_only": (0.00, 0.00, 1.00),
}


def l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        raise ValueError(f"Zero-norm vector encountered: {vec}")
    return [round(v / norm, 6) for v in vec]


def combine_blocks(
    va: list[float],
    vb: list[float],
    vc: list[float],
    weights: tuple[float, float, float] = PRESETS["default"],
) -> list[float]:
    wa, wb, wc = weights
    sa, sb, sc = math.sqrt(wa), math.sqrt(wb), math.sqrt(wc)
    return (
        [round(x * sa, 6) for x in va]
        + [round(x * sb, 6) for x in vb]
        + [round(x * sc, 6) for x in vc]
    )


def build_v3() -> None:
    V3_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load Read-Only inputs
    v2_data = json.loads(V2_JSON.read_text(encoding="utf-8"))
    a_start, a_end = v2_data["slices"]["block_a"]
    assert a_start == 0
    block_a_dim = a_end
    block_a_names: list[str] = list(v2_data["dim_names"][a_start:a_end])
    assert len(block_a_names) == block_a_dim
    all_dim_names = block_a_names + BLOCK_B_V3_NAMES + BLOCK_C_V3_NAMES
    total_dim = len(all_dim_names)
    schema_name = f"v3_{total_dim}d"
    block_a_sub_weights = v2_data.get("block_a_sub_weights", {})

    v2_item_map: dict[str, dict[str, Any]] = {it["id"]: it for it in v2_data["items"]}
    master_v3_list: list[dict[str, Any]] = json.loads(MASTER_V3_JSON.read_text(encoding="utf-8"))
    v3_map: dict[str, dict[str, Any]] = {it["id"]: it for it in master_v3_list}
    dci_doc = json.loads(DCI_CLUSTERS_JSON.read_text(encoding="utf-8")) if DCI_CLUSTERS_JSON.exists() else {"items": {}, "cluster_meta": {}}
    sp_doc = json.loads(SP_CLUSTERS_JSON.read_text(encoding="utf-8")) if SP_CLUSTERS_JSON.exists() else {"items": {}, "cluster_meta": {}}
    dci_map: dict[str, dict[str, Any]] = dci_doc.get("items", {})
    sp_map: dict[str, dict[str, Any]] = sp_doc.get("items", {})

    con_ro = sqlite3.connect(f"file:{V2_DB}?mode=ro", uri=True)
    con_ro.row_factory = sqlite3.Row
    standards = [dict(r) for r in con_ro.execute("SELECT * FROM standards ORDER BY id").fetchall()]
    questions = [dict(r) for r in con_ro.execute("SELECT * FROM questions ORDER BY id").fetchall()]
    v2_fv_rows = {
        r["id"]: dict(r)
        for r in con_ro.execute("SELECT * FROM fair_vectors ORDER BY id").fetchall()
    }
    std_ddl = con_ro.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='standards'"
    ).fetchone()[0]
    q_ddl = con_ro.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='questions'"
    ).fetchone()[0]
    con_ro.close()

    q_ids = {q["id"] for q in questions}
    assert len(standards) == 31, f"Expected 31 standards, got {len(standards)}"
    assert len(questions) == 287, f"Expected 287 questions, got {len(questions)}"
    assert q_ids == set(v3_map.keys()) == set(v2_item_map.keys()) == set(v2_fv_rows.keys()), (
        "ID set mismatch across v2 DB, v2 JSON, and master_287_v3_19d.json"
    )

    # 2. Build v3_61d items
    items_out: list[dict[str, Any]] = []
    for q_row in questions:
        qid = q_row["id"]
        v2_it = v2_item_map[qid]
        v2_fv = v2_fv_rows[qid]
        m3 = v3_map[qid]

        va = [float(x) for x in v2_it["block_a"]]
        assert len(va) == block_a_dim

        vb_raw = [float(x) for x in m3["v3_block_b"]]
        vc_raw = [float(x) for x in m3["v3_block_c"]]
        assert len(vb_raw) == 8, f"{qid}: expected 8D v3_block_b"
        assert len(vc_raw) == 11, f"{qid}: expected 11D v3_block_c"

        vb = l2_normalize(vb_raw)
        vc = l2_normalize(vc_raw)
        vec_default = combine_blocks(va, vb, vc, PRESETS["default"])
        assert len(vec_default) == total_dim

        b_flags = {name: int(round(vb_raw[i])) for i, name in enumerate(BLOCK_B_V3_NAMES)}

        items_out.append(
            {
                "id": qid,
                "dataset": q_row["dataset"],
                "primary_standard": v2_fv["primary_standard"],
                "domain_num": v2_fv["domain_num"],
                "has_secondary_std": int(v2_fv["has_secondary_std"]),
                "vector_schema": schema_name,
                "vector": vec_default,
                "block_a": va,
                "block_b": vb,
                "block_c": vc,
                "v3_block_b_raw": vb_raw,
                "v3_block_c_raw": vc_raw,
                "has_figure": int(v2_fv["has_figure"]),
                "visual_grade": v2_fv["visual_grade"],
                "figure_count": int(v2_fv["figure_count"]),
                "is_bogi_gnd": int(v2_fv["is_bogi_gnd"]),
                "is_students_choice": int(v2_fv["is_students_choice"]),
                "choice_format_cat": v2_fv["choice_format_cat"],
                **b_flags,
                "b_tags": m3["b_tags"],
                "pat_6way": m3["pat_6way"],
                "hops": int(m3["hops"]),
                "cross_panel_link": int(m3["cross_panel_link"]),
                "hidden_masking": float(m3["hidden_masking"]),
                "v3_source_batch": m3["source_batch"],
                "v3_chk": m3.get("chk", ""),
                "v3_repairs": m3.get("repairs", []),
                "v3_inv_violations": m3.get("inv_violations", []),
                "dci_primary": dci_map.get(qid, {}).get("primary", ""),
                "dci_secondary": dci_map.get(qid, {}).get("secondary", []),
                "sp_primary": sp_map.get(qid, {}).get("primary", ""),
                "sp_secondary_hint": sp_map.get(qid, {}).get("secondary_hint", {}),
            }
        )

    # 3. Write JSON mirror
    b_end = block_a_dim + 8
    c_end = b_end + 11
    OUT_JSON.write_text(
        json.dumps(
            {
                "schema": schema_name,
                "source_lineage": {
                    "block_a_source": f"01_datasets/vectors/v2/fair_vectors_v2_287.json ({block_a_dim}D, verbatim)",
                    "block_bc_source": "block_bc_audit/master_287_v3_19d.json (19D: 8D B' + 11D C')",
                    "v2_db_readonly": "01_datasets/vectors/v2/unified_v2_287.db",
                },
                "default_weights": {"content": 0.40, "format": 0.30, "solving": 0.30},
                "block_a_sub_weights": block_a_sub_weights,
                "presets": PRESETS,
                "slices": {"block_a": [0, block_a_dim], "block_b": [block_a_dim, b_end], "block_c": [b_end, c_end]},
                "dim_names": all_dim_names,
                "count": len(items_out),
                "items": items_out,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # 4. Write SQLite DB
    if OUT_DB.exists():
        OUT_DB.unlink()
    con = sqlite3.connect(OUT_DB)
    con.execute("PRAGMA foreign_keys = ON")

    con.execute(std_ddl)
    con.execute(q_ddl)

    std_cols = list(standards[0].keys())
    con.executemany(
        f"INSERT INTO standards ({','.join(std_cols)}) VALUES ({','.join('?' * len(std_cols))})",
        [[r[c] for c in std_cols] for r in standards],
    )
    q_cols = list(questions[0].keys())
    con.executemany(
        f"INSERT INTO questions ({','.join(q_cols)}) VALUES ({','.join('?' * len(q_cols))})",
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
            v3_block_b_raw_json TEXT NOT NULL,
            v3_block_c_raw_json TEXT NOT NULL,
            has_figure INTEGER NOT NULL,
            visual_grade TEXT NOT NULL,
            figure_count INTEGER NOT NULL,
            is_bogi_gnd INTEGER NOT NULL,
            is_students_choice INTEGER NOT NULL,
            choice_format_cat TEXT NOT NULL,
            b_table INTEGER NOT NULL,
            b_graph INTEGER NOT NULL,
            b_exp_setup INTEGER NOT NULL,
            b_model_spatial INTEGER NOT NULL,
            b_process_schema INTEGER NOT NULL,
            b_photo_illust INTEGER NOT NULL,
            b_text_narrative INTEGER NOT NULL,
            b_multi_panel INTEGER NOT NULL,
            b_tags_json TEXT NOT NULL,
            pat_6way TEXT NOT NULL,
            hops INTEGER NOT NULL,
            cross_panel_link INTEGER NOT NULL,
            hidden_masking REAL NOT NULL,
            v3_source_batch TEXT NOT NULL,
            v3_chk TEXT NOT NULL,
            v3_repairs_json TEXT NOT NULL,
            v3_inv_violations_json TEXT NOT NULL,
            dci_primary TEXT NOT NULL DEFAULT '',
            dci_secondary_json TEXT NOT NULL DEFAULT '[]',
            sp_primary TEXT NOT NULL DEFAULT '',
            sp_secondary_hint_json TEXT NOT NULL DEFAULT '{}'
        )
        """
    )

    fv_rows = [
        (
            it["id"],
            it["dataset"],
            it["primary_standard"],
            it["domain_num"],
            it["has_secondary_std"],
            it["vector_schema"],
            json.dumps(it["vector"], ensure_ascii=False),
            json.dumps(it["block_a"], ensure_ascii=False),
            json.dumps(it["block_b"], ensure_ascii=False),
            json.dumps(it["block_c"], ensure_ascii=False),
            json.dumps(it["v3_block_b_raw"], ensure_ascii=False),
            json.dumps(it["v3_block_c_raw"], ensure_ascii=False),
            it["has_figure"],
            it["visual_grade"],
            it["figure_count"],
            it["is_bogi_gnd"],
            it["is_students_choice"],
            it["choice_format_cat"],
            it["b_table"],
            it["b_graph"],
            it["b_exp_setup"],
            it["b_model_spatial"],
            it["b_process_schema"],
            it["b_photo_illust"],
            it["b_text_narrative"],
            it["b_multi_panel"],
            json.dumps(it["b_tags"], ensure_ascii=False),
            it["pat_6way"],
            it["hops"],
            it["cross_panel_link"],
            it["hidden_masking"],
            it["v3_source_batch"],
            it["v3_chk"],
            json.dumps(it["v3_repairs"], ensure_ascii=False),
            json.dumps(it["v3_inv_violations"], ensure_ascii=False),
            it["dci_primary"],
            json.dumps(it["dci_secondary"], ensure_ascii=False),
            it["sp_primary"],
            json.dumps(it["sp_secondary_hint"], ensure_ascii=False),
        )
        for it in items_out
    ]

    con.executemany(
        f"INSERT INTO fair_vectors VALUES ({','.join('?' * 39)})",
        fv_rows,
    )

    con.execute("CREATE INDEX idx_fv3_dataset ON fair_vectors(dataset)")
    con.execute("CREATE INDEX idx_fv3_primary_std ON fair_vectors(primary_standard)")
    con.execute("CREATE INDEX idx_fv3_pat ON fair_vectors(pat_6way)")
    con.execute("CREATE INDEX idx_fv3_hops ON fair_vectors(hops)")
    con.execute("CREATE INDEX idx_fv3_multi_panel ON fair_vectors(b_multi_panel)")
    con.execute("CREATE INDEX idx_fv3_cross ON fair_vectors(cross_panel_link)")
    con.execute("CREATE INDEX idx_fv3_mask ON fair_vectors(hidden_masking)")
    con.execute("CREATE INDEX idx_fv3_dci_primary ON fair_vectors(dci_primary)")
    con.execute("CREATE INDEX idx_fv3_sp_primary ON fair_vectors(sp_primary)")
    con.execute("CREATE INDEX idx_fv3_dci_sp ON fair_vectors(dci_primary, sp_primary)")

    con.execute("CREATE TABLE dci_clusters (dci_id TEXT PRIMARY KEY, meta_json TEXT NOT NULL)")
    con.executemany(
        "INSERT INTO dci_clusters (dci_id, meta_json) VALUES (?, ?)",
        [(k, json.dumps(v, ensure_ascii=False)) for k, v in sorted(dci_doc.get("cluster_meta", {}).items())],
    )
    con.execute("CREATE TABLE sp_clusters (sp_id TEXT PRIMARY KEY, label_ko TEXT NOT NULL, meta_json TEXT NOT NULL)")
    con.executemany(
        "INSERT INTO sp_clusters (sp_id, label_ko, meta_json) VALUES (?, ?, ?)",
        [(k, v.get("label_ko", ""), json.dumps(v, ensure_ascii=False)) for k, v in sorted(sp_doc.get("cluster_meta", {}).items())],
    )

    con.execute(
        """
        CREATE VIEW v_items_full AS
        SELECT
            q.*,
            fv.primary_standard,
            fv.domain_num,
            fv.has_secondary_std,
            fv.dci_primary,
            fv.dci_secondary_json,
            fv.sp_primary,
            fv.sp_secondary_hint_json,
            fv.vector_schema,
            fv.vector_json,
            fv.block_a_json,
            fv.block_b_json,
            fv.block_c_json,
            fv.v3_block_b_raw_json,
            fv.v3_block_c_raw_json,
            fv.has_figure,
            fv.visual_grade,
            fv.figure_count,
            fv.is_bogi_gnd,
            fv.is_students_choice,
            fv.choice_format_cat,
            fv.b_table,
            fv.b_graph,
            fv.b_exp_setup,
            fv.b_model_spatial,
            fv.b_process_schema,
            fv.b_photo_illust,
            fv.b_text_narrative,
            fv.b_multi_panel,
            fv.b_tags_json,
            fv.pat_6way,
            fv.hops,
            fv.cross_panel_link,
            fv.hidden_masking,
            fv.v3_source_batch,
            s.domain_name AS standard_domain_name,
            s.standard_text AS standard_description
        FROM questions q
        JOIN fair_vectors fv ON q.id = fv.id
        LEFT JOIN standards s ON fv.primary_standard = s.id
        """
    )

    con.commit()

    # 5. Self-verification
    fk_err = con.execute("PRAGMA foreign_key_check").fetchall()
    assert not fk_err, f"Foreign key errors: {fk_err}"
    assert con.execute("SELECT COUNT(*) FROM standards").fetchone()[0] == 31
    assert con.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 287
    assert con.execute("SELECT COUNT(*) FROM fair_vectors").fetchone()[0] == 287
    assert con.execute("SELECT COUNT(*) FROM v_items_full").fetchone()[0] == 287

    # Verify vector norms, block energies, and exact Block A preservation vs v2
    max_norm_err = 0.0
    max_e_err = 0.0
    a_diffs = 0
    for it in items_out:
        if it["block_a"] != v2_item_map[it["id"]]["block_a"]:
            a_diffs += 1
        na = sum(x * x for x in it["block_a"])
        nb = sum(x * x for x in it["block_b"])
        nc = sum(x * x for x in it["block_c"])
        ea = sum(x * x for x in it["vector"][:block_a_dim])
        eb = sum(x * x for x in it["vector"][block_a_dim:b_end])
        ec = sum(x * x for x in it["vector"][b_end:c_end])
        max_norm_err = max(max_norm_err, abs(na - 1.0), abs(nb - 1.0), abs(nc - 1.0))
        max_e_err = max(max_e_err, abs(ea - 0.40), abs(eb - 0.30), abs(ec - 0.30))

    assert a_diffs == 0, f"Block A differed from v2 on {a_diffs} items!"
    assert max_norm_err < 1e-4, f"Norm error too high: {max_norm_err}"
    assert max_e_err < 1e-4, f"Energy error too high: {max_e_err}"

    # Unique 4dp vectors
    uniq_all = len({tuple(round(x, 4) for x in it["vector"]) for it in items_out})
    uniq_kice = len({tuple(round(x, 4) for x in it["vector"]) for it in items_out if it["dataset"] == "kice2028_37"})
    uniq_mock = len({tuple(round(x, 4) for x in it["vector"]) for it in items_out if it["dataset"] == "mocks2022_250"})
    uniq_a = len({tuple(round(x, 4) for x in it["block_a"]) for it in items_out})
    uniq_b = len({tuple(round(x, 4) for x in it["block_b"]) for it in items_out})
    uniq_c = len({tuple(round(x, 4) for x in it["block_c"]) for it in items_out})

    con.close()
    print(f"SUCCESS: built {OUT_JSON} ({OUT_JSON.stat().st_size:,} B) and {OUT_DB} ({OUT_DB.stat().st_size:,} B)")
    print(f"Integrity: standards=31, questions=287, fair_vectors=287, v_items_full=287, fk_err=0, block_a_diffs=0")
    print(f"Norms/Energy: max_block_norm_err={max_norm_err:.6f}, max_energy_err={max_e_err:.6f}")
    print(f"Unique 4dp: total={uniq_all}/287 ({uniq_all/287*100:.1f}%), kice={uniq_kice}/37, mocks={uniq_mock}/250 | A={uniq_a}, B'={uniq_b}, C'={uniq_c}")


if __name__ == "__main__":
    build_v3()
