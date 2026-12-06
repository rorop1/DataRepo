# 사설 통합과학 1·2 문항 생성기 (Lean GEPA Workspace)

통합과학 1·2 기출(평가원 예시 37 + 교육청 모의고사 250 + 2018~2027 과탐 10년 기출 + 선별 기출 837)과 2022 개정 교육과정 루브릭 자산을 기반으로, **Black-box GEPA(`gepa.optimize_anything` + `agy` CLI)와 Human-Aligned Eval로 사설 문항 배치를 생산·진화시키는 프로젝트**입니다.  
전체 로드맵과 실행 명령은 [main_plan.md](file:///C:/Data/main_plan.md), [gepa-lean-batch-intent.md](file:///C:/Data/04_docs_refs/guides/intent/gepa-lean-batch-intent.md), [z_core_nuisance_guide.md](file:///C:/Data/04_docs_refs/guides/z_core_nuisance_guide.md)를 참조하세요.

---

## 현재 상태 (Option A 5폴더 재편 + 루브릭 Dual-Channel 정화 완료 · 다음 단계: GEPA 구조 정비 & 기출 DB 정화)

- **교육과정 루브릭 & 프롬프트 위생 정화 완료 (`722046b`, `8a7cf4f`, `pytest` 168/168 passed):**
  - [02_curriculum/standards/](file:///C:/Data/02_curriculum/standards): 31개 성취기준 전체를 **`generation_scope`**(100% 긍정, 생성기 전용) / **`audit_guards`**(단원 직결 경계, 검수기 전용) Dual-Channel 스키마로 분리.
  - 타 단원 Pink Elephant(232→0), `New Atlas`/`Part 2.x/3` 유령 인용(40→0), `consensus_semi_verbs` 스키마 용어(73→0), `generation_scope` 내 부정어·교과서 페이지 번호(0건) 전량 제거.
  - [03_gepa/src/](file:///C:/Data/03_gepa/src): `to_generation_context()` / `to_audit_context()` 분리 및 생성기 프롬프트 내 논문명·내부 기출 ID·부정 핑크코끼리 제거.
- **Phase 2 Round 1 완료 ([03_gepa/](file:///C:/Data/03_gepa)):**
  - API 키 없이 로컬 `agy -p` 3단 모델 분리(생성 `Hydrogen Low` / 솔버·Judge `Hydrogen Medium` / 반성 `Neon Medium`)로 End-to-End GEPA 1차 파일럿 완료 (`Baseline 0.4188 → GEPA 0.8688`, Batch 1 평균 `0.8958`, [batch1_exam.md](file:///C:/Data/03_gepa/runs/batch1_exam.md)).
- **다음 세션 우선 작업 (Round 2 본 실행 전 선행 정비 — 상세는 [main_plan.md](file:///C:/Data/main_plan.md)):**
  1. **GEPA 구조·평가 기준 전면 재정비 (`03_gepa/`):** 현재 파이프라인의 부실한 구조, 컴포넌트 설계, Layer 1~3 평가 기준·가중치·Judge 루브릭을 근본적으로 뜯어고치는 정비 단계 먼저 수행.
  2. **기출 데이터셋 텍스트 추출 DB 정화 (`01_datasets/`):**
     - `mocks2022_250/`: 37문항(`kice2028_37`) 대비 텍스트 깨짐·누락·오염이 있는 250문항 추출 DB/JSON 정비.
     - `legacy_kice_10yr/`: 평가원 2018~2027 과탐 10년 기출 추후 정비 대상 편입.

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
│   ├── src/                                        # agy_lm.py, data_loader.py, evaluator.py, run_gepa_batch1.py
│   ├── tests/                                      # test_batch1.py (pytest 12/12 passed)
│   └── runs/                                       # baseline/gepa 결과, batch1_exam.md, 검수 시트
├── 04_docs_refs/                                   # [문서·가이드·논문·외부 레퍼런스]
│   ├── guides/                                     # z_core_nuisance_guide.md, extraction_qa/, intent/, git_tracking_policy.md
│   ├── gepa_ref/                                   # GEPA 공식 레포·논문·튜토리얼
│   └── papers_promptcot/                           # PromptCoT 2.0 논문 & Track 1~4 합성 문서
└── Archive/                                        # [읽기 전용 과거 백업·폐기 자산]
```
