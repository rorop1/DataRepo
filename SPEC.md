# SPEC: Track 1-1 × Route A HITL 문항 생성 파이프라인 (V1)

## 1. 목적 및 범위

### V1 목표
- **대상 트랙:** **Track 1-1 (비시각 문항)** — 텍스트·표·대화 중심 클러스터(`CA_06`, `CA_11`, `CA_13`, `CA_14` 순수 표 버전).
- **출제 경로:** **Route A (P2/P4)** — `Scope Lock → (개념×탐구+오개념) 선고정 → B1(자료 단독 생성) → B2(발문·선지 분리 생성 및 자료 역조정)`.
- **운용 방식:** Stage A 재료 준비만 결정론적 Python CLI로 자동화하고, 설계 확정·자료 확인·발문/선지 조율·최종 검수는 **인간-LLM HITL 협업**(문항당 총 LLM 호출 **5~8회 이내**)으로 수행한다.

### Out of Scope (V1 제외)
- 배치 무인 자동화 루프
- 자동 Hard Gate 구현 (인간이 Gate 수행)
- Route B (자료·현상 선고정 역설계) 및 Route C (단일 개념 저난도)
- Track 1-2 (시각 자료·SVG·도식 생성)
- `standards_enriched.json`의 `ring_concepts` / `core_indicators` 사전 정제

---

## 2. 입력 자산 (Read-Only)

| 자산 경로 | 용도 |
|---|---|
| `C:\Data\02_curriculum\standards\standards_enriched.json` | 성취기준별 `generation_scope`, `audit_guards`, `core_indicators`, `ring_concepts` |
| `C:\Data\01_datasets\trends\outputs\standard_profiles.json` | 성취기준별 통계, `untested_gap`, `blueprint_prompt_card`, 오답 메커니즘 |
| `C:\Data\01_datasets\trends\outputs\cluster_map.json` | Track 1-1 클러스터(`CA_06`, `CA_11`, `CA_13`, `CA_14`) 원형 정의 및 홉/은닉 규격 |
| `C:\Data\01_datasets\vectors\v2\unified_v2_287.db` | `build_fair_vectors_and_db_v2.py`의 `search_by_spec` / `search_knn` 기반 참고 기출 2~3문항 추출 |

---

## 3. 파이프라인 명세

### Step 0. Scope Lock (범위 울타리 잠금)
모든 문항 생성 시작 전, 목표 성취기준의 허용 범위(`generation_scope`)와 금지 경계(`audit_guards`: 금지 개념·공식·용어)를 최우선 제약으로 고정한다.

### Step 1. Stage A — 컨텍스트 패키저 (결정론적 CLI + HITL #1)
기계용 입력과 인간 검토용 문서를 **분리 생성**한다.

- **CLI 입력:**
  - `--standard <std_id>` (필수, 예: `10통과2-01-04`)
  - `--cluster <CA_06|CA_11|CA_13|CA_14>` (필수)
  - `--hops <1|2|3>` / `--top-k <2|3>` (선택)
- **이중 출력 (Dual Output):**
  1. **`machine_context.json` (기계용):**
     - `scope_lock`: `standard_id`, `standard_text`, `generation_scope`, `audit_guards`
     - `route_a_spec`: 목표 클러스터(`CA_*`), 목표 홉 수, 은닉 등급(`L0~L3`), 핵심 추론 패턴
     - `references`: `search_by_spec`으로 조회한 참고 기출 2~3문항(발문·제시자료·선지·해설 요약) + **모방 금지 제약**
     - `hitl_overrides`: 인간 개입(#1) 결과를 반영할 빈 슬롯 (`target_proposition`, `target_misconceptions`, `radicals`, `banned_patterns`)
  2. **`human_brief.md` (인간 검토·개입용 렌더링):**
     - 1페이지 분량 요약: 허용/금지 경계(`audit_guards`), 성취기준 내 출제 빈도/공백 명제, 추천 오개념 후보, 참고 기출 2~3개의 핵심 기믹 비교
     - **HITL 개입 영역:** 인간이 `target_proposition`(다룰 명제), `target_misconceptions`(겨냥할 오개념 1~2개), `radicals`(핵심 변인·수치 구조), 기출에서 피할 요소를 직접 선택·수정·확정한다.

### Step 2. Stage B1 — 자료(Stimulus) 단독 생성 (HITL #2)
- 확정된 `machine_context.json`(+ `hitl_overrides`)을 받아 **발문·선지 없이 제시자료만 단독 생성**한다.
- 생성 대상: 수치 표, 정성 분류표, 실험 조건/결과표, 지문 또는 학생 대화(Track 1-1 규격).
- **HITL 확인 (#2):** 인간이 자료의 과학적·수학적 일관성(예: 이온 수·질량 보존·비례 모순 0%)과 `audit_guards` 준수 여부를 확인하고, 필요 시 자료를 직접 수정하거나 재생성 지시한다.

### Step 3. Stage B2 — 발문·선지 분리 생성 & 반복 조율 (P4)
- 확정된 B1 자료를 입력으로 받아 **발문(Stem)**과 **오답지(Choices/ㄱ·ㄴ·ㄷ)**를 생성한다.
- **핵심 규칙:**
  1. **자료 의존성:** 제시자료를 가리면 절대 풀 수 없는 발문·선지 구성 (단순 암기 우회 차단).
  2. **오개념 매핑:** Stage A에서 확정된 `target_misconceptions` 및 계산·논리 함정(부호/방향 반전, 과잉 일반화 등)을 오답지에 1:1 매핑.
  3. **반복 조율(P4):** 발문·선지 작성 중 자료 조건의 모호함이나 다중 해석 여지가 발견되면 B1 자료로 되돌아가 수치를 미세 조정한다(총 5~8회 호출 상한 내).

### Step 4. Human Gate — 최종 블라인드 검수
인간 출제자가 생성된 문항(자료 + 발문 + 선지 + 해설)을 직접 풀어보며 아래 4가지를 기준으로 최종 승인/반려한다:
1. **비모방:** 참고 기출의 표면 맥락·수치 구조를 베끼지 않았는가?
2. **경계 준수:** `audit_guards` 위반(상위 교육과정 개념·공식·용어 혼입)이 0건인가?
3. **자료 필수성 & 추론 깊이:** 자료 없이 풀리지 않으며 목표 홉(2~3홉) 추론이 작동하는가?
4. **오답지 변별력:** 매력적인 오개념 오답지가 작동하며 정답 유일성이 성립하는가?
