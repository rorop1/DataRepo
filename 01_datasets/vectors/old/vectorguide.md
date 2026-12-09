# 287문항 피처 벡터 파이프라인 & 산출물 가이드 (`vectorguide.md`)

> **목적:** 새 세션에서 `01_datasets/vectors/`의 모든 `.py` 스크립트, `.json`/`.jsonl`/`.db` 데이터, `.md` 보고서를 즉시 이해하고 재현·확장할 수 있도록 정리한 기준 문서입니다.

---

## 1. 최종 상태 및 표준 실행 순서

- **최종 피처 행렬:** [feature_vectors_287.json](file:///C:/Data/01_datasets/vectors/feature_vectors_287.json) — **`287`문항 × `47`차원** (`phase: "phase_2d_solving_context"`, `score`·`item_num_fullrange` 결측 `0/287`)
- **공정 전처리 행렬 & 통합 DB (`P5`):**
  - [fair_vectors_287.json](file:///C:/Data/01_datasets/vectors/fair_vectors_287.json) — **`287`문항 × `28`차원** (중복·탈락 원시 차원 제거, `CONTENT_SPEC` 12D + `FORMAT_SOLVING_SPEC` 13D + 정규화 연속형 3D, 잔존 벡터 메타포함)
  - [unified_287.db](file:///C:/Data/01_datasets/vectors/unified_287.db) — `287`문항 원천 문항(`questions`, `draft_12` 포함) + `fair_vectors` + `vector_schema` + 통합 뷰(`v_items_full`)
- **표준 재구축 명령 (Windows PowerShell):**
  ```powershell
  python c:\Data\01_datasets\vectors\build_feature_vectors_p1.py; `
  if ($?) { python c:\Data\01_datasets\vectors\merge_feature_vectors_p2a.py }; `
  if ($?) { python c:\Data\01_datasets\vectors\impute_feature_vectors_p2b.py }; `
  if ($?) { python c:\Data\01_datasets\vectors\add_solving_context_features_p2d.py }; `
  if ($?) { python c:\Data\01_datasets\vectors\run_extraction_variants_p3.py }; `
  if ($?) { python c:\Data\01_datasets\vectors\run_track_vector_analysis_p4.py }; `
  if ($?) { python c:\Data\01_datasets\vectors\build_fair_vectors_and_db_p5.py }
  ```
- **주의 (`P2C` 제외):** `add_link15_features_p2c.py`는 과거 15교육과정 물화생지 연계(`link_15_*`) 추가용이었으나, 부성취기준 교과(`sec_disc_*`) 도입 후 `disc_* | sec_disc_*`와 **99.3% 중복**됨이 확인되어 **최종 파이프라인에서 제외(보관용)**했습니다. *(단, 15통과 단원 연속성 `is_legacy_15_continuous`는 P2A에서 그대로 유지됩니다.)*

---

## 2. Python 스크립트 가이드 (`01_datasets/vectors/*.py`)

| 순서 | 파일명 | 상태 | 입력 → 출력 | 핵심 역할 |
|---|---|---|---|---|
| **P1** | [build_feature_vectors_p1.py](file:///C:/Data/01_datasets/vectors/build_feature_vectors_p1.py) | 활성 | 원천 JSON 2개 + `standards_enriched.json` → `feature_vectors_287.json` (`35`D) | 기본 35차원 생성. 주/부 대단원(`domain_oh_1..6`, `sec_domain_oh_1..6`), 주/부 교과(`disc_*`, `sec_disc_*`), 시험출처, 관측 배점·문항번호, 구조(`is_bogi_gnd`, `fig_count`, `text_char_len`) 추출. 교차교과 29문항 수동 오버라이드(`ITEM_DISC_OVERRIDE`) 포함. |
| **P2A** | [merge_feature_vectors_p2a.py](file:///C:/Data/01_datasets/vectors/merge_feature_vectors_p2a.py) | 활성 | `feature_vectors_287.json` + `format_tags_287.jsonl` → `43`D (`phase_2a_compact`) | `is_legacy_15_continuous` (`1`: 210, `0`: 77) 추가. `format_tags_287.jsonl`의 형식·원자료 8개 이진 피처(`fmt_표`, `fmt_그래프`, `is_multi_axis_graph`, `fmt_모식도`, `fmt_글`, `fmt_대화`, `mat_num_table`, `mat_rel_graph`) 병합. 원본 15D 태그는 `raw["format_15d"]`에 보존. |
| **P2B** | [impute_feature_vectors_p2b.py](file:///C:/Data/01_datasets/vectors/impute_feature_vectors_p2b.py) | 활성 | `feature_vectors_287.json` → `43`D (`phase_2b_imputed`) | `draft_12` 배점 보간(사용자 확정 오버라이드 반영) 및 G1 150·`draft_12` 전체 문항번호 Ridge(`alpha=5.0`) 보간. **보간 문항은 `score_observed=0`, `item_num_fullrange_observed=0` 유지.** |
| *P2C* | [add_link15_features_p2c.py](file:///C:/Data/01_datasets/vectors/add_link15_features_p2c.py) | **미사용** | *(보관용)* | 과거 `link_15_물/화/생/지` 추가 스크립트. `sec_disc_*`와 중복되어 실행하지 않음. |
| **P2D** | [add_solving_context_features_p2d.py](file:///C:/Data/01_datasets/vectors/add_solving_context_features_p2d.py) | 활성 | `feature_vectors_287.json` + 원천 JSON 2개 → **최종 `47`D** (`phase_2d_solving_context`) | 풀이·맥락 4차원(`has_calculation`, `is_multi_material`, `is_experiment_design`, `has_realworld_context`) 추가. |
| **P3** | [run_extraction_variants_p3.py](file:///C:/Data/01_datasets/vectors/run_extraction_variants_p3.py) | 활성 | `feature_vectors_287.json` → `extraction_variants_results.json`, `extraction_variants_full_report.md` | 공정 전처리(`build_fair_features`, `CONTENT_SPEC`, `FORMAT_SOLVING_SPEC`) 정의 및 **변이 A(6×5=30셀)**, **변이 B(트랙 선분리)**, **변이 C(2028 NN3 이동량 $\Delta v$ & 현실적 Max-Min 공백)** 실행. |
| **P4** | [run_track_vector_analysis_p4.py](file:///C:/Data/01_datasets/vectors/run_track_vector_analysis_p4.py) | 활성 | `feature_vectors_287.json` (`P3` 함수 임포트) → `track_vector_results.json`, `track_vector_report.md` | **Track 1-1(그림X, `n=50`, `k=5`)**, **Track 1-2(그림O, `n=237`, `k=7`)** 전용 군집·고배점 벡터 분리(`Cohen's d`), **Track 2(블루오션 전략 = `min_dist + 0.6 * trend_cos`)** 산출. |
| **P5** | [build_fair_vectors_and_db_p5.py](file:///C:/Data/01_datasets/vectors/build_fair_vectors_and_db_p5.py) | 활성 | `feature_vectors_287.json` + `track_vector_results.json` + 원천 JSON/DB → `fair_vectors_287.json`, `unified_287.db` | 중복·탈락 원시 차원을 제거한 **공정 28D 벡터 JSON**(`meta` + `vector_schema` 포함) 생성 및 **`draft_12` 포함 287문항 통합 SQLite DB** 구축. |
| 보조 | [build_db_visual_viewer.py](file:///C:/Data/01_datasets/vectors/build_db_visual_viewer.py) | 보조 | 원천 JSON 2개 → `db_visual_viewer_287.html` | 287문항 통합 시각 검수 뷰어 HTML 생성. |

---

## 3. 데이터 및 산출물 가이드 (`.json` / `.jsonl` / `.md`)

### 3.1 원천 입력 파일 (Read-Only)
- `kice2028_37/processed/json/v2_2_kice_2028_samples.json`: 2028 평가원 예시(25) + 초안(12) = `37`문항
- `mocks2022_250/processed/json/v2_3_mocks_2022.json`: 2022 개정 고1(150) + 고2(100) 학평 = `250`문항
- [format_tags_287.jsonl](file:///C:/Data/01_datasets/vectors/format_tags_287.jsonl): 287문항별 15차원 형식·원자료 검수 태그
- [standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json): 2022 개정 31개 성취기준 메타·루브릭

### 3.2 핵심 피처 행렬 & 통합 DB
- **[feature_vectors_287.json](file:///C:/Data/01_datasets/vectors/feature_vectors_287.json)** (원시 47D 행렬)
  - 최상위 키: `phase`, `total_items` (`287`), `vector_dim` (`47`), `vector_schema` (47개 컬럼 메타), `items` (287개 문항)
  - 각 문항(`items[i]`): `id`, `dataset` (`kice2028_37` | `mocks2022_250`), `sub_source`, `raw` (`standard_ids`, `secondary_standard_ids`, `primary_standard`, `format_15d`, 보간 로그 등), `features` (`dict[str, num]`, 47개), `vector` (`list[num]`, 47개)
- **[fair_vectors_287.json](file:///C:/Data/01_datasets/vectors/fair_vectors_287.json)** (공정 전처리 28D 행렬)
  - 중복·탈락 원시 차원(`domain_oh_*`, `sec_domain_oh_*`, `disc_*`, `sec_disc_*`, `exam_oh_*`, `link_15_*` 등)을 제거하고, `CONTENT_SPEC`(12D) + `FORMAT_SOLVING_SPEC`(13D) + 정규화 연속형(3D) = **28D** 공정 벡터와 잔존 벡터 메타(`track`, `*_observed` 게이트, `primary_standard`, `blue_ocean_score`, `vector_schema`)만 수록
- **[unified_287.db](file:///C:/Data/01_datasets/vectors/unified_287.db)** (287문항 통합 SQLite DB)
  - `questions`(287건, `draft_12` 포함), `fair_vectors`(287건, 28D 컬럼 + 메타), `vector_schema`(28행), 통합 뷰 `v_items_full` 제공

### 3.3 분석 결과 JSON & 보고서 MD
- **[extraction_variants_results.json](file:///C:/Data/01_datasets/vectors/extraction_variants_results.json)** & **[extraction_variants_full_report.md](file:///C:/Data/01_datasets/vectors/extraction_variants_full_report.md)**: `P3` 실행 결과 (변이 A 전체 30셀, 변이 B 전체 조합·배점 레버·희소 19개, 변이 C 37문항 NN3 매칭·이동량·공백 Top 15)
- **[track_vector_results.json](file:///C:/Data/01_datasets/vectors/track_vector_results.json)** & **[track_vector_report.md](file:///C:/Data/01_datasets/vectors/track_vector_report.md)**: `P4` 실행 결과 (Track 1-1 `k=5` 핫스팟, Track 1-2 `k=7` 핫스팟, Track 2 블루오션 점수 Top 12/Top 10, 모고 NN3 최원거리 2028 선도 문항 Top 10)
- *참고:* `track_deepdive_results.json`은 중간 탐색용 산출물이며, 최신 정식 결과는 `track_vector_results.json`을 사용합니다.

---

## 4. 최종 47개 피처 요약 & 공정 계산 불변 원칙

### 4.1 47개 피처 블록 구성
1. **주출제기준 (`8`):** `std_code_num`, `domain_num`, `domain_oh_1..6` (`D1` 과학의 기초 ~ `D6` 과학과 미래사회)
2. **부출제기준 (`6`):** `sec_domain_oh_1..6` (`has_secondary_std=1` 51문항 중 18문항이 주단원과 교차)
3. **주교과 (`4`):** `disc_물`, `disc_화`, `disc_생`, `disc_지`
4. **부교과 (`4`):** `sec_disc_물`, `sec_disc_화`, `sec_disc_생`, `sec_disc_지`
5. **교육과정 연계 (`3`):** `is_multi_std`, `has_secondary_std`, `is_legacy_15_continuous`
6. **시험 출처 (`3`):** `exam_oh_g1`, `exam_oh_g2`, `exam_oh_kice`
7. **배점·문항번호 (`4`):** `score`, `score_observed`, `item_num_fullrange`, `item_num_fullrange_observed`
8. **문항 구조 (`3`):** `is_bogi_gnd`, `fig_count`, `text_char_len`
9. **자료 형식 (`6`):** `fmt_표`, `fmt_그래프`, `is_multi_axis_graph`, `fmt_모식도`, `fmt_글`, `fmt_대화`
10. **원자료 성격 (`2`):** `mat_num_table`, `mat_rel_graph`
11. **풀이·맥락 (`4`):** `has_calculation`, `is_multi_material`, `is_experiment_design`, `has_realworld_context`

### 4.2 새 세션에서 유지해야 할 공정성 불변 원칙 5가지
1. **이진(`0/1`) 피처에 `StandardScaler` 금지:** 이진·원핫 피처는 `[0, 1]` 유지, 쌍/원핫 블록(`domain_fair`, `disc_fair`, `fmt_글/대화`, `fmt_그래프/다축`)은 $1/\sqrt{2}$ 가중.
2. **주/부 분리 저장 + 공정 연산:** 원본 JSON에는 `domain_oh`/`sec_domain_oh`와 `disc`/`sec_disc`를 분리 저장하고, 거리·군집 연산 시에만 `max(주, 0.5 * 부)` 후 **블록 L2 정규화**(`domain_fair_1..6`, `disc_fair_물화생지`) + `has_secondary_std` 적용.
3. **관측치 게이팅(`*_observed == 1`):** `score`와 `item_num_fullrange`의 평균·차이·효과크기 비교는 반드시 관측된 문항만 사용.
4. **연속형 정규화:** `text_char_len`, `fig_count`, `score`, `item_num_fullrange`는 연산 시 `MinMax [0, 1]` 변환(`feature_vectors_287.json`에는 원값만 저장).
5. **트랙 선분리:** 무그림 생성기 타깃(**Track 1-1**, `fig_count == 0`, `n=50`)과 시각포함 문항(**Track 1-2**, `fig_count > 0`, `n=237`)은 목적과 비용 구조가 다르므로 분리 분석 유지.
