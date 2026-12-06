"""Layer 1 deterministic ($0) hard gates for Stage 1 Blueprint and Stage 2 Exam Item.

All checks are task-aware (points, archetype structure, visual complexity) and
fast-fail before spending any LLM solver or judge calls.
"""

from __future__ import annotations

import re
from typing import Any

from data_loader import BatchTask
from schemas import extract_json_object

CHOICE_SYMBOLS = ["①", "②", "③", "④", "⑤"]
STATEMENT_KEYS = ["ㄱ", "ㄴ", "ㄷ"]

# Global regexes for obvious single-subject (물1/화1/생1/지1) quantitative tools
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


def parse_choice_subset(choice_str: str) -> frozenset[str] | None:
    """Parse a KICE choice string (e.g. 'ㄱ, ㄷ') into a frozenset of statement keys."""
    found = [k for k in STATEMENT_KEYS if k in str(choice_str)]
    if not found:
        return None
    cleaned = re.sub(r"[ㄱㄴㄷ,\s·/및]+", "", str(choice_str))
    if cleaned:
        return None
    return frozenset(found)


def validate_blueprint(raw_text: str) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Deterministic Stage 1 Blueprint gate ($0)."""
    errors: list[str] = []
    bp = extract_json_object(raw_text)
    if bp is None:
        return False, ["[STAGE1_FORMAT_FATAL] Stage 1 청사진 응답에서 유효한 JSON 객체를 파싱할 수 없음."], None

    slots = bp.get("z_core_slots")
    if not isinstance(slots, list) or len(slots) < 2:
        errors.append("[STAGE1_SLOTS_INSUFFICIENT] z_core_slots는 최소 2개 이상의 독립 슬롯을 포함해야 함.")
    else:
        for idx, slot in enumerate(slots, 1):
            if not isinstance(slot, dict):
                errors.append(f"[STAGE1_SLOT_INVALID] z_core_slots[{idx}]가 JSON 객체가 아님.")
                continue
            for req in ("concept_id", "core_proposition", "masking_design", "reasoning_path", "trap_logic"):
                if not str(slot.get(req, "")).strip():
                    errors.append(f"[STAGE1_SLOT_FIELD_MISSING] z_core_slots[{idx}].{req} 누락.")

    nuisance = bp.get("z_nuisance")
    if not isinstance(nuisance, dict):
        errors.append("[STAGE1_NUISANCE_MISSING] z_nuisance 객체가 누락됨.")
    else:
        for req in ("context_framing", "presentation_format", "style_and_tone"):
            if not str(nuisance.get(req, "")).strip():
                errors.append(f"[STAGE1_NUISANCE_FIELD_MISSING] z_nuisance.{req} 누락.")

    if not str(bp.get("numerical_verification", "")).strip():
        errors.append("[STAGE1_VERIFICATION_MISSING] numerical_verification 사전 검산 내용이 누락됨.")

    return len(errors) == 0, errors, bp


def run_hard_gate(raw_text: str, task: BatchTask) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Layer 1: Deterministic $0 task-aware hard gate for Stage 2 exam items.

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
        sub = parse_choice_subset(str(choices[sym]))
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

    # Task-aware points verification
    try:
        item_pts = float(item.get("points", -1))
    except (TypeError, ValueError):
        item_pts = -1.0
    if abs(item_pts - float(task.points)) > 0.01:
        errors.append(
            f"[POINTS_MISMATCH] 지정 배점은 {task.points}점이나 문항 points가 '{item.get('points')}'로 불일치함."
        )

    stem_text = str(item.get("stem", ""))
    mat_text = str(item.get("material_markdown", ""))
    bogi_text = " ".join(str(statements.get(k, "")) for k in STATEMENT_KEYS)
    expl_text = str(item.get("explanation", ""))

    full_text = "\n".join([stem_text, mat_text, bogi_text, expl_text])
    student_text = "\n".join([stem_text, mat_text, bogi_text])

    for pat, msg in FORBIDDEN_FORMULA_PATTERNS:
        if re.search(pat, full_text, re.I):
            errors.append(f"[FORBIDDEN_FORMULA] {msg}")

    for pat in ORPHAN_FIGURE_PATTERNS:
        if re.search(pat, student_text, re.I):
            errors.append(
                f"[ORPHAN_FIGURE_REF] 이미지 없는 텍스트+표 문항인데 그림/그래프 참조 표현('{pat}')이 포함됨."
            )

    if re.search(r"<\s*보\s*기\s*>", mat_text):
        errors.append(
            "[DUPLICATE_BOGI_IN_MATERIAL] material_markdown 안에 '<보기>'가 중복 포함됨(statements 필드에만 작성)."
        )
    if "**" in student_text or "__" in student_text:
        errors.append("[RAW_MARKDOWN_BOLD] 평가원 시험지 문체에 맞지 않는 마크다운 강조('**' 또는 '__')가 포함됨.")
    if re.search(r"(?m)^\s*#{1,6}\s+", student_text):
        errors.append("[RAW_MARKDOWN_HEADING] 평가원 시험지 문체에 맞지 않는 마크다운 제목('#')이 포함됨.")

    # Task-aware archetype structural checks
    if task.variant_id == "partial_ox_matrix":
        has_table = "|" in mat_text
        has_missing_or_mask = ("?" in mat_text) or bool(re.search(r"[㉠㉡㉢㉣ⓐⓑⓒⓓ]", mat_text))
        if not has_table or not has_missing_or_mask:
            errors.append(
                "[ARCHETYPE_STRUCTURE_MISSING] partial_ox_matrix 아키타입은 Markdown 표('|')와 결측('?') 또는 미지 기호 마스킹을 포함해야 함."
            )
    elif task.variant_id == "verbalized_visual":
        if "[도식 묘사]" not in mat_text:
            errors.append(
                "[ARCHETYPE_STRUCTURE_MISSING] verbalized_visual 아키타입은 '[도식 묘사]' 블록을 포함해야 함."
            )

    # Dead-clue check ($0 deterministic): every unknown symbol in material must be used in stem or statements
    unknown_symbols = set(re.findall(r"[㉠㉡㉢㉣ⓐⓑⓒⓓ]", mat_text))
    used_text = stem_text + "\n" + bogi_text
    unused_symbols = sorted(sym for sym in unknown_symbols if sym not in used_text)
    if unused_symbols:
        errors.append(
            f"[DEAD_CLUE_UNUSED_SYMBOL] 자료에 도입된 미지 기호 {unused_symbols}가 발문·<보기> 어디에서도 활용되지 않음(장식용 마스킹 금지)."
        )

    return len(errors) == 0, errors, item


def format_student_item(item: dict[str, Any]) -> str:
    """Render an item cleanly in KICE student-facing format."""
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
