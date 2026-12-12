# Gemini Web 단일 세션 Subagent 오케스트레이터 지시서 (batch_20261212_172054)

이 지시서는 **단일 Gemini Web 세션**에서 컨텍스트가 완전히 단절된 **독립 Subagent**들을 실행해
Blind-Solve와 Blinded Pairwise KICE Judge를 교차 오염 없이 한 번에 완료하기 위한 실행 프로토콜이다.

> **Gemini Web Eval 모델 표기:** `neon medium`
> 참고: 토큰·호출 수·컨텍스트 측정(`f6`, `f7`)이 필요한 Author / Algorithm Critic 단계는 이미 BareLM에서 완료되었으며,
> 여기서는 `f1, f2, f4, f5` 산출용 Eval Harness(Blind-Solve / Pairwise Judge)만 수행한다.

## 절대 규칙 (컨텍스트 단절 및 블라인드 보장)
1. **부모 오케스트레이터(현재 세션)**는 `blind_solve_batch_*.md`, `judge_batch_*.md`, `manifest.json`, `runs/**/b2_draft.json`의 내용을 **직접 읽지 마라.**
2. 각 배치 파일은 반드시 **서로 독립된 Subagent(`invoke_subagent`)**에 1:1로 위임하라. (Blind-Solve와 Judge는 입력이 완전히 독립적이므로 **모든 배치 Subagent를 병렬로 동시에 띄우는 것을 권장**하며, 필요 시 순차 실행해도 된다.)
3. 모든 Subagent 프롬프트에는 다음 격리 규칙을 명시하라:
   - 자신에게 배정된 단일 배치 `.md` 파일만 WindowsPCAgent 파일 도구로 읽고, 지정된 단일 `responses/*.json` 파일만 저장한다.
   - 다른 배치 파일, 반대 역할 파일(`blind_solve_batch_*.md` ↔ `judge_batch_*.md`), `manifest.json`, `runs/**/b2_draft.json`은 **절대 읽지 않는다**.
   - 완료 시 배치명·처리 Task 수·저장 경로만 간결히 보고한다.

## Step 1. Subagent 병렬(또는 순차) 실행 목록

### A. Blind-Solve & Audit Subagents
1. **Subagent Role**: `Blind-Solve Auditor Batch 1`
   - **입력 파일 (이 파일만 읽기)**: `C:\Data\experiments\web_eval_queue\batch_20261212_172054\blind_solve_batch_1.md`
   - **출력 파일 (JSON 배열만 저장)**: `C:\Data\experiments\web_eval_queue\batch_20261212_172054\responses\blind_solve_batch_1.json`
   - **지시 요약**: WindowsPCAgent 도구로 위 입력 파일만 읽고, 지시된 스키마와 태깅·가드 규칙에 따라 모든 Task를 독립 풀이·감사한 뒤 위 출력 경로에 JSON 배열로 저장하라. `judge_batch_*.md`, `manifest.json`, `b2_draft.json` 등 다른 파일은 절대 읽지 마라.
2. **Subagent Role**: `Blind-Solve Auditor Batch 2`
   - **입력 파일 (이 파일만 읽기)**: `C:\Data\experiments\web_eval_queue\batch_20261212_172054\blind_solve_batch_2.md`
   - **출력 파일 (JSON 배열만 저장)**: `C:\Data\experiments\web_eval_queue\batch_20261212_172054\responses\blind_solve_batch_2.json`
   - **지시 요약**: WindowsPCAgent 도구로 위 입력 파일만 읽고, 지시된 스키마와 태깅·가드 규칙에 따라 모든 Task를 독립 풀이·감사한 뒤 위 출력 경로에 JSON 배열로 저장하라. `judge_batch_*.md`, `manifest.json`, `b2_draft.json` 등 다른 파일은 절대 읽지 마라.

### B. Blinded Pairwise KICE Judge Subagents
3. **Subagent Role**: `Pairwise KICE Judge Batch 1`
   - **입력 파일 (이 파일만 읽기)**: `C:\Data\experiments\web_eval_queue\batch_20261212_172054\judge_batch_1.md`
   - **출력 파일 (JSON 배열만 저장)**: `C:\Data\experiments\web_eval_queue\batch_20261212_172054\responses\judge_batch_1.json`
   - **지시 요약**: WindowsPCAgent 도구로 위 입력 파일만 읽고, 모든 Task의 문항 A/B를 오직 문항 완성도만으로 엄격히 블라인드 비교 평가한 뒤 위 출력 경로에 JSON 배열로 저장하라. `blind_solve_batch_*.md`, `manifest.json`, `b2_draft.json` 등 다른 파일은 절대 읽지 마라.
4. **Subagent Role**: `Pairwise KICE Judge Batch 2`
   - **입력 파일 (이 파일만 읽기)**: `C:\Data\experiments\web_eval_queue\batch_20261212_172054\judge_batch_2.md`
   - **출력 파일 (JSON 배열만 저장)**: `C:\Data\experiments\web_eval_queue\batch_20261212_172054\responses\judge_batch_2.json`
   - **지시 요약**: WindowsPCAgent 도구로 위 입력 파일만 읽고, 모든 Task의 문항 A/B를 오직 문항 완성도만으로 엄격히 블라인드 비교 평가한 뒤 위 출력 경로에 JSON 배열로 저장하라. `blind_solve_batch_*.md`, `manifest.json`, `b2_draft.json` 등 다른 파일은 절대 읽지 마라.

## Step 2. 결과 파일 확인 및 검증·채점·리포트 갱신
1. 모든 Subagent가 종료되면 `C:\Data\experiments\web_eval_queue\batch_20261212_172054\responses` 디렉터리에 아래 파일이 모두 생성되었는지 확인하라:
   - `responses/blind_solve_batch_1.json`
   - `responses/blind_solve_batch_2.json`
   - `responses/judge_batch_1.json`
   - `responses/judge_batch_2.json`
2. 누락된 파일이 있으면 해당 배치만 새 Subagent로 재실행하라.
3. 모든 응답 파일이 준비되면 작업 디렉터리 `C:\Data`에서 아래 명령을 실행해 검증·채점·리포트 갱신을 완료하라:
```powershell
python experiments/moo_runner.py --import-web-eval "C:\Data\experiments\web_eval_queue\batch_20261212_172054"
```
4. 만약 `[MISSING-*]` 또는 `[INVALID-*]` 오류가 발생하면 해당 오류가 난 배치만 새 독립 Subagent로 재생성한 뒤 위 `--import-web-eval` 명령을 다시 실행하라.
