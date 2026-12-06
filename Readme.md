# 사설 통합과학 1·2 문항 생성기 (Lean GEPA Workspace)

통합과학 1·2 기출(평가원 예시 37 + 교육청 모의고사 250 + 원본 ~1,124문항)과 2022 개정 교육과정 루브릭 자산을 기반으로, **Black-box GEPA(`gepa.optimize_anything` + `agy` CLI)와 Human-Aligned Eval로 사설 문항 배치를 생산·진화시키는 프로젝트**입니다.  
전체 로드맵과 다음 세션 실행 명령은 [main plan.md](file:///C:/Data/main%20plan.md) 및 [gepa-lean-batch-intent.md](file:///C:/Data/docs/intent/gepa-lean-batch-intent.md)를 참조하세요.

---

## 현재 상태 (Phase 2 Round 1 완료 + Round 2 4대 축 코드 반영 완료 → 다음 세션 Round 2 실행 대기)

- **Phase 2 Round 1 완료 ([work/batch1/](file:///C:/Data/work/batch1)):**
  - API 키 없이 로컬 `agy -p` 3단 모델 분리(생성 `Hydrogen Low` / 솔버·Judge `Hydrogen Medium` / 반성 `Neon Medium`)로 End-to-End GEPA 파이프라인 구현·실행 완료.
  - 인간 골든 근거([human_golden_rationales.json](file:///C:/Data/work/batch1/human_golden_rationales.json)) 적용 후 Topic-Disjoint 미학습 Valset **Baseline `0.4188` → GEPA `0.8688` (`+0.4500`)**, 최종 Batch 1 6문항 평균 `0.8958` ([batch1_exam.md](file:///C:/Data/work/batch1/outputs/batch1_exam.md)).
- **Round 2 4대 진화 축 코드 반영 완료 (`pytest` 11/11 passed):**
  1. 기출 52문항 비교 기반 **5대 자료 아키타입**(`partial_ox_matrix`, `constraint_puzzle`, `cross_unit_fusion`, `verbalized_visual`, `unified_realworld_spec`)
  2. MLR 10편 기반 **복잡도별 `[도식 묘사]` 무스포일러 프로토콜**
  3. **장식용 미지수(Dead-Clue) 결정론적 하드게이트(\$0)** 및 기출 장치 대조 Judge
  4. 3개 컴포넌트 전체 진화용 `max_metric_calls=24` 기본값 및 `--seed-from-json` 옵션
- **다음 세션 바로 시작 명령:**
  ```powershell
  Remove-Item -Recurse -Force c:\Data\work\batch1\outputs\gepa_run -ErrorAction SilentlyContinue
  python c:\Data\work\batch1\run_gepa_batch1.py --mode gepa --max-metric-calls 24 --max-workers 2
  ```

---

## 보존된 실물 데이터 & 문헌 자산

- **기출 정제 DB:** [v2_2_kice_2028_samples.json](file:///C:/Data/work/reference/rubric_json/v2/v2_2_kice_2028_samples.json)(37건) · [v2_3_mocks_2022.json](file:///C:/Data/work/reference/rubric_json/v2/v2_3_mocks_2022.json)(250건) · [pilot_kice25.json](file:///C:/Data/work/pilot37/db/pilot_kice25.json)
- **교육과정 루브릭 보강 ([standards_enriched.json](file:///C:/Data/work/reference/rubric_json/v1/standards_enriched.json)):** 5종 교과서 10권 + [Atlas_New_예시문항_분석서_2028.pdf](file:///C:/Data/work/Atlas_New_예시문항_분석서_2028.pdf)(42p) 기반 31/31 성취기준 병합 완료.
- **로컬 논문·가이드 ([gepa_ref/papers/](file:///C:/Data/gepa_ref/papers), Git 추적 제외):**
  - `core/` (GEPA 원형 1편) · `extensions/` (GEPA 후속 6편) · `eval_and_judge/` (Netflix RART, Hamel/Shankar, Anthropic 3편) · `diagram_to_text/` (그래프·도식 자연어 변환 MLR 10편)

---

## 보유 자원 (추가 현금 지출 없음)

- Antigravity Pro 2계정(`agy -p` 현재 메인 엔진) · Gemini Pro 2계정(Colab 200 CCU×2, GCP `$10`×2) · GCP `$300`×2 *(추후 대량 배치 Vertex AI API용 보존)* · 로컬 CPU

---

## 디렉토리 구조

```text
C:\Data/
├── Readme.md                                       # 현재 문서: 워크스페이스 목차 & 핸드오프
├── main plan.md                                    # Lean GEPA 로드맵 (Phase 2-R1 완료 -> R2 대기)
├── work/
│   ├── batch1/                                     # [활성] Phase 2 Lean GEPA 파이프라인
│   │   ├── agy_lm.py                               # agy CLI 3단 모델 래퍼 (Hydrogen/Neon)
│   │   ├── data_loader.py                          # Topic-Disjoint + 5대 아키타입 + 250+37 로더
│   │   ├── evaluator.py                            # 3층 깔때기 평가기 + Dead-Clue 게이트 + RART 훅
│   │   ├── run_gepa_batch1.py                      # smoke / baseline / gepa 실행 러너
│   │   ├── human_golden_rationales.json            # 인간 검수 확정 기준 (Netflix RART)
│   │   ├── test_batch1.py                          # 단위 테스트 (pytest 11/11 passed)
│   │   └── outputs/                                # baseline/gepa 결과, batch1_exam.md, 검수 시트
│   ├── pilot37/                                    # 파일럿 37문항 DB/JSON/PNG
│   ├── Atlas_New_예시문항_분석서_2028.pdf          # 2028 예시문항 완전 분석서 (42p)
│   └── reference/                                  # rubric_json(v1/v2), 교육과정 PDF, 교과서 10권
├── gepa_ref/                                       # GEPA & 평가·도식변환 로컬 레퍼런스 (Git 제외)
│   ├── repos/                                      # gepa-ai/gepa, gepa-ai/gepa-artifact
│   ├── papers/                                     # core/ · extensions/ · eval_and_judge/ · diagram_to_text/
│   └── tutorials/                                  # 공식 문서, DSPy 튜토리얼, HF 쿡북
├── docs/                                           # 활성 의도·추출 QA·Git 정책
├── fewshot/                                        # 검증용 기출 도판 세트 (41종)
├── raw/                                            # [읽기 전용] 원본 기출 PDF (~1,124문항)
└── Archive/                                        # 이전 단계 보존 (docs_s0 (old), promptcot2_plan 등)
```
