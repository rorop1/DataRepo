#!/usr/bin/env python3
"""Resumable, Quota-Safe Multi-Objective Optimization (MOO) Runner (BareLM Author + Gemini Web Eval).

Architecture:
- Author + Algorithm Critic run via BareLM (default: gemini-4-hydrogen-low) so f6/f7 token & handoff metrics are exact.
- Eval Harness (Cross-Model Blind-Solver & Blinded KICE Pairwise Judge, eval_model: neon medium) is offloaded to a single Gemini Web session
  via experiments/web_eval_queue/<batch_id>/GEMINI_WEB_ORCHESTRATOR.md, which dispatches context-isolated subagents
  per batch/role (lossless: eval calls are excluded from f6/f7).

Usage:
  # 1. Validate configs & prompt sizes without LLM calls:
  python experiments/moo_runner.py --gen 1 --dry-run

  # 2. Run Author + Algorithm Critic and export Gemini Web Eval queue:
  python experiments/moo_runner.py --configs C13,C12,C04,C00 --cell-group holdout

  # 3. Import Gemini Web Eval JSON responses, score deterministically, and refresh moo_report.md:
  python experiments/moo_runner.py --import-web-eval experiments/web_eval_queue/<batch_id>
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
import json
from pathlib import Path
import sys
import threading
import traceback
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

EXPERIMENTS_DIR = Path(__file__).resolve().parent
DATA_ROOT = EXPERIMENTS_DIR.parent
if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

from barelm import BareLM, BareLMQuotaError  # noqa: E402
from experiments.moo_eval import (  # noqa: E402
    DEFAULT_POOL_DIR,
    DEFAULT_RESULTS_PATH,
    analyze_records,
    compute_trial_objectives,
    load_kice_benchmark_item,
    normalize_item_for_blind_judge,
    render_markdown_report,
    strip_key_from_draft,
)
from experiments.web_eval_bridge import (  # noqa: E402
    GEMINI_WEB_EVAL_MODEL,
    export_web_eval_queue,
    import_web_eval_responses,
)
from stage_b.verify_draft import StageBVerifier  # noqa: E402

CONFIGS_PATH = EXPERIMENTS_DIR / "moo_configs.json"
PROGRESS_LOG_PATH = EXPERIMENTS_DIR / "moo_progress.log"
STATE_PATH = EXPERIMENTS_DIR / "moo_state.json"
REPORT_PATH = EXPERIMENTS_DIR / "moo_report.md"
BARELM_LOG_PATH = EXPERIMENTS_DIR / "barelm_calls.jsonl"
RUNS_DIR = EXPERIMENTS_DIR / "runs"
WEB_EVAL_QUEUE_DIR = EXPERIMENTS_DIR / "web_eval_queue"

_IO_LOCK = threading.Lock()

VISUAL_RIGOR_RULE = (
    "[도식/표/그래프 정밀도 및 평가원 문체 규칙] figure_specs에는 추상적 줄글 대신 반드시 "
    "[축 이름·단위·핵심 수치/비율·표의 행/열 값·개체 간 대소 관계]를 명시하여 그림/표만 보고도 정량·정성 판별이 가능하게 작성하라. "
    "발문과 주석은 군더더기 없이 평가원 기출처럼 간결하게 쓰되, <보기> ㄱ·ㄴ·ㄷ은 단순 수치 읽기(1홉)를 피하고 성취기준 핵심 소재와 대표 오개념을 겨냥하는 2~3단계 연계 추론으로 설계하라."
)

ALLOWED_PAT_6WAY: tuple[str, ...] = (
    "direct_concept",
    "entity_matching",
    "causal_mech",
    "data_trend",
    "quant_calc",
    "inquiry_design",
)

ALLOWED_B_TAGS: tuple[str, ...] = (
    "b_table",
    "b_graph",
    "b_exp_setup",
    "b_model_spatial",
    "b_process_schema",
    "b_photo_illust",
    "b_text_narrative",
)

SP_STRUCTURAL_CONTRACTS: dict[str, dict[str, str]] = {
    "SP_01": {
        "pat_6way": "causal_mech",
        "target_hops": "2",
        "design_contract": "반드시 **인과·메커니즘 추론(`causal_mech`, 2홉)** 구조로 설계하라. 현상이나 과정의 원인→결과 연쇄를 단계적으로 추론하게 하라.",
    },
    "SP_02": {
        "pat_6way": "direct_concept",
        "target_hops": "1",
        "design_contract": "핵심 교과 개념을 직접 확인하는 **직접 개념(`direct_concept`, 1홉)** 구조로 명료하게 설계하라.",
    },
    "SP_03": {
        "pat_6way": "entity_matching",
        "target_hops": "2",
        "design_contract": "단일/핵심 자료에서 숨겨진 개체(A/B/C, ㉠/㉡ 등)의 정체와 속성을 대조·판별하는 **개체 식별·매칭(`entity_matching`, 2홉)** 구조로 설계하라.",
    },
    "SP_04": {
        "pat_6way": "entity_matching",
        "target_hops": "2",
        "design_contract": "복합 자료(그림·표·모형)에서 마스킹된 개체(A/B/C, ㉠/㉡ 등)의 정체를 대조·추론하는 **복합 개체 매칭(`entity_matching`, 2홉)** 구조로 설계하라.",
    },
    "SP_05": {
        "pat_6way": "direct_concept",
        "target_hops": "1",
        "design_contract": "자료에 제시된 핵심 개념을 직접 적용하는 **직접 개념(`direct_concept`, 1홉)** 구조로 설계하라.",
    },
    "SP_06": {
        "pat_6way": "direct_concept",
        "target_hops": "1",
        "design_contract": "교과 기본 원리를 직접 판별하는 **직접 개념(`direct_concept`, 1홉)** 구조로 설계하라.",
    },
    "SP_07": {
        "pat_6way": "quant_calc",
        "target_hops": "2",
        "design_contract": "반드시 **정량 계산(`quant_calc`, 2홉)** 구조로 설계하라. 표·그래프의 수치로부터 비례·질량비·개수비·보존 관계 등 정량 계산을 거쳐 정답이 도출되게 하라.",
    },
    "SP_08": {
        "pat_6way": "data_trend",
        "target_hops": "2~3",
        "design_contract": (
            "반드시 **자료 경향·그래프 해석(`data_trend`, 2~3홉)** 구조로 출제하라. "
            "독립변수(시간, 온도, 농도, 거리, 물리량 등) 변화에 따른 종속변수의 **증감 추세·기울기·극값·임계구간·비율 변화**를 "
            "그래프 또는 수치 표에서 읽고 2~3단계 추론으로 판별하게 설계하라. "
            "단, 대상 성취기준의 핵심 탐구 소재와 과학적 원리가 자료와 보기에 반드시 살아 있어야 하며, "
            "단순 개체 정체 맞히기(미지 개체 A/B/X/Y 식별 위주의 `entity_matching`)나 그래프 단순 읽기(1홉) 보기로 흐르지 마라."
        ),
    },
    "SP_09": {
        "pat_6way": "direct_concept",
        "target_hops": "1",
        "design_contract": "교과 개념을 직접 판별하는 **직접 개념(`direct_concept`, 1홉)** 구조로 설계하라.",
    },
    "SP_10": {
        "pat_6way": "inquiry_design",
        "target_hops": "2",
        "design_contract": "반드시 **탐구 설계·변인 통제(`inquiry_design`, 2홉)** 구조로 설계하라. 실험 가설·조작변인·통제변인·대조군 설계를 판별하게 하라.",
    },
    "SP_11": {
        "pat_6way": "entity_matching",
        "target_hops": "3",
        "design_contract": "다중 패널·복합 조건을 연계해 3단계 추론으로 숨겨진 개체를 판별하는 **고난도 다중 개체 매칭(`entity_matching`, 3홉)** 구조로 설계하라.",
    },
}


def log_progress(msg: str) -> None:
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    with _IO_LOCK:
        print(line, flush=True)
        PROGRESS_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with PROGRESS_LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _completed_pairs(results_path: Path) -> set[tuple[str, str]]:
    if not results_path.exists():
        return set()
    done: set[tuple[str, str]] = set()
    for line in results_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
            done.add((str(r["config_id"]), str(r["cell_id"])))
        except Exception:
            continue
    return done


def _sanitize_donor_obj(obj: Any) -> Any:
    """Strip local file paths from donor question_json before injecting into prompts."""
    drop = {"question_image", "image_path", "source_file", "page"}
    if isinstance(obj, dict):
        return {k: _sanitize_donor_obj(v) for k, v in obj.items() if k not in drop}
    if isinstance(obj, list):
        return [_sanitize_donor_obj(x) for x in obj]
    return obj


def _compact_donor_card(card: dict[str, Any]) -> dict[str, Any]:
    """Losslessly extract ALL canonical donor content (full stimuli/tables/dialogues/figures)."""
    from stage_b.canonical_item import to_donor_dict

    return to_donor_dict(card)


def _extract_donors_snippet(gen_ctx: dict[str, Any], donor_policy: str) -> str:
    if donor_policy == "zero_donor":
        return "(도너 예시 미주입: 순수 성취기준 명제와 목표 구조 계약만으로 독창적으로 설계하라.)"
    donors = gen_ctx.get("donors") or {}
    mode = str(donors.get("mode") or (gen_ctx.get("meta") or {}).get("resolved_mode") or "").lower()
    struct_cards = [c for c in (donors.get("structure_donors") or []) if isinstance(c, dict)]
    content_cards = [c for c in (donors.get("content_donors") or []) if isinstance(c, dict)]

    # Cross/bridge mode: explicitly separate structure_donors (target CA pattern) from content_donors (topic)
    if mode in ("cross", "bridge") and (struct_cards or content_cards):
        if donor_policy == "contrastive_1":
            picked: list[dict[str, Any]] = []
            if struct_cards:
                c = _compact_donor_card(struct_cards[0])
                c["donor_role"] = "STRUCTURE_DONOR (이 문항의 그래프/추론 구조 틀만 차용)"
                picked.append(c)
            elif content_cards:
                c = _compact_donor_card(content_cards[0])
                c["donor_role"] = "CONTENT_DONOR (교과 소재만 참고, 구조 틀은 목표 CA 준수)"
                picked.append(c)
            return json.dumps(picked, ensure_ascii=False, indent=2)

        picked = []
        for sc in struct_cards[:2]:
            c = _compact_donor_card(sc)
            c["donor_role"] = "STRUCTURE_DONOR (목표 CA 추론·그래프 구조 틀 차용)"
            picked.append(c)
        for cc in content_cards[:1]:
            c = _compact_donor_card(cc)
            c["donor_role"] = "CONTENT_DONOR (교과 소재 참고용 — 개체 매칭 형식은 모방 금지)"
            picked.append(c)
        return json.dumps(picked, ensure_ascii=False, indent=2)

    cards: list[dict[str, Any]] = []
    for key in ("structure_donors", "content_donors", "bridge_donors", "reference_neighbors", "anchor_item"):
        val = donors.get(key)
        if isinstance(val, list):
            cards.extend([c for c in val if isinstance(c, dict)])
        elif isinstance(val, dict):
            cards.append(val)
    limit = 1 if donor_policy == "contrastive_1" else 3
    selected = [_compact_donor_card(c) for c in cards[:limit]]
    return json.dumps(selected, ensure_ascii=False, indent=2)


def _extract_guard_snippet(run_dir: Path, guard_policy: str) -> str:
    if guard_policy == "strict_hidden":
        return ""
    if guard_policy == "positive_envelope":
        b1_scope = (run_dir / "context_slices" / "b1_scope_1to4.md").read_text(encoding="utf-8")
        return (
            "\n[교과 허용 범위(Positive Scope Envelope)]\n"
            "- 반드시 2022 개정 통합과학 성취기준 내 개념과 정성·기초 정량 추론만 사용하라.\n"
            + b1_scope
        )
    if guard_policy == "explicit_boundary":
        ag_path = run_dir / "context_slices" / "audit_guards_5.md"
        ag_text = ag_path.read_text(encoding="utf-8") if ag_path.exists() else ""
        return (
            "\n[교과 이탈 금지 경계(Explicit Boundary)]\n"
            "- 아래 심화 개념·공식·단과 도구는 절대 출제에 포함하지 마라:\n"
            + ag_text
        )
    return ""


def _build_target_header(gen_ctx: dict[str, Any], run_dir: Path) -> str:
    meta = gen_ctx.get("meta") or {}
    target_sp = str(meta.get("resolved_target_sp") or "")
    contract = SP_STRUCTURAL_CONTRACTS.get(target_sp, {})
    target_hops = meta.get("resolved_target_hops") or contract.get("target_hops") or "2"
    contract_block = (
        f"\n[목표 구조 계약 (필수 준수)]\n- {contract['design_contract']}\n"
        if contract.get("design_contract")
        else ""
    )
    b2_props = (run_dir / "context_slices" / "b2_core_propositions.md").read_text(encoding="utf-8")
    return (
        f"- Target Block A Row: {meta.get('resolved_dci_row')}\n"
        f"- Primary Standard: {meta.get('primary_standard')}\n"
        f"- Secondary Standards: {meta.get('secondary_standards')}\n"
        f"- Target SP: {target_sp} ({meta.get('resolved_sp_label')})\n"
        f"- Mode: {meta.get('resolved_mode')}\n"
        f"- Target Hops: {target_hops}\n"
        f"{contract_block}"
        f"\n[성취기준 스펙 (Tier 1~3 무절단)]\n{b2_props}\n"
    )


def _validate_b1(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("B1 response must be a JSON object")
    for k in ("stimulus_blocks", "intended_solution_path"):
        if not isinstance(data.get(k), list) or not data[k]:
            raise ValueError(f"B1 missing non-empty list field: {k}")
    if not isinstance(data.get("figure_specs"), list):
        raise ValueError("B1 field figure_specs must be a list")
    if not isinstance(data.get("variation_summary"), str) or not data["variation_summary"].strip():
        raise ValueError("B1 missing non-empty string field: variation_summary")
    return data


def _validate_b2(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("B2 response must be a JSON object")
    if not isinstance(data.get("stimulus_blocks"), list) or not data["stimulus_blocks"]:
        raise ValueError("B2 missing non-empty list field: stimulus_blocks")
    if not isinstance(data.get("figure_specs"), list):
        raise ValueError("B2 field figure_specs must be a list")
    if not isinstance(data.get("stem"), str) or not data["stem"].strip():
        raise ValueError("B2 missing non-empty string field: stem")
    choices = data.get("choices")
    if not isinstance(choices, list) or len(choices) != 5 or any(not str(c).strip() for c in choices):
        raise ValueError("B2 field choices must be a list of 5 non-empty strings")
    ans = data.get("answer")
    if isinstance(ans, bool) or not isinstance(ans, int) or not (1 <= ans <= 5):
        raise ValueError("B2 field answer must be an integer 1..5")
    if not isinstance(data.get("solution_steps"), list) or not data["solution_steps"]:
        raise ValueError("B2 missing non-empty list field: solution_steps")
    return data


def _validate_critic(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Critic response must be a JSON object")
    ans = data.get("solved_answer")
    if isinstance(ans, bool) or not isinstance(ans, int) or not (1 <= ans <= 5):
        raise ValueError("Critic field solved_answer must be an integer 1..5")
    pat_raw = str(data.get("pat_6way") or "").strip()
    if pat_raw.startswith("c_pat_"):
        pat_raw = pat_raw[len("c_pat_") :]
    if pat_raw not in ALLOWED_PAT_6WAY:
        raise ValueError(f"Critic field pat_6way must be one of {list(ALLOWED_PAT_6WAY)}, got {pat_raw!r}")
    data["pat_6way"] = pat_raw
    hops = data.get("hops")
    if isinstance(hops, bool) or not isinstance(hops, int) or not (1 <= hops <= 3):
        raise ValueError("Critic field hops must be an integer 1..3")
    b_tags = data.get("b_tags")
    if not isinstance(b_tags, list) or not b_tags:
        raise ValueError("Critic missing non-empty list field: b_tags")
    cleaned_b: list[str] = []
    for t in b_tags:
        ts = str(t).strip()
        if ts == "b_multi_panel":
            data["b_multi_panel"] = True
            continue
        if ts not in ALLOWED_B_TAGS:
            raise ValueError(f"Critic b_tags contains invalid tag {ts!r}; allowed: {list(ALLOWED_B_TAGS)}")
        if ts not in cleaned_b:
            cleaned_b.append(ts)
    if not cleaned_b:
        raise ValueError(f"Critic b_tags must include at least one core tag from {list(ALLOWED_B_TAGS)}")
    data["b_tags"] = cleaned_b
    mask = data.get("hidden_masking", 0.0)
    if isinstance(mask, bool) or not isinstance(mask, (int, float)) or float(mask) not in (0.0, 0.5, 1.0):
        raise ValueError(f"Critic hidden_masking must be 0.0, 0.5, or 1.0, got {mask!r}")
    return data


def _validate_judge(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Judge response must be a JSON object")
    winner = str(data.get("winner") or "").upper()
    if winner not in ("A", "B", "TIE"):
        raise ValueError("Judge field winner must be 'A', 'B', or 'TIE'")
    for key in ("scores_a", "scores_b"):
        sc = data.get(key)
        if not isinstance(sc, dict):
            raise ValueError(f"Judge field {key} must be an object")
        for dim in ("coherence", "distractor", "depth", "polish"):
            v = sc.get(dim)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not (1 <= float(v) <= 5):
                raise ValueError(f"Judge field {key}.{dim} must be a number in 1..5")
    return data


def _validate_tournament(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Tournament response must be a JSON object")
    w = data.get("winner_idx")
    if isinstance(w, bool) or not isinstance(w, int) or not (1 <= w <= 3):
        raise ValueError("Tournament field winner_idx must be an integer 1..3")
    return data


def _ask_json_tracked(
    lm: BareLM,
    prompt: str,
    validator: Any,
    usage_acc: dict[str, Any],
    step_name: str,
    is_author_handoff: bool = False,
) -> Any:
    res = lm.ask_json(prompt, validator=validator, return_usage=True)
    u = res.usage or {}
    p_chars = len(prompt)
    tok = int(u.get("totalTokens", 0) or 0)
    usage_acc["calls_used"] += 1
    usage_acc["totalTokens"] += tok
    usage_acc["inputTokens"] += int(u.get("inputTokens", 0) or 0)
    usage_acc["outputTokens"] += int(u.get("outputTokens", 0) or 0)
    usage_acc["thoughtTokens"] += int(u.get("thoughtTokens", 0) or 0)
    usage_acc["algo_calls"] = int(usage_acc.get("algo_calls", 0)) + 1
    usage_acc["algo_tokens"] = int(usage_acc.get("algo_tokens", 0)) + tok
    usage_acc["peak_prompt_chars"] = max(int(usage_acc.get("peak_prompt_chars", 0)), p_chars)
    usage_acc["total_prompt_chars"] = int(usage_acc.get("total_prompt_chars", 0)) + p_chars
    if is_author_handoff:
        usage_acc["author_handoffs"] = int(usage_acc.get("author_handoffs", 0)) + 1
    usage_acc["duration_seconds"] = round(usage_acc["duration_seconds"] + float(res.duration_seconds), 2)
    usage_acc["steps"].append(
        {
            "step": step_name,
            "model": getattr(res, "model", None) or getattr(lm, "model", None),
            "prompt_chars": p_chars,
            "is_author_handoff": is_author_handoff,
            "totalTokens": tok,
            "duration_seconds": round(float(res.duration_seconds), 2),
        }
    )
    return res.parsed


def _prompt_b1(header: str, donors: str, guard: str) -> str:
    return f"""당신은 2022 개정 통합과학 수능/학평 전문 출제자이다.
아래 목표 조건에 맞는 **B1 자료(제시문+도식/표/그래프 스펙+풀이 경로)**만 JSON으로 설계하라. (선지/정답/v3_19d 태그는 절대 넣지 마라.)
{VISUAL_RIGOR_RULE}

{header}
{guard}

[참고 도너]
{donors}

반드시 아래 JSON 스키마만 출력하라:
{{
  "stimulus_blocks": ["자료 본문 1", "..."],
  "figure_specs": ["그림/표/그래프 상세 묘사 (텍스트 전용 문항이면 빈 배열 가능)"],
  "intended_solution_path": ["1단계 추론", "2단계 추론"],
  "variation_summary": "기존 기출과 차별화된 핵심 설계 요약"
}}"""


def _prompt_branch_b1(header: str, donors: str, guard: str) -> str:
    return f"""당신은 2022 개정 통합과학 수능/학평 전문 출제자이다.
1) 먼저 서로 다른 자료 유형·상황 축을 가진 **3개의 참신한 B1 미니 컨셉**을 구상하고,
2) 그중 목표 CA·사고력 깊이·차별화 측면에서 가장 뛰어난 **최적 1안**을 골라 풀 B1 JSON으로 확장하라. (v3_19d 태그는 절대 넣지 마라.)
{VISUAL_RIGOR_RULE}

{header}
{guard}

[참고 도너]
{donors}

반드시 아래 JSON 스키마만 출력하라:
{{
  "sketches": [
    {{"id": 1, "concept": "컨셉 1 요약", "hook": "차별화 훅"}},
    {{"id": 2, "concept": "컨셉 2 요약", "hook": "차별화 훅"}},
    {{"id": 3, "concept": "컨셉 3 요약", "hook": "차별화 훅"}}
  ],
  "selected_sketch_id": 1,
  "stimulus_blocks": ["최종 선정안의 자료 본문"],
  "figure_specs": ["최종 선정안의 그림/표/그래프 상세 묘사"],
  "intended_solution_path": ["1단계 추론", "2단계 추론"],
  "variation_summary": "선정 이유 및 차별화 요약"
}}"""


def _prompt_b2_from_b1(header: str, b1: dict[str, Any], guard: str) -> str:
    return f"""당신은 2022 개정 통합과학 수능/학평 전문 출제자이다.
확정된 B1 자료를 바탕으로 **자기완결형 B2 최종 문항(B1 자료 포함 + 발문 + 보기 + 5지선다 + 정답 + 풀이 + 오답 설계)**을 JSON으로 완성하라. (v3_19d 태그는 절대 넣지 마라.)

{header}
{guard}

[확정 B1 자료]
{json.dumps(b1, ensure_ascii=False, indent=2)}

반드시 아래 JSON 스키마만 출력하라:
{{
  "stimulus_blocks": ["..."],
  "figure_specs": ["..."],
  "stem": "발문",
  "bogi": ["ㄱ. ...", "ㄴ. ...", "ㄷ. ..."],
  "choices": ["① ...", "② ...", "③ ...", "④ ...", "⑤ ..."],
  "answer": 3,
  "solution_steps": ["단계별 풀이"],
  "distractor_mechanisms": {{"1": "오답 유발 오개념", "2": "...", "4": "...", "5": "..."}}
}}"""


def _prompt_unified_b2(header: str, donors: str, guard: str, angle_hint: str = "") -> str:
    angle_line = f"\n[이번 초안의 독창적 출제 각도]\n{angle_hint}\n" if angle_hint else ""
    return f"""당신은 2022 개정 통합과학 수능/학평 전문 출제자이다.
아래 목표 조건에 맞춰 자료(B1)와 발문·보기·5지선다·정답·해설(B2)이 완벽히 맞물리는 **자기완결형 최종 문항 1건**을 한 번에 JSON으로 작성하라. (v3_19d 태그는 절대 넣지 마라.)
{VISUAL_RIGOR_RULE}
{angle_line}
{header}
{guard}

[참고 도너]
{donors}

반드시 아래 JSON 스키마만 출력하라:
{{
  "stimulus_blocks": ["자료 본문"],
  "figure_specs": ["그림/표/그래프 상세 묘사"],
  "stem": "발문",
  "bogi": ["ㄱ. ...", "ㄴ. ...", "ㄷ. ..."],
  "choices": ["① ...", "② ...", "③ ...", "④ ...", "⑤ ..."],
  "answer": 3,
  "solution_steps": ["단계별 풀이"],
  "distractor_mechanisms": {{"1": "오답 유발 오개념", "2": "...", "4": "...", "5": "..."}}
}}"""


def _prompt_trap_first_b2(header: str, donors: str, guard: str) -> str:
    return f"""당신은 2022 개정 통합과학 평가원급 변별 문항 전문 출제자이다.
기존의 '자료 먼저 → 선지 나중' 순서를 깨고, 반드시 아래 **오개념/함정 선행 역설계(Trap-First Reverse Design)** 순서로 사고하여 최종 문항 1건을 JSON으로 완성하라. (v3_19d 태그는 절대 넣지 마라.)
{VISUAL_RIGOR_RULE}

[역설계 3단계]
1) 먼저 이 성취기준에서 중·상위권 학생이 가장 쉽게 빠지는 **핵심 오개념·혼동 함정 3가지**(`target_misconceptions`)를 정의하라.
2) 그 3가지 함정을 정교하게 가르는 **보기(ㄱ, ㄴ, ㄷ)와 5지선다**를 먼저 설계하라.
3) 마지막으로 그 보기들의 참/거짓이 자료 해석만으로 **유일하고 군더더기 없이 도출**되도록 최소·고밀도의 자료(`stimulus_blocks`, `figure_specs`)를 역산 설계하라.

{header}
{guard}

[참고 도너]
{donors}

반드시 아래 JSON 스키마만 출력하라:
{{
  "target_misconceptions": ["오개념/함정 1", "오개념/함정 2", "오개념/함정 3"],
  "stimulus_blocks": ["역설계된 고밀도 자료 본문"],
  "figure_specs": ["역설계된 그림/표/그래프 상세 묘사"],
  "stem": "발문",
  "bogi": ["ㄱ. ...", "ㄴ. ...", "ㄷ. ..."],
  "choices": ["① ...", "② ...", "③ ...", "④ ...", "⑤ ..."],
  "answer": 3,
  "solution_steps": ["단계별 풀이"],
  "distractor_mechanisms": {{"1": "오답 유발 오개념", "2": "...", "4": "...", "5": "..."}}
}}"""


def _prompt_tournament_select(cands: list[dict[str, Any]], header: str) -> str:
    compact = [
        {"idx": i + 1, "item": normalize_item_for_blind_judge(c, is_db_question=False)}
        for i, c in enumerate(cands)
    ]
    return f"""당신은 2022 개정 통합과학 평가원 출제위원장이다.
아래 독립 생성된 3개의 후보 문항(1, 2, 3) 중 **수정 없이 곧바로 실전 모의고사에 실을 수 있을 만큼 평가원급 완성도가 가장 높은 단 1개**를 선발하라.
기준: (1) 자료·도식의 정량/정성 명확성, (2) 오개념을 찌르는 선지 변별력, (3) 복수정답·오류 없음, (4) 군더더기 없는 수능 문체.

{header}

[후보 문항 3건]
{json.dumps(compact, ensure_ascii=False, indent=2)}

반드시 아래 JSON 스키마만 출력하라:
{{
  "winner_idx": 1,
  "rationale": "선발 이유 1~2문장"
}}"""


def _prompt_critic(item_payload: dict[str, Any], aud_ctx: dict[str, Any], run_dir: Path, blind: bool) -> str:
    ag_path = run_dir / "context_slices" / "audit_guards_5.md"
    ag_text = ag_path.read_text(encoding="utf-8") if ag_path.exists() else ""
    mode_note = (
        "정답과 해설이 제거된 순수 문제지이다. 반드시 스스로 직접 끝까지 풀어 `solved_answer`(1~5)를 도출하고, 복수정답/모호성이 있으면 `ambiguity_flags`에 기록하라."
        if blind
        else "아래 초안을 검토해 정답 번호(`solved_answer`, 1~5), 모호성, v3_19d 태그, 교과 이탈 여부를 판정하라."
    )
    return f"""당신은 2022 개정 통합과학 독립 감사자(Blind Critic)이다.
{mode_note}

[v3_19d 태깅 규칙]
- pat_6way: direct_concept | entity_matching | causal_mech | quant_calc | data_trend | inquiry_design
- hops: 1 | 2 | 3 (정수. direct_concept는 반드시 1, entity_matching은 2~3)
- b_tags: 아래 7개 중에서만 1개 이상 선택 [b_text_narrative, b_table, b_graph, b_model_spatial, b_process_schema, b_exp_setup, b_photo_illust] (이 외 임의 태그 절대 금지)
- b_multi_panel: true/false (2개 이상 독립 패널일 때만 true)
- cross_panel_link: true/false (true이면 b_multi_panel=true 및 hops>=2 필수)
- hidden_masking: 0.0 | 0.5 | 1.0 (entity_matching이면 >= 0.5 필수)

[교과 이탈 감사 가드 (audit_guards_5.md)]
{ag_text}

[semantic_guard_violations 엄격 작성 규칙]
- 문항이 실제로 교과 범위를 명백히 이탈한 경우(금지 공식·단과 심화 계산·문항에 미제시된 특정 교과서 단독 모형 요구 등)에만 해당 위반 사유를 문자열로 기록하라.
- "위반 아님", "초과 없음", "허용 범위 내", "경계 수준", "확인 필요" 같은 정상 판정·참고 메모는 절대 넣지 말고 반드시 빈 배열 `[]`로 출력하라.

[목표 CA 참고: {aud_ctx.get('target_sp')}]

[검토 대상 문항]
{json.dumps(item_payload, ensure_ascii=False, indent=2)}

반드시 아래 JSON 스키마만 출력하라:
{{
  "solved_answer": 3,
  "ambiguity_flags": [],
  "pat_6way": "entity_matching",
  "hops": 2,
  "b_tags": ["b_model_spatial"],
  "b_multi_panel": false,
  "cross_panel_link": false,
  "hidden_masking": 0.5,
  "semantic_guard_violations": [],
  "positive_directive": "수정이 필요하면 금지어 직접 언급 없이 허용 범위 내 개선 방향 1~2문장, 없으면 빈 문자열"
}}"""


def _prompt_revise_b2(header: str, b2: dict[str, Any], directive: str, guard: str) -> str:
    return f"""당신은 2022 개정 통합과학 전문 출제자이다.
아래 개선 지침을 반영해 B2 문항을 1회 정밀 수정하여 완전한 B2 JSON으로 다시 출력하라. (v3_19d 태그는 절대 넣지 마라.)

{header}
{guard}

[개선 지침]
{directive}

[기존 B2 초안]
{json.dumps(b2, ensure_ascii=False, indent=2)}

동일한 B2 JSON 스키마(stimulus_blocks, figure_specs, stem, bogi, choices(5개), answer(1~5 정수), solution_steps, distractor_mechanisms)만 출력하라."""


def _score_and_record_trial(
    cid: str,
    generation: int,
    axes: dict[str, str],
    cell_id: str,
    verifier: StageBVerifier,
    results_path: Path,
    runs_dir: Path = RUNS_DIR,
) -> dict[str, Any]:
    run_dir = DATA_ROOT / "stage_a" / "runs" / cell_id
    aud_ctx = _load_json(run_dir / "auditor_context.json")
    trial_dir = runs_dir / cid / cell_id
    b2 = _load_json(trial_dir / "b2_draft.json")
    critic = _load_json(trial_dir / "blind_critic.json")
    judge = _load_json(trial_dir / "judge.json")
    usage_acc = _load_json(trial_dir / "usage.json")

    algo_calls = max(1, int(usage_acc.get("algo_calls") or usage_acc["calls_used"]))
    algo_ktokens = round((usage_acc.get("algo_tokens") or usage_acc["totalTokens"]) / 1000.0, 3)
    res = compute_trial_objectives(
        auditor_context=aud_ctx,
        run_dir=run_dir,
        draft=b2,
        blind_critic=critic,
        judge=judge,
        calls_used=algo_calls,
        ktokens=algo_ktokens,
        peak_prompt_chars=int(usage_acc.get("peak_prompt_chars", 0)),
        author_handoffs=int(usage_acc.get("author_handoffs", 0)),
        verifier=verifier,
        pool_dir=DEFAULT_POOL_DIR,
    )
    eval_model = str(judge.get("eval_model") or critic.get("eval_model") or GEMINI_WEB_EVAL_MODEL)
    record = {
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "config_id": cid,
        "generation": int(generation),
        "cell_id": cell_id,
        "axes": axes,
        "eval_model": eval_model,
        "token_usage": usage_acc,
        **res,
    }
    with _IO_LOCK:
        results_path.parent.mkdir(parents=True, exist_ok=True)
        with results_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    obj = record["objectives"]
    log_progress(
        f"[DONE] {cid} x {cell_id} | feasible={record['feasible']} | "
        f"f1={obj['f1']:.3f} f2={obj['f2']:.3f} f3={obj['f3']:.3f} f4={obj['f4']:.3f} f5={obj['f5']:.3f} f6={obj['f6']:.3f} f7={obj['f7']:.3f} | "
        f"calls={algo_calls} tok={usage_acc.get('algo_tokens', usage_acc['totalTokens'])} peak_c={usage_acc.get('peak_prompt_chars', 0)} handoffs={usage_acc.get('author_handoffs', 0)}"
    )
    return record


def run_single_trial(
    author_lm: BareLM,
    cfg: dict[str, Any],
    cell_id: str,
    verifier: StageBVerifier,
    results_path: Path,
    dry_run: bool = False,
) -> dict[str, Any] | None:
    cid = cfg["config_id"]
    run_dir = DATA_ROOT / "stage_a" / "runs" / cell_id
    if not (run_dir / "generator_context.json").exists():
        raise FileNotFoundError(f"Missing Stage A run dir: {run_dir}")

    gen_ctx = _load_json(run_dir / "generator_context.json")
    aud_ctx = _load_json(run_dir / "auditor_context.json")
    trial_dir = RUNS_DIR / cid / cell_id
    trial_dir.mkdir(parents=True, exist_ok=True)

    header = _build_target_header(gen_ctx, run_dir)
    donors = _extract_donors_snippet(gen_ctx, cfg["donor_policy"])
    guard = _extract_guard_snippet(run_dir, cfg["guard_policy"])

    if dry_run:
        topo = cfg["topology"]
        if topo in ("unified_oneshot", "best_of_3_tournament"):
            p_sample = _prompt_unified_b2(header, donors, guard)
        elif topo == "trap_first_reverse":
            p_sample = _prompt_trap_first_b2(header, donors, guard)
        elif topo == "branch_expand":
            p_sample = _prompt_branch_b1(header, donors, guard)
        else:
            p_sample = _prompt_b1(header, donors, guard)
        bench_id, bench_blind = load_kice_benchmark_item(gen_ctx, aud_ctx, data_root=DATA_ROOT)
        critic_provider = str(cfg.get("critic_provider") or "gemini_web")
        log_progress(
            f"[DRY-RUN] {cid} x {cell_id}: topology={topo} guard={cfg['guard_policy']} "
            f"donor={cfg['donor_policy']} critic={cfg['critic_mode']}({critic_provider}) max_rev={cfg.get('max_revisions', 1)} "
            f"prompt_chars={len(p_sample)} kice_anchor={bench_id}(stim_blocks={len(bench_blind.get('stimulus') or [])})"
        )
        return None

    usage_path = trial_dir / "usage.json"
    usage_acc: dict[str, Any] = (
        _load_json(usage_path)
        if usage_path.exists()
        else {
            "calls_used": 0,
            "algo_calls": 0,
            "eval_calls": 0,
            "totalTokens": 0,
            "algo_tokens": 0,
            "eval_tokens": 0,
            "inputTokens": 0,
            "outputTokens": 0,
            "thoughtTokens": 0,
            "peak_prompt_chars": 0,
            "total_prompt_chars": 0,
            "author_handoffs": 0,
            "duration_seconds": 0.0,
            "steps": [],
        }
    )

    log_progress(f"[START] {cid} x {cell_id} (gen={cfg['generation']})")

    # Step 1: Generate B2 draft
    b2_path = trial_dir / "b2_draft.json"
    if not b2_path.exists():
        topo = cfg["topology"]
        if topo in ("serial_patch", "branch_expand"):
            b1_path = trial_dir / "b1_draft.json"
            if not b1_path.exists():
                p_b1 = _prompt_branch_b1(header, donors, guard) if topo == "branch_expand" else _prompt_b1(header, donors, guard)
                b1 = _ask_json_tracked(author_lm, p_b1, _validate_b1, usage_acc, f"{topo}_b1")
                _save_json(b1_path, b1)
                _save_json(usage_path, usage_acc)
            else:
                b1 = _load_json(b1_path)
            b2 = _ask_json_tracked(author_lm, _prompt_b2_from_b1(header, b1, guard), _validate_b2, usage_acc, f"{topo}_b2", is_author_handoff=True)
        elif topo == "trap_first_reverse":
            b2 = _ask_json_tracked(author_lm, _prompt_trap_first_b2(header, donors, guard), _validate_b2, usage_acc, "trap_first_b2")
        elif topo == "best_of_3_tournament":
            angles = [
                "각도 1: 자료(표/그래프/모형)의 정량·비율 비교를 핵심 변별 포인트로 설계하라.",
                "각도 2: 서로 다른 두 조건/개체의 대조와 숨겨진 마스킹(㉠, ㉡ 등) 추론으로 설계하라.",
                "각도 3: 학생이 가장 흔히 범하는 개념 혼동 함정을 보기(ㄱ, ㄴ, ㄷ)에 집중 배치해 설계하라.",
            ]
            cands: list[dict[str, Any]] = []
            for idx, ang in enumerate(angles, start=1):
                cp = trial_dir / f"b2_cand_{idx}.json"
                if not cp.exists():
                    c = _ask_json_tracked(author_lm, _prompt_unified_b2(header, donors, guard, angle_hint=ang), _validate_b2, usage_acc, f"bo3_cand_{idx}")
                    _save_json(cp, c)
                    _save_json(usage_path, usage_acc)
                else:
                    c = _load_json(cp)
                cands.append(c)
            sel = _ask_json_tracked(author_lm, _prompt_tournament_select(cands, header), _validate_tournament, usage_acc, "bo3_tournament_select")
            _save_json(trial_dir / "tournament_selection.json", sel)
            b2 = cands[int(sel["winner_idx"]) - 1]
        else:
            b2 = _ask_json_tracked(author_lm, _prompt_unified_b2(header, donors, guard), _validate_b2, usage_acc, "unified_b2")
        _save_json(b2_path, b2)
        _save_json(usage_path, usage_acc)
    else:
        b2 = _load_json(b2_path)

    # Step 2: Critic routing — default 'gemini_web' skips BareLM(hydrogen-low) internal critic
    # and delegates blind critique directly to Gemini Web (neon medium) without misjudging hops.
    algo_critic_path = trial_dir / "algo_critic.json"
    blind_input_path = trial_dir / "b2_blind_input.json"
    critic_provider = str(cfg.get("critic_provider") or "gemini_web")
    if not blind_input_path.exists():
        _save_json(blind_input_path, strip_key_from_draft(b2))

    if critic_provider == "barelm" and not algo_critic_path.exists():
        blind_mode = cfg["critic_mode"] == "blind_solve"
        blind_input = _load_json(blind_input_path)

        payload_1 = blind_input if blind_mode else b2
        critic = _ask_json_tracked(author_lm, _prompt_critic(payload_1, aud_ctx, run_dir, blind=blind_mode), _validate_critic, usage_acc, "critic_1")
        _save_json(usage_path, usage_acc)

        target_sp = str(aud_ctx.get("target_sp") or (aud_ctx.get("meta") or {}).get("resolved_target_sp") or "")
        contract = SP_STRUCTURAL_CONTRACTS.get(target_sp, {})
        expected_pat = contract.get("pat_6way")
        target_hops = int((aud_ctx.get("meta") or {}).get("resolved_target_hops") or contract.get("target_hops") or 2)
        pat_mismatch = bool(expected_pat and critic.get("pat_6way") != expected_pat)
        hops_shortfall = int(critic.get("hops") or 0) < target_hops
        needs_revise = (
            cfg.get("max_revisions", 1) > 0
            and (
                critic["solved_answer"] != b2["answer"]
                or bool(critic.get("ambiguity_flags"))
                or bool(critic.get("semantic_guard_violations"))
                or pat_mismatch
                or hops_shortfall
            )
        )
        if needs_revise:
            base_dir = critic.get("positive_directive") or "정답이 유일하게 도출되도록 자료·발문·선지를 명확히 보완하고 교과 범위를 준수하라."
            if pat_mismatch:
                directive = (
                    f"[구조 교정 필수] 현재 초안은 '{critic.get('pat_6way')}' 구조로 판정되었으나 "
                    f"목표 CA({target_sp})는 반드시 '{expected_pat}' 구조여야 한다. "
                    f"{contract.get('design_contract', '')} "
                    f"추가 보완: {base_dir}"
                )
            else:
                directive = base_dir
            b2 = _ask_json_tracked(author_lm, _prompt_revise_b2(header, b2, directive, guard), _validate_b2, usage_acc, "revise_b2", is_author_handoff=True)
            _save_json(b2_path, b2)
            blind_input = strip_key_from_draft(b2)
            _save_json(blind_input_path, blind_input)
            payload_2 = blind_input if blind_mode else b2
            critic = _ask_json_tracked(author_lm, _prompt_critic(payload_2, aud_ctx, run_dir, blind=blind_mode), _validate_critic, usage_acc, "critic_2")
            _save_json(usage_path, usage_acc)

        _save_json(algo_critic_path, critic)

    # Step 3~4: If Gemini Web Eval checkpoints already exist, score immediately; otherwise wait for web eval
    critic_path = trial_dir / "blind_critic.json"
    judge_path = trial_dir / "judge.json"
    if critic_path.exists() and judge_path.exists():
        axes = {
            "topology": cfg["topology"],
            "guard_policy": cfg["guard_policy"],
            "donor_policy": cfg["donor_policy"],
            "critic_mode": cfg["critic_mode"],
        }
        return _score_and_record_trial(cid, int(cfg["generation"]), axes, cell_id, verifier, results_path)

    log_progress(f"[AUTHOR-DONE] {cid} x {cell_id} | queued for Gemini Web Eval (calls={usage_acc.get('algo_calls', 0)} tok={usage_acc.get('algo_tokens', 0)})")
    return None


def _flush_state_and_report(
    results_path: Path,
    status: str,
    last_error: str | None = None,
    remaining: list[tuple[str, str]] | None = None,
) -> None:
    records = (
        [json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if results_path.exists()
        else []
    )
    analysis = analyze_records(records) if records else None
    is_default = results_path.resolve() == DEFAULT_RESULTS_PATH.resolve()
    report_path = REPORT_PATH if is_default else results_path.with_name(f"{results_path.stem}_report.md")
    state_path = STATE_PATH if is_default else results_path.with_name(f"{results_path.stem}_state.json")
    if analysis:
        report_path.write_text(render_markdown_report(analysis), encoding="utf-8")
    state = {
        "updated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "status": status,
        "completed_count": len(records),
        "completed_pairs": sorted([f"{r['config_id']}::{r['cell_id']}" for r in records]),
        "remaining_pairs": [f"{c}::{cell}" for c, cell in (remaining or [])],
        "pareto_front": analysis["pareto_front"] if analysis else [],
        "knee_point": analysis["knee_point"] if analysis else None,
        "hypervolume_by_generation": analysis["hypervolume_by_generation"] if analysis else {},
        "last_error": last_error,
    }
    _save_json(state_path, state)


def main() -> int:
    parser = argparse.ArgumentParser(description="Resumable BareLM Author + Gemini Web Eval MOO Runner")
    parser.add_argument("--configs-file", type=Path, default=CONFIGS_PATH)
    parser.add_argument("--gen", type=int, default=None, help="Run all configs matching this generation")
    parser.add_argument("--configs", type=str, default=None, help="Comma-separated config IDs (e.g. C13,C12)")
    parser.add_argument("--cell-group", choices=("screening", "holdout", "all"), default="screening")
    parser.add_argument("--cells", type=str, default=None, help="Comma-separated explicit cell IDs")
    parser.add_argument("--model", type=str, default=None, help="Author/Algorithm-Critic BareLM model")
    parser.add_argument("--concurrency", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=None)
    parser.add_argument("--retries", type=int, default=None)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS_PATH)
    parser.add_argument("--batch-size", type=int, default=4, help="Max tasks per Gemini Web batch file")
    parser.add_argument("--import-web-eval", type=Path, default=None, help="Import Gemini Web responses from queue dir and score")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    verifier = StageBVerifier(data_root=DATA_ROOT)

    # Mode: Import Gemini Web Eval responses and run deterministic scoring (0 LLM calls)
    if args.import_web_eval is not None:
        qdir = args.import_web_eval.resolve()
        manifest, ready_tasks, errors = import_web_eval_responses(
            queue_dir=qdir,
            runs_dir=RUNS_DIR,
            validate_critic=_validate_critic,
            validate_judge=_validate_judge,
        )
        results_path = Path(manifest.get("results_path") or args.results)
        eff_runs_dir = Path(manifest["runs_dir"]) if manifest.get("runs_dir") else RUNS_DIR
        already_done = _completed_pairs(results_path)
        scored = 0
        for t in ready_tasks:
            pair = (t["config_id"], t["cell_id"])
            if pair in already_done:
                log_progress(f"[SKIP-DONE] {t['config_id']} x {t['cell_id']}")
                continue
            _score_and_record_trial(
                cid=t["config_id"],
                generation=int(t["generation"]),
                axes=t["axes"],
                cell_id=t["cell_id"],
                verifier=verifier,
                results_path=results_path,
                runs_dir=eff_runs_dir,
            )
            scored += 1

        now_done = _completed_pairs(results_path)
        remaining = [
            (t["config_id"], t["cell_id"])
            for t in manifest.get("tasks", [])
            if (t["config_id"], t["cell_id"]) not in now_done
        ]
        status = "COMPLETED" if not remaining and not errors else "AWAITING_WEB_EVAL"
        last_err = "; ".join(errors[:5]) if errors else None
        _flush_state_and_report(results_path, status=status, last_error=last_err, remaining=remaining)
        log_progress(
            f"=== WEB EVAL IMPORT END | queue={qdir.name} | scored={scored} | errors={len(errors)} | remaining={len(remaining)} ==="
        )
        for e in errors:
            log_progress(f"[WEB-EVAL-ERR] {e}")
        return 0 if not errors and not remaining else 1

    cfg_doc = _load_json(args.configs_file)
    bdef = cfg_doc.get("barelm_defaults", {})
    wdef = cfg_doc.get("web_eval_defaults", {})
    model = args.model or bdef.get("model", "gemini-4-hydrogen-low")
    eval_model = str(wdef.get("model") or GEMINI_WEB_EVAL_MODEL)
    concurrency = args.concurrency or int(bdef.get("concurrency", 3))
    timeout = args.timeout or float(bdef.get("timeout", 180.0))
    retries = args.retries if args.retries is not None else int(bdef.get("retries", 2))

    # Select configs
    all_cfgs = cfg_doc["configs"]
    if args.configs:
        wanted = {x.strip() for x in args.configs.split(",") if x.strip()}
        selected_cfgs = [c for c in all_cfgs if c["config_id"] in wanted]
    elif args.gen is not None:
        selected_cfgs = [c for c in all_cfgs if int(c["generation"]) == args.gen]
    else:
        selected_cfgs = all_cfgs

    # Select cells
    if args.cells:
        cells = [x.strip() for x in args.cells.split(",") if x.strip()]
    elif args.cell_group == "all":
        cells = cfg_doc["cells"]["screening"] + cfg_doc["cells"]["holdout"]
    else:
        cells = cfg_doc["cells"][args.cell_group]

    done = _completed_pairs(args.results)
    queue: list[tuple[dict[str, Any], str]] = []
    for cfg in selected_cfgs:
        for cell_id in cells:
            if not args.dry_run and (cfg["config_id"], cell_id) in done:
                log_progress(f"[SKIP-DONE] {cfg['config_id']} x {cell_id}")
                continue
            queue.append((cfg, cell_id))

    if not queue:
        log_progress("All requested (config, cell) trials are already completed.")
        _flush_state_and_report(args.results, status="COMPLETED", remaining=[])
        return 0

    log_progress(
        f"=== MOO RUNNER START | tasks={len(queue)} | author_model={model} | eval=gemini_web({eval_model}) | concurrency={concurrency} | timeout={timeout}s | retries={retries} | dry_run={args.dry_run} ==="
    )

    if args.dry_run:
        for cfg, cell_id in queue:
            run_single_trial(None, cfg, cell_id, verifier, args.results, dry_run=True)  # type: ignore[arg-type]
        return 0

    quota_hit = False
    last_err: str | None = None
    with BareLM(
        model=model,
        concurrency=concurrency,
        timeout=timeout,
        retries=retries,
        log_path=BARELM_LOG_PATH,
    ) as author_lm:
        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            futs = {
                ex.submit(run_single_trial, author_lm, cfg, cell_id, verifier, args.results, False): (cfg, cell_id)
                for cfg, cell_id in queue
            }
            for fut in as_completed(futs):
                cfg, cell_id = futs[fut]
                cid = cfg["config_id"]
                try:
                    fut.result()
                except BareLMQuotaError as qe:
                    quota_hit = True
                    last_err = f"QUOTA_EXHAUSTED on {cid} x {cell_id}: {qe}"
                    log_progress(f"[QUOTA-STOP] {last_err}")
                except Exception as exc:
                    last_err = f"ERROR on {cid} x {cell_id}: {exc}"
                    log_progress(f"[ERROR] {last_err}\n{traceback.format_exc()}")

        log_progress(f"Author BareLM summary ({model}): {author_lm.summary()}")

    now_done = _completed_pairs(args.results)
    pending_web: list[dict[str, Any]] = []
    for cfg, cell_id in queue:
        cid = cfg["config_id"]
        if (cid, cell_id) in now_done:
            continue
        tdir = RUNS_DIR / cid / cell_id
        if (tdir / "b2_draft.json").exists() and (tdir / "b2_blind_input.json").exists():
            pending_web.append(
                {
                    "config_id": cid,
                    "generation": int(cfg["generation"]),
                    "cell_id": cell_id,
                    "axes": {
                        "topology": cfg["topology"],
                        "guard_policy": cfg["guard_policy"],
                        "donor_policy": cfg["donor_policy"],
                        "critic_mode": cfg["critic_mode"],
                    },
                }
            )

    if pending_web:
        tag = dt.datetime.now().strftime("batch_%Y%m%d_%H%M%S")
        qdir = export_web_eval_queue(
            pending_tasks=pending_web,
            queue_dir=WEB_EVAL_QUEUE_DIR / tag,
            results_path=args.results,
            data_root=DATA_ROOT,
            runs_dir=RUNS_DIR,
            allowed_b_tags=ALLOWED_B_TAGS,
            allowed_pat_6way=ALLOWED_PAT_6WAY,
            sp_contracts=SP_STRUCTURAL_CONTRACTS,
            batch_size=args.batch_size,
            eval_model=eval_model,
        )
        log_progress(f"[WEB-EVAL-EXPORT] {len(pending_web)} tasks exported to {qdir}")
        log_progress(f"  -> Gemini Web Single-Session Subagent Orchestrator (권장): {qdir / 'GEMINI_WEB_ORCHESTRATOR.md'}")
        log_progress(f"  -> (Manual 2-Chat Fallback) Blind-Solve: {qdir / 'GEMINI_WEB_BLIND_SOLVE.md'} | Judge: {qdir / 'GEMINI_WEB_JUDGE.md'}")

    remaining = [(cfg["config_id"], cell_id) for cfg, cell_id in queue if (cfg["config_id"], cell_id) not in now_done]
    if quota_hit:
        status = "QUOTA_EXHAUSTED"
    elif not remaining:
        status = "COMPLETED"
    elif pending_web and len(pending_web) == len(remaining):
        status = "AWAITING_WEB_EVAL"
    else:
        status = "PARTIAL_ERROR"

    _flush_state_and_report(args.results, status=status, last_error=last_err, remaining=remaining)
    log_progress(f"=== MOO RUNNER END | status={status} | remaining={len(remaining)} ===")
    return 42 if quota_hit else (0 if status in ("COMPLETED", "AWAITING_WEB_EVAL") else 1)


if __name__ == "__main__":
    raise SystemExit(main())
