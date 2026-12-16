# Vector Toolkit v4 (`unified_v4_287.db` SSOT)

사람과 LLM이 기출 287문항의 연속 벡터(Block A/B'/C')와 성취기준 31종 위에서 자유롭게 탐색·비교하는 경량 조회 도구입니다.

- **DB SSOT:** `vector_toolkit/data/unified_v4_287.db` (Read-Only, 287문항 · 31성취기준 · 실측 오답률 250건 · 스키마: `data/README.md`)
- **프리셋·태그 사전:** `vector_toolkit/vector_recipes.json` · **엔진:** `vector_toolkit/v4_search.py`
- **제3축 슬롯 사이드카:** `vector_toolkit/data/slot_clusters_v1.json` (전범위 실측 125 + 투영 162)
- **암묵지 메모:** `vector_toolkit/data/tacit.md`

## 1. 연속 벡터 결합 및 직관 표시 원칙
- `fair_vectors`의 **Block A(820D 교과 개념)** / **Block B'(8D 제시자료)** / **Block C'(11D 추론 구조)**를 블록별 L2 정규화 후 $\sqrt{w_A}, \sqrt{w_B}, \sqrt{w_C}$로 연속 결합합니다.
- 일반 프리셋과 `--weights`는 보조 3축(`b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking`)에 `aux_damp`(0.2)를 적용합니다.
- 다중 시드(`--items A,B`)는 블록별 평균 → L2 정규화 → $\sqrt{w}$ 결합으로 에너지 비율을 유지합니다.
- 조회 결과는 임의 클러스터 라벨(SP/DCI) 대신 **직접 속성(대단원 · 성취기준 · 홉수 · 유형 · 제시자료 · 은닉도 · 실측 오답률)**과 **연속 유사도 3분할(`A / B / C`)**으로 표시합니다.

## 2. 프리셋 (`vector_recipes.json`)

| 프리셋 | 가중치 (`A:B:C`) | 모드 | 용도 |
| :--- | :---: | :---: | :--- |
| `balanced` (기본) | `40:30:30` | `aux_damp` | 종합 유사 기출 |
| `concept` | `60:20:20` | `aux_damp` | 교과 개념·성취기준 중심 |
| `structure` | `20:40:40` | `aux_damp` | 제시자료·추론 구조 변형/융합 |
| `cross_unit_structure` | `0:30:70` | `aux_damp` | 타 단원 유사 풀이 구조 차용 |
| `same_std_variant` | `0:40:60` | `aux_damp` | 동일 성취기준 내 자료·추론 변형 비교 |
| `stimulus_only` | `0:100:0` | `core_7d` | 핵심 7D 제시자료 비교 |
| `block_a_axis` | `100:0:0` | `raw` | 교과 내용(Block A) 단독 비교 |
| `solving_only` | `0:0:100` | `aux_damp` | 순수 추론·인지 구조(Block C') 비교 |

## 3. CLI (`vector_toolkit/llm_search.py`)

- 다중 인자(`--items`, `--stds`, `--b-tag`)는 CSV(`"A,B"`)와 공백(`A B`) 모두 허용하며 UTF-8로 출력합니다. (전체 옵션: `llm_search.py <subcmd> --help`)
- **공통 필터:**
  - `--std <ID...>` 성취기준 필터 (`--primary-only`: 주성취기준만 일치)
  - `--min-hops <1..3>` 최소 추론 단계 · `--b-tag <TAG...>` 제시자료 태그(AND) · `--cross-panel <0|1>` 다중패널 연계 여부 · `--dataset <NAME>` 데이터셋 제한
  - `--with-text` 문항 본문 JSON 포함 · `--with-answer` 정답/출제의도/해설 포함 · `--format <json|md>` 출력 형식

### 3.1 유사 기출 (`neighbors`) — 시드 문항 기준 연속 유사도 · 직교 합성 · 대역 검색
```powershell
python vector_toolkit/llm_search.py neighbors --items <ITEM_ID...> [--structure-items <ITEM_ID...>] [--preset <PRESET> | --weights <A:B:C>] [--min-sim <F>] [--max-sim <F>] [--exclude-items <ITEM_ID...>] [--top-k <N>] [공통필터]
```
- `--items`: 기준 문항 1개 이상 (`--structure-items`와 함께 쓰면 **내용 Block A 시드** 역할)
- `--structure-items`: **실천·구조(Block B+C) 시드**를 별도로 지정해 내용(A) × 구조(BC) 직교 합성 검색
- `--min-sim` / `--max-sim`: 적정 거리 대역(예: `0.33~0.53`) 필터 · `--exclude-items`: 기탐색 문항 제외
- `--weights`: `A:B:C` 커스텀 비율 (`--preset` 덮어씀) · `--exclude-seed-stds`: 시드와 같은 주성취기준 제외 · `--include-seeds`: 시드 포함

### 3.2 성취기준 조회 (`standards`) — 출제/검수 역할 분리 조회
```powershell
python vector_toolkit/llm_search.py standards [--stds <STD_ID...>] --role <generate|audit|full> [--format <json|md>]
```
- `--role`: `generate`(출제용 핵심/소재) · `audit`(검수용 금지·오개념·평가기준) · `full`(전체)
- `textbook_count` (`2..5`): 검정 교과서 5종 중 수록 출판사 수 (`4~5` 공통 핵심, `2~3` 확장 소재)

### 3.3 원샷 변형·융합 번들 (`fusion-pack`) — 시드 + 이웃 + 성취기준 일괄 반환
```powershell
python vector_toolkit/llm_search.py fusion-pack --items <ITEM_ID_1..4> [--stds <STD_ID...>] [--preset <PRESET> | --weights <A:B:C>] --role <generate|audit> [--top-k <N>] [--filter-by-stds] [공통필터]
```
- 시드 본문 + 이웃 Top-K + 성취기준 + 후속 `audit_cmd`를 한 번에 반환합니다. (`--stds` 생략 시 시드의 주성취기준 사용)

### 3.4 번호·배점 제3축 검색 (`slot`) — 시험지 위치·배점 기준 연속 커널 검색
```powershell
python vector_toolkit/llm_search.py slot --list [--format <json|md>]
python vector_toolkit/llm_search.py slot --slot <SLOT_01..SLOT_08> [--include-projected] [--min-prob <0..1>] [--top-k <N>] [공통필터]
python vector_toolkit/llm_search.py slot --target-q <1..25> [--target-score <1.5|2.0|2.5>] [--target-page <1..6>] [--include-projected] [--max-proj-ratio <0..1>] [--w-pos <0..0.3>] [--alpha-a <0..1>] [--top-k <N>] [공통필터]
```
- `--target-q`: 1~25번 연속 커널 검색 (287문항 전체 점수화 · `PosFit`/`AFit`/`BCFit` 3분할)
- `--include-projected`: 고1/시안 투영 162문항 포함 · `--max-proj-ratio`: Top-K 내 투영 비중 상한 (기본 `0.40`)
- `--w-pos`: 실측 위치 보너스 강도 (기본 `0.13`) · `--alpha-a`: Block A(단원) vs BC(구조) 비중 (실측 기본 `0.40`, 투영 포함 기본 `0.45`)
