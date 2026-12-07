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
import re
from pathlib import Path
from typing import Any

from agy_lm import AgyCLIModel
from data_loader import BatchTask
from hard_gate import STATEMENT_KEYS, format_student_item, parse_choice_subset
from schemas import BPC_SCHEMA, JUDGE_SCHEMA, SOLVER_SCHEMA, call_lm_json

_SOLVER_JSON_CONTRACT = (
    '[출력 형식 — JSON 객체 하나만 순수 출력]\n'
    '{"step_by_step_reasoning":"...","bogi_verification":{"ㄱ":{"reasoning":"...","is_true":true},'
    '"ㄴ":{"reasoning":"...","is_true":false},"ㄷ":{"reasoning":"...","is_true":false}},'
    '"solved_truth":{"ㄱ":true,"ㄴ":false,"ㄷ":false},"solved_answer":"①|②|③|④|⑤|NONE",'
    '"ambiguous_or_multi_answer":false,"requires_single_subject_formula":false,"diagnostic_summary":"..."}'
)

_JUDGE_JSON_CONTRACT = (
    '[출력 형식 — 각 차원은 {"rationale":"...","pass":true/false}, JSON 객체 하나만 순수 출력]\n'
    '{"curriculum_alignment":{"rationale":"...","pass":true},"boundary_compliance":{"rationale":"...","pass":true},'
    '"scientific_rigor":{"rationale":"...","pass":true},"z_core_reasoning_depth":{"rationale":"...","pass":true},'
    '"distractor_and_bogi_quality":{"rationale":"...","pass":true},"archetype_and_visual_fidelity":{"rationale":"...","pass":true},'
    '"kice_novelty_and_style":{"rationale":"...","pass":true},"z_core_fix_instruction":"","item_realization_fix_instruction":""}'
)

_BPC_JSON_CONTRACT = (
    '[출력 형식 — 각 winner는 "A"|"B"|"TIE", JSON 객체 하나만 순수 출력]\n'
    '{"rationale":"...","reasoning_depth_winner":"A|B|TIE","novelty_winner":"A|B|TIE","overall_winner":"A|B|TIE"}'
)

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


def _as_bool(val: Any, default: bool = False) -> bool:
    """Strictly parse boolean values so strings like 'false' never evaluate to True."""
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no", ""):
            return False
    if isinstance(val, (int, float)):
        return bool(val)
    return default


def verify_solver_result(item: dict[str, Any], solver_res: dict[str, Any]) -> tuple[bool, bool, list[str]]:
    """Deterministically check Blind Solver agreement and clarity against item."""
    reasons: list[str] = []
    if not _as_bool(solver_res.get("parse_ok"), False):
        return False, False, ["블라인드 솔버 JSON 파싱 실패"]

    declared_ans = str(item.get("answer", "")).strip()
    solved_ans = str(solver_res.get("solved_answer", "")).strip()
    ans_ok = (solved_ans != "NONE") and (solved_ans == declared_ans)
    if not ans_ok:
        reasons.append(f"최종 정답 불일치 (출제={declared_ans}, 솔버={solved_ans})")

    declared_truth = item.get("statement_truth") or {}
    solved_truth = solver_res.get("solved_truth") if isinstance(solver_res.get("solved_truth"), dict) else {}
    truth_ok = all(
        isinstance(solved_truth.get(k), bool) and (solved_truth.get(k) == _as_bool(declared_truth.get(k)))
        for k in STATEMENT_KEYS
    )
    if not truth_ok:
        reasons.append(f"ㄱ/ㄴ/ㄷ 개별 진위 불일치 (출제={declared_truth}, 솔버={solved_truth})")

    # Internal consistency 1: bogi_verification[k].is_true must agree with solved_truth[k]
    bogi_ver = solver_res.get("bogi_verification")
    bogi_ver_ok = True
    if isinstance(bogi_ver, dict):
        for k in STATEMENT_KEYS:
            entry = bogi_ver.get(k)
            if isinstance(entry, dict) and "is_true" in entry:
                if _as_bool(entry.get("is_true")) != _as_bool(solved_truth.get(k)):
                    bogi_ver_ok = False
                    reasons.append(
                        f"솔버 보기검산-진위 불일치 ({k}: bogi_verification={entry.get('is_true')} vs solved_truth={solved_truth.get(k)})"
                    )

    # Internal consistency 2: solver's own solved_truth must match the subset of solved_answer
    choices = item.get("choices") or {}
    expected_from_solver = frozenset(k for k in STATEMENT_KEYS if solved_truth.get(k) is True)
    if solved_ans == "NONE":
        internal_ok = False
        reasons.append(f"솔버가 일치하는 선지 없음(NONE) 보고 (solved_truth={sorted(expected_from_solver)})")
    else:
        solved_subset = parse_choice_subset(str(choices.get(solved_ans, "")))
        internal_ok = (solved_subset is not None) and (solved_subset == expected_from_solver)
        if not internal_ok:
            reasons.append(
                f"솔버 내부 불일치 (solved_truth={sorted(expected_from_solver)} vs solved_answer '{solved_ans}'={sorted(solved_subset or [])})"
            )

    solver_match = ans_ok and truth_ok and internal_ok and bogi_ver_ok
    ambiguous = _as_bool(solver_res.get("ambiguous_or_multi_answer"), False)
    single_subj = _as_bool(solver_res.get("requires_single_subject_formula"), False)
    solver_clarity = (not ambiguous) and (not single_subj)
    if ambiguous:
        reasons.append("블라인드 솔버가 문항 모호성/복수정답 가능성 보고")
    if single_subj:
        reasons.append("블라인드 솔버가 단과 심화 공식 의존 보고")

    return solver_match, solver_clarity, reasons


def run_blind_solver(
    item: dict[str, Any],
    lm: AgyCLIModel,
    task: BatchTask | None = None,
) -> dict[str, Any]:
    """Layer 2: CoT-First independent blind solver without seeing answer, explanation, or blueprint."""
    student_view = format_student_item(item)
    scope_section = ""
    if task is not None:
        mat_rules = "; ".join(task.allowed_material_rules[:4]) or "통합과학 핵심 명제 범위"
        scope_section = (
            "[대상 교육과정 허용 범위 — 단과 심화 공식 의존 여부 판정 기준]\n"
            f"- 성취기준: {task.standard_code} ({task.subject} / {task.domain_name})\n"
            f"- 허용 정량 상한: {task.quant_ceiling}\n"
            f"- 허용 소재 깊이: {mat_rules}\n\n"
        )
    prompt = (
        "당신은 2022 개정 교육과정 통합과학1·2 전문 풀이 검수위원입니다.\n"
        "아래 문항을 정답·해설 없이 독립적으로 풀고, 모호성이나 단과 심화 공식 의존 여부를 진단하세요.\n"
        "반드시 먼저 step_by_step_reasoning과 각 보기별 풀이(bogi_verification)를 끝낸 뒤 "
        "solved_truth와 solved_answer를 확정하세요.\n"
        "- ambiguous_or_multi_answer는 다음 중 하나라도 해당하면 true: ① 제시된 단서만으로 미지수·대상이 유일하게 결정되지 않음 "
        "② 경계 조건('(단, ...)') 누락으로 복수 해석 가능 ③ [도식 묘사]·표의 정보 부족으로 보기 진위 판별 불가.\n"
        "- 만약 옳은 보기 조합이 선지 ①~⑤에 없거나 모두 거짓이면 억지로 선지를 고르지 말고 solved_answer를 'NONE'으로, ambiguous_or_multi_answer를 true로 출력하세요.\n\n"
        f"{scope_section}"
        f"[문항]\n{student_view}\n\n"
        f"{_SOLVER_JSON_CONTRACT}"
    )
    raw, parsed_obj, _ = call_lm_json(
        lm,
        prompt,
        SOLVER_SCHEMA,
        expected_keys=("solved_answer", "solved_truth"),
    )
    parsed = parsed_obj or {}
    raw_truth = parsed.get("solved_truth")
    norm_truth = (
        {k: _as_bool(raw_truth.get(k)) for k in STATEMENT_KEYS if k in raw_truth}
        if isinstance(raw_truth, dict)
        else {}
    )
    return {
        "step_by_step_reasoning": str(parsed.get("step_by_step_reasoning", "")).strip(),
        "bogi_verification": parsed.get("bogi_verification", {}),
        "solved_truth": norm_truth,
        "solved_answer": str(parsed.get("solved_answer", "")).strip(),
        "ambiguous_or_multi_answer": _as_bool(parsed.get("ambiguous_or_multi_answer"), False),
        "requires_single_subject_formula": _as_bool(parsed.get("requires_single_subject_formula"), False),
        "diagnostic_summary": str(parsed.get("diagnostic_summary", raw[:300])).strip(),
        "parse_ok": bool(parsed and "solved_answer" in parsed and len(norm_truth) == 3),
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

    # Filter strictly to exact standard_id match + global ('ALL'/'') rules, prioritizing exact matches first
    if standard_id:
        labeled = [r for r in labeled if r.get("standard_id") in (standard_id, "ALL", "", None)]
        labeled.sort(key=lambda r: (0 if r.get("standard_id") == standard_id else 1))
    if not labeled:
        return ""

    lines = ["[인간 검수자 확정 기준 (Human Golden Rationales — 최우선 판정 기준)]"]
    for r in labeled[:max_items]:
        verdict = "PASS" if _as_bool(r.get("human_pass"), False) else "FAIL"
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
    golden_rules_prompt: str = "",
    context_blind: bool = False,
    anchor_z_past: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Layer 3: CoT-First Rubric Judge with Validity Gates vs Quality Dimensions."""
    student_view = format_student_item(item)
    # Context Blinding: when enabled, strip generator blueprint and explanation CoT
    bp_section = (
        f"[Stage 1 Z_core/Z_nuisance 청사진]\n{json.dumps(blueprint, ensure_ascii=False, indent=2)}\n\n"
        if (blueprint and not context_blind)
        else ""
    )
    expl_line = "" if context_blind else f"- 출제 해설: {item.get('explanation')}\n"
    z_core_depth_criterion = (
        "4. z_core_reasoning_depth: 단순 용어 마스킹(㉠/㉡) 1:1 짝짓기가 아니라, 부분 정보 결측·교차 단서 결합·조건 역추론 등 "
        "2단계 이상 추론 깊이를 실제로 구현했고(솔버 실제 풀이 과정 기준) 핵심 개념 슬롯이 장식 없이 풀이의 필수 경로로 작동하는가?\n"
        if context_blind
        else "4. z_core_reasoning_depth: 단순 용어 마스킹(㉠/㉡) 1:1 짝짓기가 아니라, 부분 정보 결측·교차 단서 결합·조건 역추론 등 "
        "2단계 이상 추론 깊이를 실제로 구현했고(솔버 실제 풀이 과정 기준) Stage 1 Z_core 슬롯이 장식 없이 풀이의 필수 경로로 작동하는가?\n"
    )
    golden_section = (
        f"[진화 중인 Judge 판정 규칙 (Golden Rules)]\n{golden_rules_prompt.strip()}\n\n"
        if golden_rules_prompt.strip()
        else ""
    )
    prompt = (
        "당신은 2028 수능 통합과학 출제 검수위원장입니다.\n"
        "아래 생성 문항을 [유효성 필수 게이트 3차원]과 [변별 품질 4차원]으로 엄격하게 이진 판정하세요.\n"
        "각 차원마다 반드시 근거(rationale)를 먼저 서술한 뒤 pass(true/false)를 확정하세요.\n"
        "Don't overthink: 불필요한 추측 없이 원자적 기준별로 간결하고 독립적으로 이진 판정하세요.\n"
        "단순 교과서 정의 1:1 짝짓기 표나 1단계 확인 문항은 과학적 오류가 없더라도 z_core_reasoning_depth에서 반드시 FAIL(false) 처리하세요. "
        "각 차원은 독립적으로 판정하며 한 차원의 결함을 다른 차원에 중복 감점하지 마세요.\n\n"
        f"{golden_section}"
        f"{human_golden_text}"
        f"{task.to_audit_context(anchor_z_past=anchor_z_past)}\n\n"
        f"{bp_section}"
        f"[생성된 완성 문항]\n{student_view}\n"
        f"- 출제 정답: {item.get('answer')} (statement_truth: {item.get('statement_truth')})\n"
        f"{expl_line}\n"
        f"[독립 블라인드 솔버 검산 결과]\n"
        f"- 솔버 정답: {solver_res.get('solved_answer')} | 솔버 진위: {solver_res.get('solved_truth')}\n"
        f"- 솔버 실제 풀이 과정: {str(solver_res.get('step_by_step_reasoning', ''))[:1200]}\n"
        f"- 요약: {solver_res.get('diagnostic_summary')}\n\n"
        "[유효성 필수 게이트 3차원 — 하나라도 FAIL이면 문항 폐기]\n"
        "1. curriculum_alignment: 대상 성취기준과 교과서 5종 핵심 명제를 본질적으로 평가하는가?\n"
        "2. boundary_compliance: forbidden_depth, forbidden_single_subject_tools, textbook_exceeds_warnings 및 정량 상한을 100% 준수하는가?\n"
        "3. scientific_rigor: 자료(표/실험/[도식 묘사]) 수치·과학적 사실·ㄱ/ㄴ/ㄷ 진술에 오류나 논리적 비약이 없는가?\n\n"
        "[변별 품질 4차원 — 사설 킬러/준킬러 문항 수준 판정]\n"
        f"{z_core_depth_criterion}"
        "5. distractor_and_bogi_quality: <보기> 중 2개 이상이 자료 해석·추론을 요구하며, 거짓 진술이 실제 오개념 기반의 매력적 오답이고 "
        "자료의 모든 단서·미지 기호가 유기적으로 활용되는가?\n"
        "6. archetype_and_visual_fidelity: 지정된 아키타입(`"
        f"{task.variant_id}` / 시각 복잡도 `{task.visual_complexity}`)을 충실히 구현했는가? "
        "(도식/그래프 포함 아키타입인 경우 [도식 묘사]가 정답 해석 없이 관찰 사실·원시 수치만 제시하는지도 확인)\n"
        "7. kice_novelty_and_style: 기출 참고 문항의 단순 복제/패러프레이징이 아닌 참신한 상황·표현이며, 평가원 2028 예시문항 특유의 건조하고 정교한 문체를 갖추었는가?\n\n"
        "[컴포넌트 귀속 수정 지시]\n"
        "- z_core_fix_instruction: Stage 1 청사진 설계(z_core_design_prompt)를 고쳐야 할 핵심 결함 1문장 (없으면 빈 문자열)\n"
        "- item_realization_fix_instruction: Stage 2 문항·보기·선지 구현(item_realization_prompt)을 고쳐야 할 핵심 결함 1문장 (없으면 빈 문자열)\n\n"
        f"{_JUDGE_JSON_CONTRACT}"
    )
    _, cand_parsed, _ = call_lm_json(
        lm,
        prompt,
        JUDGE_SCHEMA,
        expected_keys=ALL_JUDGE_DIMS,
    )
    parsed: dict[str, Any] = cand_parsed or {}
    parse_ok = all(isinstance(parsed.get(d), dict) and "pass" in parsed[d] for d in ALL_JUDGE_DIMS)

    out: dict[str, Any] = {"judge_parse_ok": parse_ok}
    for d in ALL_JUDGE_DIMS:
        entry = parsed.get(d) if isinstance(parsed.get(d), dict) else {}
        out[d] = {
            "rationale": str(entry.get("rationale", "Judge JSON 파싱 실패 또는 근거 누락")).strip(),
            "pass": _as_bool(entry.get("pass"), False),
        }
    out["z_core_fix_instruction"] = str(parsed.get("z_core_fix_instruction", "")).strip()
    out["item_realization_fix_instruction"] = str(parsed.get("item_realization_fix_instruction", "")).strip()
    return out


def normalize_anchor_for_bpc(text: str) -> str:
    """Strip `[figN]`, `[밑줄: ...]`, point tags, and choice lines to preserve Context Blinding in BPC."""
    s = re.sub(r"\[fig\d+\]", "", text or "", flags=re.I)
    s = re.sub(r"\[밑줄:\s*([^\]]+)\]", r"\1", s)
    s = re.sub(r"\[\s*(?:\d+(?:\.\d+)?|\?)\s*점(?:\s*기출)?\s*\]", "", s)
    s = re.sub(r"<\s*보\s*기\s*>", "<보기>", s)
    # Strip trailing 5-choice line so anchor and generated item have symmetric format
    s = re.sub(r"(?m)^\s*①.*⑤.*$", "", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def select_representative_bpc_anchor(task: BatchTask) -> str | None:
    """Pick 1 representative past anchor for Val BPC, preferring items containing `<보기>`."""
    snippets = list(task.reference_kice_snippets or [])
    if not snippets:
        return None
    bogi_first = [s for s in snippets if ("<보기>" in s or "<보 기>" in s)]
    chosen = bogi_first[0] if bogi_first else snippets[0]
    return normalize_anchor_for_bpc(chosen)


def _bpc_win_to_score(winner: str, gen_label: str) -> float:
    if winner == gen_label:
        return 1.0
    if winner == "TIE":
        return 0.5
    return 0.0


def run_two_way_bpc(
    item: dict[str, Any],
    task: BatchTask,
    lm: AgyCLIModel,
    golden_rules_prompt: str = "",
) -> dict[str, Any]:
    """Val-only 2-way Balanced Pairwise Comparison: (anchor, gen) & (gen, anchor) -> position-debiased score & BPDE."""
    anchor_text = select_representative_bpc_anchor(task)
    if not anchor_text:
        return {
            "bpc_ran": False,
            "bpc_score": 0.5,
            "bpde": 0.0,
            "position_conflict": False,
        }
    gen_text = normalize_anchor_for_bpc(format_student_item(item))
    rules_blk = f"[판정 기준]\n{golden_rules_prompt.strip()}\n\n" if golden_rules_prompt.strip() else ""

    def _compare(label_a: str, label_b: str) -> dict[str, Any]:
        prompt = (
            "당신은 2028 수능 통합과학 출제 검수위원입니다. 두 문항 A와 B의 출처는 블라인드 처리되었습니다.\n"
            "추론 깊이, 자료 해석 요구도, 오개념 함정의 정교함을 기준으로 어느 문항이 더 우수한지 판정하세요.\n"
            "Don't overthink: 각 항목을 간결히 비교한 뒤 A, B, TIE 중 하나를 선택하세요.\n\n"
            f"{rules_blk}"
            f"[문항 A]\n{label_a}\n\n"
            f"[문항 B]\n{label_b}\n\n"
            f"{_BPC_JSON_CONTRACT}"
        )
        _, parsed_bpc, _ = call_lm_json(
            lm,
            prompt,
            BPC_SCHEMA,
            expected_keys=("overall_winner", "reasoning_depth_winner"),
        )
        return parsed_bpc or {}

    ab = _compare(anchor_text, gen_text)  # gen is B
    ba = _compare(gen_text, anchor_text)  # gen is A

    ab_win = str(ab.get("overall_winner", "TIE")).strip().upper()
    ba_win = str(ba.get("overall_winner", "TIE")).strip().upper()

    s_ab = _bpc_win_to_score(ab_win, "B")
    s_ba = _bpc_win_to_score(ba_win, "A")
    bpc_score = round((s_ab + s_ba) / 2.0, 4)

    # Position conflict: e.g. both say "A" or both say "B" (pure position bias) -> BPDE = 1.0
    position_conflict = (ab_win in ("A", "B") and ab_win == ba_win)
    if position_conflict:
        bpde = 1.0
    elif abs(s_ab - s_ba) >= 0.49:
        bpde = 0.5
    else:
        bpde = 0.0

    return {
        "bpc_ran": True,
        "bpc_score": bpc_score,
        "bpde": bpde,
        "position_conflict": position_conflict,
        "ab_winner": ab_win,
        "ba_winner": ba_win,
    }
