# Spec Delta: Algo V3.1 (Stage A·B Code + LLM + Prompt 고도화)

Status: approved (reconciled after Doubt-Driven Cycle 1 & Cycle 2)  
Baseline: `SPEC.md` V3 (2026-12-12)  
Created: 2026-12-12

---

## 1. Objective

확정된 `Block A(K=22)` · `SP(K=11)` · `v3_839d` 벡터 자산(Read-Only) 위에서, 현행 Stage A·B 코드와 샘플 전수 진단에서 도출된 **구조적 결함·누락 계약**을 해소하고 **세션 내 HITL + 구조화 프롬프트 + 결정론적 CLI** 기반의 E2E 문항 생성 파이프라인(`Algo V3.1`)을 완성한다.

- **대상 사용자:** 2022 개정 통합과학 문항을 HITL 방식으로 직접 출제·검수하는 사용자 본인.
- **최종 실증 목표:** 개선된 코드·프롬프트·회귀 테스트 위에서 실제 문항 2건(`DCI_13 × SP_04 refine` 1건 + `DCI_13 × SP_08 cross` 1건)을 끝까지 완주해 정량 텔레메트리와 인간 블라인드 검수를 통과시킨다.

### 모듈 경계 및 구현 순서 (Capability Map)

| Module ID | Responsibility | Depends on |
|---|---|---|
| `stage-a-packager` | Stage A V3.1 패키저 (`hops` 반영, 도너 경로 재귀 정제, `bridge` 2차 성취기준 슬라이스, `target_propositions` 치환, `target_contract`, `auditor_context` 검수 보조 메타, `--lock-hitl` 잠금 CLI, `self.data_root` 격리) | Read-Only V3 자산, `vector_toolkit` |
| `stage-b-verifier` | Stage B V3.1 결정론적 검증기 + `generated_pool/` 환류 CLI (B1/B2 JSON 스키마 검증, 자가 태깅 재귀 차단 + `--blind-tags-json` 단독 강제, 고정밀 기호/공식 1차 가드 스캔, 전 모드 골디락스 보정 + 무조건적 표절 `FAIL`, `generated_pool` 벡터+어휘 중복 포함, `pool_ingest.py`) | `stage-a-packager` 출력 계약 |
| `stage-b-prompts` | Stage B LLM+Prompt 컨트랙트 (B1 Generator, 격리 서브에이전트 Blind Critic + B1/B2 분리 Positive Revision 변환, B2 Generator, 수학적 상한 `<= 8회` 호출 예산 프로토콜) | `stage-a-packager`, `stage-b-verifier` |

Build order: `stage-a-packager` → `stage-b-verifier` → `stage-b-prompts`

---

## 2. Current Behavior & 전수 진단 결과 (Audit Findings)

- **Old vs New 정합성:** `Archive/` · `v2` 벡터 · `trends_legacy` · `ca_prime` 참조 **0건**, 287문항 교차 정합성 **0 불일치**. 단 `unified_v3_287.db`의 `questions.standard_ids_json`은 리태깅 이전 원시값이므로 조회 금지(`fair_vectors.primary_standard` / `tk.items`만 사용).
- **Stage A 결함:** `--lock-hitl` 부재, `--hops` 도너 선정 미반영, 구 용어(`target_dci`/`radicals`) 및 리터럴 `"audit_guards"` 문구, `question_json` 로컬 경로 주입, `bridge` 2차 성취기준 슬라이싱 누락, `target_contract` 부재, 모듈 레벨 경로 상수 하드코딩.
- **Stage B 코드 결함:** `generated_pool/` 어휘 중복 누락, `cross`/`bridge` 2번째 문항 `sim=1.0000` 확정 `FAIL`, `refine` 데드존(`0.25~0.45`), `LEXICAL_OVERLAP_WARNING` 미차단, 초안 JSON 계약·자가 태깅 차단·`topic_keyword_hits`·`pool_ingest.py`·`tests/` 부재.
- **Stage B LLM+Prompt 결함:** 프롬프트 템플릿 부재, 단일 세션 `audit_guards` 오염 위험, 자가 태깅 Reward Hacking, 호출 예산(`<= 8회`) 미검증.

---

## 3. New Behavior (Algo V3.1 설계 — Cycle 1 & 2 Reconciled)

### 3.1 `stage-a-packager` (`stage_a/stage_a_packager.py`)

1. **`SP`별 허용 `hops` 불변식 테이블 (초기 `package()` 및 `--lock-hitl` 공통 적용):**
   - `CA_ALLOWED_HOPS`:
     - `SP_02, SP_05, SP_06, SP_09`: `{1}` (`direct_concept`, INV-3)
     - `SP_03, SP_04`: `{2}` (2홉 `entity_matching`; 3홉은 `SP_11`로 투영되어 `SP_03/04` 유사도 `< 0.85` 확정 실패)
     - `SP_11`: `{3}` (3홉 고난도 복합 퍼즐)
     - `SP_01, SP_07, SP_08, SP_10`: `{2, 3}`
   - 허용되지 않는 `(target_sp, target_hops)` 조합은 `package()`와 `--lock-hitl` 모두에서 즉시 `ValueError`로 차단한다.

2. **HITL #1 초기 옵션 정렬 및 Lock CLI (`--lock-hitl <path-to-generator_context.json>`):**
   - **초기 `package()` 정합화:** `hitl_overrides.selected_option`은 항상 `1`로 하드코딩하지 않고, `recipe_proposals` 중 `(mode == resolved_mode and target_sp == resolved_target_sp)`와 일치하는 옵션 번호(`1..N`)로 초기화한다(일치 없으면 `None`). 또한 Option 2(`cross`) 레시피 카드에도 `base_item_id = structure_donor_id`를 포함하고, `meta.applied_option`과 `meta.initial_target_hops`를 기록한다.
   - **`--lock-hitl` 우선순위 및 멱등성:**
     1. `selected_option`이 `None`이 아닌 경우 `1..len(recipe_proposals)` 범위 검증(범위 밖이면 `ValueError`).
     2. **옵션 전환 감지:** `selected_option != meta.applied_option`이고 `selected_option is not None`일 때만 해당 `recipe_proposals[selected_option-1]`의 `mode` · `target_sp` · `base_item_id`(없으면 `structure_donor_id`)를 적용한다. 이때 사용자가 `target_hops`를 `meta.initial_target_hops`에서 직접 수정하지 않았다면 새 옵션의 추론 `hops`로 자동 갱신한다.
     3. 옵션 전환이 없으면(`selected_option == meta.applied_option` 또는 `None`) 사용자가 개별 수정한 `mode` · `target_sp` · `primary_standard` · `secondary_standards` · `target_hops`를 그대로 존중한다.
     4. `primary_standard`가 변경되었으면 `resolve_row_for_standard()`로 `resolved_dci_row`를 재해석한다.
     5. `CA_ALLOWED_HOPS` 검증을 수행한다.
     6. **In-Place 전체 재동기화 & 멱등성:** 기존 run 디렉터리 내에서 `generator_context.json`(`status="LOCKED_HITL_1"`, `meta.locked_at`, `meta.applied_option`, `donors`, `target_contract`, `anti_g1_diagnostics`, `meta.resolved_*`), `auditor_context.json`, `context_slices/*`, `human_brief.md`(`LOCKED_HITL_1` 배너 포함)를 모두 재동기화하며 사용자 편집 필드(`target_propositions`, `variation_axes`, `differentiation_hooks`)를 보존한다. `LOCKED_HITL_1` 상태에서 재실행해도 `selected_option == meta.applied_option`이므로 완벽히 멱등하게 동작한다.

3. **`--hops` 소프트 필터 (`TIER_BOOST` 경계 보존):**
   - `find_cross_structure_donors`: `hops_filter`가 지정되면 `(0 if item.hops == hops_filter else 1, -boosted_score, -sim, oid)` 순으로 정렬해 기존 `TIER_BOOST`(`kice=1.20, g2=1.08, g1=0.95`) 가중치를 그대로 보존한다. 일치 후보가 `top_k`보다 적으면 남은 슬롯을 비일치 후보로 보충하고 `anti_g1_diagnostics.hops_filter_backfilled = true`를 기록한다.
   - `select_tier_prioritized_anchor`: `hops_filter`가 지정되고 `cell["items"]`에 일치 후보가 1건 이상 있으면 일치 부분집합에 기존 Anti-G1 Rule 1(`KICE → G2 → G1`)을 적용한다. 일치 후보가 0건이면 전체 `cell["items"]`로 폴백하고 `anti_g1_diagnostics.hops_filter_backfilled = true`를 기록한다.
   - `find_content_donors`는 내용 맥락 도너이므로 `hops_filter`를 적용하지 않는다.

4. **`target_dci` → `target_propositions`, `radicals` → `differentiation_hooks` 치환:**
   - `hitl_overrides`에서 `target_dci`, `radicals`를 제거하고 `target_propositions: list[str]`(예: `["P1", "P2"]`)와 `differentiation_hooks: list[str]`로 교체한다.
   - `human_brief.md`에 주 성취기준의 `core_propositions`를 `P1, P2, ...` 번호 목록으로 노출한다.

5. **도너 카드 재귀 정제, `reference_neighbors` 분리, 리터럴 `"audit_guards"` 제거:**
   - `question_json` 트리 전체를 재귀 탐색해 로컬 경로/PDF 메타 키(`question_image`, `image_path`, `source_file`, `page`)를 제거한다(`has_figure`, 텍스트, `[도식 묘사]` 유지).
   - `refine` 모드의 동일 셀 이웃은 `donors.reference_neighbors` 슬롯으로 분리하고 `_render_human_brief()`에서도 `"Reference Neighbors (동일 셀 변형 참고군)"` 섹션으로 렌더링한다.
   - `generator_context.json`의 `context_slices.note`에서 리터럴 `"audit_guards"` 문자열을 제거하고 `"role": "generator_only"`로 교체한다.

6. **`bridge` 모드 2차 성취기준 자동 슬라이싱 & 최대 2개 성취기준 상한:**
   - 명시적 `--secondary-standards`는 최대 1개까지만 허용(2개 이상 전달 시 `ValueError`)해 총 성취기준 수를 최대 2개(1 Primary + 1 Secondary)로 고정한다.
   - `bridge_donors`를 먼저 계산한 뒤, `--secondary-standards`가 미지정이고 `bridge_donors`에 `primary_standard`와 다른 `standards_enriched.json` 유효 성취기준이 존재하면 최상위 1개를 `sec_stds`로 채택한다(`bridge_donors`가 비어 있으면 기존 `sec_stds` 유지).

7. **`target_contract` (생성기용) · `auditor_context.json` 검수 메타 · `self.data_root` 격리:**
   - `generator_context.json`에 `target_contract` 추가: `target_sp`, `dominant_pat_6way`, `target_hops`, `allowed_hops`, `recommended_b_tags`, `inv_rules_summary`.
   - `auditor_context.json` 전용 필드 추가(생성기 미노출):
     - `target_curriculum_keywords`: 대상 성취기준(`primary` + `secondary`)의 `core_indicators.curriculum_keywords` 합집합.
     - `guard_scan_patterns`: 고정밀 결정론적 스캔용 패턴 목록 — 대상 성취기준의 `audit_guards` 텍스트 안에 실제로 등장하는 **명시적 심화 공식·기호·단과도구 정규식 패턴**(예: `E=hf`, `v=Hr`, `pH`, `몰농도`, `미적분`, `로그`, `깁스`, `엔트로피`, `전위차`, `도플러`, `허블 법칙`, `슈뢰딩거`, `오비탈`, `몰(mol)` 등)만 필터링해 탑재하며, `target_curriculum_keywords`와 겹치는 패턴은 제외한다. (**서술문 형태의 의미적 `audit_guards_5.md` 판정은 전적으로 격리 Blind Critic이 담당한다.**)
   - `StageAPackagerV3.__init__`에서 `standards_enriched.json`과 `unified_v3_287.db` 경로를 모듈 상수가 아닌 `self.data_root` 기준으로 해석한다.

---

### 3.2 `stage-b-verifier` (`stage_b/verify_draft.py` + `stage_b/pool_ingest.py`)

1. **B1/B2 초안 JSON 계약, `blind_tags.json` 스키마, 자가 태깅 원천 차단:**
   - **B1 Draft JSON (`--stage b1`):** 필수 키 `stimulus_blocks: list[str|dict]`(비어 있지 않음), `figure_specs: list[str|dict]`(텍스트 전용 문항 `SP_02`는 `[]` 허용), `intended_solution_path: list[str]`(비어 있지 않음), `variation_summary: str`(비어 있지 않음).
   - **B2 Draft JSON (`--stage b2`, 자기완결형):** B1 확정 자료 포함 — 필수 키 `stimulus_blocks`, `figure_specs`, `stem: str`(비어 있지 않음), `bogi: list[str]`, `choices: list[str]`(정확히 5개, 모두 공백 제외 비어 있지 않음), `answer: int`(`1..5`, `isinstance(answer, bool)` 거부), `solution_steps: list[str]`(비어 있지 않음), `distractor_mechanisms: dict[str, str]`(정답 번호 제외한 오답 4개 키 `"1".."5"` 1:1 매핑, 값 비어 있지 않음).
   - **Canonical `blind_tags.json` 스키마:** 필수 키 `pat_6way`(또는 `pat`), `hops`(`int`, `bool` 거부, `1..3`), `b_tags`(비어 있지 않은 `list[str]`), `b_multi_panel`(또는 `multi_panel`, `bool`), `cross_panel_link`(또는 `cross`, `bool`), `hidden_masking`(또는 `mask`, `float` in `{0.0, 0.5, 1.0}`).
   - **자가 태깅 차단:** `--draft-json` 전달 시 ① JSON 트리 전체를 재귀 검사해 태그 키(`v3_19d`, `pat`, `pat_6way`, `hops`, `b_tags`, `multi_panel`, `b_multi_panel`, `cross`, `cross_panel_link`, `mask`, `hidden_masking`)가 하나라도 있으면 즉시 오류, ② `--blind-tags-json` 필수, ③ 수동 CLI 태그 플래그(`--pat`, `--hops`, `--b`, `--multi-panel`, `--cross`, `--mask`) 동시 전달 금지(덮어쓰기 차단). (`--draft-json` 없는 레거시 수동 진단 모드는 유지.)
   - **텍스트 추출 기준:**
     - `stage="b1"`과 `stage="b2"` 모두 비어 있지 않은 추출 텍스트 필수.
     - `lexical_check`용 텍스트: `stimulus_blocks` + `figure_specs` (+ B2 시 `stem` + `bogi` + `choices`). `solution_steps`/`distractor_mechanisms` 제외(DB와 동등성 확보).
     - `guard_scan` 및 `topic_keyword_hits`용 텍스트: 위 텍스트 + `solution_steps` 전체.

2. **무조건적 표절 `FAIL` + 전 모드 골디락스 보정 (데드존 0):**
   - `lexical_check`는 `287 DB` + `generated_pool/*.json` 전체(단, `exclude_pool_ids` 제외 가능)를 검사하며 3구간으로 분류한다:
     - `< 0.30` → `LEXICAL_PASS`
     - `0.30 <= j < 0.45` → `LEXICAL_CAUTION`
     - `>= 0.45` → `LEXICAL_OVERLAP_WARNING`
   - **판정 규칙 (골디락스 구간과 무관하게 적용):**
     - `stage="b2"`: `LEXICAL_OVERLAP_WARNING`이면 **무조건 `FAIL`**; `LEXICAL_CAUTION`이면 **`REVISE`**; `LEXICAL_PASS`이면서 `goldilocks_status`가 `PLAGIARISM_WARNING`/`HIGH_SIMILARITY_CAUTION`이면 전 모드(`refine`/`cross`/`bridge`)에서 **`STRUCTURAL_NOVELTY_PASS`**로 승격.
     - `stage="b1"`: `LEXICAL_OVERLAP_WARNING`이면 **`REVISE`**(경고), `< 0.45`는 정보성.

3. **고정밀 `guard_scan` · `topic_keyword_hits` · `--generator-safe` 출력 격리 · `self.data_root` 격리:**
   - `auditor_context.json`의 `audit_guards_slice` 상대 경로는 `aud_path.parent` 기준으로 해석한다.
   - `auditor_context.json["guard_scan_patterns"]` 매칭 결과(`guard_hits`)가 1건 이상이면 **`REVISE`**(Human Gate 확인 대상; 종료된 Blind Critic을 재호출하지 않음).
   - `auditor_context.json["target_curriculum_keywords"]` 매칭 수(`topic_keyword_hits`)가 `0`이면 **`REVISE`**.
   - **`--generator-safe` 완전 격리:** stdout, `--out-json`, `--out-md` **모두**에서 `guard_hits` 상세 목록을 제거하고 `guard_hit_count`만 남기며, `reasons` 내 가드 관련 사유도 금지어 문자열 없는 일반 문구(`"Audit guard review required (see auditor telemetry)"`)로 치환한다.
   - `StageBVerifier.__init__`에서 `block_a_centroids_k22_h3.json`과 `unified_v3_287.db` 경로를 `self.data_root` 기준으로 해석한다.

4. **승인 문항 환류 CLI (`stage_b/pool_ingest.py`):**
   - 인자: `--run-dir`, `--draft-json <b2.json>`, `--blind-tags-json <b2_tags.json>`, `--item-id <id>`, `--pool-dir`(기본 `generated_pool/`), `--force`, `--allow-human-cleared-revise`.
   - 사전 검증:
     - `item_id` 정규식 `^[A-Za-z0-9_-]+$`(경로 탈출 차단).
     - 기존 파일 존재 시 `--force` 없으면 거부. `--force` 시 `StageBVerifier.verify(..., exclude_pool_ids={item_id})`로 자기 충돌을 차단한다.
     - **적재 허용 조건:** `verdict == "PASS"` **또는** (`--allow-human-cleared-revise` 지정 시 `verdict == "REVISE"`이면서 `invariants.passed == True`, `sp_reprojection.fidelity_pass == True`, `lexical_check.status != "LEXICAL_OVERLAP_WARNING"`). **`FAIL` 문항은 절대 적재 불가.**
   - 저장 레코드: `id`, `block_a`(820D, `block_a_centroids[target_row]`, `len==820` & `math.isfinite` 검증), `v3_block_b_raw`(8D), `v3_block_c_raw`(11D), `draft_text`(어휘 비교용 평탄화 텍스트), `meta`(`dci_row`, `target_sp`, `mode`, `primary_standard`, `ingested_at`).
   - `verify_draft.py` 풀 로더는 차원 `(820, 8, 11)` 및 `math.isfinite`를 검증해 손상된 파일은 경고(`pool_warnings`)와 함께 스킵하고, 텔레메트리에 `meta.dci_row x meta.target_sp`(없으면 `pool`)를 표기한다.

---

### 3.3 `stage-b-prompts` (`stage_b/prompts/`)

1. **`b1_generator.md`:** 입력 = `generator_context.json`(`LOCKED_HITL_1`) + `b1_scope_1to4.md`만 허용. 출력 = B1 Draft JSON(자가 `v3_19d` 태그 키 금지).
2. **`blind_critic.md` (격리 서브에이전트 전용):**
   - 메인 생성기 세션과 분리된 **신선한 읽기 전용 서브에이전트**에서 실행.
   - 입력 = `auditor_context.json` + `audit_guards_5.md` + B1 또는 B2 초안 JSON(도너 ID 미주입).
   - 출력 = ① `blind_tags.json`(Canonical `v3_19d` 블라인드 태깅), ② 과학적 정합성·`audit_guards_5.md` 의미적 감사 판정, ③ `revision_target: "none" | "b1" | "b2" | "b1_and_b2"`, ④ **`b1_positive_directive`** & **`b2_positive_directive`**(금지어·심화 용어 직접 인용 0회, 허용 범위 내 대안 방향만 제시).
3. **`b2_generator.md`:** 입력 = 확정된 B1 Draft JSON + `b2_core_propositions.md` + `target_contract` + `hitl_overrides`(`target_propositions`, `differentiation_hooks`, `variation_axes`). 출력 = 자기완결형 B2 Draft JSON(B1 자료 포함, 자가 태그 키 금지).
4. **`hitl_orchestration_protocol.md` (수학적 상한 `<= 8회` 상태 머신):**
   - Call 1: B1 Generator → Call 2: B1 Blind Critic(격리 서브에이전트) → `verify_draft.py --stage b1 --generator-safe`
   - [B1 자동 수정 — 최대 1회]: 미통과 시 Call 3 B1 Revise(`b1_positive_directive` + `--generator-safe` 텔레메트리만 투입) → Call 4 B1 Blind Critic → `verify_draft.py --stage b1`
   - **HITL #2 (인간 자료 승인):** 인간이 B1 수정을 요청하면 잔여 예산 `rem = 8 - calls_used >= 4`(수정 2회 + 이후 B2 기본 2회)일 때만 B1 Revise + B1 Blind Critic 실행, 부족 시 현재 시점에서 인간 직접 편집 후 진행.
   - B2 기본 2회: B2 Generator → B2 Blind Critic(격리 서브에이전트) → `verify_draft.py --stage b2`
   - [B2 미통과 시 잔여 예산(`rem = 8 - calls_used`) 분기 — **최대 1회 자동 수정**]:
     - `revision_target == "b2"` (2회 소요: B2 Revise + B2 Blind Critic): `rem >= 2`일 때 최대 1회 실행.
     - `revision_target in ("b1", "b1_and_b2")` (B2→B1 역조율, 3회 소요: B1 Revise → **HITL #2b 인간 간이 승인** → B2 Regen → B2 Blind Critic): `rem >= 3`일 때 최대 1회 실행.
     - 잔여 예산 부족 또는 1회 수정 후에도 미통과 시 즉시 중단하고 **Human Gate**로 에스컬레이션한다.
   - **보장 불변식:** 모든 검증 완료 초안은 신선한 Blind Critic 태그를 가지며, 수정된 B1은 항상 인간 승인(HITL #2 / #2b)을 거치고, 총 LLM 호출은 절대 8회를 초과하지 않는다.

---

## 4. Commands

```powershell
# 1. 회귀·단위 테스트 (Python stdlib unittest 전용)
python -m unittest discover -s tests -p "test_*.py" -v

# 2. Vector Toolkit 자체 검증
python vector_toolkit/abc_query.py --self-test

# 3. Stage A 패키징 및 HITL #1 잠금
python stage_a/stage_a_packager.py --topic DCI_13 --sp SP_04 --mode refine
python stage_a/stage_a_packager.py --lock-hitl stage_a/runs/DCI_13_SP_04_refine/generator_context.json

# 4. Stage B 결정론적 검증 (초안 + 블라인드 태그 분리 입력)
python stage_b/verify_draft.py --run-dir stage_a/runs/DCI_13_SP_04_refine --stage b1 --draft-json <b1.json> --blind-tags-json <b1_tags.json> --generator-safe --strict
python stage_b/verify_draft.py --run-dir stage_a/runs/DCI_13_SP_04_refine --stage b2 --draft-json <b2.json> --blind-tags-json <b2_tags.json> --strict

# 5. 승인 문항 generated_pool 환류
python stage_b/pool_ingest.py --run-dir stage_a/runs/DCI_13_SP_04_refine --draft-json <b2.json> --blind-tags-json <b2_tags.json> --item-id gen-20261212-001 --pool-dir generated_pool
```

---

## 5. Project Structure

```text
c:\Data\
├── SPEC.md                       # V3 기준선 (구현 완료 후 V3.1 결과 반영)
├── SPEC-algo-v31.md              # 본 델타 스펙
├── stage_a/
│   ├── stage_a_packager.py       # Stage A V3.1 패키저 + --lock-hitl
│   └── runs/                     # 실행 산출물
├── stage_b/
│   ├── verify_draft.py           # Stage B V3.1 검증기
│   ├── pool_ingest.py            # 신규: 승인 문항 generated_pool 환류 CLI
│   └── prompts/                  # 신규: B1/Critic/B2/Orchestration 프롬프트 계약
│       ├── b1_generator.md
│       ├── blind_critic.md
│       ├── b2_generator.md
│       └── hitl_orchestration_protocol.md
├── generated_pool/               # 신규: 승인 완료 문항 누적 풀 (JSON)
└── tests/                        # 신규: 자동화 단위·회귀 테스트 (stdlib unittest)
    ├── test_stage_a_packager.py
    ├── test_stage_b_verifier.py
    └── test_pool_and_contracts.py
```

---

## 6. Testing Strategy

- **프레임워크:** Python 표준 라이브러리 `unittest` (외부 패키지 의존성 0 유지).
- **필수 테스트 범위:**
  1. **Old/New 오염 차단:** 활성 코드가 `Archive/`·`questions.standard_ids_json`·`ca_prime`을 참조하지 않고 287/287 정합성 유지.
  2. **Stage A 회귀 테스트:** `CA_ALLOWED_HOPS` 차단(`package()` & `--lock-hitl`, `(SP_04, hops=3)` 포함), `--hops` + `TIER_BOOST` 보존 + `hops_filter_backfilled`, `question_json` 재귀 경로 정제, `target_propositions`/`differentiation_hooks` 노출, `reference_neighbors` 및 `human_brief.md` 렌더링, `bridge` 2차 성취기준 상한 2개, `--lock-hitl` `cross` 비덮어쓰기·옵션 전환·멱등성·전체 재동기화, `generator_context.json` 내 `"audit_guards"` 0건, `self.data_root` 격리.
  3. **Stage B 검증기 & 환류 테스트:** B1/B2 JSON 스키마(`answer: bool` 거부 포함), 재귀 자가 태그 키 거부 + `--blind-tags-json` 강제 + CLI 태그 플래그 동시 전달 거부, `b1`/`b2` `draft_text` 필수, 고정밀 `guard_scan_patterns`(`REVISE`) + `--generator-safe` stdout/JSON/MD 완전 격리, `topic_keyword_hits == 0`(`REVISE`), 무조건적 `LEXICAL_OVERLAP_WARNING`(`b2` `FAIL`, `b1` `REVISE`), `cross`/`bridge` 2번째 문항 `STRUCTURAL_NOVELTY_PASS`, `pool_ingest.py` `--pool-dir`·`--force` 자기충돌 방지·`--allow-human-cleared-revise`·경로 탈출 차단·차원/유한수 검증.
  4. **프롬프트 계약 정적 테스트:** 4개 프롬프트 파일의 필수 섹션(입출력 JSON 스키마, 격리 서브에이전트 규칙, `b1/b2_positive_directive`, `hitl_overrides` 주입, `<= 8회` 잔여 예산 + HITL #2b 게이트) 존재 확인.

---

## 7. Boundaries

- **Always do:** Python stdlib-only, Read-Only 원천 자산(`mode=ro`), `fair_vectors.primary_standard` / `tk.items`만 사용, TDD(Red→Green→Refactor) 준수.
- **Ask first:** `goldilocks_thresholds` 또는 `TIER_BOOST` 가중치 변경.
- **Never do:** `01_datasets/`, `02_curriculum/`, `block_a_prime_eval/`, `sp_eval/` 수정; 생성기 컨텍스트·프롬프트·`--generator-safe` 출력에 `audit_guards_5.md` 원문·금지어 주입; `preview/*.md` 일괄 주입.

---

## 8. Success Criteria

1. `python -m unittest discover -s tests -p "test_*.py" -v` 전 테스트 100% PASS.
2. `python vector_toolkit/abc_query.py --self-test` 287/287 PASS.
3. 개선된 Stage A로 `DCI_13 × SP_04 (refine)` 및 `DCI_13 × SP_08 (cross)` 재패키징 시 `generator_context.json` 내 로컬 경로·`target_dci`·`"audit_guards"` 0건 및 `--lock-hitl` 멱등성 통과.
4. 개선된 Stage B 프롬프트 + 격리 Blind Critic + `verify_draft.py`로 **실제 문항 2건(`DCI_13 × SP_04 refine` + `DCI_13 × SP_08 cross`)** 완주(`<= 8회` 호출, `INV-1~5` 0위반, `sp_axis >= 0.85`, `GOLDILOCKS_PASS`/`STRUCTURAL_NOVELTY_PASS`, `LEXICAL_PASS`, `topic_keyword_hits >= 1`, `guard_hits` 미해소 0건, 인간 블라인드 검수 통과, `generated_pool/` 적재 검증).

---

## 9. Out of Scope (Deferred)

- 독립 LLM API 자동 오케스트레이터 (`barelm` 등) — V3.2 이연.
- 시각 자료(SVG/Matplotlib/이미지) 자동 렌더링 파이프라인 — V3.2 이연.
- 신규 초안 텍스트 기반 Block A 820D TF-IDF 실시간 인코더 — V3.2 이연.

---

## 10. Resolved Decisions (승인 완료)

1. **`hitl_overrides` 용어:** `target_dci` → `target_propositions`, `radicals` → `differentiation_hooks` 교체 확정.
2. **`refine` 골디락스 / 내용 이탈 검증:** 선택지 A 확정 (전 모드 `STRUCTURAL_NOVELTY_PASS` + `topic_keyword_hits` + `db_287` & `generated_pool/` `lexical_check`; 실시간 820D TF-IDF는 V3.2 이연).
3. **실증 파일럿 2건 대상:** 기본안 확정 — **`DCI_13 × SP_04 (refine)`** + **`DCI_13 × SP_08 (cross)`**.
