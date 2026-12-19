# KICE 시험지 JSON 전처리·경고 워크플로 (`preprocess.md`)

> **원칙:** **정본(Source of Truth)은 시험지 JSON**([exam_25q_6pages_final_exam01.json](file:///C:/Workspace/aiglab/exams/exam01/exam_25q_6pages_final_exam01.json))이다. 과잉 코드·과잉 지침을 피하고, 코드는 입력 JSON을 절대 자동 수정하지 않고 **읽기 전용 경고**만 출력하며, 실제 탐색·수정은 에이전트가 **정본 JSON에 직접(in-place)** 수행한다. *(레거시 `.html` 입력도 하위 호환 지원)*

---

## 1. 역할 분리

| 구성 요소 | 역할 | 금지 사항 |
|---|---|---|
| [preprocess.py](file:///C:/Workspace/aiglab/preprocess.py) | 1회 원본 자동 백업(`old/*.orig.bak.json`) + 엣지케이스 없는 100% 결정론적 정규화(`[2.0점]`→`[2점]`, `~`→`∼`, `^°C`→`℃`, `〈보기〉`→`<보기>`, 유니코드 첨자→`<sub>`/`<sup>`, 인라인 백틱 제거) | 문맥 의존 수식 변수 등 모호한 항목의 휴리스틱 자동 치환 |
| [warning.py](file:///C:/Workspace/aiglab/warning.py) | 입력 JSON/HTML의 남은 표기·구조 이상을 읽기 전용 경고로 출력 (`SCORE_MISMATCH`, `UNTAGGED_MATH_VAR` 등) | 입력 파일 수정 |
| [render_kice_pdf_py.py](file:///C:/Workspace/aiglab/render_kice_pdf_py.py) | 순수 KICE PDF 조판 엔진 (`GMJ` 번호, `ENSMJI` `$...$` 이탤릭, `<보 기>` 밀착, 닫는 질문 1자 들여쓰기) + 렌더 전 비차단 경고 요약 출력 | 문항별 일회성 오타 땜질·휴리스틱 변수 추측 |
| **에이전트 (LLM)** | `preprocess.py` 실행 후 남은 모호한 경고만 문맥 판단해 정본 JSON 직접 수정 → 렌더링 → 시각 스모크테스트 | 사본 남발, 결정론적 기계 치환 수동 반복 |

---

## 2. 표준 실행 루프 및 운영 강도 (단일 파이프라인 유지)

시험지 개수와 무관하게 **파이프라인 구조는 하나로 통일**하고, 단계에 따라 **운영 강도**만 조절합니다.

1. **결정론적 자동 전처리 + 잔여 경고 확인:**
   ```powershell
   python C:\Workspace\aiglab\preprocess.py C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01.json
   ```
   *(100% 결정론적 규칙을 즉시 반영하고, 남은 모호한 경고만 출력. 읽기 전용 확인은 `warning.py <exam.json> --body-only --strict` 사용)*
2. **모호한 경고만 정본 JSON in-place 수정:** 에이전트가 1단계에서 남은 경고(예: `UNTAGGED_MATH_VAR`, `SCORE_MISSING`)만 문맥을 확인해 정본 JSON에 직접 반영.
3. **PDF 렌더링:** `render_kice_pdf_py.py --input <exam.json> --output <exam_kice.pdf>` 실행.
4. **렌더 후 확인:** 결정론적 PDF 검증(폰트·배점·들여쓰기) + Vision 스모크테스트로 시각 이상 확인.

### 운영 강도 가이드
- **초반 (1~10회차 시험지):** 아직 안 겪어본 새 입력 오류가 나올 수 있으므로, 4단계 Vision 확인을 꼼꼼히 수행한다. 실제로 1번 이상 터진 반복 가능한 실수 유형만 `warning.py`에 3~5줄씩 경험 기반으로 추가한다(미리 상상해서 규칙을 쌓지 않는다).
- **안정화 이후 (11+회차 시험지):** 주요 오류 패턴이 이미 `warning.py`에 누적되어 대부분 1단계에서 사전 차단되므로, 같은 루프를 유지하되 `warning.py` 수정 없이 4단계 Vision은 빠른 최종 확인 수준으로 가볍게 통과한다.

---

## 3. 기존 렌더러 땜질 → `warning.py` 경고 이관 매핑

이전 세션([HTML Exam PDF Rendering Resources](conversation://d564fd55-630f-4a6e-b389-e96a3a61a19c))에서 [render_kice_pdf_py.py](file:///C:/Workspace/aiglab/render_kice_pdf_py.py)에 땜질로 들어갔던 항목과 아예 누락됐던 항목을 `warning.py`의 9개 경고 코드로 통합했습니다.

| 경고 코드 | 기존 위치 / 상태 | 탐지 대상 (원본 exam01 기준 실제 사례) |
|---|---|---|
| `SUSPECT_SCRIPT_TAG` | `render_kice_pdf_py.py` L709 하드코딩(`H<sub>2O</sub>`) | 대문자 원소 포함 또는 과도하게 긴 `<sub>`/`<sup>` (Q7 `H<sub>2O</sub>`) |
| `RAW_TEX_SCRIPT` | `render_kice_pdf_py.py` L269, L288 땜질 | 미변환 `_a`, `^°C`, `$...$`, `\times` 등 (Q17 `^°C`, Q25 `XCl_a`) |
| `UNICODE_SCRIPT` | `render_kice_pdf_py.py` L280-323 런타임 분리 | `Batang` 전각 가짜 공백 유발 유니코드 첨자 (Q3 `³`, Q9 `KNO₃`, Q25 `Cl⁻, Xᵃ⁺`) |
| `ASCII_TILDE` | `render_kice_pdf_py.py` L272-276 부분 치환(태그 경계 누락) | ASCII `~` 범위 기호 (Q7, 8, 14, 16 `0~ t₀`, 18, 19, 21, 24, 25) |
| `UNEXPECTED_STRONG` | `render_kice_pdf_py.py` L710 우회 | `[소제목]` 외 본문 `<strong>` 오용 (Q11 `식물 → 풀벌레 X → 새 Y`, Q21, Q24) |
| `FULLWIDTH_BOGI` | `render_kice_pdf_py.py` L270 땜질 | `〈보기〉` 전각 꺾쇠 |
| `STRAY_CODE_TAG` | 기존 미검사(파서 무시) | 마크다운 변환 잔재 `<code>` 태그 (다수 문항) |
| `SCORE_MISSING` | **기존 미탐지(PDF에 누락 잔존)** | `.m-score` 대비 본문 `[X.X점]` 누락 (Q3, Q11, Q24, Q25) |
| `SCORE_MISMATCH` | **기존 미탐지(PDF에 불일치 잔존)** | `.m-score`와 본문 배점 형식 불일치 (Q8: `2.0점` vs `[2점]`) |
| `UNSTRUCTURED_QUOTE_BOX` | **1차 Vision 스모크 테스트에서 신규 발견** | `.quote-box` 내부에 `<p>`/`<li>` 없이 평문·`<br>`만 있어 빈 박스로 출력됨 (Q23) |

> **정리 메모:** 원본 HTML이 위 경고 기준으로 정리되면, [render_kice_pdf_py.py](file:///C:/Workspace/aiglab/render_kice_pdf_py.py)의 L269(`^°C`), L270(`〈보기〉`), L288(`_a`), L709(`H<sub>2O</sub>`) 일회성 땜질은 제거할 수 있습니다.

---

## 4. 테스트 계획 (초기 버그 회귀 검증 — 스모크 테스트 별도)

### 기준 데이터(Fixture) 확보 근거
- `exam_25q_6pages_final_v4.html`과 렌더러 파일은 git untracked 상태라 `git diff`는 없으나, **현재 [exam_25q_6pages_final_v4.html](file:///C:/Workspace/aiglab/old/exam_25q_6pages_final_v4.html) 자체가 이전 세션에서 한 번도 수정되지 않은 최초 버그 원본**입니다.
- `warning.py` 초기 실행 기준 **총 71건(`body=34`, `fig-box=37`)**의 경고가 확인되었으며, 이전 세션에서 확인된 8종 버그가 모두 포함되어 있습니다.

### 검증 단계 (2단계 + 선택 1회성)

1. **T1 — 회귀 탐지 단위 테스트 (`tests/test_warning.py` 작성 예정)**
   - 원본 [exam_25q_6pages_final_v4.html](file:///C:/Workspace/aiglab/old/exam_25q_6pages_final_v4.html)을 읽기 전용 픽스처로 입력해 아래 필수 탐지 항목이 100% 일치하는지 검증:
     - `SCORE_MISSING`: Q3, Q11, Q24, Q25 (4건)
     - `SCORE_MISMATCH`: Q8 (1건)
     - `SUSPECT_SCRIPT_TAG`: Q7 `<sub>2O</sub>` (body + fig-box 2건)
     - `RAW_TEX_SCRIPT`: Q17 `^°`, Q25 `XCl_a` (2건)
     - `UNICODE_SCRIPT`: Q3 `³`, Q9 `₃/⁻`, Q25 `⁻/ᵃ⁺/ᵇ⁺/ᶜ⁺`
     - `ASCII_TILDE`: Q7, Q16(`0~ t₀` 태그 경계 포함), Q18, Q24, Q25 등
     - `UNEXPECTED_STRONG`: Q11 `식물 → 풀벌레 X → 새 Y` 포함
   - 합성 미니 HTML 픽스처로 `FULLWIDTH_BOGI`(`〈보기〉`), 정상 문항 `0 warnings`, `--body-only` / `--strict` 종료코드 동작 검증.
2. **T2 — 수정 후 0-Warning 게이트 검증**
   - 원본 HTML을 에이전트가 정리(또는 임시 복사본에서 정리)한 뒤 `python warning.py <file> --body-only --strict`가 종료코드 `0`(경고 0건)을 반환하는지 확인.
3. **T3 (선택 · 1회성) — 렌더러 일회성 땜질 정리**
   - 반복 파이프라인 단계가 아닌 선택 정리 작업. 필요 시에만 `render_kice_pdf_py.py`의 1문항 하드코딩(`H<sub>2O</sub>` 등)을 제거하고 스모크 테스트로 확인.
