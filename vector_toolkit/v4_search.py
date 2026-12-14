"""Shared read-only search and projection engine for unified_v4_287.db.

Single source of truth for:
- Loading items, standards, and Block A/B/C vectors from 03_vectors/unified_v4_287.db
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
DEFAULT_DB_PATH = DATA_ROOT / "03_vectors" / "unified_v4_287.db"
DEFAULT_RECIPES_PATH = Path(__file__).resolve().parent / "vector_recipes.json"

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

DEFAULT_SP_SUBWEIGHTS: dict[str, float] = {
    "w_b": 0.235,
    "w_c": 0.765,
    "w_pat": 1.393,
    "w_hops": 0.775,
    "w_multi_panel": 0.062,
    "w_cross": 0.023,
    "w_mask": 0.017,
}

DEFAULT_DISCIPLINE_DIMS: tuple[tuple[int, str], ...] = (
    (815, "disc_물"),
    (816, "disc_화"),
    (817, "disc_생"),
    (818, "disc_지"),
    (819, "disc_2-03"),
)

VALID_ROLES: tuple[str, ...] = ("generate", "audit", "full")


@dataclass(frozen=True)
class PresetSpec:
    name: str
    weights: tuple[float, float, float]
    use_sp_subweights: bool = False
    b_core_7d_only: bool = False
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
    defaults: dict[str, PresetSpec] = {
        "balanced": PresetSpec("balanced", (0.4, 0.3, 0.3), False, False, "Balanced 40:30:30"),
        "concept": PresetSpec("concept", (0.6, 0.2, 0.2), False, False, "Concept 60:20:20"),
        "structure": PresetSpec("structure", (0.2, 0.4, 0.4), False, False, "Structure 20:40:40"),
        "default": PresetSpec("default", (0.4, 0.3, 0.3), False, False, "Alias for balanced"),
    }
    raw = load_recipes(recipes_path)
    presets_raw = raw.get("presets")
    if not isinstance(presets_raw, dict):
        return defaults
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
        parsed[str(name)] = PresetSpec(
            name=str(name),
            weights=norm_w,
            use_sp_subweights=bool(cfg.get("use_sp_subweights", False)),
            b_core_7d_only=bool(cfg.get("b_core_7d_only", False)),
            purpose=str(cfg.get("purpose", "")),
        )
    return parsed or defaults


def load_sp_subweights(recipes_path: Path = DEFAULT_RECIPES_PATH) -> dict[str, float]:
    raw = load_recipes(recipes_path)
    spec = raw.get("sp_projection_spec")
    if isinstance(spec, dict) and isinstance(spec.get("sub_weights"), dict):
        out = dict(DEFAULT_SP_SUBWEIGHTS)
        for k, v in spec["sub_weights"].items():
            try:
                out[str(k)] = float(v)
            except (TypeError, ValueError):
                pass
        return out
    return dict(DEFAULT_SP_SUBWEIGHTS)


def load_discipline_dims(recipes_path: Path = DEFAULT_RECIPES_PATH) -> list[tuple[int, str]]:
    raw = load_recipes(recipes_path)
    mapping = raw.get("block_a_discipline_dims")
    if isinstance(mapping, dict) and mapping:
        pairs: list[tuple[int, str]] = []
        for idx_str, name in mapping.items():
            try:
                pairs.append((int(idx_str), str(name)))
            except (TypeError, ValueError):
                continue
        if pairs:
            return sorted(pairs, key=lambda pair: pair[0])
    return list(DEFAULT_DISCIPLINE_DIMS)


def transform_block_b(
    block_b: np.ndarray,
    *,
    use_sp_subweights: bool = False,
    b_core_7d_only: bool = False,
    sp_subweights: dict[str, float] | None = None,
) -> np.ndarray:
    b = np.asarray(block_b, dtype=np.float64).copy()
    if b.shape[0] < 8:
        return _l2(b)
    if b_core_7d_only:
        b[7] = 0.0
    elif use_sp_subweights:
        sw = sp_subweights or DEFAULT_SP_SUBWEIGHTS
        b[7] *= float(sw.get("w_multi_panel", DEFAULT_SP_SUBWEIGHTS["w_multi_panel"]))
    return _l2(b)


def transform_block_c(
    block_c: np.ndarray,
    *,
    use_sp_subweights: bool = False,
    sp_subweights: dict[str, float] | None = None,
) -> np.ndarray:
    c = np.asarray(block_c, dtype=np.float64).copy()
    if use_sp_subweights and c.shape[0] >= 11:
        sw = sp_subweights or DEFAULT_SP_SUBWEIGHTS
        c[0:6] *= float(sw.get("w_pat", DEFAULT_SP_SUBWEIGHTS["w_pat"]))
        c[6:9] *= float(sw.get("w_hops", DEFAULT_SP_SUBWEIGHTS["w_hops"]))
        c[9] *= float(sw.get("w_cross", DEFAULT_SP_SUBWEIGHTS["w_cross"]))
        c[10] *= float(sw.get("w_mask", DEFAULT_SP_SUBWEIGHTS["w_mask"]))
    return _l2(c)


def combine_block_vectors(
    block_a: np.ndarray,
    block_b: np.ndarray,
    block_c: np.ndarray,
    weights: Sequence[float] = (0.4, 0.3, 0.3),
    *,
    use_sp_subweights: bool = False,
    b_core_7d_only: bool = False,
    sp_subweights: dict[str, float] | None = None,
) -> np.ndarray:
    w_a, w_b, w_c = normalize_weights(weights)
    na = _l2(block_a)
    nb = transform_block_b(
        block_b,
        use_sp_subweights=use_sp_subweights,
        b_core_7d_only=b_core_7d_only,
        sp_subweights=sp_subweights,
    )
    nc = transform_block_c(
        block_c,
        use_sp_subweights=use_sp_subweights,
        sp_subweights=sp_subweights,
    )
    combined = np.concatenate(
        [
            na * math.sqrt(w_a),
            nb * math.sqrt(w_b),
            nc * math.sqrt(w_c),
        ]
    )
    return _l2(combined)


def project_standard(standard: dict[str, Any], role: str = "full") -> dict[str, Any]:
    """Project a standard dictionary according to role (`generate` | `audit` | `full`).

    Shared by Track 1 CLI (`llm_search.py`) and Track 2 (`rank4_studio/server.py`).
    """
    if role not in VALID_ROLES:
        raise ValueError(f"Unknown role {role!r}; expected one of {VALID_ROLES}")
    if role == "full":
        return dict(standard)
    if role == "generate":
        return {
            "id": standard.get("id", ""),
            "subject": standard.get("subject", ""),
            "parent_id": standard.get("parent_id", ""),
            "domain": standard.get("domain", ""),
            "standard_text": standard.get("standard_text", ""),
            "explanation": standard.get("explanation"),
            "inquiry_activities": standard.get("inquiry_activities", []),
            "core_indicators": standard.get("core_indicators", {}),
            "ring_concepts": standard.get("ring_concepts", []),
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
    ) -> None:
        self.db_path = Path(db_path).resolve()
        self.recipes_path = Path(recipes_path).resolve()
        if not self.db_path.exists():
            raise FileNotFoundError(f"v4 DB not found: {self.db_path}")

        self.presets: dict[str, PresetSpec] = load_preset_specs(self.recipes_path)
        self.sp_subweights: dict[str, float] = load_sp_subweights(self.recipes_path)
        self.discipline_dims: list[tuple[int, str]] = load_discipline_dims(self.recipes_path)

        self.standards: dict[str, dict[str, Any]] = {}
        self.items: dict[str, SearchItem] = {}
        self.item_ids: tuple[str, ...] = ()
        self._load_db()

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

            # Explicitly omit questions.standard_ids_json (pre-retagging raw trap).
            rows = con.execute(
                """
                SELECT q.id, q.dataset, q.sub_source, q.exam_id, q.q_num, q.score,
                       q.image_path, q.secondary_standard_ids_json, q.question_json,
                       q.answer_json, q.intent, q.explanation,
                       fv.primary_standard, fv.domain_num, fv.block_a_json,
                       fv.block_b_json, fv.block_c_json, fv.dci_primary,
                       fv.dci_secondary_json, fv.sp_primary, fv.hops, fv.pat_6way,
                       fv.b_tags_json, fv.cross_panel_link, fv.hidden_masking
                FROM questions q
                JOIN fair_vectors fv ON q.id = fv.id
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

                items[iid] = SearchItem(
                    item_id=iid,
                    dataset=str(row["dataset"] or ""),
                    sub_source=str(row["sub_source"] or ""),
                    exam_id=str(row["exam_id"] or ""),
                    q_num=int(row["q_num"]) if row["q_num"] is not None else None,
                    score=float(row["score"]) if row["score"] is not None else None,
                    image_path=str(row["image_path"]) if row["image_path"] else None,
                    primary_standard=str(row["primary_standard"] or ""),
                    secondary_standards=sec_stds,
                    domain_num=int(row["domain_num"]) if row["domain_num"] is not None else None,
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
                use_sp_subweights=False,
                b_core_7d_only=False,
                purpose="Custom Block A:B:C weights (sub-weights disabled)",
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
        preset: str | None = None,
        weights: str | Sequence[float] | None = None,
        top_k: int = 10,
        stds: Sequence[str] | None = None,
        primary_only: bool = False,
        exclude_seed_stds: bool = False,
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

        spec = self.resolve_spec(preset=preset, weights=weights)
        seeds = self.resolve_seed_items(seed_ids)
        seed_id_set = {s.item_id for s in seeds}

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
        q_a = _l2(np.mean([_l2(s.block_a) for s in seeds], axis=0))
        q_b = transform_block_b(
            np.mean([_l2(s.block_b) for s in seeds], axis=0),
            use_sp_subweights=spec.use_sp_subweights,
            b_core_7d_only=spec.b_core_7d_only,
            sp_subweights=self.sp_subweights,
        )
        q_c = transform_block_c(
            np.mean([_l2(s.block_c) for s in seeds], axis=0),
            use_sp_subweights=spec.use_sp_subweights,
            sp_subweights=self.sp_subweights,
        )

        w_a, w_b, w_c = spec.weights
        hits: list[NeighborHit] = []

        for iid in self.item_ids:
            if not include_seeds and iid in seed_id_set:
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
                use_sp_subweights=spec.use_sp_subweights,
                b_core_7d_only=spec.b_core_7d_only,
                sp_subweights=self.sp_subweights,
            )
            c_c = transform_block_c(
                cand.block_c,
                use_sp_subweights=spec.use_sp_subweights,
                sp_subweights=self.sp_subweights,
            )

            sim_a = float(np.dot(q_a, c_a))
            sim_b = float(np.dot(q_b, c_b))
            sim_c = float(np.dot(q_c, c_c))
            sim_all = w_a * sim_a + w_b * sim_b + w_c * sim_c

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
            "primary_standard": item.primary_standard,
            "secondary_standards": list(item.secondary_standards),
            "dci_primary": item.dci_primary,
            "sp_primary": item.sp_primary,
            "hops": item.hops,
            "pat_6way": item.pat_6way,
            "b_tags": list(item.b_tags),
            "cross_panel_link": item.cross_panel_link,
            "hidden_masking": item.hidden_masking,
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
