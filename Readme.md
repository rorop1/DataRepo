# 2028 통합과학 문항 생성·평가 워크스페이스 (`Rank4 Studio`)

2022 개정 통합과학(1·2) 교육과정과 287문항 기출 DB(`unified_v4_287.db`, `v4_block_abc_839d`)를 읽기 전용 불변 코어로 두고, 로컬 4문항 블라인드 서열화·선호 학습 도구 **`Rank4 Studio`**(`rank4_studio/`)와 채팅 에이전트(Web Gemini MCP / Antigravity) 협업으로 문항을 생성·검증·진화시킵니다.

## 현재 활성 아키텍처 (`rank4_studio/`)

- **로컬 4문항 블라인드 서열화 도구 (LLM API 호출 0회):** `rank4_studio/start_rank4_studio.bat`로 로컬 서버(`127.0.0.1:8765`)와 Chrome UI 실행.
  - `past4` (기출 4문항 워밍업, 제출 전 원본 PNG 열람 허용) · `mixed31` (사전 페어링된 `[AI 1 + 기출 3]`, 제출 전 이미지 403 잠금 + 5키 화이트리스트 블라인드 렌더러).
  - 동일 `DCI` + `Block B/C` 3단계 폴백 + Active Sampling, 동점(`=`) 0.5승 지원 연결 컴포넌트별 Iterative Bradley-Terry, 버전/모델별 AI 성적표.
- **에이전트 브리지 (`rank4_studio/agent_bridge.py`):** 공유 디스크 파일(`rank4_studio/data/`)을 통해 `prepare-batch` → 1-Shot LLM 생성 + Blind-Solve 검증 → `enqueue` → `dump-reviews` → 단일 Diff 승인(`apply-playbook`, `vN → vN+1`) 폐루프 운영.
- **상세 명세 및 실행 계획:** [`rank4_studio/SPEC.md`](file:///C:/Data/rank4_studio/SPEC.md) · [`rank4_studio/tasks/plan.md`](file:///C:/Data/rank4_studio/tasks/plan.md) · [`rank4_studio/tasks/todo.md`](file:///C:/Data/rank4_studio/tasks/todo.md)

## 핵심 자산 인벤토리

### 루트 문서
- [`handoff.md`](file:///C:/Data/handoff.md): 최신 완료 상태, 287문항 감사·클러스터 기준선 및 다음 세션 가이드
- [`SPEC.md`](file:///C:/Data/SPEC.md): (역사적 기준선) V3 2축 매트릭스(`Block A × SP`) 설계 명세 — 현재 활성 명세는 `rank4_studio/SPEC.md`

### 불변 코어 (Read-Only, `rank4_studio` 직접 참조)
- [`03_vectors/unified_v4_287.db`](file:///C:/Data/03_vectors/unified_v4_287.db) · [`fair_vectors_v3_287.json`](file:///C:/Data/03_vectors/fair_vectors_v3_287.json): 287문항 정제 원문·`standards_enriched` 기반 슬림 통합 벡터 DB (`3.20 MB`, v3 대비 `-39.46%`, `block_a/b/c_json` 런타임 결합, 육안 검수 프리뷰: `02_curriculum/standards/preview_v4/`, 원본 PNG: `01_datasets/kice2028_37/processed/`, `01_datasets/mocks2022_250/processed/`)
- [`standards_distill/standards_tiered_31_llm_refined.json`](file:///C:/Data/standards_distill/standards_tiered_31_llm_refined.json): (참고·보관용) 31개 성취기준 Coverage-Tiered LLM 강정제 스펙 (활성 `rank4_studio`는 `unified_v4_287.db`의 `standards` 테이블 직접 조회)
- [`stage_b/canonical_item.py`](file:///C:/Data/stage_b/canonical_item.py): 단일 무손실 문항 직렬화 모듈 (회귀 테스트: `tests/test_canonical_item.py`)

### 참조용 확정 마스터 및 유틸리티
- **행 축 (`Block A`, `K=22`):** `block_a_prime_eval/block_a_final_clusters.json` · `block_a_centroids_k22_h3.json`, `retag_pilot/retagged_287_v23.json`
- **열 축 (`SP`, `K=11`):** `sp_eval/sp_final_clusters.json` · `sp_centroids.json` · `dci_x_sp_matrix.md`/`.json`, `block_bc_audit/master_287_v3_19d.json` · `phase3_schema_v3.md`
- **벡터 조회 유틸:** `vector_toolkit/abc_query.py` · `vector_recipes.json` · `vector_guide.md`
- **교육과정·참고 자료:** `02_curriculum/` (Read-Only 원천 교과서·성취기준), `04_docs_refs/`

### 아카이브 (`Archive/`, Git 미추적)
- 구세대 파이프라인 및 중간 실험·배치 산출물은 `Archive/` 하위에 격리 보관 (`old_v32/`, `old_v4_heavy/`, `standards_distill_history/`, `block_bc_audit_history/`, `sp_eval_history/`, `retag_pilot_history/`, `audit_287_tmp_20261213/` 등).
