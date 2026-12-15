# Vector Toolkit v4 가이드 (`unified_v4_287.db` SSOT · 2-Track)

> **DB SSOT:** `vector_toolkit/data/unified_v4_287.db` (Read-Only, 287문항 · 31성취기준, Raw L2 블록 · 스키마/재빌드: `data/README.md`)  
> **스키마·태그 사전·프리셋:** `vector_toolkit/vector_recipes.json` (`v2.3.0`)  
> **공통 검색 엔진:** `vector_toolkit/v4_search.py` (Track 1 CLI · Track 2 Rank4 Studio 공유)

---

## 1. 벡터 결합 원칙

- `fair_vectors`의 Block A(820D) / B'(8D) / C'(11D)를 런타임에 블록별 L2 정규화 후 $\sqrt{w_A}, \sqrt{w_B}, \sqrt{w_C}$로 결합합니다. (각 차원 정의·불변식은 `vector_recipes.json` 참조)
- **기본 모드 (`aux_damp`):** 일반 프리셋과 `--weights` 커스텀 검색에는 보조 3축(`b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking`)에 `aux_damp`(0.2)가 적용됩니다.
- **다중 시드(`--items A,B`):** 블록별 평균 → 블록별 L2 정규화 → $\sqrt{w}$ 결합으로 이종 단원 시드에서도 에너지 비율을 유지합니다.

---

## 2. 주요 프리셋 (`vector_recipes.json`)

| 프리셋 | 가중치 (`A:B:C`) | 예외 모드 | 용도 |
| :--- | :---: | :---: | :--- |
| `balanced` (`default`) | `40 : 30 : 30` | - | 종합 유사 기출 검색 |
| `concept` | `60 : 20 : 20` | - | 교과 개념·성취기준 중심 검색 |
| `structure` | `20 : 40 : 40` | - | 제시자료·추론 구조 중심 변형/융합 검색 |
| `sp_axis` | `0 : 23.5 : 76.5` | `sp` | 확정 SP 열 축 기준 단원 횡단 뼈대 검색 |
| `stimulus_only` | `0 : 100 : 0` | `core_7d` | `b_multi_panel` 제외 핵심 7D 제시자료 비교 |
| `block_a_axis` | `100 : 0 : 0` | `raw` | 교과 내용(DCI) 축 동일 개념 검색 |
| `solving_only` | `0 : 0 : 100` | - | 순수 추론·인지 구조(Block C') 비교 |

---

## 3. Track 1 — LLM CLI (`vector_toolkit/llm_search.py`)

`--items`/`--stds`는 따옴표 CSV(`"A,B"`)와 공백 분할(`A B`) 모두 허용하며 UTF-8 출력을 강제합니다. 숫자 벡터 배열은 출력하지 않습니다.

### 3.1 유사 기출 탐색 (`neighbors`)
```powershell
python vector_toolkit/llm_search.py neighbors `
  --items "mock-2026-09-g2-07,kice-2028-draft-09" `
  --preset structure --min-hops 2 --b-tag table --top-k 10 --format md
```
- 필터: `--std "1-02-04"`(`--primary-only` 지원), `--exclude-seed-stds`, `--min-hops 2`, `--b-tag table,multi_panel`(AND), `--cross-panel 1`, `--dataset kice2028`, `--with-text`, `--with-answer`.
- 잘못된 ID·중복 ID·비정상 가중치는 종료코드 `2`로 실패하며, 0건 시 필터를 묵시적으로 완화하지 않습니다.

### 3.2 성취기준 역할 분리 조회 (`standards`)
```powershell
python vector_toolkit/llm_search.py standards --stds "10통과1-02-04,10통과1-03-05" --role generate
python vector_toolkit/llm_search.py standards --stds "10통과1-02-04,10통과1-03-05" --role audit
```
- `df` (`2..5`): 2022 개정 통합과학 검정 교과서 **5종 중 합의 수록 출판사 수** (`4~5` = 전/대다수 교과서 공통 핵심, `2~3` = 일부 교과서 소재·확장 맥락). 모든 `standards` JSON 응답 최상단에 `df_scale` 힌트가 자동 포함됩니다.

### 3.3 원샷 변형·융합 번들 (`fusion-pack`)
```powershell
python vector_toolkit/llm_search.py fusion-pack `
  --items "mock-2026-09-g2-07,kice-2028-draft-09" `
  --stds "10통과1-02-04,10통과1-03-05" `
  --preset structure --role generate --top-k 8
```
- 1~4개 `--items`와 타깃 `--stds`(생략 시 시드의 `primary_standard`)로 시드 본문 + 이웃 Top-K + 출제용 성취기준 + 후속 `audit_cmd`를 한 번에 출력합니다.

---

## 4. Track 2 — Rank4 Studio 연동

1. `rank4_studio/rank4_tui.bat`으로 서버를 실행해 카드를 공개한 뒤 대상 문항(`1·A`~`4·D`/`모두`)을 선택해 **`🌱 Vector Seed 복사`** 클릭(미공개·AI 카드 자동 제외).
2. 복사된 블록의 `next_cmd`(`fusion-pack --role generate`)와 `audit_cmd`(`standards --role audit`)로 2단계 출제·검수를 이어갑니다.
