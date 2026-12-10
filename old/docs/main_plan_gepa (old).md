# Main Plan: Lean GEPA 사설 통합과학 1·2 문항 생성기

> **확정 의도 문서:** [gepa-lean-batch-intent.md](file:///C:/Data/04_docs_refs/guides/intent/gepa-lean-batch-intent.md)  
> **Z_core/Z_nuisance 가이드:** [z_core_nuisance_guide.md](file:///C:/Data/04_docs_refs/guides/z_core_nuisance_guide.md)  
> **이전 계획 아카이브:** [main plan_s0 (old).md](file:///C:/Data/Archive/main%20plan_s0%20(old).md) · [docs_s0 (old)/](file:///C:/Data/Archive/docs_s0%20(old)) · [promptcot2_plan/](file:///C:/Data/Archive/promptcot2_plan)

---

## 1. 핵심 방향: Black-box Only Lean GEPA + Human-Aligned Eval

- **핵심 전략 (확정):**
  - **Black-box Only (`agy` CLI + `gepa.optimize_anything`):** 논문 7편 검토 결과, 화이트박스 가중치 학습(GRPO/P2O)은 샘플 효율이 최대 35배 밀리고 프론티어→약한 오픈 모델 결합 시 분포 괴리로 역효과(`P2O` Appendix G)가 나며 GCP `$600` 소진이 빠름. 따라서 **가중치 학습 없이 Black-box GEPA**로 가고, GCP `$600`은 추후 대량 배치 생산(Vertex AI API)용으로 보존.
  - **API 키 0원 연결 (`agy -p` 3단 모델 분리 — 방안 A):**
    - 문항 생성(`gen_lm`): `Gemini 4 Hydrogen (Low)`
    - 블라인드 솔버(`solver_lm`) & 루브릭 Judge(`judge_lm`): `Gemini 4 Hydrogen (Medium)`
    - GEPA 반성기(`reflection_lm`): `Gemini 4 Neon (Medium)`
  - **Extensions 오버엔지니어링 컷:** `optimize_anything` + `Topic-Disjoint` 분할/분해 피드백 + `DD-GEPA` 3-컴포넌트 `dict`만 채택. `Merge`(`merge=None`), `P2O`, 커스텀 `MergeProbe` 제외.
  - **Human-in-the-Loop (Hamel/Shankar + Netflix RART):** 자동 Judge만 돌리면 단순 짝짓기 문항을 만점 처리하는 문제가 발생 → 배치 경계에서 인간 실패 근거를 [human_golden_rationales.json](file:///C:/Data/03_gepa/src/human_golden_rationales.json)에 누적해 Judge 최우선 기준으로 주입.

---

## 2. 보존된 데이터 & 문헌 자산

1. **파일럿 37 + 모의고사 250문항 자산:** [v2_2_kice_2028_samples.json](file:///C:/Data/01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json)(37건) + [v2_3_mocks_2022.json](file:///C:/Data/01_datasets/mocks2022_250/processed/json/v2_3_mocks_2022.json)(250건) + [pilot_kice25.json](file:///C:/Data/01_datasets/kice2028_37/processed/db/pilot_kice25.json).
2. **보강된 교육과정 루브릭 ([standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json)):** 22개정 5종 교과서 10권 기반 31/31 성취기준 보강 및 Dual-Channel(`generation_scope` 긍정 전용 / `audit_guards` 검수 전용) 정화 완료 (`pytest` 156/156 passed).
3. **로컬 레퍼런스 문헌 ([04_docs_refs/gepa_ref/papers/](file:///C:/Data/04_docs_refs/gepa_ref/papers), Git 추적 제외):**
   - `core/` — GEPA 원형 논문 (`2507.19457`)
   - `extensions/` — 후속 변형·진단 6편 (`optimize_anything`, `Parallel Proposals`, `DD-GEPA`, `P2O`, `GEPA Merge`, `Topic-Disjoint GEPA`)
   - `eval_and_judge/` — Netflix LLM-as-a-Judge Lifecycle (`2608.18300`, RART), Hamel/Shankar AI Evals FAQ, Anthropic Demystifying Evals for AI Agents
   - `diagram_to_text/` — 그래프·도식 자연어 변환 MLR 10편 (White 7편: `Lundgard 4-Level`, `Chart-to-Text`, `DePlot`, `VisText`, `ChartX`, `SciCap`, `CharXiv` / Grey 3편: `W3C WAI Complex Images`, `DIAGRAM Center Poet STEM`, `DAISY Extended Descriptions`)

---

## 3. 실행 로드맵 & 현황

### Phase 1: GEPA 베이스캠프 구축 & 문서 개편 *(완료)*
- [x] `gepa 0.1.4`, `dspy 3.5.0` 설치 및 공식 저장소·논문·가이드 로컬 확보
- [x] 기존 `S0`/MLR 문서 `Archive/(old)` 이관 및 계획 문서 개편

### Phase 2-R1: Lean 1-Batch 파이프라인 구현 & 1차 배치 생산 *(완료)*
- [x] [03_gepa/](file:///C:/Data/03_gepa) 4모듈(`agy_lm.py`, `data_loader.py`, `evaluator.py`, `run_gepa_batch1.py`) + 단위 테스트 구현
- [x] 3층 깔때기 평가기(L1 결정론적 하드게이트 \$0 → L2 블라인드 솔버 → L3 차원별 이진 Judge + Netflix RART 인간 골든 근거) 가동
- [x] **1차 GEPA 파일럿 결과 (`max_metric_calls=12`, 현금 \$0, 실패 0건):**
  - Topic-Disjoint 미학습 Valset: **Baseline `0.4188` → GEPA `0.8688` (`+0.4500`)**
  - 최종 Batch 1 (6문항) 평균 `0.8958` ([batch1_exam.md](file:///C:/Data/03_gepa/runs/batch1_exam.md)), 문항 6(`10통과1-01-02`) `1.000 PASS` 달성
- [x] 동일 성취기준 기출 52문항 전수 비교 → **4대 진화 축 코드 반영 완료 (`pytest` 11/11 passed):**
  1. **5대 자료 아키타입 도입:** `partial_ox_matrix`, `constraint_puzzle`, `cross_unit_fusion`, `verbalized_visual`, `unified_realworld_spec`
  2. **복잡도별 `[도식 묘사]` 프로토콜:** `Lundgard 4-Level` + `DePlot` + `DIAGRAM Center` 무스포일러 원칙 반영
  3. **장식용 미지수(Dead-Clue) 결정론적 차단:** `material_markdown`의 `㉠~㉣`/`ⓐ~ⓓ`가 발문·`<보기>`에 미사용 시 즉시 탈락
  4. **Round 2 GEPA 설정:** 기본 `max_metric_calls=24` (3개 컴포넌트 전부 진화) + `--seed-from-json` 이어달리기 지원

### Phase 2-Clean: 워크스페이스 5폴더 재편 & 루브릭/프롬프트 위생 정화 *(완료 — `722046b`, `8a7cf4f`)*
- [x] Option A 5폴더 구조(`01_datasets/`, `02_curriculum/`, `03_gepa/`, `04_docs_refs/`, `Archive/`) 재편 및 경로 일괄 동기화
- [x] 31/31 성취기준 루브릭을 **`generation_scope`**(100% 긍정·생성기 전용) / **`audit_guards`**(단원 직결·검수기 전용)로 물리 분리 (`s033_v2_dual_channel`)
- [x] 타 단원 Pink Elephant(232→0), `New Atlas`/`Part 2.x/3` 유령 인용(40→0), `consensus_semi_verbs` 스키마 용어(73→0), `generation_scope` 내 부정어·교과서 페이지 번호 전량 제거
- [x] `03_gepa/src/` 생성기 프롬프트(`ARCHETYPES`, `SEED_CANDIDATE`, `to_generation_context`)에서 논문 인용·내부 기출 ID·부정 핑크코끼리 제거 및 회귀 테스트 확보 (`pytest` **168/168 PASS**)

### Phase 2-Overhaul: GEPA 구조·기준 전면 재정비 & 기출 DB 정화 *(완료)*
- [x] **GEPA 파이프라인 구조·평가·로깅 전면 개편 & 사전 감사 완료 ([03_gepa/src/](file:///C:/Data/03_gepa/src), `pytest` 172/172 PASS):**
  - **2-Stage `Z_core`/`Z_nuisance` 분리 & CoT-First:** `z_core_design_prompt`(Stage 1 청사진) → `item_realization_prompt`(Stage 2 `explanation` 선행 CoT-First + 동적 `points`) 2-컴포넌트 DD-GEPA 분리, 고정 JSON 스키마(`schemas.py`, `agy --json-schema`) 강제.
  - **GEPA 네이티브 `side_info` & 비왜곡 Gated Scoring:** `side_info["scores"]`(유효 문항 한정 품질 4차원, Pareto `hybrid` 오염 차단) + `<component>_specific_info`(무손실 `blueprint`/`item` 트레이스 격리) 적용. L1(`hard_gate.py`, `<보기>` 미지 기호·유령 기호·아키타입 검증, `0.0`) → L2(교육과정 범위 주입 CoT-First 블라인드 솔버·`NONE` 탈출구, `0.05~0.08`) → L3 유효성 3게이트(`0.10~0.15`) → 품질 4차원(`0.20~1.00`).
  - **전과정 트레이스·사후 감사 로깅 ([trace_logger.py](file:///C:/Data/03_gepa/src/trace_logger.py)):** 모든 실행의 `runs/<run_id>/traces/`에 `eval_traces.jsonl`, `reflection_traces.jsonl`, `candidates_history.json`, `audit_summary.md`(보상 해킹·과도한 감점 Near-Miss·Hard Gate 태그 집계) 자동 저장.
  - **데이터 로더 & 실행기 정비:** 31개 성취기준 동적 분할(기본 Train 4 / Val 4), `kice2028_37 + mocks2022_250` 고배점 우선·인터리빙·`table`/`dialogue` 원문 보존 스니펫, `runs/<run_id>/` 버전 격리(R1은 `runs/r1_legacy/`), `max_metric_calls=64` 기본값.
- [x] **기출 250+37문항 텍스트 정화·도식 묘사 보강 & `[figN]` 인라인 앵커링 (`agy -p` Hydrogen Low, 현금 \$0, QA 오류 0건, C등급 잔여 0건):**
  - **`mocks2022_250/` (`250/250` 완료):** [clean_mocks250_agy.py](file:///C:/Data/01_datasets/mocks2022_250/processed/json/clean_mocks250_agy.py)로 250문항 PNG 전수 대조·복원 + `A: 134 / B: 69 / NONE: 47` 도식 묘사 203건 보강 후, [anchor_mocks250_figs_agy.py](file:///C:/Data/01_datasets/mocks2022_250/processed/json/anchor_mocks250_figs_agy.py)로 본문·선지 `[fig1]`/`[fig2]`... 인라인 앵커 삽입 및 `figure_description` 분리 매칭 **203/203건 1:1 정합(`100%`)** 완료 → `v2_3_mocks_2022.json` 반영.
  - **`kice2028_37/` (`32/32` 도판 완료):** [enrich_kice37_visuals_agy.py](file:///C:/Data/01_datasets/kice2028_37/processed/json/enrich_kice37_visuals_agy.py)로 `A: 28 / B: 4 / NONE: 5` 무스포일러 도식 묘사 32건 보강 후, [anchor_kice37_figs_agy.py](file:///C:/Data/01_datasets/kice2028_37/processed/json/anchor_kice37_figs_agy.py)로 본문·선지 `[fig1]`/`[fig2]`... 인라인 앵커 삽입 및 `figure_description` 분리 매칭 **32/32건 1:1 정합(`100%`)** 완료 → `v2_2_kice_2028_samples.json` 반영.
  - **287문항 시각 검수 HTML 뷰어 구축:** [db_visual_viewer_287.html](file:///C:/Data/01_datasets/db_visual_viewer_287.html) ([build_db_visual_viewer.py](file:///C:/Data/01_datasets/build_db_visual_viewer.py)) — 이미지+문항본문+자료모사 우선 대조 및 기타 메타 체크박스 토글·검색·필터 지원.
  - **GEPA 기본 기출 풀 연동:** `data_loader.py`에서 `kice2028_37 + mocks2022_250` 287문항 전체의 표·`[도식 묘사]`·`<보기>` 스니펫을 기본 참조하도록 연결 완료.

### Phase 2-v3: GEPA v3 저할당량 공진화 · Track A · 이원화 가드레일 *(완료 — `pytest` 67/67 PASS)*
- [x] **GEPA v3 저할당량 공진화 파이프라인 구축 ([SPEC.md](file:///C:/Data/SPEC.md), [tasks/todo.md](file:///C:/Data/tasks/todo.md)):**
  - `Train 4 / Val 4` 단원 유사성 앵커 샘플러 + Stage 0 온디맨드 `Z` 캐시(`anchor_extractor.py`, `03_gepa/cache/anchor_z_cache.json`).
  - `Z_core`/`Z_new`/`Z_nuisance` 3축 스키마, `Unstructured MOME-CSC` 동적 QD(`dynamic_qd_archive.py`, `fastembed` `BAAI/bge-m3`), 5축 MOO·Bootstrap MDL·커스텀 `ReflectionLM`(`moo_strategies.py`), 선택적 Val 2-Way BPC·Trip-Wire·라운드 경계 1-Step Judge 공진화(`judge_coevolution.py`), `--mode coevolve` 체크포인트·압축·롤백 오케스트레이터(`run_gepa.py`).
  - `r3_coevolve_cycle1` 초기 실측을 통해 1라운드 46~53콜 기준 `794k~918k` 토큰 병목과 `agy` CLI 하네스·`--json-schema` 멀티턴 중복 원인을 진단.
- [x] **P0 역할별 토큰 원장 & 격리 `barelm` 프로필 (`agy_lm.py`, `trace_logger.py`, `run_gepa.py`):**
  - 고정 격리 프로필(`~/.agy_barelm_profile`) + `--agent barelm`(`tools: []`, 1문장 시스템 지시, 중복 `no_tools_preamble` 제거) + 빈 `cwd` + `--disable-slash-commands` 적용 → 하네스 오버헤드 **`14,780 → 2,465 tok` (-83.3%)**, 현금 \$0 OAuth 인증 유지.
  - 성공·실패·재시도 전 경로를 `lm_token_ledger.jsonl`과 `audit_summary.md` Section 7에 기록.
- [x] **Track A Multi-Objective 최적화 TDD (A1 + A2 전 역할 + A3-v2) & E2E Smoke Test #1 실측:**
  - **A1 (`prompts.py`):** Stage 2 청사진 `separators=(",",":")` (-11.5% 무손실) + 정적 프리픽스 고정.
  - **A2 (`schemas.py`, `evaluator.py`, `judges.py`):** `call_lm_json()`으로 Stage 1/2, Blind Solver, Rubric Judge, 2-Way BPC 전 역할에 1차 `json_schema=None` + 로컬 엄격 검증(실패 시 `--json-schema` 1회 폴백) 적용 → `agy --json-schema` 내부 멀티턴 루프 제거 (**Stage 1+2 `-53.5%`**, **Judge `-57.4%`**).
  - **A3-v2 (`data_loader.py`, `judges.py`):** `to_audit_context(anchor_z_past=...)` 역할별 경계 분리(3대 검수 경계 100% 무손실, Shadow Judge `7/7` 일치).
  - **E2E Smoke Test #1 & `r3_track_a_smoke` 실전 1라운드 실측:** E2E 6콜 `39,217 tok`에 이어 실전 1라운드(84콜, 0 fail)에서 `721,688 tok` 실측 및 `judge` 48.5% 병목 진단 → `judge_coevolution.py`·`anchor_extractor.py`까지 `call_lm_json()` + 1줄 JSON 키 힌트 전환 완료.
  - **중심부/주변부 이원화 가드레일:** `03_gepa/AGENTS.md` + `test_core_guardrails.py`(3개 불변식)만 상시 강제하고, `04_docs_refs/guides/gepa/{lm_tips.md, arch_notes.md}` 및 `audit_peripheral.py`는 주변부로 분리.
- [x] **MOO ε-Dominance · 통합 계약 · 실로그 Replay · E2E 관통 TDD (`moo_strategies.py`, `test_v3_bloat_and_moo.py`):**
  - `_extract_validity_all` `all(...)` 교정 + `_count_valid` 유효 문항 수 회귀(`1→0`) 차단, `RegularizedAcceptanceCriterion`에 ε-Dominance(`eps_discrete=0.02`, `eps_continuous=0.03`, `len_ratio > 0.0` 시 실질 개선 요구) 도입해 `r3_coevolve_cycle1` `round_02`/`round_03`에서 관측된 `+10.9%~+12.7%` 횡보 비대 수락 차단.
  - `make_gepa_evaluator(use_v3=True)` + `DynamicQDArchive`(Val 격리) + `EvalDiskCache` + `oa.optimize_anything`(`+10%` 비대 차단) + `select_winner_bootstrap_mdl` 풀 관통 E2E TDD 추가 (`pytest 67/67 PASS`) 및 최소 실호출 `run_gepa.py --mode smoke` (`Gemini 4 Hydrogen (Low)`, `calls=1, failures=0, 14.2s, 9,896 tok`) PASS.

### Phase 2-Next (다음 실행 단계)
1. **[DEFERRED] MOO TDD 제안 B (Judge/Prompt 토큰 축):** `judge_coevolution.py` 4축 Pareto/MDL 선택 + `judges.py` `blueprint` `separators=(",",":")` + `evaluator.py` `conciseness_and_cleanliness` 토큰 패널티 통합.
2. **사용자 승인 후 재스모크 & 8라운드 본 공진화:** `--mode coevolve --rounds 1` 재실측으로 `judge` 절감 확인 후 `--rounds 8` 및 인간 검수 시트(`human_review_sheet.json`) 평가.
3. **`legacy_kice_10yr/` (후속 확장):** 2018~2027 과탐 10년 기출 PDF(240개)·도판(4,212장)에 동일 `agy -p` 정제 파이프라인 적용.
4. **Phase 3 (확장):** 1배치 품질 안정화 후 31개 전체 성취기준 확장 및 대량 배치 시 `agy_lm.py` 한 곳만 Vertex AI Gemini API(GCP `$600` 크레딧)로 교체 + `Parallel Proposals`(`PxNSampling`) 활성화.
