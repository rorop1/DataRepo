"""3-Layer Lean GEPA Evaluator for 2022 Integrated Science Items.

Implements:
- DD-GEPA 3-component prompt candidate (`design_prompt`, `item_and_options_prompt`, `output_contract`)
- Layer 1: Deterministic Python hard gates ($0 cost, immediate funnel short-circuit)
- Layer 2: Independent blind solver verification (catches wrong keys & ambiguity)
- Layer 3: Decomposed binary Pass/Fail rubric + novelty judge with rationales
           (Topic-Disjoint GEPA + Netflix RART + Hamel/Shankar principles)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agy_lm import AgyCLIModel
from data_loader import BatchTask

HUMAN_GOLDEN_PATH = Path(__file__).resolve().parent / "human_golden_rationales.json"

CHOICE_SYMBOLS = ["①", "②", "③", "④", "⑤"]
STATEMENT_KEYS = ["ㄱ", "ㄴ", "ㄷ"]

# Global regexes for obvious single-subject (물1/화1/생1/지1) quantitative tools & orphaned image refs
FORBIDDEN_FORMULA_PATTERNS = [
    (r"m\s*-\s*M\s*=\s*5\s*log", "단과 지구과학Ⅰ 거리 지수 공식(m-M=5log d-5) 사용 금지"),
    (r"d\s*=\s*1\s*/\s*p\b", "단과 지구과학Ⅰ 연주 시차 공식(d=1/p) 사용 금지"),
    (r"2\s*n\s*d\s*=\s*m\s*[λ\\]", "단과 물리학 박막 간섭 공식(2nd=mλ) 사용 금지"),
    (r"λ\s*=\s*h\s*/\s*m\s*v", "단과 물리학 드브로이 물질파 공식(λ=h/mv) 사용 금지"),
    (r"[Δ∆]\s*E\s*=\s*h\s*f", "단과 물리학 양자 에너지 전이 공식(ΔE=hf) 사용 금지"),
    (r"pH\s*=\s*-\s*log", "단과 화학Ⅰ pH 로그 정량 계산 금지"),
    (r"산화수", "단과 화학Ⅰ 산화수 개념/계산 금지"),
    (r"반감기\s*(계산|공식|이용하여\s*절대연령)", "단과 지구과학Ⅰ 반감기 정량 계산 금지"),
]

ORPHAN_FIGURE_PATTERNS = [
    r"그림과\s*같이",
    r"그림\s*\(?[가나다A-Z]\)?[는은을를의에]",
    r"오른쪽\s*그림",
    r"다음\s*그림[은는을를]",
    r"아래\s*그림[은는을를]",
    r"그래프[는은을를]\s*나타낸",
    r"<svg",
]

# DD-GEPA 3-component seed candidate (Round 2: Archetypes + Verbalized Visuals + Dead-Clue Free)
SEED_CANDIDATE: dict[str, str] = {
    "design_prompt": (
        "당신은 2028학년도 수능 통합과학1·2 평가원 예시문항 수준의 사설 문항 출제위원입니다.\n"
        "주어진 성취기준, 핵심 명제, 그리고 지정된 [아키타입]에 맞춰 기출을 복사하지 말고 새로운 과학 자료와 물음을 설계하세요.\n\n"
        "[형식 및 도식 텍스트 묘사 규칙]\n"
        "- 평가원 시험지 문체를 엄격히 준수하여 본문·자료·<보기>·선지 어디에도 마크다운 강조('**', '__', '#')를 쓰지 마세요(표 '| ... |'만 허용).\n"
        "- 별도 이미지 파일이 없으므로 '그림과 같이', '오른쪽 그림은' 같은 고아 이미지 참조를 금지합니다. "
        "대신 그래프·구조 모형·실험 장치가 필요할 때는 [도식 묘사] 블록과 선형화 표로 시각 정보를 완벽히 텍스트화하세요.\n"
        "- [도식 묘사] 복잡도 원칙(Lundgard 4-Level + DePlot + DIAGRAM Center 무스포일러): "
        "Low(구조 모형)는 구성 요소·연결 위상(L1)만, Medium(2D 그래프)은 축·단위·핵심 구간 수치 표(L1~L2)만 제시하고 "
        "정답에 해당하는 추세 해석·개념어(L3~L4)는 절대 미리 스포일러하지 마세요.\n\n"
        "[추론 깊이 및 자료 밀도 규칙]\n"
        "- 교과서 정의 요약표를 그대로 쓰고 ㉠~㉢만 가리는 단순 1:1 짝짓기 표를 절대 만들지 마세요.\n"
        "- 부분 결측 O/X 매트릭스('?' 포함), 수량/조건 제약 역추론, 인접 단원 융합, 단일 실생활 시스템 스펙 해독 등 "
        "지정된 아키타입의 2단계 이상 추론 구조를 구현하세요.\n"
        "- 자료에 등장시킨 모든 미지 기호(㉠~㉣, ⓐ~ⓓ)와 표의 행·열은 반드시 <보기> ㄱ, ㄴ, ㄷ 진위 판별에 유기적으로 활용되도록 설계하세요.\n"
        "- [허용 출제 범위 및 정량 상한] 안의 통합과학 개념과 단순 비율·배수·정성 추론만 사용하고, 개체수×비율 등 모든 수치는 정확히 정수로 맞아떨어지게 검산하세요."
    ),
    "item_and_options_prompt": (
        "<보기> ㄱ, ㄴ, ㄷ 진술과 5지선다(①~⑤)를 평가원 기출 문법에 맞게 작성하세요.\n"
        "- <보기> 중 최소 2개 진술은 자료의 표·[도식 묘사]·조건을 직접 해석하거나 2단계 이상 추론해야 판별할 수 있어야 합니다(자료 없이 교과서 암기만으로 풀리는 선지 남발 금지).\n"
        "- 자료에 도입한 미지 기호(㉠~㉣, ⓐ~ⓓ)는 모두 <보기> 또는 발문에서 직접 참조·검증되게 연결하세요.\n"
        "- 거짓 진술은 수험생이 실제로 범하는 오개념(단위 미변환, 인과 역전, 변이 vs 종다양성 혼동, 상보결합 오류 등)을 정교하게 반영해 매력적 오답으로 만드세요.\n"
        "- ①~⑤는 서로 다른 ㄱ/ㄴ/ㄷ 조합으로 구성하고, statement_truth(ㄱ/ㄴ/ㄷ 참·거짓)와 정확히 일치하는 조합을 answer로 지정하세요."
    ),
    "output_contract": (
        "반드시 아래 JSON 객체 하나만 출력하세요(마크다운 코드블록 밖의 설명 금지).\n"
        "{\n"
        '  "stem": "평가원 문체 발문 (배점 표기 제외: 예: 표는 ~를 나타낸 것이다. 이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?)",\n'
        '  "material_markdown": "순수 텍스트 + Markdown 표 및/또는 [도식 묘사] 블록 (<보기> 중복 작성 금지, ** 강조 금지)",\n'
        '  "statements": {"ㄱ": "...", "ㄴ": "...", "ㄷ": "..."},\n'
        '  "statement_truth": {"ㄱ": true, "ㄴ": false, "ㄷ": true},\n'
        '  "choices": {"①": "ㄱ", "②": "ㄴ", "③": "ㄱ, ㄷ", "④": "ㄴ, ㄷ", "⑤": "ㄱ, ㄴ, ㄷ"},\n'
        '  "answer": "③",\n'
        '  "explanation": "ㄱ, ㄴ, ㄷ 각각의 정오 근거와 수치 검산 과정을 명확히 서술한 해설",\n'
        '  "targeted_propositions": ["반영한 핵심 명제 요약"],\n'
        '  "points": 2.5\n'
        "}"
    ),
}


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract the first valid JSON object from raw LLM output."""
    text = (raw_text or "").strip()
    if not text:
        return None
    # Try fenced ```json ... ``` first
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S | re.I)
    candidates = [m.group(1)] if m else []
    # Also try outermost { ... }
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last != -1 and last > first:
        candidates.append(text[first : last + 1])
    candidates.append(text)

    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None


def _parse_choice_subset(choice_str: str) -> frozenset[str] | None:
    found = [k for k in STATEMENT_KEYS if k in str(choice_str)]
    if not found:
        return None
    # Make sure no stray garbage besides commas/spaces/symbols
    cleaned = re.sub(r"[ㄱㄴㄷ,\s·/및]+", "", str(choice_str))
    if cleaned:
        return None
    return frozenset(found)


def run_hard_gate(raw_text: str, task: BatchTask) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Layer 1: Deterministic $0 hard gate.

    Returns (passed, errors, parsed_item).
    """
    errors: list[str] = []
    item = extract_json_object(raw_text)
    if item is None:
        return False, ["[FORMAT_FATAL] 응답에서 유효한 JSON 객체를 파싱할 수 없음."], None

    required = ["stem", "material_markdown", "statements", "statement_truth", "choices", "answer", "explanation"]
    missing = [k for k in required if k not in item or not item[k]]
    if missing:
        errors.append(f"[SCHEMA_MISSING] 필수 필드 누락 또는 빈 값: {missing}")

    statements = item.get("statements") if isinstance(item.get("statements"), dict) else {}
    truth = item.get("statement_truth") if isinstance(item.get("statement_truth"), dict) else {}
    choices = item.get("choices") if isinstance(item.get("choices"), dict) else {}

    for k in STATEMENT_KEYS:
        if not str(statements.get(k, "")).strip():
            errors.append(f"[STATEMENT_MISSING] <보기> '{k}' 진술이 누락됨.")
        if not isinstance(truth.get(k), bool):
            errors.append(f"[TRUTH_TYPE] statement_truth['{k}']는 boolean(true/false)이어야 함.")

    parsed_subsets: dict[str, frozenset[str]] = {}
    for sym in CHOICE_SYMBOLS:
        if sym not in choices:
            errors.append(f"[CHOICE_MISSING] 선지 '{sym}' 누락.")
            continue
        sub = _parse_choice_subset(str(choices[sym]))
        if sub is None:
            errors.append(f"[CHOICE_INVALID] 선지 '{sym}'의 값('{choices[sym]}')이 유효한 ㄱ/ㄴ/ㄷ 조합이 아님.")
        else:
            parsed_subsets[sym] = sub

    if len(parsed_subsets) == 5 and len(set(parsed_subsets.values())) < 5:
        errors.append("[CHOICE_DUPLICATE] ①~⑤ 중 중복된 ㄱ/ㄴ/ㄷ 조합이 존재함.")

    ans = str(item.get("answer", "")).strip()
    if ans not in CHOICE_SYMBOLS:
        errors.append(f"[ANSWER_INVALID] answer('{ans}')가 ①~⑤ 중 하나가 아님.")
    elif all(isinstance(truth.get(k), bool) for k in STATEMENT_KEYS) and ans in parsed_subsets:
        expected_subset = frozenset(k for k in STATEMENT_KEYS if truth[k])
        if not expected_subset:
            errors.append("[TRUTH_EMPTY] ㄱ, ㄴ, ㄷ이 모두 거짓이라 옳은 것 조합이 공집합임.")
        elif parsed_subsets[ans] != expected_subset:
            errors.append(
                f"[TRUTH_ANSWER_MISMATCH] statement_truth 조합({sorted(expected_subset)})과 "
                f"answer '{ans}' 선지({sorted(parsed_subsets[ans])})가 불일치함."
            )

    full_text = "\n".join(
        [
            str(item.get("stem", "")),
            str(item.get("material_markdown", "")),
            " ".join(str(statements.get(k, "")) for k in STATEMENT_KEYS),
            str(item.get("explanation", "")),
        ]
    )

    for pat, msg in FORBIDDEN_FORMULA_PATTERNS:
        if re.search(pat, full_text, re.I):
            errors.append(f"[FORBIDDEN_FORMULA] {msg}")

    student_text = "\n".join(
        [
            str(item.get("stem", "")),
            str(item.get("material_markdown", "")),
            " ".join(str(statements.get(k, "")) for k in STATEMENT_KEYS),
        ]
    )
    for pat in ORPHAN_FIGURE_PATTERNS:
        if re.search(pat, student_text, re.I):
            errors.append(f"[ORPHAN_FIGURE_REF] 이미지 없는 텍스트+표 문항인데 그림/그래프 참조 표현('{pat}')이 포함됨.")

    mat_text = str(item.get("material_markdown", ""))
    if re.search(r"<\s*보\s*기\s*>", mat_text):
        errors.append("[DUPLICATE_BOGI_IN_MATERIAL] material_markdown 안에 '<보기>'가 중복 포함됨(statements 필드에만 작성).")
    if "**" in str(item.get("stem", "")) or "**" in mat_text:
        errors.append("[RAW_MARKDOWN_BOLD] 평가원 시험지 문체에 맞지 않는 마크다운 강조('**') 기호가 포함됨.")

    # Axis 3: Dead-clue check ($0 deterministic) — every unknown symbol in material must be used in stem or statements
    unknown_symbols = set(re.findall(r"[㉠㉡㉢㉣ⓐⓑⓒⓓ]", mat_text))
    used_text = str(item.get("stem", "")) + "\n" + " ".join(str(statements.get(k, "")) for k in STATEMENT_KEYS)
    unused_symbols = sorted(sym for sym in unknown_symbols if sym not in used_text)
    if unused_symbols:
        errors.append(
            f"[DEAD_CLUE_UNUSED_SYMBOL] 자료에 도입된 미지 기호 {unused_symbols}가 발문·<보기> 어디에서도 활용되지 않음(장식용 마스킹 금지)."
        )

    return len(errors) == 0, errors, item


def format_student_item(item: dict[str, Any]) -> str:
    stmts = item.get("statements") or {}
    choices = item.get("choices") or {}
    pts = item.get("points", 2.0)
    raw_stem = re.sub(r"\s*\[\s*\d+(?:\.\d+)?\s*점\s*\]\s*$", "", str(item.get("stem", "")).strip())
    lines = [
        f"{raw_stem} [{pts}점]",
        "",
        str(item.get("material_markdown", "")),
        "",
        "<보 기>",
        f"ㄱ. {stmts.get('ㄱ', '')}",
        f"ㄴ. {stmts.get('ㄴ', '')}",
        f"ㄷ. {stmts.get('ㄷ', '')}",
        "",
        " ".join(f"{sym} {choices.get(sym, '')}" for sym in CHOICE_SYMBOLS),
    ]
    return "\n".join(lines)


def run_blind_solver(item: dict[str, Any], lm: AgyCLIModel) -> dict[str, Any]:
    """Layer 2: Independent blind solver without seeing answer or explanation."""
    student_view = format_student_item(item)
    prompt = (
        "당신은 2022 개정 교육과정 통합과학1·2 전문 풀이 검수위원입니다.\n"
        "아래 문항을 정답·해설 없이 독립적으로 풀고, 모호성이나 단과 심화 공식 의존 여부를 진단하세요.\n\n"
        f"[문항]\n{student_view}\n\n"
        "반드시 아래 JSON 객체 하나만 출력하세요:\n"
        "{\n"
        '  "solved_truth": {"ㄱ": true, "ㄴ": false, "ㄷ": true},\n'
        '  "solved_answer": "①~⑤ 중 하나",\n'
        '  "ambiguous_or_multi_answer": false,\n'
        '  "requires_single_subject_formula": false,\n'
        '  "rationale": "각 보기(ㄱ, ㄴ, ㄷ) 판정 근거 및 모호성/단과공식 여부 요약 (3문장 이내)"\n'
        "}"
    )
    raw = lm(prompt)
    parsed = extract_json_object(raw) or {}
    return {
        "solved_truth": parsed.get("solved_truth", {}),
        "solved_answer": str(parsed.get("solved_answer", "")).strip(),
        "ambiguous_or_multi_answer": bool(parsed.get("ambiguous_or_multi_answer", False)),
        "requires_single_subject_formula": bool(parsed.get("requires_single_subject_formula", False)),
        "rationale": str(parsed.get("rationale", raw[:300])).strip(),
        "parse_ok": bool(parsed),
    }


def load_human_golden_rationales(path: Path = HUMAN_GOLDEN_PATH, max_items: int = 6) -> str:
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
    lines = ["[인간 검수자 확정 기준 (Human Golden Rationales — 최우선 판정 기준)]"]
    for r in labeled[:max_items]:
        verdict = "PASS" if r.get("human_pass") is True else "FAIL"
        tags = ", ".join(r.get("failure_tags") or [])
        lines.append(f"- ({verdict}) [{r.get('standard_id', '')}] tags=[{tags}]: {r['human_rationale']}")
    return "\n".join(lines) + "\n\n"


def run_rubric_judge(
    item: dict[str, Any],
    task: BatchTask,
    solver_res: dict[str, Any],
    lm: AgyCLIModel,
    human_golden_text: str = "",
) -> dict[str, Any]:
    """Layer 3: Decomposed binary Pass/Fail rubric + novelty judge with rationales."""
    student_view = format_student_item(item)
    prompt = (
        "당신은 2028 수능 통합과학 출제 검수위원장입니다.\n"
        "아래 생성 문항을 4개 독립 차원에서 엄격하게 이진 판정(pass: true/false)하고, "
        "특히 실패(false)한 차원에는 앞단 출제 프롬프트를 고칠 수 있도록 구체적인 결함 근거(rationale)를 작성하세요.\n\n"
        f"{human_golden_text}"
        f"{task.to_audit_context()}\n\n"
        f"[생성된 문항]\n{student_view}\n"
        f"- 출제 정답: {item.get('answer')} (statement_truth: {item.get('statement_truth')})\n"
        f"- 출제 해설: {item.get('explanation')}\n\n"
        f"[독립 블라인드 솔버 검산 결과]\n{json.dumps(solver_res, ensure_ascii=False)}\n\n"
        "판정 차원 (각각 pass: true 또는 false, rationale: 1~2문장 구체적 근거):\n"
        "1. curriculum_alignment: 대상 성취기준과 교과서 5종 핵심 명제를 본질적으로 평가하는가?\n"
        "2. boundary_compliance: forbidden_depth, forbidden_single_subject_tools, textbook_exceeds_warnings를 100% 준수하는가?\n"
        "3. scientific_rigor: 자료(표/실험) 수치·과학적 사실·ㄱ/ㄴ/ㄷ 진술·해설에 오류나 논리적 비약이 없는가?\n"
        "4. novelty_and_kice_style: 기출 참고 자료와 대조했을 때 단순 복사/교과서 정의 1:1 짝짓기 표가 아니라, "
        "지정된 아키타입(부분 결측 O/X, 수량 제약 역추론, 단원 융합, 무스포일러 [도식 묘사], 단일 실생활 스펙)의 "
        "2단계 이상 추론 깊이와 평가원 문체·매력적 오답을 갖추었는가?\n\n"
        "반드시 아래 JSON 객체 하나만 출력하세요:\n"
        "{\n"
        '  "curriculum_alignment": {"pass": true, "rationale": "..."},\n'
        '  "boundary_compliance": {"pass": true, "rationale": "..."},\n'
        '  "scientific_rigor": {"pass": true, "rationale": "..."},\n'
        '  "novelty_and_kice_style": {"pass": true, "rationale": "..."},\n'
        '  "top_fix_instruction": "가장 시급하게 고쳐야 할 점 1문장 (모두 통과면 빈 문자열)"\n'
        "}"
    )
    raw = lm(prompt)
    parsed = extract_json_object(raw) or {}
    dims = ["curriculum_alignment", "boundary_compliance", "scientific_rigor", "novelty_and_kice_style"]
    out: dict[str, Any] = {}
    for d in dims:
        entry = parsed.get(d) if isinstance(parsed.get(d), dict) else {}
        out[d] = {
            "pass": bool(entry.get("pass", False)),
            "rationale": str(entry.get("rationale", "Judge JSON 파싱 실패 또는 근거 누락")).strip(),
        }
    out["top_fix_instruction"] = str(parsed.get("top_fix_instruction", "")).strip()
    return out


def build_generation_prompt(candidate: dict[str, str], task: BatchTask) -> str:
    return (
        f"[1. 자료 및 발문 기획 지침]\n{candidate['design_prompt']}\n\n"
        f"[2. 보기 및 선지 작성 지침]\n{candidate['item_and_options_prompt']}\n\n"
        f"[3. 출력 계약]\n{candidate['output_contract']}\n\n"
        f"---\n{task.to_generation_context()}\n---\n"
        "위 지침과 성취기준 조건을 모두 충족하는 새 문항 JSON을 지금 생성하세요."
    )


def make_gepa_evaluator(
    gen_lm: AgyCLIModel,
    solver_lm: AgyCLIModel,
    judge_lm: AgyCLIModel | None = None,
    record_store: list[dict[str, Any]] | None = None,
):
    """Create a GEPA-compatible evaluator(candidate, example) -> (score, side_info).

    Option A 3-tier routing:
      - gen_lm    : Hydrogen (Low)
      - solver_lm : Hydrogen (Medium)
      - judge_lm  : Hydrogen (Medium) (defaults to solver_lm if omitted)
    """
    active_judge_lm = judge_lm or solver_lm
    human_golden_text = load_human_golden_rationales()

    def evaluator(candidate: dict[str, str], example: BatchTask) -> tuple[float, dict[str, Any]]:
        gen_prompt = build_generation_prompt(candidate, example)
        raw_output = gen_lm(gen_prompt)

        # Layer 1: Deterministic Hard Gate ($0)
        hard_ok, hard_errors, item = run_hard_gate(raw_output, example)
        if not hard_ok or item is None:
            side_info = {
                "task_id": example.task_id,
                "standard_id": example.standard_id,
                "stage_stopped": "hard_gate",
                "scores_by_dim": {
                    "hard_gate": 0.0,
                    "solver_match": 0.0,
                    "solver_clarity": 0.0,
                    "curriculum_alignment": 0.0,
                    "boundary_compliance": 0.0,
                    "scientific_rigor": 0.0,
                    "novelty_and_kice_style": 0.0,
                },
                "failed_dimensions": ["hard_gate"],
                "actionable_feedback": "하드 게이트 탈락:\n" + "\n".join(f"- {e}" for e in hard_errors),
                "raw_preview": raw_output[:400],
            }
            if record_store is not None:
                record_store.append({"task_id": example.task_id, "score": 0.0, "side_info": side_info, "item": item})
            return 0.0, side_info

        # Layer 2: Independent Blind Solver
        solver_res = run_blind_solver(item, solver_lm)
        solver_match = solver_res["parse_ok"] and (solver_res["solved_answer"] == str(item["answer"]).strip())
        solver_clarity = (
            solver_res["parse_ok"]
            and (not solver_res["ambiguous_or_multi_answer"])
            and (not solver_res["requires_single_subject_formula"])
        )

        # Layer 3: Decomposed Binary Rubric & Novelty Judge
        judge_res = run_rubric_judge(item, example, solver_res, active_judge_lm, human_golden_text=human_golden_text)

        dims_pass = {
            "hard_gate": True,
            "solver_match": solver_match,
            "solver_clarity": solver_clarity,
            "curriculum_alignment": judge_res["curriculum_alignment"]["pass"],
            "boundary_compliance": judge_res["boundary_compliance"]["pass"],
            "scientific_rigor": judge_res["scientific_rigor"]["pass"],
            "novelty_and_kice_style": judge_res["novelty_and_kice_style"]["pass"],
        }

        weights = {
            "hard_gate": 0.20,
            "solver_match": 0.20,
            "solver_clarity": 0.10,
            "curriculum_alignment": 0.125,
            "boundary_compliance": 0.15,
            "scientific_rigor": 0.125,
            "novelty_and_kice_style": 0.10,
        }
        score = round(sum(weights[k] for k, ok in dims_pass.items() if ok), 4)

        failed_dims = [k for k, ok in dims_pass.items() if not ok]
        feedback_lines: list[str] = []
        if not solver_match:
            feedback_lines.append(
                f"[solver_match FAIL] 출제 정답({item['answer']}) != 블라인드 솔버 정답({solver_res['solved_answer']}). "
                f"솔버 근거: {solver_res['rationale']}"
            )
        if not solver_clarity:
            feedback_lines.append(
                f"[solver_clarity FAIL] 모호성={solver_res['ambiguous_or_multi_answer']}, "
                f"단과공식의존={solver_res['requires_single_subject_formula']}. 근거: {solver_res['rationale']}"
            )
        for d in ["curriculum_alignment", "boundary_compliance", "scientific_rigor", "novelty_and_kice_style"]:
            if not judge_res[d]["pass"]:
                feedback_lines.append(f"[{d} FAIL] {judge_res[d]['rationale']}")
        if judge_res.get("top_fix_instruction"):
            feedback_lines.append(f"[TOP FIX] {judge_res['top_fix_instruction']}")

        actionable = "\n".join(feedback_lines) if feedback_lines else "전 차원 통과(PASS)."

        side_info = {
            "task_id": example.task_id,
            "standard_id": example.standard_id,
            "scores_by_dim": {k: (1.0 if ok else 0.0) for k, ok in dims_pass.items()},
            "failed_dimensions": failed_dims,
            "actionable_feedback": actionable,
            "solver_answer": solver_res["solved_answer"],
            "declared_answer": item["answer"],
        }
        if record_store is not None:
            record_store.append(
                {
                    "task_id": example.task_id,
                    "standard_id": example.standard_id,
                    "score": score,
                    "side_info": side_info,
                    "item": item,
                    "solver_res": solver_res,
                    "judge_res": judge_res,
                }
            )
        return score, side_info

    return evaluator
