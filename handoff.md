# KICE 통합과학 PDF 조판 엔진 & LabforJSJ Eval — Handoff

> **업데이트:** 2026-12-19  
> **트랙 A (PDF 조판):** Phase 1 완료 (Pure-Python 직접 PDF 조판 + `warning.py` + `tests/test_warning.py` 통과) → **다음: Phase 2 (`placeholder box` 24개 도판 구현)**  
> **트랙 B (LabforJSJ Eval):** Round 1·2·3·4·5·6 **전원 완료** (`jsj_eval_round1.md` ~ `jsj_eval_round6.md`, 누적 **66/66문항 전수 완료**) → **다음: 66제 종합 인사이트를 `jsjguide.md` 및 `aiglab` 출제 스펙에 통합 반영**

---

## 1. 트랙 A — KICE 직접 PDF 조판 엔진

### 핵심 원칙 (Hard Constraints)
1. **Pure-Python 직접 조판:** `ReportLab + fontTools + PyMuPDF`로 정본 시험지 JSON을 B4 6페이지 KICE 공식 PDF 수준으로 직접 렌더링 (Chromium 배제, 레거시 `.html` 하위 호환).
2. **레퍼런스 제한:** 공식 평가원 PDF만 참고. 시도교육청(학평) PDF 및 모방 `.hwp` 양식은 금지. `C:\Workspace\Archive`는 읽기 전용.
3. **용어·검증:** 미구현 도판은 **`placeholder box`**로 호칭(`null box` 금지). 시각/레이아웃 변경 후 반드시 PyMuPDF 고해상도 크롭 → Vision 스모크 테스트 수행.

### 주요 경로 및 실행 커맨드
| 경로 | 역할 |
|---|---|
| `C:\Workspace\aiglab\render_kice_pdf_py.py` | 메인 Pure-Python KICE PDF 조판 엔진 (정본 JSON 직접 입력) |
| `C:\Workspace\aiglab\warning.py` | 읽기 전용 사전 경고 체커 (`--strict`, `--body-only`, `--json`) |
| `C:\Workspace\aiglab\preprocess.md` | 전처리·경고 루프 및 운영 강도 가이드 |
| `C:\Workspace\tests\test_warning.py` | `warning.py` 회귀 테스트 (`pytest`) |
| `C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01.json` | 정본 입력 JSON (25문항, 0 warnings) |
| `C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01_kice.pdf` | 최종 출력 PDF (B4 6p, Type3 0개, Vision 통과) |
| `C:\Workspace\aiglab\kice_render_assets\` | 폰트(`fonts\hft_ttf`, `native_ttf`), 공식 PDF(`layout_refs`), Phase 2 도판 레퍼런스(`figures_287`, `fewshot_archetypes`) |

```powershell
python C:\Workspace\aiglab\warning.py C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01.json --strict
python C:\Workspace\aiglab\render_kice_pdf_py.py --input C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01.json --output C:\Workspace\aiglab\exams\exam01\exam_25q_6pages_final_exam01_kice.pdf
pytest C:\Workspace\tests\test_warning.py -v
```

### Phase 1 완료 요약 & Phase 2 계획
- **Phase 1 완료:** B4 지오메트리·1~6p 헤더/하단 크롬, HWP 줄 단위 압축/양쪽맞춤(`SMJ 11.21pt, Tz=95`), 특수 글리프·수식(`HYHWPEQ`)·첨자, 5열/3+2열 선지 그리드, `<보기>`/자료 박스, KICE 표 스타일(중복선 제거·수직 50:50 중앙·열 정렬 통일·컴팩트 폭).
- **Phase 2 할 일 (24개 `placeholder box` 도판 교체):**
  1. 24개 `[그림 설명]` 유형별 분류 (그래프/스펙트럼 → 실험·회로·모식도 → 지질·생태 도식).
  2. `render_kice_pdf_py.py`에 도판 임베딩 슬롯 추가 (구현된 문항은 벡터/고해상도 도판 삽입, 미구현은 `placeholder box` 자동 fallback).
  3. `figures_287`·`fewshot_archetypes` 기준으로 선 굵기·화살표·폰트·해칭 규격화 후 배치 단위 구현 → Vision 스모크 테스트.

---

## 2. 트랙 B — LabforJSJ (정석준T 이과반 N제 출제 DNA Eval)

> **목적:** 정석준T 비기출 66문항을 차례로 해부·Eval하여 `aiglab` 문항 생성 품질을 시즌2·실모급(★★★★~★★★★★)으로 끌어올릴 설계 DNA 체화.

### 관련 파일
- `C:\Workspace\aiglab\LabforJSJ\jsjguide.md` — 비기출 66문항 해부서 & 6대 설계 연산자(`[OP-1]`~`[OP-6]`)
- `C:\Workspace\aiglab\LabforJSJ\jeongseokjun_zero_all_questions_final.json` — 총 91문항 원문/자료/해설 정본 JSON
- `C:\Workspace\aiglab\LabforJSJ\jsj_eval_round1.md` — Round 1 Eval 리포트 (10문항 완료)
- `C:\Workspace\aiglab\LabforJSJ\jsj_eval_round2.md` — Round 2 Eval 리포트 (10문항 완료)
- `C:\Workspace\aiglab\LabforJSJ\jsj_eval_round3.md` — Round 3 Eval 리포트 (10문항 완료)
- `C:\Workspace\aiglab\LabforJSJ\jsj_eval_round4.md` — Round 4 Eval 리포트 (12문항 완료)
- `C:\Workspace\aiglab\LabforJSJ\jsj_eval_round5.md` — Round 5 Eval 리포트 (12문항 완료)
- `C:\Workspace\aiglab\LabforJSJ\jsj_eval_round6.md` — Round 6 Eval 리포트 (최종 12문항 완료, 누적 66/66)

### Round 진행 프로토콜 (필수)
1. **사전 로드:** `jsjguide.md`와 이전 모든 `jsj_eval_round*.md`를 함께 읽는다.
2. **배치 선정:** 미평가 비기출 문항 중 다목적적으로 선정한다. (**Round 1~3은 각 10문항 완료, 남은 36문항은 Round 4·5·6 각 12문항으로 공정 배분.** 이전 Round에 제시된 문항은 전원 완료로 간주하며 중복 이월하지 않는다.)
3. **문항–분석 일체형 제시 (정답 번호 숨김 필수):** 문항과 분석을 분리하지 말고 **각 문항 전문(원문·표·그림설명·보기·선지) 바로 아래에 해당 문항의 분석을 나열**해 한눈에 보이게 적는다. **단, 사용자가 직접 풀며 Eval을 진행하므로 Round 진행(문항 제시) 단계에서는 절대 정답 번호(①~⑤)를 출력하지 않는다.** (정답 번호는 Eval 완료 후 `jsj_eval_roundN.md` 리포트 저장 시에만 기록한다.)
4. **3축 고유 순서쌍 추출 (과적합·모델 붕괴 방지):** 각 문항마다 반드시 **`왜 좋은지` / `왜 어려운지` / `왜 배울 점이 있는지`** 3개 형태로 분석한다. 이전 Round와 `jsjguide.md`를 참고하되, 이전 내용에 과적합되거나 모델 붕괴(같은 프레임 반복)가 일어나지 않도록 **문제 각각의 고유한 `(왜 좋은지, 왜 어려운지, 왜 배울 점이 있는지)` 순서쌍**을 새로 추출한다.
5. **전원 기록 & 무코멘트 동의 통과 규칙:** `jsj_eval_roundN.md` 저장 전 먼저 초안(draft)을 제시해 승인받는다. 리포트에는 사용자 Eval 원문뿐 아니라 **배치 전 문항에 대한 AI 초기 3축 평가 및 전체 종합 해설을 반드시 함께 기록**한다. 사용자가 특정 문항에 별도 코멘트를 남기지 않고 넘어간 것은 **AI 평가에 전적으로 동의해 통과시킨 것**이므로, '미평가'·'건너뜀'으로 처리하지 않고 전원 완료로 기록한다.

### Round 리포트 표준 JSON 스키마 (`jsj_eval_roundN.md` 형식화 템플릿)
다음 Round부터는 아래 JSON 구조에 맞춰 `jsj_eval_roundN.md`를 일관되게 생성한다. *(주의: 아래 `answer` 필드는 Eval 종료 후 최종 리포트 저장용이며, Round 문항 제시 단계에서는 절대 출력하지 않는다.)*

```json
{
  "round": 3,
  "title": "JSJ 비기출 66제 — N차 Eval 리포트 (Round N)",
  "date": "YYYY-MM-DD",
  "target_items": [
    { "slot": 1, "num": "#00", "id": "jsj-zero-XX-Y", "answer": "①", "domain": "과목 · 단원" }
  ],
  "completion_rule": "10문항 전원 완료 (사용자 무코멘트 문항 = AI 초기 3축 평가에 전적 동의 통과, 미평가/건너뜀 처리 금지)",
  "sections": {
    "1_ai_initial_3axis_eval": [
      {
        "slot": 1,
        "num": "#00",
        "id": "jsj-zero-XX-Y",
        "answer": "①",
        "domain": "과목 · 단원",
        "user_status": "commented | agreed_pass",
        "why_good": "문항 고유의 출제 의도 및 장점 (이전 Round 프레임 과적합 금지)",
        "why_hard": "문항 자체의 고유한 인지·수학·개념적 난이도 메커니즘",
        "why_learnable": "출제 설계·풀이 관점에서 일반화해 배울 점"
      }
    ],
    "2_user_eval_verbatim": [
      {
        "slot": 1,
        "num": "#00",
        "id": "jsj-zero-XX-Y",
        "raw_text": "사용자 Eval 원문 그대로 보존 (무코멘트 시 'AI 3축 평가에 전적 동의 통과 — 별도 이견 없음')"
      }
    ],
    "3_comprehensive_synthesis_1_to_10": [
      {
        "slot": 1,
        "num": "#00",
        "id": "jsj-zero-XX-Y",
        "title": "문항 핵심 메커니즘 한 줄 요약",
        "academic_terms": ["표준 학술 용어 (인지과학/교육학/수학/물리 등)"],
        "domain_invariant_knowledge": "전 과목·타 단원으로 일반화 가능한 도메인 불변 설계 원리 및 이식 예시",
        "ai_opinion": "사용자 Eval 및 이전 Round와 연결한 출제 파이프라인 관점 사견"
      }
    ],
    "4_round_summary_insights": [
      {
        "axis": "이번 Round에서 새로 발굴된 핵심 설계 축 이름",
        "description": "jsjguide.md 및 aiglab 출제 스펙에 보강할 구체적 설계 규칙",
        "anchor_items": ["#00"]
      }
    ]
  }
}
```

### 진행 현황 (누적 66/66문항 전수 완료)
- **Round 1 완료 (10문항 전원):** `#04(02-2)`, `#10(06-1)`, `#13(09-1)`, `#20(12-5)`, `#26(14-5)`, `#35(18-4)`, `#43(20-2)`, `#51(22-4)`, `#56(23-4)`, `#66(25-5)`
  - 핵심 도출 축: ① 역문제 2단계(정량 역산 vs 정량+CSP), ② 마스킹 위계 분리(2개 이진 스위치 vs 3개+ 탐색 트리), ③ 표상 간섭(유사 스케일·동일 물리 차원 중첩).
- **Round 2 완료 (10문항 전원):** `#03(02-1)`, `#07(03-3)`, `#08(04-1)`, `#12(08-1)`, `#25(14-4)`, `#29(16-2)`, `#41(19-5)`, `#50(22-3)`, `#59(24-3)`, `#65(25-4)`
  - 핵심 도출 축: ① 정성·순서척도·부등식 중심 설계, ② 측정 왜곡 분리(`Readout = Signal ⊕ Artifact`), ③ 요인 분해·정방향 합성 + 트레이드오프, ④ 비교환 연산(나눗셈·뺄셈) 스왑 대칭성 + 미결정 변수, ⑤ 익숙한 시각 자료의 미세 변주(도식 주도 지각·무주의 맹시), ⑥ 부호 있는 상대 관계 제약 일반화 & 기출 심화 vs 신유형 2트랙 밸런스.
- **Round 3 완료 (10문항 전원):** `#01(01-1)`, `#14(10-1)`, `#19(12-4)`, `#21(13-1)`, `#31(17-1)`, `#36(18-5)`, `#40(19-4)`, `#47(21-1)`, `#54(23-2)`, `#61(24-5)`
  - 핵심 도출 축: ① 다변인 실험 설계의 엔티티 확장 vs 변인통제 직교성 가드레일, ② 절댓값(크기) 마스킹 계층화(상태 부호 은닉 → 변화량/충격량 방향 동시 은닉 + 공유 변수 교집합 앵커), ③ 연속 부등식 × 정수·약수 필터 기반 정수 유일해 탐색(Integrality Gap), ④ 비율·불변량 정밀 타격 4종(분모 이동 · 고유 신호 부재 집합 소거 · 비둘기집 상한 반증 · 크기/세기 성질 스케일 불변).
- **Round 4 완료 (12문항 전원, 물3·화3·생3·지3):** `#09(05-1)`, `#15(11-1)`, `#18(12-3)`, `#24(14-3)`, `#30(16-3)`, `#34(18-3)`, `#39(19-3)`, `#46(20-5)`, `#52(22-5)`, `#55(23-3)`, `#60(24-4)`, `#64(25-3)`
  - 핵심 도출 축: ① 잠재변수 역산(물리·화학형) vs 거시 현상 지표 공간 내 얕은 사칙연산(생명·지구형) 이원화, ② 부분·범주 제약(`Weak/Partial Constraint`)과 전형성 효과 기반 엔트로피 조절, ③ 이산 스냅샷 관측 프레임과 직교 성분 정보 릴레이, ④ 시퀀스 변이 3유형(치환·결실·삽입) 구조화 및 교집합+상한 이중 잠금, ⑤ 시각적 탈익숙화(`Visual Defamiliarization`)의 표상 변환 연산자 풀 일반화.
- **Round 5 완료 (12문항 전원, 12개 단원, 물4·화4·생2·지2):** `#02(02-ox)`, `#11(07-1)`, `#16(12-1)`, `#23(14-2)`, `#28(16-1)`, `#33(18-2)`, `#38(19-2)`, `#42(20-1)`, `#49(22-2)`, `#53(23-1)`, `#57(24-1)`, `#63(25-2)`
  - 핵심 도출 축: ① 계측기 민감도 역설계, ② 한계 증분(Marginal Perturbation) & 투입량 상한 기반 병목·후보 소거, ③ 절단 시계열 2계차분 복원 & 이중 시점 절댓값 분기 기하, ④ 대각선 필터 매트릭스 & 다변수 이진 패리티, ⑤ 총량 vs 농도 부분 혼합 역전 & 기저선–편차 비역전 트릭.
- **Round 6 완료 (최종 12문항 전원, 물4·화4·생1·지3):** `#05(03-1)`, `#06(03-2)`, `#17(12-2)`, `#22(14-1)`, `#27(15-1)`, `#32(18-1)`, `#37(19-1)`, `#44(20-3)`, `#45(20-4)`, `#48(22-1)`, `#58(24-2)`, `#62(25-1)`
  - 핵심 도출 축: ① 교과 경계 정제형 총합 고정 퍼즐(`mol` → 상대 개수) · 유향 그래프 수지 · 단일 배율 이상치 집합 정합, ② 선지 구문·인덱싱 인지 함정 2종(`p:q` 정준 순서 편향 · 주기율표 1-based vs 0-based 비대칭 경계 오프바이원 오류), ③ 관측 축 전환(시간→공간 등분할) & 조작적 등치 검증, ④ 1단위 계단식 오답 배치 · 출력 1홉 전환 · 승자–패자 비동조 & 공간×시간 이중 라벨링.
- **트랙 B 전체 상태:** 비기출 66문항 전수 Eval 완료 (`jsj_eval_round1.md` ~ `jsj_eval_round6.md`). 다음 단계로 Round 1~6 종합 인사이트를 `jsjguide.md` 및 `aiglab` 출제 스펙에 통합 반영 가능.
