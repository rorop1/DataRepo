"""Phase 5: Export fair-preprocessed 28D JSON and build unified 287-item SQLite DB.

Inputs (Read-Only):
  - c:/Data/01_datasets/vectors/feature_vectors_287.json (287 x 47D raw matrix)
  - c:/Data/01_datasets/vectors/track_vector_results.json (Track 2 blue-ocean scores)
  - c:/Data/01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json (37)
  - c:/Data/01_datasets/mocks2022_250/processed/json/v2_3_mocks_2022.json (250)
  - c:/Data/01_datasets/kice2028_37/processed/db/pilot_kice25.db (25)
  - c:/Data/01_datasets/mocks2022_250/processed/db/mocks250.db (250)
  - c:/Data/02_curriculum/standards/standards_enriched.json (31)

Outputs:
  - c:/Data/01_datasets/vectors/fair_vectors_287.json
  - c:/Data/01_datasets/vectors/unified_287.db
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from run_extraction_variants_p3 import (
    CONTENT_SPEC,
    FORMAT_SOLVING_SPEC,
    FV_PATH,
    INV_SQRT2,
    build_fair_features,
)

VECTORS_DIR = Path(__file__).resolve().parent
DATASETS_DIR = VECTORS_DIR.parent
ROOT_DIR = DATASETS_DIR.parent

KICE_JSON = DATASETS_DIR / "kice2028_37" / "processed" / "json" / "v2_2_kice_2028_samples.json"
MOCKS_JSON = DATASETS_DIR / "mocks2022_250" / "processed" / "json" / "v2_3_mocks_2022.json"
KICE_DB = DATASETS_DIR / "kice2028_37" / "processed" / "db" / "pilot_kice25.db"
MOCKS_DB = DATASETS_DIR / "mocks2022_250" / "processed" / "db" / "mocks250.db"
TRACK_RESULTS_JSON = VECTORS_DIR / "track_vector_results.json"
STANDARDS_JSON = ROOT_DIR / "02_curriculum" / "standards" / "standards_enriched.json"

OUT_FAIR_JSON = VECTORS_DIR / "fair_vectors_287.json"
OUT_UNIFIED_DB = VECTORS_DIR / "unified_287.db"

CONTINUOUS_SPEC: list[tuple[str, float]] = [
    ("text_char_len_mm", 1.0),
    ("score_norm", 1.0),
    ("item_num_fullrange_norm", 1.0),
]

DESCRIPTIONS: dict[str, tuple[str, str, str]] = {
    "domain_fair_1": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "대단원 D1(과학의 기초) 공정 가중치"),
    "domain_fair_2": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "대단원 D2(물질과 규칙성) 공정 가중치"),
    "domain_fair_3": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "대단원 D3(시스템과 상호작용) 공정 가중치"),
    "domain_fair_4": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "대단원 D4(변화와 다양성) 공정 가중치"),
    "domain_fair_5": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "대단원 D5(환경과 에너지) 공정 가중치"),
    "domain_fair_6": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "대단원 D6(과학과 미래사회) 공정 가중치"),
    "disc_fair_물": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "물리학 교과 공정 가중치"),
    "disc_fair_화": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "화학 교과 공정 가중치"),
    "disc_fair_생": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "생명과학 교과 공정 가중치"),
    "disc_fair_지": ("content", "max(primary, 0.5*sec) + L2 norm, *1/sqrt(2)", "지구과학 교과 공정 가중치"),
    "has_secondary_std": ("content", "binary [0, 1]", "부성취기준 존재 여부"),
    "is_legacy_15_continuous": ("content", "binary [0, 1]", "2015 개정 통합과학 단원 연속성 여부"),
    "fmt_표": ("format_solving", "binary [0, 1]", "자료 형식: 표 포함 여부"),
    "fmt_그래프": ("format_solving", "binary [0, 1], *1/sqrt(2)", "자료 형식: 그래프 포함 여부"),
    "is_multi_axis_graph": ("format_solving", "binary [0, 1], *1/sqrt(2)", "자료 형식: 다축/복합 그래프 여부"),
    "fmt_모식도": ("format_solving", "binary [0, 1]", "자료 형식: 모식도/그림 포함 여부"),
    "fmt_글": ("format_solving", "binary [0, 1], *1/sqrt(2)", "자료 형식: 글/제시문 포함 여부"),
    "fmt_대화": ("format_solving", "binary [0, 1], *1/sqrt(2)", "자료 형식: 대화형 포함 여부"),
    "mat_num_table": ("format_solving", "binary [0, 1]", "원자료 성격: 수치 표 여부"),
    "mat_rel_graph": ("format_solving", "binary [0, 1]", "원자료 성격: 관계 그래프 여부"),
    "is_bogi_gnd": ("format_solving", "binary [0, 1]", "문항 구조: 보기(ㄱ,ㄴ,ㄷ) 합답형 여부"),
    "has_calculation": ("format_solving", "binary [0, 1]", "풀이 성격: 정량 계산 필요 여부"),
    "is_multi_material": ("format_solving", "binary [0, 1]", "풀이 성격: 다중 자료 통합 해석 여부"),
    "is_experiment_design": ("format_solving", "binary [0, 1]", "풀이 성격: 실험/탐구 설계 맥락 여부"),
    "has_realworld_context": ("format_solving", "binary [0, 1]", "맥락 성격: 실생활/사회적 쟁점 맥락 여부"),
    "text_char_len_mm": ("continuous", "MinMax [0, 1]", "문항 텍스트 길이 정규화"),
    "score_norm": ("continuous", "MinMax [0, 1] over [1.5, 2.5]", "배점 정규화 (관측 여부는 score_observed 게이트 참조)"),
    "item_num_fullrange_norm": ("continuous", "MinMax [0, 1] over [1, 25]", "전체 문항번호 정규화 (관측 여부는 item_num_fullrange_observed 게이트 참조)"),
}

DROPPED_RAW_FEATURES = [
    "std_code_num",
    "domain_num",
    "domain_oh_1..6",
    "sec_domain_oh_1..6",
    "disc_물/화/생/지",
    "sec_disc_물/화/생/지",
    "is_multi_std",
    "exam_oh_g1/g2/kice",
    "fig_count",
    "text_char_len",
    "score",
    "item_num_fullrange",
    "link_15_* (excluded in P2C)",
]


def load_blue_ocean_scores() -> dict[str, float]:
    """Load Track 2 blue-ocean scores keyed by item id if available."""
    if not TRACK_RESULTS_JSON.exists():
        return {}
    data = json.loads(TRACK_RESULTS_JSON.read_text(encoding="utf-8"))
    t2 = data.get("track2_blue_ocean", {})
    scores: dict[str, float] = {}
    for key in ("blue_ocean_track1_1_top10", "blue_ocean_track1_2_top12"):
        for row in t2.get(key, []):
            if "id" in row and "blue_ocean_score" in row:
                scores[row["id"]] = float(row["blue_ocean_score"])
    return scores


def load_legacy_db_rows() -> tuple[dict[str, dict], dict[str, dict]]:
    """Read legacy SQLite DBs in read-only mode without mutating them."""
    kice_rows: dict[str, dict] = {}
    mocks_rows: dict[str, dict] = {}

    for db_path, target in ((KICE_DB, kice_rows), (MOCKS_DB, mocks_rows)):
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        for row in con.execute("SELECT * FROM questions"):
            target[row["id"]] = dict(row)
        con.close()
    return kice_rows, mocks_rows


def resolve_legacy_row(item: dict, kice_rows: dict[str, dict], mocks_rows: dict[str, dict]) -> dict | None:
    src = item.get("source") or {}
    db_id = src.get("db_id")
    if db_id and db_id in mocks_rows:
        return mocks_rows[db_id]
    item_id = item["id"]
    if item_id.startswith("kice-2028-sample-"):
        q_num = item_id.split("-")[-1]
        legacy_id = f"2028학년도_수능_예시문항_평가원_Q{q_num}"
        return kice_rows.get(legacy_id)
    return None


def build_fair_json_payload() -> dict:
    raw_fv = json.loads(Path(FV_PATH).read_text(encoding="utf-8"))
    raw_items = raw_fv["items"]
    fair_items = build_fair_features(raw_items)
    blue_ocean_map = load_blue_ocean_scores()

    full_spec = CONTENT_SPEC + FORMAT_SOLVING_SPEC + CONTINUOUS_SPEC
    schema = []
    for idx, (col, weight) in enumerate(full_spec):
        block, scaling, desc = DESCRIPTIONS[col]
        schema.append(
            {
                "index": idx,
                "name": col,
                "block": block,
                "weight": round(weight, 6),
                "scaling": scaling,
                "description": desc,
            }
        )

    out_items = []
    for raw_it, fair_it in zip(raw_items, fair_items):
        f = fair_it["f"]
        rf = raw_it["features"]
        raw_meta = raw_it.get("raw", {})

        weighted_features = {col: round(float(f[col]) * w, 6) for col, w in full_spec}
        vector = [weighted_features[col] for col, _ in full_spec]
        has_fig = int(f["has_fig"])
        track = "track_1_2_with_fig" if has_fig else "track_1_1_no_fig"

        out_items.append(
            {
                "id": raw_it["id"],
                "dataset": raw_it["dataset"],
                "sub_source": raw_it.get("sub_source"),
                "meta": {
                    "track": track,
                    "has_fig": has_fig,
                    "fig_count": int(rf["fig_count"]),
                    "primary_standard": raw_meta.get("primary_standard"),
                    "standard_ids": raw_meta.get("standard_ids", []),
                    "secondary_standard_ids": raw_meta.get("secondary_standard_ids", []),
                    "score_observed": int(rf["score_observed"]),
                    "item_num_fullrange_observed": int(rf["item_num_fullrange_observed"]),
                    "raw_score": float(rf["score"]),
                    "raw_item_num_fullrange": float(rf["item_num_fullrange"]),
                    "raw_text_char_len": int(rf["text_char_len"]),
                    "blue_ocean_score": blue_ocean_map.get(raw_it["id"]),
                },
                "features": weighted_features,
                "vector": vector,
            }
        )

    return {
        "phase": "phase_5_fair_preprocessed",
        "source_phase": raw_fv.get("phase"),
        "total_items": len(out_items),
        "vector_dim": len(schema),
        "inv_sqrt2": round(INV_SQRT2, 6),
        "dropped_raw_features": DROPPED_RAW_FEATURES,
        "vector_schema": schema,
        "items": out_items,
    }


def build_unified_db(fair_payload: dict) -> None:
    kice_src = json.loads(KICE_JSON.read_text(encoding="utf-8"))
    mocks_src = json.loads(MOCKS_JSON.read_text(encoding="utf-8"))
    src_by_id = {x["id"]: x for x in (kice_src + mocks_src)}
    kice_rows, mocks_rows = load_legacy_db_rows()

    tmp_db = OUT_UNIFIED_DB.with_suffix(".db.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    con = sqlite3.connect(tmp_db)
    con.execute("PRAGMA foreign_keys = ON;")

    con.execute(
        """
        CREATE TABLE standards (
            id TEXT PRIMARY KEY,
            type TEXT,
            parent_id TEXT,
            curriculum TEXT,
            subject TEXT,
            domain_name TEXT,
            standard_code TEXT UNIQUE NOT NULL,
            standard_text TEXT NOT NULL,
            explanation TEXT,
            level_scale INTEGER,
            inquiry_activities_json TEXT NOT NULL,
            achievement_levels_json TEXT NOT NULL,
            sources_json TEXT NOT NULL,
            enrichment_meta_json TEXT NOT NULL,
            core_indicators_json TEXT NOT NULL,
            ring_concepts_json TEXT NOT NULL,
            consensus_semi_verbs_json TEXT NOT NULL,
            generation_scope_json TEXT NOT NULL,
            audit_guards_json TEXT NOT NULL
        );
        """
    )

    standards_src = json.loads(STANDARDS_JSON.read_text(encoding="utf-8"))
    for std in standards_src:
        con.execute(
            """
            INSERT INTO standards (
                id, type, parent_id, curriculum, subject, domain_name,
                standard_code, standard_text, explanation, level_scale,
                inquiry_activities_json, achievement_levels_json, sources_json,
                enrichment_meta_json, core_indicators_json, ring_concepts_json,
                consensus_semi_verbs_json, generation_scope_json, audit_guards_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                std["id"],
                std.get("type"),
                std.get("parent_id"),
                std.get("curriculum"),
                std.get("subject"),
                std.get("domain_name"),
                std["standard_code"],
                std["standard_text"],
                std.get("explanation"),
                std.get("level_scale"),
                json.dumps(std.get("inquiry_activities", []), ensure_ascii=False),
                json.dumps(std.get("achievement_levels", {}), ensure_ascii=False),
                json.dumps(std.get("sources", {}), ensure_ascii=False),
                json.dumps(std.get("enrichment_meta", {}), ensure_ascii=False),
                json.dumps(std.get("core_indicators", {}), ensure_ascii=False),
                json.dumps(std.get("ring_concepts", []), ensure_ascii=False),
                json.dumps(std.get("consensus_semi_verbs", []), ensure_ascii=False),
                json.dumps(std.get("generation_scope", {}), ensure_ascii=False),
                json.dumps(std.get("audit_guards", {}), ensure_ascii=False),
            ),
        )

    con.execute(
        """
        CREATE TABLE questions (
            id TEXT PRIMARY KEY,
            dataset TEXT NOT NULL,
            sub_source TEXT,
            legacy_db_id TEXT,
            exam_id TEXT,
            q_num INTEGER,
            source_pdf TEXT,
            image_path TEXT,
            raw_text TEXT,
            content_area TEXT,
            behavior_area TEXT,
            item_type TEXT,
            score REAL,
            verified INTEGER,
            standard_ids_json TEXT NOT NULL,
            secondary_standard_ids_json TEXT NOT NULL,
            question_json TEXT NOT NULL,
            answer_json TEXT,
            intent TEXT,
            explanation TEXT,
            source_meta_json TEXT
        );
        """
    )

    schema_cols = [s["name"] for s in fair_payload["vector_schema"]]
    vec_col_defs = ",\n            ".join(f'"{c}" REAL NOT NULL' for c in schema_cols)
    con.execute(
        f"""
        CREATE TABLE fair_vectors (
            id TEXT PRIMARY KEY REFERENCES questions(id),
            track TEXT NOT NULL,
            has_fig INTEGER NOT NULL,
            fig_count INTEGER NOT NULL,
            primary_standard TEXT REFERENCES standards(id),
            score_observed INTEGER NOT NULL,
            item_num_fullrange_observed INTEGER NOT NULL,
            raw_score REAL NOT NULL,
            raw_item_num_fullrange REAL NOT NULL,
            raw_text_char_len INTEGER NOT NULL,
            blue_ocean_score REAL,
            {vec_col_defs},
            vector_json TEXT NOT NULL,
            meta_json TEXT NOT NULL
        );
        """
    )

    con.execute(
        """
        CREATE TABLE vector_schema (
            dim_index INTEGER PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            block TEXT NOT NULL,
            weight REAL NOT NULL,
            scaling TEXT NOT NULL,
            description TEXT NOT NULL
        );
        """
    )

    for s in fair_payload["vector_schema"]:
        con.execute(
            "INSERT INTO vector_schema (dim_index, name, block, weight, scaling, description) VALUES (?, ?, ?, ?, ?, ?)",
            (s["index"], s["name"], s["block"], s["weight"], s["scaling"], s["description"]),
        )

    for fv_item in fair_payload["items"]:
        qid = fv_item["id"]
        src = src_by_id[qid]
        leg = resolve_legacy_row(src, kice_rows, mocks_rows)
        src_meta = src.get("source") or {}

        con.execute(
            """
            INSERT INTO questions (
                id, dataset, sub_source, legacy_db_id, exam_id, q_num, source_pdf,
                image_path, raw_text, content_area, behavior_area, item_type, score, verified,
                standard_ids_json, secondary_standard_ids_json, question_json,
                answer_json, intent, explanation, source_meta_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                qid,
                fv_item["dataset"],
                fv_item.get("sub_source"),
                leg["id"] if leg else None,
                leg["exam_id"] if leg else src_meta.get("exam_id"),
                leg["q_num"] if leg else None,
                leg["source_pdf"] if leg else src_meta.get("exam_file"),
                leg["image_path"] if leg else None,
                leg["raw_text"] if leg else None,
                src.get("content_area"),
                src.get("behavior_area"),
                src.get("item_type"),
                src.get("score"),
                int(bool(src.get("verified"))) if src.get("verified") is not None else None,
                json.dumps(src.get("standard_ids", []), ensure_ascii=False),
                json.dumps(src.get("secondary_standard_ids", []), ensure_ascii=False),
                json.dumps(src.get("question"), ensure_ascii=False),
                json.dumps(src.get("answer"), ensure_ascii=False) if src.get("answer") is not None else None,
                src.get("intent"),
                src.get("explanation"),
                json.dumps(src_meta, ensure_ascii=False),
            ),
        )

        m = fv_item["meta"]
        f = fv_item["features"]
        placeholders = ", ".join(["?"] * (13 + len(schema_cols)))
        col_names = ", ".join(
            [
                "id",
                "track",
                "has_fig",
                "fig_count",
                "primary_standard",
                "score_observed",
                "item_num_fullrange_observed",
                "raw_score",
                "raw_item_num_fullrange",
                "raw_text_char_len",
                "blue_ocean_score",
            ]
            + [f'"{c}"' for c in schema_cols]
            + ["vector_json", "meta_json"]
        )
        vals = (
            [
                qid,
                m["track"],
                m["has_fig"],
                m["fig_count"],
                m["primary_standard"],
                m["score_observed"],
                m["item_num_fullrange_observed"],
                m["raw_score"],
                m["raw_item_num_fullrange"],
                m["raw_text_char_len"],
                m["blue_ocean_score"],
            ]
            + [f[c] for c in schema_cols]
            + [
                json.dumps(fv_item["vector"], ensure_ascii=False),
                json.dumps(m, ensure_ascii=False),
            ]
        )
        con.execute(f"INSERT INTO fair_vectors ({col_names}) VALUES ({placeholders})", vals)

    con.execute("CREATE INDEX idx_questions_dataset ON questions(dataset);")
    con.execute("CREATE INDEX idx_fair_vectors_track ON fair_vectors(track);")
    con.execute("CREATE INDEX idx_fair_vectors_std ON fair_vectors(primary_standard);")

    vec_select = ", ".join(f'fv."{c}"' for c in schema_cols)
    con.execute(
        f"""
        CREATE VIEW v_items_full AS
        SELECT
            q.id, q.dataset, q.sub_source, q.legacy_db_id, q.exam_id, q.q_num,
            q.image_path, q.content_area, q.behavior_area, q.item_type,
            q.question_json, q.answer_json, q.intent, q.explanation,
            fv.track, fv.has_fig, fv.fig_count, fv.primary_standard,
            fv.score_observed, fv.item_num_fullrange_observed,
            fv.raw_score, fv.raw_item_num_fullrange, fv.raw_text_char_len,
            fv.blue_ocean_score,
            {vec_select},
            fv.vector_json,
            s.subject AS standard_subject,
            s.domain_name AS standard_domain_name,
            s.standard_text,
            s.generation_scope_json,
            s.audit_guards_json
        FROM questions q
        JOIN fair_vectors fv ON q.id = fv.id
        LEFT JOIN standards s ON fv.primary_standard = s.id;
        """
    )

    con.commit()
    con.close()

    if OUT_UNIFIED_DB.exists():
        OUT_UNIFIED_DB.unlink()
    tmp_db.replace(OUT_UNIFIED_DB)


def main() -> None:
    payload = build_fair_json_payload()
    OUT_FAIR_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    build_unified_db(payload)
    print(f"Wrote {OUT_FAIR_JSON} ({payload['total_items']} items x {payload['vector_dim']}D)")
    print(f"Wrote {OUT_UNIFIED_DB}")


if __name__ == "__main__":
    main()
