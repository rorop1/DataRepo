# Track A: 자연과학 멀티모달 문항 데이터셋 구축 및 원천 문서 파싱 Multivocal Literature Review

> **문서 범위 및 기준 시점:** 물리·화학·생물·지구과학 4대 자연과학 도메인 및 오픈소스·공개 가중치 생태계 중심 (기준 시점: 2026년 12월)  
> **연계 보고서:** Track B1 (`report_B1_training_representation_opt_mlr.md`, 학습 단계 시각·토큰·하이브리드 표현 최적화) / Track B2 (`report_B2_inference_agentic_vision_mlr.md`, 추론 단계 토큰 프루닝 및 Agentic Vision 최적화)  
> **정량 목표 임계치:** 원천 문서 파싱·문항-도식 매핑(Binding) 정확도 **$\ge 95\%$**, 고품질 시각 의존 문항 순도 **$\ge 95\%$**

---

## 1. Executive Summary 및 End-to-End 데이터 구축 아키텍처

자연과학(물리·화학·생물·지구과학) 멀티모달 문항은 일반 자연 이미지 VQA와 본질적으로 다른 두 가지 구조적 난제를 안고 있습니다. 첫째, 원천 문서(시험지·교재·학술지 PDF 및 스캔본)가 다단 레이아웃, 밀집 수식(위·아래첨자, 벡터 기호, 화학 반응식), 다중 패널 복합 그림(Compound Figures), 페이지 걸침 표를 동시에 포함하므로 단일 OCR 패스만으로는 텍스트-도식-보기 간 의미 결합이 빈번하게 붕괴합니다. 둘째, 기존 공개 벤치마크 상당수가 이미지를 보지 않고 텍스트만으로 풀리는 단축경로(Shortcut) 문항이나 사전학습 오염 문항을 포함하고 있어, 필터링 없이 학습·평가에 투입할 경우 시각 추론 역량이 왜곡됩니다([MMStar](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.20330v1), [MMGist](https://arxiv.org/html/2606.22437v2)).

2025년 하반기부터 2026년 하반기(`2025.06~현재`) 사이 오픈소스 문서 파싱 생태계는 2024년 이전의 다단계 휴리스틱 OCR 파이프라인에서 **0.9B~3B급 초경량 문서 특화 VLM**으로 급격히 전환되었습니다. [PaddleOCR-VL-1.6](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.03264v1)이 OmniDocBench v1.6에서 **96.33%**(수식 CDM **97.49%**, 표 TEDS **94.76%**)를, [GLM-OCR (0.9B)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1)이 OmniDocBench v1.5 **94.62%** 및 초당 1.86페이지 처리량을, [Granite Docling V2 (500M)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2611.37727)가 초당 18.5페이지 속도를 달성함으로써, 자연과학 원천 파싱 정확도 $\ge 95\%$ 달성이 대규모 상용 API 없이도 오픈소스 스택에서 실현 가능한 수준에 도달했습니다.

### End-to-End 자연과학 멀티모달 문항 구축 6단계 아키텍처

1. **Stage 1 — 원천 수집 및 물리 열화 전처리:** 저작권·라이선스(CC-BY 등) 사전 분류 후, 스캔·촬영본에 대해 기울기 보정, 그림자·왜곡 복원([DocRes](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2405.04408), [DocRevive](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.10077v2)) 및 **300 DPI** 기준 래스터화([DECIMER-Image-Segmentation](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FKohulan%2FDECIMER-Image-Segmentation))를 수행합니다.
2. **Stage 2 — 레이아웃 탐지 및 이기종 요소 분리 파싱:** [PP-DocLayout-V3](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1) 또는 [DocLayout-YOLO](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2410.12628)로 본문·수식·표·도식을 분리하고, [PaddleOCR-VL-1.6](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.03264v1), [GLM-OCR](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1), [MinerU 2.5 Pro](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.04771v2) 등 특화 파서로 LaTeX 수식과 HTML 표를 추출합니다.
3. **Stage 3 — 다단 읽기 순서 및 페이지 걸침 복원:** [XY-Cut++](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2504.10258)(DocBench-100 **98.8 BLEU**)로 크로스 레이아웃 요소를 사전 분리한 뒤 다단 순서를 복원하고, [MPDocBench-Parse](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.22100v1) 프로토콜에 따라 페이지 경계에 걸친 표·문단·문항을 병합합니다.
4. **Stage 4 — 문항 세그멘테이션 및 텍스트-도식-보기 매핑(Binding):** 복합 과학 그림을 원자 패널로 분해하고([MatMMExtract / MatSciFig](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.29667v1)), 그래프·온톨로지 기반 할당([Evidence Units](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.00500v1))으로 지문·도식·서브캡션·보기를 정규화된 바운딩 박스(`bbox_norm`)와 함께 1:1 결합합니다.
5. **Stage 5 — 시각 의존성 필터링 및 데이터 오염 검증:** Blind-LLM 텍스트 전용 필터링([MMStar](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.20330v1), [B-Clean](https://arxiv.org/html/2606.06890v1))과 3단계 품질 관문([MMGist](https://arxiv.org/html/2606.22437v2))으로 시각 의존 문항 순도 $\ge 95\%$를 확보하고, n-gram·MinHash 및 인컨텍스트 오염 탐지([CoDeC](https://arxiv.org/html/2510.27055v1))로 누출 문항을 격리합니다.
6. **Stage 6 — 계약 우선(Contract-First) 표준 메타데이터 직렬화:** 5.3절의 동결 JSON 스키마(`schema_version: "1.0.0"`)로 직렬화하여 Track B1(픽셀 전처리·동적 해상도·하이브리드 라우팅)과 Track B2(동적 Zoom-in·추론 시 OCR 결합)에 일관된 입력 인터페이스를 제공합니다.

---

## 2. 정량 평가 지표 및 수학적 정의

자연과학 원천 문서 파싱과 데이터셋 정제 파이프라인의 품질을 객관적으로 통제하기 위해, Track A는 5대 핵심 정량 지표를 표준으로 채택합니다. 모든 파서·알고리즘·필터링 기법 비교는 본 절의 수식 정의를 기준으로 일관되게 평가합니다.

### 2.1 텍스트·읽기 순서 정확도: Normalized Edit Distance (NED) 및 OmniDocBench 종합 지표
일반 본문 추출 및 다단 읽기 순서(Reading Order) 평가에는 레벤슈타인 편집 거리 기반 정규화 편집 거리($\text{NED}$)를 사용합니다([OmniDocBench](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2412.07626v2), [Real5-OmniDocBench](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.04205v2)).

$$\text{NED}_{\text{err}}(s_1, s_2) = \frac{\text{Lev}(s_1, s_2)}{\max(|s_1|, |s_2|)}, \qquad \text{NED}_{\text{sim}}(s_1, s_2) = 1 - \text{NED}_{\text{err}}(s_1, s_2)$$

[OmniDocBench 공식 저장소](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fopendatalab%2FOmniDocBench)의 v1.5/v1.6 종합 점수($\text{Overall}$)는 텍스트, 표, 수식 3대 축을 동일 가중치로 결합합니다.

$$\text{Overall} = \frac{(1 - \text{Text Edit Distance}) \times 100 + \text{Table TEDS} + \text{Formula CDM}}{3}$$

최신 연구인 [RankShift (2026.11)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2611.10679v1)는 OmniDocBench v1.5 및 Real5-OmniDocBench에서 정렬 방식(End-to-End vs. Match-to-Match)에 따라 파서 순위가 뒤바뀔 수 있음을 지적하며, Kendall's $\tau$와 2,000회 부트스트랩 95% 신뢰구간 병기를 권장합니다.

### 2.2 수식 인식 정확도: CDM (Character Detection Matching) 및 PA-CDM
LaTeX 수식은 동일한 물리·화학 수식을 여러 문자열로 표기할 수 있어(예: `\frac{1}{2}mv^2` vs. `{1 \over 2} m v^{2}`) 문자열 기반 BLEU나 편집 거리가 오탐을 유발합니다. [CDM (2024.09)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2409.03643)([HTML 원문](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2409.03643v1))은 예측 LaTeX와 정답 LaTeX를 이미지로 렌더링하고 각 기호에 고유 색상을 부여해 문자 단위 바운딩 박스를 추출한 뒤, 헝가리안 알고리즘(Hungarian Matching)과 RANSAC 공간 일관성 검증으로 매칭 정밀도($P_{\text{cdm}}$)·재현율($R_{\text{cdm}}$) 기반 F1 점수 및 완전 일치율($\text{ExpRate@CDM}$)을 산출합니다.

$$\text{CDM} = \frac{2 P_{\text{cdm}} R_{\text{cdm}}}{P_{\text{cdm}} + R_{\text{cdm}}}$$

필기 수식이나 복잡한 분수·행렬 배치 민감도를 보완하기 위해 [PA-CDM (2026.09)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.12917v1)은 상대 위치 오차 패널티를 명시적으로 통합한 위치 인식형 확장 지표를 제안했습니다.

### 2.3 표 구조 및 셀 내용 정확도: TEDS (Tree-Edit-Distance-based Similarity)
실험 측정표, 주기율표 발췌, 지질 시대표 등 자연과학 표의 구조적 정확도는 HTML DOM 트리($T_1, T_2$) 간 편집 거리 기반 [TEDS (PubTabNet, 2019/ECCV 2020)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F1911.10683)로 측정합니다. 셀 내부 텍스트 치환 비용에는 정규화 레벤슈타인 거리를 적용합니다.

$$\text{TEDS}(T_1, T_2) = 1 - \frac{\text{EditDist}(T_1, T_2)}{\max(|T_1|, |T_2|)}$$

셀 텍스트를 제외하고 행·열 병합(`rowspan`, `colspan`) 구조만 평가하는 변형이 **TEDS-S(Structure)**이며, OCR 텍스트 오류의 영향을 분리하고 셀 바운딩 박스 IoU 거리($1-\text{IoU}$)를 비용 함수로 사용하는 **TEDS-IOU**([Evaluating Table Structure Recognition, 2022](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2208.00385v1))가 보조 지표로 활용됩니다.

### 2.4 문항-도식-보기 결합 정확도: Binding F1 (Entity Linking F1)
문항 지문, 도식 패널, 서브캡션, 객관식 보기 간 관계 매핑의 정확도는 쌍 단위(Pair-level) 관계 추출 F1으로 정의합니다([FUNSD](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F1905.13538v2), [Biaffine VRD RE](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2110.09915v1), [PEneo/RFUND](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2401.03472v2)). 예측된 엔티티 관계 쌍 집합을 $\hat{\mathcal{E}}$, 정답 쌍 집합을 $\mathcal{E}^*$라 할 때:

$$\text{Binding F1} = \frac{2 |\hat{\mathcal{E}} \cap \mathcal{E}^*|}{|\hat{\mathcal{E}}| + |\mathcal{E}^*|}$$

### 2.5 시각 의존성 및 사전학습 누출 정량화: Multi-modal Gain (MG) 및 Leakage (ML)
자연과학 문항이 실제로 도식·그래프·현미경 영상을 해석해야만 풀리는지 검증하기 위해 [MMStar (NeurIPS 2024)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.20330v1)는 시각 입력 포함 점수($S_v$), 이미지 제거 텍스트 전용 점수($S_{wv}$), 동일 백본 순수 LLM 점수($S_t$)로부터 다음 두 지표를 정의했습니다.

$$\text{MG} = S_v - S_{wv}, \qquad \text{ML} = \max(0, S_{wv} - S_t)$$

Track A의 고품질 시각 의존 문항 순도 목표($\ge 95\%$)는 Blind-LLM(이미지 제거 상태)에서 다수 모델이 정답을 맞히는 단축경로 문항 비율을 $5\%$ 미만으로 통제함으로써 달성합니다.

---

## 3. 4대 자연과학 도메인·구축방식별 대표 데이터셋 비교 및 패러다임 변화

자연과학 멀티모달 문항 데이터셋은 원천 확보 방식에 따라 **원천 파싱형(시험·올림피아드)**, **교재/논문형(학술지·교과서)**, **합성형(시뮬레이션·에이전트 합성)**, **멀티이미지형(복합 패널·다중 도식)**의 4대 유형으로 분류됩니다.

### 3.1 기존 랜드마크 (2024 이전 및 2025 초 과도기) vs. 최신 문헌 (`2025.06~현재`) 비교표

| 시기 구분 | 데이터셋 (발행 시점) | 규모 (문항/그림) | 4대 자연과학 도메인 | 이미지 유형 | 구축방식 | 라이선스 | 원문 전용 URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **랜드마크 (≤2024)** | **ScienceQA** (2022.09) | ~21,000 문항 (K-12) | 물리·화학·생물·지구과학 (사회 포함) | 삽화·지도·도식·사진 | 웹 교육자료 수집·수동 필터링 | `N/A (원문 미공개)` | [arXiv:2209.09513](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2209.09513) |
| **랜드마크 (≤2024)** | **SciBench** (2023.07) | 대학 수준 문항 (세부 수량 `N/A (원문 미공개)`) | 물리·화학 (수학 포함) | 교재 도식·그래프 | 교재/논문형 (대학 교재 파싱) | `N/A (원문 미공개)` | [MatSciBench 인용](https://www.google.com/search?q=https%3A%2F%2Fwww.alphaxiv.org%2Fabs%2F2510.12171) |
| **랜드마크 (≤2024)** | **CMMMU** (2024.01) | 12,000 문항 (30과목) | 물리·화학·생물 등 | 화학구조·차트·지도·표 (39종) | 원천 파싱형 + 교재/논문형 | `N/A (원문 미공개)` | [CMMMU PDF](https://www.google.com/search?q=https%3A%2F%2Fwww.scholar-inbox.com%2Fpaper%2FZhang2024ARXIV_CMMMU_A_Chinese_Massive.pdf) |
| **랜드마크 (≤2024)** | **SceMQA** (2024.02) | 대입 과학 문항 (90%+ 상세 해설) | 물리·화학·생물 (수학 포함) | 시험 도식·그래프 | 원천 파싱형 (동일 지문 다변형) | `N/A (원문 미공개)` | [arXiv:2402.05138](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2402.05138v1) |
| **랜드마크 (≤2024)** | **OlympiadBench** (2024.02) | 8,476 문항 (물리 2,334 중 이미지 1,958) | 물리 (수학 포함) | 경시대회 물리·기하 도식 | 원천 파싱형 (올림피아드 수동 검수) | `N/A (원문 미공개)` | [arXiv:2402.14008](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2402.14008) |
| **랜드마크 (≤2024)** | **MMSci** (2024.07) | 72개 과학 분야 오픈액세스 논문·그림 | 물리·화학·생물·지구과학 | 실험 그래프·현미경·도식 | 교재/논문형 (Nature Comm. 파싱) | 오픈소스 공개 (세부 `N/A`) | [arXiv:2407.04903](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2407.04903v1) |
| **랜드마크 (≤2024)** | **ChemVLM Dataset** (2024.08) | 200,000 문항 (평가 1,000) | 화학 | 분자 구조식·실험 장치·그래프 | 원천 파싱형 (OpenDataLab 시험) | 비공개/자체 학습용 | [arXiv:2408.07246](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2408.07246v6) |
| **랜드마크 (≤2024)** | **MMMU-Pro** (2024.09) | MMMU 필터링·10지선다·비전온리 확장 | 물리·화학·생물 등 | 차트·화학구조·문항 전체 렌더링 | 합성형 (텍스트 제거·이미지 임베딩) | `N/A (원문 미공개)` | [MMMU-Pro 원문](https://www.google.com/search?q=https%3A%2F%2Fwww.scholar-inbox.com%2Fpaper%2FYue2025ACL_MMMU_Pro_A_More) |
| **과도기 (2025 초)** | **EMMA** (2025.01) | 2,788 문항 (물리 156, 화학 1,176) | 물리·화학 (수학·코딩 포함) | 복합 도식·분자구조·그래프 | 전문가 출제 + 멀티이미지형 포함 | `N/A (원문 미공개)` | [arXiv:2501.05444](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2501.05444) |
| **과도기 (2025 초)** | **MicroVQA** (2025.03) | 1,042 MCQ 문항 | 생물 (현미경 생명과학) | 형광·전자현미경 영상 | 전문가 출제 + RefineBot 단축경로 제거 | `N/A (원문 미공개)` | [arXiv:2503.13399](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2503.13399) |
| **최신 (2025.06~)** | **PhysUniBench** (2025.06 / v4 2026.02) | 3,304 문항 (8개 물리 세부, 5단계 난이도) | 물리 (대학 학부) | 문항당 1개 물리 도식 | 원천 파싱형 + 다단계 롤아웃 필터링 | 공개 (세부 `N/A`) | [arXiv:2506.17667](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2506.17667) |
| **최신 (2025.06~)** | **MME-SCI** (2025.08 / AAAI 2026) | 1,019 문항 (5개국어, 2025 출제 83.3%) | 물리·화학·생물 (수학 포함) | 시험 도식 (Text/Image-only/Hybrid) | 원천 파싱형 (최신 시험 수집) | `N/A (원문 미공개)` | [arXiv:2508.13938](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fpdf%2F2508.13938) |
| **최신 (2025.06~)** | **MatSciBench** (2025.10) | 1,340 대학 수준 재료과학 문항 | 물리·화학 인접 (재료과학) | 상평형도·결정구조·그래프 | 교재/논문형 (교재 수집·상세 풀이) | `N/A (원문 미공개)` | [arXiv:2510.12171](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2510.12171v1) |
| **최신 (2025.06~)** | **MicroVQA++** (2025.11) | 대규모 학습셋 + 전문가 검수 평가셋 | 생물 (현미경) | BIOMEDICA 학술 현미경 그림 | 교재/논문형 + 합성형 (HiCQA-Graph) | 리뷰 후 공개 예정 | [arXiv:2511.11407](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2511.11407) |
| **최신 (2025.06~)** | **KMMMU** (2026.04 / v3 2026.10) | 3,466 한국어 문항 (68k 풀 필터링) | 자연과학 포함 다학제 | 한국어 내장 도표·도식·사진 | 원천 파싱형 (한국 공식 시험) | `N/A (원문 미공개)` | [arXiv:2604.13058](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.13058v3) |
| **최신 (2025.06~)** | **MSEarth** (2026.05 / ACL 2026) | 289,000+ 그림·캡션 + QA | 지구과학 (5대 권역) | 위성·지질·기후·해양 학술 그림 | 교재/논문형 (오픈액세스 논문 파싱) | 공개 (세부 `N/A`) | [arXiv:2505.20740v3](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.20740v3) |
| **최신 (2025.06~)** | **SciVQR** (2026.05) | 54개 세부 과학 분야 (46% 전문가 풀이) | 물리·화학·생물·지구과학 | 수식·차트·화학구조·지질도·삽화 | 전문가 + LLM 다단계 품질 보증 | CC BY 4.0 | [arXiv:2605.10187](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2605.10187) |
| **최신 (2025.06~)** | **MatSciFig** (2026.06) | 391,606 원자 패널 (180,571 복합 그림) | 물리·화학 인접 (재료) | 현미경·회절·분광·플롯 (19분류) | 교재/논문형 + 멀티이미지형 (XML 분해) | CC-BY-NC 4.0 | [arXiv:2606.29667](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.29667v1) |
| **최신 (2025.06~)** | **Science Edge Evaluation (SEE)** (2026.08) | 1,116 문항 (공개 1,049 / 비공개 67) | 화학·생물·재료과학 융합 | 실제 연구실 실험 이미지·논문 그림 | 교재/논문형 + 이미지 필수성 검증 | 공개 ([GitHub](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FSKYLENAGE-AI%2Fscience-edge-evaluation)) | [arXiv:2608.06931](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.06931v1) |
| **최신 (2025.06~)** | **Sci-MMR** (2026.09) | Nature·Science·Cell·PNAS 800편 | 물리·화학·생물·지구과학 | 멀티이미지/복합 논문 그림·표 | 교재/논문형 + 멀티이미지형 (MinerU) | `N/A (원문 미공개)` | [arXiv:2609.11243](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.11243v1) |
| **최신 (2025.06~)** | **PhysFieldBench** (2026.09) | 물리장 이해 벤치마크 (규모 `N/A`) | 물리 | 물리장 분포 시각화 | 합성형 (시뮬레이션 기반 시각화) | `N/A (원문 미공개)` | [arXiv:2609.34072](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.34072v1) |
| **최신 (2025.06~)** | **ChemExplain** (2026.10) | 설명적 화학 추론 벤치마크 (규모 `N/A`) | 화학 | 화학 반응·분자 도식 | 합성형/전문가 설명 추론 구축 | `N/A (원문 미공개)` | [arXiv:2610.17183](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2610.17183v1) |

### 3.2 패러다임 변화 분석 (`2024 이전` vs. `2025.06~현재`)
1. **단일 시험 수집에서 "시점 신선도 + 비오염 설계"로의 전환:** 2024년 이전 데이터셋([ScienceQA](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2209.09513), [OlympiadBench](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2402.14008))은 기존 웹·경시대회 자료를 정적 수집했으나, `2025.06~현재` 데이터셋은 [MME-SCI](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fpdf%2F2508.13938)(2025년 신규 출제 문항 83.3%), [Sci-MMR](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.11243v1)(2026년 Nature·Science·Cell·PNAS 논문 비중 우세), [SEE](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.06931v1)(비공개 홀드아웃 67문항 분리)처럼 출제 시점 통제와 비공개 검증 분할을 기본 설계로 채택합니다.
2. **복합 과학 그림의 원자 패널 분해 및 멀티이미지 추론 강화:** 단일 삽화 위주였던 과거와 달리, [MatSciFig](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.29667v1)는 180,571개 복합 그림을 391,606개 원자 패널로 자동 분해해 `<이미지, 서브캡션, 본문 참조>` 삼중항으로 구축했으며, [Sci-MMR](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2609.11243v1)은 MinerU 파싱과 논증 그래프(Argumentation Graph)를 결합해 다중 그림 간 교차 추론 문항을 생성합니다.
3. **지구과학·현미경 생물학 등 소외 자연과학 도메인의 본격 확장:** 물리·수학 편중이 심했던 2024년 이전 대비, [MSEarth](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2505.20740v3)(지구과학 5대 권역 289K+ 그림)와 [MicroVQA++](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2511.11407)(현미경 생명과학)가 대규모 오픈액세스 학술지 파싱과 MLLM 에이전트 검증을 결합해 도메인 공백을 해소했습니다.

---

## 4. 원천 문서 전처리·파싱·문항 세그멘테이션·다단 복원 파이프라인

### 4.1 스캔 열화 전처리 (기울기 보정, 노이즈·그림자 제거, 초해상도)
자연과학 시험지·교재 스캔본은 모서리 그림자, 바인딩 곡면 왜곡(Warping), 저해상도 번짐으로 인해 화학 구조식의 이중결합이나 물리 수식의 아래첨자가 소실되기 쉽습니다.
* **기존 랜드마크 (≤2024):** [DocRes (CVPR 2024)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2405.04408)([GitHub](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FZZZHANG-jx%2FDocRes))은 Dynamic Task-Specific Prompt(DTSPrompt)를 도입해 기하 왜곡 보정(Dewarping), 그림자 제거(Deshadowing), 외관 향상, 디블러링, 이진화(Binarization) 5대 전처리를 단일 모델로 통합했습니다. 분자 구조 추출에서는 [DECIMER-Image-Segmentation](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FKohulan%2FDECIMER-Image-Segmentation)이 PDF 래스터화 하한선으로 **300 DPI**를 표준화했습니다.
* **최신 문헌 (`2025.06~현재`):** 프롬프트 없이 복합 열화를 복원하는 [DocRevive (2026.05)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.10077v2)와 [DocPure (2026.08)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.09536v1)가 등장했습니다. 특히 [Real5-OmniDocBench (2026.03)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.04205v1)는 OmniDocBench v1.5 전체 1,355페이지를 실제 인쇄 후 **Scanning·Warping·Screen-Photography·Illumination·Skew** 5가지 물리 열화 조건으로 1:1 재촬영해 평가했습니다. 이 벤치마크에서 초경량 특화 VLM인 [PaddleOCR-VL-1.5 (0.9B)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2601.21957v2)가 평균 **92.05%**(Warping 91.25% ~ Scanning 93.43%)를 기록해 범용 대형 모델인 Qwen3-VL-235B(88.90%)와 Gemini-3 Pro(89.24%)를 상회했으며, 이는 물리 열화 환경에서 대형 범용 VLM 호출보다 **열화 증강 학습된 특화 경량 파서**가 정확도와 비용 양면에서 우월함을 입증합니다.

### 4.2 레이아웃 탐지·수식/표/도식 분리 및 오픈소스 파서 비교
레이아웃 탐지는 2024년 10월 [DocLayout-YOLO](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2410.12628)([GitHub](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fopendatalab%2FDocLayout-YOLO))가 DocLayNet mAP 79.7%, DocStructBench 78.8%를 **85.5 FPS**로 달성하며 실시간 분리의 기준을 세웠고, 최신 파이프라인에서는 [PP-DocLayout-V3](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1)와 종단간 실시간 탐지기 [RT-DocLayout (2026.06)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.23344v1)가 다단·복합 수식·도식 영역 분리에 사용됩니다.

아래 비교표는 [GLM-OCR Technical Report Table 4 및 Table 6 (2026.03)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1)의 **OmniDocBench v1.5** 동일 기준 수치와 각 파서 원문의 v1.6·속도·비용 실측치를 통합한 결과입니다. *(자연과학 4대 과목별 개별 파싱 점수는 모든 파서 원문에서 분리 공개되지 않아 `N/A (원문 미공개)`로 표기합니다.)*

| 시기 / 세대 | 오픈소스 파서 (릴리스) | 파라미터 / 아키텍처 | OmniDocBench v1.5 Overall ↑ | Text Edit ↓ | Formula CDM ↑ | Table TEDS ↑ | Reading Order Edit ↓ | 처리 속도 / 비용 (원문 실측) | 원문 전용 URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **랜드마크 (≤2024)** | **Nougat** (2023.08) | Visual Transformer (OCR-free) | `N/A (원문 미공개)` | `N/A` | `N/A` | `N/A` | `N/A` | 학술 PDF→LaTeX 시초 (고밀도 표·다단 취약) | [arXiv:2308.13418](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2308.13418) |
| **랜드마크 (≤2024)** | **Marker v1.8.2** (2024) | 모듈형 PDF→MD/JSON | 71.30 | `N/A` | 76.66 | 57.88 | `N/A` | 고속 배치 변환 지원 | [GitHub](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fdatalab-to%2Fmarker) / [GLM-OCR T4](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1) |
| **랜드마크 (≤2024)** | **Docling v1** (2024.08) | DocLayNet + TableFormer (MIT) | `N/A (원문 미공개)` | `N/A` | `N/A` | `N/A` | `N/A` | x86 CPU 3.1 s/p, L4 GPU 중앙값 **114 ms/p** | [arXiv:2408.09869](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2408.09869v4) |
| **랜드마크 (≤2024)** | **MinerU 1.x** (2024.09) | PDF-Extract-Kit (UniMERNet) | `N/A (v2.5로 대체)` | `N/A` | `N/A` | `N/A` | `N/A` | 학술 문서 모듈형 파이프라인 표준 | [arXiv:2409.18839](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2409.18839) |
| **랜드마크 (≤2024)** | **Pix2Text (P2T)** (2024 / v1.5 25.07) | MFD/MFR 1.5 + VlmTableOCR | `N/A (원문 미공개)` | `N/A` | `N/A` | `N/A` | `N/A` | 경량 Python 로컬 수식·표 추출 특화 | [GitHub](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fbreezedeus%2Fpix2text) |
| **최신 (2025.06~)** | **MonkeyOCR-pro-3B** (2025.06; v1.5/v2) | 3.7B (SRR 3단계→2단계) | 88.85 | 0.075 | 87.25 | 86.78 | 0.128 | v1.5(25.11)·v2(26.07) 고도화 (속도 `N/A`) | [arXiv:2506.05218](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2506.05218v1) / [v1.5](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2511.10390v2) |
| **최신 (2025.06~)** | **PP-StructureV3** (2025.07) | 계층형 모듈 파이프라인 | 86.73 | 0.073 | 85.79 | 81.68 | 0.073 | 정밀 셀·텍스트 바운딩 박스 출력 강점 | [arXiv:2507.05595](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2507.05595v1) |
| **최신 (2025.06~)** | **dots.ocr** (2025.07) | 3B 단일 VLM | 88.41 | 0.048 | 83.22 | 86.78 | 0.053 | 단일 동시성 0.10 img/s ([GLM-OCR T6](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1)) | [GitHub](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fstudio-dots-ai%2Fdots.ocr) |
| **최신 (2025.06~)** | **MinerU 2.5 / Pro** (2025.09 / 26.04) | 1.2B (2단계 Decoupled VLM) | 90.67 *(Pro v1.6 개선)* | 0.047 | 88.46 | 88.22 | 0.044 | PDF 0.48 p/s; Pro Std 0.531 / Adv 0.336 p/s ([Flowtivity](https://www.google.com/search?q=https%3A%2F%2Fflowtivity.ai%2Fblog%2Fminicpm-ocr-1-0-jev-local-document-parser%2F)) | [arXiv:2509.22186](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2509.22186) / [Pro](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.04771v2) |
| **최신 (2025.06~)** | **olmOCR / olmOCR 2** (2025.02 / 25.10) | 7B VLM (v2: RLVR 유닛테스트) | 81.79 *(v1 기준)* | 0.096 | 86.04 | 68.92 | 0.121 | **$176~$190 / 100만 페이지** (자체 GPU 배치) | [v2 arXiv:2510.19817](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2510.19817) / [GitHub](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fallenai%2Folmocr) |
| **최신 (2025.06~)** | **DeepSeek-OCR / OCR 2** (2025.10 / 26.01) | 3B (v2: Visual Causal Flow) | 87.01 *(v1)* / **91.09** *(v2)* | 0.073 *(v1)* | 83.37 *(v1)* | 84.97 *(v1)* | 0.086 *(v1)* | 페이지당 256~1,120 시각 토큰, 0.32 img/s | [v1](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2510.18234v1) / [v2 arXiv:2601.20552](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2601.20552v1) |
| **최신 (2025.06~)** | **GLM-OCR** (2026.03) | 0.9B (CogViT 0.4B + GLM 0.5B + MTP) | **94.62** | 0.040 | 93.90 | **93.96** *(TEDS-S 96.39)* | 0.044 | MTP 평균 5.2 tok/step, **PDF 1.86 p/s**, 0.2 RMB/1M tok | [arXiv:2603.10910](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1) |
| **최신 (2025.06~)** | **PaddleOCR-VL 1.5 / 1.6** (2026.01 / 26.06) | 0.9B (NaViT + ERNIE-4.5-0.3B) | **94.50** *(1.5)* / **96.33** *(v1.6)* | **0.035** *(1.5)* | **94.21** *(1.5)* / **97.49** *(1.6)* | 92.76 *(1.5)* / **94.76** *(1.6)* | **0.042** *(1.5)* | 1.5 기준 PDF **1.22 p/s**; **OmniDocBench v1.6 SOTA** | [1.5](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2601.21957v2) / [1.6 arXiv:2606.03264](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.03264v1) |
| **최신 (2025.06~)** | **Unlimited OCR** (2026.06) | MoE (활성 0.5B) + R-SWA(폭 128) | 93.0 *(v1.5)* / 93.92 *(v1.6)* | `N/A` | `N/A` | `N/A` | `N/A` | 고정 KV 캐시 장문 원샷 OCR, **5,580 TPS** | [arXiv:2606.23050](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.23050v1) |
| **최신 (2025.06~)** | **Granite Docling V2** (2026.11) | 500M / 2B (Apache 2.0, DocLang) | DocLang 10종: 2B **95.8**, 500M **94.0** (1-NED) | `N/A` | `N/A` | `N/A` | `N/A` | **500M: 18.5 pages/s** (dots.mocr 대비 5.7×) | [arXiv:2611.37727](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2611.37727) / [LF AI 공지](https://www.google.com/search?q=https%3A%2F%2Fdocling.ai%2Fblog%2F20260930_00_docling-graduates-lf-ai-data%2F) |

#### White vs. Grey 관점 대비
* **White(학술 벤치마크) 관점:** 단일 페이지 OmniDocBench v1.5/v1.6에서는 [PaddleOCR-VL-1.6](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.03264v1)(96.33%)과 [GLM-OCR](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1)(94.62%)이 0.9B 파라미터로 수식 CDM 94~97% 및 표 TEDS 94%대를 달성해, 7B급 모델([olmOCR 2](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2510.19817))보다 정확도가 높습니다.
* **Grey(실무 파이프라인·엔지니어링) 관점:** [Flowtivity 로컬 벤치마크](https://www.google.com/search?q=https%3A%2F%2Fflowtivity.ai%2Fblog%2Fminicpm-ocr-1-0-jev-local-document-parser%2F)와 [Docling LF AI 졸업 보고서](https://www.google.com/search?q=https%3A%2F%2Fdocling.ai%2Fblog%2F20260930_00_docling-graduates-lf-ai-data%2F)가 보여주듯, 실무 대규모 데이터 구축에서는 단일 페이지 정확도 외에 **JSON 바운딩 박스 좌표 보존 여부, GPU VRAM 점유율, 배치 처리량(p/s), Apache 2.0/MIT 라이선스 호환성**이 결정적입니다. 특히 순수 End-to-End 마크다운 생성형 모델(DeepSeek-OCR, olmOCR)은 도식 크롭 좌표(`bbox_px`)를 누락하는 경우가 많아, 자연과학 멀티모달 문항 추출에는 **레이아웃 탐지 + 특화 VLM 분리형 파이프라인**(예: PP-DocLayout-V3 + PaddleOCR-VL-1.6/GLM-OCR 또는 MinerU 2.5 Pro)이 Track B1·B2 연계에 필수적입니다([OCRVerse](https://arxiv.org/html/2601.21639v1)).

### 4.3 문항 단위 세그멘테이션 및 텍스트-이미지-보기 매핑(Binding) 알고리즘
자연과학 시험지·교재는 하나의 페이지에 2~4개 문항과 여러 도식·보기(`①~⑤` 또는 `A~E`)가 혼재하며, 한 문항이 여러 개의 하위 패널 `(a), (b), (c)`을 참조하는 경우가 흔합니다.
* **기존 랜드마크 (≤2024):** [LayoutLMv3 (ACM MM 2022)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2204.08387)가 텍스트-이미지-위치 통합 사전학습(MLM+MIM+WPA)의 기반을 제공했고, [Biaffine VRD RE (2021)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2110.09915v1)는 LayoutLM 인코더 위에 2D 상대 좌표 기반 GCN(Graph Convolutional Network)과 Biaffine 파서를 올려 엔티티 간 링크를 예측했습니다(FUNSD F1 65.96%).
* **최신 문헌 (`2025.06~현재`) 및 정확도 $\ge 95\%$ 달성 전략:**
  1. **복합 과학 그림 원자 패널 분해:** [MatMMExtract / MatSciFig (2026.06)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.29667v1)처럼 복합 그림 내부의 `(a), (b), (c)` 서브패널을 객체 탐지로 분해하고, 본문 내 정규식·LLM 참조 표현("그림 (b)에서")과 결합해 `<원자 패널 이미지, 서브캡션, 참조 문맥>` 삼중항을 구성합니다.
  2. **온톨로지·그래프 전역 할당 Binding:** [Evidence Units (2026.04)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.00500v1)는 DoCO(Document Components Ontology)를 확장해 이질적 파서 출력을 정규화하고, 공간 근접성·어휘 참조·시각 임베딩 유사도 행렬에 대한 전역 할당(Global Assignment)과 그래프 결정 계층을 결합해 검색 Recall@1을 0.15에서 **0.51(3.4×)**로 높였습니다.
  3. **시각 요소 1급 파싱 및 이중 검증($\ge 95\%$ 달성 규칙):** [Multimodal OCR (mocr, 2026.03)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.13032v2) 방식으로 차트·도식을 1급 객체로 취급하되, `binding_confidence < 0.90`이거나 문항 내 도식 참조 개수와 매핑된 `visual_assets` 개수가 불일치하는 경계 사례(전체 약 8~12%)만 고성능 VLM 또는 인간 검수 큐로 라우팅하는 **신뢰도 기반 에스컬레이션(Confidence-gated Escalation)**을 적용해 최종 Binding F1 $\ge 95\%$를 보장합니다.

### 4.4 페이지 걸침 및 2단·다단 레이아웃 복원 전략
* **다단 읽기 순서 복원 (XY-Cut → XY-Cut++):** 고전 투영 히스토그램 기반 XY-Cut은 단을 가로지르는 제목이나 와이드 도식이 존재하면 재귀 분할이 실패합니다. 이를 보완한 [LayoutReader (EMNLP 2021)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2108.11591)와 쌍별 순서 관계 모델 [ROOR (EMNLP 2024)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2409.19672v1)(FUNSD 92.14, CORD 97.29)을 거쳐, 최신 알고리즘인 [XY-Cut++ (2025.04 / v3 2026.01)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2504.10258)([OpenDataLoader 구현](https://www.google.com/search?q=https%3A%2F%2Fopendataloader.org%2Fdocs%2Freading-order))는 ① 크로스 레이아웃 요소(전체 폭 제목·캡션) 사전 마스킹 분리($\beta=2.0$), ② 문서 밀도 적응형(임계값 0.9 기준 고밀도 가로 우선 / 저밀도 세로 우선) 재귀 분할, ③ 분리 요소의 Y좌표 기반 재삽입 4단계로 동작해 DocBench-100에서 **98.8 BLEU**(기존 대비 최대 +24%p)를 달성했습니다. 복잡한 비정형 다단 배치는 [Reading Order Inference for Complex Document Layouts (2026.07)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2607.01018v1)의 그래프 추론으로 보강합니다.
* **페이지 걸침(Cross-Page) 병합:** [MPDocBench-Parse (2026.05)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.22100v1)가 433개 다중 페이지 문서(3,246페이지)에서 규명했듯, 단일 페이지 파서는 페이지 경계에서 문항 지문·표·보기를 강제 절단합니다. 이를 복원하기 위해 **문서 단위 상태 머신(Document-level State Machine)**을 도입하여 ① 직전 페이지 마지막 블록이 문항 번호 패턴(`Q\d+`, `\d+\.`) 없이 미완결 구문 또는 미종결 보기(`③`까지 존재)로 끝나는 경우, ② 다음 페이지 첫 블록이 헤더·페이지 번호를 제외하고 소문자·이어지는 보기(`④, ⑤`) 또는 동일 열 개수(`col_count`)의 헤더 없는 표로 시작하는 경우 자동으로 `page_span: [p, p+1]`으로 병합합니다.

---

## 5. 데이터 필터링·오염 검증 및 Track B1·B2 연계 표준 메타데이터 스키마

### 5.1 시각 의존성 정량화 및 고순도($\ge 95\%$) 문항 선별
기존 멀티모달 벤치마크의 상당수는 이미지를 제거해도 LLM의 사전 지식으로 풀립니다. 실제로 [MMGist (2026.06)](https://arxiv.org/html/2606.22437v2)가 18개 기존 벤치마크 23,250개 문항을 정밀 감사한 결과, 시각 의존성·포화도·이상치 3단계 필터링 후 잔존율은 평균 **31.2%(7,262문항)**에 불과했으며, MMMU는 **15.7%**만 통과했습니다.

| 시기 구분 | 필터링 기법 / 파이프라인 | 핵심 메커니즘 | 정량 Ablation / 순도 개선 근거 | 원문 전용 URL |
| :--- | :--- | :--- | :--- | :--- |
| **랜드마크 (≤2024)** | **MMStar MG/ML 필터링** (2024.03) | 이미지 제거 상태($S_{wv}$)와 텍스트 LLM($S_t$) 점수 비교로 단축경로·누출 문항 제거 | 시각 비의존·누출 문항을 배제한 고순도 1,500문항 선별 (세부 과학 과목별 수치 `N/A (원문 미공개)`) | [arXiv:2403.20330](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2403.20330v1) |
| **랜드마크 (≤2024)** | **MMMU-Pro 비전-온리 변환** (2024.09) | 텍스트 전용 통과 문항 제거 + 보기 10지선다 확장 + 문항 전체 이미지 렌더링 | 텍스트 단축경로 차단 및 우연 정답률 25%→10% 축소 (세부 과목별 수치 `N/A (원문 미공개)`) | [MMMU-Pro 원문](https://www.google.com/search?q=https%3A%2F%2Fwww.scholar-inbox.com%2Fpaper%2FYue2025ACL_MMMU_Pro_A_More) |
| **과도기 (2025 초)** | **MicroVQA RefineBot** (2025.03) | 텍스트만으로 추론 가능한 언어 단축경로를 에이전트가 자동 감지·재작성 | 생물 현미경 VQA에서 텍스트 단축경로 체계적 제거 (정량 제거율 `N/A (원문 미공개)`) | [arXiv:2503.13399](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2503.13399) |
| **최신 (2025.06~)** | **B-Clean (Mirage Effect 제거)** (2026.06 인용) | 원본 이미지 입력과 이미지 부재 입력의 모델 출력을 비교해 환각·텍스트 풀이 문항 제거 | 이미지 없이도 시각 세부사항을 지어내는 "신기루 효과(Mirage Effect)" 문항 차단 (세부 수치 `N/A (원문 미공개)`) | [arXiv:2606.06890](https://arxiv.org/html/2606.06890v1) |
| **최신 (2025.06~)** | **MMGist 3단계 품질 관문** (2026.06) | ① 텍스트 절제(Text-Ablation) 필터링 → ② 교차 모델 포화도 필터링 → ③ 다중 모델 이상치 판정·전문가 검수 | 27개 LVLM 평가 시 문항 수 **69% 절감**(23,250→7,262)하면서 순위 보존 **Spearman $\rho=0.98$**, 변별력 **+78%** 향상 | [arXiv:2606.22437](https://arxiv.org/html/2606.22437v2) |
| **최신 (2025.06~)** | **SEE 이미지 필수성 검증** (2026.08) | 동료심사 논문·실제 실험 이미지 기반 출제 후 이미지 없이는 풀이 불가능함을 전문가·모델 이중 검증 | 화학·생물·재료 1,116문항 전원 이미지 필수성 확보 (세부 제거율 `N/A (원문 미공개)`) | [arXiv:2608.06931](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2608.06931v1) |

**순도 $\ge 95\%$ 달성 실무 게이트:** 모든 후보 문항에 대해 서로 다른 계열의 오픈 가중치 LLM 3종(이미지 미제공, 5회 샘플링)을 실행하여 `blind_llm_pass_rate > 0.20`(객관식 우연 정답률 이하 기준)인 문항을 즉시 폐기하거나, 도식 내 수치·조건을 지문에서 제거하는 재작성 단계를 거쳐 최종 시각 의존 순도 $\ge 95\%$를 유지합니다.

### 5.2 저작권·라이선스 및 데이터 오염(Contamination) 검증 파이프라인
1. **라이선스 화이트리스트 강제:** 오픈액세스 학술지(CC BY 4.0: [SciVQR](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2605.10187), CC-BY-NC 4.0: [MatSciFig](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.29667v1)), 공공 교육기관 시험지 등 재배포·학습 허용 라이선스만 `source.license`에 기록하고, 출판사 저작권 제한 자료는 학습셋에서 원천 배제합니다.
2. **다층 데이터 오염(Contamination) 검증:** 정적 벤치마크의 사전학습 누출이 모델 순위를 왜곡함이 반복적으로 입증되었으므로([MMBench-Live, 2026.07](https://arxiv.org/html/2607.01813v1), [Benchmark Contamination Taxonomy, 2026.08](https://arxiv.org/html/2608.29463v1)), 다음 3단계 오염 감사를 수행합니다.
   * **표면·근사 중복 차단:** 13-gram 문자열 일치율(`ngram_overlap_score`) 및 MinHash-LSH 자카드 유사도(`minhash_jaccard ≥ 0.8`)로 기존 공개 벤치마크(MMMU, ScienceQA, OlympiadBench 등)와 중복되는 문항을 격리합니다.
   * **시각 해시 중복 차단:** 도식 이미지에 대한 지각 해시(pHash) 및 CLIP 임베딩 코사인 유사도($\ge 0.95$)로 동일 그림의 재사용을 탐지합니다.
   * **모델 기반 오염 탐지 및 동적 갱신:** [CoDeC (2025.10 / v2 2026.05)](https://arxiv.org/html/2510.27055v1)와 같은 인컨텍스트 기반 오염 탐지 기법을 평가셋에 적용하고, [MMBench-Live](https://arxiv.org/html/2607.01813v1) 원칙에 따라 신규 출제·출판 연도(`2025~2026`) 문항 비중을 주기적으로 갱신합니다.

### 5.3 Track B1·B2 연계 표준 메타데이터 스키마 (Contract-First 동결)
본 스키마(`schema_version: "1.0.0"`)는 Track A의 최종 출력 계약(Contract)이며, **Track B1(학습 단계 픽셀 전처리·동적 해상도·시퀀스 패킹·하이브리드 라우팅)**과 **Track B2(추론 단계 Training-free 프루닝 예외 처리·동적 Zoom-in·OCR 결합)**가 참조하는 모든 필드를 정확히 고정합니다.

| 최상위 / 하위 필드명 (영문) | 타입 | Track A 생성 책임 | Track B1 (학습) 소비 목적 | Track B2 (추론·에이전트) 소비 목적 |
| :--- | :--- | :--- | :--- | :--- |
| `schema_version` / `item_id` | `string` | 스키마 버전 및 문항 고유 ID 부여 | 데이터셋 버전 추적·패킹 인덱스 | 추론 로그·에이전트 궤적 추적 |
| `source.page_span` / `column_layout` | `int[]` / `string` | 페이지 걸침 병합 및 다단 구조 기록 | 문맥 길이 예측·2D 패킹 버킷팅 | 장문 컨텍스트 라우팅 참고 |
| `source.license` / `contamination_audit` | `string` / `object` | 라이선스 및 오염 검사 결과 기록 | 학습/평가 분할 격리 | 평가 무결성 보증 |
| `domain.subject` / `sub_discipline` | `string` | 4대 자연과학 과목·세부 분야 분류 | 도메인별 하이브리드 라우팅·커리큘럼 | 도메인별 프루닝 임계치 조정 |
| `visual_assets[].diagram_type` | `enum` | 도식 10종 유형 자동 분류 | SVG/SMILES 치환 vs. 원본 유지 분기 | 프루닝 금지 대상(수식·회로) 식별 |
| `visual_assets[].bbox_px` / `bbox_norm` | `int[4]` / `int[4]` | 원본 픽셀 및 0~1000 정규화 좌표 | 여백 크롭 및 타일 정합성 검증 | **동적 Zoom-in/Crop 초기 앵커 좌표** |
| `visual_assets[].dpi` / `resolution_px` | `int` / `int[2]` | 래스터화 DPI 및 픽셀 해상도 기록 | **DPI 하한선 검증 및 동적 해상도 타일 계산** | 저해상도 전역 스캔 vs. 고해상도 확대 분기 |
| `visual_assets[].color_mode` | `enum` | RGB / 그레이스케일 / 색상 필수 판별 | **그레이스케일 경량화 안전 여부 결정** | 대비 강화 등 전처리 도구 선택 |
| `visual_assets[].whitespace_ratio` | `float` | 도식 외곽 여백 비율 측정 | **여백 자동 크롭 트리거 (패딩 저하 방지)** | 크롭 영역 효율 계산 |
| `visual_assets[].sub_panels[]` | `object[]` | 복합 그림 원자 패널 분해·서브캡션 | 멀티이미지 개별 입력 vs. 콜라주 결정 | **특정 패널 `(a),(b)` 정밀 Zoom-in 타깃** |
| `visual_assets[].ocr_payload` | `object` | 파서 출력 텍스트·LaTeX·HTML·`text_bboxes` | OCR 프롬프트 중복 주입 Ablation 입력 | **VTool-R1류 추론 시 동적 OCR·하이라이트** |
| `visual_assets[].structured_representation` | `object` | SMILES/TikZ/SVG/CSV 변환 결과·충실도 | **하이브리드 재표현(치환·병행) 학습 입력** | 코드 검증 루프의 초기 구조화 상태 |
| `visual_assets[].binding_metadata` | `object` | 지문/보기 연결 대상·신뢰도·읽기 순서 | 이미지-텍스트 인터리빙 삽입 위치 결정 | 멀티스텝 참조 근거 추적 |
| `quality_metrics` | `object` | 시각 의존성·Blind 통과율·CDM/TEDS 추정 | 고순도 샘플 가중치·난이도 커리큘럼 | 평가 신뢰도 필터링 |
| `routing_hints` | `object` | 하류 최적화 기본 정책 힌트 | `b1_training_policy` 자동 라우팅 | `b2_inference_policy` 서빙 라우팅 |

#### 동결 JSON 스키마 예시 (`schema_version: "1.0.0"`)

```json
{
  "schema_version": "1.0.0",
  "item_id": "chem_2026_00142",
  "source": {
    "document_id": "oa_chem_exam_2026_vol3",
    "license": "CC-BY-4.0",
    "copyright_status": "verified_open",
    "contamination_audit": {
      "checked_against": ["MMMU", "ScienceQA", "OlympiadBench", "EMMA"],
      "ngram_overlap_score": 0.02,
      "minhash_jaccard": 0.04,
      "is_clean": true
    },
    "page_span": [14, 15],
    "column_layout": "two_column"
  },
  "domain": {
    "subject": "chemistry",
    "sub_discipline": "organic_reaction_mechanism",
    "difficulty_level": "undergraduate"
  },
  "question_content": {
    "stem_text": "그림 (a)의 출발 물질이 조건 [1]을 거쳐 생성하는 주생성물 (b)의 구조로 옳은 것은?",
    "stem_latex_formulas": ["\\mathrm{H_2SO_4,\\; \\Delta}"],
    "options": [
      {"label": "A", "text": "", "linked_asset_ids": ["fig_opt_a"]},
      {"label": "B", "text": "", "linked_asset_ids": ["fig_opt_b"]}
    ],
    "answer_key": "B",
    "solution_steps": ["카보양이온 자리옮김 후 Zaitsev 생성물이 우세하게 형성된다."]
  },
  "visual_assets": [
    {
      "asset_id": "fig_main_1",
      "image_path": "assets/chem_2026_00142_fig1.png",
      "diagram_type": "chemistry_molecule",
      "bbox_px": [120, 410, 1180, 920],
      "bbox_norm": [48, 117, 476, 262],
      "dpi": 300,
      "resolution_px": [1060, 510],
      "color_mode": "grayscale",
      "whitespace_ratio": 0.24,
      "sub_panels": [
        {"panel_id": "p_a", "label": "(a)", "bbox_norm": [48, 117, 250, 262], "sub_caption": "출발 물질"},
        {"panel_id": "p_b", "label": "(b)", "bbox_norm": [260, 117, 476, 262], "sub_caption": "반응 경로"}
      ],
      "ocr_payload": {
        "parser_engine": "PaddleOCR-VL-1.6",
        "raw_ocr_text": "(a) -> [1] H2SO4, heat -> (b)",
        "formula_latex": "\\xrightarrow{\\mathrm{H_2SO_4,\\; \\Delta}}",
        "table_html": null,
        "text_bboxes": [
          {"text": "H2SO4", "bbox_norm": [290, 155, 345, 178], "role": "reagent_label"}
        ]
      },
      "structured_representation": {
        "format": "SMILES",
        "payload": "CC(C)(O)CC",
        "fidelity_score": 0.96
      },
      "binding_metadata": {
        "linked_target": "stem",
        "binding_confidence": 0.98,
        "reading_order_index": 2
      }
    }
  ],
  "quality_metrics": {
    "visual_dependency_score": 0.97,
    "blind_llm_pass_rate": 0.0,
    "parsing_confidence": 0.97,
    "formula_cdm_est": 0.96,
    "table_teds_est": null
  },
  "routing_hints": {
    "b1_training_policy": "hybrid_dual_input",
    "b2_inference_policy": "preserve_unpruned_ocr"
  }
}
```

---

## 6. 자연과학 데이터 구축 실패 사례 및 안티패턴

1. **범용 대형 VLM의 원천 PDF 일괄 파싱 의존(비용 폭증 및 열화 취약):** 스캔 왜곡·조명 열화가 있는 시험지를 대형 범용 VLM에 그대로 투입하면 토큰 비용이 폭증할 뿐 아니라 [Real5-OmniDocBench](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.04205v1)에서 확인되듯 0.9B 문서 특화 모델([PaddleOCR-VL-1.5](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2601.21957v2), 92.05%)보다 오히려 낮은 정확도(88.9~89.2%)를 보입니다. **대응:** 열화 전처리 + 0.9B~1.2B 특화 파서를 1차 주력으로 쓰고, 신뢰도 하위 구간만 에스컬레이션합니다.
2. **좌표 누락 End-to-End 마크다운 파싱 단독 사용:** 순수 텍스트 마크다운만 출력하는 파서를 사용하면 도식 크롭 좌표(`bbox_px`, `bbox_norm`)와 서브패널 매핑이 소실되어 Track B1 여백 크롭 및 Track B2 동적 Zoom-in이 불가능해집니다. **대응:** 레이아웃 탐지기([PP-DocLayout-V3](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1))와 분리형 VLM 파서([MinerU 2.5 Pro](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.04771v2), [PP-StructureV3](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2507.05595v1))를 결합해 5.3절 스키마 좌표를 반드시 보존합니다.
3. **복합 과학 그림의 단일 이미지 통째 크롭:** `(a)~(d)` 4개 패널이 묶인 물리·생물·재료 그림을 분해하지 않으면 VLM이 패널 간 참조를 혼동하고 미세 축 눈금이 해상도 한계로 뭉개집니다. **대응:** [MatSciFig](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.29667v1) 방식으로 원자 패널을 분해해 `sub_panels[]`에 별도 등록합니다.
4. **Blind-LLM 검증 생략으로 인한 단축경로 오염:** [MMGist](https://arxiv.org/html/2606.22437v2) 사례처럼 기존 공개 과학 문항을 무필터링으로 재사용하면 70% 내외의 저순도·포화 문항이 유입됩니다. **대응:** 3종 텍스트 전용 LLM 절제 검사와 오염 감사를 필수 관문으로 강제합니다.
5. **화학 구조·수식의 저해상도(<150 DPI) 래스터화:** 저해상도 변환은 쐐기 결합(입체화학), 이온 전하(`2+`), 분수 지수를 비가역적으로 손상시킵니다. **대응:** 원천 PDF 렌더링은 최소 **300 DPI**([DECIMER-Image-Segmentation](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2FKohulan%2FDECIMER-Image-Segmentation))로 고정하고, 경량화는 Track B1 단계에서 도식 유형별로 제어합니다.

---

## 7. 예산·인프라 규모별 구축 Tiered Playbook

| 인프라 규모 | 권장 하드웨어 | 핵심 파싱·복원·필터링 스택 | 예상 처리량 / 비용 근거 | 목표 품질 달성 전략 |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1: 소규모 로컬** (개인 연구자·파일럿, <5만 페이지) | 단일 소비자 GPU (RTX 4090 / 5090 24~32GB) 또는 CPU 워크스테이션 | [Docling](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2408.09869v4) / [Granite Docling V2 (500M)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2611.37727) + [PaddleOCR-VL-1.6 (0.9B)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.03264v1) 또는 [GLM-OCR (0.9B)](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1) + [XY-Cut++](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2504.10258) | GLM-OCR **1.86 p/s**, PaddleOCR-VL-1.5 **1.22 p/s**, Granite Docling V2 500M **18.5 p/s** (단일 GPU 기준 일 10만+ 페이지 처리 가능) | 0.9B 모델 양자화 없이 단일 GPU 상주; `binding_confidence < 0.90` 경계 문항만 수동 검수 |
| **Tier 2: 중규모 연구실** (도메인 특화 데이터셋, 5만~100만 페이지) | 4~8× A100/H100/L40S 노드 | [DocRevive](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.10077v2) 전처리 + [MinerU 2.5 Pro](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.04771v2) / [PaddleOCR-VL-1.6](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.03264v1) 병렬 앙상블 + [MatMMExtract](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.29667v1) 패널 분해 + [MMGist](https://arxiv.org/html/2606.22437v2) 3단계 필터 | [olmOCR 2](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fabs%2F2510.19817) 자체 GPU 배치 기준 **$176~$190 / 100만 페이지**; 0.9B~1.2B 파서는 이보다 더 낮은 단가 달성 가능 | 이중 파서 교차 일치 검증(CDM/TEDS 불일치 시 재파싱)으로 파싱·매핑 $\ge 95\%$ 자동 보증 |
| **Tier 3: 대규모 클러스터** (다학제 코퍼스, >100만 페이지) | 멀티노드 H100/H200 클러스터 (Ray / vLLM 분산 배치) | [Unlimited OCR](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2606.23050v1)(5,580 TPS) / [GLM-OCR](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2603.10910v1) 분산 워커 + [Evidence Units](https://www.google.com/search?q=https%3A%2F%2Farxiv.org%2Fhtml%2F2604.00500v1) 그래프 Binding + [CoDeC](https://arxiv.org/html/2510.27055v1) 오염 감사 + 지속 갱신 파이프라인([MMBench-Live](https://arxiv.org/html/2607.01813v1)) | GLM-OCR MaaS 환산 0.2 RMB/1M 토큰 수준; 고정 KV 캐시 분산 배치로 수백만 페이지 주 단위 완료 | 5.3절 JSON 스키마를 Parquet/WebDataset으로 샤딩하여 Track B1 2D 패킹·Track B2 서빙 인덱스로 직접 공급 |
