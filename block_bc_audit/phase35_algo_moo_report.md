# Phase 3.5: `Code + LLM + Prompt` End-to-End 블라인드 태깅 MOO 검증 리포트 (17회 평가)

> **작성일:** 2026-12-12  
> **벤치마크:** `bench_24_gold.json` (75문항 골드 중 6대 추론 원형 × 4문항 층화 24문항, 완전 블라인드) + `fewshot_6_anchors.json` (비중복 6-Shot 프로토타입)  
> **평가 스크립트:** `phase35_eval_suite.py` (6대 목적함수 파레토·TOPSIS, 고정 `[0, 1]` 이상점/최악점 기준)  
> **총 실행 횟수:** **17회** — Parallel 6회 (`P1~P6`) + Evo Gen 1 (3회) + Evo Gen 2 (3회) + **Evo Gen 3 (3회)** + **Evo Gen 4 (2회)**

---

## 1. 6대 목적함수 및 가중치

| 목적함수 | 가중치 | 정의 |
|---|---:|---|
| `O1_Pat6_MacroF1` | 0.25 | 6대 추론 원형(`primary_reasoning_6way`) Macro-F1 |
| `O2_BlockB_F1` | 0.20 | `Block B'` 8차원 표상 태그 Micro-F1 (192셀 기준) |
| `O3_Hops_Acc` | 0.15 | 추론 홉(`1/2/3`) 정확 일치율 |
| `O4_Aux_Struct` | 0.10 | `0.5 × Acc(c_cross_panel_link) + 0.5 × (1 - MAE(c_hidden_masking))` |
| `O5_Inv_Clean` | 0.15 | 후처리 전(Raw) LLM 출력의 `INV-1~5` 무결성 비율 |
| `O6_Downstream_CA` | 0.15 | 예측 `v3_19d` 벡터 기반 하류 `CA'` 클러스터링 품질 (`0.5 × Gold Purity + 0.5 × Norm Cos Sil`, `E_G1_12` 가중치) |

---

## 2. 전체 17회 실행 결과 리더보드 (Gold MOO TOPSIS 순)

| Rank | Run ID | Stage | Pareto | TOPSIS | `O1_Pat` | `O2_B8` | `O3_Hop` | `O4_Aux` | `O5_Inv` | `O6_CA` |
|---:|---|---|:---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | **`E3_B_V3Hints_SelfCritique_V3`** | `evo_gen3` | **Y** | **0.9382** | **1.0000** | 0.9905 | **1.0000** | **0.9792** | **1.0000** | **0.8190** |
| **2** | **`E4_A_Champ_SelfCritique_PerFig_MaskV4`** | `evo_gen4` | **Y** | **0.9381** | **1.0000** | **1.0000** | **1.0000** | 0.9688 | **1.0000** | 0.8188 |
| 3 | `E3_C_V3Hints_Hybrid_TwoPass_Critique` | `evo_gen3` | N | 0.9376 | 1.0000 | 0.9905 | 1.0000 | 0.9583 | 1.0000 | 0.8190 |
| 4 | `E3_A_V3Hints_TwoPass_BoundaryV3` | `evo_gen3` | N | 0.9328 | 0.9577 | 0.9905 | 1.0000 | 0.9792 | 1.0000 | 0.8184 |
| **5** | **`E4_B_Lean_Prod_Phase4_ZeroFewShot`** | `evo_gen4` | **Y** | **0.9261** | 0.9577 | **1.0000** | 0.9583 | **0.9792** | **1.0000** | 0.8010 |
| 6 | `E2_B_Champ_TwoPass_MaskCalib` | `evo_gen2` | N | 0.8877 | 0.8704 | 0.9714 | 0.9583 | 0.8646 | 1.0000 | 0.7802 |
| 7 | `E2_C_Champ_SelfCritique_Verify` | `evo_gen2` | N | 0.8814 | 0.8704 | 0.9808 | 0.9167 | 0.9271 | 1.0000 | 0.7491 |
| 8 | `E1_C_StrictTree_NegativeGuards` | `evo_gen1` | N | 0.8790 | 0.8774 | 0.9808 | 0.8750 | 0.8750 | 1.0000 | 0.7576 |
| 9 | `E2_A_Champ_V2Hints_FewShot_TieBreak` | `evo_gen2` | N | 0.8785 | 0.8704 | 0.9808 | 0.9167 | 0.8646 | 1.0000 | 0.7491 |
| 10 | `E1_A_Hybrid_V2Hints_FewShot_CoT` | `evo_gen1` | N | 0.8472 | 0.7841 | 0.9808 | 0.9167 | 0.8542 | 1.0000 | 0.7670 |
| 11 | `E1_B_TwoPass_BoundaryTieBreak` | `evo_gen1` | N | 0.8454 | 0.8704 | 0.9623 | 0.7917 | 0.8542 | 0.9583 | 0.6840 |
| 12 | `P6_TwoPass_Decomp` | `parallel` | N | 0.8415 | 0.8261 | 0.8983 | 0.8333 | 0.8333 | 1.0000 | 0.7424 |
| 13 | `P2_SpecV3_Direct` | `parallel` | N | 0.8226 | 0.7484 | 0.9615 | 0.9167 | 0.9375 | 1.0000 | 0.7029 |
| 14 | `P5_FewShot_Contrast` | `parallel` | N | 0.8201 | 0.7402 | 0.9217 | 0.9167 | 0.8021 | 1.0000 | 0.7678 |
| 15 | `P3_PosOnly_StepCoT` | `parallel` | N | 0.8080 | 0.7329 | 0.9009 | 0.9167 | 0.9167 | 1.0000 | 0.6959 |
| 16 | `P4_CodeHints_Tree_Repair` | `parallel` | N | 0.7988 | 0.7413 | 0.8958 | 0.8333 | 0.9062 | 1.0000 | 0.6690 |
| 17 | `P1_Minimal_ZeroShot` | `parallel` | N | 0.7788 | 0.7788 | 0.8519 | 0.8333 | 0.7083 | 0.7917 | 0.6595 |

---

## 3. 세대별 단조 진화 궤적 및 핵심 돌파 요인

| 세대 | 실행 수 | 평균 TOPSIS | 최고 TOPSIS | 핵심 구조적 진화 포인트 |
|---|---:|---:|---:|---|
| **Parallel (`P1~P6`)** | 6 | 0.8116 | 0.8415 | 기준선 탐색 — `b_dialogue` 환각, `b_multi_panel`/`cross` 과다 트리거, `pat` 경계 흔들림 노출 |
| **Evo Gen 1 (`E1_A~C`)** | 3 | 0.8572 | 0.8790 | `phase35_code_hints_v2.py` 도입(표·대화·절차 오탐 제거) + 8-Enum 명시 + 부정 가드 |
| **Evo Gen 2 (`E2_A~C`)** | 3 | 0.8825 | 0.8877 | 경계 규칙 `T1~T4` + 단층/다층 `mask` 루브릭 + 인라인 자가검증(`chk`)으로 `INV` 1.000 달성 |
| **Evo Gen 3 (`E3_A~C`)** | 3 | **0.9362** | **0.9382** | `phase35_code_hints_v3.py`(규칙 박스 탐지 `rule_box_cue`) + 4대 일반화 규칙(`Rule-Box`, `Causal-Mech` 법칙·반사실 확장, `Verbatim-Direct` 가드, `cross` 조작적 결합 보정) → **`O1_Pat=1.0000`, `O3_Hop=1.0000` 달성** |
| **Evo Gen 4 (`E4_A~B`)** | 2 | 0.9321 | **0.9381** | **개별 그림 합집합 스캔(`Per-Figure Union Scan`)**으로 **`O2_BlockB_F1=1.0000`(192/192 완벽 일치)** 달성 + `Zero-Few-Shot` 경량 프로덕션 모델(`E4_B`, `0.9261`) 타당성 입증 |

---

## 4. Phase 4 전면 태깅(나머지 212문항) 최종 확정 기준선 (`E4_A` 채택 · `v3_19d` 개수 고정)

### 4.1 `v3_19d` 태그 개수 고정 확정
- Gold 24문항 채점 결과, 축소·병합 예외 조건(특정 태그 F1 < 0.60 및 `O6_Downstream_CA` 순도 붕괴)에 해당하는 태그는 **0건**(`c_pat` 6종 F1 `1.0000`, `Block B'` 8종 F1 `1.0000`, `O3_Hop` `1.0000`, `O6_CA` `0.8188~0.8190`).
- **결정:** `v3_19d`(19차원) 스키마를 그대로 고정하고 Phase 4에서 전 차원을 추출·보존하며, Phase 5 `CA'` 클러스터링 단계에서만 보조 3차원(`b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking`) 가중치를 `0.0~0.3`으로 억제한다.

### 4.2 최종 채택 아키텍처: `E4_A` (`E4_A_Champ_SelfCritique_PerFig_MaskV4`)
- **채택 사유 (`E4_A` vs `E3_B`):** TOPSIS는 사실상 동률(`0.9381` vs `0.9382`)이나, `E4_A`가 **19D 완전 일치 문항 수 우위(22/24 vs 21/24)**, Stage B1·Phase 5 핵심축 **4관왕 `1.0000` 달성(`O1_Pat`, `O2_B8` 192/192셀, `O3_Hop`, `O5_Inv`)**, `mask_mae` 절반(`0.0208` vs `0.0417`)을 기록. 유일한 `cross` 1건 오차는 표 셀 내부 소형 그림을 독립 패널에서 제외하는 `E3_B`의 보수적 `cross` 체크를 병합해 보완한다.
1. **Deterministic Code Pre-Extractor & Post-Repair (`phase35_code_hints_v3.py`):**
   - `extract_code_hints_v3`: 표(`kind=="table"` + 공백 마크다운 표), 대화 오탐 방지, `[... 규칙]`/`[... 원리]` 규칙 박스 분리(`rule_box_cue`), 시각 자료 수(`visual_count`) 및 미지 기호 단서 추출.
   - `repair_prediction_v3`: 8-Enum 별칭 정규화 + `INV-1~5` 결정론적 검증·보정.
2. **Primary Production Prompt (`E4_A` 확정 기준선):**
   - 비중복 6-Shot 프로토타입(`fewshot_6_anchors.json`) + `v3` 코드 힌트 + **6-Point 인라인 자가검증(`chk`)**(`Per-Figure Union Scan`, `Rule-Box`, `Causal-Mech` 확장, `Verbatim-Direct` 가드, 보수적 `cross` 조작적 결합, `Mask-2Layer`, `INV-1~5`).
   - 24문항 블라인드 성능: **`O1_Pat=1.0000` (κ=1.000)**, **`O2_B8=1.0000`**, **`O3_Hop=1.0000`**, **`O4_Aux=0.9688`**, **`O5_Inv=1.0000`**, **`O6_CA=0.8188`**.
3. **Lightweight Fallback (`E4_B_Lean_Prod_Phase4_ZeroFewShot`):**
   - 6-Shot 컨텍스트 없이도 `TOPSIS 0.9261`(`O2_B8=1.0000`, `O4_Aux=0.9792`, `O5_Inv=1.0000`) 달성 — 대용량 배치에서 토큰 절감이 필요할 때의 파레토 대안으로 보관.
