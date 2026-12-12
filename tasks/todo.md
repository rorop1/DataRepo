# Tasks: Algo V3.1 (`SPEC-algo-v31.md`)

---

## Phase 1: `stage-a-packager`

## Task 1: Stage A 기반 정합화 (`self.data_root`, `CA_ALLOWED_HOPS`, 재귀 경로 정제, 용어 교체)

**Description:** `StageAPackagerV3`의 경로 상수를 `self.data_root` 기반으로 격리하고, `CA_ALLOWED_HOPS` 검증, `question_json` 재귀 경로 정제, `target_dci`/`radicals` → `target_propositions`/`differentiation_hooks` 교체, `refine` 이웃의 `reference_neighbors` 분리(`human_brief.md` 포함), 리터럴 `"audit_guards"` 제거를 TDD로 구현한다.

**Acceptance criteria:**
- [ ] `package()`가 `CA_ALLOWED_HOPS` 위반 조합(예: `(SP_04, hops=3)`, `(SP_02, hops=2)`)에 `ValueError`를 발생시킨다.
- [ ] `generator_context.json` 내 `question_image`/`image_path`/`source_file`/`page`, `target_dci`, `"audit_guards"`가 모두 0건이다.
- [ ] `human_brief.md`에 `P1, P2...` 핵심 명제 목록과 `refine` 모드의 `reference_neighbors`가 렌더링된다.

**Verification:**
- [ ] Tests pass: `python -m unittest tests/test_stage_a_packager.py -v`
- [ ] Manual check: `stage_a/stage_a_packager.py` 실행 출력 확인

**Dependencies:** None

**Files likely touched:**
- `stage_a/stage_a_packager.py`
- `tests/test_stage_a_packager.py`

**Estimated scope:** Small (2 files)

---

## Task 2: Stage A `--hops` 소프트 필터, `bridge` 상한 2개 슬라이싱, `target_contract` & `auditor_context` 메타

**Description:** `find_cross_structure_donors`(`TIER_BOOST` 보존)와 `select_tier_prioritized_anchor`에 `--hops` 소프트 필터 + `hops_filter_backfilled` 플래그를 적용하고, `bridge` 2차 성취기준 자동 슬라이싱(총 최대 2개)과 `target_contract`, `auditor_context`(`target_curriculum_keywords`, `guard_scan_patterns`)를 구현한다.

**Acceptance criteria:**
- [ ] `--hops` 지정 시 일치 후보 우선 + `TIER_BOOST` 유지, 부족 시 보충 및 `hops_filter_backfilled=True`가 기록된다.
- [ ] `--secondary-standards`에 2개 이상 전달 시 `ValueError`, `bridge` 자동 합류 시 총 성취기준 최대 2개로 유지된다.
- [ ] `generator_context.json`에 `target_contract`가, `auditor_context.json`에만 `target_curriculum_keywords`와 `guard_scan_patterns`(`target_curriculum_keywords` 제외)가 포함된다.

**Verification:**
- [ ] Tests pass: `python -m unittest tests/test_stage_a_packager.py -v`

**Dependencies:** Task 1

**Files likely touched:**
- `stage_a/stage_a_packager.py`
- `tests/test_stage_a_packager.py`

**Estimated scope:** Small (2 files)

---

## Task 3: Stage A 초기 옵션 정렬 & `--lock-hitl` CLI 구현

**Description:** 초기 `package()`의 `selected_option`을 실제 `resolved_mode`/`resolved_target_sp`에 자동 정렬하고, Option 2 `base_item_id` 추가 및 `--lock-hitl` CLI(옵션 전환 우선순위, `CA_ALLOWED_HOPS` 검증, In-Place 전체 재동기화, 멱등성)를 TDD로 구현한다.

**Acceptance criteria:**
- [ ] `cross` 모드 초기 패키징 후 변경 없이 `--lock-hitl` 실행 시 `refine`으로 덮어쓰지 않고 `cross`를 유지한다.
- [ ] Option 1 → Option 2 전환 시 `donors`·`target_contract`·`auditor_context.json`·`context_slices/*`·`human_brief.md`가 모두 재동기화되고 사용자 편집 필드가 보존된다.
- [ ] `LOCKED_HITL_1` 파일에 `--lock-hitl` 재실행(및 `primary_standard` 변경 후 재실행)이 멱등하게 동작한다.

**Verification:**
- [ ] Tests pass: `python -m unittest tests/test_stage_a_packager.py -v`
- [ ] Manual check: `C13 × SP_04 (refine)` 및 `C13 × SP_08 (cross)` 재패키징 후 `--lock-hitl` 테스트

**Dependencies:** Task 2

**Files likely touched:**
- `stage_a/stage_a_packager.py`
- `tests/test_stage_a_packager.py`

**Estimated scope:** Small (2 files)

---

## Checkpoint 1: After Tasks 1–3
- [ ] `python -m unittest tests/test_stage_a_packager.py -v` 100% PASS
- [ ] `C13 × SP_04 (refine)` · `C13 × SP_08 (cross)` 산출물 무결성 확인

---

## Phase 2: `stage-b-verifier`

## Task 4: `verify_draft.py` B1/B2 JSON 스키마, 재귀 자가 태깅 차단, `--blind-tags-json` 강제

**Description:** `StageBVerifier`의 `self.data_root` 격리, B1/B2 자기완결형 JSON 스키마 검증(`answer: bool` 거부 포함), `--draft-json` 내 태그 키 재귀 차단, `--blind-tags-json` 필수화 및 수동 CLI 태그 동시 전달 거부, `b1`/`b2` `draft_text` 필수를 TDD로 구현한다.

**Acceptance criteria:**
- [ ] `--draft-json` 내 최상위·중첩 `v3_19d`/`pat`/`hops` 등 태그 키 존재 시 즉시 오류를 발생시킨다.
- [ ] `--draft-json`과 수동 `--pat/--hops` 동시 전달 또는 `--blind-tags-json` 누락 시 오류를 발생시킨다.
- [ ] B1/B2 필수 필드 누락, `answer: true`(`bool`), 오답 매핑 불일치, 빈 `draft_text`가 모두 차단된다.

**Verification:**
- [ ] Tests pass: `python -m unittest tests/test_stage_b_verifier.py -v`

**Dependencies:** Task 3

**Files likely touched:**
- `stage_b/verify_draft.py`
- `tests/test_stage_b_verifier.py`

**Estimated scope:** Small (2 files)

---

## Task 5: `verify_draft.py` 골디락스·어휘 중복·고정밀 가드 스캔·`--generator-safe` 완전 격리

**Description:** `lexical_check`에 `generated_pool/` 포함(`exclude_pool_ids` 지원), 무조건적 `LEXICAL_OVERLAP_WARNING`(`b2` `FAIL`, `b1` `REVISE`), 전 모드 `STRUCTURAL_NOVELTY_PASS`(데드존 0), `guard_scan_patterns` & `topic_keyword_hits`(`REVISE`), 풀 벡터 차원/유한수 검증 및 `row x ca` 표기, `--generator-safe` stdout/JSON/MD 완전 격리를 TDD로 구현한다.

**Acceptance criteria:**
- [ ] `cross`/`bridge` 2번째 문항이 어휘 중복 `< 0.30`일 때 `STRUCTURAL_NOVELTY_PASS`로 통과하고, `>= 0.45`이면 골디락스 구간과 무관하게 `b2`에서 `FAIL`한다.
- [ ] `guard_hits > 0` 또는 `topic_keyword_hits == 0`이면 `REVISE`를 반환한다.
- [ ] `--generator-safe` 사용 시 stdout, `--out-json`, `--out-md` 어디에도 `guard_hits` 금지어 문자열이 노출되지 않는다.

**Verification:**
- [ ] Tests pass: `python -m unittest tests/test_stage_b_verifier.py -v`

**Dependencies:** Task 4

**Files likely touched:**
- `stage_b/verify_draft.py`
- `tests/test_stage_b_verifier.py`

**Estimated scope:** Small (2 files)

---

## Task 6: `stage_b/pool_ingest.py` 승인 문항 환류 CLI 구현

**Description:** Human Gate 승인 문항을 `generated_pool/<item_id>.json`에 820D+8D+11D 벡터와 어휘 텍스트·메타로 적재하는 `pool_ingest.py`를 TDD로 구현한다(`--pool-dir`, `item_id` 정규식, `--force` 자기충돌 방지, `--allow-human-cleared-revise`, `FAIL` 차단).

**Acceptance criteria:**
- [ ] `FAIL` 판정 문항 및 잘못된 `item_id`(경로 탈출 포함)는 적재가 차단된다.
- [ ] `--force` 재적재 시 `exclude_pool_ids={item_id}`로 자기 충돌 없이 덮어쓴다.
- [ ] 적재된 JSON을 `verify_draft.py`가 경고 없이 로드하고 벡터·어휘 중복 검사에 반영한다.

**Verification:**
- [ ] Tests pass: `python -m unittest tests/test_pool_and_contracts.py -v`

**Dependencies:** Task 5

**Files likely touched:**
- `stage_b/pool_ingest.py`
- `tests/test_pool_and_contracts.py`

**Estimated scope:** Small (2 files)

---

## Checkpoint 2: After Tasks 4–6
- [ ] `python -m unittest discover -s tests -p "test_*.py" -v` 100% PASS
- [ ] `python vector_toolkit/abc_query.py --self-test` 287/287 PASS

---

## Phase 3: `stage-b-prompts` & Static/Isolation Guards

## Task 7: Stage B 프롬프트 계약 4종 작성 및 정적/오염 차단 테스트

**Description:** `stage_b/prompts/`에 `b1_generator.md`, `blind_critic.md`, `b2_generator.md`, `hitl_orchestration_protocol.md` 4개 문서를 작성하고, 필수 계약 섹션 정적 테스트와 활성 코드의 Old/New(`Archive/`, `questions.standard_ids_json`, `ca_prime`) 오염 차단 테스트를 추가한다.

**Acceptance criteria:**
- [ ] 4개 프롬프트가 `SPEC-algo-v31.md` §3.3의 입출력 스키마, 격리 서브에이전트 규칙, `b1/b2_positive_directive`, `hitl_overrides` 주입, `<= 8회` 잔여 예산 + HITL #2/#2b 게이트를 모두 명시한다.
- [ ] 정적 계약 테스트와 Old/New 오염 차단 테스트가 모두 PASS한다.

**Verification:**
- [ ] Tests pass: `python -m unittest discover -s tests -p "test_*.py" -v`

**Dependencies:** Task 6

**Files likely touched:**
- `stage_b/prompts/b1_generator.md`
- `stage_b/prompts/blind_critic.md`
- `stage_b/prompts/b2_generator.md`
- `stage_b/prompts/hitl_orchestration_protocol.md`
- `tests/test_pool_and_contracts.py`

**Estimated scope:** Medium (5 files)

---

## Checkpoint 3: After Task 7
- [ ] `python -m unittest discover -s tests -p "test_*.py" -v` 100% PASS
- [ ] `vector_toolkit/abc_query.py --self-test` 287/287 PASS

---

## Phase 4: Pilot Verification & Final Review

## Task 8: 실제 문항 2건 HITL 파일럿 완주 (`C13 × SP_04 refine` + `C13 × SP_08 cross`)

**Description:** 개선된 Stage A(`--lock-hitl`) + Stage B 프롬프트 + 격리 Blind Critic + `verify_draft.py` + `pool_ingest.py`로 `C13 × SP_04 (refine)` 1건과 `C13 × SP_08 (cross)` 1건을 각각 `<= 8회` 호출 범위 내에서 HITL 완주하고 `generated_pool/`에 적재 검증한다.

**Acceptance criteria:**
- [ ] 두 문항 모두 `INV-1~5` 위반 0건, `sp_axis >= 0.85`, `GOLDILOCKS_PASS`/`STRUCTURAL_NOVELTY_PASS`, `LEXICAL_PASS`, `topic_keyword_hits >= 1`, `guard_hits` 미해소 0건.
- [ ] 인간 블라인드 검수 4기준 통과 및 `generated_pool/` 적재 후 2번째 문항 검증 시 정상 공존 확인.

**Verification:**
- [ ] CLI check: `verify_draft.py --strict` PASS & `pool_ingest.py` PASS
- [ ] Manual check: 인간 검수 승인

**Dependencies:** Task 7

**Files likely touched:**
- `stage_a/runs/DCI_13_SP_04_refine/*`
- `stage_a/runs/DCI_13_SP_08_cross/*`
- `generated_pool/*`

**Estimated scope:** Medium (run artifacts)

---

## Task 9: 최종 멀티축 리뷰(`review-addy`), 단순화(`code-simplification`), 문서 동기화

**Description:** 전체 변경분을 `review-addy`로 5대 축 리뷰하고 `code-simplification`으로 불필요한 복잡도를 정리한 뒤, `SPEC-algo-v31.md`를 `Status: implemented`로 갱신하고 `SPEC.md`와 `handoff.md`에 V3.1 완료 결과를 반영한다.

**Acceptance criteria:**
- [ ] `review-addy` 치명·높음 이슈 0건, 전체 테스트 100% PASS 유지.
- [ ] `SPEC-algo-v31.md` (`Status: implemented`), `SPEC.md`, `handoff.md` 동기화 완료.

**Verification:**
- [ ] Tests pass: `python -m unittest discover -s tests -p "test_*.py" -v`

**Dependencies:** Task 8

**Files likely touched:**
- `SPEC-algo-v31.md`
- `SPEC.md`
- `handoff.md`

**Estimated scope:** Small (3 files)

---

## Checkpoint 4: Complete
- [ ] `SPEC-algo-v31.md` §8 Success Criteria 전 항목 충족
