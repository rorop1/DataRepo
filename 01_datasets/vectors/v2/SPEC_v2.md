# Integrated Science Item Vector & DB v2 Spec (`v2_35d`)

## 1. 핵심 변경 요약 (v1 → v2_35d)
- **격리 원칙:** v1 (`C:\Data\01_datasets\vectors\unified_287.db`, `feature_vectors_287.json`) Read-Only 유지. 모든 v2 산출물은 `C:\Data\01_datasets\vectors\v2\`에 독립 저장.
- **앵커 드리프트 방지:** `tag_format_v2.py` / `tag_solving_mechanisms_v2.py` 모두 고정 시드 `kice2028` / `mocks2022` 균등 인터리브 셔플 + `BareLM` 웜 서버(`agy acp`, `ask_json` + `validator`, 기본 `concurrency=4`) 사용.
- **Block B 업그레이드 (Domain-Agnostic Visual Grammar + Multi-Panel, List-First 10D):**
  - `tag_format_v2.py`로 제시자료를 8개 자료 유형(`table`, `graph`, `exp_setup`, `model_spatial`, `photo_illust`, `process_schema`, `passage`, `dialogue`)으로 List-First 분해 후 10D 벡터를 결정론적으로 산출.
  - 기존 `model_spatial`에서 실물 사진·장식 삽화(`photo_illust`)와 화살표 흐름·순환 도식(`process_schema`)을 분리하고, 선 스펙트럼은 `model_spatial`에 고정.
  - `stimuli` 입력 시 raw JSON 메타 키(`"kind": "passage"`)를 제거하고 `[실험 과정]`·`[탐구 과정]` 절차와 짧은 보조 조건을 제외해 순수 읽기 지문(`passage`)만 추출.
  - `(fmt_graph, fmt_graph_complex)` 그룹 정규화(총 에너지 `1.0`), `fmt_passage`와 시각·표 기반 동종 다패널 `has_same_type_multi_panel`은 $1/\sqrt{2}$ 감쇠.
- **Block C 업그레이드 (Pure Solving Mechanism 14D):**
  - 준-상수 축(`is_bogi_gnd`, `is_students_choice`)을 벡터에서 제외하고 SQL 메타데이터/필터 전용 컬럼으로 분리.
  - `reasoning_hops`를 $1/\sqrt{2}$ 감쇠 3-way one-hot(`hops_1_d`, `hops_2_d`, `hops_3_d`)으로 인코딩해 0-편향 해소.
- **쿼리 타임 스위칭 + 스펙 검색 + 평가원 슬롯 보장:** 기본 `40:30:30` 결합 벡터(`vector_json`, 35D) 외에 **독립 L2 정규화된 `block_a_json` (11D), `block_b_json` (10D), `block_c_json` (14D)**을 함께 저장하며, `search_knn`, `search_by_spec`, `ensure_kice_min` 지원:
  - `default` `(0.40, 0.30, 0.30)`: 종합 유사도 검색
  - `same_std_variant` `(0.00, 0.40, 0.60)`: `WHERE primary_standard = ?` 필터 후 동일 단원 변형 출제
  - `cross_unit_structure` `(0.00, 0.30, 0.70)`: 타 단원 킬러 풀이·자료 구조 차용
  - `solving_only` `(0.00, 0.00, 1.00)`: 풀이 메커니즘 단독 검색

---

## 2. 35D 벡터 구조 (3-Block 독립 L2 정규화)

### Block A: `content` (11D, `[0:11]`, 기본 에너지 40%)
- `domain_fair_1..6` (6D: `primary + 0.5 * secondary`)
- `disc_fair_물/화/생/지` (4D: `primary + 0.5 * secondary`)
- `has_secondary_std` (1D: `0/1`)

### Block B: `format` (10D, `[11:21]`, 기본 에너지 30%)
- **표 (1D, `1.0`):** `fmt_table`
- **그래프 그룹 (2D, 그룹 합 에너지 `1.0`):** `fmt_graph_grp`, `fmt_graph_complex_grp` (단순 그래프 `(1.0, 0.0)`, 이중축·복수 곡선/계열 복합 그래프 `(1/√2, 1/√2)`)
- **시각·도식 유형 (4D, `1.0`):** `fmt_exp_setup`, `fmt_model_spatial`, `fmt_photo_illust`, `fmt_process_schema`
- **텍스트·대화 유형 (2D):** `fmt_passage_d` ($1/\sqrt{2}$), `fmt_dialogue` (`1.0`)
- **동종 다패널 (1D, $1/\sqrt{2}$):** `has_same_type_multi_panel_d` (시각·표 6종 중 동일 유형 2개 이상 제시 시 `1`, 텍스트 단독 중복 제외)

### Block C: `solving` (14D, `[21:35]`, 기본 에너지 30%)
- **주 풀이유형 (4D, `1.0`):** `pat_concept`, `pat_data_trend`, `pat_quant_calc`, `pat_inquiry_control`
- **복합자료 통합 (1D, `1.0`):** `solve_multi_synthesis` (`0/1`)
- **추론 깊이 (3D, $1/\sqrt{2}$):** `hops_1_d`, `hops_2_d`, `hops_3_d` (`1/2/3` one-hot)
- **선지 요구 사고 (2D, $1/\sqrt{2}$):** `demand_quant_compare_d`, `demand_causal_predict_d`
- **4종 은닉 구조 (4D, $1/\sqrt{2}$):** `unk_entity_nl_d`, `unk_value_nl_d`, `unk_axis_cond_nl_d`, `unk_relation_nl_d` (`0→0.0, 1→0.5, 2→0.8, 3+→1.0`)

---

## 3. SQL 메타데이터 전용 컬럼 (하드 필터·분석용)
- **Block B 형식 메타:** `has_figure`, `visual_grade`, `figure_count`, `fmt_table`, `fmt_graph`, `fmt_graph_complex`, `fmt_exp_setup`, `fmt_model_spatial`, `fmt_photo_illust`, `fmt_process_schema`, `fmt_passage`, `fmt_dialogue`, `panel_count`, `is_multi_panel`, `has_same_type_multi_panel`, `is_numeric_table`, `materials_list_json`, `format_reason`
- **선지 형식 메타:** `is_bogi_gnd` (0/1), `is_students_choice` (0/1), `choice_format_cat` (`bogi_gnd_only | students_choice_only | both_bogi_and_students | single_5choice_other`)
- **Block C 풀이 메타:** `primary_pattern_4way`, `solve_multi_synthesis`, `reasoning_hops`, `demand_quant_compare`, `demand_causal_predict`, `masking_mode` (`none | matching | open | hybrid`), `puzzle_tier` (`L0_공개 | L1_단일은닉 | L2_다중은닉 | L3_복합연쇄`), `unk_entity_cnt`, `unk_value_cnt`, `unk_axis_cond_cnt`, `unk_relation_cnt`, `unk_diversity_norm`, `matching_strength`, `unk_details_json`, `solving_reason`
