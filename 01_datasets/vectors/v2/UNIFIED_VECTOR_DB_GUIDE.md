# 통합과학 v2 벡터·태그·DB 통합 가이드 (`v2_67d` / `unified_v2_287.db`)

> **최종 업데이트:** 2026-12-09  
> **대상 DB / 벡터:** [unified_v2_287.db](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db), [fair_vectors_v2_287.json](file:///C:/Data/01_datasets/vectors/v2/fair_vectors_v2_287.json) (`v2_67d`, 총 287문항 = 평가원 37 + 고2 학평 100 + 고1 학평 150)  
> **목적:** DB의 모든 테이블·컬럼, Block A·B·C 피처 산출 수식, 결정론 판정 규칙, LLM 태깅 프롬프트 및 하드 검증기, 검색 API 동작 방식을 소스코드·프롬프트 인용과 함께 한 문서에 통합 정리합니다.

---

## 1. 전체 데이터 계보 (Data Lineage)

```mermaid
flowchart LR
    S1["v2_2_kice_2028_samples.json (37)<br/>v2_3_mocks_2022.json (250)"] --> V1["v1 피처/DB<br/>feature_vectors_287.json<br/>unified_287.db"]
    ST["standards_enriched.json (31)"] --> V1
    V1 --> TB["tag_format_v2.py (BareLM)<br/>→ format_tags_v2_287.jsonl"]
    V1 --> TC["tag_solving_mechanisms_v2.py (BareLM)<br/>→ solving_tags_v2_287.jsonl"]
    V1 --> BLD["build_fair_vectors_and_db_v2.py"]
    TB --> BLD
    TC --> BLD
    BLD --> OUT["unified_v2_287.db<br/>fair_vectors_v2_287.json (v2_67d)"]
```

- **원천 문항 데이터 (공동 주성취 35문항 보존 + Block A 방안 A-1 대칭 인코딩):** [v2_2_kice_2028_samples.json](file:///C:/Data/01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json), [v2_3_mocks_2022.json](file:///C:/Data/01_datasets/mocks2022_250/processed/json/v2_3_mocks_2022.json)
- **교육과정 루브릭:** [standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json) (31개 성취기준)
- **최종 빌더 및 검색 API:** [build_fair_vectors_and_db_v2.py](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py)

---

## 2. `unified_v2_287.db` 전체 스키마 사전

DB에는 테이블 3개와 통합 뷰 1개가 있습니다.

| 객체 | 행 수 | 역할 |
|---|---:|---|
| `standards` | 31 | 2022 개정 통합과학 1·2 공식 성취기준 + `core_indicators_json`, `ring_concepts_json`, `generation_scope_json`, `audit_guards_json` |
| `questions` | 287 | 문항 원문(`question_json`), `dataset`, `sub_source`, `standard_ids_json`(주성취 1~2개; 공동 주성취 35문항 포함), `secondary_standard_ids_json`(부성취), `intent`, `explanation` |
| `fair_vectors` | 287 | `v2_67d` 벡터(`vector_json`, `block_a_json`, `block_b_json`, `block_c_json`) + SQL 필터/분석용 메타데이터 **총 46개 컬럼** |
| `v_items_full` (View) | 287 | `questions ⋈ fair_vectors ⟕ standards` 통합 조회 뷰 |

### `fair_vectors` 46개 컬럼 전체 분류 (벡터 포함 vs SQL 전용)

| 영역 | 컬럼 목록 | 산출 주체 | 벡터 포함 여부 |
|---|---|---|---|
| **식별·벡터 (10)** | `id`, `dataset`, `primary_standard`, `domain_num`, `has_secondary_std`, `vector_schema` (`v2_67d`), `vector_json` (67D), `block_a_json` (42D), `block_b_json` (11D), `block_c_json` (14D) | 결정론 (Python) | `vector_json` / `block_*_json` 자체가 벡터; 나머지 메타는 SQL 전용 |
| **시각·자료 메타 (18)** | `has_figure`, `visual_grade`, `figure_count`, `fmt_table`, `fmt_graph`, `fmt_graph_complex`, `fmt_exp_setup`, `fmt_model_spatial`, `fmt_photo_illust`, `fmt_process_schema`, `fmt_passage`, `fmt_dialogue`, `panel_count`, `is_multi_panel`, `has_same_type_multi_panel`, `is_numeric_table`, `materials_list_json`, `format_reason` | LLM(`materials_list`) → Python 결정론 파생 | `block_b_json`에 그룹정규화·감쇠 인코딩 반영 (`has_figure`, `visual_grade`, `figure_count`, `panel_count`, `is_multi_panel`, `materials_list_json`, `format_reason`은 SQL 전용) |
| **선지 형식 메타 (3)** | `is_bogi_gnd`, `is_students_choice`, `choice_format_cat` | 결정론 (Python) | **SQL 전용** (벡터 0% — 준상수 축 편향 방지) |
| **풀이·은닉 메타 (15)** | `primary_pattern_4way`, `solve_multi_synthesis`, `reasoning_hops`, `demand_quant_compare`, `demand_causal_predict`, `masking_mode`, `puzzle_tier`, `unk_entity_cnt`, `unk_value_cnt`, `unk_axis_cond_cnt`, `unk_relation_cnt`, `unk_diversity_norm`, `matching_strength`, `unk_details_json`, `solving_reason` | LLM(6개 기준) → Python 결정론 파생 | `block_c_json`에 `BalInd` 가중치로 반영 (`masking_mode`, `puzzle_tier`, `unk_diversity_norm`, `matching_strength`, `unk_details_json`, `solving_reason`은 SQL 전용) |

---

## 3. Block A (`content`, 42D, 기본 에너지 40%) — 100% 결정론 규칙

소스: [build_fair_vectors_and_db_v2.py](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py#L48-L215), [build_feature_vectors_p1.py](file:///C:/Data/01_datasets/vectors/old/build_feature_vectors_p1.py#L21-L86)

### 3.1 3단 계층 인코딩 수식 (`50 : 25 : 25`)
`encode_block_a`는 3개 하위블록을 각각 독립 L2 정규화한 뒤 $\sqrt{0.50}, \sqrt{0.25}, \sqrt{0.25}$를 곱해 결합하고 최종 L2 정규화합니다:

1. **성취기준 계층 (`std_10통과*`, 31D, 에너지 50%):**
   - `questions.standard_ids_json` 내 모든 주성취기준 각각 = `1.0`, 부성취기준(`secondary_standard_ids`) 각각 = `0.5` (`max` 상한 `1.0`).
   - 단독 주성취 1개 + 부성취 $k$개면 원시 제곱합 $1 + 0.25k$ → 주:부 값 비율은 항상 **2:1** (에너지 4:1).
2. **대단원 계층 (`domain_fair_1..6`, 6D, 에너지 25%):**
   - `10통과1-01→1`, `1-02→2`, `1-03→3`, `2-01→4`, `2-02→5`, `2-03→6`.
   - 모든 주성취기준의 대단원(`1.0`) + 부성취기준의 대단원(`0.5`)을 합산 (`(1.0 if i in prim_doms else 0.0) + (0.5 if i in sec_doms else 0.0)`).
3. **교과 계층 (`disc_fair_물/화/생/지/2-03`, 5D, 에너지 25%):**
   - `disc_raw[d] = disc[d] + 0.5 * sec_disc[d]` (`sec_disc`는 중복 제거된 0/1 이진).
   - **결정론적 `2-03` 태그 규칙:** `standard_ids_json` 중 하나라도 `"10통과2-03"`으로 시작하면 주(`1.0`), `secondary_standard_ids` 중 하나라도 `"10통과2-03"`으로 시작하면 부(`0.5`)가 자동 활성화됩니다 (`p_is_203 + 0.5 * s_is_203`).
   - 주성취와 부성취가 같은 대단원/교과에 겹치면 원시값이 `1.0 + 0.5 = 1.5`가 되며, 타 대단원/교과 부성취가 함께 있을 때 `3:1` 비율로 주 쪽 비중이 자연스럽게 강화됩니다.

### 3.2 공동 주성취기준 처리 규칙 — 방안 A-1 대칭 인코딩 (2026-12-09 확정)
- 287문항 중 **35문항**(평가원 11 + 고2 16 + 고1 8)은 2개의 성취기준이 대등하게 융합된 공동 주성취 문항(`len(standard_ids) == 2`)입니다.
- **방안 A-1 (Block A 3계층 대칭 인코딩):** `build_fair_vectors_and_db_v2.py`는 `standard_ids_json`의 **모든 주성취기준(`p0`, `p1`)을 31D 성취기준·6D 대단원·5D 교과 3계층 전체에 대칭 가중치 `1.0`**으로 반영하며, `encode_spec_to_blocks`도 `primary_standards`(복수 리스트) 쿼리를 지원합니다.
- **SQL 조회 주의:** `fair_vectors.primary_standard` 컬럼은 FK 편의를 위해 첫 번째 코드(`standard_ids[0]`)만 대표 저장하므로, 특정 성취기준의 전체 주성취 문항을 조회할 때는 반드시 `questions.standard_ids_json`을 파싱하거나 `LIKE '%"10통과..."%'`로 필터링합니다.

### 3.3 성취기준별 기본 교과 매핑 (`STD_TO_DISC`) 및 문항별 오버라이드
- **표준 매핑 (`build_fair_vectors_and_db_v2.py` & `build_feature_vectors_p1.py` 동일):**
  - **물:** `1-01-01~04`, `1-02-06`, `1-03-03~04`, `2-02-04~06`
  - **화:** `1-02-03~04`, `2-01-03~05`
  - **생:** `1-03-05~06`, `2-01-02`, `2-02-01~02`
  - **지:** `1-02-01~02`, `1-03-01~02`, `2-01-01`, `2-02-03`
  - **교차·미래사회 단원:** `1-02-05` (`지, 생` — 문항별 규산염/생명체 오버라이드), **`2-03-01` (`생, 2-03`)**, **`2-03-02` (`2-03`, 기출 5문항은 기상 `지`·태양광 `물,지` 오버라이드 병기)**, **`2-03-03` (`2-03`)**, **`2-03-04` (`2-03`)**
- **주/부 분리 구조:** `feature_vectors_287.json`에서 주 교과(`disc_*`)와 부 교과(`sec_disc_*`)가 별도 필드로 저장되며, `search_by_spec` 쿼리에서도 `spec["disciplines"]`(주)와 `spec["secondary_disciplines"]`(부)를 분리해 받습니다(생략 시 `STD_TO_DISC` 자동 폴백 + `2-03` 결정론 자동 추가).

---

## 4. Block B (`format`, 11D, 기본 에너지 30%) — LLM List-First + 결정론 파생

소스: [tag_format_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_format_v2.py#L63-L310), [build_fair_vectors_and_db_v2.py](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py#L183-L233)

### 4.1 LLM 판정 단계 (`BareLM`, `gemini-4-hydrogen-low`, `concurrency=4`)
- **입력 전처리 (`format_item_for_prompt`):** 발문(`stem`), 정제된 제시자료(`_format_stimuli_plain` — raw JSON `"kind": "passage"` 메타키 제거), `figure_description`, `has_figure`, `figure_count`를 **절단 없이** 전달. 앵커 드리프트 방지를 위해 `kice2028_37`과 `mocks2022_250`을 고정 시드로 균등 인터리브 셔플해 배치(8문항) 처리.
- **실제 프롬프트 핵심 기준 (`PROMPT_FORMAT_V2`, [tag_format_v2.py#L66-L85](file:///C:/Data/01_datasets/vectors/v2/tag_format_v2.py#L66-L85)):**
  > - **[기준 1: List-First `materials_list`]** 발문, `[실험 과정]`·`[탐구 과정]` 절차, 짧은 보조 조건을 제외한 독립 제시자료 블록만 순서대로 나열. `(가), (나), (다)` 패널이나 서로 독립된 자료는 각각 개별 원소로 분리. `has_figure=False`이면 텍스트 유형(`table`, `passage`, `dialogue`)만 사용.
  > - **[기준 2: 8개 자료 유형 `type`]**
  >   - `table`: 행과 열로 수치·성질·조건·O/X·분류 결과를 정리한 표
  >   - `graph`: 좌표축·막대·원·띠·산점도 등으로 변수 간 양적 관계나 비율 분포를 나타낸 자료
  >   - `exp_setup`: 비커·시험관·회로·코일·진단 키트 등 실험 수행과 변인 조작 구성을 묘사한 실험 장치도
  >   - `model_spatial`: 단면도·지도·분포도·선 스펙트럼, 원자·이온·세포·DNA 모형, 물체 운동·충돌 궤적 등 과학적 구조·공간·운동 모식도
  >   - `photo_illust`: 생물·암석·풍경 사진, 일상 기기·교통수단 외형, 현장 인물 등 실물 사진·삽화
  >   - `process_schema`: 물질 순환, 에너지 전환, 먹이사슬, 유전정보 흐름, 반응 단계 등 화살표 기반 흐름·상호작용 도식
  >   - `passage`: 실험·탐구 절차와 별개로 과학 기사·자연 사례·원리 해설을 문단으로 서술한 읽기 지문
  >   - `dialogue`: 학생 토론, 교사-학생 문답, 발표·채팅 등 발화로 구성된 대화 자료
  > - **[기준 3: 세부 속성]** `is_complex_graph` (이중 세로축 또는 2개 이상 곡선·계열 비교 시 `1`), `is_numeric_table` (물리량·측정값·비율·개수 등 수치가 핵심이면 `1`).
- **하드 검증기 (`_validate`, [tag_format_v2.py#L230-L275](file:///C:/Data/01_datasets/vectors/v2/tag_format_v2.py#L230-L275)):**
  - `materials_list` 비어 있으면 실패, `type ∉ VALID_TYPES` 실패, 비그래프에 `is_complex_graph=1` 또는 비표에 `is_numeric_table=1` 실패, **`has_figure == False`인데 시각 유형 5종(`graph`, `exp_setup`, `model_spatial`, `photo_illust`, `process_schema`) 출력 시 즉시 실패** 후 `[FORMAT CORRECTION]` 재시도.

### 4.2 Python 결정론 파생 & 11D 벡터 인코딩 (`encode_block_b`)
- `materials_list`로부터 `fmt_*` 9개 이진 플래그, `panel_count = len(mlist)`, `is_multi_panel = int(panel_count >= 2)`, `is_numeric_table`, `has_same_type_multi_panel` (**시각·표 6종** 중 동일 `type`이 2회 이상 등장할 때만 `1`, `passage`/`dialogue` 단독 중복 제외)을 결정론 계산.
- **11D 원시 벡터 구성 후 L2 정규화:**
  - **표 그룹 (2D, 그룹 합 에너지 `1.0`, 75:25 비대칭):** 정성 표 `(1.0, 0.0)`, 수치 표 `(\sqrt{0.75}, 0.5)`, 없음 `(0.0, 0.0)`
  - **그래프 그룹 (2D, 그룹 합 에너지 `1.0`, 50:50):** 단순 그래프 `(1.0, 0.0)`, 복합 그래프 `(1/\sqrt{2}, 1/\sqrt{2})`, 없음 `(0.0, 0.0)`
  - **시각·도식 4종 + 대화 (5D):** `fmt_exp_setup`, `fmt_model_spatial`, `fmt_photo_illust`, `fmt_process_schema`, `fmt_dialogue` → 각 `1.0`
  - **감쇠 2종 (2D):** `fmt_passage_d`, `has_same_type_multi_panel_d` → 각 $1/\sqrt{2}$

---

## 5. Block C (`solving`, 14D, 기본 에너지 30%, `BalInd`) — LLM List-First + 결정론 파생

소스: [tag_solving_mechanisms_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py#L39-L320), [build_fair_vectors_and_db_v2.py](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py#L235-L267)

### 5.1 LLM 판정 단계 (`BareLM`, `gemini-4-hydrogen-low`, `concurrency=4`)
- **입력 (`format_item_for_prompt`):** 발문, 정제 제시자료, 도식묘사, 보기(`bogi`), 선지(`choices`), 출제의도(`intent`), 해설(`explanation`) 전체를 절단 없이 전달.
- **실제 프롬프트 핵심 기준 (`PROMPT_V2`, [tag_solving_mechanisms_v2.py#L42-L78](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py#L42-L78)):**
  > - **[기준 1: 주 풀이유형 `primary_pattern_4way`]** (병목이 되는 핵심 사고 1개 선택)
  >   - `concept`: 교과 개념·원리·성질 확인, 분류, 사례 적용
  >   - `data_trend`: 표·그래프·모식도·지문에서 값의 증감, 대소·간격 변화, 경향성, 조건·순서 추론
  >   - `quant_calc`: 사칙연산·비율·공식 대입·방정식 계산으로 수치나 대상 역산
  >   - `inquiry_control`: 가설 검증, 대조군 설정, 조작·통제변인 판단, 실험 설계·측정 타당성 평가
  > - **[기준 2: `solve_multi_synthesis` (0/1)]** 서로 다른 정보를 담은 2개 이상의 독립 자료를 교차 연결해야 선지 판단 가능하면 `1`.
  > - **[기준 3: `reasoning_hops` (1/2/3)]** `1`=직접 확인·대조, `2`=자료 해석→원리 연결 또는 1회 변환·매칭, `3`=복수 조건 연쇄 역추론·매칭+계산·연립 계산 *(은닉 여부와 독립 판정)*.
  > - **[기준 4: 선지 요구 사고 (`demand_quant_compare`, `demand_causal_predict`)]** `<보기>` 진술, 학생 대화 발화, 5지선다 전체를 동일하게 검토. 대소·비율·순서·수치 간격 판별이면 `demand_quant_compare=1`, 원인-결과 논증·조건 변화 예측이면 `demand_causal_predict=1`.
  > - **[기준 5: List-First 은닉 항목 `unk_details`]** 풀이 전에는 알 수 없고 풀이를 통해 특정해야 하는 미지 항목만 1개당 원소 1개씩 개별 분리하여 4종 중 1개에 배정: `entity`(개체·개념 정체), `value`(수치·정량값), `axis_cond`(축·조건·시기), `relation`(가설·과정·정성 결론).
  > - **[기준 6: `masking_mode`]** `unk_details` 완성 후 선택: `none`(모두 비어 있을 때만), `matching`(유한 후보군 짝짓기), `open`(개방형 역추론·계산), `hybrid`(결합).
- **하드 검증기 (`_validate`, [tag_solving_mechanisms_v2.py#L236-L280](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py#L236-L280)):**
  - `unk_details` 중복 제거(`dedup_list`) 후 **`(total_unk == 0) == (masking_mode == "none")`** 불변식 강제.

### 5.2 Python 결정론 파생 & 14D `BalInd` 벡터 인코딩 (`encode_block_c`)
- **SQL 파생 메타:**
  - `unk_*_cnt = len(unk_details[k])`, `unk_diversity_norm = active_kinds / 4.0`
  - `matching_strength`: `hybrid→1.0`, `matching→0.5`, 그 외 `0.0`
  - **`derive_puzzle_tier`** ([tag_solving_mechanisms_v2.py#L114-L125](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py#L114-L125)):
    - `total == 0` → `L0_공개`
    - `active_kinds >= 2 or mode == "hybrid"` → `L3_복합연쇄`
    - `total >= 3 or (total >= 2 and mode == "matching")` → `L2_다중은닉`
    - 그 외 (`total == 1` 또는 `total == 2 & open`) → `L1_단일은닉`
- **14D `BalInd` 원시 벡터 구성 후 L2 정규화:**
  - `primary_pattern_4way` one-hot (4D): **`0.85`**
  - `solve_multi_synthesis` (1D): **$1/\sqrt{2}$**
  - `reasoning_hops` one-hot (`1/2/3`, 3D): **$1/\sqrt{2}$**
  - `demand_quant_compare_d`, `demand_causal_predict_d` (2D): 각 **`0.60`**
  - `unk_*_nl_d` (4D): `nonlinear_scale(cnt)` (`0→0.0, 1→0.50, 2→0.80, 3+→1.00`, 이중 감쇠 제거)

---

## 6. 선지 형식 메타데이터 (`classify_choice_format`, SQL 전용 · 결정론 100%)

소스: [build_fair_vectors_and_db_v2.py#L485-L504](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py#L485-L504)

```python
is_bogi = int(bool(q.get("bogi")))
is_stu = int(
    (not is_bogi)
    and (
        "옳은 학생" in stem
        or "A, B, C" in ch_str
        or "학생 A" in ch_str
    )
)
# choice_format_cat:
#   bogi_gnd_only | students_choice_only | single_5choice_other
```

---

## 7. 결합 벡터 & 쿼리 타임 검색 API

소스: [build_fair_vectors_and_db_v2.py#L105-L110](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py#L105-L110), [L798-L875](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py#L798-L875)

- **결합 공식 (`combine_blocks`):** 독립 정규화된 `(va, vb, vc)`에 $(\sqrt{w_A}, \sqrt{w_B}, \sqrt{w_C})$를 곱해 67D로 이어 붙임.
- **내장 프리셋 (`PRESETS`):**
  - `default`: `(0.40, 0.30, 0.30)` — 종합 유사도
  - `same_std_variant`: `(0.00, 0.40, 0.60)` — `WHERE primary_standard = ?` 필터 후 동일 단원 변형
  - `cross_unit_structure`: `(0.00, 0.30, 0.70)` — 타 단원 자료·풀이 원형 차용
  - `solving_only`: `(0.00, 0.00, 1.00)` — 풀이 메커니즘 단독
- **검색 함수:**
  - `search_knn(db_path, query_id, top_k=3, preset="default", weights=None, where_sql="", params=(), ensure_kice_min=0)`
  - `search_by_spec(db_path, spec, top_k=3, preset="default", weights=None, where_sql="", params=(), ensure_kice_min=0)`
  - **`ensure_kice_min`:** `top_k` 안에 `dataset.startswith("kice")` 문항이 `ensure_kice_min`개 미만이면 하위 비-평가원 항목을 가장 점수 높은 평가원 문항으로 교체.

---

## 8. 최종 검증 지표 (`v2_67d`, 2026-12-09) & 재빌드 명령

- **DB 무결성:** `standards=31`, `questions=287` (단독 주성취 252 + 공동 주성취 35, Block A 방안 A-1 대칭 검증 0오류), `fair_vectors=287` (46컬럼), `PRAGMA foreign_key_check=[]`
- **벡터 차원·에너지:** Block A `42D` (`0.4000`) / Block B `11D` (`0.3000`) / Block C `14D` (`0.3000`) / Total `67D` (`1.0000`), 영벡터·비정상 norm **0건**
- **유니크 벡터 (4dp):** 전체 **272/287 (94.8%)**, `kice2028_37` **37/37 (100.0%)**, `mocks2022_250` **235/250 (94.0%)** *(블록별: Block A **90**, Block B **58**, Block C **133**)*
- **3-Block 직교성:** `r(A,B) = +0.1378`, `r(B,C) = +0.1154`, `r(A,C) = +0.1399`

```powershell
# 통합 벡터·DB 재빌드 (~1초)
python C:\Data\01_datasets\vectors\v2\build_fair_vectors_and_db_v2.py

# Block B / Block C 감사 실행
python C:\Data\01_datasets\vectors\v2\audit_format_v2.py
python C:\Data\01_datasets\vectors\v2\audit_tags_v2.py --tags C:\Data\01_datasets\vectors\v2\solving_tags_v2_287.jsonl --out-json C:\Data\01_datasets\vectors\v2\audit_report_v2_287_clean.json --top-n 15
```
