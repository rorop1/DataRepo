# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-11  
> **현재 상태:**
> - Route A (`DCI × SP`) HITL 문항 생성 파이프라인 V1 기준선([`SPEC.md`](file:///C:/Data/SPEC.md)) 확정.
> - **287문항 성취기준·교과 재태깅 V2.3 확정 (`retag_pilot/retagged_287_v23.json`):** 전수 `question_json`(`figure_description` 포함) 8-배치 LLM 재검수 및 TF-IDF·`standards_enriched.json` 교차 검증 완료 (V2.2 대비 Tier 1 11건 + Tier 2 11건 + Tier 3 2건 = 24건 반영, 과잉·꼬투리 8건 기각 / 스키마·차용 오류 0건). 상세 내역은 [`retag_pilot/RETAG_PIPELINE_ALGO.md`](file:///C:/Data/retag_pilot/RETAG_PIPELINE_ALGO.md) 참조.

---

## 1. 다음 세션 실행 계획

### [1순위] Stage A 컨텍스트 패키저 구현
[`SPEC.md`](file:///C:/Data/SPEC.md) Step 1에 따라 결정론적 Python CLI 패키저를 작성한다.
- **입력:** `--standard <std_id>` (선택: `--cluster <CA_01..CA_14>`, `--hops`, `--top-k`)
- **산출물:**
  1. `machine_context.json` (`meta`, `scope_lock`, `dci_candidates`, `sp_candidates`[`cluster_spec` 포함], `recommended_pairs`, `references`, `hitl_overrides` 슬롯)
  2. `human_brief.md` (인간 검토·개입용 1페이지 브리프)

### [2순위] Route A HITL 파일럿 실행
구현한 Stage A 패키저로 대표 성취기준 1건(예: `10통과2-01-04` 산·염기·중화 반응)을 뽑아 `HITL #1 → Stage B1(자료) → HITL #2 → Stage B2(발문·선지) → Human Gate`를 5~8회 호출 이내로 완주해 품질을 검증한다.

---

## 2. 운영 제약 (필수 준수)
- **Read-Only 자산 유지:** `01_datasets/`, `02_curriculum/`의 원천 DB·JSON 파일은 수정하지 않는다.
- **V1 기준선 준수:** 새 문서·프롬프트는 [`SPEC.md`](file:///C:/Data/SPEC.md)에 정의된 Route A 단일 문항 HITL 범위만 따른다.
