# SPEC: Rank4 Studio (`C:\Workspace\rank4_studio\`)

로컬 4문항 블라인드 서열화·선호 학습 UI(`127.0.0.1:8765`, LLM API 호출 0회) 및 채팅 에이전트 협업 브리지 명세입니다. (구 V1 초안은 `Archive/legacy_20261215/rank4_studio_SPEC_v1.md` 보관)

---

## 1. 기술 스택 및 불변 원천

- **런타임:** Python 3.12 표준 라이브러리(`http.server`, `sqlite3`, `json`) + `numpy` + 단일 SPA `web/index.html` (`allow_reuse_address = False`, `rank4_tui.bat`로 로컬 서버·모바일 Tailscale Funnel 제어).
- **Read-Only 코어:** `vector_toolkit/data/unified_v4_287.db` (`standards` 31 · `questions` 287 · `fair_vectors` 287), `vector_toolkit/vector_recipes.json`, `vector_toolkit/v4_search.py`, `rank4_studio/canonical_item.py`.
- **가변 상태 (`rank4_studio/data/`):** `sessions.jsonl`(append-only), `raw_reviews.jsonl`(append-only), `ai_queue.json`, `ai_archive.jsonl`, `taste_playbook.md`, `playbook_history.jsonl`, `pending_batch.json`, `settings.json`.

---

## 2. 평가 모드 및 UI 워크플로

| 모드 | 구성 | 제출 전 이미지 | 용도 |
| :--- | :--- | :---: | :--- |
| **`blind_search`** *(기본)* | 기출 4문항 탐색·부분 서열 | 원본 PNG 기본 표시 | 기출 탐색·복사 워크벤치 (BT 제외) |
| **`past4`** | 기출 4문항 워밍업 | 원본 PNG 기본 표시 | 개인 Bradley-Terry 서열·1줄평 누적 |
| **`mixed31`** | 사전 페어링 `[AI 1 + 기출 3]` | **403 잠금** (5키 텍스트 렌더) | 공정 블라인드 비교 및 AI 성적표 집계 |

- **카드 조작:** `1~4` 순위(동점 `=` 0.5승 지원), `긍정`/`부정`/`중립` 3칸 1줄평, 깃발·신고, **`유보`**(`POST /api/session/resume` + `#/resume/<sid>`로 재개).
- **복사 워크벤치:** 공개된 카드의 대상(`1·A`~`4·D`/`모두`)을 선택해 속성 블록(`question_text`, `item_id`, `dci_sp`, `block_a/b/c`, `standards_gen`, `standards_audit`) 또는 원클릭 **`🌱 Vector Seed 복사`**(`llm_search.py fusion-pack` 커맨드) 출력.

---

## 3. 샘플링 · 랭킹 · 에이전트 브리지

- **샘플러 (`sampler.py`):** 동일 `DCI` + `Block B/C` 코사인 유사도 기반 3단계 폴백(동일 DCI → 인접 DCI → 전체 풀), 최근 세션 회피, `mixed31` 생성 시 도너 문항과 평가 풀 분리.
- **랭킹 (`ranking.py`):** 연결 컴포넌트별 대칭 사전분포 Iterative Bradley-Terry (`blind_search`·`skipped` 제외), 버전/모델별 AI 승률·BT 성적표.
- **에이전트 브리지 (`agent_bridge.py`):**
  1. `prepare-batch --count N --dci AUTO|DCI_XX` → `pending_batch.json` (타깃 `standards_enriched` + 타 단원 도너 + `taste_playbook.md`).
  2. 외부 LLM에서 문항 생성 + 1-Shot Blind-Solve (초경량 3항목 `hops`, `reasoning_type`, `stimulus_type` 독립 예측 기록).
  3. `enqueue --input <file>` → `schema_gate.py` 구조 검증 후 `ai_queue.json` 적재.
  4. `dump-reviews --since-last-version` → `apply-playbook` (단일 Diff 승인 후 `taste_playbook.md` 버전 갱신).

---

## 4. 검증 기준

```powershell
pytest tests -q
```

- 단위·API·CDP 스모크 테스트 전원 통과 (`test_core_loader`, `test_sampler`, `test_ranking`, `test_schema_gate`, `test_agent_bridge`, `test_server_api`, `test_gui_smoke_cdp`).
