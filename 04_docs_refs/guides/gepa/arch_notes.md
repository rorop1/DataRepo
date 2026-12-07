# GEPA Peripheral Guide: Architecture & Safety Notes

> 상시 주입되지 않는 참고 문서입니다. 평가기·캐시·러너 수정 시에만 열람하세요.

1. **물리적 정보 병목 (`prompts.py`, `judges.py`)**
   - Stage 2에는 `explanation`, 과거 기출 원문 스니펫, `ablation_expectation`, `anchor_z_past`를 주입하지 않습니다 (`strip_blueprint_for_stage2`, `_stage2_bottleneck_context`).
   - Rubric Judge(`context_blind=True`)는 Stage 1 설계 규칙(`a_design_rules`)·원문 스니펫을 제외하고 `core_propositions`, `quant_ceiling`, `audit_guards`만 참조합니다 (`to_audit_context`).

2. **429 Fail-Fast (`agy_lm.py`)**
   - `RESOURCE_EXHAUSTED` / `QuotaExhaustedError` 감지 시 재시도 없이 즉시 중단하고 `QuotaAbortController`로 병렬 워커를 정지시킵니다.

3. **Val 디스크 캐시 키 완전성 (`evaluator.py`)**
   - `EvalDiskCache.make_key`는 `cand_hash`, `task_id`, `golden_rules`, `human_golden_text`, `anchor_z_past`, `model_sig`, `use_v3`를 모두 포함해야 하며, JSON/Judge 파싱 실패 결과는 캐싱하지 않습니다.

4. **Windows CLI / 인코딩 안전 (`agy_lm.py`, `trace_logger.py`)**
   - `cp949` 환경 UTF-8 로거(`Na⁺`, `Cl⁻` 등)와 긴 프롬프트 `stdin` 전달(`WinError 206` 방어)을 유지합니다.

5. **보상해킹 주의 (Anti-Gaming)**
   - `golden_rules_prompt`를 생성기 점수(`max(score)`)와 동일 단일 목적함수로 직접 최적화하지 않습니다.
   - 정적 게이트는 하드 불변식만 잠그고, 품질·표현은 MOO/공진화로 조정합니다.
