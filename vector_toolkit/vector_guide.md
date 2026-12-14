# Vector Toolkit v4 가이드 (`unified_v4_287.db` SSOT · 2-Track)

> **단일 진실 공급원(SSOT):** `03_vectors/unified_v4_287.db` (읽기 전용, 287문항 · 31개 성취기준)  
> **설정·프리셋:** `vector_toolkit/vector_recipes.json` (`v2.1.0`)  
> **공통 검색 엔진:** `vector_toolkit/v4_search.py` (Track 1 CLI와 Track 2 Rank4 Studio가 동일 수식·프리셋·역할 투영 공유)

---

## 1. 벡터 구조 및 결합 원칙

`unified_v4_287.db`의 `fair_vectors` 테이블은 3개 블록을 분리 저장하며, 검색 시 런타임에 블록별 L2 정규화 후 $\sqrt{w_A}, \sqrt{w_B}, \sqrt{w_C}$ 에너지 가중치로 결합합니다.

- **Block A (`820D`):** 교과 개념(TF-IDF v3.1) + 성취기준 + 교과군 꼬리 5차원(`815..819`: `disc_물`, `disc_화`, `disc_생`, `disc_지`, `disc_2-03`)
- **Block B' (`8D`):** 제시자료 표상(`b_table`, `b_graph`, `b_exp_setup`, `b_model_spatial`, `b_process_schema`, `b_photo_illust`, `b_text_narrative`, `b_multi_panel`)
- **Block C' (`11D`):** 6대 추론 원형(`c_pat_*`) + 추론 홉(`c_hops_1..3`) + `c_cross_panel_link` + `c_hidden_masking`
- **다중 시드(`--items A,B`) 결합:** 결합된 839D를 평균 내지 않고 **블록별로 먼저 평균 → 블록별 L2 정규화 → $\sqrt{w}$ 결합**해 이종 단원 시드에서도 요청한 `wA:wB:wC` 에너지 비율을 유지합니다.
- **DB 불변식 주의:** `questions.standard_ids_json`은 리태깅 이전 원시값이므로 조회 금지. `v4_search.py`는 `fair_vectors.primary_standard` + `questions.secondary_standard_ids_json`만 사용합니다.

---

## 2. 주요 프리셋 (`vector_recipes.json`)

| 프리셋 | 가중치 (`A:B:C`) | 특수 옵션 | 용도 |
| :--- | :---: | :--- | :--- |
| `balanced` (`default`) | `40 : 30 : 30` | - | 단원·제시자료·추론 방식 종합 유사 기출 검색 |
| `concept` | `60 : 20 : 20` | - | 교과 개념·성취기준 중심 유사 기출 검색 |
| `structure` | `20 : 40 : 40` | - | 제시자료·추론 구조 중심 변형/융합 기출 검색 |
| `sp_axis` | `0 : 23.5 : 76.5` | `use_sp_subweights=true` | 확정 열 축(`SP_01~11`) 공간 기준 단원 횡단 구조 검색 |
| `stimulus_only` | `0 : 100 : 0` | `b_core_7d_only=true` | `b_multi_panel` 제외 핵심 7D 제시자료 형태 비교 |
| `block_a_axis` | `100 : 0 : 0` | - | 교과 내용(DCI) 축 기준 동일 개념 기출 검색 |
| `solving_only` | `0 : 0 : 100` | - | 순수 추론·인지 구조(Block C') 비교 |

*(임의 비율은 `--weights 0:50:50`처럼 지정 가능하며, 지정 시 프리셋 가중치를 덮어쓰고 서브가중치는 비활성화됩니다.)*

---

## 3. Track 1 — LLM 검색·출제·검수 CLI (`vector_toolkit/llm_search.py`)

Windows PowerShell 5.1과 POSIX 셸 모두에서 안전하게 동작하도록 `--items`/`--stds`는 **따옴표 CSV(`"A,B"`)와 공백 분할(`A B`)을 모두 허용**하며, UTF-8 출력을 강제합니다. 숫자 벡터 배열(`block_a/b/c`)은 절대 출력하지 않습니다.

### 3.1 유사 기출 탐색 (`neighbors`)
```powershell
python vector_toolkit/llm_search.py neighbors `
  --items "mock-2026-09-g2-07,kice-2028-draft-09" `
  --preset structure --min-hops 2 --b-tag table --top-k 10 --format md
```
- 주요 필터: `--std "1-02-04"`(기본 `primary+secondary`, `--primary-only` 지원), `--exclude-seed-stds`, `--min-hops 2`, `--b-tag table,multi_panel`(AND 조건), `--cross-panel 1`, `--dataset kice2028`, `--with-text`, `--with-answer`.
- 없는 ID·중복 ID·음수/`0:0:0` 가중치는 즉시 종료코드 `2`로 실패하며, 필터 결과 0건 시 묵시적으로 필터를 완화하지 않습니다.

### 3.2 성취기준 역할 분리 조회 (`standards`)
```powershell
# 출제용 (generation_scope + ring_concepts + consensus_semi_verbs + explanation / audit_guards 제외)
python vector_toolkit/llm_search.py standards --stds "10통과1-02-04,10통과1-03-05" --role generate

# 검수용 (audit_guards + quant_ceiling + explanation + core_indicators / 시각·주변개념 제외)
python vector_toolkit/llm_search.py standards --stds "10통과1-02-04,10통과1-03-05" --role audit
```

### 3.3 원샷 변형·융합 번들 (`fusion-pack`)
```powershell
python vector_toolkit/llm_search.py fusion-pack `
  --items "mock-2026-09-g2-07,kice-2028-draft-09" `
  --stds "10통과1-02-04,10통과1-03-05" `
  --preset structure --role generate --top-k 8
```
- 1~4개 `--items`와 타깃 `--stds`(생략 시 시드의 `primary_standard` 자동 사용)를 받아 **① 시드 문항 본문·구조 + ② 이웃 Top-K + ③ 출제용 성취기준 + ④ 후속 검수 커맨드(`audit_cmd`)**를 한 번에 출력합니다.
- 독립 검수가 필요할 때는 새 세션(또는 별도 에이전트)에서 출력된 `audit_cmd`를 실행해 검수합니다.

---

## 4. Track 2 — Rank4 Studio 연동 워크플로

1. Rank4 Studio(`rank4_studio/start_rank4_studio.bat`)에서 기출 카드를 오픈/공개합니다.
2. 카드 툴바에서 대상 문항(`1·A` ~ `4·D` / `모두`)을 선택한 뒤 **`🌱 Vector Seed 복사`**를 클릭합니다.
   - 블라인드 안전: 이미 공개된 카드만 포함하며 미공개 카드를 자동 오픈하지 않습니다.
   - `mixed31`의 AI 카드는 DB에 없으므로 자동 제외됩니다.
3. 복사된 `[Rank4 Vector Seed]` 블록을 LLM 채팅에 붙여넣으면, 포함된 `next_cmd`(`fusion-pack --role generate`)와 `audit_cmd`(`standards --role audit`)로 바로 2단계 출제·검수를 이어갈 수 있습니다.
4. 속성별 수동 복사가 필요할 때는 카드 속성 블록의 `standards_gen` / `standards_audit` 행을 사용합니다.
