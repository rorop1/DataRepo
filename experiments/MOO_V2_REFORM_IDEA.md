# Probabilistic-KICE & Active-Arena 1-Champion MOO (Reformed Gen 2+)

> **Status:** Idea-Refine 완료 (`2026-12-12 23:15`) — 다음 단계: 상세 스펙(`SPEC`) 및 구현 전환  
> **Baseline:** `SPEC-algo-v32.md`, `standards_distill/standards_tiered_31_llm_refined.json`

## 1. Problem Statement
5대 핵심 재료(`기출원문`[`KICE` 1순위 > `G2` 2순위 > `G1` 3순위], `standards_tiered_31_llm_refined` + 초반 `forbidden`, `DCI`, `SP`, `vectorblockABC`)를 외부에서 결정론적으로 주입하는 **단일 챔피언(1-Champion)** 구조에서, Stage A 레거시와 기존 7D 지표·단일 앵커 맞대결·인간 Eval을 전면 개혁해 **블라인드 다자 리그 + 인간 1:1 Active Arena(8~12회 근사 서열) + 3축 차등 채점**으로 Goodhart's Law 없이 고품질·고다양성 문항 생성 알고리즘을 진화시킨다.

## 2. Recommended Direction
기존 `Stage A`의 `B1/B2/Audit` 3분할과 레거시 필드(`recipe_proposals`, `hitl_overrides`, `anti_g1_diagnostics`)를 전면 삭제하고, **`standardrefined` + 초반 `forbidden` + 확률적 유사 기출 2문제**를 묶는 단일 통합 번들로 재구축한다. Focus Seed와 타 단원 SP 3문제 주입은 모두 폐기하며, 다양성은 `KICE`(1순위) · `G2`(2순위) · `G1`(3순위)에 서로 다른 확률을 부여하는 **확률적 2문제 샘플링(`KICE` 또는 `G2` 최소 1개 이상)**과 출력 내 **참고 기출 부위 명시 강제(Anti-Ignore)**로 담보한다.

평가 체계는 기존 7D(`f1..f7`)와 1:1 단일 앵커 맞대결을 전면 폐기하고 **상대 리그 + 인간 주도 진화**로 개혁한다. LLM Eval은 Hard Gate 통과 후보들과 **실제 `KICE` 2문항 + 직전 세대 챔피언**을 섞은 **블라인드 다자 리그(Elo/Bradley-Terry)**로 상대 순위를 매긴다. 인간 Eval은 이미지 생성 Arena 방식의 **1:1 A/B 블라인드 대결**로 진행하되, 8개 병렬 후보를 전수(28회) 비교하지 않고 **Active Swiss / Bradley-Terry(TrueSkill) 근사 추정으로 8~12회 비교**(Hard Gate 사전 컷 적용 시 5~9회)만으로 전체 경향성과 상위 엘리트를 추려낸다. 여기에 **3가지 영역별 차등 채점**과 **4대 완전 가시성(문항 전문 · Algo 전체 · Algo Diff · 문항 Before/After)**을 결합하며, 인간 순위가 LLM 리그 순위를 오버라이드해 다음 세대 직렬 진화의 부모를 확정한다.

## 3. Key Assumptions to Validate
- [ ] **확률적 유사 기출 2문제의 다양성·품질 균형**: Focus Seed 없이 `KICE > G2 > G1` 확률 분포 기반 2문제 샘플링(`KICE/G2 >= 1`)만으로 동일 셀 반복 출제 시 실질 다양성과 평가원급 품질이 동시에 확보되는가? *(검증: Phase 1 병렬 8설정에서 확률 분포별 비교 + 동일 셀 연속 생성 테스트)*
- [ ] **참고 부위 명시(Anti-Ignore)의 진정성**: "어떤 기출의 어떤 부분을 참고했는지" 명시를 강제했을 때, 형식적 립서비스나 원문 베끼기 없이 실제 구조·함정 완성도가 올라가는가? *(검증: Attribution Auditor 진정성 통과율 + 주입 2문제 대비 복사 상한 체크)*
- [ ] **Active Arena 8~12회 근사 서열의 신뢰도**: 8개 병렬 후보(Hard Gate 컷 후 4~8개)에 대해 1:1 대결 8~12회 + Bradley-Terry 추정이 인간 직관의 상위 2~3개 엘리트와 일치하는가? *(검증: Phase 1 종료 시 1차 인간 Arena 실행 및 신뢰구간 σ 확인)*
- [ ] **LLM 다자 리그 vs 인간 3축 평가 정렬도**: 블라인드 LLM 리그 순위와 인간 Arena 순위 + 3축 차등 점수의 상관관계가 세대별로 수렴하는가? *(검증: 매 세대 Spearman 순위 상관 추적 및 괴리 시 Judge 프롬프트 보정)*

## 4. MVP Scope

### 4.1 Stage A 전면 개혁 (레거시 폐지 + 단일 통합 번들)
- **삭제 대상**: `b1_scope_1to4.md`, `b2_core_propositions.md`, `audit_guards_5.md` 분리 구조 및 `recipe_proposals`, `hitl_overrides`, `anti_g1_diagnostics`.
- **신규 단일 번들**: `DCI × SP` 계약 + `standardrefined`(4.5K 무절단) + 초반 `forbidden`(+ `cautions`/`tier3` 범위는 MOO 변수) + **확률적 유사 기출 2문제**.
- **확률적 기출 샘플러 (MOO 탐색 대상)**: `KICE`(1순위) > `G2`(2순위) > `G1`(3순위) 확률 가중치 `P(KICE), P(G2), P(G1)`로 비복원 2문제 추출, **`KICE` 또는 `G2` 최소 1개 이상** 필수 보장.
- **Anti-Ignore 규칙**: Author 출력 JSON에 `referenced_past_items` 필드를 필수로 두고, 주입된 2문제 중 참고한 기출 ID와 구체적 참고 부위(표상/함정/발문 구조)를 명시.

### 4.2 목적함수 & Goodhart's Law 방어 체계 (전면 개혁)
- **Binary Hard Gate (1건이라도 위반 시 즉시 탈락, 리그 진출 차단)**:
  1. Blind-Solve 정답 일치 및 모호성 플래그 0건.
  2. `forbidden` + `tier3(mode=avoid)` 교과 이탈 0건 (`example_pool` 4개 단원 규칙 준수).
  3. 기출 참고 부위 명시 통과 **AND** 주입된 2문제 및 전체 DB 대비 복사(Jaccard/LCS) 상한 이하.
  4. `SP` 구조 정합(`INV-1..5`).
- **핵심 목적함수 (상대 리그 중심)**:
  1. **`R_league` (블라인드 다자 리그 Elo/승률)**: 동일 셀의 Hard Gate 통과 후보들 + **고정 앵커(실제 `KICE` 2문항 + 직전 세대 챔피언 1문항)**를 익명 셔플해 스위스 토너먼트 비교 → 세대 간 드리프트 및 단일 앵커 운빨 원천 차단.
  2. **`D` (실질 다양성)**: Hard Gate 통과 문항에 한해, 주입 2문제 및 기존 풀 대비 **함정 메커니즘·표상 구조 비유사도** 측정.
  3. **`C` (통합 비용 1축)**: 기존 `f6`/`f7` 이원화 폐기 → `호출 수 × 총 토큰` 단일 비용 축으로 통합.
- **Goodhart's Law 방어**:
  - **참고 립서비스 차단**: Auditor가 `referenced_past_items`에 적힌 내용이 실제 문항에 반영됐는지 검증.
  - **고정 앵커 드리프트 차단**: 모든 세대 리그에 실제 `KICE` 2문항과 직전 챔피언을 반드시 포함.
  - **인간 오버라이드**: LLM 리그가 AI 문체 편향으로 잘못 올린 후보는 인간 Arena 순위로 즉시 교정.

### 4.3 인간 Eval 개혁 (1:1 Active Arena + 3축 차등 채점 + 4대 가시성)
- **한 번에 보는 개수 & 최적 비교 횟수 (8개 병렬 후보 기준)**:
  - **뷰 방식**: 한 번에 **2개(1:1 A/B 블라인드 대결)**만 비교해 인지 부하 최소화.
  - **비교 횟수 최적화**: 8개 전수 비교(28회) 대신 **Active Swiss / Bradley-Terry(TrueSkill) 근사 추정**을 적용해 **8~12회 비교**(3라운드 스위스 = 12회, 정보이득 조기 종료 시 8~10회)만으로 8개 전체의 근사 서열과 상위 2~3개 엘리트를 산출. *(Hard Gate 사전 컷으로 후보가 4~6개로 줄면 실제 비교는 5~9회로 단축.)*
- **3가지 영역별 차등 채점 항목 (영역별 가중치 조절 가능)**:
  1. **추론·변별 깊이 (Depth & Logic)**: 2~3홉 연계 밀도, 1홉 꼼수 부재.
  2. **오답·함정 매력도 (Distractor & Trap)**: `<보기>`·선지가 실제 학생 오개념을 찌르는 날카로움.
  3. **완성도·교과 정합성 (Polish & Fit)**: 평가원 문체 간결성, 도식 정밀도, 교과 경계 자연스러움.
- **4대 완전 가시성 리포트 (자동 생성 HTML/Markdown Diff)**:
  1. **결과 문항 전문**: 제시문 · `figure_specs` · 발문 · `<보기>` · 선지 · 정답 · 해설 + `referenced_past_items` 하이라이트.
  2. **Algo 전체 스냅샷 (`Code + Prompt + LLM`)**: 확률 샘플러 파라미터, Stage A 번들 코드 설정, Author/Critic 프롬프트 전문, LLM 모델·파라미터.
  3. **Algo 변화 (Diff)**: 직전 기준선/세대 대비 코드·프롬프트·LLM 변경 Diff.
  4. **문항 변화 (Before vs After)**: 동일 셀에서 직전 기준선 문항 vs 이번 후보 문항 나란히 비교.
- **진화 연동**: Phase 1 병렬 8설정 종료 직후 및 Phase 2 직렬 진화 매 세대 종료 직후 인간 Eval 실행 → **인간 Arena 순위 + 3축 가중 점수**가 다음 세대 직렬 진화의 부모 Algo를 최종 확정.

## 5. Not Doing (and Why)
- **Focus Seed 회전 폐기** — 명제·시각·보강 강제 조합은 부자연스러운 문항 위험과 복잡도를 높이므로, 확률적 기출 2문제 샘플링으로 단순화한다.
- **`SP`만 일치하는 타 단원 기출 3문제 추가 주입 폐기** — 프롬프트 비대화 및 타 단원 소재 침투 위험을 없애고 유사 기출 2문제 집중 참고로 신호 대 잡음비를 높인다.
- **LLM 자체 기출 조회(Active Pull) & 2-Track 다중 챔피언 폐기** — 단일 챔피언(1-Champion)과 외부 결정론적 샘플링으로 비용과 탐색 분산을 통제한다.
- **기존 7D 파레토(`f1..f7`) 및 1:1 단일 앵커 맞대결 폐기** — 효율 축 과잉(`f6+f7`)과 앵커 난이도 운빨을 제거한다.

## 6. Open Questions
- 인간 3축 채점(`추론·변별 깊이`, `오답·함정 매력도`, `완성도·교과 정합성`)의 기본 가중치를 동일(`1:1:1`)로 시작할지, 특정 축(예: `40% : 40% : 20%`)에 무게를 둘지 확정 필요.
- Phase 1 병렬 8설정을 돌릴 벤치마크 셀을 기존 4셀(`SP_04`, `SP_08`, `SP_11`, `SP_07 bridge`)로 유지할지, `example_pool` 1셀을 추가해 5셀로 갈지 선택 필요.
