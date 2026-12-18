from __future__ import annotations

import json
from pathlib import Path
import sys
import threading
import urllib.request

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vector_toolkit.viewer_server import ViewerApp, create_server


@pytest.fixture(scope="module")
def viewer_live(tmp_path_factory: pytest.TempPathFactory):
    tmp_dir = tmp_path_factory.mktemp("viewer_test")
    bm_path = tmp_dir / "bookmarks.json"
    app = ViewerApp(bookmarks_path=bm_path)
    srv = create_server(host="127.0.0.1", port=0, app=app)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", app, bm_path
    finally:
        srv.shutdown()
        srv.server_close()


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5.0) as resp:
        assert resp.status == 200
        return json.loads(resp.read().decode("utf-8"))


def _post_json(url: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        assert resp.status == 200
        return json.loads(resp.read().decode("utf-8"))


def test_index_html_and_health(viewer_live) -> None:
    base_url, _, _ = viewer_live
    with urllib.request.urlopen(f"{base_url}/", timeout=5.0) as resp:
        assert resp.status == 200
        html = resp.read().decode("utf-8")
    assert "Vector<span>Toolkit</span>" in html
    assert "dci_primary" not in html
    assert "sp_primary" not in html

    health = _get_json(f"{base_url}/api/health")
    assert health["ok"] is True
    assert health["total_items"] == 287
    assert health["bookmark_count"] == 0


def test_meta_and_item_filters_no_sp_dci(viewer_live) -> None:
    base_url, _, _ = viewer_live
    meta = _get_json(f"{base_url}/api/meta")
    assert meta["total_items"] == 287
    assert len(meta["standards"]) == 31
    assert "dci_options" not in meta
    assert "sp_options" not in meta

    all_res = _get_json(f"{base_url}/api/items")
    assert all_res["total"] == 287
    sample = all_res["items"][0]
    assert "dci_primary" not in sample["meta"]
    assert "sp_primary" not in sample["meta"]
    assert sample["canonical"]["stem"]

    kice_res = _get_json(f"{base_url}/api/items?source=KICE")
    assert kice_res["total"] > 0
    assert all(it["source_tier"] == "KICE" for it in kice_res["items"])

    hops3_res = _get_json(f"{base_url}/api/items?hops=3")
    assert hops3_res["total"] > 0
    assert all(it["meta"]["hops"] == 3 for it in hops3_res["items"])

    std_id = meta["standards"][0]["id"]
    std_res = _get_json(f"{base_url}/api/items?standard={urllib.request.quote(std_id)}")
    assert std_res["total"] > 0
    assert all(std_id in it["meta"]["all_standards"] for it in std_res["items"])


def test_bookmarks_toggle_persist_and_filter(viewer_live) -> None:
    base_url, _, bm_path = viewer_live
    all_res = _get_json(f"{base_url}/api/items")
    target_id = all_res["items"][0]["item_id"]

    t1 = _post_json(f"{base_url}/api/bookmarks/toggle", {"item_id": target_id})
    assert t1["bookmarked"] is True
    assert target_id in t1["bookmarks"]
    assert bm_path.exists()
    persisted = json.loads(bm_path.read_text(encoding="utf-8"))
    assert target_id in persisted["bookmarks"]

    bm_only = _get_json(f"{base_url}/api/items?bookmarked_only=1")
    assert bm_only["total"] == 1
    assert bm_only["items"][0]["item_id"] == target_id
    assert bm_only["items"][0]["bookmarked"] is True

    t2 = _post_json(f"{base_url}/api/bookmarks/toggle", {"item_id": target_id})
    assert t2["bookmarked"] is False
    assert target_id not in t2["bookmarks"]

    _post_json(f"{base_url}/api/bookmarks/toggle", {"item_id": target_id})
    cleared = _post_json(f"{base_url}/api/bookmarks/clear")
    assert cleared["bookmarks"] == []


def test_standards_and_image_serving(viewer_live) -> None:
    base_url, _, _ = viewer_live
    meta = _get_json(f"{base_url}/api/meta")
    std_id = meta["standards"][0]["id"]
    std_payload = _get_json(f"{base_url}/api/standards?ids={urllib.request.quote(std_id)}")
    assert std_id in std_payload["standards"]
    entry = std_payload["standards"][std_id]
    assert "generate" in entry and "audit" in entry

    all_res = _get_json(f"{base_url}/api/items")
    with_img = next((it for it in all_res["items"] if it["has_image"]), None)
    assert with_img is not None
    with urllib.request.urlopen(f"{base_url}{with_img['image_url']}", timeout=5.0) as resp:
        assert resp.status == 200
        body = resp.read()
        assert body[:8] == b"\x89PNG\r\n\x1a\n"


def test_deck_next_balanced_3plus1(viewer_live) -> None:
    base_url, _, _ = viewer_live
    res = _post_json(
        f"{base_url}/api/deck/next",
        {"filters": {}, "preset": "balanced", "seen_ids": [], "recent_ids": [], "count": 4},
    )
    assert res["preset"] == "balanced"
    assert res["pool_total"] == 287
    assert res["round_reset"] is False
    items = res["items"]
    assert len(items) == 4
    assert len({it["item_id"] for it in items}) == 4
    assert [it["deck_role"] for it in items] == ["anchor", "similar", "similar", "wildcard"]
    sim1 = items[1]["deck_sim"]["all"]
    sim2 = items[2]["deck_sim"]["all"]
    wild = items[3]["deck_sim"]["all"]
    assert sim1 >= sim2 >= wild

    # When all items in a filtered pool are marked seen, round_reset triggers cleanly
    kice = _get_json(f"{base_url}/api/items?source=KICE")
    all_kice_ids = [it["item_id"] for it in kice["items"]]
    res2 = _post_json(
        f"{base_url}/api/deck/next",
        {"filters": {"source": "KICE"}, "preset": "balanced", "seen_ids": all_kice_ids, "recent_ids": [], "count": 4},
    )
    assert res2["round_reset"] is True
    assert len(res2["items"]) == 4
    assert all(it["source_tier"] == "KICE" for it in res2["items"])

    # Wildcard must strictly satisfy active standard filter
    meta = _get_json(f"{base_url}/api/meta")
    std_with_4 = next(s["id"] for s in meta["standards"] if s["count"] >= 4)
    res_std = _post_json(
        f"{base_url}/api/deck/next",
        {"filters": {"standard": std_with_4}, "preset": "balanced", "count": 4},
    )
    assert len(res_std["items"]) == 4
    assert res_std["items"][3]["deck_role"] == "wildcard"
    assert all(std_with_4 in it["meta"]["all_standards"] for it in res_std["items"])
    assert res_std["seen_count"] == 4
    assert res_std["round"] == 1

    # Resume returns exact same batch without advancing seen_count
    res_resume = _post_json(
        f"{base_url}/api/deck/next",
        {"filters": {"standard": std_with_4}, "preset": "balanced", "count": 4, "resume": True},
    )
    assert [it["item_id"] for it in res_resume["items"]] == [it["item_id"] for it in res_std["items"]]
    assert res_resume["seen_count"] == 4

    # Persists across ViewerApp reload
    _, _, state_path = viewer_live
    reloaded = ViewerApp(state_path=state_path)
    res_reloaded = reloaded.draw_deck_batch(filters={"standard": std_with_4}, preset="balanced", count=4, resume=True)
    assert [it["item_id"] for it in res_reloaded["items"]] == [it["item_id"] for it in res_std["items"]]
    assert res_reloaded["seen_count"] == 4

    # Deck reset clears progress for that filter
    reset_res = _post_json(f"{base_url}/api/deck/reset", {"filters": {"standard": std_with_4}})
    assert reset_res["ok"] is True
    assert reset_res["seen_count"] == 0


def test_history_list_navigation_and_clear(viewer_live) -> None:
    base_url, _, state_path = viewer_live
    _post_json(f"{base_url}/api/history/clear")

    b0 = _post_json(f"{base_url}/api/deck/next", {"filters": {}, "preset": "balanced", "count": 4})
    b1 = _post_json(f"{base_url}/api/deck/next", {"filters": {"source": "KICE"}, "preset": "balanced", "count": 4})
    b2 = _post_json(f"{base_url}/api/deck/next", {"filters": {}, "preset": "balanced", "count": 4})
    assert b0["history_index"] == 0
    assert b1["history_index"] == 1
    assert b2["history_index"] == 2
    assert b2["history_total"] == 3

    hist = _get_json(f"{base_url}/api/history")
    assert hist["total"] == 3
    assert hist["entries"][1]["filter_summary"] == "KICE"

    # Jump to old record #1, then step back (#0) and forward (#2 = latest)
    e1 = _get_json(f"{base_url}/api/history/entry?index=1")
    assert e1["is_latest"] is False
    assert [it["item_id"] for it in e1["items"]] == [it["item_id"] for it in b1["items"]]

    e0 = _get_json(f"{base_url}/api/history/entry?index=0")
    assert e0["is_latest"] is False
    assert [it["item_id"] for it in e0["items"]] == [it["item_id"] for it in b0["items"]]

    e2 = _get_json(f"{base_url}/api/history/entry?index=2")
    assert e2["is_latest"] is True
    assert [it["item_id"] for it in e2["items"]] == [it["item_id"] for it in b2["items"]]

    # History persists across ViewerApp reload
    reloaded = ViewerApp(state_path=state_path)
    assert reloaded.list_history()["total"] == 3

    cleared = _post_json(f"{base_url}/api/history/clear")
    assert cleared["total"] == 0




