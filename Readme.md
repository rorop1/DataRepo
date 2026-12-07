# 사설 통합과학 1·2 문항 생성기

2022 개정 교육과정(통합과학 1·2)과 기출 데이터셋을 기반으로 사설 문항을 생성·검수하는 프로젝트입니다.

---

## 현재 상태: GEPA 방식 잠정 폐기 & 문서 아카이빙

* **GEPA 방식 잠정 중단:** 기존 Black-box GEPA(`gepa.optimize_anything` + 다중 역할 공진화) 파이프라인은 1라운드당 토큰·호출 비용이 과도하게 발생하여 잠정 폐기했습니다.
* **기존 계획·명세 보관:** 폐기된 GEPA 관련 문서 및 참고 노트는 모두 [`docs/`](file:///C:/Data/docs)에 `(old)` 표기로 보관했습니다.
  * [Readme_gepa (old).md](file:///C:/Data/docs/Readme_gepa%20(old).md)
  * [main_plan_gepa (old).md](file:///C:/Data/docs/main_plan_gepa%20(old).md)
  * [SPEC_gepa_v3 (old).md](file:///C:/Data/docs/SPEC_gepa_v3%20(old).md)
  * [plan_gepa_v3 (old).md](file:///C:/Data/docs/plan_gepa_v3%20(old).md)
  * [todo_gepa_v3 (old).md](file:///C:/Data/docs/todo_gepa_v3%20(old).md)
  * [LLM-낭비의-학술적-분류 (old).md](file:///C:/Data/docs/LLM-낭비의-학술적-분류%20(old).md)
* **다음 방향 (예정):** 비용·토큰 소모를 최소화한 새로운 생성/검수 파이프라인으로 재설계할 예정입니다.

---

## 보존된 핵심 자산

* **[01_datasets/](file:///C:/Data/01_datasets) — 기출 데이터셋 (정화 및 도식 묘사 완료):**
  * `kice2028_37/`: 2028 평가원 예시 37문항 (`v2_2_kice_2028_samples.json`, `[figN]` 인라인 앵커·무스포일러 도식 묘사 32건 완료)
  * `mocks2022_250/`: 2022 개정 학평 250문항 (`v2_3_mocks_2022.json`, `[figN]` 인라인 앵커·무스포일러 도식 묘사 203건 완료)
  * `legacy_kice_10yr/`: 2018~2027 6·9월·수능 과탐 PDF 240개 + 도판 4,212장
  * `extra_selected_837/`: 선별 기출 문제집 PDF
  * [db_visual_viewer_287.html](file:///C:/Data/01_datasets/db_visual_viewer_287.html): 287문항 통합 시각 검수 뷰어
* **[02_curriculum/](file:///C:/Data/02_curriculum) — 2022 개정 교육과정 자산:**
  * [standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json): 5종 교과서 10권 기반 31/31 성취기준 Dual-Channel(`generation_scope` / `audit_guards`) 루브릭
  * `official_pdfs/`, `textbooks/`: 교육과정·성취수준 PDF 및 교과서 10권
* **[03_gepa/](file:///C:/Data/03_gepa) — 잠정 중단된 GEPA v3 코드·실험 결과:**
  * `src/`, `tests/`, `cache/`, `runs/`: 향후 저비용 파이프라인에서 재활용 가능한 모듈(`agy_lm.py`, `data_loader.py`, `hard_gate.py` 등) 포함
* **[04_docs_refs/](file:///C:/Data/04_docs_refs) — 가이드 & 외부 레퍼런스**
* **[docs/](file:///C:/Data/docs) — 잠정 폐기된 GEPA 계획·명세 `(old)` 보관함**
* **[Archive/](file:///C:/Data/Archive) — 이전 백업 자산 (S0, MLR, PromptCoT2 등)**

---

## 디렉토리 구조

```text
C:\Data/
├── Readme.md           # 현재 문서: 프로젝트 개요 & 자산 안내
├── docs/               # 잠정 폐기된 GEPA 관련 .md (old) 보관
├── 01_datasets/        # 기출 데이터셋 (kice2028_37, mocks2022_250, legacy_kice_10yr, extra_selected_837)
├── 02_curriculum/      # 2022 개정 교육과정 루브릭·교과서·공식 PDF
├── 03_gepa/            # (잠정 중단) GEPA v3 코드·테스트·실행 로그
├── 04_docs_refs/       # 가이드·레퍼런스 문서
├── tools/              # 보조 도구
└── Archive/            # 과거 백업 자산
```
