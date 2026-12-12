# Implementation Plan: Algo V3.1 (Stage A·B Code + LLM + Prompt 고도화)

Source spec: `SPEC-algo-v31.md` (reconciled after Doubt-Driven Cycle 1 & Cycle 2)

## Overview
확정된 Read-Only V3 벡터 자산(`Block A K=22`, `SP K=11`, `v3_839d`) 위에서 `stage-a-packager` → `stage-b-verifier` → `stage-b-prompts` 3개 모듈을 TDD(Red→Green→Refactor)로 순차 구현하고, `C13 × SP_04 (refine)` 및 `C13 × SP_08 (cross)` 2건 HITL 파일럿 완주와 최종 멀티축 리뷰로 마감한다.

## Architecture Decisions
- **Python stdlib-only 유지:** 모든 CLI 및 테스트(`unittest`)는 외부 패키지 의존성 0으로 유지한다.
- **이중 `audit_guards` 격리:** Blind Critic은 격리된 읽기 전용 서브에이전트에서만 실행하며, `verify_draft.py --generator-safe`는 stdout/JSON/MD 전체에서 금지어 문자열을 제거한다.
- **고정밀 결정론적 스캔 vs 의미적 감사 분업:** `verify_draft.py`는 `guard_scan_patterns`(명시적 공식·기호·단과도구 정규식, `target_curriculum_keywords` 제외)만 1차 스캔하고, 서술문 형태의 의미적 `audit_guards_5.md` 판정은 격리 Blind Critic이 전담한다.
- **전 모드 골디락스 + 무조건적 표절 차단:** `stage="b2"`에서 `LEXICAL_OVERLAP_WARNING (>= 0.45)`은 무조건 `FAIL`, `0.30~0.45`는 `REVISE`, `< 0.30`은 전 모드에서 `STRUCTURAL_NOVELTY_PASS` 허용.
- **수학적 상한 `<= 8회` 호출 예산:** 모든 검증 완료 초안은 신선한 Blind Critic 태그를 가지며, B2→B1 역조율은 `rem >= 3`일 때 HITL #2b 인간 간이 승인 포함 최대 1회만 허용한다.

## Dependency Graph
```text
Read-Only V3 Assets + vector_toolkit (existing)
  └── Phase 1: stage-a-packager (Tasks 1 → 2 → 3)
        └── Phase 2: stage-b-verifier + pool_ingest (Tasks 4 → 5 → 6)
              └── Phase 3: stage-b-prompts + contract/old-new tests (Task 7)
                    └── Phase 4: 2-item HITL Pilot + review-addy + docs sync (Tasks 8 → 9)
```

## Task List

### Phase 1: `stage-a-packager` (Stage A V3.1)
- [ ] Task 1: `stage_a_packager.py` 기반 정합화 (`self.data_root`, `CA_ALLOWED_HOPS`, 재귀 경로 정제, 용어 교체, `reference_neighbors`)
- [ ] Task 2: `stage_a_packager.py` `--hops` 소프트 필터(`TIER_BOOST` 보존), `bridge` 상한 2개 슬라이싱, `target_contract` & `auditor_context` 검수 메타
- [ ] Task 3: `stage_a_packager.py` 초기 옵션 정렬 & `--lock-hitl` CLI (우선순위, INV 차단, 전체 재동기화, 멱등성)

### Checkpoint 1: Stage A V3.1
- [ ] `python -m unittest tests/test_stage_a_packager.py -v` 100% PASS
- [ ] `C13 × SP_04 (refine)` · `C13 × SP_08 (cross)` 재패키징 및 `--lock-hitl` 수동 확인

### Phase 2: `stage-b-verifier` (Stage B V3.1 Verifier & Pool Ingest)
- [ ] Task 4: `verify_draft.py` B1/B2 JSON 스키마, 재귀 자가 태깅 차단, `--blind-tags-json` 강제, `self.data_root` 격리
- [ ] Task 5: `verify_draft.py` 전 모드 골디락스 + 무조건적 표절 `FAIL`, `generated_pool` 어휘+벡터 통합, `guard_scan_patterns`, `topic_keyword_hits`, `--generator-safe` 완전 격리
- [ ] Task 6: `stage_b/pool_ingest.py` 신규 구현 (`--pool-dir`, `--force` 자기충돌 방지, `--allow-human-cleared-revise`, 경로/차원/유한수 검증)

### Checkpoint 2: Stage B Code V3.1
- [ ] `python -m unittest discover -s tests -p "test_*.py" -v` 100% PASS
- [ ] `python vector_toolkit/abc_query.py --self-test` 287/287 PASS

### Phase 3: `stage-b-prompts` & Static/Isolation Guards
- [ ] Task 7: `stage_b/prompts/` 4개 계약(`b1_generator.md`, `blind_critic.md`, `b2_generator.md`, `hitl_orchestration_protocol.md`) 작성 및 정적 계약·Old/New 오염 차단 테스트

### Checkpoint 3: Code + Prompt Ready
- [ ] 전체 단위·회귀·계약 테스트 100% PASS

### Phase 4: Pilot Verification & Final Review
- [ ] Task 8: 실제 문항 2건(`C13 × SP_04 refine` + `C13 × SP_08 cross`) HITL 파일럿 완주 및 `generated_pool/` 적재 검증
- [ ] Task 9: `review-addy` 멀티축 리뷰, `code-simplification`, `SPEC.md` V3.1 반영 및 `handoff.md` 갱신

### Checkpoint 4: Complete
- [ ] `SPEC-algo-v31.md` §8 Success Criteria 전 항목 충족

## Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| `guard_scan_patterns` 오탐/미탐 | Med | 명시적 공식·기호·단과도구 패턴만 스캔 + `target_curriculum_keywords` 제외 + 의미적 감사는 격리 Blind Critic 전담 |
| 파일럿 중 LLM 호출 8회 초과 | High | `hitl_orchestration_protocol.md`의 잔여 예산(`rem = 8 - calls_used`) 분기 강제 및 조기 에스컬레이션 |
| Read-Only 원천 자산 우발적 변경 | High | 모든 DB 연결 `mode=ro`, 테스트는 임시 디렉터리(`tempfile.TemporaryDirectory`)와 `--pool-dir` 격리 사용 |
