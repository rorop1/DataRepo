"""Evolvable 2-component DD-GEPA seed prompts and stage prompt builders.

Component separation (aligned with z_core_nuisance_guide.md):
  1. `z_core_design_prompt`   -> governs Stage 1 (Z_core logic + Z_nuisance blueprint)
  2. `item_realization_prompt` -> governs Stage 2 (KICE exam item & options realization)

All generator prompts are 100% positive-only (no forbidden-topic pink elephants,
no paper citations, no internal dataset IDs). Fixed JSON contracts live in code
rather than evolvable prompt components.
"""

from __future__ import annotations

import json
from typing import Any

from data_loader import BatchTask

SEED_CANDIDATE: dict[str, str] = {
    "z_core_design_prompt": (
        "당신은 2028학년도 수능 통합과학1·2 평가원 수준의 문항 설계위원입니다.\n"
        "주어진 성취기준, 교과서 핵심 명제, 그리고 지정된 [아키타입]을 바탕으로 완성 문항을 쓰기 전에 "
        "핵심 추론 논리(Z_core), 기출 대비 차분 도약(Z_new), 표면 형식 계획(Z_nuisance)을 직교 분리하여 청사진을 설계하세요.\n\n"
        "[Z_core 핵심 출제 논리 설계 원칙]\n"
        "- 성취기준 하위 원자 개념별로 2~3개의 독립된 Z_core 슬롯을 구성하세요. "
        "각 슬롯은 제거 시 문항의 정답 결정 경로나 핵심 <보기> 진술이 성립 불가능해지는 필수 추론 장치여야 합니다.\n"
        "- 대상·특징·조건을 순서 없이 배치하고 핵심 셀이나 수치를 '?' 또는 미지 기호(㉠~㉣, ⓐ~ⓓ)로 비워, "
        "2개 이상의 단서를 교차 추론해야만 각 대상을 유일하게 특정할 수 있는 다단계 역추론 경로(reasoning_path)를 설계하세요.\n"
        "- 각 슬롯마다 수험생이 실제로 범하는 과학 오개념(단위 미변환, 인과 역전, 개념 혼동, 조건 누락 등)을 겨냥한 "
        "매력적 함정 논리(trap_logic)를 명시하세요.\n"
        "- 도입하는 모든 미지 기호(㉠~㉣, ⓐ~ⓓ)는 unknown_symbols_plan에 등록하고, "
        "어느 <보기>(ㄱ/ㄴ/ㄷ)에서 직접 검증되는지 1:1로 연결하세요.\n"
        "- [허용 출제 범위 및 정량 상한] 안의 통합과학 개념과 단순 비율·배수·정성 추론만 사용하고, "
        "모든 수치 관계(비율, 합계, 정수 개체수 등)를 numerical_verification에서 미리 검산해 유일 결정성을 확정하세요.\n\n"
        "[Z_new 차분 도약 원칙]\n"
        "- 기출 앵커의 표면 소재를 그대로 베끼지 말고, sub1_fusion / clue_inversion / constraint_addition / boundary_shift 중 "
        "1~2개의 명시적 변형 축(z_new_slots)을 설계해 <보기>와 1:1로 연결하세요.\n\n"
        "[Z_nuisance 표면 포장 분리 원칙]\n"
        "- 소재 맥락(context_framing), 시각·표 배치(presentation_format), 평가원 시험지 문체(style_and_tone)는 "
        "기출 표면 어휘와 겹치지 않게 독립 설계하세요.\n"
        "- 시각 자료가 필요한 아키타입은 정답 해석을 생략하고 관찰 가능한 구조·원시 수치만 건조하게 제시하는 [도식 묘사] 계획을 세우세요."
    ),
    "item_realization_prompt": (
        "당신은 2028학년도 수능 통합과학1·2 평가원 시험지 집필위원입니다.\n"
        "Stage 1에서 확정된 Z_core/Z_new/Z_nuisance 청사진을 충실히 구현하여, 평가원 시험지 문체의 완성 문항(발문, 자료, <보기> ㄱ/ㄴ/ㄷ, 검산 해설, 5지선다 ①~⑤)을 작성하세요.\n\n"
        "[자료 및 시험지 문체 구현 규칙]\n"
        "- 본문·자료·<보기>·선지는 마크다운 강조나 제목 기호 없이 순수 평문, 대괄호 제목('[실험 과정]' 등), Markdown 표('| ... |'), 그리고 필요 시 [도식 묘사] 블록만으로 완결되게 작성하세요.\n"
        "- 청사진의 Z_core 마스킹('?', ㉠~㉣, ⓐ~ⓓ)과 Z_new 차분 도약, 교차 추론 단서를 자료에 빠짐없이 구현하여, "
        "주어진 단서를 결합해 해석·역추론해야 대상을 특정할 수 있는 평가원 수준의 자료로 구성하세요.\n"
        "- 시각 자료는 Low의 경우 구성 요소와 연결 위치만, Medium의 경우 축 이름·단위와 핵심 구간 원시 수치 표만 [도식 묘사]에 건조하게 서술하고, 발문에서도 해당 자료나 [도식 묘사]를 직접 지칭하세요.\n"
        "- 자료의 단서 조건은 '(단, ...)' 형식으로 깔끔하게 정리하고, 지정된 배점(points)을 정확히 맞추세요.\n\n"
        "[<보기>·검산 해설·5지선다 작성 규칙]\n"
        "- <보기> ㄱ, ㄴ, ㄷ 중 최소 2개 진술은 자료의 표·[도식 묘사]·조건을 직접 해석하거나 2단계 이상 추론해야 판별할 수 있도록 작성하며, 최소 1개 이상은 참인 진술로 구성하세요.\n"
        "- 자료에 등장시킨 모든 미지 기호(㉠~㉣, ⓐ~ⓓ)는 반드시 <보기> ㄱ, ㄴ, ㄷ에서 직접 참조·검증되게 연결하세요.\n"
        "- 거짓 진술은 청사진의 trap_logic을 살려 그럴듯한 매력적 오답으로 작성하세요.\n"
        "- 먼저 explanation에서 ㄱ, ㄴ, ㄷ 각각의 정오 근거와 수치 검산을 완결한 뒤, 그 검산 결과에 맞춰 statement_truth, 서로 다른 조합의 ①~⑤ 선지, 그리고 일치하는 answer를 확정하세요."
    ),
}

# Separate evolvable Judge rules (<= 1,000 chars); NEVER mixed into generator candidate
DEFAULT_GOLDEN_RULES_PROMPT: str = (
    "1. 모든 정답 결정은 제시된 자료·단서·허용 정량 범위만으로 유일하게 도출되어야 하며, 단서 누락이나 복수 정답 여지가 있으면 즉시 탈락한다.\n"
    "2. <보기> ㄱ, ㄴ, ㄷ 중 최소 2개는 자료의 수치·조건·[도식 묘사]를 2단계 이상 교차 추론해야 판별 가능해야 하며, 단순 암기형 진술만 나열하면 감점한다.\n"
    "3. 자료에 도입된 미지 기호나 결측 조건이 <보기> 풀이에 쓰이지 않거나, 단일 단서만으로 전체가 풀리는 Master-Key 구조는 허용하지 않는다.\n"
    "4. 기출의 표면 소재·표 제목·장치 명칭을 그대로 재사용한 단순 패러프레이징보다, 새로운 변형 축(Z_new)이 <보기> 추론에 실질적으로 기여하는 문항을 높게 평가한다.\n"
    "5. 거짓 진술은 수험생의 전형적 오개념을 겨냥한 매력적 오답이어야 하며, 단과 심화 공식이나 교육과정 이탈 개념을 요구하면 즉시 탈락한다."
)

_STAGE1_JSON_CONTRACT = (
    "[Stage 1 출력 형식 — 아래 JSON 객체 하나만 순수 출력]\n"
    "{\n"
    '  "z_core_slots": [\n'
    '    {\n'
    '      "concept_id": "성취기준코드.a",\n'
    '      "core_proposition": "평가할 핵심 명제",\n'
    '      "masking_design": "순서 배제, ? 결측 셀, ㉠~㉣/ⓐ~ⓓ 마스킹 설계",\n'
    '      "reasoning_path": "단서 결합을 통한 2단계 이상 유일 결정 추론 경로",\n'
    '      "trap_logic": "수험생 오개념 겨냥 매력적 오답 함정"\n'
    '    }\n'
    '  ],\n'
    '  "z_nuisance": {\n'
    '    "context_framing": "탐구/실험/실생활 맥락",\n'
    '    "presentation_format": "표/매트릭스/[도식 묘사] 구성 방식",\n'
    '    "style_and_tone": "평가원 문체 및 말미 단서 배치"\n'
    '  },\n'
    '  "unknown_symbols_plan": [\n'
    '    {"symbol": "㉠", "hidden_meaning": "실제 값/개념", "used_in_bogi": "ㄱ"}\n'
    '  ],\n'
    '  "numerical_verification": "모든 수치·비율·유일 결정성 사전 검산 결과"\n'
    "}"
)

_STAGE1_V3_JSON_CONTRACT = (
    "[Stage 1 출력 형식 — 아래 JSON 객체 하나만 순수 출력]\n"
    "{\n"
    '  "z_core_slots": [\n'
    '    {\n'
    '      "concept_id": "성취기준코드.a",\n'
    '      "core_proposition": "평가할 핵심 명제",\n'
    '      "masking_design": "순서 배제, ? 결측 셀, ㉠~㉣/ⓐ~ⓓ 마스킹 설계",\n'
    '      "reasoning_path": "단서 결합을 통한 2단계 이상 유일 결정 추론 경로",\n'
    '      "trap_logic": "수험생 오개념 겨냥 매력적 오답 함정",\n'
    '      "ablation_expectation": "이 슬롯 제거 시 어떤 추론 경로가 붕괴하는지 검증 메모"\n'
    '    }\n'
    '  ],\n'
    '  "z_new_slots": [\n'
    '    {\n'
    '      "mutation_type": "sub1_fusion | clue_inversion | constraint_addition | boundary_shift",\n'
    '      "novel_delta": "기출 대비 새롭게 도입한 추론/조건 도약",\n'
    '      "linked_bogi": "ㄱ",\n'
    '      "ablation_expectation": "이 변형 제거 시 단순 기출 복제로 회귀하는 지점"\n'
    '    }\n'
    '  ],\n'
    '  "z_nuisance": {\n'
    '    "context_framing": "탐구/실험/실생활 맥락(기출 표면 소재 회피)",\n'
    '    "presentation_format": "표/매트릭스/[도식 묘사] 구성 방식",\n'
    '    "style_and_tone": "평가원 문체 및 말미 단서 배치"\n'
    '  },\n'
    '  "unknown_symbols_plan": [\n'
    '    {"symbol": "㉠", "hidden_meaning": "실제 값/개념", "used_in_bogi": "ㄱ"}\n'
    '  ],\n'
    '  "numerical_verification": "모든 수치·비율·유일 결정성 사전 검산 결과"\n'
    "}"
)


def strip_blueprint_for_stage2(blueprint: dict[str, Any]) -> dict[str, Any]:
    """Strip verification-only `ablation_expectation` fields to enforce Stage 2 information bottleneck."""
    cleaned: dict[str, Any] = {}
    for k, v in blueprint.items():
        if k in ("z_core_slots", "z_new_slots") and isinstance(v, list):
            cleaned[k] = [
                {sk: sv for sk, sv in slot.items() if sk != "ablation_expectation"}
                if isinstance(slot, dict)
                else slot
                for slot in v
            ]
        else:
            cleaned[k] = v
    return cleaned


def _stage2_bottleneck_context(task: BatchTask) -> str:
    """Minimal Stage 2 boundary & archetype context: NO textbook explanation, NO past-exam snippets."""
    verbs = ", ".join(task.allowed_verbs[:12])
    return (
        f"[경계 안전 규칙 및 아키타입 조건]\n"
        f"- 허용 행동 동사: {verbs}\n"
        f"- 허용 정량 상한: {task.quant_ceiling}\n"
        f"- 아키타입: `{task.variant_id}` — {task.material_type}\n"
        f"- 아키타입 설계 지침: {task.archetype_guide}\n"
        f"- 시각 자료 텍스트 묘사 복잡도: `{task.visual_complexity}`\n"
        f"- 목표 배점: {task.points}점"
    )


def _stage2_json_contract(points: float | None = None) -> str:
    return (
        "[Stage 2 출력 형식 — 반드시 explanation 검산을 먼저 작성한 뒤 statement_truth와 answer를 확정, JSON 객체 하나만 순수 출력]\n"
        "{\n"
        '  "stem": "평가원 문체 발문 (배점 표기 생략)",\n'
        '  "material_markdown": "순수 평문, Markdown 표, 필요 시 [도식 묘사] 블록으로 구성된 자료 본문 (보기는 statements 필드에만 작성)",\n'
        '  "statements": {"ㄱ": "...", "ㄴ": "...", "ㄷ": "..."},\n'
        '  "explanation": "ㄱ, ㄴ, ㄷ 각각의 정오 근거와 수치 검산 과정을 먼저 명확히 서술한 해설",\n'
        '  "statement_truth": {"ㄱ": true, "ㄴ": false, "ㄷ": false},\n'
        '  "choices": {"①": "<조합1>", "②": "<조합2>", "③": "<조합3>", "④": "<조합4>", "⑤": "<조합5>"},\n'
        '  "answer": "<statement_truth와 일치하는 ①~⑤ 중 하나>",\n'
        '  "targeted_propositions": ["반영한 핵심 명제 요약"],\n'
        '  "points": <목표 배점 숫자>\n'
        "}"
    )


def build_stage1_prompt(
    candidate: dict[str, str],
    task: BatchTask,
    anchor_z_past: list[dict[str, Any]] | None = None,
    lmx_hints: list[str] | None = None,
    use_v3: bool = False,
) -> str:
    """Build Stage 1 prompt: Z_core / Z_new / Z_nuisance Blueprint design."""
    contract = _STAGE1_V3_JSON_CONTRACT if (use_v3 or anchor_z_past is not None) else _STAGE1_JSON_CONTRACT
    extra_blocks: list[str] = []
    if anchor_z_past:
        avoid_terms: list[str] = []
        core_notes: list[str] = []
        for entry in anchor_z_past[:3]:
            zc = entry.get("z_core_past") or {}
            parts: list[str] = []
            if zc.get("reasoning_skeleton"):
                parts.append(f"추론골격: {zc.get('reasoning_skeleton')}")
            if zc.get("masking_pattern"):
                parts.append(f"마스킹: {str(zc.get('masking_pattern'))[:140]}")
            if zc.get("trap_logic"):
                parts.append(f"함정: {str(zc.get('trap_logic'))[:140]}")
            if parts:
                core_notes.append("- " + " | ".join(parts))
            zn = entry.get("z_nuisance_past") or {}
            for key in ("surface_materials", "apparatus_names"):
                avoid_terms.extend(str(x) for x in (zn.get(key) or []) if str(x).strip())
        if core_notes:
            extra_blocks.append("[기출 Z_core_past 추론·마스킹·함정 골격 참고]\n" + "\n".join(core_notes))
        if avoid_terms:
            uniq_avoid = list(dict.fromkeys(avoid_terms))[:15]
            extra_blocks.append("[기출 표면 소재·장치(Z_nuisance_past) 회피 목록]\n- " + ", ".join(uniq_avoid))
    if lmx_hints:
        extra_blocks.append("[희소 니치 탐색 힌트(LMX-guided)]\n" + "\n".join(f"- {h}" for h in lmx_hints[:3]))

    # Omit redundant raw KICE snippets ONLY when anchor_z_past has real coverage (preserves to_audit_context untouched)
    expected_anchors = (task.metadata or {}).get("anchors") or []
    has_anchor_coverage = bool(anchor_z_past) and (
        len(anchor_z_past) >= min(2, len(expected_anchors)) if expected_anchors else True
    )
    base_context = task.to_stage2_context() if has_anchor_coverage else task.to_generation_context()

    extra_text = ("\n\n" + "\n\n".join(extra_blocks)) if extra_blocks else ""
    return (
        f"[Stage 1: Z_core / Z_new / Z_nuisance 청사진 설계 지침]\n"
        f"{candidate['z_core_design_prompt']}\n\n"
        f"{contract}\n\n"
        f"---\n{base_context}{extra_text}\n---\n"
        "위 성취기준과 아키타입 조건을 모두 충족하는 Stage 1 청사진 JSON을 지금 작성하세요."
    )


def build_stage2_prompt(
    candidate: dict[str, str],
    task: BatchTask,
    blueprint: dict[str, Any],
) -> str:
    """Build Stage 2 prompt with physical information bottleneck (no explanation, no past snippets, no ablation_expectation)."""
    stripped_bp = strip_blueprint_for_stage2(blueprint)
    bp_json = json.dumps(stripped_bp, ensure_ascii=False, separators=(",", ":"))
    return (
        f"[Stage 2: 문항·보기·선지 구현 지침]\n"
        f"{candidate['item_realization_prompt']}\n\n"
        f"{_stage2_json_contract()}\n\n"
        f"---\n{_stage2_bottleneck_context(task)}\n\n"
        f"[Stage 1 확정 청사진 (Z_core / Z_new / Z_nuisance Blueprint)]\n{bp_json}\n---\n"
        f'위 청사진을 충실히 구현하고 "points": {task.points}로 설정한 완성 문항 JSON을 지금 작성하세요.'
    )
