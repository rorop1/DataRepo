# Phase 3: `Block B'·C'` 택소노미 전면 재설계 명세서 (`v3_19d`)

> **작성일:** 2026-12-12  
> **근거:** Phase 0 (25D X-ray) · Phase 1 (`Block A` 교차 감사) · Phase 2 (전수 규칙 모순 104건 + 통합 65문항 블라인드 코어 감사)  
> **요약:** 기존 `25D` (`Block B 11D` + `Block C 14D`)를 **`19D` (`Block B' 8D` + `Block C' 11D`)**로 슬림화·고해상도화한다. 노이즈·중복·주관적 이진 축 10개를 폐기/압축하고, 과포화된 `pat_concept`(65.5%)과 오분류가 심각했던 `pat_data_trend`(오류율 58.3%)를 **6-way 추론 원형**으로 전면 재구축한다.

---

## 1. 4가지 액션별 스키마 수술 요약 (25D → 19D)

| 액션 | 기존 25D 태그 | Phase 0~2 평가 근거 | 신규 `v3_19d` 조치 |
|---|---|---|---|
| **유지 (Keep)** | `fmt_table_grp`, `fmt_graph_grp`, `fmt_exp_setup`, `fmt_model_spatial`, `fmt_process_schema`, `fmt_photo_illust` (6D) | 블라인드 일치도 **96.9~100%**($\kappa=0.90\sim1.00$), CA 핵심 변별축 | `b_table`, `b_graph`, `b_exp_setup`, `b_model_spatial`, `b_process_schema`, `b_photo_illust` (6D) 유지 |
| **유지 (Keep)** | `pat_quant_calc`, `pat_inquiry_control`, `hops_1_d`, `hops_2_d`, `hops_3_d` (5D) | CA 분리 핵심축($V=0.75\sim0.97$), 평가원 변별력 핵심 | `c_pat_quant_calc`, `c_pat_inquiry_design`, `c_hops_1/2/3` (5D) 유지 *(경계 기준 정교화)* |
| **축소·폐기 (Shrink / Kill)** | `has_same_type_multi_panel_d` (1D) | CA 기여 최하위(BSS 0.36%, $\Delta$Sil `-0.013`), 과잉 태깅(+3/0) | **폐기** → SQL 메타로만 보관 |
| **축소·폐기 (Shrink / Kill)** | `fmt_table_numeric_grp`, `fmt_graph_complex_grp` (2D) | 부모 차원과 고중복($J=0.44\sim0.52$, $r=+0.54\sim0.58$), `C18/C03` 내용 그림자(43~46%) | **벡터 축소** → SQL 메타(`is_numeric_table`, `is_complex_graph`)로 보존 |
| **축소·폐기 (Shrink / Kill)** | `fmt_passage_d`, `fmt_dialogue` (2D) | `fmt_dialogue` 저빈도(6.6%)·노이즈(BSS 0.53%, $\Delta$Sil `-0.007`) | **`b_text_narrative` (1D)로 통합** *(SQL 메타 `is_dialogue` 유지)* |
| **축소·폐기 (Shrink / Kill)** | `demand_quant_compare_d`, `demand_causal_predict_d` (2D) | `demand_quant_compare` 최대 노이즈($\Delta$Sil `-0.027`, 단방향 과잉 +9/0); `demand_causal_predict` 최저 $\kappa$(0.615, $\Delta$Sil `-0.014`) | **전면 폐기** *(인과 논증은 `c_pat_causal_mech`로 승격 흡수)* |
| **축소·압축 (Shrink)** | `unk_entity/value/axis_cond/relation_nl_d` (4D) | 4분할 파편화로 3개 축이 노이즈(BSS 0.49~0.83%), `unk_axis_cond`는 `C08/C14` 내용 그림자(47.4%) | **`c_hidden_masking` (1D, `0 / 0.5 / 1.0`)로 압축** *(세부 4종은 SQL 메타 보존)* |
| **세분화 (Split)** | `pat_concept` (65.5% 과포화) + `pat_data_trend` (58.3% 오분류) | 블라인드 감사에서 `concept` 내부 4개 이질 뼈대 확인, `R5A` 71건, `data_trend` 12건 중 7건이 실제론 매칭형 | **4-way → 6-way 확장:** `c_pat_direct_concept`, **`c_pat_entity_matching`(신설)**, **`c_pat_causal_mech`(신설)**, `c_pat_data_trend`(엄격 재정의) |
| **재정의·신설 (Replace)** | `solve_multi_synthesis` (1D) | 블라인드 최저 신뢰도($\kappa=0.582$, 과잉 +9/-3), `R2` 9건 | **`b_multi_panel` (Block B' 1D, 물리적 다중패널)** + **`c_cross_panel_link` (Block C' 1D, 풀이 필수 교차연결)**로 분리·재정의 |

---

## 2. 신규 `Block B'` (8D, 자료·표상 구조) 조작적 정의 및 경계 사례

역할: **Stage B1(변형 자료 생성)에서 어떤 물리적 표상 뼈대를 설계할지 결정**한다. `question_json`의 제시자료(`stimuli`, `figure_description`)에서 관찰 가능한 물리적 근거로만 판정한다.

1. **`b_table` (표 자료)**
   - **포함:** 행과 열로 구분된 표(수치표, 정성 성질표, O/X 분류표, 실험 조건/결과표).
   - **제외:** 텍스트 박스나 단순 글머리 기호(bullet) 나열, 그림 속 제원 목록(`mock-2025-09-g1-01`).
2. **`b_graph` (그래프 자료)**
   - **포함:** 좌표축 기반 꺾은선·곡선·산점도, 막대·원·띠 그래프, 스펙트럼 파형(시간-신호 등).
   - **제외:** 축 눈금·수량 척도 없이 화살표만 있는 과정도나 단면도.
3. **`b_exp_setup` (실험 장치도)**
   - **포함:** 비커, 시험관, 가열 장치, 전기 전도성 측정기, 코일·자석·검류계, 발사 장치 등 **실험 조작·측정 기구**가 시각적으로 묘사된 그림.
   - **제외:** 실험 과정이 텍스트로만 서술되고 장치 그림이 없는 경우(`mock-2025-09-g1-25`).
4. **`b_model_spatial` (구조·공간·모형 모식도)**
   - **포함:** 원자·이온·분자·규산염·세포·DNA 구조 모형, 별·지구 내부 단면도, 판 경계·고지리 지도, 선 스펙트럼, 물체 운동·충돌 궤적 모눈도.
   - **제외:** 일상 기기·생물·풍경의 단순 외형 사진/삽화(`b_photo_illust`), 화살표 단계 흐름도(`b_process_schema`).
5. **`b_process_schema` (흐름·순환·전환 과정도)**
   - **포함:** 화살표(`→`, `↔`)로 연결된 시간 순서·물질 순환(탄소·물)·에너지 전환(열수지·자동차 효율)·유전정보 흐름·자연선택 단계·별의 진화 과정도.
   - **제외:** 화살표가 판 이동 방향이나 힘/속도 벡터만 나타내는 정적 공간 모형(`b_model_spatial`).
6. **`b_photo_illust` (실물 사진·일상 삽화)**
   - **포함:** 스마트폰·내비게이션·스마트워치·혈당계·전기차 화면/외형, 암석·생물·자연 현상 실물 사진 및 상황 삽화.
   - **제외:** 학생 말풍선만 있는 대화 일러스트(`b_text_narrative`로만 분류).
7. **`b_text_narrative` (지문·대화 텍스트 자료)**
   - **포함:** `[실험/탐구 과정]` 절차 문장 외에 과학 원리·사례·조건을 서술한 읽기 지문(`passage`), 교사-학생 또는 학생 A·B·C 발화 대화(`dialogue`).
   - **제외:** 발문(stem) 자체, 단순 `[실험 과정]` 1~3줄 절차 지시문, 단서 조건 `(단, ~)` 문구.
8. **`b_multi_panel` (다중 독립 패널 구조)**
   - **포함:** 서로 독립된 제시자료 블록이 2개 이상 병렬 제시된 경우(예: `(가)`+`(나)` 그림 2개, 장치도+결과표, 지문+그래프, 순환도+예시표).
   - **제외:** 단일 표의 셀 내부에 삽입된 소형 아이콘/적혈구 그림(`mock-2026-06-g2-15`), 말풍선 삽화 1개.

---

## 3. 신규 `Block C'` (11D, 풀이·추론 구조) 조작적 정의 및 경계 사례

역할: **Stage B2(발문·선지·오답 메커니즘 설계)의 핵심 인지 뼈대**를 정의한다. 반드시 해설(`explanation`)을 추론 단계(`Step 1 → Step 2 → …`)로 먼저 분해한 뒤 판정한다.

### 3.1 주 추론 원형 (`primary_reasoning_6way`, 6D One-Hot — 풀이의 핵심 병목 1개 선택)
1. **`c_pat_direct_concept` (직접 개념 확인·분류)**
   - **포함:** 자료에 명시된 용어·그림·정의·사례를 **별도 미지 대상 역추정이나 수치 계산 없이** 교과 지식과 1:1 대조해 판별 (`mock-2025-06-g1-06`, `mock-2025-06-g1-05`, `mock-2026-06-g1-05`).
   - **제외:** `A, B, C`나 `㉠, ㉡`의 정체를 먼저 추론해야 선지를 판단할 수 있는 경우(`c_pat_entity_matching`).
2. **`c_pat_entity_matching` (미지 개체·조건 매칭 추론)**
   - **포함:** 숨겨진 개체·기호·시점·그래프(`A/B/C`, `㉠/㉡`, `(가)/(나)`, `Ⅰ~Ⅲ`)를 자료 단서·소거법·귀류법으로 먼저 특정한 뒤 교과 성질을 적용 (`mock-2025-09-g1-06`, `mock-2026-10-g1-22`, `mock-2026-10-g1-10`, `kice-2028-sample-21`, `kice-2028-draft-03`, `kice-2028-sample-17`).
   - **제외:** 기호(`㉠`)에 이미 이름(예: `㉠ [밑줄: 인슐린]`)이 공개되어 있어 추론이 필요 없는 경우(`c_pat_direct_concept`).
3. **`c_pat_causal_mech` (인과·메커니즘 해석·예측)**
   - **포함:** 교과 원리의 **원인→결과 메커니즘**(삼투 농도 변화, 온실기체 증가→복사량 변화, 자연선택 비율 변화, 열출입 방향 반전, 유도 전류 방향 변화)을 적용해 새로운 상태나 결과를 예측·설명 (`kice-2028-draft-10`, `mock-2026-06-g2-15`, `kice-2028-sample-07`, `mock-2026-09-g2-21`).
   - **제외:** 단순 정의 암기(`direct_concept`) 또는 순수 수식·비례 계산(`quant_calc`).
4. **`c_pat_data_trend` (자료 경향·변화량 판독)**
   - **포함:** 표·그래프·운동 궤적의 **연속/단계적 수치 증감, 변화량 대소, 기울기·간격, 임계점, 두 변인의 상관관계**를 판독해 결론 도출 (`kice-2028-sample-06`, `mock-2026-03-g2-13`, `mock-2026-10-g2-21`, `kice-2028-sample-09`).
   - **제외:** 표·그래프가 있더라도 경향 판독 없이 정체만 맞추는 경우(`c_pat_entity_matching` — 예: O/X 화석표, 파형 매칭, 스펙트럼 선 매칭).
5. **`c_pat_quant_calc` (정량 공식·비례·연립 계산)**
   - **포함:** 물리/화학 공식 대입($I=Ft=m\Delta v$, 효율=$\frac{W}{Q}$, $P=VI$), 단위 환산, 중화반응 이온수 연립·비례 역산이 풀이의 핵심 병목인 문항 (`mock-2026-09-g1-19`, `mock-2026-03-g2-25`, `kice-2028-sample-10`, `kice-2028-draft-06`, `kice-2028-draft-08`).
   - **제외:** 단순 1회 사칙 어림(`mock-2026-06-g1-03`)이나 표 수치 단순 읽기(`data_trend`).
6. **`c_pat_inquiry_design` (탐구 설계·가설·변인 통제)**
   - **포함:** 명시적 `[가설]` 설정·검증(`가설은 옳다`), 대조군/실험군 비교, 조작·통제·종속변인 통제 타당성 판단이 핵심 병목인 문항 (`kice-2028-draft-05`, `mock-2026-09-g2-17`, `mock-2026-03-g2-09`).
   - **제외:** `[실험 과정]` 형식을 빌렸지만 실제로는 물질 정체 매칭이나 개념 확인만 묻는 문항(`entity_matching` / `direct_concept`).

### 3.2 추론 홉 (`c_hops_1/2/3`, 3D One-Hot)
- **`c_hops_1`:** 1단계 직접 대조(자료 읽기 → 교과 지식 즉시 확인).
- **`c_hops_2`:** 2단계 추론(중간 대상/변화량/공식 1회 도출 → 선지 적용·비교).
- **`c_hops_3`:** 3단계 이상 연쇄 추론(연립 비례 역산, 다중 조건 귀류·소거, 다중 그래프 임계 규칙 귀납→신규 시점 예측).

### 3.3 구조적 복잡도 (`c_cross_panel_link`, `c_hidden_masking`, 2D)
- **`c_cross_panel_link` (1D, `0/1`):** 단일 패널만으로는 풀 수 없고, **패널 A에서 도출한 중간 결과를 패널 B에 연결·대입해야만** 선지 판단이 가능한 필수 교차 결합 (`kice-2028-draft-06`, `kice-2028-sample-15`, `kice-2028-sample-09`). *(하드 불변식: `b_multi_panel == 0`이면 무조건 `0`)*
- **`c_hidden_masking` (1D, `0.0 / 0.5 / 1.0`):**
  - `0.0` (공개): 풀이 전 모든 대상·수치·조건이 명시됨.
  - `0.5` (단일 은닉): 미지 기호 1종(또는 단순 1:1 짝짓기 1쌍)만 특정하면 됨.
  - `1.0` (다중·복합 은닉): 서로 다른 2개 이상 미지 대상/수치/조건을 연쇄적으로 특정해야 함.

---

## 4. 하드 불변식 (Hard Invariants — 자동 검증 규칙)
1. **`INV-1`:** `has_figure == False`이면 `b_graph`, `b_exp_setup`, `b_model_spatial`, `b_process_schema`, `b_photo_illust`는 모두 `0`.
2. **`INV-2`:** `c_cross_panel_link == 1`이면 반드시 `b_multi_panel == 1`.
3. **`INV-3`:** `c_pat_direct_concept == 1`이면 `c_hops_3 == 0` 및 `c_hidden_masking <= 0.5`.
4. **`INV-4`:** `c_hops_1 == 1`이면 `c_cross_panel_link == 0` 및 `c_hidden_masking <= 0.5`.
5. **`INV-5`:** `c_pat_entity_matching == 1`이면 `c_hidden_masking >= 0.5` 및 `c_hops_1 == 0`.


---

## 5. Pre-Phase-4 다목적 최적화(MOO) 검증 결과 (75문항 파일럿, 총 49회 평가)
> 상세 리포트: [`phase3_moo_validation_report.md`](file:///C:/Data/block_bc_audit/phase3_moo_validation_report.md) / 파일럿 마스터: `pilot_75_v3_master.json` (287문항 중 75문항 = 26.1%, `Block A` 22/22행·기존 `CA` 14/14개 100% 커버, 불변식 위반 0건)

- **6대 목적함수:** `O1` Cosine Silhouette, `O2` `Block A` 직교성(`1 - NMI`), `O3` 6대 추론 원형 순도(Purity), `O4` `Block B'` 표상 응집도, `O5` 군집 균형 엔트로피, `O6` 분산 설명력($R^2$).
- **병렬 테스트(13종) 핵심 결론:**
  - `v3_19d` 기본형(`P02`, TOPSIS `0.5390`)만으로도 기존 `v2_25d`(`P00` 기존 CA14 `0.3400`, `P01` K=10 `0.3067`) 대비 추론 순도(`0.733 → 0.960`), `Block A` 직교성(`0.350 → 0.470`), $R^2$(`0.666 → 0.715`) 전반에서 압도적 우위 확인.
  - 폐기한 `v2` 잡음 차원 복원(`P10` 수치표/복합그래프 21D `0.5368`, `P11` 대화 분리 20D `0.5238`, `P12` demand 2종 21D `0.5116`)은 모두 기본 `v3_19d`보다 성능 하락 → **19D 축소 정당성 입증**.
  - 병렬 1·2위: `P05_v3_19d_PatBoost1.5`(`0.6099`, `O3=1.000`, `O4=0.507`), `P09_v3_PureCore_16d`(`0.6010`).
- **순차 진화 테스트(3세대 × 12개체 = 36회) 핵심 결론:**
  - 세대별 평균 TOPSIS 단조 수렴(`Gen 1: 0.5367 → Gen 2: 0.6149 → Gen 3: 0.6564`).
  - **Global Champion (`E_G1_12`, TOPSIS `0.6969`, Pareto-Optimal):** `K=10`, `ward_l2`, `O1=0.721`, `O2=0.482`, `O3=1.000`, `O6=0.874` (`w_b=0.15`, `w_pat=0.961`, `w_hops=1.069`, `w_cross=0.0`, `w_mask=0.0`, `w_multi_panel=0.051`).
- **Phase 4·5 실행 방침:**
  1. **Phase 4(287문항 전면 태깅):** 19D 전 차원(`v3_19d`)을 완전 태깅하여 보존(`b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking`은 Stage B 변형·난이도 제어 메타데이터로 필수).
  2. **Phase 5(`CA'` 열 축 클러스터링):** 19D 균등 가중치 대신, 핵심 추론·홉·표상 코어 가중치를 높이고 보조 복잡도 3차원(`b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking`) 가중치를 `0.0~0.3` 범위로 억제하는 MOO 최적 가중치(`E_G1_12` / `P05_PatBoost1.5` 계열)를 287문항 전체에 재최적화 적용.


---

## 6. Phase 3.5 `Code + LLM + Prompt` 블라인드 추출 파이프라인 MOO 검증 (17회 평가)
> 상세 리포트: [`phase35_algo_moo_report.md`](file:///C:/Data/block_bc_audit/phase35_algo_moo_report.md) / 코드 모듈: [`phase35_code_hints_v3.py`](file:///C:/Data/block_bc_audit/phase35_code_hints_v3.py) / 벤치마크: `phase35_bench/bench_24_gold.json`(층화 24문항 블라인드)

- **검증 설계:** `pilot_75_v3_master.json`에서 6대 추론 원형별 4문항씩 24문항을 블라인드 테스트셋(`bench_24`), 비중복 6문항을 6-Shot 프로토타입(`fewshot_6_anchors.json`)으로 분리하고, Parallel 6회(`P1~P6`) + 순차 진화 4세대 11회(`E1_A~C`, `E2_A~C`, `E3_A~C`, `E4_A~B`) 총 **17회** 실제 블라인드 LLM 실행을 6대 목적함수(`O1_Pat6_MacroF1`, `O2_BlockB_F1`, `O3_Hops_Acc`, `O4_Aux_Struct`, `O5_Inv_Clean`, `O6_Downstream_CA`)로 채점.
- **세대별 TOPSIS 수렴:** `Parallel` 평균 `0.8116` → `Gen 1` `0.8572` → `Gen 2` `0.8825` → **`Gen 3` `0.9362`** → **`Gen 4` 최고 `0.9381`** (파레토 최전선 3종: `E3_B` `0.9382`, `E4_A` `0.9381`, `E4_B` `0.9261`).
- **최종 확정 Phase 4 추출 규격 (`v3_19d` 19차원 고정 + `E4_A` 프로덕션 기준선 확정):**
  - Gold 채점 기준 태그 축소 예외 조건 해당 항목 0건 → **`v3_19d` 19차원 개수 그대로 고정**.
  - **`E4_A_Champ_SelfCritique_PerFig_MaskV4`** 최종 채택 (`O1=1.000`, `O2=1.000`, `O3=1.000`, `O5=1.000`, 19D 완전일치 22/24, `mask_mae=0.0208`; 표 셀 내부 소형 그림의 `cross` 판정은 `E3_B` 보수적 체크 병합).
  1. **전처리(`extract_code_hints_v3`):** 표·대화 오탐 방지, `[... 규칙]`/`[... 원리]` 규칙 박스 분리(`rule_box_cue`), `visual_count` 및 미지 기호 단서 제공.
  2. **프롬프트 경계 규칙 (`E4_A` 6-Point Self-Critique):** 개별 `[figN]` 합집합 스캔(`Per-Figure Union Scan`), 규칙 박스+표 다중패널 인정, 반사실적 조건·단위 변화 예측 및 결합 법칙 도출의 `c_pat_causal_mech` 귀속, 정의 직매칭 `"순서 없이"` 문항의 `c_pat_direct_concept` 가드, 조작적 패널 결합(`cross=1`) vs 장식 삽화·셀 내부 아이콘(`cross=0`) 구분, 2층 이상 은닉(`mask=1.0`) 기준 명시.
  3. **후처리(`repair_prediction_v3`):** 8-Enum 별칭 정규화 및 `INV-1~5` 결정론적 검증·보정.
