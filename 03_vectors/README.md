# 통합과학 벡터·DB (`v4_block_abc_839d` / `unified_v4_287.db`)

> **최종 갱신일:** 2026-12-15 (`unified_v4_287.db` 슬림 마이그레이션 및 결정론적 정제 완료 — `-39.46%`; 이전 `unified_v3_287.db`는 `Archive/unified_v3_287_final_backup_20261214.db`에 백업)  
> **원천 격리 원칙:** `02_curriculum/standards/standards_enriched.json`과 `fair_vectors_v3_287.json`은 Read-Only로 유지합니다.

## 1. 데이터 계보 및 벡터 구성 (`v3_839d`)

| 블록 | 차원 | 슬라이스 | 기본 에너지 | 원천 |
|---|---:|---|---:|---|
| **Block A'** (내용·성취기준·교과·TF-IDF) | **820D** | `[0, 820)` | 40% | `01_datasets/vectors/v2/fair_vectors_v2_287.json` (원본 그대로 보존, 0 diff) |
| **Block B'** (자료·표상 구조 8-Enum) | **8D** | `[820, 828)` | 30% | `block_bc_audit/master_287_v3_19d.json` (L2 정규화) |
| **Block C'** (풀이·추론 구조 11D) | **11D** | `[828, 839)` | 30% | `block_bc_audit/master_287_v3_19d.json` (L2 정규화) |
| **합계 (`vector`)** | **839D** | `[0, 839)` | 100% | 40:30:30 기본 결합 (`presets` 4종 지원) |

## 2. 산출물 및 DB 스키마

- **`build_unified_db_v4.py`**: `unified_v3_287.db`와 `02_curriculum/standards/standards_enriched.json`을 Read-Only로 읽어 슬림·정제된 `unified_v4_287.db`를 재현성 있게 빌드·검증합니다.
- **`render_standards_v4_preview.py`**: `unified_v4_287.db`의 `standards` 전체 잔여 필드를 `02_curriculum/standards/preview_v4/`(31개 `.md`)로 렌더링합니다.
- **`unified_v4_287.db`** (`3,198,976 B`, v3 대비 `-39.46%`):
  - `standards` (31행, 12컬럼): `standards_enriched.json` 기반 구조화 컬럼 (`raw_distill_json`·`domain_name`·`explanation_shared_with`·`achievement_levels`·`core_indicators.allowed_verbs` 제거, `example_visuals` 출판사/쪽수 접두어·괄호 정제, `depth_exceeds_boundaries.material` 말미 출판사/쪽수 괄호 제거, `textbook_exceeds_warnings`의 `publishers`/`snippet` 제거, `inquiry_activities` 문자열 리스트 평탄화, `ring_concepts` 4키 정규화)
  - `questions` (287행, 14컬럼): 상수·NULL·중복 컬럼(`item_type`, `verified`, `content_area`, `behavior_area`, `raw_text`, `source_meta_json`, `legacy_db_id`) 및 `question_json` 구형 추출 키 5종(`figure_refs`, `extraction_notes`, `question_image`, `has_figure`, `visual_grade`) 제거
  - `fair_vectors` (287행, 14컬럼): `block_a_json`, `block_b_json`, `block_c_json`만 보관하고 런타임에 `vector_recipes.json` 프리셋(`balanced 40:30:30`, `concept 60:20:20`, `structure 20:40:40`) 또는 임의 비율로 결합 (`vector_json` 1.2 MB 및 `v3_*` 빌드 찌꺼기·중복 컬럼 제거)
  - `dci_clusters` (22행), `sp_clusters` (11행), `v_items_full` (287행 뷰, `standard_domain` 포함)
- **`fair_vectors_v3_287.json`** (`7,281,287 B`): 287문항 `v3_839d` JSON 미러 (`dim_names` 및 `vector_toolkit/abc_query.py` 참조용).
- **`build_fair_vectors_and_db_v3.py`** / **`unified_v3_287.db`**: v3 레거시 빌드 스크립트 및 원본 스냅샷 (최종 백업: `Archive/unified_v3_287_final_backup_20261214.db`).

## 3. 자동 검증 결과

- **무결성:** `standards=31`, `questions=287`, `fair_vectors=287`, `v_items_full=287`, `PRAGMA foreign_key_check=[]`, `Block A' vs v2 diff = 0`
- **정규화·에너지 오차:** `max_block_norm_err = 2e-6`, `max_energy_err = 1e-6`
- **유니크 벡터 (4dp):** 전체 **287/287 (100.0%)** (`kice2028_37` 37/37, `mocks2022_250` 250/250; `A'=287`, `B'=43`, `C'=42`)

```powershell
python C:\Data\03_vectors\build_unified_db_v4.py
```
