# 사설 통합과학 1·2 문항 생성기

2022 개정 교육과정(통합과학 1·2)과 기출 데이터셋을 기반으로 사설 문항을 생성·검수하는 프로젝트입니다.

---

## 현재 상태: `v2_67d` 공정 벡터·통합 DB & 31개 성취기준·14클러스터 출제경향성 분석 완료

* **287문항 `v2_67d` 공정 벡터 & 통합 DB 구축 완료 (2026-12-09):**
  * [UNIFIED_VECTOR_DB_GUIDE.md](file:///C:/Data/01_datasets/vectors/v2/UNIFIED_VECTOR_DB_GUIDE.md): DB 전체 스키마, Block A(42D: 31성취 + 6대단원 + 5교과 `물/화/생/지/2-03`)·Block B(11D)·Block C(14D, `BalInd`) 결정론 수식, LLM 태깅 프롬프트·검증기, `search_knn`/`search_by_spec` API 통합 가이드
  * [v2/README.md](file:///C:/Data/01_datasets/vectors/v2/README.md) & [SPEC_v2.md](file:///C:/Data/01_datasets/vectors/v2/SPEC_v2.md): [unified_v2_287.db](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db) 및 [fair_vectors_v2_287.json](file:///C:/Data/01_datasets/vectors/v2/fair_vectors_v2_287.json) 요약·검증 수치 (단독 252 + 공동 주성취 35, Block A 방안 A-1 대칭 인코딩)
  * 구형 v1 스크립트·리포트는 [01_datasets/vectors/old/](file:///C:/Data/01_datasets/vectors/old)로 아카이브 완료
* **31개 성취기준·14클러스터 출제경향성 분석 완료 (2026-12-10):**
  * [SPEC.md](file:///C:/Data/SPEC.md) & [01_datasets/trends/](file:///C:/Data/01_datasets/trends): `standards_enriched.json` + `v2_67d` 벡터 + 기출 원문 3자 통합 기반 Stage 1(결정론 통계·Block B+C `k=14` 클러스터링), Stage 2b(31개 성취기준 프로파일 + 14클러스터 라벨링), Stage 3(마크다운 리포트) 전체 완료
  * 핵심 산출물: [trend_overview.md](file:///C:/Data/01_datasets/trends/outputs/trend_overview.md), [standard_profiles.json](file:///C:/Data/01_datasets/trends/outputs/standard_profiles.json), [cluster_map.json](file:///C:/Data/01_datasets/trends/outputs/cluster_map.json), `outputs/standards_md/*.md` (31개)
* **기존 GEPA 방식 잠정 중단 & 아카이빙:** 기존 Black-box GEPA(`gepa.optimize_anything` + 다중 역할 공진화) 파이프라인은 1라운드당 토큰·호출 비용이 과도하여 잠정 폐기하고, 관련 계획·명세는 [`docs/`](file:///C:/Data/docs)에 `(old)` 표기로 보관했습니다.
  * [Readme_gepa (old).md](file:///C:/Data/docs/Readme_gepa%20(old).md) / [main_plan_gepa (old).md](file:///C:/Data/docs/main_plan_gepa%20(old).md) / [SPEC_gepa_v3 (old).md](file:///C:/Data/docs/SPEC_gepa_v3%20(old).md) / [plan_gepa_v3 (old).md](file:///C:/Data/docs/plan_gepa_v3%20(old).md) / [todo_gepa_v3 (old).md](file:///C:/Data/docs/todo_gepa_v3%20(old).md) / [LLM-낭비의-학술적-분류 (old).md](file:///C:/Data/docs/LLM-낭비의-학술적-분류%20(old).md)

---

## 보존된 핵심 자산

* **[01_datasets/](file:///C:/Data/01_datasets) — 기출 데이터셋 (정화 및 도식 묘사 완료):**
  * `kice2028_37/`: 2028 평가원 예시 37문항 (`v2_2_kice_2028_samples.json`, `[figN]` 인라인 앵커·무스포일러 도식 묘사 32건 완료)
  * `mocks2022_250/`: 2022 개정 학평 250문항 (`v2_3_mocks_2022.json`, `[figN]` 인라인 앵커·무스포일러 도식 묘사 203건 완료)
  * `legacy_kice_10yr/`: 2018~2027 6·9월·수능 과탐 PDF 240개 + 도판 4,212장
  * `extra_selected_837/`: 선별 기출 문제집 PDF
  * [vectors/v2/](file:///C:/Data/01_datasets/vectors/v2): 최신 287문항 `v2_67d` 공정 벡터([fair_vectors_v2_287.json](file:///C:/Data/01_datasets/vectors/v2/fair_vectors_v2_287.json)), 통합 SQLite DB([unified_v2_287.db](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db)), [UNIFIED_VECTOR_DB_GUIDE.md](file:///C:/Data/01_datasets/vectors/v2/UNIFIED_VECTOR_DB_GUIDE.md) (구 v1 자산은 `vectors/` 및 `vectors/old/` 보관)
  * [trends/](file:///C:/Data/01_datasets/trends): 31개 성취기준 출제경향성 프로파일([standard_profiles.json](file:///C:/Data/01_datasets/trends/outputs/standard_profiles.json)), 14개 문항 원형 클러스터([cluster_map.json](file:///C:/Data/01_datasets/trends/outputs/cluster_map.json)), 통합 개요([trend_overview.md](file:///C:/Data/01_datasets/trends/outputs/trend_overview.md)) 및 31개 성취기준 상세 리포트(`outputs/standards_md/`)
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
├── handoff.md          # 세션 인계 문서 (v2_67d DB·벡터 현황 및 다음 단계)
├── SPEC.md             # 성취기준·클러스터 출제경향성 분석 파이프라인 V1 스펙
├── docs/               # 의도 문서(intent/) 및 잠정 폐기된 GEPA (old) 보관
├── 01_datasets/        # 기출 데이터셋 (kice2028_37, mocks2022_250, legacy_kice_10yr, extra_selected_837, vectors, trends)
│   ├── vectors/v2/     # v2_67d 공정 벡터, 통합 DB(unified_v2_287.db), UNIFIED_VECTOR_DB_GUIDE.md
│   └── trends/         # 31개 성취기준 출제경향성 프로파일·14클러스터 분석 코드 및 산출물(outputs/)
├── 02_curriculum/      # 2022 개정 교육과정 루브릭·교과서·공식 PDF
├── 03_gepa/            # (잠정 중단) GEPA v3 코드·테스트·실행 로그
├── 04_docs_refs/       # 가이드·레퍼런스 문서
├── tools/              # 보조 도구
└── Archive/            # 과거 백업 자산
```
