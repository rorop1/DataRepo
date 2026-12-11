# 2028 통합과학 문항 생성기 (Route A HITL)

2022 개정 교육과정(통합과학 1·2)과 기출 통합 DB를 기반으로, **개념·탐구 우선(Route A: DCI × SP)** 문항을 **HITL(Human-in-the-Loop)** 협업으로 생성·검수하는 프로젝트입니다.

---

## 핵심 파이프라인 (V1)

```text
[Scope Lock]         성취기준 허용/금지 경계(generation_scope / audit_guards) 잠금
      │
      ▼
[Stage A 패키저]     결정론적 CLI → 기계용(machine_context.json) + 인간용(human_brief.md) 분리 생성
      │
      ▼  ◀── HITL 개입 #1: 인간이 DCI×SP 조합·변인·비모방 조건 확정/수정
[Stage B1: 자료]     DCI×SP를 검증하는 자족적 자료(표·그래프·모형·지문·대화 등) 단독 생성
      │
      ▼  ◀── HITL 개입 #2: 수치·논리·경계 확인 및 자료 확정
[Stage B2: 발문·선지] 자료 의존(2~3홉) 발문 + 자료·풀이 경로 기반 오답 메커니즘 선지 생성 (필요 시 B1 역조정)
      │
      ▼
[Human Gate]         인간 블라인드 검수 (비모방 / 금지선 0위반 / 자료 필수 / 변별력)
```

---

## 현행 문서 및 핵심 자산

### 루트 문서 (V1 기준선)
- [`SPEC.md`](file:///C:/Data/SPEC.md): Route A (DCI × SP) HITL 파이프라인 및 Stage A 컨텍스트 패키저 명세
- [`handoff.md`](file:///C:/Data/handoff.md): 현재 상태 및 다음 세션 실행 계획

### 데이터·교육과정 자산 (Read-Only)
- [`02_curriculum/standards/standards_enriched.json`](file:///C:/Data/02_curriculum/standards/standards_enriched.json): 31개 성취기준 `generation_scope` / `audit_guards` / `core_indicators` / `ring_concepts`
- [`01_datasets/trends/outputs/standard_profiles.json`](file:///C:/Data/01_datasets/trends/outputs/standard_profiles.json): 31개 성취기준 출제경향성 프로파일
- [`01_datasets/trends/outputs/cluster_map.json`](file:///C:/Data/01_datasets/trends/outputs/cluster_map.json): 14개 문항 원형 클러스터 (`CA_01` ~ `CA_14`)
- [`01_datasets/vectors/v2/unified_v2_287.db`](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db): 287문항 통합 SQLite DB (`v_items_full`, `search_by_spec`, `search_knn`)

### 287문항 재태깅 자산 (`retag_pilot/`)
- [`retag_pilot/RETAG_PIPELINE_ALGO.md`](file:///C:/Data/retag_pilot/RETAG_PIPELINE_ALGO.md): 287문항 성취기준·교과 재태깅 파이프라인 명세 및 V2.3 전수 재검수 결과
- [`retag_pilot/retagged_287_v23.json`](file:///C:/Data/retag_pilot/retagged_287_v23.json): 287문항 V2.3 최종 재태깅 마스터본 (원천 DB 미수정, 격리 저장)
