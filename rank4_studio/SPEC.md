# Spec: Rank4 Studio — V1

## Objective
기존의 무거운 자동 평가·MOO 파이프라인(`algo_v4/`)을 `Archive/old_v4_heavy/`로 통째 격리하고, **인간 중심의 초경량 4문항 블라인드 랭킹 + 선택형 1줄평 루프**를 코어로 하는 백지 워크플로우(`C:\Data\rank4_studio\`)를 구축한다.

- **핵심 분리 원칙**:
  - **로컬 HTML + 초경량 Python 서버**: LLM 호출 0줄. 오직 4문항 블라인드 표시, 순위(동점)·깃발·1줄평 입력, 디스크 공유 파일(`JSONL/JSON/MD`) 기록, Bradley-Terry 서열·버전별 AI 성적표 열람, `🕘 방문기록(Run History)` 재열람, `⚙️ 설정` 탭(`settings.json`) 관리, 그리고 채팅창 요청 알림(`[복사]` 버튼 포함)만 담당한다.
  - **채팅 에이전트 (Web Gemini / Antigravity)**: 디스크 공유 파일을 읽고 쓰면서 AI 소배치 생성(평가군 기출 3문항 사전 페어링), 1-Shot LLM Blind-Solve 검증, 1줄평 기반 `taste_playbook.md` 단일 Diff 압축/개선 제안 및 인간 승인 반영을 담당한다.
- **사용자**: 통합과학 문항 품질 기준을 직접 정립하고 반복 블라인드 평가·취향 큐레이션을 수행하는 단독 평가자·제작자(본인).

## Tech Stack
- **Backend / Core Engine**: Python 3.10+ (표준 라이브러리 `http.server`, `sqlite3`, `json`, `pathlib` + `numpy` 벡터 코사인 유사도)
- **Frontend**: Vanilla HTML5 / CSS3 / ES6+ JavaScript (단일 페이지, 해시 라우팅, 빌드 도구·외부 CDN 의존성 없음, `localhost` 서빙)
- **Immutable Core (읽기 전용 참조)**:
  - `C:\Data\03_vectors\unified_v4_287.db` (정화 기출 287문항 + `standards_enriched` 31성취기준 + 블록 벡터 `block_a/b/c_json` + 원본 이미지 경로 메타)
  - `C:\Data\03_vectors\fair_vectors_v3_287.json` (839D / `Block A·B·C` 벡터)
  - `C:\Data\standards_distill\standards_tiered_31_llm_refined.json` (`standardrefined`)
  - `C:\Data\stage_b\canonical_item.py` (무손실 문항 직렬화·렌더러)
  - 원본 이미지 Fallback 디렉터리:
    - `C:\Data\01_datasets\kice2028_37\processed`
    - `C:\Data\01_datasets\mocks2022_250\processed`
- **AI Execution (채팅 에이전트 측)**: Web Gemini, Antigravity
- **Testing**: `pytest`

## Commands
```powershell
# 1) 기존 무거운 algo_v4 통째 격리 (삭제 금지, Archive 이동)
Move-Item C:\Data\algo_v4 C:\Data\Archive\old_v4_heavy

# 2) 로컬 평가 서버 실행 (기본 포트 8765, 브라우저에서 http://127.0.0.1:8765 열기)
python C:\Data\rank4_studio\server.py --port 8765

# 3) 단위·통합 테스트 실행
pytest C:\Data\rank4_studio\tests -q

# 4) Web Gemini / Antigravity 공용 헬퍼 스크립트
# 4-a) AI 소배치 생성용 번들 준비 (평가군 기출 3문항 + 타 단원 도너 2문항 사전 페어링)
python C:\Data\rank4_studio\agent_bridge.py prepare-batch --count 4 --dci AUTO

# 4-b) 생성·Blind-Solve 통과한 AI 세트를 ai_queue.json에 적재 (JSON 스키마 검증 포함)
python C:\Data\rank4_studio\agent_bridge.py enqueue --input C:\Data\rank4_studio\data\draft_batch.json

# 4-c) 미반영 1줄평 원본 + 현재 taste_playbook.md 번들 덤프 (단일 Diff 제안용)
python C:\Data\rank4_studio\agent_bridge.py dump-reviews --since-last-version

# 4-d) 인간 승인 후 taste_playbook.md 갱신 및 버전(vN -> vN+1) 스냅샷 기록
python C:\Data\rank4_studio\agent_bridge.py apply-playbook --file C:\Data\rank4_studio\data\proposed_playbook.md --note "압축 및 Pink Elephant 정제"
```

## Project Structure
```text
C:\Data\
├── Archive\
│   └── old_v4_heavy\              # 기존 algo_v4 통째 격리
├── 01_datasets\ ...               # [불변 코어 - 읽기 전용, kice2028_37/processed, mocks2022_250/processed 포함]
├── standards_distill\ ...         # [불변 코어 - 읽기 전용]
├── stage_b\canonical_item.py      # [불변 코어 - 읽기 전용]
└── rank4_studio\                  # [신규 백지 경량 폴더]
    ├── SPEC.md                    # 본 명세서
    ├── tasks\
    │   ├── plan.md                # 구현 계획
    │   └── todo.md                # 단계별 작업 체크리스트
    ├── core_store.py              # 불변 코어(DB·벡터·standardrefined·canonical_item·이미지 경로) 읽기 전용 로더 및 설정 저장소
    ├── server.py                  # 초경량 로컬 HTTP 서버 + REST API + 원본 이미지 안전 서빙
    ├── sampler.py                 # 동일 DCI + Block B/C 3단계 fallback + Active Sampling + 도너 선정
    ├── ranking.py                 # 동점 지원 Iterative Bradley-Terry + 버전별 AI 성적표 집계
    ├── schema_gate.py             # AI 문항 결정론적 JSON 스키마 검증 전용 (forbidden 제외)
    ├── agent_bridge.py            # Web Gemini / Antigravity 공용 헬퍼 스크립트
    ├── web\
    │   └── index.html             # 단일 파일 Roguelike 블라인드 4카드 UI + Chrome 스타일 ←/→ + 🕘 방문기록 + 리더보드/성적표 + ⚙️ 설정 탭 + 알림 배너
    ├── data\                      # [HTML <-> Web Gemini / Antigravity 공용 상태 파일]
    │   ├── settings.json          # UI 설정 탭에서 조정하는 임계치·토글 영속 저장
    │   ├── sessions.jsonl         # 완료·건너뛴 세션 로그 (append-only, 제출 후 불변)
    │   ├── post_reveal_notes.jsonl# 제출 후 [공개 후 메모] 분리 저장 (append-only)
    │   ├── raw_reviews.jsonl      # 인간 1줄평 원본 영구 백업 (append-only, 절대 수정 금지)
    │   ├── flagged_items.jsonl    # [텍스트/그림 설명 부족 신고] 누적 로그
    │   ├── ai_queue.json          # 사전 페어링된 [AI 1문항 + 기출 3문항 ID] 대기열
    │   ├── taste_playbook.md      # 현재 활성 취향 지침 (인간 승인 시에만 갱신)
    │   └── playbook_history\      # 승인된 버전별 스냅샷 (v1.md, v2.md, ...)
    └── tests\
        ├── test_core_loader.py    # 불변 코어 로더, 이미지 경로 해석 및 settings.json 원자적 읽기/쓰기 검증
        ├── test_sampler.py        # 3단계 fallback, Active Sampling, 도너/평가군 분리 검증
        ├── test_ranking.py        # 동점 Bradley-Terry, 깃발 필터, 버전별 성적표 검증
        ├── test_schema_gate.py    # AI 문항 결정론적 스키마 게이트 검증
        ├── test_agent_bridge.py   # prepare-batch, enqueue, dump-reviews, apply-playbook 검증
        └── test_server_api.py     # 블라인드 누수 차단, 히스토리 API(미제출 403 차단), 설정 API 검증
```

## Core Architecture & Shared Data Contracts

### 1. 샘플링 규칙 (`sampler.py`)
- **모드**:
  - `past4` (순수 기출 4문항 — 초기 20~30세션 워밍업 및 상시 전환 가능)
  - `mixed31` (기출 3 + AI 1 — `ai_queue.json`에서 사전 페어링된 세트를 꺼내 4카드 무작위 셔플)
  - 수동 `DCI` 필터 선택 시 해당 `DCI` 내에서만 앵커 선택.
- **기출 4문항 / 평가군 3문항 체급 매칭 (`동일 DCI + Block B/C 유사도` 3단계 Fallback)**:
  1. **앵커 선택 (Active Sampling)**: 노출 0회 문항 최우선 → 이후 Bradley-Terry 점수 불확실성·근접 경합 문항 우선 (`settings.json`의 `reeval_ratio` 비율만큼 일관성 검증용 재등장 허용; 직전 `avoid_prev_sessions` 세션 문항 회피).
  2. **1차 Fallback**: 동일 `DCI` 내 `Block B/C` 코사인 유사도 상위 후보가 부족하면, 타 단원으로 넘어가지 않고 동일 `DCI` 내 차순위 유사도 문항으로 채운다.
  3. **2차 Fallback**: 해당 `DCI` 전체 기출이 4문항(또는 3문항) 미만인 희소 단원일 때만, 동일 교과(물·화·생·지) 내 `Block A+B+C` 통합 벡터 최근접 인접 단원 문항으로 부족한 자리만 보충한다.
  4. **3차 규칙**: 한 세션 내 중복 금지, 세션 간 재등장 허용.
- **AI 도너 선정 (동일 단원 도너 삭제)**:
  1. 평가군 기출 3문항을 먼저 확정하고 도너 후보에서 **완전 제외**한다.
  2. `standardrefined`(해당 `DCI` 전량) + **타 단원(`DCI`) `Block B/C` 유사 + 본인 Bradley-Terry 상위권 2문항**(`✕ 폐기급` 깃발 문항 제외, 미평가 구간은 `KICE → G2` 순 fallback)만 도너로 선정한다.

### 2. HTML 블라인드·동등성, Roguelike UX, 히스토리 라우팅 & 설정 탭 규칙 (`web/index.html` + `server.py`)
- **원본 이미지(`processedimages`) 해석 순서**:
  1. `unified_v4_287.db`의 문항 레코드에 저장된 이미지 경로 컬럼을 최우선 조회한다.
  2. 상대 경로이거나 파일명만 있는 경우 `settings.json`의 `processed_image_dirs`(`C:\Data\01_datasets\kice2028_37\processed`, `C:\Data\01_datasets\mocks2022_250\processed`)에서 해석해 제출 후 안전하게 서빙한다.
- **제출 전 API 응답 (`GET /api/session/next`)**:
  - **포함**: `session_id`, `mode`, 공통 `dci_label`, 4개 카드(`slot: A~D`, `canonical_item` 단일 렌더러 출력 텍스트·표·`[fig]` 건조체 설명·`<보기>`·선지 1~5, `answer_key`는 토글용으로만 제공).
  - **엄격히 제외(서버 레벨 화이트리스트 직렬화로 물리적 차단)**: `item_id`, `source_tier`(`KICE/G2/G1/AI`), `is_ai`, `processedimages` 경로, 기출 DB 메타(`Block A/B/C · SP · DCI`), AI 3항목 진단 비교.
  - **이미지 보안 게이트 (`GET /api/image/<session_id>/<slot>`)**:
    - `mixed31` (기출 3 + AI 1): 제출 완료 전 호출 시 HTTP 403 차단 (`🔒 원본 이미지` 잠금 유지), 제출 완료 후에만 원본 PNG 안전 서빙.
    - `past4` (순수 기출 4문항): 제출 전부터 `🖼️ 원본 이미지` 버튼/토글로 원본 PNG 즉시 열람 가능(출처·`item_id`·DB 메타는 제출 후 공개 유지).
  - **4카드 UI 완전 동등**: 제출 전 4장의 카드 시각적 중립성을 1px까지 동일하게 유지하며, 모든 카드에 `[정답 보기]` 토글(정답 번호만), `[원본 이미지(제출 후 공개)]` 잠금 버튼, 순위 선택(동점 `=` 지원), 선택적 `★ 명품` / `✕ 폐기급` 깃발, 선택형 1줄평 입력칸, `[텍스트/그림 설명 부족 신고]` 체크박스를 동일 배치한다.
  - **Roguelike / Arena 기반 저피로 블라인드 UX**:
    - 클릭-투-랭크(`1→2→3→4`) 및 동점(`=`) 토글로 마우스 클릭 수 최소화.
    - 카드 확대 인스펙트 모달 및 2카드 나란히 비교 모드 지원.
    - 키보드 단축키: `1~4`(카드 선택/랭크), `A`(정답 토글), `S`(건너뛰기), `X`(확대/비교 닫기), `Enter`(제출), `Alt+←/→`(히스토리 이동), `Ctrl+H`(`🕘 방문기록` 탭).
    - 상단 슬림 진행 HUD: 누적 세션 수, 기출 커버리지(287문항 중 노출 비율), 다음 `taste_playbook.md` 갱신 알림까지 남은 1줄평 카운트다운 표시.
    - 제출 직후 카드 오픈(Reveal) 연출과 함께 출처·원본 PNG·메타·AI 3항목 진단 공개.
  - **제출 전 가벼운 경고**: `empty_review_warning=true`일 때 1줄평이 비어 있으면 차단하지 않고 1회 확인 경고만 표시; `[이 세션 건너뛰기]`(`POST /api/session/skip`) 클릭 시 통계 제외 후 로그만 기록.
- **제출 직후 공개 응답 (`POST /api/session/submit`)**:
  - 블라인드 순위·동점·깃발·1줄평을 `sessions.jsonl` / `raw_reviews.jsonl`에 즉시 불변 저장(수정 불가 잠금).
  - 공개 payload 반환: 출처(`KICE/G2/G1/AI`), `processedimages` 이미지 URL(AI 문항은 "AI 생성 문항 — 원본 이미지 없음" 표시), 기출 DB 메타(`Block A/B/C · SP · DCI`), AI 문항의 초경량 3항목 진단 비교(`hops · reasoning_type · stimulus_type`: Author 의도 vs Blind-Solve 예측), 별도 선택형 `[공개 후 메모]` 입력칸 활성화(`POST /api/session/post-note` → `post_reveal_notes.jsonl`).
- **Chrome 스타일 해시 라우팅 & `🕘 방문기록(Run History)`**:
  - 해시 라우팅(`#/play`, `#/history`, `#/history/<session_id>`, `#/leaderboard`, `#/settings`)으로 브라우저 뒤로가기/앞으로가기·마우스 사이드 버튼·`Alt+←/→`·앱 상단 `←/→` 버튼을 1:1 동기화한다.
  - 평가 도중 과거 공개 화면·방문기록·리더보드·설정 탭을 열람하고 돌아와도 진행 중인 블라인드 4카드와 입력 초안을 별도 메모리 슬롯에 보존한다.
  - `GET /api/history`: 완료·건너뛴 세션 타임라인을 최신순 반환하며 모드·`DCI`·깃발·AI 포함·건너뜀 필터 및 텍스트 검색을 지원한다.
  - `GET /api/history/<session_id>`: 제출 완료 세션의 읽기 전용 공개 상세(원본 PNG 확대, 출처, 내 순위, 1줄평, AI 3항목 진단, 공개 후 메모 목록)만 반환하며, 미제출 활성 세션 ID 요청 시 HTTP 403(존재하지 않는 ID는 404)으로 블라인드 우회 노출을 차단한다. 과거 세션의 블라인드 순위·1줄평은 불변을 유지하고 `[공개 후 메모]` 추가만 허용한다.
- **⚙️ 설정 탭 (`data/settings.json` + `GET/POST /api/settings`)**:
  - 모든 세부 숫자 임계치와 토글을 UI에서 즉시 조정·저장한다:
    - `ai_queue_low_threshold` (기본 `1`): AI 대기열 보충 알림 기준
    - `review_nudge_threshold` (기본 `12`): 미반영 1줄평 취향 지침 업데이트 알림 기준
    - `ai_batch_size` (기본 `4`): 알림 복사 문구에 들어갈 소배치 생성 개수
    - `reeval_ratio` (기본 `0.15`): Active Sampling 재등장 비율
    - `avoid_prev_sessions` (기본 `1`): 직전 N세션 연속 노출 회피 수
    - `empty_review_warning` (기본 `true`): 1줄평 미입력 제출 전 경고 토글
    - `default_mode` (기본 `"past4"`): 기본 시작 모드 (`"past4"` / `"mixed31"`)
    - `processed_image_dirs` (기본 `["C:\\Data\\01_datasets\\kice2028_37\\processed", "C:\\Data\\01_datasets\\mocks2022_250\\processed"]`)
- **채팅창 안내 알림 배너 (`index.html` 상단)**:
  - `ai_queue.json` 잔여 ≤ `ai_queue_low_threshold`(또는 `mixed31` 선택 시 비어 있음) → Web Gemini / Antigravity용 소배치 보충 요청 문구 + `[복사]` 버튼.
  - 마지막 플레이북 승인 이후 신규 1줄평 ≥ `review_nudge_threshold` → Web Gemini / Antigravity용 단일 Diff 제안 요청 문구 + `[복사]` 버튼.

### 3. AI 문항 검증 및 취향 지침 갱신 규칙 (Web Gemini / Antigravity 측)
- **결정론적 코드 체크 (`schema_gate.py`)**: 필수 키, 5지선다, 유효 정답 인덱스, `canonical_item` 직렬화 가능 여부만 검사 (`forbidden` 체크 금지).
- **1-Shot LLM Blind-Solve**: 정답 유일성·일치 여부 + 모호성 0건 + `standardrefined`의 `forbidden` 교과 이탈 여부를 판정하며, 초경량 3항목(`hops`, `reasoning_type`, `stimulus_type`)을 예측 기록한다. **Author 의도 vs Blind-Solve 3항목 불일치 시 절대 반환·재생성하지 않는다.**
- **취향 지침 (`taste_playbook.md`)**: 원본 `raw_reviews.jsonl`은 영구 백업하고 백그라운드 자동 전처리는 두지 않는다. 채팅창에서 지시문화·중복 압축·망각·Pink Elephant·bloat 정리를 **단일 Diff**로 제안하고 인간 승인 시에만 `apply-playbook`으로 반영하며 버전(`v1 → v2`)을 올린다.

## Code Style
- Python 타입 힌트 + `dataclass`, 모든 상태 파일 쓰기는 임시 파일 후 `os.replace` 또는 append-only로 원자성 보장.
- 함수·파일명은 `snake_case`, 상수는 `UPPER_SNAKE_CASE`, HTML/JS는 의존성 없는 순수 모듈 패턴 유지.

```python
from dataclasses import dataclass
from pathlib import Path
import json, os

@dataclass(frozen=True)
class RawReviewRecord:
    session_id: str
    slot: str
    item_id: str
    is_ai: bool
    rank: float  # 동점 시 평균 등수 (예: 2.5)
    flag: str | None  # "gem" | "trash" | None
    review_text: str
    created_at: str

def save_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
```

## Testing Strategy
- **Framework**: `pytest` (`C:\Data\rank4_studio\tests\`)
- **핵심 검증 항목**:
  1. **코어 로더 & 설정 테스트 (`test_core_loader.py`)**: 287문항 DB·`fair_vectors_v3_287.json`·`standardrefined`·`canonical_item` 로드, 원본 PNG 경로 해석(DB 우선 + `processed` 2곳 fallback), `settings.json` 원자적 읽기/쓰기 검증.
  2. **샘플러 3단계 Fallback & 분리 테스트 (`test_sampler.py`)**: 22개 전 `DCI` 4문항 생성, 희소 `DCI`(<4문항)에서 동일 교과 `Block A+B+C` 보충 동작, 노출 0회 우선·직전 세션 회피, 도너 2개와 평가군 3문항 교집합이 공집합(`set()`)임 검증, `✕ 폐기급` 문항의 도너 제외 검증.
  3. **랭킹 & 성적표 테스트 (`test_ranking.py`)**: 동점(`A=B`) 입력의 0.5승 처리 및 Iterative Bradley-Terry 수렴, 건너뛴 세션 제외, `prompt_version`/`model_id`별 AI 평균 등수·1~2등 진입률·기출 격파율 산출 정확성 검증.
  4. **블라인드 무결성, 히스토리 & 설정 API 테스트 (`test_server_api.py`)**: `/api/session/next` 응답 JSON 어디에도 `item_id`, `KICE/G2/G1`, `is_ai`, `processedimages` 경로, `Block B/C` 메타가 포함되지 않음을 단언(assert); 제출 전 `/api/image/...` 및 `/api/history/<active_session_id>` 호출 시 HTTP 403 차단; 제출 후 공개·방문기록 필터/재열람·`[공개 후 메모]`·`/api/settings` 영속 반영 검증.
  5. **스키마 게이트 & 브리지 테스트 (`test_schema_gate.py`, `test_agent_bridge.py`)**: 누락 필드·잘못된 선지 수 거부, 정상 AI 문항 통과, `prepare-batch` → `enqueue` → `dump-reviews` → `apply-playbook` 전 흐름 검증.

## Boundaries
- **Always**:
  - 불변 코어(`unified_v4_287.db`, `standardrefined`, `fair_vectors_v3_287.json`, `canonical_item.py`, `processed` 이미지 폴더)는 읽기 전용으로만 접근한다.
  - `raw_reviews.jsonl`, `sessions.jsonl`, `post_reveal_notes.jsonl`은 append-only로 영구 보존한다.
  - 제출 전 API 응답에서 출처·이미지 경로·메타·AI 여부를 서버 단에서 물리적으로 제거하고, 미제출 세션의 이미지/히스토리 상세 접근은 HTTP 403으로 차단한다.
  - 코드 변경 후 `pytest C:\Data\rank4_studio\tests -q` 전수 통과를 확인한다.
- **Ask first**:
  - `taste_playbook.md`의 압축·생략·망각·Pink Elephant·bloat 정리 반영 (반드시 단일 Diff 제시 후 인간 승인).
  - 공유 파일(`sessions.jsonl`, `ai_queue.json`) 스키마 변경 또는 외부 Python/JS 패키지 추가.
  - `C:\Data\algo_v4\`를 `C:\Data\Archive\old_v4_heavy\`로 이동하는 파일시스템 작업 실행 전 확인.
- **Never**:
  - HTML/로컬 서버 내부에서 LLM API를 직접 호출하지 않는다.
  - `Author 의도 vs Blind-Solve 3항목` 불일치를 이유로 AI 문항을 반환·재생성하지 않는다.
  - 제출 완료된 세션의 블라인드 순위·1줄평을 사후 수정·덮어쓰기하지 않는다.
  - 구 `algo_v4/`의 MOO·CMMD·DSG·스위스 아레나 코드를 `rank4_studio/`로 복사·재활용하지 않는다.

## Success Criteria
- `server.py` 기동 후 브라우저에서 `http://127.0.0.1:8765` 접속 시 **1초 이내** 4문항 블라인드 카드가 로드되고, 제출 전 네트워크 응답에 출처·AI 여부·원본 이미지 경로·세부 메타가 0건 포함되며 제출 전 이미지/히스토리 우회 요청은 HTTP 403으로 차단된다.
- 순수 기출 4문항(`past4`)과 AI 혼합(`mixed31`) 모드를 UI에서 즉시 전환할 수 있고, `mixed31`은 `ai_queue.json`에서 0초 로딩된다.
- Roguelike 클릭-투-랭크(`1→2→3→4`), 동점(`=`), `★ 명품 / ✕ 폐기급` 깃발, 카드 확대 인스펙트(2카드 비교), 키보드 단축키, 슬림 진행 HUD, 선택형 1줄평(빈칸 시 설정에 따라 경고 후 제출 가능), `[이 세션 건너뛰기]`, `[텍스트/그림 설명 부족 신고]`, 제출 후 Reveal 공개 화면 + `[공개 후 메모]`가 모두 정상 동작·기록된다.
- Chrome 자체 뒤로가기/앞으로가기 및 앱 상단 `←/→` 버튼, `🕘 방문기록(Run History)` 탭 필터·검색·읽기 전용 재열람을 오가도 진행 중인 블라인드 세션 상태가 유실되지 않는다.
- `⚙️ 설정` 탭에서 임계치·토글을 바꾸면 `data/settings.json`에 즉시 저장되고 상단 알림 배너 및 샘플러 동작에 바로 반영된다.
- `agent_bridge.py`로 생성한 `ai_queue.json` 세트의 도너 2개와 평가군 기출 3문항이 100% 비중복이며, `pytest` 전수 테스트가 통과한다.

## Out of Scope (Deferred)
- HTML 내부 직접 LLM API 호출 및 인앱 프롬프트 Diff 편집기 (구현 복잡도·유지보수 부담으로 Web Gemini / Antigravity에 위임)
- Auto-DSG 6문항 자동 채점 (인간 4문항 블라인드 랭킹으로 대체)
- 839D / TF-IDF CMMD 분포 거리 계산 (과잉 자동 지표 제거)
- Stage 2 LLM 스위스 아레나 및 8D 목적함수·4D 파레토·Hypervolume MOO 엔진 (버전별 단순 블라인드 성적표로 대체)
- AI 문항 19D `Block B/C` 태깅 및 메타 불일치 재생성 반환 (비용 증가 및 쉬운 문항 도망 방지)
- 인간 취향 기반 자동 LLM 평가기(Judge) 파인튜닝·일치도 학습 (충분한 1줄평·선호 데이터 축적 이후 V2 검토)

## Open Questions
- 없음 (전 항목 해결 완료; `unified_v4_287.db`의 정확한 이미지 경로 컬럼명 확인은 Task 1 첫 단계에서 수행).
