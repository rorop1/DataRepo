"""Layer 1 deterministic ($0) hard gates for Stage 1 Blueprint and Stage 2 Exam Item.

All checks are task-aware (points, archetype structure, visual complexity) and
fast-fail before spending any LLM solver or judge calls.
"""

from __future__ import annotations

import re
from typing import Any

from data_loader import BatchTask
from schemas import Z_NEW_MUTATION_TYPES, extract_json_object

CHOICE_SYMBOLS = ["①", "②", "③", "④", "⑤"]
STATEMENT_KEYS = ["ㄱ", "ㄴ", "ㄷ"]

# Core science curriculum terms that must NEVER be flagged as Z_nuisance_past surface copying
CURRICULUM_TERM_WHITELIST: frozenset[str] = frozenset(
    {
        "규산염", "규산염 광물", "규산염 사면체", "규소", "단백질", "핵산", "DNA", "RNA",
        "아미노산", "뉴클레오타이드", "염기", "포도당", "산화", "환원", "중화", "전자", "이온",
        "원자", "분자", "공유 결합", "이온 결합", "세포막", "효소", "인지질", "식물 세포",
        "동물 세포", "엽록체", "유전 물질", "지구", "태양", "에너지", "전력", "변압기", "발전기",
        "코일", "자석", "검류계", "자연선택", "변이", "돌연변이", "생물다양성", "질량", "시간",
        "길이", "속력", "이동 거리", "전류", "온도", "광도", "물질량", "판", "지진", "화산",
        "탄소", "수소", "산소", "질소", "나트륨", "염소", "이산화 탄소", "반도체", "생태계",
        "먹이그물", "온실 기체", "스펙트럼", "빅뱅", "엘니뇨", "무역풍", "동태평양", "서태평양",
        "표층 수온", "강수량", "상승 기류", "혼합 용액", "HCl 수용액", "NaOH 수용액", "BTB 용액",
        "비커", "시험관", "물", "빛", "파란색", "노란색", "초록색",
    }
)

# Generic KICE structural labels / headers that must never trigger Z_NUISANCE_PAST_OVERLAP
STRUCTURAL_HEADER_STOPWORDS: frozenset[str] = frozenset(
    {
        "구분", "특징", "실험", "실험 과정", "실험 결과", "결과", "개수", "물질", "종류",
        "부품", "값", "크기", "상태", "방향", "시기", "지역", "조건", "자료", "탐구", "과정",
        "(가)", "(나)", "(다)", "(라)", "Ⅰ", "Ⅱ", "Ⅲ", "가", "나", "다", "라",
    }
)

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

# Always forbidden regardless of [도식 묘사]
ALWAYS_FORBIDDEN_VISUAL_PATTERNS = [
    r"오른쪽\s*그림",
    r"<svg",
    r"\[fig\d+\]",
]

# Forbidden when no [도식 묘사] block exists to verbalize the figure/graph
ORPHAN_VISUAL_WITHOUT_DESC_PATTERNS = [
    r"다음\s*그림[은는을를]",
    r"아래\s*그림[은는을를]",
    r"그림과\s*같이",
    r"그림\s*\(?[가나다A-Z]\)?[는은을를의에]",
    r"그래프[는은을를].{0,40}나타낸",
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


def validate_blueprint(
    raw_text: str,
    task: BatchTask | None = None,
    require_z_new: bool = False,
    z_nuisance_past: list[dict[str, Any]] | dict[str, Any] | None = None,
) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Deterministic Stage 1 Blueprint gate ($0)."""
    errors: list[str] = []
    bp = extract_json_object(raw_text, expected_keys=("z_core_slots", "z_nuisance"))
    if bp is None:
        return False, ["[STAGE1_FORMAT_FATAL] Stage 1 청사진 응답에서 유효한 JSON 객체를 파싱할 수 없음."], None

    slots = bp.get("z_core_slots")
    max_slots = 3 if require_z_new else 4
    if not isinstance(slots, list) or len(slots) < 2:
        errors.append("[STAGE1_SLOTS_INSUFFICIENT] z_core_slots는 최소 2개 이상의 독립 슬롯을 포함해야 함.")
    elif len(slots) > max_slots:
        errors.append(f"[STAGE1_SLOTS_EXCESSIVE] z_core_slots는 최대 {max_slots}개까지만 허용됨.")
    else:
        for idx, slot in enumerate(slots, 1):
            if not isinstance(slot, dict):
                errors.append(f"[STAGE1_SLOT_INVALID] z_core_slots[{idx}]가 JSON 객체가 아님.")
                continue
            for req in ("concept_id", "core_proposition", "masking_design", "reasoning_path", "trap_logic"):
                if not str(slot.get(req, "")).strip():
                    errors.append(f"[STAGE1_SLOT_FIELD_MISSING] z_core_slots[{idx}].{req} 누락.")

    z_new = bp.get("z_new_slots")
    if require_z_new and not isinstance(z_new, list):
        errors.append("[STAGE1_ZNEW_MISSING] v3 청사진은 z_new_slots 배열(1~2개)을 반드시 포함해야 함.")
    elif isinstance(z_new, list):
        if len(z_new) < 1 or len(z_new) > 2:
            errors.append("[STAGE1_ZNEW_COUNT] z_new_slots는 1~2개여야 함.")
        for idx, zslot in enumerate(z_new, 1):
            if not isinstance(zslot, dict):
                errors.append(f"[STAGE1_ZNEW_INVALID] z_new_slots[{idx}]가 JSON 객체가 아님.")
                continue
            mtype = str(zslot.get("mutation_type", "")).strip()
            if mtype not in Z_NEW_MUTATION_TYPES:
                errors.append(
                    f"[STAGE1_ZNEW_MUTATION_INVALID] z_new_slots[{idx}].mutation_type('{mtype}')이 허용 집합이 아님."
                )
            for req in ("novel_delta", "linked_bogi"):
                if not str(zslot.get(req, "")).strip():
                    errors.append(f"[STAGE1_ZNEW_FIELD_MISSING] z_new_slots[{idx}].{req} 누락.")
            if require_z_new and not str(zslot.get("ablation_expectation", "")).strip():
                errors.append(f"[STAGE1_ZNEW_FIELD_MISSING] z_new_slots[{idx}].ablation_expectation 누락.")

    nuisance = bp.get("z_nuisance")
    if not isinstance(nuisance, dict):
        errors.append("[STAGE1_NUISANCE_MISSING] z_nuisance 객체가 누락됨.")
    else:
        for req in ("context_framing", "presentation_format", "style_and_tone"):
            if not str(nuisance.get(req, "")).strip():
                errors.append(f"[STAGE1_NUISANCE_FIELD_MISSING] z_nuisance.{req} 누락.")

    unk_plan = bp.get("unknown_symbols_plan")
    if not isinstance(unk_plan, list):
        errors.append("[STAGE1_UNKNOWN_PLAN_INVALID] unknown_symbols_plan은 배열이어야 함.")
    else:
        if task is not None and task.variant_id in ("partial_ox_matrix", "constraint_puzzle") and len(unk_plan) < 1:
            errors.append(
                f"[STAGE1_UNKNOWN_PLAN_EMPTY] {task.variant_id} 아키타입은 unknown_symbols_plan에 최소 1개 이상의 미지 기호 계획을 포함해야 함."
            )
        for idx, entry in enumerate(unk_plan, 1):
            if not isinstance(entry, dict):
                errors.append(f"[STAGE1_UNKNOWN_ENTRY_INVALID] unknown_symbols_plan[{idx}]가 객체가 아님.")
                continue
            for req in ("symbol", "hidden_meaning", "used_in_bogi"):
                if not str(entry.get(req, "")).strip():
                    errors.append(f"[STAGE1_UNKNOWN_FIELD_MISSING] unknown_symbols_plan[{idx}].{req} 누락.")

    if not str(bp.get("numerical_verification", "")).strip():
        errors.append("[STAGE1_VERIFICATION_MISSING] numerical_verification 사전 검산 내용이 누락됨.")

    # Early Stage 1 Z_nuisance_past check scoped strictly to blueprint["z_nuisance"]
    if z_nuisance_past and isinstance(nuisance, dict):
        forb_terms = _collect_forbidden_nuisance_terms(z_nuisance_past, task=task)
        nuis_text = "\n".join(
            str(nuisance.get(k, "")) for k in ("context_framing", "presentation_format", "style_and_tone")
        )
        early_hits = [t for t in forb_terms if t in nuis_text]
        if early_hits:
            errors.append(
                f"[Z_NUISANCE_PAST_OVERLAP] Stage 1 z_nuisance 설계에 기출 표면 소재·장치({early_hits[:5]})가 중복 포함됨."
            )

    return len(errors) == 0, errors, bp


def _normalize_nuisance_term(term: str) -> str:
    """Strip parenthetical chemical/unit symbols (e.g. '규소(Si)' -> '규소') and normalize whitespace."""
    s = re.sub(r"\([^)]*\)", "", term or "")
    return re.sub(r"\s+", " ", s).strip()


def _is_sentence_or_measurement(term: str) -> bool:
    """Filter out full-sentence propositions or bare numeric measurements misclassified as surface materials."""
    t = (term or "").strip()
    if len(t) > 15 or t.endswith(".") or t.endswith("다.") or t.endswith("다"):
        return True
    if re.fullmatch(r"[\d.,\s]+(?:mL|ml|L|g|kg|mg|m|cm|mm|km|s|min|h|℃|K|J|kJ|MJ|W|V|A|Ω|Hz|%|m²|cm³|m/s)", t, re.I):
        return True
    return False


def _build_task_curriculum_terms(task: BatchTask | None) -> frozenset[str]:
    if task is None:
        return frozenset()
    chunks = [
        task.standard_text,
        task.explanation,
        *(task.core_propositions or []),
        *(task.allowed_material_rules or []),
    ]
    joined = " ".join(str(c) for c in chunks if c)
    tokens = set(re.findall(r"[가-힣A-Za-z0-9]{2,}", joined))
    return frozenset(tokens)


def _collect_forbidden_nuisance_terms(
    z_nuisance_past: list[dict[str, Any]] | dict[str, Any] | None,
    task: BatchTask | None = None,
) -> list[str]:
    if not z_nuisance_past:
        return []
    entries = z_nuisance_past if isinstance(z_nuisance_past, list) else [z_nuisance_past]
    task_terms = _build_task_curriculum_terms(task)
    raw_terms: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        zn = entry.get("z_nuisance_past") if "z_nuisance_past" in entry else entry
        if not isinstance(zn, dict):
            continue
        # Only check concrete surface_materials and apparatus_names (table_headers cause generic structural FP)
        for key in ("surface_materials", "apparatus_names"):
            for term in zn.get(key) or []:
                t = str(term).strip()
                if len(t) < 2 or _is_sentence_or_measurement(t):
                    continue
                norm_t = _normalize_nuisance_term(t)
                if (
                    t in CURRICULUM_TERM_WHITELIST
                    or norm_t in CURRICULUM_TERM_WHITELIST
                    or t in STRUCTURAL_HEADER_STOPWORDS
                    or norm_t in STRUCTURAL_HEADER_STOPWORDS
                    or (norm_t and norm_t in task_terms)
                ):
                    continue
                raw_terms.append(t)
    return list(dict.fromkeys(raw_terms))


def run_hard_gate(
    raw_text: str,
    task: BatchTask,
    z_nuisance_past: list[dict[str, Any]] | dict[str, Any] | None = None,
    blueprint: dict[str, Any] | None = None,
) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Layer 1: Deterministic $0 task-aware hard gate for Stage 2 exam items.

    Returns (passed, errors, parsed_item).
    """
    errors: list[str] = []
    item = extract_json_object(raw_text, expected_keys=("stem", "material_markdown", "statements"))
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

    has_visual_desc = "[도식 묘사]" in mat_text
    for pat in ALWAYS_FORBIDDEN_VISUAL_PATTERNS:
        if re.search(pat, student_text, re.I):
            errors.append(
                f"[ORPHAN_FIGURE_REF] 이미지 없는 텍스트 문항에 허용되지 않는 시각/태그 참조('{pat}')가 포함됨."
            )
    if not has_visual_desc:
        for pat in ORPHAN_VISUAL_WITHOUT_DESC_PATTERNS:
            if re.search(pat, student_text, re.I):
                errors.append(
                    f"[ORPHAN_FIGURE_REF] '[도식 묘사]' 블록 없이 그림/그래프 참조 표현('{pat}')이 포함됨."
                )

    if re.search(r"<\s*보\s*기\s*>", mat_text):
        errors.append(
            "[DUPLICATE_BOGI_IN_MATERIAL] material_markdown 안에 '<보기>'가 중복 포함됨(statements 필드에만 작성)."
        )
    if "**" in student_text or re.search(r"__(?!_)\S.*?(?<!_)__", student_text):
        errors.append("[RAW_MARKDOWN_BOLD] 평가원 시험지 문체에 맞지 않는 마크다운 강조('**' 또는 '__word__')가 포함됨.")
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
    elif task.variant_id == "constraint_puzzle":
        has_struct = ("|" in mat_text) or bool(re.search(r"\d", mat_text))
        has_mask = ("?" in mat_text) or bool(re.search(r"[㉠㉡㉢㉣ⓐⓑⓒⓓ]", mat_text))
        if not has_struct or not has_mask:
            errors.append(
                "[ARCHETYPE_STRUCTURE_MISSING] constraint_puzzle 아키타입은 표/수치 조건과 결측('?') 또는 미지 기호 마스킹을 포함해야 함."
            )
    elif task.variant_id == "verbalized_visual":
        if not has_visual_desc:
            errors.append(
                "[ARCHETYPE_STRUCTURE_MISSING] verbalized_visual 아키타입은 '[도식 묘사]' 블록을 포함해야 함."
            )
        else:
            after_tag = mat_text.split("[도식 묘사]", 1)[1].strip()
            if len(after_tag) < 20:
                errors.append(
                    "[ARCHETYPE_STRUCTURE_MISSING] '[도식 묘사]' 블록 본문이 비어 있거나 지나치게 짧음(20자 이상 필요)."
                )

    # Dead-clue & ghost-symbol checks ($0 deterministic):
    # 1) Every unknown symbol in material MUST be tested in <보기> (bogi_text) — stem mention alone cannot bypass
    # 2) Every unknown symbol referenced in <보기> must be defined in material or stem
    mat_symbols = set(re.findall(r"[㉠㉡㉢㉣ⓐⓑⓒⓓ]", mat_text))
    stem_symbols = set(re.findall(r"[㉠㉡㉢㉣ⓐⓑⓒⓓ]", stem_text))
    bogi_symbols = set(re.findall(r"[㉠㉡㉢㉣ⓐⓑⓒⓓ]", bogi_text))

    unused_symbols = sorted(sym for sym in mat_symbols if sym not in bogi_symbols)
    if unused_symbols:
        errors.append(
            f"[DEAD_CLUE_UNUSED_SYMBOL] 자료에 도입된 미지 기호 {unused_symbols}가 <보기>(ㄱ/ㄴ/ㄷ) 풀이에 직접 활용되지 않음(장식용 마스킹 금지)."
        )
    ghost_symbols = sorted(bogi_symbols - (mat_symbols | stem_symbols))
    if ghost_symbols:
        errors.append(
            f"[GHOST_SYMBOL_IN_BOGI] <보기>에 등장한 미지 기호 {ghost_symbols}가 자료·발문에 정의되지 않음."
        )

    # Duplicate <보기> statements or extreme statement/choice length skew
    stmt_texts = [str(statements.get(k, "")).strip() for k in STATEMENT_KEYS]
    if all(stmt_texts) and len(set(stmt_texts)) < 3:
        errors.append("[DUPLICATE_STATEMENT] <보기> ㄱ, ㄴ, ㄷ 중 동일한 진술이 중복됨.")
    if all(stmt_texts):
        s_lens = [len(s) for s in stmt_texts]
        if max(s_lens) - min(s_lens) > 120:
            errors.append(
                f"[CHOICE_LENGTH_SKEW] <보기> 진술 간 길이 편차가 과도함(최대 {max(s_lens)}자 vs 최소 {min(s_lens)}자)."
            )
    if len(choices) == 5:
        c_lens = [len(str(choices.get(sym, "")).strip()) for sym in CHOICE_SYMBOLS]
        if max(c_lens) - min(c_lens) > 35:
            errors.append(
                f"[CHOICE_LENGTH_SKEW] 선지 ①~⑤ 간 길이 편차가 과도함(최대 {max(c_lens)}자 vs 최소 {min(c_lens)}자)."
            )

    # Master-Key / boilerplate intro skeleton checks
    if re.search(r"(만\s*알면\s*모두\s*결정|하나만으로\s*나머지가\s*자동\s*결정)", full_text):
        errors.append("[MASTER_KEY_DETECTED] 단일 단서만으로 전체가 자동 결정되는 Master-Key 구조가 감지됨.")
    if re.search(r"^\s*다음은\s+어떤\s+학생이\s+수행한\s+탐구이다\.", stem_text):
        errors.append("[BOILERPLATE_SKELETON] 상투적인 도입부 스켈레톤 문장이 감지됨.")

    # Blueprint unknown_symbols_plan <-> <보기> 1:1 linkage verification (when blueprint is supplied)
    if isinstance(blueprint, dict):
        unk_plan = blueprint.get("unknown_symbols_plan") or []
        if isinstance(unk_plan, list):
            for entry in unk_plan:
                if not isinstance(entry, dict):
                    continue
                sym = str(entry.get("symbol", "")).strip()
                bogi_key = str(entry.get("used_in_bogi", "")).strip()
                if sym and re.fullmatch(r"[㉠㉡㉢㉣ⓐⓑⓒⓓ]", sym):
                    if sym not in (mat_symbols | stem_symbols):
                        errors.append(
                            f"[BLUEPRINT_SYMBOL_MISSING] 청사진에 계획된 미지 기호 '{sym}'가 자료·발문에 구현되지 않음."
                        )
                    elif bogi_key in STATEMENT_KEYS and sym not in str(statements.get(bogi_key, "")):
                        errors.append(
                            f"[BLUEPRINT_BOGI_MISMATCH] 청사진 기호 '{sym}'가 지정된 <보기> '{bogi_key}' 진술에 연결되지 않음."
                        )

    # Z_nuisance_past surface material / apparatus overlap check (whitelist + task-curriculum guarded)
    if z_nuisance_past:
        forb_terms = _collect_forbidden_nuisance_terms(z_nuisance_past, task=task)
        hits = [t for t in forb_terms if t in student_text]
        if hits:
            errors.append(
                f"[Z_NUISANCE_PAST_OVERLAP] 기출 표면 소재·장치({hits[:5]})가 새 문항에 중복 사용됨."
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
