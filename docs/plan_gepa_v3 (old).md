# Implementation Plan: GEPA v3 사설 통합과학 1·2 공진화 문항 생성기

Source spec: [SPEC.md](file:///C:/Data/SPEC.md)

## Overview

[SPEC.md](file:///C:/Data/SPEC.md)의 확정안(**방안 2: 균형형 Staged 2-Stage Coevolution**, Doubt-Driven Reconciled)을 `03_gepa/` 코드베이스에 구현한다. Windows PowerShell 5.1 + `agy -p` CLI 환경의 크래시 요인(`WinError 206`, `cp949`, 비-JSON 출력, `gepa 0.1.4` API 충돌)을 먼저 제거한 뒤, 단원 유사성 `Train 4 / Val 4` 앵커 샘플러 + Stage 0 온디맨드 캐시, `Z_core`/`Z_new`/`Z_nuisance` 3축 물리적 정보 병목, 싱글톤 `fastembed`(`BAAI/bge-m3`) 기반 유동 QD(`Unstructured MOME-CSC`), `gepa 0.1.4` 호환 5축 MOO·비대화 방지, 선택적 Val BPC & 라운드 경계 1-Step Judge 공진화를 4개 Phase(8개 S/M 태스크)로 수직 슬라이싱해 구현한다. **구현 완료 후에도 모든 `agy -p` 실호출 실행은 사용자의 명시적 승인 전까지 금지한다.**

## Architecture Decisions

- **Windows/`agy` CLI & `gepa 0.1.4` 안정화 우선 (Fail Fast):** `agy_lm.py`는 `stdin` 전달 또는 `subprocess.list2cmdline` 이스케이프 후 길이 가드(`<= 24,000` chars), `OSError` 재시도, 비-JSON 실패 처리를 적용하고, `trace_logger.py`는 `gepa`용 UTF-8 커스텀 `Logger`를 제공해 PowerShell 5.1 `cp949` 크래시를 원천 차단한다.
- **저할당량 방안 2 구조 (~480~620 `agy` calls / 8라운드):**
  - `Train 4 / Val 4` 분할 + 라운드당 `max_metric_calls = 16` (8라운드 합계 `128`, 라운드별 체크포인트로 4라운드×2회 분할 이어달리기 가능).
  - Stage 1 → Stage 2 물리적 2-Call 정보 병목은 유지하되 `hard_gate` 탈락 시 Solver/Judge 즉시 스킵.
  - 2-way BPC는 Train 미니배치에서 생략하고 **Val 유효성 통과 문항에만** 대표 기출 1건(표식 정규화)과 수행.
  - Stage 0 기출 `Z` 역추출은 287문항 전체 대신 **현재 배치 선택 앵커만 온디맨드 추출·캐시**(`~12~24 calls`).
  - Judge 공진화와 `K=3` 프롬프트 압축·2.5점 롤백은 `reflect()` 내부나 라운드 중간(`w=20`)이 아니라 **라운드 경계 오케스트레이터(`run_gepa.py`)**에서 실행해 Split-Brain 및 `gepa 0.1.4` 계약 위반을 차단.
- **모델 티어 분리:** `gen_lm` / `solver_lm` / `judge_lm` = `Gemini 4 Hydrogen (Low)`, `reflection_lm` = `Gemini 4 Neon (Medium)` (CLI 오버라이드 지원).
- **순수 함수 중심 설계:** 모든 하드게이트, CSC 거리 제어, `IncrementalPCA` 투영/재투영, Pareto 지배·Crowding Distance, 감쇠 가중치 계산은 LLM 없는 순수 함수로 작성해 `pytest` 100% 결정론적 검증을 유지한다.

## Dependency Graph

```text
Task 1 (agy_lm Windows 안전화 + UTF-8 Logger)
   ├── Task 2 (Train4/Val4 앵커 샘플러 + Stage 0 온디맨드 캐시)
   │      ├── Task 3 (3축 BLUEPRINT v3 + Stage 2 정보 병목 + hard_gate)
   │      │      └── Task 7 (Evaluator 통합: 3축 + QD 격리 + 선택적 BPC + 5축 side_info)
   │      └── Task 6 (선택적 BPC Judge + Trip-Wire + 라운드 경계 공진화 + 감쇠 풀)
   │             └── Task 7
   ├── Task 4 (싱글톤 fastembed + 잔차 PCA + Unstructured MOME-CSC QD)
   │      └── Task 7
   └── Task 5 (gepa 0.1.4 호환 NonDominatedSelector + RegularizedAcceptance + Bootstrap + ReflectionLM)
          └── Task 8 (--mode coevolve 8라운드 오케스트레이터 + 체크포인트/압축/롤백 + 검수 시트)
                 ▲
                 └── Task 7
```

## Task List

Detailed acceptance criteria and verification commands live in [tasks/todo.md](file:///C:/Data/tasks/todo.md).

### Phase 1: Foundation & CLI/Data Stability
- [ ] Task 1: `agy_lm.py` Windows CLI 안전화 및 `gepa` UTF-8 커스텀 `Logger` 구현
- [ ] Task 2: `Train 4 / Val 4` 단원 유사성 앵커 샘플러 및 Stage 0 온디맨드 `Z` 캐시 빌더 구현

### Checkpoint 1: Foundation
- [ ] `pytest 03_gepa/tests -v` 전수 통과 (`WinError 206`·`cp949` 재현 테스트 포함)

### Phase 2: 3-Axis Generation & Dynamic QD
- [ ] Task 3: `Z_core`/`Z_new`/`Z_nuisance` 3축 스키마, Stage 2 정보 병목 및 `hard_gate` 확장
- [ ] Task 4: 싱글톤 `fastembed`(`BAAI/bge-m3`) + 잔차 `IncrementalPCA` + `Unstructured MOME-CSC` QD 구현

### Checkpoint 2: Generation & QD
- [ ] `pytest 03_gepa/tests -v` 전수 통과 + `fastembed` 경량 통합/폴백 테스트 검증

### Phase 3: MOO Strategies & Judge Coevolution
- [ ] Task 5: `gepa 0.1.4` 호환 MOO 선택기, 수락 기준, Bootstrap MDL 및 커스텀 `ReflectionLM` 구현
- [ ] Task 6: 선택적 Val BPC Judge, Trip-Wire 은행, 라운드 경계 1-Step 공진화 및 감쇠 사례 풀 구현

### Checkpoint 3: MOO & Coevolution Core
- [ ] `pytest 03_gepa/tests -v` 전수 통과 (LLM 호출 0회 순수 단위 테스트 100% PASS)

### Phase 4: Integration & Orchestrator
- [ ] Task 7: `evaluator.py` 및 `trace_logger.py` v3 통합 (조기 컷, Val QD 격리, 선택적 BPC, 5축 MOO)
- [ ] Task 8: `run_gepa.py` `--mode coevolve` 8라운드 오케스트레이터, 체크포인트·압축·롤백 및 검수 시트 추출

### Checkpoint 4: Complete (Pre-Live Gate)
- [ ] `pytest 03_gepa/tests -v` 전수 통과 (기존 172+ 회귀 + 신규 v3 테스트 100% PASS)
- [ ] **실호출(`agy -p`) 금지 확인:** 모든 실호출 실행 전 사용자 명시적 승인 요청

## Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| `agy --json-schema`가 v3 중첩 스키마(`z_new_slots`, 한글 키)에서 예상 외 실패 | High | Task 3에서 스키마를 JSON Schema Draft-07 호환 최소 문법으로 유지하고, 실제 `agy` 검증은 사용자 승인 후 미니 Smoke에서 즉시 확인 |
| `BAAI/bge-m3` ONNX(2.27GB) 미지원 또는 로컬 RAM 부족 | Med | Task 4에서 스레드 안전 싱글톤 락 1회 로드 + `intfloat/multilingual-e5-small` 자동 폴백 + Mock 임베더 테스트 분리 |
| 기존 `test_batch1.py` 172+ 테스트가 `Train 8 / Val 8` 또는 v2 스키마에 의존 | Med | Task 2~3에서 기존 함수 시그니처·기본 호환 옵션을 보존하거나 v3 전용 인자(`tasks_per_standard=1`)로 분리해 회귀 0건 유지 |
| 5시간 `agy` 쿼리 잔여량 부족 시 8라운드 중단 | High | Task 8에서 라운드별 자동 체크포인트 저장 + `--resume-from`으로 4라운드×2회 분할 실행 기본 지원 |

## Open Questions

- 없음 ([SPEC.md](file:///C:/Data/SPEC.md) §11 및 Doubt-Driven Reconcile에서 모든 설계 결정 확정 완료).
- 참고: Task 4 구현 시 `pip install fastembed numpy scikit-learn` 실행 전 [SPEC.md](file:///C:/Data/SPEC.md) §8 Boundaries에 따라 설치 진행 여부를 안내합니다.
