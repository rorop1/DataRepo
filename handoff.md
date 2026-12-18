# KICE (평가원) 통합과학 시험지 직접 PDF 조판 엔진 — Handoff

> **작성일:** 2026-12-18  
> **현재 상태:** **Phase 1 + 입력 전처리/경고 파이프라인 완료** (Pure-Python 직접 PDF 조판 엔진 + 읽기 전용 `warning.py` + `preprocess.md` + `tests/test_warning.py` 회귀 테스트 3 passed + exam01 원본 HTML 오류/Q23 빈 조건 박스 수정 후 전 페이지 Vision 스모크 테스트 통과) / **병행 트랙:** `aiglab/LabforJSJ` 정석준T 비기출 66제 **1차 Eval (Round 1)** 완료 (`jsj_eval_round1.md`)  
> **다음 단계:** **Phase 2** (`placeholder box` 24개 도판을 평가원 스타일 벡터/그림으로 교체) 및 **LabforJSJ Round 2 Eval** 이어가기

---

## 1. 프로젝트 목표 및 핵심 원칙 (Hard Constraints)

1. **목표:** 정본 시험지 JSON([exam_25q_6pages_final_exam01.json](file:///C:/Workspace/aiglab/exams/exam01/exam_25q_6pages_final_exam01.json), 25문항 B4 6페이지 통합과학 모의고사) 및 향후 생성될 시험지 JSON을 **실제 한국교육과정평가원(KICE) 공식 PDF와 동일한 수준의 PDF**로 직접 렌더링하는 **재사용 가능한 조판 파이프라인** 구축. *(레거시 `.html` 입력도 하위 호환 유지)*
2. **Chromium 완전 배제 (Approach B 채택):**
   - 초기 Approach A(Patched TTF + HTML/CSS → Chromium PDF)는 Chromium의 줄 단위 자간/어간 분배 한계(`㉠은` vs `㉡과 ㉢은`, `(가)` 주변 공백, `A 시기` vs `B 시기` 비일관성)로 인해 폐기.
   - **현재 엔진은 Pure-Python 직접 PDF 생성 (`ReportLab` + `fontTools` + `PyMuPDF`)**으로 모든 글리프 좌표·장평(`95% Tz`)·자간/어간 압축 및 균등 배분을 0.001pt 단위로 직접 제어.
3. **공식 평가원 PDF만 레퍼런스로 사용:**
   - **시도교육청(학력평가) PDF는 렌더링 규격이 다르므로 엄격히 Out of Scope.**
   - **모방 HWP 양식 파일(`.hwp` 등)은 오염(원본 PDF와 렌더링 차이 존재)으로 간주하여 절대 참고하지 않음.**
   - `C:\Workspace\Archive` 폴더는 읽기 전용으로 유지(원본 수정 금지).
4. **용어 규칙:** 미구현 도판 영역은 반드시 **`placeholder box`**로 호칭 (`null box` 사용 금지).
5. **검증 원칙:** 시각·레이아웃 변경 후에는 반드시 PyMuPDF로 고해상도 PNG 크롭을 추출해 **Vision 모델로 스모크 테스트** 수행.

---

## 2. 주요 파일 및 디렉터리 구조

| 경로 | 역할 | 상태 |
|---|---|---|
| `C:\Workspace\aiglab\render_kice_pdf_py.py` | **메인 Pure-Python KICE 직접 PDF 조판 엔진** (`.json` 정본 직접 입력 + `.html` 하위 호환) | **Active (Canonical)** |
| `C:\Workspace\aiglab\warning.py` | **읽기 전용 사전 경고 체커** (`.json` 정본 + `.html` 지원, `--body-only`, `--json`, `--strict`) | **Active (Canonical)** |
| `C:\Workspace\aiglab\preprocess.md` | **전처리·경고 워크플로 및 단일 파이프라인 운영 강도 가이드** (1~10회차 vs 11+회차) | **Active** |
| `C:\Workspace\tests\test_warning.py` | `warning.py` JSON + HTML 회귀 테스트 (`pytest`) | **Active** |
| `C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01.json` | **정본 입력 시험지 JSON** (25문항, 6페이지, `warning.py` 0 warnings) | **Canonical Input** |
| `C:\Workspace\aiglab\old\selected\selected_items_v4.json` | 수정 전 초기 버그 원본 JSON (회귀 테스트 픽스처) | Backup Fixture |
| `C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01_kice.pdf` | **최종 출력 PDF** (JSON 직접 렌더링, B4 6페이지, Type3 0개, 전 페이지 Vision 통과) | **Canonical Output** |
| `C:\Workspace\aiglab\old\exam_25q_6pages_final_v4.html` | 파생 검수용 HTML (레거시 하위 호환 참고) | Legacy Preview |
| `C:\Workspace\aiglab\kice_render_assets\` | Archive에서 선별 추출한 Tier 1·2 렌더링 에셋 묶음 | Active Assets |
| ├─ `fonts\hft_ttf\` | `SMJ.ttf`, `JGT.ttf`, `GMJ.ttf`, `TEJMJ.ttf`, `TEJGT.ttf`, `TEDNR.ttf`, `TESGR.ttf` | Active |
| ├─ `fonts\native_ttf\` | `HYHWPEQ.TTF`, `batang.ttf` | Active |
| ├─ `layout_refs\` | 평가원 공식 PDF 원본 (`2028 예시문항 통합과학`, `2021~2027 수능/6·9월 모평` 등) | Reference Only |
| ├─ `figures_287\` | 기존 287문항 평가원 도판 이미지 (Phase 2 스타일 레퍼런스) | Phase 2 Ref |
| ├─ `fewshot_archetypes\` | 도판 유형별 퓨샷 아키타입 (Phase 2 레퍼런스) | Phase 2 Ref |
| ├─ `eq_pua\`, `guides\` | 수식/가이드 참고자료 | Reference |
| `C:\Workspace\aiglab\render_kice_pdf.py` | 구 Chromium 기반 렌더러 (폐기됨, 정리 가능) | Deprecated |
| `C:\Workspace\aiglab\patch_kice_fonts.py` | 구 Approach A용 폰트 패처 (폐기됨) | Deprecated |
| `C:\Workspace\aiglab\exam_25q_6pages_final_v4_kice_py.pdf` | 구 임시 출력물 (삭제 가능) | Obsolete |

### 실행 커맨드
```powershell
# 1) 사전 경고 확인 (읽기 전용; 이상 발견 시 에이전트가 정본 JSON in-place 수정)
python C:\Workspace\aiglab\warning.py C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01.json --strict

# 2) KICE PDF 직접 조판 렌더링 (정본 JSON 직접 입력)
python C:\Workspace\aiglab\render_kice_pdf_py.py `
  --input C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01.json `
  --output C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01_kice.pdf

# 3) warning.py 회귀 테스트 (JSON + HTML)
pytest C:\Workspace\tests\test_warning.py -v
```
*(전처리·경고 루프 상세 및 1~10회차/11+회차 운영 강도는 [preprocess.md](file:///C:/Workspace/aiglab/preprocess.md) 참고)*

---

## 3. Phase 1 완료 내역 (15개 평가원 공식 PDF 역공학 결과 반영)

### 3.1 페이지 지오메트리 & 크롬 (2028 예시문항 + 2021~2027 평가원 실측)
- **용지:** B4 (`841.92 × 1191.12 pt`), 좌단 `x0 = 87.90pt`, 우단 `x0 = 436.50pt`, 단폭 `COL_W = 317.52pt`, 중앙 구분선 `x = 420.96pt`.
- **정렬 축:** 본문 내어쓰기 축 `INDENT_AXIS = 11.28pt`, 박스 좌측 `BOX_LEFT_REL = 11.20pt`, 박스 폭 `BOX_W = 306.32pt`.
- **1페이지 헤더:** 좌상단 페이지 번호 `1` (`TEJMJ 31pt`), 제목 (`TEDNR 19.5pt`), 캡슐 `제 4 교시` (`GMJ 18pt`, `roundRect`), `과학탐구 영역` (`TESGR 36pt`) + `(통합과학)` (`TESGR 25pt`), 하단 단일 구분선 `1.14pt`.
- **2~6페이지 헤더:** 중앙 `과학탐구 영역` (`TESGR 26pt`), 짝수 우측 `(통합과학) N` / 홀수 좌측 `N (통합과학)` (`TESGR 19.5pt` + `TEJMJ 30pt`), 단일 구분선 `1.14pt`.
- **하단 크롬:** 대각선 페이지 번호 박스 (`50.5 × 22pt`, `0.36pt` 선), 6페이지 우단 하단 전폭 `* 확인 사항` 박스 (`317.5pt`, `0.36pt` 선, `JGT 10.6pt`, `◦` 내어쓰기).

### 3.2 타이포그래피 & HWP 줄 단위 압축/양쪽맞춤 엔진
- **본문 기준:** `SMJ 11.21pt`, 장평 `95% (Tz=95)`, 한글 폭 `10.320pt (0.9206em)`, 어간 `5.160pt (0.500×han)`, 줄간격 `16.75pt`.
- **특수 글리프 보정:**
  - 원문자 `㉠~㉧`, `ⓐ~ⓖ`, `①~⑤` (`BATANG`): `10.320pt` (`1.000×han`).
  - 괄호: `'(' = 4.086pt`, `')'` 한글 앞 `3.835pt` / 공백 앞 `4.086pt`.
  - 로마숫자 `Ⅰ, Ⅱ, Ⅲ` (`BATANG`): 잉크 bbox 기반 과도한 좌우 사이드베어링 제거.
  - 수식 폰트 `HYHWPEQ`: 베이스라인 `+0.064em` 보정으로 `SMJ`와 시각적 중심 일치.
  - 위/아래 첨자(`<sub>`, `<sup>`, 유니코드 `₀~₉`, `XCl_a`): `0.68×fs`, 정밀 오프셋 및 커닝 적용.
- **HWP 줄 단위 압축(Compression) + 균등 배분(Justification):**
  - 공식 평가원 PDF 60%의 줄이 음수 압축을 사용해 다음 어절을 끌어올리는 패턴을 역공학해 구현.
  - 압축 시 어간 우선 `-0.55pt` 흡수 후 잔여량을 어간:자간 `3:1`로 분배; 확장 시 어간 `+0.35pt` 흡수 후 `d_ch / d_sp = 0.15` 분배.
  - PDF 텍스트 검색 보존을 위해 공백 위치에 실제 `' '` 글리프(`BATANG`) 출력.
- **선지 그리드:** 공식 5열 탭(`11.3 / 72.5 / 133.8 / 195.1 / 256.3 pt`, `⑤ ㄱ, ㄴ, ㄷ`까지 5열 수용), 3+2열 탭, 1열 원문자 내어쓰기 자동 분기.
- **`<보 기>` & 자료 박스:** `0.36pt` 테두리, `<보 기>` 상단 중앙 절개 및 `ㄱ.` `18.5pt` 내어쓰기, 자료 박스 본문 `SMJ 11.21pt` + `◦` 불릿 + `[자료]`/`[실험 과정]` 소제목 `JGT` + `<br>` 줄바꿈 처리.

### 3.3 표(Table) 렌더링 (12개 평가원 공식 PDF 표 Vision 감사 기반)
- **테두리/배경:** 외곽선 1회 + 내부 가로/세로선 각 1회만 그려 중복 두꺼워짐 제거 (`0.36pt` 균일, 회색 헤더 음영 0%).
- **수직 50:50 정중앙:** 실제 폰트 잉크 상·하단(`+0.78em ~ -0.04em`) 기준으로 `ink_h = (N-1)*t_dy + 0.82*t_fs`, `start_y = ry + (rh - (N-1)*t_dy)/2 + 0.37*t_fs` 적용 → 1줄·다줄 셀 모두 상하 50:50 정중앙.
- **열 단위 수평 정렬 통일:** 헤더는 항상 중앙 정렬; 본문 열에 장문 서술 셀(`>15자` 또는 폭 92% 초과)이 1개라도 있으면 해당 열 본문 전체를 좌측 정렬로 통일하되 단독 1~2자 기호(`㉠`, `Ⅰ`, `Y` 등)는 중앙 정렬 유지; 그 외 단답/수치 열은 중앙 정렬.
- **표 내부 폰트:** 한글 `JGT 10.02pt`, 영문·숫자 `SMJ`/`HYHWPEQ` 명조·수식 계열, 로마숫자·도형(`Ⅰ, Ⅱ, ◆, ▲, ●, □`) `BATANG`.
- **컴팩트 중앙 배치:** 단답/수치 중심 표(Q11, Q22, Q24)는 단 전폭 대신 `74~90%` 폭으로 축소·값 열 균등화 후 단 중앙 배치; 서술형 표(Q4, Q18, Q25)는 전폭(`306.32pt`) 유지.

---

## 4. Phase 2 계획 (다음 세션 작업)

현재 `exam_25q_6pages_final_exam01_kice.pdf`에는 24개의 도판이 점선 `placeholder box`(`[PLACEHOLDER BOX · 도판 미구현]` + 상세 `[그림 설명]`)로 렌더링되어 있음.

### 다음 세션 권장 진행 순서
1. **24개 `[그림 설명]` 전수 분류 (난이도·유형별 티어링):**
   - 예: (a) 좌표 그래프/막대·누적막대/스펙트럼 (Matplotlib/SVG 벡터), (b) 실험 장치·회로·역학/화학 모식도 (SVG 벡터), (c) 지질 단면/판 구조/생태·세포 도식 (SVG 또는 하이브리드).
2. **`render_kice_pdf_py.py`에 도판 삽입 슬롯 추가:**
   - `Block("placeholder", ...)`에서 해당 문항의 생성된 도판 파일(벡터 PDF/SVG → `svglib`/`reportlab` 또는 고해상도 600dpi PNG/직접 PDF Form XObject)이 존재하면 `placeholder box` 대신 실제 도판을 `BOX_W` 기준 중앙 정렬로 임베딩하고, 미구현 문항은 기존 `placeholder box`로 자동 fallback.
3. **평가원 도판 스타일 규격화:**
   - `C:\Workspace\aiglab\kice_render_assets\figures_287\` 및 `fewshot_archetypes\`에서 선 굵기, 화살표 촉, 축 라벨 폰트(`JGT`/`SMJ`/`HYHWPEQ`), 음영(그레이스케일/해칭) 규격을 맞춰 구현.
4. **단계별 구현 및 Vision 스모크 테스트:**
   - 쉬운 그래프/모식도부터 배치 단위로 구현 → PDF 재렌더링 → 문항별 크롭 Vision 검증 (라벨 겹침, 가독성, 페이지 넘침 여부 확인).
5. **선택 정리 작업:**
   - 더 이상 쓰지 않는 `exam_25q_6pages_final_v4_kice_py.pdf`, 구 Chromium 스크립트(`render_kice_pdf.py`, `patch_kice_fonts.py`), 잠겨 있던 `layout_refs\평가원 과탐 양식.hwp` 정리 여부 확인.

---

## 5. LabforJSJ — 정석준T 이과반 N제 출제 DNA 해부 & Eval 트랙

> **목적:** `aiglab` 문항 생성 품질을 정석준T 이과반 N제(시즌2·실모급 ★★★★~★★★★★) 수준으로 끌어올리기 위해, 비기출 66문항을 차례대로 해부·평가(Eval)하여 출제 설계 DNA로 체화.

### 관련 파일
- `C:\Workspace\aiglab\LabforJSJ\jsjguide.md` — 비기출 66문항 전수 해부서 및 6대 설계 연산자(`[OP-1]`~`[OP-6]`).
- `C:\Workspace\aiglab\LabforJSJ\jeongseokjun_zero_all_questions_final.json` — 시즌 제로 총 91문항 원문/자료/해설 정본 JSON.
- `C:\Workspace\aiglab\LabforJSJ\jsj_eval_round1.md` — **1차 Eval 리포트 (Round 1)** (사용자 Eval 원문 + 표준 학술 용어 정리 + AI 사견 + 종합 인사이트).

### Round 1 진행 내역 (2026-12-18)
- **평가 문항 (10문항 제시 중 8문항 완료):** `#04(02-2)`, `#13(09-1)`, `#20(12-5)`, `#26(14-5)`, `#43(20-2)`, `#51(22-4)`, `#56(23-4)`, `#66(25-5)` *(미평가: `#10(06-1)`, `#35(18-4)`)*
- **핵심 도출 인사이트 (`jsjguide.md` 보강 후보 3축):**
  1. **역문제(변형지표)의 2단계 계층화:** 단순 정량 역산형(`#04`) vs 정량 + CSP(케이스 분류·매칭) 결합형(`#26`).
  2. **마스킹 위계의 분리:** 2개 마스킹(이진 스위치, $2!=2$) vs 3개 이상 마스킹(다중 분기 탐색 트리·역추적 탐색, $3!=6$, 관계 복잡도 이론상 인지적 상전이 지점).
  3. **표상 간섭(Representational Interference) 레버:** 유사 스케일(`1, 2, 3...`, 원자가 전자수 vs 원자번호) 또는 동일 물리 차원·공간 이미지(등수온선 깊이 vs 해수면 높이 편차)의 동시 배치로 인한 작업기억 간섭·속성 대체·단조성 편향. 좋은 변별 vs 나쁜 피로감의 제어 기준 수립 필요.

### 다음 세션 작업 (Round 2)
- 미평가 2문항(`#10`, `#35`) 포함 또는 남은 비기출 56문항 중 다음 배치 10문항을 추출해 **Round 2 Eval** 진행 (`jsj_eval_round2.md` 축적).
- Round 누적 결과를 바탕으로 `jsjguide.md`의 설계 연산자 및 `aiglab` 문항 생성 프롬프트/스펙에 반영.

