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
    sim_a: float
    sim_b: float
    sim_c: float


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
    ) -> None:
        self.db_path = Path(db_path).resolve()
        self.recipes_path = Path(recipes_path).resolve()
        self.slot_clusters_path = Path(slot_clusters_path).resolve() if slot_clusters_path else None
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
            e2_select = ", e2.raw_error_rate" if has_e2 else ", NULL AS raw_error_rate"
            e2_join = "LEFT JOIN e2_item_metrics e2 ON q.id = e2.item_id" if has_e2 else ""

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
                FROM questions q
                JOIN fair_vectors fv ON q.id = fv.id
                {e2_join}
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

                items[iid] = SearchItem(
                    item_id=iid,
                    dataset=str(row["dataset"] or ""),
                    sub_source=str(row["sub_source"] or ""),
                    exam_id=str(row["exam_id"] or ""),
                    q_num=int(row["q_num"]) if row["q_num"] is not None else None,
                    score=float(row["score"]) if row["score"] is not None else None,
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
        seed_ids: Sequence[str],
        *,
        structure_seed_ids: Sequence[str] | None = None,
        preset: str | None = None,
        weights: str | Sequence[float] | None = None,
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

        spec = self.resolve_spec(preset=preset, weights=weights)
        seeds = self.resolve_seed_items(seed_ids)
        struct_seeds = (
            self.resolve_seed_items(structure_seed_ids) if structure_seed_ids else seeds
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

        # Multi-seed aggregation: average per block first, then L2-normalize each block
        # independently so orthogonal Block A seeds do not lose energy relative to Block B/C.
        # When structure_seed_ids is given, Block A comes from seeds (content) and
        # Block B/C come from struct_seeds (practice/structure).
        q_a = _l2(np.mean([_l2(s.block_a) for s in seeds], axis=0))
        q_b = transform_block_b(
            np.mean([_l2(s.block_b) for s in struct_seeds], axis=0),
            mode=spec.mode,
            aux_damp=self.aux_damp,
            sp_subweights=self.sp_subweights,
        )
        q_c = transform_block_c(
            np.mean([_l2(s.block_c) for s in struct_seeds], axis=0),
            mode=spec.mode,
            aux_damp=self.aux_damp,
            sp_subweights=self.sp_subweights,
        )

        w_a, w_b, w_c = spec.weights
        hits: list[NeighborHit] = []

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

            c_a = _l2(cand.block_a)
            c_b = transform_block_b(
                cand.block_b,
                mode=spec.mode,
                aux_damp=self.aux_damp,
                sp_subweights=self.sp_subweights,
            )
            c_c = transform_block_c(
                cand.block_c,
                mode=spec.mode,
                aux_damp=self.aux_damp,
                sp_subweights=self.sp_subweights,
            )

            sim_a = float(np.dot(q_a, c_a))
            sim_b = float(np.dot(q_b, c_b))
            sim_c = float(np.dot(q_c, c_c))
            sim_all = w_a * sim_a + w_b * sim_b + w_c * sim_c

            if min_sim is not None and sim_all < min_sim:
                continue
            if max_sim is not None and sim_all > max_sim:
                continue

            hits.append(
                NeighborHit(
                    item=cand,
                    sim_all=round(sim_all, 6),
                    sim_a=round(sim_a, 6),
                    sim_b=round(sim_b, 6),
                    sim_c=round(sim_c, 6),
                )
            )

        hits.sort(key=lambda h: (-h.sim_all, h.item.item_id))
        return spec, seeds, hits[:top_k]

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
            "domain": item.domain,
            "primary_standard": item.primary_standard,
            "secondary_standards": list(item.secondary_standards),
            "hops": item.hops,
            "pat_6way": item.pat_6way,
            "b_tags": list(item.b_tags),
            "cross_panel_link": item.cross_panel_link,
            "hidden_masking": item.hidden_masking,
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
