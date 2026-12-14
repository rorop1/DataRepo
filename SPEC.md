# SPEC: 기출 벡터 기반 2축 매트릭스 폐루프 HITL 문항 생성 파이프라인 (V3 — Vector-Native)

> **문서 상태:** 역사적 기준선 (V3 2축 매트릭스 `Block A × SP` 설계 기록). 현재 활성 애플리케이션 명세는 [`rank4_studio/SPEC.md`](file:///C:/Data/rank4_studio/SPEC.md)를 참조하며, 구세대 V3.1/V3.2/V4 파이프라인 코드는 `Archive/old_v32/` 및 `Archive/old_v4_heavy/`에 격리 보관되어 있습니다.
> **기준선 버전:** V3 (2026-12-12 개정) — 확정된 `Block A(K=22)` · `SP(K=11)` · `v3_839d` 연속 벡터 공간 및 `vector_toolkit/`을 전 단계에 능동 결합한 폐루프(Closed-Loop) 설계.

---

## 1. 핵심 철학 및 V3 설계 원칙

- **유지하는 본질:** 2022 개정 통합과학(1·2) 287문항 기출의 **`Block A`(내용 행, 22) × `SP`(자료·추론 열, 11)** 구조와 대표 기출 뼈대를 바탕으로, **`Scope Lock` · 자료(B1)와 발문/선지(B2) 분리 · 인간-LLM HITL(문항당 LLM 호출 5~8회 이내)** 원칙을 유지한다.
- **V3 핵심 전환 (정적 서랍장 → Vector-Native 폐루프):**
  1. **이중 도너(Dual-Donor) 벡터 합성:** 밀집 39셀뿐 아니라 **희소 65셀·공백 138셀**까지 `Block A`(내용 도너)와 `SP`(타 단원 KICE 추론·표상 도너)를 분리 결합해 신유형을 생성한다.
  2. **선택형 HITL #1:** 인간이 백지 슬롯을 채우는 대신 Stage A가 벡터·출제 공백 기반으로 제안한 **레시피 카드 2~3안** 중 선택·미세조정한다.
  3. **폐루프 벡터 계측 (Closed-Loop Telemetry):** B1·B2 초안을 `v3_19d`로 자동 태깅·재투영해 목표 `SP` 명중도, `INV-1~5`, 유사도 골디락스 밴드(충실도 vs 신규성)를 정량 검증한다.
  4. **타이밍별 컨텍스트 분할 주입 (Just-in-Time Context Slicing & Generator/Auditor Split):**
     - `02_curriculum/standards/preview/*.md`(31개 총 ~39.5만 자)는 **인간 열람 전용**이며 LLM 프롬프트에 통째로 주입하지 않는다.
     - 대신 Stage A가 `standards_enriched.json`을 원천 Read-Only로 읽어 **의미 무손실 평탄화(교과서 쪽수·`linked_terms`·`aliases`·반복 키 제거, -50% 절감)**한 3종 슬라이스를 미리 생성해 타이밍별로 최소 투입한다:
       - **Stage B1 (자료 설계 — 1회 집중 투입)**: `b1_scope_1to4.md` (대상 1~2개 성취기준의 평탄화 1~4번 전문, 성취기준당 ~7,000자, `[PRIMARY]`/`[SECONDARY]` 역할 명시, 목표 `SP` 표상과 일치하는 `visual_verbs` 상단 정렬)
       - **Stage B2 (발문·선지 — 경량 투입)**: `b2_core_propositions.md` (1번 핵심 명제 + 정량 상한, 약 1,000자 — `ring_concepts`·`semi_verbs` 재주입 생략)
       - **B1 Critic / Human Gate (검수기 전용)**: `audit_guards_5.md` (5번 `audit_guards` 전문, 약 1,500자 — 생성기 미주입으로 부정 프롬프팅 오염 차단)

---

## 2. 확정 입력 자산 (Read-Only)

| 자산 경로 | 용도 |
|---|---|
| `03_vectors/unified_v4_287.db` · `fair_vectors_v3_287.json` | 287문항 원문(`question_json`, `answer_json`)·`standards_enriched` 및 블록 벡터 DB (`820D A + 8D B' + 11D C'` 런타임 결합) |
| `block_a_prime_eval/block_a_final_clusters.json` · `block_a_centroids_k22_h3.json` | 확정 `Block A` 22개 내용 행(`DCI_00~DCI_21`) + Secondary 다중 연결 56건 + 중심 벡터 |
| `sp_eval/sp_final_clusters.json` · `sp_centroids.json` | 확정 `SP` 11개 열(`SP_01~SP_11`, `E_G4_15_sphe_K11`, 6대 추론 순도 100%, 재투영 287/287) + `secondary_hint` |
| `sp_eval/dci_x_sp_matrix.json` | `22 × 11 = 242셀` 교차 매트릭스 (밀집 39 · 희소 65 · 공백 138 · 인접 `SP` 폴백) |
| `vector_toolkit/vector_recipes.json` · `abc_query.py` | 검증 프리셋(`balanced`, `concept`, `structure`, `default`, `block_a_axis`, `sp_axis`, `same_std_variant`, `cross_unit_structure`, `solving_only`, `stimulus_only`) 및 19D 투영 엔진 |
| `02_curriculum/standards/standards_enriched.json` | 31개 성취기준 `generation_scope`(생성기용) / `audit_guards`(검수기용) / `core_indicators` |
| `02_curriculum/standards/preview/*.md` | **인간 참고 전용** 상세 루브릭 프리뷰 (프롬프트 일괄 주입 금지) |

---

## 3. 파이프라인 명세 (V3)

### Step 0. 2축 매트릭스 및 벡터 공간 (확정 완료)
- **행 축 (`Block A`, `K=22`):** 820D(`TF-IDF 0.60 + std 0.20 + discipline 0.20`), Primary 287문항 + Secondary 56건.
- **열 축 (`SP`, `K=11`):** `v3_19d`(`w_b=0.235`, `w_c=0.765`, `w_pat=1.393`, `w_hops=0.775`, 보조 3축 `0.062/0.023/0.017`), `INV-1~5` 위반 0/287.
- **통계 vs 조회 분리:** 셀 밀도 집계는 Primary만 카운트하되, Stage A 조회 시 `Block A` Secondary(`[융합·교차 참고]`)와 규칙 기반 `[복합 표상 참고]`를 보조 노출한다.

### Step 1. Stage A — Vector-Native 타깃 합성 및 레시피 패키저 (결정론적 CLI + HITL #1)
- **3가지 타깃 모드 (`--mode`):**
  1. `refine` (**밀집 셀 정교화**): 지정 셀(`--topic`/`--standard` + `--ca`)의 KICE 앵커·Medoid와 `default(40:30:30)` 최근접 변형군을 패키징.
  2. `cross` (**공백/희소 셀 이중 도너 교배**): 공백·희소 셀 지정 시 **Content Donor**(해당 `Block A` 행의 `generation_scope` + 핵심 기출 1~2건)와 **Structure Donor**(타 단원에서 `sp_axis` 중심에 가장 가까운 KICE `SP` 앵커 2~3건)를 자동 분리 추출해 결합.
  3. `bridge` (**융합·경계 타깃**): `Block A` Secondary 브리지 또는 `SP` `secondary_hint.margin < 0.03`인 복합 표상 경계를 겨냥한 고난도 융합 패키지 생성.
- **Anti-G1-Bias (출처 계층 보정 — Step A-2 필수 규칙):**
  287문항 중 고1 모의고사(`g1`) 비중이 52.3%(150건)로 과반이므로, 단순 기하 Medoid·유사도 편향을 차단하기 위해 아래 4규칙을 강제한다:
  1. **Anchor Override (`KICE → G2 → G1`)**: 셀 내 `KICE`나 `G2`가 존재하면 기하 Medoid가 `G1`이더라도 `KICE` 중 중심 최근접 → `G2` 중 중심 최근접 순으로 1순위 출발 뼈대(`base_item_id`)를 승격한다.
  2. **Tiered Donor Reranking**: `default` / `sp_axis` 코사인 유사도 후보에 출처 계층 가중치(`kice=1.20`, `g2=1.08`, `g1=0.95`)를 곱해 도너 순위를 재정렬한다.
  3. **가중 유효 밀도 (`Weighted Density`)**: 레시피 추천 순위는 단순 문항 수 대신 `3×KICE + 2×G2 + 1×G1`으로 계산해 `g1` 단순 개념 열(`SP_02/05/06/09`)의 과대 추천을 차단한다.
  4. **`g1` 단독 셀 자동 `cross` 우회**: 셀에 `g1`만 있거나 `SP_09`처럼 `KICE=0`인 열이 걸리면 타 단원 `KICE`/`G2` Structure Donor를 결합하는 `cross` 레시피를 자동 제안한다.
- **타이밍·역할 분리 출력 (3종 패키지):**
  1. **`generator_context.json` (Stage B1/B2 생성기 전용):** 선택된 도너 기출 1~3건의 원문·`v3_19d` 뼈대, `recipe_proposals`, `hitl_overrides` 슬롯 (`audit_guards` 제외).
  2. **`auditor_context.json` (Critic / Human Gate 전용):** 목표 `SP` 중심 벡터, 최근접 기존 기출 Top-5 거리 기준선(골디락스 밴드 검증용), `audit_guards_5.md` 슬라이스 경로 (`stage_b/verify_draft.py` 입력).
  3. **`context_slices/` (타이밍별 성취기준 슬라이스):** `b1_scope_1to4.md`(B1 전용 1~4번 평탄화 전문), `b2_core_propositions.md`(B2 전용 핵심 명제·정량상한), `audit_guards_5.md`(Critic/Gate 전용 5번 경계).
  4. **`human_brief.md` (1페이지 선택형 브리프):** 셀 현황 + Anti-G1 진단 + **자동 추천 레시피 카드 2~3안**(밀집 변형 / 공백 교배 / 경계 융합)을 제시해 인간이 빠르게 선택·수정.
- **HITL #1:** 인간이 제안된 레시피 중 1안을 선택하고 `target_dci`·`variation_axes`(맥락·변인·수치·표상)·`radicals`를 최종 확정한다.

### Step 2. Stage B1 — 변형 자료(Stimulus) 단독 생성 + 폐루프 사전 검수 (HITL #2)
- **생성 (Generator):** `generator_context.json` + 확정된 `hitl_overrides`만 입력해 **제시자료(표·그래프·모형·도식·지문·대화)만 단독 생성**한다.
- **폐루프 사전 검수 (Auto Telemetry + Critic):**
  1. 생성된 자료의 예상 `v3_19d` 태그를 추출해 `INV-1~5` 위반 여부를 검사하고, `E_G4_15_sphe_K11` 공간에 재투영해 **목표 `SP` 명중 여부 및 `secondary_hint.margin`**을 확인한다.
  2. `auditor_context.json`의 `audit_guards`와 `quant_ceiling` 기준으로 심화 초과·수치 모순·단독 교과서 요소 누락을 사전 점검한다.
- **HITL #2:** 인간이 사전 검수 텔레메트리와 함께 자료의 과학적·수학적 일관성을 확인·확정한다.

### Step 3. Stage B2 — 발문·선지 생성 & 골디락스 유사도 검증
- 확정된 B1 자료와 `b2_core_propositions.md`(핵심 명제·정량 상한)를 참조해 발문·선지(ㄱ·ㄴ·ㄷ 포함)·해설을 작성한다.
- **핵심 기준 & 정량 텔레메트리:**
  1. **구조 충실도 (`sp_axis`):** 목표 `SP` 중심 또는 Structure Donor 대비 코사인 유사도 **`>= 0.85`** 유지 (목표 추론 홉·표상 뼈대 이탈 방지).
  2. **신규성 골디락스 밴드 (`default 40:30:30`):** 기존 287기출(+ `generated_pool`) 중 최근접 문항과의 유사도가 **`0.50 ~ 0.82`** 범위에 안착하도록 점검(`> 0.88` 과유사/복사 경고, `< 0.35` 단원·유형 이탈 경고).
  3. **오답 메커니즘 1:1 매핑 및 역조율:** 풀이 경로 단계별 오개념을 오답지에 배치하며, 선지 검증 중 조건 보완이 필요하면 B1 자료를 역조율한다(전체 5~8회 호출 범위 내).

### Step 4. Human Gate & Closed Ecosystem (`generated_pool/`)
- 인간 출제자가 완성 문항과 **벡터 텔레메트리 카드**(목표 셀 안착 좌표 · 최근접 기출 Top-3 거리 · `INV-1~5` 및 `audit_guards` 통과 결과)를 보고 아래 4기준으로 블라인드 승인한다:
  1. **변형 완성도:** 출발 뼈대(또는 Dual-Donor 구조)를 살리면서 새 맥락·변인·수치로 독자적 문항을 이루는가?
  2. **경계 준수:** `generation_scope` 안에서 출제되었으며 `audit_guards` 위반이 없는가?
  3. **자료 필수성 & 추론 깊이:** 제시자료 해석이 필수적이며 목표 홉과 탐구 추론이 작동하는가?
  4. **오답지 변별력:** 풀이 경로 기반 오답 메커니즘이 작동하며 정답 유일성이 성립하는가?
- **승인 후 환류:** 통과된 신규 문항은 `v3_839d` 벡터로 변환해 `generated_pool/`에 누적하며, 후속 Stage A/B2 실행 시 중복 회피 비교 풀에 자동 포함한다.
