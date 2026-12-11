# SPEC: 기출 예시 기반 2축 매트릭스 HITL 문항 생성 파이프라인 (V2)

## 1. 목적 및 구조

- **핵심 원리:** 2022 개정 통합과학(1·2) 287문항 기출을 **`Block A`(자연 내용 군집) × `CA'`(자료·추론 구조 군집)** 2축 매트릭스로 구조화하고, 좋은 기출 예시의 자료 형태·추론 구조 뼈대에서 새로운 맥락·변인으로 변형·응용 문항을 생성한다.
- **운용 방식:** `Block A`·`CA'` 클러스터링과 Stage A 예시·컨텍스트 패키징은 결정론적 Python CLI로 수행하고, 예시 선택·변형 방향 확정·자료 검증·발문/선지 조율·최종 검수는 **인간-LLM HITL 협업**(문항당 LLM 호출 **5~8회 이내**)으로 진행한다.

---

## 2. 입력 자산 (Read-Only)

| 자산 경로 | 용도 |
|---|---|
| `C:\Data\02_curriculum\standards\standards_enriched.json` | 31개 성취기준 `generation_scope`, `audit_guards`, `core_propositions`, `ring_concepts` |
| `C:\Data\01_datasets\trends\outputs\standard_profiles.json` | 성취기준별 출제 통계, `proposition_coverage`, `untested_angles`, `distractor_mechanisms`, `blueprint_prompt_card` |
| `C:\Data\01_datasets\trends\outputs\cluster_map.json` | 14개 자료·추론 구조 원형 클러스터 (`CA_01` ~ `CA_14`) |
| `C:\Data\01_datasets\vectors\v2\unified_v2_287.db` | 287문항 원문(`raw_text`, `question_json`, `answer_json`) 및 `CA` 소속 정보 |
| `C:\Data\retag_pilot\retagged_287_v23.json` | 287문항 V2.3 확정 성취기준(`primary_ordered`, `secondary`) 및 다중 교과(`discipline`) 마스터 |

---

## 3. 파이프라인 명세

### Step 0. 2축 매트릭스(`Block A × CA'`) 구축
- **행 축 — `Block A` 자연 내용 군집 및 다중 연결 *(완료 — 확정 산출물)*:**
  - **벡터 구성 (`Block A`, 820D):** TF-IDF V3.1(`0.60`, 784D) + `retagged_287_v23.json` 기반 `std`(`0.20`, 31D) + `discipline`(`0.20`, 5D) (`fair_vectors_v2_287.json` / `unified_v2_287.db` `v2_block_a_prime_845d` 반영).
  - **확정 Primary + 다중 연결 마스터 (`K=22`):** `block_a_prime_eval/block_a_final_clusters.json` (`E06_Spec_nn15_k22` + `H3_HITL_4` Primary + 순차 진화 MOO TOPSIS 1위 **`Evo_Gen2_g09`** Secondary 56건 확정, 신규 문항 자동 배정용 22×820D 중심 벡터 `block_a_centroids_k22_h3.json`).
- **열 축 — `Block B·C` 재태깅 및 `CA'` 재구축 *(진행 예정 — 최우선 선행 단계)*:**
  - **원천 감사 및 재태깅:** 287문항 `Block B`(11D, 자료·표상 형태)·`Block C`(14D, 풀이·추론 구조) 원천 오태깅 전수 감사 및 HITL 보정 마스터 구축.
  - **벡터 갱신 및 `CA'` 확정:** 확정 `Block B·C` 마스터로 벡터 DB 제자리 갱신 후 다목적 최적화(MOO) + HITL 검수로 자료·추론 구조 원형 군집(`CA'`) 확정. *(기존 `cluster_map.json` `CA_01~CA_14`는 `CA'` 확정 전 임시 기준선으로 보관)*
- **2축 매트릭스 (`Block A × CA'`):**
  - **행(내용 축):** 확정 `Block A` 22개 자연 내용 군집 (`C00`~`C21`).
  - **열(구조 축):** 재구축 확정 `CA'` (갱신 `Block B+C` 기반 자료·추론 구조 원형).
  - **셀(예시 단위):** 집계 통계는 Primary만 카운트하고, Stage A 기출 조회 시 Primary Medoid·목록과 함께 `[융합·교차 참고]` Secondary 기출을 노출한다.

### Step 1. Stage A — 예시·컨텍스트 패키저 (결정론적 CLI + HITL #1)
- **CLI 입력:** 내용 군집(`--topic <block_a_cluster>`) 또는 성취기준(`--standard <std_id>`), 선택 필터(`--ca <CA_id>`, `--hops <1|2|3>`).
- **이중 출력 (Dual Output):**
  1. **`machine_context.json` (기계용):**
     - `meta`: 대상 내용 군집/성취기준 ID, 스키마 버전
     - `scope_lock`: 해당 성취기준의 `standard_text`, `generation_scope`, `audit_guards`
     - `example_clusters`: 해당 내용 행의 `CA`별 대표 기출(Medoid) 원문·구조 뼈대(`formats`, `primary_pattern`, `target_hops`, `puzzle_tier`) 및 인접 내용 행의 확장 가능 `CA` 후보
     - `profile_guidance`: `standard_profiles.json`의 `proposition_coverage`(출제 공백), `untested_angles`, `blueprint_prompt_card`
     - `hitl_overrides`: 인간 개입(#1) 확정 슬롯 (`base_item_id`, `target_dci`, `target_ca`, `variation_axes`, `radicals`)
  2. **`human_brief.md` (인간 검토·개입용 1페이지 브리프):**
     - `scope_lock` 경계, 해당 내용 행의 `CA` 분포 및 대표 기출 뼈대 요약, 출제 공백 명제, 변형 축 확정 입력란.
- **HITL #1:** 인간이 출발 기출 뼈대(`base_item_id`), 핵심 개념(`target_dci`), 변형 축(`variation_axes`: 맥락·변인·수치·표상 전환)을 확정한다.

### Step 2. Stage B1 — 변형 자료(Stimulus) 단독 생성 (HITL #2)
- 확정된 `machine_context.json`(+ `hitl_overrides`)을 입력으로 받아 **제시자료만 단독 생성**한다.
- 출발 기출의 자료 형태·추론 뼈대를 살리되, 확정된 변형 축(`radicals`)에 맞춰 자족적인 표·그래프·모형·도식·지문·대화 등을 새로 설계한다.
- **HITL #2:** 인간이 자료의 과학적·수학적 일관성(보존 법칙·비례·수치 정합성)과 `scope_lock` 준수 여부를 확인하고 자료를 확정한다.

### Step 3. Stage B2 — 발문·선지 생성 & 자료 역조율
- 확정된 B1 자료와 `standard_profiles.json`의 `distractor_mechanisms`를 참조해 발문과 선지(ㄱ·ㄴ·ㄷ 포함)를 작성한다.
- **핵심 기준:**
  1. **자료 필수성:** 제시자료 해석을 거쳐 목표 홉(2~3홉)으로 정답이 도출되도록 구성한다.
  2. **오답 메커니즘 매핑:** B1 자료와 정답 풀이 경로를 단계별로 분해해 오답지에 구체적 오개념·추론 오류 메커니즘을 1:1 배치한다.
  3. **반복 조율:** 선지 검증 중 자료 조건 보완이 필요하면 B1 자료를 미세 조정한다(총 5~8회 호출 범위 내).

### Step 4. Human Gate — 최종 블라인드 검수
인간 출제자가 완성 문항(자료 + 발문 + 선지 + 해설)을 직접 풀어 아래 4기준으로 승인한다:
1. **변형 완성도:** 출발 기출의 추론 뼈대를 살리면서 새로운 맥락·변인·수치로 독자적 문항을 이루는가?
2. **경계 준수:** `generation_scope` 안에서 출제되었으며 `audit_guards` 기준을 충족하는가?
3. **자료 필수성 & 추론 깊이:** 제시자료 해석이 필수적이며 목표 홉과 탐구 추론이 작동하는가?
4. **오답지 변별력:** 풀이 경로 기반 오답 메커니즘이 작동하며 정답 유일성이 성립하는가?
