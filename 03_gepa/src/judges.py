"""Layer 2 CoT-First Blind Solver & Layer 3 Component-Attributed Rubric Judge.

Key improvements:
  - Fixed JSON schemas passed to `AgyCLIModel(..., json_schema=...)`
  - CoT-First ordering: reasoning/rationale precedes verdicts in both Solver & Judge
  - Blind Solver verifies BOTH `solved_answer == item['answer']` AND
    `solved_truth == item['statement_truth']` AND internal truth↔choice consistency
  - Rubric Judge splits 3 Validity Gates vs 4 Quality Dimensions and attributes
    actionable fixes separately to `z_core_design_prompt` vs `item_realization_prompt`
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agy_lm import AgyCLIModel
from data_loader import BatchTask
from hard_gate import STATEMENT_KEYS, format_student_item, parse_choice_subset
from schemas import JUDGE_SCHEMA, SOLVER_SCHEMA, extract_json_object

HUMAN_GOLDEN_PATH = Path(__file__).resolve().parent / "human_golden_rationales.json"

VALIDITY_DIMS = [
    "curriculum_alignment",
    "boundary_compliance",
    "scientific_rigor",
]

QUALITY_DIMS = [
    "z_core_reasoning_depth",
    "distractor_and_bogi_quality",
    "archetype_and_visual_fidelity",
    "kice_novelty_and_style",
]

ALL_JUDGE_DIMS = VALIDITY_DIMS + QUALITY_DIMS


def verify_solver_result(item: dict[str, Any], solver_res: dict[str, Any]) -> tuple[bool, bool, list[str]]:
    """Deterministically check Blind Solver agreement and clarity against item."""
    reasons: list[str] = []
    if not solver_res.get("parse_ok"):
        return False, False, ["블라인드 솔버 JSON 파싱 실패"]

    declared_ans = str(item.get("answer", "")).strip()
    solved_ans = str(solver_res.get("solved_answer", "")).strip()
    ans_ok = solved_ans == declared_ans
    if not ans_ok:
        reasons.append(f"최종 정답 불일치 (출제={declared_ans}, 솔버={solved_ans})")

    declared_truth = item.get("statement_truth") or {}
    solved_truth = solver_res.get("solved_truth") or {}
    truth_ok = all(
        isinstance(solved_truth.get(k), bool) and (solved_truth.get(k) == bool(declared_truth.get(k)))
        for k in STATEMENT_KEYS
    )
    if not truth_ok:
        reasons.append(f"ㄱ/ㄴ/ㄷ 개별 진위 불일치 (출제={declared_truth}, 솔버={solved_truth})")

    # Internal consistency: solver's own solved_truth must match the subset of solved_answer
    choices = item.get("choices") or {}
    solved_subset = parse_choice_subset(str(choices.get(solved_ans, "")))
    expected_from_solver = frozenset(k for k in STATEMENT_KEYS if solved_truth.get(k) is True)
    internal_ok = (solved_subset is not None) and (solved_subset == expected_from_solver)
    if not internal_ok:
        reasons.append(
            f"솔버 내부 불일치 (solved_truth={sorted(expected_from_solver)} vs solved_answer '{solved_ans}'={sorted(solved_subset or [])})"
        )

    solver_match = ans_ok and truth_ok and internal_ok
    ambiguous = bool(solver_res.get("ambiguous_or_multi_answer", False))
    single_subj = bool(solver_res.get("requires_single_subject_formula", False))
    solver_clarity = (not ambiguous) and (not single_subj)
    if ambiguous:
        reasons.append("블라인드 솔버가 문항 모호성/복수정답 가능성 보고")
    if single_subj:
        reasons.append("블라인드 솔버가 단과 심화 공식 의존 보고")

    return solver_match, solver_clarity, reasons


def run_blind_solver(item: dict[str, Any], lm: AgyCLIModel) -> dict[str, Any]:
    """Layer 2: CoT-First independent blind solver without seeing answer or explanation."""
    student_view = format_student_item(item)
    prompt = (
        "당신은 2022 개정 교육과정 통합과학1·2 전문 풀이 검수위원입니다.\n"
        "아래 문항을 정답·해설 없이 독립적으로 풀고, 모호성이나 단과 심화 공식 의존 여부를 진단하세요.\n"
        "반드시 먼저 step_by_step_reasoning과 각 보기별 풀이(bogi_verification)를 끝낸 뒤 "
        "solved_truth와 solved_answer를 확정하세요.\n\n"
        f"[문항]\n{student_view}\n\n"
        "지정된 JSON 스키마에 맞춰 JSON 객체 하나만 출력하세요."
    )
    raw = lm(prompt, json_schema=SOLVER_SCHEMA)
    parsed = extract_json_object(raw) or {}
    return {
        "step_by_step_reasoning": str(parsed.get("step_by_step_reasoning", "")).strip(),
        "bogi_verification": parsed.get("bogi_verification", {}),
        "solved_truth": parsed.get("solved_truth", {}),
        "solved_answer": str(parsed.get("solved_answer", "")).strip(),
        "ambiguous_or_multi_answer": bool(parsed.get("ambiguous_or_multi_answer", False)),
        "requires_single_subject_formula": bool(parsed.get("requires_single_subject_formula", False)),
        "diagnostic_summary": str(parsed.get("diagnostic_summary", raw[:300])).strip(),
        "parse_ok": bool(parsed and "solved_answer" in parsed and "solved_truth" in parsed),
    }


def load_human_golden_rationales(
    path: Path = HUMAN_GOLDEN_PATH,
    standard_id: str | None = None,
    max_items: int = 6,
) -> str:
    """Load user-labeled failure rationales (Netflix RART light) to anchor the Judge."""
    if not path.exists():
        return ""
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return ""
    if not isinstance(rows, list):
        return ""
    labeled = [r for r in rows if isinstance(r, dict) and r.get("human_rationale")]
    if not labeled:
        return ""

    # Prioritize rows matching the current standard_id, then general structural rules
    if standard_id:
        labeled.sort(key=lambda r: (0 if r.get("standard_id") in (standard_id, "ALL", "") else 1))

    lines = ["[인간 검수자 확정 기준 (Human Golden Rationales — 최우선 판정 기준)]"]
    for r in labeled[:max_items]:
        verdict = "PASS" if r.get("human_pass") is True else "FAIL"
        tags = ", ".join(r.get("failure_tags") or [])
        scope = r.get("standard_id") or "ALL"
        lines.append(f"- ({verdict}) [{scope}] tags=[{tags}]: {r['human_rationale']}")
    return "\n".join(lines) + "\n\n"


def run_rubric_judge(
    item: dict[str, Any],
    task: BatchTask,
    blueprint: dict[str, Any] | None,
    solver_res: dict[str, Any],
    lm: AgyCLIModel,
    human_golden_text: str = "",
) -> dict[str, Any]:
    """Layer 3: CoT-First Rubric Judge with Validity Gates vs Quality Dimensions."""
    student_view = format_student_item(item)
    bp_section = (
        f"[Stage 1 Z_core/Z_nuisance 청사진]\n{json.dumps(blueprint, ensure_ascii=False, indent=2)}\n\n"
        if blueprint
        else ""
    )
    prompt = (
        "당신은 2028 수능 통합과학 출제 검수위원장입니다.\n"
        "아래 생성 문항을 [유효성 필수 게이트 3차원]과 [변별 품질 4차원]으로 엄격하게 이진 판정하세요.\n"
        "각 차원마다 반드시 근거(rationale)를 먼저 서술한 뒤 pass(true/false)를 확정하세요.\n"
        "단순 교과서 정의 1:1 짝짓기 표나 1단계 확인 문항은 과학적 오류가 없더라도 z_core_reasoning_depth와 "
        "kice_novelty_and_style에서 반드시 FAIL(false) 처리하세요.\n\n"
        f"{human_golden_text}"
        f"{task.to_audit_context()}\n\n"
        f"{bp_section}"
        f"[생성된 완성 문항]\n{student_view}\n"
        f"- 출제 정답: {item.get('answer')} (statement_truth: {item.get('statement_truth')})\n"
        f"- 출제 해설: {item.get('explanation')}\n\n"
        f"[독립 블라인드 솔버 검산 결과]\n"
        f"- 솔버 정답: {solver_res.get('solved_answer')} | 솔버 진위: {solver_res.get('solved_truth')}\n"
        f"- 요약: {solver_res.get('diagnostic_summary')}\n\n"
        "[유효성 필수 게이트 3차원 — 하나라도 FAIL이면 문항 폐기]\n"
        "1. curriculum_alignment: 대상 성취기준과 교과서 5종 핵심 명제를 본질적으로 평가하는가?\n"
        "2. boundary_compliance: forbidden_depth, forbidden_single_subject_tools, textbook_exceeds_warnings 및 정량 상한을 100% 준수하는가?\n"
        "3. scientific_rigor: 자료(표/실험/[도식 묘사]) 수치·과학적 사실·ㄱ/ㄴ/ㄷ 진술·해설에 오류나 논리적 비약이 없는가?\n\n"
        "[변별 품질 4차원 — 사설 킬러/준킬러 문항 수준 판정]\n"
        "4. z_core_reasoning_depth: 단순 용어 마스킹(㉠/㉡) 1:1 짝짓기가 아니라, 부분 정보 결측·교차 단서 결합·조건 역추론 등 "
        "2단계 이상 추론 깊이를 실제로 구현했고 Stage 1 Z_core 슬롯이 장식 없이 풀이의 필수 경로로 작동하는가?\n"
        "5. distractor_and_bogi_quality: <보기> 중 2개 이상이 자료 해석·추론을 요구하며, 거짓 진술이 실제 오개념 기반의 매력적 오답이고 "
        "자료의 모든 단서·미지 기호가 유기적으로 활용되는가?\n"
        "6. archetype_and_visual_fidelity: 지정된 아키타입(`"
        f"{task.variant_id}` / 시각 복잡도 `{task.visual_complexity}`)을 충실히 구현했고, [도식 묘사]가 정답 스포일러 없이 관찰 사실·원시 수치만 제시하는가?\n"
        "7. kice_novelty_and_style: 기출 참고 문항의 단순 복제/패러프레이징이 아닌 참신한 상황·표현이며, 평가원 2028 예시문항 특유의 건조하고 정교한 문체를 갖추었는가?\n\n"
        "[컴포넌트 귀속 수정 지시]\n"
        "- z_core_fix_instruction: Stage 1 청사진 설계(z_core_design_prompt)를 고쳐야 할 핵심 결함 1문장 (없으면 빈 문자열)\n"
        "- item_realization_fix_instruction: Stage 2 문항·보기·선지 구현(item_realization_prompt)을 고쳐야 할 핵심 결함 1문장 (없으면 빈 문자열)\n\n"
        "지정된 JSON 스키마에 맞춰 JSON 객체 하나만 출력하세요."
    )
    raw = lm(prompt, json_schema=JUDGE_SCHEMA)
    parsed = extract_json_object(raw) or {}
    out: dict[str, Any] = {}
    for d in ALL_JUDGE_DIMS:
        entry = parsed.get(d) if isinstance(parsed.get(d), dict) else {}
        out[d] = {
            "rationale": str(entry.get("rationale", "Judge JSON 파싱 실패 또는 근거 누락")).strip(),
            "pass": bool(entry.get("pass", False)),
        }
    out["z_core_fix_instruction"] = str(parsed.get("z_core_fix_instruction", "")).strip()
    out["item_realization_fix_instruction"] = str(parsed.get("item_realization_fix_instruction", "")).strip()
    return out
