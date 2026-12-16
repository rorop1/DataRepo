"""Tests for server.py: blind leak prevention, image 403 gate, submit/skip/reveal lifecycle."""

from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

STUDIO_ROOT = Path(r"C:\Workspace\rank4_studio")
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import core_store
import server


FORBIDDEN_BLIND_KEYS = {
    "item_id",
    "source_tier",
    "is_ai",
    "image_path",
    "image_url",
    "db_image_path",
    "processedimages",
    "sp_primary",
    "block_a",
    "block_b",
    "block_c",
    "block_bc",
    "hops",
    "pat_6way",
    "b_tags",
    "sub_source",
    "dataset",
    "ai_diagnostics",
}


def _collect_keys(obj: object) -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(str(k))
            keys.update(_collect_keys(v))
    elif isinstance(obj, list):
        for item in obj:
            keys.update(_collect_keys(item))
    return keys


@pytest.fixture()
def live_server(tmp_path: Path):
    store = core_store.CoreStore.load()
    app = server.StudioApp(store=store, data_dir=tmp_path / "data")
    httpd = server.create_http_server(app, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}", app, tmp_path / "data"
    httpd.shutdown()
    httpd.server_close()


def _http_json(url: str, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"raw": raw}
        return err.code, payload


def _http_raw(url: str) -> tuple[int, bytes, str]:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, resp.read(), resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as err:
        return err.code, err.read(), err.headers.get("Content-Type", "")


def test_session_next_past4_unlocks_image_while_keeping_meta_blind(live_server) -> None:
    base_url, _app, _data_dir = live_server

    status, payload = _http_json(f"{base_url}/api/session/next?mode=past4")
    assert status == 200
    assert payload["mode"] == "past4"
    assert payload["images_locked"] is False
    assert len(payload["cards"]) == 4
    assert [c["slot"] for c in payload["cards"]] == ["A", "B", "C", "D"]

    all_keys = _collect_keys(payload)
    # In past4, image_url (/api/image/<sid>/<slot>) is allowed; source/item_id/filesystem paths remain forbidden
    leaked = all_keys & (FORBIDDEN_BLIND_KEYS - {"image_url"})
    assert leaked == set(), f"Blind payload leaked forbidden keys: {leaked}"

    raw_cards_str = json.dumps(payload["cards"], ensure_ascii=False)
    for forbidden_token in ("kice-2028", "mock-2025", "mock-2026", "processed", ".png", "KICE"):
        assert forbidden_token not in raw_cards_str

    session_id = payload["session_id"]

    # In past4, image endpoint MUST be unlocked (HTTP 200 PNG) BEFORE submit
    img_status, img_bytes, content_type = _http_raw(f"{base_url}/api/image/{session_id}/A")
    assert img_status == 200
    assert "image/png" in content_type
    assert img_bytes.startswith(b"\x89PNG")

    # Reveal endpoint MUST still return 403 before submit (source/meta remain blind)
    rev_status, _ = _http_json(f"{base_url}/api/reveal/{session_id}")
    assert rev_status == 403


def test_mixed31_strictly_locks_images_until_submit(live_server, tmp_path: Path) -> None:
    base_url, app, data_dir = live_server
    import agent_bridge

    bundle = agent_bridge.prepare_batch(app.store, data_dir=data_dir, count=1, dci="DCI_02", seed=3)
    slot0 = bundle["slots"][0]
    draft_path = tmp_path / "draft_mix.json"
    draft_path.write_text(
        json.dumps(
            [
                {
                    "dci_id": slot0["dci_id"],
                    "past_item_ids": slot0["eval_past_item_ids"],
                    "prompt_version": "v1",
                    "model_id": "gemini-test",
                    "ai_item": {
                        "item_id": "ai_lock_test",
                        "stem": "테스트 발문",
                        "choices": ["① 1", "② 2", "③ 3", "④ 4", "⑤ 5"],
                        "answer": "①",
                    },
                    "blind_solve": {
                        "passed": True,
                        "predicted_answer": "①",
                        "answer_match": True,
                        "ambiguity_free": True,
                        "forbidden_ok": True,
                    },
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    agent_bridge.enqueue_batch(app.store, data_dir=data_dir, input_path=draft_path)

    status, payload = _http_json(f"{base_url}/api/session/next?mode=mixed31")
    assert status == 200
    assert payload["images_locked"] is True
    all_keys = _collect_keys(payload)
    assert (all_keys & FORBIDDEN_BLIND_KEYS) == set()

    sid = payload["session_id"]
    # In mixed31, image endpoint MUST return 403 before submit
    img_status, _, _ = _http_raw(f"{base_url}/api/image/{sid}/A")
    assert img_status == 403


def test_submit_locks_session_persists_jsonl_and_unlocks_image_and_reveal(live_server) -> None:
    base_url, _app, data_dir = live_server

    status, sess = _http_json(f"{base_url}/api/session/next?mode=past4&dci=DCI_02")
    assert status == 200
    sid = sess["session_id"]

    submit_body = {
        "session_id": sid,
        "rankings": {"A": 1, "B": 2, "C": 2, "D": 4},
        "flags": {"A": "gem", "B": None, "C": None, "D": "trash"},
        "reviews": {"A": "자료 해석이 깔끔함", "B": "", "C": "", "D": "선지가 단순함"},
        "reported_slots": ["C"],
    }
    sub_status, reveal = _http_json(f"{base_url}/api/session/submit", method="POST", body=submit_body)
    assert sub_status == 200
    assert reveal["session_id"] == sid
    assert reveal["status"] == "submitted"
    assert len(reveal["cards"]) == 4

    # Tie normalization: B and C tied for 2nd -> average rank 2.5
    ranks_by_slot = {c["slot"]: c["rank"] for c in reveal["cards"]}
    assert ranks_by_slot == {"A": 1.0, "B": 2.5, "C": 2.5, "D": 4.0}
    assert all(c["source_tier"] in ("KICE", "G2", "G1") for c in reveal["cards"])
    assert all(c["has_image"] is True and c["image_url"] for c in reveal["cards"])

    # Image endpoint MUST now return 200 with PNG bytes
    img_status, img_bytes, content_type = _http_raw(f"{base_url}/api/image/{sid}/A")
    assert img_status == 200
    assert "image/png" in content_type
    assert img_bytes.startswith(b"\x89PNG")

    # Reveal endpoint MUST now return 200 (for Chrome back/forward revisit)
    rev_status, rev_payload = _http_json(f"{base_url}/api/reveal/{sid}")
    assert rev_status == 200
    assert rev_payload["session_id"] == sid

    # Re-submitting MUST be blocked (immutable lock)
    dup_status, _ = _http_json(f"{base_url}/api/session/submit", method="POST", body=submit_body)
    assert dup_status == 409

    # Persistent append-only JSONL files written
    sessions_log = core_store.read_jsonl(data_dir / "sessions.jsonl")
    reviews_log = core_store.read_jsonl(data_dir / "raw_reviews.jsonl")
    flagged_log = core_store.read_jsonl(data_dir / "flagged_items.jsonl")
    assert len(sessions_log) == 1
    assert sessions_log[0]["session_id"] == sid
    assert len(reviews_log) == 2  # A and D had non-empty reviews
    assert len(flagged_log) == 1
    assert flagged_log[0]["slot"] == "C"


def test_skip_session_logs_skipped_and_index_html_served(live_server) -> None:
    base_url, _app, data_dir = live_server

    html_status, html_bytes, html_ct = _http_raw(f"{base_url}/")
    assert html_status == 200
    assert "text/html" in html_ct
    assert b"Rank4 Studio" in html_bytes

    _, sess = _http_json(f"{base_url}/api/session/next?mode=past4")
    sid = sess["session_id"]
    skip_status, skip_res = _http_json(
        f"{base_url}/api/session/skip",
        method="POST",
        body={"session_id": sid, "reason": "skip test"},
    )
    assert skip_status == 200
    assert skip_res["ok"] is True

    sessions_log = core_store.read_jsonl(data_dir / "sessions.jsonl")
    assert len(sessions_log) == 1
    assert sessions_log[0]["status"] == "skipped"


def test_leaderboard_history_post_notes_settings_and_notifications(live_server) -> None:
    base_url, _app, data_dir = live_server

    # Submit 2 sessions and skip 1 session
    _, s1 = _http_json(f"{base_url}/api/session/next?mode=past4&dci=DCI_02")
    _http_json(
        f"{base_url}/api/session/submit",
        method="POST",
        body={
            "session_id": s1["session_id"],
            "rankings": {"A": 1, "B": 2, "C": 2, "D": 4},
            "flags": {"A": "gem", "B": None, "C": None, "D": "trash"},
            "reviews": {"A": "핵심 개념 추론 우수", "B": "", "C": "", "D": ""},
            "reported_slots": [],
        },
    )

    _, s2 = _http_json(f"{base_url}/api/session/next?mode=past4&dci=DCI_05")
    _http_json(
        f"{base_url}/api/session/submit",
        method="POST",
        body={
            "session_id": s2["session_id"],
            "rankings": {"A": 1, "B": 2, "C": 3, "D": 4},
            "flags": {"A": None, "B": None, "C": None, "D": None},
            "reviews": {"A": "무난한 기출", "B": "", "C": "", "D": ""},
            "reported_slots": [],
        },
    )

    # Create an active (unsubmitted) session to verify /api/history/<active_id> is 403
    _, s_active = _http_json(f"{base_url}/api/session/next?mode=past4")
    h_block_status, _ = _http_json(f"{base_url}/api/history/{s_active['session_id']}")
    assert h_block_status == 403

    # Leaderboard endpoint
    lb_status, lb = _http_json(f"{base_url}/api/leaderboard")
    assert lb_status == 200
    assert len(lb["past_rankings"]) >= 4
    assert "ai_scorecard" in lb

    # History list & filters
    h_status, hist = _http_json(f"{base_url}/api/history?dci=DCI_02&flag=gem")
    assert h_status == 200
    assert len(hist["sessions"]) == 1
    assert hist["sessions"][0]["session_id"] == s1["session_id"]

    # History detail (read-only reveal)
    hd_status, detail = _http_json(f"{base_url}/api/history/{s1['session_id']}")
    assert hd_status == 200
    assert detail["session_id"] == s1["session_id"]
    assert detail["post_notes"] == []

    # Post-reveal note appends ONLY to post_reveal_notes.jsonl, never alters sessions.jsonl
    sessions_before = (data_dir / "sessions.jsonl").read_text(encoding="utf-8")
    pn_status, pn_res = _http_json(
        f"{base_url}/api/session/post-note",
        method="POST",
        body={"session_id": s1["session_id"], "note": "공개 후 보니 KICE 문항이 확실히 좋음"},
    )
    assert pn_status == 200
    assert len(pn_res["post_notes"]) == 1
    assert (data_dir / "sessions.jsonl").read_text(encoding="utf-8") == sessions_before
    notes_log = core_store.read_jsonl(data_dir / "post_reveal_notes.jsonl")
    assert len(notes_log) == 1

    # Settings GET/POST: during warmup (2 < 20, no mixed31 history), ai_queue_low is suppressed
    st_status0, st_data0 = _http_json(
        f"{base_url}/api/settings",
        method="POST",
        body={"review_nudge_threshold": 1, "ai_queue_low_threshold": 1},
    )
    assert st_status0 == 200
    assert st_data0["hud"]["warmup_done"] is False
    notif_types0 = {n["type"] for n in st_data0["notifications"]}
    assert "review_nudge" in notif_types0
    assert "ai_queue_low" not in notif_types0

    # Disabling warmup_sessions_target immediately activates ai_queue_low notification
    st_status, st_data = _http_json(
        f"{base_url}/api/settings",
        method="POST",
        body={"review_nudge_threshold": 1, "ai_queue_low_threshold": 1, "warmup_sessions_target": 0},
    )
    assert st_status == 200
    assert st_data["settings"]["review_nudge_threshold"] == 1
    notif_types = {n["type"] for n in st_data["notifications"]}
    assert "review_nudge" in notif_types
    assert "ai_queue_low" in notif_types
    assert all(n.get("copy_prompt") for n in st_data["notifications"])

    # Playbook & Flagged endpoints
    pb_status, pb_data = _http_json(f"{base_url}/api/playbook")
    assert pb_status == 200
    assert "current_md" in pb_data
    assert pb_data["hud"]["quick_prompts"]["ai_batch"]
    assert pb_data["hud"]["quick_prompts"]["playbook_update"]

    fl_status, fl_data = _http_json(f"{base_url}/api/flagged")
    assert fl_status == 200
    assert fl_data["total_reports"] == 0


def test_mixed31_queue_preserved_until_submit_and_blind_solve_revealed(live_server, tmp_path: Path) -> None:
    base_url, app, data_dir = live_server
    import agent_bridge

    bundle = agent_bridge.prepare_batch(app.store, data_dir=data_dir, count=1, dci="DCI_02", seed=13)
    slot0 = bundle["slots"][0]
    draft_path = tmp_path / "draft_preserve.json"
    draft_path.write_text(
        json.dumps(
            [
                {
                    "dci_id": slot0["dci_id"],
                    "past_item_ids": slot0["eval_past_item_ids"],
                    "model_id": "gemini-preserve",
                    "ai_item": {
                        "item_id": "ai_preserve_01",
                        "stem": "보존 테스트 발문",
                        "choices": ["① 1", "② 2", "③ 3", "④ 4", "⑤ 5"],
                        "answer": "②",
                    },
                    "blind_solve": {
                        "passed": True,
                        "predicted_answer": "②",
                        "answer_match": True,
                        "ambiguity_free": True,
                        "forbidden_ok": True,
                    },
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    agent_bridge.enqueue_batch(app.store, data_dir=data_dir, input_path=draft_path)

    # Fetch mixed31 twice without submitting (simulating browser refresh) -> queue MUST NOT be lost!
    s1_code, s1 = _http_json(f"{base_url}/api/session/next?mode=mixed31")
    assert s1_code == 200
    assert len(json.loads((data_dir / "ai_queue.json").read_text(encoding="utf-8"))) == 1

    s2_code, s2 = _http_json(f"{base_url}/api/session/next?mode=mixed31")
    assert s2_code == 200
    assert len(json.loads((data_dir / "ai_queue.json").read_text(encoding="utf-8"))) == 1

    # Submitting consumes the queue item and reveals blind_solve
    sub_code, reveal = _http_json(
        f"{base_url}/api/session/submit",
        method="POST",
        body={
            "session_id": s2["session_id"],
            "rankings": {"A": 1, "B": 2, "C": 3, "D": 4},
            "flags": {},
            "reviews": {},
            "reported_slots": [],
        },
    )
    assert sub_code == 200
    assert len(json.loads((data_dir / "ai_queue.json").read_text(encoding="utf-8"))) == 0
    ai_card = next(c for c in reveal["cards"] if c["is_ai"])
    assert ai_card["blind_solve"]["passed"] is True
    assert ai_card["blind_solve"]["forbidden_ok"] is True


def test_skip_preserves_reported_slots_and_submit_is_transactional_and_numeric_playbook_sort(live_server) -> None:
    base_url, app, data_dir = live_server

    # 1) Submit with invalid flag on slot D MUST NOT leave partial reviews/flags for slots A-C
    _, s1 = _http_json(f"{base_url}/api/session/next?mode=past4")
    bad_code, _ = _http_json(
        f"{base_url}/api/session/submit",
        method="POST",
        body={
            "session_id": s1["session_id"],
            "rankings": {"A": 1, "B": 2, "C": 3, "D": 4},
            "flags": {"A": "gem", "D": "INVALID_FLAG"},
            "reviews": {"A": "이 리뷰는 롤백되어야 함"},
            "reported_slots": ["B"],
        },
    )
    assert bad_code == 400
    assert core_store.read_jsonl(data_dir / "raw_reviews.jsonl") == []
    assert core_store.read_jsonl(data_dir / "flagged_items.jsonl") == []
    assert core_store.read_jsonl(data_dir / "sessions.jsonl") == []

    # 2) Skip session MUST persist reported_slots to flagged_items.jsonl
    skip_code, skip_res = _http_json(
        f"{base_url}/api/session/skip",
        method="POST",
        body={"session_id": s1["session_id"], "reason": "bad_fig", "reported_slots": ["C"]},
    )
    assert skip_code == 200
    assert skip_res["reported_count"] == 1
    flagged = core_store.read_jsonl(data_dir / "flagged_items.jsonl")
    assert len(flagged) == 1
    assert flagged[0]["slot"] == "C"
    assert flagged[0]["session_status"] == "skipped"

    # 3) Playbook snapshots MUST sort numerically (v10 > v9 > v2)
    hist_dir = data_dir / "playbook_history"
    hist_dir.mkdir(parents=True, exist_ok=True)
    for v in (1, 2, 9, 10):
        (hist_dir / f"v{v}.md").write_text(f"# v{v}", encoding="utf-8")
    pb_code, pb_payload = _http_json(f"{base_url}/api/playbook")
    assert pb_code == 200
    assert [s["version"] for s in pb_payload["snapshots"]] == ["v10", "v9", "v2", "v1"]

    # 4) Strict settings validation rejects bool("false"), ai_batch_size=0, and null ints
    for bad_payload in (
        {"empty_review_warning": "false"},
        {"ai_batch_size": 0},
        {"review_nudge_threshold": None},
    ):
        code, _ = _http_json(f"{base_url}/api/settings", method="POST", body=bad_payload)
        assert code == 400


def test_v2_skipped_session_reopenable_in_history_with_full_metadata_and_image(live_server) -> None:
    base_url, _app, _data_dir = live_server

    code, sess = _http_json(f"{base_url}/api/session/next?mode=past4&dci=DCI_02")
    assert code == 200
    sid = sess["session_id"]

    skip_code, _ = _http_json(
        f"{base_url}/api/session/skip",
        method="POST",
        body={"session_id": sid, "reason": "user_skip", "reported_slots": []},
    )
    assert skip_code == 200

    # Skipped session MUST be reopenable via /api/history/<sid>, /api/reveal/<sid>, /api/image/<sid>/A, and accept post-notes
    h_code, rev = _http_json(f"{base_url}/api/history/{sid}")
    assert h_code == 200
    assert rev["status"] == "skipped"
    assert len(rev["cards"]) == 4
    c0 = rev["cards"][0]
    assert c0["item_id"]
    assert c0["canonical"]["stem"]
    assert c0["meta"]["block_a"]["dci_primary"]
    assert c0["meta"]["block_b"]["sp_primary"]
    assert "block_a" in c0["meta"]
    assert "block_b" in c0["meta"]
    assert "block_c" in c0["meta"]
    assert "standards_enriched" not in c0["meta"]
    assert isinstance(c0["meta"]["standards_gen"], list) and len(c0["meta"]["standards_gen"]) >= 1

    img_code, img_bytes, _ = _http_raw(f"{base_url}/api/image/{sid}/A")
    assert img_code == 200
    assert img_bytes.startswith(b"\x89PNG")

    note_code, note_res = _http_json(
        f"{base_url}/api/session/post-note",
        method="POST",
        body={"session_id": sid, "note": "건너뛴 세션 후속 메모"},
    )
    assert note_code == 200
    assert any(n["note"] == "건너뛴 세션 후속 메모" for n in note_res["post_notes"])


def test_v2_blind_search_mode_early_open_optional_ranking_and_3field_reviews(live_server) -> None:
    base_url, _app, data_dir = live_server

    # 1) past4 MUST still forbid /api/session/open before submit (strict blind gate)
    _, p4 = _http_json(f"{base_url}/api/session/next?mode=past4")
    p4_open_code, _ = _http_json(f"{base_url}/api/session/open?session_id={p4['session_id']}&slot=A")
    assert p4_open_code == 403

    # 2) blind_search starts blind, unlocks /api/session/open per-card & ALL, returns rich metadata + standards_distill
    code, bs = _http_json(f"{base_url}/api/session/next?mode=blind_search&dci=DCI_02")
    assert code == 200
    assert bs["mode"] == "blind_search"
    assert bs["can_open_cards"] is True
    assert bs["images_locked"] is False
    sid = bs["session_id"]

    open_code, opened_a = _http_json(f"{base_url}/api/session/open?session_id={sid}&slot=A")
    assert open_code == 200
    assert opened_a["card"]["slot"] == "A"
    assert opened_a["card"]["item_id"]
    meta = opened_a["card"]["meta"]
    assert meta["block_a"]["dci_primary"]
    assert meta["block_b"]["sp_primary"]
    assert meta["block_a"]
    assert meta["block_b"]
    assert meta["block_c"]
    assert isinstance(meta["standards_gen"], list) and len(meta["standards_gen"]) >= 1

    open_all_code, opened_all = _http_json(f"{base_url}/api/session/open?session_id={sid}&slot=ALL")
    assert open_all_code == 200
    assert len(opened_all["cards"]) == 4

    # 3) blind_search submit allows empty/partial rankings AND structured 3-field reviews (pos/neg/neu)
    sub_code, reveal = _http_json(
        f"{base_url}/api/session/submit",
        method="POST",
        body={
            "session_id": sid,
            "rankings": {},
            "flags": {"A": "gem"},
            "reviews": {
                "A": {"pos": "기출변형 원형으로 최고", "neg": "계산 약간 길다", "neu": "3홉 중화"},
                "B": {"pos": "", "neg": "선지 단순", "neu": ""},
            },
            "reported_slots": [],
        },
    )
    assert sub_code == 200
    assert reveal["mode"] == "blind_search"
    card_a = next(c for c in reveal["cards"] if c["slot"] == "A")
    assert card_a["rank"] is None
    assert card_a["review_pos"] == "기출변형 원형으로 최고"
    assert card_a["review_neg"] == "계산 약간 길다"
    assert card_a["review_neu"] == "3홉 중화"
    assert "[긍정]" in card_a["review_text"] and "[부정]" in card_a["review_text"] and "[중립]" in card_a["review_text"]

    # raw_reviews.jsonl preserves mode + 3 fields
    raw_reviews = core_store.read_jsonl(data_dir / "raw_reviews.jsonl")
    assert len(raw_reviews) == 2
    assert raw_reviews[0]["mode"] == "blind_search"
    assert raw_reviews[0]["review_pos"] == "기출변형 원형으로 최고"

    # 4) settings accepts default_mode = "blind_search"
    set_code, set_res = _http_json(f"{base_url}/api/settings", method="POST", body={"default_mode": "blind_search"})
    assert set_code == 200
    assert set_res["settings"]["default_mode"] == "blind_search"


def test_v3_deferred_session_resume_preserves_draft_and_submits_cleanly(live_server) -> None:
    base_url, app, data_dir = live_server

    # 1) Create a past4 session and defer (유보) it with partial flags/reviews
    code, sess = _http_json(f"{base_url}/api/session/next?mode=past4&dci=DCI_02")
    assert code == 200
    sid = sess["session_id"]

    skip_code, _ = _http_json(
        f"{base_url}/api/session/skip",
        method="POST",
        body={
            "session_id": sid,
            "reason": "user_defer",
            "flags": {"A": "gem"},
            "reviews": {"A": {"pos": "유보 전 메모", "neg": "", "neu": "다시 볼 것"}},
            "reported_slots": ["B"],
        },
    )
    assert skip_code == 200

    # History list uses "유보" label instead of "건너뜀"
    h_code, hist = _http_json(f"{base_url}/api/history")
    assert h_code == 200
    row = next(r for r in hist["sessions"] if r["session_id"] == sid)
    assert row["status"] == "skipped"
    assert row["rank_summary"] == "유보"

    # 2) Resume the deferred session via POST /api/session/resume
    res_code, resumed = _http_json(
        f"{base_url}/api/session/resume",
        method="POST",
        body={"session_id": sid},
    )
    assert res_code == 200
    assert resumed["session_id"] == sid
    assert resumed["mode"] == "past4"
    assert len(resumed["cards"]) == 4
    assert resumed["saved_draft"]["flags"]["A"] == "gem"
    assert resumed["saved_draft"]["reviews"]["A"]["pos"] == "유보 전 메모"
    assert resumed["saved_draft"]["reviews"]["A"]["neu"] == "다시 볼 것"
    assert resumed["saved_draft"]["reported_slots"] == ["B"]

    # While resumed & active, blind lock applies again
    rev_block_code, _ = _http_json(f"{base_url}/api/reveal/{sid}")
    assert rev_block_code == 403

    # 3) Can re-defer a resumed session cleanly without duplicating history entries
    re_skip_code, _ = _http_json(
        f"{base_url}/api/session/skip",
        method="POST",
        body={
            "session_id": sid,
            "reason": "user_defer_again",
            "flags": {"A": "gem", "D": "trash"},
            "reviews": {"A": {"pos": "유보 재저장", "neg": "", "neu": ""}},
            "reported_slots": [],
        },
    )
    assert re_skip_code == 200
    _, hist2 = _http_json(f"{base_url}/api/history")
    assert sum(1 for r in hist2["sessions"] if r["session_id"] == sid) == 1

    # 4) Resume again and submit for real
    res_code2, resumed2 = _http_json(
        f"{base_url}/api/session/resume",
        method="POST",
        body={"session_id": sid},
    )
    assert res_code2 == 200
    assert resumed2["saved_draft"]["reviews"]["A"]["pos"] == "유보 재저장"

    sub_code, reveal = _http_json(
        f"{base_url}/api/session/submit",
        method="POST",
        body={
            "session_id": sid,
            "rankings": {"A": 1, "B": 2, "C": 3, "D": 4},
            "flags": {"A": "gem"},
            "reviews": {"A": {"pos": "유보 후 최종 완료", "neg": "", "neu": ""}},
            "reported_slots": [],
        },
    )
    assert sub_code == 200
    assert reveal["status"] == "submitted"

    # History has exactly 1 entry for sid, now submitted
    _, hist3 = _http_json(f"{base_url}/api/history")
    matching = [r for r in hist3["sessions"] if r["session_id"] == sid]
    assert len(matching) == 1
    assert matching[0]["status"] == "submitted"

    # Submitting locks the session: resuming a submitted session MUST fail with 409
    bad_resume_code, _ = _http_json(
        f"{base_url}/api/session/resume",
        method="POST",
        body={"session_id": sid},
    )
    assert bad_resume_code == 409

    # Reloading StudioApp from append-only sessions.jsonl deduplicates session_order cleanly
    reloaded = server.StudioApp(store=app.store, data_dir=data_dir)
    assert reloaded.session_order.count(sid) == 1
    assert reloaded.sessions_by_id[sid]["status"] == "submitted"


def test_v4_standards_enriched_db_and_dci_secondary_formatting(live_server) -> None:
    import sqlite3

    _base_url, app, _data_dir = live_server

    # 1) unified_v4_287.db standards table must use slim standards_enriched schema & slim fair_vectors
    conn = sqlite3.connect(f"file:{core_store.IMMUTABLE_DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        std_cols = {r[1] for r in conn.execute("PRAGMA table_info(standards)").fetchall()}
        assert "domain" in std_cols
        assert "ring_concepts_json" in std_cols
        assert "generation_scope_json" in std_cols
        assert "audit_guards_json" in std_cols
        assert "raw_distill_json" not in std_cols
        assert "domain_name" not in std_cols
        assert "tier1_core_4to5_json" not in std_cols
        assert "explanation_shared_with_json" not in std_cols
        assert "achievement_levels_json" not in std_cols
        assert conn.execute("SELECT COUNT(*) FROM standards").fetchone()[0] == 31
        sample_ci = json.loads(conn.execute("SELECT core_indicators_json FROM standards LIMIT 1").fetchone()[0])
        assert "allowed_verbs" not in sample_ci

        for ia_raw, rc_raw, sv_raw, ag_raw in conn.execute(
            "SELECT inquiry_activities_json, ring_concepts_json, consensus_semi_verbs_json, audit_guards_json FROM standards"
        ).fetchall():
            for ia in json.loads(ia_raw):
                assert isinstance(ia, str) and ia.strip()
            rc_obj = json.loads(rc_raw)
            assert isinstance(rc_obj, dict)
            assert set(rc_obj.keys()) == {"core_concepts", "context_materials"}
            assert len(rc_obj["core_concepts"]) > 0
            for c in rc_obj["core_concepts"]:
                assert isinstance(c, dict) and {"term", "textbook_count"}.issubset(c.keys()) and c["textbook_count"] > 0
            for m in rc_obj["context_materials"]:
                assert isinstance(m, dict) and set(m.keys()) == {"term", "textbook_count"} and m["textbook_count"] > 0
            for sv in json.loads(sv_raw):
                assert isinstance(sv.get("textbook_count"), int) and sv["textbook_count"] > 0
                assert len(sv.get("example_visuals") or []) <= 3
                for ev in sv.get("example_visuals") or []:
                    assert not any(ev.startswith(p) for p in ("동아출판", "미래엔", "비상교육", "지학사", "천재교과서"))
            ag = json.loads(ag_raw)
            assert set(ag.keys()) == {"forbidden_items", "material_boundaries"}
            for mb in ag.get("material_boundaries") or []:
                assert " p." not in mb.get("material", "")
                assert isinstance(mb.get("textbook_trap"), bool)

        fv_cols = {r[1] for r in conn.execute("PRAGMA table_info(fair_vectors)").fetchall()}
        assert {"block_a_json", "block_b_json", "block_c_json"}.issubset(fv_cols)
        assert "vector_json" not in fv_cols
        assert "v3_chk" not in fv_cols

        dropped_q_keys = {"figure_refs", "extraction_notes", "question_image", "has_figure", "visual_grade"}
        for (q_raw,) in conn.execute("SELECT question_json FROM questions").fetchall():
            q_obj = json.loads(q_raw)
            assert (set(q_obj.keys()) & dropped_q_keys) == set()

        view_cnt = conn.execute(
            "SELECT COUNT(*) FROM v_items_full WHERE standard_domain IS NOT NULL AND standard_domain != ''"
        ).fetchone()[0]
        assert view_cnt == 287
    finally:
        conn.close()

    # 2) dci_secondary metadata entries include human-readable label (not raw unformatted objects)
    item = app.store.items["kice-2028-sample-19"]
    meta = app._build_item_meta(item)
    assert len(meta["block_a"]["dci_secondary"]) >= 1
    first_sec = meta["block_a"]["dci_secondary"][0]
    assert isinstance(first_sec, dict)
    assert first_sec["cluster"] == "DCI_21"
    assert "DCI_21" in first_sec["label"]
    assert isinstance(first_sec["weight"], float)


def test_standard_and_sp_filters_in_session_next(live_server) -> None:
    from urllib.parse import quote

    base_url, _app, _data_dir = live_server

    # 1) Filter by specific standard (31 standards available)
    std_id = "10통과1-03-06"
    code, data = _http_json(f"{base_url}/api/session/next?mode=blind_search&standard={quote(std_id)}")
    assert code == 200
    assert len(data["standard_options"]) == 31
    assert len(data["sp_options"]) == 11
    assert len(data["dci_options"]) == 22
    assert std_id in data["dci_label"] or "1-03-06" in data["dci_label"]

    oc, opened = _http_json(f"{base_url}/api/session/open?session_id={data['session_id']}&slot=ALL")
    assert oc == 200
    for c in opened["cards"]:
        ba = c["meta"]["block_a"]
        assert ba["primary_standard"] == std_id or std_id in ba["standard_ids"]

    # 2) Sparse standard (only 1 item in DB) falls back cleanly within same DCI
    sparse_std = "10통과2-03-04"
    code2, data2 = _http_json(f"{base_url}/api/session/next?mode=blind_search&standard={quote(sparse_std)}")
    assert code2 == 200
    oc2, opened2 = _http_json(f"{base_url}/api/session/open?session_id={data2['session_id']}&slot=ALL")
    assert oc2 == 200
    assert len({c["item_id"] for c in opened2["cards"]}) == 4
    assert any(
        c["meta"]["block_a"]["primary_standard"] == sparse_std or sparse_std in c["meta"]["block_a"]["standard_ids"]
        for c in opened2["cards"]
    )
    assert all(c["meta"]["block_a"]["dci_primary"] == "DCI_03" for c in opened2["cards"])

    # 3) Combined standard + SP filter works cleanly
    code3, data3 = _http_json(
        f"{base_url}/api/session/next?mode=blind_search&standard={quote('10통과1-02-05')}&sp=SP_01"
    )
    assert code3 == 200
    assert len(data3["cards"]) == 4

    # 4) Unknown standard returns 400
    bad_code, _ = _http_json(f"{base_url}/api/session/next?mode=blind_search&standard=INVALID_STD")
    assert bad_code == 400


def test_track2_role_split_meta_and_canonical_standards(live_server) -> None:
    _base_url, app, _data_dir = live_server

    # Known DB trap item: primary_standard='10통과1-01-01' (whereas stale standard_ids_json was '10통과1-01-03')
    item = app.store.items["mock-2025-06-g1-04"]
    meta = app._build_item_meta(item)
    assert meta["block_a"]["primary_standard"] == "10통과1-01-01"
    assert meta["block_a"]["standard_ids"][0] == "10통과1-01-01"
    assert "cross_panel_link" in meta["block_c"]
    assert "hidden_masking" in meta["block_c"]
    assert "dci_primary" not in meta
    assert "standards_enriched" not in meta
    assert "standards_gen" in meta
    assert "standards_audit" in meta

    assert len(meta["standards_gen"]) >= 1
    assert len(meta["standards_audit"]) >= 1
    assert "generation_scope" in meta["standards_gen"][0]
    assert "audit_guards" not in meta["standards_gen"][0]
    assert "audit_guards" in meta["standards_audit"][0]
    assert "quant_ceiling" in meta["standards_audit"][0]
    assert "explanation" in meta["standards_audit"][0]
    assert "ring_concepts" not in meta["standards_audit"][0]

    # Discipline labels loaded from vector_recipes.json without v3 JSON
    assert item.discipline.startswith("disc_")


def test_blind_search_defer_counts_toward_explore_deck_coverage(live_server) -> None:
    from urllib.parse import quote

    base_url, app, _data_dir = live_server
    std_id = "10통과2-01-02"
    expected_ids = {
        it.item_id
        for it in app.store.items.values()
        if it.primary_standard == std_id or std_id in it.standard_ids
    }
    assert len(expected_ids) == 14
    assert "kice-2028-sample-08" in expected_ids

    seen_ids: set[str] = set()
    expected_seen_counts = [4, 8, 12, 14]
    for step, exp_seen in enumerate(expected_seen_counts):
        code, data = _http_json(f"{base_url}/api/session/next?mode=blind_search&standard={quote(std_id)}")
        assert code == 200
        assert data["deck_progress"] == {
            "seen_in_round": exp_seen,
            "pool_total": 14,
            "round_num": 1,
        }
        assert data["wildcard_slot"] in ("A", "B", "C", "D")
        sid = data["session_id"]

        # Open ALL cards to inspect actual item_ids, then defer (유보)
        open_code, open_data = _http_json(f"{base_url}/api/session/open?session_id={sid}&slot=ALL")
        assert open_code == 200
        for card in open_data["cards"]:
            seen_ids.add(card["item_id"])

        skip_code, _ = _http_json(
            f"{base_url}/api/session/skip",
            method="POST",
            body={"session_id": sid, "reason": "user_defer"},
        )
        assert skip_code == 200

    assert seen_ids == expected_ids

    # 5th session starts round 2 cleanly (2 padding items from session 4 already have exp=2 + 4 new = 6/14)
    code5, data5 = _http_json(f"{base_url}/api/session/next?mode=blind_search&standard={quote(std_id)}")
    assert code5 == 200
    assert data5["deck_progress"] == {
        "seen_in_round": 6,
        "pool_total": 14,
        "round_num": 2,
    }


def test_find_past_items_search_and_image_endpoint(live_server) -> None:
    from urllib.parse import quote

    base_url, _app, _data_dir = live_server

    # 1) meta_only=1 returns filter options and empty items list
    code, meta_res = _http_json(f"{base_url}/api/items/search?meta_only=1")
    assert code == 200
    assert meta_res["total_count"] == 287
    assert meta_res["filtered_count"] == 0
    assert meta_res["items"] == []
    opts = meta_res["options"]
    assert len(opts["standard_options"]) >= 30
    assert len(opts["dci_options"]) >= 20
    assert len(opts["sp_options"]) >= 10
    assert [o["value"] for o in opts["source_tier_options"]] == ["G1", "G2", "KICE"]
    assert opts["source_tier_options"][0]["label"].startswith("고1")
    assert opts["source_tier_options"][1]["label"].startswith("고2")
    assert opts["source_tier_options"][2]["label"].startswith("평가원")
    kice_subs = [o for o in opts["sub_source_options"] if o["source_tier"] == "KICE"]
    assert [o["value"] for o in kice_subs] == ["exam_25", "draft_12"]
    assert len(opts["sub_source_options"]) == 12

    # 2) Search by item_id substring and comma-separated IDs
    code_q, res_q = _http_json(f"{base_url}/api/items/search?q=kice-2028-draft-01")
    assert code_q == 200
    assert res_q["filtered_count"] == 1
    it0 = res_q["items"][0]
    assert it0["item_id"] == "kice-2028-draft-01"
    assert it0["has_image"] is True
    assert it0["image_url"] == "/api/item-image/kice-2028-draft-01"
    assert it0["meta"]["block_a"]["dci_primary"]
    assert it0["meta"]["block_b"]["sp_primary"]
    assert it0["canonical"]["stem"]

    code_multi, res_multi = _http_json(
        f"{base_url}/api/items/search?q=kice-2028-draft-01,kice-2028-draft-02"
    )
    assert code_multi == 200
    assert [it["item_id"] for it in res_multi["items"]] == [
        "kice-2028-draft-01",
        "kice-2028-draft-02",
    ]

    # 3) Combined dropdown filters narrow results accurately
    std_id = "10통과2-01-02"
    code_f, res_f = _http_json(
        f"{base_url}/api/items/search?standard={quote(std_id)}&source_tier=KICE"
    )
    assert code_f == 200
    assert res_f["filtered_count"] >= 1
    for it in res_f["items"]:
        assert it["source_tier"] == "KICE"
        ba = it["meta"]["block_a"]
        assert std_id == ba["primary_standard"] or std_id in ba["standard_ids"]

    # 3b) Grouped sub_source=exam_25 returns all 25 KICE sample items, draft_12 returns 12
    code_ex, res_ex = _http_json(f"{base_url}/api/items/search?source_tier=KICE&sub_source=exam_25")
    assert code_ex == 200
    assert res_ex["filtered_count"] == 25
    code_dr, res_dr = _http_json(f"{base_url}/api/items/search?source_tier=KICE&sub_source=draft_12")
    assert code_dr == 200
    assert res_dr["filtered_count"] == 12

    # 4) Direct item image endpoint returns PNG bytes and 404 for unknown ID
    img_code, img_bytes, _ = _http_raw(f"{base_url}/api/item-image/kice-2028-draft-01")
    assert img_code == 200
    assert img_bytes.startswith(b"\x89PNG")

    miss_code, _ = _http_json(f"{base_url}/api/item-image/nonexistent-item-999")
    assert miss_code == 404







