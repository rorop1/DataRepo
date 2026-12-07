# GEPA Core Golden Rules

1. **실호출 통제:** `agy -p` 실호출은 사용자 명시 승인 없이 금지. 검증은 Mock + `pytest 03_gepa/tests`로 수행.
2. **구조화 JSON 호출:** `schemas.py` 외 `lm(..., json_schema=...)` 직접 호출 금지. 반드시 `call_lm_json(..., expected_keys=...)` + 프롬프트 내 **1줄 JSON 키 힌트** 포함.
3. **글자수 제약 금지:** 생성·판정 프롬프트에 인위적 글자수 상한/압축 지시 추가 금지 (`thinking` 역증가).
4. **병목·무누수:** Stage 2 정보 병목(`ablation_expectation`·해설·과거 스니펫 차단) 및 `SEED_CANDIDATE` Positive-Only(내부 ID/코드 금지) 유지.

## Peripheral Refs (필요 시만 열람)
- LM·프롬프트 최적화 근거: `04_docs_refs/guides/gepa/lm_tips.md`
- 병목·캐시·429·안정성: `04_docs_refs/guides/gepa/arch_notes.md`
- 수동 주변부 점검(참고용): `python 03_gepa/tests/audit_peripheral.py`
