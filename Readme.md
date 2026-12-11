# 2028 통합과학 문항 생성기 (2축 매트릭스 HITL)

2022 개정 통합과학(1·2) 교육과정과 287문항 기출 DB를 **`Block A`(자연 내용 군집, 22행) × `CA'`(자료·추론 구조 군집, 열)** 2축 매트릭스로 구조화하고, 대표 기출(Medoid)의 자료·추론 뼈대를 변형해 **HITL(Human-in-the-Loop)** 협업으로 신규 문항을 생성·검수합니다.

## 핵심 파이프라인 (V2)

```text
[Block A × CA']      확정 Block A 22행 × 확정 CA' 11열 (242셀 2축 교차 매트릭스 확정 완료)
      │
      ▼
[Stage A 패키저]     결정론적 CLI → machine_context.json + human_brief.md 생성
      │
      ▼  ◀── HITL #1: 출발 기출 뼈대(Medoid)·목표 DCI·변형 축 확정
[Stage B1: 자료]     출발 뼈대를 새 맥락·변인으로 변형한 자족적 제시자료 단독 생성
      │
      ▼  ◀── HITL #2: 수치·논리 일관성 및 Scope Lock 검증·확정
[Stage B2: 발문·선지] 자료 필수(2~3홉) 발문 + 풀이 경로 기반 오답 메커니즘 선지 생성 (필요 시 B1 역조율)
      │
      ▼
[Human Gate]         블라인드 4기준 검수 (변형 완성도 / 경계 준수 / 자료 필수 / 변별력)
```

## 핵심 문서 및 자산

### 루트 문서
- [`SPEC.md`](file:///C:/Data/SPEC.md): 2축 매트릭스(`Block A × CA'`) 및 HITL 문항 생성 파이프라인 명세
- [`handoff.md`](file:///C:/Data/handoff.md): 현재 확정 상태, Phase 4 수치/LLM 평가 요약 및 다음 세션 실행 계획

### 행 축 (`Block A`, 확정 완료)
- [`block_a_prime_eval/block_a_final_clusters.json`](file:///C:/Data/block_a_prime_eval/block_a_final_clusters.json): Primary `K=22` + Secondary 다중 연결 56건 확정 마스터
- [`block_a_prime_eval/block_a_centroids_k22_h3.json`](file:///C:/Data/block_a_prime_eval/block_a_centroids_k22_h3.json): 신규 문항 자동 배정용 22×820D 중심 벡터
- [`retag_pilot/retagged_287_v23.json`](file:///C:/Data/retag_pilot/retagged_287_v23.json): 287문항 성취기준·다중 교과 마스터

### 열 축 (`CA'`, `K=11` 확정 완료)
- [`ca_prime_eval/ca_prime_final_clusters.json`](file:///C:/Data/ca_prime_eval/ca_prime_final_clusters.json): 확정 `CA'` `K=11`(`E_G4_15_sphe_K11` + 91문항 LLM 전수조사 7건 패치, 추론 순도 100%)
- [`ca_prime_eval/ca_prime_centroids.json`](file:///C:/Data/ca_prime_eval/ca_prime_centroids.json): 신규 문항 자동 배정용 11×19D 중심 벡터 및 `projection_spec` (재투영 일치율 287/287)
- [`ca_prime_eval/block_a_x_ca_prime_matrix.md`](file:///C:/Data/ca_prime_eval/block_a_x_ca_prime_matrix.md) · [`.json`](file:///C:/Data/ca_prime_eval/block_a_x_ca_prime_matrix.json): `Block A(22행) × CA'(11열)` 2축 교차 매트릭스 (밀집 39셀 · 희소 65셀 · 대표 Medoid)
- [`block_bc_audit/master_287_v3_19d.json`](file:///C:/Data/block_bc_audit/master_287_v3_19d.json): 287문항 통합 `v3_19d` 최종 마스터 (`INV-1~5` 0위반)
- [`block_bc_audit/phase3_schema_v3.md`](file:///C:/Data/block_bc_audit/phase3_schema_v3.md): **`v3_19d` (19D) 공식 스키마 및 `INV-1~5` 규격**

### 원천 자산 (Read-Only)
- [`02_curriculum/standards/standards_enriched.json`](file:///C:/Data/02_curriculum/standards/standards_enriched.json): 31개 성취기준 `generation_scope` / `audit_guards` / `core_propositions` / `ring_concepts`
- [`01_datasets/trends/outputs/standard_profiles.json`](file:///C:/Data/01_datasets/trends/outputs/standard_profiles.json): 31개 성취기준 출제경향성 프로파일
- [`01_datasets/vectors/v2/unified_v2_287.db`](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db): 287문항 통합 SQLite DB
