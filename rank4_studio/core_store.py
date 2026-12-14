"""Read-only immutable core loader and atomic state/settings store for Rank4 Studio."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any
import uuid

import numpy as np

DATA_ROOT = Path(r"C:\Data")
STUDIO_ROOT = DATA_ROOT / "rank4_studio"
DEFAULT_DATA_DIR = STUDIO_ROOT / "data"

IMMUTABLE_DB_PATH = DATA_ROOT / "03_vectors" / "unified_v4_287.db"
IMMUTABLE_VECTORS_PATH = DATA_ROOT / "03_vectors" / "fair_vectors_v3_287.json"
IMMUTABLE_STANDARDS_PATH = DATA_ROOT / "02_curriculum" / "standards" / "standards_enriched.json"
VECTOR_RECIPES_PATH = DATA_ROOT / "vector_toolkit" / "vector_recipes.json"

DEFAULT_VECTOR_PRESETS: dict[str, tuple[float, float, float]] = {
    "balanced": (0.4, 0.3, 0.3),
    "concept": (0.6, 0.2, 0.2),
    "structure": (0.2, 0.4, 0.4),
}


def load_vector_presets(recipes_path: Path = VECTOR_RECIPES_PATH) -> dict[str, tuple[float, float, float]]:
    """Load Block A/B/C weight presets from vector_recipes.json with safe defaults."""
    presets = dict(DEFAULT_VECTOR_PRESETS)
    if recipes_path.exists():
        raw = json.loads(recipes_path.read_text(encoding="utf-8"))
        for name, spec in (raw.get("presets") or {}).items():
            w = spec.get("weights") if isinstance(spec, dict) else None
            if isinstance(w, list) and len(w) == 3:
                presets[str(name)] = (float(w[0]), float(w[1]), float(w[2]))
    return presets


def combine_block_vectors(
    block_a: np.ndarray,
    block_b: np.ndarray,
    block_c: np.ndarray,
    weights: tuple[float, float, float] = (0.4, 0.3, 0.3),
) -> np.ndarray:
    """Combine L2-normalized Block A/B/C vectors using sqrt(w) energy weighting."""
    w_a, w_b, w_c = (float(weights[0]), float(weights[1]), float(weights[2]))
    if w_a < 0.0 or w_b < 0.0 or w_c < 0.0:
        raise ValueError(f"Block weights must be non-negative, got {weights}")
    w_sum = w_a + w_b + w_c
    if w_sum <= 0.0:
        raise ValueError(f"Sum of block weights must be positive, got {weights}")
    w_a, w_b, w_c = w_a / w_sum, w_b / w_sum, w_c / w_sum

    def _l2(arr: np.ndarray) -> np.ndarray:
        n = float(np.linalg.norm(arr))
        return arr / n if n > 0.0 else arr

    combined = np.concatenate(
        [
            _l2(block_a) * math.sqrt(w_a),
            _l2(block_b) * math.sqrt(w_b),
            _l2(block_c) * math.sqrt(w_c),
        ]
    )
    norm = float(np.linalg.norm(combined))
    return combined / norm if norm > 0.0 else combined

DEFAULT_PROCESSED_IMAGE_DIRS: list[str] = [
    r"C:\Data\01_datasets\kice2028_37\processed",
    r"C:\Data\01_datasets\mocks2022_250\processed",
]

DEFAULT_SETTINGS: dict[str, Any] = {
    "ai_queue_low_threshold": 1,
    "review_nudge_threshold": 12,
    "ai_batch_size": 4,
    "warmup_sessions_target": 20,
    "reeval_ratio": 0.15,
    "avoid_prev_sessions": 1,
    "empty_review_warning": True,
    "default_mode": "blind_search",
    "processed_image_dirs": list(DEFAULT_PROCESSED_IMAGE_DIRS),
}

_INT_SETTING_BOUNDS: dict[str, tuple[int, int]] = {
    "ai_queue_low_threshold": (0, 100),
    "review_nudge_threshold": (0, 1000),
    "ai_batch_size": (1, 20),
    "warmup_sessions_target": (0, 1000),
    "avoid_prev_sessions": (0, 50),
}

VALID_ANSWER_MAP: dict[str, str] = {
    "1": "①",
    "2": "②",
    "3": "③",
    "4": "④",
    "5": "⑤",
    "①": "①",
    "②": "②",
    "③": "③",
    "④": "④",
    "⑤": "⑤",
}

BLIND_CANONICAL_KEYS: tuple[str, ...] = ("stem", "stimulus", "figure_specs", "bogi", "choices")

_KNOWN_DISCIPLINE_DIMS: frozenset[str] = frozenset(
    {"disc_물", "disc_화", "disc_생", "disc_지", "disc_2-03"}
)

if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

from stage_b.canonical_item import to_blind_dict  # noqa: E402


def now_iso() -> str:
    """Return current local timezone ISO-8601 timestamp."""
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sanitize_blind_canonical(canon: dict[str, Any] | None) -> dict[str, Any]:
    """Strict allowlist sanitizer for blind card rendering (zero extra_fields passthrough)."""
    src = canon if isinstance(canon, dict) else {}
    return {
        "stem": str(src.get("stem") or "").strip(),
        "stimulus": [str(x) for x in (src.get("stimulus") or []) if str(x or "").strip()],
        "figure_specs": [str(x) for x in (src.get("figure_specs") or []) if str(x or "").strip()],
        "bogi": [str(x) for x in (src.get("bogi") or []) if str(x or "").strip()],
        "choices": [str(x) for x in (src.get("choices") or []) if str(x or "").strip()],
    }


def normalize_answer_key(raw_answer: Any) -> str:
    """Normalize any answer representation (1-5, ①-⑤, JSON string/dict) into ①-⑤."""
    if raw_answer is None:
        return ""
    val = raw_answer
    if isinstance(raw_answer, str):
        s = raw_answer.strip()
        if not s:
            return ""
        if s.startswith("{") or s.startswith('"'):
            try:
                val = json.loads(s)
            except json.JSONDecodeError:
                val = s
        else:
            val = s
    if isinstance(val, dict):
        for k in ("answer", "correct_choice", "key"):
            if val.get(k) not in (None, ""):
                val = val[k]
                break
    s_val = str(val).strip()
    if s_val.endswith("번") and len(s_val) == 2:
        s_val = s_val[0]
    return VALID_ANSWER_MAP.get(s_val, s_val)


def save_text_atomic(path: Path, text: str) -> None:
    """Write UTF-8 text atomically using a unique PID/UUID temp file and Windows-safe retry."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        tmp.write_text(text, encoding="utf-8")
        last_err: OSError | None = None
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.02 * (attempt + 1))
        if last_err is not None:
            raise last_err
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def save_json_atomic(path: Path, payload: Any) -> None:
    """Write JSON atomically using a unique temporary file and os.replace."""
    save_text_atomic(path, json.dumps(payload, ensure_ascii=False, indent=2))


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    """Append a single JSON record to a JSONL file and flush immediately."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line)
        fh.flush()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read all valid JSON objects from a JSONL file, tolerating a truncated trailing line."""
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        lines = fh.readlines()
    for idx, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                records.append(obj)
        except json.JSONDecodeError:
            # Tolerate a torn/truncated final line; re-raise if corruption is mid-file
            if idx < len(lines) - 1:
                raise
    return records


def load_playbook_meta(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Load playbook_meta.json with safe defaults."""
    meta_path = data_dir / "playbook_meta.json"
    if not meta_path.exists():
        return {"version": 0, "last_applied_review_count": 0, "last_applied_post_note_count": 0, "updated_at": None, "history": []}
    return json.loads(meta_path.read_text(encoding="utf-8"))


def active_prompt_version(data_dir: Path = DEFAULT_DATA_DIR) -> str:
    """Return active playbook version tag ('v0', 'v1', ...)."""
    meta = load_playbook_meta(data_dir)
    ver = int(meta.get("version", 0))
    return f"v{ver}" if ver > 0 else "v0"


def aggregate_flagged_items(
    data_dir: Path = DEFAULT_DATA_DIR,
    store: "CoreStore | None" = None,
    sessions_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Aggregate accumulated text/figure-insufficiency reports grouped by item_id."""
    ensure_data_files(data_dir)
    records = read_jsonl(data_dir / "flagged_items.jsonl")
    by_item: dict[str, dict[str, Any]] = {}
    for rec in records:
        iid = str(rec.get("item_id") or "")
        if not iid:
            continue
        is_ai = bool(rec.get("is_ai", False))
        p_item = None if (is_ai or store is None) else store.items.get(iid)
        entry = by_item.setdefault(
            iid,
            {
                "item_id": iid,
                "is_ai": is_ai,
                "source_tier": "AI" if is_ai else (p_item.source_tier if p_item else ""),
                "dci_primary": p_item.dci_primary if p_item else "",
                "sub_source": p_item.sub_source if p_item else "",
                "report_count": 0,
                "session_ids": [],
                "sessions": [],
                "last_reported_at": "",
            },
        )
        entry["report_count"] += 1
        sid = str(rec.get("session_id") or "")
        if sid and sid not in entry["session_ids"]:
            entry["session_ids"].append(sid)
            sess_status = "submitted"
            if sessions_by_id is not None and sid in sessions_by_id:
                sess_status = str(sessions_by_id[sid].get("status", "submitted"))
            elif rec.get("session_status"):
                sess_status = str(rec["session_status"])
            entry["sessions"].append({"session_id": sid, "status": sess_status})
        created = str(rec.get("created_at") or "")
        if created >= entry["last_reported_at"]:
            entry["last_reported_at"] = created
    items = sorted(by_item.values(), key=lambda x: (-x["report_count"], x["item_id"]))
    return {"total_reports": len(records), "unique_items": len(items), "items": items}


def ensure_data_files(data_dir: Path = DEFAULT_DATA_DIR) -> None:
    """Initialize data directory, default settings.json, taste_playbook.md, and playbook_history/."""
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "playbook_history").mkdir(parents=True, exist_ok=True)

    settings_path = data_dir / "settings.json"
    if not settings_path.exists():
        save_json_atomic(settings_path, dict(DEFAULT_SETTINGS))

    playbook_path = data_dir / "taste_playbook.md"
    if not playbook_path.exists():
        playbook_path.write_text("", encoding="utf-8")


def load_settings(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Load settings.json, creating it with defaults if missing."""
    ensure_data_files(data_dir)
    settings_path = data_dir / "settings.json"
    raw = json.loads(settings_path.read_text(encoding="utf-8"))
    merged = dict(DEFAULT_SETTINGS)
    if isinstance(raw, dict):
        merged.update(raw)
    if not isinstance(merged.get("processed_image_dirs"), list):
        merged["processed_image_dirs"] = list(DEFAULT_PROCESSED_IMAGE_DIRS)
    return merged


def _parse_strict_int(key: str, val: Any, low: int, high: int) -> int:
    if isinstance(val, bool) or val is None or isinstance(val, float):
        raise ValueError(f"{key} must be an integer between {low} and {high}")
    if isinstance(val, str):
        s = val.strip()
        if not s or not (s.isdigit() or (s.startswith("-") and s[1:].isdigit())):
            raise ValueError(f"{key} must be an integer between {low} and {high}")
        ival = int(s)
    elif isinstance(val, int):
        ival = val
    else:
        raise ValueError(f"{key} must be an integer between {low} and {high}")
    if not (low <= ival <= high):
        raise ValueError(f"{key} must be between {low} and {high}")
    return ival


def save_settings(data_dir: Path = DEFAULT_DATA_DIR, updates: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate, merge, and atomically persist settings updates."""
    current = load_settings(data_dir)
    if not updates:
        return current
    if not isinstance(updates, dict):
        raise ValueError("settings updates must be a JSON object")

    merged = dict(current)
    for key, val in updates.items():
        if key not in DEFAULT_SETTINGS:
            continue
        if key in _INT_SETTING_BOUNDS:
            low, high = _INT_SETTING_BOUNDS[key]
            merged[key] = _parse_strict_int(key, val, low, high)
        elif key == "reeval_ratio":
            if isinstance(val, bool) or val is None:
                raise ValueError("reeval_ratio must be a number in [0.0, 1.0]")
            try:
                fval = float(val)
            except (TypeError, ValueError) as exc:
                raise ValueError("reeval_ratio must be a number in [0.0, 1.0]") from exc
            if not math.isfinite(fval) or not (0.0 <= fval <= 1.0):
                raise ValueError("reeval_ratio must be in [0.0, 1.0]")
            merged[key] = fval
        elif key == "empty_review_warning":
            if not isinstance(val, bool):
                raise ValueError("empty_review_warning must be a boolean")
            merged[key] = val
        elif key == "default_mode":
            if val not in ("past4", "mixed31", "blind_search"):
                raise ValueError("default_mode must be 'past4', 'mixed31', or 'blind_search'")
            merged[key] = str(val)
        elif key == "processed_image_dirs":
            if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                raise ValueError("processed_image_dirs must be a list of path strings")
            merged[key] = [x.strip() for x in val if x.strip()]

    save_json_atomic(data_dir / "settings.json", merged)
    return merged


def _infer_source_tier(dataset: str, sub_source: str, item_id: str) -> str:
    if dataset == "kice2028_37" or item_id.startswith("kice-"):
        return "KICE"
    if "고2" in sub_source or "-g2-" in item_id.lower():
        return "G2"
    return "G1"


def resolve_image_path(
    item_id: str,
    db_image_path: str | None,
    processed_image_dirs: list[str] | None = None,
) -> Path | None:
    """Resolve an item's PNG path: DB path first, then processed_image_dirs fallback."""
    dirs = [Path(d) for d in (processed_image_dirs or DEFAULT_PROCESSED_IMAGE_DIRS)]

    if db_image_path:
        cand = Path(db_image_path)
        if cand.is_absolute() and cand.exists():
            return cand
        for base in dirs:
            rel_cand = base / db_image_path
            if rel_cand.exists():
                return rel_cand
            name_cand = base / "images" / cand.name
            if name_cand.exists():
                return name_cand

    if item_id.startswith("kice-2028-draft-"):
        num = item_id.rsplit("-", 1)[-1]
        filename = f"2028학년도_수능_예시문항_시안_Q{num}.png"
        for base in dirs:
            cand = base / "images" / filename
            if cand.exists():
                return cand

    return None


@dataclass(frozen=True)
class PastItem:
    item_id: str
    source_tier: str
    dataset: str
    sub_source: str
    dci_primary: str
    dci_secondary: tuple[str, ...]
    sp_primary: str
    sp_label_ko: str
    primary_standard: str
    standard_ids: tuple[str, ...]
    domain_num: int
    discipline: str
    question_json: dict[str, Any]
    canonical: dict[str, Any]
    answer_key: str
    db_image_path: str | None
    image_path: Path | None
    block_a: np.ndarray
    block_b: np.ndarray
    block_c: np.ndarray
    block_bc: np.ndarray
    vector_839d: np.ndarray
    hops: int
    pat_6way: str
    b_tags: tuple[str, ...]

    def combined_vector(
        self,
        *,
        preset: str = "balanced",
        weights: tuple[float, float, float] | None = None,
        presets_map: dict[str, tuple[float, float, float]] | None = None,
    ) -> np.ndarray:
        """Return runtime-combined 839D vector for a named preset or custom (w_a, w_b, w_c)."""
        if weights is None:
            table = presets_map if presets_map is not None else DEFAULT_VECTOR_PRESETS
            if preset not in table:
                raise ValueError(f"Unknown vector preset: {preset!r}")
            weights = table[preset]
        return combine_block_vectors(self.block_a, self.block_b, self.block_c, weights)


class CoreStore:
    """In-memory read-only view of the immutable 287-item core dataset."""

    def __init__(
        self,
        items: dict[str, PastItem],
        dci_meta: dict[str, dict[str, Any]],
        sp_meta: dict[str, dict[str, Any]],
        standards_enriched: dict[str, dict[str, Any]] | None = None,
        *,
        standards_refined: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        self.items = items
        self.dci_meta = dci_meta
        self.sp_meta = sp_meta
        stds = standards_enriched if standards_enriched is not None else (standards_refined or {})
        self.standards_enriched = stds
        self.standards_refined = stds

    @classmethod
    def load(
        cls,
        *,
        db_path: Path = IMMUTABLE_DB_PATH,
        vectors_path: Path = IMMUTABLE_VECTORS_PATH,
        standards_path: Path | None = None,
        processed_image_dirs: list[str] | None = None,
    ) -> "CoreStore":
        image_dirs = list(processed_image_dirs or DEFAULT_PROCESSED_IMAGE_DIRS)

        # Load fair_vectors_v3_287.json (read-only) for explicit discipline dimension indices
        fv_raw = json.loads(vectors_path.read_text(encoding="utf-8"))
        dim_names: list[str] = fv_raw.get("dim_names", [])
        disc_indices = [
            (i, name)
            for i, name in enumerate(dim_names[:820])
            if name in _KNOWN_DISCIPLINE_DIMS or name.startswith("disc_")
        ]
        presets_map = load_vector_presets()
        default_weights = presets_map.get("balanced", (0.4, 0.3, 0.3))

        # Open SQLite in strict read-only URI mode (SSOT for standards_enriched, questions, vectors)
        uri = f"file:{db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.cursor()

            if standards_path is not None:
                st_list = json.loads(standards_path.read_text(encoding="utf-8"))
                standards_enriched: dict[str, dict[str, Any]] = {
                    entry["id"]: {
                        **entry,
                        "domain": entry.get("domain") or entry.get("domain_name") or "",
                    }
                    for entry in st_list
                }
            else:
                standards_enriched = {}
                std_rows = cur.execute(
                    """
                    SELECT id, subject, parent_id, domain, standard_text,
                           explanation, explanation_shared_with_json,
                           inquiry_activities_json, achievement_levels_json,
                           core_indicators_json, ring_concepts_json,
                           consensus_semi_verbs_json, generation_scope_json,
                           audit_guards_json
                    FROM standards
                    ORDER BY id
                    """
                ).fetchall()
                for srow in std_rows:
                    standards_enriched[srow["id"]] = {
                        "id": srow["id"],
                        "subject": srow["subject"],
                        "parent_id": srow["parent_id"],
                        "domain": srow["domain"],
                        "standard_text": srow["standard_text"],
                        "explanation": srow["explanation"],
                        "explanation_shared_with": json.loads(srow["explanation_shared_with_json"] or "[]"),
                        "inquiry_activities": json.loads(srow["inquiry_activities_json"] or "[]"),
                        "achievement_levels": json.loads(srow["achievement_levels_json"] or "{}"),
                        "core_indicators": json.loads(srow["core_indicators_json"] or "{}"),
                        "ring_concepts": json.loads(srow["ring_concepts_json"] or "[]"),
                        "consensus_semi_verbs": json.loads(srow["consensus_semi_verbs_json"] or "[]"),
                        "generation_scope": json.loads(srow["generation_scope_json"] or "{}"),
                        "audit_guards": json.loads(srow["audit_guards_json"] or "{}"),
                    }

            sp_meta: dict[str, dict[str, Any]] = {}
            for row in cur.execute("SELECT sp_id, label_ko, meta_json FROM sp_clusters").fetchall():
                meta = json.loads(row["meta_json"]) if row["meta_json"] else {}
                meta["sp_id"] = row["sp_id"]
                meta["label_ko"] = row["label_ko"] or meta.get("label_ko", row["sp_id"])
                sp_meta[row["sp_id"]] = meta

            std_domain_map: dict[str, str] = {
                sid: str(entry.get("domain") or "")
                for sid, entry in standards_enriched.items()
            }

            dci_meta: dict[str, dict[str, Any]] = {}
            for row in cur.execute("SELECT dci_id, meta_json FROM dci_clusters ORDER BY dci_id").fetchall():
                meta = json.loads(row["meta_json"]) if row["meta_json"] else {}
                meta["dci_id"] = row["dci_id"]
                dci_meta[row["dci_id"]] = meta

            q_rows = cur.execute(
                """
                SELECT q.id, q.dataset, q.sub_source, q.image_path, q.standard_ids_json,
                       q.question_json, q.answer_json,
                       f.primary_standard, f.domain_num,
                       f.block_a_json, f.block_b_json, f.block_c_json,
                       f.dci_primary, f.dci_secondary_json, f.sp_primary,
                       f.hops, f.pat_6way, f.b_tags_json
                FROM questions q
                JOIN fair_vectors f ON q.id = f.id
                ORDER BY q.id
                """
            ).fetchall()

            items: dict[str, PastItem] = {}
            dci_std_sets: dict[str, set[str]] = {}
            for row in q_rows:
                item_id = row["id"]
                q_json = json.loads(row["question_json"]) if row["question_json"] else {}
                std_ids = tuple(json.loads(row["standard_ids_json"]) if row["standard_ids_json"] else [])
                dci_sec = tuple(json.loads(row["dci_secondary_json"]) if row["dci_secondary_json"] else [])
                b_tags = tuple(json.loads(row["b_tags_json"]) if row["b_tags_json"] else [])

                dci_p = row["dci_primary"]
                p_std = row["primary_standard"] or ""
                if dci_p:
                    bucket = dci_std_sets.setdefault(dci_p, set())
                    if p_std:
                        bucket.add(p_std)
                    for sid in std_ids:
                        if sid:
                            bucket.add(sid)

                block_a = np.asarray(json.loads(row["block_a_json"]), dtype=np.float64)
                block_b = np.asarray(json.loads(row["block_b_json"]), dtype=np.float64)
                block_c = np.asarray(json.loads(row["block_c_json"]), dtype=np.float64)
                block_bc = np.concatenate([block_b, block_c])
                vec_839 = combine_block_vectors(block_a, block_b, block_c, default_weights)

                discipline = f"domain_{row['domain_num']}"
                if disc_indices:
                    valid_pairs = [
                        (idx, name, float(block_a[idx]))
                        for idx, name in disc_indices
                        if idx < block_a.shape[0] and math.isfinite(float(block_a[idx]))
                    ]
                    if valid_pairs:
                        _, best_name, best_val = max(valid_pairs, key=lambda t: t[2])
                        if best_val > 0.0:
                            discipline = best_name

                sp_primary = row["sp_primary"]
                sp_label = sp_meta.get(sp_primary, {}).get("label_ko", sp_primary)

                items[item_id] = PastItem(
                    item_id=item_id,
                    source_tier=_infer_source_tier(row["dataset"] or "", row["sub_source"] or "", item_id),
                    dataset=row["dataset"] or "",
                    sub_source=row["sub_source"] or "",
                    dci_primary=row["dci_primary"],
                    dci_secondary=dci_sec,
                    sp_primary=sp_primary,
                    sp_label_ko=sp_label,
                    primary_standard=row["primary_standard"] or "",
                    standard_ids=std_ids,
                    domain_num=int(row["domain_num"] or 0),
                    discipline=discipline,
                    question_json=q_json,
                    canonical=sanitize_blind_canonical(to_blind_dict(q_json)),
                    answer_key=normalize_answer_key(row["answer_json"]),
                    db_image_path=row["image_path"],
                    image_path=resolve_image_path(item_id, row["image_path"], image_dirs),
                    block_a=block_a,
                    block_b=block_b,
                    block_c=block_c,
                    block_bc=block_bc,
                    vector_839d=vec_839,
                    hops=int(row["hops"] or 0),
                    pat_6way=row["pat_6way"] or "",
                    b_tags=b_tags,
                )

            # Build compact DCI labels listing ONLY all achievement standard numbers in each DCI cluster
            for dci_id, meta in dci_meta.items():
                full_stds = sorted(dci_std_sets.get(dci_id, set()))
                top_stds = meta.get("top_stds") or []
                if not full_stds and top_stds:
                    full_stds = [f"10통과{entry[0]}" for entry in top_stds if entry]
                short_stds = [s.replace("10통과", "") for s in full_stds]
                meta["all_standards"] = full_stds
                meta["label"] = f"{dci_id} ({', '.join(short_stds)})" if short_stds else dci_id
        finally:
            conn.close()

        return cls(
            items=items,
            dci_meta=dci_meta,
            sp_meta=sp_meta,
            standards_enriched=standards_enriched,
        )

    def resolve_item_image(self, item_id: str, processed_image_dirs: list[str] | None = None) -> Path | None:
        item = self.items.get(item_id)
        if not item:
            return None
        if processed_image_dirs is None:
            return item.image_path
        return resolve_image_path(item.item_id, item.db_image_path, processed_image_dirs)
