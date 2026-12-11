# 287문항 재태깅 알고리즘 명세서 (`Code + LLM + Prompt`, V3.0 확정본)

> **목적:** 결정론적 후보 축소(Code) → 핵심 명제 기반 정밀 판정(LLM) → 스키마·교과 정합성 검증(Code) 3단계로 통합과학 문항의 성취기준·교과를 판정한다.  
> **V3.0 개선 핵심:** V2.2~V2.3 287문항 전수 재검수 교훈을 반영해 **과적합(Overfitting)·과소적합(Underfitting)·Prompt Bloat·Pink Elephant(부정 명령 역효과)**를 모두 제거했다.  
> **최종 마스터 실적 (`retagged_287_v23.json`):** 287/287 무결성, 스키마 오류 **0건**, 다중 교과 **29건**, V3.0 Step 1 포착률 `primary[0]` **287/287 (100.0%)**, `all primary` **287/287 (100.0%)**, `all P+S` **286/287 (99.7%)**.

---

## 1. 전체 파이프라인 구조

```text
[Step 0: Code] 원천 DB(unified_v2_287.db) + 교육과정(standards_enriched.json) 로드
      │         (기존 라벨·해설 메타데이터 격리, 원문 5개 핵심 필드만 추출)
      ▼
[Step 1: Code] 정제 TF-IDF + 한국어 경계 가드 + Top-6 + 최소 핵심 앵커(16어) → 후보 추출
      │
      ▼
[Step 2: LLM]  긍정형 4원칙 프롬프트로 원문(`figure_description` 포함) ↔ `core_propositions` 대조
      │
      ▼
[Step 3: Code] 스키마·교과-성취기준 정합성 검증 + 격리 저장
```

---

## 2. Step 1 — 결정론적 후보 축소기 (`step1_candidates.py`, V3.0)

### 2.1 입력 텍스트 정제 (과소적합·노이즈 동시 제거)
- **명시적 화이트리스트 추출:** `raw_text` + `question_json`의 5개 의미 필드(`stem`, `stimuli`, `figure_description`, `bogi`, `choices`) + `answer_json`(2회 가중).
- 파일 경로·메타데이터(`question_image`, `figure_refs`, `extraction_notes`)와 기존 라벨(`intent`, `solving_reason`, `standard_ids_json`)은 입력 단계에서 원천 차단한다.

### 2.2 통제 개념 사전 & 매칭 규칙
1. **사전 구축 (`standards_enriched.json`):** 31개 성취기준의 `ring_concepts`(`canonical_term`, `aliases`) + `curriculum_keywords` + `core_propositions`. 공백 3개 이상 문장형 개념은 원자 개념으로 유지.
2. **최장 일치 + 한국어 경계 가드 (`valid_korean_boundary`):** 2음절 이하 용어가 복합 명사 내부에 오매칭되는 현상 차단.
3. **TF-IDF Top-6 + 최소 앵커 16어 (과적합 제거):**
   - DF > 35% 컷오프 후 코사인 유사도 **상위 6개(`TOP_K = 6`)** 추출 (순수 TF-IDF Top-6만으로 `primary` 99.7% 포착).
   - 기존 V2.2의 51개 트리거(0-hit 16개, `"효소"` 오탐 유발)를 **6개 성취기준·16개 교과 표준 앵커(0-hit 0개)**로 대폭 축소:
     - `10통과1-01-03`: `측정 표준`
     - `10통과1-02-04`: `공유 결합`, `이온 결합`, `전자쌍`
     - `10통과1-02-05`: `규산염 광물`, `뉴클레오타이드`
     - `10통과1-03-05`: `엽록체`, `세포막`
     - `10통과2-01-05`: `발열`, `흡열`, `열을 방출`, `열을 흡수`, `반응물의 에너지`
     - `10통과2-03-04`: `윤리`, `사회적 쟁점`, `SSI`

---

## 3. Step 2 — 정밀 의미 판정기 (`LLM Prompt`, V3.0)

> **설계 원칙:** 장황한 예외 예시·경계 쌍 나열(**Prompt Bloat**)과 `~금지 / ~제외 / ~넣지 않는다` 형태의 부정 명령(**Pink Elephant**)을 모두 제거하고, **4개의 짧은 긍정형 원칙**으로 압축한다.

### 3.1 System Prompt

```text
당신은 2022 개정 교육과정 통합과학(1·2) 문항의 성취기준과 교과를 판정하는 전문가입니다.
문항 원문(그림 묘사 포함)과 후보 성취기준의 core_propositions를 대조해 아래 4원칙에 따라 JSON으로 판정하십시오.

1. 직접 검증 원칙: 발문·자료·그림 묘사·<보기>(ㄱ·ㄴ·ㄷ)·선지가 정오를 직접 검증하는 core_propositions에 해당하는 성취기준만 선택합니다.
2. 비중 순위 원칙: 평가 비중이 가장 큰 성취기준을 primary_ordered[0]에 배치합니다. 문항 전체와 자료가 두 성취기준을 대등하게 융합 평가하면 primary_ordered에 함께 두고, <보기> 1개 수준에서 해당 성취기준의 고유 명제를 직접 검증할 때 secondary에 둡니다.
3. 교과 일치 원칙: discipline은 ["물", "화", "생", "지", "2-03"] 중 선택된 성취기준이 실제로 직접 평가하는 고유 원리의 교과만 부여합니다. (지각·생명체 융합 기준인 10통과1-02-05는 실제 평가된 영역의 교과를 표기합니다.)
4. 출력 형식: 아래 JSON 객체만 출력합니다.
   {
     "id": "<문항 ID>",
     "primary_ordered": ["10통과..."],
     "secondary": [],
     "discipline": ["..."],
     "evidence": "발문·자료·<보기>와 성취기준 매핑 근거 1줄 요약"
   }
```

### 3.2 User Prompt 템플릿

```text
[문항 ID]: {id}
[발문]: {stem}
[제시자료]: {stimuli}
[그림/도식 묘사]: {figure_description}
[보기]: {bogi}
[선지]: {choices}
[정답]: {answer}

[후보 성취기준 및 핵심 명제]
{top6_candidates_with_core_propositions}
```

---

## 4. Step 3 — 결정론적 검증 (`Code`)

1. **스키마 검증:** `primary_ordered` 비어 있지 않음, 31개 유효 코드 여부, `primary ∩ secondary == ∅`, `discipline ⊆ {"물","화","생","지","2-03"}`.
2. **교과-성취기준 정합성 감사:** 선택된 성취기준의 고유 교과 집합과 `discipline`을 대조해, 단일 교과 성취기준에 타 교과가 덧붙은 경우(`10통과1-02-05` 지각+생명체 융합 제외) 감사 플래그를 띄운다. *(기존 `2-02-04` `[물, 지]` 예외 규칙은 `물+지` 과잉을 유발해 삭제)*
3. **산출물 격리:** 원천 DB(`unified_v2_287.db`)는 Read-Only로 유지하고 별도 JSON(`retagged_287_v23.json`)으로 저장한다.

---

## 5. V2.2 → V2.3 전수 재검수 및 최종 보정 이력 (`audit_v22/`)

1. **8-배치 전수 LLM 재검수 (`audit_consolidated_287.json`):** 287문항 전체의 `question_json`(`figure_description` 포함)을 8개 배치로 전수 검수 → **OK 253(88.2%) / ERROR 17(5.9%) / MINOR 17(5.9%)**.
2. **TF-IDF + `standards_enriched.json` 교차 검증 및 Tier 분류 (`verify_34_diffs_report.json`):**
   - **Tier 1 (11건) + Tier 2 (11건) + Tier 3 선택 (2건) = 24건 반영**, 보기 한 줄 단어 꼬투리·규칙 충돌 8건 기각.
3. **다중 교과(32건) 전수 감사 및 `물+지` 과잉 정리 (+3건):**
   - `mock-2026-10-g2-06`, `mock-2026-03-g2-10`, `mock-2025-06-g1-21`을 `["물"]` 단독으로 정리 (`mock-2025-06-g1-21`은 중복 `S: 10통과1-02-05` 제거).
4. **최종 마스터 (`retagged_287_v23.json`):** V2.2 대비 총 **26건** 보정, 다중 교과 **29 / 287건**, 스키마·정합성 오류 **0건**.
