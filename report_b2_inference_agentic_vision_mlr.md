# Track B2: 자연과학 멀티모달 VLM 추론 단계 토큰 프루닝 및 Agentic Vision 최적화 Multivocal Literature Review

> **문서 범위 및 기준 시점:** 물리·화학·생물·지구과학 4대 자연과학 도메인 및 오픈소스 서빙·에이전트 생태계 중심 (기준 시점: 2026년 12월)
>
> **선행 계약(Contract):** Track A (`report_A_dataset_parsing_mlr.md`) 5.3절 동결 메타데이터 스키마 (`schema_version: "1.0.0"`)
>
> **선행 연계:** Track B1 (`report_B1_training_representation_opt_mlr.md`) — 본 보고서는 **가중치 재학습 없는 추론 시 동적 토큰 프루닝, 서빙 KV-Cache 최적화, 저해상도 스캔+동적 Zoom-in/코드 검증(Agentic Vision), 추론 시 동적 OCR 결합**에 집중하여 Track B1(학습 단계 사전 변환)과 역할을 명확히 분리합니다.
>
> **정량 목표 임계치:** 자연과학 문항 정답률 유지율 $\ge 99.0\%$, 추론 시각 토큰·KV-Cache·Prefill 지연시간 $\ge 40\sim 50\%$ **절감** (또는 고난도 시각 문항에서 Agentic 루프를 통한 정확도 대폭 향상)

## 1. Executive Summary 및 추론 단계 지연시간·KV-Cache·정답률 트레이드오프 맵

자연과학 멀티모달 문항 추론은 두 가지 상반된 극단을 동시에 요구합니다. 한편으로는 고해상도 도식·복합 패널에서 발생하는 수천 개의 시각 토큰이 Prefill 지연시간(TTFT)과 KV-Cache VRAM을 폭증시키므로 공격적인 토큰 프루닝이 요구됩니다. 다른 한편으로는 물리 수식의 아래첨자, 화학 이온 전하, 그래프 눈금, 공간 좌표가 단 몇 개 패치에 집중되어 있어 범용 어텐션 프루닝을 무차별 적용할 경우 **수식 CDM이 83.47→5.02로 완전 붕괴**하는 치명적 실패가 발생합니다([RTPrune, ICML 2026](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3)).

`2025.06~현재` 추론 최적화 연구는 세 가지 핵심 돌파구를 통해 이 딜레마를 해소하고 있습니다. 첫째, LLM 내부 동적 프루닝이 FlashAttention 및 PagedAttention 메모리 단편화(0% VRAM 회수 함정)와 충돌함이 규명되면서([NVIDIA Efficient AI Blog, 2026.06](https://www.google.com/search?q=https%3A%2F%2Fresearch.nvidia.com%2Flabs%2Feai%2Fblogs%2Fkv-cache-compression-and-its-infra-problems%2F)), **Pre-LLM 단계 구조 보존 프루닝**([Nüwa, ICLR 2026](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2602.02951v1), [RTPrune, ICML 2026](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3))과 **디코딩 중 시각 시선 이동(RVIS) 복구**([DSTP, 2026.04](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.12358v1)), **128토큰 블록 압축**([TriAttention, ICML 2026](https://www.google.com/search?q=https%3A%2F%2Fresearch.nvidia.com%2Flabs%2Feai%2Fblogs%2Fkv-cache-compression-and-its-infra-problems%2F))이 실무 서빙 표준으로 부상했습니다. 둘째, Visual Attention Sink가 비전 인코더가 아닌 LLM 백본의 텍스트 싱크 방향을 차용한 현상임이 수학적으로 규명되어 키 벡터 투영 편집만으로 위치 정확도가 극적으로 회복되었습니다([Attention Sinks in VLMs, 2026.10](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2610.15855v2)). 셋째, **"Thinking with Images"** 패러다임([DeepEyes](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.14362v3), [DeepEyesV2](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2511.05271v4), [Mini-o3](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2509.07969), [VTool-R1](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.19255v4), [VisLens](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.30705v1))이 저해상도 전역 스캔 후 필요 영역만 동적 확대·코드 검증함으로써 고난도 과학 차트(CharXiv Reasoning **+8.7pt**)와 수학·고해상도 벤치마크의 정확도 상한을 끌어올렸습니다.

### 추론 단계 전략별 지연시간·KV-Cache·정답률 트레이드오프 맵

| 추론 최적화 전략 | 대표 기법 (랜드마크 → 최신) | KV-Cache / Prefill / 지연시간 효과 | 정확도 유지 / 향상 ($\Delta\text{Acc}$) | 자연과학 문항 적용 적합도 | 
| ----- | ----- | ----- | ----- | ----- | 
| **LLM 내부 정적 프루닝** (3절) | FastV, SparseVLM, PDrop | FLOPs -45\~-54%, KV -67% (단, PagedAttention 회수 제약) | 일반 VQA 96\~99%, **수식 CDM 붕괴(83.5→5.0)** | **비권장** (수식·표·좌표 손실 및 CoT 중 RVIS 붕괴) | 
| **Pre-LLM 구조 보존 / OCR 특화 프루닝** (3절) | VisionZip → **Nüwa**, **RTPrune**, **VisCache** | Prefill **-18.9\~-62%**, FLOPs -15\~-89%, KV -66.7% | OmniDocBench **99.47%**(RTPrune), RefCOCO **96.4%**(Nüwa 50%) | **강력 권장** (vLLM/SGLang FlashAttention 완전 호환) | 
| **디코딩 중 동적 복구** (3절) | **DSTP** (2026.04) | FastV 대비 E2E **-19.4%**(출력 폭증 억제) | FastV 붕괴 복구 (InternVL3.5 **56.7%→92.4%**) | 장문 CoT 물리·화학 풀이 시 필수 보완 | 
| **단일 패스 고속 확대** (4절) | **VisLens** (2026.08) | **0.98\~1.47s/ex** (멀티턴 에이전트 대비 8.5\~22× 고속) | V\*/HRBench **+8.5\~+10.0pt** | 자연·현미경 사진 적합; 미세 수식·화살표는 한계 | 
| **멀티턴 Agentic + OCR/코드 검증** (4·5절) | V\*/VisCoT → **DeepEyesV2**, **VTool-R1**, **VLM-in-Sandbox** | 멀티턴 지연 **8.8\~12.5s/ex** (누적 토큰 증가) | CharXiv-Reason **+8.7pt**, MathVision **+15.8pt**, ChartQA **+12.2pt** | 고난도 복합 패널·정밀 차트·표 수치 검증에 최적 | 

## 2. 추론 효율성 지표 및 어텐션 희소성 수학적 모델링

### 2.1 Prefill (TTFT), Decode (TPOT) 및 KV-Cache 메모리 수식

입력 시각 토큰 수 $N_v$, 텍스트 토큰 수 $N_t$ ($n = N_v + N_t$), 생성 토큰 수 $O$, 레이어 수 $L$, 히든 차원 $d$, FFN 중간 차원 $m$, KV 헤드 수 $n_{\text{kv}}$, 헤드 차원 $d_h$, 정밀도 바이트 수 $b$(FP16/BF16=2)에 대해 추론 연산과 메모리는 다음과 같이 분해됩니다([FastV](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.06764v3), [PyramidDrop](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2410.17247v2), [DSTP](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.12358v1)):

$$
\text{FLOPs}_{\text{prefill}} = L(4nd^2 + 2n^2d + 3ndm), \qquad \text{FLOPs}_{\text{decode}} = \sum_{i=0}^{O-1} L\big(4d^2 + 2(n+i)d + 3dm\big)
$$

$$
\text{Mem}_{\text{KV}} = 2 \cdot L \cdot n_{\text{kv}} \cdot d_h \cdot (N_v + N_t + O) \cdot b
$$

레이어 $K$ 이후 시각 토큰의 \$R%$를 제거해 잔존 시퀀스 길이가 $\\hat{n}$이 될 때의 이론적 Prefill FLOPs 절감률은 다음과 같습니다([FastV, ECCV 2024](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.06764v3)):

$$
\text{FLOPs Reduction} = 1 - \frac{K(4nd^2+2n^2d+2ndm) + (L-K)(4\hat{n}d^2+2\hat{n}^2d+2\hat{n}dm)}{L(4nd^2+2n^2d+2ndm)}
$$

[SparseVLM (ICML 2025)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2410.04417v4)는 LLaVA-1.5-7B에서 시각 토큰을 576→192(-66.7%)로 압축 시 KV-Cache가 302.4 MB→100.8 MB(**-67%**)로 선형 감소함을 실측했습니다.

### 2.2 VLM 레이어별 어텐션 희소성, RVIS 및 Visual Attention Sink 모델링

* **얕은 층 vs. 깊은 층 어텐션 붕괴 ([FastV, ECCV 2024](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.06764v3)):** 레이어 $j$의 이미지 어텐션 효율 $\epsilon_{\text{img}}^j = \frac{\sum_{i=1}^n \alpha_{\text{img}}^{i,j}}{N_v}$ 측정 결과, LLaVA-1.5-7B에서 시각 토큰이 입력의 64%를 차지함에도 Layer 1–2(50%) 이후 깊은 층에서는 시스템 프롬프트 평균 어텐션의 0.21%만 수신합니다(시스템 프롬프트 효율이 이미지 토큰의 **472×**).

* **시각 어텐션 엔트로피(VAE)와 공간 그라운딩 붕괴 ([Nüwa, ICLR 2026](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2602.02951v1)):**
  

  $$
  \text{VAE}=\frac{1}{N_v-1}\sum_{i=2}^{N_v}\left(-\sum_{j=1}^{i-1}p(v_j\vert{}v_i)\log_2 p(v_j\vert{}v_i)\right), \qquad \text{OCC}(\mathcal{O})=\frac{\vert{}V_k^{\text{model}}\cap V_{\mathcal{O}}\vert{}}{\vert{}V_k^{\text{model}}\cup V_{\mathcal{O}}\vert{}}
  $$

  
  중간층(Layer 8–15)의 Vision-to-Vision 어텐션을 차단하면 일반 VQA(GQA)는 61.9→55.2에 그치나 공간 그라운딩(RefCOCO)은 **58.30→2.64로 붕괴**합니다. 즉 자연과학 도식의 좌표·방향 추론은 중간층의 전역 좌표 프레임에 결정적으로 의존합니다.

* **디코딩 중 시각 초점 이동(RVIS, [DSTP, 2026.04](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.12358v1)):** 장문 추론(CoT) 디코딩 중 모델이 참조하는 시각 패치는 스텝마다 이동합니다(예: 물리 문제에서 1단계 회로 저항 판독 → 2단계 전압원 확인). Prefill 시점 어텐션만으로 토큰을 영구 삭제하는 정적 프루닝은 RVIS 때문에 MathVerse에서 61.29→32.23(-29.06)으로 붕괴합니다.

* **Visual Attention Sink의 기하학적 기원 ([Attention Sinks in VLMs Are Borrowed, Not Seen, 2026.10](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2610.15855v2)):** 타깃 박스 $\mathcal{B}$ 외부에서 정규화 어텐션 $r_j^\ell = a_j^\ell / \sum_{j'\in\mathcal{I}} a_{j'}^\ell$이 $n r_j^\ell \ge 100$을 만족하는 토큰을 Visual Attention Sink로 정의할 때, 이는 비전 인코더가 아니라 **LM 백본의 텍스트 싱크 방향을 차용**한 현상입니다. 중심화 키 코사인 유사도 \$\\tilde{c}*j = \\frac{\\langle k_j - \\bar{k}, k*{t^\\star} - \\bar{k}\\rangle}{\\Vert{}k_j-\\bar{k}\\Vert{}\\Vert{}k\_{t^\\star}-\\bar{k}\\Vert{}}\$만으로 7개 모델에서 **평균 AUC 99.9**로 탐지됩니다(Qwen3-VL-8B 이미지 어텐션의 **66%**, Pixtral-12B **76%** 점유 vs. InternVL3-8B 2%). 키 벡터 투영 편집 $k_j \leftarrow k_j - (\langle k_j, \hat{u}\rangle - \operatorname{median}_{j'\in\mathcal{I}}\langle k_{j'}, \hat{u}\rangle)\hat{u}$ 적용 시 Top-1 타깃 위치 정확도가 극적으로 회복되고(Qwen3-VL-8B 0.00→0.47, InternVL3.5-8B 0.00→0.72), 엔트로피 트리거 재탐색 결합 시 40개 벤치마크 쌍 평균 **+4.3pt** 향상됩니다.

## 3. Training-free 시각 토큰 프루닝·머징 및 서빙 프로파일링 제약

Track B1의 학습 단계 커넥터 압축(Pixel Unshuffle, ViR 등)과 달리, 본 절의 기법들은 사전학습·파인튜닝된 오픈 가중치 VLM의 파라미터를 수정하지 않고 **추론 시점에만 동적 적용**됩니다.

### 3.1 Training-free 프루닝·머징 독립 비교표 (랜드마크 ≤2024 vs. 최신 `2025.06~현재`)

*(물리·화학·생물·지구과학 4대 세부 과목별 개별 분해 수치는 각 원문 미공개로 `N/A (원문 미공개)` 표기)*

| 시기 구분 | 기법 (발행 시점) | 스코어링 수식 및 레이어 스케줄 | 토큰/KV 압축률 | $\Delta\text{Acc}$ 및 과학/수식/차트 Ablation | FLOPs / KV-Cache / 지연시간 절감 | 원문 전용 URL | 
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | 
| **랜드마크 (≤2024)** | **FastV** (2024.03) | LLM Layer $K=2$ 수신 어텐션 하위 $R\%$ 제거 | 576→288 (-50%) | 13B Avg 73.6→73.6; MMMU 36.4→36.7, SQA-I 72.99→73.23, AI2D 59.45→58.96 *(단, OCR 수식 붕괴)* | FLOPs **-45%**, A40 지연 **-36.7%**, GPU Mem -21.1% | [arXiv:2403.06764](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.06764v3) | 
| **랜드마크 (≤2024)** | **PruMerge / PruMerge+** (2024.03) | Pre-LLM CLIP -2층 CLS 어텐션 IQR 이상치($Q_3+1.5\text{IQR}$) + k-NN 키 병합 | 576→\~32 (-94.5%) / +25% | Training-free: SQA-I 66.8→68.0, TextVQA 58.2→54.0(-4.2), POPE 85.9→76.2(-9.7) | Roofline: FLOPs **-90.2%**, Prefill **-82.7%**(5.8×), Mem -41.2% | [arXiv:2403.15388](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.15388v6) | 
| **랜드마크 (≤2024)** | **HiRED** (2024.08) | Pre-LLM ViT 초기층($l=0$) 서브이미지 예산 할당 + 최종층($l=22$) 드롭 | 2880→576 (-80%) | SQA 73.2→73.4, DocVQA 73.4→60.8(-12.6), **ChartQA 54.8→42.0(-12.8)** | P40: 처리량 **4.7×**, **TTFT -78%**, Mem -14% | [arXiv:2408.10945](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2408.10945v3) | 
| **랜드마크 (≤2024)** | **SparseVLM** (2024.10) | 텍스트 평가자 선별 → 행렬 랭크 적응 비율 $N=\lambda(L_v-\text{rank}(\mathbf{P}))$ + 밀도 피크 재활용 | 576→192 (-66.7%) | 192tok Avg **99.1%**, SQA 69.5→68.7; Qwen2-VL(\~1320→600) Avg 98.0% | FLOPs **-53.7%**, CUDA **-36.9%**, **KV-Cache -67%**(302.4→100.8MB) | [arXiv:2410.04417](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2410.04417v4) | 
| **랜드마크 (≤2024)** | **PyramidDrop (PDrop)** (2024.10) | $S=4$ 스테이지 지수 감소 $V_s=V_0\lambda^{s-1}$ ($\lambda=0.5$); 마지막 지시어 토큰 $O(n)$ 스코어링 | 평균 192/128/64 tok | NeXT-7B Avg 70.9→70.5(-0.4), SQA-I 70.4→69.4 (FlashAttn 호환) | TFLOPs **-54.3%**(20.8→9.5) | [arXiv:2410.17247](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2410.17247v2) | 
| **랜드마크 (≤2024)** | **VisionZip** (2024.12) | Pre-LLM 인코더(-2층) Dominant 선별 + 잔여 키 내적 Contextual 병합 | 2880→160 (-94.4%) / 576→192 | 192tok Avg **98.5%**(MMMU 36.3→36.6); NeXT-7B(160) Avg 92.0%, TextVQA -5.1 | A800(160): **Prefill 7.8×**(218→27.8ms), 총 시간 3.0×, Mem -21.5% | [arXiv:2412.04467](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.04467v1) | 
| **최신 (2025.06\~)** | **Nüwa** (2026.02 / ICLR 2026) | Pre-LLM $M\times M$ 그리드 현저성 $S(t_i)=\alpha_{\text{cls},i}\Vert{}\mathbf{k}_i\Vert{}_2$ → 상위 25% **Pillar(무변경)** + 공간 근접 Collector 병합 + 중간층 텍스트 코사인 프루닝 | Qwen2.5-VL 50%; LLaVA 64tok (-88.9%) | Qwen2.5-VL(50%): VQA **98.1%**, **RefCOCO 96.4%**; LLaVA(64tok) RefCOCO **47.2%**(vs. FastV 3.8%, VisionZip 7.3%) | A100(64tok): TFLOPs **-89.2%**, **Prefill -62%**(124→46ms). FlashAttn 호환 | [arXiv:2602.02951](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2602.02951v1) | 
| **최신 (2025.06\~)** | **DSTP** (2026.04) | 디코딩 중 RVIS 탐지 $\text{Sim}(a_{t_0\to v}, a_{t_l\to v}) < 0.75$ 시 예비 토큰 $L=20$스텝 임시 복구 후 원복 | 잔존 33.3% (-66.7%) | Qwen3-VL-4B: FastV **55.68%→82.90%**(MathVerse 32.2→52.5); InternVL3.5-8B: **56.66%→92.44%**(MathVerse 21.6→40.2) | L40S MathVerse: Vanilla 127.3s → FastV 119.4s → **FastV+DSTP 102.6s (-19.4%)** | [arXiv:2604.12358](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.12358v1) | 
| **최신 (2025.06\~)** | **RTPrune** (2026.05 / ICML 2026) | Pre-LLM $\ell_2$-노름 선별 + Sinkhorn OT 병합 + Sobel 엣지 밀도 $\rho$ 기반 동적 프루닝률 $r_{\text{dyn}}=f_{\text{norm}}(\varphi)(1-\rho)$ | DeepSeek-OCR-Large: 400→337 (-15.75%) | **OmniDocBench 85.55→85.10 (99.47%)**, **Formula CDM 81.70→82.70**; olmOCR-Bench **97.88%**(ArXiv Math 74.7→73.7) | GFLOPs **-15.3%**, **Prefill 1.23×**(-18.9%), Decode 20.9→20.7ms/tok | [arXiv:2605.00392](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3) | 
| **최신 (2025.06\~)** | **VisCache** (2026.08) | CLIP MMR + **PruneKV**: 전역 공유 스코어 $s_v$, 포물선 레이어 예산 $b_l=1-\frac{(l-1)^2}{2(h-1)^2}$, 비대칭 Key 삭제·Value 융합($\mu=0.7$) | RR=28% / 19% | Qwen2.5-VL-3B: Avg 44.16→**45.64(+1.48)**; 32B: 57.46→56.86(-0.60) | DREAM1K(3B, 19%): FLOPs **-94%**, **E2E 2.35×**, **TTFT -49.5%**, **TPOT -61.6%**, **KV -66.7%** | [arXiv:2608.24063](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.24063v1) | 

### 3.2 vLLM / SGLang 서빙 프레임워크 실무 프로파일링 제약 (Grey 문헌 근거)

학계 논문에서 보고되는 이론적 FLOPs·KV 절감률은 실무 서빙 엔진(vLLM, SGLang)에 적용할 때 3가지 구조적 병목에 직면합니다.

1. **FlashAttention 어텐션 스코어 은닉:** [NVIDIA Efficient AI Blog (2026.06)](https://www.google.com/search?q=https%3A%2F%2Fresearch.nvidia.com%2Flabs%2Feai%2Fblogs%2Fkv-cache-compression-and-its-infra-problems%2F)과 [SGLang Issue #22168 (2026.04)](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fsgl-project%2Fsglang%2Fissues%2F22168)·[Issue #19887 (2026.03)](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fsgl-project%2Fsglang%2Fissues%2F19887)에 따르면, FlashAttention/FlashInfer는 $N\times N$ 어텐션 행렬을 HBM에 실체화하지 않으므로 FastV·SparseVLM·VisCache처럼 전체 어텐션 맵을 요구하는 기법은 Eager 폴백 또는 커스텀 커널 패치가 불가피합니다.

2. **PagedAttention 메모리 단편화(0% VRAM 회수 함정):** [NVIDIA Efficient AI Blog (2026.06)](https://www.google.com/search?q=https%3A%2F%2Fresearch.nvidia.com%2Flabs%2Feai%2Fblogs%2Fkv-cache-compression-and-its-infra-problems%2F)는 vLLM PagedAttention이 16-토큰 물리 블록이 100% 비워져야만 VRAM을 회수하므로, 토큰 90%를 삭제해도 잔존 토큰이 블록마다 흩어지면 실제 VRAM 회수율이 0%가 됨을 경고했습니다. 이를 해결한 TriAttention (ICML 2026)은 Pre-RoPE Q/K 기하학 스코어링과 128토큰 단위 Forward-Packing 압축을 결합해 Qwen3-8B AIME 2025에서 무손실 정확도(40.8%)로 **처리량 2.5×**(222.8→563.5 tok/s)와 **KV 메모리 10.7× 절감**을 달성했습니다.

3. **레이어별 동적 텐서 셰이프 변동 오버헤드:** [RTPrune (2026.05)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3)은 LLM 내부 다단계 프루닝이 레이어마다 텐서 셰이프를 바꿔 실제 Prefill 가속이 1.02\~1.04×에 그침을 실측했습니다. 따라서 서빙 환경에서는 **Pre-LLM 단계 프루닝**([Nüwa](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2602.02951v1), [RTPrune](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3), [VisionZip](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.04467v1)) 또는 **블록 단위 압축**(TriAttention)이 실무적으로 압도적 우위를 가집니다.

## 4. Agentic / Tool-augmented Vision ("Thinking with Images")

고해상도 과학 복합 패널이나 미세 눈금 차트를 단일 고해상도 패스로 처리하면 수천\~만여 개 토큰이 소모되지만, **저해상도 전역 스캔 → 관심 영역(ROI) 동적 Zoom-in/Crop → Python 코드·수치 검증 루프**를 거치면 정확도와 정보 선택성을 동시에 높일 수 있습니다.

### 4.1 Agentic Vision 독립 비교표 (랜드마크 ≤2024 vs. 최신 `2025.06~현재`)

| 시기 구분 | 모델 / 프레임워크 (발행 시점) | 탐색·도구 루프 및 훈련 전략 | 주요 벤치마크 $\Delta\text{Acc}$ *(세부 4과목 분리 수치: `N/A (원문 미공개)`)* | 누적 토큰·턴 수·지연시간 트레이드오프 | 원문 전용 URL | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| **랜드마크 (≤2024)** | **V* / SEAL*\* (CVPR 2024) | LLM 상식 히트맵 기반 계층 분할 탐색 → Visual Working Memory 적재 | V\*Bench(OCR 30문항 포함) 고해상도 탐색 시초 | 타깃당 탐색 지연 **\~6초** 추가 ([V\* 분석](https://www.google.com/search?q=https%3A%2F%2Fwww.chapterpal.com%2Fs%2Fu89ydu3y%2Fv-guided-visual-search-as-a-core-mechanism-in-multimodal-llms)) | [arXiv:2312.14135](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2312.14135) | 
| **랜드마크 (≤2024)** | **Visual CoT (VisCoT)** (NeurIPS 2024) | 438k BBox 학습으로 핵심 영역(평균 면적 13.2%) 크롭 후 원본과 결합($\{H_0,H_1\}$) | $336^2$: DocVQA **29.4→49.3(+19.9)**, TextVQA +6.7, **ChartQA 17.5→22.8(+5.3)** | $224^2$ VisCoT가 $448^2$ 표준을 **절반의 시각 토큰**으로 상회 (원본+크롭 2× 토큰) | [arXiv:2403.16999](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.16999v3) | 
| **랜드마크 (≤2024)** | **Visual Sketchpad** (NeurIPS 2024) | Training-free Python 스케치(Matplotlib/NetworkX/Grounding-DINO/SAM) | GPT-4o 수학 평균 **+11.2%**(Maxflow 25.0→66.3), V\* **66.0→80.3(+14.3)** | 막대한 누적 토큰: V\* 평균 **26,647 tok/sample**(\$0.133), Math 2,211–3,143 tok | [arXiv:2406.09403](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2406.09403v3) | 
| **최신 (2025.06\~)** | **OpenThinkIMG** (2025.07) | 표준화 비전 도구 인터페이스 + **V-ToolRL** 동적 호출 RL | Qwen2-VL-2B 차트 추론: SFT 대비 **+28.83pt**, GPT-4.1 대비 **+8.68pt** | 누적 토큰·지연시간 `N/A (원문 미공개)` | [arXiv:2505.08617](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2505.08617) | 
| **최신 (2025.06\~)** | **Thyme** (2025.08) | 500K SFT + **GRPO-ATS**; 실행 가능 Python 코드로 크롭·회전·대비·수치 연산 | Qwen2.5-VL-7B([VisLens](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.30705v1) 재현): V\* 72.25%, HR-4K 69.87%, HR-8K 65.12% | 실측 지연([VisLens](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.30705v1)): V\* **8.78s**, HR-4K **10.30s**, HR-8K **12.51s/ex** | [arXiv:2508.11630](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2508.11630) | 
| **최신 (2025.06\~)** | **ZoomEye** (2025.09 / EMNLP 2025) | Training-free 4분할 계층 트리 탐색; 로짓 비율 우선순위 중단($c_a \ge \tau$) | Qwen2.5-VL-3B V\* **76.96→89.01(+12.05)**; InternVL2.5-8B HR-8K **57.38→73.63(+16.25)** | 평균 **8.20 스텝**(4분할); 단일 패스 대비 **4.8×(V*)\~22.2×(8K) 느림*\* | [arXiv:2411.16044](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2411.16044v4) | 
| **최신 (2025.06\~)** | **Mini-o3** (2025.09) | Visual Probe SFT + **Over-Turn Masking RL**(최대 6턴 학습→추론 시 수십 턴 확장) | 7B SOTA: VisualProbe-Hard **48.0%**(vs. DeepEyes 35.1%), HR-4K **88.2%** | 추론 턴 수 증가에 따라 정확도 단조 상승; 평균 지연 `N/A (원문 미공개)` | [arXiv:2509.07969](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2509.07969) | 
| **최신 (2025.06\~)** | **Pixel-Reasoner** (2025.10 / NeurIPS 2025) | 7.5k SFT + 호기심 보상 GRPO (도구 호출률 RaPR 장려) | Qwen2.5-VL-7B: V\* **70.4→84.3(+13.9)**, **InfoVQA 80.7→84.0(+3.3)** | 도구 호출률 V\* 78.53%, InfoVQA 58.95%; 지연 `N/A (원문 미공개)` | [arXiv:2505.15966](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.15966v3) | 
| **최신 (2025.06\~)** | **DeepEyes** (2026.03 / ICLR 2026) | SFT 없는 End-to-End GRPO RL; 네이티브 `image_zoom_in_tool` (최대 6턴) | Qwen2.5-VL-7B: V\* **71.2→90.1(+18.9)**, HR-8K **65.3→72.6(+7.3)**, MathVista 68.3→70.1; 32B V\* **93.3** | 평균 응답 길이: 7B **212→241 tok(+13.7%)**, 32B **314→754 tok(+140.1%)** | [arXiv:2505.14362](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.14362v3) | 
| **최신 (2025.06\~)** | **DeepEyesV2** (2026.03) | Cold-Start SFT + DAPO RL (16K); Python 크롭·마킹·수치검증 + 검색 통합 | Qwen2.5-VL-7B: **CharXiv-Desc 72.7→78.6(+5.9)**, **CharXiv-Reason 40.2→48.9(+8.7)**, **MathVerse 45.6→52.7(+7.1)** | 멀티턴 코드+검색 궤적(최대 16,384 tok); 평균 지연 `N/A (원문 미공개)` | [arXiv:2511.05271](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2511.05271v4) | 
| **최신 (2025.06\~)** | **VisLens** (2026.08) | **단일 패스** Tuned-Lens(8B의 \~0.05%)로 Pre-layer 1 시맨틱 디코딩·즉시 크롭 | Qwen2.5-VL-7B: V\* **64.9→74.3(+9.4)**, HR-8K **+8.6**; InternVL3-8B V\* **81.7(+10.0)** | **Pareto Frontier: 0.98\~1.47s/ex**(Thyme 대비 **8.5\~9.9×** 고속). 단, 수식·화살표 도식 한계 | [arXiv:2608.30705](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.30705v1) | 
| **최신 (2025.06\~)** | **Qwen-Agent** (2025.09\~2026.02) | Qwen3-VL/3.5 공식 에이전트: `zoom in`, Docker `code_interpreter`, MCP, vLLM 툴콜 | 벤치마크 정량표 `N/A (리포지토리 미공개)` | 프로덕션 서빙 표준 (`max_input_tokens=58000`, `reasoning_content` 분리) | [GitHub](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FQwenLM%2FQwen-Agent) | 

### 4.2 단일 고해상도 패스 대비 저해상도 스캔+동적 확대 루프의 누적 비용 분석

멀티스텝 Agentic 루프의 총 시각 토큰은 \$N\_{v,\\text{total}} = N\_{v,\\text{low}} + \\sum\_{k=1}^{K\_{\\text{turn}}} N\_{v,\\text{crop}}^{(k)}$이며, 각 턴 $k$마다 이전 컨텍스트 전체를 재참조(Prefix Caching 적용 시 신규 크롭+텍스트만 Prefill)합니다.

* **토큰·지연시간 분기점:** [VisCoT](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.16999v3)처럼 $K_{\text{turn}}=1$회 고정 크롭($224^2 + 224^2$)은 단일 고해상도($448^2$) 대비 **시각 토큰을 50% 절감**하면서도 정확도를 상회합니다. 반면 [ZoomEye](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2411.16044v4)(평균 8.2스텝)나 [Thyme](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2508.11630)(8.78\~12.51s/ex), [Visual Sketchpad](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2406.09403v3)(26,647 tok/sample)처럼 다중 턴 탐색으로 확장되면 **단일 패스 대비 지연시간이 5×\~22× 증가**합니다.

* **자연과학 최적화 원칙:** 단순 문항은 단일 패스 또는 [VisLens](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.30705v1)(0.98\~1.47s)로 처리하고, **복합 패널(`sub_panels[]`** $\ge 2$**)·정밀 차트·다단계 수치 계산 문항만 `K_turn <= 3` 상한**으로 Agentic 루프를 트리거해야 지연시간 폭증을 통제할 수 있습니다.

## 5. 추론 시 도식 OCR·구조화 보조 입력 및 멀티스텝 시각 추론 결합

Track B1 6.2절에서 확인했듯, 원시 OCR 문자열을 정적으로 프롬프트에 무차별 중복 주입하면 정확도가 하락합니다([FAU ImageCLEF 2026](https://arxiv.org/html/2608.01664v1)). 그러나 추론 시점(Inference Time)에 Track A 5.3절 동결 스키마의 좌표 결합 메타데이터(`bbox_norm`, `sub_panels[]`, `ocr_payload.text_bboxes`, `ocr_payload.formula_latex`)를 **시각 편집·도구 호출의 앵커**로 동적 결합하면 정반대로 큰 정확도 이득이 발생합니다.

1. **좌표 기반 시각 하이라이트·마스킹 결합 ([VTool-R1, 2026.03](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.19255v4)):** 차트·표에서 추출된 구조화 OCR/바운딩 박스(`x_values_bbox`, `y_values_bbox`, `columns_bbox`, `rows_bbox` — Track A 5.3절 `ocr_payload.text_bboxes`에 1:1 대응)를 도구 입력으로 제공하고, 모델이 Python OpenCV 편집 도구(Highlight/Mask/Draw Column·Row·Bar)를 호출해 편집 이미지 \$I'$를 원본 $I$와 함께 재관찰($I \oplus I'$, 최대 1턴)하게 합니다. 그 결과 **ChartQA Bar**에서 Qwen2.5-VL-3B가 51.8→**64.0(+12.2pt)**(단순 프롬프트 도구 호출은 24.6으로 붕괴), 7B가 76.2→80.7(+4.5pt)로 상승했으며, 표 추론(VWTQ/VTabFact)에서도 3B **41.3→57.9(+16.6pt)**, 7B 64.7→71.7(+7.0pt)를 달성했습니다.

2. **샌드박스 코드 검증 + 활성 슬롯 상태 관리 ([VLM-in-Sandbox, 2026.09](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.24362v1)):** Docker 샌드박스 내 Python·OCR·플로팅 도구와 **Image Ledger + 2개 활성 이미지 슬롯(`focus`, `aux`) + 명시적 `Promote`** 상태 관리를 결합하여, 불필요한 과거 크롭 이미지를 컨텍스트에서 축출합니다. Qwen3.5-9B 기준 **MathVision 42.11→57.89(+15.78pt)**, **WeMath 76.84→87.93(+11.09pt)**, **MMMU 65.81→74.10(+8.29pt)**(오답 복구율 Wrong2Right Math 57.2%, 평균 도구 호출 6.15회)를 기록했습니다.

3. **Track A 스키마(`routing_hints.b2_inference_policy`) 기반 추론 라우팅:**

   * `preserve_unpruned_ocr`: `chemistry_molecule`, 수식 밀집 도식, `table_image` — 범용 프루닝 금지, [RTPrune](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3)(최대 -15%) 또는 무압축 유지 + 필요 시 `ocr_payload.text_bboxes` 기반 VTool-R1 하이라이트 호출.

   * `allow_prellm_prune_50`: 일반 단면도·삽화·여백 큰 도식 — [Nüwa](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2602.02951v1) 50% Pre-LLM 프루닝으로 Prefill·KV-Cache 즉시 절감.

   * `trigger_agentic_zoom`: `compound_figure`(`sub_panels[]` $\ge 2$)·초고해상도 `scientific_chart`·`biology_microscopy` — 저해상도 전역 스캔 후 `sub_panels[].bbox_norm`을 초기 앵커로 [DeepEyesV2](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2511.05271v4) / [VLM-in-Sandbox](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.24362v1) 1\~3턴 Zoom-in·Python 수치 검증 루프 실행.

## 6. 추론 실패 사례 및 안티패턴

1. **과도한 어텐션 프루닝으로 인한 미세 수식·표·좌표 붕괴:** [RTPrune (ICML 2026)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3) 실측에서 DeepSeek-OCR-Base에 25% FastV 프루닝 적용 시 OmniDocBench **Formula CDM이 83.47→5.02, Table TEDS가 88.82→-0.29**로 붕괴했고, olmOCR-Bench ArXiv Math(74.7)가 FastV에서 **1.4**, SparseVLM에서 **16.1**로 추락했습니다. [HiRED](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2408.10945v3) 역시 20% 압축 시 **ChartQA가 54.8→42.0(-12.8)** 하락했으며, [Nüwa](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2602.02951v1)는 64토큰 압축 시 FastV/SparseVLM의 RefCOCO 유지율이 1.88\~3.81%로 붕괴함을 보였습니다. **대응:** 수식·표·차트에는 `preserve_unpruned_ocr` 정책으로 [RTPrune](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3) 엣지 밀도 보호 또는 무압축 적용.

2. **프루닝으로 인한 역설적 출력 폭증(Over-generation):** [DSTP (2026.04)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.12358v1)은 Qwen3-VL-4B MathVerse에서 FastV 적용 시 핵심 시각 단서 소실로 인해 모델이 추론을 헤매며 평균 출력 토큰이 2,419.4→2,931.7(+21.2%)로 오히려 증가함을 실측했습니다. **대응:** 장문 CoT 추론 시 [DSTP](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.12358v1) RVIS 동적 복구 결합.

3. **단일 패스 패치 디코딩의 기호·화살표 오인식:** [VisLens (2026.08)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.30705v1) §5.3은 도식이 미세 패치로 쪼개지면 화살표 조각·숫자만 남아 상위 기호 개념 매칭이 실패함을 명시했습니다. **대응:** 기호·수식 도식은 Track A `sub_panels[].bbox_norm` 기반 구조화 크롭 사용.

4. **PagedAttention 0% VRAM 회수 함정 및 Agentic 컨텍스트 폭증:** 비정렬 토큰 프루닝은 서빙 VRAM을 전혀 줄이지 못하며([NVIDIA Blog, 2026.06](https://www.google.com/search?q=https%3A%2F%2Fresearch.nvidia.com%2Flabs%2Feai%2Fblogs%2Fkv-cache-compression-and-its-infra-problems%2F)), 단순 누적(Append-only) 에이전트 루프는 턴마다 고해상도 크롭을 쌓아 KV-Cache와 지연시간(8.8\~12.5s+)을 폭증시킵니다([Thyme](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2508.11630), [VLM-in-Sandbox](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.24362v1)). **대응:** 128토큰 블록 압축(TriAttention) 및 2-슬롯(`focus`, `aux`) Image Ledger 상태 관리 적용.

## 7. 예산·인프라 규모별 서빙·추론 Tiered Playbook

| 인프라 규모 | 권장 하드웨어 및 서빙 엔진 | 핵심 추론 최적화 스택 | 예상 성능·지연시간·메모리 근거 | 자연과학 서빙 운영 전략 | 
| ----- | ----- | ----- | ----- | ----- | 
| **Tier 1: 단일 GPU 서빙** (로컬 연구·소규모 API) | 1× RTX 4090/5090 (24\~32GB) 또는 L40S 48GB; vLLM / SGLang + 4B\~9B VLM | Pre-LLM 프루닝([Nüwa](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2602.02951v1) 50% / 수식은 [RTPrune](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.00392v3)) + [Attention Sink 키 편집](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2610.15855v2) + Prefix Caching | Prefill **-18.9\~-62%**, OmniDocBench **99.47% 보존**, FlashAttention 완전 호환 | `b2_inference_policy`로 수식·화학은 무압축/RTPrune, 일반 도식만 50% 프루닝; 단일 패스 응답 $\le 1.5$s 유지 | 
| **Tier 2: 멀티 GPU 서빙** (연구실·중규모 서비스) | 4\~8× A100/H100 80GB; vLLM / SGLang (TP/DP) + 32B\~72B VLM | **TriAttention** 128토큰 블록 KV 압축([NVIDIA Blog](https://www.google.com/search?q=https%3A%2F%2Fresearch.nvidia.com%2Flabs%2Feai%2Fblogs%2Fkv-cache-compression-and-its-infra-problems%2F)) + [DSTP](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.12358v1) RVIS 복구 + [VisLens](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.30705v1) 고속 확대 | 처리량 **2.5×**, **KV 메모리 10.7× 절감**, 장문 CoT 출력 폭증 억제(-19.4% 지연) | PagedAttention 단편화 제거로 동시 배치 크기 극대화; 자연·현미경 고해상도 문항은 VisLens(0.98\~1.47s)로 1차 처리 | 
| **Tier 3: 에이전트 파이프라인** (고난도 과학 추론·평가 클러스터) | 멀티노드 H100/H200 + 격리 Docker 샌드박스 워커 풀; [Qwen-Agent](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FQwenLM%2FQwen-Agent) + vLLM | [DeepEyesV2](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2511.05271v4) / [VTool-R1](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.19255v4) + [VLM-in-Sandbox](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.24362v1) 2-슬롯 Image Ledger + Track A `sub_panels[]`·`text_bboxes` 주입 | CharXiv-Reason **+8.7pt**, MathVision **+15.8pt**, ChartQA **+12.2pt** (평균 1\~3턴 제한 시 지연 통제) | 복잡 복합 패널·정밀 차트·표 문항만 에이전트 큐로 라우팅; `K_turn <= 3` 하드 캡 및 타임아웃으로 무한 루프 차단 | 
