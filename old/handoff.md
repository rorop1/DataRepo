# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-10 06:55 (KST)  
> **현재 단계:** `v2_67d` 공정 벡터·통합 DB([unified_v2_287.db](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db)) 확정 및 **31개 성취기준 출제경향성 프로파일 + Block B+C 횡단 클러스터(k=14) 분석 파이프라인(`01_datasets/trends/`, Stage 1·2b·3) 전체 실행·검증 완료**  
> **다음 단계:** `standards_enriched.json`의 `ring_concepts`/`core_indicators` 정제 → 이후 `standard_profiles.json`·`cluster_map.json`·`unified_v2_287.db` 기반 2단계 문항 생성 파이프라인(Track 1-1/1-2/2) 운용

---

## 1. 최신 완료 현황 (`01_datasets/vectors/v2/`)

v1 핵심 참조 자산([unified_287.db](file:///C:/Data/01_datasets/vectors/unified_287.db), [feature_vectors_287.json](file:///C:/Data/01_datasets/vectors/feature_vectors_287.json), [format_tags_287.jsonl](file:///C:/Data/01_datasets/vectors/format_tags_287.jsonl)) 및 원천 데이터셋(`kice2028_37/`, `mocks2022_250/`)은 **Read-Only**로 보존하고, 구형 v1 스크립트·리포트(18개) 및 v2 중간 실험·스모크 파일(19개)은 [01_datasets/vectors/old/](file:///C:/Data/01_datasets/vectors/old)로 아카이브 완료했습니다. 상세 명세와 전체 결정론·LLM 규칙·API 예시는 [UNIFIED_VECTOR_DB_GUIDE.md](file:///C:/Data/01_datasets/vectors/v2/UNIFIED_VECTOR_DB_GUIDE.md), [v2/README.md](file:///C:/Data/01_datasets/vectors/v2/README.md), [SPEC_v2.md](file:///C:/Data/01_datasets/vectors/v2/SPEC_v2.md)를 참조하세요.

1. **Block A(`content`, 42D) 3단 계층 인코딩 + 공동 주성취 방안 A-1 대칭 인코딩 + `2-03` 5D 교과 축 확정 완료**
   - 3단 계층 인코딩(`성취기준 31D 50% : 대단원 6D 25% : 교과 5D 25%`, `has_secondary_std`는 SQL 메타 전용).
   - **공동 주성취기준 방안 A-1 대칭 인코딩 (2026-12-09):** 원천 35문항(평가원 11 + 고2 16 + 고1 8)의 공동 주성취(`len(standard_ids) == 2`)를 보존하고, `build_fair_vectors_and_db_v2.py`에서 모든 `standard_ids`를 31D 성취기준·6D 대단원·5D 교과 3계층에 대칭 가중치 `1.0`으로 반영(287문항 검증 0오류). `trends` 파이프라인은 **방안 B-2**(양쪽 성취기준에 1.0 전체 포함 + `primary_solo`/`primary_fused` 분리 집계 + 프롬프트 `[4-A]`/`[4-B]` 분리) 적용.
   - **5D 교과 축 (`물/화/생/지/2-03`):** `10통과2-03-*` 포함 문항에 `2-03` 태그를 결정론적 자동 활성화(`2-03-01`은 `생` 동시 부여), `2-03-03/04`의 억지 `물` 제거, `encode_spec_to_blocks`에 `STD_TO_DISC` 자동 폴백 추가.
   - Block A 고유 패턴 `80 → 90` 증가, 3계층 불일치·영벡터 **0건**.

2. **Block B(`format`, 11D) 업그레이드·287문항 태깅·독립 통계 검증 & 표 그룹 정규화 완료**
   - [tag_format_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_format_v2.py): List-First 8유형(`table`, `graph`, `exp_setup`, `model_spatial`, `photo_illust`, `process_schema`, `passage`, `dialogue`) 분해 + `is_numeric_table` 추출.
   - 주요 개선: `stimuli` raw JSON `"kind": "passage"` 누출 제거, `[실험/탐구 과정]` 절차 제외, `photo_illust`·`process_schema` 분리, 선 스펙트럼 `model_spatial` 고정, 동종 다패널 `has_same_type_multi_panel_d` 추가.
   - **수치 표 vs 정성 표 분리 (10D → 11D, `75:25` 비대칭 그룹 정규화):** 기존 표 단독 28문항 내 수치 표(13)·정성 표(15) `cos=1.00` 충돌을 `(fmt_table_grp, fmt_table_numeric_grp)` (`정성 (1.0, 0.0)`, `수치 (√0.75, 0.5)`, 그룹 에너지 `1.0`)로 해소. Block A·C 기준 Wilcoxon 검정에서 `50:50` 대비 3대 프리셋 `table` 순도(`+2.0~2.5%p, p<0.01`)·`Type-Jaccard`(`+1.4~1.6%p, p<0.05`)·직교성 모두 우위 확인.
   - 최종 지표(N=287): 고유 벡터 `31→51→58`, $H_n$ `0.4564→0.5875→0.6131`, 완전충돌률 `13.20%→5.34%→4.73%`, `Eff.Rank 7.84/11`, `Unsup Sil(k=8) 0.606`, 결정론 감사 오탐 **0건**.

3. **Block C(`solving`, 14D) 중심 붕괴·꼬리 진단 및 `BalInd` 리밸런싱 완료**
   - [tag_solving_mechanisms_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py) / [solving_tags_v2_287.jsonl](file:///C:/Data/01_datasets/vectors/v2/solving_tags_v2_287.jsonl) 확정 태그 유지(LLM 재호출 0원).
   - 진단 결과: 기존 인코딩은 `pat_concept`(32.5% 에너지) 독식 + `unk_*` 이중 감쇠(`nl × 1/√2`)로 `unk` 4D 합계 에너지가 `8.0%`(4대 킬러 꼬리 `4.1%`)에 불과했고, 가짜 싱글턴(`1-NN ≥ 0.90`)이 `88.3%`에 달함.
   - **`BalInd` 리밸런싱 적용:** `pattern=0.85`, `solve_multi_synthesis=1/√2`(독립), `hops=1/√2`, `demand=0.60`(독립), `unk=nl 1.0`(이중 감쇠 제거).
   - 개선 결과: `Eff.Rank 6.97→7.54/14`, `unk` 에너지 `8.0%→16.7%`, 4대 킬러 꼬리(`hops3`+`unk3`) `4.1%→7.2%` (1.8배), `tier` 순도 `60.3%→65.9%` 개선과 동시에 비지도 클러스터링(`Sil 0.564`)·`pat(99.7%)`·`syn(91.6%)`·`dq(90.9%)` 보존.

4. **BareLM ACP 웜 서버 통합 완료** (상세: [handoff_barelm.md](file:///C:/Data/handoff_barelm.md))
   - [tag_format_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_format_v2.py), [tag_solving_mechanisms_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py) 모두 `BareLM` (`ask_json` + `validator` + `[FORMAT CORRECTION]` 재시도 + `--concurrency 4` AIMD 병렬 + `lm.summary()` + 일별 JSONL 로깅)으로 통일 완료.

5. **`v2_67d` 벡터 JSON 및 `unified_v2_287.db` 빌드·검증 완료**
   - 빌더: [build_fair_vectors_and_db_v2.py](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py)
   - 산출물: [fair_vectors_v2_287.json](file:///C:/Data/01_datasets/vectors/v2/fair_vectors_v2_287.json), [unified_v2_287.db](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db), [UNIFIED_VECTOR_DB_GUIDE.md](file:///C:/Data/01_datasets/vectors/v2/UNIFIED_VECTOR_DB_GUIDE.md)
   - **블록 구성 (총 67D, 블록별 L2 정규화, 기본 에너지 40:30:30):**
     - **Block A (`content`, 42D, `[0:42]`):** 3단 계층 (`50:25:25`) — `std_10통과*`(31D, 50%), `domain_fair_1..6`(6D, 25%), `disc_fair_물/화/생/지/2-03`(5D, 25%) (`has_secondary_std`는 SQL 메타 전용)
     - **Block B (`format`, 11D, `[42:53]`):** `(fmt_table_grp, fmt_table_numeric_grp)`(75:25 그룹 1.0), `(fmt_graph_grp, fmt_graph_complex_grp)`(50:50 그룹 1.0), `fmt_exp_setup`, `fmt_model_spatial`, `fmt_photo_illust`, `fmt_process_schema`, `fmt_passage_d`($1/\sqrt{2}$), `fmt_dialogue`, `has_same_type_multi_panel_d`($1/\sqrt{2}$)
     - **Block C (`solving`, 14D, `[53:67]`):** `BalInd` — `primary_pattern_4way`(4D, `0.85`), `solve_multi_synthesis`(1D, $1/\sqrt{2}$), `reasoning_hops` one-hot(3D, $1/\sqrt{2}$), `demand_quant_compare_d`/`demand_causal_predict_d`(2D, `0.60`), `unk_*_nl_d`(4D, `1.0`, `0/0.5/0.8/1.0`)
   - **검증 수치:**
     - DB 무결성: `standards=31`, `questions=287` (단독 252 + 공동 주성취 35, 방안 A-1), `fair_vectors=287` (46컬럼), `v_items_full=287`, `PRAGMA foreign_key_check=[]`
     - 저장 67D 에너지 비중: Block A **0.4000** (`std 0.50 : dom 0.25 : disc 0.25`) / Block B **0.3000** / Block C **0.3000** / Total **1.0000** (영벡터 **0건**)
     - 3-Block 직교성: `r(A,B)=+0.1378`, `r(B,C)=+0.1154`, `r(A,C)=+0.1399`
     - 유니크 벡터(4dp): 전체 **272/287 (94.8%)**, `kice2028_37` **37/37 (100.0%)**, `mocks2022_250` **235/250 (94.0%)** *(Block A 90 / Block B 58 / Block C 133)*

6. **성취기준·클러스터 출제경향성 분석 파이프라인 (`01_datasets/trends/`, Stage 1·2b·3) 완료 (2026-12-10)**
   - **코드 & 테스트:** `src/tier_presets.py`, `src/compute_stats_and_clusters.py`, `src/synthesize_profiles.py`, `src/render_overview_md.py` (`pytest C:\Data\01_datasets\trends\tests -v` — **18 passed**).
   - **Stage 2b 프롬프트 경량화:** `synthesize_profiles.py` 헤더·지시문 내부 메모/미사여구 제거(방안 1) + `제시자료`와 중복되는 `발문` 생략 및 역할 태그(`SOLO` / `FUSED:...` / `SEC(host:...)`) 단축(방안 2) 적용 (`10통과1-02-03` 기준 `38,045자 → 36,231자`, `-1,814자`).
   - **Stage 2b (`--mode full --concurrency 5`) & Stage 3 (`--mode full`) 실행 결과:**
     - 모델/설정: `gemini-4-hydrogen-low` (`headroom_mode=conservative`, `candidate_a_free` / `k=14`), 소요 `173.7초`, 총 `33회` 호출(31개 성취기준 + 14클러스터 라벨링 1회 + 검증기 자동 재시도 1회), 오류 `0` / 스로틀 `0`, 총 `810,925` 토큰(`input 606,286` / `output 204,639`).
     - 정합성 검증: 공동 주성취 매칭 `31/31`, 부성취 매칭 `31/31`, `blueprint_prompt_card` 길이 검증 `31/31`, 14/14 클러스터 `label_ko`·`borrowing_notes` 라벨링 완료.
   - **최종 산출물 (`01_datasets/trends/outputs/`):**
     - [standard_profiles.json](file:///C:/Data/01_datasets/trends/outputs/standard_profiles.json) (31개 성취기준 프로파일, 806KB)
     - [cluster_map.json](file:///C:/Data/01_datasets/trends/outputs/cluster_map.json) (Block B+C 30:70, `CA_01`~`CA_14` 14개 문항 원형 클러스터 + 한국어 라벨·차용 가이드)
     - [trend_overview.md](file:///C:/Data/01_datasets/trends/outputs/trend_overview.md) (6대단원×14클러스터 매트릭스, 클러스터 카탈로그, 31개 성취기준 요약표)
     - `standards_md/<성취기준ID>.md` (31개 개별 상세 리포트)

---

## 2. 다음 세션 로드맵

`v2_67d` 벡터·통합 DB(Block A 42D + Block B 11D + Block C 14D)와 31개 성취기준·14개 클러스터 출제경향성 분석 산출물(`01_datasets/trends/outputs/`)이 모두 완료되었습니다. Track 운용에 들어가기 전, 성취기준 루브릭 정제를 중간 단계로 먼저 수행합니다.

### [중간 단계 — 다음 세션 우선] 31개 성취기준별 `ring_concepts` / `core_indicators` 정리
- **대상:** [standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json) (31개 성취기준, 현재 성취기준당 중앙값 ~20KB / `ring_concepts` 총 1,160개·중앙값 34개 / `core_propositions` 256개 / `curriculum_keywords` 430개 / `allowed_verbs` 314개)
- **정리 포인트:**
  1. `ring_concepts`: 일반 명사·노이즈·중복/동의어 병합 및 `df=2`(330개, 28.4%) 경계 항목 정제, 문항 생성/검수 시 실질적으로 쓰이는 개념·허용 역할(`allowed_role`) 중심으로 압축.
  2. `core_indicators`: `core_propositions` / `curriculum_keywords` / `allowed_verbs` 간 중복·모호 표현 정리 및 `generation_scope` / `audit_guards`와의 역할 경계 정합성 점검.
  3. 정리 완료 후 [build_fair_vectors_and_db_v2.py](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py) 재실행으로 `unified_v2_287.db`의 `standards` 테이블 동기화 (벡터 수치 무변동 검증).

### [다음 단계 — 후속] Track 1-1 / 1-2 / Track 2 문항 생성 파이프라인 운용
1. `unified_v2_287.db`의 `v_items_full` + `search_knn` / `search_by_spec`를 Track 1-1(무그림) / Track 1-2(시각자료) / Track 2(2028 블루오션) 문항 생성 파이프라인에 연결.
2. 정리된 `ring_concepts` / `core_indicators` 및 Dual-Channel 루브릭(`generation_scope` / `audit_guards`)을 결합한 생성·검수 루프 운용.

---

## 3. 운영 제약 및 주의사항

- **v1 및 원천 데이터 Read-Only 유지:** `01_datasets/vectors/unified_287.db`, `feature_vectors_287.json`, `format_tags_287.jsonl`, `kice2028_37/`, `mocks2022_250/`는 절대 수정하지 않습니다.
- **LLM 태깅:** 설치된 `barelm` 패키지(`BareLM`, `gemini-4-hydrogen-low`, `concurrency=4`, `ask_json`+`validator`) 사용.
- **작업 범위 분리:** 프롬프트/스키마 깎기(S1)와 287문항 전체 실행(S2)을 명확히 분리하고, 287문항 전체 실행 전에는 반드시 사용자 승인을 받습니다.
- **빠른 재빌드·감사 명령 (PowerShell):**
  ```powershell
  python C:\Data\01_datasets\vectors\v2\build_fair_vectors_and_db_v2.py
  python C:\Data\01_datasets\vectors\v2\audit_format_v2.py
  ```
