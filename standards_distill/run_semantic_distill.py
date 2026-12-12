"""LLM-assisted Semantic Distillation Runner (Stage 2: yes_semantic).

Chains:
  1. Stage 1 deterministic compiler (`compile_tiered.compile_standard`)
  2. Prompt template (`standards_distill/prompts/semantic_distill_v1.md`)
  3. LLM API call (Gemini `google-genai` or OpenAI-compatible) with automatic
     eval-guided repair loop using `compile_tiered.eval_compiled`.

Original `02_curriculum/standards/standards_enriched.json` is strictly Read-Only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from standards_distill.compile_tiered import (
    DEFAULT_SRC,
    compile_standard,
    evaluate_compiled,
)

DEFAULT_PROMPT = Path(__file__).resolve().parent / "prompts" / "semantic_distill_v1.md"
DEFAULT_EVAL_PROMPT = Path(__file__).resolve().parent / "prompts" / "llm_eval_v1.md"


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if m:
        text = m.group(1)
    return json.loads(text)


def _call_llm(
    system_prompt: str,
    user_payload: str,
    provider: str,
    model: str,
) -> str:
    if provider == "gemini":
        from google import genai
        from google.genai import types

        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY (or GOOGLE_API_KEY) is not set.")
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model,
            contents=user_payload,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.1,
                response_mime_type="application/json",
            ),
        )
        return resp.text or ""

    if provider == "openai":
        from openai import OpenAI

        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        client = OpenAI(api_key=api_key)
        resp = client.chat.completions.create(
            model=model,
            temperature=0.1,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
        )
        return resp.choices[0].message.content or ""

    raise ValueError(f"Unsupported provider: {provider}")


def _eval_failures(ev: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if ev["publisher_leaks"] > 0:
        errs.append(f"publisher_leaks={ev['publisher_leaks']}")
    if ev["page_leaks"] > 0:
        errs.append(f"page_leaks={ev['page_leaks']}")
    if ev["unbalanced_parens"] > 0:
        errs.append(f"unbalanced_parens={ev['unbalanced_parens']}")
    if ev.get("broken_allow_phrases", 0) > 0:
        errs.append(f"broken_allow_phrases={ev['broken_allow_phrases']}")
    if ev.get("dangling_endings", 0) > 0:
        errs.append(f"dangling_endings={ev['dangling_endings']}")
    if ev["missing_rings"]:
        errs.append(f"missing_rings={ev['missing_rings']}")
    if ev["missing_nums"]:
        errs.append(f"missing_nums={ev['missing_nums']}")
    if ev["missing_forb_tokens"]:
        errs.append(f"missing_forb_tokens={ev['missing_forb_tokens']}")
    for k in ("props_coverage", "ring_coverage", "visual_coverage", "warning_coverage"):
        got, tot = ev[k].split("/")
        if int(got) != int(tot):
            errs.append(f"{k}={ev[k]}")
    return errs


def _build_orig_reference(orig: dict[str, Any]) -> dict[str, Any]:
    """Extract compact original ground-truth slice (including dropped fields) for LLM-as-Judge."""
    gs = orig.get("generation_scope") or {}
    ag = orig.get("audit_guards") or {}
    return {
        "id": orig["id"],
        "standard_text": orig.get("standard_text", ""),
        "quant_ceiling": gs.get("quant_ceiling", ""),
        "safe_A_facts": gs.get("safe_A_facts", []),
        "allowed_material_depth": gs.get("allowed_material_depth", []),
        "forbidden_depth": ag.get("forbidden_depth", []),
        "forbidden_single_subject_tools": ag.get("forbidden_single_subject_tools", []),
        "depth_exceeds_boundaries": ag.get("depth_exceeds_boundaries", []),
    }


def llm_judge_one(
    orig: dict[str, Any],
    comp: dict[str, Any],
    eval_prompt_text: str,
    provider: str,
    model: str,
) -> dict[str, Any]:
    payload = json.dumps(
        {"original_reference": _build_orig_reference(orig), "compiled_json": comp},
        ensure_ascii=False,
        indent=2,
    )
    raw = _call_llm(eval_prompt_text, payload, provider=provider, model=model)
    return _extract_json_object(raw)


def distill_one(
    orig: dict[str, Any],
    stage1: dict[str, Any],
    prompt_text: str,
    eval_prompt_text: str | None,
    provider: str,
    model: str,
    max_retries: int = 2,
) -> tuple[dict[str, Any], dict[str, Any]]:
    user_payload = json.dumps(stage1, ensure_ascii=False, indent=2)
    last_comp = stage1
    last_ev = evaluate_compiled(orig, stage1, mode_label="yes_semantic")

    for attempt in range(max_retries + 1):
        raw = _call_llm(prompt_text, user_payload, provider=provider, model=model)
        comp = _extract_json_object(raw)
        ev = evaluate_compiled(orig, comp, mode_label="yes_semantic")
        errs = _eval_failures(ev)
        if not errs and eval_prompt_text:
            llm_ev = llm_judge_one(orig, comp, eval_prompt_text, provider=provider, model=model)
            ev["llm_eval"] = llm_ev
            if not llm_ev.get("pass", False):
                errs.extend([f"llm_defect: {d}" for d in llm_ev.get("defects", [])])
                errs.extend([f"llm_repair: {r}" for r in llm_ev.get("repair_instructions", [])])
        last_comp, last_ev = comp, ev
        if not errs:
            return comp, ev
        repair_note = (
            "이전 출력이 자동 검증에서 실패했습니다. 아래 누락/오류를 100% 수정해 "
            "유효한 JSON 객체만 다시 출력하세요:\n"
            + "\n".join(f"- {e}" for e in errs)
            + "\n\n원본 Stage-1 JSON:\n"
            + json.dumps(stage1, ensure_ascii=False, indent=2)
        )
        user_payload = repair_note

    return last_comp, last_ev


def main() -> None:
    ap = argparse.ArgumentParser(description="Run Stage-2 LLM semantic distillation.")
    ap.add_argument("--src", default=str(DEFAULT_SRC))
    ap.add_argument("--prompt", default=str(DEFAULT_PROMPT))
    ap.add_argument("--eval-prompt", default=str(DEFAULT_EVAL_PROMPT))
    ap.add_argument("--skip-llm-eval", action="store_true")
    ap.add_argument("--ids", nargs="*", help="Standard IDs to process (default: all).")
    ap.add_argument("--provider", choices=["gemini", "openai"], default="gemini")
    ap.add_argument("--model", default="gemini-2.5-pro")
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--eval-json", required=True)
    args = ap.parse_args()

    src_data = json.loads(Path(args.src).read_text(encoding="utf-8"))
    orig_by_id = {s["id"]: s for s in src_data}
    target_ids = args.ids if args.ids else [s["id"] for s in src_data]
    prompt_text = Path(args.prompt).read_text(encoding="utf-8")
    eval_prompt_text = None if args.skip_llm_eval else Path(args.eval_prompt).read_text(encoding="utf-8")

    outputs: list[dict[str, Any]] = []
    evals: list[dict[str, Any]] = []

    for sid in target_ids:
        orig = orig_by_id[sid]
        stage1 = compile_standard(orig)
        comp, ev = distill_one(
            orig=orig,
            stage1=stage1,
            prompt_text=prompt_text,
            eval_prompt_text=eval_prompt_text,
            provider=args.provider,
            model=args.model,
            max_retries=args.retries,
        )
        outputs.append(comp)
        evals.append(ev)

    Path(args.out_json).write_text(
        json.dumps(outputs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    Path(args.eval_json).write_text(
        json.dumps(evals, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(evals, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
