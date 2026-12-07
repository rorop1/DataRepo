# Task Checklist: GEPA v3 저할당량 공진화 문항 생성기

Source plan: [tasks/plan.md](file:///C:/Data/tasks/plan.md) · Source spec: [SPEC.md](file:///C:/Data/SPEC.md)

---

## Phase 1: Foundation & CLI/Data Stability

### Task 1: `agy_lm.py` Windows CLI 안전화 및 `gepa` UTF-8 커스텀 `Logger` 구현

**Description:** `agy_lm.py`의 기본 모델을 `gen/solver/judge: Gemini 4 Hydrogen (Low)`, `reflection: Gemini 4 Neon (Medium)`으로 갱신하고, Windows `CreateProcessW` `WinError 206`(`list2cmdline` 팽창), `OSError` 미포착, 비-JSON 응답 정상 삼킴 버그를 수정한다. 또한 `trace_logger.py`에 `gepa 0.1.4` `TrackingConfig.logger`용 UTF-8 커스텀 `Logger`를 추가해 Windows PowerShell 5.1 기본 `cp949` 환경에서 `Na⁺`, `Cl⁻`, `•`, `–` 출력 시 발생하는 `UnicodeEncodeError`를 차단한다.

**Acceptance criteria:**
- [x] `agy_lm.py` 기본 모델 상수가 `DEFAULT_GEN_MODEL`/`DEFAULT_SOLVER_MODEL`/`DEFAULT_JUDGE_MODEL = "Gemini 4 Hydrogen (Low)"`, `DEFAULT_REFLECTION_MODEL = "Gemini 4 Neon (Medium)"`으로 설정된다.
- [x] JSON-heavy 27,800자 프롬프트에서도 `list2cmdline` 이스케이프 후 길이 가드(`<= 24,000` chars) 또는 `stdin` 전달로 `WinError 206`이 발생하지 않으며, `OSError` 발생 시 재시도 경로를 탄다.
- [x] `--output-format json` 호출 시 비-JSON 출력은 성공(`failed=False`)이 아닌 실패로 기록·재시도된다.
- [x] `trace_logger.py`의 UTF-8 커스텀 `Logger`가 `python -X utf8=0`(cp949 강제) 환경에서도 `Na⁺`, `Cl⁻`, `•`, `–`, `₀` 문자열을 오류 없이 기록한다.

**Verification:**
- [x] Tests pass: `pytest 03_gepa/tests/test_v3_cli_and_logger.py 03_gepa/tests/test_batch1.py -v`
- [x] Manual check: `python -X utf8=0 -m pytest 03_gepa/tests/test_v3_cli_and_logger.py -v` 통과 확인

**Dependencies:** None

**Files likely touched:**
- `03_gepa/src/agy_lm.py`
- `03_gepa/src/trace_logger.py`
- `03_gepa/tests/test_v3_cli_and_logger.py`

**Estimated scope:** Small (3 files)

---

### Task 2: `Train 4 / Val 4` 단원 유사성 앵커 샘플러 및 Stage 0 온디맨드 `Z` 캐시 빌더 구현

**Description:** `data_loader.py`에 v3 `Train 4 / Val 4`(성취기준당 1태스크) 분할 옵션과 배점 정렬을 제거한 단원 유사성 최우선 3단 폴백(`kice2028_37` 동일 성취기준 → `mocks2022_250` 동일 성취기준 → `kice2028_37` 동일 대단원/인접 단원) 및 `sub 1` 메타데이터 직교 선정 로직을 구현한다. 또한 `anchor_extractor.py`를 신규 작성해 287문항 전체 대신 현재 배치에 선택된 앵커만 온디맨드로 `Z_core_past`/`Z_nuisance_past` 역추출·캐시(`03_gepa/cache/anchor_z_cache.json`)할 수 있게 한다.

**Acceptance criteria:**
- [x] `build_topic_disjoint_splits(..., tasks_per_standard=1)` 호출 시 정확히 `Train 4 / Val 4` 태스크를 생성하며, 기존 `test_batch1.py` 호출 호환이 100% 유지된다.
- [x] 앵커 샘플러가 배점(`points`)과 무관하게 단원 유사성 3단 폴백으로 `main 2 + sub 1`을 선정하며, `sub 1`은 `main 2`와 표면 구조/유형이 다른 문항을 우선 선택한다.
- [x] `anchor_extractor.py`가 `--batch-only` 온디맨드 추출, 기존 캐시 히트 시 재호출 0회(증분 캐시), Mock `AgyCLIModel` 기반 단위 테스트를 통과한다.

**Verification:**
- [x] Tests pass: `pytest 03_gepa/tests/test_v3_anchors_and_z3.py 03_gepa/tests/test_batch1.py -v`

**Dependencies:** Task 1

**Files likely touched:**
- `03_gepa/src/data_loader.py`
- `03_gepa/src/anchor_extractor.py`
- `03_gepa/tests/test_v3_anchors_and_z3.py`

**Estimated scope:** Medium (3 files)

---

### Checkpoint 1: After Tasks 1-2
- [x] `pytest 03_gepa/tests -v` 전수 통과
- [x] `python -X utf8=0` cp949 테스트 및 `WinError 206` 방어 단위 테스트 통과

---

## Phase 2: 3-Axis Generation & Dynamic QD

### Task 3: `Z_core`/`Z_new`/`Z_nuisance` 3축 스키마, Stage 2 정보 병목 및 `hard_gate` 확장

**Description:** `schemas.py`에 `BLUEPRINT_SCHEMA` v3(`z_core_slots`, `z_new_slots`, `z_nuisance`, `unknown_symbols_plan`, `numerical_verification`) 및 BPC/Judge/Trip-Wire 스키마를 추가한다. `prompts.py`에서는 생성기 2컴포넌트 `SEED_CANDIDATE`와 분리된 `DEFAULT_GOLDEN_RULES_PROMPT`를 정의하고, `build_stage2_prompt`에서 교과서 해설·기출 원문·`ablation_expectation`을 제거해 물리적 정보 병목을 강제한다. `hard_gate.py`에 `z_new_slots`, `Z_nuisance_past` 표면 소재 중복(교과 핵심 과학어 화이트리스트 제외), Master-Key/선지 길이 편차 차단을 추가한다.

**Acceptance criteria:**
- [x] `BLUEPRINT_SCHEMA` v3가 `z_core_slots`(2~3), `z_new_slots`(1~2, `mutation_type` enum), `z_nuisance`를 검증하고, `build_stage2_prompt` 출력에 `ablation_expectation`·기출 원문·교과서 해설이 포함되지 않는다.
- [x] `hard_gate.py`가 `z_new_slots` 누락, Master-Key/도입부 스켈레톤, 선지 길이 편차 초과, `Z_nuisance_past` 금지 소재 중복을 결정론적으로 차단하되, 교과 핵심 개념어(`규산염`, `단백질`, `DNA` 등 화이트리스트)는 오탐하지 않는다.
- [x] 생성기 프롬프트 긍정 전용 위생(타 단원 Pink Elephant·내부 기출 ID 0건) 및 기존 `test_batch1.py` 호환을 유지한다.

**Verification:**
- [x] Tests pass: `pytest 03_gepa/tests/test_v3_anchors_and_z3.py 03_gepa/tests/test_batch1.py -v`

**Dependencies:** Task 2

**Files likely touched:**
- `03_gepa/src/schemas.py`
- `03_gepa/src/prompts.py`
- `03_gepa/src/hard_gate.py`
- `03_gepa/tests/test_v3_anchors_and_z3.py`

**Estimated scope:** Medium (4 files)

---

### Task 4: 싱글톤 `fastembed`(`BAAI/bge-m3`) + 잔차 `IncrementalPCA` + `Unstructured MOME-CSC` QD 구현

**Description:** `dynamic_qd_archive.py`를 신규 구현한다. 스레드 안전 싱글톤 락으로 `fastembed` `BAAI/bge-m3`(미지원 환경 시 `intfloat/multilingual-e5-small` 자동 폴백, 테스트용 Mock 임베더 주입 가능)를 1회만 로드하고, 표면 문체·길이 기저 직교 제거 후 `IncrementalPCA(n=8)`(`len(X) >= n_components` 충족 후 주기 갱신 + 기저 갱신 시 아카이브 전체 재투영), CSC 동적 임계값 $d_{\min}$($N_C^{\text{target}}=30$, $\eta=0.04$, $T_C=6$), 니치별 로컬 Pareto($P=4$) + NSGA-II Crowding Distance(유한 클리핑), `LMX-guided` 희소 니치 선택과 JSON 영속화를 구현한다.

**Acceptance criteria:**
- [x] 임베더 싱글톤이 멀티스레드 동시 호출 시 모델을 정확히 1회만 초기화한다.
- [x] 샘플 수 `< n_components` 구간에서 `IncrementalPCA` `ValueError`가 발생하지 않으며, 기저 갱신 시 기존 아카이브 항목과 니치 중심이 일괄 재투영된다.
- [x] CSC $d_{\min}$ 동적 조절, 니치 로컬 Pareto 지배 삭제, Crowding Distance 경계값 유한 클리핑, `read_only` 모드(Val 격리)가 단위 테스트로 검증된다.
- [x] 실제 `fastembed` 설치 환경에서 한글 문항 10건 임베딩 통합 테스트(`< 1.5s/문항`)가 통과한다(미설치/오프라인 시 조건부 스킵 + Mock 테스트 항상 실행).

**Verification:**
- [x] Tests pass: `pytest 03_gepa/tests/test_v3_dynamic_qd.py -v`

**Dependencies:** Task 1

**Files likely touched:**
- `03_gepa/src/dynamic_qd_archive.py`
- `03_gepa/tests/test_v3_dynamic_qd.py`

**Estimated scope:** Medium (2 files)

---

### Checkpoint 2: After Tasks 3-4
- [x] `pytest 03_gepa/tests -v` 전수 통과
- [x] 3축 스키마·Stage 2 정보 병목·`hard_gate` 화이트리스트 및 `Unstructured MOME-CSC` QD 단위 테스트 100% PASS

---

## Phase 3: MOO Strategies & Judge Coevolution

### Task 5: `gepa 0.1.4` 호환 MOO 선택기, 수락 기준, Bootstrap MDL 및 커스텀 `ReflectionLM` 구현

**Description:** `moo_strategies.py`를 신규 구현한다. `gepa 0.1.4` 실제 프로토콜에 맞춰 진정한 비지배 집합 + 유한 클리핑 NSGA-II Crowding Distance 기반 `NonDominatedSelector`, 게이트 상승 구간(`validity_passed == False`) 수락으로 Seed 데드락을 막고 통과 후 `AnyObjectiveImproved` + `-8%` 단축 수락 / `+15%` 비대 거부를 적용하는 `RegularizedAcceptanceCriterion`, 5축 `val_subscores` 기반 $B=200$ Bootstrap MDL 후처리 선택기, 그리고 `objective`+`reflection_prompt_template` `ValueError`를 회피하면서 컴포넌트별 하드 예산(`z_core_design_prompt ≤ 1,500자`, `item_realization_prompt ≤ 1,400자`)과 `GENERALIZED_RULE` 정화를 강제하는 커스텀 `ReflectionLM`을 작성한다.

**Acceptance criteria:**
- [x] `NonDominatedSelector`가 축별 1등 외 내부 균형 비지배 후보를 선택하며 `float("inf")` Crowding Distance에서도 예외 없이 가중 샘플링한다.
- [x] `RegularizedAcceptanceCriterion`이 `0.0 → 0.05 → 0.15` 게이트 상승을 수락하고, 유효성 통과 후 길이 `-8%` 동점 단축 수락 및 `+15%` 팽창(`Δscore < 0.05`)·Train n-gram 누출 증가를 거부한다.
- [x] 커스텀 `ReflectionLM`이 `gepa.optimize_anything`과 함께 기동 시 `ValueError`/`AssertionError` 없이 작동하고, 중첩 코드블록 출력에서도 프롬프트를 손상 없이 추출한다.
- [x] $B=200$ Bootstrap 선택기가 5축 점수 기반으로 우승 후보를 고르고 동률 시 최소 글자수(MDL) 타이브레이커를 적용한다.

**Verification:**
- [x] Tests pass: `pytest 03_gepa/tests/test_v3_bloat_and_moo.py -v`

**Dependencies:** Task 1

**Files likely touched:**
- `03_gepa/src/moo_strategies.py`
- `03_gepa/tests/test_v3_bloat_and_moo.py`

**Estimated scope:** Medium (2 files)

---

### Task 6: 선택적 Val BPC Judge, Trip-Wire 은행, 라운드 경계 1-Step 공진화 및 감쇠 사례 풀 구현

**Description:** `judges.py`에 Context Blinding, Atomic Binary 판정, 동적 `golden_rules_prompt` 주입, 그리고 기출 `[fig1]`·배점 표식을 정규화하고 `<보기>` 보유 기출을 우선 매칭하는 2-way BPC(`(기출, 생성)` & `(생성, 기출)` → `BPDE` 산출) 함수를 추가한다. `judge_coevolution.py`를 신규 작성해 Trip-Wire 4건 캐시(`Truncated/Master-Key`, `Plausible-Wrong`), 라운드 경계 1-Step RART 개정 + From-Scratch 비교(`golden_rules_prompt ≤ 1,000자`), 지수 감쇠 가중치($H=16, \gamma=0.5, <0.10$ 자동 은퇴) 사례 풀을 구현한다.

**Acceptance criteria:**
- [x] BPC 전처리가 기출의 `[fig1]`·배점 표식을 제거하고 양방향 판정 결과에서 위치 편향 보정 점수 및 `BPDE` 불확실성을 정확히 계산한다.
- [x] `compute_decayed_weight`가 반감기 $H=16$, `drift_gamma=0.5`, `< 0.10` 은퇴 규칙을 정확히 준수한다.
- [x] 라운드 경계 공진화 컨트롤러가 Trip-Wire FPR > `2%`, 기출 FN > `0`, BPC 충돌 > `25%`, 인간 사례 불일치 중 하나가 트리거될 때만 1-Step RART + From-Scratch 비교를 수행하며 호출 상한을 초과하지 않는다.

**Verification:**
- [x] Tests pass: `pytest 03_gepa/tests/test_v3_coevolution.py 03_gepa/tests/test_batch1.py -v`

**Dependencies:** Task 2, Task 3

**Files likely touched:**
- `03_gepa/src/judges.py`
- `03_gepa/src/judge_coevolution.py`
- `03_gepa/tests/test_v3_coevolution.py`

**Estimated scope:** Medium (3 files)

---

### Checkpoint 3: After Tasks 5-6
- [x] `pytest 03_gepa/tests -v` 전수 통과
- [x] MOO 선택/수락/Bootstrap, BPC/BPDE, Trip-Wire, 라운드 경계 공진화, 감쇠 가중치 단위 테스트 100% PASS

---

## Phase 4: Integration & Orchestrator

### Task 7: `evaluator.py` 및 `trace_logger.py` v3 통합 (조기 컷, Val QD 격리, 선택적 BPC, 5축 MOO)

**Description:** `evaluator.py`를 v3 3축 파이프라인으로 통합한다. `hard_gate` 탈락 시 Solver/Judge를 즉시 스킵하고, Val 평가 중에는 `dynamic_qd_archive`를 읽기 전용으로 격리하며, **Val 유효성 통과 문항에만** 선택적 2-way BPC를 실행한다. `side_info["scores"]`에 5축 직교 목적 벡터(`z_core_depth`, `z_new_novelty`, `bogi_distractor`, `anchor_fidelity`, `conciseness_and_cleanliness`)와 24K 이내 다이어트 트레이스를 기록하고, `trace_logger.py`의 `audit_summary.md`에 라운드별 프롬프트 길이, QD 니치 수, Trip-Wire FPR, BPDE 요약을 출력한다.

**Acceptance criteria:**
- [x] `hard_gate` 실패 시 `solver_lm`과 `judge_lm` 호출 횟수가 0회로 단축된다.
- [x] Train 평가에서는 BPC 호출이 0회이며, Val 유효성 통과 문항에서만 정확히 2-way BPC(+2 calls)가 실행되고, Val 평가 중 QD 아카이브 항목 수가 변하지 않는다(읽기 전용 격리).
- [x] `side_info["scores"]`에 5개 축이 기록되고, 직렬화된 `side_info` 크기가 Windows CLI 안전 예산 이내로 다이어트된다.

**Verification:**
- [x] Tests pass: `pytest 03_gepa/tests/test_v3_coevolution.py 03_gepa/tests/test_batch1.py -v`

**Dependencies:** Task 3, Task 4, Task 6

**Files likely touched:**
- `03_gepa/src/evaluator.py`
- `03_gepa/src/trace_logger.py`
- `03_gepa/tests/test_v3_coevolution.py`

**Estimated scope:** Medium (3 files)

---

### Task 8: `run_gepa.py` `--mode coevolve` 8라운드 오케스트레이터, 체크포인트·압축·롤백 및 검수 시트 추출

**Description:** `run_gepa.py`에 `--mode coevolve --rounds 8 --max-metric-calls-per-round 16`, `--resume-from`, `--human-review` CLI 옵션을 추가한다. `EngineConfig(raise_on_exception=False)` + UTF-8 커스텀 `Logger` + 라운드별 자동 체크포인트 저장으로 4라운드×2회 분할 이어달리기를 지원하고, 라운드 경계에서 ① `K=3` 정체 또는 2,900자 초과 시 프롬프트 압축 및 2.5점 회귀 롤백, ② 매 2~4라운드 경계(최대 2회) Judge 1-Step 공진화 + 다음 라운드 평가 캐시 초기화를 수행한다. 종료 시 누적 Val/아카이브 통과 풀에서 `BPDE` 50% + `Alternating Selectivity` 50%로 **8~12문항 `human_review_sheet.json` + `coevolve_exam.md`**를 출력한다.

**Acceptance criteria:**
- [x] Mock `AgyCLIModel` 기반 2라운드 및 8라운드 `--mode coevolve` 통합 테스트가 중단 없이 완주하고 `qd_archive.json`, `golden_rules_history.json`, `human_review_sheet.json`(8~12문항), `coevolve_exam.md`, `audit_summary.md`를 생성한다.
- [x] 라운드 4 종료 후 `--resume-from`으로 이어달리기 시 체크포인트 상태(후보, `golden_rules_prompt`, QD 아카이브, 감쇠 인간 사례)가 정확히 복원된다.
- [x] 라운드 경계 압축 후 2.5점 문항 `z_core_depth`/유효성 하락 시 자동 롤백되며, Judge 개정 시 다음 라운드 캐시가 초기화된다.
- [x] 최종 우승 후보가 5축 $B=200$ Bootstrap MDL 선택기로 확정된다.

**Verification:**
- [x] Tests pass: `pytest 03_gepa/tests -v`
- [x] Manual check: `python 03_gepa/src/run_gepa.py --help`로 신규 플래그 노출 확인

**Dependencies:** Task 5, Task 7

**Files likely touched:**
- `03_gepa/src/run_gepa.py`
- `03_gepa/tests/test_v3_coevolution.py`

**Estimated scope:** Medium (2 files)

---

### Checkpoint 4: Complete (v3 Core Done)
- [x] `pytest 03_gepa/tests -v` 전수 통과
- [x] 모든 산출물이 `03_gepa/runs/<run_id>/` 격리 경로만 사용(`runs/r1_legacy/` 무수정 확인)
- [x] **실호출 통제 준수:** 모든 `agy -p` 실호출은 사용자 명시적 승인 후에만 실행

---

## Phase 5: Track A 토큰·하네스 최적화 (P0 + A1/A2/A3-v2 TDD & E2E Smoke #1)

### Task 9: P0 역할별 토큰 원장 & 격리 `barelm` 프로필 (`agy_lm.py`, `trace_logger.py`, `run_gepa.py`)
- [x] `UsageStats` 확장 (`retries`, `total_thinking_tokens`, `total_cache_read_tokens`, `total_tokens`) 및 성공·실패 전 경로 `on_call` 기록 (생존 편향 제거)
- [x] `trace_logger.py`에 `lm_token_ledger.jsonl` 및 `audit_summary.md` Section 7 (`역할별 토큰 원장`) 추가
- [x] 고정 격리 프로필(`~/.agy_barelm_profile`) + `--agent barelm` (`tools: []`, 1문장 시스템 지시, 중복 `no_tools_preamble` 제거) + 빈 `cwd` + `--disable-slash-commands` 통합
- [x] 실측 검증: 하네스 오버헤드 `14,780 → 2,465 tok` (**-83.3%**, OS Keyring 무인증 통과)

### Task 10: Track A Multi-Objective 최적화 TDD (A1 + A2 전 역할 + A3-v2)
- [x] **A1 (`prompts.py`)**: Stage 2 `blueprint` `separators=(",",":")` (-11.5% 무손실) + 정적 프리픽스 고정
- [x] **A2 (`schemas.py`, `evaluator.py`, `judges.py`)**: `validate_json_schema()` + `call_lm_json()` (1차 `json_schema=None` 로컬 엄격 검증, 실패 시에만 `--json-schema` 1회 폴백)을 Stage 1/2, Blind Solver, Rubric Judge, 2-Way BPC 전 역할에 적용 (`agy --json-schema` 내부 멀티턴 폭증 제거)
- [x] **A3-v2 (`data_loader.py`, `judges.py`, `evaluator.py`)**: `to_audit_context(anchor_z_past=...)` 역할별 경계 분리 (`anchor_z_past` 커버 시 1.5k 기출 원문 + `a_design_rules` 치환, 3대 검수 경계 100% 무손실 보존; Shadow Judge `7/7` 일치)
- [x] 단위·회귀 테스트: `pytest 03_gepa/tests -q` → **59/59 passed** (21.60s)
- [x] **E2E Live Smoke Test #1** (Val 1태스크 풀 6콜): `gen` 16,540 / `solver` 5,000 / `judge` 8,867 / `bpc` 8,810 = **총 `39,217 tok`** (폴백 0회·실패 0회, 콜당 평균 `6,536 tok`, 라운드 추정 기존 `856k` 대비 `~43~46%`)

### Next: MOO TDD (DEFERRED) & 재스모크 / 본 실행 (사용자 승인 후)
- [x] **Task 11: 실전 1라운드 스모크(`r3_track_a_smoke`) 진단 & 중심부/주변부 가드레일 이원화 TDD**
  - [x] `r3_track_a_smoke` 1라운드 실측 (84콜, 실패·재시도 0회, 총 `721,688 tok`, `1449.8s`): `judge` `349,845 tok` (48.5%, `judge_coevolution.py` 18콜 `--json-schema` 직접 호출이 주병목) / `gen` `260,404` / `solver` `58,837` / `reflection` `52,602`
  - [x] 약식 실측으로 **설계안 1 채택 · 설계안 2(Stage 1 글자수 압축) 기각**: `call_lm_json` + 1줄 키 힌트 `-71.9%`(`11,436 → 3,213 tok`), 키 힌트 누락 시 2회 폴백(`14,392 tok`), Stage 1 글자수 압축 시 `thinking` `+40.9%`(`1,741 → 2,453 tok`)
  - [x] `judge_coevolution.py` (`_judge_single_case`, `_synthesize_judge_candidate`) 및 `anchor_extractor.py` (`extract_anchor_z`)를 `call_lm_json()` + 1줄 JSON 키 힌트로 전환
  - [x] 중심부/주변부 이원화 가드레일 구축: [03_gepa/AGENTS.md](file:///C:/Data/03_gepa/AGENTS.md) (상시 초경량 Golden Rule), [test_core_guardrails.py](file:///C:/Data/03_gepa/tests/test_core_guardrails.py) (3개 불변식), [lm_tips.md](file:///C:/Data/04_docs_refs/guides/gepa/lm_tips.md), [arch_notes.md](file:///C:/Data/04_docs_refs/guides/gepa/arch_notes.md), [audit_peripheral.py](file:///C:/Data/03_gepa/tests/audit_peripheral.py) (수동 참고 점검)
  - [x] 회귀 테스트: `pytest 03_gepa/tests -q` → **62/62 passed** (11.98s)
- [x] **Task 12: MOO ε-Dominance · 통합 계약 · 실로그 Replay · E2E 관통 TDD (`moo_strategies.py`, `test_v3_bloat_and_moo.py`)**
  - [x] **사전 Smoke Eval:** `r3_coevolve_cycle1` `round_02`/`round_03`에서 `+10.9%`(`2125→2357자`), `+12.7%`(`2125→2395자`) 횡보 비대 후보가 수락되어 Val 풀을 소모하던 현상 및 `_extract_validity_all`의 `any(...)` 부분 통과 오판 버그 확인
  - [x] **ε-Dominance & 유효성 회귀 방어 (`moo_strategies.py`):** `_extract_validity_all` `all(...)` 교정 + `_count_valid` 유효 문항 수 감소(`1→0`) 차단; `RegularizedAcceptanceCriterion`에 `eps_discrete=0.02`, `eps_continuous=0.03`(`z_new_novelty`) 및 `len_ratio > 0.0` 시 실질 개선(`delta_mean >= 0.0` 또는 `>= 0.02`) 조건 도입
  - [x] **통합·Replay·E2E TDD (`test_v3_bloat_and_moo.py` 9/9 PASS):** 부분 유효성 테스트, ε-Dominance 노이즈/트레이드오프 차단 테스트, `oa.optimize_anything` 엔진 계약 테스트, `r3_coevolve_cycle1/round_02` 실로그 Replay 테스트, `make_gepa_evaluator(use_v3=True)` + `DynamicQDArchive`(Val 격리) + `EvalDiskCache` + `+10%` 비대 차단 + `select_winner_bootstrap_mdl` 풀 관통 E2E 테스트 추가
  - [x] **검증:** `pytest 03_gepa/tests -q` → **67/67 passed** (11.30s); 사용자 승인 최소 실호출 `python 03_gepa/src/run_gepa.py --mode smoke` → `Gemini 4 Hydrogen (Low)` `calls=1, failures=0, 14.2s, 9,896 tok` PASS
- [ ] **[DEFERRED] MOO TDD 제안 B (Judge/Prompt 토큰 축):** `judge_coevolution.py` 4축 Pareto/MDL 선택 + `judges.py` `blueprint` `separators=(",",":")` + `evaluator.py` `conciseness_and_cleanliness` 토큰 패널티 통합 (`side_info["scores"]` 축 한정)
- [ ] **사용자 승인 후 재스모크:** `--mode coevolve --rounds 1` 재실측으로 `judge` 토큰 절감 및 ε-Dominance 비대 차단 실전 확인 후 본 실행(`--rounds 8`) 진행
