# Stage B Production Orchestration Protocol — Algo V3.2 (`C13` 기반)

이 프로토콜은 MOO 40건 실증에서 압도적 1위(유효율 75%, `f5=0.664`, `f6=0.516`, `f7=0.863`, `UtopiaDist=0.662`)를 기록한 **`C13` 아키텍처**를 실전 3-Ways(`refine` / `cross` / `bridge`) 문항 생산에 적용하는 표준 절차이다.

## 기본 아키텍처 (4대 축 확정)
- `topology`: **`trap_first_reverse`** (B1/B2 분리 폐기, 오개념 선행 역설계 원샷 → `author_handoffs = 0`)
- `guard_policy`: **`explicit_boundary`** (`audit_guards_5.md` 핵심 금지 경계 명시 주입)
- `donor_policy`: **`tier_boost_3`** (KICE/G2 우선 도너 최대 3건; `refine`·`cross`·`bridge` 전 모드 지원)
- `critic_mode`: **`blind_solve`** (정답·해설 제거 후 격리 Subagent 직접 풀이·태깅·감사)
- **수정 예산**: 최대 1회 (`max_revisions = 1`, 총 LLM 호출 상한 `<= 4회`)

## 실행 순서 (단일 세션 + 격리 Subagent)
1. **Stage A 패키징 & HITL #1 잠금**:
   ```powershell
   python stage_a/stage_a_packager.py --topic <TOPIC> --sp <SP> --mode <refine|cross|bridge> --hops <1|2|3>
   python stage_a/stage_a_packager.py --lock-hitl stage_a/runs/<RUN_ID>/generator_context.json
   ```
2. **Call 1 — Author (`trap_first_author.md`)**:
   - `generator_context.json` + `b2_core_propositions.md` + `audit_guards_5.md`로 `b2_draft.json` 생성.
   - 정답·해설·태그 키를 제거해 `b2_blind_input.json` 생성 (`moo_eval.strip_key_from_draft`).
3. **Call 2 — Isolated Blind-Solve Critic (`blind_solve_critic.md`, 독립 Subagent)**:
   - 오직 `b2_blind_input.json` + `auditor_context.json` + `audit_guards_5.md`만 열람해 `blind_critic.json` 생성.
4. **결정론적 검증 (`verify_draft.py`) + Hard Feasibility Gate**:
   ```powershell
   python stage_b/verify_draft.py --run-dir stage_a/runs/<RUN_ID> --stage b2 --draft-json <b2_draft.json> --blind-tags-json <blind_critic.json> --strict
   ```
   - 통과 기준: `INV-1..5 PASS`, `ca_cos >= 0.75`, `solved_answer == answer`, `ambiguity_flags == []`, `max_bigram_jaccard < 0.45`, `topic_keyword_hit_count >= 1`, `f4 == 1.0`.
5. **[미통과 시 최대 1회 수정] Call 3 (`revise_b2.md`) → Call 4 (`blind_solve_critic.md`, 새 독립 Subagent) → 재검증**:
   - 1회 수정 후에도 미통과 시 자동 루프를 중단하고 Human Gate로 에스컬레이션한다.
6. **선택적 기출 맞대결 품질 게이트 (`f5 >= 0.35`, 독립 Judge Subagent)**:
   - `neon medium` 독립 Subagent로 해당 셀 기출 앵커와 블라인드 A/B 비교해 `f5 >= 0.35` 확인.
7. **인간 최종 승인 후 `generated_pool/` 적재** (`verify_draft.py` 통과 문항만 적재).

> **주의 (`SP_11` 3홉 복합 퍼즐 한계)**: 현재 `gemini-4-hydrogen-low` 기반 `C13`은 1~2홉·정량·브릿지(`SP_04`, `SP_07`, `SP_08`)에서 기출 동급~상회를 달성했으나, 3홉 고난도 퍼즐(`SP_11`)은 별도 제약 전파 설계 또는 상위 추론 모델 라우팅이 필요하다.
