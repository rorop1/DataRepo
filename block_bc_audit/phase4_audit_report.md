# Phase 4: 287문항 `v3_19d` 전면 태깅 및 무결성 감사 리포트

- **마스터 산출물:** `block_bc_audit/master_287_v3_19d.json` (**287문항**: `pilot_75` 골드 75 + Phase 4 `E4_A` 212)
- **배치 완수율:** 9/9 배치, 212/212문항 누락·중복 **0건**
- **Raw `INV-1~5` 위반 (후처리 전):** 0 / 212건 (100.0% Clean)
- **후처리 보정(`repair_prediction_v3`) 적용:** 7 / 212건
- **최종 `INV-1~5` 무결성 (287문항 전체):** **287 / 287 (100.0%, 위반 0건)**
- **경계/HITL 검토 플래그:** 17건 (`phase4_hitl_flags.json`)

## 1. 6대 주 추론 원형 분포 (212 신규 vs 287 전체)

| 추론 원형 | Phase 4 (212) | 전체 (287) | 전체 비중 |
|---|---:|---:|---:|
| `c_pat_direct_concept` | 85 | 108 | 37.6% |
| `c_pat_entity_matching` | 59 | 82 | 28.6% |
| `c_pat_causal_mech` | 36 | 43 | 15.0% |
| `c_pat_data_trend` | 11 | 18 | 6.3% |
| `c_pat_quant_calc` | 14 | 23 | 8.0% |
| `c_pat_inquiry_design` | 7 | 13 | 4.5% |

## 2. `Block B'` 8D 표상 태그 분포 (287 전체)

| 태그 | 문항 수 | 비중 |
|---|---:|---:|
| `b_table` | 80 | 27.9% |
| `b_graph` | 42 | 14.6% |
| `b_exp_setup` | 24 | 8.4% |
| `b_model_spatial` | 98 | 34.1% |
| `b_process_schema` | 47 | 16.4% |
| `b_photo_illust` | 51 | 17.8% |
| `b_text_narrative` | 83 | 28.9% |
| `b_multi_panel` | 138 | 48.1% |

## 3. 추론 홉 · 패널 연결 · 은닉도 분포 (287 전체)

- **추론 홉:** `hops=1`: 105 (36.6%), `hops=2`: 154 (53.7%), `hops=3`: 28 (9.8%)
- **`c_cross_panel_link`:** `0`: 221, `1`: 66 (23.0%)
- **`c_hidden_masking`:** `0.0`: 130, `0.5`: 94, `1.0`: 63

## 4. 후처리 보정 내역 (`repair_prediction_v3`)

- `mock-2025-10-g1-23` (batch_07): LLM_EVAL_ERROR:pat:quant_calc->causal_mech
- `mock-2026-06-g1-15` (batch_03): REAUDIT_25_ERROR:pat:quant_calc->causal_mech
- `mock-2026-06-g2-01` (batch_04): LLM_EVAL_MINOR:mask:0.0->0.5
- `mock-2026-09-g1-08` (batch_05): LLM_EVAL_ERROR:pat:causal_mech->entity_matching
- `mock-2026-10-g1-24` (batch_04): LLM_EVAL_ERROR:drop_b_graph,cross:1->0
- `mock-2026-10-g2-16` (batch_09): REAUDIT_25_MINOR:mask:0.0->0.5
- `mock-2026-10-g2-18` (batch_01): LLM_EVAL_MINOR:mask:0.0->0.5