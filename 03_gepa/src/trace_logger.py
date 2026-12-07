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
import io
import json
import re
import sys
import threading
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class _SafeTee:
    """Tee stream that writes UTF-8 to log file and safely replaces unencodable chars for console."""

    def __init__(self, console_stream: Any, file_handle: io.TextIOWrapper) -> None:
        self.console = console_stream
        self.file_handle = file_handle

    def write(self, data: str) -> int:
        self.file_handle.write(data)
        enc = getattr(self.console, "encoding", None) or "utf-8"
        try:
            self.console.write(data)
        except UnicodeEncodeError:
            safe = data.encode(enc, errors="replace").decode(enc, errors="replace")
            self.console.write(safe)
        return len(data)

    def flush(self) -> None:
        self.file_handle.flush()
        self.console.flush()

    def isatty(self) -> bool:
        return bool(getattr(self.console, "isatty", lambda: False)())


class UTF8Logger:
    """UTF-8 safe replacement for gepa.logging.logger.Logger on Windows cp949."""

    def __init__(self, filename: str | Path, mode: str = "a") -> None:
        self.filename = str(filename)
        stderr_name = self.filename.replace("run_log.", "run_log_stderr.")
        if stderr_name == self.filename:
            stderr_name = self.filename + ".stderr"
        Path(self.filename).parent.mkdir(parents=True, exist_ok=True)
        self.file_handle = open(self.filename, mode, encoding="utf-8", errors="replace")
        self.file_handle_stderr = open(stderr_name, mode, encoding="utf-8", errors="replace")
        self.modified_sys = False
        self.original_stdout: Any = None
        self.original_stderr: Any = None
        self._lock = threading.Lock()

    def __enter__(self) -> UTF8Logger:
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr
        sys.stdout = _SafeTee(sys.stdout, self.file_handle)  # type: ignore[assignment]
        sys.stderr = _SafeTee(sys.stderr, self.file_handle_stderr)  # type: ignore[assignment]
        self.modified_sys = True
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        if self.modified_sys:
            sys.stdout = self.original_stdout
            sys.stderr = self.original_stderr
            self.modified_sys = False
        self.close()

    def close(self) -> None:
        for handle in (self.file_handle, self.file_handle_stderr):
            try:
                if not handle.closed:
                    handle.close()
            except OSError:
                pass

    def log(self, *args: Any, **kwargs: Any) -> None:
        sep = kwargs.get("sep", " ")
        end = kwargs.get("end", "\n")
        msg = sep.join(str(a) for a in args) + end
        with self._lock:
            self.file_handle.write(msg)
            self.file_handle.flush()
            if not self.modified_sys:
                self.file_handle_stderr.write(msg)
                self.file_handle_stderr.flush()
            # When modified_sys is True, sys.stdout is _SafeTee which also writes to self.file_handle;
            # write to original_stdout directly so gepa_run_log.txt never gets duplicate lines.
            target = self.original_stdout if (self.modified_sys and self.original_stdout is not None) else sys.stdout
            enc = getattr(target, "encoding", None) or "utf-8"
            try:
                target.write(msg)
            except UnicodeEncodeError:
                safe = msg.encode(enc, errors="replace").decode(enc, errors="replace")
                target.write(safe)
            target.flush()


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
        self.ledger_path = self.trace_dir / "lm_token_ledger.jsonl"
        self._eval_lock = threading.Lock()
        self._refl_lock = threading.Lock()
        self._ledger_lock = threading.Lock()
        self._eval_seq = 0
        self._refl_seq = 0
        self._ledger_seq = 0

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

    def log_lm_call(self, role: str, record: dict[str, Any]) -> int:
        """Append one per-role token ledger record to `lm_token_ledger.jsonl` (without bulky prompt/response text)."""
        with self._ledger_lock:
            self._ledger_seq += 1
            seq = self._ledger_seq
            in_tok = int(record.get("input_tokens") or 0)
            out_tok = int(record.get("output_tokens") or 0)
            think_tok = int(record.get("thinking_tokens") or 0)
            cache_tok = int(record.get("cache_read_tokens") or 0)
            tot_tok = int(record.get("total_tokens") or 0) or (in_tok + out_tok + think_tok)
            payload = {
                "call_id": seq,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "role": str(role),
                "model": str(record.get("model") or ""),
                "agent": str(record.get("agent") or ""),
                "duration_s": round(float(record.get("duration_s") or 0.0), 3),
                "prompt_chars": len(str(record.get("prompt") or "")),
                "response_chars": len(str(record.get("response") or "")),
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "thinking_tokens": think_tok,
                "cache_read_tokens": cache_tok,
                "total_tokens": tot_tok,
                "retries": int(record.get("retries") or 0),
                "failed": bool(record.get("failed", False)),
                "error": str(record.get("error") or "")[:300],
            }
            with self.ledger_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
            return seq

    def load_lm_ledger(self) -> list[dict[str, Any]]:
        if not self.ledger_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return rows

    def token_ledger_summary(self) -> dict[str, Any]:
        """Aggregate per-role and grand-total token/call/failure counts from `lm_token_ledger.jsonl`."""
        rows = self.load_lm_ledger()
        by_role: dict[str, dict[str, Any]] = {}
        totals = {
            "calls": 0,
            "failures": 0,
            "retries": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "thinking_tokens": 0,
            "cache_read_tokens": 0,
            "total_tokens": 0,
            "duration_s": 0.0,
        }
        for r in rows:
            role = str(r.get("role") or "unknown")
            bucket = by_role.setdefault(
                role,
                {
                    "calls": 0,
                    "failures": 0,
                    "retries": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "thinking_tokens": 0,
                    "cache_read_tokens": 0,
                    "total_tokens": 0,
                    "duration_s": 0.0,
                },
            )
            for tgt in (bucket, totals):
                tgt["calls"] += 1
                if r.get("failed"):
                    tgt["failures"] += 1
                tgt["retries"] += int(r.get("retries") or 0)
                tgt["input_tokens"] += int(r.get("input_tokens") or 0)
                tgt["output_tokens"] += int(r.get("output_tokens") or 0)
                tgt["thinking_tokens"] += int(r.get("thinking_tokens") or 0)
                tgt["cache_read_tokens"] += int(r.get("cache_read_tokens") or 0)
                tgt["total_tokens"] += int(r.get("total_tokens") or 0)
                tgt["duration_s"] = round(float(tgt["duration_s"]) + float(r.get("duration_s") or 0.0), 2)
        return {"by_role": by_role, "totals": totals}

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

    def write_audit_summary(
        self,
        title: str = "GEPA Post-Run Audit Summary",
        round_metrics: list[dict[str, Any]] | None = None,
    ) -> Path:
        """Generate a Markdown audit report highlighting reward-hacking & harsh-judge candidates."""
        all_rows = self.load_eval_traces()
        cache_hits = sum(1 for r in all_rows if r.get("cache_hit") is True)
        rows = [r for r in all_rows if not r.get("cache_hit")]
        stage_counts = Counter(r.get("stage_stopped", "unknown") for r in rows)
        failed_dim_counts = Counter(
            d for r in rows for d in (r.get("failed_dimensions") or [])
        )
        hard_tag_counts: Counter[str] = Counter()
        for r in rows:
            for err in list(r.get("bp_errors") or []) + list(r.get("hard_errors") or []):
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
            f"- **총 평가 호출 수 (`eval_traces.jsonl`):** `{len(rows)}` (캐시 히트 `{cache_hits}`건 제외)",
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

        bpc_rows = [r.get("bpc") for r in rows if isinstance(r.get("bpc"), dict) and r["bpc"].get("bpc_ran")]
        if bpc_rows or round_metrics:
            lines.extend(["", "## 6. v3 공진화 · 비대화 · QD · Judge 감사 추이"])
            if bpc_rows:
                avg_bpde = sum(float(b.get("bpde", 0.0)) for b in bpc_rows) / len(bpc_rows)
                conflict_rate = sum(1 for b in bpc_rows if b.get("position_conflict")) / len(bpc_rows)
                lines.append(f"- **Val 2-Way BPC 실행 건수:** `{len(bpc_rows)}` | **평균 BPDE:** `{avg_bpde:.3f}` | **위치 충돌률:** `{conflict_rate:.1%}`")
            if round_metrics:
                lines.append("")
                lines.append("| 라운드 | 총 글자수 | QD 니치 수 | Trip-Wire FPR | Judge 갱신 | 압축/롤백 |")
                lines.append("| :-: | :-: | :-: | :-: | :-: | :--- |")
                for rm in round_metrics:
                    fpr_val = rm.get("tripwire_fpr")
                    fpr_str = f"{float(fpr_val):.1%}" if fpr_val is not None else "-"
                    lines.append(
                        f"| {rm.get('round')} | {rm.get('prompt_chars', '-')} | {rm.get('qd_niches', '-')} "
                        f"| {fpr_str} | {rm.get('judge_updated', False)} | {rm.get('compression_action', '-')} |"
                    )

        ledger = self.token_ledger_summary()
        if ledger["totals"]["calls"] > 0:
            lines.extend(
                [
                    "",
                    "## 7. 역할별 토큰 원장 (Per-Role Token Ledger)",
                    "| 역할 | 호출 | 실패 | 재시도 | Input tok | Output tok | Thinking tok | Cache Read tok | Total tok | 소요(s) |",
                    "| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |",
                ]
            )
            for role, st in sorted(ledger["by_role"].items()):
                lines.append(
                    f"| `{role}` | {st['calls']} | {st['failures']} | {st['retries']} "
                    f"| {st['input_tokens']:,} | {st['output_tokens']:,} | {st['thinking_tokens']:,} "
                    f"| {st['cache_read_tokens']:,} | {st['total_tokens']:,} | {st['duration_s']:.1f} |"
                )
            tot = ledger["totals"]
            lines.append(
                f"| **합계** | **{tot['calls']}** | **{tot['failures']}** | **{tot['retries']}** "
                f"| **{tot['input_tokens']:,}** | **{tot['output_tokens']:,}** | **{tot['thinking_tokens']:,}** "
                f"| **{tot['cache_read_tokens']:,}** | **{tot['total_tokens']:,}** | **{tot['duration_s']:.1f}** |"
            )

        out = self.trace_dir / "audit_summary.md"
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return out
