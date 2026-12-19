"""Regression tests for aiglab/warning.py (canonical JSON + legacy HTML)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AIGLAB = ROOT / "aiglab"
sys.path.insert(0, str(AIGLAB))

import warning  # noqa: E402

ORIG_BUGGY_JSON = AIGLAB / "old" / "selected" / "selected_items_v4.json"
CLEAN_JSON = AIGLAB / "exams" / "exam01" / "exam_25q_6pages_final_exam01.json"
ORIG_BUGGY_HTML = AIGLAB / "old" / "exam_25q_6pages_final_v4.orig.bak.html"
CLEAN_HTML = AIGLAB / "old" / "exam_25q_6pages_final_v4.html"
WARNING_PY = AIGLAB / "warning.py"


def _by_code(warns: list[warning.WarningItem], code: str, zone: str | None = None) -> set[int]:
    return {w.qnum for w in warns if w.code == code and (zone is None or w.zone == zone)}


def test_canonical_json_orig_catches_all_known_regressions():
    assert ORIG_BUGGY_JSON.exists(), f"Missing baseline JSON fixture: {ORIG_BUGGY_JSON}"
    warns = warning.lint_exam_file(ORIG_BUGGY_JSON)

    assert _by_code(warns, "SCORE_MISSING", "body") == {3, 11, 24, 25}
    assert _by_code(warns, "SCORE_MISMATCH", "body") == {8}
    assert 24 in _by_code(warns, "MISSING_FIG_ANCHOR", "body")
    assert 25 in _by_code(warns, "RAW_TEX_SCRIPT", "body")
    assert {3, 9, 25}.issubset(_by_code(warns, "UNICODE_SCRIPT"))
    assert {7, 18, 20, 24, 25}.issubset(_by_code(warns, "ASCII_TILDE", "body"))
    assert {11, 21, 24}.issubset(_by_code(warns, "UNEXPECTED_STRONG", "body"))
    assert {3, 22, 24}.issubset(_by_code(warns, "STRAY_BACKTICK", "body"))


def test_canonical_json_clean_zero_warnings_and_cli_strict():
    assert CLEAN_JSON.exists()
    assert warning.lint_exam_file(CLEAN_JSON) == []

    res_ok = subprocess.run(
        [sys.executable, str(WARNING_PY), str(CLEAN_JSON), "--strict"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_ok.returncode == 0

    res_fail = subprocess.run(
        [sys.executable, str(WARNING_PY), str(ORIG_BUGGY_JSON), "--body-only", "--strict"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_fail.returncode == 1


def test_legacy_html_regressions_and_clean():
    assert ORIG_BUGGY_HTML.exists()
    warns = warning.lint_exam_file(ORIG_BUGGY_HTML)
    assert _by_code(warns, "SCORE_MISSING", "body") == {3, 11, 24, 25}
    assert _by_code(warns, "SCORE_MISMATCH", "body") == {8}
    assert 7 in _by_code(warns, "SUSPECT_SCRIPT_TAG", "body")
    assert 23 in _by_code(warns, "UNSTRUCTURED_QUOTE_BOX", "body")

    assert CLEAN_HTML.exists()
    assert warning.lint_exam_file(CLEAN_HTML) == []


def test_synthetic_fullwidth_bogi_and_unbalanced_math():
    sample_json = {
        "items": [
            {
                "q_num": 1,
                "score": 2.0,
                "page": 1,
                "question_json": {
                    "stem": "〈보기〉에서 $x + 1 고른 것은? [2.0점]",
                    "stimuli": [{"kind": "passage", "text": "자료"}],
                    "bogi": [],
                    "choices": [],
                    "figure_description": "",
                },
            }
        ]
    }
    warns = warning.lint_exam_json(sample_json)
    assert _by_code(warns, "FULLWIDTH_BOGI", "body") == {1}
    assert _by_code(warns, "UNBALANCED_MATH", "body") == {1}
