# V1 Multivocal Literature Review (MLR): 과학 도판 텍스트·코드 묘사 프로토콜 및 모달리티·모델 분업 분석

> **문서 성격**: V1 독립 Multivocal Literature Review(MLR) 순수 근거 보고서  
> **기준 문서**: [Readme.md](file:///c:/Data/Readme.md) · [docs/spec.md](file:///c:/Data/docs/spec.md) · [v1-figure-representation-mlr.md](file:///c:/Data/docs/intent/v1-figure-representation-mlr.md)  
> **범위 원칙**: 본 보고서는 문헌·표준 근거와 `fewshot/main/` 16종 도판의 직접 시각 검수 결과만 객관적으로 정리하며, V2 아키텍처 결정을 조기에 확정하거나 기존 문서·코드를 수정하지 않는다.

---

## Executive Summary (핵심 요약)

1. **RQ1 (과학 도판의 일관·정밀 텍스트/코드 묘사 프로토콜)**
   - **단일 만능 프로토콜은 존재하지 않는다.** 학술 문헌(Academic)과 접근성·시각화 실무 표준(Grey Literature) 모두 도판의 유형에 따라 **① 의미·접근성 계층**(W3C WAI Complex Images, DIAGRAM Center/Benetech, Lundgard & Satyanarayan 4단계 의미 모델)과 **② 선언형 시각화·도메인 코드 계층**(Vega-Lite, Matplotlib/Cartopy, Unidata MetPy/WMO-No. 306/485, Penrose, TikZ/DeTikZify, 구조화 XML/SVG 플래닝)을 결합할 것을 권고한다.
   - `fewshot/main/` 16종 기출 도판을 직접 검수·평가한 결과, 텍스트/선언형 코드만으로 원본과 동등한 정보 보존이 가능한 정도는 4개 등급으로 분화된다:
     - **Tier 1 (완전/준완전 동등, ≥95%, 5종)**: `01`, `08`, `09`, `10`, `13`
     - **Tier 2 (조건부 동등 — 수치·기하 제약 정확 추출 전제, 7종)**: `02`, `03`, `05`, `06`, `11`, `12`, `14`
     - **Tier 3 (부분 동등 — 연속 공간장/3D 입체/고밀도 산점도 손실 위험, 2종)**: `04`, `07`
     - **Tier 4 (추론 동등·시각 비동등 — 실사/일러스트가 맥락·장식 역할, 2종)**: `15`, `16`
   - **핵심 실패 모드**: `DePlot`, `CharXiv`, `ChartX`는 단발(one-pass) 차트-표 추출에서 수치 환각·추세 평활화·다중 패널 혼선을 보이며, `BlindTest`와 `VisOnlyQA`는 최신 VLM조차 교차·겹침·각도·개수 등 저수준 기하 지각 맹점을 지니며 CoT로도 교정되지 않음을 입증했다. `StarVector`·`OmniSVG`는 고밀도 과학 도판과 실사 이미지에서 토큰 한계·텍스트 붕괴·위상 이탈을 보인다.

2. **RQ2 (모달리티 및 모델 분업)**
   - **오픈웨이트 `A` (텍스트/명세 생성) + Antigravity 프론티어 (최종 렌더링·검증) 분업**: `Perceptual Decoupling` (`arXiv:2506.04559`), `Caption This, Reason That` (`arXiv:2505.21538`), 소형 코드 특화 모델(`ChartCoder` 7B, `VisCoder` 3B/7B, `TinyChart` 3B), 그리고 폐루프 `Render-and-Verify` (`Visual Self-Refine`, `Seeing is Improving`, `Chart Specification`, `AutoFigure`) 문헌에 비추어 **Tier 1~2 도판(12/16종)에서는 높은 타당성**을 갖는다. 단, VLM 시각 검수 단독으로는 기하·미세 기호 맹점을 놓치므로 **선언형 명세에 대한 결정론적/프로그래매틱 검증(단위 테스트) 병행이 필수**이며, Tier 3~4 도판(`04`, `07`, `15`, `16`)에는 코드 렌더링 천장이 존재한다.
   - **`A`의 학습 입력 모달리티 (순수 텍스트-온리 vs VLM 이미지 입력 유지)**: 어느 한쪽이 절대 우위가 아니라 **추론 시점(inference-time) 입력 인터페이스와 상류 전처리 품질**에 따라 유불리가 갈린다. ~1,124문항 소규모 데이터와 Colab/GCP 크레딧 제약 하에서, `A`가 구조화 명세·개념 시드로부터 신규 문항을 생성하는 구조라면 **텍스트-온리 `A`**가 학습 효율·모듈성 면에서 유리하다(단, 상류 PDF→명세 변환의 무결성 게이트가 전제). 반대로 미지의 이미지를 직접 입력받아 변형해야 한다면 **VLM 입력 유지**보다 **프론티어/전용 비전 추출기 + 텍스트-온리 `A`의 2단계 분리**가 소형 VLM의 지각 병목(`VisOnlyQA`)과 과적합 위험을 줄이는 데 유리하다는 문헌 근거가 우세하다.

---

## 1. MLR 방법론 및 조사 범위 (Methodology & Scope)

본 검토는 소프트웨어 공학의 **Multivocal Literature Review(MLR)** 가이드라인(Garousi et al., 2019; [DOI:10.1016/j.infsof.2018.09.006](https://doi.org/10.1016/j.infsof.2018.09.006), [arXiv:1707.02553](https://arxiv.org/abs/1707.02553))에 따라, 동료 심사 학술 문헌·arXiv 프리프린트(Academic Literature)와 접근성 표준·도메인 시각화 명세(Grey Literature)를 균형 있게 통합하였다.

### 프로젝트 제약 및 검토 범위
- **대상 풀 및 검증 세트**: [raw/](file:///c:/Data/raw) 통합과학1·2 기출 약 1,124문항, [fewshot/main/](file:///c:/Data/fewshot/main) 핵심 도판 16종(`01`~`16`) 직접 시각 검수.
- **자원 제약**: 추가 현금 지출 없음 — Antigravity Pro 2계정, Gemini Pro 2계정(Colab 200 CCU×2, GCP \$10×2 + 신규 크레딧 \$300×2), 로컬 CPU(Intel Iris Xe).
- **제외 범위**: `docs/spec.md`·`Readme.md` 수정, 구현 코드 작성, 이미지 생성 모델 선정/구동, V2 아키텍처 조기 확정.

---

## 2. RQ1: 과학 도판의 일관·정밀 텍스트/코드 묘사 프로토콜 문헌 종합

### 2.1 단일 만능 프로토콜의 부재와 3계층 프로토콜 스펙트럼

학술·실무 문헌을 종합하면, 모든 과학 도판(표, 다중 Y축 시계열, 등치선 지도, 일기도 기호, 3D 실험 장치, 입자 모형, 스펙트럼, 실사 사진)을 단일 포맷으로 무손실 직렬화하는 범용 프로토콜은 존재하지 않는다. 대신 문헌은 **목적과 도판 구조에 따른 3계층 스펙트럼**을 형성한다.

#### Layer 1: 접근성 및 의미 계층 묘사 표준 (Grey Literature + HCI 학술)
- **W3C WAI Complex Images Tutorial** ([w3.org/WAI/tutorials/images/complex](https://www.w3.org/WAI/tutorials/images/complex)): WCAG 1.1.1(Non-Text Content) 및 1.3.2(Meaningful Sequence)에 근거하여 복잡한 차트·다이어그램·지도를 **① 짧은 식별 요약(`alt`) + ② 상세 구조·데이터 등가물(Long Description / HTML `<table>`)**의 2단 구조로 제공할 것을 규정한다.
- **Benetech DIAGRAM Center / NCAM Guidelines & Poet** ([diagramcenter.org](http://diagramcenter.org), [poet.bornaccessible.org](https://poet.bornaccessible.org/)): STEM 도판 묘사의 3대 원칙을 제시한다.
  1. **장식/필수 분리(When to Describe)**: 추론에 불필요한 장식 이미지는 배제하고 필수 정보만 기술한다.
  2. **Drill-Down 계층화**: 전체 유형·핵심 요약을 먼저 제시한 뒤, 축·단위·데이터 표·공간 경로(위→아래, 왼→오른, 반응 경로)를 세부 전개한다.
  3. **객관성(Objectivity)**: 학습자 대신 해석·정답을 단정하지 않고 관찰 가능한 시각 사실만 기술한다.
- **Lundgard & Satyanarayan (2022) 4단계 의미 모델** ([arXiv:2110.04406](https://arxiv.org/abs/2110.04406)): 자연어 차트 묘사를 **Level 1**(시각 인코딩·축·범례 등 구성 속성), **Level 2**(극값·상관·정확한 수치 등 통계 관계), **Level 3**(전반적 추세·주기·이상치 등 지각적 패턴), **Level 4**(도메인·현실 세계 해석)로 분류한다. 과학 시험 문항 생성 맥락에서는 **L1+L2(정량 제약)와 객관적 L3(시각 패턴)의 결합이 적합**하며, L4는 문항 정답을 직접 누출할 위험이 있어 분리 관리해야 한다.

#### Layer 2: 선언형 시각화·도메인 코드 및 구조화 다이어그램 DSL
- **선언형 통계 차트 문법 — Vega-Lite** (Satyanarayan et al., 2017; [DOI:10.1109/TVCG.2016.2599030](https://doi.org/10.1109/TVCG.2016.2599030)): 데이터 테이블과 시각 인코딩 채널(`x`, `y`, `color`, `size` 등)을 JSON 명세로 분리해 재현성과 일관성을 보장한다. 다만 다중 독립 Y축(3중 Y축)이나 비정형 과학 주석에는 `Matplotlib` 등 명령형/혼합형 플로팅 코드가 실무적으로 더 넓게 쓰인다.
- **기상·지구과학 도메인 표준 — Unidata MetPy `StationPlot` & WMO-No. 306/485** ([MetPy StationPlot API](https://unidata.github.io/MetPy/latest/api/generated/metpy.plots.StationPlot.html), [Station Plot Gallery](https://unidata.github.io/MetPy/latest/gallery/Station_Plot.html)): 일기도의 운량 원, 풍향·풍속 깃(wind barbs), 기온, 기압(3자리 축약), 현재 일기 기호는 자유 텍스트가 아닌 **WMO 표준 부호 스키마**로 매개변수화할 때 완전한 정보 보존이 가능하다.
- **수리·과학 다이어그램 DSL 및 구조화 플래닝**:
  - **Penrose** (Ye et al., SIGGRAPH 2020; [DOI:10.1145/3386569.3392375](https://doi.org/10.1145/3386569.3392375)): 도메인/내용(Substance)과 스타일(Style)을 분리하고 제약 조건 만족(constraint satisfaction)으로 기하 다이어그램을 렌더링한다.
  - **DeTikZify** ([arXiv:2405.15306](https://arxiv.org/abs/2405.15306)): 과학 도판과 스케치로부터 LaTeX `TikZ` 그래픽 프로그램을 합성(DaTikZv2 36만+ 쌍 및 MCTS 추론 정제).
  - **Plot2Code** ([arXiv:2405.07990](https://arxiv.org/abs/2405.07990)) & **ChartMimic** ([arXiv:2406.09961](https://arxiv.org/abs/2406.09961)): 과학 플롯을 실행 가능한 Python(`matplotlib`) 코드로 역번역하는 대표 벤치마크(ChartMimic은 4,800개 도판-지시-코드 삼중쌍, 18개 기본·4개 고급 유형 포함).
  - **DiagrammerGPT** ([arXiv:2310.12128](https://arxiv.org/abs/2310.12128)) & **AutoFigure** ([arXiv:2602.03828](https://arxiv.org/abs/2602.03828)): 엔티티·라벨·관계·2D 바운딩 박스 레이아웃을 먼저 구조화 플래닝한 뒤 편집 가능한 벡터(SVG/XML)로 생성·교정하는 2단계 패러다임을 제시한다.

#### Layer 3: 문헌에서 실증된 실패 모드와 구조적 한계
- **차트-표 단발 추출의 한계 (`DePlot` [arXiv:2212.10505](https://arxiv.org/abs/2212.10505), `ChartX` [arXiv:2402.12185](https://arxiv.org/abs/2402.12185), `CharXiv` [arXiv:2406.18521](https://arxiv.org/abs/2406.18521))**: 템플릿 차트를 넘어 실제 논문·시험의 고밀도·다중 패널 차트로 가면 ① 겹친 마커·다중 Y축에서의 **좌표/축 오매핑**, ② 눈금 배율($10^n$)·범례 **OCR 오독**, ③ 급격한 변곡점·이상치를 사전학습 기대로 뭉개는 **추세 평활화 편향(trend smoothing bias)**, ④ 중간 데이터 누락 및 **수치 환각(hallucination)**이 빈발한다.
- **VLM의 저수준 기하·공간 지각 맹점 (`BlindTest` [arXiv:2407.06581](https://arxiv.org/abs/2407.06581), `VisOnlyQA` [arXiv:2412.00947](https://arxiv.org/abs/2412.00947))**: `BlindTest`는 선 교차, 원 겹침, 개수 세기 등에서 비전 인코더에는 정보가 존재함에도 디코더가 이를 정확한 텍스트 토큰으로 변환하지 못함을 보였고, `VisOnlyQA`는 20여 개 최신 VLM이 도형·각도·크기·화학 구조 등 순수 기하 지각에서 무작위 수준(~51–54%, 인간 ~93.5%+)에 머물며 **Chain-of-Thought(CoT)로도 개선되지 않음**을 보고했다.
- **직접 이미지-SVG 생성의 한계 (`StarVector` [arXiv:2312.11556](https://arxiv.org/abs/2312.11556), `OmniSVG` [arXiv:2504.06263](https://arxiv.org/abs/2504.06263))**: 아이콘·단순 일러스트와 달리 고밀도 과학 다이어그램·실사 이미지에서는 컨텍스트 창 초과(태그 미완결), 텍스트/수식 정렬 붕괴, 화살표 앵커 이탈(floating connectors), 직선·축 왜곡, 픽셀-프리미티브 변환 손실이 발생한다.

### 2.2 프로토콜 유형별 비교 요약

| 프로토콜 / 표준 | 문헌 구분 | 강점 도판 유형 | 핵심 실패 모드 / 한계 | 출처 |
|---|---|---|---|---|
| **W3C WAI Complex Images + DIAGRAM Center** | Grey (접근성 표준) | 표, 정량 그래프, 개념 구분이 명확한 실험/생물 도판 | 공간 배치·기하 각도 등 비텍스트적 미세 위상 재현에는 불충분 | [W3C WAI](https://www.w3.org/WAI/tutorials/images/complex), [DIAGRAM](http://diagramcenter.org) |
| **4-Level Semantic Model** (L1–L4) | Academic (IEEE TVCG) | 서술형·구조화 캡션 표준화 | 시험 문항에서 L4 포함 시 정답 누출; 정밀 좌표 재현에는 L1/L2 정량화 필수 | [arXiv:2110.04406](https://arxiv.org/abs/2110.04406) |
| **Vega-Lite / Python Matplotlib** | Grey + Academic | 이중/다중 Y축 시계열, 막대, 산점도, 원그래프, 스펙트럼 | 다중 독립 축(3중 Y축)·불규칙 축 라벨의 단일 스키마 수용성 한계 | [DOI:10.1109/TVCG.2016.2599030](https://doi.org/10.1109/TVCG.2016.2599030), [arXiv:2406.09961](https://arxiv.org/abs/2406.09961) |
| **MetPy / WMO Station Model** | Grey (기상 표준) | 일기도 등압선·전선, WMO 일기 기호(운량·풍향깃·기압) | 저해상도 래스터 이미지에서 역추출 시 1px 오독으로 풍속/일기기호 오판 | [MetPy StationPlot](https://unidata.github.io/MetPy/latest/api/generated/metpy.plots.StationPlot.html) |
| **TikZ / Penrose / SVG+Layout Plan** | Academic | 2D 역학/실험 도식, 입자 모형, 판 경계 벡터도, DNA 모형 | 3D 원근·음영(`07`), 실사 사진(`15`), 만화 일러스트(`16`)에서 코드 복잡도 폭증 및 붕괴 | [arXiv:2405.15306](https://arxiv.org/abs/2405.15306), [arXiv:2310.12128](https://arxiv.org/abs/2310.12128), [arXiv:2602.03828](https://arxiv.org/abs/2602.03828) |
| **DePlot / 직접 VLM 추출** | Academic | 단순 단일 차트 표 변환 | 다중 패널·고밀도 산점도·기하 각도에서 수치 환각·추세 평활화·지각 맹점 | [arXiv:2212.10505](https://arxiv.org/abs/2212.10505), [arXiv:2406.18521](https://arxiv.org/abs/2406.18521), [arXiv:2412.00947](https://arxiv.org/abs/2412.00947) |

---

## 3. `fewshot/main/` 16종 기출 도판 개별 평가 (`01`~`16`)

### 3.1 정보 동등성 4단계 분류 기준

- **Tier 1 (완전/준완전 동등, ≥95%)**: 텍스트·구조화 JSON·선언형 코드만으로 문항 풀이에 필요한 모든 시각·수치·기하 정보가 무손실 보존 및 재렌더링 가능 (`01`, `08`, `09`, `10`, `13`).
- **Tier 2 (조건부 동등)**: 선언형 코드(`Matplotlib`/`MetPy`/`SVG`)로 원본과 동등하게 렌더링 가능하나, **원본 이미지로부터 핵심 수치·변곡점·각도·기호를 오차 없이 추출하는 상류 과정**이 성패를 좌우함 (`02`, `03`, `05`, `06`, `11`, `12`, `14`).
- **Tier 3 (부분 동등)**: 추론에 필요한 핵심 관계는 텍스트·코드로 요약 가능하나, **연속 2D 공간장(등치선)·고밀도 중첩 점·3D 입체 원근**을 순수 코드로 무손실 복원·검증하기 어려움 (`04`, `07`).
- **Tier 4 (추론 동등·시각 비동등)**: 정답 추론에 필요한 정보는 표·수치 흐름·말풍선 텍스트에 100% 담겨 있으나, **실사 사진·클립아트·자동차/인물 일러스트**는 순수 텍스트/코드로 시각적 동등 재현이 불가능(장식·맥락 또는 사전 에셋 영역) (`15`, `16`).

### 3.2 16종 종합 평가 매트릭스

| ID & 파일명 | 실제 시각적 특징 (직접 검수) | ① 적용 가능한 표현 프로토콜 | ② 예상 정보 손실·실패 모드 | ③ 텍스트/코드 동등 보존 가능성 |
|---|---|---|---|---|
| `01_table_power_plants.png` | 발전소 A·B·C의 발전 방식·에너지 변환 효율 설명을 담은 3열×4행 텍스트·수치 표 | W3C HTML `<table>` / Markdown Table / JSON 스키마 | 단위(`MJ`, `kJ`, `J`, `g`, `kg`) OCR 오독 외 구조적 손실 없음 | **Tier 1 — 완전 동등 (100%)** |
| `02_dual_yaxis_3panel_line.png` | 탐구 박스 내 3패널(`Y년`, `Y+1년`, `Y+2년`): 앞 2개는 이중 Y축(기온 °C+15°C 점선 vs 개체수), 마지막은 기온 단독, 월별 불규칙 주차(4~5주) | Vega-Lite / Matplotlib 다중 패널 JSON 스키마 + 핵심 임계점(최저기온 15°C 도달 주차 vs 개체수 발생 시작) 명시적 제약 | `DePlot`·`CharXiv`식 다중 패널 축 혼선, `15°C` 교차 주차 1주 어긋남 시 정답 반전 | **Tier 2 — 조건부 동등** (수치·교차점 제약 정확 추출 시) |
| `03_typhoon_4var_timeseries.png` | 공유 시간축(`t1`~`t7`) 위 상단 **3중 Y축**(풍향 이산 점 N-E-S-W-N, 풍속 m/s 실선, 기압 hPa 점선) + 하단 강수량 막대 | Matplotlib 다중 축(twinx) JSON/코드 명세 + `t3` 극대·`t4` 태풍의 눈(최저기압·풍속 급감·풍향 급변) 제약 | 3중 Y축 범례-곡선 오매핑, `t4` 풍향 점프(동풍계열→서풍계열) 평활화 오류 | **Tier 2 — 조건부 동등** (극값·풍향 전이 정확 시) |
| `04_isoline_map_polar_scatter.jpg` | 2×2 표(`D1` vs `D2`): `(가)` 한반도 강수량 등치선/음영 지도(0, 30, 150 mm, 지점 A), `(나)` 극좌표 풍향 빈도 산점도(20, 40%, 원점 부근 고밀도 점) | 지도: GeoJSON/Cartopy 등치선 + 정성 구배(L1–L3); 극좌표: `(θ, r)` 점 리스트 JSON | 연속 등치선 경계 손실, `(나)` 원점 부근 겹친 점 개수·사분면 분포 누락(`BlindTest`/`CharXiv` 겹침 맹점) | **Tier 3 — 부분 동등** (연속 공간장·고밀도 점 손실 위험) |
| `05_track_map_polar_vector.jpg` | `(가)` 위경도 지도(30°–40°N, 120°–140°E) 위 태풍 다나스 경로(`T1, T2, T3, × 소멸`), `(나)` 극좌표 풍향·풍속(5~20 m/s) 3점 `T1, T2, T3` | Cartopy 위경도 경로 JSON + 극좌표 `(θ, r)` 튜플 + 회전 방향(시계 반대) 기하 제약 | `VisOnlyQA` 각도 맹점: `T1`과 `T3` 사잇각(≠180°)이나 시계/반시계 회전 순서 왜곡 시 선지 ㄱ·ㄴ 오판 | **Tier 2 — 조건부 동등** (3점 각도·회전 순서 정확 시) |
| `06_synoptic_weather_symbols.png` | 2문항 병렬 저해상도 스캔: 좌(`06`) 등압선(996–1004 hPa)·한랭/온난전선+3D 사선 풍향계; 우(`08`) 3개 WMO 일기기호(운량·풍향깃·기온·기압 023/006/984·일기) | MetPy `StationPlot` / WMO-No. 306/485 구조화 JSON + 전선·등압선 폴리라인 명세 | 저해상도 스캔에서 운량·풍향 깃 방향·소나기 기호 1px 오독 시 정답 전면 붕괴; 3D 풍향계 사선 각도 추출 취약 | **Tier 2 — 조건부 동등** (WMO 코드화 시 100%, 추출 난이도 상) |
| `07_3d_physics_apparatus.png` | 3D 입체 전자기 유도 실험도: 자석 1개(A)·고무줄 2개 묶음(B)·3개 삼각 묶음(C), N극 아래, 높이 `h`, 코일 중심축 낙하, `전류 센서 mA` | DIAGRAM Center 계층 서술(변인 통제·연결 토폴로지) + TikZ/SVG 도식화(3D→2.5D/2D 단순화) | 3D 원근·자석 묶음 개수·악어클립 배선의 순수 코드 정밀 복원 불가(`StarVector`/`DeTikZify` 3D 한계) | **Tier 3 — 부분 동등** (기능·변인은 보존, 3D 시각 재현 취약) |
| `08_ion_particle_inline_symbols.png` | 문두·보기 인라인 기호(`○`, `■`, `▲`) + 반응 전/후 비커(전: 밝은 원 6, 어두운 사각형 3 / 후: 밝은 원 6, 어두운 삼각형 2) | 입자 종별 정수 카운트 + 기호-음영 매핑 JSON + SVG/TikZ 결정론적 배치 | 이온 개수 1개 누락 또는 인라인 기호 매핑(`○/■/▲`) 불일치 외 정보 손실 없음 | **Tier 1 — 완전 동등 (100%)** |
| `09_pie_and_spectrum_lines.png` | `(가)` 원그래프(ㄱ 74%, ㄴ 24%, 기타 2%); `(나)` 400–700 nm 공통축 위 `별 S` 흡수선(~15–16개), `ㄱ`(4개)·`ㄴ`(6개) 방출선 수직 정렬 | Vega-Lite/Matplotlib 원그래프 + 파장(nm) 배열 JSON(`별 S`, `ㄱ`, `ㄴ` 각 선 위치 + `S \ (ㄱ∪ㄴ)` 차집합 제약) | 픽셀→nm 변환 오차로 `별 S` 선과 `ㄱ`/`ㄴ` 선의 수직 정렬 어긋남, `별 S` 고유선 누락 시 ㄷ 선지 붕괴 | **Tier 1 — 준완전 동등** (파장 배열 정합 시) |
| `10_tectonic_cross_section_vectors.png` | *(주의: 파일명은 cross_section이나 실제는 **방위표가 있는 평면도**)* `해양판 A`, `해양판 B`, `대륙판 C` 구획, 경계 `ㄱ, ㄴ`, 동쪽 화살표 3개씩 길이 차등($v_B > v_A > v_C$) | 2D 평면 구획 + 상대 속도 벡터 크기 비율(`v_B > v_A > v_C`, 방향 East) JSON + SVG/TikZ | 단면도(cross-section)로 오인할 메타데이터 위험 외에는 기하·물리 정보 100% 보존 | **Tier 1 — 완전 동등 (100%)** |
| `11_weather_station_timeseries.png` | 3년(`Y`~`Y+2`) 월평균 **3중 Y축** 시계열(좌: 기온 -5~35°C 굵은 실선, 우내: 기압 1000~1030 hPa 가는 실선, 우외: 상대습도 35~80% 점선) + 음영 `A`, `B` | Matplotlib 다중 축 JSON/코드 + 구간 `A`/`B` 내 습도 변동폭·기온-기압 역위상 관계 제약 | 3개 선 교차 구간에서 시리즈 혼동(`CharXiv`), 지시선 라벨 겹침 | **Tier 2 — 조건부 동등** (3계열 분리 추출 시) |
| `12_collision_apparatus_impulse_graph.png` | `(가)` 2D 측면 충돌 실험도(안전모+마네킹+힘 센서, 레일, $v_0$, 벽); `(나)` 힘-시간 그래프 3곡선 A·B(점선, 정점 $t_1$)·C — 동일 면적(충격량) | `(가)` DiagrammerGPT식 레이아웃+SVG/TikZ; `(나)` 적분 면적 동일 제약 파라메트릭 함수 JSON/Matplotlib | `(나)` 3곡선 면적 불일치 시 물리 모순; `(가)` 마네킹 세부 일러스트는 단순 도식 치환 필요 | **Tier 2 — 조건부 동등** (면적 제약+기능 도식) |
| `13_dna_double_helix_and_table.png` | 좌측 표 내 기하 아이콘 임베딩(오각형=당 63, 원=인산 58, 퍼즐 염기 A 15/C 13/G 25/T 20, 결합선 500) + 우측 DNA 모형 X(역평행 사다리, 물결 생략선) | 구조화 표 JSON + 염기쌍 상보성 규칙 + SVG/TikZ 모듈형 DNA 사다리 명세 | 표 내 아이콘-염기 모양 대응 오류 시 퍼즐 상보성 시각 단서 손실 | **Tier 1 — 준완전 동등** |
| `14_elnino_thermocline_depth_anomaly.png` | **역전 Y축**(깊이 0~200 m) 4년 시계열(`ㄱ` 실선 동태평양, `ㄴ` 점선 서태평양) + 음영 구간 A(엘니뇨: `ㄱ` 하강·`ㄴ` 상승 교차), B(라니냐: `ㄱ` ~5m) | Vega-Lite/Matplotlib(`y.scale.reverse=true`) JSON + 구간 A/B 깊이 역전·근접 제약 | 역전 Y축 부호 오독(`0`이 상단), 구간 A에서 `ㄱ`·`ㄴ` 근접/교차 타이밍 손실 | **Tier 2 — 조건부 동등** (역전 축·구간 제약 시) |
| `15_redox_photos_and_reaction_table.png` | `(가)` 호상철광층 흑백 실사 사진, `(나)` 태양·나무 클립아트, `(다)` 3D 적혈구·헤모글로빈 모식도 + 화학 반응식·열 출입 표 | 추론 핵심: W3C/Markdown 화학 반응식 표; 시각물: DIAGRAM Center 장식/맥락 태깅 + 외부 에셋 참조 | 실사 사진·3D 모식도는 SVG/TikZ로 시각적 재현 불가(`StarVector`/`OmniSVG` 한계) | **Tier 4 — 추론 동등(표 100%) · 시각 비동등** |
| `16_energy_flow_diagram_dialogue.png` | 모니터 내 내연기관($100E_0 \to 79/1/20$)·전기차($25E_0 \to 8/1/16$) Sankey형 에너지 흐름도(자동차 일러스트 중첩) + 학생 A·B·C 만화 대화 | 에너지 수지 Sankey JSON + 대화 발화자-명제 JSON (일러스트는 사전 템플릿/에셋 분리) | 자동차·인물 만화 일러스트의 순수 코드 재현 불가; Sankey 화살표 폭-수치 비례 유지 필요 | **Tier 4 — 추론 동등(수지·대화 100%) · 시각 비동등** |

### 3.3 주요 도판 직접 검수 특이사항

- **파일명과 실제 시각 내용의 불일치 발견 (`10_tectonic_cross_section_vectors.png`)**: 파일명은 `cross_section`(단면도)으로 명명되어 있으나, 실제 이미지는 좌상단에 방위표(북쪽 위)가 표시된 **평면도(top-down plan view)**이다. 판의 경계 `ㄱ`, `ㄴ`과 화살표 길이 비율만으로 발산·수렴 경계를 추론하므로 메타데이터 태깅 시 반드시 시각 검수 결과로 정정해야 한다.
- **선지 판별을 결정짓는 미세 시각 제약 (`05`, `06`, `09`, `14`)**: `05`는 `T1`·`T3`의 각도(180° 아님)와 회전 방향, `06`은 저해상도 일기 기호의 1px 수준 풍속 깃·일기 부호, `09`는 `별 S`에만 존재하는 추가 흡수선의 유무, `14`는 역전 Y축의 상하 방향이 정답을 직접 결정한다. 단순 자연어 요약(L3)만으로는 이러한 제약을 보존할 수 없으며, **정량·기하 어설션(assertion)이 결합된 구조화 명세**가 요구된다.

---

## 4. RQ2: 모달리티 및 모델 분업 분석

### 4.1 `오픈웨이트 A (명세 생성)` + `Antigravity 프론티어 (최종 렌더링·검증)` 분업 구조

#### 타당성 (문헌 근거)
1. **지각-추론/생성 분리(Perceptual & Task Decoupling)의 유효성**: *Perceptual Decoupling* (`arXiv:2506.04559`)과 *Caption This, Reason That* (`arXiv:2505.21538`)은 시각 지각과 고차원 언어·구조 추론을 분리할 때, 백본 언어 모델의 교체·확장성이 높아지고 통합 정렬 병목이 완화됨을 보였다.
2. **소형 오픈웨이트 모델의 구조화 코드/명세 생성 역량**: `TinyChart` (3B, `arXiv:2404.16635`), `ChartCoder` (7B, DeepSeek-Coder-6.7B 기반, `arXiv:2501.06598`), `VisCoder` (3B/7B, Qwen2.5-Coder 기반, `arXiv:2506.03930`)는 3B~7B급 오픈웨이트 모델도 **구조화된 중간 표상(Snippet-of-Thought)이나 실행 가능한 시각화 코드** 생성에 특화 미세조정될 경우 높은 정확도를 달성할 수 있음을 입증했다. 이는 추가 현금 지출 없이 Colab/GCP 크레딧 내에서 `A`를 학습·운용할 수 있는 자원 조건과 부합한다.
3. **프론티어 모델 기반 Closed-Loop Render-and-Verify**: `Visual Self-Refine (VSR)` (`arXiv:2602.16455`), `Seeing is Improving` (`arXiv:2603.22187`), `Chart Specification` (`arXiv:2602.10880`), `Vision-Guided Iterative Refinement` (`arXiv:2604.05839`), `AutoFigure` (`arXiv:2602.03828`)는 모두 **구조화 명세/코드 생성 → 렌더 엔진 컴파일 → 시각적 비평가(Critic)의 오류 피드백 → 수정**의 폐루프가 단발 생성보다 레이아웃 겹침·라벨 탈락·구조 오류를 크게 줄임을 보인다. Antigravity 프론티어 모델에 최종 렌더링·시각 검수 역할을 배분하는 것은 이 문헌 흐름과 일치한다.

#### 구조적 한계 및 리스크
1. **프론티어 VLM 검수자의 기하·미세 기호 맹점**: `BlindTest` (`arXiv:2407.06581`)와 `VisOnlyQA` (`arXiv:2412.00947`)에 따르면, 프론티어 VLM조차 교차점·각도·미세 개수(`05`, `06`, `08`, `09`)를 시각적으로 잘못 판정할 수 있다. 따라서 Antigravity의 시각 검수만으로는 불충분하며, **선언형 명세 자체에 대한 결정론적·프로그래매틱 검증(예: `08`의 이온 개수 보존 법칙, `09`의 파장 집합 포함 관계, `12`의 적분 면적 동일성 단위 테스트)을 병행**해야 한다.
2. **상류 과학적 일관성 오류의 전파**: `A`가 생성한 명세 자체가 물리·지구과학적 모순(예: `14`에서 엘니뇨 구간에 동태평양 수온약층이 얕아지는 명세)을 포함하면, Antigravity가 명세를 충실히 렌더링하더라도 오답 문항이 된다.
3. **도판 유형 천장(Tier 3~4)**: `07`(3D 자석 묶음), `15`(실사 사진), `16`(자동차·인물 일러스트)은 순수 코드 렌더링의 한계를 넘는다. 이를 다루려면 해당 유형을 생성 범위에서 제외하거나, 검증된 SVG/이미지 에셋 라이브러리와 결합하는 별도 경로가 필요하다.
4. **반복 정제 루프의 오라클 의존 및 발산 위험**: `arXiv:2606.13156`이 지적하듯, 자기 교정(self-correction) 루프는 명확한 정지 조건과 외부 검증기(verifier) 없이 실행할 경우 오히려 성능을 훼손하거나 비용을 급증시킬 수 있다.

### 4.2 오픈웨이트 `A`의 학습 입력 모달리티 비교: 순수 텍스트-온리 vs VLM 이미지 입력 유지

| 비교 차원 | 선택지 1: 순수 텍스트-온리 `A` | 선택지 2: VLM 이미지 입력 유지 `A` | 문헌 기반 해석 |
|---|---|---|---|
| **~1,124문항 소규모 데이터 효율** | 언어·코드 사전학습 지식을 온전히 활용하며 LoRA/SFT 파라미터 효율이 높음 | 비전-언어 정렬층까지 소규모 데이터로 동시 튜닝 시 과적합·망각 위험 증가 | `VLM-CapCurriculum` 등은 시각 지각 병목이 추론보다 먼저 해결되어야 함을 지적 |
| **상류 전처리(추출) 손실 리스크** | **높음** — PDF/이미지를 텍스트·명세로 바꾸는 상류 단계에서 `02`~`06`, `11`, `14`의 수치·기하 오류가 발생하면 `A`가 이를 교정할 수 없음 | **중간/낮음** — 원본 이미지를 직접 참조 가능하나, 소형 VLM 자체가 `CharXiv`/`VisOnlyQA` 맹점을 겪음 | `DePlot`/`CharXiv`는 단발 추출 오류를, `VisOnlyQA`는 소형/대형 VLM 공통의 기하 맹점을 보고 |
| **학습·추론 컴퓨트 비용** | 이미지 토큰이 없어 시퀀스 길이가 짧고 Colab/GCP 크레딧 내 반복 실험에 유리 | 고해상도 과학 도판은 다수의 비전 토큰을 소모해 메모리·학습 시간 부담 큼 | `TinyChart`가 Visual Token Merging으로 경량화를 시도한 배경과 직결 |
| **추론 시점(Inference) 입력 적합성** | **개념·단원·텍스트 시드 → 신규 문항+도판 명세 생성** 워크플로우에 직접 부합 | **미지의 기출 이미지 입력 → 변형 문항 생성** 워크플로우가 필수일 때만 직접 필요 | 단, 미지 이미지 입력 시에도 **프론티어 VLM 추출 + 텍스트 `A` 생성**의 2단계 대안 존재 |
| **도판 Tier별 적합성** | Tier 1(`01, 08, 09, 10, 13`) 및 정량 명세화된 Tier 2에 매우 적합 | Tier 3(`04, 07`)·Tier 4(`15, 16`) 맥락 참조에는 유리하나, 소형 VLM이 이를 정밀 코드화하기는 어려움 | `ChartCoder`/`VisCoder`는 코드 생성에 특화되어 있으나 실사/3D 도판은 범위 외 |

#### 조건부 판단 요약 (V2 의사결정 기준)
- **텍스트-온리 `A`가 유리한 조건**: 추론 시 `A`가 원본 이미지를 직접 받지 않고 교육과정 성취기준·단원·구조화 시드로부터 **신규 문항과 도판 명세를 생성**하는 경우, ~1,124문항 규모와 크레딧 제약 하에서 학습 안정성·속도 면에서 유리하다. 단, **상류 학습 데이터 구축(기출 PDF/이미지 → 도판 명세 변환)에서 다단계 검증 게이트로 추출 손실을 차단**해야 한다.
- **VLM 입력(또는 2단계 분리)을 검토해야 하는 조건**: 추론 시 `A`에 **미지의 도판 이미지가 직접 입력**되어야 한다면 VLM 입력을 고려할 수 있으나, 문헌(`VisOnlyQA`, `Perceptual Decoupling`)에 따르면 소형 오픈웨이트 VLM을 직접 튜닝하기보다 **고성능 VLM 추출기(예: 프론티어)로 구조화 명세를 뽑고 텍스트-온리 `A`가 변형·생성하는 2단계 분리**가 지각 오류를 줄이는 데 더 유리할 가능성이 높다.

---

## 5. V2 의사결정을 위한 열린 질문 (Open Questions for V2)

본 MLR은 V2 설계를 확정하지 않으며, 다음 4가지 의사결정 항목을 V2에서 데이터·파일럿 실험으로 확정할 것을 제안한다.

1. **추론 시 `A`의 입력 인터페이스 정의**: `A`는 텍스트 시드(성취기준·문항 유형)만 입력받는가, 아니면 참조 도판 이미지까지 입력받는가?
2. **Tier 3–4 도판(`04`, `07`, `15`, `16`) 처리 정책**: V2 생성 범위에서 우선 제외할 것인가, 아니면 사전 제작된 SVG/이미지 에셋 슬롯(템플릿) 방식으로 수용할 것인가?
3. **도판 명세 스키마 표준화 범위**: 16종을 포괄하는 단일 거대 스키마 대신, 도판군별(표/정량 차트/WMO 기상도/2D 기하·입자 도식) 하위 DSL 집합과 공통 메타데이터(L1–L3 요약 + 정량 어설션)로 모듈화할 것인가?
4. **이중 검증 게이트(Spec-Assertion + Visual Critic) 설계**: Antigravity 프론티어 모델의 시각 검수(`Render-and-Verify`)와 결정론적 코드 어설션(단위 테스트)의 역할을 어떻게 분담하고, 정지 조건(max iterations)을 어떻게 설정할 것인가?

---

## 6. 참고문헌 (References)

### Academic Literature (학술 논문 및 벤치마크)
1. Garousi, V., Felderer, M., & Mäntylä, M. V. (2019). *Guidelines for including grey literature and conducting multivocal literature reviews in software engineering*. Information and Software Technology, 106, 101–121. [DOI:10.1016/j.infsof.2018.09.006](https://doi.org/10.1016/j.infsof.2018.09.006) | [arXiv:1707.02553](https://arxiv.org/abs/1707.02553)
2. Lundgard, A., & Satyanarayan, A. (2022). *Accessible Visualization via Natural Language Descriptions: A Four-Level Model of Semantic Content*. IEEE TVCG. [arXiv:2110.04406](https://arxiv.org/abs/2110.04406)
3. Satyanarayan, A., Moritz, D., Wongsuphasawat, K., & Heer, J. (2017). *Vega-Lite: A Grammar of Interactive Graphics*. IEEE TVCG. [DOI:10.1109/TVCG.2016.2599030](https://doi.org/10.1109/TVCG.2016.2599030)
4. Ye, K., Ni, W., Krieger, M., Ma'ayan, D., Wise, J., Aldrich, J., Sunshine, J., & Crane, K. (2020). *Penrose: From Mathematical Notation to Beautiful Diagrams*. ACM SIGGRAPH. [DOI:10.1145/3386569.3392375](https://doi.org/10.1145/3386569.3392375)
5. Liu, F., et al. (2022/2023). *DePlot: One-shot visual language reasoning by plot-to-table translation*. [arXiv:2212.10505](https://arxiv.org/abs/2212.10505)
6. Zala, A., et al. (2023/2024). *DiagrammerGPT: Generating Open-Domain, Open-Platform Diagrams via LLM Planning*. COLM. [arXiv:2310.12128](https://arxiv.org/abs/2310.12128)
7. Rodriguez, J. A., et al. (2023/2024). *StarVector: Generating Scalable Vector Graphics Code from Images and Text*. [arXiv:2312.11556](https://arxiv.org/abs/2312.11556)
8. Xia, R., et al. (2024). *ChartX & ChartVLM: A Versatile Benchmark and Foundation Model for Complicated Chart Reasoning*. [arXiv:2402.12185](https://arxiv.org/abs/2402.12185)
9. Zhang, L., et al. (2024). *TinyChart: Efficient Chart Understanding with Program-of-Thoughts Learning and Visual Token Merging*. [arXiv:2404.16635](https://arxiv.org/abs/2404.16635)
10. Wu, C., et al. (2024). *Plot2Code: A Comprehensive Benchmark for Evaluating Multi-modal Large Language Models in Code Generation from Scientific Plots*. [arXiv:2405.07990](https://arxiv.org/abs/2405.07990)
11. Belouadi, J., et al. (2024). *DeTikZify: Synthesizing Graphics Programs for Scientific Figures and Sketches with TikZ*. [arXiv:2405.15306](https://arxiv.org/abs/2405.15306)
12. Yang, C., et al. (2024). *ChartMimic: Evaluating LMM's Cross-Modal Reasoning Capability via Chart-to-Code Generation*. [arXiv:2406.09961](https://arxiv.org/abs/2406.09961)
13. Wang, Z., et al. (2024). *CharXiv: Charting Gaps in Realistic Chart Understanding in Multimodal LLMs*. [arXiv:2406.18521](https://arxiv.org/abs/2406.18521)
14. Rahmanzadehgervi, P., Bolton, L., Taesiri, M. R., & Nguyen, A. T. (2024). *Vision Language Models are Blind: Failing to Translate Detailed Visual Features into Words*. [arXiv:2407.06581](https://arxiv.org/abs/2407.06581)
15. PSU NLP Group (2024/2025). *VisOnlyQA: Large Vision Language Models Still Struggle with Visual Perception of Geometric Information*. [arXiv:2412.00947](https://arxiv.org/abs/2412.00947)
16. *ChartCoder: Advancing Multimodal Large Language Model for Chart-to-Code Generation* (2025). [arXiv:2501.06598](https://arxiv.org/abs/2501.06598)
17. *OmniSVG: A Unified Scalable Vector Graphics Generation Model* (2025). [arXiv:2504.06263](https://arxiv.org/abs/2504.06263)
18. *Caption This, Reason That: VLMs Caught in the Middle* (2025). [arXiv:2505.21538](https://arxiv.org/abs/2505.21538)
19. *VisCoder: Fine-Tuning LLMs for Executable Python Visualization Code Generation* (2025). [arXiv:2506.03930](https://arxiv.org/abs/2506.03930)
20. *Perceptual Decoupling for Scalable Multi-modal Reasoning via Reward-Optimized Captioning* (2025). [arXiv:2506.04559](https://arxiv.org/abs/2506.04559)
21. *AutoFigure: Generating and Refining Publication-Ready Scientific Illustrations* (ICLR). [arXiv:2602.03828](https://arxiv.org/abs/2602.03828)
22. He, M., et al. (2026). *Chart Specification: Structural Representations for Incentivizing VLM Reasoning in Chart-to-Code Generation*. [arXiv:2602.10880](https://arxiv.org/abs/2602.10880)
23. Li, J., et al. (2026). *Visual Self-Refine (VSR): A Pixel-Guided Paradigm for Accurate Chart Parsing* (ICLR). [arXiv:2602.16455](https://arxiv.org/abs/2602.16455)
24. Guo, J., et al. (2026). *Seeing is Improving: Visual Feedback for Iterative Text Layout Refinement* (CVPR). [arXiv:2603.22187](https://arxiv.org/abs/2603.22187)
25. *Vision-Guided Iterative Refinement for Frontend Code Generation* (ICLR Workshop). [arXiv:2604.05839](https://arxiv.org/abs/2604.05839)
26. *Honest-Trajectory Evaluation / Self-Correction Critique* (2026). [arXiv:2606.13156](https://arxiv.org/abs/2606.13156)

### Grey Literature & Technical Standards (접근성 표준 및 도메인 명세)
27. W3C Web Accessibility Initiative (WAI). *Complex Images — Web Accessibility Tutorials* (WCAG 1.1.1 / 1.3.2). [https://www.w3.org/WAI/tutorials/images/complex](https://www.w3.org/WAI/tutorials/images/complex)
28. Benetech / DIAGRAM Center (with WGBH/NCAM). *Image Description Guidelines for STEM & Poet Training Tool*. [http://diagramcenter.org](http://diagramcenter.org) | [https://poet.bornaccessible.org/](https://poet.bornaccessible.org/)
29. Unidata MetPy Documentation. *StationPlot & WMO Synoptic Weather Symbols (WMO-No. 306/485)*. [StationPlot API](https://unidata.github.io/MetPy/latest/api/generated/metpy.plots.StationPlot.html) | [Station Plot Gallery](https://unidata.github.io/MetPy/latest/gallery/Station_Plot.html)
