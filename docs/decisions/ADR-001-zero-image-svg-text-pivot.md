# ADR-001: Zero-Image (0% 픽셀) SVG + Text 단일 표현으로 전환 및 구시대 자산 Archive 격리

## Status
Accepted

## Date
2026-12-03

## Context
초기 저장소(`1c706c1`)는 `DocLayout-YOLO` 3구간 분리(`vectorize` / `keep_raster` / `uncertain`), 래스터 PNG/WebP 크롭, `hwp_format/` 폰트 보존, `[PHOTO_SLOT: 캡션]` 플레이스홀더, 그리고 `processed/` 추출 산출물(JSON, 크롭 이미지, SQLite DB)을 기반으로 하는 하이브리드 파이프라인을 가정하였다.

그러나 이 방향은 구시대 보고서·가공 산출물이 누적되며 Context Rot와 Tunnel Vision을 유발했고, 학습 대상 모델 입출력에 래스터 픽셀 의존성을 남겼다. 학습 대상 비-멀티모달 오픈웨이트 모델 `A`에 이미지 정보 없이 순수 구조화 표현만 전달하기 위해 아키텍처 기준을 재정의할 필요가 있었다.

## Decision
1. **0% 픽셀(Zero-Image) 하드 제약**: 학습 대상 오픈웨이트 모델 `A`의 입출력에서 이미지(래스터/픽셀) 정보를 **0%**로 제거하고, 오직 SVG와 글자 정보만 제공한다.
2. **PDF 원본 기반 `(0, 0)` 통일 좌표계**: `Archive/processed/`의 기존 추출물은 폐기하고 **PDF 원본만 Ground Truth**로 사용한다. 배경색(흰색)은 `0`으로 만들고, 왼쪽 위 문항 번호 위치를 `(0, 0)`으로 둔다. 좌표 측정 기준은 평가원 25문항 시험지(`raw/01_Main Sample/2028학년도_수능_예시문항_평가원_통합과학_문제지.pdf`)로 고정하며, 추가 예시문항 12개는 이 좌표값을 참고해 축적(scale)을 교정한다.
3. **텍스트 표현 단순화**: 글꼴(`hwp_format/`) 정보는 버리고 글자 크기(`size`)와 원본 PDF `bbox (x, y, w, h)`를 유지한다. 서식 차이로 텍스트 길이가 달라져도 원본 `bbox`를 함께 고정해 공간 착시를 보정하며, 화학식은 `_` 없는 최소 ASCII 규칙(예: `H2O`, `Fe2+`, `Cl-`, `->`)을 사용한다.
4. **잔여물 4갈래 분리 및 심볼릭 SVG 단순화**: PDF에서 1차 활자 제거 후 남는 요소를 ① 텍스트박스 내 누락 텍스트, ② 그림 내부 텍스트, ③ 텍스트 줄 내 기호/범례 심볼, ④ 순수 그림으로 분리하고, 최종 순수 그림(사람·동물·은하 등 포함)은 인간 인지도 중심의 심볼릭 SVG로 단순화한다.
5. **구시대 자산 Archive 격리 및 단일 기준서 지정**: `report_*_mlr.md`, `guide.md`, `docs/ideas/promptcot2-em-prep.md`, `hwp_format/`, `processed/`, `raw/02_reference/`, `unused/`를 `/Archive/`(`.gitignore` 대상)로 격리하고, [docs/zero-image-svg-spec.md](file:///c:/Data/docs/zero-image-svg-spec.md)를 단일 기준(Single Source of Truth)으로 지정한다.

## Alternatives Considered

### 대안 1: 하이브리드 래스터 + SVG + HWP 폰트 보존 (기존 `1c706c1` 방향)
- **Pros**: 복잡한 사진·도식의 시각적 충실도와 원본 타이포그래피를 그대로 보존할 수 있다.
- **Cons**: 멀티모달/비전 처리 또는 래스터 플레이스홀더(`[PHOTO_SLOT]`)가 필요하며, 토큰·파이프라인 복잡도가 높고 구시대 `hwp_format/` 및 `processed/` 산출물에 의존한다.
- **Rejected**: 비-멀티모달 모델 `A`의 입출력에서 픽셀 정보를 0%로 제거해야 하는 절대 제약에 위배된다.

### 대안 2: 엄밀한 LaTeX 표기 + 사실적(Photorealistic) 벡터화
- **Pros**: 정형화된 수식/화학식 표기와 원본과 유사한 시각적 외형을 확보할 수 있다.
- **Cons**: 초보적 수준의 통합과학 화학식에는 과도한 서식 오버헤드가 발생하며, 복잡한 그림을 사실적으로 벡터화할 경우 SVG 토큰 비용이 급증한다.
- **Rejected**: `_` 없는 최소 ASCII 규칙과 인간 인지도 중심 심볼릭 SVG 단순화를 채택한다.

## Consequences
- **긍정적 영향**: ~1,124개 Live 기출 PDF 중심의 단순한 워크스페이스 구성, 통일된 좌표계 확보, 비-멀티모달 오픈웨이트 모델 `A` 호환성 달성, 20~30문항 골든 샘플 few-shot + Antigravity 최종 검수 + 로컬 OCR/로직 TDD 점진 확대 루프 정립.
- **트레이드오프 및 미결 쟁점** (다음 세션 `idea-refine` 및 `doubt-driven-development`에서 확정 예정):
  1. 비-멀티모달 오픈웨이트 모델 `A` 선정
  2. 인간 인지도 중심 심볼릭 SVG 단순화의 구체적 기법
  3. 그림 내부 글자 및 흰색 강조칠(halo) 겹침 시 선 손상 보완 전략
  4. 변수 지수 등 최소 ASCII 화학식 엣지케이스 규칙
  5. 로컬 OCR 모델 선정 및 4갈래 잔여물 분리 TDD 기준
