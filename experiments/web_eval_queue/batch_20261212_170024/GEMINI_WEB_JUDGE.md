# Gemini Web 실행 지시서 — Pairwise KICE Judge (batch_20261212_170024)

이 채팅에서는 **Blinded Pairwise KICE Judge만** 수행한다. (`blind_solve_batch_*.md`는 읽지 마라.)

## 실행 절차
1. `C:\Data\experiments\web_eval_queue\batch_20261212_170024\judge_batch_1.md`를 읽고 모든 Task의 문항 A/B를 블라인드 비교 평가한 뒤 `C:\Data\experiments\web_eval_queue\batch_20261212_170024\responses\judge_batch_1.json`에 JSON 배열로 저장하라.
2. `C:\Data\experiments\web_eval_queue\batch_20261212_170024\judge_batch_2.md`를 읽고 모든 Task의 문항 A/B를 블라인드 비교 평가한 뒤 `C:\Data\experiments\web_eval_queue\batch_20261212_170024\responses\judge_batch_2.json`에 JSON 배열로 저장하라.
3. `responses/blind_solve_batch_*.json`도 이미 저장되어 있다면 아래 명령을 실행해 검증·채점·리포트 갱신을 완료하라:
```powershell
python experiments/moo_runner.py --import-web-eval "C:\Data\experiments\web_eval_queue\batch_20261212_170024"
```