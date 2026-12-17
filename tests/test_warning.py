"""Regression tests for aiglab/warning.py against the original buggy HTML fixture."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AIGLAB = ROOT / "aiglab"
sys.path.insert(0, str(AIGLAB))

import warning  # noqa: E402

ORIG_BUGGY_HTML = AIGLAB / "exam_25q_6pages_final_v4.orig.bak.html"
CLEAN_HTML = AIGLAB / "exam_25q_6pages_final_v4.html"
WARNING_PY = AIGLAB / "warning.py"


def _by_code(warns: list[warning.WarningItem], code: str, zone: str | None = None) -> set[int]:
    return {w.qnum for w in warns if w.code == code and (zone is None or w.zone == zone)}


def test_orig_buggy_fixture_catches_all_known_regressions():
    assert ORIG_BUGGY_HTML.exists(), f"Missing baseline fixture: {ORIG_BUGGY_HTML}"
    warns = warning.lint_exam_html(ORIG_BUGGY_HTML.read_text(encoding="utf-8"))

    # Score bugs
    assert _by_code(warns, "SCORE_MISSING", "body") == {3, 11, 24, 25}
    assert _by_code(warns, "SCORE_MISMATCH", "body") == {8}

    # Chemical / math / script markup bugs
    assert 7 in _by_code(warns, "SUSPECT_SCRIPT_TAG", "body")
    assert 7 in _by_code(warns, "SUSPECT_SCRIPT_TAG", "fig-box")
    assert {17, 25}.issubset(_by_code(warns, "RAW_TEX_SCRIPT"))
    assert {3, 9, 25}.issubset(_by_code(warns, "UNICODE_SCRIPT"))

    # Range tilde (including tag boundary in Q16), strong misuse, code remnants
    assert {7, 16, 18, 24, 25}.issubset(_by_code(warns, "ASCII_TILDE"))
    assert 11 in _by_code(warns, "UNEXPECTED_STRONG", "body")
    assert len(_by_code(warns, "STRAY_CODE_TAG")) >= 15

    # Vision smoke-test discovery: blank Q23 quote-box
    assert 23 in _by_code(warns, "UNSTRUCTURED_QUOTE_BOX", "body")


def test_synthetic_fullwidth_bogi_and_clean_item():
    sample_bogi = (
        '<article class="q-item" data-q="1">'
        '<span class="m-score">2.0점</span>'
        '<div class="q-body"><p>〈보기〉에서 고른 것은? [2.0점]</p></div>'
        "</article>"
    )
    warns = warning.lint_exam_html(sample_bogi)
    assert _by_code(warns, "FULLWIDTH_BOGI", "body") == {1}

    sample_clean = (
        '<article class="q-item" data-q="1">'
        '<span class="m-score">2.0점</span>'
        '<div class="q-body">'
        '<p><span class="q-num">1.</span> 물(H<sub>2</sub>O)의 성질이다.</p>'
        '<div class="quote-box"><ul><li>조건 A∼B</li></ul></div>'
        "<p>옳은 것을 &lt;보기&gt;에서 고른 것은? [2.0점]</p>"
        "</div></article>"
    )
    assert warning.lint_exam_html(sample_clean) == []


def test_cleaned_html_zero_warnings_and_cli_strict():
    assert CLEAN_HTML.exists()
    assert warning.lint_exam_html(CLEAN_HTML.read_text(encoding="utf-8")) == []

    res_ok = subprocess.run(
        [sys.executable, str(WARNING_PY), str(CLEAN_HTML), "--strict"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_ok.returncode == 0

    res_fail = subprocess.run(
        [sys.executable, str(WARNING_PY), str(ORIG_BUGGY_HTML), "--body-only", "--strict"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_fail.returncode == 1
