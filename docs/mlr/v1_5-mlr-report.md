# V1.5 후속 Multivocal Literature Review (MLR): 도판 표현·보존 전략 및 오픈웨이트 모델 `A` 입출력·학습·생성 구조 비교

> **문서 성격**: V1 독립 MLR([v1-mlr-report.md](file:///c:/Data/docs/mlr/v1-mlr-report.md)) 결과를 바탕으로 탐색 범위를 확장한 **후속(V1.5) Multivocal Literature Review(MLR)** 순수 근거 보고서  
> **기준 문서**: [Readme.md](file:///c:/Data/Readme.md) · [docs/spec.md](file:///c:/Data/docs/spec.md) · [v1-mlr-report.md](file:///c:/Data/docs/mlr/v1-mlr-report.md)  
> **검증 표본**: [fewshot/main/](file:///c:/Data/fewshot/main) 16종 기출 도판(`01`~`16`) 직접 시각 검수 연계  
> **범위 원칙**: 본 보고서는 실제 문헌·벤치마크·실무 표준 근거에 기반한 객관적 비교·정리에 집중하며, V2 아키텍처를 조기에 확정하거나 기존 기준 문서·코드를 수정하지 않는다.

---

## Executive Summary (핵심 요약)

1. **RQ1 — 도판 표현·보존 전략 (Image / SVG / 선언형 코드 / 텍스트)**
   - **실무 표준(1EdTech QTI 3.0, JATS ANSI/NISO Z39.96, W3C EPUB Accessibility 1.1, W3C SVG-AAM 1.0)과 최신 학술 문헌(ColPali, VisRAG, Docling, MinerU, SVGenius, VCode, Vector-Bench, SciDiagBench, Diagram-MMU)은 모두 단일 표현 통일이 아닌 "다계층·차등 보존(Layered & Type-Differentiated Preservation)"을 지지한다.**
   - **전처리·저장·재사용 단계별 역할 분리**:
     - **전처리(Ingest)**: `PDF-Only Ground Truth` 원칙과 `Docling`/`MinerU`식 하이브리드 파싱을 결합해 **원본 고해상도 크롭 이미지**를 불변의 근거(Provenance Anchor)로 항상 확보한다(`ColPali`/`VisRAG`가 증명한 OCR·파싱 오류 전파 차단).
     - **저장(Canonical Storage)**: `JATS`/`QTI 3.0`의 단일 소스 원칙에 따라 도판 유형별로 **① 표·텍스트는 구조화 마크업(`HTML/Markdown Table` + `MathML`), ② 정량 그래프·기상도는 선언형 코드/명세(`Matplotlib`/`Vega-Lite`/`MetPy` JSON + 정량 어설션), ③ 2D 도식·모형은 구조화 SVG/TikZ + 레이아웃 명세, ④ 3D·연속 등치선·실사/일러스트는 원본 크롭(또는 외부 에셋) + L1–L3 의미 요약**으로 차등 보존한다.
     - **재사용·변형(Reuse & Mutation)**: 수치·조건 변형이 필요한 문항(`Tier 1–2`, 12/16종)은 **선언형 코드/매개변수 명세**가 편집성·검증성 면에서 압도적 우위(`SciDiagBench`, `FigureCode`)를 가지며, SVG 직접 수정은 최신 모델도 엄격한 사양 준수율이 낮다(`Vector-Bench`, `SVGenius`). 반면 `Tier 3–4`(4/16종: `04`, `07`, `15`, `16`)는 원본 크롭 또는 사전 제작 에셋 슬롯 참조가 필수적이다.
   - **단일 통일 vs 혼합·차등 보존**: 전체를 단일 표현으로 통일하면 어느 수단을 택하든(전체 이미지=변형 불가, 전체 SVG=실사/3D 붕괴·편집 취약, 전체 코드=Tier 3–4 손실·추출 천장, 전체 텍스트=공간/위상 손실) 구조적 사각지대가 발생한다. 혼합·차등 보존은 스키마·라우팅 복잡도가 증가하는 대신 `fewshot/main/` 16종 전체를 무손실에 가깝게 수용할 수 있다.

2. **RQ2 — 오픈웨이트 모델 `A`의 입출력 모달리티 및 학습·생성 구조**
   - **보유 자원 제약(~1,124문항, 추가 현금 지출 없음, Colab 200 CCU×2 + GCP \$300×2 + 로컬 CPU + 프론티어 모델 보조)** 하에서 6개 구조 후보(대칭 2종, 비대칭 3종, 파이프라인 조직 2종)를 비교한 결과, **성립 조건과 학습 안정성에서 뚜렷한 분기**가 확인된다.
   - **통합 멀티모달 대칭 구조(`Image+Text → Image+Text`, 예: `Janus-Pro`, `BAGEL`, `Show-o2`, `Chameleon`)**는 사전학습·미세조정에 대규모 인터리브드 데이터와 고사양 GPU 클러스터가 필요하며, 픽셀 단위 과학 도판 생성 시 텍스트·눈금·물리 제약의 편집성과 결정론적 검증이 불가능해 본 자원 제약 하에서 **성립 조건을 충족하기 어렵다**.
   - **멀티모달 입력 비대칭 구조(`Image+Text → Text+Code/Spec`, VLM LoRA)**는 ~1,000건 소규모 데이터로 표준 LoRA를 적용할 때 **시각 정렬 붕괴 및 시각 지식 망각(Visual Knowledge Forgetting)**이 보고되어 있으며(`Comp-LoRA`, `MDGD`, `VLM2VLA`), 소형 VLM의 저수준 기하 맹점(`BlindTest`, `VisOnlyQA`)과 인식-생성 비대칭(`Diagram-MMU`)이 겹쳐 학습 안정성이 낮다.
   - **현 자원 제약에서 성립 가능성이 가장 높은 핵심 대안은 2가지 축의 조합**이다:
     - **순수 텍스트 대칭(`S1`: `Text/Spec → New Item + Spec`)** 또는 **2단계 지각 분리 비대칭(`A2`: `Image → [프론티어 추출] → Spec → [텍스트 A] → New/Variant Item + Spec → [렌더러+검증기]`)**: ~1,124문항 소규모 SFT/LoRA에서 텍스트 LLM은 시각 정렬 붕괴 없이 안정적으로 수렴하며(`VLM2VLA`), `PromptCoT 2.0`식 프론티어 합성·검증기 필터링으로 학습 데이터를 증강할 수 있다.
     - **파이프라인 조직**: Tier 1–2(코드/명세 생성 가능)와 Tier 3–4(에셋 슬롯 참조 `A3` 또는 생성 범위 제외)를 구분하는 **유형별 차등 라우팅(`R`)**이 전체 단일 파이프라인(`U`)보다 과학적 정확도와 실패 격리 측면에서 유리하다. 단, 라우팅 분류기 오분류와 스키마 유지 비용을 관리해야 한다.

---

## 1. 조사 배경 및 V1 대비 확장 범위

[1차 V1 MLR 보고서](file:///c:/Data/docs/mlr/v1-mlr-report.md)는 *"과학 도판을 순수 텍스트/코드만으로 정보 동등하게 묘사할 수 있는가"*와 *"오픈웨이트 `A`(명세 생성) + 프론티어(렌더링·검증) 분업의 타당성"*에 초점을 맞추었다. V1은 `fewshot/main/` 16종 도판을 정보 동등성 기준 4개 등급(Tier 1: 5종, Tier 2: 7종, Tier 3: 2종, Tier 4: 2종)으로 분류하고, 단발 차트 추출의 한계(`DePlot`, `CharXiv`)와 VLM의 기하 지각 맹점(`BlindTest`, `VisOnlyQA`)을 규명하였다.

본 **V1.5 후속 MLR**은 V1의 결론을 토대로 Garousi et al.(2019; [DOI:10.1016/j.infsof.2018.09.006](https://doi.org/10.1016/j.infsof.2018.09.006))의 MLR 방법론을 유지하되, 다음 두 가지 열린 설계 축으로 조사 범위를 확장한다.

| 확장 축 | V1 MLR 범위 | V1.5 후속 MLR 확장 범위 |
|---|---|---|
| **RQ1 (도판 표현·보존)** | 순수 텍스트·선언형 코드의 정보 동등성 평가 | **원본 이미지(크롭), 벡터(SVG), 선언형 코드, 텍스트** 4대 표현의 **전처리·저장·재사용 단계별 선택 기준** 및 **단일 통일 vs 혼합·차등 보존** 비교 |
| **RQ2 (모델 `A` 구조)** | 텍스트-온리 vs VLM 입력의 2분법적 비교 | **입출력 대칭(`S1`, `S2`) · 비대칭(`A1`, `A2`, `A3`) · 단일 파이프라인(`U`) vs 유형별 차등(`R`)** 등 전체 후보군의 성립 조건, ~1,124문항 학습 안정성, 검증 체계 비교 |

---

## 2. RQ1: 도판 표현·보존 전략 (Image / SVG / 선언형 코드 / 텍스트)

### 2.1 학술 문헌 및 실무 표준의 4대 표현 수단 비교

출판·평가 실무 표준(Grey Literature)과 멀티모달 문서 파싱·시각화 생성 학술 문헌(Academic Literature)은 4가지 표현 수단이 서로 대체 관계가 아니라 **서로 다른 속성(충실도, 편집성, 검증성, 접근성)을 최적화**함을 일관되게 보여준다.

#### ① 원본 이미지 크롭 (Raster / Bitmap Crop)
- **학술 근거**: `ColPali`([arXiv:2407.01449](https://arxiv.org/abs/2407.01449))와 `VisRAG`([arXiv:2410.10594](https://arxiv.org/abs/2410.10594))는 문서 내 차트·표·복합 레이아웃을 OCR/텍스트로만 변환할 때 발생하는 **연쇄 오류 전파(cascading error propagation)**를 지적하며, 페이지·도판 이미지를 원형 보존할 때 ChartQA·InfoVQA·ArxivQA 등 시각 의존 태스크에서 텍스트 전용 파이프라인 대비 25–39% 높은 종단 성능을 보임을 입증했다.
- **실무·파싱 표준**: `Docling`([arXiv:2408.09869](https://arxiv.org/abs/2408.09869), [arXiv:2501.17887](https://arxiv.org/abs/2501.17887))과 `MinerU`([arXiv:2409.18839](https://arxiv.org/abs/2409.18839), [arXiv:2509.22186](https://arxiv.org/abs/2509.22186))는 PDF에서 텍스트·수식을 구조화 추출하는 동시에, 모든 도판 영역을 정밀 바운딩 박스로 크롭하여 JSON/Markdown 문서 트리에 연결하는 하이브리드 구조를 표준으로 채택한다.
- **강점과 한계**: `PDF-Only Ground Truth` 기준 **100% 시각 무손실**이며 실사(`15`), 3D 장치(`07`), 연속 등치선 지도(`04`), 저해상도 스캔(`06`)의 원본 검증 근거로 대체 불가하다. 그러나 픽셀 격자이므로 **수치·라벨의 부분 수정(surgical editability)과 결정론적 물리·수치 검증이 불가능**하다(`SciDiagBench` [arXiv:2610.27841](https://arxiv.org/abs/2610.27841)).

#### ② 벡터 그래픽 (SVG — PDF 벡터 추출 또는 생성/저작 SVG)
- **실무 표준**: **JATS (ANSI/NISO Z39.96)**([niso.org/standards/z39-96-2024-jats](https://www.niso.org/standards/z39-96-2024-jats)), **1EdTech QTI 3.0**([imsglobal.org/spec/qti/v3p0/](https://www.imsglobal.org/spec/qti/v3p0/)), **W3C EPUB Accessibility 1.1**([w3.org/TR/epub-accessibility-11/](https://www.w3.org/TR/epub-accessibility-11/)), **W3C SVG-AAM 1.0**([w3.org/TR/svg-aam-1.0/](https://www.w3.org/TR/svg-aam-1.0/))은 모두 비실사 과학 다이어그램의 장기 보존·배포 포맷으로 **내부 `<text>` 노드와 `<title>`/`<desc>`/ARIA 속성이 유지된 SVG**를 래스터보다 우선 권고한다.
- **학술 근거 및 한계**:
  - `VCode`([arXiv:2511.02778](https://arxiv.org/abs/2511.02778))는 SVG를 기호적 시각 표상(symbolic visual representation)으로 활용하는 `CodeVQA` 프로토콜을 제시해, 구조화된 SVG가 시각 추론의 기호적 정합성을 유지할 수 있음을 보였다.
  - 그러나 **생성·편집 단계에서 원시(raw) SVG 코드의 한계**가 명확히 보고되었다. `StarVector`([arXiv:2312.11556](https://arxiv.org/abs/2312.11556))·`OmniSVG`([arXiv:2504.06263](https://arxiv.org/abs/2504.06263))는 고밀도 과학 도판과 실사 이미지에서 토큰 초과·텍스트 정렬 붕괴를 보였고, `SVGenius`([arXiv:2506.03139](https://arxiv.org/abs/2506.03139))와 `Vector-Bench`([arXiv:2607.19056](https://arxiv.org/abs/2607.19056))는 최신 LLM/VLM조차 **기존 SVG의 특정 요소만 주변 구조를 깨뜨리지 않고 정밀 수정(surgical edit)하는 과제에서 엄격한 완전 성공률이 크게 떨어진다**고 보고했다.
  - 또한 PDF에서 `PyMuPDF` 등으로 직접 추출한 벡터는 종종 글자가 `<path>`(윤곽선)로 깨져 있거나(outlined glyphs), 의미적 그룹(`<g>`) 없이 수천 개의 파편화된 경로로 구성되어 재사용·변형에 부적합하다(`PDFFigures 2.0`, [github.com/allenai/pdffigures2](https://github.com/allenai/pdffigures2)).

#### ③ 선언형 구조·실행 가능 코드 (Declarative Spec / Executable Code)
- **학술 근거**: `Vega-Lite`([DOI:10.1109/TVCG.2016.2599030](https://doi.org/10.1109/TVCG.2016.2599030)), `Penrose`([DOI:10.1145/3386569.3392375](https://doi.org/10.1145/3386569.3392375)), `Plot2Code`([arXiv:2405.07990](https://arxiv.org/abs/2405.07990)), `ChartMimic`([arXiv:2406.09961](https://arxiv.org/abs/2406.09961)), `DeTikZify`([arXiv:2405.15306](https://arxiv.org/abs/2405.15306)), `AutoFigure`([arXiv:2602.03828](https://arxiv.org/abs/2602.03828)), `Chart Specification`([arXiv:2602.10880](https://arxiv.org/abs/2602.10880)), `SciDiagBench`([arXiv:2610.27841](https://arxiv.org/abs/2610.27841))는 **데이터·물리 제약(Substance)과 렌더링 스타일(Style)을 분리한 선언형 명세 또는 실행 코드(`Matplotlib`, `Cartopy`, `MetPy`, `TikZ`, 파라메트릭 SVG 생성기)**가 과학 도판의 변형 생성과 자동 검증에서 최상위 표현임을 입증한다.
- **강점과 한계**: 수치 1개 변경(예: `14`의 엘니뇨 시기 이동, `08`의 이온 개수 변경, `09`의 스펙트럼 파장 추가) 시 전체 레이아웃이 결정론적으로 재계산되며, 렌더링 전에 **단위 테스트(어설션)로 물리·수학 모순을 100% 사전 차단**할 수 있다. 반면 `Diagram-MMU`([arXiv:2608.12262](https://arxiv.org/abs/2608.12262))가 밝힌 대로, **원본 이미지→코드 역추출(diagram-to-code parsing)의 정확도가 추론 정확도보다 현저히 낮으며**, 3D 장치(`07`)·연속 등치선(`04`)·실사/만화(`15`, `16`)에는 구조적 천장이 존재한다.

#### ④ 구조화 텍스트·표 (Structured Text / Semantic Table / MathML)
- **실무 표준**: `JATS`, `QTI 3.0`, `EPUB Accessibility 1.1`, `W3C WAI Complex Images`([w3.org/WAI/tutorials/images/complex](https://www.w3.org/WAI/tutorials/images/complex))는 공통적으로 **"표(Table)와 수식(Math)은 절대 이미지로 평탄화(flatten)해 보관하지 말 것"**을 명시한다. 시맨틱 `<table>`(`<th>`, `scope`, `colspan`/`rowspan`)과 `MathML`/LaTeX로 보존해야 검색·변형·접근성·자동 채점 검증이 보장된다.
- **학술 근거**: `Lundgard & Satyanarayan (2022)`([arXiv:2110.04406](https://arxiv.org/abs/2110.04406))의 4단계 의미 모델(L1 구성속성, L2 정량·통계, L3 시각 패턴, L4 도메인 해석)과 `DIAGRAM Center`([diagramcenter.org](http://diagramcenter.org)) 지침에 따라, 비텍스트 도판에도 **정답을 누출하지 않는 객관적 L1–L3 텍스트 요약**을 병행 저장하면 검색·분류·LLM 추론의 색인(index) 역할을 수행한다. 단, 텍스트 단독 보존은 기하 각도(`05`), 2D 공간 구배(`04`), 복잡한 다중 시계열(`03`, `11`)의 시각적 재구성에 불충분하다.

---

### 2.2 전처리 · 저장 · 재사용 단계별 선택·조합 기준 (Lifecycle Matrix)

문헌과 실무 표준을 종합하면, 4대 표현 수단은 **생명주기 단계(전처리 → 저장 → 재사용/변형)**에 따라 역할이 달라진다.

| 생명주기 단계 | 핵심 목표 | 권장 기준 표현 조합 | 학술·표준 근거 | 금지/주의 안티패턴 |
|---|---|---|---|---|
| **1. 전처리 (Ingest & QA)** | PDF 원본 무결성 확보, CMap/OCR 오류 차단 | **원본 고해상도 크롭(PNG, 300DPI+)**을 전 문항 필수 확보 + PDF 텍스트/벡터 레이어 병행 파싱(`PyMuPDF` + `RapidOCR` 게이트) | `Docling`, `MinerU`, `ColPali`/`VisRAG`, `docs/spec.md` PDF-Only Ground Truth | 전처리 단계에서 원본 이미지를 폐기하고 OCR/캡션 텍스트만 남기는 행위 (오류 복구 불가) |
| **2. 저장 (Canonical Storage)** | 장기 보존, 검색, 감사(Provenance), 다목적 소비 | **다계층 번들(Layered Bundle)**: ① 불변 `original_crop.png` + 좌표 메타데이터, ② 유형별 정규 표현(표=Markdown/HTML, 정량=JSON/Code, 도식=Parametric SVG/TikZ, 비코드=Asset/Crop), ③ 객관적 L1–L3 요약 + 정량 어설션 | `JATS`, `QTI 3.0`, `EPUB 3`, `W3C WAI`, `Lundgard & Satyanarayan` | 표·수식을 이미지만으로 저장(JATS/QTI 위반) 또는 모든 도판을 원시 파편화 SVG로 강제 변환 |
| **3. 재사용·변형 (Reuse & Mutation)** | 신규/변형 문항의 도판 생성, 수치·조건 변경, 자동 검증 | **변형 목적에 따른 분기**: ① 수치/조건/관계 변형 → **선언형 코드/명세 재컴파일**, ② 미세 기하·라벨 치환 → **템플릿 기반 파라메트릭 SVG**, ③ 실사/3D/일러스트 맥락 유지 → **사전 검증 에셋 슬롯 참조 또는 원본 크롭 재사용** | `ChartMimic`, `SciDiagBench`, `Vector-Bench`, `AutoFigure` | LLM에게 원시 SVG `<path>` 좌표를 직접 편집시키거나(`Vector-Bench` 실패), 픽셀 이미지 생성 모델로 정량 그래프를 재생성하는 행위 |

---

### 2.3 `fewshot/main/` 16종 도판 유형별 4중 표현·보존 매핑

V1의 16종 직접 시각 검수 결과와 V1.5의 4대 표현·보존 기준을 결합한 매핑은 다음과 같다.

| ID & 도판 유형 | V1 Tier | 전처리 (필수) | 정규 저장 (Canonical) | 재사용·변형 주 표현 | 경계 기준 및 핵심 실패 모드 |
|---|---|---|---|---|---|
| `01` 발전소 효율 표 | Tier 1 | 크롭 + 텍스트/표 추출 | **구조화 표(JSON/HTML)** + 단위 메타 | **텍스트/표** (수치·발전방식 자유 변형) | 이미지 평탄화 금지; `MJ`/`kJ`/`J`, `g`/`kg` 단위 OCR 오독 시 계산 붕괴 |
| `02` 3패널 이중Y축 모기 기온 | Tier 2 | 크롭 + 패널별 축/교차점 검증 | **선언형 코드(Matplotlib/Vega-Lite JSON)** + `15°C` 교차 어설션 | **선언형 코드** (연도·임계기온 변형) | 다중 패널 축 혼선(`CharXiv`), 불규칙 주차(4~5주) 1주 어긋남 시 정답 반전 |
| `03` 태풍 4변수 3중Y축+막대 | Tier 2 | 크롭 + 4계열 분리 추출 | **선언형 코드(Matplotlib `twinx`)** + `t3` 극대/`t4` 눈 어설션 | **선언형 코드** (시각·강도·진행 변형) | 3중 Y축 시리즈 오매핑, `t4` 풍향 점프 평활화 오류(`DePlot`) |
| `04` 한반도 등치선 지도 + 극좌표 산점도 | Tier 3 | 크롭 (필수 근거) | **원본 크롭(지도) + 정성 구배 L1–L3** / 극좌표 `(θ,r)` JSON | **혼합**: 지도=사전 에셋/Cartopy 템플릿, 극좌표=선언형 코드 | 연속 등치선 경계 손실 + 극좌표 원점 부근 겹친 점 누락(`BlindTest`) |
| `05` 태풍 경로 지도 + 극좌표 3점 벡터 | Tier 2 | 크롭 + 위경도·3점 각도 검증 | **선언형 코드(Cartopy + 극좌표 JSON)** + 회전방향·사잇각 어설션 | **선언형 코드** (관측소 좌/우 위치 변형) | `VisOnlyQA` 각도 맹점(`T1`–`T3` ≠ 180°, 반시계 회전 순서 왜곡 시 오답) |
| `06` 저해상도 일기도 + WMO 일기기호 | Tier 2 | 크롭 + WMO 부호 인간/고배율 검수 | **선언형 코드(MetPy/WMO-No.306 JSON)** + 전선 폴리라인 | **선언형 코드(MetPy)** (기압·풍향·일기 변형) | 저해상도 스캔 1px 오독 시 풍속깃·소나기 기호 오판; 3D 사선 풍향계는 2D 표준화 필요 |
| `07` 3D 전자기 유도 자석·코일 실험 | Tier 3 | 크롭 (필수 근거) | **원본 크롭 + DIAGRAM 변인/토폴로지 텍스트** (선택: 2.5D 에셋) | **에셋 슬롯/원본 크롭 재사용** (변인 텍스트만 변형) | 순수 코드/SVG로 3D 원근·자석 묶음·악어클립 배선 재현 불가(`StarVector`) |
| `08` 인라인 기호 + 반응 전후 이온 모형 | Tier 1 | 크롭 + 기호(`○■▲`)-개수 매핑 | **선언형 JSON(종별 정수 카운트)** + 결정론적 SVG 렌더러 | **선언형 코드 → SVG** (전하비·이온수 자유 변형) | 입자 1개 누락 또는 문두·보기 인라인 기호(`○/■/▲`)와 도판 음영 불일치 |
| `09` 원그래프 + 별/원소 스펙트럼 선 | Tier 1 | 크롭 + 파장(nm) 정렬 추출 | **선언형 코드(원그래프 + nm 배열 JSON)** + 차집합 어설션 | **선언형 코드 → SVG/PNG** (원소 조합·고유선 변형) | 픽셀→nm 변환 오차로 수직 정렬 어긋남, `별 S` 고유 흡수선 누락 시 ㄷ 선지 붕괴 |
| `10` 판 평면도 + 속도 벡터 화살표 | Tier 1 | 크롭 + 평면도 메타데이터 정정 | **선언형 JSON(판 구획 + 속도 비율)** + 파라메트릭 SVG/TikZ | **선언형 코드 → SVG** (화살표 방향·길이 변형) | 파일명(`cross_section`) 오기 그대로 신뢰 시 단면도로 오분류하는 메타데이터 오류 |
| `11` 3년 3중Y축 기상 시계열 + 음영 | Tier 2 | 크롭 + 3계열 교차 구간 검수 | **선언형 코드(Matplotlib 3중축)** + 구간 `A`/`B` 변동폭·역위상 어설션 | **선언형 코드** (구간·변동폭 변형) | 3곡선 교차 구간 시리즈 혼동(`CharXiv`), 지시선 라벨 겹침 |
| `12` 충돌 실험 모식도 + 힘-시간 3곡선 | Tier 2 | 크롭 + `(가)`/`(나)` 패널 분리 | `(가)` **에셋/파라메트릭 SVG** + `(나)` **선언형 코드(동일 면적 적분 제약)** | `(가)` 템플릿 재사용 + `(나)` **선언형 코드** 변형 | `(나)` 3곡선 적분 면적 불일치 시 물리 모순; `(가)` 마네킹 일러스트 코드화 한계 |
| `13` 기하 아이콘 임베딩 표 + DNA 모형 | Tier 1 | 크롭 + 아이콘-염기 매핑 | **구조화 표 JSON(아이콘 토큰 포함)** + 모듈형 SVG DNA 생성기 | **표 + 파라메트릭 SVG** (부품 개수·염기쌍 변형) | 표 내 퍼즐 모양 아이콘과 우측 DNA 염기쌍 상보성 매핑 불일치 |
| `14` 역전 Y축 엘니뇨 수온약층 시계열 | Tier 2 | 크롭 + 역전 축 부호 검증 | **선언형 코드(`y.reverse=true`)** + 구간 `A`/`B` 교차·근접 어설션 | **선언형 코드** (엘니뇨/라니냐 시기 변형) | 역전 Y축(`0` 상단) 부호 오독, 구간 `A` 근접/교차 타이밍 손실 |
| `15` 실사·클립아트·3D 적혈구 + 반응식 표 | Tier 4 | 크롭 + 표/이미지 분리 | **표=구조화 텍스트(화학식)** + **도판=원본 크롭/에셋 + 장식·맥락 태깅** | **표만 변형** + 시각물은 **에셋 슬롯/크롭 재사용** | 실사·3D 모식도의 SVG/코드 변환 시도 시 시각 붕괴(`OmniSVG`), 단 추론 정보는 표에 100% 존재 |
| `16` 자동차 에너지 흐름도 + 만화 대화 | Tier 4 | 크롭 + 수치 수지·대화 분리 | **에너지 수지 Sankey JSON + 대화 JSON** + **일러스트 에셋/크롭** | **수지·대화 텍스트/Sankey 수치 변형** + 일러스트 템플릿 고정 | 자동차·인물 만화 코드 재현 불가; Sankey 화살표 폭과 수치(`100=79+1+20`) 보존 법칙 위반 |

---

### 2.4 전체 단일 표현 통일 전략 vs. 문항·도판 유형별 혼합·차등 보존 전략 비교

| 전략 | 핵심 구조 | 장점 | 단점 및 구조적 한계 | 경계 기준 (언제 성립하는가) | 예상 실패 모드 |
|---|---|---|---|---|---|
| **전략 U-Img (전체 원본 이미지 통일)** | 모든 도판을 크롭 PNG로만 저장·입출력 | 전처리 단순, 시각 무손실(`ColPali`/`VisRAG`), 16종 100% 수용 | 수치·라벨 부분 변형 불가, 표/수식 검색·검증 불가(`JATS`/`QTI` 위반), 신규 도판 생성 시 픽셀 생성 모델 의존 | 기출 **검색·분류·원본 그대로 재출제**만 수행하고 도판 변형을 하지 않을 때 | 변형 문항에서 본문 수치만 바뀌고 도판은 구버전으로 남는 **텍스트-도판 불일치(cross-modal contradiction)** |
| **전략 U-SVG (전체 SVG 통일)** | 모든 도판을 PDF 벡터 추출 또는 생성 SVG로 통일 | 해상도 독립, 웹/QTI/EPUB 친화적(`SVG-AAM`) | 실사(`15`)·3D(`07`)·저해상도 스캔(`06`) 변환 불가; PDF 추출 SVG는 파편화 경로; LLM의 직접 SVG 수정 성공률 저조(`Vector-Bench`, `SVGenius`) | 2D 단순 기하·아이콘 도판(`08`, `10`, `13`)만 다루는 좁은 범위일 때 | 태그 미완결, 텍스트 겹침, 화살표 앵커 이탈, 원시 `<path>` 수정 시 전체 레이아웃 파손 |
| **전략 U-Code (전체 선언형 코드 통일)** | 모든 도판을 Python/Vega-Lite/TikZ 코드로 통일 | 최고 수준의 편집성·결정론적 검증성(`ChartMimic`, `SciDiagBench`) | Tier 3–4(`04`, `07`, `15`, `16`) 표현 천장; 상류 `이미지→코드` 역추출 비용·오류 높음(`Diagram-MMU`) | 생성 범위를 **Tier 1–2 정량 차트·표·2D 도식**으로 명시적 제한할 때 | Tier 3–4 강제 코드화 시 조악한 왜곡 도판 양산; 상류 추출 오류의 무검증 고착 |
| **전략 U-Text (전체 텍스트 통일)** | 모든 도판을 표·L1–L3 자연어 묘사로만 보존 | 순수 텍스트 LLM 파이프라인 극단적 단순화, 최저 비용 | 공간·위상·연속 곡선·각도 정보 손실(`02`~`07`, `11`, `12`, `14`), 시각적 문항 출판 불가 | 문항 **의미 검색·개념 태깅·난이도 분석** 등 비시각 보조 태스크에 한정할 때 | 각도(`05`)·역전축(`14`)·정렬(`09`) 누락으로 정답이 뒤바뀌는 **의미 손실 환각** |
| **전략 H-Diff (유형별 혼합·차등 보존)** | **공통 불변 크롭 + 유형별 정규 표현(표/코드/파라메트릭 SVG/에셋 슬롯) + L1–L3·어설션** | 16종 전체 수용, `JATS`/`QTI 3.0`/`Docling` 실무 표준과 정합, Tier 1–2는 결정론적 변형·검증, Tier 3–4는 시각 충실도 유지 | 도판 분류기(Router)와 4종 하위 스키마 설계·유지 비용 증가, 복합 도판(`12`, `15`, `16`처럼 표+그림 또는 도식+그래프 혼재)의 패널 단위 분리 필요 | **신규·변형 과학 문항 생성과 기출 자산 장기 보존**을 동시에 달성해야 할 때 | **패널 미분리**(예: `12`의 `(가)`와 `(나)`를 한 덩어리로 라우팅), 도판 유형 오분류, 스키마 버전 파편화 |

> [!NOTE]
> **복합 패널 도판의 경계 기준 (`04`, `12`, `13`, `15`, `16`)**: `fewshot/main/` 16종 중 5종 이상이 단일 문항 안에 이질적인 서브패널(예: `12` = 2D 실험 모식도 + 적분 제약 그래프, `15` = 실사 사진 + 화학 반응식 표, `16` = 자동차 일러스트 중첩 Sankey + 만화 대화)을 포함한다. 따라서 혼합·차등 보존을 택할 경우 라우팅 단위는 **"문항 전체"가 아니라 "서브패널/슬롯 단위"**로 정의하는 것이 문헌(`Docling`, `DiagrammerGPT`, `QTI 3.0`)상 타당하다.

---

## 3. RQ2: 오픈웨이트 모델 `A`의 입출력 모달리티 및 학습·생성 구조 비교

### 3.1 보유 자원 제약이 모델 구조에 부과하는 경계 조건

[Readme.md](file:///c:/Data/Readme.md)와 [docs/spec.md](file:///c:/Data/docs/spec.md)의 자원 조건은 모델 `A` 설계에 4가지 명확한 경계 조건을 부과한다.

1. **소규모 도메인 데이터 (~1,124문항)**: 대규모 사전학습·연속 사전학습(CPT)은 불가능하며, **LoRA/QLoRA 기반 파라미터 효율적 미세조정(PEFT)**과 **프론티어 모델 기반 합성 데이터 증강(`PromptCoT 2.0` [arXiv:2509.19894](https://arxiv.org/abs/2509.19894))**이 핵심 학습 수단이 된다.
2. **소규모 데이터에서의 VLM LoRA 취약성**: 최근 문헌은 ~1,000건 수준 소규모 데이터셋에서 **텍스트 LLM + LoRA**와 **VLM + LoRA**의 안정성 격차를 명확히 규명했다.
   - `Comp-LoRA`([arXiv:2501.15040](https://arxiv.org/abs/2501.15040))와 `MDGD`([arXiv:2502.11740](https://arxiv.org/abs/2502.11740))는 소규모 멀티모달 데이터로 표준 LoRA를 학습할 때 저랭크 행렬 업데이트가 사전학습된 비전-언어 정렬 방향을 교란하여 **시각 지식 망각(Visual Knowledge Forgetting)**과 교차 모달 정렬 붕괴를 유발함을 실증했다.
   - `VLM2VLA`([arXiv:2509.22195](https://arxiv.org/abs/2509.22195))는 대상 모달리티를 구조화된 자연어·기호 표현으로 변환해 언어 백본 공간에서 학습할 때 소규모 데이터 파국적 망각이 크게 완화됨을 보고했다.
3. **클라우드 크레딧 및 로컬 CPU 제약 (추가 현금 지출 없음)**: Colab 200 CCU×2(90일)와 GCP \$300×2(90일) + \$10×2(12개월)는 **3B~8B급(최대 14B QLoRA) 오픈웨이트 모델의 반복 SFT/DPO·합성 데이터 검증**에는 충분하나, 멀티모달 통합 생성 모델의 대규모 학습이나 상시 고사양 GPU 서빙에는 부족하다. 로컬 환경(Intel Iris Xe CPU)은 전처리(`PyMuPDF`, `RapidOCR`), 코드 실행·렌더링(`Matplotlib`/`Cartopy`/`MetPy`/SVG), 결정론적 단위 테스트 검증에 적합하다.
4. **프론티어 모델 보조 활용 가능 (Antigravity Pro 2계정 · Gemini Pro 2계정)**: 학습 데이터 전처리·구조화 추출, 합성 문항 증강(`PromptCoT 2.0`), 추론 시 최종 렌더링·시각 비평(`Render-and-Verify`)에 프론티어 모델을 결합할 수 있다.

---

### 3.2 입출력 모달리티 및 학습·생성 구조 후보군 (6대 스펙트럼)

#### (A) 입출력 대칭 구조 (Symmetric I/O)

1. **후보 `S1`: 순수 텍스트/명세 대칭 (`Text/Spec → Text/Spec`)**
   - **구조**: 오픈웨이트 텍스트/코드 특화 모델(예: 7B–8B급)이 교육과정 성취기준·개념 시드 또는 기존 문항의 구조화 JSON 명세를 입력받아, 신규/변형 문항 텍스트와 도판 선언형 명세/코드(`Matplotlib`/`MetPy`/SVG DSL)를 함께 출력한다. 이후 로컬/프론티어 렌더러가 도판을 컴파일한다.
   - **문헌 근거**: `VisCoder`([arXiv:2506.03930](https://arxiv.org/abs/2506.03930)), `PromptCoT 2.0`([arXiv:2509.19894](https://arxiv.org/abs/2509.19894)), `VLM2VLA`([arXiv:2509.22195](https://arxiv.org/abs/2509.22195)).

2. **후보 `S2`: 통합 멀티모달 대칭 (`Image+Text → Image+Text`, Unified Any-to-Any MLLM)**
   - **구조**: `Janus-Pro`([arXiv:2501.17811](https://arxiv.org/abs/2501.17811)), `BAGEL`([arXiv:2505.14683](https://arxiv.org/abs/2505.14683)), `Show-o` / `Show-o2`([arXiv:2408.04128](https://arxiv.org/abs/2408.04128), [arXiv:2506.15564](https://arxiv.org/abs/2506.15564)), `Chameleon`([arXiv:2405.09818](https://arxiv.org/abs/2405.09818))과 같이 단일 백본이 이미지+텍스트를 입력받고 이미지(픽셀/VQ토큰/확산)+텍스트를 직접 출력하는 구조.
   - **문헌 근거 및 자원 적합성**: 이들 모델은 모달리티 충돌(modality conflict)을 억제하기 위해 수조 토큰 규모의 인터리브드 사전학습과 수백~수천 장의 H100/A100 클러스터, 미세조정 시에도 생성·이해 경로의 정교한 토큰 패킹과 확산/플로우 매칭 헤드 동시 튜닝을 요구한다. 더욱이 출력이 픽셀 이미지이므로 **한글 축 라벨·눈금·물리 법칙(적분 면적 동일, 파장 정렬)의 정밀 제어와 결정론적 검증이 구조적으로 불가능**하다(`SciDiagBench`).

#### (B) 입출력 비대칭 구조 (Asymmetric I/O)

3. **후보 `A1`: 단일 VLM 비대칭 (`Image+Text → Text+Code/Spec`)**
   - **구조**: 오픈웨이트 VLM(예: `ChartCoder` 7B [arXiv:2501.06598](https://arxiv.org/abs/2501.06598), `TinyChart` 3B [arXiv:2404.16635](https://arxiv.org/abs/2404.16635), `DeTikZify` [arXiv:2405.15306](https://arxiv.org/abs/2405.15306) 계열 또는 범용 7B VLM)에 원본 기출 이미지를 직접 입력하고, 변형 문항 텍스트와 도판 코드를 출력하도록 LoRA 미세조정한다.
   - **문헌 근거 및 한계**: 단일 모델로 이미지 입력을 직접 수용할 수 있으나, ① ~1,124문항 소규모 데이터에서 표준 LoRA 적용 시 시각 정렬 붕괴 위험(`Comp-LoRA`, `MDGD`), ② 소형 VLM의 저수준 기하·각도·교차점 맹점(`BlindTest`, `VisOnlyQA`), ③ `Diagram-MMU`([arXiv:2608.12262](https://arxiv.org/abs/2608.12262))가 보고한 인식-코드생성 비대칭, ④ 고해상도 과학 도판의 비전 토큰 폭증에 따른 크레딧 소모가 겹친다.

4. **후보 `A2`: 2단계 지각 분리 비대칭 (`Image → [프론티어 추출기] → Spec → [텍스트 A] → New/Variant Item+Spec → [렌더러+검증기]`)**
   - **구조**: 시각 지각(이미지→구조화 명세)은 사전학습 역량이 가장 높은 프론티어 VLM(또는 전용 파서 + 인간/코드 검수 게이트)에 위임하고, 오픈웨이트 모델 `A`는 **순수 텍스트/코드 모달리티에서 과학 개념 조합·변형·문항+명세 생성에만 집중**하며, 최종 출력은 결정론적 렌더러와 폐루프 시각 비평가(`Render-and-Verify`)로 검증한다.
   - **문헌 근거**: `Perceptual Decoupling`([arXiv:2506.04559](https://arxiv.org/abs/2506.04559)), `Caption This, Reason That`([arXiv:2505.21538](https://arxiv.org/abs/2505.21538)), `Visual Self-Refine`([arXiv:2602.16455](https://arxiv.org/abs/2602.16455)), `AutoFigure`([arXiv:2602.03828](https://arxiv.org/abs/2602.03828)), `Chart Specification`([arXiv:2602.10880](https://arxiv.org/abs/2602.10880)).

5. **후보 `A3`: 에셋 슬롯 결합 비대칭 (`Text/Spec → Text + ParamSpec / AssetSlotRef`)**
   - **구조**: `S1` 또는 `A2`의 출력 스키마를 확장하여, 코드 렌더링이 불가능한 `Tier 3–4` 도판(`04` 등치선 배경, `07` 3D 실험 장치, `15` 실사·3D 모식도, `16` 자동차·인물 일러스트)에 대해 모델 `A`가 도판을 직접 코딩하지 않고 **사전 검증된 에셋 라이브러리 ID·슬롯 파라미터(예: 라벨 오버레이, Sankey 수치, 말풍선 텍스트)**만 출력하도록 제한한다.
   - **문헌 근거**: `DIAGRAM Center`의 장식/필수 분리 원칙, `QTI 3.0`의 미디어 에셋 참조 구조, `DiagrammerGPT`([arXiv:2310.12128](https://arxiv.org/abs/2310.12128))의 레이아웃 플래닝-에셋 분리 패러다임.

---

### 3.3 6대 구조 후보 종합 비교 매트릭스

| 후보 구조 | 입출력 모달리티 | 성립 조건 (Prerequisites) | ~1,124문항 + 크레딧 학습 안정성 | 검증 방식 | 신규 / 변형 생성 적합성 | 핵심 한계 및 실패 모드 |
|---|---|---|---|---|---|---|
| **`S1` 순수 텍스트 대칭** | `Text/Spec → Text/Spec` | 상류 PDF→Spec 무결성 게이트 완성; 추론 시 텍스트 시드/명세만 입력 | **매우 높음** (텍스트 LoRA 안정, `PromptCoT 2.0`식 합성 증강 용이, 비전 토큰 없음) | 코드 컴파일 + 수치/물리 어설션 + Solver 교차 풀이 + 시각 비평 | **신규 생성 최상** / 변형은 사전 추출된 Spec 필요 | 상류 추출 오류 복구 불가; Tier 3–4 시각 요소 직접 생성 불가 |
| **`S2` 통합 멀티모달 대칭** (`Janus-Pro`/`BAGEL`/`Show-o2`) | `Img+Text → Img+Text` | 대규모 인터리브드 데이터, 고사양 GPU 클러스터, 정밀 한글·눈금 렌더링 능력 | **매우 낮음 (현 제약 부적합)** — 모달리티 충돌, 크레딧·데이터 규모 불충족 | 픽셀 기반 VLM-as-a-Judge 의존 (결정론적 수치 검증 불가) | 이론상 전부 수용이나 과학 정밀도 미달 | 한글 텍스트 깨짐, 축/눈금 환각, 물리 제약(면적·파장 정렬) 위반 및 부분 수정 불가 |
| **`A1` 단일 VLM 비대칭** (`ChartCoder`/7B VLM LoRA) | `Img+Text → Text+Code/Spec` | 고해상도 비전 토큰 처리 메모리; `Comp-LoRA`/`MDGD` 등 망각 억제 기법 적용 | **낮음~중간** — 1k 샘플 표준 LoRA 시 시각 정렬 붕괴 위험, 학습 비용 높음 | 코드 컴파일 + 어설션 + 렌더링 비교 | **미지 이미지 직접 변형**에 직접적이나 정확도 병목 | 소형 VLM 기하 맹점(`VisOnlyQA`), 인식-생성 비대칭(`Diagram-MMU`), 과적합 |
| **`A2` 2단계 지각 분리 비대칭** (프론티어 추출 + 텍스트 `A`) | `Img → [Frontier] → Spec → [A] → Item+Spec` | 프론티어 추출 단계의 다중 검증(코드 역실행·시각 대조) 및 API/계정 쿼터 관리 | **높음** (`A`는 순수 텍스트 LoRA로 학습 안정성 극대화; 지각 부담 제거) | **3중 검증**: 상류 추출 대조 + 하류 어설션/Solver + 최종 `Render-and-Verify` | **신규·변형 모두 강함** (단, Tier 1–2 중심) | 파이프라인 단계 증가(지연·쿼터 의존), 상류 프론티어 VLM도 `05`/`06` 미세 기하 오독 가능 |
| **`A3` 에셋 슬롯 결합 비대칭** (`S1`/`A2` 확장) | `Text/Spec → Text + Spec/AssetRef` | Tier 3–4용 사전 검증 SVG/이미지 에셋 카탈로그 및 슬롯 스키마 구축 | **높음** (`A`는 에셋 ID·슬롯 텍스트만 출력하므로 학습 부담 최소) | 에셋 ID 존재성·슬롯 스키마 검증 + 수지/표 어설션 | Tier 3–4 포함 **전 유형 변형·신규 조합** 가능 | 에셋 풀 밖의 완전히 새로운 3D/실사 장면 창작 불가(재조합 한계) |

---

### 3.4 전체 단일 파이프라인 통일(`U`) vs. 문항·도판 유형별 차등 라우팅(`R`) 비교

모델 `A`의 학습·생성 구조를 전체 기출(~1,124문항)에 어떻게 적용할 것인가에 대해 **단일 파이프라인 통일(`U`)**과 **유형별 차등 라우팅(`R`)**을 비교하면 다음과 같다.

| 비교 차원 | 방식 `U`: 전체 단일 파이프라인 통일 | 방식 `R`: 문항·도판 유형별 차등 라우팅 (Tier/Type-Routed Hybrid) |
|---|---|---|
| **구현 형태** | 모든 문항을 하나의 모델/표현(예: 전체 `A1` 또는 전체 `S1`+코드)으로 일괄 처리 | 상류 분류기가 문항·서브패널을 **① 표/텍스트(`01`), ② 정량 차트·기상도(`02,03,05,06,09,11,14`), ③ 2D 기하·입자·DNA(`08,10,13`), ④ 에셋 슬롯/혼합(`04,07,12,15,16`)**로 분기해 특화 명세·렌더러·검증기 적용 |
| **장점** | 엔지니어링 복잡도 최소, 라우터 오분류 없음, 학습 데이터 풀 분산 방지 | `SciDiagBench`([arXiv:2610.27841](https://arxiv.org/abs/2610.27841))가 강조한 **유형별 평가 기준·제약 조건**을 정확히 적용 가능; Tier 3–4의 실패가 Tier 1–2 학습 품질을 오염시키지 않음(실패 격리) |
| **단점 및 리스크** | **최소공배수 함정**: Tier 3–4를 억지로 코드화하면 학습 노이즈가 폭증하고, 반대로 Tier 3–4를 수용하려 픽셀/VLM으로 맞추면 Tier 1–2의 정밀도·검증성이 하락 | 라우터 오분류 리스크(예: `10` 평면도↔단면도 오인, 복합 패널 `12`/`15`/`16` 분할 오류), 유형별 소규모 샘플 분산(단, **단일 모델 `A`가 유형 태그로 멀티태스크 학습하고 렌더러·검증기만 분기**하면 데이터 분산 완화 가능) |
| **학습 데이터(~1,124문항) 관점** | 전 데이터를 단일 포맷으로 묶어 학습 가능하나 노이즈 샘플 포함 위험 | **모델 `A` 가중치는 1개(멀티태스크 SFT)로 통합 유지하되, 출력 DSL·렌더러·검증기만 유형별로 분기**하는 절충 구조가 소규모 데이터 효율과 유형별 정밀도를 동시에 만족 |

---

### 3.5 생성 문항·도판의 3계층 검증 아키텍처 (Verification Stack)

문헌을 종합하면, 어떤 학습·생성 구조를 선택하든 **단일 검증기(특히 VLM 시각 검수 단독)는 불충분**하며 3계층 검증 스택이 요구된다.

1. **Layer 1 — 결정론적 구문·물리·수치 어설션 (로컬 CPU 실행)**:
   - 렌더 코드 실행 성공 여부 + 도판 유형별 도메인 단위 테스트(예: `08` 전하량·이온수 보존, `09` `별 S` 파장 집합 포함/차집합, `12` 3곡선 적분 면적 동일성, `14` 역전축 부호 및 구간 `A` 교차 조건, `16` 에너지 수지 합계 보존).
   - `BlindTest`([arXiv:2407.06581](https://arxiv.org/abs/2407.06581))와 `VisOnlyQA`([arXiv:2412.00947](https://arxiv.org/abs/2412.00947))가 증명한 VLM의 기하·수치 맹점을 구조적으로 보완한다.
2. **Layer 2 — 과학적·논리적 정합성 교차 풀이 (Solver-based Verification)**:
   - `PromptCoT 2.0`([arXiv:2509.19894](https://arxiv.org/abs/2509.19894)) 패러다임을 적용해, 생성된 문항과 도판 명세(및 렌더링 결과)를 독립적인 풀이 모델(Solver)에 투입하여 ① 유일 정답 성립 여부, ② 보기 ㄱ·ㄴ·ㄷ의 과학적 참/거짓 일관성, ③ 텍스트-도판 모순 여부를 자동 필터링한다.
3. **Layer 3 — 폐루프 시각 비평 (`Render-and-Verify` / 유형별 루브릭)**:
   - `Visual Self-Refine`([arXiv:2602.16455](https://arxiv.org/abs/2602.16455)), `Seeing is Improving`([arXiv:2603.22187](https://arxiv.org/abs/2603.22187)), `SciDiagBench`([arXiv:2610.27841](https://arxiv.org/abs/2610.27841))에 따라 렌더링된 최종 이미지를 프론티어 VLM이 라벨 겹침·축 가독성·레이아웃 균형 관점에서 검수한다.
   - 단, `arXiv:2606.13156`의 경고에 따라 **명확한 최대 반복 횟수(예: max 2–3회)와 외부 결정론적 정지 조건**을 두어 자기 교정 루프의 발산과 크레딧 낭비를 방지해야 한다.

---

## 4. V2 의사결정을 위한 경계 기준 및 파일럿 검증 항목

본 MLR은 V2 설계를 확정하지 않으며, 다음 4가지 **정량적 파일럿 테스트**를 `fewshot/main/` 16종에 대해 수행한 뒤 V2 스펙을 결정할 것을 제안한다.

1. **전처리·보존 경계 테스트 (RQ1)**: `fewshot/main/` 16종을 서브패널 단위로 분할했을 때, **표/선언형 코드/파라메트릭 SVG/에셋 슬롯** 4개 범주로의 분류 정확도와 원본 크롭 대비 정보 보존율(특히 `02`, `03`, `05`, `06`, `11`, `14`의 상류 추출 오차율)을 측정한다.
2. **SVG 편집 vs 선언형 코드 재컴파일 비교 테스트 (RQ1)**: `08`(이온 모형), `09`(스펙트럼), `10`(판 평면도)에 대해 수치·조건을 1–2개 변형할 때, 원시 SVG 직접 수정 대비 선언형 명세→재컴파일 방식의 어설션 통과율과 시각 결함률을 비교한다.
3. **모델 `A` 입력 모달리티 파일럿 (RQ2)**: ~1,124문항 중 일부(예: 100–200문항 + 프론티어 합성 증강분)를 사용해 **`S1/A2`(텍스트/코드 7B LoRA)**와 **`A1`(VLM 7B LoRA)**의 ① 코드 컴파일률, ② 물리·수치 어설션 통과율, ③ Colab/GCP 크레딧 소모량을 동일 평가 세트에서 대조한다.
4. **Tier 3–4(`04`, `07`, `15`, `16`) 스코프 결정 (RQ1·RQ2)**: V2 초기 버전에서 Tier 3–4를 **에셋 슬롯 참조(`A3`)**로 포함할지, 아니면 **Tier 1–2(12/16종) 우선 구현 후 V3로 이월**할지 에셋 구축 비용 대비 출제 커버리지 비중(~1,124문항 내 실제 분포)을 산출해 결정한다.

---

## 5. 참고문헌 (References)

### A. Academic Literature — V1.5 신규 조사 문헌
1. Clark, C., & Divvala, S. (2016). *PDFFigures 2.0: Mining Figures from Research Papers*. JCDL 2016. [https://github.com/allenai/pdffigures2](https://github.com/allenai/pdffigures2)
2. Livathinos, N., et al. (2024/2025). *Docling Technical Report* & *Docling: An Efficient Open-Source Toolkit for AI-Driven Document Conversion*. [arXiv:2408.09869](https://arxiv.org/abs/2408.09869) | [arXiv:2501.17887](https://arxiv.org/abs/2501.17887)
3. Wang, B., et al. (2024/2025). *MinerU: An Open-Source Solution for Precise Document Content Extraction* & *MinerU2.5*. [arXiv:2409.18839](https://arxiv.org/abs/2409.18839) | [arXiv:2509.22186](https://arxiv.org/abs/2509.22186)
4. Faysse, M., et al. (2024). *ColPali: Efficient Document Retrieval with Vision Language Models*. [arXiv:2407.01449](https://arxiv.org/abs/2407.01449)
5. Yu, S., et al. (2024). *VisRAG: Vision-based Retrieval-augmented Generation on Multi-modality Documents*. [arXiv:2410.10594](https://arxiv.org/abs/2410.10594)
6. Chameleon Team, Meta (2024). *Chameleon: Mixed-Modal Early-Fusion Foundation Models*. [arXiv:2405.09818](https://arxiv.org/abs/2405.09818)
7. Xie, J., et al. (2024/2025). *Show-o: One Single Transformer to Unify Multimodal Understanding and Generation* & *Show-o2*. [arXiv:2408.04128](https://arxiv.org/abs/2408.04128) | [arXiv:2506.15564](https://arxiv.org/abs/2506.15564)
8. Chen, X., et al., DeepSeek-AI (2025). *Janus-Pro: Unified Multimodal Understanding and Generation with Data and Model Scaling*. [arXiv:2501.17811](https://arxiv.org/abs/2501.17811)
9. Deng, C., et al., ByteDance Seed (2025). *Emerging Properties in Unified Multimodal Pretraining (BAGEL)*. [arXiv:2505.14683](https://arxiv.org/abs/2505.14683)
10. *Comp-LoRA: Complementary Subspace Low-Rank Adaptation of Vision-Language Models for Few-Shot Classification* (2025). [arXiv:2501.15040](https://arxiv.org/abs/2501.15040)
11. *Mitigating Visual Knowledge Forgetting in MLLM Instruction-tuning via Modality-decoupled Gradient Descent (MDGD)* (2025). [arXiv:2502.11740](https://arxiv.org/abs/2502.11740)
12. *Actions as Language: Fine-Tuning VLMs into VLAs Without Catastrophic Forgetting (VLM2VLA)* (2025). [arXiv:2509.22195](https://arxiv.org/abs/2509.22195)
13. Zhao, X., et al. (2025). *PromptCoT: Synthesizing Olympiad-level Problems for Mathematical Reasoning in LLMs* & *PromptCoT 2.0: Scaling Prompt Synthesis for Large Language Model Reasoning*. [arXiv:2503.02324](https://arxiv.org/abs/2503.02324) | [arXiv:2509.19894](https://arxiv.org/abs/2509.19894)
14. *SVGenius: Benchmarking LLMs in SVG Understanding, Editing and Generation* (ACM MM 2025). [arXiv:2506.03139](https://arxiv.org/abs/2506.03139)
15. *VCode: a Multimodal Coding Benchmark with SVG as Symbolic Visual Representation* (2025). [arXiv:2511.02778](https://arxiv.org/abs/2511.02778)
16. *Vector-Bench: Can Models Surgically Edit SVG Code?* (2026). [arXiv:2607.19056](https://arxiv.org/abs/2607.19056)
17. *Diagram-MMU: A Multi-Modal Benchmark for Scientific Diagrams* (2026). [arXiv:2608.12262](https://arxiv.org/abs/2608.12262)
18. *SciDiagBench: A Type-Specific Benchmark for Human-Aligned Evaluation of Scientific Diagrams* (2026). [arXiv:2610.27841](https://arxiv.org/abs/2610.27841)

### B. Academic Literature — V1 MLR 핵심 연계 문헌
19. Garousi, V., Felderer, M., & Mäntylä, M. V. (2019). *Guidelines for including grey literature and conducting multivocal literature reviews in software engineering*. [DOI:10.1016/j.infsof.2018.09.006](https://doi.org/10.1016/j.infsof.2018.09.006)
20. Lundgard, A., & Satyanarayan, A. (2022). *Accessible Visualization via Natural Language Descriptions: A Four-Level Model of Semantic Content*. IEEE TVCG. [arXiv:2110.04406](https://arxiv.org/abs/2110.04406)
21. Satyanarayan, A., et al. (2017). *Vega-Lite: A Grammar of Interactive Graphics*. IEEE TVCG. [DOI:10.1109/TVCG.2016.2599030](https://doi.org/10.1109/TVCG.2016.2599030)
22. Ye, K., et al. (2020). *Penrose: From Mathematical Notation to Beautiful Diagrams*. ACM SIGGRAPH. [DOI:10.1145/3386569.3392375](https://doi.org/10.1145/3386569.3392375)
23. Liu, F., et al. (2022). *DePlot*. [arXiv:2212.10505](https://arxiv.org/abs/2212.10505) · Wang, Z., et al. (2024). *CharXiv*. [arXiv:2406.18521](https://arxiv.org/abs/2406.18521) · Rahmanzadehgervi, P., et al. (2024). *BlindTest*. [arXiv:2407.06581](https://arxiv.org/abs/2407.06581) · PSU NLP Group (2024). *VisOnlyQA*. [arXiv:2412.00947](https://arxiv.org/abs/2412.00947)
24. Zala, A., et al. (2023). *DiagrammerGPT*. [arXiv:2310.12128](https://arxiv.org/abs/2310.12128) · Rodriguez, J. A., et al. (2023). *StarVector*. [arXiv:2312.11556](https://arxiv.org/abs/2312.11556) · *OmniSVG* (2025). [arXiv:2504.06263](https://arxiv.org/abs/2504.06263) · Belouadi, J., et al. (2024). *DeTikZify*. [arXiv:2405.15306](https://arxiv.org/abs/2405.15306)
25. Wu, C., et al. (2024). *Plot2Code*. [arXiv:2405.07990](https://arxiv.org/abs/2405.07990) · Yang, C., et al. (2024). *ChartMimic*. [arXiv:2406.09961](https://arxiv.org/abs/2406.09961) · Zhang, L., et al. (2024). *TinyChart*. [arXiv:2404.16635](https://arxiv.org/abs/2404.16635) · *ChartCoder* (2025). [arXiv:2501.06598](https://arxiv.org/abs/2501.06598) · *VisCoder* (2025). [arXiv:2506.03930](https://arxiv.org/abs/2506.03930)
26. *Caption This, Reason That* (2025). [arXiv:2505.21538](https://arxiv.org/abs/2505.21538) · *Perceptual Decoupling* (2025). [arXiv:2506.04559](https://arxiv.org/abs/2506.04559) · *AutoFigure* (2026). [arXiv:2602.03828](https://arxiv.org/abs/2602.03828) · *Chart Specification* (2026). [arXiv:2602.10880](https://arxiv.org/abs/2602.10880) · *Visual Self-Refine* (2026). [arXiv:2602.16455](https://arxiv.org/abs/2602.16455) · *Seeing is Improving* (2026). [arXiv:2603.22187](https://arxiv.org/abs/2603.22187) · *Honest-Trajectory Evaluation* (2026). [arXiv:2606.13156](https://arxiv.org/abs/2606.13156)

### C. Grey Literature & Technical Standards (출판·평가·접근성 실무 표준)
27. 1EdTech Consortium. *Question and Test Interoperability (QTI) Version 3.0 Specification*. [https://www.imsglobal.org/spec/qti/v3p0/](https://www.imsglobal.org/spec/qti/v3p0/)
28. NISO. *ANSI/NISO Z39.96-2024 — JATS: Journal Article Tag Suite*. [https://www.niso.org/standards/z39-96-2024-jats](https://www.niso.org/standards/z39-96-2024-jats)
29. W3C. *EPUB Accessibility 1.1 Recommendation*. [https://www.w3.org/TR/epub-accessibility-11/](https://www.w3.org/TR/epub-accessibility-11/)
30. W3C. *SVG Accessibility API Mappings (SVG-AAM) 1.0*. [https://www.w3.org/TR/svg-aam-1.0/](https://www.w3.org/TR/svg-aam-1.0/)
31. W3C WAI. *Complex Images — Web Accessibility Tutorials (WCAG 1.1.1 / 1.3.2)*. [https://www.w3.org/WAI/tutorials/images/complex](https://www.w3.org/WAI/tutorials/images/complex)
32. Benetech / DIAGRAM Center. *Image Description Guidelines for STEM*. [http://diagramcenter.org](http://diagramcenter.org)
33. Unidata MetPy Documentation. *StationPlot & WMO-No. 306/485 Synoptic Weather Symbols*. [https://unidata.github.io/MetPy/latest/api/generated/metpy.plots.StationPlot.html](https://unidata.github.io/MetPy/latest/api/generated/metpy.plots.StationPlot.html)
