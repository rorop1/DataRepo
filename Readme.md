# 통합과학1·2 출제 설계 논리($Z$) 추출 워크스페이스

통합과학1·2 기출(~1,124문항)을 기반으로 **Track 4: Option B (PromptCoT 2.0-X Sweet Spot)**를 적용해, 최종 문항($B$) 자체가 아닌 **해석·개입 가능한 출제 설계 논리($Z$)**를 순수 텍스트 기반으로 추출하는 프로젝트입니다.  
전체 단계별 계획(V1 → V2 → V3)과 Option B 핵심 명세는 [main plan.md](file:///C:/Data/main%20plan.md)를 참조하세요.

## 현재 진행 상태 (Clean Session Handoff)

- **완료 (S0 + V1 사전 정비):**
  - `work/pilot37/` 작업 폴더 및 37문항 PNG·DB·루브릭 자산 회수 완료.
  - **37문항 전수 PNG 육안 대조 및 원본 오류 정제 완료:** [v2_2_kice_2028_samples.json](file:///C:/Data/work/reference/rubric_json/v2/v2_2_kice_2028_samples.json)(32문항) 및 [pilot_kice25.json](file:///C:/Data/work/pilot37/db/pilot_kice25.json)·`pilot_kice25.db`(9문항, 1:1 동기화) 패치 완료 — PUA 깨짐 0건, 푸터/사이드바 오염 0건, `Q07` 대화·`Q21` 막대그래프·`Q12` 인라인 도형·`Q18` 보기 4분할·`Q24` 선지·`시안 Q12` 정답 스포일러 등 치명 오류 전수 수정.
  - **추출 Diff 자산화 (V3 250+837문항 확장용):** 35건 전수 Before→After Few-Shot([extraction_diff_fewshot.jsonl](file:///C:/Data/docs/extraction_qa/extraction_diff_fewshot.jsonl)) 및 자동 검증 가이드([extraction_qa_guide.md](file:///C:/Data/docs/extraction_qa/extraction_qa_guide.md)) 작성 완료.
  - **Git 정비:** [.gitignore](file:///C:/Data/.gitignore) 및 [git_tracking_policy.md](file:///C:/Data/docs/git_tracking_policy.md) 확정 (대용량 PDF·`.db`·크롭 PNG·가중치 제외, 텍스트/JSON/문서 전수 추적).
- **다음 단계 (V1 진입점):**
  1. `work/pilot37/outputs/` 5종 산출물 스키마 확정 (`text_items.jsonl`, `atomic_cards.json`, `q_matrix.json`, `ab_pairs.jsonl`, `z_seeds.jsonl`).
  2. 대표 유형 **3문항 End-to-End 캘리브레이션**(S1→S2→S3)으로 Sweet Spot `A` 공개 수위 및 `Z_core / Z_nuisance` 입도 합의.
  3. 합의된 기준으로 37문항 S1 → S2 → S3 배치 실행.

## 보유 자원 및 제약
- **파일럿 풀 (V1):** 평가원 예시 25 + 개편안 시안 12 = **37문항** (V2 검증 후 학평 250 + 선별 기출 837 확장)
- **AI / 클라우드 / 로컬:** Antigravity Pro 2계정 · Gemini Pro 2계정(Colab 200 CCU×2 [90일], GCP `$10`×2 [12개월]) · GCP 신규 크레딧 `$300`×2 [90일] · Intel Iris Xe 노트북 CPU (**추가 현금 지출 없음**)
- **핵심 원칙:** 100% 순수 텍스트 전용(SVG·이미지 입력 배제) · 7B~14B 화이트박스 1모델 + LoRA 2개($\phi, \theta$) · GCP Spot VM 20~40분 단위 실행 + 로컬 인간 직접 `Z` 검수

## 디렉토리 구조 (Live Workspace)

```text
C:\Data/
├── Readme.md                                       # 현재 문서: 워크스페이스 목차
├── main plan.md                                    # V1~V3 마스터 플랜 & Track 4 Option B 핵심 명세
├── work/                                           # [V1 작업 폴더] 파일럿 37문항 및 루브릭 자산
│   ├── pilot37/
│   │   ├── db/                                     # pilot_kice25.db (.gitignore) & pilot_kice25.json (25문항)
│   │   ├── images/                                 # 파일럿 37문항 참조 PNG (.gitignore, 텍스트 묘사 참조용)
│   │   └── outputs/                                # S1~S3 산출물 (텍스트 묘사, 원자적 개념 카드, A-B쌍, Q-Matrix, Z시드)
│   └── reference/
│       ├── rubric_json/                            # v1(domains, standards) & v2(v2_2_kice_2028_samples 37건 등)
│       └── rubric_pdf/                             # 22개정 과학과 교육과정·성취수준 PDF 3종 (.gitignore)
├── Z extract papers/                               # Track 1~4 리서치 및 Option B 논의 자료
├── docs/                                           # 스펙·MLR·추출 QA Few-Shot/가이드·Git 추적 규칙
│   ├── extraction_qa/                              # 37문항 추출 Diff Few-Shot(35건) & V3 확장용 QA 가이드
│   └── git_tracking_policy.md                      # Git 추적/제외 기준 및 커밋 운영 규칙
├── fewshot/                                        # 검증용 기출 이미지 세트 (41종)
├── raw/                                            # [읽기 전용] Live 원본 기출 PDF (~1,124문항)
│   ├── 01_Main Sample/                             # 평가원 예시 25문항 + 시안 12문항 원본 PDF
│   ├── 03_mocks_2022/                              # 2022 개정 교육과정 학평 10회분 (250문항)
│   └── 통합과학 선별 기출 문제집 검토 반영판_Main이외 (1부, 2부).pdf  # (837문항, .gitignore)
└── Archive/                                        # 이전 자산 격리 폴더 (.gitignore, 교과서 PDF 읽기 전용 보관)
```
