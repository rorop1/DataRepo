# 통합과학 문항 생성기 — 경량 멀티모달 전처리 및 PromptCoT 2.0 EM 로드맵

## Problem Statement
한정된 예산(노트북 CPU + Colab 200 CCU×2 + GCP 크레딧 $300×2 / $10×2) 안에서,
평가원 통합과학 기출(~1,124문항: 기존 287 + 추가 기출 837)의 이미지 영역과 입출력 토큰을 최소화(텍스트·서식·SVG 우선)하여
비전 모델이 읽기 쉽고 PromptCoT 2.0 EM 단계 로컬 모델이 출력하기도 쉬운 고품질 전처리 기준을 세운다.

## Recommended Direction (Draft A)
- **입출력 포맷**: `텍스트(문항·보기·수식) + 단순 도식 SVG/명세 코드 + 복잡 그림/현실 사진 플레이스홀더(캡션)`
- **로컬 CPU 3구간 분리 파이프라인** (`DocLayout-YOLO` 1차 분리 + OpenCV 정밀 크롭 + 임계값 `T_low`/`T_high` 조절):
  1. `vectorize`: 평가원 단순 도식·그래프·기호 → SVG/구조화 코드 치환 (EM 핵심 학습셋)
  2. `keep_raster`: 현실 사진(은하·현미경 등)·고복잡도 래스터 → 1차 EM 생성 제외(Out of Scope) 또는 `[PHOTO_SLOT: 캡션]` 격리
  3. `uncertain`: 원자 모형 등 경계 케이스 → 임계값 재조정으로 몇 초 내 재분류
- **MLR 3개 리포트 핵심 채택 3원칙** *(over-engineering 배제)*:
  1. **경량 분리 + DPI 기준** *(Track A)*: 무거운 스위트(MinerU/Surya) 대신 `DocLayout-YOLO` 사용, 추출 이미지 불만족 시 raw PDF에서 200~300 DPI 재추출.
  2. **타이트 여백 크롭 + WebP/컬러 보존** *(Track B1)*: 여백 제거(4~8px 마진)로 VLM 정확도 저하(5~18%) 방지, 무손실 PNG 또는 고품질 WebP(≥0.3 bpp) 유지, 색상 필수 도식 RGB 보존.
  3. **원시 OCR 덤프 금지 + 텍스트/서식/SVG 하이브리드 치환** *(Track B1)*: `hwp_format/` 폰트·SVG 자산을 활용해 이미지 영역과 토큰을 최소화.

## Resources & Constraints
- **데이터 풀**: 기존 287문항 + 추가 기출 837문항 (총 ~1,124문항).
- **로컬 환경**: Intel Iris Xe 내장 그래픽 노트북 (전처리·분류는 CPU에서 수 분 내 완료).
- **클라우드 예산**:
  - Gemini Pro 2계정: Colab 200 CCU×2 *(지급일로부터 90일)*, GCP $10 크레딧×2 *(지급일로부터 12개월)*
  - GCP 신규 가입 크레딧: $300×2 *(90일 내 사용)*
  - **추가 현금 지출 없음 원칙.**

## Key Assumptions to Validate
- [ ] **전처리 품질 게이트**: `vectorize` 대상 20~30문항 골든 샘플을 먼저 변환해, EM 학습에 투입 가능한 수준의 SVG/텍스트 일관성이 나오는지 검증.
- [ ] **현실 사진 격리 비율**: 전체 ~1,124문항 중 `keep_raster`(현실 사진 등) 비중이 EM 학습 모수를 크게 깎아먹지 않는지 확인.
- [ ] **로컬 모델 수용력**: Colab CCU / GCP 크레딧 예산 내 로컬 모델이 텍스트+단순 SVG 출력 포맷을 EM 단계에서 안정적으로 수렴시키는지 검증.

## Current Session Scope
- **S1**: 본 의도·자원·제약·MLR 3원칙·`[sorry]` 위계를 `C:\Data\Readme.md`와 본 문서에 기록.
- **S2**: 대용량 파일·30쪽 이상 문서·대량 바이너리(원본 대용량 PDF, 이미지/피겨, 폰트, DB 등)를 제외한 Git 추적(`.gitignore` 정비 및 설정).

## Not Doing / Out of Scope 위계 (`[sorry]`)
- **`[sorry1]` (다음 세션 1순위)**: 기출문제 파싱 + `DocLayout-YOLO`/OpenCV 3구간 분리·크롭 + 20~30문항 골든 샘플 품질 검증 (필요 시 raw PDF 재추출 포함).
- **`[sorry2]` (후순위)**: 루브릭(`raw/02_reference/rubric`) 및 교과서(`raw/02_reference/textbooks`) 파싱.
- **1차/영구 Out of Scope**: PromptCoT 2.0 EM 이후 단계(RL 등), 현실 사진(은하·현미경 등) 가상 이미지 생성, MinerU/Surya 같은 무거운 파싱 스위트, 1차 전처리 단계의 자동 LLM API 호출.
