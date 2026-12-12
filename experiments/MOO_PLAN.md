# Algo V3.1 Multi-Objective Optimization (MOO) 실험 기획서

> **목적:** 다른 독립 세션(Antigravity)이 추가 설명 없이 이 문서만 읽고 **Stage A + Stage B (`Code + LLM + Prompt`) 전체 알고리즘의 다목적 최적화(16회+ 평가, 3세대 진화)**를 즉시 실행·기록·분석할 수 있도록 작성된 자기완결형 실험 설계서.
> **최종 업데이트:** 2026-12-12 17:32 (Algo V3.2 승격 · Goodhart 방어 게이트 반영 · 단일 세션 Subagent 오케스트레이터(`neon medium`) 및 **세대별 전 문항 인간 평가(Human-Guided MOO) 트랙** 반영)  
> **실행 방식:** Author + Algorithm Critic은 **`barelm` (`model="gemini-4-hydrogen-low"`, `concurrency=3`)**로 실행해 `f6`/`f7` 토큰·호출·핸드오프를 정밀 계측하고, Eval Harness(Blind-Solver & Pairwise KICE Judge)는 **단일 Gemini Web 세션(`GEMINI_WEB_ORCHESTRATOR.md`, `eval_model="neon medium"`)**에서 컨텍스트 격리 Subagent로 병렬 실행 + 결정론적 채점기 [`experiments/moo_eval.py`](file:///c:/Data/experiments/moo_eval.py).

---

## 1. 실험 목표 및 핵심 철학

현재 기준선([SPEC-algo-v31.md](file:///c:/Data/SPEC-algo-v31.md))에는 아직 실증되지 않은 4가지 강한 가정(고착)이 들어 있다. 본 실험은 이 가정들을 변수화해 **의도적으로 깨뜨려 보면서**, **수학적 목적함수 5개 + LLM-as-a-Judge 2개(총 7D)** 위에서 **파레토 최적(Pareto Optimal) 알고리즘 아키텍처**를 실증적으로 발견한다.

> **Anthropic(Claude) 멀티에이전트 비판 & Context Rot 트레이드오프 반영:**
> - **과도한 멀티에이전트 분리(Fragmentation) 비판:** Anthropic(*Building Effective Agents*, *Multi-Agent Research System*)이 지적하듯 불필요한 에이전트 분할·세션 초기화는 ① 토큰 4~15배 팽창(입력 컨텍스트 중복 전송), ② 핸드오프 직렬화 과정의 암묵적 설계 의도 유실("전화기 게임 / 기억상실")을 유발한다.
> - **Context Rot (단일 컨텍스트 부패):** 반대로 단일 프롬프트에 도너·규칙·실패 초안을 무작정 몰아넣으면 주의력 희석(lost-in-the-middle)과 신호 대 잡음비 하락이 발생한다.
> - 따라서 본 실험은 두 상충 가치를 **목적함수 $f_7$ (컨텍스트·핸드오프 건전성)**으로 명시적 수치화해 $f_1 \dots f_6$과 함께 파레토 최적화한다.

### 절대 불변 경계 (Read-Only / 금지 사항)
- **수정 금지:** `01_datasets/`, `02_curriculum/`, `block_a_prime_eval/`, `sp_eval/`, `v3_19d` 스키마(`INV-1~5`).
- **조회 금지 (Old/New 함정):** `01_datasets/vectors/v3/unified_v3_287.db`의 `questions.standard_ids_json`은 리태깅 이전 원시값이므로 절대 사용 금지(`fair_vectors.primary_standard` / `tk.items`만 사용). `Archive/` 참조 금지.
- **외부 의존성 금지:** Python stdlib만 사용 (`moo_eval.py`, `verify_draft.py`, `stage_a_packager.py`).

---

## 2. 탐색 공간 (4대 결정 변수 — 기존 가정 파괴 축)

| 축 (key) | 기존 V3.1 기본값 | 대안 값 (가정 파괴) | 검증 가설 |
|---|---|---|---|
| `topology` | `serial_patch` (B1 1안 → Critic → 수정 → B2 1안 → Critic → 수정) | `branch_expand` (1회 호출로 서로 다른 B1 미니 스케치 3안 생성 → 최적 1안 선정 후 B2 확장)<br>`unified_oneshot` (B1/B2 분리 폐기, 1회 통합 B1+B2 생성 → Blind-Solve 후 1회 집중 수정)<br>`trap_first_reverse` (**오개념/함정 선행 역설계:** 핵심 오개념 3종 → 보기/선지 → 고밀도 자료 역산, `handoff=0`)<br>`best_of_3_tournament` (**무수정 Best-of-3 토너먼트:** 수정 루프 `max_revisions=0`, 독립 3안 생성 후 토너먼트 1등 선발) | B1→B2 순방향·땜질이 유리한가, 아니면 통합·역설계·**무수정 Best-of-3 선택 압력**이 평가원 기출 대비 품질을 압도하는가? |
| `guard_policy` | `strict_hidden` (Pink Elephant 우려로 `audit_guards` 생성기 완전 차단) | `positive_envelope` (허용 개념·연산 범위만 긍정형으로 3~5줄 명시)<br>`explicit_boundary` (핵심 심화 금지개념 3~5개를 직접 명시) | 최신 Gemini에서도 Pink Elephant가 실재하는가, 아니면 과도한 은폐가 수정 루프만 낭비하는가? |
| `donor_policy` | `tier_boost_3` (`KICE/G2` 우선 도너 카드 3건 풀 주입) | `zero_donor` (도너 없이 성취기준 명제 + `target_contract`만으로 생성)<br>`contrastive_1` (구조 도너 1건만 최소 주입, 어휘 고착 억제) | 도너 3건이 문항 품격을 높이는가, 아니면 기출 모방(고착)을 유발하는가? |
| `critic_mode` | `tag_with_key` (정답·해설 포함해 Critic에 전달) | `blind_solve` (`answer`/`solution_steps`/`distractor_mechanisms` 제거 후 Critic이 **직접 풀이** + 체감 `v3_19d` 태깅 + 감사) | 정답을 숨긴 Blind-Solve가 복수정답·출제 오류를 얼마나 더 잘 잡는가? |

---

## 3. 목적함수 7개 ($f_1 \dots f_7$, 모두 $[0, 1]$ 최대화)

단일 가중합의 왜곡을 피하기 위해 7차원 벡터로 **파레토 지배(Pareto Dominance)** 및 **Hypervolume(HV)**을 계산한다. 모든 수식은 [`experiments/moo_eval.py`](file:///c:/Data/experiments/moo_eval.py)에 결정론적으로 구현되어 있다.

1. **$f_1$ — 구조 충실도 (`Math`, Deterministic — 0.85 포화 게이트):**
   $$f_1 = \mathbb{I}(\text{INV-1..5 pass}) \cdot \min\!\left(1.0,\ \frac{\max(0,\ \cos(\mathbf{v}_{19D}^{\text{blind}},\ \boldsymbol{\mu}_{\text{target\_CA}}))}{0.85}\right)$$
   `goldilocks_thresholds.ca_axis_min_fidelity(0.85)` 이상이면 `1.0`으로 포화(Goodhart 법칙 방지: 창의적 문항이 중심점 복제본에 밀리는 현상 차단).

2. **$f_2$ — 블라인드 풀이 정합성 (`Math + Isolated Blind Solver`):**
   $$f_2 = 0.7 \cdot \mathbb{I}(\hat{y}_{\text{blind}} = y_{\text{author}}) + 0.3 \cdot \mathbb{I}(\text{ambiguity\_flags} = 0)$$
   `moo_eval.py strip-key`로 정답·해설을 제거한 문제지를 독립 Solver가 풀었을 때 정답 일치 여부 및 복수정답·모호성 플래그 0건 여부.

3. **$f_3$ — 어휘 참신성 & 주제 정합성 (`Math`, Deterministic):**
   $$f_3 = \text{clip}\!\left(1 - \frac{J_{\max}^{\text{2-gram}}}{0.45},\ 0,\ 1\right) \cdot \mathbb{I}(\text{topic\_kw\_hits} \ge 1)$$
   `287 DB + generated_pool/` 전체 대비 최대 2-gram Jaccard 여유도. 주제 이탈 꼼수 차단을 위해 대상 성취기준 키워드 1회 이상 매칭(`topic_kw_hits >= 1`)을 게이트로 결합.

4. **$f_4$ — 교과 안전성 (`Math + Isolated Auditor`):**
   $$f_4 = \max\!\big(0,\ 1 - 0.5 \cdot N_{\text{regex\_guard}} - 0.5 \cdot N_{\text{semantic\_guard}}\big)$$
   결정론적 심화 기호/공식 스캔 건수 + 격리 감사자의 `audit_guards_5.md` 위반 건수.

5. **$f_5$ — 실제 평가원/고2 기출 대비 블라인드 상대 품질 (`LLM-as-a-Judge`, Blinded Real-KICE Pairwise Benchmark):**
   초기 조악한 초안에 앵커링되는("쓰레기 기준선" 및 절대점수 인플레이션) 문제를 원천 차단하기 위해, **`01_datasets/vectors/v3/unified_v3_287.db`(Read-Only)의 해당 셀 실제 평가원(KICE)/고2 기출 앵커 문항**과 후보 문항을 **동일한 정규화 블라인드 스키마(`stimulus`, `figure_specs`, `stem`, `bogi`, `choices`)**로 변환하고 A/B 순서를 결정론적 50/50 셔플하여 독립 Judge에게 맞대결시킨다:
   $$f_5 = 0.5 \cdot W + 0.5 \cdot \text{clip}\!\left(0.5 + \frac{\overline{\Delta s}}{4},\ 0,\ 1\right)$$
   - $W \in \{1.0\text{ (승)},\ 0.5\text{ (무)},\ 0.0\text{ (패)}\}$: 실제 기출 앵커 대비 승패
   - $\overline{\Delta s}$: 4개 축(`coherence`, `distractor`, `depth`, `polish`, 각 1~5점)에서의 $(\text{후보} - \text{기출 앵커})$ 평균 점수 차
   - **해석:** $f_5 = 0.50$이 **실제 평가원/고2 기출과 동급(Parity)**이며, AI 특유의 장황한 저품질 초안은 기출에 패배해 $0.1 \sim 0.3$대로 즉시 떨어지고, 실제 기출을 능가할 때만 $0.75+$를 얻는다.

6. **$f_6$ — 비용·호출 효율 (`Math`, Deterministic):**
   $$f_6 = \frac{1}{1 + 0.25 \cdot \max(0,\ \text{calls\_used} - 2) + 0.05 \cdot \text{kTokens}}$$
   호출 수(`calls_used`)와 총 토큰(`kTokens`)에 대한 전체 자원 효율(멀티에이전트 토큰 팽창 직접 억제).

7. **$f_7$ — 컨텍스트·핸드오프 건전성 (`Math`, Deterministic — Context Rot vs 멀티에이전트 단절 트레이드오프):**
   $$f_7 = \underbrace{\frac{1}{1 + \max\!\big(0,\ \frac{\text{peak\_prompt\_kchars} - 4.0}{6.0}\big)}}_{\text{Anti-Context-Rot (단일 프롬프트 비대화 억제)}} \times \underbrace{\frac{1}{1 + 0.35 \cdot N_{\text{author\_handoffs}}}}_{\text{Anti-Fragmentation (저작 세션 단절 억제)}}$$
   - `peak_prompt_kchars`: Trial 내 단일 호출 최대 프롬프트 길이(천 자). 4,000자를 초과해 비대해질수록 Context Rot 위험 페널티.
   - `N_author_handoffs`: 독립 감사자(Critic/Judge)를 제외한 **저작(Authoring) 파이프라인 내부의 세션 초기화·핸드오프 횟수**(`B1→B2`, `B2→Revise`).
   - 단일 프롬프트 비대화(Context Rot)와 과도한 저작 에이전트 분할(Amnesia/Fragmentation)을 동시에 제어하며, 실제 결과물에 나타난 단절·땜질 증상은 $f_5$ (`coherence`, `polish`)에서도 이중 포착된다.

### 하드 실행가능성 게이트 (Hard Feasibility Gate) & 4D 핵심 파레토 (Goodhart's Law 방어 강화)
- **Hard Gate (`feasible = false` 즉시 탈락):**
  - `INV-1~5` 위반 (`f1 == 0`)
  - 심각한 SP 이탈 (`ca_cos < 0.75`)
  - 블라인드 풀이 오답 (`solved_answer != author_answer`)
  - **모호성 플래그 발생 (`ambiguity_flag_count > 0`, `BLIND_SOLVE_AMBIGUITY`)**
  - 표절 (`max_bigram_jaccard >= 0.45`)
  - 교과 가드 위반 (`f4 < 1.0`)
  - **최소 품질 하한 미달 (`f5 < 0.35`, `JUDGE_QUALITY_FLOOR` — 효율 축만으로 저품질 설정이 Rank 1에 남는 Goodhart 현상 차단)**
- **`f3` 주제 정합성 게이트:** `standards_enriched.json`(리스트 구조)에서 `curriculum_keywords`를 로드해 `topic_keyword_hit_count == 0`이면 `f3 = 0.0`으로 강제 차단.
- **4D 핵심 파레토 전선 & HV (`PARETO_KEYS = (f5, f3, f6, f7)`):** 안전·정합성·최소 품질은 Hard Gate로 엄격히 거르고, Rank-1 파레토 지배·UtopiaDist·Hypervolume(`[0,1]^4`)은 실제 상충하는 4개 핵심 축(**`f5` 기출 맞대결 품질 · `f3` 참신성 · `f6` 순수 알고리즘 효율 · `f7` 컨텍스트/핸드오프 건전성**)에서만 계산한다.
- **교차 모델(Cross-Model) 및 컨텍스트 격리:** Author/Algorithm Critic은 `barelm` (`gemini-4-hydrogen-low`)으로 돌려 `f6`/`f7`을 정밀 계측하고, Eval Harness(`unbiased_f2_solver`, `judge_pairwise_kice`)는 단일 Gemini Web 세션(`GEMINI_WEB_ORCHESTRATOR.md`, `eval_model="neon medium"`)에서 배치별 독립 Subagent로 병렬 실행한다.

---

## 4. 벤치마크 셀 구성 (과적합 방지)

- **Gen 0 ~ Gen 1 (탐색용 2셀 — 모든 설정 공통):**
  1. `DCI_13_SP_04_refine`: 성취기준 `1-02-01` · `SP_04`(개체매칭·공간모형, `hops=2`, `refine`) — 기존 `stage_a/runs/DCI_13_SP_04_refine/` 활용
  2. `DCI_13_SP_08_cross`: 성취기준 `1-02-01` · `SP_08`(자료경향·그래프, `hops=2`, `cross`) — 기존 `stage_a/runs/DCI_13_SP_08_cross/` 활용
- **Gen 2 (홀드아웃 일반화 검증 2셀 추가 — 미지 단원·극단 난이도):**
  3. `DCI_17_SP_11_refine`: 성취기준 `1-03-06` · `SP_11`(고난도 복합 개체 퍼즐, `hops=3`, `refine`) — `python stage_a/stage_a_packager.py --topic DCI_17 --ca SP_11 --mode refine --hops 3`
  4. `DCI_18_SP_07_bridge`: 성취기준 `2-01-04` · `SP_07`(정량계산, `hops=2`, `bridge`) — `python stage_a/stage_a_packager.py --topic DCI_18 --ca SP_07 --mode bridge --hops 2`

---

## 5. 3세대 진화형 실험 매트릭스 (총 16개 설정 = 16+회 테스트)

### Generation 0 — 병렬 직교 스크리닝 (12개 설정: `C00` ~ `C11`, 총 24 Trial)
각 설정을 위 탐색용 2셀(`DCI_13_SP_04_refine`, `DCI_13_SP_08_cross`)에서 실행한다. (Stage A 프롬프트 슬림화 + `figure_specs` 축·단위·핵심수치·대소관계 명시 규칙 전 설정 공통 적용.)

| Config ID | `topology` | `guard_policy` | `donor_policy` | `critic_mode` | 설계 의도 |
|---|---|---|---|---|---|
| `C00` | `serial_patch` | `strict_hidden` | `tier_boost_3` | `tag_with_key` | **현행 V3.1 베이스라인** |
| `C01` | `serial_patch` | `strict_hidden` | `tier_boost_3` | `blind_solve` | **단일 변수 대조:** Blind-Solve 단독 효과 |
| `C02` | `branch_expand` | `strict_hidden` | `tier_boost_3` | `blind_solve` | **토폴로지 대조 1:** B1 3안 분기 후 확장 |
| `C03` | `unified_oneshot` | `strict_hidden` | `tier_boost_3` | `blind_solve` | **토폴로지 대조 2:** B1/B2 분리 폐기 + 1회 통합 생성 |
| `C04` | `unified_oneshot` | `positive_envelope` | `contrastive_1` | `blind_solve` | **효율+가드 대조:** 긍정 범위 + 도너 1건 |
| `C05` | `branch_expand` | `positive_envelope` | `zero_donor` | `blind_solve` | **고착 파괴 극단:** 도너 0건 + 3안 분기 |
| `C06` | `serial_patch` | `explicit_boundary` | `contrastive_1` | `blind_solve` | **Pink Elephant 실증:** 명시적 금지경계 직접 투입 |
| `C07` | `branch_expand` | `explicit_boundary` | `tier_boost_3` | `tag_with_key` | **교호작용 확인:** 3안 분기 + 명시 가드 + 기존 Critic |
| `C08` | `trap_first_reverse` | `strict_hidden` | `tier_boost_3` | `blind_solve` | **토폴로지 대조 3:** 오개념/함정 선행 역설계 (`C01/02/03/10`과 5자 정면 대조) |
| `C09` | `trap_first_reverse` | `positive_envelope` | `zero_donor` | `blind_solve` | **급진 경량 조합:** 역설계 + 도너 0건 + 긍정 범위 (Anti-Rot & Anti-Anchoring) |
| `C10` | `best_of_3_tournament` | `strict_hidden` | `tier_boost_3` | `blind_solve` | **토폴로지 대조 4 (`max_rev=0`):** 무수정 3안 독립 생성 → 토너먼트 1등 선발 |
| `C11` | `best_of_3_tournament` | `positive_envelope` | `contrastive_1` | `blind_solve` | **선택압력+경량 조합 (`max_rev=0`):** Best-of-3 토너먼트 + 대조 도너 1건 + 긍정 범위 |

> Gen 0 완료 후 `python experiments/moo_eval.py analyze` 실행 → Rank-1 4D 파레토 엘리트, Hypervolume(`HV_0`), 4개 축별 주효과(Ablation) 표 확인.

### Generation 1 — 파레토 엘리트 교배 & 변이 (완료: `C12` ~ `C15`, `neon medium`)
- `C12` (`serial_patch + explicit_boundary + tier_boost_3 + blind_solve`): 우세 형질 교배
- **`C13` (`trap_first_reverse + explicit_boundary + tier_boost_3 + blind_solve`)**: 품질 특화 변이 → **4셀 기준 압도적 1위 (Algo V3.2 승격)**
- `C14` (`unified_oneshot + explicit_boundary + contrastive_1 + blind_solve`, `max_rev=0`): 효율 특화 변이 (`f5=0.109`로 Hard Gate 탈락)
- `C15` (`branch_expand + explicit_boundary + tier_boost_3 + blind_solve`): 취약점 보완 변이 (`f5=0.172`로 Hard Gate 탈락)

### Generation 2a — 홀드아웃 스트레스 테스트 (완료: `C04, C05, C12, C13` × `DCI_17_SP_11_refine, DCI_18_SP_07_bridge`, `neon medium`)
- **`DCI_18_SP_07_bridge` (`bridge` 모드 첫 실증)**: 4개 설정 모두 `f5=1.000` 통과. 특히 `C13`은 `calls=2, handoffs=0, f5=1.000, f6=0.517, f7=1.000` 달성. (`C05`는 `zero_donor`로 인해 `kw_hits=0 → f3=0.000` 적발.)
- **`DCI_17_SP_11_refine` (3홉 복합 퍼즐)**: 4개 설정 전원 `f5=0.031~0.125`로 `JUDGE_QUALITY_FLOOR` 탈락 → **다음 진화 타깃 확정**.

### Generation 2b+ — Human-Guided MOO 트랙 (매 세대 종료 시 전 문항 인간 직접 평가)
앞으로 모든 추가 MOO 세대는 **세대 종료 → 전 문항 인간 평가 → 피드백 반영 다음 세대 변이** 루프로 진행한다:
1. **세대 실행**: BareLM(`gemini-4-hydrogen-low`) Author + 단일 Gemini Web 세션(`GEMINI_WEB_ORCHESTRATOR.md`, `neon medium` 독립 Subagent 병렬 실행) → `--import-web-eval`.
2. **전 문항 인간 Eval 게이트 (Mandatory)**: 세대 완료 직후 해당 세대의 **모든 최종 문항(`b2_draft.json`) 전문(제시문·`figure_specs`·발문·`<보기>`·선지·정답)과 자동 지표(`f1..f7`), Judge 근거를 사용자에게 전부 출력**하고 직접 평가를 받는다.
3. **다음 세대 설계 반영**: 사용자의 실제 문항 평가(출제 가능성, 오답 매력도, 난이도 체감, 결함 지적)와 자동 지표를 결합해 다음 세대 변이 후보(`C16~`, 예: `SP_11` 3홉 제약 전파 퍼즐 전용 `puzzle_constraint_first`, 난이도별 모델 라우팅, 3-Ways 확장 셀)를 설계한다.

---

## 6. `barelm` (`gemini-4-hydrogen-low`) 커스텀 설정 · 상세 로깅 · 타 계정 이어하기 프로토콜

### 6.1 `barelm` 기본값 대비 커스텀 변경 사항 (`experiments/moo_configs.json` · `experiments/moo_runner.py`)
`barelm` 기본값(`concurrency=4, timeout=120s, retries=1, log_path=~/.gemini/...`)을 MOO 장시간 배치·타 계정 이어하기에 맞춰 아래와 같이 변경 적용했다:
- `model="gemini-4-hydrogen-low"` (CLI `--model`로 변경 가능)
- `concurrency=3` (4→3: 멀티스텝 JSON 파이프라인에서 `429` 버스트 제한 완화, `--concurrency`로 조절 가능)
- `timeout=180.0` (120→180s: 3안 분기 `branch_expand`·복합 표상 한국어 수능 JSON 생성 타임아웃 방지)
- `retries=2` (1→2: 일시적 JSON 파싱/네트워크 오류 자동 복구)
- `log_path="experiments/barelm_calls.jsonl"` (`~/.gemini` 대신 워크스페이스 내부에 저장해 **계정이 바뀌어도 전체 호출 로그가 유지됨**)

### 6.2 타 계정 할당량 이어하기(Cross-Account Resume) 로그 인벤토리
현재 계정 할당량이 소진되어도(`BareLMQuotaError` 감지 시 종료 코드 `42`로 안전 종료), 아래 5개 파일이 `c:\Data\experiments\`에 자동 보존되므로 **다른 계정의 Antigravity에서 동일 명령만 다시 실행하면 완료된 스텝·Trial을 자동 스킵하고 끊긴 지점부터 그대로 이어진다**:

| 파일/폴더 | 역할 |
|---|---|
| `experiments/moo_configs.json` | 세대별 설정 매트릭스 (`C00`~`C07` 탑재; Gen 1 `C08`~`C11`, Gen 2 `C12`~`C15` 추가) |
| `experiments/moo_progress.log` | 타임스탬프별 실행·완료·오류·할당량 소진(`QUOTA-STOP`)·`BareLM.summary()` 상세 로그 |
| `experiments/moo_state.json` | 현재 상태(`COMPLETED` / `QUOTA_EXHAUSTED` / `PARTIAL_ERROR`), 완료/잔여 `(config, cell)` 목록, 최신 Pareto/Knee/HV |
| `experiments/barelm_calls.jsonl` | `BareLM` 원시 호출 단위 로그 (지연 시간, 입력/출력/사고 토큰, 스로틀 횟수) |
| `experiments/runs/<config_id>/<cell_id>/` | 스텝별 중간 체크포인트 (`b1_draft.json`, `b2_draft.json`, `b2_blind_input.json`, `blind_critic.json`, `judge.json`, `usage.json`) — **Trial 도중 할당량 소진 시에도 완료 스텝 재사용** |
| `experiments/moo_results.jsonl` | 완료 Trial의 7D 목적함수(`f1..f7`) + `feasible` + 토큰·`peak_prompt_chars`·`author_handoffs` 누적 기록 |
| `experiments/moo_report.md` | 최신 세대별 HV, 파레토 전선, Knee Point, 4축 Ablation 자동 리포트 |

### 6.3 즉시 실행 & 이어하기 명령어
```powershell
# 0. 드라이런 검증 (LLM 호출 0회, 4셀·8설정·프롬프트 정상 확인)
python experiments/moo_runner.py --gen 0 --cell-group all --dry-run

# 1. Generation 0 실행 (할당량 소진 시 다른 계정에서 똑같은 명령을 다시 치면 자동 이어하기!)
python experiments/moo_runner.py --gen 0

# 2. 중간/최종 파레토·HV·주효과 분석 리포트 갱신
python experiments/moo_eval.py analyze --results experiments/moo_results.jsonl --out-md experiments/moo_report.md

# 3. Generation 1 실행 (moo_configs.json에 C08~C11 추가 후)
python experiments/moo_runner.py --gen 1

# 4. Generation 2 홀드아웃 스트레스 테스트 (상위 파레토 후보 + C00을 미지 2셀에서 실행)
python experiments/moo_runner.py --configs C00,<top1>,<top2>,<top3> --cell-group holdout
```

### 6.4 Trial 1건 내부 파이프라인 (`moo_runner.py` 자동 수행)

**핵심 원칙:** Generator, Blind-Solve Critic, LLM-as-a-Judge는 모두 **`barelm`의 완전 무상태(tool-less, single-turn) 호출**로 격리 실행해 컨텍스트 오염과 자가 채점 편향을 0으로 만들고, `return_usage=True`로 정확한 `calls_used`와 `totalTokens`를 `usage.json`에 누적한다.

### Step 1. Generator 호출 (`lm.ask_json`)
- 입력: 해당 `run-dir`의 `generator_context.json`, `context_slices/b1_scope_1to4.md`, `context_slices/b2_core_propositions.md`.
- `config`에 따라 입력 변형:
  - `donor_policy == "zero_donor"`: `donors` 섹션 제외하고 성취기준·`target_contract`만 투입.
  - `donor_policy == "contrastive_1"`: 최상위 도너 1건만 투입.
  - `guard_policy == "positive_envelope"`: `b1_scope_1to4.md`의 허용 범위 요약 3~5줄 강조.
  - `guard_policy == "explicit_boundary"`: `audit_guards_5.md`의 핵심 금지 심화개념 3~5개만 bullet로 투입.
- 출력 저장: `experiments/runs/<config_id>/<cell_id>/b2_draft.json`
  ```json
  {
    "stimulus_blocks": ["..."],
    "figure_specs": ["..."],
    "stem": "...",
    "bogi": ["ㄱ. ...", "ㄴ. ...", "ㄷ. ..."],
    "choices": ["① ...", "② ...", "③ ...", "④ ...", "⑤ ..."],
    "answer": 3,
    "solution_steps": ["..."],
    "distractor_mechanisms": {"1": "...", "2": "...", "4": "...", "5": "..."}
  }
  ```

### Step 2. 정답 제거 (`strip-key`) & Blind-Solve Critic Subagent 실행
1. 먼저 정답·해설을 기계적으로 제거한다:
   ```powershell
   python experiments/moo_eval.py strip-key --draft-json experiments/runs/<config_id>/<cell_id>/b2_draft.json --out-json experiments/runs/<config_id>/<cell_id>/b2_blind_input.json
   ```
2. **독립 `lm.ask_json` 호출**로 `b2_blind_input.json` + `auditor_context.json` + `context_slices/audit_guards_5.md`만 투입(`critic_mode == "tag_with_key"`인 `C00`/`C07`만 예외로 `b2_draft.json` 투입, 단 최종 $f_2$ 측정을 위해 독립 Blind Solver 1회는 항상 `b2_blind_input.json`으로 실행).
3. 출력 저장: `experiments/runs/<config_id>/<cell_id>/blind_critic.json`
   ```json
   {
     "solved_answer": 3,
     "ambiguity_flags": [],
     "pat_6way": "entity_matching",
     "hops": 2,
     "b_tags": ["b_model_spatial", "b_table"],
     "b_multi_panel": true,
     "cross_panel_link": true,
     "hidden_masking": 0.5,
     "semantic_guard_violations": []
   }
   ```
   *(필요 시 `topology` 정책에 따라 1회 수정 루프 수행 후, 최종본에 대해 Step 2를 다시 실행해 신선한 `blind_critic.json` 확보.)*

### Step 3. 독립 LLM-as-a-Judge 호출 (`lm.ask_json`)
- **별도 무상태 `lm.ask_json` 호출**로 `b2_draft.json`과 `target_sp` / `target_hops` / 성취기준 설명만 투입 (**Config ID, 도너 ID, 생성 과정 일체 비공개**).
- 출력 저장: `experiments/runs/<config_id>/<cell_id>/judge.json`
  ```json
  {
    "coherence": 4,
    "distractor": 4,
    "depth": 5,
    "polish": 4,
    "rationale": "한 줄 근거 요약"
  }
  ```

### Step 4. 결정론적 채점 & JSONL 기록 (`moo_eval.py`)
```powershell
python experiments/moo_eval.py record `
  --config-id C01 --generation 0 --cell-id DCI_13_SP_04_refine `
  --run-dir stage_a/runs/DCI_13_SP_04_refine `
  --draft-json experiments/runs/C01/DCI_13_SP_04_refine/b2_draft.json `
  --blind-critic-json experiments/runs/C01/DCI_13_SP_04_refine/blind_critic.json `
  --judge-json experiments/runs/C01/DCI_13_SP_04_refine/judge.json `
  --topology serial_patch --guard-policy strict_hidden --donor-policy tier_boost_3 --critic-mode blind_solve `
  --calls-used 4 --ktokens 12.5
```

### Step 5. 세대별 파레토·Hypervolume·주효과 분석
```powershell
python experiments/moo_eval.py analyze --results experiments/moo_results.jsonl --out-md experiments/moo_report.md
```

---

## 7. MOO V2 전면 개혁 방향 (`2026-12-12 23:15` Idea-Refine 확정)

> 상세 원페이저: [`experiments/MOO_V2_REFORM_IDEA.md`](file:///c:/Data/experiments/MOO_V2_REFORM_IDEA.md)

기존 Gen 0~2a의 7D(`f1..f7`) 파레토, 1:1 단일 기출 앵커 맞대결, Stage A 3분할 레거시를 전면 개혁해 다음 원칙으로 Gen 2+를 재설계한다.
1. **Stage A 레거시 전면 폐지 & 단일 통합 번들**: `b1`/`b2`/`audit` 3분할 및 `recipe_proposals`·`hitl_overrides`·`anti_g1_diagnostics` 삭제 → `DCI × SP` + `standardrefined`(4.5K) + 초반 `forbidden` + **확률적 유사 기출 2문제**.
2. **확률적 기출 샘플링 & Anti-Ignore**: `KICE`(1순위) > `G2`(2순위) > `G1`(3순위) 서로 다른 확률로 유사 기출 2문제 비복원 추출(`KICE` 또는 `G2` 최소 1개 이상), 출력 JSON에 `referenced_past_items`(참고 기출 ID + 참고 부위) 명시 강제 + 주입 2문제 대비 복사 상한 차단. *(Focus Seed · SP 3문제 · LLM 자체 Pull · 2-Track 챔피언 폐기, **1-Champion** 집중.)*
3. **목적함수 & LLM Eval 개혁**: Binary Hard Gate(Blind-Solve 유일해 · `forbidden`/`tier3` · 참고 명시 & 복사 차단 · `SP` 정합) + **블라인드 다자 리그(`R_league`: 실제 `KICE` 2문항 + 직전 세대 챔피언 고정 앵커)** + 실질 다양성(`D`) + 통합 비용 1축(`C`).
4. **인간 Eval 개혁 (1:1 Active Arena + 3축 차등 채점 + 4대 가시성)**:
   - 병렬 8개 후보를 **1:1 A/B Active Swiss / Bradley-Terry(TrueSkill) 근사 추정(8~12회, Hard Gate 컷 시 5~9회)**으로 서열화.
   - 3축 차등 채점: ① 추론·변별 깊이, ② 오답·함정 매력도, ③ 완성도·교과 정합성.
   - 4대 가시성 HTML/Markdown Diff 리포트: ① 결과 문항 전문(+참고 기출 하이라이트), ② Algo 전체(`Code + Prompt + LLM`), ③ Algo Diff, ④ 동일 셀 문항 Before/After. 인간 순위가 LLM 리그 순위를 오버라이드해 다음 세대 직렬 진화 부모 확정.
