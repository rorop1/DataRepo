# 통합과학 벡터·DB (`vector_toolkit/data/`)

- **검색 진입점:** 기출·성취기준·슬롯 검색은 상위 폴더의 `../00_README.md`와 `../llm_search.py` CLI를 사용합니다.
- **Read-Only 원천:** `sources/standards_enriched.json`(성취기준 정본), `sources/drop_candidates_backup.json`(격리 소품 20건), `Archive/unified_v3_287_final_backup_20261214.db`는 수정 없이 원천으로 유지합니다.

## 1. 벡터 구성 (`v4_block_abc_839d`)

| 블록 | 차원 | 슬라이스 | 내용 |
|---|---:|---|---|
| **Block A'** | **820D** | `[0, 820)` | 교과 내용·성취기준·TF-IDF (Raw L2) |
| **Block B'** | **8D** | `[820, 828)` | 제시자료·표상 구조 8-Enum (Raw L2) |
| **Block C'** | **11D** | `[828, 839)` | 풀이·추론 구조 11D (Raw L2) |

*(런타임 결합 프리셋·태그 사전은 `vector_toolkit/vector_recipes.json`에서 관리합니다.)*

## 2. 산출물 및 DB 스키마

- **`unified_v4_287.db`** (Read-Only SSOT):
  - `standards` (31행): 성취기준 원문·해설·탐구활동·`core_indicators`·`ring_concepts`(`textbook_count` `2..5`)·`consensus_semi_verbs`·`generation_scope`·`audit_guards`
  - `questions` (287행): 문항 메타(`q_num`, `score`, `dataset`, `exam_id`)·이미지 경로·정제된 `question_json`·정답·출제의도·해설
  - `fair_vectors` (287행): `primary_standard`, `block_a/b/c_json`, `hops`, `pat_6way`, `b_tags_json`, `cross_panel_link`, `hidden_masking` *(레거시 호환 컬럼 `dci_primary`/`sp_primary`는 `rank4_studio` 호환용으로만 보존)*
  - `v_items_full` (287행 뷰): `questions` + `fair_vectors` + `standards.domain` 조인
  - **실측 선지·오답률 테이블** (`../build_e1_e2_tables.py`):
    - `e1_choice_structure` (287행): 선지 구조(`presentation_type`, `canonical_equiv_class`, `mean_statements_per_choice`)
    - `e2_choice_observations` (2,000행) · `e2_item_metrics` (250행, Megastudy 실측 오답률) · `e2_source_diagnostics` (150행, EBSi 교차진단)
- **`slot_clusters_v1.json`** (제3축 시험지 위치·배점 사이드카, DB 독립):
  - 전범위 실측 125문항(`SLOT_01~08` 이산 컷) + 고1/시안 162문항 투영 및 연속 커널 기본값 저장.
- **빌드·렌더 스크립트:** `build_unified_db_v4.py`(DB 빌드), `render_standards_v4_preview.py`(성취기준 `.md` 31종 렌더).
- **암묵지 메모:** `tacit.md`

## 3. 재빌드

```powershell
# 1) 기반 DB 재빌드 (standards / questions / fair_vectors / v_items_full)
python vector_toolkit/data/build_unified_db_v4.py
# 2) 실측 선지·오답률 테이블 적재 (e1_choice_structure / e2_item_metrics)
python vector_toolkit/build_e1_e2_tables.py
# 3) 제3축 슬롯 사이드카 재빌드 (DB Read-Only)
python vector_toolkit/slot_eval/finalize_slot_clusters.py
```

- DB 무결성 기준: `standards=31`, `questions=287`, `fair_vectors=287`, `v_items_full=287`, `e1_choice_structure=287`, `e2_item_metrics=250`, `foreign_key_check=[]`, `integrity_check=ok`.
