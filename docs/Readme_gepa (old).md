# 사설 통합과학 1·2 문항 생성기 (Lean GEPA Workspace)

통합과학 1·2 기출(평가원 예시 37 + 교육청 모의고사 250 + 2018~2027 과탐 10년 기출 + 선별 기출 837)과 2022 개정 교육과정 루브릭 자산을 기반으로, **Black-box GEPA(`gepa.optimize_anything` + `agy` CLI)와 Human-Aligned Eval로 사설 문항 배치를 생산·진화시키는 프로젝트**입니다.  
전체 로드맵과 실행 명령은 [main_plan.md](file:///C:/Data/main_plan.md), [gepa-lean-batch-intent.md](file:///C:/Data/04_docs_refs/guides/intent/gepa-lean-batch-intent.md), [z_core_nuisance_guide.md](file:///C:/Data/04_docs_refs/guides/z_core_nuisance_guide.md)를 참조하세요.

---

## 현재 상태 (GEPA v3 공진화 · Track A · MOO ε-Dominance TDD 완료 · `pytest` 67/67 passed)

- **GEPA v3 저할당량 공진화 파이프라인 & Track A 토큰·하네스 최적화 & MOO ε-Dominance 완료 ([03_gepa/src/](file:///C:/Data/03_gepa/src), [SPEC.md](file:///C:/Data/SPEC.md), [tasks/todo.md](file:///C:/Data/tasks/todo.md), `pytest` 67/67 passed):**
  - **3축 분리 & 저할당량 공진화 (`--mode coevolve`):** Stage 1(`Z_core`/`Z_new`/`Z_nuisance` 3축 청사진) → Stage 2(물리적 정보 병목, CoT-First) → L1 `hard_gate` → L2 Blind Solver → L3 Context-Blind Rubric Judge + 선택적 Val-only 2-Way BPC → `Unstructured MOME-CSC` QD 아카이브(`fastembed` `BAAI/bge-m3`) + 5축 MOO + 라운드 경계 1-Step Judge 공진화·체크포인트·압축·롤백.
  - **P0 격리 `barelm` 프로필 & 역할별 토큰 원장 ([agy_lm.py](file:///C:/Data/03_gepa/src/agy_lm.py), [trace_logger.py](file:///C:/Data/03_gepa/src/trace_logger.py)):** 고정 격리 프로필(`~/.agy_barelm_profile`) + `--agent barelm`(`tools: []`) + 빈 `cwd` + `--disable-slash-commands`로 하네스 오버헤드를 **`14,780 → 2,465 tok` (-83.3%)** 축소(현금 \$0 OAuth 유지)하고, 모든 역할(`gen`/`solver`/`judge`/`reflection`)의 성공·실패·재시도 토큰을 `lm_token_ledger.jsonl`과 `audit_summary.md` Section 7에 기록.
  - **Track A Multi-Objective 최적화 (A1 + A2 전 역할 + A3-v2):**
    - **A1 ([prompts.py](file:///C:/Data/03_gepa/src/prompts.py)):** Stage 2 청사진 `separators=(",",":")` (-11.5% 무손실) + 정적 프리픽스 고정.
    - **A2 ([schemas.py](file:///C:/Data/03_gepa/src/schemas.py), [evaluator.py](file:///C:/Data/03_gepa/src/evaluator.py), [judges.py](file:///C:/Data/03_gepa/src/judges.py)):** `call_lm_json()`으로 전 역할 1차 `json_schema=None` + 로컬 엄격 검증(실패 시 `--json-schema` 1회 폴백) 적용 → `agy --json-schema` 내부 멀티턴 폭증 제거 (**Stage 1+2 `-53.5%`**, **Judge `-57.4%`**).
    - **A3-v2 ([data_loader.py](file:///C:/Data/03_gepa/src/data_loader.py)):** `to_audit_context(anchor_z_past=...)` 역할별 경계 분리(3대 검수 경계 100% 무손실, Shadow Judge `7/7` 일치).
  - **E2E Live Smoke Test #1 & 실전 1라운드 스모크 (`r3_track_a_smoke`):** E2E 6콜 `39,217 tok` 달성 후, 실전 1라운드(84콜, 실패 0회)에서 총 `721,688 tok` 실측 및 `judge_coevolution.py` 18콜 병목 확인 → `judge_coevolution.py`·`anchor_extractor.py`까지 `call_lm_json()` + 1줄 JSON 키 힌트로 전환 완료.
  - **중심부/주변부 이원화 가드레일 ([03_gepa/AGENTS.md](file:///C:/Data/03_gepa/AGENTS.md), [test_core_guardrails.py](file:///C:/Data/03_gepa/tests/test_core_guardrails.py)):** 상시 초경량 Golden Rule + 3개 AST/누수 불변식만 기본 `pytest`에서 강제하고, 상세 팁([lm_tips.md](file:///C:/Data/04_docs_refs/guides/gepa/lm_tips.md), [arch_notes.md](file:///C:/Data/04_docs_refs/guides/gepa/arch_notes.md))과 수동 점검([audit_peripheral.py](file:///C:/Data/03_gepa/tests/audit_peripheral.py))은 주변부로 분리.
  - **MOO ε-Dominance · E2E 관통 TDD ([moo_strategies.py](file:///C:/Data/03_gepa/src/moo_strategies.py), [test_v3_bloat_and_moo.py](file:///C:/Data/03_gepa/tests/test_v3_bloat_and_moo.py)):** `_extract_validity_all` `all(...)`·`_count_valid` 회귀 차단 및 ε-Dominance(`eps_discrete=0.02`, `eps_continuous=0.03`) 도입으로 `+10.9%~+12.7%` 횡보 비대 차단, `make_gepa_evaluator(use_v3=True)`+`DynamicQDArchive`+`EvalDiskCache`+`oa.optimize_anything`+`select_winner_bootstrap_mdl` 풀 관통 E2E TDD(`9/9`, 전체 `67/67 passed`) 및 `run_gepa.py --mode smoke`(`calls=1, failures=0, 14.2s, 9,896 tok`) PASS.
- **기출 250+37문항 텍스트 정화·도식 묘사 보강 & `[figN]` 인라인 앵커링 완료 (`agy -p` Hydrogen Low, 현금 \$0, QA 오류 0건, C등급 잔여 0건):**
  - `mocks2022_250/` (`250/250`, QA 오류 `0건`): `A: 134 / B: 69 / NONE: 47` (`C: 0`, 무스포일러 `figure_description` 203건), 본문·선지 `[fig1]`/`[fig2]`... 인라인 앵커 삽입 및 `figure_description` 분리 매칭 **203/203건 1:1 정합 (`100%`)** 완료 ([v2_3_mocks_2022.json](file:///C:/Data/01_datasets/mocks2022_250/processed/json/v2_3_mocks_2022.json), [anchor_mocks250_figs_agy.py](file:///C:/Data/01_datasets/mocks2022_250/processed/json/anchor_mocks250_figs_agy.py)).
  - `kice2028_37/` (`32/32` 도판 보강, QA 오류 `0건`): `A: 28 / B: 4 / NONE: 5` (`C: 0`, 무스포일러 `figure_description` 32건 — 17번 수륙 분포 정밀 묘사·20번 모눈종이 격자 좌표 전수 포함), 본문·선지 `[fig1]`/`[fig2]`... 인라인 앵커 및 `figure_description` 분리 매칭 **32/32건 1:1 정합 (`100%`)** 완료 ([v2_2_kice_2028_samples.json](file:///C:/Data/01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json), [anchor_kice37_figs_agy.py](file:///C:/Data/01_datasets/kice2028_37/processed/json/anchor_kice37_figs_agy.py)).
  - **287문항 통합 시각 검수 뷰어:** [db_visual_viewer_287.html](file:///C:/Data/01_datasets/db_visual_viewer_287.html) ([build_db_visual_viewer.py](file:///C:/Data/01_datasets/build_db_visual_viewer.py)) — 이미지+문항본문+자료모사 우선 표시 및 정답·해설·성취기준·메타·JSON 체크박스 토글 지원 (구 C등급 31건 뷰어: [c_grade_visual_review.html](file:///C:/Data/01_datasets/c_grade_visual_review.html)).
- **교육과정 루브릭 & 프롬프트 위생 정화 완료 (`722046b`, `8a7cf4f`):**
  - [02_curriculum/standards/](file:///C:/Data/02_curriculum/standards): 31개 성취기준 전체를 **`generation_scope`**(100% 긍정, 생성기 전용) / **`audit_guards`**(단원 직결 경계, 검수기 전용) Dual-Channel 스키마로 분리.
- **다음 우선 작업 (상세는 [main_plan.md](file:///C:/Data/main_plan.md), [tasks/todo.md](file:///C:/Data/tasks/todo.md)):**
  1. **[DEFERRED] MOO TDD 제안 B (Judge/Prompt 토큰 축):** `judge_coevolution.py` 4축 Pareto/MDL 선택 + `judges.py` `blueprint` `separators=(",",":")` + `evaluator.py` `conciseness_and_cleanliness` 토큰 패널티 통합.
  2. **사용자 승인 후 재스모크 & 본 실행:** `--mode coevolve --rounds 1` 재실측 후 8라운드 본 공진화(`--rounds 8`) 및 `legacy_kice_10yr/`·31개 성취기준 확대.

---

## 보존된 실물 데이터 & 문헌 자산

- **독립 기출 데이터셋 ([01_datasets/](file:///C:/Data/01_datasets)):**
  - `kice2028_37/`: [v2_2_kice_2028_samples.json](file:///C:/Data/01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json)(37건) · [pilot_kice25.json](file:///C:/Data/01_datasets/kice2028_37/processed/db/pilot_kice25.json)
  - `mocks2022_250/`: [v2_3_mocks_2022.json](file:///C:/Data/01_datasets/mocks2022_250/processed/json/v2_3_mocks_2022.json)(250건) · `mocks250.db` · 문항/도판 PNG
  - `legacy_kice_10yr/`: 2018~2027 6·9월·수능 과탐 PDF 240개 + 도판 4,212장([manifest.json](file:///C:/Data/01_datasets/legacy_kice_10yr/processed/figures/manifest.json))
- **교육과정 루브릭 보강 ([02_curriculum/](file:///C:/Data/02_curriculum)):**
  - [standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json): 5종 교과서 10권 기반 31/31 성취기준 Dual-Channel(`generation_scope` / `audit_guards`) 정화·병합 완료.
- **로컬 논문·가이드 ([04_docs_refs/](file:///C:/Data/04_docs_refs)):**
  - `guides/`: [z_core_nuisance_guide.md](file:///C:/Data/04_docs_refs/guides/z_core_nuisance_guide.md), `extraction_qa/`, `intent/`, [git_tracking_policy.md](file:///C:/Data/04_docs_refs/guides/git_tracking_policy.md)
  - `gepa_ref/papers/` *(Git 제외)*: `core/` · `extensions/` · `eval_and_judge/` · `diagram_to_text/`

---

## 보유 자원 (추가 현금 지출 없음)

- Antigravity Pro 2계정(`agy -p` 현재 메인 엔진) · Gemini Pro 2계정(Colab 200 CCU×2, GCP `$10`×2) · GCP `$300`×2 *(추후 대량 배치 Vertex AI API용 보존)* · 로컬 CPU

---

## 디렉토리 구조 (Option A · 역할별 5단 구조)

```text
C:\Data/
├── Readme.md                                       # 현재 문서: 워크스페이스 목차 & 핸드오프
├── main_plan.md                                    # Lean GEPA 로드맵
├── SPEC.md                                         # GEPA v3 & Track A 확정 명세서
├── tasks/                                          # 구현 계획(plan.md) & 체크리스트(todo.md)
├── 01_datasets/                                    # [기출 데이터셋 전용 — raw / processed 통일 격리]
│   ├── kice2028_37/                                # 2028 평가원 예시 37문항 (raw, processed, fewshot)
│   ├── mocks2022_250/                              # 2022개정 학평 250문항 (raw, processed)
│   ├── legacy_kice_10yr/                           # 2018~2027 6·9·수능 과탐 10년 기출 (raw, processed)
│   └── extra_selected_837/                         # 선별 기출 문제집 1·2부 PDF (raw)
├── 02_curriculum/                                  # [교과·교육과정 기준 전용 — 단일 원본]
│   ├── standards/                                  # standards_enriched.json, enriched_shards/, scripts/, tests/
│   ├── official_pdfs/                              # 교육과정·성취수준 PDF + Atlas 42p 분석서 (1부)
│   └── textbooks/                                  # 22개정 통합과학1·2 5종 교과서 10권 PDF
├── 03_gepa/                                        # [GEPA 실행 코드·테스트·실험 결과 전용]
│   ├── src/                                        # agy_lm, schemas, prompts, data_loader, anchor_extractor, hard_gate, judges, judge_coevolution, dynamic_qd_archive, moo_strategies, evaluator, trace_logger, run_gepa
│   ├── tests/                                      # v3 & Track A 단위·통합 테스트 (59/59 pytest 통과)
│   ├── cache/                                      # anchor_z_cache.json (Stage 0 온디맨드 캐시)
│   └── runs/                                       # 버전별 runs/<run_id>/ 결과물 & 토큰 원장·검수 시트
├── 04_docs_refs/                                   # [문서·가이드·논문·외부 레퍼런스]
│   ├── guides/                                     # z_core_nuisance_guide.md, extraction_qa/, intent/, git_tracking_policy.md
│   ├── gepa_ref/                                   # GEPA 공식 레포·논문·튜토리얼
│   └── papers_promptcot/                           # PromptCoT 2.0 논문 & Track 1~4 합성 문서
└── Archive/                                        # [읽기 전용 과거 백업·폐기 자산]
```
