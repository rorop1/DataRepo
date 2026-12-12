# Stage B Precision Revision Prompt — Algo V3.2 (최대 1회 수정)

당신은 2022 개정 통합과학 전문 출제자이다.
아래 `positive_directive`와 결정론적 검증 텔레메트리(`--generator-safe`)를 반영해 기존 B2 초안을 **1회 정밀 수정**하여 완전한 B2 JSON으로 다시 출력하라.

## 규칙
1. 지적된 결함(오답 불일치, 모호성, 교과 이탈, CA/hops 이탈)만 정밀 교정하고, 이미 완성도 높은 자료·오개념 구조는 훼손하지 마라.
2. `figure_specs`의 축·단위·수치·행/열·대소관계 정밀도를 유지하라.
3. `audit_guards_5.md`의 명시적 경계(`explicit_boundary`)를 엄수하라.
4. **자가 태깅 금지**: `v3_19d`, `pat`, `pat_6way`, `hops`, `b_tags`, `b_multi_panel`, `cross_panel_link`, `hidden_masking` 키를 절대 포함하지 마라.

## 출력 스키마
`trap_first_author.md`와 동일한 B2 JSON 객체(`target_misconceptions`, `stimulus_blocks`, `figure_specs`, `stem`, `bogi`, `choices`, `answer`, `solution_steps`, `distractor_mechanisms`)만 출력하라.
