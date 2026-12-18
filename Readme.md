# 2028 통합과학 문항 생성·평가 워크스페이스

> **LLM 진입 규칙 (Start Here):** 기출 검색·성취기준 조회·변형/융합 출제는 DB를 직접 SQL 쿼리하지 말고 **`vector_toolkit/00_README.md`** 안내에 따라 **`vector_toolkit/llm_search.py` CLI**를 사용하세요.

2022 개정 통합과학(1·2) 287문항 기출 DB([`vector_toolkit/data/unified_v4_287.db`](file:///C:/Workspace/vector_toolkit/data/unified_v4_287.db))를 Read-Only SSOT로 두고, **`vector_toolkit` (LLM 검색·출제 CLI + 4문항 시각 탐색기)** 를 운영합니다.

## 활성 구성

- **벡터·DB·LLM CLI & 4문항 시각 탐색기:** [`vector_toolkit/00_README.md`](file:///C:/Workspace/vector_toolkit/00_README.md) · [`llm_search.py`](file:///C:/Workspace/vector_toolkit/llm_search.py) · [`v4_search.py`](file:///C:/Workspace/vector_toolkit/v4_search.py) · [`viewer.bat`](file:///C:/Workspace/vector_toolkit/viewer.bat) ([`viewer_server.py`](file:///C:/Workspace/vector_toolkit/viewer_server.py) · [`viewer_tui.py`](file:///C:/Workspace/vector_toolkit/viewer_tui.py)) · [`vector_recipes.json`](file:///C:/Workspace/vector_toolkit/vector_recipes.json) · Read-Only DB/원천 [`vector_toolkit/data/`](file:///C:/Workspace/vector_toolkit/data/README.md)
- **문항 출제 작업 공간:** [`aiglab/`](file:///C:/Workspace/aiglab/README.md) (생성 문항 초안·출제 기록 전용)
- **원천 코퍼스 (`corpus/`):** `corpus/datasets/` (기출 PNG·원본 JSON), `corpus/curriculum/standards/preview_v4/`
- **운영 문서·테스트:** [`docs/git_tracking_policy.md`](file:///C:/Workspace/docs/git_tracking_policy.md) · `tests/` (`pytest tests -q`)
- **아카이브 (Git 미추적):** `Archive/` (구 `rank4_studio` 포함)
