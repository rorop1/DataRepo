# Spec: GEPA v3 사설 통합과학 1·2 공진화 문항 생성기 — V3

> **상태:** Approved (인간 승인 완료)  
> **기반 문서:** [main_plan.md](file:///C:/Data/main_plan.md) · [z_core_nuisance_guide.md](file:///C:/Data/04_docs_refs/guides/z_core_nuisance_guide.md) · [gepa-lean-batch-intent.md](file:///C:/Data/04_docs_refs/guides/intent/gepa-lean-batch-intent.md)  
> **문헌 근거:** `04_docs_refs/gepa_ref/papers/` (`core/`, `extensions/`, `eval_and_judge/`, `coevolution_moo_mlr/` 10편, `prompt_bloat_mlr/` 6편)

---

## 1. Objective

### 해결하려는 문제
기존 GEPA v2(2-Stage `Z_core`/`Z_nuisance` + 고정 `human_golden_rationales.json`) 파이프라인은 다음 4가지 구조적 한계에 노출되어 있다.
1. **Goodhart's Law & 고정 규칙 보상 해킹:** `human_golden_rationales.json`과 Judge 루브릭이 고정되어 있어, 최적화 압력이 쌓이면 생성기가 규칙 문구만 표면적으로 피해 가는 꼼수(보상 해킹)를 학습하거나, 반대로 낡은 규칙이 좋은 문항을 오판한다.
2. **기출 표층 복제 및 사후분포/모드 붕괴:** 기출 원문 스니펫을 그대로 Stage 1에 주입하고 `Z_new` 변형 축이 분리되어 있지 않아, 평가원 기출의 표면 소재·표를 그대로 베끼거나 단일 쉬운 추론 패턴으로 수렴한다.
3. **MOO(다목적 최적화) 병목:** `gepa 0.1.4` 기본 Pareto 선택자는 축별 1등만 뽑아 내부 비지배 균형 후보를 누락하며, 기본 `StrictImprovementAcceptance`는 미니배치 스칼라 합산만 비교해 트레이드오프 개선 후보를 기각한다.
4. **프롬프트 비대화(Prompt Bloat):** 반복 반성 시 사례 특화 패치와 훈련 성취기준 암기가 누적되어 프롬프트가 수 배로 팽창하고 일반화 성능이 하락한다.

### 목표 (What & Why)
- **오직 기출 문항(`kice2028_37` main 2 + `mocks2022_250` sub 1, 단원 유사성 최우선·배점 무관)만을 불변의 황금률(Anchor)**로 삼고, 생성기 프롬프트뿐 아니라 **Judge 규칙(`golden_rules_prompt`)과 인간 피드백 규칙까지 전부 변이·수정·삭제 대상**에 포함하는 **GEPA v3 8라운드 무인 공진화 시스템(`--mode coevolve`)**을 구축한다.
- **`Z_core` / `Z_new` / `Z_nuisance` 3축 분리**, **`fastembed` ONNX CPU 임베딩 기반 고정 칸 없는 유동적 QD(`Unstructured MOME-CSC`)**, **프롬프트 비대화 3단 방지(예방 ① → 관문 ② → 정화 ③)**, 그리고 **8라운드당 1회 인간 개입 + 지수 감쇠 가중치 사례 풀**을 `agy -p` 현금 \$0·경량 호출 예산(1~2시간 내 결과 확인 가능 수준) 안에 통합한다.

### 대상 사용자
- 2028 수능 통합과학 1·2 사설 고품질 변형 문항을 직접 출제·검수하는 프로젝트 오너(1인).

---

## 2. Tech Stack

- **언어 & 런타임:** Python 3.12 (Windows PowerShell 5.1)
- **LLM 인터페이스 (현금 \$0 Black-box):** `agy -p --json-schema` CLI 래퍼 ([agy_lm.py](file:///C:/Data/03_gepa/src/agy_lm.py))
  - `gen_lm` / `solver_lm` / `judge_lm`: `Gemini 4 Hydrogen (Low)`
  - `reflection_lm`: `Gemini 4 Neon (Medium)` (CLI 인자로 역할별 개별 오버라이드 가능)
  - **Windows CLI 안정화 필수 패치:** `stdin` 전달 또는 `subprocess.list2cmdline` 이스케이프 후 길이 가드(`<= 24,000` chars)로 `WinError 206` 및 중간 무음 절단 차단, `OSError` 재시도, `--output-format json` 비-JSON 응답 실패 처리, `gepa` UTF-8 커스텀 `Logger`(PowerShell 5.1 `cp949` 크래시 차단), `raise_on_exception=False` + 라운드별 자동 체크포인트 저장·복구.
- **최적화 엔진:** `gepa 0.1.4` (`gepa.optimize_anything`, 커스텀 `CandidateSelector`, `AcceptanceCriterion`, `ReflectionLM`)
- **경량 로컬 임베딩 & 온라인 차원 축소 (신규 의존성):**
  - `fastembed` (ONNX Runtime CPU 기반, PyTorch 불필요, 기본 모델 `BAAI/bge-m3` — 8,192 토큰 지원·한국어 정밀도 최상, 스레드 안전 싱글톤 락으로 1회 로드, 환경 미지원 시 `intfloat/multilingual-e5-small` 자동 폴백)
  - `numpy` + `scikit-learn` (`IncrementalPCA` 경량 온라인 투영용; 미설치 시 순수 `numpy` SVD 폴백 지원)
- **테스트:** `pytest` (기존 172+ 회귀 테스트 유지 및 확장)
- **데이터 자산:**
  - [standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json) (31개 성취기준 Dual-Channel 루브릭)
  - [v2_2_kice_2028_samples.json](file:///C:/Data/01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json) (main 37문항)
  - [v2_3_mocks_2022.json](file:///C:/Data/01_datasets/mocks2022_250/processed/json/v2_3_mocks_2022.json) (sub 250문항)

---

## 3. Core Architecture & Functional Requirements

### 3.1. 단원 유사성 우선 기출 앵커 샘플러 (`main 2 + sub 1`, 배점 무관, `Train 4 / Val 4`)
- 데이터 분할은 **Train 4태스크 / Val 4태스크**(성취기준당 1태스크)로 확정해 라운드 예산과 정합성을 맞춘다.
- 기존 고배점 우선 정렬(`_item_score_float`)을 제거하고 **단원 유사성 최우선** 3단 폴백으로 앵커 3문항(`main 2 + sub 1`)을 선정한다.
  1. **1순위:** 동일 `standard_id`의 `kice2028_37` 문항에서 최대 2문항 (`main`).
  2. **2순위:** 동일 `standard_id`에 `kice2028_37`이 부족하면, **동일 `standard_id`의 `mocks2022_250`(`sub`)**에서 우선 충원.
  3. **3순위:** 동일 `standard_id` 전체로도 부족하면, **동일 `domain_name`(대단원) → 동일 과목 인접 단원** 순으로 `kice2028_37` 문항을 참고 앵커로 보충.
  4. **`sub 1` 슬롯:** 동일 성취기준(없으면 동일 대단원)의 `mocks2022_250` 중 `main 2`와 표면 구조·유형 메타데이터가 가장 직교하는 1문항 선정(임베딩 기반 직교화는 QD 초기화 후 보조 적용).
- **Stage 0 온디맨드 기출 `Z` 역추출 캐시 (`anchor_z_cache.json`):** 287문항 전체를 일괄 추출하지 않고, **현재 배치에 실제 선택된 앵커만 온디맨드 추출·캐시**(약 12~24 calls)해 기출의 `Z_core_past`(추론·마스킹·함정 골격)와 `Z_nuisance_past`(표면 소재·표 제목·장치명 — 회피 목록)를 분리 저장한다.

### 3.2. `Z_core` / `Z_new` / `Z_nuisance` 3축 분리 & Stage 2 물리적 정보 병목
- **Stage 1 청사진 스키마 (`BLUEPRINT_SCHEMA` v3):**
  - `z_core_slots` (2~3개): 대상 성취기준 본질 명제와 `main 2` 추론 골격 계승 (`concept_id`, `core_proposition`, `masking_design`, `reasoning_path`, `trap_logic`, 검증 전용 `ablation_expectation`).
  - `z_new_slots` (1~2개): 기출 단순 패러프레이징 차단용 명시적 차분 도약 (`mutation_type ∈ {sub1_fusion, clue_inversion, constraint_addition, boundary_shift}`, `novel_delta`, `linked_bogi`, 검증 전용 `ablation_expectation`).
  - `z_nuisance`: `context_framing`, `presentation_format`, `style_and_tone` (`Z_nuisance_past` 표면 소재 어휘 회피).
  - `unknown_symbols_plan` + `numerical_verification`.
- **Stage 2 물리적 정보 병목 강제:** `build_stage2_prompt`에서 교과서 상세 해설·기출 원문을 제거하고 **경계 안전 규칙(`points`, `quant_ceiling`, `allowed_verbs`, `visual_complexity`) + Stage 1 3축 청사진(`ablation_expectation` 제외)**만 별도 호출로 전달해 Posterior Collapse(디코더의 청사진 무시)를 차단한다.
- **L1 결정론적 게이트 확장 (`hard_gate.py`, 조기 컷):** `z_new_slots` 필수 검증, `Z_nuisance_past` 표면 소재 중복 검사(**교과 핵심 과학 개념어 화이트리스트 제외**로 오탐 방지), `unknown_symbols_plan` ↔ `<보기>` 1:1 연결, 선지 길이 편차 상한, Master-Key/도입부 스켈레톤 차단. **`hard_gate` 탈락 시 Solver/Judge 호출을 즉시 스킵**해 할당량을 절감한다.

### 3.3. 고정 칸 없는 유동적 QD (`Unstructured MOME-CSC` + `fastembed`)
- **잔차 임베딩 + 온라인 투영:** 스레드 안전 싱글톤 `fastembed`(`BAAI/bge-m3`)로 생성 문항의 `[Z_new 설계 + 발문 + 자료 + <보기>]` 임베딩 $e(x)$를 추출하고, 표면 문체·길이 기저($U_{\text{nuis}}$)를 직교 투영 제거한 잔차 $e_\perp(x) = (I - U_{\text{nuis}}U_{\text{nuis}}^\top)e(x)$에 경량 온라인 투영(`IncrementalPCA`, `n = 8`, L2 정규화)을 적용한다. `len(X) >= n_components` 충족 시점부터 주기적 갱신($T_E = 12, 24, 36 \dots$)하며, 기저 갱신 시 기존 아카이브 전체를 재투영(re-projection)해 좌표 드리프트를 방지한다.
- **CSC(Container Size Control) 동적 임계값 $d_{\min}$:**
  $$d_{\min} \leftarrow d_{\min} \times \text{clip}\!\left(1 + \frac{\eta}{N_C^{\text{target}}}\big(|C| - N_C^{\text{target}}\big),\; 0.85,\; 1.15\right)$$
  (기본 $N_C^{\text{target}} = 30$, $\eta = 0.04$, 정리 주기 $T_C = 6$ 배치 — 로컬 Hypervolume/품질 내림차순 재삽입으로 대량 손실 방지).
- **니치별 로컬 Pareto + 2단계 선택 + Train/Val 격리:**
  - `Z_core` 유효성 통과 문항만 아카이브 진입 허용. **Val 평가 중에는 아카이브 쓰기 및 `LMX-guided` 주입을 비활성화(읽기 전용)**해 Train 누출 및 평가 비순수성을 차단한다.
  - 거리 $\ge d_{\min}$이면 신규 유동 니치 개설, $< d_{\min}$이면 기존 니치의 로컬 Pareto 프론티어(최대 $P=4$)에 비지배 삽입 → 초과 시 **NSGA-II Crowding Distance** 최소 해 제거.
  - 부모/참고 패턴 선택 시 **① 니치 균등 또는 `k-NN Novelty` 선택(`surprise` 금지) → ② 프론티어 내 균등 선택**, 희소 니치 방향을 Train 프롬프트에 주입(`LMX-guided`).

### 3.4. Multi-Objective GEPA 패치 (`NonDominatedSelector` & `AnyObjectiveImproved`)
- **유효성 게이티드 직교 목적 벡터 (`side_info["scores"]`, 모두 Higher-is-better):**
  - `validity_passed == True`일 때만 아래 5개 축 활성화(미달 시 게이트 진행도 스칼라만 반영, 5개 축 `0.0`):
    1. `z_core_depth` (추론 깊이·유일 결정성 + Val 통과 시 기출 BPC 대조)
    2. `z_new_novelty` (`Z_new` 실제 기여도 + 기출/아카이브 임베딩 거리)
    3. `bogi_distractor` (`<보기>` 추론 비율·오개념 오답 매력도)
    4. `anchor_fidelity` (평가원 문체·교육과정 정합성)
    5. `conciseness_and_cleanliness` (프롬프트 길이·토큰 비용 + Train n-gram 비누출)
- **커스텀 `NonDominatedSelector`:** 진정한 비지배 집합 + NSGA-II Crowding Distance 가중치 선택기 구현(경계값 `float("inf")`는 유한 상한으로 클리핑해 가중 랜덤 선택 오류 방지).
- **커스텀 `RegularizedAcceptanceCriterion`:**
  - `validity_passed == False` 구간에서도 **게이트 단계 상승(`0.0 → 0.05 → 0.15`)은 수락**하되 `_extract_validity_all`(`all(...)`) 및 `_count_valid`로 미니배치 유효 문항 수 회귀(`1→0`)를 차단한다.
  - `validity_passed == True` 이후에는 ε-Dominance(`eps_discrete=0.02`, `eps_continuous=0.03` for `z_new_novelty`)를 적용해 길이 증가(`len_ratio > 0.0`) 시 실질 개선(`delta_mean >= 0.0` 또는 `>= 0.02`)이 없으면 횡보·트레이드오프 비대를 거부하고, 동점 이상 + 길이 `-8%` 이상 단축 시 수락, 길이 `+15%` 초과 팽창(`Δscore < +0.05`) 또는 Train n-gram 누출 증가 시 거부한다.
- **최종 우승 후보 선택:** `gepa` 기본 스칼라 `best_idx` 대신 로그된 **5축 `val_subscores` 기반 MOO + $B=200$ Bootstrap 안정성 선택(동률 시 최소 글자수 MDL 타이브레이커)**으로 후처리 확정한다.

### 3.5. 프롬프트 비대화 3단 방지장치 (`예방 ① → 관문 ② → 정화 ③`, `gepa 0.1.4` 호환)
1. **전단 정화·하드 예산 (커스텀 `ReflectionLM` 통합):**
   - `gepa 0.1.4`의 `objective`/`background` + `reflection_prompt_template` 동시 전달 `ValueError`를 회피하기 위해, 컴포넌트별 프롬프트 템플릿과 하드 예산(`z_core_design_prompt ≤ 1,500자`, `item_realization_prompt ≤ 1,400자`)을 커스텀 `ReflectionLM` 내부에서 직접 조합한다(`golden_rules_prompt ≤ 1,000자`는 생성기 후보와 분리해 Judge 공진화 전용으로 관리).
   - 타 컴포넌트 역할 침범 금지, 실패 원인 `GENERALIZED_RULE` / `CASE_PATCH` / `STYLE_ONLY` 분류 후 후자 둘 폐기, 성취기준 코드·고유명사 하드코딩 금지.
   - `side_info` 트레이스 다이어트로 Windows `agy_lm.py` 이스케이프 길이 상한(`<= 24,000` chars) 안전 확보.
2. **평가·수락·Bootstrap 선택 (추가 `agy` 호출 0회):**
   - 3.4절의 `conciseness_and_cleanliness` 축 + `RegularizedAcceptanceCriterion` + 탐색 종료 시 5축 기반 $B=200$ Bootstrap MDL 타이브레이커.
3. **라운드 경계 정체-트리거 압축 & 롤백 (오케스트레이터 레벨):**
   - `reflect()` 내부 대신 **라운드 경계(`run_gepa.py`)**에서 $K=3$ 연속 정체 또는 생성기 총 길이 `2,900자` 초과 시 **중복 규칙 30%+ 압축 병합 / 무효 규칙 절제(Ablation)** 패스를 발동한다.
   - 압축 후 Val 2.5점 고난도 문항의 `z_core_depth`·유효성이 하락하면 즉시 롤백한다.

### 3.6. 8라운드 저할당량 공진화 (`--mode coevolve`, 방안 2) & 감쇠 가중치 인간 개입
- **진정한 불변 황금률 = 기출(`main 2 + sub 1`)만 가중치 `1.0` 고정.** `golden_rules_prompt`를 포함한 모든 규칙은 변이·수정·삭제 대상.
- **Judge 구조 방어 & 선택적 BPC (할당량 75% 절감):**
  - Context Blinding(Judge는 생성기 CoT·세대·과거 코멘트 비노출), Atomic Binary 판정 + `"Don't overthink"` 지시.
  - **선택적 2-way BPC:** Train 미니배치에서는 BPC를 생략(평가당 최대 4 calls: S1+S2+Solver+Judge)하고, **Val에서 유효성을 통과한 문항에만** 대표 기출 1건과 양방향 BPC(`(기출, 생성)` & `(생성, 기출)`, `+2 calls`)를 수행해 위치 편향을 제거하고 `BPDE` 불확실성을 산출한다.
  - **BPC 전처리 정규화:** 기출의 `[fig1]`·배점 표식을 제거하고 `<보기>` 보유 기출을 우선 매칭해 Context Blinding 유출을 방지한다.
- **경량 적대적 Trip-Wire 은행:** 현재 배치 기출 기반의 `Truncated/Master-Key` 및 조건 1개 변조 `Plausible-Wrong` 결함 샘플 4건을 캐시해 Judge 오탐률(FPR) 감시에 재사용한다.
- **라운드 경계 1-Step Judge 공진화 (Split-Brain 차단 & 호출 상한 고정):**
  - 라운드 중간(`w=20`) 중첩 GEPA 대신 **매 2~4라운드 경계(8라운드 사이클당 최대 2회)**에서만 Trip-Wire 4건 + 불변 기출 2건 + 감쇠 인간 사례를 점검한다.
  - ① Trip-Wire FPR > `2%`, ② 기출 앵커 오판(FN) 발생, ③ BPC 위치 충돌률 > `25%`, ④ 인간 사례 불일치 초과 시 `reflection_lm`(`Neon Medium`) **1-step RART 개정본**과 **원점 재합성본(From-Scratch)**을 경량 검증(`+30~40 calls` 상한 고정)해 우수안으로 `golden_rules_prompt`를 교체하고, 다음 라운드 시작 시 `GEPAState` 평가 캐시를 초기화한다.
- **8라운드 종료 시 인간 개입 & 지수 감쇠 가중치:**
  - 8라운드 누적 Val/아카이브 통과 풀에서 **`BPDE` 최상위 50% + `Alternating Selectivity`(고득점 보상해킹 의심 vs Near-Miss) 50%**로 엄선한 **8~12문항 검수 시트(`human_review_sheet.json`) + 시험지(`coevolve_exam.md`)** 자동 출력.
  - 인간이 라벨링한 사례 $e_i = (x_i, y_i, r_i, t_i)$는 다음 사이클 실행 시 아래 지수 감쇠 가중치로 Judge 검증셋에 편입:
    $$w_i(t) = \gamma_{\text{drift}}^{d_i} \cdot \exp\!\left(-\frac{\ln 2}{H}\,(t - t_i)\right)$$
    (기본 반감기 $H = 16$라운드, 기준 재해석 시 $\gamma_{\text{drift}} = 0.5$, $w_i(t) < 0.10$ 자동 은퇴).

---

## 4. Commands

```powershell
# 1. 신규 의존성 설치 (CPU ONNX 경량 임베딩)
pip install fastembed numpy scikit-learn

# 2. 단위·회귀 테스트 전체 실행
pytest 03_gepa/tests -v

# 3. Stage 0 온디맨드 기출 Z 역추출 캐시 생성 (현재 배치 앵커만 추출, ~12~24 calls — 사용자 승인 후 실행)
python 03_gepa/src/anchor_extractor.py --batch-only --out 03_gepa/cache/anchor_z_cache.json

# 4. 기준선(Baseline) 1회 실측 (사용자 승인 후 실행)
python 03_gepa/src/run_gepa.py --mode baseline --run-name r3_baseline

# 5. 8라운드 저할당량 적대적 공진화 실행 (합계 128 metric calls / ~480~620 agy calls — 반드시 사용자 승인 후 실행)
#    (쿼리 여유에 따라 --rounds 4로 2회 분할 이어달리기 가능)
python 03_gepa/src/run_gepa.py --mode coevolve --rounds 8 --run-name r3_coevolve_cycle1 --max-metric-calls-per-round 16

# 6. 인간 검수 반영 후 다음 사이클 이어달리기
python 03_gepa/src/run_gepa.py --mode coevolve --rounds 8 --run-name r3_coevolve_cycle2 --resume-from 03_gepa/runs/r3_coevolve_cycle1 --human-review 03_gepa/runs/r3_coevolve_cycle1/human_review_sheet.json
```

---

## 5. Project Structure

```text
C:\Data\
├── SPEC.md                                  # 본 v3 명세서 (SSOT)
├── main_plan.md                             # 전체 로드맵
├── 01_datasets/                             # 불변 기출 앵커 풀 (kice2028_37, mocks2022_250)
├── 02_curriculum/standards/                 # standards_enriched.json (Dual-Channel 루브릭)
├── 03_gepa/
│   ├── cache/
│   │   └── anchor_z_cache.json              # [신규] Stage 0 기출 Z_core_past / Z_nuisance_past 캐시
│   ├── src/
│   │   ├── agy_lm.py                        # [수정] agy -p CLI 래퍼 (stdin/이스케이프 길이 가드, OSError 재시도, 비-JSON 실패 처리)
│   │   ├── anchor_extractor.py              # [신규] Stage 0 온디맨드 기출 Z 역추출 및 캐시 빌더
│   │   ├── data_loader.py                   # [수정] Train 4 / Val 4 분할 + 단원 유사성 우선 main 2 + sub 1 샘플러
│   │   ├── schemas.py                       # [수정] 3축 BLUEPRINT_SCHEMA v3, BPC/Judge/TripWire 스키마
│   │   ├── prompts.py                       # [수정] 2컴포넌트 생성기 SEED_CANDIDATE + 별도 golden_rules_prompt, 정보 병목 Stage 2, 압축 템플릿
│   │   ├── hard_gate.py                     # [수정] Z_new 검증, Z_nuisance_past 비중복(교과어 화이트리스트), Master-Key/길이편차 컷
│   │   ├── dynamic_qd_archive.py            # [신규] 싱글톤 fastembed + 잔차 PCA(재투영) + Unstructured MOME-CSC 유동 QD
│   │   ├── moo_strategies.py                # [신규] NonDominatedSelector, RegularizedAcceptanceCriterion, Bootstrap, 커스텀 ReflectionLM
│   │   ├── judges.py                        # [수정] Atomic Binary + Context Blinding + 선택적 Val BPC/BPDE + 동적 golden_rules 주입
│   │   ├── judge_coevolution.py             # [신규] Trip-Wire 은행, 라운드 경계 1-Step Judge 공진화(RART+From-Scratch), 감쇠 가중치 사례 풀
│   │   ├── evaluator.py                     # [수정] 3축 평가 + 유동 QD 연동(Val 격리) + 5축 MOO side_info + 24K 다이어트
│   │   ├── trace_logger.py                  # [수정] UTF-8 커스텀 Logger, 프롬프트 길이 추이, QD 니치 수, Trip-Wire FPR, BPDE 감사 요약
│   │   └── run_gepa.py                      # [수정] --mode coevolve --rounds 8 오케스트레이터(체크포인트·압축·롤백) + 인간 검수 시트 추출
│   ├── runs/<run_id>/                       # 실행별 격리 산출물 (traces/, qd_archive.json, golden_rules_history.json, human_review_sheet.json)
│   └── tests/
│       ├── test_batch1.py                   # 기존 회귀 테스트 (호환 유지)
│       ├── test_v3_anchors_and_z3.py        # [신규] 단원 유사성 샘플러, 3축 스키마/병목/하드게이트 테스트
│       ├── test_v3_dynamic_qd.py            # [신규] fastembed(목/실측) + CSC + MOME 로컬 Pareto + NSGA-II 테스트
│       ├── test_v3_bloat_and_moo.py         # [신규] NonDominatedSelector, RegularizedAcceptance, Bootstrap, 압축/재합성 테스트
│       └── test_v3_coevolution.py           # [신규] 선택적 BPC/BPDE, Trip-Wire, 라운드 경계 공진화, 지수 감쇠 가중치 테스트
└── 04_docs_refs/                            # 로컬 문헌·가이드 (읽기 전용)
```

---

## 6. Code Style

- Python 3.12 타입 힌트(`from __future__ import annotations`, `list[...]`, `dict[...]`, `X | None`), `dataclass` 활용, 절대 경로 하드코딩 금지(`WORKSPACE_ROOT = Path(__file__).resolve().parents[2]`).
- **결정론적 로직과 LLM 호출 분리:** 모든 게이트, 점수 계산, CSC 거리 제어, Pareto 지배 판정, 감쇠 가중치 계산은 **순수 함수(pure function)**로 작성해 LLM 없이 100% 단위 테스트 가능하게 유지.
- **스타일 예시:**
```python
from __future__ import annotations

import math


def compute_decayed_weight(
    current_round: int,
    labeled_round: int,
    drift_revisions: int = 0,
    half_life_rounds: float = 16.0,
    drift_gamma: float = 0.5,
    retire_threshold: float = 0.10,
) -> float:
    """Compute exponentially decayed weight for a human-labeled case; returns 0.0 if retired."""
    elapsed = max(0, current_round - labeled_round)
    weight = (drift_gamma ** max(0, drift_revisions)) * math.exp(
        -(math.log(2.0) / half_life_rounds) * elapsed
    )
    return 0.0 if weight < retire_threshold else round(weight, 6)
```

---

## 7. Testing Strategy

- **프레임워크:** `pytest` (`03_gepa/tests/`).
- **테스트 레벨 3단계:**
  1. **단위 테스트 (LLM 호출 0회, Mock `AgyCLIModel`):**
     - 단원 유사성 3단 폴백(`kice` 부족 → 동일 성취기준 `mocks` → 유사 대단원 `kice`, 배점 무관 검증).
     - `BLUEPRINT_SCHEMA` v3(`z_core_slots` + `z_new_slots` + `z_nuisance`), Stage 2 `ablation_expectation` 누수 차단, `hard_gate` Master-Key 및 `Z_nuisance_past` 중복 차단.
     - `Unstructured MOME-CSC`: CSC $d_{\min}$ 수렴성, $T_C$ 재삽입 순서, 니치 내 로컬 Pareto 지배 삭제 및 NSGA-II Crowding Distance 프루닝.
     - MOO/Bloat: `NonDominatedSelector` 내부 균형 후보 선택 검증, `RegularizedAcceptanceCriterion`(-8% 단축 수락 / +15% 비대 거부), $B=200$ Bootstrap MDL 타이브레이커, `LifecycleCompressionReflectionLM` 정체 트리거 및 롤백.
     - 공진화/감쇠: BPC 양방향 위치 보정 & `BPDE` 산출, Sliding-Window 쿨다운 트리거, 지수 감쇠 가중치 및 `< 0.10` 자동 은퇴.
  2. **경량 임베딩 통합 테스트:** 실제 `fastembed` CPU 모델(`BAAI/bge-m3`)로 한글 문항 10건 임베딩 속도(`< 1.5s/문항`) 및 잔차 PCA 정상 작동 검증(오프라인/CI 환경에서는 Mock 임베더 폴백 테스트 병행).
  3. **Smoke / E2E 검증 (`agy -p` 실호출 — 사용자 사전 승인 필수):** 사용자 허락 후에만 `--mode baseline` 1회 및 `--mode coevolve --rounds 2 --max-metric-calls-per-round 12` 미니 E2E를 실행해 28K CLI 버퍼·JSON 파싱·검수 시트 생성을 확인한다.
- **회귀 기준:** 기존 `pytest` 172+ 테스트 + 신규 v3 테스트 100% PASS 유지.

---

## 8. Boundaries

- **Always do:**
  - 변경 후 `pytest 03_gepa/tests -v` 전수 실행 및 통과 확인.
  - 생성기 프롬프트(`prompts.py`, `to_generation_context`)의 100% 긍정 전용 위생(타 단원 Pink Elephant·내부 기출 ID·논문 인용 0건) 유지.
  - 모든 실행 산출물을 `03_gepa/runs/<run_id>/`에 버전 격리 저장(기존 `runs/r1_legacy/` 절대 수정 금지).
  - 기출 앵커(`01_datasets/`) 및 교육과정 루브릭(`02_curriculum/`)은 읽기 전용으로 취급.
- **Ask first:**
  - `fastembed` 외 추가 외부 패키지 설치.
  - `agy_lm.py` 기본 모델(`gen/solver/judge: Hydrogen Low`, `reflection: Neon Medium`) 변경 또는 API 과금 백엔드 연결.
  - **v3 구현 완료 후에도 모든 실호출 라운드 실행**(`--mode baseline`, 미니 Smoke, `--mode coevolve --rounds 8` 등 `agy -p`를 호출하는 실행 일체)은 반드시 사용자의 명시적 허락을 받은 뒤에만 실행.
- **Never do:**
  - `human_golden_rationales` / `golden_rules_prompt`를 생성기 점수(`max(score)`)와 동일한 단일 목적 함수로 직접 최적화(자가 채점 완화 모순 금지).
  - 화이트박스 가중치 학습, 유료 API 키 하드코딩, 기출 원문 정답/해설의 Stage 1 직투입.
  - 실패하는 기존 테스트를 임의로 삭제하거나 스킵 처리.

---

## 9. Success Criteria

1. **기능 완결성:** `pytest 03_gepa/tests -v` 100% 통과 및 `--mode coevolve --rounds 8`가 중단 없이 8라운드를 순환하고 `human_review_sheet.json`(8~12문항, `BPDE` 50% + `Alternating Selectivity` 50%)과 `coevolve_exam.md`를 정상 생성한다.
2. **프롬프트 비대화 차단:** 8라운드 종료 시 최종 우승 후보의 3개 컴포넌트 길이가 모두 하드 상한 이내(`z_core_design_prompt ≤ 1,500자`, `item_realization_prompt ≤ 1,400자`, `golden_rules_prompt ≤ 1,000자`)이며, Train 성취기준 코드/고유명사 암기 누출이 `0건`이다.
3. **Goodhart & Judge 방어:** 최종 진화된 Judge가 적대적 Trip-Wire 은행에서 **FPR ≤ 2%**를 유지하고, 불변 기출 앵커(`main 2 + sub 1`)에 대한 오판(FN)이 **0%**이며, `audit_summary.md`에 매 라운드 길이·니치 수·FPR 추이가 기록된다.
4. **다양성 및 실질 문항 품질:** `Unstructured MOME-CSC` 아카이브에서 배치 내 고유 니치 수(Internal Diversity)가 라운드 진행에 따라 붕괴하지 않으며, 8라운드 후 출력된 Valset 사설 문항을 사용자가 직접 검수했을 때 **기출 표층 복제 없이 2028 평가원 수준의 다단계 추론(`Z_core + Z_new`)이 구현되어 인간 검수 통과율이 `r2/r3_baseline` 대비 유의하게 상승**한다.
5. **실행 예산 준수:** 현금 지출 **\$0**, `fastembed`(`BAAI/bge-m3`) 임베딩 소요 시간 **문항당 < 1.5초**, 8라운드 합계 **128 metric calls**(`16 calls/round`, 총 `agy` 호출 **~480~620회**, 60~85분, 4라운드×2회 분할 가능) 경량 호출 예산 유지.

---

## 10. Out of Scope (Deferred)

- **`legacy_kice_10yr` (2018~2027 10년 기출 240 PDF / 4,212 도판) 연동:** 현재 `kice2028_37 + mocks2022_250` 287문항으로 v3 코어 안정화 후 V4로 이연.
- **Vertex AI Gemini API(GCP \$600) 대량 배치 전환:** v3 품질 검증 완료 후 Phase 3 생산 단계로 이연.
- **타사 API(GPT/Claude) 이종 배심원단(PoLL):** 현금 \$0 `agy -p` 단일 환경 제약 준수를 위해 제외(동일 환경 내 모델 티어 분리 + Context Blinding + BPC로 대체).
- **화이트박스 가중치 학습(GRPO / P2O / LoRA) 및 신경망 Autoencoder(PyTorch):** Black-box + ONNX CPU 경량 원칙 준수를 위해 제외.
- **31개 전체 성취기준 일괄 실행 및 HWP/PDF 시험지 조판 자동화:** 1배치(Train 4 / Val 4) 공진화 안정화 이후로 이연.

---

## 11. Resolved Decisions (확정 사항 — Doubt-Driven Reconciled)

1. **실호출 라운드 실행 통제:** `r2_baseline` 선실행은 생략한다. **v3 구현 완료 후에도** `r3_baseline`, 미니 Smoke, 8라운드 공진화 등 모든 `agy -p` 실호출 실행은 반드시 사용자의 명시적 허락을 받은 뒤에만 진행한다.
2. **`fastembed` 기본 임베딩 모델:** `BAAI/bge-m3` 확정(스레드 안전 싱글톤 락 1회 로드; 미지원 환경 시 `intfloat/multilingual-e5-small` 자동 폴백).
3. **저할당량 공진화 구조 (방안 2 확정):**
   - `Train 4 / Val 4` 명시적 일치 + **Stage 1/2 물리적 정보 병목 유지**(`hard_gate` 탈락 시 Solver/Judge 스킵).
   - **선택적 BPC:** Val 유효성 통과 문항에만 대표 기출 1건과 2-way BPC 적용(기출 `[fig1]`·배점 정규화).
   - **Stage 0 온디맨드 캐시:** 현재 배치 선택 앵커만 추출(~12~24 calls).
   - **라운드 경계 1-Step Judge 공진화:** 매 2~4라운드 경계(최대 2회)에서만 개정 + 캐시 초기화(Split-Brain 차단).
   - **예산:** 라운드당 `max_metric_calls = 16`, 8라운드 합계 **128 metric calls** (총 `agy` 호출 **~480~620회**, 라운드별 자동 체크포인트로 4라운드×2회 분할 실행 가능).
4. **CLI 모델 티어:** `gen_lm` / `solver_lm` / `judge_lm`은 `Gemini 4 Hydrogen (Low)`, `reflection_lm`은 `Gemini 4 Neon (Medium)` 유지(CLI 옵션으로 역할별 개별 오버라이드 가능).
5. **Windows / `gepa 0.1.4` 안정화 패치:** `agy_lm.py` stdin/이스케이프 길이 가드 + `OSError` 재시도 + 비-JSON 실패 처리, `gepa` UTF-8 커스텀 `Logger`, 커스텀 `ReflectionLM` 내부 템플릿 통합, 라운드 경계 압축·롤백, `IncrementalPCA` `len(X) >= n_components` 가드 + 재투영.
6. **Track A 토큰·하네스 최적화 (`$0` CLI 유지, 2026-12-07 TDD·실측 확정):**
   - **P0 역할별 토큰 원장 & 격리 `barelm` 프로필:** `AgyCLIModel`이 기본적으로 고정 격리 프로필(`~/.agy_barelm_profile`, `USERPROFILE`/`HOME` 오버라이드, OS Keyring 무인증 유지) + `--agent barelm`(`tools: []`, 1문장 시스템 지시, 중복 `no_tools_preamble` 제거) + 빈 `cwd` + `--disable-slash-commands`를 적용해 하네스 입력을 `14,780 → 2,465 tok`(**-83.3%**)으로 축소하고, 모든 호출(성공·실패·재시도)을 `lm_token_ledger.jsonl`과 `audit_summary.md` Section 7에 기록한다.
   - **A1 (Stage 2 Compact Blueprint & 정적 프리픽스):** `build_stage2_prompt`에서 청사진 JSON을 `separators=(",",":")`로 무손실 직렬화하고 정적 출력 계약 프리픽스를 상단에 고정한다.
   - **A2 (전 역할 로컬 스키마 우선 검증 + 1회 폴백):** `agy --json-schema`의 숨겨진 내부 멀티턴 루프(2~4× 중복 출력·입력 2.5× 증폭)를 제거하기 위해 Stage 1/2, Blind Solver, Rubric Judge, 2-Way BPC 모두 `schemas.call_lm_json()`으로 1차 `json_schema=None` 호출 후 `validate_json_schema()` 로컬 검증을 수행하고, 파싱·스키마 실패 시에만 `json_schema=schema` 1회 폴백을 실행한다.
   - **A3-v2 (Judge 역할별 경계 분리 뷰):** `BatchTask.to_audit_context(anchor_z_past=...)`가 `anchor_z_past` 커버리지 충족 시 1.5k 기출 원문과 Stage 1 전용 `a_design_rules`를 기출 요약으로 치환하되, `core_propositions`·`quant_ceiling`·3대 `audit_guards` 경계는 100% 무손실 보존한다(`hard_gate.py` 및 `02_curriculum/` 원본 무수정).
   - **E2E Smoke Test #1 실측:** Val 1태스크 풀 6콜(`gen` 2 + `solver` 1 + `judge` 1 + `bpc` 2) 총 **`39,217 tok`** (폴백 0회, 콜당 평균 `6,536 tok`, 기존 1라운드 `~856k` 대비 `~43~46%` 수준).
7. **실전 1라운드 스모크(`r3_track_a_smoke`) & 중심부/주변부 이원화 가드레일 (2026-12-07 확정):**
   - **1라운드 실측 (`r3_track_a_smoke`):** 84콜(실패·재시도 0회), 총 `721,688 tok` (`judge` 349,845 / 48.5%, `gen` 260,404, `solver` 58,837, `reflection` 52,602). `judge_coevolution.py`의 `--json-schema` 직접 호출(18콜)이 주병목임을 확인하고 `judge_coevolution.py` 및 `anchor_extractor.py`도 `call_lm_json()` + 1줄 JSON 키 힌트로 전환 완료.
   - **약식 검증 원칙:** `call_lm_json()` 프롬프트에는 반드시 1줄 JSON 키 힌트를 포함해야 폴백 2회 호출(`14,392 → 3,213 tok`)을 피할 수 있으며, 생성/판정 프롬프트에 인위적 글자수 상한·압축 지시를 넣으면 `thinking` 토큰이 `+40.9%` 역증가하므로 금지한다.
   - **이원화 가드레일 체계:** 상시 로드 중심부([03_gepa/AGENTS.md](file:///C:/Data/03_gepa/AGENTS.md) Golden Rule + [test_core_guardrails.py](file:///C:/Data/03_gepa/tests/test_core_guardrails.py) 3개 불변식)와 On-Demand 주변부([lm_tips.md](file:///C:/Data/04_docs_refs/guides/gepa/lm_tips.md), [arch_notes.md](file:///C:/Data/04_docs_refs/guides/gepa/arch_notes.md), 수동 점검 [audit_peripheral.py](file:///C:/Data/03_gepa/tests/audit_peripheral.py))로 분리 관리한다.
8. **MOO ε-Dominance · 통합 계약 · E2E 관통 TDD & 최소 실호출 Smoke (2026-12-07 확정):**
   - `moo_strategies.py`에 `_extract_validity_all` `all(...)` + `_count_valid` 회귀 차단 및 ε-Dominance(`eps_discrete=0.02`, `eps_continuous=0.03`, `len_ratio > 0.0` 실질 개선 요구)를 적용해 `r3_coevolve_cycle1`에서 관측된 `+10.9%~+12.7%` 횡보 비대 수락을 차단했다.
   - `test_v3_bloat_and_moo.py`에 `r3_coevolve_cycle1/round_02` 실로그 Replay 및 `make_gepa_evaluator(use_v3=True)`+`DynamicQDArchive`+`EvalDiskCache`+`oa.optimize_anything`+`select_winner_bootstrap_mdl` 풀 관통 E2E TDD를 추가해 `pytest 67/67 passed`, 최소 실호출 `run_gepa.py --mode smoke`(`calls=1, failures=0, 14.2s, 9,896 tok`) PASS를 확인했다.
   - **대기(DEFERRED):** MOO TDD 제안 B(`judge_coevolution.py` 4축 Pareto/MDL + `judges.py` compact blueprint + `evaluator.py` `conciseness_and_cleanliness` 토큰 패널티 통합)는 다음 세션에서 진행.
