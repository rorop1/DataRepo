# SP (`E_G4_15_sphe_K11`) 이상치 Tier 1 / 2 / 3 분류 리포트

- **대상**: 287문항 전체 (`SP_01~SP_11`)
- **분포**: **Tier 1 (Critical) 20건** · **Tier 2 (Boundary/Conflict) 29건** · **Tier 3 (Mild/Minority) 42건** · **Clean 196건 (68.3%)**

## 1. 열(`SP`)별 이상치 분포
| 열 ID | 레이블 | 총 문항 | Tier 1 | Tier 2 | Tier 3 | Clean |
|---|---|---:|---:|---:|---:|---:|
| `SP_01` | 인과·메커니즘 추론 (2~3홉) | 43 | 0 | 4 | 11 | 28 |
| `SP_02` | 직접 개념·지문/대화형 (1홉) | 36 | 0 | 0 | 13 | 23 |
| `SP_03` | 개체 매칭·표/복합형 (2홉) | 35 | 10 | 5 | 0 | 20 |
| `SP_04` | 개체 매칭·공간모형형 (2홉) | 35 | 0 | 2 | 0 | 33 |
| `SP_05` | 직접 개념·공간모형형 (1홉) | 30 | 6 | 7 | 0 | 17 |
| `SP_06` | 직접 개념·사진/표형 (1홉) | 25 | 4 | 0 | 0 | 21 |
| `SP_07` | 정량 계산·수치 추론 (2~3홉) | 23 | 0 | 6 | 6 | 11 |
| `SP_08` | 자료 경향·그래프 해석 (2~3홉) | 18 | 0 | 2 | 6 | 10 |
| `SP_09` | 직접 개념·과정도식형 (1홉) | 17 | 0 | 2 | 3 | 12 |
| `SP_10` | 탐구 설계·실험/표형 (2~3홉) | 13 | 0 | 1 | 2 | 10 |
| `SP_11` | 고난도 복합 개체 퍼즐 (3홉) | 12 | 0 | 0 | 1 | 11 |

## 2. Tier 1 — Critical (즉시 확인·주의 대상) (20건)
| 문항 ID | 행×열 (인접열) | sil(후보/고정) | margin | b7_sim | 원형/홉 | 표상 (`b_tags`) | 사유 |
|---|---|---:|---:|---:|---|---|---|
| `mock-2026-06-g1-16` | `DCI_04`×`SP_03` (`→SP_04`) | -0.348 / -0.160 | 0.007 | 0.65 | entity_matching (2홉) | table, model_spatial, text_narrative, multi_panel | `T1_NEG_SIL_CAND, T2_NEG_SIL_CANON, T2_TIGHT_MARGIN` |
| `mock-2025-10-g1-13` | `DCI_14`×`SP_06` (`→SP_02`) | -0.196 / -0.137 | 0.022 | 0.82 | direct_concept (1홉) | table, photo_illust, text_narrative, multi_panel | `T1_NEG_SIL_CAND, T2_NEG_SIL_CANON, T2_TIGHT_MARGIN` |
| `mock-2026-06-g2-06` | `DCI_02`×`SP_06` (`→SP_02`) | -0.196 / -0.137 | 0.022 | 0.82 | direct_concept (1홉) | table, photo_illust, text_narrative, multi_panel | `T1_NEG_SIL_CAND, T2_NEG_SIL_CANON, T2_TIGHT_MARGIN` |
| `mock-2025-09-g1-02` | `DCI_02`×`SP_05` (`→SP_02`) | -0.170 / -0.300 | 0.009 | 0.75 | direct_concept (1홉) | model_spatial, photo_illust, text_narrative | `T1_NEG_SIL_CAND, T2_NEG_SIL_CANON, T2_TIGHT_MARGIN` |
| `mock-2026-09-g1-03` | `DCI_19`×`SP_05` (`→SP_02`) | -0.169 / -0.141 | 0.009 | 0.75 | direct_concept (1홉) | model_spatial, photo_illust, text_narrative, multi_panel | `T1_NEG_SIL_CAND, T2_NEG_SIL_CANON, T2_TIGHT_MARGIN` |
| `mock-2026-09-g1-13` | `DCI_12`×`SP_05` (`→SP_02`) | -0.169 / -0.141 | 0.009 | 0.75 | direct_concept (1홉) | model_spatial, photo_illust, text_narrative, multi_panel | `T1_NEG_SIL_CAND, T2_NEG_SIL_CANON, T2_TIGHT_MARGIN` |
| `mock-2025-10-g1-05` | `DCI_07`×`SP_06` (`→SP_05`) | +0.042 / +0.027 | 0.046 | 0.11 | direct_concept (1홉) | exp_setup | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-06-g1-14` | `DCI_04`×`SP_06` (`→SP_05`) | +0.042 / +0.036 | 0.046 | 0.11 | direct_concept (1홉) | exp_setup | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-09-g2-18` | `DCI_09`×`SP_03` (`→SP_04`) | +0.044 / +0.009 | 0.067 | 0.24 | entity_matching (2홉) | text_narrative | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-10-g2-07` | `DCI_09`×`SP_03` (`→SP_04`) | +0.068 / +0.027 | 0.073 | 0.24 | entity_matching (2홉) | photo_illust, text_narrative | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2025-10-g1-09` | `DCI_12`×`SP_03` (`→SP_04`) | +0.068 / +0.036 | 0.073 | 0.24 | entity_matching (2홉) | photo_illust, text_narrative, multi_panel | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-09-g2-22` | `DCI_03`×`SP_03` (`→SP_04`) | +0.068 / +0.036 | 0.073 | 0.24 | entity_matching (2홉) | photo_illust, text_narrative, multi_panel | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-10-g1-12` | `DCI_01`×`SP_03` (`→SP_04`) | +0.085 / +0.041 | 0.077 | 0.21 | entity_matching (2홉) | process_schema, multi_panel | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2025-06-g1-07` | `DCI_19`×`SP_03` (`→SP_04`) | +0.096 / +0.045 | 0.079 | 0.29 | entity_matching (2홉) | graph, multi_panel | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-03-g2-02` | `DCI_11`×`SP_03` (`→SP_04`) | +0.096 / +0.085 | 0.079 | 0.29 | entity_matching (2홉) | graph, multi_panel | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-06-g1-13` | `DCI_11`×`SP_03` (`→SP_04`) | +0.096 / +0.042 | 0.079 | 0.29 | entity_matching (2홉) | graph | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-06-g2-08` | `DCI_14`×`SP_03` (`→SP_04`) | +0.096 / +0.042 | 0.079 | 0.29 | entity_matching (2홉) | graph | `T1_CATCHALL_MISMATCH, T2_WEAK_SIL_CAND` |
| `mock-2026-10-g2-08` | `DCI_13`×`SP_05` (`→SP_02`) | +0.139 / +0.000 | 0.066 | 0.84 | direct_concept (2홉) | model_spatial, text_narrative, multi_panel | `T1_DC_HOPS2, T2_WEAK_SIL_CAND` |
| `mock-2026-03-g2-20` | `DCI_13`×`SP_05` (`→SP_06`) | +0.349 / -0.090 | 0.146 | 0.70 | direct_concept (2홉) | exp_setup, model_spatial, multi_panel | `T1_DC_HOPS2, T2_NEG_SIL_CANON` |
| `kice-2028-draft-02` | `DCI_13`×`SP_05` (`→SP_06`) | +0.493 / -0.044 | 0.217 | 0.96 | direct_concept (2홉) | model_spatial, multi_panel | `T1_DC_HOPS2, T2_NEG_SIL_CANON` |

## 3. Tier 2 — Boundary & Canonical Conflict (경계·표준공간 충돌군) (29건)
| 문항 ID | 행×열 (인접열) | sil(후보/고정) | margin | b7_sim | 원형/홉 | 표상 (`b_tags`) | 사유 |
|---|---|---:|---:|---:|---|---|---|
| `kice-2028-draft-01` | `DCI_02`×`SP_05` (`→SP_02`) | +0.060 / +0.031 | 0.034 | 0.73 | direct_concept (1홉) | table, model_spatial, text_narrative, multi_panel | `T2_WEAK_SIL_CAND, T3_MOD_MARGIN` |
| `mock-2025-09-g1-13` | `DCI_21`×`SP_05` (`→SP_02`) | +0.069 / -0.167 | 0.033 | 0.84 | direct_concept (1홉) | model_spatial, text_narrative | `T2_NEG_SIL_CANON, T2_WEAK_SIL_CAND, T3_MOD_MARGIN` |
| `mock-2026-10-g1-08` | `DCI_20`×`SP_05` (`→SP_02`) | +0.069 / -0.167 | 0.033 | 0.84 | direct_concept (1홉) | model_spatial, text_narrative | `T2_NEG_SIL_CANON, T2_WEAK_SIL_CAND, T3_MOD_MARGIN` |
| `mock-2026-06-g2-01` | `DCI_21`×`SP_05` (`→SP_02`) | +0.070 / +0.021 | 0.033 | 0.84 | direct_concept (1홉) | model_spatial, text_narrative, multi_panel | `T2_WEAK_SIL_CAND, T3_MOD_MARGIN` |
| `mock-2026-09-g1-25` | `DCI_09`×`SP_05` (`→SP_02`) | +0.070 / +0.039 | 0.033 | 0.84 | direct_concept (1홉) | model_spatial, text_narrative, multi_panel | `T2_WEAK_SIL_CAND, T3_MOD_MARGIN` |
| `mock-2026-09-g1-05` | `DCI_13`×`SP_09` (`→SP_02`) | +0.091 / +0.042 | 0.010 | 0.73 | direct_concept (1홉) | process_schema, text_narrative, multi_panel | `T2_TIGHT_MARGIN, T2_WEAK_SIL_CAND` |
| `mock-2025-06-g1-14` | `DCI_15`×`SP_03` (`→SP_04`) | +0.107 / +0.084 | 0.082 | 0.25 | entity_matching (2홉) | exp_setup, multi_panel | `T2_WEAK_SIL_CAND, T3_RARE_FORMAT` |
| `kice-2028-draft-11` | `DCI_17`×`SP_03` (`→SP_04`) | +0.107 / +0.059 | 0.082 | 0.32 | entity_matching (2홉) | process_schema, text_narrative, multi_panel | `T2_WEAK_SIL_CAND, T3_RARE_FORMAT` |
| `mock-2026-03-g2-17` | `DCI_01`×`SP_03` (`→SP_04`) | +0.143 / +0.081 | 0.090 | 0.36 | entity_matching (2홉) | graph, process_schema, multi_panel | `T2_WEAK_SIL_CAND` |
| `mock-2026-10-g2-11` | `DCI_01`×`SP_03` (`→SP_04`) | +0.143 / +0.112 | 0.090 | 0.36 | entity_matching (2홉) | graph, process_schema, multi_panel | `T2_WEAK_SIL_CAND` |
| `kice-2028-draft-03` | `DCI_20`×`SP_03` (`→SP_04`) | +0.159 / +0.090 | 0.094 | 0.38 | entity_matching (2홉) | graph, exp_setup, multi_panel | `T2_WEAK_SIL_CAND` |
| `mock-2025-06-g1-04` | `DCI_02`×`SP_05` (`→SP_06`) | +0.274 / +0.186 | 0.027 | 0.77 | direct_concept (1홉) | model_spatial, photo_illust, multi_panel | `T2_TIGHT_MARGIN` |
| `mock-2026-10-g2-02` | `DCI_10`×`SP_05` (`→SP_06`) | +0.274 / +0.186 | 0.027 | 0.77 | direct_concept (1홉) | model_spatial, photo_illust, multi_panel | `T2_TIGHT_MARGIN` |
| `mock-2025-06-g1-08` | `DCI_13`×`SP_09` (`→SP_05`) | +0.280 / +0.376 | 0.011 | 0.73 | direct_concept (1홉) | model_spatial, process_schema | `T2_TIGHT_MARGIN` |
| `mock-2026-09-g2-08` | `DCI_11`×`SP_04` (`→SP_03`) | +0.452 / +0.186 | 0.015 | 0.73 | entity_matching (2홉) | table, model_spatial, multi_panel | `T2_TIGHT_MARGIN` |
| `mock-2026-10-g1-09` | `DCI_11`×`SP_04` (`→SP_03`) | +0.452 / +0.186 | 0.015 | 0.73 | entity_matching (2홉) | table, model_spatial, multi_panel | `T2_TIGHT_MARGIN` |
| `mock-2026-09-g1-21` | `DCI_17`×`SP_01` (`→SP_11`) | +0.456 / -0.479 | 0.367 | 0.40 | causal_mech (3홉) | table, process_schema, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `mock-2026-03-g2-22` | `DCI_08`×`SP_01` (`→SP_11`) | +0.494 / -0.311 | 0.427 | 0.33 | causal_mech (3홉) | graph, process_schema, multi_panel | `T2_NEG_SIL_CANON, T3_RARE_FORMAT, T3_MINORITY_HOPS3` |
| `mock-2026-09-g2-23` | `DCI_09`×`SP_01` (`→SP_11`) | +0.548 / -0.209 | 0.491 | 0.51 | causal_mech (3홉) | graph, text_narrative, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `mock-2026-06-g1-22` | `DCI_17`×`SP_01` (`→SP_11`) | +0.577 / -0.299 | 0.486 | 0.86 | causal_mech (3홉) | table, model_spatial, text_narrative, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `mock-2026-10-g2-13` | `DCI_09`×`SP_08` (`→SP_11`) | +0.598 / -0.203 | 0.506 | 0.68 | data_trend (3홉) | graph, process_schema, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `mock-2026-03-g2-25` | `DCI_18`×`SP_07` (`→SP_11`) | +0.617 / -0.017 | 0.539 | 0.64 | quant_calc (3홉) | table | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `mock-2026-10-g2-25` | `DCI_18`×`SP_07` (`→SP_11`) | +0.617 / -0.017 | 0.539 | 0.64 | quant_calc (3홉) | table | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `kice-2028-sample-23` | `DCI_17`×`SP_10` (`→SP_11`) | +0.620 / -0.253 | 0.504 | 0.89 | inquiry_design (3홉) | table, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `mock-2026-09-g2-20` | `DCI_18`×`SP_07` (`→SP_11`) | +0.648 / -0.052 | 0.578 | 0.74 | quant_calc (3홉) | table, graph, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `mock-2026-10-g1-23` | `DCI_18`×`SP_07` (`→SP_11`) | +0.648 / -0.154 | 0.578 | 0.74 | quant_calc (3홉) | table, graph, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `mock-2026-06-g2-22` | `DCI_16`×`SP_07` (`→SP_11`) | +0.668 / -0.045 | 0.640 | 0.69 | quant_calc (3홉) | graph, model_spatial, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `kice-2028-draft-06` | `DCI_18`×`SP_07` (`→SP_11`) | +0.672 / -0.122 | 0.598 | 0.86 | quant_calc (3홉) | table, model_spatial, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |
| `kice-2028-sample-09` | `DCI_03`×`SP_08` (`→SP_11`) | +0.686 / -0.132 | 0.631 | 0.91 | data_trend (3홉) | graph, multi_panel | `T2_NEG_SIL_CANON, T3_MINORITY_HOPS3` |

## 4. Tier 3 — Mild / Minority Profile (군집 귀속 정상, 내부 소수 특성) (42건)
| 문항 ID | 행×열 (인접열) | sil(후보/고정) | margin | b7_sim | 원형/홉 | 표상 (`b_tags`) | 사유 |
|---|---|---:|---:|---:|---|---|---|
| `kice-2028-sample-21` | `DCI_04`×`SP_11` (`→SP_03`) | +0.465 / +0.577 | 0.178 | 0.33 | entity_matching (3홉) | graph, text_narrative, multi_panel | `T3_RARE_FORMAT` |
| `mock-2026-09-g1-20` | `DCI_00`×`SP_02` (`→SP_06`) | +0.466 / +0.334 | 0.046 | 0.70 | direct_concept (1홉) | table, text_narrative, multi_panel | `T3_MOD_MARGIN` |
| `mock-2025-10-g1-07` | `DCI_01`×`SP_09` (`→SP_06`) | +0.509 / +0.354 | 0.034 | 0.79 | direct_concept (1홉) | process_schema, photo_illust, multi_panel | `T3_MOD_MARGIN` |
| `mock-2026-10-g1-03` | `DCI_02`×`SP_09` (`→SP_06`) | +0.510 / +0.491 | 0.035 | 0.79 | direct_concept (1홉) | process_schema, photo_illust | `T3_MOD_MARGIN` |
| `mock-2026-10-g1-07` | `DCI_19`×`SP_09` (`→SP_06`) | +0.510 / +0.491 | 0.035 | 0.79 | direct_concept (1홉) | process_schema, photo_illust | `T3_MOD_MARGIN` |
| `mock-2026-03-g2-13` | `DCI_20`×`SP_08` (`→SP_04`) | +0.592 / +0.225 | 0.442 | 0.20 | data_trend (2홉) | model_spatial, multi_panel | `T3_RARE_FORMAT` |
| `mock-2026-03-g2-21` | `DCI_19`×`SP_02` (`→SP_06`) | +0.597 / +0.411 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative, multi_panel | `T3_MOD_MARGIN` |
| `mock-2026-06-g1-06` | `DCI_19`×`SP_02` (`→SP_06`) | +0.597 / +0.411 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative, multi_panel | `T3_MOD_MARGIN` |
| `mock-2026-09-g2-12` | `DCI_07`×`SP_02` (`→SP_06`) | +0.597 / +0.411 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative, multi_panel | `T3_MOD_MARGIN` |
| `mock-2026-10-g1-01` | `DCI_02`×`SP_02` (`→SP_06`) | +0.597 / +0.411 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative, multi_panel | `T3_MOD_MARGIN` |
| `kice-2028-sample-05` | `DCI_09`×`SP_02` (`→SP_06`) | +0.598 / +0.557 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative | `T3_MOD_MARGIN` |
| `mock-2025-06-g1-02` | `DCI_02`×`SP_02` (`→SP_06`) | +0.598 / +0.557 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative | `T3_MOD_MARGIN` |
| `mock-2025-10-g1-06` | `DCI_19`×`SP_02` (`→SP_06`) | +0.598 / +0.557 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative | `T3_MOD_MARGIN` |
| `mock-2026-03-g2-04` | `DCI_07`×`SP_02` (`→SP_06`) | +0.598 / +0.557 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative | `T3_MOD_MARGIN` |
| `mock-2026-06-g1-01` | `DCI_02`×`SP_02` (`→SP_06`) | +0.598 / +0.557 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative | `T3_MOD_MARGIN` |
| `mock-2026-10-g1-20` | `DCI_07`×`SP_02` (`→SP_06`) | +0.598 / +0.557 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative | `T3_MOD_MARGIN` |
| `mock-2026-10-g2-12` | `DCI_12`×`SP_02` (`→SP_06`) | +0.598 / +0.557 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative | `T3_MOD_MARGIN` |
| `mock-2026-10-g2-16` | `DCI_07`×`SP_02` (`→SP_06`) | +0.598 / +0.472 | 0.042 | 0.87 | direct_concept (1홉) | photo_illust, text_narrative | `T3_MOD_MARGIN` |
| `mock-2026-06-g2-23` | `DCI_18`×`SP_07` (`→SP_11`) | +0.617 / +0.098 | 0.539 | 0.64 | quant_calc (3홉) | table | `T3_MINORITY_HOPS3` |
| `mock-2026-09-g2-02` | `DCI_02`×`SP_07` (`→SP_01`) | +0.630 / +0.226 | 0.574 | 0.17 | quant_calc (2홉) | text_narrative | `T3_RARE_FORMAT` |
| `kice-2028-sample-24` | `DCI_18`×`SP_07` (`→SP_11`) | +0.648 / +0.056 | 0.578 | 0.74 | quant_calc (3홉) | table, graph | `T3_MINORITY_HOPS3` |
| `mock-2026-10-g2-06` | `DCI_06`×`SP_07` (`→SP_03`) | +0.650 / +0.291 | 0.612 | 0.25 | quant_calc (2홉) | process_schema | `T3_RARE_FORMAT` |
| `mock-2026-09-g2-16` | `DCI_06`×`SP_07` (`→SP_03`) | +0.650 / +0.207 | 0.612 | 0.25 | quant_calc (2홉) | process_schema, multi_panel | `T3_RARE_FORMAT` |
| `mock-2025-09-g1-25` | `DCI_09`×`SP_08` (`→SP_10`) | +0.651 / +0.297 | 0.510 | 0.25 | data_trend (2홉) | table | `T3_RARE_FORMAT` |
| `kice-2028-draft-08` | `DCI_06`×`SP_07` (`→SP_01`) | +0.652 / +0.290 | 0.589 | 0.30 | quant_calc (2홉) | process_schema, text_narrative, multi_panel | `T3_RARE_FORMAT` |
| `kice-2028-sample-20` | `DCI_20`×`SP_08` (`→SP_04`) | +0.655 / +0.375 | 0.521 | 0.30 | data_trend (2홉) | exp_setup, model_spatial, multi_panel | `T3_RARE_FORMAT` |
| `mock-2025-10-g1-15` | `DCI_09`×`SP_01` (`→SP_08`) | +0.669 / +0.318 | 0.538 | 0.20 | causal_mech (2홉) | graph | `T3_RARE_FORMAT` |
| `mock-2026-06-g2-14` | `DCI_20`×`SP_08` (`→SP_10`) | +0.671 / +0.345 | 0.521 | 0.34 | data_trend (2홉) | table, exp_setup, multi_panel | `T3_RARE_FORMAT` |
| `mock-2026-09-g2-19` | `DCI_05`×`SP_08` (`→SP_10`) | +0.671 / +0.425 | 0.521 | 0.34 | data_trend (2홉) | table, exp_setup, multi_panel | `T3_RARE_FORMAT` |
| `mock-2025-10-g1-23` | `DCI_18`×`SP_01` (`→SP_10`) | +0.675 / +0.285 | 0.534 | 0.29 | causal_mech (2홉) | table | `T3_RARE_FORMAT` |
| `mock-2026-09-g2-11` | `DCI_04`×`SP_10` (`→SP_01`) | +0.676 / +0.349 | 0.573 | 0.11 | inquiry_design (2홉) | text_narrative | `T3_RARE_FORMAT` |
| `mock-2026-10-g2-17` | `DCI_05`×`SP_01` (`→SP_10`) | +0.677 / +0.235 | 0.533 | 0.32 | causal_mech (2홉) | table, exp_setup, multi_panel | `T3_RARE_FORMAT` |
| `mock-2026-03-g2-18` | `DCI_00`×`SP_01` (`→SP_10`) | +0.677 / +0.383 | 0.533 | 0.32 | causal_mech (2홉) | table, exp_setup, multi_panel | `T3_RARE_FORMAT` |
| `kice-2028-sample-25` | `DCI_08`×`SP_08` (`→SP_11`) | +0.686 / +0.105 | 0.632 | 0.91 | data_trend (3홉) | graph | `T3_MINORITY_HOPS3` |
| `mock-2026-06-g2-24` | `DCI_05`×`SP_01` (`→SP_10`) | +0.688 / +0.389 | 0.604 | 0.15 | causal_mech (2홉) | exp_setup | `T3_RARE_FORMAT` |
| `kice-2028-draft-04` | `DCI_05`×`SP_01` (`→SP_10`) | +0.688 / +0.343 | 0.605 | 0.15 | causal_mech (2홉) | exp_setup, multi_panel | `T3_RARE_FORMAT` |
| `mock-2025-10-g1-21` | `DCI_00`×`SP_01` (`→SP_08`) | +0.707 / +0.347 | 0.596 | 0.33 | causal_mech (2홉) | graph, process_schema, multi_panel | `T3_RARE_FORMAT` |
| `mock-2026-09-g2-21` | `DCI_08`×`SP_01` (`→SP_08`) | +0.707 / +0.347 | 0.596 | 0.33 | causal_mech (2홉) | graph, process_schema, multi_panel | `T3_RARE_FORMAT` |
| `kice-2028-draft-07` | `DCI_08`×`SP_10` (`→SP_08`) | +0.713 / +0.343 | 0.562 | 0.34 | inquiry_design (2홉) | graph, exp_setup, multi_panel | `T3_RARE_FORMAT` |
| `mock-2026-06-g2-19` | `DCI_08`×`SP_01` (`→SP_03`) | +0.714 / +0.328 | 0.645 | 0.27 | causal_mech (2홉) | process_schema | `T3_RARE_FORMAT` |
| `mock-2025-10-g1-12` | `DCI_16`×`SP_01` (`→SP_03`) | +0.718 / +0.449 | 0.660 | 0.25 | causal_mech (2홉) | photo_illust | `T3_RARE_FORMAT` |
| `mock-2026-10-g1-13` | `DCI_16`×`SP_01` (`→SP_03`) | +0.718 / +0.484 | 0.660 | 0.25 | causal_mech (2홉) | photo_illust, multi_panel | `T3_RARE_FORMAT` |
