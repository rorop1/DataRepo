# 2028 통합과학 문항 생성기 (2축 매트릭스 HITL)

2022 개정 통합과학(1·2) 교육과정과 287문항 기출 DB를 **`Block A`(자연 내용 군집, 22행) × `CA`(자료·추론 구조 군집, 열)** 2축 매트릭스로 구조화하고, 대표 기출(Medoid)의 자료·추론 뼈대를 변형해 **HITL(Human-in-the-Loop)** 협업으로 신규 문항을 생성·검수합니다.

## 핵심 파이프라인 (V3 — Vector-Native 폐루프 HITL)

```text
[Block A × CA]      확정 Block A 22행 × 확정 CA 11열 (v3_839d 연속 벡터 + vector_toolkit/)
      │
      ▼
[Stage A V3 패키저]  3모드(refine/cross/bridge) + Anti-G1 보정 → generator/auditor 분리 + context_slices/(B1·B2·Audit) + human_brief.md(레시피 3안)
      │
      ▼  ◀── HITL #1: 추천 레시피 3안 중 선택 · 목표 DCI · 변형 축 확정
[Stage B1: 자료]     b1_scope_1to4.md(평탄화 1~4번) 1회 투입 → 자료 단독 생성 → CA 재투영 + audit_guards_5.md 사전 검수
      │
      ▼  ◀── HITL #2: 텔레메트리 + 수치·논리 일관성 검증·확정
[Stage B2: 발문·선지] b2_core_propositions.md(경량) → 발문·선지 생성 + 골디락스 유사도 밴드 검증
      │
      ▼
[Human Gate]         벡터 텔레메트리 카드 + 블라인드 4기준 검수 → 승인 문항 generated_pool/ 환류
```

## 핵심 문서 및 자산

### 루트 문서
- [`SPEC.md`](file:///C:/Data/SPEC.md): 2축 매트릭스(`Block A × CA`) 및 HITL 문항 생성 파이프라인 명세
- [`SPEC-algo-v32.md`](file:///C:/Data/SPEC-algo-v32.md): Algo V3.2 (`C13` MOO 승격, Goodhart 방어 게이트, Tiered 스펙 무절단 연결)
- [`handoff.md`](file:///C:/Data/handoff.md): 현재 확정 상태, MOO·Tiered 스펙 정제 요약 및 다음 세션 실행 계획

### 행 축 (`Block A`, 확정 완료)
- [`block_a_prime_eval/block_a_final_clusters.json`](file:///C:/Data/block_a_prime_eval/block_a_final_clusters.json): Primary `K=22` + Secondary 다중 연결 56건 확정 마스터
- [`block_a_prime_eval/block_a_centroids_k22_h3.json`](file:///C:/Data/block_a_prime_eval/block_a_centroids_k22_h3.json): 신규 문항 자동 배정용 22×820D 중심 벡터
- [`retag_pilot/retagged_287_v23.json`](file:///C:/Data/retag_pilot/retagged_287_v23.json): 287문항 성취기준·다중 교과 마스터

### 열 축 (`CA`, `K=11` 확정 완료)
- [`ca_eval/ca_final_clusters.json`](file:///C:/Data/ca_eval/ca_final_clusters.json): 확정 `CA` `K=11`(`E_G4_15_sphe_K11` + 91문항 LLM 전수조사 7건 패치, 추론 순도 100%)
- [`ca_eval/ca_centroids.json`](file:///C:/Data/ca_eval/ca_centroids.json): 신규 문항 자동 배정용 11×19D 중심 벡터 및 `projection_spec` (재투영 일치율 287/287)
- [`ca_eval/block_a_x_ca_matrix.md`](file:///C:/Data/ca_eval/block_a_x_ca_matrix.md) · [`.json`](file:///C:/Data/ca_eval/block_a_x_ca_matrix.json): `Block A(22행) × CA(11열)` 2축 교차 매트릭스 (밀집 39셀 · 희소 65셀 · 대표 Medoid)
- [`block_bc_audit/master_287_v3_19d.json`](file:///C:/Data/block_bc_audit/master_287_v3_19d.json): 287문항 통합 `v3_19d` 최종 마스터 (`INV-1~5` 0위반)
- [`block_bc_audit/phase3_schema_v3.md`](file:///C:/Data/block_bc_audit/phase3_schema_v3.md): **`v3_19d` (19D) 공식 스키마 및 `INV-1~5` 규격**

### 실행 도구 (`vector_toolkit/` · `stage_a/` · `stage_b/`)
- [`vector_toolkit/abc_query.py`](file:///C:/Data/vector_toolkit/abc_query.py) · [`vector_recipes.json`](file:///C:/Data/vector_toolkit/vector_recipes.json) · [`vector_guide.md`](file:///C:/Data/vector_toolkit/vector_guide.md): 7종 프리셋 조회, 수동 가중치 검색, `CA` 투영 CLI
- [`stage_a/stage_a_packager.py`](file:///C:/Data/stage_a/stage_a_packager.py): Stage A V3 패키저 (3모드 + Anti-G1 보정 + 중복 제거 경량 컨텍스트 + 타이밍별 슬라이스)
- [`stage_b/verify_draft.py`](file:///C:/Data/stage_b/verify_draft.py): Stage B1/B2 폐루프 텔레메트리 자동 검증기 (`INV-1~5`, `CA` 재투영, 골디락스 밴드, 텍스트 중복 검사)

### 원천 및 정제 성취기준 자산
- [`standards_distill/standards_tiered_31_llm_refined.json`](file:///C:/Data/standards_distill/standards_tiered_31_llm_refined.json): 31개 성취기준 Coverage-Tiered LLM 강정제 스펙 (`74.42%↓`, Tier 1~3 통일 `role` + `mode`, 파이프라인 기본 입력)
- [`02_curriculum/standards/standards_enriched.json`](file:///C:/Data/02_curriculum/standards/standards_enriched.json): 31개 성취기준 원천 마스터 (Read-Only)
- [`01_datasets/vectors/v3/unified_v3_287.db`](file:///C:/Data/01_datasets/vectors/v3/unified_v3_287.db): 287문항 `v3_839d` 통합 SQLite DB
