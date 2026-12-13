# Implementation Plan: Rank4 Studio — V1

Source spec: `C:\Data\rank4_studio\SPEC.md`

## Overview
기존 무거운 `algo_v4/`를 `Archive/old_v4_heavy/`로 격리한 뒤, 불변 코어(`unified_v3_287.db`, `fair_vectors_v3_287.json`, `standardrefined`, `canonical_item.py`, `processed` 이미지 폴더)만 참조하는 초경량 백지 프로젝트 `C:\Data\rank4_studio\`를 수직 슬라이스(Vertical Slice) 순서로 구축한다. Phase 1 완료 시점부터 즉시 `past4`(순수 기출 4문항) 블라인드 평가 20~30세션 워밍업을 시작할 수 있고, Phase 2에서 리더보드·방문기록(Run History)·설정 탭·알림 배너를 완성하며, Phase 3에서 `Web Gemini / Antigravity` 공용 `ai_queue.json`·`taste_playbook.md` 브리지와 `mixed31` 모드를 연결한다.

## Architecture Decisions
- **HTML(로컬 서버) ↔ 채팅 에이전트 완전 분리**: `server.py`와 `web/index.html`에는 LLM 호출 코드를 0줄로 유지하고, 모든 상태는 `data/` 하위 일반 텍스트(`JSONL/JSON/MD`)로 공유해 `Web Gemini / Antigravity` 어디서나 동일하게 읽고 쓸 수 있게 한다.
- **서버 레벨 블라인드 강제**: 출처(`KICE/G2/G1/AI`), 원본 이미지 경로, 기출 DB 메타, AI 3항목 진단은 `/api/session/next` 응답에서 물리적으로 제외하고 `/api/session/submit` 이후에만 공개 payload로 내려준다.
- **Chrome 스타일 히스토리 라우팅 & 진행 세션 보존**: 해시 라우팅(`#/play`, `#/history`, `#/history/<session_id>`, `#/leaderboard`, `#/settings`)으로 Chrome 자체 뒤로가기/앞으로가기·마우스 사이드 버튼·`Alt+←/→`·앱 상단 `←/→` 버튼을 1:1 동기화한다. 평가 도중 과거 공개 화면·방문기록·리더보드를 열람하고 돌아와도 진행 중인 블라인드 4카드와 입력 초안을 유지하며, 과거 세션은 읽기 전용 공개 뷰로 열어 불변성을 지키면서 `[공개 후 메모]` 추가만 허용한다.
- **Roguelike / Arena 기반 저피로 블라인드 UX**: 제출 전 4장의 카드 시각적 중립성을 1px까지 동일하게 유지하되, 클릭-투-랭크(`1→2→3→4`)·동점(`=`) 토글·카드 확대 인스펙트(2카드 나란히 비교 포함)·키보드 단축키(`1~4`, `A`, `S`, `X`, `Enter`, `Alt+←/→`)·슬림 진행 HUD(세션 수·기출 커버리지·다음 플레이북 갱신 카운트다운)·제출 직후 카드 오픈(Reveal) 연출을 적용한다.
- **사전 페어링 큐 (`ai_queue.json`)**: AI 문항 19D `Block B/C` 태깅을 생략하는 대신, `prepare-batch` 단계에서 평가군 기출 3문항과 타 단원 도너 2문항을 먼저 확정·분리해 `[AI 1 + 기출 3 ID]` 세트로 큐에 저장함으로써 체급 일치와 도너 비중복을 100% 보장한다.
- **무의존성 경량 스택**: Python 표준 라이브러리(`http.server`, `sqlite3`) + `numpy` + Vanilla HTML/JS 단일 페이지로 구성해 빌드 과정과 외부 의존성 bloat를 원천 차단한다.

## Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| `unified_v3_287.db`의 원본 이미지 경로 컬럼명/상대경로 형식 불일치 | High | Task 1 최우선 단계에서 DB 스키마를 직접 조회하고, DB 경로 → `processed_image_dirs` 2곳 fallback 해석 로직을 단위 테스트로 고정 |
| 제출 전 네트워크 응답에 `item_id`·출처·이미지 경로가 우발적 누출 | High | Task 3에서 서버 응답 화이트리스트 직렬화 적용 + `test_server_api.py`에 금지 키 전수 검사 단언(assert) 추가 |
| 뒤로가기/방문기록 이동 중 진행 중인 블라인드 세션 상태 유실 또는 미제출 세션의 과거 뷰 우회 노출 | High | 프론트엔드에서 활성 블라인드 세션 상태를 별도 메모리 슬롯에 보존하고, `/api/history/<session_id>`는 `submitted` 완료 세션만 반환(미제출 ID 요청 시 HTTP 403/404) |
| 희소 `DCI`(<4문항)에서 샘플러 무한 루프 또는 중복 출제 | Med | Task 2에서 3단계 fallback(동일 DCI 차순위 → 동일 교과 `Block A+B+C` → 세션 내 비중복) 단위 테스트로 전 22개 DCI 전수 검증 |
| `sessions.jsonl` / `raw_reviews.jsonl` 동시 쓰기 손상 | Med | 모든 JSON 파일은 `tmp + os.replace` 원자적 쓰기, JSONL은 append-only + `flush()`로 영구 보존 |

## Phase Summary
- **Phase 1: Clean-Slate Foundation & `past4` Blind Loop** (Tasks 1–3)
- **Phase 2: Bradley-Terry 서열, `🕘 방문기록(Run History)`, 설정 탭, 공개 후 메모 & 채팅 알림** (Tasks 4–6)
- **Phase 3: AI 소배치 큐, 도너 분리 & `taste_playbook.md` 단일 Diff 브리지** (Tasks 7–9)

## Open Questions
- 없음 (단, Task 1 실행 직전 `C:\Data\algo_v4\` → `C:\Data\Archive\old_v4_heavy\` 이동에 대한 파일시스템 작업 확인만 1회 거침).
