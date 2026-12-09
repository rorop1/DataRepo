# 세션 인계서 (`handoff.md`)

> **최종 업데이트:** 2026-12-09 16:55 (KST)  
> **현재 단계:** `v2_35d` 공정 벡터([fair_vectors_v2_287.json](file:///C:/Data/01_datasets/vectors/v2/fair_vectors_v2_287.json)) 및 통합 DB([unified_v2_287.db](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db)) **Block B(10D) + Block C(14D) 확정·전체 287문항 빌드·감사·정리 완료**  
> **다음 세션 주제:** **Block A(`content`, 11D) 설계 검토·고도화** (확정 후 문항 생성 파이프라인 연동)

---

## 1. 최신 완료 현황 (`01_datasets/vectors/v2/`)

v1 핵심 참조 자산([unified_287.db](file:///C:/Data/01_datasets/vectors/unified_287.db), [feature_vectors_287.json](file:///C:/Data/01_datasets/vectors/feature_vectors_287.json), [format_tags_287.jsonl](file:///C:/Data/01_datasets/vectors/format_tags_287.jsonl)) 및 원천 데이터셋(`kice2028_37/`, `mocks2022_250/`)은 **Read-Only**로 보존하고, 구형 v1 스크립트·리포트(18개) 및 v2 중간 실험·스모크 파일(19개)은 [01_datasets/vectors/old/](file:///C:/Data/01_datasets/vectors/old)로 아카이브 완료했습니다. 상세 명세와 API 예시는 [v2/README.md](file:///C:/Data/01_datasets/vectors/v2/README.md) 및 [SPEC_v2.md](file:///C:/Data/01_datasets/vectors/v2/SPEC_v2.md)를 참조하세요.

1. **Block B(`format`, 10D) 업그레이드·287문항 태깅·전수 감사 완료**
   - [tag_format_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_format_v2.py): List-First 8유형(`table`, `graph`, `exp_setup`, `model_spatial`, `photo_illust`, `process_schema`, `passage`, `dialogue`) 분해 → 10D 벡터 결정론적 산출.
   - 주요 개선: `stimuli` raw JSON `"kind": "passage"` 누출 제거(`_format_stimuli_plain`), `[실험/탐구 과정]` 절차 제외로 순수 읽기 지문만 추출, `photo_illust`·`process_schema` 분리, 선 스펙트럼 `model_spatial` 고정, 시각·표 기반 동종 다패널 `has_same_type_multi_panel_d` 추가.
   - 실행 결과([format_tags_v2_287.jsonl](file:///C:/Data/01_datasets/vectors/v2/format_tags_v2_287.jsonl)): `BareLM` 병렬(`concurrency=4`, `batch-size=8`, 36배치) **86.4초**, `calls=37`, `errors=0`, `throttles=0`, 총 `339,524` tokens.
   - 전수 감사([audit_format_v2.py](file:///C:/Data/01_datasets/vectors/v2/audit_format_v2.py), [audit_format_v2_287.json](file:///C:/Data/01_datasets/vectors/v2/audit_format_v2_287.json)):
     - Old 7D → New 10D: 고유 벡터 `31→51 (+64.5%)`, Top-1 클러스터 `90→41 (-54.4%)`, 정규화 엔트로피 `H_n` `0.4564→0.5875`, 완전충돌률 `13.20%→5.34% (-59.5%)`, 직교성 `r(A)=+0.114, r(C)=+0.102`.
     - 결정론 감사 실제 오탐 **0건**, 전 10개 차원 LOFO 순기여 확인 (`has_same_type_multi_panel_d` 최대 기여 `Δuniq=-14, Δcoll=+3.034%`).

2. **Block C(`solving`, 14D) 확정 유지**
   - [tag_solving_mechanisms_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py) / [solving_tags_v2_287.jsonl](file:///C:/Data/01_datasets/vectors/v2/solving_tags_v2_287.jsonl) / [audit_report_v2_287_clean.json](file:///C:/Data/01_datasets/vectors/v2/audit_report_v2_287_clean.json) 확정본 유지.

3. **BareLM ACP 웜 서버 통합 완료** (상세: [handoff_barelm.md](file:///C:/Data/handoff_barelm.md))
   - [tag_format_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_format_v2.py), [tag_solving_mechanisms_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py) 모두 `BareLM` (`ask_json` + `validator` + `[FORMAT CORRECTION]` 재시도 + `--concurrency 4` AIMD 병렬 + `lm.summary()` + 일별 JSONL 로깅)으로 통일 완료.

4. **`v2_35d` 벡터 JSON 및 `unified_v2_287.db` 빌드·검증 완료**
   - 빌더: [build_fair_vectors_and_db_v2.py](file:///C:/Data/01_datasets/vectors/v2/build_fair_vectors_and_db_v2.py)
   - 산출물: [fair_vectors_v2_287.json](file:///C:/Data/01_datasets/vectors/v2/fair_vectors_v2_287.json), [unified_v2_287.db](file:///C:/Data/01_datasets/vectors/v2/unified_v2_287.db)
   - **블록 구성 (총 35D, 블록별 L2 정규화, 기본 에너지 40:30:30):**
     - **Block A (`content`, 11D, `[0:11]`):** `domain_fair_1..6`, `disc_fair_물/화/생/지`, `has_secondary_std`
     - **Block B (`format`, 10D, `[11:21]`):** `fmt_table`, `fmt_graph_grp`, `fmt_graph_complex_grp`, `fmt_exp_setup`, `fmt_model_spatial`, `fmt_photo_illust`, `fmt_process_schema`, `fmt_passage_d`, `fmt_dialogue`, `has_same_type_multi_panel_d`
     - **Block C (`solving`, 14D, `[21:35]`):** `primary_pattern_4way`(4D), `solve_multi_synthesis`(1D), `reasoning_hops` one-hot(3D, $1/\sqrt{2}$), `demand_quant_compare_d`/`demand_causal_predict_d`(2D, $1/\sqrt{2}$), `unk_*_nl_d`(4D, $1/\sqrt{2}$)
   - **검증 수치:**
     - DB 무결성: `standards=31`, `questions=287`, `fair_vectors=287` (45컬럼), `v_items_full=287`, `PRAGMA foreign_key_check=[]`
     - 저장 35D 에너지 비중: Block A **0.4000** / Block B **0.3000** / Block C **0.3000** / Total **1.0000** (영벡터 **0건**)
     - 유니크 벡터(4dp): 전체 **266/287 (92.7%)**, `kice2028_37` **37/37 (100.0%)**, `mocks2022_250` **229/250 (91.6%)**

---

## 2. 다음 세션 우선 작업 (Block A 검토·고도화)

현재 Block B(10D)와 Block C(14D)는 확정되었으며, `build_fair_vectors_and_db_v2.py`는 ~1초 만에 재실행되므로 **Block A만 독립적으로 실험·개선**할 수 있는 상태입니다.

1. **Block A (`content`, 현재 11D) 진단 및 고도화**
   - 현재 `domain_fair_1..6` + `disc_fair_물/화/생/지` + `has_secondary_std`만으로 성취기준(31개) 수준 세분화, 단원 간 거리, 교과 통합도 표현력이 충분한지 정량 진단(`uniq=56/287, H_n=0.5811, coll=5.05%`).
   - 필요 시 [standards_enriched.json](file:///C:/Data/02_curriculum/standards/standards_enriched.json)의 개념/핵심지표(`core_indicators`, `ring_concepts`) 반영 여부 또는 v1 `feature_vectors_287.json` 매핑 품질 점검.
2. **후속 파이프라인 연동 (Block A 확정 후)**
   - `unified_v2_287.db`의 `v_items_full` + `search_knn` / `search_by_spec`를 Track 1-1(무그림) / Track 1-2(시각자료) / Track 2(2028 블루오션) 문항 생성 파이프라인에 연결.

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
