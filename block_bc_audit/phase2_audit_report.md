# Phase 2 (v2): Phase 1 반영 재감사 및 65문항 통합 Systematic Bias Matrix

- **v2 신규 블라인드 표본:** **35문항** (Phase 1 외눈박이 경보 14/14행 100% + CA 14/14 100% + Phase 1 로컬 이상치×규칙모순 10건)
- **누적 블라인드 감사 커버리지 (v1 30 + v2 35):** **65문항 / 287문항 (22.6%)**

## 1. v2 계층별 불일치율 (코어 vs 이상치·규칙모순)

| 계층 (Stratum) | n | Pattern 일치 | Hops 일치 | Block B 1개 이상 차이 | Multi-Synth 일치 | Demand QC 일치 | Demand CP 일치 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `A_P1_ALARM_CORE` | 14 | 78.6% | 92.9% | 7.1% | 78.6% | 85.7% | 100.0% |
| `B_CA_CORE_OVERSAT` | 11 | 72.7% | 90.9% | 36.4% | 81.8% | 90.9% | 90.9% |
| `C_OUTLIER_RULE` | 10 | 80.0% | 100.0% | 10.0% | 90.0% | 70.0% | 70.0% |

## 2. 통합 65문항 Systematic Bias Matrix (v1 30 + v2 35)

- **`primary_pattern_4way` 일치도:** `77.1%` (v2, $\kappa=0.594$) / **`83.1%`** (통합 65건, $\kappa=0.673$)
- **`reasoning_hops` 일치도:** `94.3%` (v2, $\kappa=0.897$) / **`92.3%`** (통합 65건, $\kappa=0.862$)

### 2.1 기존 `pat_concept` 내부 이질성 분해 (통합 65문항 중 기존 `concept` 문항)

| 블라인드 판정 하위 뼈대 | 문항 수 |
|---|---:|
| `concept_direct_recall` | 21 |
| `concept_entity_deduction` | 13 |
| `concept_causal_mechanism` | 4 |
| `concept_matching_puzzle` | 1 |

### 2.2 `primary_pattern_4way` 혼동 행렬 (통합 65건, 기존 → 블라인드)

| 기존 태그 | 블라인드 판정 분포 |
|---|---|
| `concept` | `concept`:39 |
| `data_trend` | `concept`:7, `data_trend`:5 |
| `inquiry_control` | `inquiry_control`:2, `data_trend`:1, `concept`:1 |
| `quant_calc` | `quant_calc`:8, `inquiry_control`:1, `concept`:1 |

### 2.3 Block B (11D) 태그별 일치도 및 과잉/누락 편향 (통합 65건)

| Block B 태그 | v2 일치율 | 통합 일치율 | 통합 $\kappa$ | 기존 활성 | 블라인드 활성 | 기존 과잉(+1) | 기존 누락(-1) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `fmt_table` | 97.1% | 98.5% | 0.965 | 22 | 21 | 1 | 0 |
| `is_numeric_table` | 94.3% | 96.9% | 0.898 | 13 | 11 | 2 | 0 |
| `fmt_graph` | 100.0% | 100.0% | 1.000 | 11 | 11 | 0 | 0 |
| `fmt_graph_complex` | 100.0% | 100.0% | 1.000 | 7 | 7 | 0 | 0 |
| `fmt_exp_setup` | 100.0% | 100.0% | 1.000 | 7 | 7 | 0 | 0 |
| `fmt_model_spatial` | 97.1% | 98.5% | 0.963 | 20 | 19 | 1 | 0 |
| `fmt_photo_illust` | 100.0% | 100.0% | 1.000 | 10 | 10 | 0 | 0 |
| `fmt_process_schema` | 94.3% | 96.9% | 0.904 | 12 | 14 | 0 | 2 |
| `fmt_passage` | 94.3% | 96.9% | 0.882 | 9 | 11 | 0 | 2 |
| `fmt_dialogue` | 100.0% | 100.0% | 1.000 | 7 | 7 | 0 | 0 |
| `has_same_type_multi_panel` | 94.3% | 95.4% | 0.867 | 16 | 13 | 3 | 0 |

### 2.4 Block C 이진·은닉 태그별 일치도 및 편향 (통합 65건)

| Block C 태그 | v2 일치율 | 통합 일치율 | 통합 $\kappa$ | 기존 활성 | 블라인드 활성 | 기존 과잉(+1) | 기존 누락(-1) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `solve_multi_synthesis` | 82.9% | 81.5% | 0.582 | 24 | 18 | 9 | 3 |
| `demand_quant_compare` | 82.9% | 86.2% | 0.728 | 36 | 27 | 9 | 0 |
| `demand_causal_predict` | 88.6% | 87.7% | 0.615 | 13 | 13 | 4 | 4 |
| `unk_entity_cnt` | 94.3% | 93.8% | 0.865 | 23 | 23 | 2 | 2 |
| `unk_value_cnt` | 97.1% | 98.5% | 0.925 | 8 | 7 | 1 | 0 |
| `unk_axis_cond_cnt` | 94.3% | 96.9% | 0.735 | 5 | 3 | 2 | 0 |
| `unk_relation_cnt` | 94.3% | 95.4% | 0.842 | 12 | 11 | 2 | 1 |

### 2.5 v2 35문항 불일치 상세 로그

| # | 문항 ID | 계층 | BA/CA | 기존 → 블라인드 | Block B 차이 | Block C 차이 |
|---:|---|---|---|---|---|---|
| 1 | `mock-2026-10-g1-10` | `B_CA_CORE_OVERSAT` | C04/CA_13 | `data_trend+h3` → `concept+h2` | - | pat:data_trend->concept, hops:3->2, demand_quant_compare:1->0 |
| 2 | `mock-2026-10-g2-21` | `A_P1_ALARM_CORE` | C03/CA_04 | `data_trend+h1` → `data_trend+h2` | - | hops:1->2, solve_multi_synthesis:1->0 |
| 3 | `mock-2026-06-g2-20` | `A_P1_ALARM_CORE` | C15/CA_08 | `concept+h2` → `concept+h2` | - | - |
| 4 | `mock-2026-10-g1-15` | `A_P1_ALARM_CORE` | C10/CA_01 | `concept+h2` → `concept+h2` | - | - |
| 5 | `kice-2028-sample-01` | `C_OUTLIER_RULE` | C09/CA_06 | `concept+h1` → `concept+h1` | - | unk_relation_cnt:1->0 |
| 6 | `mock-2025-06-g1-11` | `C_OUTLIER_RULE` | C11/CA_01 | `concept+h2` → `concept+h2` | - | demand_quant_compare:1->0 |
| 7 | `kice-2028-draft-05` | `B_CA_CORE_OVERSAT` | C07/CA_10 | `inquiry_control+h2` → `inquiry_control+h2` | fmt_model_spatial:1->0, fmt_process_schema:0->1, has_same_type_multi_panel:1->0 | solve_multi_synthesis:1->0, demand_causal_predict:1->0 |
| 8 | `mock-2026-09-g2-17` | `A_P1_ALARM_CORE` | C06/CA_09 | `quant_calc+h2` → `inquiry_control+h2` | - | pat:quant_calc->inquiry_control |
| 9 | `mock-2025-09-g1-01` | `A_P1_ALARM_CORE` | C02/CA_06 | `concept+h1` → `concept+h1` | fmt_table:1->0, is_numeric_table:1->0 | - |
| 10 | `mock-2026-10-g2-23` | `A_P1_ALARM_CORE` | C16/CA_09 | `quant_calc+h2` → `quant_calc+h2` | - | solve_multi_synthesis:1->0 |
| 11 | `kice-2028-draft-10` | `B_CA_CORE_OVERSAT` | C09/CA_05 | `concept+h2` → `concept+h2` | fmt_passage:0->1 | solve_multi_synthesis:0->1 |
| 12 | `kice-2028-sample-10` | `C_OUTLIER_RULE` | C06/CA_09 | `quant_calc+h2` → `quant_calc+h2` | - | - |
| 13 | `kice-2028-draft-01` | `B_CA_CORE_OVERSAT` | C02/CA_03 | `concept+h1` → `concept+h1` | is_numeric_table:1->0 | unk_value_cnt:1->0 |
| 14 | `kice-2028-sample-15` | `C_OUTLIER_RULE` | C01/CA_05 | `concept+h2` → `concept+h2` | - | demand_quant_compare:1->0, demand_causal_predict:0->1, unk_relation_cnt:0->1 |
| 15 | `mock-2025-09-g1-25` | `C_OUTLIER_RULE` | C09/CA_13 | `data_trend+h2` → `data_trend+h2` | - | solve_multi_synthesis:1->0, demand_causal_predict:0->1 |
| 16 | `mock-2026-03-g2-21` | `A_P1_ALARM_CORE` | C19/CA_02 | `concept+h1` → `concept+h1` | - | - |
| 17 | `mock-2026-09-g2-19` | `A_P1_ALARM_CORE` | C05/CA_10 | `inquiry_control+h2` → `data_trend+h2` | - | pat:inquiry_control->data_trend |
| 18 | `mock-2026-10-g1-16` | `A_P1_ALARM_CORE` | C21/CA_03 | `concept+h1` → `concept+h1` | - | - |
| 19 | `mock-2026-06-g1-03` | `C_OUTLIER_RULE` | C02/CA_09 | `quant_calc+h2` → `concept+h2` | - | pat:quant_calc->concept |
| 20 | `kice-2028-sample-21` | `C_OUTLIER_RULE` | C04/CA_04 | `data_trend+h3` → `concept+h3` | fmt_passage:0->1 | pat:data_trend->concept |
| 21 | `mock-2025-06-g1-22` | `A_P1_ALARM_CORE` | C01/CA_05 | `concept+h2` → `concept+h2` | - | - |
| 22 | `mock-2026-10-g2-05` | `B_CA_CORE_OVERSAT` | C09/CA_11 | `concept+h1` → `concept+h1` | - | - |
| 23 | `mock-2025-06-g1-01` | `C_OUTLIER_RULE` | C02/CA_06 | `concept+h1` → `concept+h1` | - | - |
| 24 | `mock-2026-06-g1-05` | `C_OUTLIER_RULE` | C17/CA_06 | `concept+h1` → `concept+h1` | - | - |
| 25 | `mock-2026-10-g2-25` | `A_P1_ALARM_CORE` | C18/CA_14 | `quant_calc+h3` → `quant_calc+h3` | - | - |
| 26 | `mock-2026-09-g1-13` | `A_P1_ALARM_CORE` | C12/CA_02 | `concept+h1` → `concept+h1` | - | demand_quant_compare:1->0 |
| 27 | `kice-2028-draft-08` | `B_CA_CORE_OVERSAT` | C06/CA_09 | `quant_calc+h2` → `quant_calc+h2` | - | - |
| 28 | `kice-2028-sample-04` | `B_CA_CORE_OVERSAT` | C12/CA_01 | `concept+h2` → `concept+h2` | - | - |
| 29 | `kice-2028-draft-03` | `B_CA_CORE_OVERSAT` | C20/CA_04 | `data_trend+h2` → `concept+h2` | - | pat:data_trend->concept, unk_entity_cnt:0->1, unk_axis_cond_cnt:1->0 |
| 30 | `kice-2028-sample-11` | `A_P1_ALARM_CORE` | C11/CA_01 | `concept+h2` → `concept+h2` | - | - |
| 31 | `mock-2026-09-g1-17` | `C_OUTLIER_RULE` | C20/CA_06 | `concept+h1` → `concept+h1` | - | demand_quant_compare:1->0, demand_causal_predict:1->0 |
| 32 | `kice-2028-sample-09` | `B_CA_CORE_OVERSAT` | C03/CA_04 | `data_trend+h3` → `data_trend+h3` | - | - |
| 33 | `mock-2025-10-g1-04` | `B_CA_CORE_OVERSAT` | C13/CA_12 | `concept+h1` → `concept+h1` | - | - |
| 34 | `mock-2026-10-g1-06` | `B_CA_CORE_OVERSAT` | C13/CA_07 | `data_trend+h2` → `concept+h2` | fmt_process_schema:0->1, has_same_type_multi_panel:1->0 | pat:data_trend->concept |
| 35 | `mock-2026-09-g2-21` | `A_P1_ALARM_CORE` | C08/CA_04 | `data_trend+h2` → `concept+h2` | - | pat:data_trend->concept, solve_multi_synthesis:1->0, demand_quant_compare:1->0, unk_entity_cnt:0->1, unk_axis_cond_cnt:1->0 |
