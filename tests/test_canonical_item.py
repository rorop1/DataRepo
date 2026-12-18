from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vector_toolkit.canonical_item import to_blind_dict

DB_PATH = ROOT / "vector_toolkit" / "data" / "unified_v4_287.db"


def test_kice_draft_06_preserves_both_tables_and_symbols() -> None:
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        raw = conn.execute("SELECT question_json FROM questions WHERE id = ?", ("kice-2028-draft-06",)).fetchone()[0]
    finally:
        conn.close()
    q = json.loads(raw)
    blind = to_blind_dict(q)
    assert len(blind["stimulus"]) == 3
    blob = json.dumps(blind, ensure_ascii=False)
    for token in ("12N", "t1", "t2", "㉠", "x", "y", "[fig1]", "▲", "●", "■", "파란색"):
        assert token in blob, f"Missing token {token!r} in canonical item"


def test_all_287_db_items_have_zero_silent_drops() -> None:
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT id, question_json FROM questions").fetchall()
    finally:
        conn.close()
    assert len(rows) == 287
    for qid, raw in rows:
        q = json.loads(raw)
        blind = to_blind_dict(q)
        assert blind["stem"], f"{qid}: empty stem"
        assert len(blind["choices"]) == 5, f"{qid}: expected 5 choices"
        assert len(blind["stimulus"]) == len(q.get("stimuli") or []), (
            f"{qid}: stimulus block count mismatch ({len(blind['stimulus'])} != {len(q.get('stimuli') or [])})"
        )
        if q.get("figure_description"):
            assert blind["figure_specs"], f"{qid}: figure_description dropped"


def test_catch_all_preserves_unknown_content_fields() -> None:
    sample = {
        "stem": "문제 발문",
        "stimuli": [{"kind": "custom_widget", "caption": "신규 캡션", "markdown": "|A|B|\n|---|---|\n|1|2|"}],
        "choices": ["①", "②", "③", "④", "⑤"],
        "notes": "단, 중력 가속도는 10 m/s^2이다.",
        "answer": 3,
        "question_image": "images/secret.png",
    }
    blind = to_blind_dict(sample)
    assert "answer" not in blind
    assert "question_image" not in blind
    assert "extra_fields" in blind and "notes" in blind["extra_fields"]
    blob = json.dumps(blind, ensure_ascii=False)
    assert "신규 캡션" in blob
    assert "중력 가속도" in blob
    assert "secret.png" not in blob


def test_blind_dict_keeps_full_stimuli_without_truncation() -> None:
    long_text = "실험 조건 " * 100
    item = {
        "stem": "발문",
        "stimuli": [{"kind": "passage", "text": long_text}],
        "bogi": ["ㄱ. 보기1"],
        "choices": ["①", "②", "③", "④", "⑤"],
    }
    blind = to_blind_dict(item)
    assert len(blind["stimulus"]) == 1
    assert len(blind["stimulus"][0]) == len(long_text.strip())
