# MOO V2 Reform — 확정 설계 방향 & 미결 선택지 (2026-12-13 갱신)

> **Status:** 1차 개혁 논의·실증 버그 수정·Multivocal LR(20편) 완료 (`2026-12-13 02:33`)
> **Baseline:** `SPEC-algo-v32.md` (`C13`), `standards_distill/standards_tiered_31_llm_refined.json`, `stage_b/canonical_item.py`

## 1. 이미 완료된 기반 정비 (`2026-12-13`)
- **무손실 단일 문항 모듈 (`stage_b/canonical_item.py`)**: 쓸모없는 DB/파일 메타(`META_DROP_KEYS`)는 상시 제외, `include_answer=False` 및 `exclude_fields`로 용도별 마스킹, 의미 있는 모든 문항 정보(`stem`, `stimuli`/`stimulus_blocks`의 `text`·표 `rows`·대화 `lines`, `figure_description`/`figure_specs`, `bogi`, `choices`, 미등록 키 `extra_fields`) 100% 무손실 보존. (`moo_eval.py`, `moo_runner.py`, `verify_draft.py` 일괄 연결 + `pytest tests -q` 19/19 PASS)
- **치명 버그 6건 수정**: `kice-2028-draft-06` 표 2개 증발(`stim_blocks: 1 → 3`), 도너 `stimuli` 누락 및 JSON 중간 절단, `web_eval_bridge.py` `[:2000]` 절단, `stage_a_packager.py` Tier 2/3 시각·명제 누락, 내부 `BareLM(hydrogen-low)` Critic 기본 비활성화(`critic_provider="gemini_web"` 일원화).
- **Tier 1~3 표준 통일**: `The Core` / `Selective Variation` / `Occasional Variation (occasional_variation)` / `Occasional Example Pools (occasional_example_pool)` 전 활성 파일 동기화 완료.

## 2. 확정된 핵심 개혁 결정사항

### 2.1 과감히 삭제·단순화하는 항목
- **삭제**: V1 `human_eval_report.py` HTML 뷰어, `shallow_shortcut_flags` 신규 필드, `legacy`/`unified` 이중 모드 공존(별도 경량 함수/모듈로 분리), `prompt_chars <= 6,000자` 및 `algo_tokens <= 38K` 억지 Hard Cut, 주입 2문제 복사 상한(`0.35`) 별도 Hard Gate.
- **결과 파일 분리**: 기존 40건(`experiments/moo_results.jsonl`) 보존, 신규 체계는 **`experiments/moo_results_v2.jsonl`**로 분리 기록.

### 2.2 기출 도너 선택 & 생성 모델 라우팅
- **가중합 기출 샘플러 (`2-3` 확정)**: `KICE / G2 / G1`을 Hard Gate로 두지 않고, **출처 티어 가중치 + 벡터 유사도 + 목표 `hops` 근접도 + 사용 이력 쿨다운**을 가중합해 최적 기출을 선택한다. (공백 `cross` 셀에서만 `CONTENT_DONOR` + `STRUCTURE_DONOR` 역할 분리)
- **모델 체급 & 역할 분리 (`3-1`, `3-2`, `3-3` 확정)**:
  - **Author(생성)**: 일반 셀 `agy hydrogen-low`, 고난도 3홉 셀(`SP_11` 등)은 **`agy Neon low` 체급 상향 + 1-Shot 원칙**(억지 `revise_b2` 증축 지양).
  - **Critic & Eval**: **Gemini Web (`neon medium`)**으로 완전 일원화.

### 2.3 최소 Hard Gate + 2부류 목적함수 (`2-1`, `1-4`, `5-3` 확정)
- **최소 Hard Gate (진짜 결격 4건만)**:
  1. `INV-1..5` 구조 무결성 통과
  2. Web `neon` Blind-Solve 정답 일치 & 모호성 플래그 0건
  3. `forbidden` 교과 이탈 0건 (Tier 3는 `occasional_variation` / `occasional_example_pool` 기준 적용)
  4. 주제 키워드 이탈 0건
- **부류 1 — 의미적·품질 목적함수 $J_{\text{semantic}}$ (가중치 예: 80~85%)**:
  - 하이브리드 2단계 Eval 품질 점수 + `hops` 정합도 + 실질 다양성 `D`(주입 2문제/기존 풀 복사 과다 시 연속 감점, `1-4` 방안 2).
- **부류 2 — 기술적·효율 목적함수 $J_{\text{efficiency}}$ (가중치 예: 15~20%)**:
  - 총 비용/출력 가중 토큰 + 프롬프트 길이(글자수 연속 효율 항, `2-1`) + 호출 수.
- **최종 점수**: $J = w_{\text{sem}} J_{\text{semantic}} + w_{\text{eff}} J_{\text{efficiency}}$ (1-Champion 선발).

### 2.4 하이브리드 2단계 LLM Eval (`4-2`, `4-3`, `4-4` 확정)
- **1단계 (전 후보 독립 채점, $O(N)$)**: 정상 검수된 참조 기출(이전 방식: 동일 셀 우선 → `KICE > G2 > G1` 유사도 폴백, 단 `SP_11` 실패작 `C13` 등 비통과 문항은 앵커 제외)을 곁들인 **참조 기반 절대 루브릭 채점** (Pairwise 표면 편향 35% vs Pointwise 9% 격차 대응).
- **2단계 (상위 근접 후보 정밀 변별)**: 1단계 상위 후보들만 묶어 **소규모 위치 스왑 쌍대 비교 / 2라운드 Swiss 토너먼트**로 최종 1위 확정.

### 2.5 인간 Eval 운영 (`6-1`, `6-2` 확정)
- 대규모 변혁 중이므로 인간 Eval 툴링은 당장 만들지 않고, **목적함수 2부류 + 하이브리드 Eval로 Gen 2를 1회 가볍게 돌려 실물 문항을 확인한 뒤** 인간 개입 방식을 설계한다.

## 3. 다음 세션에서 확정·실행할 항목 (2건)
1. **287문항 DB 오염·원본 이미지(`01_datasets/` 605장) 대조 전수조사 (`4-1`)**:
   - 1단계: 코드 자동 정밀 스캔(이미지 파일 매핑 + `NFKC` Dangling Symbol 검사).
   - 2단계: 15~20문항 × 15배치 멀티모달 원본 PNG ↔ `question_json` 대조.
   - 3단계: `data_integrity_audit_287.json` 기록 및 오염 문항 패치/플래그.
2. **랜덤시드 과적합 방어안 택1 (`2-5`, Multivocal LR 기반)**:
   - **안 1 (`Paired Rotating Minibatch + Sealed Holdout`)**: 세대 내 동일 시드 공정 비교 + 세대 간 시드 회전 + 최종 승격은 봉인 Holdout 판정 (추가 호출 0회, Promptbreeder/MIPROv2 방식).
   - **안 2 (`Multi-Seed Risk-Adjusted Objective + Reflective Evolution`)**: 상위 후보 셀당 $K=2\sim3$ 시드 생성 + $\mu - \lambda \sigma$ 분산 패널티 + 실패 트레이스 반성 피드백(GEPA 방식).
