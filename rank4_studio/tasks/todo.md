# Tasks & Todo: Rank4 Studio — V1

Source spec: `C:\Data\rank4_studio\SPEC.md`
Plan: `C:\Data\rank4_studio\tasks\plan.md`

---

## Phase 1: Clean-Slate Foundation & `past4` Blind Loop

### Task 1: 구 `algo_v4/` 격리 및 `rank4_studio/` 코어 로더·설정 기반 구축
**Description:** 기존 `C:\Data\algo_v4\`를 `C:\Data\Archive\old_v4_heavy\`로 이동(사용자 확인 후)하고 `C:\Data\rank4_studio\` 디렉터리와 `data/` 초기 파일(`settings.json` 기본값, 빈 `taste_playbook.md`)을 생성한다. `unified_v3_287.db` 스키마를 점검해 이미지 경로 컬럼을 확인하고, 287문항 DB·`fair_vectors_v3_287.json`·`standardrefined`·`canonical_item.py`를 읽기 전용으로 로드하는 경량 코어 모듈을 작성한다.

**Acceptance criteria:**
- [x] `C:\Data\Archive\old_v4_heavy\`에 기존 `algo_v4`가 무손실 이동되고 `C:\Data\rank4_studio\`가 백지로 생성됨
- [x] 287문항, `Block A/B/C` 벡터, `standardrefined`, 원본 이미지 경로(DB 우선 + `kice2028_37/processed`·`mocks2022_250/processed` fallback)가 오류 없이 로드됨
- [x] `data/settings.json`이 SPEC 기본값으로 생성되고 원자적 읽기/쓰기가 동작함

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests\test_core_loader.py -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\core_store.py`
- [x] Manual check: 287문항 중 샘플 5문항의 원본 PNG 파일 실존 여부 출력 확인

**Dependencies:** None
**Files likely touched:**
- `C:\Data\rank4_studio\core_store.py`
- `C:\Data\rank4_studio\tests\test_core_loader.py`
**Estimated scope:** S (2 files)

---

### Task 2: `동일 DCI + Block B/C` 3단계 Fallback 및 Active Sampling 구현
**Description:** `sampler.py`에 순수 기출 4문항(`past4`)과 평가군 3문항 추출을 위한 `동일 DCI + Block B/C` 코사인 유사도 체급 매칭 로직을 구현한다. 노출 0회 우선 → Bradley-Terry 근접 경합 우선(Active Sampling, `reeval_ratio` 재등장 허용, `avoid_prev_sessions` 회피)과 수동 `DCI` 필터, 희소 `DCI` 3단계 fallback을 모두 포함한다.

**Acceptance criteria:**
- [x] 22개 전 `DCI`에 대해 4문항 세트가 단 한 건의 중복·실패 없이 생성됨
- [x] 희소 `DCI`(<4문항)일 때만 동일 교과 내 `Block A+B+C` 최근접 문항으로 부족한 자리가 보충됨
- [x] 노출 0회 문항 우선 선택 및 직전 세션 연속 중복 회피가 단위 테스트로 검증됨

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests\test_sampler.py -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\sampler.py`
- [x] Manual check: 22개 DCI 전수 드라이런에서 각 세트 4문항의 평균 `Block B/C` 유사도 확인

**Dependencies:** Task 1
**Files likely touched:**
- `C:\Data\rank4_studio\sampler.py`
- `C:\Data\rank4_studio\tests\test_sampler.py`
**Estimated scope:** S (2 files)

---

### Task 3: `past4` 블라인드 로컬 서버 및 Roguelike 4카드 평가·Chrome 스타일 `←/→` 수직 슬라이스
**Description:** `server.py`(`http.server` 기반 `/api/session/next`, `/api/session/submit`, `/api/session/skip`, `/api/image/<session_id>/<slot>`)와 `web/index.html`의 핵심 평가 화면을 구현한다. 제출 전에는 `canonical_item` 단일 렌더러 출력·공통 `DCI`·`[정답 보기]` 토글만 노출하고 출처·이미지·메타를 서버 단에서 완전 차단하며, 동점(`A=B`)·`★ 명품/✕ 폐기급` 깃발·선택형 1줄평(빈칸 시 설정 기반 경고)·건너뛰기를 `sessions.jsonl`/`raw_reviews.jsonl`에 불변 저장한 뒤 제출 직후 공개 화면을 띄운다. UI에는 URL 해시 라우팅 기반 Chrome/앱 내 `←/→` 네비게이션(이동 중 활성 블라인드 세션 상태 보존), Roguelike 스타일 클릭-투-랭크(`1→2→3→4`)·동점(`=`) 토글·카드 확대 인스펙트(2카드 비교 포함)·키보드 단축키(`1~4`, `A`, `S`, `X`, `Enter`, `Alt+←/→`)·슬림 진행 HUD·Reveal 연출을 적용한다.

**Acceptance criteria:**
- [x] `/api/session/next` 응답 JSON에 `item_id`, `KICE/G2/G1`, `is_ai`, 이미지 경로, `Block B/C` 메타가 0건 포함됨
- [x] 제출 전 `/api/image/...` 호출 시 HTTP 403으로 차단되고, 제출 완료 후에만 원본 PNG가 정상 서빙됨
- [x] 브라우저에서 `http://127.0.0.1:8765` 접속 후 1초 이내 4카드 로드, 클릭-투-랭크·동점(`=`)·깃발·1줄평·카드 확대 인스펙트·단축키·제출 후 Reveal 전환이 동작함
- [x] Chrome 자체 뒤로가기/앞으로가기 및 앱 상단 `←/→` 버튼으로 이전 공개 창과 현재 진행 중인 블라인드 평가 창을 오가도 활성 세션의 입력 상태가 유실되지 않음

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests\test_server_api.py -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\server.py`
- [x] Manual check: 브라우저 개발자도구 Network 탭에서 제출 전 응답에 출처·이미지 경로 미노출 확인, 1세션 제출·Reveal 후 `←/→` 왕복 테스트

**Dependencies:** Task 1, Task 2
**Files likely touched:**
- `C:\Data\rank4_studio\server.py`
- `C:\Data\rank4_studio\web\index.html`
- `C:\Data\rank4_studio\tests\test_server_api.py`
**Estimated scope:** M (3 files)

---

### Checkpoint: Foundation (`past4` 워밍업 즉시 가동)
- [x] `pytest C:\Data\rank4_studio\tests -q` 전수 통과
- [x] `server.py` 기동 후 순수 기출 4문항(`past4`) 블라인드 평가·제출·공개·`←/→` 왕복 E2E 정상 동작
- [x] `sessions.jsonl` / `raw_reviews.jsonl` 영구 저장 및 제출 후 수정 불가 잠금 확인
- [x] 인간 검토 후 Phase 2 진행

---

## Phase 2: Bradley-Terry 서열, `🕘 방문기록(Run History)`, 설정 탭, 공개 후 메모 & 채팅 알림

### Task 4: 동점 지원 Iterative Bradley-Terry, 버전별 AI 성적표 및 리더보드 UI
**Description:** `ranking.py`에 동점(0.5승)을 지원하는 Iterative Bradley-Terry 솔버와 `prompt_version`·`model_id`별 AI 성적표(평균 등수·1~2등 진입률·기출 격파율, 건너뛴 세션 제외)를 구현한다. `server.py`에 `/api/leaderboard`를 추가하고 `index.html`의 리더보드·성적표 탭에 연결한다.

**Acceptance criteria:**
- [x] 동점(`A=B`)과 일반 순위가 섞인 세션들로부터 Bradley-Terry 점수가 안정적으로 수렴하고 `skipped` 세션은 제외됨
- [x] 버전별 AI 성적표(`avg_rank`, `top2_rate`, `vs_past_win_rate`)가 정확히 집계됨
- [x] HTML 리더보드 탭에서 기출 서열(노출 횟수·`★/✕` 깃발 포함)과 버전별 AI 성적표가 즉시 조회됨

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests\test_ranking.py -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\ranking.py`
- [x] Manual check: 샘플 세션 3건 기록 후 리더보드 탭에서 서열 갱신 확인

**Dependencies:** Task 3
**Files likely touched:**
- `C:\Data\rank4_studio\ranking.py`
- `C:\Data\rank4_studio\server.py`
- `C:\Data\rank4_studio\web\index.html`
- `C:\Data\rank4_studio\tests\test_ranking.py`
**Estimated scope:** M (4 files)

---

### Task 5: Chrome / Run-History 스타일 `🕘 방문기록` 탭 및 읽기 전용 과거 세션 재열람
**Description:** `server.py`에 완료된 세션 타임라인을 조회하는 `GET /api/history`(모드·DCI·깃발·AI 포함·건너뜀 필터 및 텍스트 검색)와 단건 읽기 전용 공개 상세를 반환하는 `GET /api/history/<session_id>`(미제출 활성 세션 ID 요청 시 HTTP 403 차단)를 추가한다. `web/index.html`에 `🕘 방문기록` 탭(`#/history`, 단축키 `Ctrl+H` 또는 탭 버튼)을 구현해 세션별 모드·DCI·순위 요약(`1위 KICE · 2위 AI · ...`)·`★/✕` 깃발·1줄평 미리보기를 한눈에 보여주고, 행 클릭 시 `#/history/<session_id>` 읽기 전용 공개 화면(원본 PNG 확대, 출처, 내 순위, 1줄평, AI 3항목 진단)으로 진입하며 `←/→`로 자연스럽게 복귀하도록 연결한다.

**Acceptance criteria:**
- [x] `GET /api/history`가 완료된 세션 목록을 최신순으로 반환하고 모드/DCI/깃발/건너뜀 필터가 정확히 동작함
- [x] `GET /api/history/<session_id>`가 제출 완료 세션의 공개 상세만 반환하고, 미제출 활성 세션 ID에 대해서는 HTTP 403으로 블라인드 누출을 차단함
- [x] HTML `🕘 방문기록` 탭에서 필터·검색 후 임의 세션을 클릭해 읽기 전용 공개 화면으로 이동하고 `←` 버튼으로 목록 또는 진행 중이던 평가 창으로 매끄럽게 복귀함

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests\test_server_api.py -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\server.py`
- [x] Manual check: 세션 2건 이상 제출 후 `🕘 방문기록` 탭 필터링 → 과거 세션 클릭 재열람 → `←/→` 복귀 동작 확인

**Dependencies:** Task 3
**Files likely touched:**
- `C:\Data\rank4_studio\server.py`
- `C:\Data\rank4_studio\web\index.html`
- `C:\Data\rank4_studio\tests\test_server_api.py`
**Estimated scope:** M (3 files)

---

### Task 6: `⚙️ 설정` 탭, `[공개 후 메모]`, `[설명 부족 신고]` 및 채팅 요청 복사 알림 배너
**Description:** `index.html`과 `server.py`에 `⚙️ 설정` 탭(`/api/settings` GET/POST로 `settings.json` 모든 임계치·토글 즉시 저장), 제출 후 공개 화면 및 방문기록 재열람 화면의 선택형 `[공개 후 메모]`(`/api/session/post-note` → `post_reveal_notes.jsonl`), 카드별 `[텍스트/그림 설명 부족 신고]`(`flagged_items.jsonl`), 그리고 `ai_queue` 잔여·미반영 1줄평 임계치 도달 시 `Web Gemini / Antigravity`용 요청 문구 + 1클릭 `[복사]` 알림 배너를 완성한다.

**Acceptance criteria:**
- [x] `⚙️ 설정` 탭에서 `ai_queue_low_threshold`, `review_nudge_threshold`, `ai_batch_size`, `reeval_ratio`, `avoid_prev_sessions`, `empty_review_warning`, `default_mode`, `processed_image_dirs` 수정 시 `settings.json`에 즉시 저장·반영됨
- [x] 제출 직후 공개 화면과 방문기록 재열람 화면 모두에서 `[공개 후 메모]` 저장 시 기존 `sessions.jsonl`은 건드리지 않고 `post_reveal_notes.jsonl`에만 append됨
- [x] 임계치 도달 시 상단 알림 배너가 노출되고 `[복사]` 클릭 시 `Web Gemini / Antigravity` 요청 문구가 클립보드에 복사됨

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests\test_server_api.py -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\server.py`
- [x] Manual check: 설정 탭에서 `review_nudge_threshold`를 `1`로 낮춘 직후 상단 알림 배너 출현 및 `[복사]` 동작, 방문기록 재열람에서 `[공개 후 메모]` 추가 확인

**Dependencies:** Task 3, Task 4, Task 5
**Files likely touched:**
- `C:\Data\rank4_studio\server.py`
- `C:\Data\rank4_studio\web\index.html`
- `C:\Data\rank4_studio\tests\test_server_api.py`
**Estimated scope:** M (3 files)

---

### Checkpoint: Human Evaluation Loop Complete
- [x] `pytest C:\Data\rank4_studio\tests -q` 전수 통과
- [x] 수동 DCI 필터, 동점·깃발·1줄평·건너뛰기·신고·`←/→` 히스토리 왕복·`🕘 방문기록`·공개 후 메모·설정 탭·알림 배너 전 기능 브라우저 검증
- [x] 인간 검토 후 Phase 3 진행

---

## Phase 3: AI 소배치 큐, 도너 분리 & `taste_playbook.md` 단일 Diff 브리지

### Task 7: 결정론적 JSON 스키마 게이트 및 타 단원 도너 2문항 선정기
**Description:** `schema_gate.py`에 AI 문항의 결정론적 JSON 스키마 검증(필수 키, 5지선다, 유효 정답 인덱스, `canonical_item` 직렬화 가능 여부 — `forbidden` 체크 제외)을 구현하고, `sampler.py`에 동일 단원 도너를 배제한 **타 단원 `Block B/C` 유사 본인 상위권 2문항**(미평가 구간 `KICE → G2` fallback, 평가군 3문항 및 `✕ 폐기급` 제외) 선정 함수를 추가한다.

**Acceptance criteria:**
- [x] `schema_gate.py`가 누락 필드·잘못된 선지 수를 거부하고 정상 AI 문항을 통과시킴(`forbidden` 키워드 검사 없음)
- [x] 선정된 타 단원 도너 2문항과 평가군 기출 3문항의 교집합이 항상 공집합(`set()`)이며, 도너는 목표 `DCI`와 다른 단원임
- [x] `✕ 폐기급` 깃발이 찍힌 문항은 도너 후보에서 자동 제외됨

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests\test_sampler.py C:\Data\rank4_studio\tests\test_schema_gate.py -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\schema_gate.py C:\Data\rank4_studio\sampler.py`
- [x] Manual check: 임의 5개 DCI에서 도너 2개 vs 평가군 3개 ID 비중복 출력 확인

**Dependencies:** Task 2, Task 4
**Files likely touched:**
- `C:\Data\rank4_studio\schema_gate.py`
- `C:\Data\rank4_studio\sampler.py`
- `C:\Data\rank4_studio\tests\test_schema_gate.py`
- `C:\Data\rank4_studio\tests\test_sampler.py`
**Estimated scope:** M (4 files)

---

### Task 8: `agent_bridge.py` AI 소배치 페어링(`prepare-batch` / `enqueue`) 및 `mixed31` 모드 연동
**Description:** `agent_bridge.py`에 `Web Gemini / Antigravity`가 호출해 쓸 `prepare-batch`(평가군 기출 3문항 + 타 단원 도너 2문항 + `standardrefined` + 활성 `taste_playbook.md` 번들 생성)와 `enqueue`(스키마 검증 후 `[AI 1문항 + 매칭된 기출 3문항 ID]` 세트를 `ai_queue.json`에 적재, Author 의도 vs Blind-Solve 3항목 진단 불일치 시 반환 금지)를 구현한다. `server.py`와 `index.html`에 `mixed31` 모드(0초 로딩, 4카드 UI 완전 동등, 공개 화면 및 방문기록 재열람에서 AI 3항목 진단 비교 표시)를 연결한다.

**Acceptance criteria:**
- [x] `prepare-batch` → `enqueue` 후 `ai_queue.json`에 `[AI 1문항 + 기출 3문항 ID + prompt_version + model_id + 3항목 진단]` 세트가 원자적으로 적재됨
- [x] HTML에서 `mixed31` 전환 시 대기열 세트가 0초로 로드되며 제출 전 4카드 UI·응답에 AI 누수가 0건임
- [x] 제출 후 공개 화면과 방문기록 재열람 화면에서 AI 카드에 "원본 이미지 없음" 안내와 `Author 의도 vs Blind-Solve 예측` 3항목 진단 비교가 나란히 표시됨

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests\test_agent_bridge.py C:\Data\rank4_studio\tests\test_server_api.py -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\agent_bridge.py`
- [x] Manual check: 목업 AI 문항 1건을 `enqueue`한 뒤 브라우저 `mixed31` 모드에서 블라인드 평가 → 제출 → 3항목 진단 공개 및 방문기록 재열람 확인

**Dependencies:** Task 6, Task 7
**Files likely touched:**
- `C:\Data\rank4_studio\agent_bridge.py`
- `C:\Data\rank4_studio\server.py`
- `C:\Data\rank4_studio\web\index.html`
- `C:\Data\rank4_studio\tests\test_agent_bridge.py`
**Estimated scope:** M (4 files)

---

### Task 9: `taste_playbook.md` 단일 Diff 덤프·버전 스냅샷(`dump-reviews` / `apply-playbook`) 및 전체 회귀 검증
**Description:** `agent_bridge.py`에 마지막 승인 이후 미반영 1줄평 원본(`raw_reviews.jsonl`)과 `[공개 후 메모]`(`post_reveal_notes.jsonl`) 및 현재 `taste_playbook.md`를 묶어 출력하는 `dump-reviews`와, 인간 승인 후 `taste_playbook.md`를 갱신하고 `playbook_history/vN.md` 스냅샷과 버전 메타를 기록하는 `apply-playbook`을 추가한다. 전체 테스트 스위트 회귀 검증으로 V1을 마감한다.

**Acceptance criteria:**
- [x] `dump-reviews --since-last-version`이 마지막 버전 이후 신규 1줄평과 현재 플레이북을 누락 없이 출력하며 원본 `raw_reviews.jsonl`을 수정하지 않음
- [x] `apply-playbook` 실행 시 `taste_playbook.md`가 갱신되고 `playbook_history/v{N}.md` 스냅샷이 생성되며 HTML 알림 카운터가 0으로 리셋됨
- [x] `pytest C:\Data\rank4_studio\tests -q` 전수 통과 및 `server.py` 기동 후 `past4`/`mixed31` 전 흐름 이상 없음

**Verification:**
- [x] Tests pass: `pytest C:\Data\rank4_studio\tests -q`
- [x] Build succeeds: `python -m py_compile C:\Data\rank4_studio\*.py`
- [x] Manual check: `dump-reviews` → `apply-playbook` 실행 후 HTML 버전 표시(`v1 → v2`) 및 신규 1줄평 카운터 리셋 확인

**Dependencies:** Task 8
**Files likely touched:**
- `C:\Data\rank4_studio\agent_bridge.py`
- `C:\Data\rank4_studio\tests\test_agent_bridge.py`
**Estimated scope:** S (2 files)

---

### Checkpoint: Full V1 Release Ready
- [x] `pytest C:\Data\rank4_studio\tests -q` 전수 통과
- [x] `past4`·`mixed31`·`←/→` 히스토리·`🕘 방문기록`·`⚙️ 설정` 탭·리더보드/성적표·`agent_bridge.py` 4개 명령 E2E 확인
- [x] `SPEC.md`의 모든 Success Criteria 충족 확인

---

## Phase 4: V2/V3 탐색·복사 워크벤치 확장 (`2026-12-14`)

### Task 10: `blind n search` 기본 모드, 이미지 우선 표시, `유보` 재작업, 속성 블록 다중 문항 복사 & `standards_distill` DB 이관
- [x] `default_mode`를 `blind_search`로 전환하고 모드 선택 드롭다운 최상단에 배치 (`core_store.py`, `data/settings.json`, `server.py`, `web/index.html`)
- [x] `blind_search`·`past4`에서 원본 PNG 이미지를 기본 표시하고 텍스트는 개별/전체 토글 버튼(`📝 텍스트 보기`/`📝 텍스트 모두 보기`)으로 전환 (`mixed31`은 기존 이미지 잠금·텍스트 기본 유지)
- [x] `건너뛰기`/`건너뜀` 문구를 `유보`로 전면 통일하고 `POST /api/session/resume` + `#/resume/<sid>` 라우트로 방문기록·뒤로가기에서 유보 세션 이어서 작업(재유보·최종 제출, 중복 제거) 지원
- [x] 3개 모드 공통 3칸 고정 라벨 1줄평(`긍정`/`부정`/`중립`) 및 Notion/Obsidian 스타일 속성 블록(`question_text` 최상단 단일 Key JSON + 정답 번호, `item_id` 한글 제거, `source_tier` 행 제거, `dci_secondary` 라벨+가중치 포맷) 구현
- [x] 각 카드 복사 툴바 및 지정 모드 배너에 `대상: [1·A] [2·B] [3·C] [4·D] [모두]` 일괄 복사 선택 칩 + 영속 복사 히스토리 구현
- [x] `unified_v3_287.db` `standards` 테이블을 `standards_tiered_31_llm_refined.json` 스키마로 이관(원본 백업 `Archive/unified_v3_287_backup_enriched_20261214.db`, `v_items_full` 287/287 호환 유지) 및 `core_store.py` `standards_distill` 단독 참조 통일
- [x] **Verification:** `pytest tests rank4_studio/tests -q` **38 passed in 26.15s** (실제 Chromium CDP GUI 스모크 테스트 2종 포함, JS/콘솔 에러 0건)

