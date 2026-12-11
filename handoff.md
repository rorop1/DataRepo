# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-12 (Phase 4 212문항 전면 태깅 + 7대 목적함수 수치 평가 + 80문항 독립 LLM 직접평가 완료, 패치 반영 전 인간 승인 대기 상태)

---

## 1. 현재 확정 기준선 및 Phase 4 완료 현황

### 1.1 행 축 (`Block A`, 확정 완료)
- **성취기준·다중 교과 마스터 (287문항):** `retag_pilot/retagged_287_v23.json`
- **820D 벡터 반영 DB:** `01_datasets/vectors/v2/unified_v2_287.db` (`fair_vectors_v2_287.json`)
- **확정 클러스터 (`K=22` Primary + 56건 Secondary):** `block_a_prime_eval/block_a_final_clusters.json` (신규 배정용 중심 벡터: `block_a_centroids_k22_h3.json`)

### 1.2 열 축 스키마 & Phase 4 전면 태깅 완료 (`v3_19d` + `E4_A`)
- **확정 스키마 (19D 고정):** `block_bc_audit/phase3_schema_v3.md` (`Block B' 8D` + `Block C' 11D`, 하드 불변식 `INV-1~5`)
- **골드 앵커 (75문항):** `block_bc_audit/pilot_75_v3_master.json` (6-Shot 프로토타입: `block_bc_audit/phase35_bench/fewshot_6_anchors.json`)
- **Phase 4 212문항 전면 태깅 실행 완료 (9개 병렬 배치, `E4_A` 6-Point Self-Critique):**
  - 배치 준비: `block_bc_audit/phase4_prepare.py` → `block_bc_audit/phase4_batches/batch_01.txt ~ batch_09.txt` (KICE·모의고사 균등 분배, 배치당 23~24문항, `v3` 코드 힌트 포함)
  - 원시 태깅 결과: `block_bc_audit/phase4_runs/batch_01_raw.json ~ batch_09_raw.json` (212/212문항 누락·중복·골드 겹침 **0건**)
  - 병합·후처리 마스터 (패치 전 v1): **`block_bc_audit/master_287_v3_19d.json`** (`pilot_75` 골드 75 + Phase 4 `E4_A` 212 = **287문항**, `INV-1~5` 위반 **0/287**, Raw `INV-1~5` 위반 **0/212**)
  - 287문항 6대 추론 원형 분포 (패치 전): `direct_concept` 108(37.6%), `entity_matching` 81(28.2%), `causal_mech` 42(14.6%), `quant_calc` 25(8.7%), `data_trend` 18(6.3%), `inquiry_design` 13(4.5%).
  - 287문항 추론 홉 분포: `1홉` 105(36.6%), `2홉` 154(53.7%), `3홉` 28(9.8%).

---

## 2. Phase 4 2단계 검증 결과 (수치 평가 + 80문항 독립 LLM 직접평가)

### 2.1 1차 검증: 7대 목적함수 정량 수치 평가 (`phase4_numeric_eval.py` → `phase4_numeric_eval_report.md`)
- **종합 가중 점수 (Composite): `0.9080 / 1.0000`**
  - `O1_Inv_Structural`: **0.9481** (Raw `INV-1~5` 212/212 = 100%, 무보정 통과 190/212 = 89.6%; 보정 22건 전부 `AUTO_MULTI_PANEL`)
  - `O2_CodeHint_Alignment`: **0.9468** (고정밀 힌트 평균 F1=0.910, Gold75 대비 5개 힌트 캘리브레이션 격차 평균 0.016)
  - `O3_Dist_Consistency`: **0.9701** (`mocks2022` JSD 유사도 0.985, `kice2028` 0.926)
  - `O4_V2_Migration_Fidelity`: **0.9006** (`v2` 공유 시각 6축 평균 $\kappa=0.938$, `hops` $\kappa=0.734$, `v2 concept` 정합 분해율 99.3%)
  - `O5_Cluster_Quality`: **0.8164** (287문항 `E_G1_12` K=10: `Sil_cos=0.590`, `Pur_C6=0.976`, `R²=0.844`, `Bal=0.859`)
  - `O6_Orthogonality_A`: **0.7911** (`NMI(Block A, CA') = 0.209`)
  - `O7_Batch_Stability`: **0.9440** (9개 배치 동질성 $\chi^2$ 검정 5/5 통과; 단 `cross`가 $p=0.0600$으로 경계선 → 원인 파악 결과 `batch_04` 45.8% 고비율 vs `batch_05` 8.3% 저비율)

### 2.2 이상치 확장 계층화 (`phase4_tier_anomalies.py` → `phase4_tiered_anomalies.md`)
212문항을 비중복 3개 이상치 Tier(100건, 47.2%) + 청정군(112건, 52.8%)으로 구획:
- **Tier 1 (Critical, 17건):** 핵심 표상(`b_table/graph/exp_setup`) `v2↔v3` 충돌, `quant_calc`/`inquiry_control` 탈락, `concept→quant_calc` 급상승, KICE 고가치 변화군
- **Tier 2 (Systematic, 41건):** `v2 data_trend` 이동군(26), 보조 시각(`photo/model/process`) `v2↔v3` 불일치(14), 극단 `cross` 배치(`batch_04`·`05`) 경계(6)
- **Tier 3 (Borderline, 42건):** `hops` 1단계 이동(17), `AUTO_MULTI_PANEL` 보정(14), `mask`↔`v2 unk` 괴리(7), 단일 힌트 미스(6)

### 2.3 2차 검증: 80문항 독립 LLM 직접평가 (`phase4_llm_eval/llm_eval_80_report.md`)
- **표본 구성:** Tier 1 전수 17 + Tier 2 전수 41 + Tier 3 층화 14 + Clean 음성 대조군 8 = **총 80문항** (4개 병렬 독립 감사 배치)
- **전체 판정:** **OK 65건 (81.2%) · MINOR 12건 (15.0%) · ERROR 3건 (3.8%)**
  - **Tier 1 (17):** OK 13 / MINOR 3 / **ERROR 1**
  - **Tier 2 (41):** OK 34 / MINOR 5 / **ERROR 2**
  - **Tier 3 (14):** OK 10 / MINOR 4 / **ERROR 0**
  - **Clean 대조군 (8):** **OK 8 / 8 (100.0%)**
- **핵심 검증 결론:**
  1. `v2 data_trend` 26건 이동은 `data_trend` 과소 태깅 ERROR **0건**으로 정상 교정 판명. `hops`·`b_photo_illust` ERROR도 **0건**.
  2. **중요 코드 버그 발견 (`phase35_code_hints_v3.py` `AUTO_MULTI_PANEL`):** MINOR 12건 중 **10건**은 LLM 태깅 오류가 아니라 `repair_prediction_v3`의 `if len(core_b) >= 2 and "b_multi_panel" not in clean_b:` 강제 삽입 로직이 단일 표 셀 내부 소형 그림/단일 복합 그림에도 `b_multi_panel`을 오삽입한 것이 원인으로 확인됨.

### 2.4 미반영 수정 제안 목록 (다음 세션 시작 시 인간 확인 후 패치)
- **ERROR 3건:**
  1. `mock-2026-10-g1-24` (Tier 1, `batch_04`): `b_graph` 제거, `cross: 1 → 0` (태평양 등수온선 분포 지도는 `b_model_spatial`이며 발문에 (가)=평상시·(나)=엘니뇨 명시)
  2. `mock-2025-10-g1-23` (Tier 2, `batch_06`): `pat: c_pat_quant_calc → c_pat_causal_mech` (공식·비례 계산 없이 지시약 색·온도·액성 기반 정성 중화 메커니즘)
  3. `mock-2026-09-g1-08` (Tier 2, `batch_08`): `pat: c_pat_causal_mech → c_pat_entity_matching` (숫자 카드 6장 소거로 미지 원소 `W~Z` 특정 퍼즐형)
- **실질 MINOR 2건 (`mask` 보정):**
  4. `mock-2026-06-g2-01` (Tier 3): `mask: 0.0 → 0.5` (규산염 사면체 원소명 `ⓐ` 단일 은닉)
  5. `mock-2026-10-g2-18` (Tier 3): `mask: 0.0 → 0.5` (`(가)`/`(나)` 신속 항원·PCR 검사 단층 1:1 짝짓기)
- **코드 수정 권고 (`phase35_code_hints_v3.py`):**
  - `repair_prediction_v3`에서 `AUTO_MULTI_PANEL` 강제 삽입 로직 제거(또는 `cross == 1`일 때만 `INV-2`로 보정) 후, 22건의 `b_multi_panel`을 `E4_A` 원본 판정으로 복원.

---

## 3. 다음 독립 세션 실행 계획

### [1순위] Phase 4 패치 확정 & `master_287_v3_19d.json` 최종화
1. 위 **2.4절 수정 제안**(ERROR 3건 + 실질 MINOR 2건 + `AUTO_MULTI_PANEL` 버그 수정 및 22건 원본 복원)에 대한 인간 최종 승인을 받는다.
2. `phase35_code_hints_v3.py` 수정 → 패치 스크립트 적용 → `master_287_v3_19d.json` 재생성 및 `phase4_numeric_eval.py` 재실행으로 최종 `INV-1~5` 100% 및 7대 지표 갱신을 검증한다.

### [2순위] Phase 5: `v3_19d` 벡터 갱신 및 열 축(`CA'`) 클러스터 확정
- 확정된 287문항 `master_287_v3_19d.json`으로 `fair_vectors_v2_287.json`과 `unified_v2_287.db`의 `Block B'·C'` 구간을 갱신한다(단, 원천 DB 백업 또는 신규 버전 격리 원칙 준수).
- 핵심 추론·홉(`w_pat`, `w_hops`) 가중치를 강화하고 보조 복잡도 3차원(`b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking`) 가중치를 `0.0~0.3`으로 억제하는 서브가중치 MOO(`E_G1_12` 계열, `phase3_moo_validation_report.md` 참조)를 287문항 전체에 최적화해 최종 열 축(`CA'`)을 확정한다.

### [3순위] `Block A × CA'` Stage A CLI 프로토타입 & 1건 HITL 파일럿
- 확정 `Block A`(22행) × `CA'`(열) 2축 매트릭스 기반 Stage A CLI(`machine_context.json` + `human_brief.md`)를 구현한다.
- 대표 군집 1건으로 `HITL #1 → Stage B1 → HITL #2 → Stage B2 → Human Gate`를 5~8회 호출 이내로 완주 검증한다.

---

## 4. Phase 4 주요 산출물 인벤토리 (`C:\Data\block_bc_audit\`)

| 파일 경로 | 설명 |
|---|---|
| `master_287_v3_19d.json` | 287문항 통합 `v3_19d` 마스터 (Gold 75 + Phase 4 212, 패치 적용 전) |
| `phase4_prepare.py` · `phase4_batches/` | 212문항 9개 균등 배치 패킷(`batch_01~09.txt`) 및 메타/매니페스트 |
| `phase4_runs/batch_01~09_raw.json` | `E4_A` 9개 병렬 배치 원시 태깅 결과 |
| `phase4_merge_and_audit.py` · `phase4_audit_report.md` · `phase4_hitl_flags.json` | 후처리·병합 스크립트 및 1차 무결성 감사 리포트 |
| `phase4_numeric_eval.py` · `phase4_numeric_eval_report.md`/`.json` | 7대 목적함수(`O1~O7`) 정량 수치 평가 스크립트 및 결과 |
| `phase4_tier_anomalies.py` · `phase4_tiered_anomalies.md`/`.json` | 212문항 중 100건 이상치 Tier 1/2/3 계층화 분류 결과 |
| `phase4_prepare_llm_eval.py` · `phase4_llm_eval_summarize.py` | 80문항 독립 LLM 감사 패킷 생성 및 집계 스크립트 |
| `phase4_llm_eval/eval_batch_01~04_verdict.json` · `llm_eval_80_report.md`/`.json` | 80문항 독립 LLM 직접평가 원시 판정 및 종합 리포트 |

## 5. 운영 원칙
- `01_datasets/`, `02_curriculum/` 원천 자산은 Read-Only로 유지하고 신규 산출물은 별도 경로에 저장한다.
- 모든 파이프라인 설계는 [`SPEC.md`](file:///C:/Data/SPEC.md) V2 기준선과 `04_docs_refs/guides/git_tracking_policy.md`를 따른다.
