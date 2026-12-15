"""Unit and CLI tests for Track 1 (vector_toolkit/v4_search.py + llm_search.py)."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from vector_toolkit import llm_search
from vector_toolkit.v4_search import (
    DEFAULT_DB_PATH,
    DEFAULT_RECIPES_PATH,
    V4SearchEngine,
    combine_block_vectors,
    load_discipline_dims,
    parse_weights_arg,
    project_standard,
    transform_block_b,
    transform_block_c,
)


@pytest.fixture(scope="module")
def engine() -> V4SearchEngine:
    return V4SearchEngine(db_path=DEFAULT_DB_PATH, recipes_path=DEFAULT_RECIPES_PATH)


def test_engine_loads_v4_ssot_and_avoids_standard_ids_trap(engine: V4SearchEngine) -> None:
    assert len(engine.items) == 287
    assert len(engine.standards) == 31
    assert len(engine.presets) >= 10
    assert load_discipline_dims() == [
        (815, "disc_물"),
        (816, "disc_화"),
        (817, "disc_생"),
        (818, "disc_지"),
        (819, "disc_2-03"),
    ]
    # Known DB invariant trap: questions.standard_ids_json had stale 10통과1-01-03,
    # whereas fair_vectors.primary_standard is 10통과1-01-01.
    item = engine.items["mock-2025-06-g1-04"]
    assert item.primary_standard == "10통과1-01-01"


def test_vector_math_energy_and_zero_defense(engine: V4SearchEngine) -> None:
    for preset in ("balanced", "structure", "sp_axis", "stimulus_only"):
        spec, seeds, hits = engine.search_neighbors(
            ["mock-2026-09-g2-07", "kice-2028-draft-09"],
            preset=preset,
            top_k=5,
        )
        assert len(seeds) == 2
        assert len(hits) == 5
        w_a, w_b, w_c = spec.weights
        for h in hits:
            expected = w_a * h.sim_a + w_b * h.sim_b + w_c * h.sim_c
            assert math.isclose(h.sim_all, expected, abs_tol=1e-4)
            assert h.item.item_id not in {"mock-2026-09-g2-07", "kice-2028-draft-09"}

    # Zero-norm block defense: no NaNs
    z = combine_block_vectors(np.zeros(820), np.zeros(8), np.ones(11), (0.4, 0.3, 0.3))
    assert np.all(np.isfinite(z))

    # Invalid weights rejected
    for bad in ("0:0:0", "-1:2:3", "nan:1:1", "inf:1:1", "1:2"):
        with pytest.raises(ValueError):
            parse_weights_arg(bad)


def test_role_projection_separates_generate_and_audit(engine: V4SearchEngine) -> None:
    raw = engine.standards["10통과1-02-04"]
    gen = project_standard(raw, "generate")
    aud = project_standard(raw, "audit")
    full = project_standard(raw, "full")

    assert "generation_scope" in gen
    assert "ring_concepts" in gen
    assert "consensus_semi_verbs" in gen
    assert "explanation" in gen
    assert "audit_guards" not in gen

    assert "audit_guards" in aud
    assert "quant_ceiling" in aud
    assert "explanation" in aud
    assert "core_indicators" in aud
    assert "ring_concepts" not in aud
    assert "consensus_semi_verbs" not in aud
    assert "generation_scope" not in aud

    assert "generation_scope" in full and "audit_guards" in full


def test_cli_neighbors_filters_and_powershell_split_args(capsys: pytest.CaptureFixture[str]) -> None:
    # Simulate PowerShell 5.1 splitting unquoted A,B into two args: ["A", "B"]
    rc = llm_search.main(
        [
            "neighbors",
            "--items",
            "mock-2026-09-g2-07",
            "kice-2028-draft-09",
            "--preset",
            "structure",
            "--min-hops",
            "2",
            "--b-tag",
            "table",
            "--top-k",
            "5",
        ]
    )
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["query"]["items"] == ["mock-2026-09-g2-07", "kice-2028-draft-09"]
    assert data["count"] == 5
    for hit in data["neighbors"]:
        assert hit["hops"] >= 2
        assert "b_table" in hit["b_tags"]
        assert "block_a" not in hit
        assert "block_b" not in hit
        assert "block_c" not in hit
        assert "answer" not in hit


def test_cli_error_cases_and_zero_match(capsys: pytest.CaptureFixture[str]) -> None:
    # Duplicate seed -> error
    rc = llm_search.main(["neighbors", "--items", "mock-2026-09-g2-07,mock-2026-09-g2-07"])
    assert rc == 2
    assert "Duplicate" in capsys.readouterr().err

    # Unknown AI item -> error
    rc = llm_search.main(["neighbors", "--items", "ai_fake_001"])
    assert rc == 2
    assert "Unknown item_id" in capsys.readouterr().err

    # Impossible filter returns 0 hits without relaxing
    rc = llm_search.main(
        [
            "neighbors",
            "--items",
            "mock-2026-09-g2-07",
            "--std",
            "1-02-04",
            "--min-hops",
            "99",
        ]
    )
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["count"] == 0
    assert data["neighbors"] == []


def test_cli_fusion_pack_1_to_4_items_and_role_flag(capsys: pytest.CaptureFixture[str]) -> None:
    rc = llm_search.main(
        [
            "fusion-pack",
            "--items",
            "mock-2026-09-g2-07,kice-2028-draft-09,kice-2028-sample-23",
            "--stds",
            "10통과1-02-04,10통과1-03-05",
            "--preset",
            "structure",
            "--role",
            "generate",
            "--top-k",
            "4",
        ]
    )
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["seeds"]) == 3
    assert len(data["neighbors"]) == 4
    assert len(data["standards"]) == 2
    assert all("audit_guards" not in s for s in data["standards"])
    assert "--role audit" in data["audit_cmd"]
    assert all("question" in s and "answer" not in s for s in data["seeds"])

    # 5 items rejected
    rc5 = llm_search.main(
        [
            "fusion-pack",
            "--items",
            "mock-2026-09-g2-07,kice-2028-draft-09,kice-2028-sample-23,kice-2028-sample-14,mock-2026-06-g1-23",
        ]
    )
    assert rc5 == 2
    assert "1..4" in capsys.readouterr().err


def test_cli_subprocess_utf8_from_other_cwd() -> None:
    script = Path(__file__).resolve().parent.parent / "vector_toolkit" / "llm_search.py"
    other_cwd = Path(__file__).resolve().parent.parent / "rank4_studio"
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "standards",
            "--stds",
            "1-02-04",
            "--role",
            "audit",
        ],
        cwd=str(other_cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["count"] == 1
    assert data["standards"][0]["id"] == "10통과1-02-04"
    assert "audit_guards" in data["standards"][0]
    assert "ring_concepts" not in data["standards"][0]


def test_global_aux_damp_applied_without_breaking_sp_or_stimulus(engine: V4SearchEngine) -> None:
    for name in ("balanced", "default", "concept", "structure", "same_std_variant", "cross_unit_structure", "solving_only"):
        assert engine.presets[name].mode == "aux_damp"
    assert engine.presets["sp_axis"].mode == "sp"
    assert engine.presets["stimulus_only"].mode == "core_7d"
    assert engine.presets["block_a_axis"].mode == "raw"
    assert engine.resolve_spec(weights="0:50:50").mode == "aux_damp"

    # Auxiliary dims are scaled by aux_damp (0.2) relative to core dims (pat/hops remain 1:1)
    b_raw = np.array([1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0])
    b_damped = transform_block_b(b_raw, mode="aux_damp", aux_damp=engine.aux_damp)
    assert math.isclose(b_damped[7] / b_damped[0], 0.2, rel_tol=1e-6)

    c_raw = np.array([1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0, 1.0])
    c_damped = transform_block_c(c_raw, mode="aux_damp", aux_damp=engine.aux_damp)
    assert math.isclose(c_damped[0], c_damped[7], rel_tol=1e-6)
    assert math.isclose(c_damped[9] / c_damped[0], 0.2, rel_tol=1e-6)
    assert math.isclose(c_damped[10] / c_damped[0], 0.2, rel_tol=1e-6)

    # sp mode applies sp_subweights without aux_damp double-damping
    c_sp = transform_block_c(c_raw, mode="sp", aux_damp=engine.aux_damp, sp_subweights=engine.sp_subweights)
    expected_ratio = engine.sp_subweights["w_cross"] / engine.sp_subweights["w_pat"]
    assert math.isclose(c_sp[9] / c_sp[0], expected_ratio, rel_tol=1e-6)
