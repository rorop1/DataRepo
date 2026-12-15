# 2028 통합과학 문항 생성·평가 워크스페이스

2022 개정 통합과학(1·2) 287문항 기출 DB([`03_vectors/unified_v4_287.db`](file:///C:/Data/03_vectors/unified_v4_287.db))를 Read-Only SSOT로 두고, **Track 1 (LLM 검색·출제 CLI)** 와 **Track 2 (`Rank4 Studio` 블라인드 평가·복사 워크벤치)** 를 운영합니다.

## 활성 구성

- **상태·인계:** [`handoff.md`](file:///C:/Data/handoff.md)
- **Track 1 (LLM CLI · 벡터 엔진):** [`vector_toolkit/vector_guide.md`](file:///C:/Data/vector_toolkit/vector_guide.md) · [`v4_search.py`](file:///C:/Data/vector_toolkit/v4_search.py) · [`llm_search.py`](file:///C:/Data/vector_toolkit/llm_search.py) · [`vector_recipes.json`](file:///C:/Data/vector_toolkit/vector_recipes.json)
- **Track 2 (로컬 블라인드 평가 UI):** [`rank4_studio/SPEC.md`](file:///C:/Data/rank4_studio/SPEC.md) · `rank4_studio/start_rank4_studio.bat` · [`agent_bridge.py`](file:///C:/Data/rank4_studio/agent_bridge.py)
- **불변 코어 DB·중심 벡터:** [`03_vectors/unified_v4_287.db`](file:///C:/Data/03_vectors/unified_v4_287.db) (`standards` 31 · `questions` 287 · `fair_vectors` 287) · `03_vectors/centroids/` · `03_vectors/sources/standards_enriched.json` · [`03_vectors/README.md`](file:///C:/Data/03_vectors/README.md)
- **문항 직렬화:** [`stage_b/canonical_item.py`](file:///C:/Data/stage_b/canonical_item.py)
- **원천 자산:** `01_datasets/` (기출 PNG·원본 JSON), `02_curriculum/standards/preview_v4/`, `04_docs_refs/`
- **아카이브 (Git 미추적):** `Archive/`
