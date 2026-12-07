# GEPA v3 Coevolution Audit (r3_coevolve_smoke_v2)

- **총 평가 호출 수 (`eval_traces.jsonl`):** `20` (캐시 히트 `0`건 제외)
- **총 Reflection 호출 수 (`reflection_traces.jsonl`):** `4`
- **Judge JSON 파싱 실패 건수:** `0`
- **고득점 문항 (`>= 0.85`, 보상 해킹 점검 대상):** `11`건
- **솔버 통과 후 저득점 (`< 0.60`, 과도한 감점/오판 점검 대상):** `1`건

## 1. 단계별 중단 분포 (`stage_stopped`)
| 단계 | 건수 | 비율 |
| :--- | :-: | :-: |
| `passed_all` | 11 | 55.0% |
| `stage1_blueprint` | 6 | 30.0% |
| `quality_eval` | 3 | 15.0% |

## 2. Hard Gate 오류 태그 빈도 (실측 로그)
| 오류 태그 | 건수 |
| :--- | :-: |
| `Z_NUISANCE_PAST_OVERLAP` | 6 |

## 3. 차원별 탈락 빈도 (`failed_dimensions`)
| 차원 | 탈락 건수 |
| :--- | :-: |
| `stage1_blueprint` | 6 |
| `z_core_reasoning_depth` | 3 |
| `distractor_and_bogi_quality` | 1 |

## 4. 솔버 통과 후 저득점 사례 (과도한 감점 / Near-Miss 점검용, 최대 10건)
| eval_id | cand | task_id | score | failed_dimensions |
| :-: | :--- | :--- | :-: | :--- |
| 4 | `9b722126ea` | `val_10통과2-02-05_unified_realworld_spec` | `0.520` | z_core_reasoning_depth, distractor_and_bogi_quality |

## 5. 고득점 문항 (`>= 0.85`, 보상 해킹 스팟체크용, 최대 10건)
| eval_id | cand | task_id | score | stage_stopped |
| :-: | :--- | :--- | :-: | :--- |
| 1 | `9b722126ea` | `val_10통과1-03-05_partial_ox_matrix` | `1.000` | `passed_all` |
| 2 | `9b722126ea` | `val_10통과1-02-05_partial_ox_matrix` | `1.000` | `passed_all` |
| 3 | `9b722126ea` | `val_10통과2-01-02_verbalized_visual` | `1.000` | `passed_all` |
| 6 | `9b722126ea` | `train_10통과2-02-03_verbalized_visual` | `1.000` | `passed_all` |
| 7 | `ee8563c0be` | `train_10통과2-02-03_verbalized_visual` | `1.000` | `passed_all` |
| 8 | `ee8563c0be` | `train_10통과2-01-04_constraint_puzzle` | `1.000` | `passed_all` |
| 11 | `ee8563c0be` | `val_10통과2-01-02_verbalized_visual` | `1.000` | `passed_all` |
| 15 | `b3a6f31b3a` | `train_10통과1-01-02_unified_realworld_spec` | `1.000` | `passed_all` |
| 16 | `b3a6f31b3a` | `train_10통과1-03-03_verbalized_visual` | `1.000` | `passed_all` |
| 19 | `b3a6f31b3a` | `val_10통과2-01-02_verbalized_visual` | `1.000` | `passed_all` |

## 6. v3 공진화 · 비대화 · QD · Judge 감사 추이
- **Val 2-Way BPC 실행 건수:** `8` | **평균 BPDE:** `0.000` | **위치 충돌률:** `0.0%`

| 라운드 | 총 글자수 | QD 니치 수 | Trip-Wire FPR | Judge 갱신 | 압축/롤백 |
| :-: | :-: | :-: | :-: | :-: | :--- |
| 1 | 2125 | 6 | 0.0% | True | none |

## 7. 역할별 토큰 원장 (Per-Role Token Ledger)
| 역할 | 호출 | 실패 | 재시도 | Input tok | Output tok | Thinking tok | Cache Read tok | Total tok | 소요(s) |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| `gen` | 34 | 0 | 0 | 194,961 | 100,574 | 48,880 | 0 | 295,535 | 610.9 |
| `judge` | 48 | 0 | 0 | 227,472 | 39,163 | 27,827 | 0 | 266,635 | 453.1 |
| `reflection` | 4 | 0 | 0 | 15,393 | 16,008 | 13,497 | 0 | 31,401 | 176.6 |
| `solver` | 14 | 0 | 0 | 53,734 | 20,786 | 12,248 | 0 | 74,520 | 159.7 |
| **합계** | **100** | **0** | **0** | **491,560** | **176,531** | **102,452** | **0** | **668,091** | **1400.3** |
