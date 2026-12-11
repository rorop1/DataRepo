# 통합과학 v3 벡터·DB (`v3_839d` / `unified_v3_287.db`)

> **확정일:** 2026-12-12  
> **원천 격리 원칙:** `01_datasets/vectors/v2/`는 Read-Only로 유지하고, `v3/` 경로에 신규 생성했습니다.

## 1. 데이터 계보 및 벡터 구성 (`v3_839d`)

| 블록 | 차원 | 슬라이스 | 기본 에너지 | 원천 |
|---|---:|---|---:|---|
| **Block A'** (내용·성취기준·교과·TF-IDF) | **820D** | `[0, 820)` | 40% | `01_datasets/vectors/v2/fair_vectors_v2_287.json` (원본 그대로 보존, 0 diff) |
| **Block B'** (자료·표상 구조 8-Enum) | **8D** | `[820, 828)` | 30% | `block_bc_audit/master_287_v3_19d.json` (L2 정규화) |
| **Block C'** (풀이·추론 구조 11D) | **11D** | `[828, 839)` | 30% | `block_bc_audit/master_287_v3_19d.json` (L2 정규화) |
| **합계 (`vector`)** | **839D** | `[0, 839)` | 100% | 40:30:30 기본 결합 (`presets` 4종 지원) |

## 2. 산출물 및 DB 스키마

- **`build_fair_vectors_and_db_v3.py`**: `v2` DB/JSON과 `master_287_v3_19d.json`을 Read-Only로 읽어 `v3` JSON 및 SQLite DB를 재현성 있게 빌드하고 자동 검증합니다.
- **`fair_vectors_v3_287.json`** (`7,217,200 B`): 287문항 `v3_839d` JSON 미러 (`block_a`, `block_b`, `block_c`, `v3_block_b_raw`, `v3_block_c_raw`, 메타데이터 포함).
- **`unified_v3_287.db`** (`5,185,536 B`):
  - `standards` (31행), `questions` (287행): `v2`와 동일
  - `fair_vectors` (287행, 35컬럼): `v3_839d` 벡터 + `b_table`~`b_multi_panel`, `pat_6way`, `hops`, `cross_panel_link`, `hidden_masking` 인덱스 포함
  - `v_items_full` (287행 뷰): `questions ⋈ fair_vectors ⟕ standards`

## 3. 자동 검증 결과

- **무결성:** `standards=31`, `questions=287`, `fair_vectors=287`, `v_items_full=287`, `PRAGMA foreign_key_check=[]`, `Block A' vs v2 diff = 0`
- **정규화·에너지 오차:** `max_block_norm_err = 2e-6`, `max_energy_err = 1e-6`
- **유니크 벡터 (4dp):** 전체 **287/287 (100.0%)** (`kice2028_37` 37/37, `mocks2022_250` 250/250; `A'=287`, `B'=43`, `C'=42`)

```powershell
python C:\Data\01_datasets\vectors\v3\build_fair_vectors_and_db_v3.py
```
