# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-10  
> **현재 상태:** 구 문서 `C:\Data\old\` 격리 완료. Track 1-1(비시각) × Route A HITL 문항 생성 파이프라인 V1 기준선([`SPEC.md`](file:///C:/Data/SPEC.md)) 확정.

---

## 1. 다음 세션 실행 계획

### [1순위] Stage A 컨텍스트 패키저 구현
[`SPEC.md`](file:///C:/Data/SPEC.md) Step 1에 따라 결정론적 Python CLI 패키저를 작성한다.
- **입력:** `--standard <std_id> --cluster <CA_06|CA_11|CA_13|CA_14>` (선택: `--hops`, `--top-k`)
- **연동 소스:** `standards_enriched.json`, `standard_profiles.json`, `cluster_map.json`, `unified_v2_287.db`(`search_by_spec`)
- **산출물:**
  1. `machine_context.json` (기계용 최소 토큰 컨텍스트 + `hitl_overrides` 슬롯)
  2. `human_brief.md` (인간 검토·개입용 1페이지 브리프)

### [2순위] Track 1-1 × Route A HITL 파일럿 실행
구현한 Stage A 패키저로 대표 성취기준 1건(예: `10통과2-01-04` 산·염기·중화 반응 / `CA_14`)을 뽑아 `HITL #1 → Stage B1(자료) → HITL #2 → Stage B2(발문·선지) → Human Gate`를 5~8회 호출 이내로 완주해 품질을 검증한다.

---

## 2. 운영 제약 (필수 준수)
- **Read-Only 자산 유지:** `01_datasets/`, `02_curriculum/`의 원천 DB·JSON 파일은 수정하지 않는다.
- **Context Bloat 금지:** 새 문서·프롬프트에 과거 히스토리나 Out-of-scope 항목(Route B/C, 시각자료, 자동 배치, 자동 Hard Gate)을 끌어오지 않는다.
