# 2028 통합과학 문항 생성기 (2축 매트릭스 HITL)

2022 개정 통합과학(1·2) 교육과정과 287문항 기출 DB를 **`Block A`(자연 내용 군집, 22행) × `CA'`(자료·추론 구조 군집, 열)** 2축 매트릭스로 구조화하고, 대표 기출(Medoid)의 자료·추론 뼈대를 변형해 **HITL(Human-in-the-Loop)** 협업으로 신규 문항을 생성·검수합니다.

## 핵심 파이프라인 (V2)

```text
[Block A × CA']      확정 Block A 22행(완료) × v3_19d 287문항 태깅·평가 완료(패치 후 Phase 5 진행)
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

### 열 축 (`v3_19d` → `CA'`, Phase 4 태깅·검증 완료 · 패치 승인 후 Phase 5 진입)
- [`block_bc_audit/phase3_schema_v3.md`](file:///C:/Data/block_bc_audit/phase3_schema_v3.md): **`v3_19d` (19D) 공식 스키마 및 `INV-1~5` 규격**
- [`block_bc_audit/phase35_code_hints_v3.py`](file:///C:/Data/block_bc_audit/phase35_code_hints_v3.py): 결정론적 구조 힌트 전처리 및 `INV-1~5` 후처리 모듈 (`AUTO_MULTI_PANEL` 패치 예정)
- [`block_bc_audit/master_287_v3_19d.json`](file:///C:/Data/block_bc_audit/master_287_v3_19d.json): 287문항 통합 `v3_19d` 마스터 (Gold 75 + Phase 4 `E4_A` 212)
- [`block_bc_audit/phase4_numeric_eval_report.md`](file:///C:/Data/block_bc_audit/phase4_numeric_eval_report.md): 7대 목적함수 정량 수치 평가 리포트 (`Composite 0.9080`)
- [`block_bc_audit/phase4_tiered_anomalies.md`](file:///C:/Data/block_bc_audit/phase4_tiered_anomalies.md): 212문항 중 100건 이상치 Tier 1/2/3 분류 리포트
- [`block_bc_audit/phase4_llm_eval/llm_eval_80_report.md`](file:///C:/Data/block_bc_audit/phase4_llm_eval/llm_eval_80_report.md): 80문항 독립 LLM 직접평가 리포트 (`OK 65 / MINOR 12 / ERROR 3`)

### 원천 자산 (Read-Only)
- [`02_curriculum/standards/standards_enriched.json`](file:///C:/Data/02_curriculum/standards/standards_enriched.json): 31개 성취기준 `generation_scope` / `audit_guards` / `core_propositions` / `ring_concepts`
- [`01_datasets/trends/outputs/standard_profiles.json`](file:///C:/Data/01_datasets/trends/outputs/standard_profiles.json): 31개 성취기준 출제경향성 프로파일
- [`01_datasets/vectors/v2/unified_v2_287.db`](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db): 287문항 통합 SQLite DB
