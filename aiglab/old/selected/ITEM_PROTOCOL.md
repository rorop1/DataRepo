# AIGLab 문항 Markdown → JSON 결정론적 변환 프로토콜 (`v1.0`)

이 문서는 `C:\Workspace\aiglab\`에서 작성된 문항 `.md` 초안을 LLM 개입 없이 **100% 결정론적(Deterministic)**으로 `selected_items_v4.json` (`aiglab_items_v4_compatible`) 규격 JSON으로 변환·검증하기 위한 단일 기준(SSOT)입니다.

- **변환기 코드:** `C:\Workspace\aiglab\selected\md_to_items_json.py`
- **호환 대상:** `vector_toolkit/data/unified_v4_287.db`, `vector_toolkit/data/slot_clusters_v1.json`, `rank4_studio/canonical_item.py`

---

## 1. 문항 번호 이중 필드 정책 (`expected_q_num` vs `actual_q_num`)

모든 문항 레코드(`.md` frontmatter, `selected_items_v4.json`, `mock_blueprint_25q_v1.json`)는 **예상 문항 번호**와 **실제 문항 번호**를 분리 관리합니다.

| 필드 | 타입 | 의미 | 미확정 후보 (`aiglab/*.md`, `planned`) | 확정 합류 (`selected/`, `locked`) |
| :--- | :---: | :--- | :---: | :---: |
| `expected_q_num` | `int (1..25)` | 설계·블루프린트 기준 예상 문항 번호 | `1..25` (예: `25`) | `1..25` (블루프린트 배정 번호) |
| `actual_q_num` | `int \| null` | 시험지에 최종 확정 배치된 실제 번호 | `null` | `expected_q_num`과 동일 (또는 재배치 번호) |
| `q_num` | `int (1..25)` | 하위 호환용 파생 필드 (`canonical_item.py` 등) | `expected_q_num` | `actual_q_num` |

- **불변식(Invariant):**
  1. `actual_q_num`이 `null`이 아니면 `q_num == actual_q_num`이어야 한다.
  2. `actual_q_num`이 `null`이면 `q_num == expected_q_num`이다.
  3. `selected_items_v4.json`에 합류한 확정 문항은 블루프린트의 빈 번호에 배정되며, 기본값으로 `expected_q_num == actual_q_num`을 만족해야 한다.
  4. `selected_items_v4.json` 내부에서 `actual_q_num`은 중복될 수 없다.

---

## 2. Markdown 파일 규격 (`.md`)

### 2.1 YAML Frontmatter (필수)
파일 최상단은 반드시 `---`로 감싼 YAML frontmatter여야 합니다.

```yaml
---
id: "aig-2026-12-15-q25-0103-mainstream"       # 고유 문항 ID (필수, 중복 불가)
title: "[0103 주류] 문항 제목"                  # 문항 제목 (필수)
created_at: "2026-12-15"                        # YYYY-MM-DD (필수)
category: "주류 변형 (...)"                     # 분류 설명 (필수)
expected_q_num: 25                              # 예상 문항 번호 1..25 (필수)
actual_q_num: null                              # 실제 문항 번호 1..25 또는 null (필수)
score: 2.5                                      # 배점 1.5 | 2.0 | 2.5 (필수)
page: 6                                         # 시험지 페이지 1..6 (필수)
slot_id: "SLOT_08"                              # SLOT_01..SLOT_08 (필수)
primary_standard: "10통과2-01-03"               # 주성취기준 (필수)
secondary_standards: []                         # 부성취기준 리스트 (없으면 [])
domain_num: 4                                   # 대단원 번호 1..6 (필수)
dci_primary: "DCI_07"                           # 주 DCI 코드 (필수)
dci_secondary: []                               # 부 DCI 코드 리스트
seed_items:                                     # vector_toolkit 시드 ID 리스트 (1개 이상)
  - "kice-2028-sample-12"
reference_items: []                             # 참고 기출 ID 리스트
target_profile:
  sp_primary: "SP_07"                           # SP_01..SP_11
  hops: 3                                       # 1 | 2 | 3
  pat_6way: "c_pat_quant_calc"                  # 6종 패턴 코드
  cross_panel_link: 1                           # 0 | 1
  hidden_masking: 1.0                           # 0.0 | 0.5 | 1.0
  b_tags:
    - "b_table"
    - "b_model_spatial"
    - "b_multi_panel"
intent: "출제 의도 1문장"                       # 출제 의도 (필수)
audit_status: "passed (...)"                    # 교육과정 검수 상태 (필수)
---
```

### 2.2 본문 섹션 규격 (필수)

본문은 다음 3개 2단계 헤더(`##`)를 순서대로 포함해야 합니다.

1. **`## 문항`**
   - 제시문 및 표·자료 본문을 작성합니다.
   - 그림이 있는 경우 본문 내 위치에 `[fig1]` 태그를 두고, 설명은 반드시 `> **[그림 설명]** ...` 인용 줄로 작성합니다. (변환기가 `figure_description`으로 분리 추출하며 본문에서는 제거합니다.)
   - 발문(질문 문장, 예: `이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은? (...)`)은 `<보기>` 바로 위 독립 문단으로 작성합니다.
   - 보기는 `**<보기>**` 또는 `**\`<보기>\`**` 헤더 아래 `ㄱ.`, `ㄴ.`, `ㄷ.`으로 시작하는 줄로 작성합니다. (보기 없는 문항은 생략 가능)
   - 선지는 반드시 `①`, `②`, `③`, `④`, `⑤`로 시작하는 5개 항목을 작성합니다.
2. **`## 정답 및 해설`**
   - `- **정답:**` 줄에 원문자 정답(`①`~`⑤`) 1개를 포함합니다. (예: `- **정답:** **③ ㄱ, ㄴ**`)
   - `- **해설:**` 아래 들여쓰기 불릿(`  - ...`)으로 해설을 작성합니다.
3. **`## 출제 · 검수 메모`**
   - 설계 의도와 `audit` 검수 메모를 기록합니다. (참고 메타 섹션)

---

## 3. 결정론적 변환·검증 CLI 사용법

```powershell
# 1) 후보 마크다운 파일 프로토콜 엄격 검증 (JSON 저장 전 필수)
python C:\Workspace\aiglab\selected\md_to_items_json.py --validate C:\Workspace\aiglab\2026-12-15_*.md

# 2) 단일/복수 마크다운을 JSON으로 변환 미리보기 (stdout)
python C:\Workspace\aiglab\selected\md_to_items_json.py --convert C:\Workspace\aiglab\2026-12-15_0103_mainstream_redox_sequential_model_table.md

# 3) 기존 selected JSON들에 expected_q_num / actual_q_num 이중 필드 마이그레이션
python C:\Workspace\aiglab\selected\md_to_items_json.py --migrate-existing

# 4) 검증 통과한 문항을 실제 문항 번호로 확정하여 selected_items_v4.json에 병합
python C:\Workspace\aiglab\selected\md_to_items_json.py --merge-into-selected C:\Workspace\aiglab\2026-12-15_0103_mainstream_redox_sequential_model_table.md --actual-q 25
```
