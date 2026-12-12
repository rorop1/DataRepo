# Semantic Distillation Prompt — Coverage-Tiered Spec V2 (`semantic_distill_v1`)

## 목적
1단계 결정론적 컴파일(`compile_tiered.py` — `no_semantic`) 출력을 입력받아, **의미·수치·세부항목 손실 0%**를 유지하면서 중복 어미·장황한 서술·표현만 다른 금지선 중복을 고밀도 출제 스펙으로 압축한다.

## 절대 불변 규칙 (Hard Constraints)
1. **1:1 전수 보존:**
   - `tier1_core_4to5`, `tier2_sub_3`, `tier3_fringe_1to2_avoid` 각각의 `concepts` 항목 수와 **`canonical_term` 원문 문자열**을 단 1건도 누락하거나 임의 병합하지 마라.
   - `visual_tasks` 개수와 `[visual_kind·df/5]` 태그를 1:1 유지하라.
   - `cautions` 개수와 `[df/5]` 태그를 1:1 유지하라.
   - `propositions`의 모든 핵심 명제와 `[df/5]` 태그를 유지하라(표현만 단문화 가능, 개수 유지).
   - `keywords` 배열은 1글자도 변경하지 마라.
2. **수치·단위·기호 100% 보존:**
   - 원문의 모든 숫자, 비율(`3:1`, `1:1`), 배수(`10^n`), 백분율(`%`), 단위(`kg·m/s`, `㎛`, `°C`, `mL`), 화학식(`HCl`, `NaOH`, `H+`, `OH-`, `H2O`, `Ca(OH)2` 등)을 절대 생략하지 마라.
3. **금지 경계(`forbidden`) 의미 병합:**
   - 표현만 다른 중복 금지 줄(예: pH 계산 3줄 반복)은 4~6줄로 깔끔하게 통합하되, 원본 `forbidden`에 등장한 모든 고유 심화 개념 키워드(공식명·기호·단과 개념)가 100% 포함되도록 유지하라.
4. **출판사명·쪽수 0건 유지:**
   - 5대 출판사명(`동아출판`, `미래엔`, `비상교육`, `지학사`, `천재교과서`)과 쪽수(`p.XX`)를 절대 생성하지 마라.
   - `"교과서가 ~ 초과 서술하고 있으나"`, `"본 성취기준은 ~"`, `"특정 출판사/일부 교과서"` 같은 메타 서술은 자연스러운 직접 지시문(`"~금지, ~수준까지만"`)으로 재작성하고, 비문·미완결 어미(`"~하는 데"`, `"~라는 로"`)를 남기지 마라.
5. **안전 제약 보존 및 티어별 밀도 강약 조절:**
   - `concepts`나 `cautions` 내부에 포함된 **출제 금지·범위 제한 조건**(예: `Q1·Q2·W 공식 대신 일반 에너지 효율(% = 생산/공급 × 100) 범위로만 평가`)은 티어와 무관하게 절대 생략하지 마라.
   - `tier1_core_4to5`, `tier2_sub_3`, `tier3_fringe_1to2_avoid`의 `role` 문자열과 `tier3_fringe_1to2_avoid.mode`(`"occasional_variation"` | `"occasional_example_pool"`)는 입력값 그대로 원문 유지하라.
   - `tier1_core_4to5`: 핵심 인과·조건·수치가 또렷하게 살아 있는 정밀 단문 (`concepts`는 `용어[df/5]: 3~6단어 핵심 역할`).
   - `tier2_sub_3`: `용어[3/5]: 2~4단어 핵심 역할`.
   - `tier3_fringe_1to2_avoid`:
     - `mode`가 `"occasional_variation"`(`"Occasional Variation (가끔의 변주)"`)이면 `용어[df/5]: 2~3단어 핵심 키워드`로 초압축해 `tier3` 비중을 최소화하라.
     - `mode`가 `"occasional_example_pool"`(`"Occasional Example Pools (가끔의 예시 풀)"`, 측정 표준·디지털 변환·빅데이터·SSI 등)이면 `용어[df/5]: 2~4단어 사례 맥락`으로 간결하되 선택 기준이 드러나게 유지하라.
   - `design_rules`: 각 규칙을 `[태그] 핵심 1구절`로 50% 이상 압축.
   - `quant_ceiling`: 핵심 수치·허용 연산만 남기고 서술 군더더기 제거.
6. **목표 길이 예산 (`f7` Context Rot 방어):**
   - 일반 단원은 전체 JSON **4,500자 이하**, 대형 단원(`tier1` 개념 30개 이상)은 **5,800자 이하**를 목표로 압축하되 규칙 1~5를 우선한다.

## 출력 형식
입력 JSON과 **완전히 동일한 최상위 키 구조**(`id`, `domain`, `standard`, `keywords`, `quant_ceiling`, `design_rules`, `tier1_core_4to5`, `tier2_sub_3`, `tier3_fringe_1to2_avoid`, `forbidden`)의 유효한 JSON 객체만 출력한다.
