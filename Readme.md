# 사설 통합과학 1·2 문항 생성기 (Lean GEPA Workspace)

통합과학 1·2 기출(평가원 예시 37 + 교육청 모의고사 250 + 2018~2027 과탐 10년 기출 + 선별 기출 837)과 2022 개정 교육과정 루브릭 자산을 기반으로, **Black-box GEPA(`gepa.optimize_anything` + `agy` CLI)와 Human-Aligned Eval로 사설 문항 배치를 생산·진화시키는 프로젝트**입니다.  
전체 로드맵과 실행 명령은 [main_plan.md](file:///C:/Data/main_plan.md), [gepa-lean-batch-intent.md](file:///C:/Data/04_docs_refs/guides/intent/gepa-lean-batch-intent.md), [z_core_nuisance_guide.md](file:///C:/Data/04_docs_refs/guides/z_core_nuisance_guide.md)를 참조하세요.

---

## 현재 상태 (GEPA 2-Stage 구조 개편 + 250+37 기출 DB 정화·도식 보강 완료 · 다음 단계: Round 2 본 실행)

- **GEPA 파이프라인 구조 전면 개편 완료 ([03_gepa/src/](file:///C:/Data/03_gepa/src), `pytest` 164/164 passed, `agy --json-schema` 스모크 통과):**
  - **2-Stage `Z_core`/`Z_nuisance` 분리:** Stage 1(`z_core_design_prompt`, 추론·마스킹·함정 청사진) → Stage 2(`item_realization_prompt`, 문항·보기·선지 구현)로 진짜 DD-GEPA 2-컴포넌트 분리. 출력 스키마(`schemas.py`)는 `agy --json-schema` 고정 계약으로 격리해 진화 예산 낭비 제거.
  - **비왜곡 Gated Scoring 도입:** L1(`hard_gate.py`, task-aware 배점/아키타입/미지 기호 검증) 실패 `0.0`, L2(CoT-First 블라인드 솔버, 정답+ㄱ/ㄴ/ㄷ 개별 진위 대조) 실패 `0.05~0.08`, L3 유효성 3게이트 실패 `0.10~0.15` 상한. 통과 문항만 품질 4차원(`z_core_reasoning_depth` 등)으로 `0.20~1.00` 변별.
  - **데이터 로더·실행기 정비:** 31개 성취기준 동적 지원(기본 Train 4 / Val 4), 정화된 `kice2028_37 + mocks2022_250` 표·`[도식 묘사]`·`<보기>` 구조 보존 스니펫 기본 사용(`visual_grade == "C"` 자동 제외), `runs/<run_id>/` 버전 격리 저장 및 중복 val 평가 제거.
- **기출 250+37문항 텍스트 정화·도식 묘사 보강 & `[figN]` 인라인 앵커링 완료 (`agy -p` Hydrogen Low, 현금 \$0, QA 오류 0건, C등급 잔여 0건):**
  - `mocks2022_250/` (`250/250`, QA 오류 `0건`): `A: 134 / B: 69 / NONE: 47` (`C: 0`, 무스포일러 `figure_description` 203건), 본문·선지 `[fig1]`/`[fig2]`... 인라인 앵커 삽입 및 `figure_description` 분리 매칭 **203/203건 1:1 정합 (`100%`)** 완료 ([v2_3_mocks_2022.json](file:///C:/Data/01_datasets/mocks2022_250/processed/json/v2_3_mocks_2022.json), [anchor_mocks250_figs_agy.py](file:///C:/Data/01_datasets/mocks2022_250/processed/json/anchor_mocks250_figs_agy.py)).
  - `kice2028_37/` (`32/32` 도판 보강, QA 오류 `0건`): `A: 28 / B: 4 / NONE: 5` (`C: 0`, 무스포일러 `figure_description` 32건 — 17번 수륙 분포 정밀 묘사·20번 모눈종이 격자 좌표 전수 포함), 본문·선지 `[fig1]`/`[fig2]`... 인라인 앵커 및 `figure_description` 분리 매칭 **32/32건 1:1 정합 (`100%`)** 완료 ([v2_2_kice_2028_samples.json](file:///C:/Data/01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json), [anchor_kice37_figs_agy.py](file:///C:/Data/01_datasets/kice2028_37/processed/json/anchor_kice37_figs_agy.py)).
  - **287문항 통합 시각 검수 뷰어:** [db_visual_viewer_287.html](file:///C:/Data/01_datasets/db_visual_viewer_287.html) ([build_db_visual_viewer.py](file:///C:/Data/01_datasets/build_db_visual_viewer.py)) — 이미지+문항본문+자료모사 우선 표시 및 정답·해설·성취기준·메타·JSON 체크박스 토글 지원 (구 C등급 31건 뷰어: [c_grade_visual_review.html](file:///C:/Data/01_datasets/c_grade_visual_review.html)).
- **교육과정 루브릭 & 프롬프트 위생 정화 완료 (`722046b`, `8a7cf4f`):**
  - [02_curriculum/standards/](file:///C:/Data/02_curriculum/standards): 31개 성취기준 전체를 **`generation_scope`**(100% 긍정, 생성기 전용) / **`audit_guards`**(단원 직결 경계, 검수기 전용) Dual-Channel 스키마로 분리.
- **다음 우선 작업 (상세는 [main_plan.md](file:///C:/Data/main_plan.md)):**
  1. **Round 2 GEPA 본 실행:** `python 03_gepa/src/run_gepa.py --mode gepa --run-name r2_overhaul`
  2. **추후 확장:** `legacy_kice_10yr/`(2018~2027 과탐 10년 기출) 텍스트·도판 정제 파이프라인 적용.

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
│   ├── src/                                        # agy_lm.py, schemas.py, prompts.py, data_loader.py, hard_gate.py, judges.py, evaluator.py, run_gepa.py
│   ├── tests/                                      # test_batch1.py (pytest 통과)
│   └── runs/                                       # 버전별 runs/<run_id>/ 결과물 & 검수 시트
├── 04_docs_refs/                                   # [문서·가이드·논문·외부 레퍼런스]
│   ├── guides/                                     # z_core_nuisance_guide.md, extraction_qa/, intent/, git_tracking_policy.md
│   ├── gepa_ref/                                   # GEPA 공식 레포·논문·튜토리얼
│   └── papers_promptcot/                           # PromptCoT 2.0 논문 & Track 1~4 합성 문서
└── Archive/                                        # [읽기 전용 과거 백업·폐기 자산]
```
