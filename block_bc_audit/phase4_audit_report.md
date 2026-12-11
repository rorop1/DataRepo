# Phase 4: 287문항 `v3_19d` 전면 태깅 및 무결성 감사 리포트

- **마스터 산출물:** `block_bc_audit/master_287_v3_19d.json` (**287문항**: `pilot_75` 골드 75 + Phase 4 `E4_A` 212)
- **배치 완수율:** 9/9 배치, 212/212문항 누락·중복 **0건**
- **Raw `INV-1~5` 위반 (후처리 전):** 0 / 212건 (100.0% Clean)
- **후처리 보정(`repair_prediction_v3`) 적용:** 22 / 212건
- **최종 `INV-1~5` 무결성 (287문항 전체):** **287 / 287 (100.0%, 위반 0건)**
- **경계/HITL 검토 플래그:** 32건 (`phase4_hitl_flags.json`)

## 1. 6대 주 추론 원형 분포 (212 신규 vs 287 전체)

| 추론 원형 | Phase 4 (212) | 전체 (287) | 전체 비중 |
|---|---:|---:|---:|
| `c_pat_direct_concept` | 85 | 108 | 37.6% |
| `c_pat_entity_matching` | 58 | 81 | 28.2% |
| `c_pat_causal_mech` | 35 | 42 | 14.6% |
| `c_pat_data_trend` | 11 | 18 | 6.3% |
| `c_pat_quant_calc` | 16 | 25 | 8.7% |
| `c_pat_inquiry_design` | 7 | 13 | 4.5% |

## 2. `Block B'` 8D 표상 태그 분포 (287 전체)

| 태그 | 문항 수 | 비중 |
|---|---:|---:|
| `b_table` | 80 | 27.9% |
| `b_graph` | 43 | 15.0% |
| `b_exp_setup` | 24 | 8.4% |
| `b_model_spatial` | 98 | 34.1% |
| `b_process_schema` | 47 | 16.4% |
| `b_photo_illust` | 51 | 17.8% |
| `b_text_narrative` | 83 | 28.9% |
| `b_multi_panel` | 160 | 55.7% |

## 3. 추론 홉 · 패널 연결 · 은닉도 분포 (287 전체)

- **추론 홉:** `hops=1`: 105 (36.6%), `hops=2`: 154 (53.7%), `hops=3`: 28 (9.8%)
- **`c_cross_panel_link`:** `0`: 220, `1`: 67 (23.3%)
- **`c_hidden_masking`:** `0.0`: 134, `0.5`: 90, `1.0`: 63

## 4. 후처리 보정 내역 (`repair_prediction_v3`)

- `kice-2028-sample-05` (batch_05): AUTO_MULTI_PANEL
- `kice-2028-sample-24` (batch_05): AUTO_MULTI_PANEL
- `mock-2025-06-g1-02` (batch_06): AUTO_MULTI_PANEL
- `mock-2025-06-g1-08` (batch_09): AUTO_MULTI_PANEL
- `mock-2025-09-g1-02` (batch_05): AUTO_MULTI_PANEL
- `mock-2025-09-g1-13` (batch_04): AUTO_MULTI_PANEL
- `mock-2025-09-g1-17` (batch_08): AUTO_MULTI_PANEL
- `mock-2025-10-g1-06` (batch_09): AUTO_MULTI_PANEL
- `mock-2025-10-g1-18` (batch_02): AUTO_MULTI_PANEL
- `mock-2026-03-g2-04` (batch_04): AUTO_MULTI_PANEL
- `mock-2026-06-g1-01` (batch_02): AUTO_MULTI_PANEL
- `mock-2026-09-g1-01` (batch_08): AUTO_MULTI_PANEL
- `mock-2026-09-g2-06` (batch_06): AUTO_MULTI_PANEL
- `mock-2026-10-g1-03` (batch_06): AUTO_MULTI_PANEL
- `mock-2026-10-g1-07` (batch_09): AUTO_MULTI_PANEL
- `mock-2026-10-g1-08` (batch_01): AUTO_MULTI_PANEL
- `mock-2026-10-g1-14` (batch_06): AUTO_MULTI_PANEL
- `mock-2026-10-g1-20` (batch_01): AUTO_MULTI_PANEL
- `mock-2026-10-g2-04` (batch_08): AUTO_MULTI_PANEL
- `mock-2026-10-g2-07` (batch_09): AUTO_MULTI_PANEL
- `mock-2026-10-g2-12` (batch_05): AUTO_MULTI_PANEL
- `mock-2026-10-g2-16` (batch_09): AUTO_MULTI_PANEL