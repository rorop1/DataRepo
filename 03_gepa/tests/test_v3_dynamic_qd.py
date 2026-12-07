"""Tests for Task 4: Singleton fastembed, residual IncrementalPCA, and Unstructured MOME-CSC QD."""

from __future__ import annotations

import importlib.util
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from dynamic_qd_archive import (  # noqa: E402
    DynamicQDArchive,
    SingletonEmbedder,
    compute_crowding_distances,
    dominates,
    project_orthogonal_residual,
    update_csc_d_min,
)

HAS_FASTEMBED = importlib.util.find_spec("fastembed") is not None


def _mock_embed(texts: list[str]) -> np.ndarray:
    rng = np.random.default_rng(42)
    out = []
    for t in texts:
        seed = sum(ord(c) * (i + 1) for i, c in enumerate(t[:40])) % (2**31)
        r = np.random.default_rng(seed)
        v = r.normal(size=32).astype(np.float32)
        out.append(v / max(1e-8, float(np.linalg.norm(v))))
    return np.vstack(out) if out else np.zeros((0, 32), dtype=np.float32)


def _scores(a: float, b: float, c: float = 0.7, d: float = 0.7, e: float = 0.7) -> dict[str, float]:
    return {
        "z_core_depth": a,
        "z_new_novelty": b,
        "bogi_distractor": c,
        "anchor_fidelity": d,
        "conciseness_and_cleanliness": e,
    }


def test_singleton_embedder_thread_safe_single_init() -> None:
    SingletonEmbedder.reset_for_tests()
    calls = {"n": 0}
    lock = threading.Lock()

    def fake_factory(name: str):
        time.sleep(0.02)
        with lock:
            calls["n"] += 1
        return {"model": name}

    results: list[object] = []

    def worker():
        results.append(SingletonEmbedder.get_embedder(factory=fake_factory))

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    assert calls["n"] == 1
    assert SingletonEmbedder._init_count == 1
    assert len({id(r) for r in results}) == 1
    SingletonEmbedder.reset_for_tests()


def test_residual_pca_guard_and_reprojection() -> None:
    arch = DynamicQDArchive(n_components=8, pca_update_interval=10, d_min=0.05, embed_fn=_mock_embed)
    # Insert 7 items (< 8): must not raise ValueError
    for i in range(7):
        res = arch.add(f"문항 텍스트 {i} 규산염 추론", _scores(0.7 + i * 0.01, 0.6))
        assert res["inserted"]
    assert not arch._pca_fitted

    # Insert 3 more -> reaches 10 >= 8 -> PCA fits and reprojects all existing entries
    old_bds = [list(e["bd"]) for n in arch.niches for e in n["frontier"]]
    for i in range(7, 10):
        arch.add(f"문항 텍스트 {i} 단백질 염기 결합", _scores(0.75, 0.6 + i * 0.01))
    assert arch._pca_fitted
    new_bds = [list(e["bd"]) for n in arch.niches for e in n["frontier"]]
    assert len(new_bds) >= 7
    assert any(np.linalg.norm(np.array(a) - np.array(b)) > 1e-4 for a, b in zip(old_bds, new_bds))


def test_csc_dmin_local_pareto_crowding_and_val_isolation(tmp_path: Path) -> None:
    # CSC d_min update bounds
    assert update_csc_d_min(0.35, num_niches=60, target_niches=30, eta=0.04) > 0.35
    assert update_csc_d_min(0.35, num_niches=5, target_niches=30, eta=0.04) < 0.35
    assert update_csc_d_min(1.0, num_niches=1000, target_niches=30, eta=0.5) == 1.15
    assert update_csc_d_min(1.0, num_niches=0, target_niches=30, eta=0.5) == 0.85

    # Finite crowding distance on boundary points
    entries = [
        {"scores": _scores(0.1, 0.9)},
        {"scores": _scores(0.5, 0.5)},
        {"scores": _scores(0.9, 0.1)},
    ]
    dists = compute_crowding_distances(entries, ("z_core_depth", "z_new_novelty", "bogi_distractor", "anchor_fidelity", "conciseness_and_cleanliness"))
    assert all(np.isfinite(d) for d in dists)

    # Local Pareto frontier (max_frontier=4) in single niche (large d_min)
    arch = DynamicQDArchive(max_frontier=4, d_min=10.0, embed_fn=_mock_embed)
    arch.add("item 1", _scores(0.9, 0.2))
    arch.add("item 2", _scores(0.2, 0.9))
    arch.add("item 3", _scores(0.6, 0.6))
    arch.add("item 4", _scores(0.7, 0.5))
    arch.add("item 5", _scores(0.5, 0.7))
    assert len(arch.niches) == 1
    assert len(arch.niches[0]["frontier"]) == 4

    # Dominated item rejected
    res_dom = arch.add("dominated", _scores(0.1, 0.1))
    assert not res_dom["inserted"]
    assert res_dom["status"] == "dominated"

    # Val read_only isolation
    before_count = len(arch.niches[0]["frontier"])
    res_ro = arch.add("val item", _scores(0.99, 0.99), read_only=True)
    assert not res_ro["inserted"]
    assert res_ro["reason"] == "read_only"
    assert len(arch.niches[0]["frontier"]) == before_count
    assert arch.sample_lmx_hints(k=2, read_only=True) == []
    assert len(arch.sample_lmx_hints(k=1, read_only=False)) == 1

    # Save & load persistence
    save_path = tmp_path / "qd_archive.json"
    arch.save(save_path)
    loaded = DynamicQDArchive.load(save_path, embed_fn=_mock_embed)
    assert len(loaded.niches) == 1
    assert len(loaded.niches[0]["frontier"]) == 4


def test_orthogonal_residual_projection_removes_nuisance_direction() -> None:
    u_nuis = np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32)
    vec = np.array([3.0, 4.0, 0.0, 0.0], dtype=np.float32)
    res = project_orthogonal_residual(vec, u_nuis)
    assert abs(float(res[0])) < 1e-6
    assert abs(float(res[1]) - 1.0) < 1e-6


@pytest.mark.skipif(not HAS_FASTEMBED, reason="fastembed not installed in environment")
def test_fastembed_real_korean_items_speed() -> None:
    SingletonEmbedder.reset_for_tests()
    emb = SingletonEmbedder.get_embedder()
    texts = [f"통합과학 평가원 문항 {i}: 규산염 사면체와 단백질 단위체 추론" for i in range(10)]
    t0 = time.perf_counter()
    vecs = list(emb.embed(texts))
    elapsed = time.perf_counter() - t0
    assert len(vecs) == 10
    assert elapsed / 10.0 < 1.5
    SingletonEmbedder.reset_for_tests()
