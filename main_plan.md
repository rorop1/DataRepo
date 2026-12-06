# Main Plan: Lean GEPA 사설 통합과학 1·2 문항 생성기

> **확정 의도 문서:** [gepa-lean-batch-intent.md](file:///C:/Data/04_docs_refs/guides/intent/gepa-lean-batch-intent.md)  
> **Z_core/Z_nuisance 가이드:** [z_core_nuisance_guide.md](file:///C:/Data/04_docs_refs/guides/z_core_nuisance_guide.md)  
> **이전 계획 아카이브:** [main plan_s0 (old).md](file:///C:/Data/Archive/main%20plan_s0%20(old).md) · [docs_s0 (old)/](file:///C:/Data/Archive/docs_s0%20(old)) · [promptcot2_plan/](file:///C:/Data/Archive/promptcot2_plan)

---

## 1. 핵심 방향: Black-box Only Lean GEPA + Human-Aligned Eval

- **핵심 전략 (확정):**
  - **Black-box Only (`agy` CLI + `gepa.optimize_anything`):** 논문 7편 검토 결과, 화이트박스 가중치 학습(GRPO/P2O)은 샘플 효율이 최대 35배 밀리고 프론티어→약한 오픈 모델 결합 시 분포 괴리로 역효과(`P2O` Appendix G)가 나며 GCP `$600` 소진이 빠름. 따라서 **가중치 학습 없이 Black-box GEPA**로 가고, GCP `$600`은 추후 대량 배치 생산(Vertex AI API)용으로 보존.
  - **API 키 0원 연결 (`agy -p` 3단 모델 분리 — 방안 A):**
    - 문항 생성(`gen_lm`): `Gemini 4 Hydrogen (Low)`
    - 블라인드 솔버(`solver_lm`) & 루브릭 Judge(`judge_lm`): `Gemini 4 Hydrogen (Medium)`
    - GEPA 반성기(`reflection_lm`): `Gemini 4 Neon (Medium)`
  - **Extensions 오버엔지니어링 컷:** `optimize_anything` + `Topic-Disjoint` 분할/분해 피드백 + `DD-GEPA` 3-컴포넌트 `dict`만 채택. `Merge`(`merge=None`), `P2O`, 커스텀 `MergeProbe` 제외.
  - **Human-in-the-Loop (Hamel/Shankar + Netflix RART):** 자동 Judge만 돌리면 단순 짝짓기 문항을 만점 처리하는 문제가 발생 → 배치 경계에서 인간 실패 근거를 [human_golden_rationales.json](file:///C:/Data/03_gepa/src/human_golden_rationales.json)에 누적해 Judge 최우선 기준으로 주입.

---

## 2. 보존된 데이터 & 문헌 자산

1. **파일럿 37 + 모의고사 250문항 자산:** [v2_2_kice_2028_samples.json](file:///C:/Data/01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json)(37건) + [v2_3_mocks_2022.json](file:///C:/Data/01_datasets/mocks2022_250/processed/json/v2_3_mocks_2022.json)(250건) + [pilot_kice25.json](file:///C:/Data/01_datasets/kice2028_37/processed/db/pilot_kice25.json).
2. **보강된 교육과정 루브릭 ([standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json)):** 22개정 5종 교과서 10권 기반 31/31 성취기준 보강 및 Dual-Channel(`generation_scope` 긍정 전용 / `audit_guards` 검수 전용) 정화 완료 (`pytest` 156/156 passed).
3. **로컬 레퍼런스 문헌 ([04_docs_refs/gepa_ref/papers/](file:///C:/Data/04_docs_refs/gepa_ref/papers), Git 추적 제외):**
   - `core/` — GEPA 원형 논문 (`2507.19457`)
   - `extensions/` — 후속 변형·진단 6편 (`optimize_anything`, `Parallel Proposals`, `DD-GEPA`, `P2O`, `GEPA Merge`, `Topic-Disjoint GEPA`)
   - `eval_and_judge/` — Netflix LLM-as-a-Judge Lifecycle (`2608.18300`, RART), Hamel/Shankar AI Evals FAQ, Anthropic Demystifying Evals for AI Agents
   - `diagram_to_text/` — 그래프·도식 자연어 변환 MLR 10편 (White 7편: `Lundgard 4-Level`, `Chart-to-Text`, `DePlot`, `VisText`, `ChartX`, `SciCap`, `CharXiv` / Grey 3편: `W3C WAI Complex Images`, `DIAGRAM Center Poet STEM`, `DAISY Extended Descriptions`)

---

## 3. 실행 로드맵 & 현황

### Phase 1: GEPA 베이스캠프 구축 & 문서 개편 *(완료)*
- [x] `gepa 0.1.4`, `dspy 3.5.0` 설치 및 공식 저장소·논문·가이드 로컬 확보
- [x] 기존 `S0`/MLR 문서 `Archive/(old)` 이관 및 계획 문서 개편

### Phase 2-R1: Lean 1-Batch 파이프라인 구현 & 1차 배치 생산 *(완료)*
- [x] [03_gepa/](file:///C:/Data/03_gepa) 4모듈(`agy_lm.py`, `data_loader.py`, `evaluator.py`, `run_gepa_batch1.py`) + 단위 테스트 구현
- [x] 3층 깔때기 평가기(L1 결정론적 하드게이트 \$0 → L2 블라인드 솔버 → L3 차원별 이진 Judge + Netflix RART 인간 골든 근거) 가동
- [x] **1차 GEPA 파일럿 결과 (`max_metric_calls=12`, 현금 \$0, 실패 0건):**
  - Topic-Disjoint 미학습 Valset: **Baseline `0.4188` → GEPA `0.8688` (`+0.4500`)**
  - 최종 Batch 1 (6문항) 평균 `0.8958` ([batch1_exam.md](file:///C:/Data/03_gepa/runs/batch1_exam.md)), 문항 6(`10통과1-01-02`) `1.000 PASS` 달성
- [x] 동일 성취기준 기출 52문항 전수 비교 → **4대 진화 축 코드 반영 완료 (`pytest` 11/11 passed):**
  1. **5대 자료 아키타입 도입:** `partial_ox_matrix`, `constraint_puzzle`, `cross_unit_fusion`, `verbalized_visual`, `unified_realworld_spec`
  2. **복잡도별 `[도식 묘사]` 프로토콜:** `Lundgard 4-Level` + `DePlot` + `DIAGRAM Center` 무스포일러 원칙 반영
  3. **장식용 미지수(Dead-Clue) 결정론적 차단:** `material_markdown`의 `㉠~㉣`/`ⓐ~ⓓ`가 발문·`<보기>`에 미사용 시 즉시 탈락
  4. **Round 2 GEPA 설정:** 기본 `max_metric_calls=24` (3개 컴포넌트 전부 진화) + `--seed-from-json` 이어달리기 지원

### Phase 2-Clean: 워크스페이스 5폴더 재편 & 루브릭/프롬프트 위생 정화 *(완료 — `722046b`, `8a7cf4f`)*
- [x] Option A 5폴더 구조(`01_datasets/`, `02_curriculum/`, `03_gepa/`, `04_docs_refs/`, `Archive/`) 재편 및 경로 일괄 동기화
- [x] 31/31 성취기준 루브릭을 **`generation_scope`**(100% 긍정·생성기 전용) / **`audit_guards`**(단원 직결·검수기 전용)로 물리 분리 (`s033_v2_dual_channel`)
- [x] 타 단원 Pink Elephant(232→0), `New Atlas`/`Part 2.x/3` 유령 인용(40→0), `consensus_semi_verbs` 스키마 용어(73→0), `generation_scope` 내 부정어·교과서 페이지 번호 전량 제거
- [x] `03_gepa/src/` 생성기 프롬프트(`ARCHETYPES`, `SEED_CANDIDATE`, `to_generation_context`)에서 논문 인용·내부 기출 ID·부정 핑크코끼리 제거 및 회귀 테스트 확보 (`pytest` **168/168 PASS**)

### Phase 2-Overhaul: GEPA 구조·기준 전면 재정비 & 기출 DB 정화 *(다음 세션 최우선 작업)*
> **원칙:** Round 2 본 실행으로 넘어가기 전에, 아래 두 가지 기반 결함을 먼저 근본적으로 해결한다.

1. **GEPA 파이프라인 구조 & 평가 기준 전면 뜯어고치기 ([03_gepa/](file:///C:/Data/03_gepa)):**
   - 현재 `03_gepa/`의 임시방편적·부실한 구조와 평가 기준을 처음부터 다시 감사하고 재설계한다.
   - 주요 점검·개편 대상:
     - 생성 파이프라인 구조(컴포넌트 분리, 아키타입 강제 방식, 기출 스니펫 주입 방식 등)
     - Layer 1~3 평가 기준(하드게이트 규칙, 블라인드 솔버 판정 로직, Judge 4차원 루브릭·가중치·이진 기준의 변별력 및 인간 기준 정합성)
     - GEPA 최적화 루프(반성 피드백 구조, train/val 분할, 후보 진화 기준)
2. **기출 데이터셋 텍스트 추출 DB·JSON 품질 정화 ([01_datasets/](file:///C:/Data/01_datasets)):**
   - **`mocks2022_250/` (학평 250문항 추출 DB/JSON — 우선 정화):**
     - `kice2028_37/`(평가원 예시 37문항) 대비 텍스트 깨짐, 누락, 오염이 다수 존재함.
     - `mocks250.db` 및 `v2_3_mocks_2022.json`의 깨진 텍스트·누락 보기/선지·오염 항목을 전수 진단하고 재추출/정화하여 37문항 수준으로 품질을 끌어올린다.
   - **`legacy_kice_10yr/` (평가원 2018~2027 과탐 10년 기출 — 후속 정비):**
     - 현재 원본 PDF(240개)와 도판 PNG(4,212장) 위주로 적재되어 있으며, 250문항 정화 이후 텍스트·문항 구조 추출 및 정제 파이프라인을 적용해 고품질 기출 풀로 확장한다.

### Phase 2-R2 (보류 → Overhaul 이후 실행): 재정비된 GEPA 실행 & 2차 인간 검수
1. `Phase 2-Overhaul` 완료 후 새 GEPA 구조·정화된 기출 DB 기준으로 본 실행 및 2차 인간 검수 진행.
2. 2.5점 고난도 문항 추론 깊이 A/B 비교 (`Hydrogen Low` vs `Hydrogen Medium`).
3. **Phase 3 (확장):** 1배치 품질이 안정화되면 나머지 성취기준(31개 전체)으로 확장하고, 대량 배치 시 `agy_lm.py` 한 곳만 Vertex AI Gemini API(GCP `$600` 크레딧)로 교체 + `Parallel Proposals`(`PxNSampling`) 활성화.
