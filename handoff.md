# 세션 인계서 (`handoff.md`)

> **작성일:** 2026-12-08  
> **현재 단계:** `01_datasets/vectors/` 이관 + 공정 전처리 `28D` JSON(`fair_vectors_287.json`) + `287`문항 통합 SQLite DB(`unified_287.db`) 구축 완료

---

## 1. 이번 세션에서 완료한 작업

1. **벡터 자산 일괄 이관 ([01_datasets/vectors/](file:///C:/Data/01_datasets/vectors))**
   - 기존 `01_datasets/` 루트에 흩어져 있던 `P1~P4` 파이프라인 스크립트, [vectorguide.md](file:///C:/Data/01_datasets/vectors/vectorguide.md), 분석 결과(`.json`/`.md`), [feature_vectors_287.json](file:///C:/Data/01_datasets/vectors/feature_vectors_287.json), [format_tags_287.jsonl](file:///C:/Data/01_datasets/vectors/format_tags_287.jsonl), 시각화 HTML(`db_visual_viewer_287.html`, `c_grade_visual_review.html`) 18개 파일을 모두 `01_datasets/vectors/`로 이동하고 내부 경로를 수정했습니다.
   - 원천 데이터셋 JSON/DB(`kice2028_37/`, `mocks2022_250/`)는 **Read-Only**로 제자리에 보존했습니다.

2. **공정 전처리 28D JSON 생성 ([fair_vectors_287.json](file:///C:/Data/01_datasets/vectors/fair_vectors_287.json))**
   - [build_fair_vectors_and_db_p5.py](file:///C:/Data/01_datasets/vectors/build_fair_vectors_and_db_p5.py)에서 `P3`의 `build_fair_features`, `CONTENT_SPEC`(12D), `FORMAT_SOLVING_SPEC`(13D) 및 정규화 연속형(3D)을 결합해 **28차원 공정 벡터**를 추출했습니다.
   - 중복·탈락된 원시 차원(`domain_oh_1..6`, `sec_domain_oh_1..6`, `disc_*`, `sec_disc_*`, `exam_oh_*`, `std_code_num`, `domain_num`, `is_multi_std`, 원시 `fig_count`/`text_char_len`/`score`/`item_num_fullrange`, `link_15_*`)은 제거했습니다.
   - 최상위 `vector_schema`(28개 차원 메타) 및 문항별 `meta`(`track`, `has_fig`, `primary_standard`, `score_observed`, `item_num_fullrange_observed` 등)만 보존했습니다.

3. **287문항 통합 SQLite DB 구축 ([unified_287.db](file:///C:/Data/01_datasets/vectors/unified_287.db))**
   - 기존 DB 2개(`pilot_kice25.db` 25건, `mocks250.db` 250건)에 빠져 있던 `draft_12`(12건)를 포함해 **287문항 전원**을 통합했습니다 (`legacy_db_id` 275건 연결, `draft_12` 12건은 JSON 원천 수록).
   - 테이블/뷰 구성:
     - `questions` (287건): 원천 문항 JSON(`question_json`, `answer_json`, `intent`, `explanation`, `standard_ids_json` 등) + 레거시 DB 메타(`legacy_db_id`, `image_path`, `raw_text`)
     - `fair_vectors` (287건): 28D 공정 벡터 개별 `REAL` 컬럼 + `track` (`track_1_1_no_fig` 50건 / `track_1_2_with_fig` 237건) + `*_observed` 게이트 + `vector_json`
     - `vector_schema` (28건): 각 차원의 `dim_index`, `name`, `block`, `weight`, `scaling`, `description`
     - `v_items_full` (VIEW): `questions`와 `fair_vectors`를 `id`로 조인한 통합 조회 뷰

---

## 2. 코드·LLM 파이프라인 연동 시 주의사항

1. **관측치 게이팅 준수:** `score_norm` / `raw_score` 및 `item_num_fullrange_norm` / `raw_item_num_fullrange`로 난이도·배점 분석이나 필터링을 할 때는 반드시 `score_observed = 1` 또는 `item_num_fullrange_observed = 1` 조건을 걸어야 합니다 (`draft_12`와 고1 150문항의 보간치 혼입 방지).
2. **트랙 선분리 유지:** 무그림 저비용 생성기(**Track 1-1**, `track = 'track_1_1_no_fig'`, `n=50`)와 시각자료 포함 문항(**Track 1-2**, `track = 'track_1_2_with_fig'`, `n=237`)은 분리해서 참조합니다.
3. **공정 가중치 반영 완료:** `fair_vectors_287.json`과 `unified_287.db`의 28D 값은 이미 `1/√2` 블록 가중치 및 `MinMax [0, 1]` 스케일링이 적용된 값이므로 추가 스케일링 없이 유클리드/코사인 거리 계산에 바로 사용할 수 있습니다.

---

## 3. 표준 재구축 명령 (Windows PowerShell)

```powershell
python c:\Data\01_datasets\vectors\build_feature_vectors_p1.py; `
if ($?) { python c:\Data\01_datasets\vectors\merge_feature_vectors_p2a.py }; `
if ($?) { python c:\Data\01_datasets\vectors\impute_feature_vectors_p2b.py }; `
if ($?) { python c:\Data\01_datasets\vectors\add_solving_context_features_p2d.py }; `
if ($?) { python c:\Data\01_datasets\vectors\run_extraction_variants_p3.py }; `
if ($?) { python c:\Data\01_datasets\vectors\run_track_vector_analysis_p4.py }; `
if ($?) { python c:\Data\01_datasets\vectors\build_fair_vectors_and_db_p5.py }
```

---

## 4. 다음 세션 우선 작업

1. **Track 1-1(무그림 저비용 문항 생성기) 프로토타입 구현:** `unified_287.db`의 `v_items_full`에서 `track = 'track_1_1_no_fig'` 레퍼런스 문항과 `02_curriculum/standards/standards_enriched.json` 루브릭을 결합해 타깃 벡터 기반 생성 파이프라인 구축.
2. **Track 1-2 / Track 2(2028 트렌드·블루오션) 타깃 선정 및 검색기 연결:** [track_vector_report.md](file:///C:/Data/01_datasets/vectors/track_vector_report.md)의 블루오션 조합을 타깃 스펙으로 변환해 `fair_vectors` 기반 최근접 레퍼런스(`k`-NN) 검색기 작성.
