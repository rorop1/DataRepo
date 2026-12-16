"""Tests for agent_bridge.py: prepare-batch, enqueue, dump-reviews, apply-playbook, and mixed31."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

STUDIO_ROOT = Path(r"C:\Workspace\rank4_studio")
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import agent_bridge
import core_store
import server


def test_prepare_batch_enqueue_and_mixed31_flow(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    store = core_store.CoreStore.load()

    # 1) prepare-batch
    bundle = agent_bridge.prepare_batch(store, data_dir=data_dir, count=2, dci="DCI_02", seed=7)
    assert len(bundle["slots"]) == 2
    assert "author_guidelines" in bundle
    assert bundle["active_playbook_version"] == "v0"
    for slot in bundle["slots"]:
        assert slot["dci_id"] == "DCI_02"
        assert len(slot["eval_past_item_ids"]) == 3
        assert "target_profile" in slot
        assert len(slot["donor_items"]) == 2
        donor_ids = {d["item_id"] for d in slot["donor_items"]}
        assert donor_ids.isdisjoint(set(slot["eval_past_item_ids"]))
        assert all(store.items[d].dci_primary != "DCI_02" for d in donor_ids)
        assert len(slot["standards_enriched"]) >= 1
    # Slots in the same batch should avoid repeating eval items when DCI has plenty of items
    assert set(bundle["slots"][0]["eval_past_item_ids"]).isdisjoint(set(bundle["slots"][1]["eval_past_item_ids"]))

    # 2) enqueue with intentional Author vs Blind-Solve 3-item mismatch (MUST NOT reject!)
    # Also omit prompt_version to verify auto-tagging from playbook_meta.json
    first = bundle["slots"][0]
    draft_batch = [
        {
            "dci_id": first["dci_id"],
            "past_item_ids": first["eval_past_item_ids"],
            "model_id": "gemini-test",
            "ai_item": {
                "item_id": "ai_demo_01",
                "stem": "표는 물리량 A와 B의 측정값을 나타낸 것이다. 옳은 설명을 고른 것은?",
                "stimuli": [{"kind": "table", "rows": [{"A": 1, "B": 2}, {"A": 2, "B": 4}]}],
                "bogi": ["ㄱ. A와 B는 비례한다.", "ㄴ. A=3일 때 B=6이다."],
                "choices": ["① ㄱ", "② ㄴ", "③ ㄱ, ㄴ", "④ ㄱ, ㄷ", "⑤ ㄴ, ㄷ"],
                "answer": "③",
            },
            "blind_solve": {
                "passed": True,
                "predicted_answer": "③",
                "answer_match": True,
                "ambiguity_free": True,
                "forbidden_ok": True,
            },
            "ai_diagnostics": {
                "author_intent": {"hops": 2, "reasoning_type": "causal_mech", "stimulus_type": "table"},
                "blind_solve_pred": {"hops": 1, "reasoning_type": "direct_concept", "stimulus_type": "table"},
            },
        }
    ]
    draft_path = tmp_path / "draft_batch.json"
    draft_path.write_text(json.dumps(draft_batch, ensure_ascii=False, indent=2), encoding="utf-8")

    enq_res = agent_bridge.enqueue_batch(store, data_dir=data_dir, input_path=draft_path)
    assert enq_res["enqueued"] == 1
    assert enq_res["queue_size"] == 1
    q_saved = json.loads((data_dir / "ai_queue.json").read_text(encoding="utf-8"))
    assert q_saved[0]["prompt_version"] == "v0"
    assert q_saved[0]["blind_solve"]["forbidden_ok"] is True

    # 3) Server mixed31 loads in 0s, leaks 0 AI flags before submit, reveals diagnostics after submit
    app = server.StudioApp(store=store, data_dir=data_dir)
    sess = app.create_next_session(mode="mixed31")
    assert sess["mode"] == "mixed31"
    assert len(sess["cards"]) == 4
    raw_cards_str = json.dumps(sess["cards"], ensure_ascii=False)
    assert "ai_demo_01" not in raw_cards_str
    assert "blind_solve_pred" not in raw_cards_str
    assert "is_ai" not in raw_cards_str

    reveal = app.submit_session(
        {
            "session_id": sess["session_id"],
            "rankings": {"A": 1, "B": 2, "C": 3, "D": 4},
            "flags": {},
            "reviews": {"A": "좋은 문항"},
            "reported_slots": [],
        }
    )
    ai_cards = [c for c in reveal["cards"] if c["is_ai"]]
    assert len(ai_cards) == 1
    assert ai_cards[0]["has_image"] is False
    assert ai_cards[0]["ai_diagnostics"]["author_intent"]["hops"] == 2
    assert ai_cards[0]["ai_diagnostics"]["blind_solve_pred"]["hops"] == 1


def test_dump_reviews_and_apply_playbook_versioning(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    core_store.ensure_data_files(data_dir)
    core_store.append_jsonl(
        data_dir / "raw_reviews.jsonl",
        {
            "session_id": "s1",
            "slot": "A",
            "item_id": "kice-2028-sample-01",
            "is_ai": False,
            "rank": 1.0,
            "flag": "gem",
            "review_text": "자료 해석 2단계가 깔끔함",
            "created_at": "2026-12-13T19:00:00+09:00",
        },
    )
    core_store.append_jsonl(
        data_dir / "post_reveal_notes.jsonl",
        {
            "session_id": "s1",
            "note": "KICE 스타일 유지",
            "created_at": "2026-12-13T19:01:00+09:00",
        },
    )

    raw_before = (data_dir / "raw_reviews.jsonl").read_text(encoding="utf-8")
    dump = agent_bridge.dump_reviews(data_dir=data_dir, since_last_version=True)
    assert len(dump["new_reviews"]) == 1
    assert len(dump["new_post_notes"]) == 1
    assert dump["current_version"] == 0
    # raw_reviews.jsonl MUST NOT be modified
    assert (data_dir / "raw_reviews.jsonl").read_text(encoding="utf-8") == raw_before

    proposed = tmp_path / "proposed_playbook.md"
    proposed.write_text("# Taste Playbook v1\n- 자료 해석 2단계 이상 유지\n", encoding="utf-8")
    applied = agent_bridge.apply_playbook(data_dir=data_dir, file_path=proposed, note="초기 v1 반영")
    assert applied["new_version"] == 1
    assert (data_dir / "playbook_history" / "v1.md").exists()
    assert "자료 해석 2단계" in (data_dir / "taste_playbook.md").read_text(encoding="utf-8")

    # After applying, unapplied reviews count resets to 0
    dump2 = agent_bridge.dump_reviews(data_dir=data_dir, since_last_version=True)
    assert dump2["current_version"] == 1
    assert len(dump2["new_reviews"]) == 0

    # dump_flagged aggregates reported items
    core_store.append_jsonl(
        data_dir / "flagged_items.jsonl",
        {"session_id": "s1", "slot": "B", "item_id": "kice-2028-sample-01", "is_ai": False, "created_at": "2026-12-13T19:02:00+09:00"},
    )
    flagged = agent_bridge.dump_flagged(data_dir=data_dir)
    assert flagged["total_reports"] == 1
    assert flagged["unique_items"] == 1
    assert flagged["items"][0]["item_id"] == "kice-2028-sample-01"


def test_enqueue_rejects_failed_blind_solve_and_apply_playbook_preserves_mid_flight_reviews(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    store = core_store.CoreStore.load()
    bundle = agent_bridge.prepare_batch(store, data_dir=data_dir, count=1, dci="DCI_02", seed=17)
    slot0 = bundle["slots"][0]

    # Failed blind_solve MUST be rejected
    bad_batch = [
        {
            "dci_id": slot0["dci_id"],
            "past_item_ids": slot0["eval_past_item_ids"],
            "model_id": "gemini-test",
            "ai_item": {
                "stem": "테스트 발문",
                "choices": ["① 1", "② 2", "③ 3", "④ 4", "⑤ 5"],
                "answer": "①",
                "leaked_author_note": "MUST_NOT_APPEAR_IN_CANONICAL",
            },
            "blind_solve": {"passed": False, "forbidden_ok": False},
        }
    ]
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(json.dumps(bad_batch, ensure_ascii=False), encoding="utf-8")
    res = agent_bridge.enqueue_batch(store, data_dir=data_dir, input_path=bad_path)
    assert res["enqueued"] == 0
    assert len(res["rejected"]) == 1

    # Passing blind_solve succeeds AND strips unknown keys (no extra_fields leak!)
    bad_batch[0]["blind_solve"] = {"passed": True, "answer_match": True, "ambiguity_free": True, "forbidden_ok": True}
    bad_path.write_text(json.dumps(bad_batch, ensure_ascii=False), encoding="utf-8")
    res2 = agent_bridge.enqueue_batch(store, data_dir=data_dir, input_path=bad_path)
    assert res2["enqueued"] == 1
    q = json.loads((data_dir / "ai_queue.json").read_text(encoding="utf-8"))
    assert "extra_fields" not in q[0]["ai_item"]["canonical"]
    assert "MUST_NOT_APPEAR_IN_CANONICAL" not in json.dumps(q[0]["ai_item"]["canonical"], ensure_ascii=False)

    # Mid-flight review written between dump_reviews and apply_playbook MUST NOT be lost
    core_store.append_jsonl(data_dir / "raw_reviews.jsonl", {"session_id": "s1", "review_text": "첫 번째 리뷰"})
    dump = agent_bridge.dump_reviews(data_dir=data_dir, since_last_version=True)
    assert dump["end_review_count"] == 1

    # User writes a second review while chatting before approving playbook
    core_store.append_jsonl(data_dir / "raw_reviews.jsonl", {"session_id": "s2", "review_text": "중간에 추가된 리뷰"})
    pb_file = tmp_path / "pb.md"
    pb_file.write_text("# v1\n", encoding="utf-8")
    applied = agent_bridge.apply_playbook(
        data_dir=data_dir,
        file_path=pb_file,
        note="v1",
        up_to_review_count=dump["end_review_count"],
        up_to_post_note_count=dump["end_post_note_count"],
    )
    assert applied["remaining_unapplied_reviews"] == 1
    dump_after = agent_bridge.dump_reviews(data_dir=data_dir, since_last_version=True)
    assert [r["review_text"] for r in dump_after["new_reviews"]] == ["중간에 추가된 리뷰"]
