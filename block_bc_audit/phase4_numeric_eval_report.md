# Phase 4 수치적 평가 리포트 (7대 목적함수 정량 감사)

- **종합 가중 점수 (Composite):** **`0.9165` / 1.0000**
- **평가 대상:** `master_287_v3_19d.json` (Gold 75 + Phase 4 신규 212 = 287문항)

## 1. 7대 목적함수 종합 스코어카드

| 목적함수 | 가중치 | 점수 | 핵심 관측치 |
|---|---:|---:|---|
| `O1_Inv_Structural` | 0.15 | **0.9835** | Raw `INV-1~5` 212/212 (100%), 무보정 통과 190/212 (96.7%, 보정 22건 전부 `AUTO_MULTI_PANEL`) |
| `O2_CodeHint_Alignment` | 0.15 | **0.9387** | 고정밀 힌트 평균 F1=0.904, Gold75 대비 캘리브레이션 격차=0.027 |
| `O3_Dist_Consistency` | 0.15 | **0.9692** | `mocks2022` JSD유사도 평균=0.984, `kice2028` 평균=0.925 |
| `O4_V2_Migration_Fidelity` | 0.15 | **0.9023** | `v2` 공유시각 평균 κ=0.941 (Gold75=0.974), `hops` κ=0.734, `concept` 분해 정합=99.3% |
| `O5_Cluster_Quality` | 0.15 | **0.8165** | 287문항 `E_G1_12` K=10: Sil=0.592, Pur_C6=0.976, R²=0.845, Bal=0.857 |
| `O6_Orthogonality_A` | 0.10 | **0.7897** | `NMI(Block A, CA')`=0.210 → 직교성 0.790 (Phase 3 Gold75=0.482 대비 대폭 개선) |
| `O7_Batch_Stability` | 0.15 | **0.9731** | 9개 병렬 배치 동질성 검정(p≥0.05): 5/5 통과 |

## 2. 세부 진단: 코드 힌트 캘리브레이션 (`O2`)

| 태그 | Gold75 일치율 | Phase4 일치율 | Gold75 F1 | Phase4 F1 | 격차 |
|---|---:|---:|---:|---:|---:|
| `b_table` | 0.987 | 0.981 | 0.980 | 0.962 | 0.005 |
| `b_graph` | 0.947 | 0.958 | 0.875 | 0.862 | 0.011 |
| `b_exp_setup` | 0.987 | 0.986 | 0.947 | 0.889 | 0.001 |
| `b_text_narrative` | 0.827 | 0.863 | 0.755 | 0.800 | 0.036 |
| `b_multi_panel` | 0.773 | 0.854 | 0.805 | 0.831 | 0.080 |

## 3. 세부 진단: `v2` → `v3` 연속성 (`O4`)

| 차원 | Gold75 vs v2 (κ) | Phase4 212 vs v2 (κ) |
|---|---:|---:|
| `b_table` | 0.971 | 0.963 |
| `b_graph` | 1.000 | 1.000 |
| `b_exp_setup` | 1.000 | 0.928 |
| `b_model_spatial` | 0.966 | 0.940 |
| `b_process_schema` | 0.907 | 0.982 |
| `b_photo_illust` | 1.000 | 0.833 |
| `hops` | 0.837 | 0.734 |

## 4. 세부 진단: 9개 배치 동질성 (`O7`)

| 검정 축 | χ² | p-value | 판정 (p≥0.05) |
|---|---:|---:|:---:|
| `hops` | 15.087 | 0.5183 | PASS |
| `cross` | 12.437 | 0.1328 | PASS |
| `mask_nonzero` | 9.940 | 0.2693 | PASS |
| `b_multi_panel` | 7.923 | 0.4410 | PASS |
| `pat_direct_vs_other` | 9.667 | 0.2892 | PASS |

## 5. 다음 턴(LLM 직접 평가) 우선 투입 대상: 고위험 이상치 Top 15 (전체 위험군 11건)

| 순위 | 문항 ID | 배치 | 위험점수 | v2→v3 변화 | 주요 위험 사유 |
|---:|---|---|---:|---|---|
| 1 | `mock-2026-10-g2-20` | batch_03 | 5 | `concept+h2` → `entity_matching+h2` | HINT_MISS:b_table, V2_VIS_DIFF:b_table(v2=1->v3=0) |
| 2 | `mock-2026-06-g1-15` | batch_03 | 4 | `quant_calc+h2` → `causal_mech+h2` | PAT_DROP_CALC(v2=quant_calc->v3=c_pat_causal_mech), POST_REPAIR:REAUDIT_25_ERROR:pat:quant_calc->causal_mech |
| 3 | `mock-2026-09-g2-02` | batch_03 | 4 | `concept+h1` → `quant_calc+h2` | HOPS_SHIFT(1->2), PAT_SURPRISE_UPGRADE(v2=concept->v3=c_pat_quant_calc) |
| 4 | `mock-2025-09-g1-08` | batch_08 | 3 | `inquiry_control+h1` → `direct_concept+h1` | PAT_DROP_INQ(v2=inquiry_control->v3=c_pat_direct_concept) |
| 5 | `mock-2026-03-g2-18` | batch_05 | 3 | `inquiry_control+h2` → `causal_mech+h2` | PAT_DROP_INQ(v2=inquiry_control->v3=c_pat_causal_mech) |
| 6 | `mock-2026-03-g2-24` | batch_01 | 3 | `quant_calc+h3` → `entity_matching+h3` | PAT_DROP_CALC(v2=quant_calc->v3=c_pat_entity_matching) |
| 7 | `mock-2026-06-g2-01` | batch_04 | 3 | `concept+h1` → `direct_concept+h1` | HINT_MISS:b_graph, POST_REPAIR:LLM_EVAL_MINOR:mask:0.0->0.5 |
| 8 | `mock-2026-06-g2-19` | batch_02 | 3 | `quant_calc+h2` → `causal_mech+h2` | PAT_DROP_CALC(v2=quant_calc->v3=c_pat_causal_mech) |
| 9 | `mock-2026-10-g1-24` | batch_04 | 3 | `data_trend+h2` → `causal_mech+h2` | HINT_MISS:b_graph, POST_REPAIR:LLM_EVAL_ERROR:drop_b_graph,cross:1->0 |
| 10 | `mock-2026-10-g2-04` | batch_08 | 3 | `concept+h1` → `causal_mech+h2` | HOPS_SHIFT(1->2), V2_VIS_DIFF:b_table(v2=0->v3=1) |
| 11 | `mock-2026-10-g2-19` | batch_02 | 3 | `quant_calc+h3` → `entity_matching+h3` | PAT_DROP_CALC(v2=quant_calc->v3=c_pat_entity_matching) |