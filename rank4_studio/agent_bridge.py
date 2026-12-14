"""Shared CLI & Python bridge for Web Gemini / Antigravity (zero LLM calls)."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import random
import sys
from typing import Any
import uuid

STUDIO_ROOT = Path(__file__).resolve().parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import core_store  # noqa: E402
import ranking  # noqa: E402
import sampler  # noqa: E402
import schema_gate  # noqa: E402


def _standards_for_dci(store: core_store.CoreStore, dci_id: str) -> list[dict[str, Any]]:
    std_ids: set[str] = set()
    for it in store.items.values():
        if it.dci_primary == dci_id:
            if it.primary_standard:
                std_ids.add(it.primary_standard)
            std_ids.update(it.standard_ids)
    return [store.standards_enriched[sid] for sid in sorted(std_ids) if sid in store.standards_enriched]


def _compute_target_profile(store: core_store.CoreStore, item_ids: tuple[str, ...]) -> dict[str, Any]:
    items = [store.items[iid] for iid in item_ids if iid in store.items]
    hops_list = [it.hops for it in items]
    pat_counts: dict[str, int] = {}
    b_tags: set[str] = set()
    for it in items:
        if it.pat_6way:
            pat_counts[it.pat_6way] = pat_counts.get(it.pat_6way, 0) + 1
        b_tags.update(it.b_tags)
    return {
        "hops_min": min(hops_list) if hops_list else 0,
        "hops_max": max(hops_list) if hops_list else 0,
        "hops_avg": round(sum(hops_list) / len(hops_list), 2) if hops_list else 0.0,
        "pat_6way_counts": pat_counts,
        "b_tags": sorted(b_tags),
    }


def _load_queued_past_ids(data_dir: Path) -> set[str]:
    q_path = data_dir / "ai_queue.json"
    if not q_path.exists():
        return set()
    try:
        raw = json.loads(q_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()
    entries = raw if isinstance(raw, list) else (raw.get("items") if isinstance(raw, dict) else [])
    out: set[str] = set()
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict):
                for pid in entry.get("past_item_ids") or []:
                    out.add(str(pid))
    return out


def _validate_blind_solve_result(blind_solve: Any) -> list[str]:
    """Validate that 1-shot LLM Blind-Solve actually ran and passed (forbidden/ambiguity/answer)."""
    if not isinstance(blind_solve, dict):
        return ["Missing or invalid 'blind_solve' object (1-shot Blind-Solve result is required)"]
    errs: list[str] = []
    if blind_solve.get("passed") is not True:
        errs.append("blind_solve.passed must be true")
    for flag_key in ("answer_match", "ambiguity_free", "forbidden_ok"):
        if flag_key in blind_solve and blind_solve[flag_key] is False:
            errs.append(f"blind_solve.{flag_key} is false")
    return errs


def prepare_batch(
    store: core_store.CoreStore,
    *,
    data_dir: Path = core_store.DEFAULT_DATA_DIR,
    count: int = 4,
    dci: str = "AUTO",
    seed: int | None = None,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Prepare pre-paired AI batch bundle (3 eval past items + 2 cross-unit donors + standardrefined + playbook)."""
    core_store.ensure_data_files(data_dir)
    settings = core_store.load_settings(data_dir)
    reeval_ratio = float(settings.get("reeval_ratio", 0.15))
    avoid_prev = int(settings.get("avoid_prev_sessions", 1))

    rng = random.Random(seed)
    sessions = core_store.read_jsonl(data_dir / "sessions.jsonl")
    item_stats = ranking.compute_item_stats(sessions)
    bt_scores = {iid: st["bt_score"] for iid, st in item_stats.items() if not st.get("is_ai")}
    exposure_counts = {iid: int(st["exposures"]) for iid, st in item_stats.items() if not st.get("is_ai")}
    # Net trash filter: exclude items flagged trash more times than gem
    trash_ids = {
        iid
        for iid, st in item_stats.items()
        if int(st.get("trash_count", 0)) > int(st.get("gem_count", 0))
    }

    submitted_sessions = [s for s in sessions if s.get("status") == "submitted"]
    recent_ids: set[str] = set(_load_queued_past_ids(data_dir))
    if avoid_prev > 0:
        for rec in submitted_sessions[-avoid_prev:]:
            for card in rec.get("cards", []):
                iid = card.get("item_id")
                if iid:
                    recent_ids.add(str(iid))

    playbook_text = (data_dir / "taste_playbook.md").read_text(encoding="utf-8")
    active_version = core_store.active_prompt_version(data_dir)
    dci_filter = None if dci.upper() == "AUTO" else dci

    slots: list[dict[str, Any]] = []
    batch_recent: set[str] = set(recent_ids)
    virtual_exposures: dict[str, int] = dict(exposure_counts)
    for idx in range(count):
        eval_set = sampler.sample_past_set(
            store,
            count=3,
            dci_filter=dci_filter,
            exposure_counts=virtual_exposures,
            bt_scores=bt_scores,
            recent_item_ids=batch_recent,
            reeval_ratio=reeval_ratio,
            rng=rng,
        )
        batch_recent.update(eval_set.item_ids)
        for iid in eval_set.item_ids:
            virtual_exposures[iid] = virtual_exposures.get(iid, 0) + 1

        donor_ids = sampler.select_cross_unit_donors(
            store,
            target_dci=eval_set.dci_id,
            eval_item_ids=eval_set.item_ids,
            count=2,
            bt_scores=bt_scores,
            trash_item_ids=trash_ids,
            rng=rng,
        )
        donors_payload = []
        for did in donor_ids:
            d_item = store.items[did]
            donors_payload.append(
                {
                    "item_id": d_item.item_id,
                    "dci_primary": d_item.dci_primary,
                    "source_tier": d_item.source_tier,
                    "sp_primary": d_item.sp_primary,
                    "hops": d_item.hops,
                    "pat_6way": d_item.pat_6way,
                    "canonical": d_item.canonical,
                    "answer_key": d_item.answer_key,
                }
            )
        slots.append(
            {
                "slot_index": idx + 1,
                "dci_id": eval_set.dci_id,
                "dci_label": eval_set.dci_label,
                "prompt_version": active_version,
                "eval_past_item_ids": list(eval_set.item_ids),
                "target_profile": _compute_target_profile(store, eval_set.item_ids),
                "donor_items": donors_payload,
                "standards_enriched": _standards_for_dci(store, eval_set.dci_id),
            }
        )

    bundle = {
        "created_at": core_store.now_iso(),
        "count": len(slots),
        "active_playbook_version": active_version,
        "taste_playbook_md": playbook_text,
        "author_guidelines": {
            "fig_style": "기출 [fig] 건조체 포맷 준수 (과장·해설적 수식어 금지, 관찰 가능한 수치·축·관계만 건조하게 서술)",
            "blind_solve_checklist": [
                "정답 유일성 및 Author 정답과 일치 여부 확인",
                "발문·보기·선지 모호성 0건 확인",
                "standards_enriched의 audit_guards(금지 개념·심화 한계) 위반 여부 확인",
                "초경량 3항목(hops, reasoning_type, stimulus_type) 예측 기록 (Author 의도와 불일치해도 절대 재생성/반환 금지)",
            ],
            "enqueue_entry_schema": {
                "dci_id": "DCI_XX",
                "past_item_ids": ["eval_id_1", "eval_id_2", "eval_id_3"],
                "prompt_version": active_version,
                "model_id": "model-name",
                "ai_item": {
                    "stem": "...",
                    "stimuli": [],
                    "figure_specs": [],
                    "bogi": [],
                    "choices": ["① ...", "② ...", "③ ...", "④ ...", "⑤ ..."],
                    "answer": "③",
                },
                "blind_solve": {
                    "passed": True,
                    "predicted_answer": "③",
                    "answer_match": True,
                    "ambiguity_free": True,
                    "forbidden_ok": True,
                    "notes": "",
                },
                "ai_diagnostics": {
                    "author_intent": {"hops": 2, "reasoning_type": "causal_mech", "stimulus_type": "table"},
                    "blind_solve_pred": {"hops": 2, "reasoning_type": "causal_mech", "stimulus_type": "table"},
                },
            },
        },
        "slots": slots,
    }
    target_out = output_path or (data_dir / "pending_batch.json")
    core_store.save_json_atomic(target_out, bundle)
    return bundle


def enqueue_batch(
    store: core_store.CoreStore,
    *,
    data_dir: Path = core_store.DEFAULT_DATA_DIR,
    input_path: Path,
) -> dict[str, Any]:
    """Validate AI items via deterministic schema_gate + Blind-Solve status and append to ai_queue.json."""
    core_store.ensure_data_files(data_dir)
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    entries = raw["items"] if isinstance(raw, dict) and isinstance(raw.get("items"), list) else raw
    if not isinstance(entries, list):
        raise ValueError("Input batch JSON must be a list of paired AI entries")

    queue_path = data_dir / "ai_queue.json"
    queue: list[dict[str, Any]] = []
    if queue_path.exists():
        existing = json.loads(queue_path.read_text(encoding="utf-8"))
        if isinstance(existing, list):
            queue = existing

    enqueued = 0
    rejected: list[dict[str, Any]] = []

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            rejected.append({"index": idx, "errors": ["Entry must be a JSON object"]})
            continue

        dci_id = str(entry.get("dci_id") or "").strip()
        past_ids = list(entry.get("past_item_ids") or [])
        ai_raw = entry.get("ai_item")

        if dci_id not in store.dci_meta:
            rejected.append({"index": idx, "errors": [f"Unknown dci_id: {dci_id}"]})
            continue
        if len(past_ids) != 3 or len(set(past_ids)) != 3 or any(pid not in store.items for pid in past_ids):
            rejected.append({"index": idx, "errors": ["past_item_ids must be 3 unique valid past item IDs"]})
            continue

        ai_diag = entry.get("ai_diagnostics")
        blind_solve = entry.get("blind_solve")
        if blind_solve is None and isinstance(ai_diag, dict):
            blind_solve = ai_diag.get("blind_solve")
        bs_errs = _validate_blind_solve_result(blind_solve)
        if bs_errs:
            rejected.append({"index": idx, "errors": bs_errs})
            continue

        ok, errs, normalized = schema_gate.validate_ai_item(ai_raw)
        if not ok:
            rejected.append({"index": idx, "errors": errs})
            continue

        queue_id = f"aiq_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        if not normalized["item_id"]:
            normalized["item_id"] = queue_id

        raw_pv = str(entry.get("prompt_version") or "").strip()
        prompt_version = (
            core_store.active_prompt_version(data_dir)
            if (not raw_pv or raw_pv.upper() == "AUTO")
            else raw_pv
        )

        # NOTE: Per SPEC, Author vs Blind-Solve 3-item diagnostic mismatch is NEVER rejected.
        queue.append(
            {
                "queue_id": queue_id,
                "dci_id": dci_id,
                "past_item_ids": past_ids,
                "prompt_version": prompt_version,
                "model_id": str(entry.get("model_id") or "unknown"),
                "ai_item": normalized,
                "ai_diagnostics": ai_diag,
                "blind_solve": blind_solve,
                "enqueued_at": core_store.now_iso(),
            }
        )
        enqueued += 1

    core_store.save_json_atomic(queue_path, queue)
    return {"enqueued": enqueued, "rejected": rejected, "queue_size": len(queue)}


def dump_reviews(
    *,
    data_dir: Path = core_store.DEFAULT_DATA_DIR,
    since_last_version: bool = True,
) -> dict[str, Any]:
    """Dump unapplied raw_reviews, post_reveal_notes, and current taste_playbook.md (read-only)."""
    core_store.ensure_data_files(data_dir)
    meta = core_store.load_playbook_meta(data_dir)

    all_reviews = core_store.read_jsonl(data_dir / "raw_reviews.jsonl")
    all_notes = core_store.read_jsonl(data_dir / "post_reveal_notes.jsonl")
    playbook_text = (data_dir / "taste_playbook.md").read_text(encoding="utf-8")

    if since_last_version:
        rev_offset = int(meta.get("last_applied_review_count", 0))
        note_offset = int(meta.get("last_applied_post_note_count", 0))
        new_reviews = all_reviews[rev_offset:]
        new_notes = all_notes[note_offset:]
    else:
        new_reviews = all_reviews
        new_notes = all_notes

    return {
        "current_version": int(meta.get("version", 0)),
        "total_reviews": len(all_reviews),
        "end_review_count": len(all_reviews),
        "end_post_note_count": len(all_notes),
        "new_reviews": new_reviews,
        "new_post_notes": new_notes,
        "current_playbook_md": playbook_text,
    }


def apply_playbook(
    *,
    data_dir: Path = core_store.DEFAULT_DATA_DIR,
    file_path: Path,
    note: str = "",
    up_to_review_count: int | None = None,
    up_to_post_note_count: int | None = None,
) -> dict[str, Any]:
    """Update taste_playbook.md, archive playbook_history/v{N}.md, and advance review cursor safely."""
    core_store.ensure_data_files(data_dir)
    new_text = file_path.read_text(encoding="utf-8")

    meta = core_store.load_playbook_meta(data_dir)
    new_version = int(meta.get("version", 0)) + 1
    now = core_store.now_iso()

    pb_path = data_dir / "taste_playbook.md"
    core_store.save_text_atomic(pb_path, new_text)

    snap_path = data_dir / "playbook_history" / f"v{new_version}.md"
    core_store.save_text_atomic(snap_path, new_text)

    total_reviews = len(core_store.read_jsonl(data_dir / "raw_reviews.jsonl"))
    total_notes = len(core_store.read_jsonl(data_dir / "post_reveal_notes.jsonl"))
    prev_rev = int(meta.get("last_applied_review_count", 0))
    prev_note = int(meta.get("last_applied_post_note_count", 0))

    applied_rev = (
        max(prev_rev, min(int(up_to_review_count), total_reviews))
        if up_to_review_count is not None
        else total_reviews
    )
    applied_note = (
        max(prev_note, min(int(up_to_post_note_count), total_notes))
        if up_to_post_note_count is not None
        else total_notes
    )

    history = list(meta.get("history") or [])
    history.append({"version": new_version, "note": note, "applied_at": now, "review_count": applied_rev})

    new_meta = {
        "version": new_version,
        "last_applied_review_count": applied_rev,
        "last_applied_post_note_count": applied_note,
        "updated_at": now,
        "history": history,
    }
    core_store.save_json_atomic(data_dir / "playbook_meta.json", new_meta)
    return {
        "new_version": new_version,
        "snapshot_path": str(snap_path),
        "reset_review_count": applied_rev,
        "remaining_unapplied_reviews": max(0, total_reviews - applied_rev),
    }


def dump_flagged(*, data_dir: Path = core_store.DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Dump accumulated text/figure-insufficiency reports grouped by item_id."""
    return core_store.aggregate_flagged_items(data_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description="Rank4 Studio Agent Bridge CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prepare-batch")
    p_prep.add_argument("--count", type=int, default=4)
    p_prep.add_argument("--dci", default="AUTO")
    p_prep.add_argument("--seed", type=int, default=None)
    p_prep.add_argument("--output", default=None)

    p_enq = sub.add_parser("enqueue")
    p_enq.add_argument("--input", required=True)

    p_dump = sub.add_parser("dump-reviews")
    p_dump.add_argument("--since-last-version", action="store_true", default=True)
    p_dump.add_argument("--all", dest="since_last_version", action="store_false")

    p_apply = sub.add_parser("apply-playbook")
    p_apply.add_argument("--file", required=True)
    p_apply.add_argument("--note", default="")
    p_apply.add_argument("--up-to-review-count", type=int, default=None)
    p_apply.add_argument("--up-to-post-note-count", type=int, default=None)

    sub.add_parser("dump-flagged")

    args = parser.parse_args()
    if args.cmd == "prepare-batch":
        store = core_store.CoreStore.load()
        out = Path(args.output) if args.output else None
        res = prepare_batch(store, count=args.count, dci=args.dci, seed=args.seed, output_path=out)
        print(json.dumps({"count": res["count"], "dcis": [s["dci_id"] for s in res["slots"]]}, ensure_ascii=False))
    elif args.cmd == "enqueue":
        store = core_store.CoreStore.load()
        res = enqueue_batch(store, input_path=Path(args.input))
        print(json.dumps(res, ensure_ascii=False))
    elif args.cmd == "dump-reviews":
        res = dump_reviews(since_last_version=args.since_last_version)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.cmd == "apply-playbook":
        res = apply_playbook(
            file_path=Path(args.file),
            note=args.note,
            up_to_review_count=args.up_to_review_count,
            up_to_post_note_count=args.up_to_post_note_count,
        )
        print(json.dumps(res, ensure_ascii=False))
    elif args.cmd == "dump-flagged":
        res = dump_flagged()
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
