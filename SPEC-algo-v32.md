# Spec Delta: Algo V3.2 (`C13` MOO 실증 승격 + Goodhart 방어 게이트)

Status: promoted from MOO empirical evaluation (40 trials across 16 configs, 4 cells)  
Baseline: `SPEC-algo-v31.md`  
Created: 2026-12-12

---

## 1. MOO 실증 근거 (40 Trials 통합 재채점 기준)

Goodhart's Law 방어 게이트(`BLIND_SOLVE_AMBIGUITY`, `JUDGE_QUALITY_FLOOR(f5 < 0.35)`, `topic_keyword_hit_count` 복구)를 전 40건에 소급 통일 적용한 결과, **`C13`이 4대 축 모두에서 압도적 1위**로 검증되었다.

| 지표 | `C13` (4셀 평균) | 차순위 (`C12`, 4셀) | 기존 V3.1 기준선 (`C00`, 2셀) |
|---|---:|---:|---:|
| **Hard Gate 통과율** | **75% (3/4)** | 25% (1/4) | 0% (0/2) |
| **`f1` (구조 충실도)** | 0.979 | 1.000 | 0.973 |
| **`f2` (블라인드 풀이·무모호성)** | **1.000** | 0.925 | 1.000 |
| **`f3` (참신성·주제 정합성)** | 0.731 | 0.759 | 0.816 |
| **`f4` (교과 안전성)** | **1.000** | 1.000 | 1.000 |
| **`f5` (기출 블라인드 맞대결)** | **0.664** (`SP_04`: 0.875, `SP_08`: 0.750, `SP_07 bridge`: **1.000**) | 0.508 | 0.094 |
| **`f6` (비용·호출 효율)** | **0.516** (2회 호출) | 0.350 | 0.398 |
| **`f7` (컨텍스트·핸드오프)** | **0.863** (0 핸드오프) | 0.611 | 0.685 |
| **`UtopiaDist` (낮을수록 우수)** | **0.662** | 0.935 | 1.147 |

### 4대 축 주효과(Ablation) 확정
- **`topology` → `trap_first_reverse`**: 기존 `serial_patch` 대비 `f5`(0.477 vs 0.397), `f6`(0.524 vs 0.378), `f7`(0.911 vs 0.668), Feasible(38% vs 10%) 전 항목 우위.
- **`guard_policy` → `explicit_boundary`**: `strict_hidden`(Feasible 0%, `f4=0.708`) 대비 압도적 안전성(`f4=0.938`, Feasible 25%) 및 최고 품질(`f5=0.440`). Pink Elephant 우려는 실증적으로 기각됨.
- **`donor_policy` → `tier_boost_3`**: `zero_donor`는 홀드아웃에서 키워드 누락(`f3=0.000`) 및 가드 위반을 유발; `tier_boost_3`이 최고 `f5`(0.389) 달성.
- **`critic_mode` → `blind_solve`**: `tag_with_key`(Feasible 0%) 대비 `blind_solve`(Feasible 17%, `f5=0.342`) 우위.

---

## 2. V3.1 → V3.2 주요 변경 사항

1. **실전 프롬프트 세트(`stage_b/prompts/`) 확정**:
   - `stage_b/prompts/trap_first_author.md`
   - `stage_b/prompts/blind_solve_critic.md`
   - `stage_b/prompts/revise_b2.md`
   - `stage_b/prompts/orchestration_v32.md`
2. **Goodhart's Law 방어 게이트 (`experiments/moo_eval.py`)**:
   - `BLIND_SOLVE_AMBIGUITY`: `ambiguity_flag_count > 0` 즉시 탈락.
   - `JUDGE_QUALITY_FLOOR`: `f5 < 0.35` 즉시 탈락(효율만으로 Rank 1 오염 차단).
   - `topic_keyword_hit_count`: `standards_enriched.json` 리스트 구조 파싱 버그 수정으로 주제 이탈 시 `f3 = 0.0` 정상 작동.
3. **단일 세션 Subagent 오케스트레이터 (`experiments/web_eval_bridge.py`, `eval_model: neon medium`)**:
   - Author/Algorithm Critic은 `BareLM`에서 실행해 `f6/f7` 정밀 계측 유지.
   - Eval Harness(Blind-Solve & Pairwise Judge)는 `GEMINI_WEB_ORCHESTRATOR.md` 단일 진입점으로 컨텍스트 격리 Subagent 병렬 실행.
4. **Coverage-Tiered 31개 성취기준 스펙 연결 및 무절단 주입 (`2026-12-12` 추가)**:
   - `standards_distill/standards_tiered_31_llm_refined.json` (`74.42%↓`, 단원당 평균 `4,485.9자`, Tier 3 `example_pool` 4건 / `avoid` 27건, 통일 1줄 `role`)을 `stage_a_packager.py`, `verify_draft.py`, `moo_eval.py`, `moo_runner.py`, `web_eval_bridge.py`에 기본 연결하고 기존 `[:800]`/`[:1000]`/`[:2000]` 절단을 제거(`pytest 15/15 PASS`).
   - Block A(`K=22` + TF-IDF)는 도너 검색 지도로 동결 유지하고, `C13` 4셀 1:1 A/B 회귀 검증 후 Warm-Start Gen 2 부분 MOO로 진행한다.

---

## 3. 알려진 한계 및 후속 과제 (Human-Guided MOO 트랙)

- **`SP_11` (고난도 3홉 복합 개체 퍼즐)**: `DCI_17_SP_11_refine` 홀드아웃에서 `C04, C05, C12, C13` 4개 설정 모두 `f5 = 0.031~0.125`로 탈락했다. 3홉 제약 전파 퍼즐은 향후 `SP_11` 전용 제약 우선 역설계(`puzzle_constraint_first`) 또는 상위 추론 모델 라우팅(Gen 2b+)으로 공략한다.
- **세대별 전 문항 인간 평가(Human-Guided MOO) 의무화**: 앞으로 모든 추가 MOO 세대는 `--import-web-eval` 완료 직후 해당 세대의 **모든 최종 문항(`b2_draft.json`) 전문 + 자동 지표(`f1..f7`) + Judge 평을 사용자에게 전부 출력해 직접 Eval을 받은 뒤**, 그 피드백을 반영해 다음 세대 변이를 설계한다.
