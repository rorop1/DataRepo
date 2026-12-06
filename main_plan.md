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
2. **보강된 교육과정 루브릭 ([standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json)):** 22개정 5종 교과서 10권 + `Atlas_New` 42p 기반 31/31 성취기준 보강 완료 (`exam_boundary` 금지선 포함).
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

### Phase 2-R2: 4대 축 반영 GEPA Round 2 실행 & 2차 인간 검수 *(다음 세션 첫 작업)*
1. **Round 2 실행 명령 (바로 실행 가능):**
   ```powershell
   # 이전 gepa_run 캐시 정리 후 새 4대 축 기준으로 실행 (소요 ~20분, 비용 $0)
   Remove-Item -Recurse -Force c:\Data\03_gepa\runs\gepa_run -ErrorAction SilentlyContinue
   python c:\Data\03_gepa\src\run_gepa_batch1.py --mode gepa --max-metric-calls 24 --max-workers 2
   ```
2. **2차 인간 검수 & A/B 판단:**
   - [batch1_exam.md](file:///C:/Data/03_gepa/runs/batch1_exam.md)에서 5대 아키타입·`[도식 묘사]` 품질을 검수하고, 남은 실패 근거를 [human_golden_rationales.json](file:///C:/Data/03_gepa/src/human_golden_rationales.json)에 누적.
   - 2.5점 고난도 문항에서 여전히 추론 깊이가 부족하면 `--gen-model "Gemini 4 Hydrogen (Medium)"` A/B 비교 진행.
3. **Phase 3 (확장):** 1배치 품질이 안정화되면 나머지 성취기준(31개 전체)으로 확장하고, 대량 배치 시 `agy_lm.py` 한 곳만 Vertex AI Gemini API(GCP `$600` 크레딧)로 교체 + `Parallel Proposals`(`PxNSampling`) 활성화.
