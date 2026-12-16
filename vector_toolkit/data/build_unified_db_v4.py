"""Build slim unified_v4_287.db from unified_v3_287.db and standards_enriched.json.

Changes from v3 -> v4:
- `standards` (31 rows): sourced from `vector_toolkit/data/sources/standards_enriched.json`
  with structured columns (no `raw_distill_json` dump, no duplicate `domain_name`).
- `questions` (287 rows): slimmed from 21 -> 14 columns (removes constant/null/duplicate
  columns: `item_type`, `verified`, `content_area`, `behavior_area`, `raw_text`,
  `source_meta_json`, `legacy_db_id`).
- `fair_vectors` (287 rows): slimmed from 39 -> 14 columns (removes `vector_json` 1.2 MB
  concatenation, `v3_*` build audit artifacts, 4x duplicated Block B/C columns, and
  unused flags; retains `block_a_json`, `block_b_json`, `block_c_json` for runtime
  weighted combination).
- `dci_clusters` & `sp_clusters` removed from DB (projection centroids live in
  `vector_toolkit/data/centroids/`; SP Korean labels & 19D tag glossary live in
  `vector_toolkit/vector_recipes.json`).
- `v_items_full`: recreated against v4 columns (`s.domain AS standard_domain`).
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sqlite3

DATA_ROOT = Path(__file__).resolve().parents[2]
VECTOR_DATA_DIR = Path(__file__).resolve().parent
V3_DB = DATA_ROOT / "Archive" / "unified_v3_287_final_backup_20261214.db"
STANDARDS_ENRICHED_JSON = VECTOR_DATA_DIR / "sources" / "standards_enriched.json"
OUT_DB = VECTOR_DATA_DIR / "unified_v4_287.db"

_PUB_RE = r"(?:동아출판|미래엔|비상교육|지학사|천재교과서|천재교육|(?<![가-힣])(?:동아|비상|천재)(?![가-힣]))"
_PAGE_RE = r"p\.\s*\d+(?:\s*[-~–·,]\s*\d+)*"
_FIG_NUM_RE = r"[ⅠⅡⅢⅣⅤIVX0-9]+(?:[-·]\d+)+(?:\s*\(\d+\))?"
_FIG_TOKEN_RE = rf"(?:\|\s*(?:그림|표)\s*{_FIG_NUM_RE}\s*\||(?:그림|표)\s*{_FIG_NUM_RE}(?:\s*\|)?)"

_RE_PUB_PREFIX = re.compile(
    rf"^\s*(?:\[{_PUB_RE}(?:\s*{_PAGE_RE})?\]|{_PUB_RE}(?:\s*[,·/]\s*{_PUB_RE})*(?:\s*{_PAGE_RE})?)\s*[:|\-]?\s*"
)
_RE_INLINE_PAGE = re.compile(rf"(?:^|(?<=[\s(/·,])){_PAGE_RE}\s*[:|\-]?\s*")
_RE_INLINE_FIG = re.compile(rf"(?:^|(?<=[\s(/·,])){_FIG_TOKEN_RE}\s*[:|\-]?\s*")
_RE_INLINE_ROMAN_FIG = re.compile(r"(?:^|(?<=[\s(/·,]))~?[ⅠⅡⅢⅣⅤIVX]{1,4}-\d+(?:\.\.\d+)?\s*[:|\-]?\s*")
_RE_PUB_PAGE_PAREN = re.compile(
    rf"\s*\(\s*(?:{_PUB_RE}(?:\s*{_PAGE_RE})?|{_PAGE_RE}|5종\s*공통)(?:\s*[,·/]\s*(?:{_PUB_RE}(?:\s*{_PAGE_RE})?|{_PAGE_RE}))*\s*\)"
)
_RE_TRAILING_PUB_PAGE_PAREN = re.compile(
    rf"\s*\(\s*(?:{_PUB_RE}(?:\s*{_PAGE_RE})?|{_PAGE_RE}|5종\s*공통)(?:\s*[,·/]\s*(?:{_PUB_RE}(?:\s*{_PAGE_RE})?|{_PAGE_RE}))*\s*\)\s*$"
)


def _clean_example_visual(text: str) -> str:
    cleaned = text.strip()
    for _ in range(3):
        prev = cleaned
        cleaned = _RE_PUB_PREFIX.sub("", cleaned).strip()
        cleaned = _RE_INLINE_PAGE.sub("", cleaned).strip()
        cleaned = _RE_INLINE_FIG.sub("", cleaned).strip()
        cleaned = _RE_INLINE_ROMAN_FIG.sub("", cleaned).strip()
        cleaned = re.sub(r"^[|\-:]+\s*", "", cleaned).strip()
        if cleaned == prev:
            break
    cleaned = _RE_PUB_PAGE_PAREN.sub("", cleaned)
    cleaned = re.sub(r"\s*\|\s*", " ", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _clean_inquiry_activities(items: list[object] | None) -> list[str]:
    out: list[str] = []
    for item in items or []:
        if isinstance(item, dict):
            text = str(item.get("text") or "").strip()
            if text:
                out.append(text)
        elif isinstance(item, str) and item.strip():
            out.append(item.strip())
    return out


_RING_CONCEPT_KEYS = ("canonical_term", "aliases", "textbook_count", "allowed_role")


def _clean_ring_concepts(items: dict | list[dict] | None) -> dict | list[dict]:
    if isinstance(items, dict):
        def _clean_rc_list(rows: list[object] | None, *, allow_role: bool) -> list[dict]:
            out: list[dict] = []
            for r in rows or []:
                if isinstance(r, dict):
                    term = str(r.get("term") or r.get("canonical_term") or "").strip()
                    if not term:
                        continue
                    raw_tc = r.get("textbook_count")
                    if isinstance(raw_tc, bool) or not isinstance(raw_tc, int) or not (2 <= raw_tc <= 5):
                        raise ValueError(f"Invalid or missing textbook_count for ring concept {term!r}: {raw_tc!r}")
                    obj: dict[str, object] = {"term": term, "textbook_count": raw_tc}
                    role = str(r.get("role") or "").strip()
                    if allow_role and role:
                        obj["role"] = role
                    out.append(obj)
                elif isinstance(r, str) and r.strip():
                    raise ValueError(f"Ring concept entry must be a dict with textbook_count (2..5), got string {r!r}")
            return out

        return {
            "core_concepts": _clean_rc_list(items.get("core_concepts"), allow_role=True),
            "context_materials": _clean_rc_list(items.get("context_materials"), allow_role=False),
        }
    cleaned: list[dict] = []
    for item in items or []:
        if isinstance(item, dict):
            cleaned.append({k: item[k] for k in _RING_CONCEPT_KEYS if k in item})
    return cleaned


def _clean_consensus_semi_verbs(items: list[dict] | None) -> list[dict]:
    cleaned_items: list[dict] = []
    for item in items or []:
        row = dict(item)
        if isinstance(row.get("example_visuals"), list):
            seen: dict[str, None] = {}
            deduped: list[object] = []
            for v in row["example_visuals"]:
                if isinstance(v, str):
                    cv = _clean_example_visual(v)
                    if cv and cv not in seen:
                        seen[cv] = None
                        deduped.append(cv)
                elif v not in (None, ""):
                    deduped.append(v)
            row["example_visuals"] = deduped
        cleaned_items.append(row)
    return cleaned_items


_DROP_QUESTION_JSON_KEYS = (
    "figure_refs",
    "extraction_notes",
    "question_image",
    "has_figure",
    "visual_grade",
)


def _clean_question_json(raw: str) -> str:
    obj = json.loads(raw)
    if isinstance(obj, dict):
        for k in _DROP_QUESTION_JSON_KEYS:
            obj.pop(k, None)
    return _j(obj)


def _clean_audit_guards(ag: dict | None) -> dict:
    out = dict(ag or {})
    if isinstance(out.get("material_boundaries"), list):
        cleaned_mb = []
        for item in out["material_boundaries"]:
            if isinstance(item, dict):
                row = dict(item)
                if isinstance(row.get("material"), str):
                    row["material"] = _RE_TRAILING_PUB_PAGE_PAREN.sub("", row["material"]).strip()
                cleaned_mb.append(row)
            else:
                cleaned_mb.append(item)
        out["material_boundaries"] = cleaned_mb
    if isinstance(out.get("depth_exceeds_boundaries"), list):
        cleaned_debs = []
        for item in out["depth_exceeds_boundaries"]:
            if isinstance(item, dict):
                row = dict(item)
                if isinstance(row.get("material"), str):
                    row["material"] = _RE_TRAILING_PUB_PAGE_PAREN.sub("", row["material"]).strip()
                cleaned_debs.append(row)
            else:
                cleaned_debs.append(item)
        out["depth_exceeds_boundaries"] = cleaned_debs

    if isinstance(out.get("textbook_exceeds_warnings"), list):
        cleaned_tews = []
        for item in out["textbook_exceeds_warnings"]:
            if isinstance(item, dict):
                row = dict(item)
                row.pop("publishers", None)
                row.pop("snippet", None)
                cleaned_tews.append(row)
            else:
                cleaned_tews.append(item)
        out["textbook_exceeds_warnings"] = cleaned_tews
    return out


def _j(val: object) -> str:
    return json.dumps(val, ensure_ascii=False, separators=(",", ":"))


def build_v4_db(
    *,
    src_db: Path = V3_DB,
    standards_path: Path = STANDARDS_ENRICHED_JSON,
    out_db: Path = OUT_DB,
) -> dict[str, object]:
    if not src_db.exists():
        raise FileNotFoundError(f"Source v3 DB not found: {src_db}")
    if not standards_path.exists():
        raise FileNotFoundError(f"standards_enriched.json not found: {standards_path}")

    standards_list = json.loads(standards_path.read_text(encoding="utf-8"))
    if not isinstance(standards_list, list) or len(standards_list) != 31:
        raise ValueError(f"Expected 31 standards in {standards_path}, got {len(standards_list)}")

    tmp_db = out_db.with_suffix(".db.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    src_conn = sqlite3.connect(f"file:{src_db.as_posix()}?mode=ro", uri=True)
    src_conn.row_factory = sqlite3.Row
    dst_conn = sqlite3.connect(str(tmp_db))
    try:
        dst_conn.execute("PRAGMA foreign_keys = ON;")

        # 1. Schema
        dst_conn.executescript(
            """
            CREATE TABLE standards (
                id TEXT PRIMARY KEY,
                subject TEXT NOT NULL,
                parent_id TEXT NOT NULL,
                domain TEXT NOT NULL,
                standard_text TEXT NOT NULL,
                explanation TEXT,
                inquiry_activities_json TEXT NOT NULL,
                core_indicators_json TEXT NOT NULL,
                ring_concepts_json TEXT NOT NULL,
                consensus_semi_verbs_json TEXT NOT NULL,
                generation_scope_json TEXT NOT NULL,
                audit_guards_json TEXT NOT NULL
            );

            CREATE TABLE questions (
                id TEXT PRIMARY KEY,
                dataset TEXT NOT NULL,
                sub_source TEXT,
                exam_id TEXT,
                q_num INTEGER,
                source_pdf TEXT,
                score REAL,
                image_path TEXT,
                standard_ids_json TEXT NOT NULL,
                secondary_standard_ids_json TEXT NOT NULL,
                question_json TEXT NOT NULL,
                answer_json TEXT,
                intent TEXT,
                explanation TEXT
            );

            CREATE TABLE fair_vectors (
                id TEXT PRIMARY KEY REFERENCES questions(id),
                primary_standard TEXT REFERENCES standards(id),
                domain_num INTEGER,
                block_a_json TEXT NOT NULL,
                block_b_json TEXT NOT NULL,
                block_c_json TEXT NOT NULL,
                dci_primary TEXT NOT NULL DEFAULT '',
                dci_secondary_json TEXT NOT NULL DEFAULT '[]',
                sp_primary TEXT NOT NULL DEFAULT '',
                hops INTEGER NOT NULL,
                pat_6way TEXT NOT NULL,
                b_tags_json TEXT NOT NULL,
                cross_panel_link INTEGER NOT NULL,
                hidden_masking REAL NOT NULL
            );

            CREATE INDEX idx_fv4_primary_std ON fair_vectors(primary_standard);
            CREATE INDEX idx_fv4_dci_primary ON fair_vectors(dci_primary);
            CREATE INDEX idx_fv4_sp_primary ON fair_vectors(sp_primary);
            CREATE INDEX idx_fv4_dci_sp ON fair_vectors(dci_primary, sp_primary);
            CREATE INDEX idx_fv4_pat ON fair_vectors(pat_6way);
            CREATE INDEX idx_fv4_hops ON fair_vectors(hops);
            CREATE INDEX idx_fv4_cross ON fair_vectors(cross_panel_link);
            CREATE INDEX idx_fv4_mask ON fair_vectors(hidden_masking);

            CREATE VIEW v_items_full AS
            SELECT
                q.*,
                fv.primary_standard,
                fv.domain_num,
                fv.dci_primary,
                fv.dci_secondary_json,
                fv.sp_primary,
                fv.block_a_json,
                fv.block_b_json,
                fv.block_c_json,
                fv.b_tags_json,
                fv.pat_6way,
                fv.hops,
                fv.cross_panel_link,
                fv.hidden_masking,
                s.domain AS standard_domain,
                s.standard_text AS standard_description
            FROM questions q
            JOIN fair_vectors fv ON q.id = fv.id
            LEFT JOIN standards s ON fv.primary_standard = s.id;
            """
        )

        # 2. Populate standards from standards_enriched.json (dropping unused deterministic fields)
        def _clean_core_indicators(ci: dict | None) -> dict:
            out = dict(ci or {})
            out.pop("allowed_verbs", None)
            return out

        dst_conn.executemany(
            """
            INSERT INTO standards (
                id, subject, parent_id, domain, standard_text,
                explanation, inquiry_activities_json,
                core_indicators_json, ring_concepts_json,
                consensus_semi_verbs_json, generation_scope_json,
                audit_guards_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    s["id"],
                    s["subject"],
                    s["parent_id"],
                    s["domain_name"],
                    s["standard_text"],
                    s.get("explanation"),
                    _j(_clean_inquiry_activities(s.get("inquiry_activities"))),
                    _j(_clean_core_indicators(s.get("core_indicators"))),
                    _j(_clean_ring_concepts(s.get("ring_concepts"))),
                    _j(_clean_consensus_semi_verbs(s.get("consensus_semi_verbs"))),
                    _j(s.get("generation_scope") or {}),
                    _j(_clean_audit_guards(s.get("audit_guards"))),
                )
                for s in standards_list
            ],
        )

        # 3. Populate questions (slimmed; canonicalize standard_ids_json from fair_vectors.primary_standard + secondary)
        def _canonical_std_ids(primary: str | None, sec_json: str | None) -> str:
            out: list[str] = []
            if primary:
                out.append(str(primary))
            for sid in json.loads(sec_json or "[]"):
                if sid and str(sid) not in out:
                    out.append(str(sid))
            return _j(out)

        q_rows = src_conn.execute(
            """
            SELECT q.id, q.dataset, q.sub_source, q.exam_id, q.q_num, q.source_pdf,
                   q.score, q.image_path, q.secondary_standard_ids_json,
                   q.question_json, q.answer_json, q.intent, q.explanation,
                   fv.primary_standard
            FROM questions q
            JOIN fair_vectors fv ON q.id = fv.id
            ORDER BY q.id
            """
        ).fetchall()
        dst_conn.executemany(
            """
            INSERT INTO questions (
                id, dataset, sub_source, exam_id, q_num, source_pdf,
                score, image_path, standard_ids_json,
                secondary_standard_ids_json, question_json,
                answer_json, intent, explanation
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    r["id"],
                    r["dataset"],
                    r["sub_source"],
                    r["exam_id"]
                    or ("kice-2028-draft" if str(r["id"]).startswith("kice-2028-draft-") else None),
                    r["q_num"]
                    if r["q_num"] is not None
                    else (
                        int(str(r["id"]).rsplit("-", 1)[-1])
                        if str(r["id"]).startswith("kice-2028-draft-")
                        else None
                    ),
                    Path(r["source_pdf"]).name if r["source_pdf"] else None,
                    r["score"],
                    r["image_path"]
                    or (
                        f"images/2028학년도_수능_예시문항_시안_Q{r['id'].rsplit('-', 1)[-1]}.png"
                        if str(r["id"]).startswith("kice-2028-draft-")
                        else None
                    ),
                    _canonical_std_ids(r["primary_standard"], r["secondary_standard_ids_json"]),
                    r["secondary_standard_ids_json"],
                    _clean_question_json(r["question_json"]),
                    r["answer_json"],
                    r["intent"],
                    r["explanation"],
                )
                for r in q_rows
            ],
        )

        # 4. Populate fair_vectors (slimmed)
        fv_rows = src_conn.execute(
            """
            SELECT id, primary_standard, domain_num,
                   block_a_json, block_b_json, block_c_json,
                   dci_primary, dci_secondary_json, sp_primary,
                   hops, pat_6way, b_tags_json,
                   cross_panel_link, hidden_masking
            FROM fair_vectors
            ORDER BY id
            """
        ).fetchall()
        dst_conn.executemany(
            """
            INSERT INTO fair_vectors (
                id, primary_standard, domain_num,
                block_a_json, block_b_json, block_c_json,
                dci_primary, dci_secondary_json, sp_primary,
                hops, pat_6way, b_tags_json,
                cross_panel_link, hidden_masking
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [tuple(r) for r in fv_rows],
        )

        dst_conn.commit()

        # 6. Integrity & FK checks
        fk_errors = dst_conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_errors:
            raise RuntimeError(f"Foreign key violations in v4 DB: {fk_errors[:5]}")
        integrity = dst_conn.execute("PRAGMA integrity_check;").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"Integrity check failed: {integrity}")

        dst_conn.execute("VACUUM;")

        counts = {
            tbl: dst_conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            for tbl in ("standards", "questions", "fair_vectors", "v_items_full")
        }
    finally:
        src_conn.close()
        dst_conn.close()

    if out_db.exists():
        out_db.unlink()
    tmp_db.replace(out_db)

    src_size = src_db.stat().st_size
    out_size = out_db.stat().st_size
    reduction_pct = (1.0 - out_size / src_size) * 100.0
    return {
        "out_db": str(out_db),
        "counts": counts,
        "v3_bytes": src_size,
        "v4_bytes": out_size,
        "reduction_pct": round(reduction_pct, 2),
    }


if __name__ == "__main__":
    summary = build_v4_db()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
