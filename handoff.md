# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-14 00:20 (**`Rank4 Studio`(`rank4_studio/`) 구축 · Doubt-Driven Development 교차 검증(A~G 전 항목 수정) · Windows `SO_REUSEADDR` 구버전 서버 포트 점유 버그 수정 및 라이브 `8765` Chromium CDP 전체 GUI 스모크 통과 · `pytest` 32/32 PASS · `C:\Data` 루트 정리 및 레거시 `Archive/` 이관 완료**)

---

## 0. 최신 상태 및 즉시 착수 가이드 (2026-12-14 00:20)

### 0.0 현재 활성 시스템 (`C:\Data\rank4_studio\`)
1. **구현 및 교차 검증 완료 (`pytest tests rank4_studio/tests -q` 32/32 PASS + 라이브 `127.0.0.1:8765` Chromium CDP GUI 스모크 통과):**
   - **블라인드 격리·무결성:** `sanitize_blind_canonical` 5키 화이트리스트(`stem`, `stimulus`, `figure_specs`, `bogi`, `choices`) 고정(`extra_fields` 블라인드 노출 차단), `answer_key` `①~⑤` 정규화, 단일 `active_session` 단순화, `submit_session` 사전 전수 검증 후 트랜잭션 기록, `skip_session` 신고 보존 및 기출 불량 시 AI 세트 큐 뒤로 회전.
   - **Bradley-Terry & 샘플러:** 대칭 사전분포(`2 * prior / (s + 1)`, `prior=0.5`) + 연결 컴포넌트별 독립 풀이 + 1회성 AI 문항 제외(`include_ai=False`), 크로스-단원 Donor 버킷 우선순위(개인 상위 BT ≥ 1000 → 미평가 KICE → 미평가 G2/G1 → 개인 하위 BT), 명시적 교과 차원(`disc_*`) 매핑.
   - **에이전트 브리지 & 플레이북:** `enqueue` `blind_solve` 통과 게이트(3항목 진단 불일치는 기록 전용), `dump-reviews` → `apply-playbook` 오프셋 기반 커서 전진(중간 신규 리뷰 유실 차단), PID+UUID 고유 임시파일 원자적 저장.
   - **UI & 런처·서버 안정화 (`c97baf2`):** `default_mode` 초기 반영, `<보기>` 마크다운 표 렌더링, 선지 번호 정규식·표 구분선 수정, 카드 스크롤 보존, `S` 확인창·한글 IME(`isComposing`) 가드, `card.image_url` 누락 시 침묵 실패 차단(`⚠️ 이미지 없음` 비활성 + 토스트 안내) 및 `#btnToggleAllImages` 상태 문구 토글. `_StudioHTTPServer`에서 Windows `allow_reuse_address = False`로 구버전 서버 이중 바인딩 차단, `start_rank4_studio.bat` 실행 시 기존 `rank4_studio\server.py` 자동 종료 후 `/api/settings` 준비 폴링으로 Chrome 실행. `test_gui_smoke_cdp.py`에 개별/전체 이미지 ON·OFF 및 확대 모달 PNG 검증 보강.
2. **워크스페이스 정리 완료 (`2026-12-13`):**
   - **삭제:** 빈 캐시 껍데기 `stage_a/`, 임시 스크립트 `standards_distill/_tmp_update_tiers.py`, 루트/하위 `__pycache__`·`.pytest_cache`.
   - **Archive 이관:** `tests/test_algo_v4.py` → `Archive/old_v4_heavy/`, `stage_b/pool_ingest.py`·`tasks/` → `Archive/old_v32/`, `standards_distill/` 중간 배치·샘플 → `Archive/standards_distill_history/`, `block_bc_audit/`·`sp_eval/`·`retag_pilot/` 중간 스크립트/배치 → 각 `Archive/*_history/`, `experiments/` 287문항 감사 스크립트·결과 → `Archive/audit_287_tmp_20261213/`.
   - **불변 코어 (Read-Only 유지):**
     - `01_datasets/vectors/v3/unified_v3_287.db` · `fair_vectors_v3_287.json` (287/287 PNG 멀티모달 감사 및 6건 패치 완료본, 원본 백업 `Archive/unified_v3_287_backup_20261213.db`)
     - `01_datasets/kice2028_37/processed/` · `01_datasets/mocks2022_250/processed/`
     - `standards_distill/standards_tiered_31_llm_refined.json` (31개 성취기준 Coverage-Tiered LLM 강정제 스펙, `74.42%↓`, 원본 백업 `Archive/standards_enriched_backup_20261212.json`)
     - `stage_b/canonical_item.py` (단일 무손실 문항 직렬화 모듈, `tests/test_canonical_item.py` 통과)
   - **주의(DB 함정):** `01_datasets/vectors/v3/unified_v3_287.db`의 `questions.standard_ids_json`은 리태깅 이전 원시값이므로 **절대 조회 금지**(`fair_vectors.primary_standard`만 사용).
3. **다음 실행 TODO:**
   - `C:\Data\rank4_studio\start_rank4_studio.bat` 실행 → 초기 20~30세션 `past4` 블라인드 워밍업 평가로 개인 Bradley-Terry 서열 및 `raw_reviews.jsonl` 누적.
   - 누적 후 앱 상단 복사 버튼 → `agent_bridge.py dump-reviews` → 단일 Diff 승인(`apply-playbook`)으로 `taste_playbook.md` `v1` 구축, `prepare-batch` → AI 문항 생성·Blind-Solve → `enqueue` → `mixed31` 실전 평가 루프 가동.

### 0.1 과거 287문항 감사 및 Tiered 성취기준 정제 기록 (요약)
- **287문항 DB ↔ 원본 PNG 멀티모달 전수조사 (`Archive/audit_287_tmp_20261213/data_integrity_audit_287.json`):** `KEEP` 281 · `MAJOR_FIX` 2 (`mock-2025-10-g1-08/09` 공통 주기율표 복원) · `MINOR_PATCH` 4 (`ㄷ→㉢` 3건, 흡수선 `9→10개` 1건), `mocks2022_250` `figure_refs` 276/276 경로 정규화 완료.
- **31개 성취기준 Tiered 정제 (`standards_distill/standards_tiered_31_llm_refined.json`):** `543,729 → 139,062자`(`74.42%↓`), Hard Gate 31/31 & LLM 5축 31/31 PASS. Tier 1(`The Core`) · Tier 2(`Selective Variation`) · Tier 3(`Occasional Variation` 27건 / `Occasional Example Pools` 4건: `10통과1-01-03`, `10통과1-01-04`, `10통과2-03-02`, `10통과2-03-04`).
- **구세대 파이프라인 격리:** Algo V3.1/V3.2 (`SPEC-algo-v31/32`, `stage_a`, `stage_b/verify_draft.py`, `pool_ingest.py`, `tasks/`) → `Archive/old_v32/`, Algo V4 (`algo_v4/`, `test_algo_v4.py`) → `Archive/old_v4_heavy/`.

---

## 1. 현재 확정 기준선 및 Phase 4 완료 현황

### 1.1 행 축 (`Block A`, 확정 완료)
- **성취기준·다중 교과 마스터 (287문항):** `retag_pilot/retagged_287_v23.json`
- **839D 통합 벡터 DB (`v3`):** `01_datasets/vectors/v3/unified_v3_287.db` (`fair_vectors_v3_287.json`)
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
  - `O6_Orthogonality_A`: **0.7911** (`NMI(Block A, SP) = 0.209`)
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

## 3. Phase 5 완료: `SP` 열 축(`K=11`) 확정 · 91문항 LLM 전수조사 · 2축 매트릭스 구축 (`C:\Data\sp_eval\`)

### 3.1 287문항 전체 `SP` 8대 목적함수 병렬 + 4세대 진화 MOO (`run_moo_sp.py`)
- **설계 원칙**: 고정 기준 공간(`v3_19d` `B30:C70`) + 가변 후보 공간 이중 평가로 가중치 축소 치팅 방지, 8대 목적함수(`O1_Sil_canon`, `O2_Sil_cand`, `O3_Pur_C6`, `O4_Coh_B`, `O5_Orth_A`, `O6_Mat_Dens`, `O7_Clean`, `O8_Bal_Fair`), 6개 알고리즘 패밀리(Ward, CosAvg, CosComp, Spherical K-Means, PAM, Spectral) + Family-Balanced Consensus(Phase A 41건) + 4세대 진화 탐색(Phase B 64회 평가, 총 75개 유효 고유 분할, 파레토 전선 57개).
- **확정 챔피언**: **`E_G4_15_sphe_K11`** (`K=11`, `Spherical K-Means + Swap`, TOPSIS `0.7435` #1, Exclusive HV `0.0201` #1)
  - 서브가중치: `w_b=0.235` (`w_c=0.765`), `w_pat=1.393`, `w_hops=0.775`, `w_multi_panel=0.062`, `w_cross=0.023`, `w_mask=0.017`.
  - 열 축 구성 (`SP_01~SP_11`, 6대 추론 원형 순도 **100%**): `SP_01` 인과·메커니즘(2~3홉), `SP_02` 직접개념·지문/대화(1홉), `SP_03` 개체매칭·표/복합(2홉), `SP_04` 개체매칭·공간모형(2홉), `SP_05` 직접개념·공간모형(1홉), `SP_06` 직접개념·사진/표(1홉), `SP_07` 정량계산(2~3홉), `SP_08` 자료경향·그래프(2~3홉), `SP_09` 직접개념·과정도식(1홉), `SP_10` 탐구설계·실험/표(2~3홉), `SP_11` 고난도 복합 개체 퍼즐(3홉).

### 3.2 이상치 Tier 1/2/3 분류 및 91문항 독립 LLM 전수조사 (`audit_sp_anomalies.py` · `llm_audit_91/`)
- **이상치 계층화**: Tier 1(Critical) 20건 · Tier 2(Boundary/Conflict) 29건 · Tier 3(Mild/Minority) 42건 · Clean 196건(68.3%).
- **91문항 4-배치 병렬 LLM 전수조사 결과 (`sp_llm_audit_91_report.md`)**:
  - **OK 65건(71.4%) · MINOR_BOUNDARY 19건(20.9%) · `REASSIGN_SP` 0건(0.0%) · `TAG_ERROR` 7건(7.7%)** (Tier 1: 5건, Tier 2: 2건, Tier 3: **0건**).
- **7건 패치 반영 및 전체 산출물 재생성 (`apply_phase5_7patches.py`)**:
  - `kice-2028-draft-02` (`pat→entity_matching`, `SP_05→SP_04`), `mock-2026-03-g2-20` (`hops 2→1`), `mock-2026-10-g2-08` (`hops 2→1, cross 1→0`), `mock-2025-09-g1-02` (`b_model_spatial` 제거, `SP_05→SP_02`), `mock-2026-10-g2-07` (`pat→direct_concept, hops 2→1`, `SP_03→SP_02`), `mock-2026-06-g1-22` & `mock-2026-09-g1-21` (`pat→entity_matching`, `SP_01→SP_11`).
  - **최종 지표**: `O1_Sil_canon=0.4362`(+0.031), `O2_Sil_cand=0.6361`(+0.018), `O3_Pur_C6=1.000`, `O4_Coh_B=0.5602`, `O7_Clean=0.9826`, `O8_Bal_Fair=0.8812`, `INV-1~5` 위반 **0/287**, 중심 재투영 일치율 **287/287 (100.00%)**.
  - **2축 교차 매트릭스 (`Block A 22행 × SP 11열 = 242셀`)**: 활성 104셀(밀집 ≥3: 39셀, 201/287=70.0% 커버 · 희소 1~2: 65셀 · 공백: 138셀), `NMI=0.3758`(직교성 `0.6242`).
  - **다중 연결(Soft) 검토 결론**: `SP`는 추론 원형 100% Hard 유지, 별도 진화 MOO는 가성비 낮아 스킵하고 Stage A CLI 조회 시 규칙 기반 `[복합 표상 참고]`(동일 행·동일 추론 원형·핵심 `b_tags` 겹침)로 경량 보강하기로 확정.

---

## 4. 핵심 참조 파일 (활성 `Rank4 Studio` + Read-Only 기준선)

1. **활성 애플리케이션 (`rank4_studio/`)**
   - `rank4_studio/SPEC.md` · `rank4_studio/tasks/plan.md` · `rank4_studio/tasks/todo.md`
   - `rank4_studio/core_store.py` · `sampler.py` · `ranking.py` · `schema_gate.py` · `agent_bridge.py` · `server.py` · `web/index.html` · `start_rank4_studio.bat`
2. **공유 직렬화 및 벡터 유틸리티**
   - `stage_b/canonical_item.py` (`tests/test_canonical_item.py`)
   - `vector_toolkit/abc_query.py` · `vector_toolkit/vector_recipes.json` · `vector_toolkit/vector_guide.md`
3. **기반 레퍼런스 (Read-Only, 필요 시 발췌 조회)**
   - `01_datasets/vectors/v3/unified_v3_287.db` · `fair_vectors_v3_287.json`
   - `standards_distill/standards_tiered_31_llm_refined.json` · `standards_tiered_31_llm_refined_review.md`
   - `block_bc_audit/phase3_schema_v3.md` · `block_bc_audit/master_287_v3_19d.json`
   - `sp_eval/dci_x_sp_matrix.md` · `sp_eval/sp_final_clusters.json` · `sp_eval/sp_centroids.json`
   - `02_curriculum/standards/standards_enriched.json`

*(구세대 Stage A/B 패키저·검증기 및 MOO 실행 스크립트는 `Archive/old_v32/` · `Archive/old_v4_heavy/` · `Archive/sp_eval_history/` · `Archive/block_bc_audit_history/`에 격리 보관되어 있습니다.)*

---

## 5. Phase 4~5 주요 산출물 인벤토리 (`block_bc_audit/` · `sp_eval/`)

| 파일 경로 | 설명 |
|---|---|
| `sp_eval/sp_final_clusters.json` | 확정 `SP` `K=11`(`E_G4_15_sphe_K11` + 7건 패치) 287문항 배정·메타·`secondary_hint` |
| `sp_eval/sp_centroids.json` | L2 정규화 `11×19` 중심 벡터 및 `projection_spec` (재투영 일치율 287/287) |
| `sp_eval/dci_x_sp_matrix.json` · `.md` | `Block A(22행) × SP(11열)` 242셀 교차 매트릭스 (셀별 Medoid·KICE 앵커·희소 셀·Secondary 연결) |
| `sp_eval/run_moo_sp.py` · `moo_sp_report.json` | 8대 목적함수 병렬+진화 MOO 스크립트 및 파레토 리포트 |
| `sp_eval/audit_sp_anomalies.py` · `sp_tiered_anomalies.md` | `SP` 이상치 Tier 1/2/3 분류 스크립트 및 리포트 |
| `sp_eval/llm_audit_91/sp_llm_audit_91_report.md` · `.json` | 91문항 독립 LLM 전수조사 종합 리포트 (`OK 65 / BOUNDARY 19 / REASSIGN 0 / TAG_ERROR 7`) |
| `sp_eval/apply_phase5_7patches.py` · `finalize_sp.py` | 7건 태그 패치·DB 재빌드·산출물 동결 자동화 스크립트 |
| `01_datasets/vectors/v3/fair_vectors_v3_287.json` · `unified_v3_287.db` | 7건 패치 반영 최종 `v3_839d` 벡터 JSON 및 SQLite DB (`FK=0`, 유니크 287/287) |
| `block_bc_audit/master_287_v3_19d.json` | 287문항 통합 `v3_19d` 최종 마스터 (Phase 4 패치 8건 + Phase 5 패치 7건, `INV-1~5` 0위반) |

## 6. 운영 원칙
- `01_datasets/`, `02_curriculum/` 원천 자산은 Read-Only로 유지하고 신규 산출물은 별도 경로에 저장한다.
- 모든 파이프라인 설계는 [`SPEC.md`](file:///C:/Data/SPEC.md) V3 기준선과 `04_docs_refs/guides/git_tracking_policy.md`를 따른다.
