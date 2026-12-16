"""Shared read-only search and projection engine for unified_v4_287.db.

Single source of truth for:
- Loading items, standards, and Block A/B/C vectors from vector_toolkit/data/unified_v4_287.db
- Loading presets, SP sub-weights, and Block A discipline dim labels from vector_recipes.json
- Runtime Block A/B/C similarity search (single or multi-seed) with exact energy ratios
- Role-based standard projection (`generate` / `audit` / `full`) shared by Track 1 CLI and Track 2 Rank4 Studio
"""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np

DATA_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "unified_v4_287.db"
DEFAULT_RECIPES_PATH = Path(__file__).resolve().parent / "vector_recipes.json"
DEFAULT_SLOT_CLUSTERS_PATH = Path(__file__).resolve().parent / "data" / "slot_clusters_v1.json"
DEFAULT_DRAFT_SLOTS_PATH = Path(__file__).resolve().parent / "data" / "draft_slot_estimates.json"

QUESTION_JSON_ALLOWLIST: tuple[str, ...] = (
    "stem",
    "stimuli",
    "figure_description",
    "bogi",
    "choices",
)

KNOWN_B_TAGS: tuple[str, ...] = (
    "b_table",
    "b_graph",
    "b_exp_setup",
    "b_model_spatial",
    "b_process_schema",
    "b_photo_illust",
    "b_text_narrative",
    "b_multi_panel",
)

VALID_PAT_6WAY: frozenset[str] = frozenset(
    {
        "c_pat_direct_concept",
        "c_pat_entity_matching",
        "c_pat_causal_mech",
        "c_pat_quant_calc",
        "c_pat_data_trend",
        "c_pat_inquiry_design",
    }
)

VALID_PRESENTATION_TYPES: frozenset[str] = frozenset(
    {"gnd_combo", "student_abc_combo", "other"}
)

CANONICAL_EQUIV_CLASS_MEAN_STMTS: dict[str, float] = {
    "C1_omit_2_singletons": 2.0,
    "C2_omit_2_pairs": 1.6,
    "C3_omit_single_and_containing_pair": 1.8,
    "C4_omit_single_and_disjoint_pair": 1.8,
    "C5_omit_single_and_triple": 1.6,
    "C6_omit_pair_and_triple": 1.4,
}

VALID_SCORES: frozenset[float] = frozenset({1.5, 2.0, 2.5})

DEFAULT_AUX_DAMP: float = 0.2
VALID_MODES: tuple[str, ...] = ("aux_damp", "sp", "core_7d", "raw")
VALID_ROLES: tuple[str, ...] = ("generate", "audit", "full")


@dataclass(frozen=True)
class PresetSpec:
    name: str
    weights: tuple[float, float, float]
    mode: str = "aux_damp"
    purpose: str = ""


@dataclass(frozen=True)
class SearchItem:
    item_id: str
    dataset: str
    sub_source: str
    exam_id: str
    q_num: int | None
    score: float | None
    page_num: int | None
    slot_source: str
    image_path: str | None
    primary_standard: str
    secondary_standards: tuple[str, ...]
    domain_num: int | None
    domain: str
    error_rate: float | None
    dci_primary: str
    dci_secondary: tuple[Any, ...]
    sp_primary: str
    hops: int
    pat_6way: str
    b_tags: tuple[str, ...]
    cross_panel_link: int
    hidden_masking: float
    presentation_type: str | None
    is_combo_applicable: int | None
    canonical_equiv_class: str | None
    mean_statements_per_choice: float | None
    block_a: np.ndarray
    block_b: np.ndarray
    block_c: np.ndarray
    question_json: dict[str, Any]
    answer_json: Any
    intent: str | None
    explanation: str | None

    @property
    def all_standards(self) -> tuple[str, ...]:
        out: list[str] = []
        if self.primary_standard:
            out.append(self.primary_standard)
        for sid in self.secondary_standards:
            if sid and sid not in out:
                out.append(sid)
        return tuple(out)


@dataclass(frozen=True)
class NeighborHit:
    item: SearchItem
    sim_all: float
    sim_a: float | None
    sim_b: float | None
    sim_c: float | None
    sim_e1: float | None = None
    sim_d: float | None = None


@dataclass(frozen=True)
class SlotHit:
    item: SearchItem
    slot_id: str
    slot_source: str
    page: int | None
    rank_score: float
    pos_fit: float | None
    a_fit: float
    bc_fit: float
    prob_dual: float | None
    prob_a: float | None
    prob_bc: float | None


def _l2(vec: np.ndarray) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float64)
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        return np.zeros_like(arr, dtype=np.float64)
    norm = float(np.linalg.norm(arr))
    if norm <= 0.0 or not math.isfinite(norm):
        return np.zeros_like(arr, dtype=np.float64)
    return arr / norm


def sim_block_a_cosine(a1: np.ndarray, a2: np.ndarray) -> float:
    """Overflow/underflow-safe cosine similarity bounded in [0, 1]."""
    v1 = np.asarray(a1, dtype=np.float64)
    v2 = np.asarray(a2, dtype=np.float64)
    if v1.size == 0 or v1.shape != v2.shape:
        return 0.0
    m1 = float(np.max(np.abs(v1)))
    m2 = float(np.max(np.abs(v2)))
    if m1 == 0.0 and m2 == 0.0:
        return 1.0
    if m1 == 0.0 or m2 == 0.0:
        return 0.0
    u1 = v1 / m1
    u2 = v2 / m2
    denom = float(np.linalg.norm(u1)) * float(np.linalg.norm(u2))
    if denom <= 0.0 or not math.isfinite(denom):
        return 0.0
    val = float(np.dot(u1, u2) / denom)
    return max(0.0, min(1.0, val))


def sim_block_b_jaccard(
    tags1: set[str] | frozenset[str],
    tags2: set[str] | frozenset[str],
) -> float:
    """Jaccard similarity on Block B representation tag sets."""
    if not tags1 and not tags2:
        return 1.0
    union = tags1 | tags2
    return float(len(tags1 & tags2)) / float(len(union)) if union else 0.0


def sim_block_c_gower(c1: dict[str, Any], c2: dict[str, Any]) -> float | None:
    """Deduplicated Gower similarity on structured Block C (no c_hops_1 double-count).

    Automatically re-normalizes over overlapping non-null fields for partial queries.
    """
    w_sum = 0.0
    total = 0.0
    if c1.get("pat_6way") is not None and c2.get("pat_6way") is not None:
        total += 0.35 * (1.0 if c1["pat_6way"] == c2["pat_6way"] else 0.0)
        w_sum += 0.35
    if c1.get("hops") is not None and c2.get("hops") is not None:
        s_hops = 1.0 - min(1.0, abs(float(c1["hops"]) - float(c2["hops"])) / 2.0)
        total += 0.25 * s_hops
        w_sum += 0.25
    if c1.get("hidden_masking") is not None and c2.get("hidden_masking") is not None:
        s_mask = 1.0 - min(1.0, abs(float(c1["hidden_masking"]) - float(c2["hidden_masking"])))
        total += 0.25 * s_mask
        w_sum += 0.25
    if c1.get("cross_panel_link") is not None and c2.get("cross_panel_link") is not None:
        total += 0.15 * (1.0 if int(c1["cross_panel_link"]) == int(c2["cross_panel_link"]) else 0.0)
        w_sum += 0.15
    return (total / w_sum) if w_sum > 0.0 else None


def sim_block_e1(e1_a: dict[str, Any], e1_b: dict[str, Any]) -> float | None:
    """Permutation-invariant choice-structure similarity (E1).

    Supports both full E1 records and partial presentation-only queries.
    """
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


def sim_block_d_slot(d1: dict[str, Any], d2: dict[str, Any]) -> float | None:
    """Continuous normalized Gower similarity on exam slot (q_num, page_num, score).

    Returns None if candidate lacks a valid exam slot (q_num or score is None).
    Re-normalizes over overlapping components when page_num is absent.
    """
    if d2.get("q_num") is None or d2.get("score") is None:
        return None
    w_sum = 0.0
    total = 0.0
    if d1.get("q_num") is not None and d2.get("q_num") is not None:
        s_q = 1.0 - min(1.0, abs(float(d1["q_num"]) - float(d2["q_num"])) / 24.0)
        total += 0.30 * s_q
        w_sum += 0.30
    if d1.get("page_num") is not None and d2.get("page_num") is not None:
        s_p = 1.0 - min(1.0, abs(float(d1["page_num"]) - float(d2["page_num"])) / 5.0)
        total += 0.25 * s_p
        w_sum += 0.25
    if d1.get("score") is not None and d2.get("score") is not None:
        s_s = 1.0 - min(1.0, abs(float(d1["score"]) - float(d2["score"])) / 1.0)
        total += 0.45 * s_s
        w_sum += 0.45
    return (total / w_sum) if w_sum > 0.0 else None


def normalize_weights(weights: Sequence[float]) -> tuple[float, float, float]:
    if len(weights) != 3:
        raise ValueError(f"Expected 3 weights (A, B, C), got {len(weights)}")
    vals = [float(w) for w in weights]
    if any(not math.isfinite(w) for w in vals):
        raise ValueError(f"Weights must be finite numbers, got {weights!r}")
    if any(w < 0.0 for w in vals):
        raise ValueError(f"Weights must be non-negative, got {weights!r}")
    total = sum(vals)
    if total <= 0.0:
        raise ValueError(f"Sum of weights must be > 0, got {weights!r}")
    return (vals[0] / total, vals[1] / total, vals[2] / total)


def parse_weights_arg(raw: str | Sequence[float]) -> tuple[float, float, float]:
    if not isinstance(raw, str):
        return normalize_weights(raw)
    text = raw.strip()
    if not text:
        raise ValueError("Empty weights string")
    sep = ":" if ":" in text else ("," if "," in text else None)
    parts = text.split(sep) if sep else text.split()
    try:
        nums = [float(p.strip()) for p in parts if p.strip() != ""]
    except ValueError as exc:
        raise ValueError(f"Invalid weights syntax: {raw!r}") from exc
    return normalize_weights(nums)


def load_recipes(recipes_path: Path = DEFAULT_RECIPES_PATH) -> dict[str, Any]:
    if not recipes_path.exists():
        return {}
    return json.loads(recipes_path.read_text(encoding="utf-8"))


def load_preset_specs(recipes_path: Path = DEFAULT_RECIPES_PATH) -> dict[str, PresetSpec]:
    raw = load_recipes(recipes_path)
    presets_raw = raw.get("presets")
    if not isinstance(presets_raw, dict):
        return {}
    parsed: dict[str, PresetSpec] = {}
    for name, cfg in presets_raw.items():
        if not isinstance(cfg, dict):
            continue
        w = cfg.get("weights")
        if not isinstance(w, list) or len(w) != 3:
            continue
        try:
            norm_w = normalize_weights(w)
        except ValueError:
            continue
        mode = str(cfg.get("mode", "aux_damp")).strip()
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown preset mode {mode!r} in {name!r}; expected one of {VALID_MODES}")
        parsed[str(name)] = PresetSpec(
            name=str(name),
            weights=norm_w,
            mode=mode,
            purpose=str(cfg.get("purpose", "")),
        )
    return parsed


def load_aux_damp(recipes_path: Path = DEFAULT_RECIPES_PATH) -> float:
    raw = load_recipes(recipes_path)
    val = raw.get("aux_damp")
    if val is not None:
        try:
            return float(val)
        except (TypeError, ValueError):
            pass
    return DEFAULT_AUX_DAMP


def load_sp_subweights(recipes_path: Path = DEFAULT_RECIPES_PATH) -> dict[str, float]:
    raw = load_recipes(recipes_path)
    spec = raw.get("sp_projection_spec")
    if isinstance(spec, dict) and isinstance(spec.get("sub_weights"), dict):
        return {str(k): float(v) for k, v in spec["sub_weights"].items()}
    return {}


def load_discipline_dims(recipes_path: Path = DEFAULT_RECIPES_PATH) -> list[tuple[int, str]]:
    raw = load_recipes(recipes_path)
    mapping = raw.get("block_a_discipline_dims")
    if isinstance(mapping, dict) and mapping:
        pairs = [(int(idx_str), str(name)) for idx_str, name in mapping.items()]
        return sorted(pairs, key=lambda pair: pair[0])
    return []


def load_sp_labels(recipes_path: Path = DEFAULT_RECIPES_PATH) -> dict[str, str]:
    raw = load_recipes(recipes_path)
    mapping = raw.get("sp_labels")
    if isinstance(mapping, dict) and mapping:
        return dict(sorted((str(k), str(v)) for k, v in mapping.items() if str(k).strip()))
    return {}


def transform_block_b(
    block_b: np.ndarray,
    *,
    mode: str = "aux_damp",
    aux_damp: float = DEFAULT_AUX_DAMP,
    sp_subweights: dict[str, float] | None = None,
) -> np.ndarray:
    b = np.asarray(block_b, dtype=np.float64).copy()
    if b.shape[0] < 8:
        return _l2(b)
    if mode == "core_7d":
        b[7] = 0.0
    elif mode == "sp" and sp_subweights:
        b[7] *= float(sp_subweights["w_multi_panel"])
    elif mode == "aux_damp":
        b[7] *= float(aux_damp)
    return _l2(b)


def transform_block_c(
    block_c: np.ndarray,
    *,
    mode: str = "aux_damp",
    aux_damp: float = DEFAULT_AUX_DAMP,
    sp_subweights: dict[str, float] | None = None,
) -> np.ndarray:
    c = np.asarray(block_c, dtype=np.float64).copy()
    if c.shape[0] >= 11:
        if mode == "sp" and sp_subweights:
            c[0:6] *= float(sp_subweights["w_pat"])
            c[6:9] *= float(sp_subweights["w_hops"])
            c[9] *= float(sp_subweights["w_cross"])
            c[10] *= float(sp_subweights["w_mask"])
        elif mode == "aux_damp":
            c[9] *= float(aux_damp)
            c[10] *= float(aux_damp)
    return _l2(c)


def combine_block_vectors(
    block_a: np.ndarray,
    block_b: np.ndarray,
    block_c: np.ndarray,
    weights: Sequence[float] = (0.4, 0.3, 0.3),
    *,
    mode: str = "aux_damp",
    aux_damp: float = DEFAULT_AUX_DAMP,
    sp_subweights: dict[str, float] | None = None,
) -> np.ndarray:
    w_a, w_b, w_c = normalize_weights(weights)
    na = _l2(block_a)
    nb = transform_block_b(block_b, mode=mode, aux_damp=aux_damp, sp_subweights=sp_subweights)
    nc = transform_block_c(block_c, mode=mode, aux_damp=aux_damp, sp_subweights=sp_subweights)
    combined = np.concatenate(
        [
            na * math.sqrt(w_a),
            nb * math.sqrt(w_b),
            nc * math.sqrt(w_c),
        ]
    )
    return _l2(combined)


TEXTBOOK_COUNT_SCALE_NOTE = "2..5 (검정 교과서 5종 중 합의 수록 수; 4~5=공통 핵심, 2~3=일부 교과서 소재)"


def project_standard(standard: dict[str, Any], role: str = "full") -> dict[str, Any]:
    """Project a standard dictionary according to role (`generate` | `audit` | `full`).

    Shared by Track 1 CLI (`llm_search.py`) and Track 2 (`rank4_studio/server.py`).
    """
    if role not in VALID_ROLES:
        raise ValueError(f"Unknown role {role!r}; expected one of {VALID_ROLES}")
    if role == "full":
        out = dict(standard)
        out["textbook_count_scale"] = TEXTBOOK_COUNT_SCALE_NOTE
        return out
    if role == "generate":
        return {
            "id": standard.get("id", ""),
            "subject": standard.get("subject", ""),
            "parent_id": standard.get("parent_id", ""),
            "domain": standard.get("domain", ""),
            "textbook_count_scale": TEXTBOOK_COUNT_SCALE_NOTE,
            "standard_text": standard.get("standard_text", ""),
            "explanation": standard.get("explanation"),
            "inquiry_activities": standard.get("inquiry_activities", []),
            "core_indicators": standard.get("core_indicators", {}),
            "ring_concepts": standard.get("ring_concepts", {}),
            "consensus_semi_verbs": standard.get("consensus_semi_verbs", []),
            "generation_scope": standard.get("generation_scope", {}),
        }
    # role == "audit"
    gen_scope = standard.get("generation_scope") or {}
    return {
        "id": standard.get("id", ""),
        "subject": standard.get("subject", ""),
        "parent_id": standard.get("parent_id", ""),
        "domain": standard.get("domain", ""),
        "textbook_count_scale": TEXTBOOK_COUNT_SCALE_NOTE,
        "standard_text": standard.get("standard_text", ""),
        "explanation": standard.get("explanation"),
        "core_indicators": standard.get("core_indicators", {}),
        "quant_ceiling": gen_scope.get("quant_ceiling"),
        "audit_guards": standard.get("audit_guards", {}),
    }


def sanitize_question_payload(question_json: dict[str, Any]) -> dict[str, Any]:
    return {
        k: question_json[k]
        for k in QUESTION_JSON_ALLOWLIST
        if k in question_json and question_json[k] not in (None, "", [])
    }


def normalize_b_tag(tag: str) -> str:
    cleaned = tag.strip().lower()
    if not cleaned:
        raise ValueError("Empty b_tag")
    if not cleaned.startswith("b_"):
        cleaned = f"b_{cleaned}"
    if cleaned not in KNOWN_B_TAGS:
        raise ValueError(f"Unknown b_tag {tag!r}; expected one of {KNOWN_B_TAGS}")
    return cleaned


def split_cli_tokens(values: Sequence[str] | None) -> list[str]:
    """Accept both space-separated (`nargs='+'`) and comma-separated tokens (PowerShell-safe)."""
    if not values:
        return []
    out: list[str] = []
    for raw in values:
        for part in str(raw).split(","):
            tok = part.strip()
            if tok:
                out.append(tok)
    return out


class V4SearchEngine:
    """Read-only search engine over unified_v4_287.db."""

    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        recipes_path: Path = DEFAULT_RECIPES_PATH,
        slot_clusters_path: Path | None = DEFAULT_SLOT_CLUSTERS_PATH,
        draft_slots_path: Path | None = DEFAULT_DRAFT_SLOTS_PATH,
    ) -> None:
        self.db_path = Path(db_path).resolve()
        self.recipes_path = Path(recipes_path).resolve()
        self.slot_clusters_path = Path(slot_clusters_path).resolve() if slot_clusters_path else None
        self.draft_slots_path = Path(draft_slots_path).resolve() if draft_slots_path else None
        if not self.db_path.exists():
            raise FileNotFoundError(f"v4 DB not found: {self.db_path}")

        self.presets: dict[str, PresetSpec] = load_preset_specs(self.recipes_path)
        self.aux_damp: float = load_aux_damp(self.recipes_path)
        self.sp_subweights: dict[str, float] = load_sp_subweights(self.recipes_path)
        self.discipline_dims: list[tuple[int, str]] = load_discipline_dims(self.recipes_path)

        self.standards: dict[str, dict[str, Any]] = {}
        self.items: dict[str, SearchItem] = {}
        self.item_ids: tuple[str, ...] = ()
        self.slot_data: dict[str, Any] | None = None
        self._slot_a_compact: dict[str, np.ndarray] = {}
        self._slot_bc_compact: dict[str, np.ndarray] = {}
        self.last_search_meta: dict[str, Any] = {}
        self._load_db()
        self._load_slot_clusters()

    def _load_db(self) -> None:
        uri = f"file:{self.db_path.as_posix()}?mode=ro"
        con = sqlite3.connect(uri, uri=True)
        con.row_factory = sqlite3.Row
        try:
            for row in con.execute(
                """
                SELECT id, subject, parent_id, domain, standard_text, explanation,
                       inquiry_activities_json, core_indicators_json, ring_concepts_json,
                       consensus_semi_verbs_json, generation_scope_json, audit_guards_json
                FROM standards
                ORDER BY id
                """
            ).fetchall():
                sid = str(row["id"])
                self.standards[sid] = {
                    "id": sid,
                    "subject": row["subject"],
                    "parent_id": row["parent_id"],
                    "domain": row["domain"],
                    "standard_text": row["standard_text"],
                    "explanation": row["explanation"],
                    "inquiry_activities": json.loads(row["inquiry_activities_json"]),
                    "core_indicators": json.loads(row["core_indicators_json"]),
                    "ring_concepts": json.loads(row["ring_concepts_json"]),
                    "consensus_semi_verbs": json.loads(row["consensus_semi_verbs_json"]),
                    "generation_scope": json.loads(row["generation_scope_json"]),
                    "audit_guards": json.loads(row["audit_guards_json"]),
                }

            has_e2 = (
                con.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='e2_item_metrics'"
                ).fetchone()
                is not None
            )
            has_e1 = (
                con.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='e1_choice_structure'"
                ).fetchone()
                is not None
            )
            e2_select = ", e2.raw_error_rate" if has_e2 else ", NULL AS raw_error_rate"
            e2_join = "LEFT JOIN e2_item_metrics e2 ON q.id = e2.item_id" if has_e2 else ""
            e1_select = (
                ", e1.presentation_type, e1.is_combo_applicable, e1.canonical_equiv_class, e1.mean_statements_per_choice"
                if has_e1
                else ", NULL AS presentation_type, NULL AS is_combo_applicable, NULL AS canonical_equiv_class, NULL AS mean_statements_per_choice"
            )
            e1_join = "LEFT JOIN e1_choice_structure e1 ON q.id = e1.item_id" if has_e1 else ""

            # Load observed page_num from slot_clusters_v1.json if available
            observed_pages: dict[str, int] = {}
            if self.slot_clusters_path and self.slot_clusters_path.exists():
                try:
                    sd_raw = json.loads(self.slot_clusters_path.read_text(encoding="utf-8"))
                    for si_id, si_rec in (sd_raw.get("items") or {}).items():
                        if si_rec.get("slot_source") == "observed" and si_rec.get("page") is not None:
                            observed_pages[str(si_id)] = int(si_rec["page"])
                except Exception:
                    pass

            # Load estimated slots for unslotted draft items (same fields, marked slot_source='estimated')
            draft_estimates: dict[str, dict[str, Any]] = {}
            if self.draft_slots_path and self.draft_slots_path.exists():
                try:
                    de_raw = json.loads(self.draft_slots_path.read_text(encoding="utf-8"))
                    for de_id, de_rec in (de_raw.get("items") or {}).items():
                        if isinstance(de_rec, dict):
                            draft_estimates[str(de_id)] = de_rec
                except Exception:
                    pass

            # Explicitly omit questions.standard_ids_json (pre-retagging raw trap).
            rows = con.execute(
                f"""
                SELECT q.id, q.dataset, q.sub_source, q.exam_id, q.q_num, q.score,
                       q.image_path, q.secondary_standard_ids_json, q.question_json,
                       q.answer_json, q.intent, q.explanation,
                       fv.primary_standard, fv.domain_num, fv.block_a_json,
                       fv.block_b_json, fv.block_c_json, fv.dci_primary,
                       fv.dci_secondary_json, fv.sp_primary, fv.hops, fv.pat_6way,
                       fv.b_tags_json, fv.cross_panel_link, fv.hidden_masking
                       {e2_select}
                       {e1_select}
                FROM questions q
                JOIN fair_vectors fv ON q.id = fv.id
                {e2_join}
                {e1_join}
                ORDER BY q.id
                """
            ).fetchall()

            items: dict[str, SearchItem] = {}
            for row in rows:
                iid = str(row["id"])
                sec_raw = json.loads(row["secondary_standard_ids_json"] or "[]")
                sec_stds = tuple(str(s) for s in sec_raw if s)
                b_tags_raw = json.loads(row["b_tags_json"] or "[]")
                dci_sec_raw = json.loads(row["dci_secondary_json"] or "[]")
                q_obj = json.loads(row["question_json"] or "{}")
                ans_raw = row["answer_json"]
                ans_obj = json.loads(ans_raw) if ans_raw not in (None, "") else None
                prim_std = str(row["primary_standard"] or "")
                dom_name = str(self.standards.get(prim_std, {}).get("domain", "") or "")
                err_raw = row["raw_error_rate"]
                err_val = round(float(err_raw), 1) if err_raw is not None else None
                mean_stmt_raw = row["mean_statements_per_choice"]
                raw_q = int(row["q_num"]) if row["q_num"] is not None else None
                raw_score = float(row["score"]) if row["score"] is not None else None
                obs_page = observed_pages.get(iid)

                if raw_score is None and iid in draft_estimates:
                    est = draft_estimates[iid]
                    q_num_val: int | None = int(est["q_num"]) if est.get("q_num") is not None else raw_q
                    score_val: float | None = float(est["score"]) if est.get("score") is not None else None
                    page_val: int | None = int(est["page_num"]) if est.get("page_num") is not None else None
                    slot_source_val = "estimated"
                elif obs_page is not None and raw_score is not None:
                    q_num_val = raw_q
                    score_val = raw_score
                    page_val = obs_page
                    slot_source_val = "observed"
                elif raw_q is not None and raw_score is not None:
                    q_num_val = raw_q
                    score_val = raw_score
                    page_val = None
                    slot_source_val = "observed_partial"
                else:
                    q_num_val = raw_q
                    score_val = raw_score
                    page_val = obs_page
                    slot_source_val = "missing"

                items[iid] = SearchItem(
                    item_id=iid,
                    dataset=str(row["dataset"] or ""),
                    sub_source=str(row["sub_source"] or ""),
                    exam_id=str(row["exam_id"] or ""),
                    q_num=q_num_val,
                    score=score_val,
                    page_num=page_val,
                    slot_source=slot_source_val,
                    image_path=str(row["image_path"]) if row["image_path"] else None,
                    primary_standard=prim_std,
                    secondary_standards=sec_stds,
                    domain_num=int(row["domain_num"]) if row["domain_num"] is not None else None,
                    domain=dom_name,
                    error_rate=err_val,
                    dci_primary=str(row["dci_primary"] or ""),
                    dci_secondary=tuple(dci_sec_raw) if isinstance(dci_sec_raw, list) else (),
                    sp_primary=str(row["sp_primary"] or ""),
                    hops=int(row["hops"]),
                    pat_6way=str(row["pat_6way"] or ""),
                    b_tags=tuple(str(t) for t in b_tags_raw if t),
                    cross_panel_link=int(row["cross_panel_link"]),
                    hidden_masking=float(row["hidden_masking"]),
                    presentation_type=str(row["presentation_type"]) if row["presentation_type"] else None,
                    is_combo_applicable=int(row["is_combo_applicable"]) if row["is_combo_applicable"] is not None else None,
                    canonical_equiv_class=str(row["canonical_equiv_class"]) if row["canonical_equiv_class"] else None,
                    mean_statements_per_choice=float(mean_stmt_raw) if mean_stmt_raw is not None else None,
                    block_a=np.asarray(json.loads(row["block_a_json"]), dtype=np.float64),
                    block_b=np.asarray(json.loads(row["block_b_json"]), dtype=np.float64),
                    block_c=np.asarray(json.loads(row["block_c_json"]), dtype=np.float64),
                    question_json=q_obj if isinstance(q_obj, dict) else {},
                    answer_json=ans_obj,
                    intent=str(row["intent"]) if row["intent"] else None,
                    explanation=str(row["explanation"]) if row["explanation"] else None,
                )
            self.items = items
            self.item_ids = tuple(items.keys())
        finally:
            con.close()

    def normalize_std_id(self, raw_std: str) -> str:
        tok = raw_std.strip()
        if not tok:
            raise ValueError("Empty standard ID")
        if tok in self.standards:
            return tok
        prefixed = f"10통과{tok}"
        if prefixed in self.standards:
            return prefixed
        raise ValueError(f"Unknown standard ID: {raw_std!r}")

    def resolve_seed_items(self, item_ids: Sequence[str]) -> list[SearchItem]:
        if not item_ids:
            raise ValueError("At least one seed item_id is required")
        seen: set[str] = set()
        seeds: list[SearchItem] = []
        for raw_id in item_ids:
            iid = raw_id.strip()
            if not iid:
                raise ValueError("Empty item_id in seed list")
            if iid in seen:
                raise ValueError(f"Duplicate seed item_id: {iid!r}")
            if iid not in self.items:
                raise ValueError(f"Unknown item_id (not in unified_v4_287.db): {iid!r}")
            seen.add(iid)
            seeds.append(self.items[iid])
        return seeds

    def resolve_spec(
        self,
        *,
        preset: str | None = None,
        weights: str | Sequence[float] | None = None,
    ) -> PresetSpec:
        if weights is not None:
            norm_w = parse_weights_arg(weights)
            return PresetSpec(
                name=f"custom({norm_w[0]:.2f}:{norm_w[1]:.2f}:{norm_w[2]:.2f})",
                weights=norm_w,
                mode="aux_damp",
                purpose="Custom Block A:B:C weights",
            )
        preset_name = (preset or "balanced").strip()
        if preset_name not in self.presets:
            raise ValueError(
                f"Unknown preset {preset_name!r}; available: {sorted(self.presets.keys())}"
            )
        return self.presets[preset_name]

    def get_standards(
        self,
        std_ids: Sequence[str] | None = None,
        *,
        role: str = "full",
    ) -> list[dict[str, Any]]:
        if role not in VALID_ROLES:
            raise ValueError(f"Unknown role {role!r}; expected one of {VALID_ROLES}")
        if not std_ids:
            target_ids = list(self.standards.keys())
        else:
            seen: set[str] = set()
            target_ids = []
            for raw in std_ids:
                sid = self.normalize_std_id(raw)
                if sid not in seen:
                    seen.add(sid)
                    target_ids.append(sid)
        return [project_standard(self.standards[sid], role=role) for sid in target_ids]

    def search_neighbors(
        self,
        seed_ids: Sequence[str] | None = None,
        *,
        structure_seed_ids: Sequence[str] | None = None,
        query_b_tags: Sequence[str] | None = None,
        query_c: dict[str, Any] | None = None,
        query_e1: dict[str, Any] | None = None,
        query_slot: dict[str, Any] | None = None,
        preset: str | None = None,
        weights: str | Sequence[float] | None = None,
        w_e1: float | None = None,
        w_d: float | None = None,
        top_k: int = 10,
        stds: Sequence[str] | None = None,
        primary_only: bool = False,
        exclude_seed_stds: bool = False,
        exclude_items: Sequence[str] | None = None,
        min_sim: float | None = None,
        max_sim: float | None = None,
        min_hops: int | None = None,
        b_tags: Sequence[str] | None = None,
        cross_panel: int | None = None,
        dataset: str | None = None,
        include_seeds: bool = False,
    ) -> tuple[PresetSpec, list[SearchItem], list[NeighborHit]]:
        if top_k <= 0:
            raise ValueError(f"top_k must be > 0, got {top_k}")
        if cross_panel is not None and cross_panel not in (0, 1):
            raise ValueError(f"cross_panel must be 0 or 1, got {cross_panel!r}")
        if min_sim is not None and max_sim is not None and min_sim > max_sim:
            raise ValueError(f"min_sim ({min_sim}) must be <= max_sim ({max_sim})")
        if w_e1 is not None and (not math.isfinite(w_e1) or w_e1 < 0.0):
            raise ValueError(f"w_e1 must be a finite non-negative number, got {w_e1!r}")
        if w_d is not None and (not math.isfinite(w_d) or w_d < 0.0):
            raise ValueError(f"w_d must be a finite non-negative number, got {w_d!r}")

        # Validate explicit attribute queries upfront
        q_b_override: frozenset[str] | None = None
        if query_b_tags is not None:
            q_b_override = frozenset(normalize_b_tag(t) for t in query_b_tags)

        q_c_override: dict[str, Any] | None = None
        if query_c:
            q_c_override = {}
            if query_c.get("pat_6way") is not None:
                pat = str(query_c["pat_6way"]).strip()
                if pat not in VALID_PAT_6WAY:
                    raise ValueError(f"Invalid query pat_6way {pat!r}; expected one of {sorted(VALID_PAT_6WAY)}")
                q_c_override["pat_6way"] = pat
            if query_c.get("hops") is not None:
                h_val = int(query_c["hops"])
                if not (1 <= h_val <= 3):
                    raise ValueError(f"query hops must be 1..3, got {h_val}")
                q_c_override["hops"] = h_val
            if query_c.get("hidden_masking") is not None:
                m_val = float(query_c["hidden_masking"])
                if not (0.0 <= m_val <= 1.0):
                    raise ValueError(f"query hidden_masking must be in [0, 1], got {m_val}")
                q_c_override["hidden_masking"] = m_val
            if query_c.get("cross_panel_link") is not None:
                x_val = int(query_c["cross_panel_link"])
                if x_val not in (0, 1):
                    raise ValueError(f"query cross_panel_link must be 0 or 1, got {x_val}")
                q_c_override["cross_panel_link"] = x_val
            if not q_c_override:
                q_c_override = None

        q_e1_override: dict[str, Any] | None = None
        if query_e1:
            q_e1_override = {}
            if query_e1.get("presentation_type") is not None:
                pres = str(query_e1["presentation_type"]).strip()
                if pres not in VALID_PRESENTATION_TYPES:
                    raise ValueError(
                        f"Invalid query presentation_type {pres!r}; expected one of {sorted(VALID_PRESENTATION_TYPES)}"
                    )
                q_e1_override["presentation_type"] = pres
                q_e1_override["is_combo_applicable"] = 0 if pres == "other" else 1
            if query_e1.get("canonical_equiv_class") is not None:
                canon = str(query_e1["canonical_equiv_class"]).strip()
                if canon not in CANONICAL_EQUIV_CLASS_MEAN_STMTS:
                    raise ValueError(
                        f"Invalid query canonical_equiv_class {canon!r}; expected one of {sorted(CANONICAL_EQUIV_CLASS_MEAN_STMTS)}"
                    )
                q_e1_override["canonical_equiv_class"] = canon
                q_e1_override["mean_statements_per_choice"] = CANONICAL_EQUIV_CLASS_MEAN_STMTS[canon]
                q_e1_override.setdefault("is_combo_applicable", 1)
            if not q_e1_override:
                q_e1_override = None

        q_slot_override: dict[str, Any] | None = None
        if query_slot:
            q_slot_override = {}
            if query_slot.get("q_num") is not None:
                qn = int(query_slot["q_num"])
                if not (1 <= qn <= 25):
                    raise ValueError(f"target_q must be 1..25, got {qn}")
                q_slot_override["q_num"] = qn
            if query_slot.get("page_num") is not None:
                pn = int(query_slot["page_num"])
                if not (1 <= pn <= 6):
                    raise ValueError(f"target_page must be 1..6, got {pn}")
                q_slot_override["page_num"] = pn
            if query_slot.get("score") is not None:
                sc = float(query_slot["score"])
                if sc not in VALID_SCORES:
                    raise ValueError(f"target_score must be one of {sorted(VALID_SCORES)}, got {sc}")
                q_slot_override["score"] = sc
            if not q_slot_override:
                q_slot_override = None

        has_any_query = bool(
            seed_ids or structure_seed_ids or q_b_override is not None or q_c_override or q_e1_override or q_slot_override
        )
        if not has_any_query:
            raise ValueError("Specify --items or at least one --query-* / --target-* attribute")

        spec = self.resolve_spec(preset=preset, weights=weights)
        seeds = self.resolve_seed_items(seed_ids) if seed_ids else []
        struct_seeds = (
            self.resolve_seed_items(structure_seed_ids)
            if structure_seed_ids
            else seeds
        )
        seed_id_set = {s.item_id for s in seeds} | {s.item_id for s in struct_seeds}

        exclude_id_set: set[str] = set()
        if exclude_items:
            for raw_id in exclude_items:
                eid = raw_id.strip()
                if not eid:
                    continue
                if eid not in self.items:
                    raise ValueError(f"Unknown exclude item_id (not in unified_v4_287.db): {eid!r}")
                exclude_id_set.add(eid)

        filter_stds: set[str] | None = None
        if stds:
            filter_stds = {self.normalize_std_id(s) for s in stds}

        seed_std_set: set[str] = set()
        if exclude_seed_stds:
            for s in seeds:
                if s.primary_standard:
                    seed_std_set.add(s.primary_standard)

        required_b_tags: set[str] | None = None
        if b_tags:
            required_b_tags = {normalize_b_tag(t) for t in b_tags}

        # Build per-block query representations (None when absent -> weight auto-dropped & re-normalized)
        q_a: np.ndarray | None = (
            _l2(np.mean([_l2(s.block_a) for s in seeds], axis=0)) if seeds else None
        )
        q_b_sets: list[frozenset[str]] | None = (
            [q_b_override]
            if q_b_override is not None
            else ([frozenset(s.b_tags) for s in struct_seeds] if struct_seeds else None)
        )
        q_c_dicts: list[dict[str, Any]] | None = (
            [q_c_override]
            if q_c_override is not None
            else (
                [
                    {
                        "pat_6way": s.pat_6way,
                        "hops": s.hops,
                        "hidden_masking": s.hidden_masking,
                        "cross_panel_link": s.cross_panel_link,
                    }
                    for s in struct_seeds
                ]
                if struct_seeds
                else None
            )
        )
        q_e1_dicts: list[dict[str, Any]] | None = (
            [q_e1_override]
            if q_e1_override is not None
            else (
                [
                    {
                        "presentation_type": s.presentation_type,
                        "is_combo_applicable": s.is_combo_applicable,
                        "canonical_equiv_class": s.canonical_equiv_class,
                        "mean_statements_per_choice": s.mean_statements_per_choice,
                    }
                    for s in struct_seeds
                    if s.presentation_type is not None
                ]
                or None
            )
        )
        q_slot_dicts: list[dict[str, Any]] | None = (
            [q_slot_override]
            if q_slot_override is not None
            else (
                [
                    {"q_num": s.q_num, "page_num": s.page_num, "score": s.score}
                    for s in struct_seeds
                    if s.q_num is not None and s.score is not None
                ]
                or None
            )
        )

        # Resolve block weights with automatic missing-block dropping & re-normalization
        raw_w: dict[str, float] = {
            "A": float(spec.weights[0]),
            "B": float(spec.weights[1]),
            "C": float(spec.weights[2]),
            "E1": float(w_e1) if w_e1 is not None else (0.15 if q_e1_override else 0.0),
            "D": float(w_d) if w_d is not None else (0.25 if q_slot_override else 0.0),
        }
        if q_a is None:
            raw_w["A"] = 0.0
        if q_b_sets is None:
            raw_w["B"] = 0.0
        if q_c_dicts is None:
            raw_w["C"] = 0.0
        if q_e1_dicts is None:
            raw_w["E1"] = 0.0
        if q_slot_dicts is None:
            raw_w["D"] = 0.0

        active_blocks = [b for b in ("A", "B", "C", "E1", "D") if raw_w[b] > 0.0]
        if not active_blocks:
            raise ValueError("No active similarity blocks with positive weight after query feature check")
        w_tot = sum(raw_w[b] for b in active_blocks)
        active_weights: dict[str, float] = {b: raw_w[b] / w_tot for b in active_blocks}

        scored: list[tuple[float, str, NeighborHit]] = []
        n_skipped_missing_slot = 0

        for iid in self.item_ids:
            if not include_seeds and iid in seed_id_set:
                continue
            if iid in exclude_id_set:
                continue
            cand = self.items[iid]

            if dataset and cand.dataset != dataset:
                continue
            if min_hops is not None and cand.hops < min_hops:
                continue
            if cross_panel is not None and cand.cross_panel_link != cross_panel:
                continue
            if exclude_seed_stds and cand.primary_standard in seed_std_set:
                continue
            if filter_stds is not None:
                cand_stds = (
                    {cand.primary_standard} if primary_only else set(cand.all_standards)
                )
                if not (cand_stds & filter_stds):
                    continue
            if required_b_tags is not None:
                if not required_b_tags.issubset(set(cand.b_tags)):
                    continue

            sim_a: float | None = None
            sim_b: float | None = None
            sim_c: float | None = None
            sim_e1: float | None = None
            sim_d: float | None = None

            if q_a is not None:
                sim_a = sim_block_a_cosine(q_a, cand.block_a)
            if q_b_sets is not None:
                cand_b = frozenset(cand.b_tags)
                sim_b = sum(sim_block_b_jaccard(qb, cand_b) for qb in q_b_sets) / len(q_b_sets)
            if q_c_dicts is not None:
                cand_c = {
                    "pat_6way": cand.pat_6way,
                    "hops": cand.hops,
                    "hidden_masking": cand.hidden_masking,
                    "cross_panel_link": cand.cross_panel_link,
                }
                c_vals = [v for qc in q_c_dicts if (v := sim_block_c_gower(qc, cand_c)) is not None]
                sim_c = (sum(c_vals) / len(c_vals)) if c_vals else None
            if "E1" in active_weights:
                assert q_e1_dicts is not None
                cand_e1 = {
                    "presentation_type": cand.presentation_type,
                    "is_combo_applicable": cand.is_combo_applicable,
                    "canonical_equiv_class": cand.canonical_equiv_class,
                    "mean_statements_per_choice": cand.mean_statements_per_choice,
                }
                e1_vals = [v for qe in q_e1_dicts if (v := sim_block_e1(qe, cand_e1)) is not None]
                sim_e1 = (sum(e1_vals) / len(e1_vals)) if e1_vals else None
            if "D" in active_weights:
                assert q_slot_dicts is not None
                cand_d = {"q_num": cand.q_num, "page_num": cand.page_num, "score": cand.score}
                d_vals = [v for qd in q_slot_dicts if (v := sim_block_d_slot(qd, cand_d)) is not None]
                if not d_vals:
                    n_skipped_missing_slot += 1
                    continue
                sim_d = sum(d_vals) / len(d_vals)

            # Candidate-level re-normalization over non-None active block scores
            block_vals = {"A": sim_a, "B": sim_b, "C": sim_c, "E1": sim_e1, "D": sim_d}
            cand_w_sum = 0.0
            cand_total = 0.0
            for b, bw in active_weights.items():
                bv = block_vals[b]
                if bv is not None:
                    cand_total += bw * bv
                    cand_w_sum += bw
            if cand_w_sum <= 0.0:
                continue
            sim_all_raw = cand_total / cand_w_sum

            if max_sim is not None and sim_all_raw > max_sim:
                continue

            hit = NeighborHit(
                item=cand,
                sim_all=round(sim_all_raw, 6),
                sim_a=round(sim_a, 6) if sim_a is not None else None,
                sim_b=round(sim_b, 6) if sim_b is not None else None,
                sim_c=round(sim_c, 6) if sim_c is not None else None,
                sim_e1=round(sim_e1, 6) if sim_e1 is not None else None,
                sim_d=round(sim_d, 6) if sim_d is not None else None,
            )
            scored.append((sim_all_raw, iid, hit))

        # Sort & threshold on UNROUNDED sim_all_raw
        scored.sort(key=lambda entry: (-entry[0], entry[1]))
        if min_sim is not None:
            passing = [entry for entry in scored if entry[0] >= min_sim]
        else:
            passing = scored

        final_hits = [entry[2] for entry in passing[:top_k]]
        if not final_hits:
            support_status = "abstain_no_support"
        elif len(final_hits) < top_k:
            support_status = "partial_support"
        else:
            support_status = "strong_support"

        best_below = scored[0][2] if (not final_hits and scored) else None
        self.last_search_meta = {
            "active_weights": {b: round(w, 4) for b, w in active_weights.items()},
            "total_candidates": len(scored),
            "n_skipped_missing_slot": n_skipped_missing_slot,
            "support_status": support_status,
            "min_sim": min_sim,
            "best_below_threshold": best_below,
        }
        return spec, seeds, final_hits

    def format_item_record(
        self,
        item: SearchItem,
        *,
        with_text: bool = False,
        with_answer: bool = False,
    ) -> dict[str, Any]:
        rec: dict[str, Any] = {
            "item_id": item.item_id,
            "dataset": item.dataset,
            "exam_id": item.exam_id,
            "q_num": item.q_num,
            "score": item.score,
            "page_num": item.page_num,
            "slot_source": item.slot_source,
            "domain": item.domain,
            "primary_standard": item.primary_standard,
            "secondary_standards": list(item.secondary_standards),
            "hops": item.hops,
            "pat_6way": item.pat_6way,
            "b_tags": list(item.b_tags),
            "cross_panel_link": item.cross_panel_link,
            "hidden_masking": item.hidden_masking,
            "presentation_type": item.presentation_type,
            "error_rate": item.error_rate,
            "has_figure": bool(
                item.image_path or item.question_json.get("figure_description")
            ),
            "image_path": item.image_path,
        }
        if with_text:
            rec["question"] = sanitize_question_payload(item.question_json)
        if with_answer:
            rec["answer"] = item.answer_json
            if item.intent:
                rec["intent"] = item.intent
            if item.explanation:
                rec["explanation"] = item.explanation
        return rec

    # -----------------------------------------------------------------------
    # Exam-Slot (3rd Axis: page, q_num, score) + Continuous Kernel Field
    # -----------------------------------------------------------------------
    def _load_slot_clusters(self) -> None:
        if not self.slot_clusters_path or not self.slot_clusters_path.exists():
            return
        self.slot_data = json.loads(self.slot_clusters_path.read_text(encoding="utf-8"))
        dci_vocab: list[str] = list(self.slot_data.get("dci_vocab") or [])
        dci_idx = {d: i for i, d in enumerate(dci_vocab)}
        for iid, it in self.items.items():
            a_dci = np.zeros(len(dci_vocab), dtype=np.float64)
            if it.dci_primary in dci_idx:
                a_dci[dci_idx[it.dci_primary]] = 1.0
            a_dom = np.zeros(6, dtype=np.float64)
            if it.domain_num and 1 <= it.domain_num <= 6:
                a_dom[it.domain_num - 1] = 1.0
            a_disc = np.asarray(it.block_a[815:820], dtype=np.float64)
            self._slot_a_compact[iid] = _l2(np.concatenate([a_dci * 1.2, a_dom * 0.7, a_disc * 0.7]))
            self._slot_bc_compact[iid] = _l2(
                np.concatenate([_l2(it.block_b) * math.sqrt(0.30), _l2(it.block_c) * math.sqrt(0.70)])
            )

    def _require_slot_data(self) -> dict[str, Any]:
        if not self.slot_data:
            raise FileNotFoundError(
                f"Slot clusters sidecar not found: {self.slot_clusters_path}"
            )
        return self.slot_data

    def normalize_slot_id(self, raw_slot: str) -> str:
        sd = self._require_slot_data()
        tok = raw_slot.strip().upper()
        if not tok:
            raise ValueError("Empty slot ID")
        if tok.isdigit():
            tok = f"SLOT_{int(tok):02d}"
        elif not tok.startswith("SLOT_"):
            tok = f"SLOT_{tok}"
        if tok not in sd["slots"]:
            raise ValueError(
                f"Unknown slot ID {raw_slot!r}; available: {sorted(sd['slots'].keys())}"
            )
        return tok

    def list_slots(self) -> dict[str, Any]:
        sd = self._require_slot_data()
        return {
            "schema_version": sd.get("schema_version"),
            "champion_name": sd.get("champion_name"),
            "observed_count": sd.get("observed_count"),
            "projected_count": sd.get("projected_count"),
            "kernel_field_default": sd.get("kernel_field_default"),
            "slots": [sd["slots"][k] for k in sorted(sd["slots"].keys())],
        }

    def _passes_common_filters(
        self,
        cand: SearchItem,
        *,
        filter_stds: set[str] | None,
        primary_only: bool,
        filter_dcis: set[str] | None,
        min_hops: int | None,
        required_b_tags: set[str] | None,
        cross_panel: int | None,
        dataset: str | None,
    ) -> bool:
        if dataset and cand.dataset != dataset:
            return False
        if min_hops is not None and cand.hops < min_hops:
            return False
        if cross_panel is not None and cand.cross_panel_link != cross_panel:
            return False
        if filter_dcis is not None and cand.dci_primary not in filter_dcis:
            return False
        if filter_stds is not None:
            cand_stds = {cand.primary_standard} if primary_only else set(cand.all_standards)
            if not (cand_stds & filter_stds):
                return False
        if required_b_tags is not None and not required_b_tags.issubset(set(cand.b_tags)):
            return False
        return True

    def search_by_slot(
        self,
        raw_slot: str,
        *,
        include_projected: bool = False,
        min_prob: float = 0.15,
        top_k: int = 15,
        stds: Sequence[str] | None = None,
        primary_only: bool = False,
        dcis: Sequence[str] | None = None,
        min_hops: int | None = None,
        b_tags: Sequence[str] | None = None,
        cross_panel: int | None = None,
        dataset: str | None = None,
    ) -> tuple[dict[str, Any], list[SlotHit]]:
        if top_k <= 0:
            raise ValueError(f"top_k must be > 0, got {top_k}")
        if cross_panel is not None and cross_panel not in (0, 1):
            raise ValueError(f"cross_panel must be 0 or 1, got {cross_panel!r}")

        sd = self._require_slot_data()
        slot_id = self.normalize_slot_id(raw_slot)
        slot_meta = sd["slots"][slot_id]
        slot_items = sd["items"]

        filter_stds = {self.normalize_std_id(s) for s in stds} if stds else None
        filter_dcis = {d.strip().upper() for d in dcis if d.strip()} if dcis else None
        required_b_tags = {normalize_b_tag(t) for t in b_tags} if b_tags else None

        # Build slot's read-only A_compact and BC_compact centroids from observed members
        obs_member_ids = [
            iid
            for iid, rec in slot_items.items()
            if rec["slot_source"] == "observed" and rec["slot_id"] == slot_id and iid in self.items
        ]
        cen_a = _l2(np.mean([self._slot_a_compact[iid] for iid in obs_member_ids], axis=0))
        cen_bc = _l2(np.mean([self._slot_bc_compact[iid] for iid in obs_member_ids], axis=0))

        hits: list[SlotHit] = []
        for iid in self.item_ids:
            rec = slot_items.get(iid)
            if not rec:
                continue
            src = rec["slot_source"]
            if src == "observed":
                if rec["slot_id"] != slot_id:
                    continue
            else:
                if not include_projected:
                    continue
                p_d = float(rec["probs_dual"].get(slot_id, 0.0))
                if rec["slot_id"] != slot_id and p_d < min_prob:
                    continue

            cand = self.items[iid]
            if not self._passes_common_filters(
                cand,
                filter_stds=filter_stds,
                primary_only=primary_only,
                filter_dcis=filter_dcis,
                min_hops=min_hops,
                required_b_tags=required_b_tags,
                cross_panel=cross_panel,
                dataset=dataset,
            ):
                continue

            a_fit = float(np.dot(self._slot_a_compact[iid], cen_a))
            bc_fit = float(np.dot(self._slot_bc_compact[iid], cen_bc))
            p_dual = float(rec["probs_dual"].get(slot_id, 0.0))
            p_a = float(rec["probs_a"].get(slot_id, 0.0))
            p_bc = float(rec["probs_bc"].get(slot_id, 0.0))

            if src == "observed":
                rank_score = 1.0 + 0.4 * a_fit + 0.6 * bc_fit
                pos_fit: float | None = 1.0
            else:
                rank_score = p_dual
                pos_fit = None

            hits.append(
                SlotHit(
                    item=cand,
                    slot_id=rec["slot_id"],
                    slot_source=src,
                    page=rec.get("page"),
                    rank_score=round(rank_score, 6),
                    pos_fit=pos_fit,
                    a_fit=round(a_fit, 6),
                    bc_fit=round(bc_fit, 6),
                    prob_dual=round(p_dual, 4),
                    prob_a=round(p_a, 4),
                    prob_bc=round(p_bc, 4),
                )
            )

        hits.sort(key=lambda h: (-h.rank_score, h.item.item_id))
        return slot_meta, hits[:top_k]

    def search_by_kernel(
        self,
        target_q: int,
        *,
        target_score: float | None = None,
        target_page: int | None = None,
        alpha_a: float | None = None,
        sigma_q: float | None = None,
        sigma_p: float | None = None,
        sigma_s: float | None = None,
        include_projected: bool = False,
        max_proj_ratio: float = 0.40,
        w_pos: float = 0.13,
        pos_gamma: float = 1.5,
        w_prob: float = 0.04,
        min_obs_top: int = 2,
        top_k: int = 15,
        stds: Sequence[str] | None = None,
        primary_only: bool = False,
        dcis: Sequence[str] | None = None,
        min_hops: int | None = None,
        b_tags: Sequence[str] | None = None,
        cross_panel: int | None = None,
        dataset: str | None = None,
    ) -> tuple[dict[str, Any], list[SlotHit]]:
        if not (1 <= int(target_q) <= 25):
            raise ValueError(f"target_q must be 1..25, got {target_q}")
        if target_score is not None and float(target_score) not in (1.5, 2.0, 2.5):
            raise ValueError(f"target_score must be 1.5, 2.0, or 2.5, got {target_score}")
        if target_page is not None and not (1 <= int(target_page) <= 6):
            raise ValueError(f"target_page must be 1..6, got {target_page}")
        if top_k <= 0:
            raise ValueError(f"top_k must be > 0, got {top_k}")
        if not (0.0 <= float(max_proj_ratio) <= 1.0):
            raise ValueError(f"max_proj_ratio must be in [0, 1], got {max_proj_ratio}")
        if w_pos < 0.0:
            raise ValueError(f"w_pos must be >= 0, got {w_pos}")
        if pos_gamma <= 0.0:
            raise ValueError(f"pos_gamma must be > 0, got {pos_gamma}")
        if min_obs_top < 0:
            raise ValueError(f"min_obs_top must be >= 0, got {min_obs_top}")
        if cross_panel is not None and cross_panel not in (0, 1):
            raise ValueError(f"cross_panel must be 0 or 1, got {cross_panel!r}")

        sd = self._require_slot_data()
        kf_def = sd["kernel_field_default"]
        sq = float(sigma_q if sigma_q is not None else kf_def["sigma_q"])
        sp = float(sigma_p if sigma_p is not None else kf_def["sigma_p"])
        ss = float(sigma_s if sigma_s is not None else kf_def["sigma_s"])
        default_aa = 0.45 if include_projected else float(kf_def["alpha_a"])
        aa = float(alpha_a if alpha_a is not None else default_aa)
        if not (0.0 <= aa <= 1.0):
            raise ValueError(f"alpha_a must be in [0, 1], got {aa}")

        slot_items = sd["items"]
        obs_ids = [
            iid
            for iid, rec in slot_items.items()
            if rec["slot_source"] == "observed" and iid in self.items
        ]

        # Infer typical page if not explicitly provided
        if target_page is None:
            same_q_pages = [slot_items[iid]["page"] for iid in obs_ids if slot_items[iid]["q_num"] == int(target_q)]
            inferred_page = int(round(float(np.mean(same_q_pages)))) if same_q_pages else max(1, min(6, int(math.ceil(target_q / 4.2))))
        else:
            inferred_page = int(target_page)

        tq_norm = (int(target_q) - 1.0) / 24.0
        tp_norm = (inferred_page - 1.0) / 5.0
        ts_norm = ((float(target_score) - 1.5) / 1.0) if target_score is not None else None

        weights: list[float] = []
        pos_fit_map: dict[str, float] = {}
        for iid in obs_ids:
            rec = slot_items[iid]
            dq = (((rec["q_num"] - 1.0) / 24.0) - tq_norm) / max(sq, 1e-4)
            dp = (((rec["page"] - 1.0) / 5.0) - tp_norm) / max(sp, 1e-4)
            if ts_norm is not None:
                ds = (((rec["score"] - 1.5) / 1.0) - ts_norm) / max(ss, 1e-4)
            else:
                ds = 0.0
            w = math.exp(-0.5 * (dq * dq + dp * dp + ds * ds))
            weights.append(w)
            pos_fit_map[iid] = w

        w_arr = np.asarray(weights, dtype=np.float64)
        w_sum = float(w_arr.sum())
        w_norm = (w_arr / w_sum) if w_sum > 1e-12 else np.ones_like(w_arr) / len(w_arr)

        target_a = _l2(
            np.sum([w_norm[i] * self._slot_a_compact[obs_ids[i]] for i in range(len(obs_ids))], axis=0)
        )
        target_bc = _l2(
            np.sum([w_norm[i] * self._slot_bc_compact[obs_ids[i]] for i in range(len(obs_ids))], axis=0)
        )

        # Infer nearest discrete slot for reference
        slot_weight_acc: dict[str, float] = {}
        for i, iid in enumerate(obs_ids):
            sid = slot_items[iid]["slot_id"]
            slot_weight_acc[sid] = slot_weight_acc.get(sid, 0.0) + float(w_norm[i])
        nearest_slot = max(slot_weight_acc.items(), key=lambda kv: kv[1])[0]

        filter_stds = {self.normalize_std_id(s) for s in stds} if stds else None
        filter_dcis = {d.strip().upper() for d in dcis if d.strip()} if dcis else None
        required_b_tags = {normalize_b_tag(t) for t in b_tags} if b_tags else None

        obs_hits: list[SlotHit] = []
        proj_hits: list[SlotHit] = []
        for iid in self.item_ids:
            rec = slot_items.get(iid)
            if not rec:
                continue
            src = rec["slot_source"]
            if src != "observed" and not include_projected:
                continue
            cand = self.items[iid]
            if not self._passes_common_filters(
                cand,
                filter_stds=filter_stds,
                primary_only=primary_only,
                filter_dcis=filter_dcis,
                min_hops=min_hops,
                required_b_tags=required_b_tags,
                cross_panel=cross_panel,
                dataset=dataset,
            ):
                continue

            a_fit = float(np.dot(self._slot_a_compact[iid], target_a))
            bc_fit = float(np.dot(self._slot_bc_compact[iid], target_bc))
            dual_fit = aa * a_fit + (1.0 - aa) * bc_fit
            p_dual = float(rec["probs_dual"].get(nearest_slot, 0.0))

            if src == "observed":
                raw_pf = float(pos_fit_map.get(iid, 0.0))
                p_fit: float | None = round(raw_pf, 4)
                rank_score = dual_fit + float(w_pos) * (max(0.0, min(1.0, raw_pf)) ** float(pos_gamma))
            else:
                p_fit = None
                rank_score = dual_fit + float(w_prob) * p_dual

            hit = SlotHit(
                item=cand,
                slot_id=rec["slot_id"],
                slot_source=src,
                page=rec.get("page"),
                rank_score=round(rank_score, 6),
                pos_fit=p_fit,
                a_fit=round(a_fit, 6),
                bc_fit=round(bc_fit, 6),
                prob_dual=round(p_dual, 4),
                prob_a=round(float(rec["probs_a"].get(nearest_slot, 0.0)), 4),
                prob_bc=round(float(rec["probs_bc"].get(nearest_slot, 0.0)), 4),
            )
            if src == "observed":
                obs_hits.append(hit)
            else:
                proj_hits.append(hit)

        obs_hits.sort(key=lambda h: (-h.rank_score, h.item.item_id))
        proj_hits.sort(key=lambda h: (-h.rank_score, h.item.item_id))

        if not include_projected:
            final_hits = obs_hits[:top_k]
        else:
            # Option-A Balanced Champion (G5_25_polish):
            # Top-N observed anchor + score-merged projected cap + scarce-filter backfill
            max_proj = int(math.floor(top_k * float(max_proj_ratio) + 1e-9))
            final_hits = []
            oi = 0
            pi = 0
            proj_used = 0

            anchor_n = min(int(min_obs_top), top_k, len(obs_hits))
            for _ in range(anchor_n):
                final_hits.append(obs_hits[oi])
                oi += 1

            while len(final_hits) < top_k:
                has_o = oi < len(obs_hits)
                has_p = (pi < len(proj_hits)) and (proj_used < max_proj)
                if not has_o and not has_p:
                    break
                if has_o and has_p:
                    if obs_hits[oi].rank_score >= proj_hits[pi].rank_score:
                        final_hits.append(obs_hits[oi])
                        oi += 1
                    else:
                        final_hits.append(proj_hits[pi])
                        pi += 1
                        proj_used += 1
                elif has_o:
                    final_hits.append(obs_hits[oi])
                    oi += 1
                else:
                    final_hits.append(proj_hits[pi])
                    pi += 1
                    proj_used += 1

            while len(final_hits) < top_k and pi < len(proj_hits):
                final_hits.append(proj_hits[pi])
                pi += 1

        query_meta = {
            "mode": "kernel_field",
            "target_q": int(target_q),
            "target_page": inferred_page,
            "target_score": float(target_score) if target_score is not None else None,
            "nearest_slot": nearest_slot,
            "nearest_slot_label": sd["slots"][nearest_slot]["label_ko"],
            "alpha_a": aa,
            "sigma_q": sq,
            "sigma_p": sp,
            "sigma_s": ss,
            "w_pos": float(w_pos),
            "pos_gamma": float(pos_gamma),
            "w_prob": float(w_prob),
            "min_obs_top": int(min_obs_top),
            "max_proj_ratio": float(max_proj_ratio),
            "include_projected": include_projected,
        }
        return query_meta, final_hits
