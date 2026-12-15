# 통합과학 벡터·DB (`unified_v4_287.db`)

> **LLM 안내:** 이 폴더(`vector_toolkit/data/`)는 Read-Only DB·원천·빌드 스크립트 저장소입니다. 기출 검색·성취기준 조회·변형/융합 출제는 DB를 직접 쿼리하지 말고 상위 폴더의 [`00_README.md`](file:///C:/Data/vector_toolkit/00_README.md)와 [`llm_search.py`](file:///C:/Data/vector_toolkit/llm_search.py) CLI를 사용하세요.
>
> **원천 격리 원칙:** `vector_toolkit/data/sources/standards_enriched.json`(MOO 정본), `vector_toolkit/data/sources/drop_candidates_backup.json`(격리된 비평가 실험 소품 20건), v3 백업(`Archive/unified_v3_287_final_backup_20261214.db`), MOO 이전 성취기준 원본(`Archive/standards_pre_moo_20261215.json`)은 Read-Only 원천으로 유지합니다.

## 1. 벡터 구성 (`v4_block_abc_839d`)

| 블록 | 차원 | 슬라이스 | 원천 |
|---|---:|---|---|
| **Block A'** (내용·성취기준·교과·TF-IDF) | **820D** | `[0, 820)` | `Archive/legacy_20261215/` 이관 전 `fair_vectors_v2_287.json` (0 diff) |
| **Block B'** (자료·표상 구조 8-Enum) | **8D** | `[820, 828)` | `Archive/legacy_20261215/block_bc_audit/master_287_v3_19d.json` (Raw L2) |
| **Block C'** (풀이·추론 구조 11D) | **11D** | `[828, 839)` | `Archive/legacy_20261215/block_bc_audit/master_287_v3_19d.json` (Raw L2) |

*(런타임 결합 프리셋·19D 태그 사전·SP 라벨은 `vector_toolkit/vector_recipes.json`에서 관리합니다.)*

## 2. 산출물 및 DB 스키마

- **`build_unified_db_v4.py`**: v3 백업 DB와 `standards_enriched.json`을 읽어 `unified_v4_287.db`를 결정론적으로 빌드·검증합니다.
- **`render_standards_v4_preview.py`**: `standards` 테이블을 `corpus/curriculum/standards/preview_v4/`(31개 `.md`)로 렌더링합니다.
- **`unified_v4_287.db`** (`2,818,048 B`, v3 대비 `-46.67%`):
  - `standards` (31행, 12컬럼): 성취기준 원문·해설·탐구활동·핵심지표(`core_indicators`)·주변개념(`ring_concepts`: `core_concepts`/`context_materials`, 정수 `df` `2..5`)·시각동사(`consensus_semi_verbs`: `df` + `example_visuals[:3]`)·출제범위(`generation_scope`)·검수경계(`audit_guards`: `forbidden_items` + `material_boundaries(textbook_trap)`)
  - `questions` (287행, 14컬럼): 문항 메타·이미지 경로·정제된 `question_json`·정답·출제의도·해설 (`standard_ids_json`은 `primary_standard + secondary` 정본으로 동기화)
  - `fair_vectors` (287행, 14컬럼): `primary_standard`, `block_a/b/c_json`(Raw L2), `dci_primary`, `dci_secondary_json`, `sp_primary`, `hops`, `pat_6way`, `b_tags_json`, `cross_panel_link`, `hidden_masking`
  - `v_items_full` (287행 뷰): `questions` + `fair_vectors` + `standards.domain` 조인

## 3. 재빌드 및 검증

```powershell
python C:\Data\vector_toolkit\data\build_unified_db_v4.py
```

- 무결성: `standards=31`, `questions=287`, `fair_vectors=287`, `v_items_full=287`, `PRAGMA foreign_key_check=[]`, `integrity_check=ok`
