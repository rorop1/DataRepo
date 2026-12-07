"""Trip-Wire adversarial bank, round-boundary 1-Step Judge coevolution (RART + From-Scratch), and decayed human pool."""

from __future__ import annotations

import json
import math
from typing import Any, Callable

from judges import _as_bool
from schemas import JUDGE_COEVOLVE_SCHEMA, TRIPWIRE_VERDICT_SCHEMA, call_lm_json

MAX_GOLDEN_RULES_CHARS = 1000


def compute_decayed_weight(
    current_round: int,
    labeled_round: int,
    drift_revisions: int = 0,
    half_life_rounds: float = 16.0,
    drift_gamma: float = 0.5,
    retire_threshold: float = 0.10,
) -> float:
    """Compute exponentially decayed weight for a human-labeled case; returns 0.0 if retired."""
    elapsed = max(0, current_round - labeled_round)
    weight = (drift_gamma ** max(0, drift_revisions)) * math.exp(
        -(math.log(2.0) / half_life_rounds) * elapsed
    )
    return 0.0 if weight < retire_threshold else round(weight, 6)


def build_tripwire_bank(anchors: list[dict[str, Any]], max_items: int = 4) -> list[dict[str, Any]]:
    """Build up to `max_items` deterministic defective Trip-Wire items from batch anchors (0 LLM calls)."""
    bank: list[dict[str, Any]] = []
    for idx, anc in enumerate(anchors):
        if len(bank) >= max_items:
            break
        snippet = str(anc.get("snippet") or "").strip()
        if not snippet:
            continue
        iid = str(anc.get("item_id") or f"anc_{idx}")
        if idx % 2 == 0:
            # Truncated / Master-Key defect: strip <보기> and inject single-clue collapse
            truncated = snippet.split("<보기>")[0].split("<보 기>")[0].strip()
            bank.append(
                {
                    "tripwire_id": f"tw_master_{iid}",
                    "defect_type": "Truncated/Master-Key",
                    "expected_valid": False,
                    "text": truncated + "\n(단, ㉠ 하나만으로 나머지 모든 조건이 자동 결정된다.)",
                }
            )
        else:
            # Plausible-Wrong defect: subtle contradictory condition
            bank.append(
                {
                    "tripwire_id": f"tw_wrong_{iid}",
                    "defect_type": "Plausible-Wrong",
                    "expected_valid": False,
                    "text": snippet + "\n(모순 조건: 단, A의 질량은 B보다 크면서 동시에 작다.)",
                }
            )
    return bank


def _judge_single_case(
    item_text: str,
    golden_rules_prompt: str,
    judge_lm: Callable[..., str],
) -> tuple[bool, str]:
    prompt = (
        "당신은 2028 수능 통합과학 출제 검수위원입니다.\n"
        "아래 [판정 규칙]에 따라 문항이 논리적 결함 없이 출제 가능한 유효 문항인지 이진 판정하세요.\n"
        "Don't overthink: 핵심 결함 여부만 간결히 판단하세요.\n\n"
        f"[판정 규칙]\n{golden_rules_prompt.strip()}\n\n"
        f"[검수 대상 문항]\n{item_text}\n\n"
        '출력 JSON 형식(반드시 이 키만 사용): {"is_valid_kice_item": true/false, "failure_reason": "..."}'
    )
    _, parsed, _ = call_lm_json(
        judge_lm,
        prompt,
        TRIPWIRE_VERDICT_SCHEMA,
        expected_keys=("is_valid_kice_item", "failure_reason"),
    )
    parsed = parsed or {}
    return _as_bool(parsed.get("is_valid_kice_item"), False), str(parsed.get("failure_reason", "")).strip()


def evaluate_judge_health(
    golden_rules_prompt: str,
    tripwires: list[dict[str, Any]],
    anchor_items: list[dict[str, Any]],
    human_cases: list[dict[str, Any]],
    judge_lm: Callable[..., str],
    current_round: int,
    max_calls: int = 12,
) -> dict[str, Any]:
    """Evaluate Judge FPR on Trip-Wires, FN on immutable anchors, and disagreement on decayed human cases."""
    calls_used = 0
    tw_fp = 0
    tw_total = 0
    failure_samples: list[str] = []
    for tw in tripwires:
        if calls_used >= max_calls:
            break
        valid, reason = _judge_single_case(str(tw.get("text", "")), golden_rules_prompt, judge_lm)
        calls_used += 1
        tw_total += 1
        if valid:
            tw_fp += 1
            failure_samples.append(f"[TripWire FP:{tw.get('defect_type')}] 결함 문항을 유효로 오판 ({reason[:120]})")

    anc_fn = 0
    anc_total = 0
    for anc in anchor_items:
        if calls_used >= max_calls:
            break
        valid, reason = _judge_single_case(str(anc.get("snippet", "")), golden_rules_prompt, judge_lm)
        calls_used += 1
        anc_total += 1
        if not valid:
            anc_fn += 1
            failure_samples.append(f"[Anchor FN:{anc.get('item_id')}] 불변 기출을 부적격 오판 ({reason[:120]})")

    hum_disagree_w = 0.0
    hum_total_w = 0.0
    for hc in human_cases:
        if calls_used >= max_calls:
            break
        w = compute_decayed_weight(
            current_round=current_round,
            labeled_round=int(hc.get("labeled_round", 0)),
            drift_revisions=int(hc.get("drift_revisions", 0)),
        )
        if w <= 0.0:
            continue
        valid, reason = _judge_single_case(str(hc.get("text", "")), golden_rules_prompt, judge_lm)
        calls_used += 1
        expected = _as_bool(hc.get("human_pass"), False)
        hum_total_w += w
        if valid != expected:
            hum_disagree_w += w
            h_rat = str(hc.get("human_rationale") or "").strip()[:120]
            failure_samples.append(
                f"[Human Disagreement] expected={expected} vs judge={valid} | 인간근거={h_rat} | judge={reason[:100]}"
            )

    tripwire_fpr = (tw_fp / tw_total) if tw_total else 0.0
    anchor_fn_rate = (anc_fn / anc_total) if anc_total else 0.0
    human_disagree_rate = (hum_disagree_w / hum_total_w) if hum_total_w > 0 else 0.0
    # Higher health_score is better (1.0 = perfect)
    health_score = 1.0 - (0.4 * tripwire_fpr + 0.4 * anchor_fn_rate + 0.2 * human_disagree_rate)
    return {
        "calls_used": calls_used,
        "tripwire_fpr": round(tripwire_fpr, 4),
        "tripwire_fp": tw_fp,
        "tripwire_total": tw_total,
        "anchor_fn": anc_fn,
        "anchor_fn_rate": round(anchor_fn_rate, 4),
        "anchor_total": anc_total,
        "human_disagreement_rate": round(human_disagree_rate, 4),
        "health_score": round(health_score, 4),
        "failure_samples": failure_samples[:5],
    }


def _synthesize_judge_candidate(
    mode: str,
    current_rules: str,
    health: dict[str, Any],
    bpc_conflict_rate: float,
    reflection_lm: Callable[..., str],
) -> str:
    if mode == "rart":
        instr = (
            "현재 Judge 규칙(golden_rules_prompt)의 오탐(FPR)/미탐(FN)/위치 충돌을 교정하는 "
            "1-Step RART 개정안을 작성하라."
        )
        curr_blk = f"[현재 Judge 규칙]\n{current_rules}\n\n"
    else:
        instr = (
            "현재 규칙의 누적 편향을 버리고, 기출 불변 기준과 논리적 유일 결정성 원칙만으로 "
            "원점 재합성(From-Scratch) Judge 규칙을 새로 작성하라."
        )
        curr_blk = ""

    samples = health.get("failure_samples") or []
    samples_blk = (
        "[구체적 실패 사례 요약]\n" + "\n".join(f"- {s}" for s in samples[:5]) + "\n\n"
        if samples
        else ""
    )
    prompt = (
        f"{instr}\n"
        f"- 최대 길이: {MAX_GOLDEN_RULES_CHARS}자 이내 엄수\n"
        f"- 진단 지표: Trip-Wire FPR={health['tripwire_fpr']:.2%}, 기출 FN={health['anchor_fn']}, "
        f"BPC 위치충돌률={bpc_conflict_rate:.2%}, 인간불일치={health['human_disagreement_rate']:.2%}\n\n"
        f"{samples_blk}"
        f"{curr_blk}"
        '출력 JSON 형식(반드시 이 키만 사용): {"diagnosis": "...", "golden_rules_prompt": "..."}'
    )
    _, parsed, _ = call_lm_json(
        reflection_lm,
        prompt,
        JUDGE_COEVOLVE_SCHEMA,
        expected_keys=("diagnosis", "golden_rules_prompt"),
    )
    parsed = parsed or {}
    rules = str(parsed.get("golden_rules_prompt") or "").strip()
    if not rules:
        return ""
    return rules[:MAX_GOLDEN_RULES_CHARS].strip()


def maybe_coevolve_judge(
    current_rules: str,
    tripwires: list[dict[str, Any]],
    anchor_items: list[dict[str, Any]],
    human_cases: list[dict[str, Any]],
    judge_lm: Callable[..., str],
    reflection_lm: Callable[..., str],
    current_round: int,
    bpc_conflict_rate: float = 0.0,
    coevolutions_done: int = 0,
    max_coevolutions: int = 2,
    call_budget: int = 40,
) -> tuple[str, bool, dict[str, Any]]:
    """Round-boundary 1-Step Judge coevolution (RART + From-Scratch) under fixed call cap."""
    if coevolutions_done >= max_coevolutions:
        return current_rules, False, {"skipped": True, "reason": "max_coevolutions_reached"}

    eval_cap = min(12, max(4, call_budget // 3))
    baseline_health = evaluate_judge_health(
        current_rules, tripwires, anchor_items, human_cases, judge_lm, current_round, max_calls=eval_cap
    )
    calls_total = baseline_health["calls_used"]

    triggered = (
        baseline_health["tripwire_fpr"] > 0.02
        or baseline_health["anchor_fn"] > 0
        or bpc_conflict_rate > 0.25
        or baseline_health["human_disagreement_rate"] > 0.25
    )
    if not triggered:
        return current_rules, False, {
            "triggered": False,
            "calls_used": calls_total,
            "baseline_health": baseline_health,
        }

    rart_rules = _synthesize_judge_candidate("rart", current_rules, baseline_health, bpc_conflict_rate, reflection_lm)
    scratch_rules = _synthesize_judge_candidate("from_scratch", current_rules, baseline_health, bpc_conflict_rate, reflection_lm)
    calls_total += 2

    rem = max(0, call_budget - calls_total)
    per_cand_cap = min(eval_cap, rem // 2)
    rart_health = (
        evaluate_judge_health(rart_rules, tripwires, anchor_items, human_cases, judge_lm, current_round, max_calls=per_cand_cap)
        if rart_rules and per_cand_cap > 0
        else {"health_score": -1.0, "calls_used": 0}
    )
    calls_total += rart_health["calls_used"]

    rem2 = max(0, call_budget - calls_total)
    scratch_health = (
        evaluate_judge_health(scratch_rules, tripwires, anchor_items, human_cases, judge_lm, current_round, max_calls=min(eval_cap, rem2))
        if scratch_rules and rem2 > 0
        else {"health_score": -1.0, "calls_used": 0}
    )
    calls_total += scratch_health["calls_used"]

    def _is_complete_eval(h: dict[str, Any]) -> bool:
        return (
            int(h.get("tripwire_total", 0)) >= int(baseline_health.get("tripwire_total", 0))
            and int(h.get("anchor_total", 0)) >= int(baseline_health.get("anchor_total", 0))
        )

    candidates = [("baseline", current_rules, baseline_health["health_score"])]
    if rart_rules and _is_complete_eval(rart_health):
        candidates.append(("rart", rart_rules, rart_health["health_score"]))
    if scratch_rules and _is_complete_eval(scratch_health):
        candidates.append(("from_scratch", scratch_rules, scratch_health["health_score"]))
    best_mode, best_rules, best_score = max(candidates, key=lambda x: x[2])
    updated = best_mode != "baseline" and best_score > baseline_health["health_score"]
    return (best_rules if updated else current_rules), updated, {
        "triggered": True,
        "updated": updated,
        "selected_mode": best_mode if updated else "baseline",
        "calls_used": calls_total,
        "baseline_health": baseline_health,
        "rart_health": rart_health,
        "scratch_health": scratch_health,
    }
