# Phase 4 이상치 확장 및 Tier 1 / 2 / 3 분류 리포트

- **대상:** Phase 4 신규 태깅 **212문항** (비중복 계층 분류)
- **전체 이상치 집합:** **100문항 (47.2%)** / 무신호 청정군 **112문항 (52.8%)**
  - **Tier 1 (Critical, 전수 LLM 감사 필수):** **17건**
  - **Tier 2 (Systematic Signal, 체계 편향 감사):** **41건**
  - **Tier 3 (Borderline, 경계·보정 표본 감사):** **42건**

## 1. 배치별 `cross=1` 비율 진단 (`O7` p=0.0600 원인 파악)

| 배치 | 문항 수 | `cross=1` 건수 | 비율 | 비고 |
|---|---:|---:|---:|---|
| `batch_01` | 24 | 5 | 20.8% | 정상 범위 |
| `batch_02` | 24 | 7 | 29.2% | 정상 범위 |
| `batch_03` | 24 | 6 | 25.0% | 정상 범위 |
| `batch_04` | 24 | 11 | 45.8% | 고비율 주의 |
| `batch_05` | 24 | 2 | 8.3% | 저비율 주의 |
| `batch_06` | 23 | 5 | 21.7% | 정상 범위 |
| `batch_07` | 23 | 3 | 13.0% | 정상 범위 |
| `batch_08` | 23 | 3 | 13.0% | 정상 범위 |
| `batch_09` | 23 | 3 | 13.0% | 정상 범위 |

## 2. Tier별 트리거 기준 및 건수 분포

### Tier 1 (17건) — 핵심 구조 충돌 · `pat` 급변 · KICE 고가치
- 주요 사유: `KICE_PRIORITY`(5), `CORE_VIS_DIFF:b_table`(3), `PAT_DROP_CALC`(3), `CORE_VIS_DIFF:b_exp_setup`(2), `PAT_DROP_INQ`(2), `CORE_VIS_DIFF:b_graph`(1), `PAT_SURPRISE_UPGRADE`(1), `HINT_MISS:b_table`(1)

| # | 문항 ID | 배치 | v2 → v3 | 핵심 사유 |
|---:|---|---|---|---|
| 1 | `mock-2026-10-g1-21` | batch_02 | `data_trend+h3` → `entity_matching+h3` | CORE_VIS_DIFF:b_exp_setup(v2=1->v3=0), DATA_TREND_MIGR(->v3=entity_matching), SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1) |
| 2 | `mock-2026-10-g1-24` | batch_04 | `data_trend+h2` → `causal_mech+h2` | CORE_VIS_DIFF:b_graph(v2=0->v3=1), DATA_TREND_MIGR(->v3=causal_mech), MASK_V2_GAP(v2_unk=2,v3_mask=0.0) |
| 3 | `mock-2026-10-g2-04` | batch_08 | `concept+h1` → `causal_mech+h2` | CORE_VIS_DIFF:b_table(v2=0->v3=1), POST_REPAIR:AUTO_MULTI_PANEL, HOPS_SHIFT_1(1->2) |
| 4 | `kice-2028-draft-02` | batch_01 | `concept+h1` → `direct_concept+h2` | KICE_PRIORITY(h=1->2,rep=0), HOPS_SHIFT_1(1->2) |
| 5 | `kice-2028-sample-05` | batch_05 | `concept+h1` → `direct_concept+h1` | KICE_PRIORITY(h=1->1,rep=1), POST_REPAIR:AUTO_MULTI_PANEL |
| 6 | `kice-2028-sample-19` | batch_01 | `quant_calc+h3` → `quant_calc+h2` | KICE_PRIORITY(h=3->2,rep=0), HOPS_SHIFT_1(3->2) |
| 7 | `kice-2028-sample-23` | batch_04 | `inquiry_control+h2` → `inquiry_design+h3` | KICE_PRIORITY(h=2->3,rep=0), HOPS_SHIFT_1(2->3) |
| 8 | `kice-2028-sample-24` | batch_05 | `quant_calc+h3` → `quant_calc+h3` | KICE_PRIORITY(h=3->3,rep=1), POST_REPAIR:AUTO_MULTI_PANEL |
| 9 | `mock-2025-09-g1-07` | batch_07 | `concept+h2` → `entity_matching+h2` | CORE_VIS_DIFF:b_table(v2=0->v3=1), SEC_VIS_DIFF:b_model_spatial(v2=1->v3=0) |
| 10 | `mock-2026-09-g2-02` | batch_03 | `concept+h1` → `quant_calc+h2` | PAT_SURPRISE_UPGRADE(v2=concept->v3=c_pat_quant_calc), HOPS_SHIFT_1(1->2) |
| 11 | `mock-2026-09-g2-22` | batch_09 | `concept+h2` → `entity_matching+h2` | CORE_VIS_DIFF:b_exp_setup(v2=1->v3=0), SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1) |
| 12 | `mock-2026-10-g2-20` | batch_03 | `concept+h2` → `entity_matching+h2` | CORE_VIS_DIFF:b_table(v2=1->v3=0), HINT_MISS:b_table |
| 13 | `mock-2025-09-g1-08` | batch_08 | `inquiry_control+h1` → `direct_concept+h1` | PAT_DROP_INQ(v2=inquiry_control->v3=c_pat_direct_concept) |
| 14 | `mock-2026-03-g2-18` | batch_05 | `inquiry_control+h2` → `causal_mech+h2` | PAT_DROP_INQ(v2=inquiry_control->v3=c_pat_causal_mech) |
| 15 | `mock-2026-03-g2-24` | batch_01 | `quant_calc+h3` → `entity_matching+h3` | PAT_DROP_CALC(v2=quant_calc->v3=c_pat_entity_matching) |
| 16 | `mock-2026-06-g2-19` | batch_02 | `quant_calc+h2` → `causal_mech+h2` | PAT_DROP_CALC(v2=quant_calc->v3=c_pat_causal_mech) |
| 17 | `mock-2026-10-g2-19` | batch_02 | `quant_calc+h3` → `entity_matching+h3` | PAT_DROP_CALC(v2=quant_calc->v3=c_pat_entity_matching) |

### Tier 2 (41건) — 체계적 편향 신호 (`data_trend` 이동 · 시각 경계 · `cross` 극단 배치)
- 주요 사유: `DATA_TREND_MIGR`(26), `SEC_VIS_DIFF:b_photo_illust`(8), `CROSS_BATCH_EDGE`(6), `SEC_VIS_DIFF:b_model_spatial`(5), `SEC_VIS_DIFF:b_process_schema`(1)

| # | 문항 ID | 배치 | v2 → v3 | 핵심 사유 |
|---:|---|---|---|---|
| 1 | `mock-2026-09-g1-24` | batch_09 | `data_trend+h2` → `direct_concept+h1` | DATA_TREND_MIGR(->v3=direct_concept), HOPS_SHIFT_1(2->1), MASK_V2_GAP(v2_unk=2,v3_mask=0.0) |
| 2 | `mock-2026-10-g2-12` | batch_05 | `concept+h1` → `direct_concept+h1` | SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1), SEC_VIS_DIFF:b_model_spatial(v2=1->v3=0), POST_REPAIR:AUTO_MULTI_PANEL |
| 3 | `kice-2028-sample-08` | batch_06 | `data_trend+h2` → `data_trend+h2` | SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1), SEC_VIS_DIFF:b_model_spatial(v2=1->v3=0) |
| 4 | `mock-2025-06-g1-08` | batch_09 | `concept+h1` → `direct_concept+h1` | SEC_VIS_DIFF:b_process_schema(v2=0->v3=1), POST_REPAIR:AUTO_MULTI_PANEL |
| 5 | `mock-2025-06-g1-19` | batch_08 | `concept+h1` → `direct_concept+h1` | SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1), SEC_VIS_DIFF:b_model_spatial(v2=1->v3=0) |
| 6 | `mock-2025-09-g1-23` | batch_05 | `data_trend+h1` → `data_trend+h2` | CROSS_BATCH_EDGE(batch_05:v2_syn=1,v3_cross=0), HOPS_SHIFT_1(1->2) |
| 7 | `mock-2025-10-g1-07` | batch_01 | `concept+h2` → `direct_concept+h1` | SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1), HOPS_SHIFT_1(2->1) |
| 8 | `mock-2025-10-g1-08` | batch_02 | `data_trend+h2` → `entity_matching+h2` | DATA_TREND_MIGR(->v3=entity_matching), HINT_MISS:b_graph |
| 9 | `mock-2025-10-g1-15` | batch_08 | `data_trend+h1` → `causal_mech+h2` | DATA_TREND_MIGR(->v3=causal_mech), HOPS_SHIFT_1(1->2) |
| 10 | `mock-2025-10-g1-20` | batch_04 | `data_trend+h3` → `causal_mech+h2` | DATA_TREND_MIGR(->v3=causal_mech), HOPS_SHIFT_1(3->2) |
| 11 | `mock-2025-10-g1-21` | batch_05 | `data_trend+h2` → `causal_mech+h2` | DATA_TREND_MIGR(->v3=causal_mech), CROSS_BATCH_EDGE(batch_05:v2_syn=1,v3_cross=0) |
| 12 | `mock-2025-10-g1-23` | batch_07 | `data_trend+h3` → `quant_calc+h2` | DATA_TREND_MIGR(->v3=quant_calc), HOPS_SHIFT_1(3->2) |
| 13 | `mock-2026-03-g2-16` | batch_04 | `inquiry_control+h2` → `inquiry_design+h2` | CROSS_BATCH_EDGE(batch_04:v2_syn=1,v3_cross=0), HINT_MISS:b_graph |
| 14 | `mock-2026-03-g2-22` | batch_08 | `data_trend+h2` → `causal_mech+h3` | DATA_TREND_MIGR(->v3=causal_mech), HOPS_SHIFT_1(2->3) |
| 15 | `mock-2026-06-g2-08` | batch_02 | `data_trend+h2` → `entity_matching+h2` | DATA_TREND_MIGR(->v3=entity_matching), MASK_V2_GAP(v2_unk=0,v3_mask=0.5) |
| 16 | `mock-2026-06-g2-18` | batch_01 | `data_trend+h2` → `entity_matching+h3` | DATA_TREND_MIGR(->v3=entity_matching), HOPS_SHIFT_1(2->3) |
| 17 | `mock-2026-09-g1-01` | batch_08 | `concept+h1` → `direct_concept+h1` | SEC_VIS_DIFF:b_model_spatial(v2=1->v3=0), POST_REPAIR:AUTO_MULTI_PANEL |
| 18 | `mock-2026-09-g1-08` | batch_05 | `data_trend+h3` → `causal_mech+h3` | DATA_TREND_MIGR(->v3=causal_mech), CROSS_BATCH_EDGE(batch_05:v2_syn=0,v3_cross=1) |
| 19 | `mock-2026-09-g2-13` | batch_03 | `data_trend+h2` → `causal_mech+h2` | DATA_TREND_MIGR(->v3=causal_mech), HINT_MISS:b_graph |
| 20 | `mock-2026-09-g2-15` | batch_05 | `data_trend+h2` → `entity_matching+h3` | DATA_TREND_MIGR(->v3=entity_matching), HOPS_SHIFT_1(2->3) |
| 21 | `mock-2026-09-g2-23` | batch_01 | `data_trend+h2` → `causal_mech+h3` | DATA_TREND_MIGR(->v3=causal_mech), HOPS_SHIFT_1(2->3) |
| 22 | `mock-2026-10-g1-03` | batch_06 | `concept+h1` → `direct_concept+h1` | SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1), POST_REPAIR:AUTO_MULTI_PANEL |
| 23 | `mock-2026-10-g1-07` | batch_09 | `concept+h1` → `direct_concept+h1` | SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1), POST_REPAIR:AUTO_MULTI_PANEL |
| 24 | `kice-2028-sample-13` | batch_07 | `data_trend+h2` → `entity_matching+h2` | DATA_TREND_MIGR(->v3=entity_matching) |
| 25 | `kice-2028-sample-22` | batch_03 | `data_trend+h2` → `causal_mech+h2` | DATA_TREND_MIGR(->v3=causal_mech) |
| 26 | `mock-2025-06-g1-04` | batch_08 | `concept+h1` → `direct_concept+h1` | SEC_VIS_DIFF:b_photo_illust(v2=0->v3=1) |
| 27 | `mock-2025-06-g1-09` | batch_01 | `data_trend+h2` → `entity_matching+h2` | DATA_TREND_MIGR(->v3=entity_matching) |
| 28 | `mock-2025-06-g1-13` | batch_04 | `concept+h2` → `entity_matching+h2` | CROSS_BATCH_EDGE(batch_04:v2_syn=0,v3_cross=1) |
| 29 | `mock-2025-06-g1-18` | batch_07 | `data_trend+h3` → `entity_matching+h3` | DATA_TREND_MIGR(->v3=entity_matching) |
| 30 | `mock-2025-09-g1-10` | batch_01 | `concept+h2` → `entity_matching+h2` | SEC_VIS_DIFF:b_model_spatial(v2=0->v3=1) |
| 31 | `mock-2025-09-g1-22` | batch_04 | `data_trend+h3` → `entity_matching+h3` | DATA_TREND_MIGR(->v3=entity_matching) |
| 32 | `mock-2026-03-g2-03` | batch_03 | `concept+h1` → `direct_concept+h1` | SEC_VIS_DIFF:b_photo_illust(v2=1->v3=0) |
| 33 | `mock-2026-06-g1-02` | batch_03 | `data_trend+h1` → `direct_concept+h1` | DATA_TREND_MIGR(->v3=direct_concept) |
| 34 | `mock-2026-06-g1-11` | batch_08 | `data_trend+h1` → `direct_concept+h1` | DATA_TREND_MIGR(->v3=direct_concept) |
| 35 | `mock-2026-06-g1-22` | batch_09 | `data_trend+h3` → `causal_mech+h3` | DATA_TREND_MIGR(->v3=causal_mech) |
| 36 | `mock-2026-09-g2-05` | batch_05 | `concept+h1` → `direct_concept+h1` | CROSS_BATCH_EDGE(batch_05:v2_syn=1,v3_cross=0) |
| 37 | `mock-2026-09-g2-07` | batch_07 | `data_trend+h2` → `entity_matching+h2` | DATA_TREND_MIGR(->v3=entity_matching) |
| 38 | `mock-2026-10-g2-08` | batch_01 | `data_trend+h2` → `direct_concept+h2` | DATA_TREND_MIGR(->v3=direct_concept) |
| 39 | `mock-2026-10-g2-10` | batch_03 | `data_trend+h2` → `causal_mech+h2` | DATA_TREND_MIGR(->v3=causal_mech) |
| 40 | `mock-2026-10-g2-15` | batch_08 | `data_trend+h2` → `causal_mech+h2` | DATA_TREND_MIGR(->v3=causal_mech) |
| 41 | `mock-2026-10-g2-22` | batch_04 | `data_trend+h2` → `causal_mech+h2` | DATA_TREND_MIGR(->v3=causal_mech) |

### Tier 3 (42건) — 경계선 · 후처리 보정 · 1홉 이동 · `mask` 괴리
- 주요 사유: `HOPS_SHIFT_1`(17), `POST_REPAIR:AUTO_MULTI_PANEL`(14), `MASK_V2_GAP`(7), `HINT_MISS:b_graph`(5), `HINT_MISS:b_exp_setup`(1)

| # | 문항 ID | 배치 | v2 → v3 | 핵심 사유 |
|---:|---|---|---|---|
| 1 | `mock-2026-10-g1-08` | batch_01 | `concept+h2` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL, HOPS_SHIFT_1(2->1) |
| 2 | `mock-2026-10-g2-18` | batch_01 | `concept+h2` → `direct_concept+h1` | HOPS_SHIFT_1(2->1), MASK_V2_GAP(v2_unk=2,v3_mask=0.0) |
| 3 | `mock-2025-06-g1-02` | batch_06 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |
| 4 | `mock-2025-06-g1-24` | batch_03 | `concept+h2` → `entity_matching+h2` | MASK_V2_GAP(v2_unk=0,v3_mask=0.5) |
| 5 | `mock-2025-09-g1-02` | batch_05 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |
| 6 | `mock-2025-09-g1-09` | batch_09 | `concept+h2` → `direct_concept+h1` | HOPS_SHIFT_1(2->1) |
| 7 | `mock-2025-09-g1-11` | batch_02 | `concept+h2` → `entity_matching+h2` | MASK_V2_GAP(v2_unk=0,v3_mask=0.5) |
| 8 | `mock-2025-09-g1-12` | batch_03 | `concept+h1` → `entity_matching+h2` | HOPS_SHIFT_1(1->2) |
| 9 | `mock-2025-09-g1-13` | batch_04 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |
| 10 | `mock-2025-09-g1-17` | batch_08 | `concept+h2` → `causal_mech+h2` | POST_REPAIR:AUTO_MULTI_PANEL |
| 11 | `mock-2025-09-g1-19` | batch_01 | `concept+h1` → `entity_matching+h2` | HOPS_SHIFT_1(1->2) |
| 12 | `mock-2025-10-g1-01` | batch_06 | `concept+h1` → `direct_concept+h1` | HINT_MISS:b_graph |
| 13 | `mock-2025-10-g1-06` | batch_09 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |
| 14 | `mock-2025-10-g1-12` | batch_05 | `concept+h1` → `causal_mech+h2` | HOPS_SHIFT_1(1->2) |
| 15 | `mock-2025-10-g1-14` | batch_07 | `concept+h2` → `entity_matching+h2` | HINT_MISS:b_graph |
| 16 | `mock-2025-10-g1-18` | batch_02 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |
| 17 | `mock-2025-10-g1-22` | batch_06 | `concept+h1` → `causal_mech+h2` | HOPS_SHIFT_1(1->2) |
| 18 | `mock-2025-10-g1-24` | batch_08 | `concept+h2` → `entity_matching+h3` | HOPS_SHIFT_1(2->3) |
| 19 | `mock-2026-03-g2-04` | batch_04 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |
| 20 | `mock-2026-06-g1-01` | batch_02 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |
| 21 | `mock-2026-06-g1-04` | batch_04 | `concept+h1` → `direct_concept+h1` | MASK_V2_GAP(v2_unk=3,v3_mask=0.0) |
| 22 | `mock-2026-06-g1-08` | batch_06 | `concept+h1` → `entity_matching+h2` | HOPS_SHIFT_1(1->2) |
| 23 | `mock-2026-06-g1-24` | batch_02 | `concept+h2` → `entity_matching+h3` | HOPS_SHIFT_1(2->3) |
| 24 | `mock-2026-06-g1-25` | batch_03 | `concept+h2` → `entity_matching+h2` | MASK_V2_GAP(v2_unk=0,v3_mask=0.5) |
| 25 | `mock-2026-06-g2-01` | batch_04 | `concept+h1` → `direct_concept+h1` | HINT_MISS:b_graph |
| 26 | `mock-2026-09-g1-04` | batch_01 | `concept+h1` → `direct_concept+h1` | HINT_MISS:b_graph |
| 27 | `mock-2026-09-g1-05` | batch_02 | `concept+h1` → `direct_concept+h1` | MASK_V2_GAP(v2_unk=2,v3_mask=0.0) |
| 28 | `mock-2026-09-g1-16` | batch_03 | `concept+h2` → `direct_concept+h1` | HOPS_SHIFT_1(2->1) |
| 29 | `mock-2026-09-g1-21` | batch_06 | `concept+h2` → `causal_mech+h3` | HOPS_SHIFT_1(2->3) |
| 30 | `mock-2026-09-g2-04` | batch_04 | `concept+h2` → `direct_concept+h1` | HOPS_SHIFT_1(2->1) |
| 31 | `mock-2026-09-g2-06` | batch_06 | `concept+h2` → `causal_mech+h2` | POST_REPAIR:AUTO_MULTI_PANEL |
| 32 | `mock-2026-09-g2-09` | batch_09 | `data_trend+h1` → `data_trend+h2` | HOPS_SHIFT_1(1->2) |
| 33 | `mock-2026-09-g2-14` | batch_04 | `concept+h2` → `causal_mech+h2` | HINT_MISS:b_exp_setup |
| 34 | `mock-2026-10-g1-12` | batch_04 | `concept+h2` → `entity_matching+h2` | MASK_V2_GAP(v2_unk=0,v3_mask=0.5) |
| 35 | `mock-2026-10-g1-13` | batch_05 | `concept+h1` → `causal_mech+h2` | HOPS_SHIFT_1(1->2) |
| 36 | `mock-2026-10-g1-14` | batch_06 | `concept+h2` → `causal_mech+h2` | POST_REPAIR:AUTO_MULTI_PANEL |
| 37 | `mock-2026-10-g1-19` | batch_09 | `concept+h1` → `causal_mech+h2` | HOPS_SHIFT_1(1->2) |
| 38 | `mock-2026-10-g1-20` | batch_01 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |
| 39 | `mock-2026-10-g2-03` | batch_07 | `concept+h2` → `entity_matching+h2` | HINT_MISS:b_graph |
| 40 | `mock-2026-10-g2-07` | batch_09 | `concept+h2` → `entity_matching+h2` | POST_REPAIR:AUTO_MULTI_PANEL |
| 41 | `mock-2026-10-g2-13` | batch_06 | `data_trend+h2` → `data_trend+h3` | HOPS_SHIFT_1(2->3) |
| 42 | `mock-2026-10-g2-16` | batch_09 | `concept+h1` → `direct_concept+h1` | POST_REPAIR:AUTO_MULTI_PANEL |