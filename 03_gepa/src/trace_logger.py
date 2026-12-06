"""Append-only structured trace logging and post-run audit reporting for GEPA.

Persists every single evaluation step and reflection call under `<run_dir>/traces/`
so that after a run (even if interrupted mid-way), reviewers can inspect:
  - `eval_traces.jsonl`: full Stage 1/2 raw & parsed outputs, HardGate errors,
    Blind Solver reasoning, Rubric Judge verdicts, gated scores, side_info, durations
  - `reflection_traces.jsonl`: full Reflection LM prompts, proposed prompt rewrites,
    token usage, and latency
  - `candidates_history.json`: every GEPA candidate prompt + val score progression
  - `audit_summary.md`: automated diagnostics for reward-hacking spot checks,
    overly-harsh Judge near-misses, hard-gate tag counts (e.g. ORPHAN_FIGURE_REF),
    and Judge parse failures
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def candidate_fingerprint(candidate: dict[str, str]) -> str:
    """Short stable SHA-1 hash identifying a candidate prompt dict."""
    blob = json.dumps(candidate, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:10]


class RunTraceLogger:
    """Thread-safe append-only JSONL trace logger for GEPA runs."""

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = Path(run_dir)
        self.trace_dir = self.run_dir / "traces"
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.eval_path = self.trace_dir / "eval_traces.jsonl"
        self.reflection_path = self.trace_dir / "reflection_traces.jsonl"
        self._eval_lock = threading.Lock()
        self._refl_lock = threading.Lock()
        self._eval_seq = 0
        self._refl_seq = 0

    def log_eval(self, record: dict[str, Any]) -> int:
        """Append one complete evaluation trace record to `eval_traces.jsonl`."""
        with self._eval_lock:
            self._eval_seq += 1
            seq = self._eval_seq
            payload = {
                "eval_id": seq,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                **record,
            }
            with self.eval_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
            return seq

    def log_reflection(self, record: dict[str, Any]) -> int:
        """Append one Reflection LM call record to `reflection_traces.jsonl`."""
        with self._refl_lock:
            self._refl_seq += 1
            seq = self._refl_seq
            payload = {
                "reflection_id": seq,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                **record,
            }
            with self.reflection_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
            return seq

    def load_eval_traces(self) -> list[dict[str, Any]]:
        if not self.eval_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        for line in self.eval_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return rows

    def write_candidates_history(
        self,
        candidates: list[dict[str, str]],
        val_scores: list[float] | None = None,
    ) -> Path:
        """Save all evolved GEPA candidates with their fingerprints and val scores."""
        history = []
        for idx, cand in enumerate(candidates):
            sc = round(float(val_scores[idx]), 4) if val_scores and idx < len(val_scores) else None
            history.append(
                {
                    "candidate_idx": idx,
                    "candidate_hash": candidate_fingerprint(cand),
                    "val_aggregate_score": sc,
                    "char_lengths": {k: len(v) for k, v in cand.items()},
                    "candidate": cand,
                }
            )
        out = self.trace_dir / "candidates_history.json"
        out.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        return out

    def write_audit_summary(self, title: str = "GEPA Post-Run Audit Summary") -> Path:
        """Generate a Markdown audit report highlighting reward-hacking & harsh-judge candidates."""
        rows = self.load_eval_traces()
        stage_counts = Counter(r.get("stage_stopped", "unknown") for r in rows)
        failed_dim_counts = Counter(
            d for r in rows for d in (r.get("failed_dimensions") or [])
        )
        hard_tag_counts: Counter[str] = Counter()
        for r in rows:
            for err in r.get("hard_errors") or []:
                m = re.match(r"\[([A-Z0-9_]+)\]", str(err))
                if m:
                    hard_tag_counts[m.group(1)] += 1

        judge_parse_fails = [r for r in rows if r.get("judge_parse_ok") is False]
        # Near-misses: Blind Solver matched & clear, yet Judge capped score <= 0.15 or < 0.60
        harsh_judge_candidates = [
            r
            for r in rows
            if r.get("solver_match") is True
            and r.get("solver_clarity") is True
            and float(r.get("score", 0.0)) < 0.60
        ]
        # High-score items (>= 0.85) worth spot-checking for reward hacking
        high_score_items = [r for r in rows if float(r.get("score", 0.0)) >= 0.85]

        lines: list[str] = [
            f"# {title}",
            "",
            f"- **총 평가 호출 수 (`eval_traces.jsonl`):** `{len(rows)}`",
            f"- **총 Reflection 호출 수 (`reflection_traces.jsonl`):** `{self._refl_seq}`",
            f"- **Judge JSON 파싱 실패 건수:** `{len(judge_parse_fails)}`",
            f"- **고득점 문항 (`>= 0.85`, 보상 해킹 점검 대상):** `{len(high_score_items)}`건",
            f"- **솔버 통과 후 저득점 (`< 0.60`, 과도한 감점/오판 점검 대상):** `{len(harsh_judge_candidates)}`건",
            "",
            "## 1. 단계별 중단 분포 (`stage_stopped`)",
            "| 단계 | 건수 | 비율 |",
            "| :--- | :-: | :-: |",
        ]
        total = max(1, len(rows))
        for stage, cnt in stage_counts.most_common():
            lines.append(f"| `{stage}` | {cnt} | {cnt / total * 100:.1f}% |")

        lines.extend(["", "## 2. Hard Gate 오류 태그 빈도 (실측 로그)"])
        if hard_tag_counts:
            lines.append("| 오류 태그 | 건수 |")
            lines.append("| :--- | :-: |")
            for tag, cnt in hard_tag_counts.most_common():
                lines.append(f"| `{tag}` | {cnt} |")
        else:
            lines.append("- *(Hard Gate 오류 없음)*")

        lines.extend(["", "## 3. 차원별 탈락 빈도 (`failed_dimensions`)"])
        if failed_dim_counts:
            lines.append("| 차원 | 탈락 건수 |")
            lines.append("| :--- | :-: |")
            for dim, cnt in failed_dim_counts.most_common():
                lines.append(f"| `{dim}` | {cnt} |")
        else:
            lines.append("- *(탈락 차원 없음)*")

        lines.extend(["", "## 4. 솔버 통과 후 저득점 사례 (과도한 감점 / Near-Miss 점검용, 최대 10건)"])
        if harsh_judge_candidates:
            lines.append("| eval_id | cand | task_id | score | failed_dimensions |")
            lines.append("| :-: | :--- | :--- | :-: | :--- |")
            for r in harsh_judge_candidates[:10]:
                fdims = ", ".join(r.get("failed_dimensions") or [])
                lines.append(
                    f"| {r.get('eval_id')} | `{r.get('candidate_hash', '')}` | `{r.get('task_id')}` "
                    f"| `{float(r.get('score', 0.0)):.3f}` | {fdims} |"
                )
        else:
            lines.append("- *(해당 사례 없음)*")

        lines.extend(["", "## 5. 고득점 문항 (`>= 0.85`, 보상 해킹 스팟체크용, 최대 10건)"])
        if high_score_items:
            lines.append("| eval_id | cand | task_id | score | stage_stopped |")
            lines.append("| :-: | :--- | :--- | :-: | :--- |")
            for r in high_score_items[:10]:
                lines.append(
                    f"| {r.get('eval_id')} | `{r.get('candidate_hash', '')}` | `{r.get('task_id')}` "
                    f"| `{float(r.get('score', 0.0)):.3f}` | `{r.get('stage_stopped')}` |"
                )
        else:
            lines.append("- *(해당 사례 없음)*")

        out = self.trace_dir / "audit_summary.md"
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return out
