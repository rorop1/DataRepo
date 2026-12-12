# LLM Multi-Objective Evaluator — Coverage-Tiered Spec (`llm_eval_v1`)

## 역할
백업 원본(`standards_enriched.json`의 해당 단원 발췌)과 압축 결과(`compiled_json`)를 대조해,
수학적 코드 게이트가 잡지 못하는 **언어적·의미적·출제 실전성 결함**을 감사한다.

## 평가 5대 축 (각 1~5점, 4점 미만 항목은 `defects`에 구체 문구 인용 필수)
1. **semantic_fidelity (원본 의미·인과 충실도):**
   - 압축 과정에서 인과·조건·부정문이 뒤집히거나, `concepts`/`cautions` 내 안전 제약이 삭제되지 않았는가?
   - 원본 `safe_A_facts`·`allowed_material_depth`에 있던 핵심 출제 기준·수치 맥락이 치명적으로 누락되지 않았는가?
2. **boundary_integrity (금지 경계 무결성):**
   - `forbidden` 병합 과정에서 고유 심화 과학 용어(예: `전향력`, `점돌연변이`, `용해열`, `생화학`)가 누락되거나 `cautions`와 모순되지 않는가?
3. **linguistic_clarity (언어 완결성 & 메타 제거):**
   - 정규식 파손 비문(`"허용 까지만"`, `"~라는 로"`), 미완결 어미(`"~하는 데"`, `"~소개하며"`), 출판사·교과서 메타 서술(`"교과서가 초과 서술"`, `"본 성취기준"`)이 0건인가?
4. **attention_snr (주의력 SNR & 티어 적합성):**
   - `tier1_core_4to5`가 출제 뼈대로 선명하게 부각되고, `tier3`가 단원 성격(`비권장` vs `선택 예시 사례 풀`)에 맞게 밀도 조절되었는가?
5. **authoring_actionability (출제 실전성):**
   - Stage B 출제 모델이 이 JSON만 보고 2~3홉 추론 문항과 함정을 모호함 없이 설계할 수 있는가?

## 출력 형식 (유효한 JSON 객체만 출력)
```json
{
  "id": "10통과X-XX-XX",
  "scores": {"semantic_fidelity": 5, "boundary_integrity": 5, "linguistic_clarity": 5, "attention_snr": 5, "authoring_actionability": 5},
  "pass": true,
  "defects": ["구체적 결함 위치와 원문 인용 (없으면 빈 배열)"],
  "repair_instructions": ["수정 시 반드시 반영할 구체 지시 (없으면 빈 배열)"]
}
```
판정 기준: 5개 축 모두 4점 이상이고 치명 결함이 없을 때만 `"pass": true`.
