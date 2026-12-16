"""Tests for Rank4 Studio core_store: immutable core loader and atomic settings."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

STUDIO_ROOT = Path(r"C:\Workspace\rank4_studio")
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import core_store


def test_default_settings_created_and_atomic_update(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    core_store.ensure_data_files(data_dir)

    settings_path = data_dir / "settings.json"
    playbook_path = data_dir / "taste_playbook.md"
    assert settings_path.exists()
    assert playbook_path.exists()
    assert (data_dir / "playbook_history").is_dir()

    loaded = core_store.load_settings(data_dir)
    assert loaded["ai_queue_low_threshold"] == 1
    assert loaded["review_nudge_threshold"] == 12
    assert loaded["ai_batch_size"] == 4
    assert loaded["reeval_ratio"] == pytest.approx(0.15)
    assert loaded["avoid_prev_sessions"] == 1
    assert loaded["empty_review_warning"] is True
    assert loaded["default_mode"] == "blind_search"
    assert len(loaded["processed_image_dirs"]) == 2

    updated = core_store.save_settings(
        data_dir,
        {"review_nudge_threshold": 5, "default_mode": "mixed31", "empty_review_warning": False},
    )
    assert updated["review_nudge_threshold"] == 5
    assert updated["default_mode"] == "mixed31"
    assert updated["empty_review_warning"] is False
    assert updated["ai_batch_size"] == 4  # untouched key preserved

    reloaded = json.loads(settings_path.read_text(encoding="utf-8"))
    assert reloaded["review_nudge_threshold"] == 5
    assert not (data_dir / "settings.json.tmp").exists()


def test_append_and_read_jsonl(tmp_path: Path) -> None:
    log_path = tmp_path / "sessions.jsonl"
    assert core_store.read_jsonl(log_path) == []

    core_store.append_jsonl(log_path, {"id": "s1", "val": 1})
    core_store.append_jsonl(log_path, {"id": "s2", "val": 2})

    rows = core_store.read_jsonl(log_path)
    assert [r["id"] for r in rows] == ["s1", "s2"]


def test_core_store_loads_287_items_vectors_standards_and_images() -> None:
    store = core_store.CoreStore.load()

    assert len(store.items) == 287
    assert len(store.dci_meta) == 22
    assert len(store.sp_meta) == 11
    assert len(store.standards_enriched) == 31
    sample_std = next(iter(store.standards_enriched.values()))
    assert "ring_concepts" in sample_std
    assert "generation_scope" in sample_std
    assert "audit_guards" in sample_std

    tiers = {item.source_tier for item in store.items.values()}
    assert tiers == {"KICE", "G2", "G1"}

    # Every item has canonical fields and valid vectors
    for item in store.items.values():
        assert isinstance(item.canonical, dict)
        assert "stem" in item.canonical
        assert "choices" in item.canonical
        assert item.block_a.shape == (820,)
        assert item.block_b.shape == (8,)
        assert item.block_c.shape == (11,)
        assert item.block_bc.shape == (19,)
        assert item.vector_839d.shape == (839,)
        assert np.isfinite(item.vector_839d).all()
        assert item.dci_primary in store.dci_meta
        assert item.sp_primary in store.sp_meta

    # All 287 items resolve to existing PNG files (DB path + processed fallback)
    resolved_count = sum(1 for item in store.items.values() if item.image_path and item.image_path.exists())
    assert resolved_count == 287

    # DCI labels list ONLY all canonical standard numbers (primary + secondary) present in each DCI
    assert store.dci_meta["DCI_02"]["label"] == "DCI_02 (1-01-01, 1-01-02, 1-01-03, 1-01-04, 1-02-05)"
    assert store.dci_meta["DCI_03"]["label"] == "DCI_03 (1-01-04, 1-02-05, 2-02-03, 2-03-01, 2-03-02, 2-03-03, 2-03-04)"
    all_dci_labels_joined = " | ".join(m["label"] for m in store.dci_meta.values())
    for sid in store.standards_refined:
        short = sid.replace("10통과", "")
        assert short in all_dci_labels_joined, f"Standard {short} missing from all DCI labels"


def test_resolve_image_path_db_priority_and_fallback(tmp_path: Path) -> None:
    direct = tmp_path / "direct.png"
    direct.write_bytes(b"PNG")
    fb_dir = tmp_path / "processed"
    (fb_dir / "images").mkdir(parents=True)
    fb_file = fb_dir / "images" / "sample_Q01.png"
    fb_file.write_bytes(b"PNG")

    assert core_store.resolve_image_path("x", str(direct), [str(fb_dir)]) == direct
    assert core_store.resolve_image_path("x", "images/sample_Q01.png", [str(fb_dir)]) == fb_file
    assert core_store.resolve_image_path("x", "missing.png", [str(fb_dir)]) is None


def test_runtime_block_vector_combination_presets_and_custom() -> None:
    presets = core_store.load_vector_presets()
    assert presets["balanced"] == pytest.approx((0.4, 0.3, 0.3))
    assert presets["concept"] == pytest.approx((0.6, 0.2, 0.2))
    assert presets["structure"] == pytest.approx((0.2, 0.4, 0.4))

    store = core_store.CoreStore.load()
    item = next(iter(store.items.values()))
    v_bal = item.combined_vector(preset="balanced", presets_map=presets)
    v_con = item.combined_vector(preset="concept", presets_map=presets)
    v_str = item.combined_vector(preset="structure", presets_map=presets)
    v_custom = item.combined_vector(weights=(0.0, 0.5, 0.5))

    for v in (v_bal, v_con, v_str, v_custom):
        assert v.shape == (839,)
        assert np.linalg.norm(v) == pytest.approx(1.0, abs=1e-6)
    assert np.allclose(v_bal, item.vector_839d, atol=1e-7)
    assert float(np.linalg.norm(v_custom[:820])) == pytest.approx(0.0, abs=1e-9)
    assert float(np.linalg.norm(v_con[:820]) ** 2) == pytest.approx(0.6, abs=1e-6)
    assert float(np.linalg.norm(v_str[820:]) ** 2) == pytest.approx(0.8, abs=1e-6)

