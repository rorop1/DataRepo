# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-12 (Phase 4 212문항 전면 태깅 + 80문항 독립 LLM 직접평가 + 25문항 후속 타깃 재검수 + 전체 패치 반영 및 7대 목적함수 재검증 완료, `master_287_v3_19d.json` 최종 확정 — Phase 5 착수 준비 완료)

---

## 1. 현재 확정 기준선 및 Phase 4 완료 현황

### 1.1 행 축 (`Block A`, 확정 완료)
- **성취기준·다중 교과 마스터 (287문항):** `retag_pilot/retagged_287_v23.json`
- **820D 벡터 반영 DB:** `01_datasets/vectors/v2/unified_v2_287.db` (`fair_vectors_v2_287.json`)
- **확정 클러스터 (`K=22` Primary + 56건 Secondary):** `block_a_prime_eval/block_a_final_clusters.json` (신규 배정용 중심 벡터: `block_a_centroids_k22_h3.json`)

### 1.2 열 축 스키마 & Phase 4 전면 태깅 완료 (`v3_19d` + `E4_A`)
- **확정 스키마 (19D 고정):** `block_bc_audit/phase3_schema_v3.md` (`Block B' 8D` + `Block C' 11D`, 하드 불변식 `INV-1~5`)
- **골드 앵커 (75문항):** `block_bc_audit/pilot_75_v3_master.json` (6-Shot 프로토타입: `block_bc_audit/phase35_bench/fewshot_6_anchors.json`)
- **Phase 4 212문항 전면 태깅 실행 완료 (9개 병렬 배치, `E4_A` 6-Point Self-Critique):**
  - 배치 준비: `block_bc_audit/phase4_prepare.py` → `block_bc_audit/phase4_batches/batch_01.txt ~ batch_09.txt` (KICE·모의고사 균등 분배, 배치당 23~24문항, `v3` 코드 힌트 포함)
  - 원시 태깅 결과: `block_bc_audit/phase4_runs/batch_01_raw.json ~ batch_09_raw.json` (212/212문항 누락·중복·골드 겹침 **0건**)
  - 최종 확정 마스터 (패치 반영 완료): **`block_bc_audit/master_287_v3_19d.json`** (`pilot_75` 골드 75 + Phase 4 `E4_A` 212 = **287문항**, 전수 `INV-1~5` 위반 **0/287**, 스칼라-벡터 불일치 **0/287**)
  - 287문항 6대 추론 원형 분포 (최종 확정): `direct_concept` 108(37.6%), `entity_matching` 82(28.6%), `causal_mech` 43(15.0%), `quant_calc` 23(8.0%), `data_trend` 18(6.3%), `inquiry_design` 13(4.5%).
  - 287문항 추론 홉·복잡도 분포 (최종 확정): `1홉` 105(36.6%), `2홉` 154(53.7%), `3홉` 28(9.8%) · `b_multi_panel` 138(48.1%) · `cross=1` 66(23.0%) · `mask` `0.0`: 130 / `0.5`: 94 / `1.0`: 63.

---

## 2. Phase 4 2단계 검증 결과 (수치 평가 + 80문항 독립 LLM 직접평가)

### 2.1 1차 검증: 7대 목적함수 정량 수치 평가 (`phase4_numeric_eval.py` → `phase4_numeric_eval_report.md`)
- **종합 가중 점수 (Composite): `0.9080 / 1.0000`**
  - `O1_Inv_Structural`: **0.9481** (Raw `INV-1~5` 212/212 = 100%, 무보정 통과 190/212 = 89.6%; 보정 22건 전부 `AUTO_MULTI_PANEL`)
  - `O2_CodeHint_Alignment`: **0.9468** (고정밀 힌트 평균 F1=0.910, Gold75 대비 5개 힌트 캘리브레이션 격차 평균 0.016)
  - `O3_Dist_Consistency`: **0.9701** (`mocks2022` JSD 유사도 0.985, `kice2028` 0.926)
  - `O4_V2_Migration_Fidelity`: **0.9006** (`v2` 공유 시각 6축 평균 $\kappa=0.938$, `hops` $\kappa=0.734$, `v2 concept` 정합 분해율 99.3%)
  - `O5_Cluster_Quality`: **0.8164** (287문항 `E_G1_12` K=10: `Sil_cos=0.590`, `Pur_C6=0.976`, `R²=0.844`, `Bal=0.859`)
  - `O6_Orthogonality_A`: **0.7911** (`NMI(Block A, CA') = 0.209`)
  - `O7_Batch_Stability`: **0.9440** (9개 배치 동질성 $\chi^2$ 검정 5/5 통과; 단 `cross`가 $p=0.0600$으로 경계선 → 원인 파악 결과 `batch_04` 45.8% 고비율 vs `batch_05` 8.3% 저비율)

### 2.2 이상치 확장 계층화 (`phase4_tier_anomalies.py` → `phase4_tiered_anomalies.md`)
212문항을 비중복 3개 이상치 Tier(100건, 47.2%) + 청정군(112건, 52.8%)으로 구획:
- **Tier 1 (Critical, 17건):** 핵심 표상(`b_table/graph/exp_setup`) `v2↔v3` 충돌, `quant_calc`/`inquiry_control` 탈락, `concept→quant_calc` 급상승, KICE 고가치 변화군
- **Tier 2 (Systematic, 41건):** `v2 data_trend` 이동군(26), 보조 시각(`photo/model/process`) `v2↔v3` 불일치(14), 극단 `cross` 배치(`batch_04`·`05`) 경계(6)
- **Tier 3 (Borderline, 42건):** `hops` 1단계 이동(17), `AUTO_MULTI_PANEL` 보정(14), `mask`↔`v2 unk` 괴리(7), 단일 힌트 미스(6)

### 2.3 2차 검증: 80문항 독립 LLM 직접평가 (`phase4_llm_eval/llm_eval_80_report.md`)
- **표본 구성:** Tier 1 전수 17 + Tier 2 전수 41 + Tier 3 층화 14 + Clean 음성 대조군 8 = **총 80문항** (4개 병렬 독립 감사 배치)
- **전체 판정:** **OK 65건 (81.2%) · MINOR 12건 (15.0%) · ERROR 3건 (3.8%)**
  - **Tier 1 (17):** OK 13 / MINOR 3 / **ERROR 1**
  - **Tier 2 (41):** OK 34 / MINOR 5 / **ERROR 2**
  - **Tier 3 (14):** OK 10 / MINOR 4 / **ERROR 0**
  - **Clean 대조군 (8):** **OK 8 / 8 (100.0%)**
- **핵심 검증 결론:**
  1. `v2 data_trend` 26건 이동은 `data_trend` 과소 태깅 ERROR **0건**으로 정상 교정 판명. `hops`·`b_photo_illust` ERROR도 **0건**.
  2. **중요 코드 버그 발견 (`phase35_code_hints_v3.py` `AUTO_MULTI_PANEL`):** MINOR 12건 중 **10건**은 LLM 태깅 오류가 아니라 `repair_prediction_v3`의 `if len(core_b) >= 2 and "b_multi_panel" not in clean_b:` 강제 삽입 로직이 단일 표 셀 내부 소형 그림/단일 복합 그림에도 `b_multi_panel`을 오삽입한 것이 원인으로 확인됨.

### 2.4 최종 패치 반영 및 25문항 후속 타깃 재검수 완료 (`phase4_llm_eval/reaudit_25_report.md`)
- **코드 버그 수정 (`phase35_code_hints_v3.py`):** `repair_prediction_v3`의 `AUTO_MULTI_PANEL` 강제 삽입 로직 제거 → 해당 22건 전원 `E4_A` 원본 `b_multi_panel` 판정 복원(미감사 잔여 11건 역검수 100% 통과).
- **80문항 LLM 직접평가 패치 5건 반영 (`phase4_merge_and_audit.py`):**
  1. `mock-2026-10-g1-24`: `b_graph` 제거, `cross: 1 → 0`
  2. `mock-2025-10-g1-23`: `pat: c_pat_quant_calc → c_pat_causal_mech`
  3. `mock-2026-09-g1-08`: `pat: c_pat_causal_mech → c_pat_entity_matching`
  4. `mock-2026-06-g2-01`: `mask: 0.0 → 0.5`
  5. `mock-2026-10-g2-18`: `mask: 0.0 → 0.5`
- **교훈 기반 후속 타깃 재검수 (25문항: OK 22 / ERROR 2 / MINOR 1) 및 추가 3건 패치 반영:**
  6. `mock-2026-10-g1-15` (`pilot_75_v3_master.json`): `mask: 0.0 → 0.5` (전체 287문항 중 유일했던 `INV-5` 위반 해소)
  7. `mock-2026-06-g1-15` (`phase4_merge_and_audit.py`): `pat: c_pat_quant_calc → c_pat_causal_mech`
  8. `mock-2026-10-g2-16` (`phase4_merge_and_audit.py`): `mask: 0.0 → 0.5`
- **패치 후 7대 목적함수 재평가 (`phase4_numeric_eval.py`):**
  - **Composite: `0.9080 → 0.9165`** (`O1_Inv_Structural` `0.9481 → 0.9835`, `O4_V2_Migration_Fidelity` `0.9006 → 0.9023`, `O5_Cluster_Quality` `0.8164 → 0.8165`, `O7_Batch_Stability` `0.9440 → 0.9731`, `cross` $\chi^2$ $p=0.0600 \to 0.1328$ 완전 해소).

---

## 3. 다음 독립 세션 실행 계획

### [1순위] Phase 5: `v3_839d` 열 축(`CA'`) 클러스터 확정 *(벡터 DB·JSON 생성 완료)*
- **완료 (2026-12-12):** `01_datasets/vectors/v2/` Read-Only 보호 하에 `01_datasets/vectors/v3/`(`build_fair_vectors_and_db_v3.py`, `fair_vectors_v3_287.json`, `unified_v3_287.db`, `README.md`) 생성 완료 — `v3_839d` (`Block A' 820D` + `Block B' 8D` + `Block C' 11D`), `FK=0`, `Block A diff=0`, 유니크 287/287.
- **다음 실행:** `unified_v3_287.db` / `fair_vectors_v3_287.json` 기반으로 핵심 추론·홉(`w_pat`, `w_hops`) 가중치를 강화하고 보조 복잡도 3차원(`b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking`) 가중치를 `0.0~0.3`으로 억제하는 서브가중치 MOO(`E_G1_12` 계열, `phase3_moo_validation_report.md` 참조)를 287문항 전체에 최적화해 최종 열 축(`CA'`) 및 `Block A(22행) × CA'(열)` 교차 매트릭스를 확정한다.

### [2순위] `Block A × CA'` Stage A CLI 프로토타입 & 1건 HITL 파일럿
- 확정 `Block A`(22행) × `CA'`(열) 2축 매트릭스 기반 Stage A CLI(`machine_context.json` + `human_brief.md`)를 구현한다.
- 대표 군집 1건으로 `HITL #1 → Stage B1 → HITL #2 → Stage B2 → Human Gate`를 5~8회 호출 이내로 완주 검증한다.

---

## 4. Phase 4 주요 산출물 인벤토리 (`C:\Data\block_bc_audit\`)

| 파일 경로 | 설명 |
|---|---|
| `master_287_v3_19d.json` | 287문항 통합 `v3_19d` 최종 확정 마스터 (Gold 75 + Phase 4 212, 패치 8건 + `AUTO_MULTI_PANEL` 해제 반영, `INV-1~5` 0위반) |
| `phase4_prepare.py` · `phase4_batches/` | 212문항 9개 균등 배치 패킷(`batch_01~09.txt`) 및 메타/매니페스트 |
| `phase4_runs/batch_01~09_raw.json` | `E4_A` 9개 병렬 배치 원시 태깅 결과 |
| `phase4_merge_and_audit.py` · `phase4_audit_report.md` · `phase4_hitl_flags.json` | 후처리·승인 패치·병합 스크립트 및 최종 무결성 감사 리포트 |
| `phase4_numeric_eval.py` · `phase4_numeric_eval_report.md`/`.json` | 7대 목적함수(`O1~O7`) 정량 수치 평가 스크립트 및 최종 결과 (`0.9165`) |
| `phase4_tier_anomalies.py` · `phase4_tiered_anomalies.md`/`.json` | 212문항 중 100건 이상치 Tier 1/2/3 계층화 분류 결과 |
| `phase4_prepare_llm_eval.py` · `phase4_llm_eval_summarize.py` | 80문항 독립 LLM 감사 패킷 생성 및 집계 스크립트 |
| `phase4_llm_eval/eval_batch_01~04_verdict.json` · `llm_eval_80_report.md`/`.json` | 80문항 독립 LLM 직접평가 원시 판정 및 종합 리포트 |
| `phase4_llm_eval/reaudit_25_packets.txt` · `reaudit_25_report.md` | 교훈 기반 25문항 후속 타깃 재검수 패킷 및 결과 리포트 |

## 5. 운영 원칙
- `01_datasets/`, `02_curriculum/` 원천 자산은 Read-Only로 유지하고 신규 산출물은 별도 경로에 저장한다.
- 모든 파이프라인 설계는 [`SPEC.md`](file:///C:/Data/SPEC.md) V2 기준선과 `04_docs_refs/guides/git_tracking_policy.md`를 따른다.
