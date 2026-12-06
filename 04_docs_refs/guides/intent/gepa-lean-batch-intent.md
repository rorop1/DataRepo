# Confirmed Intent: Lean GEPA 1-Batch 사설 통합과학 문항 생성기

> **확정일:** 2026-12-07  
> **이전 의도 아카이브:** [Archive/docs_s0 (old)/](file:///C:/Data/Archive/docs_s0%20(old))

- **Outcome (목표 결과물):** 끝없는 문헌 고찰(`S0`)과 사전 설계 고민을 중단하고, **GEPA(`gepa` / `optimize_anything` / `dspy.GEPA`)** 를 핵심 최적화 엔진으로 삼아 **검증 통과 사설 통합과학 문항 1개 배치(Batch)** 를 빠르게 생산하는 End-to-End 파이프라인을 구축한다.
- **User (사용자):** 실제 출제·학습용 고품질 사설 통합과학 1·2 문항이 필요한 프로젝트 오너(및 다음 세션의 구현·최적화 에이전트).
- **Why now (전환 이유):** 도요타(Toyota) 린(Lean) 경영 원칙에 따라, 완벽한 사전 이론 탐색보다 **빠른 1배치 실물 생산(MVP) → 피드백 기반 반성적 진화(GEPA)** 로 전환해 실질적 산출물을 내기 위함.
- **Success (완료 기준):**
  1. *(Phase 1 — 완료)* GEPA 논문·공식 문서·저장소·튜토리얼 로컬 구축 및 패키지(`gepa`, `dspy`) 설치 + 기존 문서 `Archive/(old)` 이관 + 프로젝트 `.md` 전면 개편.
  2. *(Phase 2 — 다음 세션)* 보존된 교육과정 루브릭(`standards_enriched.json`)·파일럿 데이터(`pilot37`)를 평가 기준으로 연결해, GEPA 기반 1배치 문항 생성·검증 파이프라인을 실제로 실행하고 첫 배치 산출물을 추출한다.
- **Constraint (제약 조건):**
  - 기존 데이터 자산(`work/`, `raw/`, `fewshot/`, `docs/extraction_qa/`)은 손상 없이 그대로 보존·활용한다.
  - 추가 현금 지출 없음 (Antigravity Pro ×2, Gemini Pro ×2, Colab 200 CCU ×2, GCP `$300`×2 + `$10`×2, 로컬 CPU).
- **Out of scope (제외 범위):** `S0` 무편향 문헌 고찰(Multivocal LR), 사전 대규모 LoRA 파인튜닝, 완벽주의적 사전 아키텍처 논쟁.
