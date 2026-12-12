# Algo V3.1 Multi-Objective Optimization Report

- **총 평가 기록:** 1건 (1개 설정)
- **Pareto Front (Rank 1):** `C13`
- **Knee Point (최적 균형점):** `C13`

## 1. 세대별 누적 Hypervolume (HV, 4D Core Pareto `f5,f3,f6,f7` in `[0,1]^4`)

| Generation | Cumulative HV |
|---:|---:|
| Gen 1 | 0.0321 |

## 2. 설정별 7D 지표 & 4D 핵심 파레토 판정 (`f5, f3, f6, f7` / 안전·정합성은 Hard Gate)

| Config | Gen | Cells | Feasible | Rank1 | f1(SP) | f2(Solve) | f3(Nov) | f4(Safe) | f5(Judge) | f6(Eff) | f7(Ctx) | UtopiaDist |
|---|---:|---:|:---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `C13` | 1 | 1 | PASS | **KNEE** | 1.000 | 1.000 | 0.882 | 1.000 | 0.094 | 0.509 | 0.776 | 1.061 |

## 3. 4대 가정 축별 주효과(Ablation) 분석

### `topology`
| Value | n | Feasible | f1 | f2 | f3 | f4 | f5 | f6 | f7 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `trap_first_reverse` | 1 | 100% | 1.000 | 1.000 | 0.882 | 1.000 | 0.094 | 0.509 | 0.776 |

### `guard_policy`
| Value | n | Feasible | f1 | f2 | f3 | f4 | f5 | f6 | f7 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `explicit_boundary` | 1 | 100% | 1.000 | 1.000 | 0.882 | 1.000 | 0.094 | 0.509 | 0.776 |

### `donor_policy`
| Value | n | Feasible | f1 | f2 | f3 | f4 | f5 | f6 | f7 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `tier_boost_3` | 1 | 100% | 1.000 | 1.000 | 0.882 | 1.000 | 0.094 | 0.509 | 0.776 |

### `critic_mode`
| Value | n | Feasible | f1 | f2 | f3 | f4 | f5 | f6 | f7 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `blind_solve` | 1 | 100% | 1.000 | 1.000 | 0.882 | 1.000 | 0.094 | 0.509 | 0.776 |
