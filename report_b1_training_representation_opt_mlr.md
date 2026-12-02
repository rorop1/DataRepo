# Track B1: 자연과학 멀티모달 VLM 학습 단계 시각·토큰·하이브리드 표현 최적화 Multivocal Literature Review

> **문서 범위 및 기준 시점:** 물리·화학·생물·지구과학 4대 자연과학 도메인 및 오픈 가중치 VLM 학습 스택 중심 (기준 시점: 2026년 12월)
>
> **선행 계약(Contract):** Track A (`report_A_dataset_parsing_mlr.md`) 5.3절 동결 메타데이터 스키마 (`schema_version: "1.0.0"`)
>
> **후속 연계:** Track B2 (`report_B2_inference_agentic_vision_mlr.md`) — 본 보고서는 **학습 전 데이터 변환·입력 포맷·커넥터 압축·학습 스케줄링**에 집중하며, 추론 시 동적 프루닝·에이전트 호출은 Track B2로 역할을 분리합니다.
>
> **정량 목표 임계치:** 자연과학 문항 정답률 유지율 $\ge 99.0\%$, 시각 토큰 및 학습 FLOPs/GPU-hour $\ge 40\sim 50\%$ **절감**

## 1. Executive Summary 및 학습 단계 시각·토큰·정답률 트레이드오프 맵

자연과학 멀티모달 문항 학습에서 시각 토큰은 LLM 학습 연산량과 메모리의 지배적 병목입니다. 고해상도 물리 회로도나 다중 패널 생물 현미경 이미지를 타일 분할해 그대로 투입하면 단일 문항당 수천 개의 시각 토큰이 발생하며, Transformer 어텐션의 제곱 복잡도 \$\\mathcal{O}((N_v + N_t)^2)$로 인해 GPU-hour 비용이 급격히 팽창합니다. 반면 무차별적 다운샘플링이나 고압축 코덱은 화학 구조식의 결합선·수식 첨자·차트 축 눈금을 파괴해 정확도를 급락시킵니다([CompressVLMBench](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2512.20901v2), [Can't Find Waldo](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.31706v1)).

`2025.06~현재` 오픈 가중치 VLM 학습 생태계는 "단일 고정 압축"에서 "도식 복잡도·정보 밀도 기반 적응형 표현 + 2D 패킹·해상도 커리큘럼"으로 진화했습니다. 대표적으로 [InternVL 3.5-Flash (2025.08)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2)는 Visual Resolution Router(ViR)로 타일당 압축률을 256토큰($1/4$)과 64토큰($1/16$) 사이에서 동적 분기하여 **시각 토큰 50% 절감과 동시에 99.4\~99.5% 정확도 보존**을 달성했고, Cascade RL 결합 시 학습 GPU-hour를 **47% 절감**(11.0K→5.8K)했습니다. [TuringViT (2026.06)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.24253v1)은 4단계 해상도 커리큘럼으로 기존 대비 10% 데이터로 MMMU +2.4pt·AI2D +2.9pt 향상을 입증했으며, 화학 분자 영역에서는 [ChemVA (2026.05)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.17214v1)가 원본 이미지 + 작용기 시각 앵커 + SMILES·IUPAC 시맨틱 활성화 하이브리드 결합으로 **+15.12\~+27.94pp**의 비약적 정확도 개선을 실증했습니다.

### 학습 단계 최적화 계층별 트레이드오프 요약 맵

| 최적화 계층 | 대표 기법 (랜드마크 → 최신) | 토큰 / FLOPs / GPU-h 절감 효과 | 정답률 유지율 / 변화 ($\Delta\text{Acc}$) | 자연과학 핵심 유의사항 | 
| ----- | ----- | ----- | ----- | ----- | 
| **픽셀 전처리** (3절) | 여백 크롭, 200\~300 DPI, WebP/JPEG ($\ge 0.1$ bpp) | 불필요 여백 제거 및 유효 토큰 밀도 최적화 | 패딩 회피 시 5\~18% 손실 예방([Can't Find Waldo](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.31706v1)) | $<0.1$ bpp·생성형 코덱은 OCR 붕괴([CompressVLMBench](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2512.20901v2)); 색상 필수 도식 그레이스케일 금지 | 
| **동적 해상도·커넥터** (4절) | TokenPacker, Pixel Unshuffle → **InternVL 3.5 ViR**, Qwen3-VL DeepStack | 시각 토큰 **-50%\~-75%**, 학습 시간 -47\~-71% | **99.4\~99.5% 보존**([InternVL 3.5](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2)) | 극한 압축(1\~4토큰)은 92\~95% 보존에 그쳐 $\ge 99\%$ 목표 미달([ETC](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.00543v2)) | 
| **패킹·커리큘럼** (5절) | FlashAttention `varlen` 2D Packing + 4단계 해상도 커리큘럼 | 처리량 **1.89×\~4.18×**, Fwd-Bwd **-50%** | **정확도 무손실** 또는 +2.4\~+4.3pt 향상([TuringViT](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.24253v1)) | `position_ids` RoPE 리셋 및 2D 타일 상한($t_{\max}$) 강제 필수 | 
| **하이브리드 재표현** (6절) | DePlot/MolScribe → **ChemVA**, **OCRVerse**, **SciForma** | 구조화 치환 시 토큰 대폭 절감; 병행 시 소폭 증가 | 화학 **+15.1\~+27.9pp**([ChemVA](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.17214v1)), 차트 +24% | 원시 OCR 문자열의 무차별 프롬프트 주입은 오히려 정확도 하락([FAU ImageCLEF 2026](https://arxiv.org/html/2608.01664v1)) | 

## 2. Track B1 효율성 지표 및 수학적 분석 프레임워크

### 2.1 정량 효율성 지표 정의 (정답률 유지율 $\ge 99.0\%$, 토큰 $\ge 40\sim 50\%$ 절감)

원문 문헌 조사 결과, `"Accuracy per 1K Visual Tokens"`이라는 단일 명칭은 arXiv 표준 지표로 고정되어 있지 않으나, 학계·실무에서는 다음 4가지 수식을 공통 정량 기준으로 사용합니다. 본 보고서(3\~6절) 전체에서 시각 토큰 수를 $N_v$, 텍스트 토큰 수를 $N_t$, 전체 시퀀스 길이를 $N = N_v + N_t$로 표기법을 통일합니다.

1. **정답률 유지율 (Accuracy Retention Rate,** $\text{ARR}$**) 및 1K 토큰당 정확도 효율 (**$\text{Acc@1K}$**):**

   $$
   \text{ARR} = \frac{\text{Acc}_{\text{opt}}}{\text{Acc}_{\text{base}}} \times 100\% \ge 99.0\%, \qquad \text{Acc@1K} = \frac{\text{Acc}_{\text{opt}}}{N_{v,\text{opt}} / 1000}
   $$

2. **시각 토큰 압축률 (Token Compression Ratio,** $\text{CR}$**):**

   $$
   \text{CR} = \frac{N_{v,\text{base}}}{N_{v,\text{opt}}}, \qquad \text{Token Reduction (\%)} = \left(1 - \frac{N_{v,\text{opt}}}{N_{v,\text{base}}}\right) \times 100\% \ge 40\sim 50\%
   $$

3. **학습 FLOPs 및 GPU-hour 절감률:**

   $$
   \Delta\text{FLOPs} = 1 - \frac{\text{FLOPs}_{\text{opt}}}{\text{FLOPs}_{\text{base}}}, \qquad \Delta\text{GPUh} = 1 - \frac{\text{GPU-hours}_{\text{opt}}}{\text{GPU-hours}_{\text{base}}}
   $$

4. **분리 가능 스케일링 법칙 (Separable Scaling Law) 및 Visual-Parameter Exchange (VPE):** 2024년 [Inference Optimal VLMs](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2411.03312v2)는 오차를 곱셈형 $L(N_{\text{param}}, N_v) = \frac{A}{N_{\text{param}}^\alpha}\cdot\frac{B}{N_v^\beta} + D$로 모델링했으나, 26개 InternVL/QwenVL 모델(1B–72B, 224px–8K, 650셀)을 실증한 [Not All Error Yields to Scale (2026.10)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2610.01640v1)은 오차가 **가법 분리 법칙**($R^2 = 0.898$, 곱셈형 대비 SSE -53.2%)을 따름을 보였습니다.

   $$
   L(N_{\text{param}}, N_v) = e_\infty + \frac{A}{N_{\text{param}}^\alpha} + \frac{B}{N_v^\beta}, \qquad C_{\text{cell}} = 2 P_{\text{LLM}}(N_v + N_t) \approx \kappa N_{\text{param}}^p N_v^q \;\;(p=1.00,\; q=0.77)
   $$

   고정 연산 예산 $\bar{C}$ 하의 최적 모델 크기·시각 토큰 배분해는 $N_{\text{param}}^* = \bar{C}^{\beta/D} K^{q/D},\; N_v^* = \bar{C}^{\alpha/D} K^{-p/D}$ ($D = p\beta + q\alpha$)이며, 아키텍처에 따라 QwenVL 계열($\alpha/\beta=2.55$)은 시각 토큰 확대가, InternVL 계열($\alpha/\beta=0.0395$)은 백본 확대가 유리합니다. 특히 추론 오차 하한선($e_\infty=0.155$)이 단순 지각($0.073$)의 2배 이상이므로, 자연과학 추론에서는 시각 토큰을 무리하게 늘리기보다 적정 압축 후 추론 데이터·커리큘럼에 예산을 배분하는 것이 유리합니다.

### 2.2 시각 토큰 스케일링 복잡도 $\mathcal{O}(N^2)$ 및 Information Bottleneck 분석

표준 Self-Attention의 시간·메모리 복잡도는 \$\\mathcal{O}((N_v + N_t)^2)$이며, $N_v = 576, d_{\text{model}} = 4096$일 때 단일 레이어 연산량은 $\Theta(N_v^2 d_{\text{model}}) \approx 1.07 \times 10^9$ FLOPs에 달합니다([HTC-VLM, 2026.08](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2512.08240v2)). 자연과학 도식처럼 2,048\~6,144개의 고해상도 토큰이 투입되면 어텐션 항이 FFN을 압도하며 학습 처리량이 급락합니다.

시각 토큰을 압축 표현 $Z$로 사상할 때의 이론적 한계는 **Information Bottleneck (IB)** 프레임워크로 정식화됩니다.

* **Entropy Domination 정리 ([HTC-VLM, 2026.08](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2512.08240v2)):** 이미지 $V$에 저엔트로피 핵심 의미 $S$(예: 물리 회로 연결 관계)와 고엔트로피 픽셀 세부 $D$(예: 배경 질감·노이즈)가 공존하고 \$H(D) \\gg H(S)$일 때, 유한 용량 $C$를 갖는 순수 연속 압축 표현 $z_c$는 용량을 $D$에 소진해 $I(z_c; S) \le C - I(z_c; D) \to 0$이 됩니다. 저자들은 연속 패치와 이산 앵커($v_d$)를 결합한 Hybrid ELBO \$\\mathcal{L}*{\\text{hybrid}} = \\mathbb{E}*{q(z\\vert{}V,v_d)}

  $$
  \log p(Y\vert{}z,v_d,T)
  $$

  * D\_{\\text{KL}}(q(z\\vert{}V,v_d)\\Vert{}p(z\\vert{}v_d))\$로 **580:1 압축**(1토큰)에서 87.2% 보존(SQA-I 67.7% vs. Vanilla 66.5%, 전체 **7.8× 가속**, 8×A100 약 90 GPU-hours)을 달성했습니다.

* **과제 인지 변분 정보 증류 ([ETC, 2026.07](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.00543v2)):** 압축으로 인한 초과 과제 손실을 조건부 상호정보량 \$\\Delta\_{\\text{task}}(Z) = H(Y\\vert{}Z,T) - H(Y\\vert{}V,T) = I(Y;V\\vert{}Z,T)$로 정의하고, 명령어 가중 대리 통계량 $\widehat{X} = X_v \odot (1-\alpha + \alpha\tilde{S})$($\alpha=0.6$)를 증류하여 Qwen3-VL-2B 기준 4토큰에서 **95.68%**(SQA 85.48 vs. Full 86.81), 1토큰에서 **93.15%** 보존 및 FLOPs **-54.03%**·KV-Cache -95.33%를 기록했습니다.

* **자연과학 임계치 시사점:** [VoCo-LLaMA (2024.06)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2406.12275)(576:1, FLOPs -94.8%), [HTC-VLM](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2512.08240v2), [ETC](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.00543v2)와 같은 극한 압축(1\~4토큰)은 일반 VQA에서는 인상적이나 정답률 유지율이 87\~95.7%에 머물러 Track B1의 $\ge 99.0\%$ **유지 목표**에는 미달합니다. 따라서 자연과학 학습에서는 **50% 안팎의 중등도 적응 압축**([InternVL 3.5-Flash](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2), [V-CoLA](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2610.11251v2): 50% 토큰으로 **99.5% 보존** 및 1.86×–6.15× prefill 가속, [RVLM](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2611.29146): 영역 토큰으로 토큰 -51.8%와 동시 정확도 +5.3pt)을 주력으로 채택해야 합니다. *(각 문헌의 물리·화학·생물·지구과학 과목별 분리 수치: `N/A (원문 미공개)`)*

## 3. 픽셀 레벨 경량 전처리 및 멀티이미지·인터리빙 포맷 최적화

Track B1의 입력 전처리 파이프라인은 Track A 5.3절 동결 스키마의 `visual_assets[]` 메타데이터(`dpi`, `resolution_px`, `color_mode`, `whitespace_ratio`, `sub_panels[]`, `binding_metadata`)를 직접 소비하여 규칙 기반으로 자동 분기합니다.

### 3.1 픽셀 레벨 경량 전처리 (여백 크롭, 채널 선택, DPI 하한선, 코덱 압축률)

1. **여백 자동 크롭 vs. 패딩 회피 (`whitespace_ratio` 연동):** [Can't Find Waldo (2026.09)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.31706v1)는 불필요한 배경을 흰 여백으로 치환하면 정확도가 개선되나, 반대로 **과도한 흰 여백을 패딩으로 추가하면 어텐션 희석과 1D 종횡비 위치 인코딩 취약성으로 정확도가 5\~18% 급락**함을 실증했습니다(1D 패딩이 2D 패딩 \$\\le 10%$보다 심각: Pixtral AUSC 0.521 vs. 0.707; Llama-3.2 0.569 vs. 0.719). 특히 과학 차트·수학 도식 벤치마크(CharXiv·MathVerse)에서 저하 폭이 가장 컸습니다. 따라서 `whitespace_ratio > 0.15`인 도식은 반드시 `bbox_px` 기준 타이트 크롭(최소 4\~8px 안전 마진만 유지)을 선행합니다.

2. **그레이스케일 vs. 컬러 채널 (`color_mode` 연동):** [ColorBench (2025.06)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2504.10514v2)는 32개 VLM(0.5B–78B) 평가에서 색상 제거 시 시약 변색·분광·위성·생물 종 판별 등 색상 코딩 영역의 정확도가 급락하는 반면, 색상이 방해 요인인 경우 그레이스케일 변환이 오히려 정확도를 높임을 보였습니다(자연과학 과목별 정량 Ablation: `N/A (원문 미공개)`). 따라서 `color_mode == "grayscale"`인 흑백 물리 회로도·자유물체도·유기화학 골격식만 단일 채널(3채널 복제 또는 저장 용량 1/3 경량화)로 처리하고, `color_mode == "color_coded_critical"`(형광 현미경, 지질도, 다색 그래프 범례)은 원본 RGB를 엄격히 보존합니다.

3. **DPI 하한선 및 유효 토큰 수 (`dpi` 연동):** [DeepSeek-OCR (2025.10)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2510.18234v1)은 패딩 적용 시 유효 토큰 수를 $N_{\text{valid}} = \lceil N_{\text{actual}} \times [1 - (\max(w,h)-\min(w,h))/\max(w,h)] \rceil$로 정식화했으며, 슬라이드는 512px(64토큰)로 충분하나 **수식·도표 포함 학술 문서는 최소 200 DPI 및 Base(1024px, 256토큰, ED 0.052) 이상**이 필요함을 보였습니다. 화학 분자 구조식은 결합선·입체 쐐기 보존을 위해 Track A에서 확보한 **300 DPI**([DECIMER-Image-Segmentation](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FKohulan%2FDECIMER-Image-Segmentation))를 유지하거나 `dpi < 200`인 자산에 대해 초해상도 업스케일링 경고를 발생시킵니다.

4. **WebP/JPEG 압축률 하한선:** 기존 랜드마크 [Image Compression Effects (2023.04)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2304.04518v1)는 동일 압축률에서 WebP가 JPEG보다 강건함을 보였고, [InternVL 2.5 (2024.12)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.05271v5)는 학습 증강으로 Random JPEG Quality 75\~100을 채택했습니다. 최신 ICML 논문 [CompressVLMBench (2026.05)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2512.20901v2)는 11개 코덱×9개 VLM×100만 장 이상 평가에서 **0.1 bpp 미만에서 모든 VLM이 붕괴**하며, 특히 생성형 코덱(StableCodec 등)은 OCRBench에서 치명적 붕괴(Qwen2.5-VL-7B BD-Metric `-662.1`, InternVL3-8B `-670.1` vs. TCM `-82.3`, JPEG `-334.6`)를 일으킴을 증명했습니다. 또한 모델 스케일링만으로는 압축 손실이 복구되지 않으므로, 자연과학 학습 데이터셋 저장 시 무손실 PNG 또는 WebP Quality $\ge 85$ ($\ge 0.3$ bpp 이상)를 강제합니다.

   $$
   BookMarked: webp는 흰 배경의 정보를 0으로 한다
   $$

### 3.2 멀티이미지 개별 입력 vs. 스티칭/콜라주 및 인터리빙 포맷 최적화

자연과학 문항은 복합 패널(`sub_panels[]`)이나 지문 도식 + 4\~5개 이미지 보기(`options[].linked_asset_ids`)를 동시에 포함합니다.

* **기존 랜드마크 (≤2024):** [LLaVA-NeXT-Interleave (2024.07)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2407.07895v1)가 다중 이미지를 텍스트와 교차 배치하는 표준 인터리빙 포맷을 정립했고, [VLM-Grounder (2024.10)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2410.13860v1)는 그리드 스티칭 비교에서 `(4,1)`, `(2,4)`, `(8,2)` 격자가 효과적이나 **`(5,5)`보다 조밀한 콜라주는 해상도 급락으로 정확도가 붕괴**함을 입증했습니다. [InternVL 2.5](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.05271v5)는 다중 이미지 시 이미지당 최대 타일 수를 \$n\_{\\max,i} = \\max(1, \\lfloor n\_{\\max}/N\_{\\text{img}} \\rfloor)$로 동적 배분합니다.

* **최신 문헌 (`2025.06~현재`):** [Mosaic (2026.09)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.39363)는 개별 입력+텍스트 CoT($\text{T-Re}^2$) 대비 콜라주·오버레이·픽셀 차분 등 시각 재표현($\text{V-Re}^2$)을 비교한 결과, 미세 차이 탐지(병리 슬라이드 CAMELYON16·위성 변화탐지 LEVIR-CD 등)에서는 Qwen3-VL-8B 기준 46.1%→59.9%로 대폭 향상(MosaicAgent-8B는 Crop 단독 대비 +9.4pp)된 반면, 고수준 상태 비교에서는 개별 인터리빙이 더 우수한 **과제 의존성**을 규명했습니다.

* **Track A 연계 포맷 규칙:** `binding_metadata.reading_order_index` 순서에 따라 `<image>` 토큰을 해당 지문·보기 위치에 정확히 인터리빙 삽입하되, 동일 축·동일 배율의 비교 실험 패널(`sub_panels[]` 2\~4개)만 `(2,1)` 또는 `(2,2)` 저밀도 콜라주로 결합하고, 고밀도 수식·화학 보기는 개별 이미지 인터리빙을 유지합니다.

## 4.

$$
BookMarked
$$

동적 해상도 및 시각 커넥터 압축

### 4.1 수학적 원리: 동적 해상도 타일 계산식 및 커넥터 압축

1. **타일 기반 동적 고해상도 (Dynamic High-Res / AnyRes):** [InternVL 1.5/2.5](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.05271v5)는 원본 종횡비 $r = W/H$에 가장 가까운 후보 격자 \$r\_{\\text{best}} = \\arg\\min\_{i/j \\in \\mathcal{R}} |r - i/j|$를 선택해 $W_{\text{new}} = 448i,\; H_{\text{new}} = 448j$로 분할하고 전역 썸네일 1장을 추가합니다. 각 448px 타일(패치 $14\times 14 \Rightarrow 32\times 32 = 1024$ 토큰)에 $2\times 2$ **Pixel Unshuffle**을 적용해 채널 차원을 $4\times$ 확장하고 토큰 수를 $256$개로 **4:1 압축**합니다. [DeepSeek-VL2 (2024.12)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.10302v1)는 $C_R=\{(384m,384n)\mid mn\le 9\}$ 중 패딩 면적 최소 격자를 선택해 총 토큰 \$210 + 1 + 14m(14n+1)$을 생성합니다.

2. **네이티브 동적 해상도 (Native Dynamic Resolution / NaViT):** [NaViT (2023.07)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2307.06304)에서 출발해 [Qwen2-VL](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2409.12191), [Qwen2.5-VL](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2502.13923), [Qwen3-VL (2025.11)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2511.21631), [Kimi-VL MoonViT (2025.06)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2504.07491v3), [GLM-4.5V (2025.07\~2026.01)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2507.01006v6)로 이어진 주류 패러다임은 이미지를 타일로 절단하지 않고 원본 종횡비 그대로 패치화($14\times 14$ 등)한 뒤 **2D-RoPE / Interleaved M-RoPE**와 인접 $2\times 2$ MLP Merger(4:1 압축, 즉 $28\times 28$ 픽셀당 1토큰)를 적용합니다. [GLM-4.5V](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2507.01006v6)는 정규화 좌표 $\mathbf{g}_{\text{norm}}=2(\frac{w+0.5}{W_p},\frac{h+0.5}{H_p})-1$에 대한 쌍삼차 보간 위치 인코딩 \$P\_{\\text{adapted}}=\\mathcal{I}*{\\text{bicubic}}(P*{\\text{orig}},\\mathbf{g}\_{\\text{norm}})\$으로 200:1 초과 극단 종횡비와 4K 이상 해상도를 지원합니다.

3. **적응형 커넥터 압축 (TokenPacker & ViR):** [TokenPacker (2024.08)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2407.02392v4)는 다운샘플링 비율 \$s \\in {2,3,4}$로 저해상도 점 쿼리 $M = N/s^2$개를 만들고 ViT 다층(12·16·22·23층) 고해상도 영역 K/V를 Cross-Attention으로 주입해 **75\~89% 압축**하면서도 단순 MLP(576토큰)를 상회(+0.8%, TPS 5.1×, 사전학습 -71%)했습니다. 최신 [InternVL 3.5-Flash (2025.08)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2)의 ViR(Visual Resolution Router)은 각 타일의 손실비 $r_i = \frac{\mathcal{L}_{\text{ViCO}}(y_i|I_{1/16})}{\mathcal{L}_{\text{ViCO}}(y_i|I_{1/4})} < \tau$ 여부에 따라 압축률 \$\\xi \\in {1/4\\text{ (256 tok)}, 1/16\\text{ (64 tok)}}$을 동적 선택합니다.

### 4.2 동적 해상도·커넥터 압축 독립 비교표 (랜드마크 ≤2024 vs. 최신 `2025.06~현재`)

| 시기 구분 | 모델 / 기법 (발행 시점) | 해상도 전략 | 커넥터 압축 메커니즘 | 핵심 Ablation 및 효율 수치 *(세부 4과목 분리 수치: `N/A (원문 미공개)`)* | 원문 전용 URL | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| **랜드마크 (≤2024)** | **ToMe** (2022.10) / **Perceiver** (2022.04) | 고정 해상도 ViT | Bipartite Soft Matching 병합 / 고정 쿼리 Cross-Attn | ToMe: 학습 없이 ViT 처리량 2×↑; Perceiver: 가변 입력을 고정 $M$토큰화 | [arXiv:2210.09461](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2210.09461) / [arXiv:2204.14198](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2204.14198) | 
| **랜드마크 (≤2024)** | **TokenPacker** (2024.08) | 최적 격자 $\arg\max[S_p+\beta S_o]$ | 저해상도 점 쿼리 + 다층 고해상도 영역 Cross-Attn | **75\~89% 토큰 압축**; 144tok에서 MLP(576tok) 대비 **+0.8%**, TPS **5.1×**, PT **-71%** (Pixel-Shuffle·Resampler 상회) | [arXiv:2407.02392](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2407.02392v4) | 
| **랜드마크 (≤2024)** | **LLaVA-OneVision** (2024.08) | Higher AnyRes + Bilinear Pooling | 2-layer MLP + 공간 보간 풀링 | 72B: MMMU 56.8%, AI2D 85.6% | [arXiv:2408.03326](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2408.03326) | 
| **랜드마크 (≤2024)** | **Qwen2-VL** (2024.09) | Native Dynamic Res + 2D/M-RoPE | $2\times 2$ MLP Merger (4:1) | 72B: MMMU 64.5%, AI2D 88.1%, DocVQA 96.5% | [arXiv:2409.12191](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2409.12191) | 
| **랜드마크 (≤2024)** | **InternVL 2.5** (2024.12) | Dynamic 448px 타일 + 썸네일 | $2\times 2$ Pixel Unshuffle (4:1) + MLP | 78B: MMMU **70.1%**, AI2D 89.1%, CharXiv RQ/DQ 42.4/82.3; Qwen2-VL 대비 1/10 학습 토큰 | [arXiv:2412.05271](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.05271v5) | 
| **랜드마크 (≤2024)** | **DeepSeek-VL2** (2024.12) | Dynamic 384px ($mn\le 9$) | $2\times 2$ Pixel Shuffle + `<tile_newline>` + MLA | 4.5B 활성 MoE: MMMU 51.1%, AI2D 81.4%, ChartQA 86.0% | [arXiv:2412.10302](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.10302v1) | 
| **최신 (2025.06\~)** | **Kimi-VL / Thinking-2506** (2025.06) | MoonViT (NaViT 패킹 + 2D-RoPE, 최대 320만 px) | $2\times 2$ Pixel Shuffle + MoE (16B/활성 2.8B) | 7B Dense 대비 **학습 처리량 +60%**; Thinking-2506: MMMU **64.0%**, MathVista **80.1%**, 출력 토큰 -20% | [arXiv:2504.07491](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2504.07491v3) | 
| **최신 (2025.06\~)** | **InternVL 3.5 / 3.5-Flash** (2025.08) | Dynamic 448px + **ViR 동적 라우터** | 이중 Pixel Unshuffle ($\xi \in \{1/4, 1/16\}$) | **시각 토큰 -50%**, **99.4\~99.5% 보존**(8B MMMU 73.4→72.9; 241B 77.7→77.0), 처리량 **3.47\~4.05×**, RL GPU-h **-47%** | [arXiv:2508.18265](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2) | 
| **최신 (2025.06\~)** | **Qwen3-VL** (2025.11) | Native Dynamic Res + SigLIP-2 + Interleaved M-RoPE | $2\times 2$ MLP Merger + **DeepStack**(다층 ViT 융합) | 37\~15K 토큰 범위 확장 ([Separable Law](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2610.01640v1)); 세부 커넥터 Ablation `N/A (원문 미공개)` | [arXiv:2511.21631](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2511.21631) | 
| **최신 (2025.06\~)** | **GLM-4.5V** (2025.07\~2026.01) | AIMv2-Huge + 2D-RoPE + Bicubic PE (>4K) | 3D Conv + MLP (최대 6,144 이미지 토큰) | 106B-A12B: MMMU **75.4%**, MMMU-Pro **65.2%**, AI2D **88.1%**, ChartQAPro 64.0% | [arXiv:2507.01006](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2507.01006v6) | 
| **최신 (2025.06\~)** | **jina-vlm** (2026.08) | 임의 해상도 중첩 타일링 | Attention-based Token Pooling (**4× 압축**) | 2B급 VLM 8개 VQA 벤치마크 평균 **72.3** 최고 기록 | [arXiv:2512.04032](https://arxiv.org/html/2512.04032v4) | 

## 5. 학습 효율 스케줄링: Sequence Packing 및 Resolution Curriculum

학계 벤치마크의 이론적 토큰 압축률과 실무 클러스터의 실제 학습 처리량(GPU-hour) 사이에는 막대한 괴리가 존재합니다. 자연과학 문항은 짧은 객관식(텍스트 100토큰 + 이미지 1장)과 긴 다중 패널 실험 문항(텍스트 2,000토큰 + 이미지 6장)이 혼재하므로, 단순 패딩(Padding) 배치에서는 GPU 연산의 절반 이상이 `<pad>` 토큰에 낭비됩니다.

### 5.1 멀티모달 Sequence Packing (Block-Diagonal Mask, RoPE 리셋, 2D 패킹)

* **수학적·알고리즘적 원리:** 가변 길이 $K$개 샘플 \${s_1, \\dots, s_K}$를 단일 시퀀스 $(1, \\sum\_{i=1}^K L_i)$로 패킹하되, ① 각 샘플 시작 토큰의 손실 레이블을 `-100`으로 마스킹하고, ② `position_ids`를 샘플 경계마다 `[0, 1, ..., L_i - 1]`로 **RoPE 리셋**하며, ③ 누적 길이 배열 `cu_seqlens = [0, L_1, L_1+L_2, ...]`를 `flash_attn_varlen_func`([FlashAttention Issue #654](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FDao-AILab%2Fflash-attention%2Fissues%2F654)) 또는 PyTorch 네이티브 [torch.nn.attention.varlen](https://www.google.com/search?q=https%3A%2F%2Fdocs.pytorch.org%2Fdocs%2Fstable%2Fnn.attention.varlen.html)에 전달하여 샘플 간 교차 오염이 없는 **Block-Diagonal Attention Mask**를 메모리 \$\\mathcal{O}(N)$으로 구현합니다([IBM Research Packing, 2024.07](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2407.09105v1), [McCormick 해설, 2026.03](https://www.google.com/search?q=https%3A%2F%2Fmccormickml.com%2F2026%2F03%2F23%2Fflashattention-varlen%2F)).

* **이론적 패킹 처리량 이득:** 패딩 배치의 최대 길이를 $L_{\max}$, 실제 평균 샘플 길이를 \$\\bar{L}$이라 할 때 패킹에 의한 유효 토큰 밀도 이득은 $\eta\_{\text{pack}} = \frac{L\_{\max}}{\bar{L}}$ 이며, 어텐션 연산량 감소비는 \$\\frac{\\sum L_i^2}{K L\_{\\max}^2}$ 입니다. [IBM Research (2024.07)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2407.09105v1)는 8×A100 기준 Llama-2-7B 처리량이 No-Pack 771 tok/s → Online Pack **1,455 tok/s(1.89×, 검증 손실 1.266→1.262 무손실)** / Flat Pack 3,222 tok/s(4.18×)로 향상됨을 입증했습니다.

* **멀티모달 2D 패킹 및 최신 프레임워크 (White & Grey):** 멀티모달 학습에서는 텍스트 길이와 ViT 이미지 타일 수가 동시에 변동하므로, [InternVL 2.5 (§4.2)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.05271v5)는 LLM 길이 상한($l_{\max}=16,384$)과 ViT 타일 상한($t_{\max}=48$)을 **2차원 제약**으로 동시 버퍼 탐색하는 2D Data Packing을 도입했습니다. 최신 실무에서는 [GLM-4.5V (§5.4, 2026.01)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2507.01006v6)가 DP 랭크 간 시퀀스 부하 균형 + 32K 패킹 재정렬 휴리스틱으로 **Forward-Backward 시간을 50% 단축**했고, Grey 오픈소스 생태계에서는 [Unsloth Packing (2026.01)](https://www.google.com/search?q=https%3A%2F%2Funsloth.ai%2Fdocs%2Fblog%2F3x-faster-training-packing)(최대 **3× 가속**), [ms-swift](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fmodelscope%2Fms-swift)(멀티모달 패킹 **100%+ 가속**), [LLaMA-Factory](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fhiyouga%2FLlamaFactory)(`neat_packing: true`), [NVIDIA Megatron-Core Dynamic-CP THD Packing (2026.01)](https://www.google.com/search?q=https%3A%2F%2Fdeveloper.nvidia.com%2Fblog%2Fspeeding-up-variable-length-training-with-dynamic-context-parallelism-and-nvidia-megatron-core%2F)이 프로덕션 표준으로 자리 잡았습니다.

### 5.2 Resolution Curriculum (저해상도 → 고해상도 단계적 스케줄링)

초기 학습 단계부터 모든 자연과학 도식을 4K 고해상도로 투입하면 수렴이 느리고 GPU-hour가 낭비됩니다.

* **기존 랜드마크 (≤2024):** [InternVL 2.5](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.05271v5)는 224px 고정 → 448px 고정 → 동적 448px 타일로 단계적 확장했습니다.

* **최신 문헌 (`2025.06~현재`):** [Skywork UniPic (2025.08)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.03320v1)가 $256^2 \to 512^2 \to 1024^2$ 커리큘럼을 적용했고, [TuringViT (2026.06)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.24253v1)은 **4단계 해상도 커리큘럼**(Stage 1: $256^2$ MIM → Stage 2: 전체 에폭의 80% 구간에서 장변 `[256, 512]` 제한 동적 해상도 → Stage 3: 무제한 네이티브 고해상도 → Stage 4: 이미지/비디오 혼합)을 제안했습니다. Ablation(Table 4) 결과 동적 해상도 커리큘럼이 **+12.81pt**의 최대 단일 이득을 냈으며, SigLIP2-L 대비 **10% 데이터**로 하류 VLM에서 MMMU +2.4pt(44.2 vs. 41.8), AI2D +2.9pt(77.1 vs. 74.2), MathVision +4.3pt(28.6 vs. 24.3)를 달성했습니다. [MoE-ViE (2026.08)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fpdf%2F2608.17402) 역시 MoE 비전 인코더에 점진적 해상도 커리큘럼을 적용해 대규모 학습 비용을 절감했습니다.

## 6. 하이브리드 시각 재표현 및 도식 OCR 프롬프트 중복 주입

### 6.1 자연과학 4대 도메인 시각 자료 유형별 하이브리드 라우팅 매트릭스

Track A 5.3절 스키마의 `visual_assets[].diagram_type`과 `structured_representation.{format, payload, fidelity_score}`를 기준으로, 학습 데이터 사전 변환 단계에서 **① 구조화 텍스트 치환(Replace)**, **② 원본 이미지 유지(Keep Raw)**, **③ 원본+구조화 병행(Hybrid Dual-Input)** 중 최적 경로를 선택합니다.

| 자연과학 도메인 | `diagram_type` (Track A 5.3절) | 권장 라우팅 전략 (`b1_training_policy`) | 구조화 포맷 및 대표 도구 (랜드마크 → 최신) | 실증 정확도·토큰 근거 및 주의사항 | 원문 전용 URL | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| **물리** | `physics_circuit`, `physics_fbd` (회로·자유물체도) | **Hybrid Dual-Input** (충실도 $\ge 0.95$ 단순 기하만 Replace 검토) | TikZ / SVG ([StarVector](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2312.11556), [DeTikZify](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2405.15306) → [SciForma](https://arxiv.org/html/2607.18091v1), [OCRVerse](https://arxiv.org/html/2601.21639v1)) | TikZ/SVG 코드는 토폴로지·벡터 각도 명시에 유리하나 복잡 도식 표현력 제약 존재([SciDiagBench](https://arxiv.org/html/2610.27841v1)); 흑백 단순 도식은 `grayscale_crop` 병행 | [arXiv:2405.15306](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2405.15306) / [arXiv:2607.18091](https://arxiv.org/html/2607.18091v1) | 
| **화학** | `chemistry_molecule` (유기·무기 분자 구조식) | **Hybrid Dual-Input** (원본 + SMILES + IUPAC 시맨틱 활성화) | SMILES / MolGraph ([MolScribe](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2205.14311), [DECIMER.ai](https://www.google.com/search?q=https%3A%2F%2Fpmc.ncbi.nlm.nih.gov%2Farticles%2FPMC10439916%2F) → [ChemVA](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.17214v1)) | 원본 단독은 밀집 분자 환각(GPT-4o L1 45%), SMILES 단독은 시맨틱 단절 발생. **FG-VLM(L1 92.0%) + SMILES·IUPAC 병행 시 +15.12\~+27.94pp** 상승 | [arXiv:2605.17214](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.17214v1) | 
| **화학·물리 공통** | `scientific_chart`, `chemistry_spectrum` (실험 그래프·분광) | **Hybrid Dual-Input** 또는 **Structured Replace** (단순 막대/선형 차트) | CSV / Markdown Table ([DePlot](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2212.10505), [MatCha](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2212.09662) → [OCRVerse](https://arxiv.org/html/2601.21639v1)) | DePlot 차트→테이블 변환 시 ChartQA 인간 질의 **+24.0%**, MatCha **+20%**. 단, 연속 스펙트럼 피크 형태는 원본 이미지 유지 필수 | [arXiv:2212.10505](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2212.10505) / [arXiv:2601.21639](https://arxiv.org/html/2601.21639v1) | 
| **생물** | `biology_microscopy` (형광·전자 현미경) | **Keep Raw High-Res (`raw_image_high_res`)** | 텍스트 치환 불가 (원본 RGB 보존) | 세포 소기관 형태·형광 색상 채널이 핵심 단서([ColorBench](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2504.10514v2), [MicroVQA](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2503.13399)); 치환 금지 | [arXiv:2503.13399](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2503.13399) / [arXiv:2504.10514](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2504.10514v2) | 
| **생물** | `biology_pathway` (대사·신호전달 경로도) | **Hybrid Dual-Input** (원본 + 노드-엣지 그래프 텍스트) | Mermaid / SVG / Graph JSON ([SciForma](https://arxiv.org/html/2607.18091v1)) | 화살표 방향(활성화 `->` vs. 억제 \`- | \`) 오독 방지를 위해 구조화 관계 리스트 병행 | 
| **지구과학** | `earth_map_satellite` (위성·지질 단면도·일기도) | **Keep Raw High-Res (`raw_image_high_res`)** | 텍스트 치환 불가 (범례 OCR만 선택 보조) | 등압선·지층 색채·위성 질감은 코드 치환 불가([MSEarth](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.20740v3)); RGB 고해상도 유지 | [arXiv:2505.20740](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.20740v3) | 
| **공통** | `table_image` (실험 측정값 표) | **Structured Replace (`structured_replace`)** (TEDS $\ge 0.95$) | HTML / Markdown Table (Track A `ocr_payload.table_html`) | 고신뢰도 파싱 표는 텍스트 치환 시 시각 토큰 100% 절감 및 수치 산술 정확도 향상 | [arXiv:2606.03264](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.03264v1) | 

### 6.2 도식 내 OCR 프롬프트 중복 주입의 득실 분석

Track A 5.3절 스키마의 `ocr_payload.raw_ocr_text`를 학습 프롬프트에 일괄 중복 주입하는 전략은 직관과 달리 **역효과**를 낼 수 있습니다.

* **부정적 실증 근거:** 다국어 과학 시험 VQA 대회 우승 시스템 보고서인 [FAU at ImageCLEF 2026 (2026.08)](https://arxiv.org/html/2608.01664v1)은 Qwen 계열 VLM에 대해 **원시 OCR 프롬프트 주입(Raw OCR Prompt Injection)이 Visual MCQ와 Visual OpenQA 모두에서 정확도를 오히려 하락시킴**을 Ablation으로 확인하고 최종 시스템에서 배제했습니다. 원인은 ① 도식 내 레이블의 2D 공간 배치(어느 축·어느 화살표에 속한 숫자인지)가 1D 텍스트로 평탄화되며 문맥이 파괴되고, ② 노이즈가 섞인 OCR 오인식이 모델의 "텍스트 맹신(Blind Faith in Text)" 편향([Diagnosing Visual Ignorance, 2026.06](https://arxiv.org/html/2606.06890v1))을 자극해 정상적인 시각 스트림을 억제하며, ③ 추가 텍스트 토큰 비용만 증가시키기 때문입니다.

* **권장 조건부 주입 정책:** 학습 프롬프트에 원시 `raw_ocr_text`를 무조건 주입하지 말고, **① `ocr_payload.formula_latex` 또는 `structured_representation`처럼 구조가 보존된 고신뢰도 표현(`fidelity_score >= 0.95`)만 선택 주입**하거나, **② `resolution_px`가 작아 초미세 텍스트 판독이 어려운 경우에만 좌표 태그가 결합된 구조화 보조 입력으로 제한**합니다.

## 7. 실패 사례·안티패턴 및 예산·인프라 규모별 학습 Tiered Playbook

### 7.1 학습 단계 대표 실패 사례 및 안티패턴

1. **저비트율 손실 압축 및 생성형 코덱 저장:** 저장 비용을 줄이려 학습셋을 $<0.1$ bpp JPEG나 신경망 생성 코덱으로 압축하면 [CompressVLMBench](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2512.20901v2) 결과처럼 수식·축 눈금 OCR 성능이 회복 불가능하게 붕괴합니다. **대응:** PNG 또는 WebP $\ge 85$ 유지.

2. **과도한 흰 여백 패딩 및 1D 종횡비 왜곡:** 고정 정사각형 입력에 맞추기 위해 흰 여백을 대량 패딩하면 [Can't Find Waldo](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.31706v1) 실증처럼 과학 차트·도식 정확도가 5\~18% 하락합니다. **대응:** `whitespace_ratio` 기반 타이트 크롭 후 Native Dynamic Resolution 사용.

3. **RoPE 리셋 누락 시퀀스 패킹:** `position_ids` 리셋이나 블록 대각 마스크 없이 멀티모달 샘플을 단순 이어 붙이면 문항 간 시각 특징이 교차 오염되어 수렴이 불안정해집니다. **대응:** `flash_attn_varlen_func` 또는 `neat_packing: true` 강제.

4. **극한 토큰 압축(1\~4토큰)의 자연과학 직접 적용:** [HTC-VLM](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2512.08240v2)·[ETC](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.00543v2)급 극한 압축을 자연과학 SFT에 바로 적용하면 정답률 유지율이 87\~95%에 그쳐 미세 물리·화학 추론이 붕괴합니다. **대응:** 50% 적응 압축([InternVL 3.5 ViR](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2))으로 $\ge 99.0\%$ 유지.

### 7.2 예산·인프라 규모별 학습 Tiered Playbook

| 인프라 규모 | 권장 하드웨어 및 백본 | 핵심 학습 최적화 스택 | 예상 효율·비용 이득 | 자연과학 적용 가이드 | 
| ----- | ----- | ----- | ----- | ----- | 
| **Tier 1: 소규모 LoRA** (개인·소형 랩) | 1\~2× RTX 4090 / A100 80GB; 2B\~8B 백본 ([Qwen3-VL](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2511.21631), [InternVL 3.5-8B](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2)) | [Unsloth Packing](https://www.google.com/search?q=https%3A%2F%2Funsloth.ai%2Fdocs%2Fblog%2F3x-faster-training-packing) 또는 [LLaMA-Factory](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fhiyouga%2FLlamaFactory) (`neat_packing: true`) + LoRA + Track A `b1_training_policy` 사전 필터링 | 패킹 결합 시 **2×\~3× 학습 가속**, 피크 VRAM \~18% 절감 | 비전 인코더 동결, 커넥터+LLM LoRA만 튜닝; 화학 분자는 [ChemVA](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.17214v1) SMILES+IUPAC 하이브리드 병행 | 
| **Tier 2: 중규모 SFT** (연구실·스타트업) | 1\~2노드 (8\~16× A100/H100 80GB); 8B\~32B 백본 ([InternVL 3.5-Flash](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2), [Kimi-VL](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2504.07491v3)) | [ms-swift](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fmodelscope%2Fms-swift) / XTuner 2D 패킹 + FlashAttention-3 + **ViR 50% 적응 압축** + 2단계 해상도 커리큘럼 (`512px → Native`) | 시각 토큰 **-50%**, 학습 처리량 **+100%+**, 정답률 **99.4\~99.5% 보존** | `table_image`는 HTML 치환, `biology_microscopy`·`earth_map_satellite`는 원본 RGB 고해상도 고정 | 
| **Tier 3: 대규모 풀 튜닝 / RL** (기관·클러스터) | 8노드+ (64\~256× H100/H200); 72B\~241B MoE ([GLM-4.5V](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2507.01006v6), [InternVL 3.5-241B](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2)) | [Megatron-Core Dynamic-CP THD Packing](https://www.google.com/search?q=https%3A%2F%2Fdeveloper.nvidia.com%2Fblog%2Fspeeding-up-variable-length-training-with-dynamic-context-parallelism-and-nvidia-megatron-core%2F) + DP 랭크 부하 균형 32K 패킹 + [TuringViT](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.24253v1) 4단계 해상도 커리큘럼 + Cascade RL | Fwd-Bwd **-50%**, RL GPU-hour **-47%**([InternVL 3.5](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2508.18265v2)) | 물리·화학 단위 검증기 기반 RLVR 보상([GLM-4.5V](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2507.01006v6))과 [Not All Error Yields to Scale](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2610.01640v1) VPE 공식으로 모델 크기 vs. 토큰 예산 최적화 | 
