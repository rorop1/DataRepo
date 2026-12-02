# 통합과학1·2 문항 생성기 Data 워크스페이스 안내 (TOC)

2022 개정 교육과정 통합과학1·2 문항 생성기 프로젝트의 원본(`raw`) 및 가공(`processed`) 데이터 디렉토리 구조입니다.  
*(상세 파이프라인과 V1~V4 로드맵은 `guide.md`, 확정된 의도·제약·로드맵 One-Pager는 `docs/ideas/promptcot2-em-prep.md` 참고)*

## 프로젝트 의도·자원·제약 및 작업 위계 (`[sorry]`)

- **핵심 목표**: `PromptCoT2.0.pdf` 기반 통합과학 문항 출제 로컬 모델 학습 (**EM 단계까지**). 비전 모델이 읽기 쉽고 로컬 모델이 출력하기도 쉽도록, 텍스트·서식·폰트(`hwp_format/`)·SVG 우선으로 이미지 영역과 입출력 토큰을 최소화한다. *(현실 사진은 1차 생성 Out of Scope / `[PHOTO_SLOT: 캡션]` 플레이스홀더 격리)*
- **데이터 & 자원/예산**:
  - **기출 모수**: 총 ~1,124문항 (기존 287문항 + 추가 기출 837문항)
  - **로컬 환경**: Intel Iris Xe 내장 그래픽 노트북 (전처리·분류 CPU 구동)
  - **클라우드 예산**: Gemini Pro 2계정 (Colab 200 CCU×2 [90일], GCP $10×2 [12개월]) + GCP 신규 크레딧 $300×2 [90일] — **추가 지출 없음**
- **MLR 3개 리포트 핵심 채택 3원칙** *(over-engineering 배제)*:
  1. **경량 분리 + DPI 기준** *(Track A)*: MinerU/Surya 대신 `DocLayout-YOLO` 사용, 필요 시 raw PDF에서 200~300 DPI 재추출.
  2. **타이트 여백 크롭 + WebP/컬러 보존** *(Track B1)*: 4~8px 마진 타이트 크롭, 무손실 PNG 또는 고품질 WebP(≥0.3 bpp), 색상 필수 도식 RGB 유지.
  3. **원시 OCR 덤프 금지 + 하이브리드 치환** *(Track B1)*: `hwp_format/` 폰트·SVG 자산을 활용해 텍스트·서식·SVG로 치환하고 복잡 그림만 래스터 분리.
- **Out of Scope 위계 (`[sorry]`)**:
  - **`[sorry1]` (다음 세션 1순위)**: 기출문제 파싱 + `DocLayout-YOLO`/OpenCV 3구간(`vectorize`/`keep_raster`/`uncertain`) 분리·크롭 + 20~30문항 골든 샘플 품질 검증
  - **`[sorry2]` (후순위)**: 루브릭(`raw/02_reference/rubric`) 및 교과서(`raw/02_reference/textbooks`) 파싱
  - **1차/영구 Out of Scope**: PromptCoT 2.0 EM 이후 단계(RL 등), 현실 사진(은하 등) 가상 이미지 생성, 무거운 파싱 스위트(MinerU/Surya), 1차 전처리 자동 LLM API 호출

## 디렉토리 구조 (TOC)

```text
C:\Data/
├── Readme.md                               # 현재 문서: 전체 워크스페이스 목차(TOC), 의도·자원·[sorry] 위계 요약
├── guide.md                                # 파이프라인 가이드 (V1·V2 완료 · V2.5~V4 로드맵)
├── PromptCoT2.0.pdf                        # 문항 출제 로컬 모델 학습 참고 논문 (EM 단계 목표)
├── report_a_dataset_parsing_mlr.md         # Track A 문헌 리뷰 (핵심 경량 원칙만 선별 참고)
├── report_b1_training_representation_opt_mlr.md  # Track B1 문헌 리뷰 (핵심 전처리·하이브리드 원칙 참고)
├── report_b2_inference_agentic_vision_mlr.md     # Track B2 문헌 리뷰 (참고)
├── docs/
│   └── ideas/
│       └── promptcot2-em-prep.md           # 확정된 Draft A One-Pager (의도·제약·가정·[sorry] 위계 상세)
│
├── hwp_format/                             # 평가원 과탐 HWP 양식·폰트·변환 자산
│   ├── item_font_guide.md                  # 문항 본문 전용 폰트·타이포그래피 가이드
│   ├── chrome_font_ref.md                  # 문항 외 부위(표지·머리말·쪽번호 등) 참고 문서
│   ├── hft to ttf/                         # HFT → TTF/SVG 병합 변환본 (ttf/ 13종, svg/ 13종, conversion_stats.json, hft rendering_differences_report.md)
│   ├── nonhft font file/                   # 원본 TTF/SVG (ttf/ 5종: HYHWPEQ.TTF, batang.ttf 등, svg/ 5종)
│   └── raw/                                # 2021 6월 물리학Ⅰ·화학Ⅱ HWP/PDF 및 chem2_2021_06_crops/ (q01~q20.png, manifest.json)
│
├── raw/                                    # [읽기 전용] 원본 데이터 (절대 수정 금지)
│   ├── 01_Main Sample/                     # V2-2 완료(37문항): 2028 수능 통합과학 예시문항 통합본 (상세: 01_Main Sample/Readme.md)
│   │   ├── Readme.md
│   │   ├── 2028학년도_수능_예시문항_평가원_통합과학_문제지.pdf   (25문항, 6p)
│   │   ├── 2028학년도_수능_예시문항_평가원_통합과학_정답표.pdf   (정답·배점표, 1p)
│   │   ├── 2028예시문항안내자료집_최종.1.1.pdf                  (대표 8문항 + 25문항 성취기준 매핑, 21p)
│   │   ├── [붙임] 2028 ... 예시문항 안내_★.2.pdf                (개편안 시안 12문항, 33p)
│   │   └── ATLAS_통합과학_예시문항_분석서 (2).pdf               (사설 분석서, 이미지 기반 7p)
│   │
│   ├── 02_reference/                       # 교육과정·교과서 기준 자료
│   │   ├── rubric/                         # 2022 개정 교육과정 및 성취수준 PDF (V1 소스 / V2-3 보류 공식 예시평가도구)
│   │   └── textbooks/                      # 비상교육 통합과학1·2 교사용 교과서 및 지도서
│   │
│   ├── 03_mocks_2022/                      # V2-3 완료(250문항): 2022 개정 교육과정 전국연합학력평가 (문제지·해설지)
│   │   ├── g1_2025/                        # 2025 고1 (6·9·10월)
│   │   ├── g1_2026/                        # 2026 고1 (6·9·10월)
│   │   └── g2_2026/                        # 2026 고2 (3·6·9·10월)
│   │
│   └── 통합과학 선별 기출 문제집 검토 반영판 (1부, 2부).pdf
│
├── processed/                              # 가공·추출 산출물
│   ├── rubric/
│   │   ├── v1/                             # V1 완료: domains.json(6), standards.json(31), extract_v1.py
│   │   └── v2/                             # V2 완료: v2_2_kice_2028_samples.json(37), v2_3_mocks_2022.json(250), v2_3_standard_tags.json, extract_v2_2.py, extract_v2_3.py
│   ├── images/                             # 문항별 크롭 이미지 287장 (학평 250 + 2028 예시문항 25 + 추가 예시문항 12)
│   ├── figures/                            # 그림·도표 자산 (통합과학 exampe figures/ 319개)
│   ├── db/                                 # questions.db (기존 SQLite DB)
│   └── cache/                              # 임시/캐시 파일
│
└── unused/                                 # 미사용·보관 자산 (과학탐구실험1·2 교과서·지도서, 04_legacy_kice_10yr/, kice_science_figures/, font svg outputs/, font svg work/, unused_raw_fonts/, crop_guide.py, cropguide-사진화질은주의해야.md, 평가원 과탐 양식.hwp 등)
```

## 폴더별 간단 설명

- **`hwp_format/`**: 평가원 과탐 HWP 문항 양식(`raw/`), HFT→TTF/SVG 병합 변환 폰트(`hft to ttf/`), 원본 TTF/SVG(`nonhft font file/`), 그리고 문항·시험지 폰트 가이드(`item_font_guide.md`, `chrome_font_ref.md`)가 모여 있습니다.
- **`raw/`**: 모든 원본 PDF 보관 폴더입니다. 파이프라인 실행 시 읽기 전용으로만 접근하며 원본은 수정하지 않습니다.
  - **`01_Main Sample/`**: V2-2 JSON화 완료(총 37문항). 평가원 공식 예시문항 25문항 + 개편안 시안 12문항과 정답표·부록 매핑표가 모여 있습니다.
  - **`02_reference/`**: 교육과정 성취기준(`rubric/`) 및 비상교육 교과서·지도서(`textbooks/`)가 들어 있습니다.
  - **`03_mocks_2022/`**: V2-3 JSON화 완료(250문항)된 2022 개정 교육과정 전국연합학력평가 문제지·해설지 폴더입니다.
- **`processed/`**: 스크립트로 추출·가공한 JSON(`rubric/v1`, `rubric/v2`), 크롭 이미지(`images/` 287장), 도표 자산(`figures/`), DB(`db/questions.db`) 등이 저장됩니다.
  - **`images/`**에는 학평 250문항 + 2028 예시문항 25문항 + 추가 예시문항 12문항(총 287장)이 저장되어 JSON과 연결됩니다.
- **`unused/`**: 프로젝트 범위에서 제외된 과학탐구실험1·2 교과서·지도서, 이동된 기존 평가원 기출(`04_legacy_kice_10yr/`, `kice_science_figures/`), 구형/미사용 폰트(`unused_raw_fonts/`), 폰트 SVG 추출·PUA 매핑 작업물(`font svg outputs/`, `font svg work/`), 크롭 가이드 및 양식 HWP 등을 보관합니다.
