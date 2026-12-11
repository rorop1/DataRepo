# Phase 1: `Block A` 기준 `Block B·C` 교차 감사 보고서 (Cross-Axis Audit)

- **기준 닻:** 확정 `Block A` 22개 군집 (`C00~C21`, `N=287`) + 31개 성취기준
- **기존 2축 직교성 기준선 (`Block A 22` × `CA 14`):** NMI = `0.3852`, Cramér's V = `0.4772`

## 1. 내용 종속 태그 색출 (`Block A`의 그림자)

- **고종속 그림자 후보 (`HIGH_CONTENT_SHADOW`, 20개):** `pat_quant_calc`, `hops_3_d`, `unk_entity_nl_d`, `hops_1_d`, `fmt_process_schema`, `fmt_photo_illust`, `fmt_exp_setup`, `fmt_model_spatial`, `pat_concept`, `fmt_graph_complex_grp`, `hops_2_d`, `unk_axis_cond_nl_d`, `fmt_table_numeric_grp`, `fmt_graph_grp`, `pat_data_trend`, `pat_inquiry_control`, `demand_quant_compare_d`, `fmt_table_grp`, `unk_value_nl_d`, `fmt_passage_d`
- **중등도 내용 편중 (`MODERATE_CONTENT_BIAS`, 3개):** `demand_causal_predict_d`, `solve_multi_synthesis`, `unk_relation_nl_d`

| Block | 차원명 | 활성 | Cramér's V (BA22) | NMI (BA22) | Cramér's V (Std31) | Top-2 BA 비중 | 주요 편중 Block A (성취기준) | 판정 |
|---|---|---:|---:|---:|---:|---:|---|---|
| C | `pat_quant_calc` | 29 | 0.671 | 0.096 | 0.699 | 48.3% | C18(7건/24%, 2-01-04), C06(7건/24%, 2-02-06/2-02-04) | HIGH_CONTENT_SHADOW |
| C | `hops_3_d` | 25 | 0.633 | 0.086 | 0.583 | 60.0% | C18(8건/32%, 2-01-04), C17(7건/28%, 1-03-06/1-02-05) | HIGH_CONTENT_SHADOW |
| C | `unk_entity_nl_d` | 114 | 0.625 | 0.126 | 0.645 | 23.7% | C15(14건/12%, 1-02-04), C04(13건/11%, 1-02-03/1-02-04) | HIGH_CONTENT_SHADOW |
| C | `hops_1_d` | 115 | 0.592 | 0.113 | 0.615 | 30.4% | C02(24건/21%, 1-01-02/1-01-03), C19(11건/10%, 1-01-04/1-01-03) | HIGH_CONTENT_SHADOW |
| B | `fmt_process_schema` | 44 | 0.590 | 0.091 | 0.674 | 40.9% | C17(9건/20%, 1-03-06/1-02-05), C01(9건/20%, 1-03-01) | HIGH_CONTENT_SHADOW |
| B | `fmt_photo_illust` | 43 | 0.578 | 0.098 | 0.615 | 48.8% | C02(13건/30%, 1-01-02/1-01-03), C19(8건/19%, 1-01-04/1-01-03) | HIGH_CONTENT_SHADOW |
| B | `fmt_exp_setup` | 26 | 0.570 | 0.071 | 0.574 | 42.3% | C05(6건/23%, 2-02-05), C15(5건/19%, 1-02-04) | HIGH_CONTENT_SHADOW |
| B | `fmt_model_spatial` | 103 | 0.561 | 0.099 | 0.604 | 21.4% | C13(12건/12%, 1-02-01), C11(10건/10%, 1-02-02/1-02-03) | HIGH_CONTENT_SHADOW |
| C | `pat_concept` | 188 | 0.549 | 0.089 | 0.571 | 20.7% | C02(23건/12%, 1-01-02/1-01-03), C09(16건/9%, 2-01-02/2-02-01) | HIGH_CONTENT_SHADOW |
| B | `fmt_graph_complex_grp` | 22 | 0.532 | 0.067 | 0.571 | 45.5% | C03(6건/27%, 2-03-02/2-03-01), C09(4건/18%, 2-01-02/2-02-01) | HIGH_CONTENT_SHADOW |
| C | `hops_2_d` | 147 | 0.531 | 0.091 | 0.555 | 18.4% | C15(14건/10%, 1-02-04), C00(13건/9%, 1-03-05) | HIGH_CONTENT_SHADOW |
| C | `unk_axis_cond_nl_d` | 19 | 0.529 | 0.057 | 0.533 | 47.4% | C08(5건/26%, 2-02-03), C14(4건/21%, 2-01-01) | HIGH_CONTENT_SHADOW |
| B | `fmt_table_numeric_grp` | 35 | 0.519 | 0.067 | 0.556 | 42.9% | C18(8건/23%, 2-01-04), C02(7건/20%, 1-01-02/1-01-03) | HIGH_CONTENT_SHADOW |
| B | `fmt_graph_grp` | 42 | 0.515 | 0.077 | 0.552 | 30.9% | C03(7건/17%, 2-03-02/2-03-01), C16(6건/14%, 1-03-04) | HIGH_CONTENT_SHADOW |
| C | `pat_data_trend` | 54 | 0.506 | 0.073 | 0.543 | 22.2% | C20(6건/11%, 1-03-03), C03(6건/11%, 2-03-02/2-03-01) | HIGH_CONTENT_SHADOW |
| C | `pat_inquiry_control` | 16 | 0.489 | 0.050 | 0.501 | 43.8% | C05(4건/25%, 2-02-05), C07(3건/19%, 2-01-03/2-01-05) | HIGH_CONTENT_SHADOW |
| C | `demand_quant_compare_d` | 145 | 0.476 | 0.072 | 0.562 | 16.6% | C02(13건/9%, 1-01-02/1-01-03), C11(11건/8%, 1-02-02/1-02-03) | HIGH_CONTENT_SHADOW |
| B | `fmt_table_grp` | 80 | 0.463 | 0.066 | 0.483 | 23.8% | C17(10건/12%, 1-03-06/1-02-05), C02(9건/11%, 1-01-02/1-01-03) | HIGH_CONTENT_SHADOW |
| C | `unk_value_nl_d` | 23 | 0.461 | 0.053 | 0.492 | 39.1% | C18(6건/26%, 2-01-04), C15(3건/13%, 1-02-04) | HIGH_CONTENT_SHADOW |
| B | `fmt_passage_d` | 45 | 0.458 | 0.060 | 0.472 | 40.0% | C09(12건/27%, 2-01-02/2-02-01), C02(6건/13%, 1-01-02/1-01-03) | HIGH_CONTENT_SHADOW |
| C | `demand_causal_predict_d` | 66 | 0.401 | 0.050 | 0.430 | 25.8% | C09(10건/15%, 2-01-02/2-02-01), C01(7건/11%, 1-03-01) | MODERATE_CONTENT_BIAS |
| C | `solve_multi_synthesis` | 90 | 0.395 | 0.046 | 0.412 | 18.9% | C17(10건/11%, 1-03-06/1-02-05), C01(7건/8%, 1-03-01) | MODERATE_CONTENT_BIAS |
| C | `unk_relation_nl_d` | 47 | 0.390 | 0.043 | 0.471 | 25.5% | C18(7건/15%, 2-01-04), C09(5건/11%, 2-01-02/2-02-01) | MODERATE_CONTENT_BIAS |
| B | `has_same_type_multi_panel_d` | 57 | 0.330 | 0.034 | 0.373 | 21.1% | C20(6건/11%, 1-03-03), C21(6건/11%, 1-02-05) | CONTENT_INDEPENDENT |
| B | `fmt_dialogue` | 19 | 0.245 | 0.022 | 0.393 | 36.8% | C02(5건/26%, 1-01-02/1-01-03), C07(2건/11%, 2-01-03/2-01-05) | CONTENT_INDEPENDENT |

## 2. 행 내 외눈박이 마을 경보 (`Block A` 22개 행 엔트로피 진단)

- **경보 플래그 행:** 총 **14개** / 22개 행

| Block A | n | 주요 성취기준 | 지배 Pattern (비중) | 지배 Pat+Hop (비중) | 지배 CA (비중) | 행내 B·C 유사도 | 경보 플래그 | P2 블라인드 감사 |
|---|---:|---|---|---|---|---:|---|---|
| C19 | 11 | 1-01-04(10), 1-01-03(1) | `concept` (100%) | `concept+h1` (100%) | CA_02 (55%) | 0.713 | PAT_DOMINANCE>=100%, COMBO_DOMINANCE>=100%, CA_DOMINANCE>=55% | 4건 |
| C21 | 13 | 1-02-05(13) | `concept` (92%) | `concept+h1` (69%) | CA_03 (54%) | 0.630 | PAT_DOMINANCE>=92%, COMBO_DOMINANCE>=69%, CA_DOMINANCE>=54% | 1건 |
| C11 | 15 | 1-02-02(14), 1-02-03(1) | `concept` (93%) | `concept+h2` (67%) | CA_01 (53%) | 0.535 | PAT_DOMINANCE>=93%, COMBO_DOMINANCE>=67%, CA_DOMINANCE>=53% | 1건 |
| C02 | 26 | 1-01-02(12), 1-01-03(8) | `concept` (88%) | `concept+h1` (88%) | CA_02 (38%) | 0.601 | PAT_DOMINANCE>=88%, COMBO_DOMINANCE>=88% | 4건 |
| C15 | 14 | 1-02-04(14) | `concept` (86%) | `concept+h2` (86%) | CA_08 (43%) | 0.627 | PAT_DOMINANCE>=86%, COMBO_DOMINANCE>=86% | 2건 |
| C06 | 9 | 2-02-06(6), 2-02-04(3) | `quant_calc` (78%) | `quant_calc+h2` (78%) | CA_09 (78%) | 0.539 | COMBO_DOMINANCE>=78%, CA_DOMINANCE>=78% | 1건 |
| C05 | 6 | 2-02-05(6) | `inquiry_control` (67%) | `inquiry_control+h2` (67%) | CA_10 (67%) | 0.647 | COMBO_DOMINANCE>=67%, CA_DOMINANCE>=67% | 2건 |
| C12 | 10 | 1-02-06(9), 1-02-05(1) | `concept` (90%) | `concept+h1` (80%) | CA_02 (40%) | 0.543 | PAT_DOMINANCE>=90%, COMBO_DOMINANCE>=80% | 1건 |
| C18 | 10 | 2-01-04(10) | `quant_calc` (70%) | `quant_calc+h3` (70%) | CA_14 (70%) | 0.535 | COMBO_DOMINANCE>=70%, CA_DOMINANCE>=70% | 2건 |
| C10 | 12 | 1-03-02(12) | `concept` (92%) | `concept+h2` (50%) | CA_01 (50%) | 0.587 | PAT_DOMINANCE>=92%, CA_DOMINANCE>=50% | 미감사 |
| C01 | 15 | 1-03-01(15) | `concept` (87%) | `concept+h2` (53%) | CA_05 (40%) | 0.471 | PAT_DOMINANCE>=87% | 1건 |
| C08 | 8 | 2-02-03(8) | `data_trend` (62%) | `data_trend+h2` (50%) | CA_04 (50%) | 0.424 | CA_DOMINANCE>=50% | 미감사 |
| C16 | 11 | 1-03-04(11) | `quant_calc` (55%) | `quant_calc+h2` (45%) | CA_09 (55%) | 0.430 | CA_DOMINANCE>=55% | 1건 |
| C03 | 10 | 2-03-02(5), 2-03-01(4) | `data_trend` (60%) | `data_trend+h2` (30%) | CA_04 (60%) | 0.378 | CA_DOMINANCE>=60% | 1건 |
| C13 | 16 | 1-02-01(16) | `concept` (69%) | `concept+h1` (50%) | CA_07 (31%) | 0.463 | - | 1건 |
| C07 | 14 | 2-01-03(8), 2-01-05(6) | `concept` (71%) | `concept+h1` (57%) | CA_02 (29%) | 0.377 | - | 2건 |
| C09 | 21 | 2-01-02(13), 2-02-01(5) | `concept` (76%) | `concept+h1` (43%) | CA_05 (29%) | 0.417 | - | 미감사 |
| C00 | 16 | 1-03-05(16) | `concept` (62%) | `concept+h2` (50%) | CA_01 (44%) | 0.450 | - | 1건 |
| C14 | 8 | 2-01-01(8) | `data_trend` (75%) | `data_trend+h2` (50%) | CA_04 (38%) | 0.342 | - | 2건 |
| C20 | 12 | 1-03-03(12) | `data_trend` (50%) | `data_trend+h2` (42%) | CA_01 (25%) | 0.484 | - | 1건 |
| C04 | 15 | 1-02-03(14), 1-02-04(1) | `concept` (60%) | `concept+h2` (33%) | CA_01 (27%) | 0.387 | - | 1건 |
| C17 | 15 | 1-03-06(10), 1-02-05(5) | `data_trend` (40%) | `concept+h2` (27%) | CA_05 (20%) | 0.426 | - | 1건 |

## 3. 행 내 로컬 이상치 큐 (개별 오태깅 후보, `row_z ≥ 1.5` & `dist ≥ 0.40`)

- **검출 문항 수:** 총 **26건** (이 중 Phase 2 규칙 모순과 중첩: **7건**)

| 문항 ID | Block A | CA | 행내 z | 중심 거리 | 문항 Pat+Hop (vs 행 지배) | 문항 포맷 (vs 행 지배) | 퍼즐 | P2 규칙중첩 |
|---|---|---|---:|---:|---|---|---|---|
| `mock-2026-06-g1-10` | C02(26) | CA_13 | 3.11 | 0.755 | `data_trend+h2` (vs `concept+h1`) | table (vs `fmt_photo_illust`) | L1_단일은닉 | - |
| `mock-2026-06-g1-03` | C02(26) | CA_09 | 2.93 | 0.723 | `quant_calc+h2` (vs `concept+h1`) | photo_illust,dialogue (vs `fmt_photo_illust`) | L0_공개 | Y |
| `mock-2025-06-g1-17` | C21(13) | CA_13 | 2.80 | 0.615 | `data_trend+h2` (vs `concept+h1`) | table (vs `fmt_model_spatial`) | L3_복합연쇄 | - |
| `mock-2026-06-g1-05` | C17(15) | CA_06 | 2.75 | 0.785 | `concept+h1` (vs `data_trend+h2`) | dialogue (vs `fmt_table_grp`) | L0_공개 | Y |
| `mock-2026-06-g1-18` | C12(10) | CA_10 | 2.70 | 0.654 | `inquiry_control+h2` (vs `concept+h1`) | table,exp_setup (vs `fmt_model_spatial`) | L3_복합연쇄 | - |
| `mock-2026-03-g2-07` | C18(10) | CA_05 | 2.55 | 0.776 | `concept+h2` (vs `quant_calc+h3`) | passage (vs `fmt_table_grp`) | L1_단일은닉 | - |
| `mock-2025-09-g1-15` | C01(15) | CA_04 | 2.52 | 0.636 | `data_trend+h2` (vs `concept+h2`) | graph (vs `fmt_process_schema`) | L0_공개 | - |
| `mock-2025-09-g1-08` | C04(15) | CA_10 | 2.34 | 0.715 | `inquiry_control+h1` (vs `concept+h2`) | passage (vs `fmt_table_grp`) | L0_공개 | - |
| `kice-2028-sample-12` | C07(14) | CA_07 | 2.29 | 0.762 | `quant_calc+h3` (vs `concept+h1`) | model_spatial (vs `fmt_photo_illust`) | L3_복합연쇄 | - |
| `mock-2026-06-g2-10` | C06(9) | CA_12 | 2.16 | 0.556 | `concept+h1` (vs `quant_calc+h2`) | process_schema (vs `fmt_process_schema`) | L0_공개 | - |
| `mock-2026-06-g1-11` | C11(15) | CA_07 | 2.09 | 0.515 | `data_trend+h1` (vs `concept+h2`) | model_spatial (vs `fmt_model_spatial`) | L0_공개 | - |
| `mock-2025-10-g1-15` | C09(21) | CA_04 | 2.03 | 0.627 | `data_trend+h1` (vs `concept+h2`) | graph (vs `fmt_passage_d`) | L0_공개 | - |
| `mock-2025-09-g1-25` | C09(21) | CA_13 | 2.03 | 0.626 | `data_trend+h2` (vs `concept+h2`) | table (vs `fmt_passage_d`) | L0_공개 | Y |
| `mock-2026-09-g1-17` | C20(12) | CA_06 | 2.03 | 0.553 | `concept+h1` (vs `data_trend+h2`) | dialogue (vs `fmt_model_spatial`) | L0_공개 | Y |
| `kice-2028-draft-09` | C00(16) | CA_10 | 1.97 | 0.657 | `inquiry_control+h1` (vs `concept+h2`) | table,exp_setup (vs `fmt_model_spatial`) | L0_공개 | Y |
| `mock-2025-10-g1-12` | C16(11) | CA_02 | 1.94 | 0.596 | `concept+h1` (vs `quant_calc+h2`) | photo_illust (vs `fmt_graph_grp`) | L0_공개 | - |
| `mock-2025-10-g1-13` | C14(8) | CA_02 | 1.91 | 0.637 | `concept+h1` (vs `data_trend+h2`) | table,photo_illust,dialogue (vs `fmt_graph_grp`) | L0_공개 | - |
| `kice-2028-sample-22` | C10(12) | CA_07 | 1.91 | 0.493 | `data_trend+h2` (vs `concept+h2`) | model_spatial (vs `fmt_model_spatial`) | L1_단일은닉 | - |
| `mock-2025-10-g1-22` | C08(8) | CA_03 | 1.79 | 0.542 | `concept+h1` (vs `data_trend+h2`) | model_spatial,dialogue (vs `fmt_graph_grp`) | L1_단일은닉 | Y |
| `mock-2026-03-g2-11` | C03(10) | CA_06 | 1.70 | 0.581 | `concept+h1` (vs `data_trend+h2`) | dialogue (vs `fmt_graph_grp`) | L1_단일은닉 | - |
| `kice-2028-draft-03` | C20(12) | CA_04 | 1.66 | 0.503 | `data_trend+h2` (vs `data_trend+h2`) | graph,exp_setup (vs `fmt_model_spatial`) | L2_다중은닉 | - |
| `mock-2026-06-g1-21` | C10(12) | CA_06 | 1.63 | 0.452 | `concept+h1` (vs `concept+h2`) | dialogue (vs `fmt_model_spatial`) | L1_단일은닉 | Y |
| `mock-2026-06-g1-02` | C02(26) | CA_13 | 1.62 | 0.496 | `data_trend+h1` (vs `concept+h1`) | table (vs `fmt_photo_illust`) | L0_공개 | - |
| `mock-2026-10-g2-13` | C09(21) | CA_04 | 1.58 | 0.562 | `data_trend+h2` (vs `concept+h2`) | graph,process_schema (vs `fmt_passage_d`) | L2_다중은닉 | - |
| `kice-2028-sample-08` | C09(21) | CA_04 | 1.55 | 0.557 | `data_trend+h2` (vs `concept+h2`) | graph,model_spatial (vs `fmt_passage_d`) | L0_공개 | - |
| `mock-2026-06-g2-13` | C11(15) | CA_12 | 1.52 | 0.442 | `concept+h1` (vs `concept+h2`) | process_schema (vs `fmt_model_spatial`) | L0_공개 | - |
