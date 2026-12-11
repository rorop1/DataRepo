# Phase 0: Block B(11D)·Block C(14D) 25D 현황 X-ray 보고서

- **대상 데이터:** `fair_vectors_v2_287.json` / `unified_v2_287.db` (`N=287`, KICE=37, 고2=100, 고1=150)
- **DB↔JSON 정합성:** `287/287` 완전 일치 (`max_abs_diff=0.00e+00`)
- **유니크 벡터 프로필(4dp):** Block B `58종` / Block C `133종` / B+C 결합 `234종` (전체 287문항)
- **문항당 활성 차원 수:** Block B 평균 `1.80`개 (1~5) / Block C 평균 `3.76`개 (2~7)
- **기존 CA 기준선 (`CA_01~CA_14`, 가중치 B:0.30 / C:0.70):** Cosine Silhouette = `0.3341`, 전체 분산 설명률($R^2$) = `59.8%` (분리 기여 비중: **Block B `34.4%`** vs **Block C `65.6%`**)

## 1. 태그별 활성도 및 에너지 분포 (Task 1)

- **극저빈도 (`< 3%`, 축소·폐기 후보):** 없음
- **경계 저빈도 (`3% ~ 10%`, 주의 관찰):** `fmt_graph_complex_grp`, `fmt_exp_setup`, `fmt_dialogue`, `pat_inquiry_control`, `hops_3_d`, `unk_value_nl_d`, `unk_axis_cond_nl_d`
- **과포화 (`> 50%`, 세분화 후보):** `pat_concept`, `hops_2_d`, `demand_quant_compare_d`

| Block | 차원명 | 활성 문항 | 출현율 | 상태 | 블록 에너지 비중 | KICE | 고2 | 고1 |
|---|---|---:|---:|---|---:|---:|---:|---:|
| B | `fmt_table_grp` | 80 | 27.9% | NORMAL (10-50%) | 16.4% | 35.1% | 30.0% | 24.7% |
| B | `fmt_table_numeric_grp` | 35 | 12.2% | NORMAL (10-50%) | 2.0% | 18.9% | 13.0% | 10.0% |
| B | `fmt_graph_grp` | 42 | 14.6% | NORMAL (10-50%) | 6.7% | 29.7% | 19.0% | 8.0% |
| B | `fmt_graph_complex_grp` | 22 | 7.7% | BORDERLINE_LOW (3-10%) | 2.6% | 18.9% | 8.0% | 4.7% |
| B | `fmt_exp_setup` | 26 | 9.1% | BORDERLINE_LOW (3-10%) | 5.4% | 18.9% | 11.0% | 5.3% |
| B | `fmt_model_spatial` | 103 | 35.9% | NORMAL (10-50%) | 25.9% | 37.8% | 29.0% | 40.0% |
| B | `fmt_photo_illust` | 43 | 15.0% | NORMAL (10-50%) | 9.7% | 5.4% | 15.0% | 17.3% |
| B | `fmt_process_schema` | 44 | 15.3% | NORMAL (10-50%) | 11.5% | 10.8% | 19.0% | 14.0% |
| B | `fmt_passage_d` | 45 | 15.7% | NORMAL (10-50%) | 9.7% | 10.8% | 16.0% | 16.7% |
| B | `fmt_dialogue` | 19 | 6.6% | BORDERLINE_LOW (3-10%) | 4.3% | 8.1% | 6.0% | 6.7% |
| B | `has_same_type_multi_panel_d` | 57 | 19.9% | NORMAL (10-50%) | 5.8% | 29.7% | 20.0% | 17.3% |
| C | `pat_concept` | 188 | 65.5% | OVERSATURATED (>50%) | 27.3% | 35.1% | 59.0% | 77.3% |
| C | `pat_data_trend` | 54 | 18.8% | NORMAL (10-50%) | 5.9% | 32.4% | 19.0% | 15.3% |
| C | `pat_quant_calc` | 29 | 10.1% | NORMAL (10-50%) | 3.2% | 18.9% | 16.0% | 4.0% |
| C | `pat_inquiry_control` | 16 | 5.6% | BORDERLINE_LOW (3-10%) | 1.9% | 13.5% | 6.0% | 3.3% |
| C | `solve_multi_synthesis` | 90 | 31.4% | NORMAL (10-50%) | 6.2% | 56.8% | 38.0% | 20.7% |
| C | `hops_1_d` | 115 | 40.1% | NORMAL (10-50%) | 13.2% | 18.9% | 32.0% | 50.7% |
| C | `hops_2_d` | 147 | 51.2% | OVERSATURATED (>50%) | 11.7% | 59.5% | 61.0% | 42.7% |
| C | `hops_3_d` | 25 | 8.7% | BORDERLINE_LOW (3-10%) | 1.6% | 21.6% | 7.0% | 6.7% |
| C | `demand_quant_compare_d` | 145 | 50.5% | OVERSATURATED (>50%) | 8.6% | 62.2% | 49.0% | 48.7% |
| C | `demand_causal_predict_d` | 66 | 23.0% | NORMAL (10-50%) | 3.8% | 35.1% | 25.0% | 18.7% |
| C | `unk_entity_nl_d` | 114 | 39.7% | NORMAL (10-50%) | 11.1% | 29.7% | 41.0% | 41.3% |
| C | `unk_value_nl_d` | 23 | 8.0% | BORDERLINE_LOW (3-10%) | 1.4% | 13.5% | 10.0% | 5.3% |
| C | `unk_axis_cond_nl_d` | 19 | 6.6% | BORDERLINE_LOW (3-10%) | 1.7% | 16.2% | 7.0% | 4.0% |
| C | `unk_relation_nl_d` | 47 | 16.4% | NORMAL (10-50%) | 2.5% | 24.3% | 20.0% | 12.0% |

## 2. 25×25 쌍별 중복·공출현 주요 쌍 (Task 2)

### 2.1 구조적 결합 쌍 (Parent-Child / One-Hot 상호배타 제외 전 참고)

| 차원 1 | 차원 2 | 유형 | 동시출현 | Jaccard | Pearson r | P(2\|1) | P(1\|2) |
|---|---|---|---:|---:|---:|---:|---:|
| `fmt_graph_grp` | `fmt_graph_complex_grp` | structural_parent_child | 22 | 0.524 | +0.578 | 0.52 | 1.00 |
| `fmt_table_grp` | `fmt_table_numeric_grp` | structural_parent_child | 35 | 0.438 | +0.540 | 0.44 | 1.00 |
| `hops_1_d` | `hops_2_d` | structural_onehot_mutex | 0 | 0.000 | -0.819 | 0.00 | 0.00 |
| `pat_concept` | `pat_data_trend` | structural_onehot_mutex | 0 | 0.000 | -0.639 | 0.00 | 0.00 |
| `pat_concept` | `pat_quant_calc` | structural_onehot_mutex | 0 | 0.000 | -0.446 | 0.00 | 0.00 |
| `pat_concept` | `pat_inquiry_control` | structural_onehot_mutex | 0 | 0.000 | -0.324 | 0.00 | 0.00 |
| `hops_2_d` | `hops_3_d` | structural_onehot_mutex | 0 | 0.000 | -0.311 | 0.00 | 0.00 |

### 2.2 경험적 공출현·상관 주요 쌍 (`Jaccard ≥ 0.30` 또는 `|r| ≥ 0.30` 또는 `포함률 ≥ 0.85`)

| 차원 1 | 차원 2 | 블록 | 동시출현 | Jaccard | Pearson r | Phi | P(2\|1) | P(1\|2) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `pat_concept` | `hops_1_d` | C-C | 107 | 0.546 | +0.598 | +0.474 | 0.57 | 0.93 |
| `hops_2_d` | `unk_entity_nl_d` | C-C | 79 | 0.434 | +0.254 | +0.294 | 0.54 | 0.69 |
| `hops_2_d` | `demand_quant_compare_d` | C-C | 84 | 0.404 | +0.102 | +0.136 | 0.57 | 0.58 |
| `solve_multi_synthesis` | `hops_2_d` | C-C | 68 | 0.402 | +0.252 | +0.329 | 0.76 | 0.46 |
| `pat_quant_calc` | `unk_value_nl_d` | C-C | 14 | 0.368 | +0.451 | +0.497 | 0.48 | 0.61 |
| `pat_concept` | `unk_entity_nl_d` | C-C | 79 | 0.354 | -0.036 | +0.065 | 0.42 | 0.69 |
| `fmt_model_spatial` | `hops_2_d` | B-C | 64 | 0.344 | +0.189 | +0.163 | 0.62 | 0.44 |
| `fmt_model_spatial` | `pat_concept` | B-C | 72 | 0.329 | +0.080 | +0.069 | 0.70 | 0.38 |
| `fmt_model_spatial` | `demand_quant_compare_d` | B-C | 61 | 0.326 | +0.113 | +0.130 | 0.59 | 0.42 |
| `pat_data_trend` | `solve_multi_synthesis` | C-C | 35 | 0.321 | +0.309 | +0.347 | 0.65 | 0.39 |
| `pat_concept` | `hops_2_d` | C-C | 81 | 0.319 | -0.309 | -0.224 | 0.43 | 0.55 |
| `pat_quant_calc` | `hops_3_d` | C-C | 13 | 0.317 | +0.386 | +0.429 | 0.45 | 0.52 |
| `fmt_graph_grp` | `pat_data_trend` | B-C | 23 | 0.315 | +0.378 | +0.381 | 0.55 | 0.43 |
| `fmt_table_grp` | `unk_relation_nl_d` | B-C | 30 | 0.309 | +0.350 | +0.355 | 0.38 | 0.64 |
| `fmt_table_numeric_grp` | `hops_3_d` | B-C | 14 | 0.304 | +0.432 | +0.413 | 0.40 | 0.56 |
| `fmt_graph_grp` | `solve_multi_synthesis` | B-C | 30 | 0.294 | +0.304 | +0.358 | 0.71 | 0.33 |
| `pat_concept` | `demand_quant_compare_d` | C-C | 75 | 0.291 | -0.300 | -0.293 | 0.40 | 0.52 |
| `fmt_table_numeric_grp` | `unk_value_nl_d` | B-C | 13 | 0.289 | +0.333 | +0.400 | 0.37 | 0.57 |
| `fmt_photo_illust` | `hops_1_d` | B-C | 35 | 0.285 | +0.377 | +0.354 | 0.81 | 0.30 |
| `fmt_exp_setup` | `pat_inquiry_control` | B-C | 9 | 0.273 | +0.374 | +0.400 | 0.35 | 0.56 |
| `hops_3_d` | `unk_value_nl_d` | C-C | 10 | 0.263 | +0.328 | +0.364 | 0.40 | 0.43 |
| `fmt_table_numeric_grp` | `pat_quant_calc` | B-C | 13 | 0.255 | +0.336 | +0.334 | 0.37 | 0.45 |
| `pat_data_trend` | `unk_axis_cond_nl_d` | C-C | 14 | 0.237 | +0.326 | +0.374 | 0.26 | 0.74 |
| `fmt_graph_complex_grp` | `pat_data_trend` | B-C | 14 | 0.226 | +0.347 | +0.330 | 0.64 | 0.26 |
| `fmt_table_grp` | `hops_3_d` | B-C | 19 | 0.221 | +0.305 | +0.332 | 0.24 | 0.76 |
| `fmt_passage_d` | `pat_concept` | B-C | 40 | 0.207 | +0.235 | +0.212 | 0.89 | 0.21 |
| `fmt_photo_illust` | `pat_concept` | B-C | 39 | 0.203 | +0.292 | +0.223 | 0.91 | 0.21 |
| `pat_quant_calc` | `demand_quant_compare_d` | C-C | 27 | 0.184 | +0.273 | +0.285 | 0.93 | 0.19 |
| `demand_quant_compare_d` | `unk_value_nl_d` | C-C | 22 | 0.151 | +0.209 | +0.266 | 0.15 | 0.96 |
| `pat_concept` | `solve_multi_synthesis` | C-C | 33 | 0.135 | -0.478 | -0.410 | 0.18 | 0.37 |
| `hops_1_d` | `unk_entity_nl_d` | C-C | 21 | 0.101 | -0.377 | -0.359 | 0.18 | 0.18 |
| `pat_inquiry_control` | `hops_2_d` | C-C | 14 | 0.094 | +0.162 | +0.176 | 0.88 | 0.10 |
| `fmt_graph_grp` | `pat_concept` | B-C | 10 | 0.045 | -0.344 | -0.363 | 0.24 | 0.05 |
| `solve_multi_synthesis` | `hops_1_d` | C-C | 7 | 0.035 | -0.441 | -0.445 | 0.08 | 0.06 |
| `pat_concept` | `hops_3_d` | C-C | 0 | 0.000 | -0.413 | -0.426 | 0.00 | 0.00 |
| `fmt_model_spatial` | `fmt_process_schema` | B-B | 0 | 0.000 | -0.306 | -0.318 | 0.00 | 0.00 |

## 3. 기존 `CA_01~CA_14` 클러스터 분리 기여도 분해 (Task 3)

| 순위 | Block | 차원명 | 출현율 | Between-SS 비중 | $\eta^2$ | F-stat | NMI(CA) | Cramér's V | LODO $\Delta$Sil | 역할 분류 |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | C | `pat_concept` | 65.5% | 17.30% | 0.970 | 671.1 | 0.400 | 1.000 | +0.0258 | CORE_SEPARATOR |
| 2 | C | `hops_1_d` | 40.1% | 13.02% | 0.893 | 175.7 | 0.362 | 0.948 | +0.0397 | CORE_SEPARATOR |
| 3 | B | `fmt_model_spatial` | 35.9% | 11.15% | 0.843 | 112.8 | 0.313 | 0.898 | +0.0973 | CORE_SEPARATOR |
| 4 | C | `hops_2_d` | 51.2% | 8.29% | 0.786 | 77.2 | 0.329 | 0.892 | +0.0437 | CORE_SEPARATOR |
| 5 | C | `pat_data_trend` | 18.8% | 8.08% | 0.916 | 230.0 | 0.292 | 0.968 | +0.0397 | CORE_SEPARATOR |
| 6 | C | `pat_quant_calc` | 10.1% | 4.91% | 0.933 | 294.1 | 0.210 | 0.965 | +0.0181 | CORE_SEPARATOR |
| 7 | B | `fmt_table_grp` | 27.9% | 4.82% | 0.512 | 22.0 | 0.161 | 0.691 | +0.0072 | CORE_SEPARATOR |
| 8 | B | `fmt_photo_illust` | 15.0% | 4.76% | 0.734 | 57.9 | 0.185 | 0.828 | +0.0555 | CORE_SEPARATOR |
| 9 | B | `fmt_process_schema` | 15.3% | 4.46% | 0.584 | 29.4 | 0.164 | 0.721 | +0.0447 | CORE_SEPARATOR |
| 10 | B | `fmt_passage_d` | 15.7% | 3.87% | 0.596 | 31.0 | 0.120 | 0.643 | +0.0264 | CORE_SEPARATOR |
| 11 | C | `unk_entity_nl_d` | 39.7% | 3.63% | 0.289 | 8.5 | 0.093 | 0.520 | -0.0357 | SECONDARY_SEPARATOR |
| 12 | C | `pat_inquiry_control` | 5.6% | 3.05% | 0.949 | 394.2 | 0.144 | 0.968 | +0.0147 | CORE_SEPARATOR |
| 13 | C | `solve_multi_synthesis` | 31.4% | 2.01% | 0.258 | 7.3 | 0.100 | 0.518 | -0.0163 | SECONDARY_SEPARATOR |
| 14 | B | `fmt_graph_grp` | 14.6% | 1.79% | 0.396 | 13.8 | 0.122 | 0.660 | +0.0009 | SECONDARY_SEPARATOR |
| 15 | C | `hops_3_d` | 8.7% | 1.54% | 0.568 | 27.7 | 0.129 | 0.750 | +0.0003 | CORE_SEPARATOR |
| 16 | B | `fmt_exp_setup` | 9.1% | 1.39% | 0.359 | 11.7 | 0.100 | 0.603 | +0.0074 | SECONDARY_SEPARATOR |
| 17 | C | `demand_quant_compare_d` | 50.5% | 1.11% | 0.141 | 3.5 | 0.059 | 0.407 | -0.0268 | NOISE_OR_LOW_CONTRIB |
| 18 | C | `unk_relation_nl_d` | 16.4% | 0.83% | 0.218 | 5.8 | 0.086 | 0.485 | -0.0045 | NOISE_OR_LOW_CONTRIB |
| 19 | C | `demand_causal_predict_d` | 23.0% | 0.79% | 0.148 | 3.6 | 0.052 | 0.393 | -0.0141 | NOISE_OR_LOW_CONTRIB |
| 20 | B | `fmt_graph_complex_grp` | 7.7% | 0.76% | 0.409 | 14.5 | 0.094 | 0.635 | +0.0020 | SECONDARY_SEPARATOR |
| 21 | C | `unk_value_nl_d` | 8.0% | 0.56% | 0.233 | 6.4 | 0.062 | 0.504 | -0.0052 | NOISE_OR_LOW_CONTRIB |
| 22 | B | `fmt_dialogue` | 6.6% | 0.53% | 0.169 | 4.3 | 0.046 | 0.371 | -0.0065 | NOISE_OR_LOW_CONTRIB |
| 23 | B | `fmt_table_numeric_grp` | 12.2% | 0.52% | 0.372 | 12.4 | 0.093 | 0.581 | -0.0017 | SECONDARY_SEPARATOR |
| 24 | C | `unk_axis_cond_nl_d` | 6.6% | 0.49% | 0.175 | 4.5 | 0.056 | 0.424 | -0.0058 | NOISE_OR_LOW_CONTRIB |
| 25 | B | `has_same_type_multi_panel_d` | 19.9% | 0.36% | 0.097 | 2.3 | 0.033 | 0.309 | -0.0126 | NOISE_OR_LOW_CONTRIB |

### 3.1 `CA_01~CA_14` 클러스터별 지배 태그 시그니처

| CA ID | 크기 | 비중 | 기존 라벨 | 지배 활성 태그 (클러스터 내 출현율 / 전체 대비 +편차) |
|---|---:|---:|---|---|
| CA_01 | 40 | 13.9% | 모형 기반 다중 은닉 개념 추론형 | `fmt_model_spatial` (100%, +64%p), `hops_2_d` (100%, +49%p), `pat_concept` (100%, +34%p), `unk_entity_nl_d` (72%, +33%p) |
| CA_02 | 30 | 10.4% | 사진·삽화 기반 단일 개념 확인형 | `fmt_photo_illust` (100%, +85%p), `hops_1_d` (100%, +60%p), `pat_concept` (100%, +34%p), `fmt_passage_d` (37%, +21%p) |
| CA_03 | 27 | 9.4% | 모형·스펙트럼 기반 직접 개념 판별형 | `fmt_model_spatial` (100%, +64%p), `hops_1_d` (100%, +60%p), `pat_concept` (100%, +34%p), `demand_quant_compare_d` (37%, -14%p) |
| CA_04 | 25 | 8.7% | 그래프 복합 경향성·종합 추론형 | `pat_data_trend` (96%, +77%p), `fmt_graph_grp` (84%, +69%p), `fmt_graph_complex_grp` (60%, +52%p), `solve_multi_synthesis` (72%, +41%p) |
| CA_05 | 23 | 8.0% | 과정 모식도 기반 다단계 개념 추론형 | `hops_2_d` (100%, +49%p), `fmt_process_schema` (56%, +41%p), `pat_concept` (100%, +34%p), `demand_causal_predict_d` (52%, +29%p) |
| CA_06 | 21 | 7.3% | 표·대화 기반 공개 개념 분류형 | `hops_1_d` (100%, +60%p), `pat_concept` (100%, +34%p), `fmt_dialogue` (33%, +27%p), `fmt_table_grp` (48%, +20%p) |
| CA_07 | 19 | 6.6% | 공간 모형 기반 자료 경향성 추론형 | `pat_data_trend` (90%, +71%p), `fmt_model_spatial` (100%, +64%p), `has_same_type_multi_panel_d` (53%, +33%p), `solve_multi_synthesis` (63%, +32%p) |
| CA_08 | 18 | 6.3% | 실험 장치·결과표 기반 은닉 개념 추론형 | `hops_2_d` (100%, +49%p), `fmt_exp_setup` (56%, +46%p), `unk_entity_nl_d` (83%, +44%p), `fmt_table_grp` (67%, +39%p) |
| CA_09 | 16 | 5.6% | 모형·도식 기반 정량 비교·계산형 | `pat_quant_calc` (100%, +90%p), `demand_quant_compare_d` (100%, +50%p), `hops_2_d` (94%, +42%p), `unk_value_nl_d` (31%, +23%p) |
| CA_10 | 15 | 5.2% | 실험·표 기반 탐구 설계·변인 통제형 | `pat_inquiry_control` (100%, +94%p), `fmt_table_grp` (80%, +52%p), `fmt_exp_setup` (53%, +44%p), `demand_causal_predict_d` (60%, +37%p) |
| CA_11 | 15 | 5.2% | 지문 제시 기반 단일 개념 확인형 | `fmt_passage_d` (100%, +84%p), `hops_1_d` (100%, +60%p), `pat_concept` (100%, +34%p) |
| CA_12 | 14 | 4.9% | 과정 도식 기반 순차 개념 이해형 | `fmt_process_schema` (100%, +85%p), `hops_1_d` (100%, +60%p), `pat_concept` (100%, +34%p), `demand_quant_compare_d` (50%, -0%p) |
| CA_13 | 13 | 4.5% | 표 자료 기반 다중 은닉 경향성 추론형 | `pat_data_trend` (100%, +81%p), `fmt_table_grp` (100%, +72%p), `fmt_table_numeric_grp` (54%, +42%p), `hops_3_d` (46%, +37%p) |
| CA_14 | 11 | 3.8% | 수치 표 기반 고차 연쇄 정량 계산형 | `hops_3_d` (100%, +91%p), `pat_quant_calc` (100%, +90%p), `fmt_table_grp` (100%, +72%p), `fmt_table_numeric_grp` (82%, +70%p) |
