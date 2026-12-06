# 기출 문항 PDF 추출 QA 가이드 (V3 250+837문항 확장용)

> **목적:** 파일럿 37문항(2028 수능 예시 25 + 개편안 시안 12)의 PNG 전수 육안 대조에서 발견한 **35건의 추출·파싱·묘사 오류 Diff**를 자산화하여, 향후 학평 250문항 및 선별 기출 837문항 추출 시 동일한 오류가 재발하지 않도록 예방·자동 검출하기 위한 표준 가이드입니다.
>
> **Few-Shot 데이터셋:** [extraction_diff_fewshot.jsonl](file:///C:/Data/docs/extraction_qa/extraction_diff_fewshot.jsonl) (35건 전수 수록)

---

## 1. 10대 추출 실패 유형 & 대응 규칙

| # | 오류 유형 (`error_types`) | 대표 사례 | 재발 방지 규칙 |
| :-: | --- | --- | --- |
| 1 | **이미지 말풍선/자료 통째 누락** (`dialogue_image_dropped`, `figure_missing`, `has_figure_false_negative`) | `sample-07`(대화 5턴 0글자), `sample-21`(`has_figure: false` 오분류+막대그래프 누락) | 대화형 발문 뒤에 대사가 없거나, `[...에 대한 자료]` 헤더 아래가 비어 있거나, 본문에 없는 `㉠·㉡`이 `<보기>`에 나오면 즉시 이미지 육안 대조. |
| 2 | **HWP PUA 유니코드 깨짐** (`pua_unicode`) | `sample-02`(`\ue06d`), `sample-12`(`\ue0e5,\ue04f,\ue0e6`), `sample-14`, `sample-16`, `sample-21`, `draft-04` | 추출 직후 정규식 `[\ue000-\uf8ff]` 전수 스캔으로 **0건** 강제. (`\ue0e5→a`, `\ue0e6→b`, `\ue0ec→h`, `\ue04f→:`, `\ue06d→/`) |
| 3 | **분수 역전·파괴 및 `<보기>` 4분할** (`fraction_inverted`, `fraction_line_dropped`, `bogi_split_broken`) | `sample-02`(분모/분자 역전), `sample-14`(표 머리글 분수선 증발), `sample-18`(`bogi` 4개 찢어짐) | 모든 분수는 `(분자)/(분모)` 형태로 단일 줄 정규화. `bogi` 길이가 `0` 또는 `3`이 아니면 즉시 오류 플래그. |
| 4 | **아래첨자/윗첨자 이탈·소실** (`subscript_drifted`, `choices_subscript_corrupted`, `superscript_flattened`) | `sample-14`(`XO ... 2`), `sample-18`(`t ... 1`), `sample-21`(`YZ ... 2`), `sample-23`(`H O ... 2`), `sample-24`(선지 `3` 소실), `draft-06`, `draft-09` | 문장 말미 단독 숫자(`이다. 2`, `이다. 1 2`) 및 `1cm3` 평문화 패턴을 정규식으로 자동 검출. 특히 **2열 짝짓기 표 선지**의 아래첨자는 전수 검수. |
| 5 | **인라인 도형·화살표 증발** (`inline_symbol_dropped`) | `sample-12`(`○, ■, ▲` 증발 → `, , 는`), `sample-22`(`화살표( )의`) | `, ,` / `ㄱ. 는` / `( )` / `(\n)` 패턴을 자동 탐지해 이미지에서 도형·화살표 기호 복원. |
| 6 | **페이지 푸터·사이드바 오염** (`footer_pollution`, `sidebar_pollution`) | `sample-10`(`3 구 영역`), `sample-19`(`5 구 영역`), `sample-25`(`* 확인 사항...`), `draft-08`(`통 합 과 학`) | 선지 ⑤ 말미의 `구 영역`, `과학탐구`, `* 확인 사항` 및 세로 사이드바 텍스트 자동 스트립. |
| 7 | **발문 단서·조건 누락 & 1줄 잘림** (`stem_condition_dropped`, `stem_truncated`, `stem_duplicated`) | `draft-05`(`학생 A의 결론이 타당할 때` 누락), `draft-06`(`(단, ...)` 누락), 평가원 15건 `stem` 1줄 잘림 | `stem`은 도입 문장 + 하단 질문 + `(단, ...)` 단서를 누락 없이 합치고, 본문 불릿은 `stimuli`에만 둬 중복 제거. |
| 8 | **2단 표 뒤섞임 & 표 내 미니 그래프 누락** (`two_column_table_interleaved`, `table_order_broken`, `figure_in_table_missing`) | `sample-01, 02, 10`, `sample-23`(2단 표+본문 엉킴), `sample-24`(표 셀 내 원그래프 누락) | 표는 반드시 마크다운 표로 재구성하고, 빈 셀이 실제로 빈칸인지 이미지(원그래프·이온 모형)인지 대조. |
| 9 | **밑줄 끝 경계 누락 & 시각 수치 오독** (`underline_scope_lost`, `visual_count_misread`, `visual_value_misread`) | `sample-01, 03, 05, 06`, `draft-08, 09`(밑줄 범위), `draft-04`(눈금 5→7~8), `draft-10`(세균 8→10) | 밑줄은 `㉠ [밑줄: ...]`으로 끝 경계 명시. 입자·세포·눈금 수는 구역별로 1개씩 카운트해 검산. |
| 10 | **텍스트 묘사 내 정답 스포일러 금지** (`answer_spoiler_in_description`) | `draft-12`(`<자료 2>` 이미지에 없는 단위 `℃, hPa`와 `-> 기온/이슬점` 매핑 선기재) | **[최우선 원칙]** 이미지에 적혀 있지 않은 물리량 이름·단위·정답 추론 결과를 묘사에 절대 쓰지 않는다. 관측 가능한 시각 사실만 기술한다. |

---

## 2. 자동 1차 QA 검증 스크립트 (250/837문항 추출 직후 필수 실행)

새 기출 배치 추출 후, 아래 7개 자동 검증을 먼저 돌려 **0건**이 될 때까지 정제한 뒤 육안 검수로 넘어갑니다.

```python
import json, re

PUA_RE = re.compile(r'[\ue000-\uf8ff]')
DRIFT_SUB_RE = re.compile(r'(?:이다|한다|된다)\.\s*[0-9](?:\s+[0-9])?$')
EMPTY_PAREN_RE = re.compile(r'\(\s*\)')
EMPTY_SYMBOL_RE = re.compile(r'(?:^|\n)\s*,\s*,|ㄱ\.\s+는\s')
FOOTER_RE = re.compile(r'(구\s*영역|과학탐구|확인\s*사항|통\s*합\s*과\s*학)')

def audit_items(items):
    issues = []
    for x in items:
        qid = x['id']
        q = x['question']
        blob = json.dumps(q, ensure_ascii=False)
        if PUA_RE.search(blob):
            issues.append((qid, 'PUA_UNICODE'))
        if FOOTER_RE.search(blob):
            issues.append((qid, 'FOOTER_OR_SIDEBAR'))
        if EMPTY_PAREN_RE.search(blob) or EMPTY_SYMBOL_RE.search(blob):
            issues.append((qid, 'INLINE_SYMBOL_DROPPED'))
        if len(q.get('bogi', [])) not in (0, 3):
            issues.append((qid, f"BAD_BOGI_COUNT:{len(q.get('bogi', []))}"))
        if len(q.get('choices', [])) != 5:
            issues.append((qid, f"BAD_CHOICES_COUNT:{len(q.get('choices', []))}"))
        if all(len(c.strip()) <= 2 for c in q.get('choices', [])):
            issues.append((qid, 'IMAGE_ONLY_CHOICES'))
        for b in q.get('bogi', []):
            if DRIFT_SUB_RE.search(b.strip()):
                issues.append((qid, f'SUBSCRIPT_DRIFT:{b}'))
    return issues
```

---

## 3. LLM 추출·텍스트화 프롬프트 주입용 Few-Shot 활용법

1. **자동 추출 보정 시:** [extraction_diff_fewshot.jsonl](file:///C:/Data/docs/extraction_qa/extraction_diff_fewshot.jsonl)에서 `severity == "critical"` 10건을 우선 Few-Shot으로 프롬프트에 주입합니다.
2. **유형별 집중 보정 시:** `error_types` 태그(예: `inline_symbol_dropped`, `answer_spoiler_in_description`, `choices_subscript_corrupted`)로 필터링해 해당 유형의 Before → After 쌍을 참조시킵니다.
3. **V3 확장(250 + 837문항) 파이프라인 순서:**
   - ① PDF 텍스트 추출 + 문항별 PNG 크롭
   - ② 위 2절 파이썬 자동 QA 스캔 (PUA·푸터·아래첨자·도형 증발·선지/보기 개수)
   - ③ 플래그 문항 + `has_figure: true` 문항 + 대화형/표 문항 이미지 렌더링 대조 (Few-Shot 규칙 적용)
   - ④ 최종 무결성 검증 통과 후 JSON/JSONL 확정
