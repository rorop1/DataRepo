"""Antigravity CLI (`agy -p`) wrapper implementing GEPA's LanguageModel protocol.

Zero API keys required: reuses the authenticated local Antigravity CLI session.
Can be swapped out for Gemini API / Vertex AI later in one place without changing
any evaluator or optimization code.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_GEN_MODEL = "Gemini 4 Hydrogen (Low)"
DEFAULT_SOLVER_MODEL = "Gemini 4 Hydrogen (Medium)"
DEFAULT_JUDGE_MODEL = "Gemini 4 Hydrogen (Medium)"
DEFAULT_REFLECTION_MODEL = "Gemini 4 Neon (Medium)"
# Backwards-compatible alias
DEFAULT_FLASH_MODEL = DEFAULT_GEN_MODEL


@dataclass
class UsageStats:
    calls: int = 0
    failures: int = 0
    total_duration_s: float = 0.0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record(self, duration_s: float, input_tokens: int = 0, output_tokens: int = 0, failed: bool = False) -> None:
        with self._lock:
            self.calls += 1
            if failed:
                self.failures += 1
            self.total_duration_s += duration_s
            self.total_input_tokens += input_tokens
            self.total_output_tokens += output_tokens

    def summary(self) -> dict[str, Any]:
        with self._lock:
            return {
                "calls": self.calls,
                "failures": self.failures,
                "total_duration_s": round(self.total_duration_s, 2),
                "avg_duration_s": round(self.total_duration_s / max(1, self.calls), 2),
                "total_input_tokens": self.total_input_tokens,
                "total_output_tokens": self.total_output_tokens,
            }


def _normalize_prompt(prompt: str | list[dict[str, Any]]) -> str:
    if isinstance(prompt, str):
        return prompt
    parts: list[str] = []
    for msg in prompt:
        role = str(msg.get("role", "user")).upper()
        content = msg.get("content", "")
        if isinstance(content, list):
            text_bits = []
            for c in content:
                if isinstance(c, dict) and "text" in c:
                    text_bits.append(str(c["text"]))
                else:
                    text_bits.append(str(c))
            content = "\n".join(text_bits)
        parts.append(f"[{role}]\n{content}")
    return "\n\n".join(parts)


class AgyCLIModel:
    """Callable LM backed by `agy -p` (non-interactive print mode)."""

    def __init__(
        self,
        model: str = DEFAULT_FLASH_MODEL,
        timeout_s: int = 90,
        max_retries: int = 2,
        no_tools_preamble: bool = True,
    ) -> None:
        self.model = model
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.no_tools_preamble = no_tools_preamble
        self.stats = UsageStats()
        # Isolated empty working directory so agy does not scan workspace files
        self._sandbox_dir = Path(tempfile.gettempdir()) / "agy_gepa_empty_cwd"
        self._sandbox_dir.mkdir(parents=True, exist_ok=True)

    def __call__(
        self,
        prompt: str | list[dict[str, Any]],
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        text_prompt = _normalize_prompt(prompt)
        if self.no_tools_preamble:
            text_prompt = (
                "IMPORTANT: Do NOT call any tools, do NOT read/write files, and do NOT run commands. "
                "Respond directly with the requested text or JSON only.\n\n"
                + text_prompt
            )

        schema_path: Path | None = None
        try:
            cmd = [
                "agy",
                "--model",
                self.model,
                "--output-format",
                "json",
                "--disable-slash-commands",
                "--print-timeout",
                f"{self.timeout_s}s",
            ]
            if json_schema is not None:
                fd, tmp = tempfile.mkstemp(prefix="agy_schema_", suffix=".json", dir=str(self._sandbox_dir))
                os.close(fd)
                schema_path = Path(tmp)
                schema_path.write_text(json.dumps(json_schema, ensure_ascii=False), encoding="utf-8")
                cmd.extend(["--json-schema", str(schema_path)])

            cmd.extend(["-p", text_prompt])

            last_err = ""
            for attempt in range(self.max_retries + 1):
                t0 = time.perf_counter()
                try:
                    proc = subprocess.run(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        cwd=str(self._sandbox_dir),
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        capture_output=True,
                        timeout=self.timeout_s + 20,
                    )
                except subprocess.TimeoutExpired:
                    elapsed = time.perf_counter() - t0
                    self.stats.record(elapsed, failed=True)
                    last_err = f"agy CLI timed out after {self.timeout_s}s"
                    continue

                elapsed = time.perf_counter() - t0
                if proc.returncode == 0 and proc.stdout.strip():
                    try:
                        payload = json.loads(proc.stdout)
                        if payload.get("status") == "SUCCESS":
                            usage = payload.get("usage") or {}
                            self.stats.record(
                                elapsed,
                                input_tokens=int(usage.get("input_tokens", 0)),
                                output_tokens=int(usage.get("output_tokens", 0)),
                                failed=False,
                            )
                            return str(payload.get("response", "")).strip()
                        last_err = f"agy status={payload.get('status')} error={payload.get('error')}"
                    except json.JSONDecodeError:
                        # Fallback if stdout wasn't JSON
                        self.stats.record(elapsed, failed=False)
                        return proc.stdout.strip()
                else:
                    last_err = f"rc={proc.returncode} stderr={proc.stderr.strip()[:300]} stdout={proc.stdout.strip()[:200]}"

                self.stats.record(elapsed, failed=True)
                if attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))

            raise RuntimeError(f"AgyCLIModel failed after {self.max_retries + 1} attempts: {last_err}")
        finally:
            if schema_path is not None and schema_path.exists():
                try:
                    schema_path.unlink()
                except OSError:
                    pass
