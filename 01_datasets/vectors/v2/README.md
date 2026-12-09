# 통합과학 공정 벡터 v2 (`v2_67d`) & 통합 DB (`unified_v2_287.db`)

> **최종 빌드일:** 2026-12-09  
> **범위:** 평가원 2028 예시·시안(`kice2028_37`, 37문항) + 2022 개정 교육과정 고1/고2 모의고사(`mocks2022_250`, 250문항) = **총 287문항** (단독 주성취 252 + 공동 주성취 35, Block A 방안 A-1 대칭 인코딩)  
> **통합 가이드:** 피처 수식·결정론 규칙·LLM 프롬프트·DB 전체 스키마는 [UNIFIED_VECTOR_DB_GUIDE.md](file:///C:/Data/01_datasets/vectors/v2/UNIFIED_VECTOR_DB_GUIDE.md) 참조.

---

## 1. 핵심 산출물

| 파일 | 역할 |
|---|---|
| `UNIFIED_VECTOR_DB_GUIDE.md` | **통합 가이드:** DB 전체 스키마, 결정론 판정 수식, LLM 프롬프트·검증기, 검색 API 총정리 |
| `SPEC_v2.md` | `v2_67d` 블록 설계, 차원 정의, 감쇠 가중치 및 SQL 메타데이터 명세 |
| `tag_format_v2.py` | Block B 자료 형식 LLM 태거 (`BareLM` `agy acp`, `ask_json`+`validator`, 병렬 `concurrency=4`) |
| `format_tags_v2_287.jsonl` | 최종 287문항 Block B 태그 (36배치 병렬 86.4s, errors=0, throttles=0) |
| `audit_format_v2.py` / `audit_format_v2_287.json` | Block B 결정론 감사 + LOFO + v1↔v2 비교 리포트 (실제 오탐 0건) |
| `tag_solving_mechanisms_v2.py` | Block C 14D 풀이 메커니즘 LLM 태거 (`BareLM` `agy acp`, `ask_json`+`validator`, 병렬 `concurrency=4`) |
| `solving_tags_v2_287.jsonl` | 클린 프롬프트 단일 패스 최종 287문항 Block C 14D 태그 |
| `audit_tags_v2.py` / `audit_report_v2_287_clean.json` | Block C 룰 기반 + k-NN 교차 검증 감사 스크립트 및 최종 감사 리포트 |
| `build_fair_vectors_and_db_v2.py` | `v2_67d` 벡터 JSON 및 `unified_v2_287.db` 빌더 + `search_knn` / `search_by_spec` 검색 API (`STD_TO_DISC` 폴백·`2-03` 결정론 활성화 포함) |
| `fair_vectors_v2_287.json` | 287문항 `v2_67d` 벡터 및 블록별 단위벡터(`block_a` 42D, `block_b` 11D, `block_c` 14D) JSON |
| `unified_v2_287.db` | 287문항 통합 SQLite DB (`standards`, `questions`, `fair_vectors` 46컬럼, `v_items_full`) |

---

## 2. `v2_67d` 벡터 스키마 (67차원, 블록별 L2 정규화)

저장된 67D `vector`는 각 블록을 L2 정규화한 뒤 기본 에너지 비율 **40% : 30% : 30%**(`sqrt(0.4)`, `sqrt(0.3)`, `sqrt(0.3)`)로 결합한 벡터입니다. 쿼리 시에는 `block_a`, `block_b`, `block_c`를 이용해 프리셋별 가중 코사인 유사도를 동적으로 계산합니다.

| 블록 | 슬라이스 | 차원 | 기본 에너지 | 구성 차원 |
|---|---|---:|---:|---|
| **Block A (`content`)** | `[0:42]` | 42D | 40% | 3단 계층 인코딩 (`50:25:25`): 공식 성취기준 31D (`primary=1.0, secondary=0.5`, 50%) + `domain_fair_1..6` 6D (25%) + `disc_fair_물/화/생/지/2-03` 5D (25%, `2-03` 결정론 자동 활성화) |
| **Block B (`format`)** | `[42:53]` | 11D | 30% | `(fmt_table_grp, fmt_table_numeric_grp)`(75:25 비대칭 그룹 에너지 1.0), `(fmt_graph_grp, fmt_graph_complex_grp)`(50:50 그룹 에너지 1.0), `fmt_exp_setup`(1.0), `fmt_model_spatial`(1.0), `fmt_photo_illust`(1.0), `fmt_process_schema`(1.0), `fmt_passage_d`($1/\sqrt{2}$), `fmt_dialogue`(1.0), `has_same_type_multi_panel_d`($1/\sqrt{2}$) |
| **Block C (`solving`)** | `[53:67]` | 14D | 30% | `BalInd` 균형 가중치: `primary_pattern_4way` one-hot 4D(0.85), `solve_multi_synthesis`(독립, $1/\sqrt{2}$), `reasoning_hops` 3-way one-hot 3D($1/\sqrt{2}$), `demand_quant_compare_d`/`demand_causal_predict_d` 2D(독립, 0.60), 4종 미지수 비선형 카운트(`unk_*_nl_d`, `0→0, 1→0.5, 2→0.8, 3+→1.0`, 이중 감쇠 제거 1.0) 4D |

---

## 3. 검색 API 사용 예시

```python
from pathlib import Path
import sys
sys.path.insert(0, r"C:\Data\01_datasets\vectors\v2")
from build_fair_vectors_and_db_v2 import search_knn, search_by_spec

db = Path(r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db")

# 1) 기존 문항 기준 유사 문항 검색 (프리셋: default / same_std_variant / cross_unit_structure / solving_only)
hits = search_knn(db, "kice-2028-sample-04", top_k=3, preset="default")

# 2) 가상 출제 스펙 기반 soft-fallback 검색 + 평가원 최소 1건 보장 + SQL 메타 필터
spec = {
    "primary_standard": "10통과1-02-01",
    "formats": ["table", "model_spatial"],
    "has_same_type_multi_panel": 1,
    "primary_pattern_4way": "quant_calc",
    "solve_multi_synthesis": 1,
    "reasoning_hops": 3,
    "demand_quant_compare": 1,
    "demand_causal_predict": 0,
    "unk_entity_cnt": 2,
    "unk_value_cnt": 1,
    "unk_axis_cond_cnt": 0,
    "unk_relation_cnt": 0,
}
hits = search_by_spec(
    db, spec, top_k=3, preset="default",
    where_sql="is_bogi_gnd = 1 AND is_students_choice = 0",
    ensure_kice_min=1,
)
```

---

## 4. 최종 검증 요약 (2026-12-09, `v2_67d`)

- **DB 무결성:** `standards=31`, `questions=287` (단독 252 + 공동 주성취 35, 방안 A-1), `fair_vectors=287` (46컬럼), `v_items_full=287`, `PRAGMA foreign_key_check=[]`
- **블록 에너지 비중 (전 287문항):** Block A `42D` **0.4000** (`std 0.50 : dom 0.25 : disc 0.25`) / Block B `11D` **0.3000** / Block C `14D` **0.3000** / Total `67D` **1.0000** (영벡터 **0건**)
- **유니크 벡터 비율 (소수점 4자리):** 전체 **272/287 (94.8%)**, `kice2028_37` **37/37 (100.0%)**, `mocks2022_250` **235/250 (94.0%)** *(Block A 고유 패턴 **90**, Block B **58**, Block C **133**)*
- **3-Block 직교성:** `r(A,B) = +0.1378`, `r(B,C) = +0.1154`, `r(A,C) = +0.1399`
- **Block A 41D 지표 (N=287):**
  - 기존 11D 대비 고유 패턴 `56→80 (+42.9%)`, 유효 패턴($2^H$) `26.8→49.9 (+86.2%)`, $H_n$ `0.5811→0.6909`, Top-1 `26→14`, 완전충돌률 `5.05%→2.34%`, `Eff.Rank 20.08/41`, **서로 다른 성취기준 오충돌률 `53.3%→0.0%`**
  - 거리 계층: 동일 성취(`0.980`) → 동일 대단원·교과 타 성취(`0.484`) → 대단원만(`0.250`) / 교과만(`0.234`) → 무관(`0.000`)
- **Block B 11D 감사·통계 지표 (N=287):**
  - Old 7D → 10D → 11D (`75:25` 표 그룹 정규화): 고유 패턴 `31→51→58`, $H_n$ `0.4564→0.5875→0.6131`, 완전충돌률 `13.20%→5.34%→4.73%`, `Eff.Rank 7.84/11`, `Unsup Sil(k=8) 0.606`, `table 98.7%`·`multi_panel 93.2%`·`num_tbl 94.6%` 순도 확보
  - 결정론 감사 실제 오탐 **0건**, `has_figure=False` 시각 누출 **0건**
- **Block C 14D (`BalInd`) 감사·통계 지표 (N=287):**
  - 태그 감사: 전체 플래그 `152→139`, `KNN_BLOCKC_COS_DROP` `60→43 (-28%)`, `R_TEXT_COMPARE_MISSED` `2→0`, 실질 그룹핑 오류 `0건`
  - 가중치 리밸런싱(`BalInd`): `Eff.Rank 6.97→7.54/14`, `unk` 에너지 `8.0%→16.7%`, 4대 킬러 꼬리 에너지(`hops3`+`unk3`) `4.1%→7.2%` (1.8배), `tier` 순도 `60.3%→65.9%` 개선과 동시에 비지도 클러스터링(`Sil 0.564`)·`pat(99.7%)`·`syn(91.6%)`·`dq(90.9%)` 보존

---

## 5. 재빌드 및 감사 명령 (PowerShell)

```powershell
# Block A/B/C 통합 벡터·DB 재빌드 (~1초)
python C:\Data\01_datasets\vectors\v2\build_fair_vectors_and_db_v2.py

# Block B 10D 태그 감사 리포트 재생성
python C:\Data\01_datasets\vectors\v2\audit_format_v2.py

# Block C 14D 태그 감사 리포트 재생성
python C:\Data\01_datasets\vectors\v2\audit_tags_v2.py --tags C:\Data\01_datasets\vectors\v2\solving_tags_v2_287.jsonl --out-json C:\Data\01_datasets\vectors\v2\audit_report_v2_287_clean.json --top-n 15
```
