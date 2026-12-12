# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-13 02:56 (**287문항 DB ↔ 원본 PNG 멀티모달 전수조사 및 패치 완료(`KEEP` 281 · `MAJOR_FIX` 2 · `MINOR_PATCH` 4 · `mocks2022_250` `figure_refs` 276건 경로 정규화 · `Dangling Symbol` 0건 · `pytest tests -q` 19/19 PASS · 최종 감사본 `experiments/data_integrity_audit_287.json`) · 무손실 단일 문항 모듈 `stage_b/canonical_item.py`(`extraction_notes` 메타 제외 추가) · MOO V2 개혁안([`experiments/MOO_V2_REFORM_IDEA.md`](file:///c:/Data/experiments/MOO_V2_REFORM_IDEA.md)) 착수 준비 완료**)

---

## 0. 다음 독립 세션 / Gemini Web 즉시 착수 가이드 (2026-12-13 최신 상태)

### 0.0 이번 세션 완료 내역 & 다음 독립 세션 우선 착수 TODO
1. **완료된 코드/데이터 수정 (`pytest tests -q` 19/19 PASS, `--dry-run` 검증 완료):**
   - **단일 무손실 문항 직렬화 모듈 신설 (`stage_b/canonical_item.py`)**: 쓸모없는 DB/파일 메타(`META_DROP_KEYS`)는 항상 제외하고, `include_answer=False` 및 `exclude_fields=(...)`로 용도별 마스킹하되 **의미 있는 모든 문항 본문(`stem`, `stimuli`/`stimulus_blocks`의 `text`·표 `rows`·대화 `lines`, `figure_description`/`figure_specs`, `bogi`, `choices`, 미등록 키 `extra_fields`)을 100% 무손실 보존**.
   - **참조처 일괄 연결 & 누락 버그 6건 수정**:
     - `experiments/moo_eval.py`: `normalize_item_for_blind_judge`를 `to_blind_dict`로 교체(`kice-2028-draft-06` 표 2개 증발 해결, `stim_blocks: 1 → 3`).
     - `experiments/moo_runner.py`: `_compact_donor_card`/`_extract_donors_snippet`을 `to_donor_dict`로 교체(도너 `stimuli` 100% 복구 + `[:240]`/`[:1050]`/`[:2400]` JSON 중간 절단 제거), 기본 `critic_provider="gemini_web"`로 전환해 내부 `BareLM(hydrogen-low)` `algo_critic` 오판 경로 제거.
     - `experiments/web_eval_bridge.py`: `audit_guards_5.md`의 `[:2000]` 절단 제거 → 무절단 주입 복구.
     - `stage_b/verify_draft.py`: `_flatten_question_json`을 `to_plain_text`로 교체(dict 키 오염 제거).
     - `stage_a/stage_a_packager.py`: `render_b2_core_propositions`에 누락됐던 Tier 2 `visual_tasks`, Tier 3 `propositions`/`visual_tasks` 복구.
     - `tests/test_canonical_item.py`: 287문항 전수 무손실 테스트 + `kice-2028-draft-06` 기호 보존 + catch-all 테스트 4건 추가.
   - **Tier 1~3 용어·모드·설명 전수 동기화**: `standards_tiered_31_llm_refined.json`, `_review.md`, `compile_tiered.py`, `prompts/semantic_distill_v1.md`, `stage_a_packager.py`, `stage_a/runs/*/context_slices/*.md`(18개), `handoff.md` 전체를 `The Core` / `Selective Variation` / `Occasional Variation(occasional_variation)` / `Occasional Example Pools(occasional_example_pool)`로 통일.
   - **287문항 DB ↔ 원본 PNG 멀티모달 전수조사 및 정화 완료 (`experiments/data_integrity_audit_287.json`, 원본 백업 `Archive/unified_v3_287_backup_20261213.db`):**
     - 1단계 코드 정밀 진단(`experiments/audit_287_stage1.py`) + 2단계 원본 PNG 287/287 전수 대조(`experiments/run_audit_287_vision.py`, `gemini-4-hydrogen-low` 29청크, 160.7s, 실패 0) + 3단계 패턴 역추적(자모 오인식 전수 스캔 · 24개 원본 PDF `[N~M]` 세트 문항 전수 스캔) 완료.
     - **최종 판정 (`KEEP` 281 · `MAJOR_FIX` 2 · `MINOR_PATCH` 4)**:
       - `MAJOR_FIX` 2건 패치: `mock-2025-10-g1-08`, `mock-2025-10-g1-09` — 24개 PDF 중 유일한 `[8~9]` 공통 주기율표(`A=H, B=He, C=B, D=Si, E=P`) `stimuli[0]` 및 `raw_text` 복원.
       - `MINOR_PATCH` 4건 패치: `mock-2026-03-g2-04` (`ㄷ`→`㉢` 2곳), `mock-2026-09-g1-13` (`ㄷ을`→`㉢을`), `mock-2026-09-g2-13` (`중 ㄷ은`→`중 ㉢은`), `mock-2026-06-g1-07` (스펙트럼 흡수선 `9개`→`10개`).
       - 메타·코드 정리: `stage_b/canonical_item.py` `META_DROP_KEYS`에 `"extraction_notes"` 추가, `mocks2022_250` `figure_refs` 276건 경로 정규화(`figures/<파일명>`).
     - **패치 후 1단계 재검증**: `question_image` 287/287 `EXACT_OK`, `mocks2022_250` `figure_refs` 276/276 `EXACT_OK` (경로 불일치 0건), `DANGLING_SYMBOL_IN_QUERY` **0건**, `pytest tests -q` **19/19 PASS**.
2. **다음 독립 세션 즉시 착수 TODO (우선순위 순):**
   - **TODO 1 — MOO V2 Reform (`SPEC-algo-v33`) 구현 및 Gen 2 1회 실행**:
     - 상세 확정 방향은 [`experiments/MOO_V2_REFORM_IDEA.md`](file:///c:/Data/experiments/MOO_V2_REFORM_IDEA.md) 참조 (`moo_results_v2.jsonl` 분리, 2부류 목적함수 $J_{\text{semantic}}$ + $J_{\text{efficiency}}$, 하이브리드 2단계 Eval, `SP_11` `agy Neon low` + 1-Shot 원칙, `KICE/G2/G1` 가중합 도너 샘플러, 시드 과적합 방어 2안 중 택1).

### 0.1 현재 아키텍처 및 검증 완료 상태
1. **Old vs New 데이터 정합성 전수 감사 완료:**
   - 활성 코드(`stage_a/`, `stage_b/`, `vector_toolkit/`) 내 `Archive/` · `v2` 벡터 · `trends_legacy` · `ca_prime` 참조 **0건**, 287문항 5대 마스터 교차 정합성 **0 불일치**.
   - **주의(DB 함정):** `01_datasets/vectors/v3/unified_v3_287.db`의 `questions.standard_ids_json`은 리태깅 이전 원시값이므로 **절대 조회 금지**(`fair_vectors.primary_standard` / `tk.items`만 사용).
2. **Algo V3.2 승격 & 실전 프롬프트 세트 구축 완료:**
   - [`SPEC-algo-v32.md`](file:///c:/Data/SPEC-algo-v32.md) (baseline: `SPEC-algo-v31.md`), 실전 프롬프트 `stage_b/prompts/` (`trap_first_author.md`, `blind_solve_critic.md`, `revise_b2.md`, `orchestration_v32.md`) 생성 완료.
   - 3-Ways 출제 모드(`refine` 기존 셀 변형 / `cross` 빈 셀 공략 / `bridge` 2차 성취기준 융합) 모두 Stage A 패키징 및 MOO 검증 완료.
3. **MOO 하이브리드 러너 (`BareLM Author + Gemini Web Subagent Orchestrator`) 고도화 완료:**
   - **핵심 파일:**
     - [`experiments/moo_runner.py`](file:///c:/Data/experiments/moo_runner.py): Author + Algorithm Critic만 `barelm`(`gemini-4-hydrogen-low`, `concurrency=3`, `timeout=180s`, `retries=2`)으로 실행해 `f6`/`f7` 토큰·호출·핸드오프 정밀 계측 유지. `SP_08` 계약 문구 단원 범용화 완료.
     - [`experiments/web_eval_bridge.py`](file:///c:/Data/experiments/web_eval_bridge.py): 단일 세션 오케스트레이터 지시서 **`GEMINI_WEB_ORCHESTRATOR.md`** 자동 생성 (모든 Gemini Web 평가 모델 표기 = **`neon medium`**). 부모 세션이 배치 원문을 읽지 않고 배치별 독립 Subagent(`Blind-Solve Auditor Batch N`, `Pairwise KICE Judge Batch N`)를 병렬 실행해 교차 오염을 0으로 차단. (기존 2-채팅 `GEMINI_WEB_BLIND_SOLVE.md` / `GEMINI_WEB_JUDGE.md`는 수동 폴백 유지.)
     - [`experiments/moo_configs.json`](file:///c:/Data/experiments/moo_configs.json): `barelm_defaults` + `web_eval_defaults` (`provider: gemini_web`, `model: neon medium`) + Gen 0 (`C00`~`C11`, 12개) + Gen 1 (`C12`~`C15`, 4개).
     - [`experiments/moo_eval.py`](file:///c:/Data/experiments/moo_eval.py) · [`tests/test_moo_eval.py`](file:///c:/Data/tests/test_moo_eval.py) · [`tests/test_moo_runner_validators.py`](file:///c:/Data/tests/test_moo_runner_validators.py) (`pytest` **9/9 PASS**).
   - **Goodhart's Law 방어 게이트 적용 완료 (`moo_eval.py`):**
     - `BLIND_SOLVE_AMBIGUITY`: `ambiguity_flag_count > 0` 즉시 탈락.
     - `JUDGE_QUALITY_FLOOR`: `f5 < 0.35` 즉시 탈락 (효율만으로 저품질 설정이 Rank 1에 남는 왜곡 차단).
     - `topic_keyword_hit_count`: `standards_enriched.json` 리스트 구조 파싱 버그 수정으로 주제 이탈 시 `f3 = 0.0` 정상 작동.
   - **벤치마크 4셀 사전 패키징 완료:**
     - 탐색용 2셀 (`screening`): `stage_a/runs/DCI_13_SP_04_refine/`, `stage_a/runs/DCI_13_SP_08_cross/`
     - 홀드아웃 2셀 (`holdout`): `stage_a/runs/DCI_17_SP_11_refine/` (`hops=3`), `stage_a/runs/DCI_18_SP_07_bridge/` (`hops=2`)
4. **현재 누적 결과 현황 ([`experiments/moo_results.jsonl`](file:///c:/Data/experiments/moo_results.jsonl), 총 40건 — 동일 Goodhart 기준선 소급 재채점 완료):**
   - Gen 0 (`C00`~`C11`, 24건, `claude-sonnet-5-5-low`) + Gen 1 (`C12`~`C15`, 8건, `neon medium`) + Gen 2 Holdout (`C04, C05, C12, C13` × `holdout`, 8건, `neon medium`).
   - **`C13` (`trap_first_reverse + explicit_boundary + tier_boost_3 + blind_solve`) 압도적 1위**: 4셀 중 3셀 통과(**75%**, 차순위 `C12`는 25%), `f1=0.979`, `f2=1.000`, `f3=0.731`, `f4=1.000`, `f5=0.664` (`SP_04`: 0.875, `SP_08`: 0.750, `SP_07 bridge`: **1.000**), `f6=0.516`, `f7=0.863`, `UtopiaDist=0.662`. 4대 축 주효과 모두 `C13` 조합이 1위.
   - **유일한 미해결 병목**: **`DCI_17_SP_11_refine`(고난도 3홉 복합 퍼즐)**은 `C04, C05, C12, C13` 4개 설정 전원 `f5=0.031~0.125`로 `JUDGE_QUALITY_FLOOR` 탈락. (원인: 3단계 제약 전파 퍼즐 대신 1~2홉 단순 대조 문항으로 타협.)
5. **Coverage-Tiered 31개 성취기준 스펙 정제 및 파이프라인 무절단 연결 완료 (`standards_distill/`):**
   - **원본 백업(Read-Only 유지):** `Archive/standards_enriched_backup_20261212.json` (원본 `02_curriculum/standards/standards_enriched.json` SHA-256 100% 일치).
   - **최종 정제 산출물:** [`standards_distill/standards_tiered_31_llm_refined.json`](file:///c:/Data/standards_distill/standards_tiered_31_llm_refined.json) (`543,729 → 139,062자`, **`74.42%↓`**, 단원당 평균 `4,485.9자`, Hard Gate `31/31 PASS`, LLM 5축 평가 `31/31 PASS`) 및 육안 검수본 [`standards_tiered_31_llm_refined_review.md`](file:///c:/Data/standards_distill/standards_tiered_31_llm_refined_review.md) (`3,582줄`).
   - **Tier 1~3 통일 멘트 & 안 1 확정 (`compile_tiered.py` + `prompts/semantic_distill_v1.md`):**
     - `Tier 1 — The Core (4~5종)`: `The Core (필수 핵심) — 4~5종 교과서 공통 핵심으로, 본문과 문항의 중심 뼈대로 반드시 사용한다.`
     - `Tier 2 — Selective Variation (3종)`: `Selective Variation (선택 변주) — 3종 교과서 채택 항목으로, 변별력 강화나 보조 변주가 필요할 때 선택적으로 활용한다.`
     - `Tier 3 — Occasional Example Pools (mode="occasional_example_pool", 4건)`: `10통과1-01-03`, `10통과1-01-04`, `10통과2-03-02`, `10통과2-03-04` (`len(t1) < 5 or (len(t1) <= 12 and len(t3) >= 2.0 * len(t1))`) — `Occasional Example Pools (가끔의 예시 풀) — 교과서마다 다른 예시를 쓰는 단원이므로, 가끔의 변주나 원리 설명 예시로 1~2개만 골라 활용한다(전체 암기·단독 출제 금지).`
     - `Tier 3 — Occasional Variation (mode="occasional_variation", 27건)`: `Occasional Variation (가끔의 변주) — 1~2종 교과서에 나온 항목으로, 가끔의 변주로 사용할 수 있지만 단독 출제하거나 핵심 개념처럼 다루지 않는다.`
   - **파이프라인 연결 & 테스트 통과 (`pytest` 15/15 PASS):**
     - `stage_a/stage_a_packager.py`: 기본 소스를 `standards_tiered_31_llm_refined.json`으로 전환(`--standards-source tiered|enriched` 지원), Tier 1~3 슬라이스 및 `avoid` 회피 용어·`target_curriculum_keywords` 주입.
     - `stage_b/verify_draft.py` · `experiments/moo_eval.py`: Tiered JSON `keywords` 우선 파싱 및 `--generator-safe` 리포트 `matched_keywords` 금지어 누출 차단.
     - `experiments/moo_runner.py` · `experiments/web_eval_bridge.py`: 기존 `[:800]`/`[:1000]`/`[:2000]` 절단 제거 → **무절단(Full)** 주입.
   - **아키텍처 결정 기록 (2026-12-12):**
     - **Block A(`K=22` + TF-IDF) 동결 유지:** `pool_ingest.py`는 이미 신규 문항에 `block_a_centroids[target_row]`를 사용하며 표면 중복은 `lexical_check`가 분리 처리함. Block A V4 개혁은 `generated_pool` 50~100문항+ 누적 또는 2022 개정 신설 기출 대량 유입 시점에 일괄 진행.
     - **MOO 운영 전략 (2026-12-12 23:15 개혁 확정, [`experiments/MOO_V2_REFORM_IDEA.md`](file:///c:/Data/experiments/MOO_V2_REFORM_IDEA.md)):** Stage A 레거시(`b1`/`b2`/`audit` 3분할 등)를 전면 폐지하고 `standardrefined` + 초반 `forbidden` + `KICE>G2>G1` 확률적 유사 기출 2문제(`KICE/G2 >= 1`, 참고 부위 명시 강제) 단일 번들로 재구축. 1-Champion 전제로 기존 7D(`f1..f7`)·1:1 단일 앵커 맞대결을 폐기하고, **블라인드 다자 리그(`R_league`) + 인간 1:1 Active Arena(8~12회 근사 서열) + 3축 차등 채점 + 4대 가시성 Diff**로 Gen 2+를 운영.

---

### 0.2 Human-Guided MOO 표준 실행 플레이북 (단일 세션 Subagent + 매 세대 전 문항 인간 Eval)

앞으로 모든 추가 MOO 세대(Gen 2+ / Gen 3...)는 아래 **4단계 폐루프**로 운영한다:
1. **Author 실행 + Eval 큐 Export (BareLM — `f6/f7` 정밀 계측)**:
   `python experiments/moo_runner.py ...` → 완료 Trial 자동 스킵, 미완료 건만 BareLM(`gemini-4-hydrogen-low`) 실행 후 `experiments/web_eval_queue/batch_<timestamp>/GEMINI_WEB_ORCHESTRATOR.md` 생성 (`status=AWAITING_WEB_EVAL`).
2. **단일 Gemini Web 세션 실행 (`neon medium` 독립 Subagent 병렬 처리)**:
   `@WindowsPCAgent C:\Data\experiments\web_eval_queue\batch_<timestamp>\GEMINI_WEB_ORCHESTRATOR.md 읽고 실행해`
   - 부모 세션은 배치 원문·`manifest.json`을 읽지 않고, 각 배치 파일을 **독립 Subagent**에 1:1 병렬 위임.
   - 모든 `responses/*.json` 저장 완료 후 부모 세션이 `python experiments/moo_runner.py --import-web-eval "<queue_dir>"`를 실행해 검증·채점·`moo_report.md` 갱신까지 완료.
3. **세대 종료 시 전 문항 인간 평가 (Mandatory Human-in-the-Loop Gate)**:
   - `--import-web-eval` 완료 직후 다음 세대로 바로 넘어가지 않고, **해당 세대에서 생성된 모든 최종 문항(`b2_draft.json`)의 전문(제시문·`figure_specs`·발문·`<보기>`·선지·정답) + 자동 지표(`f1..f7`) + Judge 평을 사용자에게 전부 출력**한다.
   - 사용자가 직접 전 문항을 리뷰하고 정성 평가(출제 가능성, 오답 매력도, 난이도 체감, 결함)를 기록한다.
4. **인간 피드백 기반 다음 세대 변이·교배 설계**:
   - 자동 지표(`f1..f7`)와 사용자 직접 평가 피드백을 결합해 다음 세대 설정(`C16~`, 예: `SP_11` 3홉 제약 전파 퍼즐 전용 변이, 상위 추론 모델 라우팅, 3-Ways 확장)을 `moo_configs.json`에 추가하고 반복한다.

#### 즉시 실행 예시 (다음 세대 확장 시)
```powershell
# 1) 드라이런 확인 (LLM 호출 0회)
python experiments/moo_runner.py --gen 2 --cell-group holdout --dry-run

# 2) Author 실행 + 단일 세션 Subagent 큐 Export
python experiments/moo_runner.py --gen 2 --cell-group holdout

# 3) Gemini Web 단일 채팅에서 실행:
#    @WindowsPCAgent C:\Data\experiments\web_eval_queue\batch_<timestamp>\GEMINI_WEB_ORCHESTRATOR.md 읽고 실행해
# 4) 자동 채점 완료 후, 해당 세대 전 문항(b2_draft.json)을 사용자에게 출력해 Human Eval 수집
```

*(수동 2-채팅 폴백이 필요할 때만 `GEMINI_WEB_BLIND_SOLVE.md` / `GEMINI_WEB_JUDGE.md`를 별도 채팅으로 분리 실행한다.)*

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

## 4. 다음 독립 세션 필독 파일 (파이프라인 Algo: Code + LLM + Prompt)

1. **명세·스키마**
   - `SPEC.md`
   - `block_bc_audit/phase3_schema_v3.md`
2. **파이프라인 실행 코드**
   - `stage_a/stage_a_packager.py`
   - `stage_b/verify_draft.py`
   - `vector_toolkit/abc_query.py`
   - `vector_toolkit/vector_recipes.json`
3. **Stage A → Stage B 입출력 샘플**
   - `stage_a/runs/rendered_inspection/README_STAGE_A_TO_B_OVERVIEW.md`
   - `stage_a/runs/DCI_13_SP_04_refine/` (`human_brief.md`, `generator_context.json`, `auditor_context.json`, `context_slices/*`)
   - `stage_a/runs/DCI_13_SP_08_cross/` (`human_brief.md`, `generator_context.json`, `auditor_context.json`, `context_slices/*`)
4. **기반 레퍼런스 (Read-Only, 필요 시 발췌 조회)**
   - `sp_eval/dci_x_sp_matrix.md`
   - `02_curriculum/standards/standards_enriched.json`

### [완료] `SP` 명칭 통일 · `SPEC.md` V3 개정 · `vector_toolkit/` · Stage A V3 패키저
- `ca_prime_eval/` → `sp_eval/` 및 36개 활성 파일 전면 교체 완료(사전 백업: `Archive/ca_prime_backup_20261212/`).
- `vector_toolkit/` (`vector_recipes.json`, `abc_query.py`, `vector_guide.md`): `self-test` 287/287 `SP` 재투영 일치 100%, 7종 프리셋(`sp_axis` 포함) 통과.
- `stage_a/stage_a_packager.py` V3: `refine`/`cross`/`bridge`/`auto` 4개 케이스 검증 완료(Anti-G1 Anchor Override·가중 밀도·도너 `question_json` 단일화·`target_hops` 자동 상속, 1개 성취기준 기준 `b1=6,209자 / b2=1,133자 / audit=1,455자`).
- `stage_b/verify_draft.py` V3: B1/B2 초안 대상 `INV-1~5`, 목표 `SP` 재투영(`>= 0.85`), 골디락스 밴드(`0.50~0.82`), 텍스트 바이그램 중복 검사 및 텔레메트리 카드 출력 CLI 구현·검증 완료.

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
