"""Core architectural & token guardrails (Layer 1 — always run in pytest)."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Only schemas.py (the fallback wrapper) and run_gepa.py:run_smoke (explicit CLI probe)
# may pass `json_schema=...` directly to an LM callable.
_DIRECT_JSON_SCHEMA_ALLOWLIST = {
    ("schemas.py", "call_lm_json"),
    ("run_gepa.py", "run_smoke"),
}


def _find_enclosing_func(tree: ast.AST, target_node: ast.AST) -> str:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(node):
                if child is target_node:
                    return node.name
    return "<module>"


def test_no_direct_json_schema_calls_outside_schemas() -> None:
    """All structured LM calls must go through schemas.call_lm_json(), not raw lm(..., json_schema=...)."""
    violations: list[str] = []
    for py_file in sorted(SRC_DIR.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and any(kw.arg == "json_schema" for kw in node.keywords):
                fn_name = _find_enclosing_func(tree, node)
                if (py_file.name, fn_name) not in _DIRECT_JSON_SCHEMA_ALLOWLIST:
                    violations.append(f"{py_file.name}:{node.lineno} (in {fn_name})")
    assert not violations, (
        "Direct `json_schema=` calls bypass call_lm_json() and cause multi-turn token bloat: "
        + ", ".join(violations)
    )


def test_call_lm_json_prompts_include_expected_key_hints() -> None:
    """Prompts passed to call_lm_json() must include explicit JSON key hints to avoid 2x fallback calls."""
    import anchor_extractor
    import judge_coevolution

    captured: list[tuple[str, str, object]] = []

    def fake_lm(prompt: str, json_schema=None) -> str:
        captured.append(("call", prompt, json_schema))
        if "is_valid_kice_item" in prompt:
            return json.dumps({"is_valid_kice_item": True, "failure_reason": ""})
        if "golden_rules_prompt" in prompt:
            return json.dumps({"diagnosis": "ok", "golden_rules_prompt": "규칙"})
        return json.dumps({"z_core_past": {}, "z_nuisance_past": {}})

    judge_coevolution._judge_single_case("문항", "규칙", fake_lm)
    assert any(
        "is_valid_kice_item" in p and "failure_reason" in p and schema is None
        for _, p, schema in captured
    ), "_judge_single_case must call call_lm_json(json_schema=None first) with JSON key hints"

    captured.clear()
    judge_coevolution._synthesize_judge_candidate(
        mode="rart",
        current_rules="규칙",
        health={"tripwire_fpr": 0.0, "anchor_fn": 0, "human_disagreement_rate": 0.0, "failure_samples": []},
        bpc_conflict_rate=0.0,
        reflection_lm=fake_lm,
    )
    assert any(
        "diagnosis" in p and "golden_rules_prompt" in p and schema is None
        for _, p, schema in captured
    ), "_synthesize_judge_candidate must use call_lm_json with diagnosis/golden_rules_prompt key hints"

    captured.clear()
    anchor_extractor.extract_anchor_z({"item_id": "a1", "snippet": "본문"}, fake_lm)
    assert any(
        "z_core_past" in p and "z_nuisance_past" in p and schema is None
        for _, p, schema in captured
    ), "extract_anchor_z must use call_lm_json with z_core_past/z_nuisance_past key hints"


def test_seed_candidate_zero_leakage() -> None:
    """SEED_CANDIDATE must remain 100% positive-only with zero standard codes or dataset IDs."""
    from prompts import SEED_CANDIDATE

    joined = "\n".join(SEED_CANDIDATE.values())
    assert not re.search(r"10통과[12]-\d{2}-\d{2}", joined), "Standard code leaked into SEED_CANDIDATE"
    assert not re.search(
        r"(?:kice-2028-|mock-202\d-|kice2028_37|mocks2022_250)", joined, re.I
    ), "Internal dataset ID leaked into SEED_CANDIDATE"
