# GEPA v3 Coevolution Audit (r3_track_a_smoke)

- **총 평가 호출 수 (`eval_traces.jsonl`):** `16` (캐시 히트 `0`건 제외)
- **총 Reflection 호출 수 (`reflection_traces.jsonl`):** `4`
- **Judge JSON 파싱 실패 건수:** `0`
- **고득점 문항 (`>= 0.85`, 보상 해킹 점검 대상):** `11`건
- **솔버 통과 후 저득점 (`< 0.60`, 과도한 감점/오판 점검 대상):** `0`건

## 1. 단계별 중단 분포 (`stage_stopped`)
| 단계 | 건수 | 비율 |
| :--- | :-: | :-: |
| `passed_all` | 11 | 68.8% |
| `hard_gate` | 3 | 18.8% |
| `stage1_blueprint` | 2 | 12.5% |

## 2. Hard Gate 오류 태그 빈도 (실측 로그)
| 오류 태그 | 건수 |
| :--- | :-: |
| `Z_NUISANCE_PAST_OVERLAP` | 3 |
| `BLUEPRINT_BOGI_MISMATCH` | 2 |
| `DEAD_CLUE_UNUSED_SYMBOL` | 1 |

## 3. 차원별 탈락 빈도 (`failed_dimensions`)
| 차원 | 탈락 건수 |
| :--- | :-: |
| `hard_gate` | 3 |
| `stage1_blueprint` | 2 |

## 4. 솔버 통과 후 저득점 사례 (과도한 감점 / Near-Miss 점검용, 최대 10건)
- *(해당 사례 없음)*

## 5. 고득점 문항 (`>= 0.85`, 보상 해킹 스팟체크용, 최대 10건)
| eval_id | cand | task_id | score | stage_stopped |
| :-: | :--- | :--- | :-: | :--- |
| 2 | `9b722126ea` | `val_10통과1-02-05_partial_ox_matrix` | `1.000` | `passed_all` |
| 3 | `9b722126ea` | `val_10통과2-01-02_verbalized_visual` | `1.000` | `passed_all` |
| 4 | `9b722126ea` | `val_10통과2-02-05_unified_realworld_spec` | `1.000` | `passed_all` |
| 5 | `9b722126ea` | `train_10통과2-02-03_verbalized_visual` | `1.000` | `passed_all` |
| 6 | `9b722126ea` | `train_10통과2-01-04_constraint_puzzle` | `1.000` | `passed_all` |
| 8 | `9178a627a3` | `train_10통과2-01-04_constraint_puzzle` | `1.000` | `passed_all` |
| 10 | `9b722126ea` | `train_10통과1-01-02_unified_realworld_spec` | `1.000` | `passed_all` |
| 11 | `4b592e0bc2` | `train_10통과1-01-02_unified_realworld_spec` | `1.000` | `passed_all` |
| 12 | `4b592e0bc2` | `train_10통과1-03-03_verbalized_visual` | `1.000` | `passed_all` |
| 15 | `4b592e0bc2` | `val_10통과2-01-02_verbalized_visual` | `1.000` | `passed_all` |

## 6. v3 공진화 · 비대화 · QD · Judge 감사 추이
- **Val 2-Way BPC 실행 건수:** `5` | **평균 BPDE:** `0.000` | **위치 충돌률:** `0.0%`

| 라운드 | 총 글자수 | QD 니치 수 | Trip-Wire FPR | Judge 갱신 | 압축/롤백 |
| :-: | :-: | :-: | :-: | :-: | :--- |
| 1 | 2125 | 6 | 0.0% | False | none |

## 7. 역할별 토큰 원장 (Per-Role Token Ledger)
| 역할 | 호출 | 실패 | 재시도 | Input tok | Output tok | Thinking tok | Cache Read tok | Total tok | 소요(s) |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| `gen` | 30 | 0 | 0 | 171,591 | 88,813 | 43,223 | 0 | 260,404 | 554.9 |
| `judge` | 39 | 0 | 0 | 312,630 | 37,215 | 22,323 | 88,949 | 349,845 | 522.6 |
| `reflection` | 4 | 0 | 0 | 32,935 | 19,667 | 13,753 | 20,141 | 52,602 | 243.0 |
| `solver` | 11 | 0 | 0 | 41,716 | 17,121 | 10,374 | 0 | 58,837 | 129.3 |
| **합계** | **84** | **0** | **0** | **558,872** | **162,816** | **89,673** | **109,090** | **721,688** | **1449.8** |
