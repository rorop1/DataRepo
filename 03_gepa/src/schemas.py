"""Fixed JSON Schemas and robust JSON extraction for the 2-Stage GEPA pipeline.

Keeping output schemas fixed here (and passing them via `agy --json-schema`)
removes `output_contract` from GEPA's evolvable prompt components, preventing
reflection budget waste and schema drift.
"""

from __future__ import annotations

import json
from typing import Any

Z_NEW_MUTATION_TYPES = (
    "sub1_fusion",
    "clue_inversion",
    "constraint_addition",
    "boundary_shift",
)

BLUEPRINT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["z_core_slots", "z_nuisance", "unknown_symbols_plan", "numerical_verification"],
    "properties": {
        "z_core_slots": {
            "type": "array",
            "minItems": 2,
            "maxItems": 4,
            "items": {
                "type": "object",
                "required": [
                    "concept_id",
                    "core_proposition",
                    "masking_design",
                    "reasoning_path",
                    "trap_logic",
                ],
                "properties": {
                    "concept_id": {"type": "string"},
                    "core_proposition": {"type": "string"},
                    "masking_design": {"type": "string"},
                    "reasoning_path": {"type": "string"},
                    "trap_logic": {"type": "string"},
                },
            },
        },
        "z_nuisance": {
            "type": "object",
            "required": ["context_framing", "presentation_format", "style_and_tone"],
            "properties": {
                "context_framing": {"type": "string"},
                "presentation_format": {"type": "string"},
                "style_and_tone": {"type": "string"},
            },
        },
        "unknown_symbols_plan": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["symbol", "hidden_meaning", "used_in_bogi"],
                "properties": {
                    "symbol": {"type": "string"},
                    "hidden_meaning": {"type": "string"},
                    "used_in_bogi": {"type": "string"},
                },
            },
        },
        "numerical_verification": {"type": "string"},
    },
}

# v3 3-axis Blueprint Schema: Z_core + Z_new + Z_nuisance (+ ablation_expectation for Stage 1 verification)
BLUEPRINT_SCHEMA_V3: dict[str, Any] = {
    "type": "object",
    "required": ["z_core_slots", "z_new_slots", "z_nuisance", "unknown_symbols_plan", "numerical_verification"],
    "properties": {
        "z_core_slots": {
            "type": "array",
            "minItems": 2,
            "maxItems": 3,
            "items": {
                "type": "object",
                "required": [
                    "concept_id",
                    "core_proposition",
                    "masking_design",
                    "reasoning_path",
                    "trap_logic",
                    "ablation_expectation",
                ],
                "properties": {
                    "concept_id": {"type": "string"},
                    "core_proposition": {"type": "string"},
                    "masking_design": {"type": "string"},
                    "reasoning_path": {"type": "string"},
                    "trap_logic": {"type": "string"},
                    "ablation_expectation": {"type": "string"},
                },
            },
        },
        "z_new_slots": {
            "type": "array",
            "minItems": 1,
            "maxItems": 2,
            "items": {
                "type": "object",
                "required": ["mutation_type", "novel_delta", "linked_bogi", "ablation_expectation"],
                "properties": {
                    "mutation_type": {"type": "string", "enum": list(Z_NEW_MUTATION_TYPES)},
                    "novel_delta": {"type": "string"},
                    "linked_bogi": {"type": "string"},
                    "ablation_expectation": {"type": "string"},
                },
            },
        },
        "z_nuisance": {
            "type": "object",
            "required": ["context_framing", "presentation_format", "style_and_tone"],
            "properties": {
                "context_framing": {"type": "string"},
                "presentation_format": {"type": "string"},
                "style_and_tone": {"type": "string"},
            },
        },
        "unknown_symbols_plan": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["symbol", "hidden_meaning", "used_in_bogi"],
                "properties": {
                    "symbol": {"type": "string"},
                    "hidden_meaning": {"type": "string"},
                    "used_in_bogi": {"type": "string"},
                },
            },
        },
        "numerical_verification": {"type": "string"},
    },
}

# CoT-First Stage 2 Item Schema: explanation (verification) MUST precede statement_truth & answer
ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "stem",
        "material_markdown",
        "statements",
        "explanation",
        "statement_truth",
        "choices",
        "answer",
        "targeted_propositions",
        "points",
    ],
    "properties": {
        "stem": {"type": "string"},
        "material_markdown": {"type": "string"},
        "statements": {
            "type": "object",
            "required": ["ㄱ", "ㄴ", "ㄷ"],
            "properties": {
                "ㄱ": {"type": "string"},
                "ㄴ": {"type": "string"},
                "ㄷ": {"type": "string"},
            },
        },
        "explanation": {"type": "string"},
        "statement_truth": {
            "type": "object",
            "required": ["ㄱ", "ㄴ", "ㄷ"],
            "properties": {
                "ㄱ": {"type": "boolean"},
                "ㄴ": {"type": "boolean"},
                "ㄷ": {"type": "boolean"},
            },
        },
        "choices": {
            "type": "object",
            "required": ["①", "②", "③", "④", "⑤"],
            "properties": {
                "①": {"type": "string"},
                "②": {"type": "string"},
                "③": {"type": "string"},
                "④": {"type": "string"},
                "⑤": {"type": "string"},
            },
        },
        "answer": {"type": "string", "enum": ["①", "②", "③", "④", "⑤"]},
        "targeted_propositions": {"type": "array", "items": {"type": "string"}},
        "points": {"type": "number"},
    },
}

# CoT-First Blind Solver Schema: reasoning MUST precede verdict fields
SOLVER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "step_by_step_reasoning",
        "bogi_verification",
        "solved_truth",
        "solved_answer",
        "ambiguous_or_multi_answer",
        "requires_single_subject_formula",
        "diagnostic_summary",
    ],
    "properties": {
        "step_by_step_reasoning": {"type": "string"},
        "bogi_verification": {
            "type": "object",
            "required": ["ㄱ", "ㄴ", "ㄷ"],
            "properties": {
                "ㄱ": {
                    "type": "object",
                    "required": ["reasoning", "is_true"],
                    "properties": {"reasoning": {"type": "string"}, "is_true": {"type": "boolean"}},
                },
                "ㄴ": {
                    "type": "object",
                    "required": ["reasoning", "is_true"],
                    "properties": {"reasoning": {"type": "string"}, "is_true": {"type": "boolean"}},
                },
                "ㄷ": {
                    "type": "object",
                    "required": ["reasoning", "is_true"],
                    "properties": {"reasoning": {"type": "string"}, "is_true": {"type": "boolean"}},
                },
            },
        },
        "solved_truth": {
            "type": "object",
            "required": ["ㄱ", "ㄴ", "ㄷ"],
            "properties": {
                "ㄱ": {"type": "boolean"},
                "ㄴ": {"type": "boolean"},
                "ㄷ": {"type": "boolean"},
            },
        },
        "solved_answer": {"type": "string", "enum": ["①", "②", "③", "④", "⑤", "NONE"]},
        "ambiguous_or_multi_answer": {"type": "boolean"},
        "requires_single_subject_formula": {"type": "boolean"},
        "diagnostic_summary": {"type": "string"},
    },
}

_JUDGE_DIM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["rationale", "pass"],
    "properties": {
        "rationale": {"type": "string"},
        "pass": {"type": "boolean"},
    },
}

# CoT-First Rubric Judge Schema: rationale MUST precede pass, with component-attributed fixes
JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "curriculum_alignment",
        "boundary_compliance",
        "scientific_rigor",
        "z_core_reasoning_depth",
        "distractor_and_bogi_quality",
        "archetype_and_visual_fidelity",
        "kice_novelty_and_style",
        "z_core_fix_instruction",
        "item_realization_fix_instruction",
    ],
    "properties": {
        "curriculum_alignment": _JUDGE_DIM_SCHEMA,
        "boundary_compliance": _JUDGE_DIM_SCHEMA,
        "scientific_rigor": _JUDGE_DIM_SCHEMA,
        "z_core_reasoning_depth": _JUDGE_DIM_SCHEMA,
        "distractor_and_bogi_quality": _JUDGE_DIM_SCHEMA,
        "archetype_and_visual_fidelity": _JUDGE_DIM_SCHEMA,
        "kice_novelty_and_style": _JUDGE_DIM_SCHEMA,
        "z_core_fix_instruction": {"type": "string"},
        "item_realization_fix_instruction": {"type": "string"},
    },
}

# 2-Way Balanced Pairwise Comparison (BPC) Schema for Val-only anchor comparison (CoT-First)
BPC_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["rationale", "reasoning_depth_winner", "novelty_winner", "overall_winner"],
    "properties": {
        "rationale": {"type": "string"},
        "reasoning_depth_winner": {"type": "string", "enum": ["A", "B", "TIE"]},
        "novelty_winner": {"type": "string", "enum": ["A", "B", "TIE"]},
        "overall_winner": {"type": "string", "enum": ["A", "B", "TIE"]},
    },
}

# Trip-Wire / Atomic Binary Judge Verdict Schema
TRIPWIRE_VERDICT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["is_valid_kice_item", "failure_reason"],
    "properties": {
        "is_valid_kice_item": {"type": "boolean"},
        "failure_reason": {"type": "string"},
    },
}

# Judge Coevolution (RART / From-Scratch) Output Schema
JUDGE_COEVOLVE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["diagnosis", "golden_rules_prompt"],
    "properties": {
        "diagnosis": {"type": "string"},
        "golden_rules_prompt": {"type": "string"},
    },
}


def extract_json_object(
    raw_text: str,
    expected_keys: tuple[str, ...] | list[str] | None = None,
) -> dict[str, Any] | None:
    """Extract the final valid JSON object from raw LLM output.

    Uses `json.JSONDecoder.raw_decode` across the full text (including inside
    fenced code blocks) so that when `agy --json-schema` appends a schema-enforced
    JSON object after a draft or fenced block, the final valid object is always chosen.
    If `expected_keys` is provided, prefers the last object containing at least one expected key.
    """
    text = (raw_text or "").strip()
    if not text:
        return None

    decoder = json.JSONDecoder()
    found: list[dict[str, Any]] = []
    idx = 0
    while idx < len(text):
        brace = text.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end = decoder.raw_decode(text, brace)
            if isinstance(obj, dict):
                found.append(obj)
            idx = end
        except json.JSONDecodeError:
            idx = brace + 1

    if not found:
        return None
    if expected_keys:
        key_set = set(expected_keys)
        matching = [o for o in found if key_set & set(o.keys())]
        if matching:
            return matching[-1]
    return found[-1]


def validate_json_schema(obj: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Deterministic local JSON-Schema subset validator (type, required, min/maxItems, enum, properties)."""
    errs: list[str] = []
    expected_type = schema.get("type")
    if expected_type == "object":
        if not isinstance(obj, dict):
            return [f"{path}: expected object, got {type(obj).__name__}"]
        for req in schema.get("required", []):
            if req not in obj:
                errs.append(f"{path}: missing required key '{req}'")
        props = schema.get("properties", {})
        if isinstance(props, dict):
            for k, sub_schema in props.items():
                if k in obj and isinstance(sub_schema, dict):
                    errs.extend(validate_json_schema(obj[k], sub_schema, f"{path}.{k}"))
    elif expected_type == "array":
        if not isinstance(obj, list):
            return [f"{path}: expected array, got {type(obj).__name__}"]
        if "minItems" in schema and len(obj) < int(schema["minItems"]):
            errs.append(f"{path}: len {len(obj)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(obj) > int(schema["maxItems"]):
            errs.append(f"{path}: len {len(obj)} > maxItems {schema['maxItems']}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, elem in enumerate(obj):
                errs.extend(validate_json_schema(elem, item_schema, f"{path}[{idx}]"))
    elif expected_type == "string":
        if not isinstance(obj, str):
            errs.append(f"{path}: expected string, got {type(obj).__name__}")
        elif "enum" in schema and obj not in schema["enum"]:
            errs.append(f"{path}: value '{obj}' not in enum {schema['enum']}")
    elif expected_type == "boolean":
        if not isinstance(obj, bool):
            errs.append(f"{path}: expected boolean, got {type(obj).__name__}")
    elif expected_type == "number":
        if not isinstance(obj, (int, float)) or isinstance(obj, bool):
            errs.append(f"{path}: expected number, got {type(obj).__name__}")
    elif expected_type == "integer":
        if not isinstance(obj, int) or isinstance(obj, bool):
            errs.append(f"{path}: expected integer, got {type(obj).__name__}")
    return errs


def call_lm_json(
    lm: Any,
    prompt: str,
    schema: dict[str, Any],
    expected_keys: tuple[str, ...] | list[str] | None = None,
) -> tuple[str, dict[str, Any] | None, list[str]]:
    """Invoke LM without CLI `--json-schema` first (avoiding agy multi-turn schema loops),
    validating locally and falling back once to `json_schema=schema` on parse/schema failure.
    """
    keys = expected_keys if expected_keys is not None else tuple(schema.get("required") or ())
    raw = lm(prompt, json_schema=None)
    parsed = extract_json_object(raw, expected_keys=keys)
    errs = validate_json_schema(parsed, schema) if parsed is not None else ["JSON_PARSE_FAILED"]
    if not errs and parsed is not None:
        return raw, parsed, []

    raw_fb = lm(prompt, json_schema=schema)
    parsed_fb = extract_json_object(raw_fb, expected_keys=keys)
    errs_fb = validate_json_schema(parsed_fb, schema) if parsed_fb is not None else ["JSON_PARSE_FAILED"]
    return raw_fb, parsed_fb, errs_fb
