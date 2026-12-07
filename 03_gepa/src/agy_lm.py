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
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_GEN_MODEL = "Gemini 4 Hydrogen (Low)"
DEFAULT_SOLVER_MODEL = "Gemini 4 Hydrogen (Low)"
DEFAULT_JUDGE_MODEL = "Gemini 4 Hydrogen (Low)"
DEFAULT_REFLECTION_MODEL = "Gemini 4 Neon (Medium)"
DEFAULT_AGY_AGENT = "barelm"
DEFAULT_AGY_PROFILE_DIR = Path.home() / ".agy_barelm_profile"
_BARELM_MINIMAL_MD = (
    "---\n"
    "name: barelm\n"
    "description: barelm\n"
    "mainAgent: true\n"
    "subagent: false\n"
    "tools: []\n"
    "---\n\n"
    "Output only the requested text or JSON without commentary.\n"
)


def resolve_default_agy_agent(preferred: str | None = DEFAULT_AGY_AGENT) -> str | None:
    """Return `preferred` agent name if its global or isolated agent definition exists, else None."""
    name = (preferred or "").strip()
    if not name:
        return None
    candidates = (
        Path.home() / ".gemini" / "config" / "agents" / f"{name}.md",
        DEFAULT_AGY_PROFILE_DIR / ".gemini" / "config" / "agents" / f"{name}.md",
    )
    return name if any(p.exists() for p in candidates) else None


def ensure_isolated_agy_profile(
    agent: str | None = DEFAULT_AGY_AGENT,
    profile_dir: str | Path | None = None,
) -> Path:
    """Ensure a clean isolated USERPROFILE/HOME directory containing only the requested agent definition."""
    target = Path(profile_dir) if profile_dir else DEFAULT_AGY_PROFILE_DIR
    agents_dir = target / ".gemini" / "config" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    name = (agent or "").strip()
    if name:
        dst = agents_dir / f"{name}.md"
        src = Path.home() / ".gemini" / "config" / "agents" / f"{name}.md"
        if src.exists():
            src_text = src.read_text(encoding="utf-8")
            if not dst.exists() or dst.read_text(encoding="utf-8") != src_text:
                dst.write_text(src_text, encoding="utf-8")
        elif not dst.exists() and name == DEFAULT_AGY_AGENT:
            dst.write_text(_BARELM_MINIMAL_MD, encoding="utf-8")
    return target


def resolve_default_agy_profile(
    agent: str | None = DEFAULT_AGY_AGENT,
    profile_dir: str | Path | None = None,
) -> Path | None:
    """Resolve and prepare the isolated agy profile directory when enabled."""
    if profile_dir is not None:
        cleaned = str(profile_dir).strip()
        if not cleaned:
            return None
        return ensure_isolated_agy_profile(agent=agent, profile_dir=cleaned)
    if not (agent or "").strip():
        return None
    return ensure_isolated_agy_profile(agent=agent, profile_dir=DEFAULT_AGY_PROFILE_DIR)

_QUOTA_EXHAUSTED_MARKERS: tuple[str, ...] = (
    "resource_exhausted",
    "individual quota reached",
    "quota exceeded",
    "quota exhausted",
    "exhausted your capacity",
)


class QuotaExhaustedError(RuntimeError):
    """Raised immediately (no retries) when hard API/CLI quota exhaustion is detected."""


class QuotaAbortController:
    """Thread-safe shared abort latch so sibling workers and GEPA stoppers halt immediately on 429 quota exhaustion."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._reason: str = ""

    def trip(self, reason: str) -> None:
        with self._lock:
            if not self._reason:
                self._reason = reason
            self._event.set()

    def is_aborted(self) -> bool:
        return self._event.is_set()

    @property
    def reason(self) -> str:
        with self._lock:
            return self._reason

    def reset(self) -> None:
        with self._lock:
            self._reason = ""
            self._event.clear()


def is_quota_exhausted_text(text: str) -> bool:
    """Return True when raw stdout/stderr indicates hard quota exhaustion (distinct from transient burst 429)."""
    lowered = (text or "").lower()
    return any(marker in lowered for marker in _QUOTA_EXHAUSTED_MARKERS)


@dataclass
class UsageStats:
    calls: int = 0
    failures: int = 0
    retries: int = 0
    total_duration_s: float = 0.0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_thinking_tokens: int = 0
    total_cache_read_tokens: int = 0
    total_tokens: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record(
        self,
        duration_s: float,
        input_tokens: int = 0,
        output_tokens: int = 0,
        thinking_tokens: int = 0,
        cache_read_tokens: int = 0,
        total_tokens: int = 0,
        failed: bool = False,
        is_retry: bool = False,
    ) -> None:
        with self._lock:
            self.calls += 1
            if failed:
                self.failures += 1
            if is_retry:
                self.retries += 1
            self.total_duration_s += duration_s
            self.total_input_tokens += input_tokens
            self.total_output_tokens += output_tokens
            self.total_thinking_tokens += thinking_tokens
            self.total_cache_read_tokens += cache_read_tokens
            self.total_tokens += total_tokens if total_tokens > 0 else (input_tokens + output_tokens + thinking_tokens)

    def summary(self) -> dict[str, Any]:
        with self._lock:
            return {
                "calls": self.calls,
                "failures": self.failures,
                "retries": self.retries,
                "total_duration_s": round(self.total_duration_s, 2),
                "avg_duration_s": round(self.total_duration_s / max(1, self.calls), 2),
                "total_input_tokens": self.total_input_tokens,
                "total_output_tokens": self.total_output_tokens,
                "total_thinking_tokens": self.total_thinking_tokens,
                "total_cache_read_tokens": self.total_cache_read_tokens,
                "total_tokens": self.total_tokens,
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


# Windows CreateProcessW hard command-line limit is 32,767 chars.
# JSON-heavy prompts expand ~29% under subprocess.list2cmdline escaping, so keep escaped cmdline <= 24,000.
_WIN_MAX_PROMPT_CHARS = 24000
_WIN_MAX_CMDLINE_CHARS = 24000


def _trim_middle(text: str, target_len: int) -> str:
    if len(text) <= target_len:
        return text
    marker = "\n\n...[TRUNCATED_FOR_WIN_CLI_LIMIT]...\n\n"
    usable = max(200, target_len - len(marker))
    head = usable // 2
    tail = usable - head
    return text[:head] + marker + text[-tail:]


def _guard_windows_cli_length(text_prompt: str, max_chars: int = _WIN_MAX_PROMPT_CHARS) -> str:
    """Prevent WinError 206 by safely trimming the middle of oversized prompts on Windows."""
    if os.name != "nt":
        return text_prompt
    escaped_len = len(subprocess.list2cmdline(["-p", text_prompt]))
    if len(text_prompt) <= max_chars and escaped_len <= _WIN_MAX_CMDLINE_CHARS:
        return text_prompt
    warnings.warn(
        f"Prompt length ({len(text_prompt)} chars, escaped {escaped_len} chars) exceeded Windows CLI guard "
        f"({max_chars}/{_WIN_MAX_CMDLINE_CHARS}); trimming middle section.",
        RuntimeWarning,
        stacklevel=2,
    )
    trimmed = _trim_middle(text_prompt, min(len(text_prompt), max_chars))
    # Shrink further if list2cmdline escaping (e.g. heavy JSON quotes) still exceeds limit
    while len(subprocess.list2cmdline(["-p", trimmed])) > _WIN_MAX_CMDLINE_CHARS and len(trimmed) > 400:
        next_len = max(400, int(len(trimmed) * 0.8))
        trimmed = _trim_middle(trimmed, next_len)
    return trimmed


class AgyCLIModel:
    """Callable LM backed by `agy -p` (non-interactive print mode)."""

    def __init__(
        self,
        model: str = DEFAULT_GEN_MODEL,
        timeout_s: int = 90,
        max_retries: int = 2,
        no_tools_preamble: bool = True,
        on_call: Callable[[dict[str, Any]], None] | None = None,
        abort_controller: QuotaAbortController | None = None,
        agent: str | None = None,
        profile_dir: str | Path | None = None,
    ) -> None:
        self.model = model
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.no_tools_preamble = no_tools_preamble
        self.on_call = on_call
        self.abort_controller = abort_controller
        self.agent = (agent or "").strip() or None
        self.profile_dir: Path | None = (
            ensure_isolated_agy_profile(agent=self.agent, profile_dir=profile_dir)
            if (profile_dir is not None and str(profile_dir).strip())
            else None
        )
        self.stats = UsageStats()
        # Isolated empty working directory so agy does not scan workspace files
        self._sandbox_dir = Path(tempfile.gettempdir()) / "agy_gepa_empty_cwd"
        self._sandbox_dir.mkdir(parents=True, exist_ok=True)

    def __call__(
        self,
        prompt: str | list[dict[str, Any]],
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        if self.abort_controller is not None and self.abort_controller.is_aborted():
            raise QuotaExhaustedError(
                f"AgyCLIModel short-circuited due to prior quota exhaustion: {self.abort_controller.reason}"
            )
        text_prompt = _normalize_prompt(prompt)
        if self.no_tools_preamble and self.agent != DEFAULT_AGY_AGENT:
            text_prompt = (
                "IMPORTANT: Do NOT call any tools, do NOT read/write files, and do NOT run commands. "
                "Respond directly with the requested text or JSON only.\n\n"
                + text_prompt
            )
        text_prompt = _guard_windows_cli_length(text_prompt)

        schema_path: Path | None = None
        try:
            cmd_prefix = [
                "agy",
                "--model",
                self.model,
                "--output-format",
                "json",
                "--disable-slash-commands",
                "--print-timeout",
                f"{self.timeout_s}s",
            ]
            if self.agent:
                cmd_prefix.extend(["--agent", self.agent])
            if json_schema is not None:
                fd, tmp = tempfile.mkstemp(prefix="agy_schema_", suffix=".json", dir=str(self._sandbox_dir))
                os.close(fd)
                schema_path = Path(tmp)
                schema_path.write_text(json.dumps(json_schema, ensure_ascii=False), encoding="utf-8")
                cmd_prefix.extend(["--json-schema", str(schema_path)])

            if os.name == "nt":
                prefix_len = len(subprocess.list2cmdline(cmd_prefix)) + 16
                budget = max(1000, _WIN_MAX_CMDLINE_CHARS - prefix_len)
                while len(subprocess.list2cmdline(cmd_prefix + ["-p", text_prompt])) > _WIN_MAX_CMDLINE_CHARS and len(text_prompt) > 400:
                    text_prompt = _trim_middle(text_prompt, min(budget, int(len(text_prompt) * 0.8)))

            cmd = cmd_prefix + ["-p", text_prompt]

            sub_env: dict[str, str] | None = None
            if self.profile_dir is not None:
                sub_env = os.environ.copy()
                sub_env["USERPROFILE"] = str(self.profile_dir)
                sub_env["HOME"] = str(self.profile_dir)

            last_err = ""
            for attempt in range(self.max_retries + 1):
                t0 = time.perf_counter()
                try:
                    proc = subprocess.run(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        cwd=str(self._sandbox_dir),
                        env=sub_env,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        capture_output=True,
                        timeout=self.timeout_s + 20,
                    )
                except subprocess.TimeoutExpired:
                    elapsed = time.perf_counter() - t0
                    self.stats.record(elapsed, failed=True, is_retry=(attempt > 0))
                    last_err = f"agy CLI timed out after {self.timeout_s}s"
                    if self.on_call is not None:
                        self.on_call(
                            {
                                "model": self.model,
                                "agent": self.agent or "",
                                "duration_s": round(elapsed, 3),
                                "input_tokens": 0,
                                "output_tokens": 0,
                                "thinking_tokens": 0,
                                "cache_read_tokens": 0,
                                "total_tokens": 0,
                                "attempt": attempt + 1,
                                "retries": attempt,
                                "failed": True,
                                "error": last_err,
                                "prompt": text_prompt,
                                "response": "",
                            }
                        )
                    if attempt < self.max_retries:
                        time.sleep(1.5 * (attempt + 1))
                    continue
                except OSError as exc:
                    elapsed = time.perf_counter() - t0
                    self.stats.record(elapsed, failed=True, is_retry=(attempt > 0))
                    last_err = f"agy CLI OS error: {exc}"
                    if self.on_call is not None:
                        self.on_call(
                            {
                                "model": self.model,
                                "agent": self.agent or "",
                                "duration_s": round(elapsed, 3),
                                "input_tokens": 0,
                                "output_tokens": 0,
                                "thinking_tokens": 0,
                                "cache_read_tokens": 0,
                                "total_tokens": 0,
                                "attempt": attempt + 1,
                                "retries": attempt,
                                "failed": True,
                                "error": last_err,
                                "prompt": text_prompt,
                                "response": "",
                            }
                        )
                    if attempt < self.max_retries:
                        time.sleep(1.5 * (attempt + 1))
                    continue

                elapsed = time.perf_counter() - t0
                full_raw_output = f"{proc.stderr or ''}\n{proc.stdout or ''}"
                if proc.returncode == 0 and proc.stdout.strip():
                    try:
                        payload = json.loads(proc.stdout)
                        if isinstance(payload, dict) and payload.get("status") == "SUCCESS":
                            resp_text = str(payload.get("response", "")).strip()
                            if not resp_text:
                                last_err = "agy returned SUCCESS with empty response"
                            else:
                                usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
                                in_tok = int(usage.get("input_tokens") or 0)
                                out_tok = int(usage.get("output_tokens") or 0)
                                think_tok = int(usage.get("thinking_tokens") or 0)
                                cache_tok = int(usage.get("cache_read_tokens") or 0)
                                tot_tok = int(usage.get("total_tokens") or 0) or (in_tok + out_tok + think_tok)
                                self.stats.record(
                                    elapsed,
                                    input_tokens=in_tok,
                                    output_tokens=out_tok,
                                    thinking_tokens=think_tok,
                                    cache_read_tokens=cache_tok,
                                    total_tokens=tot_tok,
                                    failed=False,
                                    is_retry=(attempt > 0),
                                )
                                if self.on_call is not None:
                                    self.on_call(
                                        {
                                            "model": self.model,
                                            "agent": self.agent or "",
                                            "duration_s": round(elapsed, 3),
                                            "input_tokens": in_tok,
                                            "output_tokens": out_tok,
                                            "thinking_tokens": think_tok,
                                            "cache_read_tokens": cache_tok,
                                            "total_tokens": tot_tok,
                                            "attempt": attempt + 1,
                                            "retries": attempt,
                                            "failed": False,
                                            "error": "",
                                            "prompt": text_prompt,
                                            "response": resp_text,
                                        }
                                    )
                                return resp_text
                        elif isinstance(payload, dict):
                            err_blob = str(payload.get("error") or "")
                            last_err = f"agy status={payload.get('status')} error={err_blob}"
                            if is_quota_exhausted_text(err_blob) or is_quota_exhausted_text(full_raw_output):
                                self.stats.record(elapsed, failed=True, is_retry=(attempt > 0))
                                if self.on_call is not None:
                                    self.on_call(
                                        {
                                            "model": self.model,
                                            "agent": self.agent or "",
                                            "duration_s": round(elapsed, 3),
                                            "input_tokens": 0,
                                            "output_tokens": 0,
                                            "thinking_tokens": 0,
                                            "cache_read_tokens": 0,
                                            "total_tokens": 0,
                                            "attempt": attempt + 1,
                                            "retries": attempt,
                                            "failed": True,
                                            "error": last_err[:300],
                                            "prompt": text_prompt,
                                            "response": "",
                                        }
                                    )
                                if self.abort_controller is not None:
                                    self.abort_controller.trip(last_err[:300])
                                raise QuotaExhaustedError(f"AgyCLIModel quota exhausted (fail-fast): {last_err[:300]}")
                        else:
                            last_err = f"agy returned non-object JSON payload: {proc.stdout.strip()[:200]}"
                    except json.JSONDecodeError:
                        last_err = f"agy returned non-JSON output under --output-format json: {proc.stdout.strip()[:200]}"
                else:
                    last_err = f"rc={proc.returncode} stderr={proc.stderr.strip()[:300]} stdout={proc.stdout.strip()[:200]}"
                    if is_quota_exhausted_text(full_raw_output):
                        self.stats.record(elapsed, failed=True, is_retry=(attempt > 0))
                        if self.on_call is not None:
                            self.on_call(
                                {
                                    "model": self.model,
                                    "agent": self.agent or "",
                                    "duration_s": round(elapsed, 3),
                                    "input_tokens": 0,
                                    "output_tokens": 0,
                                    "thinking_tokens": 0,
                                    "cache_read_tokens": 0,
                                    "total_tokens": 0,
                                    "attempt": attempt + 1,
                                    "retries": attempt,
                                    "failed": True,
                                    "error": last_err[:300],
                                    "prompt": text_prompt,
                                    "response": "",
                                }
                            )
                        if self.abort_controller is not None:
                            self.abort_controller.trip(last_err[:300])
                        raise QuotaExhaustedError(f"AgyCLIModel quota exhausted (fail-fast): {last_err[:300]}")

                self.stats.record(elapsed, failed=True, is_retry=(attempt > 0))
                if self.on_call is not None:
                    self.on_call(
                        {
                            "model": self.model,
                            "agent": self.agent or "",
                            "duration_s": round(elapsed, 3),
                            "input_tokens": 0,
                            "output_tokens": 0,
                            "thinking_tokens": 0,
                            "cache_read_tokens": 0,
                            "total_tokens": 0,
                            "attempt": attempt + 1,
                            "retries": attempt,
                            "failed": True,
                            "error": last_err[:300],
                            "prompt": text_prompt,
                            "response": "",
                        }
                    )
                if self.abort_controller is not None and self.abort_controller.is_aborted():
                    raise QuotaExhaustedError(
                        f"AgyCLIModel aborted mid-retry: {self.abort_controller.reason}"
                    )
                if attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))

            raise RuntimeError(f"AgyCLIModel failed after {self.max_retries + 1} attempts: {last_err}")
        finally:
            if schema_path is not None and schema_path.exists():
                try:
                    schema_path.unlink()
                except OSError:
                    pass
