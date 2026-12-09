# Stage 1 Clustering Candidate A/B Comparison (Block B+C = 30:70)

## 1. Global Diagnostics Summary

| Method | k | Cosine Silhouette | Min Size | Max Size (Share) | Tiny (<5) | Pattern Purity | Mean Domain Entropy |
|---|---:|---:|---:|---:|---:|---:|---:|
| `candidate_a_free` | 14 | 0.3341 | 11 | 40 (13.9%) | 0 | 99.0% | 0.695 |
| `candidate_a_capped` | 14 | 0.3341 | 11 | 40 (13.9%) | 0 | 99.0% | 0.695 |
| `candidate_b_2tier` | 12 | 0.3081 | 13 | 51 (17.8%) | 0 | 100.0% | 0.689 |

## 2. `candidate_a_free` Cluster Breakdown (k=14)

- **Description:** Pure unsupervised Ward on 25D Block B+C (30:70), best cosine silhouette in k=[8..14]

| Cluster | Size (%) | KICE/G2/G1 | Dominant Pattern | Top Puzzle Tier | Mean Hops | Domains | Top Block B & C Signatures | Exemplars (KICE-first) |
|---|---:|---|---|---|---:|---:|---|---|
| `CA_01` | 40 (13.9%) | 2/12/26 | concept:40 | L2_다중은닉:21, L0_공개:10 | 2.00 | 3/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[concept, hops_2_d, unk_entity_nl_d] | `kice-2028-sample-11, kice-2028-sample-04, mock-2025-09-g1-06` |
| `CA_02` | 30 (10.4%) | 1/9/20 | concept:30 | L0_공개:27, L1_단일은닉:2 | 1.00 | 5/6 | B:[photo_illust, passage_d] C:[concept, hops_1_d, demand_quant_compare_d] | `kice-2028-sample-05, mock-2025-06-g1-06, mock-2025-10-g1-10` |
| `CA_03` | 27 (9.4%) | 3/5/19 | concept:27 | L0_공개:17, L1_단일은닉:6 | 1.00 | 5/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[concept, hops_1_d, demand_quant_compare_d] | `kice-2028-sample-03, kice-2028-draft-02, mock-2025-09-g1-04` |
| `CA_04` | 25 (8.7%) | 10/10/5 | data_trend:24, inquiry_control:1 | L0_공개:10, L3_복합연쇄:7 | 1.96 | 5/6 | B:[graph_grp, graph_complex_grp] C:[data_trend, hops_2_d, solve_multi_synthesis] | `kice-2028-sample-06, kice-2028-sample-18, mock-2026-10-g2-13` |
| `CA_05` | 23 (8.0%) | 4/8/11 | concept:23 | L1_단일은닉:7, L2_다중은닉:7 | 2.00 | 4/6 | B:[process_schema, passage_d] C:[concept, hops_2_d, unk_entity_nl_d] | `kice-2028-draft-11, kice-2028-draft-10, mock-2026-10-g1-18` |
| `CA_06` | 21 (7.3%) | 2/4/15 | concept:21 | L0_공개:13, L1_단일은닉:5 | 1.00 | 6/6 | B:[table_grp, dialogue] C:[concept, hops_1_d, demand_causal_predict_d] | `kice-2028-sample-02, kice-2028-sample-01, mock-2025-10-g1-03` |
| `CA_07` | 19 (6.6%) | 4/6/9 | data_trend:17, quant_calc:2 | L3_복합연쇄:6, L1_단일은닉:6 | 2.16 | 4/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[data_trend, hops_2_d, unk_entity_nl_d] | `kice-2028-sample-22, kice-2028-sample-13, mock-2026-03-g2-13` |
| `CA_08` | 18 (6.3%) | 1/9/8 | concept:18 | L3_복합연쇄:6, L2_다중은닉:6 | 2.00 | 5/6 | B:[table_grp, exp_setup] C:[concept, hops_2_d, unk_entity_nl_d] | `kice-2028-draft-04, mock-2026-09-g2-10, mock-2026-06-g2-20` |
| `CA_09` | 16 (5.6%) | 2/10/4 | quant_calc:16 | L0_공개:8, L1_단일은닉:6 | 2.06 | 3/6 | B:[model_spatial, process_schema] C:[quant_calc, hops_2_d, demand_quant_compare_d] | `kice-2028-sample-10, kice-2028-draft-08, mock-2026-09-g1-19` |
| `CA_10` | 15 (5.2%) | 4/6/5 | inquiry_control:15 | L1_단일은닉:7, L0_공개:5 | 1.87 | 4/6 | B:[table_grp, exp_setup] C:[inquiry_control, hops_2_d, demand_causal_predict_d] | `kice-2028-sample-23, kice-2028-draft-05, mock-2026-03-g2-16` |
| `CA_11` | 15 (5.2%) | 0/7/8 | concept:15 | L0_공개:10, L1_단일은닉:4 | 1.00 | 5/6 | B:[passage_d] C:[concept, hops_1_d] | `mock-2025-06-g1-05, mock-2026-06-g2-16, mock-2026-09-g1-23` |
| `CA_12` | 14 (4.9%) | 0/5/9 | concept:14 | L0_공개:12, L1_단일은닉:2 | 1.00 | 4/6 | B:[process_schema] C:[concept, hops_1_d, demand_quant_compare_d] | `mock-2025-09-g1-05, mock-2025-10-g1-04, mock-2026-06-g1-09` |
| `CA_13` | 13 (4.5%) | 0/3/10 | data_trend:13 | L3_복합연쇄:6, L2_다중은닉:3 | 2.38 | 4/6 | B:[table_grp, table_numeric_grp] C:[data_trend, unk_entity_nl_d, demand_quant_compare_d] | `mock-2026-10-g1-22, mock-2026-10-g1-10, mock-2026-09-g1-08` |
| `CA_14` | 11 (3.8%) | 4/6/1 | quant_calc:11 | L3_복합연쇄:8, L0_공개:1 | 3.00 | 3/6 | B:[table_grp, table_numeric_grp] C:[quant_calc, hops_3_d, demand_quant_compare_d] | `kice-2028-sample-24, kice-2028-draft-06, mock-2026-03-g2-25` |

## 2. `candidate_a_capped` Cluster Breakdown (k=14)

- **Description:** Unsupervised Ward on 25D Block B+C (30:70) with max cluster share <= 20% (max_size=57), best cosine silhouette in k=[8..14]

| Cluster | Size (%) | KICE/G2/G1 | Dominant Pattern | Top Puzzle Tier | Mean Hops | Domains | Top Block B & C Signatures | Exemplars (KICE-first) |
|---|---:|---|---|---|---:|---:|---|---|
| `CAC_01` | 40 (13.9%) | 2/12/26 | concept:40 | L2_다중은닉:21, L0_공개:10 | 2.00 | 3/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[concept, hops_2_d, unk_entity_nl_d] | `kice-2028-sample-11, kice-2028-sample-04, mock-2025-09-g1-06` |
| `CAC_02` | 30 (10.4%) | 1/9/20 | concept:30 | L0_공개:27, L1_단일은닉:2 | 1.00 | 5/6 | B:[photo_illust, passage_d] C:[concept, hops_1_d, demand_quant_compare_d] | `kice-2028-sample-05, mock-2025-06-g1-06, mock-2025-10-g1-10` |
| `CAC_03` | 27 (9.4%) | 3/5/19 | concept:27 | L0_공개:17, L1_단일은닉:6 | 1.00 | 5/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[concept, hops_1_d, demand_quant_compare_d] | `kice-2028-sample-03, kice-2028-draft-02, mock-2025-09-g1-04` |
| `CAC_04` | 25 (8.7%) | 10/10/5 | data_trend:24, inquiry_control:1 | L0_공개:10, L3_복합연쇄:7 | 1.96 | 5/6 | B:[graph_grp, graph_complex_grp] C:[data_trend, hops_2_d, solve_multi_synthesis] | `kice-2028-sample-06, kice-2028-sample-18, mock-2026-10-g2-13` |
| `CAC_05` | 23 (8.0%) | 4/8/11 | concept:23 | L1_단일은닉:7, L2_다중은닉:7 | 2.00 | 4/6 | B:[process_schema, passage_d] C:[concept, hops_2_d, unk_entity_nl_d] | `kice-2028-draft-11, kice-2028-draft-10, mock-2026-10-g1-18` |
| `CAC_06` | 21 (7.3%) | 2/4/15 | concept:21 | L0_공개:13, L1_단일은닉:5 | 1.00 | 6/6 | B:[table_grp, dialogue] C:[concept, hops_1_d, demand_causal_predict_d] | `kice-2028-sample-02, kice-2028-sample-01, mock-2025-10-g1-03` |
| `CAC_07` | 19 (6.6%) | 4/6/9 | data_trend:17, quant_calc:2 | L3_복합연쇄:6, L1_단일은닉:6 | 2.16 | 4/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[data_trend, hops_2_d, unk_entity_nl_d] | `kice-2028-sample-22, kice-2028-sample-13, mock-2026-03-g2-13` |
| `CAC_08` | 18 (6.3%) | 1/9/8 | concept:18 | L3_복합연쇄:6, L2_다중은닉:6 | 2.00 | 5/6 | B:[table_grp, exp_setup] C:[concept, hops_2_d, unk_entity_nl_d] | `kice-2028-draft-04, mock-2026-09-g2-10, mock-2026-06-g2-20` |
| `CAC_09` | 16 (5.6%) | 2/10/4 | quant_calc:16 | L0_공개:8, L1_단일은닉:6 | 2.06 | 3/6 | B:[model_spatial, process_schema] C:[quant_calc, hops_2_d, demand_quant_compare_d] | `kice-2028-sample-10, kice-2028-draft-08, mock-2026-09-g1-19` |
| `CAC_10` | 15 (5.2%) | 4/6/5 | inquiry_control:15 | L1_단일은닉:7, L0_공개:5 | 1.87 | 4/6 | B:[table_grp, exp_setup] C:[inquiry_control, hops_2_d, demand_causal_predict_d] | `kice-2028-sample-23, kice-2028-draft-05, mock-2026-03-g2-16` |
| `CAC_11` | 15 (5.2%) | 0/7/8 | concept:15 | L0_공개:10, L1_단일은닉:4 | 1.00 | 5/6 | B:[passage_d] C:[concept, hops_1_d] | `mock-2025-06-g1-05, mock-2026-06-g2-16, mock-2026-09-g1-23` |
| `CAC_12` | 14 (4.9%) | 0/5/9 | concept:14 | L0_공개:12, L1_단일은닉:2 | 1.00 | 4/6 | B:[process_schema] C:[concept, hops_1_d, demand_quant_compare_d] | `mock-2025-09-g1-05, mock-2025-10-g1-04, mock-2026-06-g1-09` |
| `CAC_13` | 13 (4.5%) | 0/3/10 | data_trend:13 | L3_복합연쇄:6, L2_다중은닉:3 | 2.38 | 4/6 | B:[table_grp, table_numeric_grp] C:[data_trend, unk_entity_nl_d, demand_quant_compare_d] | `mock-2026-10-g1-22, mock-2026-10-g1-10, mock-2026-09-g1-08` |
| `CAC_14` | 11 (3.8%) | 4/6/1 | quant_calc:11 | L3_복합연쇄:8, L0_공개:1 | 3.00 | 3/6 | B:[table_grp, table_numeric_grp] C:[quant_calc, hops_3_d, demand_quant_compare_d] | `kice-2028-sample-24, kice-2028-draft-06, mock-2026-03-g2-25` |

## 2. `candidate_b_2tier` Cluster Breakdown (k=12)

- **Description:** 2-tier clustering: primary_pattern_4way split first, then Ward sub-clustering on 25D Block B+C

| Cluster | Size (%) | KICE/G2/G1 | Dominant Pattern | Top Puzzle Tier | Mean Hops | Domains | Top Block B & C Signatures | Exemplars (KICE-first) |
|---|---:|---|---|---|---:|---:|---|---|
| `CB_CONCEPT_01` | 51 (17.8%) | 3/13/35 | concept:51 | L0_공개:40, L1_단일은닉:7 | 1.00 | 6/6 | B:[photo_illust, table_grp] C:[concept, hops_1_d] | `kice-2028-sample-05, kice-2028-sample-02, mock-2025-06-g1-06` |
| `CB_CONCEPT_02` | 41 (14.3%) | 5/17/19 | concept:41 | L2_다중은닉:13, L3_복합연쇄:13 | 2.00 | 5/6 | B:[table_grp, process_schema] C:[concept, hops_2_d, unk_entity_nl_d] | `kice-2028-sample-15, kice-2028-draft-11, mock-2025-06-g1-22` |
| `CB_CONCEPT_03` | 40 (13.9%) | 2/12/26 | concept:40 | L2_다중은닉:21, L0_공개:10 | 2.00 | 3/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[concept, hops_2_d, unk_entity_nl_d] | `kice-2028-sample-11, kice-2028-sample-04, mock-2025-09-g1-06` |
| `CB_CONCEPT_04` | 27 (9.4%) | 3/5/19 | concept:27 | L0_공개:17, L1_단일은닉:6 | 1.00 | 5/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[concept, hops_1_d, demand_quant_compare_d] | `kice-2028-sample-03, kice-2028-draft-02, mock-2025-09-g1-04` |
| `CB_DATA_01` | 27 (9.4%) | 10/12/5 | data_trend:27 | L0_공개:10, L3_복합연쇄:7 | 1.96 | 5/6 | B:[graph_grp, graph_complex_grp] C:[data_trend, hops_2_d, solve_multi_synthesis] | `kice-2028-sample-06, kice-2028-sample-08, mock-2026-10-g2-13` |
| `CB_CALC_01` | 16 (5.6%) | 2/10/4 | quant_calc:16 | L0_공개:8, L1_단일은닉:6 | 2.06 | 3/6 | B:[model_spatial, process_schema] C:[quant_calc, hops_2_d, demand_quant_compare_d] | `kice-2028-sample-10, kice-2028-draft-08, mock-2026-09-g1-19` |
| `CB_INQ_01` | 16 (5.6%) | 5/6/5 | inquiry_control:16 | L1_단일은닉:7, L0_공개:5 | 1.88 | 4/6 | B:[table_grp, exp_setup] C:[inquiry_control, hops_2_d, demand_causal_predict_d] | `kice-2028-sample-23, kice-2028-draft-05, mock-2026-03-g2-16` |
| `CB_CONCEPT_05` | 15 (5.2%) | 0/7/8 | concept:15 | L0_공개:10, L1_단일은닉:4 | 1.00 | 5/6 | B:[passage_d] C:[concept, hops_1_d] | `mock-2025-06-g1-05, mock-2026-06-g2-16, mock-2026-09-g1-23` |
| `CB_CONCEPT_06` | 14 (4.9%) | 0/5/9 | concept:14 | L0_공개:12, L1_단일은닉:2 | 1.00 | 4/6 | B:[process_schema] C:[concept, hops_1_d, demand_quant_compare_d] | `mock-2025-09-g1-05, mock-2025-10-g1-04, mock-2026-06-g1-09` |
| `CB_DATA_02` | 14 (4.9%) | 2/4/8 | data_trend:14 | L1_단일은닉:5, L2_다중은닉:3 | 2.14 | 4/6 | B:[model_spatial, has_same_type_multi_panel_d] C:[data_trend, hops_2_d, solve_multi_synthesis] | `kice-2028-sample-17, kice-2028-sample-22, mock-2026-03-g2-13` |
| `CB_CALC_02` | 13 (4.5%) | 5/6/2 | quant_calc:13 | L3_복합연쇄:10, L0_공개:1 | 2.92 | 3/6 | B:[table_grp, table_numeric_grp] C:[quant_calc, hops_3_d, demand_quant_compare_d] | `kice-2028-draft-06, kice-2028-sample-19, mock-2026-03-g2-25` |
| `CB_DATA_03` | 13 (4.5%) | 0/3/10 | data_trend:13 | L3_복합연쇄:6, L2_다중은닉:3 | 2.38 | 4/6 | B:[table_grp, table_numeric_grp] C:[data_trend, unk_entity_nl_d, demand_quant_compare_d] | `mock-2026-10-g1-22, mock-2026-10-g1-10, mock-2026-09-g1-08` |
