# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-12

## 1. 현재 확정 기준선

- **행 축 (`Block A`, 완료):**
  - 287문항 성취기준·다중 교과 마스터: `retag_pilot/retagged_287_v23.json`
  - 820D 벡터 반영 DB: `01_datasets/vectors/v2/unified_v2_287.db` (`fair_vectors_v2_287.json`)
  - 확정 클러스터(`K=22` Primary + 56건 Secondary): `block_a_prime_eval/block_a_final_clusters.json` (중심 벡터: `block_a_centroids_k22_h3.json`)
- **열 축 스키마 & 자동 태거 (`v3_19d` + `E4_A`, 확정 완료):**
  - **확정 스키마 (19D 고정):** `block_bc_audit/phase3_schema_v3.md` (`Block B' 8D` + `Block C' 11D`, 하드 불변식 `INV-1~5`)
  - **골드 앵커 (75문항):** `block_bc_audit/pilot_75_v3_master.json` (6-Shot 프로토타입: `block_bc_audit/phase35_bench/fewshot_6_anchors.json`)
  - **확정 코드 모듈:** `block_bc_audit/phase35_code_hints_v3.py` (`extract_code_hints_v3` 전처리 + `repair_prediction_v3` 후처리)
  - **확정 태깅 프롬프트:** **`E4_A`** (`TOPSIS 0.9381`, `O1_Pat=1.000`, `O2_BlockB=1.000`, `O3_Hops=1.000`, `O5_Inv=1.000`, `mask_mae=0.0208`, 19D 완전일치 22/24; 상세: `block_bc_audit/phase35_algo_moo_report.md`)

## 2. 다음 실행 계획

### [1순위] Phase 4: 나머지 212문항 `v3_19d` 전면 재태깅 (전체 287문항 마스터 완성)
- `phase3_schema_v3.md`, `phase35_code_hints_v3.py`, `fewshot_6_anchors.json` 및 **`E4_A` 프롬프트**로 `pilot_75_v3_master.json` 외 나머지 212문항을 블라인드 배치 태깅한다.
- `repair_prediction_v3`로 287문항 전체 `INV-1~5` 무결성 100%를 검증하고, 경계 플래그 문항만 HITL 검수해 287문항 `v3_19d` 마스터를 확정한다.

### [2순위] Phase 5: `v3_19d` 벡터 갱신 및 열 축(`CA'`) 클러스터 확정
- 확정된 287문항 `v3_19d` 마스터로 `fair_vectors_v2_287.json`과 `unified_v2_287.db`의 `Block B'·C'` 구간을 갱신한다.
- 핵심 추론·홉(`w_pat`, `w_hops`) 가중치를 강화하고 보조 복잡도 3차원(`b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking`) 가중치를 `0.0~0.3`으로 억제하는 서브가중치 MOO(`phase3_moo_validation_report.md` 참조)를 287문항 전체에 최적화해 최종 열 축(`CA'`)을 확정한다.

### [3순위] `Block A × CA'` Stage A CLI 프로토타입 & 1건 HITL 파일럿
- 확정 `Block A`(22행) × `CA'`(열) 2축 매트릭스 기반 Stage A CLI(`machine_context.json` + `human_brief.md`)를 구현한다.
- 대표 군집 1건으로 `HITL #1 → Stage B1 → HITL #2 → Stage B2 → Human Gate`를 5~8회 호출 이내로 완주 검증한다.

## 3. 운영 원칙
- `01_datasets/`, `02_curriculum/` 원천 자산은 Read-Only로 유지하고 신규 산출물은 별도 경로에 저장한다.
- 모든 파이프라인 설계는 [`SPEC.md`](file:///C:/Data/SPEC.md) V2 기준선을 따른다.
