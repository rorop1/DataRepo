# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-15 (`unified_v4_287.db` 3테이블 초슬림화 + 5세대 18샘플 HITL MOO `standards` 전수 정제 + `vector_recipes.json` v2.3.0 고SNR 압축 완료 · Phase 4·5 과거 이력은 `Archive/handoff_phase45_20261212.md` 보관)

---

## 1. 현재 활성 시스템

- **단일 진실 공급원 (Read-Only):** [`vector_toolkit/data/unified_v4_287.db`](file:///C:/Data/vector_toolkit/data/unified_v4_287.db) (`2,818,048 B`, v3 대비 `-46.67%`; `standards` 31 · `questions` 287 · `fair_vectors` 287 · `v_items_full` 287).
  - `questions.standard_ids_json` 정본 동기화 완료, 신규 문항 투영용 중심 벡터: `vector_toolkit/data/centroids/`.
  - `standards` v4-MOO 정제 완료 (`ALGO_G3_M2_POS`, 31/31 PASS, 감사 `F1=1.000`): `ring_concepts`(`core_concepts`/`context_materials` + 정수 `df` `2..5`), `consensus_semi_verbs`(`df` + `example_visuals[:3]`), `generation_scope`(긍정형·`safe_A_facts` 제거), `audit_guards`(`forbidden_items` + `material_boundaries(textbook_trap)` 2필드 통합).
  - 비평가 실험 소품 20건 격리 백업: `vector_toolkit/data/sources/drop_candidates_backup.json` (MOO 이전 원본: `Archive/standards_pre_moo_20261215.json`).
- **Track 1 — LLM 검색·출제·검수 CLI ([`vector_toolkit/00_README.md`](file:///C:/Data/vector_toolkit/00_README.md)):**
  - [`vector_recipes.json`](file:///C:/Data/vector_toolkit/vector_recipes.json) (`v2.3.0`): 19D 태그 사전 · `sp_labels` · `standards_schema` · 프리셋(단일 `mode`: 기본 `aux_damp=0.2` / 예외 `sp`·`core_7d`·`raw`).
  - [`v4_search.py`](file:///C:/Data/vector_toolkit/v4_search.py) & [`llm_search.py`](file:///C:/Data/vector_toolkit/llm_search.py): `neighbors` · `standards --role generate|audit|full` (`df_scale` 자동 첨부) · `fusion-pack` · `presets`.
- **Track 2 — Rank4 Studio ([`rank4_studio/`](file:///C:/Data/rank4_studio), 상세: [`rank4_studio/SPEC.md`](file:///C:/Data/rank4_studio/SPEC.md)):**
  - `rank4_tui.bat`로 로컬 서버·모바일 Funnel 제어 (`default_mode: blind_search`, `past4`/`mixed31`, 유보 재개, 3칸 `긍정/부정/중립` 1줄평, 원클릭 `🌱 Vector Seed 복사`).
  - [`agent_bridge.py`](file:///C:/Data/rank4_studio/agent_bridge.py): `prepare-batch` → 1-Shot 생성/Blind-Solve → `enqueue` → `dump-reviews` → `apply-playbook`.

## 2. 다음 실행 TODO

1. **Rank4 Studio 실전 운영:** `rank4_tui.bat` 실행 → `past4` 워밍업 20~30세션으로 Bradley-Terry 서열·`raw_reviews.jsonl` 누적 → `dump-reviews` / `apply-playbook`으로 `taste_playbook.md` `v1` 구축 → `mixed31` 평가 루프 가동.
2. **(선택) `df` 기반 서빙 티어링 검토:** `ring_concepts`·`consensus_semi_verbs`에 정수 `df`(`2..5`)가 보존되어 있으므로, 필요 시 `v4_search.py`에서 `df` 티어 필터/정렬 옵션 추가 가능.
