# Main Plan: 통합과학 1·2 출제 설계 논리($Z$) 추출 — PromptCoT 2.0-X (Track 4: Option B)

> **기준 문서 출처**
> - [track_4_promptcot_2_0_em_3_track_multivocal_synthesis.html](file:///C:/Data/Z%20extract%20papers/track_4_promptcot_2_0_em_3_track_multivocal_synthesis.html)
> - [모드-붕괴와-사후분포-붕괴.md](file:///C:/Data/Z%20extract%20papers/모드-붕괴와-사후분포-붕괴.md)

---

## 1. 프로젝트 의도 및 목표 (Confirmed Statement of Intent)

- **Outcome:** 통합과학 1·2 기출에서 최종 문항($B$)을 직접 양산하는 대신, **사람이 이해하고 개입할 수 있는 독립적 출제 설계 논리($Z$)**를 추출하는 **Track 4: Option B (PromptCoT 2.0-X Sweet Spot)** 파이프라인을 **V1(파일럿 37문항 텍스트 데이터 패키지) → V2(Option B 코드 구현 및 Fail-Fast 검증) → V3(250+문항 확장)** 순으로 구축한다.
- **User:** 추출된 $Z$(함정 설계, 자료 마스킹, 추론 경로, 오답 논리)를 통합과학 문항 출제의 기반으로 활용하는 본인.
- **Why Now:** V2 학습 코드를 먼저 짜면 `A` 공개 수준 오류(과다 공개 → Posterior Collapse, 과소 공개 → 환각)와 자료 텍스트화 품질 문제로 대규모 재작업이 발생한다. 파일럿 **37문항**으로 작업 폴더(S0)와 텍스트 전용 `(A, B)`·초기 `Z` 시드(V1)를 먼저 고정해야 붕괴 없는 V2 진입이 가능하다.
- **Constraint (보유 자원 및 제약):**
  - **추가 현금 지출 없음:** 보유 자원(Antigravity Pro 2계정, Colab 200 CCU×2, GCP 크레딧 `$300`×2 / `$10`×2, Intel Iris Xe 노트북 CPU) 내에서만 운용.
  - **100% 순수 텍스트 전용:** `A`·`B`·`Z` 모두 텍스트/구조화 JSON만 사용 (SVG·이미지 입력 완전 배제, 문항 내 표·그래프·도식은 고충실도 텍스트 묘사로 변환).
  - **경량 화이트박스 모델:** 텍스트 전용 베이스 모델 1개(**7B~14B**) + **LoRA 어댑터 2개**(인코더 $\phi$, 디코더 $\theta$).
  - **GCP 단기 대여 + Human-in-the-Loop:** L4(24GB) / A100(40GB) Spot VM을 **20~40분 단위(1세대)**로 실행 → `Z` 덤프 저장 후 자동 `shutdown` → 로컬에서 인간 직접 `Z` 검수·선별.
- **Out of Scope:**
  - Option C 전용 기술 (`Stitch` 자동 추상화 압축, `Voyager` 동적 라이브러리 $D$, 동적 $Q_t$ 자동 확장, `Twisted VSMC`, `δ-VAE`).
  - 32B~70B 대형 모델로 최종 문항 $B$ 직접 양산.
  - SVG 생성 또는 VLM(멀티모달 이미지 입력) 학습 파이프라인.
  - V1 단계에서의 잔여 학평 250문항·선별 기출 837문항 일괄 처리 및 V2 학습 코드 구현.

---

## 2. Track 4: Option B 핵심 아키텍처 명세

### 2.1 해결하려는 4대 구조적 실패 모드

| 실패 모드 | 핵심 증상 | Option B 해결 메커니즘 |
| --- | --- | --- |
| **모드 붕괴 (Mode Collapse)** | `T=0.0` 단일 디코딩으로 뻔한 풀이 패턴 1개만 반복, 다양성 상실 | `GFlowNet TB` 다중 모드 탐색 + `FunSearch 다중 섬` + `PLR 후회 커리큘럼` |
| **사후분포 붕괴 (Posterior / Rate-Distortion Collapse)** | 디코더($p_\theta$)의 자기회귀 용량이 과도하거나 `A`에 힌트가 너무 많아 $Z$를 무시($D_{KL} \to 0$) | `7B~14B` 적정 체급 디코더 + Sweet Spot `A` + `Lagging E-step(K=3)` + `Free Bits` + `KL Balancing(0.8/0.2)` + `KL 웜업` + 자동 개입 검정($\Delta_{\text{ablate}}$) |
| **사후분포 근사 오차 (Amortization Gap)** | 단일 신경망 근사·단일 샘플 편향으로 진짜 최적 $Z$ 분포와 괴리 | E-step `K=8` 샘플링 + M-step `IW-MLE (K=4~8)` 중요도 가중 학습 |
| **모델 붕괴 (Model Collapse)** | AI 합성 데이터로 체크포인트를 연속 미세조정할수록 오류 누적·꼬리 분포 소멸 | 매 세대 `베이스 재초기화 (ReST-EM)` + `원본 앵커 혼합 (γ=0.25)` + 검증 필터 |

### 2.2 트랙 간 3대 충돌 해소 규칙 (Option B 적용판)

1. **Free Bits(정보 보존) vs. TopK 희소성(정보 압축):** Free Bits 하한($\lambda_{\text{free}} \ge 1\text{ nat}$)은 전체 벡터가 아니라 **활성 핵심 슬롯 $Z_{\text{core}}$ 내부에만 적용**하고, 문체·배경 등 잔여 엔트로피는 직교 분리된 $Z_{\text{nuisance}}$로 배출한다.
2. **GFlowNet 다중 모드 다양성 vs. 일관된 슬롯 구조:** 여러 전략 모드를 하나의 풀에 섞지 않고 `FunSearch 다중 섬(Islands)`으로 분리 진화시켜 서로 다른 출제 전략 모드가 공존하게 한다.
3. **고정 Q-Matrix vs. 유연한 슬롯 수(병합·확장 필요):** Option C의 무거운 자동 압축(`Stitch`) 대신, **실전 타협안(Option B + 가벼운 동적 관리)**을 채택한다.
   - *학습 중:* 최대 슬롯 상한(예: 6~8칸)을 열어두고 문제에 필요한 개념 슬롯만 가변 활성화(나머지는 `0` 마스킹).
   - *세대 종료 시(반자동 Sleep):* 로컬에서 쌓인 `Z` 덤프를 사람이 검토해 중복 슬롯은 병합하고 새 출제 기법은 Q-Matrix에 추가한 뒤 다음 세대(`베이스 재초기화`)에 반영한다.

### 2.3 통합 수식 (Option B 목적함수)

- **E-step 목적함수 (인코더 LoRA $q_\phi$ 학습, M-step 1회당 $K_e = 3$회 선행 업데이트):**
  $$\mathcal{L}_{\text{E-step}}(\phi) = \mathcal{L}_{\text{GFN-TB}}(q_\phi ; R_{\text{mono}}) + \beta(t) \cdot \max\Big(\lambda_{\text{free}}, \; 0.2 \, D_{KL}\big(q_\phi \parallel \text{sg}[p_\theta]\big)\Big) + \eta \cdot \mathcal{L}_{\text{orth}}(Z_{\text{core}}, Z_{\text{nuisance}})$$
  - 보상 $R_{\text{mono}} = \log p_\theta(x \mid z, A) + \log p_\theta(z \mid A) + \Delta_{\text{ablate}}(x; z_{\text{core}})$
  - 스케일이 다른 세 손실(GFlowNet TB, KL, 직교 손실)은 `EnCodec Loss Balancer`로 매 스텝 기울기 크기를 자동 정규화한다.

- **M-step 목적함수 (디코더 LoRA $p_\theta$ 학습, 다중 샘플 $K = 4\sim8$):**
  $$\mathcal{L}_{\text{M-step}}(\theta) = -\sum_{k=1}^{K} \tilde{w}_k \log p_\theta\big(x \mid z_{\text{core}}^{(k)}, z_{\text{nuis}}^{(k)}, A, Q\big) + 0.8 \, D_{KL}\big(\text{sg}[q_\phi] \parallel p_\theta\big)$$
  - $\tilde{w}_k$: 자기정규화 중요도 가중치(Self-Normalized Importance Weights).
  - Option B에서는 $Q$를 세대 내 고정 행렬로 사용하며, `stitch_abstraction_sleep` 단계를 제외한다.

### 2.4 Option B 5단계 파이프라인 & 19개 전체 기술 명세

| 파이프라인 단계 | 포함 기술 (총 19개) | 핵심 역할 |
| --- | --- | --- |
| **1. A·B·Z 구조 (6)** | ① 정적 Q-Matrix 슬롯 마스킹<br>② iVAE 최소 대조 쌍($A, A'$)<br>③ TopK / Nuisance $Z$ 분리<br>④ Slot Attention 경쟁 정규화<br>⑤ 직교 불일치 손실($\mathcal{L}_{\text{orth}}$)<br>⑥ 자동 개입 검정($\Delta_{\text{ablate}}$) | 개념 1:1 전담 슬롯 강제, 개념 흡수 억제, $Z_{\text{core}}$와 문체/배경($Z_{\text{nuisance}}$) 직교 분리, 슬롯 제거 시 $B$ 확률 하락 검증으로 장식용 $Z$ 차단 |
| **2. E-step 추론 (3)** | ⑦ GFlowNet TB (`K=8` 샘플링)<br>⑧ Lagging E-step ($K_e=3$)<br>⑨ STaR 역추론 (`star_backward_rationalize`) | 보상 비례 다중 모드 탐색, 인코더 3회 선행 학습으로 정보 확보, 실패한 고난도 쌍에 정답 $B$ 힌트를 주고 역추론해 난이도 벽 돌파 |
| **3. 붕괴 방지·균형 (4)** | ⑩ Free Bits ($\lambda_{\text{free}} \ge 1\text{ nat}$, $Z_{\text{core}}$ 내부)<br>⑪ KL Balancing (`0.8 / 0.2`, `sg` 분리)<br>⑫ KL 웜업 / Cyclical 어닐링 ($\beta(t)$)<br>⑬ EnCodec Loss Balancer | $Z_{\text{core}}$ 정보량 하한 강제, 사전분포($p_\theta$)가 사후분포($q_\phi$)를 80% 비중으로 추적, 초반 붕괴 완화, 이질적 손실 간 기울기 스케일 자동 정규화 |
| **4. M-step 갱신 (2)** | ⑭ IW-MLE (`K=4~8` 중요도 가중)<br>⑮ 베이스 재초기화 (`ReST-EM`, LoRA 리셋) | 다중 $Z$ 샘플 가중 학습으로 근사 오차 감소, 매 세대 LoRA 2개만 리셋 후 누적 검증 데이터로 재학습해 오류 누적 차단 |
| **5. 외곽 루프·관리 (4)** | ⑯ 외부 검증 필터 (파이썬 규칙 + 인간 검수)<br>⑰ FunSearch 다중 섬 (Islands)<br>⑱ PLR 후회 커리큘럼<br>⑲ 원본 앵커 혼합 ($\gamma=0.25$, `D_anchor`) | 불량 $Z$·수치 모순 차단, 전략 모드별 독립 진화, 학습 효용(후회도) 높은 개념 조합 우선 샘플링, 원본 시드 25% 고정 혼합으로 Model Collapse 방지 |

### 2.5 본 프로젝트 맞춤형 실전 설계 원칙

1. **Sweet Spot `A` 공개 경계선 (원자료 vs. 출제 가공 분리):**
   - **`A`에 넣을 것 (과학적 진실성·경계선):** Q-Matrix 개념 태그 + 교과서에서 오프라인 추출한 **원자적 개념 카드(2~3줄 핵심 정의·제약)** + **가공 전 원자료**(라벨이 열린 Fact Table / 수치 없는 정성적 실험 팩트 / 오류 방지용 안전한 데이터 스키마).
   - **`Z`에 남길 것 (출제 설계 논리):** 변수 마스킹(`㉠, ㉡`), 빈칸(`?`) 위치, 함정 구간 설계, 역추론 경로, 오답 선지 논리.
   - **한 줄 자가 검증:** *"`A`만 보고 10초 만에 문제 `B` 초안이 바로 써지는가?"* → 바로 써지면 **과다 공개(Posterior Collapse 위험)**, 자료 수치·함정 논리를 한 번 더 설계해야 하면 **적정 공개(Sweet Spot)**.
2. **화이트박스 1모델 + LoRA 2개 구조:**
   - 베이스 모델($\theta_{\text{base}}$, 7B~14B)을 VRAM에 1개만 동결 로드하고, **LoRA A($\phi$: 인코더 $q_\phi$)**와 **LoRA B($\theta$: 디코더 $p_\theta$)**를 스위칭한다.
   - 세대 종료 시 베이스 모델을 재로드할 필요 없이 **LoRA 어댑터 2개만 초기화**하면 `ReST-EM` 베이스 재초기화가 완료된다.
3. **GCP Spot VM 단기 대여 전략:**
   - **초기 파이프라인 검증 (7B~8B QLoRA):** `L4 (24GB, g2-standard-4)` Spot VM (~30~45분/세대, `$0.2~0.5`/세대).
   - **본격 `Z` 추출 (14B LoRA/QLoRA):** `A100 (40GB, a2-highgpu-1g)` Spot VM (~15~20분/세대, `$0.5~1.2`/세대, OOM 스트레스 해소).
   - **필수 자동 종료:** `python run_gen.py && gsutil cp z_dump.json gs://... && sudo shutdown -h now`로 `Z` 저장 즉시 GPU 과금 중지.

---

## 3. 단계별 실행 로드맵 (V1 → V2 → V3)

### V1: 파일럿 37문항 텍스트 전용 데이터 패키지 구축 *(현재 최우선)*

> **파일럿 대상:** 2028학년도 수능 통합과학 예시문항 **37문항** (평가원 본 예시 **25문항** + 개편안 시안 **12문항**).  
> **완료 기준:** 37문항(+ 파생 대조 쌍 포함 약 60~70개 시드)의 순수 텍스트 `(A, B, Z_core, Z_nuisance)` 패키지와 고정 Q-Matrix가 검수 완료되어 V2 코드에 즉시 투입 가능한 상태.

#### S0. 작업 폴더 정비 & 파일럿 37문항 자산 회수 *(✅ 완료)*
- **라이브 작업 폴더 구조 (`C:\Data\work\`):**
  ```text
  C:\Data\work\
  ├── pilot37\
  │   ├── db\           # pilot_kice25.db (.gitignore) & pilot_kice25.json (25문항, 1:1 동기화 완료)
  │   ├── images\       # 파일럿 37문항 참조 PNG (.gitignore, 37장 전수 육안 대조 완료)
  │   └── outputs\      # S1~S3 산출물 (text_items, atomic_cards, ab_pairs, q_matrix, z_seeds) — 대기
  └── reference\
      ├── rubric_json\  # v1(domains, standards) & v2(v2_2_kice_2028_samples 37건 정제 완료 등)
      └── rubric_pdf\   # 22개정 교육과정·성취수준 PDF 3종 (.gitignore)
  ```
- **격리 유지 (`Archive\` 읽기 전용):**
  - 무거운 교과서·지도서 PDF(`Archive\raw\02_reference\textbooks\`)는 `Archive`에 그대로 두고, S1에서 필요한 개념만 오프라인 발췌해 2~3줄 텍스트 카드로 추출한다.
  - 학평 250문항 이미지 및 전체 `questions.db` 원본은 `Archive`에 보존하고 V3 확장 시 회수한다.
- **완료된 V1 사전 정비:**
  - 37문항 PNG 전수 육안 대조로 `v2_2_kice_2028_samples.json`(32건) 및 `pilot_kice25.json/.db`(9건)의 PUA 깨짐·분수/첨자 이탈·누락 대화/그래프·푸터 오염·정답 스포일러 전수 수정 완료.
  - V3(250+837문항) 재사용을 위한 추출 Diff Few-Shot 35건([extraction_diff_fewshot.jsonl](file:///C:/Data/docs/extraction_qa/extraction_diff_fewshot.jsonl)) 및 QA 가이드([extraction_qa_guide.md](file:///C:/Data/docs/extraction_qa/extraction_qa_guide.md)) 작성 완료.
  - [Readme.md](file:///C:/Data/Readme.md), [.gitignore](file:///C:/Data/.gitignore), [git_tracking_policy.md](file:///C:/Data/docs/git_tracking_policy.md) 갱신 및 Git 커밋 완료.

#### S0.5. V1 산출물 스키마 확정 & 골든 샘플 3문항 캘리브레이션 *(▶ 다음 최우선 작업)*
- `work\pilot37\outputs\` 5종 파일(`text_items.jsonl`, `atomic_cards.json`, `q_matrix.json`, `ab_pairs.jsonl`, `z_seeds.jsonl`) 스키마 확정.
- 대표 3문항(표 중심 1, 그래프/도식 중심 1, 복합 개념 1)만 S1 → S2 → S3(대조 쌍 1개 포함)까지 End-to-End로 먼저 작성해, Sweet Spot `A` 공개 수위("10초 자가 검증")와 `Z_core / Z_nuisance` 입도를 합의한 뒤 37문항 본 작업에 진입한다.

#### S1. 문항 자료의 고충실도 텍스트 묘사 변환 & 원자적 개념 카드 추출
- `work\pilot37\images\`의 37장을 육안/멀티모달 참조하여, 문항 내 모든 표·그래프·실험 도식을 **SVG·이미지 없이 100% 순수 텍스트/마크다운 표 묘사**로 변환한다.
  - 핵심 기준: 축 이름·단위·수치·경향성·기호(`㉠, ㉡`, `?`) 누락 및 오독 0건.
- `work\reference\rubric_json\`(`standards.json`, `v2_2_kice_2028_samples.json`)과 `Archive\raw\02_reference\textbooks\`를 참조해, 37문항에 등장하는 핵심 개념별로 **2~3줄짜리 '원자적 개념 카드'(정의·허용 공식·교과 범위 제약)**를 작성한다.

#### S2. Sweet Spot `(A, B)` 쌍 구축 & 고정 Q-Matrix 정의
- 37문항 각각에 대해 **`A`(개념 태그 + 원자적 개념 카드 + 가공 전 원자료/정성 팩트/스키마)**와 **`B`(S1 텍스트 묘사가 통합된 완성 문항 + 정답)**를 JSONL로 분리 구축한다.
- `rubric_json`의 성취기준·개념 태그를 기반으로 파일럿 37문항용 **고정 Q-Matrix(이진 개념표)**를 확정한다.
- 37문항 전수에 대해 **한 줄 자가 검증**("`A`만 보고 10초 만에 `B`가 써지지 않는가?")으로 과다·과소 공개를 검수한다.

#### S3. iVAE 최소 대조 쌍(`A, A'`) & Cold Start/`D_anchor` 초기 `Z` 시드 생성
- 37문항 중 핵심 개념 1개만 교체·제거한 **최소 대조 쌍(`A, A'`)**을 설계해 총 **약 60~70개** 규모의 시드 풀을 구성한다.
- 각 쌍에 대해 **`Z_core`(개념별 독립 추론·함정·마스킹 슬롯)**와 **`Z_nuisance`(문체·배경·형식 등 잔여 정보)**를 분리 작성하고 본인이 직접 검수해 `D_anchor`(Cold Start + 원본 앵커 25% 혼합용)를 확정한다.

---

### V2: Track 4 Option B 코드 구현 & 37문항 Fail-Fast 검증

1. **Cold Start (Gen 0):** `7B~8B` 텍스트 베이스 모델에 V1 `D_anchor`(약 60~70개)를 1~2 epoch 가볍게 SFT하여 초기 LoRA 2개($q_\phi^{(0)}, p_\theta^{(0)}$)와 `Z_core / Z_nuisance` 출력 포맷을 잡는다. *(과적합 금지 — 초기 모드 다양성 보존)*
2. **Option B 1세대 실행 (GCP L4 Spot VM, 20~40분):**
   - E-step(`GFlowNet TB K=8`, `Lagging K_e=3`, `Free Bits`, `KL 0.2`, `L_orth`, `Loss Balancer`, `Δ_ablate`) → M-step(`IW-MLE K=4~8`, `KL 0.8`) → `z_dump.json` 저장 → 자동 `shutdown`.
3. **Human-in-the-Loop 검증 & 반자동 슬롯 관리 (로컬):**
   - 파이썬 규칙 스크립트로 포맷·수치 모순 1차 필터링.
   - 본인이 로컬에서 `z_dump.json`을 직접 검수해 고품질 `Z`만 `islands`에 편입하고, 중복 슬롯 병합·신규 출제 기법 슬롯 추가 후 `D_anchor(25%) + islands(75%)`로 다음 세대(`베이스 재초기화`) 준비.
4. **4-Phase Z 검증 게이트 (Fail-Fast):**
   - **Phase 0 (기초 비붕괴):** 활성 슬롯 비율 $\ge 85\%$, 조건부 상호정보량 $I(X;Z\mid C) > \lambda_{\text{free}}$, 단조성 위반율 $< 2\%$.
   - **Phase 1 (개념 격리):** 표적 슬롯 교체 시 무관 속성 보존 $\ge 90\%$ & 표적 변화 $\ge 80\%$ (특징 흡수·다의성 차단).
   - **Phase 2 (다중 모드 다양성):** Gen 0→3 반복 시 고유 전략 모드 다양성 무감소.
   - **Phase 3 (인간 개입 일치율):** 본인이 추론 시점에 $Z_{\text{core}}$ 슬롯을 수동 수정했을 때 의도한 방향으로 $B$가 변하는 일치율 $\ge 85\%$.
   - *(7B~8B에서 파이프라인이 검증되면 필요 시 14B + A100 40GB Spot VM으로 체급 상향)*

---

### V3: 데이터 풀 확장 *(V2 4-Phase 검증 통과 후)*

- `Archive`에 보존된 **학평 250문항**(및 필요 시 선별 기출 837문항)으로 S1~S3 텍스트 변환·`(A, B)` 구축 파이프라인을 확장한다.
- 데이터 규모가 커져 인간 전수 검수가 병목이 될 때만, 기존 파이썬 규칙 필터 + 인간 샘플 검수에 **프론티어 LLM 심사기(LLM-as-a-Judge)**를 보조 필터로 추가한다.
