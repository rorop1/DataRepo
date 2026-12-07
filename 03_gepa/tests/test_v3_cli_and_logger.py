"""Tests for Task 1: agy_lm Windows CLI safety and UTF-8 GEPA Logger."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from agy_lm import (  # noqa: E402
    DEFAULT_GEN_MODEL,
    DEFAULT_JUDGE_MODEL,
    DEFAULT_REFLECTION_MODEL,
    DEFAULT_SOLVER_MODEL,
    AgyCLIModel,
    _WIN_MAX_CMDLINE_CHARS,
)
from trace_logger import UTF8Logger  # noqa: E402


def test_default_model_tiers() -> None:
    assert DEFAULT_GEN_MODEL == "Gemini 4 Hydrogen (Low)"
    assert DEFAULT_SOLVER_MODEL == "Gemini 4 Hydrogen (Low)"
    assert DEFAULT_JUDGE_MODEL == "Gemini 4 Hydrogen (Low)"
    assert DEFAULT_REFLECTION_MODEL == "Gemini 4 Neon (Medium)"


def test_json_heavy_27800_prompt_escaped_cmdline_under_24000(monkeypatch: pytest.MonkeyPatch) -> None:
    captured_cmds: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        captured_cmds.append(list(cmd))
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps({"status": "SUCCESS", "response": "ok", "usage": {"input_tokens": 10, "output_tokens": 2}}),
            stderr="",
        )

    monkeypatch.setattr("agy_lm.os.name", "nt")
    monkeypatch.setattr("agy_lm.subprocess.run", fake_run)

    # 27,800 chars of quote-heavy JSON that would expand ~29% under list2cmdline
    unit = '{"key": "val", "arr": ["a", "b"]} '
    heavy_prompt = (unit * (27800 // len(unit) + 1))[:27800]
    assert len(heavy_prompt) == 27800
    assert len(subprocess.list2cmdline(["-p", heavy_prompt])) > 32767

    lm = AgyCLIModel(model=DEFAULT_GEN_MODEL, max_retries=0)
    with pytest.warns(RuntimeWarning):
        out = lm(heavy_prompt)

    assert out == "ok"
    assert len(captured_cmds) == 1
    assert len(subprocess.list2cmdline(captured_cmds[0])) <= _WIN_MAX_CMDLINE_CHARS


def test_oserror_is_caught_and_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = {"count": 0}

    def fake_run(cmd, **kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise OSError(206, "The filename or extension is too long")
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps({"status": "SUCCESS", "response": "recovered"}),
            stderr="",
        )

    monkeypatch.setattr("agy_lm.subprocess.run", fake_run)
    monkeypatch.setattr("agy_lm.time.sleep", lambda _: None)

    lm = AgyCLIModel(max_retries=1)
    out = lm("hello")
    assert out == "recovered"
    assert attempts["count"] == 2
    assert lm.stats.calls == 2
    assert lm.stats.failures == 1


def test_non_json_output_is_failed_and_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = {"count": 0}

    def fake_run(cmd, **kwargs):
        attempts["count"] += 1
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout="NOT A JSON RESPONSE",
            stderr="",
        )

    monkeypatch.setattr("agy_lm.subprocess.run", fake_run)
    monkeypatch.setattr("agy_lm.time.sleep", lambda _: None)

    lm = AgyCLIModel(max_retries=1)
    with pytest.raises(RuntimeError, match="non-JSON"):
        lm("hello")

    assert attempts["count"] == 2
    assert lm.stats.calls == 2
    assert lm.stats.failures == 2


def test_utf8_logger_handles_cp949_console_and_writes_utf8_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_file = tmp_path / "run_log.txt"
    cp949_buf = io.BytesIO()
    cp949_stream = io.TextIOWrapper(cp949_buf, encoding="cp949", errors="strict")
    monkeypatch.setattr(sys, "stdout", cp949_stream)
    monkeypatch.setattr(sys, "stderr", cp949_stream)

    sample = "이온 결합: Na⁺ + Cl⁻ → NaCl • 시험지 – 기준점 v₀"
    with UTF8Logger(log_file) as logger:
        logger.log(sample)
        print(sample)

    saved = log_file.read_text(encoding="utf-8")
    assert "Na⁺" in saved
    assert "Cl⁻" in saved
    assert "•" in saved
    assert "–" in saved
    assert "v₀" in saved


def test_agy_agent_flag_and_full_usage_token_ledger(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from trace_logger import RunTraceLogger

    captured_cmds: list[list[str]] = []
    captured_envs: list[dict[str, str] | None] = []
    attempt = {"n": 0}

    def fake_run(cmd, **kwargs):
        captured_cmds.append(list(cmd))
        captured_envs.append(kwargs.get("env"))
        attempt["n"] += 1
        if attempt["n"] == 1:
            return subprocess.CompletedProcess(args=cmd, returncode=1, stdout="", stderr="transient error")
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps(
                {
                    "status": "SUCCESS",
                    "response": "OK",
                    "usage": {
                        "input_tokens": 6143,
                        "output_tokens": 120,
                        "thinking_tokens": 450,
                        "cache_read_tokens": 2000,
                        "total_tokens": 6713,
                    },
                }
            ),
            stderr="",
        )

    monkeypatch.setattr("agy_lm.subprocess.run", fake_run)
    monkeypatch.setattr("agy_lm.time.sleep", lambda _: None)

    iso_profile = tmp_path / "iso_profile"
    logger = RunTraceLogger(tmp_path)
    lm = AgyCLIModel(
        model=DEFAULT_GEN_MODEL,
        agent="barelm",
        profile_dir=iso_profile,
        max_retries=1,
        on_call=lambda rec: logger.log_lm_call("gen", rec),
    )
    assert (iso_profile / ".gemini" / "config" / "agents" / "barelm.md").exists()
    assert lm("ping") == "OK"
    assert "--agent" in captured_cmds[0]
    assert captured_cmds[0][captured_cmds[0].index("--agent") + 1] == "barelm"
    assert captured_envs[0] is not None
    assert captured_envs[0]["USERPROFILE"] == str(iso_profile)
    assert captured_envs[0]["HOME"] == str(iso_profile)
    # barelm already enforces tools: [] + system instruction; avoid duplicating user preamble
    prompt_arg = captured_cmds[0][captured_cmds[0].index("-p") + 1]
    assert "Do NOT call any tools" not in prompt_arg

    st = lm.stats.summary()
    assert st["calls"] == 2
    assert st["failures"] == 1
    assert st["retries"] == 1
    assert st["total_input_tokens"] == 6143
    assert st["total_output_tokens"] == 120
    assert st["total_thinking_tokens"] == 450
    assert st["total_cache_read_tokens"] == 2000
    assert st["total_tokens"] == 6713

    ledger = logger.token_ledger_summary()
    assert ledger["totals"]["calls"] == 2
    assert ledger["totals"]["failures"] == 1
    assert ledger["by_role"]["gen"]["total_tokens"] == 6713
    assert ledger["by_role"]["gen"]["cache_read_tokens"] == 2000

    audit_path = logger.write_audit_summary("Ledger Test")
    md = audit_path.read_text(encoding="utf-8")
    assert "역할별 토큰 원장" in md
    assert "6,713" in md


def test_eval_disk_cache_version_and_agent_isolation() -> None:
    from evaluator import EVAL_CACHE_VERSION, EvalDiskCache

    k1 = EvalDiskCache.make_key("c1", "t1", "g", "h", [], "M1|M1|M1", True, cache_version=EVAL_CACHE_VERSION)
    k2 = EvalDiskCache.make_key("c1", "t1", "g", "h", [], "M1|M1|M1", True, cache_version="v3.2")
    k3 = EvalDiskCache.make_key("c1", "t1", "g", "h", [], "M1[barelm]|M1[barelm]|M1[barelm]", True, cache_version=EVAL_CACHE_VERSION)
    assert k1 != k2
    assert k1 != k3
