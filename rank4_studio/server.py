"""Lightweight local HTTP server for Rank4 Studio (zero LLM calls, strict blind gate)."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import random
import re
import sys
import threading
from typing import Any, Iterable
from urllib.parse import parse_qs, unquote, urlparse
import uuid

STUDIO_ROOT = Path(__file__).resolve().parent
DATA_ROOT = STUDIO_ROOT.parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))
if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

import core_store  # noqa: E402
import ranking  # noqa: E402
import sampler  # noqa: E402
from vector_toolkit.v4_search import project_standard  # noqa: E402

SLOTS: tuple[str, ...] = ("A", "B", "C", "D")


def _parse_and_average_ranks(
    raw_rankings: Any, *, require_all: bool
) -> dict[str, float | None]:
    if not require_all and (raw_rankings is None or raw_rankings == {}):
        return {slot: None for slot in SLOTS}
    if not isinstance(raw_rankings, dict):
        msg = "rankings must specify all four slots A, B, C, D" if require_all else "rankings must be an object"
        raise ValueError(msg)
    if require_all and set(raw_rankings.keys()) != set(SLOTS):
        raise ValueError("rankings must specify all four slots A, B, C, D")

    parsed: list[tuple[str, float]] = []
    for slot in SLOTS:
        raw_val = raw_rankings.get(slot)
        if not require_all and (raw_val is None or raw_val == ""):
            continue
        if isinstance(raw_val, bool) or raw_val is None:
            raise ValueError(f"rank for slot {slot} must be a number between 1 and 4")
        try:
            val = float(raw_val)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"rank for slot {slot} must be a number between 1 and 4") from exc
        if not math.isfinite(val) or not (1.0 <= val <= 4.0):
            raise ValueError(f"rank for slot {slot} must be finite and between 1 and 4")
        parsed.append((slot, val))

    out: dict[str, float | None] = {slot: None for slot in SLOTS}
    parsed.sort(key=lambda pair: pair[1])
    idx = 0
    while idx < len(parsed):
        end = idx + 1
        while end < len(parsed) and abs(parsed[end][1] - parsed[idx][1]) < 1e-9:
            end += 1
        avg_rank = sum(range(idx + 1, end + 1)) / (end - idx)
        for k in range(idx, end):
            out[parsed[k][0]] = float(avg_rank)
        idx = end
    return out


def normalize_ranks_with_ties(raw_rankings: Any) -> dict[str, float]:
    """Convert raw slot ranks (e.g. {'A':1,'B':2,'C':2,'D':4}) into average ranks (1.0, 2.5, 2.5, 4.0)."""
    res = _parse_and_average_ranks(raw_rankings, require_all=True)
    return {slot: float(res[slot]) for slot in SLOTS}  # type: ignore[arg-type]


def normalize_optional_ranks_with_ties(raw_rankings: Any) -> dict[str, float | None]:
    """Allow empty or partial rankings (used by blind_search mode) while normalizing any ranked subset."""
    return _parse_and_average_ranks(raw_rankings, require_all=False)


def normalize_review_entry(raw_val: Any) -> tuple[str, str, str, str]:
    """Parse either legacy string or {pos, neg, neu} dict into (combined_text, pos, neg, neu)."""
    if isinstance(raw_val, dict):
        pos = str(raw_val.get("pos") or "").strip()
        neg = str(raw_val.get("neg") or "").strip()
        neu = str(raw_val.get("neu") or "").strip()
        parts: list[str] = []
        if pos:
            parts.append(f"[긍정] {pos}")
        if neg:
            parts.append(f"[부정] {neg}")
        if neu:
            parts.append(f"[중립] {neu}")
        return " / ".join(parts), pos, neg, neu
    text = str(raw_val or "").strip()
    return text, "", "", ""


def _version_sort_key(path: Path) -> tuple[int, str]:
    m = re.match(r"^v(\d+)$", path.stem, re.IGNORECASE)
    return (int(m.group(1)) if m else -1, path.name)


class StudioApp:
    """Single-user stateful local application backing the Rank4 Studio HTTP API."""

    def __init__(
        self,
        *,
        store: core_store.CoreStore | None = None,
        data_dir: Path = core_store.DEFAULT_DATA_DIR,
        web_dir: Path | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        core_store.ensure_data_files(self.data_dir)
        settings = core_store.load_settings(self.data_dir)
        self.store = store or core_store.CoreStore.load(
            processed_image_dirs=settings.get("processed_image_dirs")
        )
        self.web_dir = web_dir or (STUDIO_ROOT / "web")
        self.rng = rng or random.Random()
        self._lock = threading.Lock()

        # Single-user local studio: hold at most ONE unsubmitted active session at a time.
        self.active_session: dict[str, Any] | None = None
        self.sessions_by_id: dict[str, dict[str, Any]] = {}
        self.session_order: list[str] = []
        self._load_existing_sessions()

    def _load_existing_sessions(self) -> None:
        records = core_store.read_jsonl(self.data_dir / "sessions.jsonl")
        for rec in records:
            sid = rec.get("session_id")
            if sid:
                self.sessions_by_id[sid] = rec
                if sid in self.session_order:
                    self.session_order.remove(sid)
                self.session_order.append(sid)

    def _load_ai_queue(self) -> list[dict[str, Any]]:
        q_path = self.data_dir / "ai_queue.json"
        if not q_path.exists():
            return []
        raw = json.loads(q_path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict) and isinstance(raw.get("items"), list):
            return raw["items"]
        return []

    def _save_ai_queue(self, queue_items: list[dict[str, Any]]) -> None:
        core_store.save_json_atomic(self.data_dir / "ai_queue.json", queue_items)

    def _consume_queue_entry(self, queue_id: str | None) -> None:
        if not queue_id:
            return
        queue = self._load_ai_queue()
        updated = [entry for entry in queue if entry.get("queue_id") != queue_id]
        if len(updated) != len(queue):
            self._save_ai_queue(updated)

    def _rotate_queue_entry_to_back(self, queue_id: str | None) -> None:
        if not queue_id:
            return
        queue = self._load_ai_queue()
        target = [entry for entry in queue if entry.get("queue_id") == queue_id]
        if not target or len(queue) <= 1:
            return
        rest = [entry for entry in queue if entry.get("queue_id") != queue_id]
        self._save_ai_queue(rest + target)

    def _get_post_notes(self, session_id: str) -> list[dict[str, Any]]:
        all_notes = core_store.read_jsonl(self.data_dir / "post_reveal_notes.jsonl")
        return [n for n in all_notes if n.get("session_id") == session_id]

    def _compute_exposure_and_recent(
        self, avoid_prev_sessions: int, *, include_skipped: bool = False
    ) -> tuple[Counter[str], set[str]]:
        exposure: Counter[str] = Counter()
        recent_ids: set[str] = set()
        allowed_statuses = ("submitted", "skipped") if include_skipped else ("submitted",)
        eligible_records = [
            self.sessions_by_id[sid]
            for sid in self.session_order
            if self.sessions_by_id[sid].get("status") in allowed_statuses
        ]
        for rec in eligible_records:
            for card in rec.get("cards", []):
                iid = card.get("item_id")
                if iid and not card.get("is_ai"):
                    exposure[iid] += 1
        if avoid_prev_sessions > 0:
            for rec in eligible_records[-avoid_prev_sessions:]:
                for card in rec.get("cards", []):
                    iid = card.get("item_id")
                    if iid:
                        recent_ids.add(iid)
        return exposure, recent_ids

    def _compute_deck_progress(
        self,
        *,
        dci_filter: str | None,
        standard_filter: str | None,
        sp_filter: str | None,
        exposure: Counter[str],
        current_item_ids: Iterable[str],
    ) -> dict[str, int]:
        pool = list(self.store.items.values())
        if dci_filter:
            pool = [it for it in pool if it.dci_primary == dci_filter]
        if standard_filter:
            pool = [it for it in pool if sampler._item_matches_standard(it, standard_filter)]
        if sp_filter:
            sp_pool = [it for it in pool if it.sp_primary == sp_filter]
            if sp_pool:
                pool = sp_pool
        if not pool:
            return {"seen_in_round": 0, "pool_total": 0, "round_num": 1}
        min_exp = min(exposure.get(it.item_id, 0) for it in pool)
        current_set = set(current_item_ids)
        seen_in_round = sum(
            1
            for it in pool
            if exposure.get(it.item_id, 0) > min_exp or it.item_id in current_set
        )
        return {
            "seen_in_round": seen_in_round,
            "pool_total": len(pool),
            "round_num": min_exp + 1,
        }

    def _build_hud_and_notifications(
        self, settings: dict[str, Any], *, dci_hint: str | None = None, force_ai_nudge: bool = False
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        exposure, _ = self._compute_exposure_and_recent(0)
        completed_sessions = sum(
            1 for s in self.sessions_by_id.values() if s.get("status") == "submitted"
        )
        reviews = core_store.read_jsonl(self.data_dir / "raw_reviews.jsonl")
        pb_meta = core_store.load_playbook_meta(self.data_dir)
        pb_version = int(pb_meta.get("version", 0))
        last_cnt = int(pb_meta.get("last_applied_review_count", 0))
        unapplied_reviews = max(0, len(reviews) - last_cnt)
        review_threshold = int(settings.get("review_nudge_threshold", 12))

        ai_queue = self._load_ai_queue()
        ai_remaining = len(ai_queue)
        ai_low_threshold = int(settings.get("ai_queue_low_threshold", 1))
        ai_batch_size = int(settings.get("ai_batch_size", 4))
        warmup_target = int(settings.get("warmup_sessions_target", 20))
        warmup_done = completed_sessions >= warmup_target

        has_mixed31_history = any(
            s.get("mode") == "mixed31" for s in self.sessions_by_id.values()
        ) or (self.active_session is not None and self.active_session.get("mode") == "mixed31")

        dci_arg = dci_hint if dci_hint else "AUTO"
        ai_batch_prompt = (
            f"C:\\Workspace\\rank4_studio\\agent_bridge.py prepare-batch --count {ai_batch_size} --dci {dci_arg} "
            f"실행 후, 번들의 standards_enriched + 타 단원 도너 2문항 + taste_playbook.md만 참고해 "
            f"AI 문항 {ai_batch_size}개를 생성하고 1-Shot Blind-Solve 검증까지 통과시켜 "
            f"agent_bridge.py enqueue로 ai_queue.json에 적재해 줘."
        )
        playbook_update_prompt = (
            "C:\\Workspace\\rank4_studio\\agent_bridge.py dump-reviews --since-last-version "
            "실행해서 신규 1줄평과 공개 후 메모, 현재 taste_playbook.md를 확인한 뒤, "
            "지시문화·중복 압축·망각·Pink Elephant 정리를 반영한 단일 Diff 제안서만 출력해 줘. "
            "인간 승인 응답을 받은 뒤 dump의 end_review_count 기준으로 apply-playbook을 실행해 줘."
        )

        hud = {
            "completed_sessions": completed_sessions,
            "covered_items": len(exposure),
            "total_items": len(self.store.items),
            "unapplied_reviews": unapplied_reviews,
            "review_nudge_threshold": review_threshold,
            "ai_queue_remaining": ai_remaining,
            "playbook_version": f"v{pb_version}" if pb_version > 0 else "v0 (초기)",
            "warmup_target": warmup_target,
            "warmup_done": warmup_done,
            "quick_prompts": {
                "ai_batch": ai_batch_prompt,
                "playbook_update": playbook_update_prompt,
            },
        }

        notifications: list[dict[str, Any]] = []
        suppress_ai_nudge = (
            warmup_target > 0
            and not warmup_done
            and not has_mixed31_history
            and not force_ai_nudge
        )
        if (ai_remaining <= ai_low_threshold or force_ai_nudge) and not suppress_ai_nudge:
            notifications.append(
                {
                    "type": "ai_queue_low",
                    "severity": "info",
                    "message": f"AI 대기열 잔여 {ai_remaining}세트 (기준 ≤ {ai_low_threshold}). 소배치 {ai_batch_size}문항 보충이 필요합니다.",
                    "copy_prompt": ai_batch_prompt,
                }
            )
        if unapplied_reviews >= review_threshold and review_threshold > 0:
            notifications.append(
                {
                    "type": "review_nudge",
                    "severity": "warn",
                    "message": f"마지막 플레이북 승인 이후 신규 1줄평 {unapplied_reviews}건 누적 (기준 ≥ {review_threshold}). taste_playbook.md 단일 Diff 정제를 권장합니다.",
                    "copy_prompt": playbook_update_prompt,
                }
            )
        return hud, notifications

    def get_empty_queue_error_payload(self, message: str, dci_filter: str | None = None) -> dict[str, Any]:
        with self._lock:
            settings = core_store.load_settings(self.data_dir)
            hud, notifications = self._build_hud_and_notifications(
                settings, dci_hint=dci_filter, force_ai_nudge=True
            )
            return {"error": message, "hud": hud, "notifications": notifications}

    def _build_filter_options(
        self,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        dci_options = [
            {"dci_id": did, "label": meta.get("label", did)}
            for did, meta in sorted(self.store.dci_meta.items())
        ]
        std_counts: Counter[str] = Counter()
        for it in self.store.items.values():
            seen_sids: set[str] = set()
            if it.primary_standard:
                seen_sids.add(it.primary_standard)
            for sid in it.standard_ids:
                if sid:
                    seen_sids.add(sid)
            for sid in seen_sids:
                std_counts[sid] += 1
        standard_options: list[dict[str, Any]] = []
        for sid, entry in sorted(self.store.standards_enriched.items()):
            domain = str(entry.get("domain") or "").strip()
            ring = entry.get("ring_concepts") or {}
            kws = [
                str(c["term"]).strip()
                for c in (ring.get("core_concepts") or [])[:2]
                if str(c.get("term") or "").strip()
            ]
            cnt = int(std_counts.get(sid, 0))
            short_code = sid.replace("10통과", "")
            kw_str = f" · {'/'.join(kws)}" if kws else ""
            label = f"{short_code} {domain}{kw_str} ({cnt}문항)" if domain else f"{sid} ({cnt}문항)"
            standard_options.append(
                {
                    "standard_id": sid,
                    "label": label,
                    "domain": domain,
                    "count": cnt,
                }
            )
        sp_options = [
            {
                "sp_id": sp_id,
                "label": f"{sp_id} ({meta.get('label_ko', sp_id)})",
            }
            for sp_id, meta in sorted(self.store.sp_meta.items())
        ]
        return standard_options, dci_options, sp_options

    def create_next_session(
        self,
        *,
        mode: str | None = None,
        dci_filter: str | None = None,
        standard_filter: str | None = None,
        sp_filter: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            settings = core_store.load_settings(self.data_dir)
            effective_mode = mode or settings.get("default_mode", "blind_search")
            if effective_mode not in ("past4", "mixed31", "blind_search"):
                raise ValueError(f"Unsupported mode: {effective_mode}")

            session_id = f"sess_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
            internal_cards: list[dict[str, Any]] = []
            blind_cards: list[dict[str, Any]] = []
            selected_queue_id: str | None = None

            deck_progress: dict[str, int] | None = None
            wildcard_slot: str | None = None
            if effective_mode == "mixed31":
                queue = self._load_ai_queue()

                def _queue_matches(entry: dict[str, Any]) -> bool:
                    if dci_filter and entry.get("dci_id") != dci_filter:
                        return False
                    if standard_filter:
                        q_std = entry.get("standard_id")
                        pids = [pid for pid in (entry.get("past_item_ids") or []) if pid in self.store.items]
                        if q_std != standard_filter and not any(
                            self.store.items[pid].primary_standard == standard_filter
                            or standard_filter in self.store.items[pid].standard_ids
                            for pid in pids
                        ):
                            return False
                    if sp_filter:
                        pids = [pid for pid in (entry.get("past_item_ids") or []) if pid in self.store.items]
                        if not any(self.store.items[pid].sp_primary == sp_filter for pid in pids):
                            return False
                    return True

                matching_indices = [idx for idx, entry in enumerate(queue) if _queue_matches(entry)]
                if not matching_indices:
                    raise LookupError(
                        "AI 대기열(ai_queue.json)에 조건에 맞는 세트가 없습니다. past4 모드를 사용하거나 소배치를 생성하세요."
                    )

                # Do NOT pop from ai_queue.json yet; consume only on submit (or AI-flagged skip)
                q_entry = queue[matching_indices[0]]
                selected_queue_id = str(q_entry.get("queue_id") or "")

                target_dci = q_entry["dci_id"]
                dci_label = self.store.dci_meta.get(target_dci, {}).get("label", target_dci)
                past_ids = [pid for pid in list(q_entry.get("past_item_ids") or []) if pid in self.store.items]
                if len(past_ids) < 3:
                    raise LookupError("AI 대기열 세트의 기출 3문항 ID가 손상되었습니다.")

                ai_item = q_entry["ai_item"]
                ai_diag = q_entry.get("ai_diagnostics")
                blind_solve = q_entry.get("blind_solve")
                if blind_solve is None and isinstance(ai_diag, dict):
                    blind_solve = ai_diag.get("blind_solve")

                # Always enforce strict 5-key allowlist & normalized answer key on AI card
                raw_canon = ai_item.get("canonical") if isinstance(ai_item.get("canonical"), dict) else core_store.to_blind_dict(ai_item)
                ai_canonical = core_store.sanitize_blind_canonical(raw_canon)
                ai_answer = core_store.normalize_answer_key(ai_item.get("answer_key") or ai_item.get("answer") or "")
                fallback_pv = core_store.active_prompt_version(self.data_dir)
                prompt_ver = str(q_entry.get("prompt_version") or fallback_pv)

                raw_entries: list[dict[str, Any]] = [
                    {
                        "item_id": str(ai_item.get("item_id") or selected_queue_id or f"ai_{uuid.uuid4().hex[:8]}"),
                        "is_ai": True,
                        "source_tier": "AI",
                        "sub_source": f"AI ({prompt_ver} · {q_entry.get('model_id', 'unknown')})",
                        "prompt_version": prompt_ver,
                        "model_id": str(q_entry.get("model_id") or "unknown"),
                        "answer_key": ai_answer,
                        "canonical": ai_canonical,
                        "ai_diagnostics": ai_diag,
                        "blind_solve": blind_solve,
                    }
                ]
                for pid in past_ids[:3]:
                    p_item = self.store.items[pid]
                    raw_entries.append(
                        {
                            "item_id": p_item.item_id,
                            "is_ai": False,
                            "source_tier": p_item.source_tier,
                            "sub_source": p_item.sub_source,
                            "answer_key": p_item.answer_key,
                            "canonical": p_item.canonical,
                            "ai_diagnostics": None,
                        }
                    )
                self.rng.shuffle(raw_entries)
                for slot, entry in zip(SLOTS, raw_entries):
                    internal_cards.append({"slot": slot, **entry})
                    blind_cards.append(
                        {
                            "slot": slot,
                            "canonical": core_store.sanitize_blind_canonical(entry["canonical"]),
                            "answer_key": entry["answer_key"],
                        }
                    )
            else:
                avoid_n = int(settings.get("avoid_prev_sessions", 1))
                reeval_ratio = float(settings.get("reeval_ratio", 0.15))
                is_explore = effective_mode == "blind_search"
                exposure, recent_ids = self._compute_exposure_and_recent(
                    avoid_n, include_skipped=is_explore
                )
                bt_scores = ranking.compute_bradley_terry(self.sessions_by_id.values(), include_ai=False)

                sampled = sampler.sample_past_set(
                    self.store,
                    count=4,
                    dci_filter=dci_filter or None,
                    standard_filter=standard_filter or None,
                    sp_filter=sp_filter or None,
                    exposure_counts=exposure,
                    bt_scores=bt_scores,
                    recent_item_ids=recent_ids,
                    reeval_ratio=reeval_ratio,
                    explore_mode=is_explore,
                    rng=self.rng,
                )
                target_dci = sampled.dci_id
                dci_label = sampled.dci_label
                if is_explore:
                    deck_progress = self._compute_deck_progress(
                        dci_filter=dci_filter or None,
                        standard_filter=standard_filter or None,
                        sp_filter=sp_filter or None,
                        exposure=exposure,
                        current_item_ids=sampled.item_ids,
                    )

                for slot, item_id in zip(SLOTS, sampled.item_ids):
                    if sampled.wildcard_id and item_id == sampled.wildcard_id:
                        wildcard_slot = slot
                    item = self.store.items[item_id]
                    internal_cards.append(
                        {
                            "slot": slot,
                            "item_id": item.item_id,
                            "is_ai": False,
                            "source_tier": item.source_tier,
                            "sub_source": item.sub_source,
                            "answer_key": item.answer_key,
                            "canonical": item.canonical,
                            "ai_diagnostics": None,
                        }
                    )
                    blind_cards.append(
                        {
                            "slot": slot,
                            "canonical": core_store.sanitize_blind_canonical(item.canonical),
                            "answer_key": item.answer_key,
                            "image_url": f"/api/image/{session_id}/{slot}",
                        }
                    )

            # Replace any previous abandoned active session cleanly (single-user local model)
            self.active_session = {
                "session_id": session_id,
                "mode": effective_mode,
                "queue_id": selected_queue_id,
                "dci_id": target_dci,
                "dci_label": dci_label,
                "standard_id": standard_filter or "",
                "sp_id": sp_filter or "",
                "created_at": core_store.now_iso(),
                "cards": internal_cards,
            }

            standard_options, dci_options, sp_options = self._build_filter_options()
            hud, notifications = self._build_hud_and_notifications(settings, dci_hint=dci_filter)

            return {
                "session_id": session_id,
                "mode": effective_mode,
                "images_locked": effective_mode == "mixed31",
                "can_open_cards": effective_mode == "blind_search",
                "dci_label": dci_label,
                "deck_progress": deck_progress,
                "wildcard_slot": wildcard_slot,
                "cards": blind_cards,
                "hud": hud,
                "notifications": notifications,
                "settings_summary": {
                    "empty_review_warning": bool(settings.get("empty_review_warning", True)),
                    "default_mode": str(settings.get("default_mode", "blind_search")),
                },
                "standard_options": standard_options,
                "dci_options": dci_options,
                "sp_options": sp_options,
            }

    def _build_item_meta(self, item: core_store.PastItem) -> dict[str, Any]:
        # Authoritative standards: fair_vectors.primary_standard + secondary_standard_ids_json
        std_ids = list(item.canonical_standard_ids)
        enriched_list: list[dict[str, Any]] = []
        seen_std: set[str] = set()
        for sid in std_ids:
            if sid in seen_std:
                continue
            seen_std.add(sid)
            ref = self.store.standards_enriched.get(sid)
            if ref is not None:
                enriched_list.append(ref)
        gen_list = [project_standard(s, "generate") for s in enriched_list]
        audit_list = [project_standard(s, "audit") for s in enriched_list]
        dci_info = self.store.dci_meta.get(item.dci_primary, {})
        dci_secondary_enriched: list[dict[str, Any]] = []
        for sec in item.dci_secondary:
            cid = str(sec["cluster"]).strip()
            label = self.store.dci_meta.get(cid, {}).get("label", cid)
            entry_out: dict[str, Any] = {"cluster": cid, "label": label}
            if sec.get("weight") is not None:
                entry_out["weight"] = float(sec["weight"])
            dci_secondary_enriched.append(entry_out)
        return {
            "dci_label": dci_info.get("label", item.dci_primary),
            "block_a": {
                "discipline": item.discipline,
                "domain_num": item.domain_num,
                "dci_primary": item.dci_primary,
                "dci_secondary": dci_secondary_enriched,
                "primary_standard": item.primary_standard,
                "secondary_standards": list(item.secondary_standards),
                "standard_ids": std_ids,
            },
            "block_b": {
                "b_tags": list(item.b_tags),
                "sp_primary": item.sp_primary,
                "sp_label_ko": item.sp_label_ko,
            },
            "block_c": {
                "hops": item.hops,
                "pat_6way": item.pat_6way,
                "cross_panel_link": item.cross_panel_link,
                "hidden_masking": item.hidden_masking,
            },
            "standards_gen": gen_list,
            "standards_audit": audit_list,
        }

    def _build_reveal_card(
        self, sid: str, card: dict[str, Any], image_dirs: list[str] | None
    ) -> dict[str, Any]:
        slot = card["slot"]
        item_id = card["item_id"]
        is_ai = bool(card.get("is_ai", False))
        item = None if is_ai else self.store.items.get(item_id)
        img_path = None if is_ai else self.store.resolve_item_image(item_id, image_dirs)
        has_image = bool(img_path and img_path.exists())

        meta: dict[str, Any] = {}
        canonical = card.get("canonical")
        sub_source = card.get("sub_source", "")
        answer_key = card.get("answer_key", "")
        if item is not None:
            canonical = canonical or item.canonical
            sub_source = sub_source or item.sub_source
            answer_key = answer_key or item.answer_key
            meta = self._build_item_meta(item)

        return {
            "slot": slot,
            "item_id": item_id,
            "source_tier": card.get("source_tier", "AI" if is_ai else "G1"),
            "sub_source": sub_source,
            "is_ai": is_ai,
            "prompt_version": card.get("prompt_version"),
            "model_id": card.get("model_id"),
            "canonical": canonical or {},
            "answer_key": answer_key,
            "rank": card.get("rank"),
            "flag": card.get("flag"),
            "review_text": card.get("review_text", ""),
            "review_pos": card.get("review_pos", ""),
            "review_neg": card.get("review_neg", ""),
            "review_neu": card.get("review_neu", ""),
            "reported": bool(card.get("reported", False)),
            "has_image": has_image,
            "image_url": f"/api/image/{sid}/{slot}" if has_image else None,
            "meta": meta,
            "ai_diagnostics": card.get("ai_diagnostics"),
            "blind_solve": card.get("blind_solve"),
        }

    def open_active_card(self, session_id: str, slot: str) -> dict[str, Any]:
        """Early-open metadata for one card (or ALL) in an active blind_search session."""
        with self._lock:
            active = (
                self.active_session
                if (self.active_session and self.active_session["session_id"] == session_id)
                else None
            )
            if active is None:
                raise KeyError(f"Active session not found: {session_id}")
            if active.get("mode") != "blind_search":
                raise PermissionError("Early card open is only allowed in blind_search mode")
            settings = core_store.load_settings(self.data_dir)
            image_dirs = settings.get("processed_image_dirs")
            slot_norm = str(slot or "").strip().upper()
            if slot_norm == "ALL":
                return {
                    "session_id": session_id,
                    "mode": "blind_search",
                    "cards": [self._build_reveal_card(session_id, c, image_dirs) for c in active["cards"]],
                }
            target = next((c for c in active["cards"] if c.get("slot") == slot_norm), None)
            if target is None:
                raise ValueError(f"Invalid slot: {slot}")
            return {
                "session_id": session_id,
                "mode": "blind_search",
                "card": self._build_reveal_card(session_id, target, image_dirs),
            }

    def _build_reveal_payload(self, session_record: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
        sid = session_record["session_id"]
        image_dirs = settings.get("processed_image_dirs")
        reveal_cards = [
            self._build_reveal_card(sid, card, image_dirs)
            for card in session_record.get("cards", [])
        ]

        hud, notifications = self._build_hud_and_notifications(settings)
        return {
            "session_id": sid,
            "mode": session_record.get("mode", "past4"),
            "dci_id": session_record.get("dci_id", ""),
            "dci_label": session_record.get("dci_label", ""),
            "status": session_record.get("status", "submitted"),
            "submitted_at": session_record.get("submitted_at", ""),
            "cards": reveal_cards,
            "post_notes": self._get_post_notes(sid),
            "hud": hud,
            "notifications": notifications,
        }

    def resume_session(self, body: dict[str, Any]) -> dict[str, Any]:
        """Re-activate a deferred (유보) session so the user can finish ranking, reviewing, and submitting it."""
        with self._lock:
            if not isinstance(body, dict):
                raise ValueError("Request body must be a JSON object")
            sid = str(body.get("session_id") or "").strip()
            if not sid:
                raise ValueError("session_id is required")
            rec = self.sessions_by_id.get(sid)
            if rec is None:
                raise KeyError(f"Session not found: {sid}")
            if rec.get("status") == "submitted":
                raise PermissionError("Session already submitted and locked")

            effective_mode = rec.get("mode", "past4")
            settings = core_store.load_settings(self.data_dir)
            internal_cards: list[dict[str, Any]] = []
            blind_cards: list[dict[str, Any]] = []
            saved_flags: dict[str, str | None] = {slot: None for slot in SLOTS}
            saved_reviews: dict[str, dict[str, str]] = {
                slot: {"pos": "", "neg": "", "neu": ""} for slot in SLOTS
            }
            saved_reported: list[str] = []

            for card in rec.get("cards", []):
                slot = str(card.get("slot") or "")
                iid = str(card.get("item_id") or "")
                is_ai = bool(card.get("is_ai", False))
                item = None if is_ai else self.store.items.get(iid)
                canon = card.get("canonical") if is_ai else (item.canonical if item else card.get("canonical") or {})
                sanitized_canon = core_store.sanitize_blind_canonical(canon)
                ans_key = card.get("answer_key") or (item.answer_key if item else "")
                sub_src = card.get("sub_source") or (item.sub_source if item else "")
                src_tier = card.get("source_tier") or ("AI" if is_ai else (item.source_tier if item else "G1"))

                internal_entry: dict[str, Any] = {
                    "slot": slot,
                    "item_id": iid,
                    "is_ai": is_ai,
                    "source_tier": src_tier,
                    "sub_source": sub_src,
                    "answer_key": ans_key,
                    "canonical": sanitized_canon,
                    "ai_diagnostics": card.get("ai_diagnostics"),
                }
                if is_ai:
                    internal_entry["prompt_version"] = card.get("prompt_version")
                    internal_entry["model_id"] = card.get("model_id")
                    internal_entry["blind_solve"] = card.get("blind_solve")
                internal_cards.append(internal_entry)

                blind_entry: dict[str, Any] = {
                    "slot": slot,
                    "canonical": sanitized_canon,
                    "answer_key": ans_key,
                }
                if effective_mode != "mixed31" and not is_ai:
                    blind_entry["image_url"] = f"/api/image/{sid}/{slot}"
                blind_cards.append(blind_entry)

                if slot in SLOTS:
                    saved_flags[slot] = card.get("flag") if card.get("flag") in ("gem", "trash") else None
                    saved_reviews[slot] = {
                        "pos": str(card.get("review_pos") or ""),
                        "neg": str(card.get("review_neg") or ""),
                        "neu": str(card.get("review_neu") or ""),
                    }
                    if not any(saved_reviews[slot].values()) and card.get("review_text"):
                        saved_reviews[slot]["neu"] = str(card.get("review_text") or "")
                    if card.get("reported"):
                        saved_reported.append(slot)

            self.active_session = {
                "session_id": sid,
                "mode": effective_mode,
                "queue_id": None,
                "dci_id": rec.get("dci_id", ""),
                "dci_label": rec.get("dci_label", ""),
                "created_at": rec.get("created_at", core_store.now_iso()),
                "cards": internal_cards,
                "resumed": True,
            }

            standard_options, dci_options, sp_options = self._build_filter_options()
            hud, notifications = self._build_hud_and_notifications(settings)

            return {
                "session_id": sid,
                "mode": effective_mode,
                "resumed": True,
                "images_locked": effective_mode == "mixed31",
                "can_open_cards": effective_mode == "blind_search",
                "dci_label": rec.get("dci_label", ""),
                "cards": blind_cards,
                "saved_draft": {
                    "flags": saved_flags,
                    "reviews": saved_reviews,
                    "reported_slots": saved_reported,
                },
                "hud": hud,
                "notifications": notifications,
                "settings_summary": {
                    "empty_review_warning": bool(settings.get("empty_review_warning", True)),
                    "default_mode": str(settings.get("default_mode", "blind_search")),
                },
                "standard_options": standard_options,
                "dci_options": dci_options,
                "sp_options": sp_options,
            }

    def submit_session(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if not isinstance(body, dict):
                raise ValueError("Request body must be a JSON object")
            sid = str(body.get("session_id") or "").strip()
            if not sid:
                raise ValueError("session_id is required")
            if sid in self.sessions_by_id and self.sessions_by_id[sid].get("status") == "submitted":
                raise PermissionError("Session already finalized and locked")
            active = self.active_session if (self.active_session and self.active_session["session_id"] == sid) else None
            if active is None:
                raise KeyError(f"Active session not found: {sid}")

            # 1) Validate EVERYTHING in memory before touching disk
            if active.get("mode") == "blind_search":
                ranks = normalize_optional_ranks_with_ties(body.get("rankings"))
            else:
                ranks = normalize_ranks_with_ties(body.get("rankings"))
            flags_in = body.get("flags") or {}
            reviews_in = body.get("reviews") or {}
            reported_raw = body.get("reported_slots") or []
            if not isinstance(flags_in, dict) or not isinstance(reviews_in, dict) or not isinstance(reported_raw, list):
                raise ValueError("flags and reviews must be objects, reported_slots must be a list")
            reported_slots = set(str(s) for s in reported_raw)
            now = core_store.now_iso()

            final_cards: list[dict[str, Any]] = []
            review_records: list[dict[str, Any]] = []
            flagged_records: list[dict[str, Any]] = []

            for card in active["cards"]:
                slot = card["slot"]
                flag_val = flags_in.get(slot)
                if flag_val not in (None, "", "gem", "trash"):
                    raise ValueError(f"Invalid flag for slot {slot}: {flag_val}")
                flag_norm = flag_val if flag_val in ("gem", "trash") else None
                review_text, review_pos, review_neg, review_neu = normalize_review_entry(reviews_in.get(slot))
                reported = slot in reported_slots

                final_card: dict[str, Any] = {
                    "slot": slot,
                    "item_id": card["item_id"],
                    "is_ai": card["is_ai"],
                    "source_tier": card["source_tier"],
                    "sub_source": card.get("sub_source", ""),
                    "answer_key": card.get("answer_key", ""),
                    "rank": ranks[slot],
                    "flag": flag_norm,
                    "review_text": review_text,
                    "review_pos": review_pos,
                    "review_neg": review_neg,
                    "review_neu": review_neu,
                    "reported": reported,
                }
                if card["is_ai"]:
                    final_card["canonical"] = card.get("canonical")
                    final_card["prompt_version"] = card.get("prompt_version")
                    final_card["model_id"] = card.get("model_id")
                    final_card["ai_diagnostics"] = card.get("ai_diagnostics")
                    final_card["blind_solve"] = card.get("blind_solve")
                final_cards.append(final_card)

                if review_text:
                    review_records.append(
                        {
                            "session_id": sid,
                            "mode": active["mode"],
                            "slot": slot,
                            "item_id": card["item_id"],
                            "is_ai": card["is_ai"],
                            "rank": ranks[slot],
                            "flag": flag_norm,
                            "review_text": review_text,
                            "review_pos": review_pos,
                            "review_neg": review_neg,
                            "review_neu": review_neu,
                            "created_at": now,
                        }
                    )

                if reported:
                    flagged_records.append(
                        {
                            "session_id": sid,
                            "slot": slot,
                            "item_id": card["item_id"],
                            "is_ai": card["is_ai"],
                            "session_status": "submitted",
                            "created_at": now,
                        }
                    )

            session_record = {
                "session_id": sid,
                "mode": active["mode"],
                "dci_id": active["dci_id"],
                "dci_label": active["dci_label"],
                "status": "submitted",
                "created_at": active["created_at"],
                "submitted_at": now,
                "cards": final_cards,
            }

            # 2) Persist cleanly after all validation succeeded
            core_store.append_jsonl(self.data_dir / "sessions.jsonl", session_record)
            for rec in review_records:
                core_store.append_jsonl(self.data_dir / "raw_reviews.jsonl", rec)
            for rec in flagged_records:
                core_store.append_jsonl(self.data_dir / "flagged_items.jsonl", rec)

            self._consume_queue_entry(active.get("queue_id"))
            self.active_session = None
            self.sessions_by_id[sid] = session_record
            if sid in self.session_order:
                self.session_order.remove(sid)
            self.session_order.append(sid)

            settings = core_store.load_settings(self.data_dir)
            return self._build_reveal_payload(session_record, settings)

    def skip_session(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if not isinstance(body, dict):
                raise ValueError("Request body must be a JSON object")
            sid = str(body.get("session_id") or "").strip()
            if not sid:
                raise ValueError("session_id is required")
            if sid in self.sessions_by_id and self.sessions_by_id[sid].get("status") == "submitted":
                raise PermissionError("Session already finalized")
            active = self.active_session if (self.active_session and self.active_session["session_id"] == sid) else None
            if active is None:
                raise KeyError(f"Active session not found: {sid}")

            reported_raw = body.get("reported_slots") or []
            if not isinstance(reported_raw, list):
                raise ValueError("reported_slots must be a list")
            reported_slots = set(str(s) for s in reported_raw)
            now = core_store.now_iso()

            flagged_records: list[dict[str, Any]] = []
            ai_reported = False
            for c in active["cards"]:
                if c["slot"] in reported_slots:
                    if c.get("is_ai"):
                        ai_reported = True
                    flagged_records.append(
                        {
                            "session_id": sid,
                            "slot": c["slot"],
                            "item_id": c["item_id"],
                            "is_ai": bool(c.get("is_ai", False)),
                            "session_status": "skipped",
                            "created_at": now,
                        }
                    )

            flags_in = body.get("flags") or {}
            reviews_in = body.get("reviews") or {}
            skipped_cards: list[dict[str, Any]] = []
            for c in active["cards"]:
                slot = c["slot"]
                flag_val = flags_in.get(slot) if isinstance(flags_in, dict) else None
                flag_norm = flag_val if flag_val in ("gem", "trash") else None
                r_text, r_pos, r_neg, r_neu = normalize_review_entry(
                    reviews_in.get(slot) if isinstance(reviews_in, dict) else None
                )
                sc: dict[str, Any] = {
                    "slot": slot,
                    "item_id": c["item_id"],
                    "is_ai": c["is_ai"],
                    "source_tier": c["source_tier"],
                    "sub_source": c.get("sub_source", ""),
                    "answer_key": c.get("answer_key", ""),
                    "flag": flag_norm,
                    "review_text": r_text,
                    "review_pos": r_pos,
                    "review_neg": r_neg,
                    "review_neu": r_neu,
                    "reported": slot in reported_slots,
                }
                if c.get("is_ai"):
                    sc["canonical"] = c.get("canonical")
                    sc["prompt_version"] = c.get("prompt_version")
                    sc["model_id"] = c.get("model_id")
                    sc["ai_diagnostics"] = c.get("ai_diagnostics")
                    sc["blind_solve"] = c.get("blind_solve")
                skipped_cards.append(sc)

            record = {
                "session_id": sid,
                "mode": active["mode"],
                "dci_id": active["dci_id"],
                "dci_label": active["dci_label"],
                "status": "skipped",
                "reason": str(body.get("reason") or "").strip(),
                "created_at": active["created_at"],
                "submitted_at": now,
                "cards": skipped_cards,
            }
            core_store.append_jsonl(self.data_dir / "sessions.jsonl", record)
            for rec in flagged_records:
                core_store.append_jsonl(self.data_dir / "flagged_items.jsonl", rec)

            # In mixed31: consume AI queue entry if AI card was flagged or no past card was flagged;
            # if only past card(s) were flagged as broken, preserve the innocent AI set by rotating it to back.
            if active.get("queue_id"):
                past_only_flagged = bool(flagged_records) and not ai_reported
                if past_only_flagged:
                    self._rotate_queue_entry_to_back(active.get("queue_id"))
                else:
                    self._consume_queue_entry(active.get("queue_id"))

            self.active_session = None
            self.sessions_by_id[sid] = record
            if sid in self.session_order:
                self.session_order.remove(sid)
            self.session_order.append(sid)
            return {
                "ok": True,
                "session_id": sid,
                "status": "skipped",
                "reported_count": len(flagged_records),
            }

    def add_post_note(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if not isinstance(body, dict):
                raise ValueError("Request body must be a JSON object")
            sid = str(body.get("session_id") or "").strip()
            note = str(body.get("note") or "").strip()
            if not sid or not note:
                raise ValueError("session_id and non-empty note are required")
            if self.active_session and self.active_session["session_id"] == sid:
                raise PermissionError("Cannot add post-reveal note before submission")
            rec = self.sessions_by_id.get(sid)
            if rec is None or rec.get("status") not in ("submitted", "skipped"):
                raise KeyError(f"Finalized session not found: {sid}")
            entry = {"session_id": sid, "note": note, "created_at": core_store.now_iso()}
            core_store.append_jsonl(self.data_dir / "post_reveal_notes.jsonl", entry)
            return {"ok": True, "session_id": sid, "post_notes": self._get_post_notes(sid)}

    def get_reveal(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            if self.active_session and self.active_session["session_id"] == session_id:
                raise PermissionError("Session is not submitted yet (blind lock active)")
            rec = self.sessions_by_id.get(session_id)
            if rec is None or rec.get("status") not in ("submitted", "skipped"):
                raise KeyError(f"Finalized session not found: {session_id}")
            settings = core_store.load_settings(self.data_dir)
            return self._build_reveal_payload(rec, settings)

    def get_history_list(self, filters: dict[str, str]) -> dict[str, Any]:
        with self._lock:
            settings = core_store.load_settings(self.data_dir)
            all_notes = core_store.read_jsonl(self.data_dir / "post_reveal_notes.jsonl")
            notes_by_sid: dict[str, list[str]] = {}
            for n in all_notes:
                notes_by_sid.setdefault(n.get("session_id", ""), []).append(n.get("note", ""))

            mode_f = filters.get("mode", "").strip()
            dci_f = filters.get("dci", "").strip()
            flag_f = filters.get("flag", "").strip()
            has_ai_f = filters.get("has_ai", "").strip()
            status_f = filters.get("status", "all").strip() or "all"
            q_f = filters.get("q", "").strip().lower()

            rows: list[dict[str, Any]] = []
            for sid in reversed(self.session_order):
                rec = self.sessions_by_id[sid]
                status = rec.get("status", "submitted")
                if status_f != "all" and status != status_f:
                    continue
                if mode_f and rec.get("mode") != mode_f:
                    continue
                if dci_f and rec.get("dci_id") != dci_f:
                    continue

                cards = rec.get("cards", [])
                has_ai = any(c.get("is_ai") for c in cards)
                if has_ai_f == "1" and not has_ai:
                    continue
                if has_ai_f == "0" and has_ai:
                    continue

                flags_present = [c.get("flag") for c in cards if c.get("flag")]
                if flag_f and flag_f not in flags_present:
                    continue

                reviews = [c.get("review_text", "") for c in cards if c.get("review_text")]
                post_notes = notes_by_sid.get(sid, [])
                if q_f:
                    haystack = " ".join(
                        [
                            sid,
                            rec.get("dci_id", ""),
                            rec.get("dci_label", ""),
                            " ".join(c.get("item_id", "") for c in cards),
                            " ".join(reviews),
                            " ".join(post_notes),
                        ]
                    ).lower()
                    if q_f not in haystack:
                        continue

                rank_summary = "유보"
                if status == "submitted":
                    ranked_cards = [c for c in cards if c.get("rank") is not None]
                    if ranked_cards:
                        sorted_cards = sorted(ranked_cards, key=lambda c: float(c["rank"]))
                        rank_summary = " · ".join(
                            f"{int(c['rank']) if float(c['rank']).is_integer() else c['rank']}위 {c.get('source_tier', '')}"
                            for c in sorted_cards
                        )
                    else:
                        rank_summary = "탐색 기록 (순위 없음)"

                rows.append(
                    {
                        "session_id": sid,
                        "mode": rec.get("mode", "past4"),
                        "dci_id": rec.get("dci_id", ""),
                        "dci_label": rec.get("dci_label", ""),
                        "status": status,
                        "submitted_at": rec.get("submitted_at", ""),
                        "has_ai": has_ai,
                        "rank_summary": rank_summary,
                        "gem_count": flags_present.count("gem"),
                        "trash_count": flags_present.count("trash"),
                        "review_preview": reviews[0][:80] if reviews else "",
                        "post_note_count": len(post_notes),
                    }
                )

            hud, notifications = self._build_hud_and_notifications(settings)
            dci_options = [
                {"dci_id": did, "label": meta.get("label", did)}
                for did, meta in sorted(self.store.dci_meta.items())
            ]
            return {
                "sessions": rows,
                "dci_options": dci_options,
                "hud": hud,
                "notifications": notifications,
            }

    def get_leaderboard(self) -> dict[str, Any]:
        with self._lock:
            settings = core_store.load_settings(self.data_dir)
            sessions = list(self.sessions_by_id.values())
            item_stats = ranking.compute_item_stats(sessions)
            ai_scorecard = ranking.compute_ai_scorecard(sessions)

            past_rows: list[dict[str, Any]] = []
            for iid, st in item_stats.items():
                if st["is_ai"]:
                    continue
                item = self.store.items.get(iid)
                past_rows.append(
                    {
                        **st,
                        "dci_primary": item.dci_primary if item else "",
                        "sp_primary": item.sp_primary if item else "",
                        "sub_source": item.sub_source if item else "",
                    }
                )
            past_rows.sort(key=lambda r: (r["bt_score"], r["exposures"]), reverse=True)

            hud, notifications = self._build_hud_and_notifications(settings)
            return {
                "past_rankings": past_rows,
                "ai_scorecard": ai_scorecard,
                "hud": hud,
                "notifications": notifications,
            }

    def get_settings_payload(self) -> dict[str, Any]:
        with self._lock:
            settings = core_store.load_settings(self.data_dir)
            hud, notifications = self._build_hud_and_notifications(settings)
            return {"settings": settings, "hud": hud, "notifications": notifications}

    def update_settings_payload(self, updates: Any) -> dict[str, Any]:
        with self._lock:
            settings = core_store.save_settings(self.data_dir, updates)
            hud, notifications = self._build_hud_and_notifications(settings)
            return {"settings": settings, "hud": hud, "notifications": notifications}

    def get_playbook_payload(self) -> dict[str, Any]:
        with self._lock:
            settings = core_store.load_settings(self.data_dir)
            meta = core_store.load_playbook_meta(self.data_dir)
            pb_path = self.data_dir / "taste_playbook.md"
            current_md = pb_path.read_text(encoding="utf-8") if pb_path.exists() else ""
            hist_dir = self.data_dir / "playbook_history"
            snapshots: list[dict[str, Any]] = []
            if hist_dir.exists():
                for p in sorted(hist_dir.glob("v*.md"), key=_version_sort_key, reverse=True):
                    snapshots.append({"version": p.stem, "content": p.read_text(encoding="utf-8")})
            hud, notifications = self._build_hud_and_notifications(settings)
            return {
                "current_md": current_md,
                "meta": meta,
                "snapshots": snapshots,
                "hud": hud,
                "notifications": notifications,
            }

    def get_flagged_payload(self) -> dict[str, Any]:
        with self._lock:
            settings = core_store.load_settings(self.data_dir)
            agg = core_store.aggregate_flagged_items(
                self.data_dir, store=self.store, sessions_by_id=self.sessions_by_id
            )
            hud, notifications = self._build_hud_and_notifications(settings)
            return {
                "total_reports": agg["total_reports"],
                "items": agg["items"],
                "hud": hud,
                "notifications": notifications,
            }

    def get_image_bytes(self, session_id: str, slot: str) -> bytes:
        with self._lock:
            if self.active_session and self.active_session["session_id"] == session_id:
                if self.active_session.get("mode") == "mixed31":
                    raise PermissionError("Images are locked in mixed31 mode until session submission")
                rec = self.active_session
            else:
                rec = self.sessions_by_id.get(session_id)
                if rec is None or rec.get("status") not in ("submitted", "skipped"):
                    raise KeyError(f"Finalized session not found: {session_id}")
            target = next((c for c in rec.get("cards", []) if c.get("slot") == slot), None)
            if target is None or target.get("is_ai"):
                raise FileNotFoundError("No original image for this slot")
            settings = core_store.load_settings(self.data_dir)
            img_path = self.store.resolve_item_image(
                target["item_id"], settings.get("processed_image_dirs")
            )
            if img_path is None or not img_path.exists():
                raise FileNotFoundError("Image file not found on disk")
            return img_path.read_bytes()

    def search_past_items(self, filters: dict[str, str]) -> dict[str, Any]:
        with self._lock:
            settings = core_store.load_settings(self.data_dir)
            image_dirs = settings.get("processed_image_dirs")
            standard_options, dci_options, sp_options = self._build_filter_options()

            all_items = sorted(self.store.items.values(), key=lambda it: it.item_id)
            tier_counts = Counter(it.source_tier for it in all_items if it.source_tier)
            tier_order = ("G1", "G2", "KICE")
            tier_labels = {"G1": "고1", "G2": "고2", "KICE": "평가원"}
            source_tier_options = [
                {
                    "value": t,
                    "label": f"{tier_labels.get(t, t)} ({tier_counts[t]}문항)",
                    "count": tier_counts[t],
                }
                for t in tier_order
                if tier_counts.get(t, 0) > 0
            ]
            for t in sorted(tier_counts.keys()):
                if t not in tier_order:
                    source_tier_options.append(
                        {"value": t, "label": f"{t} ({tier_counts[t]}문항)", "count": tier_counts[t]}
                    )

            def _sub_source_group(it: core_store.PastItem) -> tuple[str, str]:
                raw = it.sub_source or ""
                if raw in ("exam_25_only", "exam_25_with_guide"):
                    return ("exam_25", "25예시문항")
                if raw == "draft_12":
                    return ("draft_12", "12draft")
                m = re.match(r"^(\d{4})_(\d{2})_(.+)$", raw)
                if m:
                    return (raw, f"{m.group(1)}년 {m.group(2)}월 {m.group(3).replace('_', ' ')}")
                return (raw, raw)

            sub_counts: Counter[tuple[str, str, str]] = Counter()
            for it in all_items:
                if it.sub_source:
                    s_val, s_lbl = _sub_source_group(it)
                    sub_counts[(it.source_tier, s_val, s_lbl)] += 1

            tier_rank = {"G1": 0, "G2": 1, "KICE": 2}
            sub_source_options = [
                {
                    "value": s_val,
                    "source_tier": s_tier,
                    "label": f"{s_lbl} ({cnt}문항)",
                    "count": cnt,
                }
                for (s_tier, s_val, s_lbl), cnt in sorted(
                    sub_counts.items(),
                    key=lambda kv: (
                        tier_rank.get(kv[0][0], 99),
                        0 if kv[0][1] == "exam_25" else (1 if kv[0][1] == "draft_12" else 2),
                        kv[0][1],
                    ),
                )
            ]

            disc_counts = Counter(it.discipline for it in all_items if it.discipline)
            discipline_options = [
                {"value": d, "label": f"{d} ({disc_counts[d]}문항)", "count": disc_counts[d]}
                for d in sorted(disc_counts.keys())
            ]

            pat_counts = Counter(it.pat_6way for it in all_items if it.pat_6way)
            pat_options = [
                {"value": p, "label": f"{p} ({pat_counts[p]}문항)", "count": pat_counts[p]}
                for p in sorted(pat_counts.keys())
            ]

            hops_counts = Counter(it.hops for it in all_items)
            hops_options = [
                {"value": str(h), "label": f"{h} hops ({hops_counts[h]}문항)", "count": hops_counts[h]}
                for h in sorted(hops_counts.keys())
            ]

            options = {
                "standard_options": standard_options,
                "dci_options": dci_options,
                "sp_options": sp_options,
                "source_tier_options": source_tier_options,
                "sub_source_options": sub_source_options,
                "discipline_options": discipline_options,
                "pat_options": pat_options,
                "hops_options": hops_options,
            }

            meta_only = str(filters.get("meta_only") or "").strip() == "1"
            matched_rows: list[dict[str, Any]] = []
            if not meta_only:
                q_raw = str(filters.get("q") or filters.get("item_id") or "").strip().lower()
                q_tokens = [tok.strip() for tok in q_raw.split(",") if tok.strip()] if "," in q_raw else ([q_raw] if q_raw else [])
                std_f = str(filters.get("standard") or "").strip()
                dci_f = str(filters.get("dci") or "").strip()
                sp_f = str(filters.get("sp") or "").strip()
                tier_f = str(filters.get("source_tier") or "").strip()
                sub_f = str(filters.get("sub_source") or "").strip()
                disc_f = str(filters.get("discipline") or "").strip()
                pat_f = str(filters.get("pat") or "").strip()
                hops_f = str(filters.get("hops") or "").strip()

                for item in all_items:
                    if q_tokens:
                        iid_low = item.item_id.lower()
                        if not any(tok in iid_low for tok in q_tokens):
                            continue
                    if std_f and not sampler._item_matches_standard(item, std_f):
                        continue
                    if dci_f and item.dci_primary != dci_f:
                        continue
                    if sp_f and item.sp_primary != sp_f:
                        continue
                    if tier_f and item.source_tier != tier_f:
                        continue
                    if sub_f:
                        if sub_f == "exam_25":
                            if item.sub_source not in ("exam_25_only", "exam_25_with_guide"):
                                continue
                        elif item.sub_source != sub_f:
                            continue
                    if disc_f and item.discipline != disc_f:
                        continue
                    if pat_f and item.pat_6way != pat_f:
                        continue
                    if hops_f and str(item.hops) != hops_f:
                        continue

                    img_path = self.store.resolve_item_image(item.item_id, image_dirs)
                    has_image = bool(img_path and img_path.exists())
                    matched_rows.append(
                        {
                            "item_id": item.item_id,
                            "source_tier": item.source_tier,
                            "sub_source": item.sub_source,
                            "dataset": item.dataset,
                            "is_ai": False,
                            "answer_key": item.answer_key,
                            "canonical": core_store.sanitize_blind_canonical(item.canonical),
                            "has_image": has_image,
                            "image_url": f"/api/item-image/{item.item_id}" if has_image else None,
                            "meta": self._build_item_meta(item),
                        }
                    )

            hud, notifications = self._build_hud_and_notifications(settings)
            return {
                "items": matched_rows,
                "filtered_count": len(matched_rows),
                "total_count": len(all_items),
                "options": options,
                "hud": hud,
                "notifications": notifications,
            }

    def get_item_image_bytes(self, item_id: str) -> bytes:
        with self._lock:
            if item_id not in self.store.items:
                raise KeyError(f"Item not found: {item_id}")
            settings = core_store.load_settings(self.data_dir)
            img_path = self.store.resolve_item_image(
                item_id, settings.get("processed_image_dirs")
            )
            if img_path is None or not img_path.exists():
                raise FileNotFoundError("Image file not found on disk")
            return img_path.read_bytes()


def create_http_server(app: StudioApp, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, status: int, data: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> Any:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            if path in ("/", "/index.html"):
                index_file = app.web_dir / "index.html"
                if not index_file.exists():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "index.html not found"})
                    return
                self._send_bytes(HTTPStatus.OK, index_file.read_bytes(), "text/html; charset=utf-8")
                return

            if path == "/api/session/next":
                mode = (qs.get("mode") or [None])[0]
                dci = (qs.get("dci") or [None])[0]
                standard = (qs.get("standard") or [None])[0]
                sp = (qs.get("sp") or [None])[0]
                try:
                    data = app.create_next_session(
                        mode=mode,
                        dci_filter=dci,
                        standard_filter=standard,
                        sp_filter=sp,
                    )
                    self._send_json(HTTPStatus.OK, data)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except LookupError as exc:
                    self._send_json(
                        HTTPStatus.CONFLICT,
                        app.get_empty_queue_error_payload(str(exc), dci_filter=dci),
                    )
                return

            if path == "/api/session/open":
                sid = (qs.get("session_id") or [""])[0]
                slot = (qs.get("slot") or ["ALL"])[0]
                try:
                    data = app.open_active_card(sid, slot)
                    self._send_json(HTTPStatus.OK, data)
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                except KeyError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/leaderboard":
                self._send_json(HTTPStatus.OK, app.get_leaderboard())
                return

            if path == "/api/history":
                flat_filters = {k: (v[0] if v else "") for k, v in qs.items()}
                self._send_json(HTTPStatus.OK, app.get_history_list(flat_filters))
                return

            if path.startswith("/api/history/") or path.startswith("/api/reveal/"):
                prefix = "/api/history/" if path.startswith("/api/history/") else "/api/reveal/"
                sid = path.split(prefix, 1)[1].strip("/")
                try:
                    data = app.get_reveal(sid)
                    self._send_json(HTTPStatus.OK, data)
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                except KeyError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return

            if path == "/api/settings":
                self._send_json(HTTPStatus.OK, app.get_settings_payload())
                return

            if path == "/api/playbook":
                self._send_json(HTTPStatus.OK, app.get_playbook_payload())
                return

            if path == "/api/flagged":
                self._send_json(HTTPStatus.OK, app.get_flagged_payload())
                return

            if path == "/api/items/search":
                flat_filters = {k: (v[0] if v else "") for k, v in qs.items()}
                self._send_json(HTTPStatus.OK, app.search_past_items(flat_filters))
                return

            if path.startswith("/api/item-image/"):
                raw_id = unquote(path.split("/api/item-image/", 1)[1].strip("/"))
                if not raw_id or "/" in raw_id or "\\" in raw_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid item_id"})
                    return
                try:
                    img_bytes = app.get_item_image_bytes(raw_id)
                    self._send_bytes(HTTPStatus.OK, img_bytes, "image/png")
                except (KeyError, FileNotFoundError) as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return

            if path.startswith("/api/image/"):
                parts = path.split("/api/image/", 1)[1].strip("/").split("/")
                if len(parts) != 2:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid image path"})
                    return
                sid, slot = parts[0], parts[1].upper()
                try:
                    img_bytes = app.get_image_bytes(sid, slot)
                    self._send_bytes(HTTPStatus.OK, img_bytes, "image/png")
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                except (KeyError, FileNotFoundError) as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
            except (json.JSONDecodeError, ValueError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                return

            if path == "/api/session/submit":
                try:
                    data = app.submit_session(body)
                    self._send_json(HTTPStatus.OK, data)
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except PermissionError as exc:
                    self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                except KeyError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return

            if path == "/api/session/skip":
                try:
                    data = app.skip_session(body)
                    self._send_json(HTTPStatus.OK, data)
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except PermissionError as exc:
                    self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                except KeyError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return

            if path == "/api/session/resume":
                try:
                    data = app.resume_session(body)
                    self._send_json(HTTPStatus.OK, data)
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except PermissionError as exc:
                    self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                except KeyError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return

            if path == "/api/session/post-note":
                try:
                    data = app.add_post_note(body)
                    self._send_json(HTTPStatus.OK, data)
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                except KeyError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return

            if path == "/api/settings":
                try:
                    data = app.update_settings_payload(body)
                    self._send_json(HTTPStatus.OK, data)
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint: {path}"})

    class _StudioHTTPServer(ThreadingHTTPServer):
        # On Windows, SO_REUSEADDR lets a second server silently bind the same port while
        # an older stale server keeps receiving traffic. Disable it on Windows so port conflicts fail loudly.
        allow_reuse_address = os.name != "nt"

    return _StudioHTTPServer((host, port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Rank4 Studio Local Blind Evaluation Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--desktop", action="store_true", help="Launch as standalone pywebview desktop app")
    args = parser.parse_args()

    if args.desktop:
        from rank4_desktop import run_desktop_app

        run_desktop_app()
        return

    app = StudioApp()
    try:
        httpd = create_http_server(app, host=args.host, port=args.port)
    except OSError as exc:
        print(f"[warn] Port {args.port} unavailable ({exc}); falling back to an automatic free port.")
        httpd = create_http_server(app, host=args.host, port=0)
    actual_port = httpd.server_address[1]
    print(f"Rank4 Studio listening on http://{args.host}:{actual_port} (287 items loaded)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
