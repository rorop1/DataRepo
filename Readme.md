# 2028 통합과학 문항 생성기 (2축 매트릭스 HITL)

2022 개정 통합과학(1·2) 교육과정과 287문항 기출 DB를 **`Block A'`(자연 내용 군집) × `CA_01~CA_14`(자료·추론 구조 군집)** 2축 매트릭스로 구조화하고, 좋은 기출 예시의 뼈대에서 변형·응용 문항을 **HITL(Human-in-the-Loop)** 협업으로 생성·검수하는 프로젝트입니다.

---

## 핵심 파이프라인 (V2)

```text
[Block A' × CA]      정제 TF-IDF + V2.3 재태깅 기반 자연 내용 군집(행) × CA_01~14(열) 매트릭스
      │
      ▼
[Stage A 패키저]     결정론적 CLI → 기계용(machine_context.json) + 인간용(human_brief.md) 분리 생성
      │
      ▼  ◀── HITL 개입 #1: 출발 기출 뼈대(Medoid)·목표 DCI·변형 축 확정
[Stage B1: 자료]     출발 뼈대를 새 맥락·변인으로 변형한 자족적 제시자료 단독 생성
      │
      ▼  ◀── HITL 개입 #2: 수치·논리 일관성 및 Scope Lock 검증·확정
[Stage B2: 발문·선지] 자료 필수(2~3홉) 발문 + 풀이 경로 기반 오답 메커니즘 선지 생성 (필요 시 B1 역조정)
      │
      ▼
[Human Gate]         인간 블라인드 검수 (변형 완성도 / 경계 준수 / 자료 필수 / 변별력)
```

---

## 현행 문서 및 핵심 자산

### 루트 문서 (V2 기준선)
- [`SPEC.md`](file:///C:/Data/SPEC.md): 2축 매트릭스(`Block A' × CA`) 및 기출 예시 기반 HITL 파이프라인 명세
- [`handoff.md`](file:///C:/Data/handoff.md): 현재 상태 및 다음 세션 실행 계획

### `Block A` 확정 클러스터 · 다중 연결 산출물 (`block_a_prime_eval/`)
- [`block_a_prime_eval/block_a_clusters_k22_h3.json`](file:///C:/Data/block_a_prime_eval/block_a_clusters_k22_h3.json): 6-목적 MOO 확정 Primary 클러스터 (`E06_Spec_nn15_k22` + `H3_HITL_4`, `K=22`)
- [`block_a_prime_eval/block_a_centroids_k22_h3.json`](file:///C:/Data/block_a_prime_eval/block_a_centroids_k22_h3.json): 신규 문항 자동 배정용 22×820D 동결 중심 벡터
- [`block_a_prime_eval/block_a_multiconnect_evo_gen2_g09.json`](file:///C:/Data/block_a_prime_eval/block_a_multiconnect_evo_gen2_g09.json): 순차 진화 MOO 다중 연결 TOPSIS 1위 (56건, F1 0.844)
- [`block_a_prime_eval/block_a_multiconnect_evo_gen2_g14.json`](file:///C:/Data/block_a_prime_eval/block_a_multiconnect_evo_gen2_g14.json): 순차 진화 MOO 다중 연결 오탐 0건 최적 (50건, 정밀도 100%)

### 287문항 재태깅 마스터 (`retag_pilot/`)
- [`retag_pilot/RETAG_PIPELINE_ALGO.md`](file:///C:/Data/retag_pilot/RETAG_PIPELINE_ALGO.md): 287문항 재태깅 파이프라인 V3.0 명세 및 V2.3 전수 검수 이력
- [`retag_pilot/retagged_287_v23.json`](file:///C:/Data/retag_pilot/retagged_287_v23.json): 287문항 V2.3 확정 성취기준·다중 교과 마스터

### 교육과정·기출 원천 자산 (Read-Only)
- [`02_curriculum/standards/standards_enriched.json`](file:///C:/Data/02_curriculum/standards/standards_enriched.json): 31개 성취기준 `generation_scope` / `audit_guards` / `core_propositions` / `ring_concepts`
- [`01_datasets/trends/outputs/standard_profiles.json`](file:///C:/Data/01_datasets/trends/outputs/standard_profiles.json): 31개 성취기준 출제경향성 프로파일
- [`01_datasets/trends/outputs/cluster_map.json`](file:///C:/Data/01_datasets/trends/outputs/cluster_map.json): 14개 자료·추론 구조 원형 클러스터 (`CA_01` ~ `CA_14`)
- [`01_datasets/vectors/v2/unified_v2_287.db`](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db): 287문항 통합 SQLite DB
