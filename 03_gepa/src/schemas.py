"""Fixed JSON Schemas and robust JSON extraction for the 2-Stage GEPA pipeline.

Keeping output schemas fixed here (and passing them via `agy --json-schema`)
removes `output_contract` from GEPA's evolvable prompt components, preventing
reflection budget waste and schema drift.
"""

from __future__ import annotations

import json
import re
from typing import Any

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

ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "stem",
        "material_markdown",
        "statements",
        "statement_truth",
        "choices",
        "answer",
        "explanation",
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
        "explanation": {"type": "string"},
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
        "solved_answer": {"type": "string", "enum": ["①", "②", "③", "④", "⑤"]},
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


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract a valid JSON object from raw LLM output (handles fenced blocks and duplicate trailing JSON)."""
    text = (raw_text or "").strip()
    if not text:
        return None
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S | re.I)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass

    # Use raw_decode to safely handle `agy --json-schema` returning two consecutive JSON objects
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

    # Prefer the last valid JSON object (schema-enforced payload when agy appends it)
    return found[-1] if found else None
