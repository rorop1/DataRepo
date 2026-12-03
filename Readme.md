# 통합과학1·2 문항 생성기 — Zero-Image SVG + Text 워크스페이스

학습 대상 오픈웨이트 모델 `A`의 입출력에서 이미지(픽셀) 정보를 **0%**로 제거하고, **PDF 원본 기반 `(0,0)` 통일 좌표계(흰색=0, 평가원 25문항 시험지 기준) + 글자(크기·`bbox`) + 인간 인지도 중심 심볼릭 SVG**만 남기는 전처리·학습 프로젝트입니다.

> [!IMPORTANT]
> **다음 세션 단일 기준(Single Source of Truth):** [docs/zero-image-svg-spec.md](file:///c:/Data/docs/zero-image-svg-spec.md)  
> **아키텍처 결정 기록(ADR):** [docs/decisions/ADR-001-zero-image-svg-text-pivot.md](file:///c:/Data/docs/decisions/ADR-001-zero-image-svg-text-pivot.md)  
> 다음 세션은 이 문서를 기준으로 `idea-refine` 및 `doubt-driven-development`를 먼저 수행한 뒤 파이프라인 구현으로 진입합니다.

## 보유 자원 및 제약
- **Live 기출 풀**: 총 ~1,124문항 (평가원 예시 25 + 추가 예시 12 + 학평 250 + 선별 기출 837)
- **AI / 클라우드 / 로컬**: Antigravity Pro 2계정 · Gemini Pro 2계정(Colab 200 CCU×2 [90일], GCP $10×2 [12개월]) · GCP 신규 크레딧 $300×2 [90일] · Intel Iris Xe 노트북 CPU (**추가 현금 지출 없음**)

## 디렉토리 구조 (Live Workspace)

```text
C:\Data/
├── Readme.md                                       # 현재 문서: 워크스페이스 목차 및 다음 세션 진입점
├── PromptCoT2.0.pdf                                # 참고 논문 (EM 단계 학습 목표)
├── docs/
│   ├── decisions/
│   │   └── ADR-001-zero-image-svg-text-pivot.md      # Zero-Image SVG + Text 전환 및 Archive 격리 ADR
│   └── zero-image-svg-spec.md                      # 새 단일 기준서 (원칙·4갈래 분리·다음 세션 쟁점)
├── raw/                                            # [읽기 전용] Live 원본 기출 PDF (~1,124문항)
│   ├── 01_Main Sample/                             # 평가원 예시 25문항 (좌표 기준) + 추가 예시 12문항
│   ├── 03_mocks_2022/                              # 2022 개정 교육과정 학평 10회분 (250문항)
│   └── 통합과학 선별 기출 문제집 검토 반영판_Main이외 (1부, 2부).pdf  # (837문항, .gitignore)
└── Archive/                                        # 구시대 자산 격리 폴더 (.gitignore)
                                                    # (report_*_mlr.md, guide.md, promptcot2-em-prep.md,
                                                    #  hwp_format/, processed/, raw/02_reference/, unused/)
```
