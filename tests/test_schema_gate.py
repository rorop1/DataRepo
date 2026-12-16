"""Tests for schema_gate.py: deterministic AI item JSON schema validation (no forbidden check)."""

from __future__ import annotations

import sys
from pathlib import Path

STUDIO_ROOT = Path(r"C:\Workspace\rank4_studio")
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import schema_gate


def _valid_item() -> dict:
    return {
        "item_id": "ai_test_001",
        "stem": "표는 어느 물체의 시간에 따른 속도를 나타낸 것이다. 이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?",
        "stimuli": [{"kind": "table", "rows": [{"시간(s)": 0, "속도(m/s)": 0}, {"시간(s)": 2, "속도(m/s)": 4}]}],
        "bogi": ["ㄱ. 가속도의 크기는 2 m/s²이다.", "ㄴ. 2초 동안 이동한 거리는 4 m이다."],
        "choices": ["① ㄱ", "② ㄴ", "③ ㄱ, ㄴ", "④ ㄱ, ㄷ", "⑤ ㄴ, ㄷ"],
        "answer": "③",
    }


def test_valid_ai_item_passes_and_returns_canonical() -> None:
    ok, errors, normalized = schema_gate.validate_ai_item(_valid_item())
    assert ok is True
    assert errors == []
    assert normalized["answer_key"] == "③"
    assert len(normalized["canonical"]["choices"]) == 5


def test_missing_stem_or_wrong_choice_count_or_bad_answer_rejected() -> None:
    bad1 = _valid_item()
    bad1["stem"] = ""
    ok1, errs1, _ = schema_gate.validate_ai_item(bad1)
    assert ok1 is False and errs1

    bad2 = _valid_item()
    bad2["choices"] = ["① ㄱ", "② ㄴ", "③ ㄷ", "④ ㄹ"]  # only 4 choices
    ok2, errs2, _ = schema_gate.validate_ai_item(bad2)
    assert ok2 is False and errs2

    bad3 = _valid_item()
    bad3["answer"] = "⑥"
    ok3, errs3, _ = schema_gate.validate_ai_item(bad3)
    assert ok3 is False and errs3


def test_schema_gate_never_rejects_on_forbidden_keywords() -> None:
    # SPEC rule: schema_gate does NOT check forbidden curriculum keywords (delegated to 1-Shot Blind-Solve)
    item = _valid_item()
    item["stem"] = "반감기 공식과 슈뢰딩거 방정식을 포함한 테스트 발문이다."
    ok, errors, _ = schema_gate.validate_ai_item(item)
    assert ok is True
    assert errors == []
