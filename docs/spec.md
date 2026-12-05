# 통합과학1·2 문항 생성기 — 후속 MLR 대기 기준서

> **문서 상태**: 1차 V1 독립 MLR([v1-mlr-report.md](file:///c:/Data/docs/mlr/v1-mlr-report.md))이 완료되었으며, 도판 표현·보존 전략과 학습·생성 구조 전반을 검토하는 후속 MLR을 대기 중인 상태입니다.

---

## 1. 현재 탐색 범위 (열린 상태 — 후속 MLR 검증 대상)

- **도판 표현·보존 전략**: 이미지(크롭), 벡터(SVG), 선언형 구조/코드, 텍스트 등을 전체 단일 방식으로 통일할지, 문항·도판 유형별로 혼합·차등 적용할지 모두 열어 두고 검증한다.
- **모델 `A`의 입출력 모달리티 및 학습·생성 구조**: 입출력 대칭 구조, 비대칭 구조, 단일 파이프라인 통일, 문항·도판 유형별 분기 구조 등 가능한 선택지의 성립 조건과 한계를 근거 기반으로 비교한 뒤 후속 단계에서 결정한다.

---

## 2. 공통 기준 (불변 제약)

- **PDF-Only Ground Truth & `(0,0)` 통일 좌표계**: [raw/](file:///c:/Data/raw) PDF 원본 기준, 평가원 예시 25문항([2028학년도_수능_예시문항_평가원_통합과학_문제지.pdf](file:///c:/Data/raw/01_Main%20Sample/2028학년도_수능_예시문항_평가원_통합과학_문제지.pdf))의 왼쪽 위 문항 번호를 `(0,0)` 원점 및 스케일 기준으로 삼는다.
- **검증용 대표 도판 풀**: [fewshot/main/](file:///c:/Data/fewshot/main) (`01~16` 핵심 16종) 및 [fewshot/another/](file:///c:/Data/fewshot/another) (`17~41` 보조 25종).
- **로컬 OCR + TDD 게이트**: `PyMuPDF` CMap 무결성 게이트 + 로컬 `RapidOCR`(ONNX, 위험 패턴 강제 `NEEDS_REVIEW`) + Provenance/`QA_APPROVED` 게이트.
- **보유 자원**: Live 기출 ~1,124문항 · Intel Iris Xe 로컬 CPU · Antigravity Pro 2계정 · Gemini Pro 2계정(Colab 200 CCU×2, GCP `$10`×2) + GCP `$300`×2 (**추가 현금 지출 없음**).
