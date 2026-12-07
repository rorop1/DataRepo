"""Thread-safe singleton fastembed + residual IncrementalPCA + Unstructured MOME-CSC QD archive."""

from __future__ import annotations

import hashlib
import json
import math
import random
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

try:
    from sklearn.decomposition import IncrementalPCA as _SklearnIncrementalPCA
except ImportError:  # pragma: no cover - pure numpy fallback when sklearn is absent
    _SklearnIncrementalPCA = None


DEFAULT_EMBED_MODEL = "BAAI/bge-m3"
FALLBACK_EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def _l2_normalize(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    if norm <= 1e-12:
        return vec
    return vec / norm


def _hash_fallback_embed(texts: list[str], dim: int = 64) -> np.ndarray:
    """Deterministic lightweight char-ngram hash embedding fallback when fastembed is unavailable."""
    out = np.zeros((len(texts), dim), dtype=np.float32)
    for row_idx, text in enumerate(texts):
        s = (text or "").strip()
        if not s:
            continue
        for i in range(max(1, len(s) - 2)):
            gram = s[i : i + 3]
            h = int.from_bytes(hashlib.blake2b(gram.encode("utf-8"), digest_size=4).digest(), "little")
            out[row_idx, h % dim] += 1.0
        out[row_idx] = _l2_normalize(out[row_idx])
    return out


class SingletonEmbedder:
    """Thread-safe singleton wrapper around fastembed (BAAI/bge-m3 -> multilingual-e5-small fallback)."""

    _lock = threading.Lock()
    _instance: Any = None
    _model_name: str | None = None
    _init_count: int = 0

    @classmethod
    def get_embedder(
        cls,
        model_name: str = DEFAULT_EMBED_MODEL,
        factory: Callable[[str], Any] | None = None,
    ) -> Any:
        if cls._instance is not None:
            return cls._instance
        with cls._lock:
            if cls._instance is not None:
                return cls._instance
            if factory is not None:
                cls._instance = factory(model_name)
                cls._model_name = model_name
                cls._init_count += 1
                return cls._instance

            try:
                from fastembed import TextEmbedding

                for candidate_model in (model_name, FALLBACK_EMBED_MODEL):
                    try:
                        cls._instance = TextEmbedding(model_name=candidate_model)
                        cls._model_name = candidate_model
                        break
                    except Exception:
                        continue
                if cls._instance is None:
                    cls._instance = _DeterministicFallbackEmbedder()
                    cls._model_name = "hash-fallback"
            except ImportError:
                cls._instance = _DeterministicFallbackEmbedder()
                cls._model_name = "hash-fallback"
            cls._init_count += 1
            return cls._instance

    @classmethod
    def reset_for_tests(cls) -> None:
        with cls._lock:
            cls._instance = None
            cls._model_name = None
            cls._init_count = 0


class _DeterministicFallbackEmbedder:
    def embed(self, texts: list[str]) -> list[np.ndarray]:
        arr = _hash_fallback_embed(texts)
        return [arr[i] for i in range(arr.shape[0])]


class _NumpyOnlinePCA:
    """Lightweight pure-numpy SVD projector matching IncrementalPCA's partial_fit/transform API."""

    def __init__(self, n_components: int = 8) -> None:
        self.n_components = n_components
        self.mean_: np.ndarray | None = None
        self.components_: np.ndarray | None = None
        self._buffer: list[np.ndarray] = []

    def partial_fit(self, X: np.ndarray) -> _NumpyOnlinePCA:
        for row in X:
            self._buffer.append(np.asarray(row, dtype=np.float32))
        mat = np.vstack(self._buffer)
        self.mean_ = mat.mean(axis=0)
        centered = mat - self.mean_
        _, _, vt = np.linalg.svd(centered, full_matrices=False)
        k = min(self.n_components, vt.shape[0])
        self.components_ = vt[:k]
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        if self.components_ is None or self.mean_ is None:
            return np.asarray(X, dtype=np.float32)[:, : self.n_components]
        centered = np.asarray(X, dtype=np.float32) - self.mean_
        proj = centered @ self.components_.T
        if proj.shape[1] < self.n_components:
            pad = np.zeros((proj.shape[0], self.n_components - proj.shape[1]), dtype=np.float32)
            proj = np.hstack([proj, pad])
        return proj


def build_qd_text(item: dict[str, Any], blueprint: dict[str, Any] | None = None) -> str:
    """Extract [Z_new + stem + material + <보기>] text for residual semantic embedding."""
    parts: list[str] = []
    if blueprint:
        for slot in blueprint.get("z_new_slots") or []:
            if isinstance(slot, dict):
                parts.append(f"{slot.get('mutation_type', '')}: {slot.get('novel_delta', '')}")
    parts.append(str(item.get("stem") or ""))
    parts.append(str(item.get("material_markdown") or ""))
    stmts = item.get("statements") or {}
    if isinstance(stmts, dict):
        parts.extend(str(stmts.get(k) or "") for k in ("ㄱ", "ㄴ", "ㄷ"))
    return "\n".join(p.strip() for p in parts if p and p.strip())


def project_orthogonal_residual(
    vec: np.ndarray,
    nuisance_basis: np.ndarray | None = None,
) -> np.ndarray:
    """Compute e_perp = (I - U_nuis U_nuis^T) e(x) and L2-normalize."""
    v = np.asarray(vec, dtype=np.float32)
    if nuisance_basis is not None and nuisance_basis.size > 0:
        # nuisance_basis rows are orthonormal basis vectors (k, d)
        proj = nuisance_basis.T @ (nuisance_basis @ v)
        v = v - proj
    return _l2_normalize(v)


def dominates(a: dict[str, float], b: dict[str, float], keys: tuple[str, ...]) -> bool:
    """Return True if objective vector `a` Pareto-dominates `b` (all >= and at least one >)."""
    ge_all = all(float(a.get(k, 0.0)) >= float(b.get(k, 0.0)) - 1e-9 for k in keys)
    gt_one = any(float(a.get(k, 0.0)) > float(b.get(k, 0.0)) + 1e-9 for k in keys)
    return ge_all and gt_one


def compute_crowding_distances(
    entries: list[dict[str, Any]],
    keys: tuple[str, ...],
    boundary_cap: float = 2.0,
) -> list[float]:
    """Compute NSGA-II crowding distances with finite clipping on boundary points."""
    n = len(entries)
    if n == 0:
        return []
    if n <= 2:
        return [boundary_cap] * n

    distances = [0.0] * n
    for k in keys:
        order = sorted(range(n), key=lambda idx: float(entries[idx]["scores"].get(k, 0.0)))
        lo = float(entries[order[0]]["scores"].get(k, 0.0))
        hi = float(entries[order[-1]]["scores"].get(k, 0.0))
        span = hi - lo
        if span <= 1e-12:
            continue
        distances[order[-1]] += boundary_cap
        for pos in range(1, n - 1):
            prev_v = float(entries[order[pos - 1]]["scores"].get(k, 0.0))
            next_v = float(entries[order[pos + 1]]["scores"].get(k, 0.0))
            distances[order[pos]] += (next_v - prev_v) / span

    # Guarantee finite values (never inf/nan)
    return [min(boundary_cap * len(keys), max(0.0, d)) for d in distances]


def update_csc_d_min(
    d_min: float,
    num_niches: int,
    target_niches: int = 30,
    eta: float = 0.04,
) -> float:
    """CSC container size control update rule for d_min."""
    ratio = 1.0 + (eta / max(1, target_niches)) * (num_niches - target_niches)
    factor = min(1.15, max(0.85, ratio))
    return round(float(d_min) * factor, 6)


@dataclass
class DynamicQDArchive:
    """Unstructured MOME-CSC quality-diversity archive with online residual PCA."""

    n_components: int = 8
    max_frontier: int = 4
    target_niches: int = 30
    eta: float = 0.04
    d_min: float = 0.35
    pca_update_interval: int = 12
    cleanup_interval: int = 6
    score_keys: tuple[str, ...] = (
        "z_core_depth",
        "z_new_novelty",
        "bogi_distractor",
        "anchor_fidelity",
        "conciseness_and_cleanliness",
    )
    embed_fn: Callable[[list[str]], np.ndarray] | None = None
    nuisance_basis: np.ndarray | None = None
    niches: list[dict[str, Any]] = field(default_factory=list)
    _raw_residuals: list[np.ndarray] = field(default_factory=list)
    _pca: Any = None
    _pca_fitted: bool = False
    _pca_fitted_count: int = 0
    _insert_count: int = 0
    _batch_count: int = 0
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def _embed_text(self, text: str) -> np.ndarray:
        if self.embed_fn is not None:
            arr = np.asarray(self.embed_fn([text]), dtype=np.float32)
            raw = arr[0] if arr.ndim == 2 else arr
        else:
            emb = SingletonEmbedder.get_embedder()
            vecs = list(emb.embed([text]))
            raw = np.asarray(vecs[0], dtype=np.float32)
        return project_orthogonal_residual(raw, self.nuisance_basis)

    def _project(self, residual_vec: np.ndarray) -> list[float]:
        if self._pca_fitted and self._pca is not None:
            proj = self._pca.transform(residual_vec.reshape(1, -1))[0]
        else:
            # Before PCA is fitted (< n_components), slice/pad deterministically
            if residual_vec.shape[0] >= self.n_components:
                proj = residual_vec[: self.n_components]
            else:
                proj = np.pad(residual_vec, (0, self.n_components - residual_vec.shape[0]))
        return [float(x) for x in _l2_normalize(np.asarray(proj, dtype=np.float32))]

    def _reproject_all(self) -> None:
        """Re-project all stored entries and recompute niche centroids after PCA basis update."""
        for niche in self.niches:
            coords: list[np.ndarray] = []
            for entry in niche["frontier"]:
                raw_res = entry.get("_residual")
                if raw_res is None and entry.get("text"):
                    raw_res = self._embed_text(str(entry["text"]))
                    entry["_residual"] = raw_res
                if raw_res is not None:
                    new_bd = self._project(np.asarray(raw_res, dtype=np.float32))
                    entry["bd"] = new_bd
                coords.append(np.asarray(entry["bd"], dtype=np.float32))
            if coords:
                centroid = _l2_normalize(np.mean(np.vstack(coords), axis=0))
                niche["centroid"] = [float(x) for x in centroid]

    def _maybe_update_pca(self, residual_vec: np.ndarray) -> bool:
        self._raw_residuals.append(residual_vec)
        n = len(self._raw_residuals)
        unseen = n - self._pca_fitted_count
        if unseen < self.n_components:
            return False
        should_fit = (not self._pca_fitted) or (unseen >= self.pca_update_interval)
        if not should_fit:
            return False
        if self._pca is None:
            if _SklearnIncrementalPCA is not None:
                self._pca = _SklearnIncrementalPCA(n_components=self.n_components)
            else:
                self._pca = _NumpyOnlinePCA(n_components=self.n_components)
        batch = np.vstack(self._raw_residuals[self._pca_fitted_count:])
        if batch.shape[0] >= self.n_components:
            import warnings as _warnings
            with _warnings.catch_warnings():
                _warnings.simplefilter("ignore", RuntimeWarning)
                self._pca.partial_fit(batch)
            self._pca_fitted = True
            self._pca_fitted_count = n
            self._reproject_all()
            return True
        return False

    def _insert_into_niche(self, niche: dict[str, Any], entry: dict[str, Any]) -> bool:
        frontier: list[dict[str, Any]] = niche["frontier"]
        scores = entry["scores"]
        # Reject if dominated by any existing frontier member
        for existing in frontier:
            if dominates(existing["scores"], scores, self.score_keys):
                return False
        # Remove existing members dominated by the new entry
        kept = [ex for ex in frontier if not dominates(scores, ex["scores"], self.score_keys)]
        kept.append(entry)
        if len(kept) > self.max_frontier:
            dists = compute_crowding_distances(kept, self.score_keys)
            drop_idx = min(range(len(kept)), key=lambda i: dists[i])
            kept.pop(drop_idx)
        niche["frontier"] = kept
        coords = np.vstack([np.asarray(e["bd"], dtype=np.float32) for e in kept])
        niche["centroid"] = [float(x) for x in _l2_normalize(coords.mean(axis=0))]
        return True

    def _place_entry(self, entry: dict[str, Any]) -> str:
        bd = np.asarray(entry["bd"], dtype=np.float32)
        if not self.niches:
            self.niches.append({"centroid": list(entry["bd"]), "frontier": [entry]})
            return "new_niche"

        dists = [float(np.linalg.norm(bd - np.asarray(n["centroid"], dtype=np.float32))) for n in self.niches]
        nearest_idx = min(range(len(dists)), key=lambda i: dists[i])
        if dists[nearest_idx] >= self.d_min:
            self.niches.append({"centroid": list(entry["bd"]), "frontier": [entry]})
            return "new_niche"
        inserted = self._insert_into_niche(self.niches[nearest_idx], entry)
        return "frontier_inserted" if inserted else "dominated"

    def cleanup_niches(self) -> None:
        """Update d_min via CSC and re-insert all entries in descending quality order."""
        with self._lock:
            self.d_min = update_csc_d_min(
                self.d_min,
                num_niches=len(self.niches),
                target_niches=self.target_niches,
                eta=self.eta,
            )
            all_entries = [e for n in self.niches for e in n["frontier"]]
            all_entries.sort(key=lambda e: -sum(float(e["scores"].get(k, 0.0)) for k in self.score_keys))
            self.niches = []
            for entry in all_entries:
                self._place_entry(entry)

    def add(
        self,
        text: str,
        scores: dict[str, float],
        metadata: dict[str, Any] | None = None,
        validity_passed: bool = True,
        read_only: bool = False,
        precomputed_residual: np.ndarray | None = None,
    ) -> dict[str, Any]:
        """Add a valid item to the archive; no-op when read_only=True or validity_passed=False."""
        if read_only:
            return {"inserted": False, "reason": "read_only"}
        if not validity_passed:
            return {"inserted": False, "reason": "validity_failed"}

        residual = precomputed_residual if precomputed_residual is not None else self._embed_text(text)
        with self._lock:
            self._maybe_update_pca(residual)
            bd = self._project(residual)
            entry = {
                "text": text[:600],
                "scores": {k: float(scores.get(k, 0.0)) for k in self.score_keys},
                "bd": bd,
                "metadata": metadata or {},
                "_residual": residual,
            }
            status = self._place_entry(entry)
            self._insert_count += 1
            return {
                "inserted": status in ("new_niche", "frontier_inserted"),
                "status": status,
                "num_niches": len(self.niches),
            }

    def step_batch(self, read_only: bool = False) -> None:
        if read_only:
            return
        with self._lock:
            self._batch_count += 1
            if self._batch_count % self.cleanup_interval == 0 and self.niches:
                self.cleanup_niches()

    def min_archive_distance_with_residual(self, text: str) -> tuple[float, np.ndarray]:
        """Return (min L2 distance in projected BD space, residual vector) to avoid double embedding."""
        residual = self._embed_text(text)
        with self._lock:
            if not self.niches:
                return 1.0, residual
            bd = np.asarray(self._project(residual), dtype=np.float32)
            dist = min(float(np.linalg.norm(bd - np.asarray(n["centroid"], dtype=np.float32))) for n in self.niches)
            return dist, residual

    def min_archive_distance(self, text: str) -> float:
        """Return minimum L2 distance in projected BD space to existing niche centroids (1.0 if empty)."""
        with self._lock:
            if not self.niches:
                return 1.0
        dist, _ = self.min_archive_distance_with_residual(text)
        return dist

    def sample_lmx_hints(
        self,
        k: int = 2,
        read_only: bool = False,
        rng: random.Random | None = None,
    ) -> list[str]:
        """2-step sparse niche selection (k-NN novelty -> uniform in frontier) for Train LMX-guided hints."""
        with self._lock:
            if read_only or not self.niches:
                return []
            r = rng or random.Random()
            # Rank niches by k-NN sparsity (largest distance to nearest neighbor centroid)
            centroids = [np.asarray(n["centroid"], dtype=np.float32) for n in self.niches]
            sparsities: list[tuple[float, int]] = []
            for idx, c in enumerate(centroids):
                if len(centroids) == 1:
                    sp = 1.0
                else:
                    dists = sorted(float(np.linalg.norm(c - other)) for j, other in enumerate(centroids) if j != idx)
                    sp = sum(dists[: min(3, len(dists))]) / min(3, len(dists))
                sparsities.append((sp, idx))
            sparsities.sort(reverse=True)
            top_indices = [idx for _, idx in sparsities[: max(k, len(sparsities) // 2 + 1)]]
            chosen_niches = r.sample(top_indices, min(k, len(top_indices)))
            hints: list[str] = []
            for n_idx in chosen_niches:
                frontier = self.niches[n_idx]["frontier"]
                if frontier:
                    pick = r.choice(frontier)
                    meta = pick.get("metadata") or {}
                    mtype = meta.get("mutation_type") or meta.get("variant_id") or "novel_pattern"
                    # Keep hints domain-agnostic to avoid cross-topic Pink Elephant leakage
                    hints.append(f"희소 니치({mtype}) 방향 탐색: 기존과 다른 {mtype} 변형·추론 구조를 설계하라.")
            return hints

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            serializable_niches = []
            for n in self.niches:
                serializable_niches.append(
                    {
                        "centroid": list(n["centroid"]),
                        "frontier": [
                            {k: v for k, v in e.items() if k != "_residual"}
                            for e in n["frontier"]
                        ],
                    }
                )
            return {
                "n_components": self.n_components,
                "max_frontier": self.max_frontier,
                "target_niches": self.target_niches,
                "eta": self.eta,
                "d_min": self.d_min,
                "pca_update_interval": self.pca_update_interval,
                "cleanup_interval": self.cleanup_interval,
                "insert_count": self._insert_count,
                "batch_count": self._batch_count,
                "niches": serializable_niches,
            }

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path, embed_fn: Callable[[list[str]], np.ndarray] | None = None) -> DynamicQDArchive:
        data = json.loads(path.read_text(encoding="utf-8"))
        arch = cls(
            n_components=int(data.get("n_components", 8)),
            max_frontier=int(data.get("max_frontier", 4)),
            target_niches=int(data.get("target_niches", 30)),
            eta=float(data.get("eta", 0.04)),
            d_min=float(data.get("d_min", 0.35)),
            pca_update_interval=int(data.get("pca_update_interval", 12)),
            cleanup_interval=int(data.get("cleanup_interval", 6)),
            embed_fn=embed_fn,
        )
        arch._insert_count = int(data.get("insert_count", 0))
        arch._batch_count = int(data.get("batch_count", 0))
        arch.niches = list(data.get("niches") or [])
        return arch
