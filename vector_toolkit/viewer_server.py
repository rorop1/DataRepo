#!/usr/bin/env python3
"""Lightweight 4-item visual browser & seed extractor for vector_toolkit.

Reads directly from V4SearchEngine (unified_v4_287.db SSOT + slot sidecars),
serves original PNGs, canonical text, v4 direct metadata (no SP/DCI),
file-backed bookmarks shared across PC & mobile (Tailscale), and one-click
Vector Seed / metadata / standards copy.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import random
import sys
import threading
import time
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse
import uuid

TOOLKIT_DIR = Path(__file__).resolve().parent
DATA_ROOT = TOOLKIT_DIR.parent
if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

from vector_toolkit.canonical_item import to_blind_dict  # noqa: E402
from vector_toolkit.v4_search import (  # noqa: E402
    DEFAULT_DB_PATH,
    DEFAULT_RECIPES_PATH,
    DEFAULT_SLOT_CLUSTERS_PATH,
    SearchItem,
    V4SearchEngine,
    project_standard,
)

WEB_DIR = TOOLKIT_DIR / "viewer_web"
DEFAULT_STATE_PATH = TOOLKIT_DIR / "data" / "viewer_state.json"
LEGACY_BOOKMARKS_PATH = TOOLKIT_DIR / "data" / "bookmarks.json"
MAX_HISTORY_ENTRIES = 200
DEFAULT_PROCESSED_IMAGE_DIRS: tuple[Path, ...] = (
    DATA_ROOT / "corpus" / "datasets" / "kice2028_37" / "processed",
    DATA_ROOT / "corpus" / "datasets" / "mocks2022_250" / "processed",
)

VALID_ANSWER_MAP: dict[str, str] = {
    "1": "①",
    "2": "②",
    "3": "③",
    "4": "④",
    "5": "⑤",
    "①": "①",
    "②": "②",
    "③": "③",
    "④": "④",
    "⑤": "⑤",
}

PAT_LABELS_KO: dict[str, str] = {
    "direct_concept": "직접 개념",
    "entity_matching": "개체 매칭",
    "causal_mech": "인과·메커니즘",
    "data_trend": "자료 경향",
    "quant_calc": "정량 계산",
    "inquiry_design": "탐구 설계",
}

PRES_LABELS_KO: dict[str, str] = {
    "gnd_combo": "ㄱㄴㄷ 조합",
    "student_abc_combo": "학생 A/B/C",
    "other": "일반 선지",
}


def normalize_answer_key(raw_answer: Any) -> str:
    if raw_answer is None:
        return ""
    val = raw_answer
    if isinstance(raw_answer, str):
        s = raw_answer.strip()
        if not s:
            return ""
        if s.startswith("{") or s.startswith('"'):
            try:
                val = json.loads(s)
            except json.JSONDecodeError:
                val = s
        else:
            val = s
    if isinstance(val, dict):
        for k in ("answer", "correct_choice", "key"):
            if val.get(k) not in (None, ""):
                val = val[k]
                break
    s_val = str(val).strip()
    if s_val.endswith("번") and len(s_val) == 2:
        s_val = s_val[0]
    return VALID_ANSWER_MAP.get(s_val, s_val)


def infer_source_tier(dataset: str, sub_source: str, item_id: str) -> str:
    if dataset == "kice2028_37" or item_id.startswith("kice-"):
        return "KICE"
    if "고2" in sub_source or "-g2-" in item_id.lower():
        return "G2"
    return "G1"


def resolve_image_path(
    db_image_path: str | None,
    image_dirs: tuple[Path, ...] = DEFAULT_PROCESSED_IMAGE_DIRS,
) -> Path | None:
    if not db_image_path:
        return None
    cand = Path(db_image_path)
    if cand.is_absolute() and cand.exists():
        return cand
    for base in image_dirs:
        rel_cand = base / db_image_path
        if rel_cand.exists():
            return rel_cand
        name_cand = base / "images" / cand.name
        if name_cand.exists():
            return name_cand
    return None


def format_slot_label(item: SearchItem) -> str:
    parts: list[str] = []
    if item.page_num is not None:
        parts.append(f"P{item.page_num}")
    if item.q_num is not None:
        parts.append(f"Q{item.q_num:02d}")
    if item.score is not None:
        parts.append(f"{item.score:g}점")
    if not parts:
        return ""
    prefix = "~" if item.slot_source == "estimated" else ""
    return prefix + " ".join(parts)


def save_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        tmp.write_text(text, encoding="utf-8")
        last_err: OSError | None = None
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.02 * (attempt + 1))
        if last_err is not None:
            raise last_err
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


class ViewerApp:
    """Thread-safe backend state for the vector_toolkit visual browser."""

    def __init__(
        self,
        *,
        db_path: Path = DEFAULT_DB_PATH,
        recipes_path: Path = DEFAULT_RECIPES_PATH,
        slot_clusters_path: Path | None = DEFAULT_SLOT_CLUSTERS_PATH,
        state_path: Path | None = None,
        bookmarks_path: Path | None = None,
        image_dirs: tuple[Path, ...] = DEFAULT_PROCESSED_IMAGE_DIRS,
    ) -> None:
        self.engine = V4SearchEngine(
            db_path=db_path,
            recipes_path=recipes_path,
            slot_clusters_path=slot_clusters_path,
        )
        # Allow bookmarks_path alias for backward compatibility in tests
        self.state_path = Path(state_path or bookmarks_path or DEFAULT_STATE_PATH)
        self.image_dirs = tuple(Path(d) for d in image_dirs)
        self._lock = threading.RLock()
        self._bookmarks: list[str] = []
        self._decks: dict[str, dict[str, Any]] = {}
        self._history: list[dict[str, Any]] = []
        self._load_state()

        self._image_paths: dict[str, Path | None] = {}
        self._item_records: dict[str, dict[str, Any]] = {}
        self._search_blobs: dict[str, str] = {}
        self._build_item_cache()

    def _load_state(self) -> None:
        src_path = self.state_path
        if not src_path.exists() and src_path == DEFAULT_STATE_PATH and LEGACY_BOOKMARKS_PATH.exists():
            src_path = LEGACY_BOOKMARKS_PATH
        if not src_path.exists():
            return
        try:
            data = json.loads(src_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return
            raw_bm = data.get("bookmarks", [])
            if isinstance(raw_bm, list):
                out_bm: list[str] = []
                for iid in raw_bm:
                    s = str(iid).strip()
                    if s and s in self.engine.items and s not in out_bm:
                        out_bm.append(s)
                self._bookmarks = out_bm
            raw_decks = data.get("decks", {})
            if isinstance(raw_decks, dict):
                cleaned_decks: dict[str, dict[str, Any]] = {}
                for fkey, entry in raw_decks.items():
                    if not isinstance(entry, dict):
                        continue
                    seen = [str(x) for x in (entry.get("seen_ids") or []) if str(x) in self.engine.items]
                    recent = [str(x) for x in (entry.get("recent_ids") or []) if str(x) in self.engine.items]
                    roles = entry.get("recent_roles") if isinstance(entry.get("recent_roles"), dict) else {}
                    sims = entry.get("recent_sims") if isinstance(entry.get("recent_sims"), dict) else {}
                    rnd = int(entry.get("round") or 1)
                    cleaned_decks[str(fkey)] = {
                        "round": max(1, rnd),
                        "seen_ids": seen,
                        "recent_ids": recent,
                        "recent_roles": roles,
                        "recent_sims": sims,
                    }
                self._decks = cleaned_decks
            raw_hist = data.get("history", [])
            if isinstance(raw_hist, list):
                cleaned_hist: list[dict[str, Any]] = []
                for h in raw_hist[-MAX_HISTORY_ENTRIES:]:
                    if not isinstance(h, dict):
                        continue
                    iids = [str(x) for x in (h.get("item_ids") or []) if str(x) in self.engine.items]
                    if not iids:
                        continue
                    cleaned_hist.append(
                        {
                            "id": str(h.get("id") or uuid.uuid4().hex[:10]),
                            "ts": str(h.get("ts") or ""),
                            "filters": h.get("filters") if isinstance(h.get("filters"), dict) else {},
                            "filter_summary": str(h.get("filter_summary") or "전체"),
                            "preset": str(h.get("preset") or "balanced"),
                            "round": max(1, int(h.get("round") or 1)),
                            "seen_count": int(h.get("seen_count") or len(iids)),
                            "pool_total": int(h.get("pool_total") or len(iids)),
                            "item_ids": iids,
                            "roles": h.get("roles") if isinstance(h.get("roles"), dict) else {},
                            "sims": h.get("sims") if isinstance(h.get("sims"), dict) else {},
                        }
                    )
                self._history = cleaned_hist
        except Exception:
            self._bookmarks = []
            self._decks = {}
            self._history = []

    def _save_state(self) -> None:
        save_json_atomic(
            self.state_path,
            {
                "bookmarks": list(self._bookmarks),
                "decks": self._decks,
                "history": list(self._history[-MAX_HISTORY_ENTRIES:]),
            },
        )

    @staticmethod
    def _summarize_filters(filters: dict[str, Any] | None) -> str:
        flt = filters or {}
        parts: list[str] = []
        if flt.get("bookmarked_only"):
            parts.append("★북마크")
        if flt.get("standard"):
            parts.append(str(flt["standard"]).replace("10통과", ""))
        if flt.get("domain"):
            parts.append(str(flt["domain"]))
        if flt.get("source"):
            parts.append(str(flt["source"]))
        if flt.get("pat"):
            p = str(flt["pat"])
            parts.append(PAT_LABELS_KO.get(p, p))
        if flt.get("hops"):
            parts.append(f"{flt['hops']}홉")
        if flt.get("b_tag"):
            parts.append(str(flt["b_tag"]))
        if flt.get("q"):
            parts.append(f'"{str(flt["q"]).strip()}"')
        return " · ".join(parts) if parts else "전체"

    @staticmethod
    def _filter_key(filters: dict[str, Any] | None) -> str:
        flt = filters or {}
        norm = {
            "standard": str(flt.get("standard") or "").strip(),
            "domain": str(flt.get("domain") or "").strip(),
            "source": str(flt.get("source") or "").strip(),
            "pat": str(flt.get("pat") or "").strip(),
            "hops": str(flt.get("hops") or "").strip(),
            "b_tag": str(flt.get("b_tag") or "").strip(),
            "bookmarked_only": bool(flt.get("bookmarked_only")),
            "q": str(flt.get("q") or "").strip().lower(),
        }
        return json.dumps(norm, ensure_ascii=False, sort_keys=True)

    def _build_item_cache(self) -> None:
        for iid, item in self.engine.items.items():
            img_path = resolve_image_path(item.image_path, self.image_dirs)
            self._image_paths[iid] = img_path

            canon_raw = to_blind_dict(item.question_json)
            canonical = {
                "stem": str(canon_raw.get("stem") or "").strip(),
                "stimulus": [str(x) for x in (canon_raw.get("stimulus") or []) if str(x or "").strip()],
                "figure_specs": [str(x) for x in (canon_raw.get("figure_specs") or []) if str(x or "").strip()],
                "bogi": [str(x) for x in (canon_raw.get("bogi") or []) if str(x or "").strip()],
                "choices": [str(x) for x in (canon_raw.get("choices") or []) if str(x or "").strip()],
            }

            source_tier = infer_source_tier(item.dataset, item.sub_source, iid)
            slot_label = format_slot_label(item)
            ans_key = normalize_answer_key(item.answer_json)

            rec = {
                "item_id": iid,
                "source_tier": source_tier,
                "dataset": item.dataset,
                "sub_source": item.sub_source,
                "exam_id": item.exam_id,
                "q_num": item.q_num,
                "score": item.score,
                "page_num": item.page_num,
                "slot_source": item.slot_source,
                "slot_label": slot_label,
                "has_image": img_path is not None,
                "image_url": f"/api/image/{iid}" if img_path is not None else "",
                "answer_key": ans_key,
                "intent": item.intent or "",
                "explanation": item.explanation or "",
                "canonical": canonical,
                "meta": {
                    "domain": item.domain,
                    "domain_num": item.domain_num,
                    "primary_standard": item.primary_standard,
                    "secondary_standards": list(item.secondary_standards),
                    "all_standards": list(item.all_standards),
                    "hops": item.hops,
                    "pat_6way": item.pat_6way,
                    "pat_label_ko": PAT_LABELS_KO.get(item.pat_6way, item.pat_6way),
                    "b_tags": list(item.b_tags),
                    "cross_panel_link": item.cross_panel_link,
                    "hidden_masking": item.hidden_masking,
                    "error_rate": item.error_rate,
                    "presentation_type": item.presentation_type,
                    "presentation_label_ko": PRES_LABELS_KO.get(item.presentation_type or "", ""),
                },
            }
            self._item_records[iid] = rec

            blob_parts = [
                iid,
                item.sub_source,
                item.domain,
                item.primary_standard,
                " ".join(item.secondary_standards),
                item.pat_6way,
                PAT_LABELS_KO.get(item.pat_6way, ""),
                " ".join(item.b_tags),
                canonical["stem"],
                " ".join(canonical["stimulus"]),
                " ".join(canonical["bogi"]),
                " ".join(canonical["choices"]),
            ]
            self._search_blobs[iid] = " ".join(blob_parts).lower()

    def get_bookmarks(self) -> list[str]:
        with self._lock:
            return list(self._bookmarks)

    def toggle_bookmark(self, item_id: str) -> dict[str, Any]:
        iid = str(item_id or "").strip()
        if iid not in self.engine.items:
            raise KeyError(f"Unknown item_id: {iid}")
        with self._lock:
            if iid in self._bookmarks:
                self._bookmarks.remove(iid)
                bookmarked = False
            else:
                self._bookmarks.append(iid)
                bookmarked = True
            self._save_state()
            return {
                "item_id": iid,
                "bookmarked": bookmarked,
                "bookmarks": list(self._bookmarks),
            }

    def clear_bookmarks(self) -> dict[str, Any]:
        with self._lock:
            self._bookmarks = []
            self._save_state()
            return {"bookmarks": []}

    def get_image_path(self, item_id: str) -> Path | None:
        return self._image_paths.get(item_id)

    def get_health(self) -> dict[str, Any]:
        return {
            "ok": True,
            "total_items": len(self._item_records),
            "bookmark_count": len(self.get_bookmarks()),
        }

    def get_meta(self) -> dict[str, Any]:
        std_counts: dict[str, int] = {}
        domain_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}
        pat_counts: dict[str, int] = {}
        hops_counts: dict[int, int] = {}
        b_tag_counts: dict[str, int] = {}

        for rec in self._item_records.values():
            m = rec["meta"]
            for sid in m["all_standards"]:
                std_counts[sid] = std_counts.get(sid, 0) + 1
            dom = m["domain"]
            if dom:
                domain_counts[dom] = domain_counts.get(dom, 0) + 1
            st = rec["source_tier"]
            source_counts[st] = source_counts.get(st, 0) + 1
            pat = m["pat_6way"]
            if pat:
                pat_counts[pat] = pat_counts.get(pat, 0) + 1
            hp = int(m["hops"])
            hops_counts[hp] = hops_counts.get(hp, 0) + 1
            for bt in m["b_tags"]:
                b_tag_counts[bt] = b_tag_counts.get(bt, 0) + 1

        standards_opts = []
        for sid in sorted(self.engine.standards.keys()):
            s_obj = self.engine.standards[sid]
            domain = str(s_obj.get("domain") or "").strip()
            ring = s_obj.get("ring_concepts") or {}
            kws = [
                str(c.get("term") or "").strip()
                for c in (ring.get("core_concepts") or [])[:2]
                if isinstance(c, dict) and str(c.get("term") or "").strip()
            ]
            short_id = sid.replace("10통과", "")
            cnt = std_counts.get(sid, 0)
            kw_str = f" · {'/'.join(kws)}" if kws else ""
            label = f"{short_id} {domain}{kw_str}" if domain else sid
            standards_opts.append(
                {
                    "id": sid,
                    "short_id": short_id,
                    "domain": domain,
                    "keywords": kws,
                    "label": label,
                    "standard_text": str(s_obj.get("standard_text") or "").strip(),
                    "count": cnt,
                }
            )

        domain_opts = [
            {"id": d, "label": d, "count": c}
            for d, c in sorted(domain_counts.items())
        ]
        source_opts = [
            {"id": code, "label": label, "count": source_counts.get(code, 0)}
            for code, label in [("KICE", "평가원 (KICE)"), ("G2", "고2 학평"), ("G1", "고1 학평")]
        ]
        pat_opts = [
            {"id": p, "label": f"{PAT_LABELS_KO.get(p, p)} ({p})", "count": c}
            for p, c in sorted(pat_counts.items())
        ]
        hops_opts = [
            {"id": str(h), "label": f"{h}홉", "count": hops_counts.get(h, 0)}
            for h in sorted(hops_counts.keys())
        ]
        b_tag_opts = [
            {"id": bt, "label": bt, "count": c}
            for bt, c in sorted(b_tag_counts.items())
        ]

        return {
            "total_items": len(self._item_records),
            "bookmarks": self.get_bookmarks(),
            "history_total": len(self._history),
            "standards": standards_opts,
            "domains": domain_opts,
            "sources": source_opts,
            "pats": pat_opts,
            "hops": hops_opts,
            "b_tags": b_tag_opts,
        }

    def list_items(
        self,
        *,
        standard: str = "",
        domain: str = "",
        source: str = "",
        pat: str = "",
        hops: str = "",
        b_tag: str = "",
        bookmarked_only: bool = False,
        q: str = "",
    ) -> dict[str, Any]:
        bm_list = self.get_bookmarks()
        bm_set = set(bm_list)
        q_norm = q.strip().lower()
        hops_int: int | None = None
        if hops.strip():
            try:
                hops_int = int(hops.strip())
            except ValueError:
                hops_int = None

        matched: list[dict[str, Any]] = []
        for iid, rec in self._item_records.items():
            if bookmarked_only and iid not in bm_set:
                continue
            m = rec["meta"]
            if standard and standard not in m["all_standards"]:
                continue
            if domain and m["domain"] != domain:
                continue
            if source and rec["source_tier"] != source:
                continue
            if pat and m["pat_6way"] != pat:
                continue
            if hops_int is not None and int(m["hops"]) != hops_int:
                continue
            if b_tag and b_tag not in m["b_tags"]:
                continue
            if q_norm and q_norm not in self._search_blobs[iid]:
                continue
            out = dict(rec)
            out["bookmarked"] = iid in bm_set
            matched.append(out)

        return {
            "total": len(matched),
            "total_all": len(self._item_records),
            "bookmarks": bm_list,
            "items": matched,
        }

    def _hydrate_history_entry(self, idx: int) -> dict[str, Any]:
        with self._lock:
            total = len(self._history)
            if total == 0:
                raise IndexError("History is empty")
            if idx < 0 or idx >= total:
                raise IndexError(f"History index out of range: {idx} (total={total})")
            entry = self._history[idx]
            bm_list = list(self._bookmarks)
            bm_set = set(bm_list)

        roles = entry.get("roles") or {}
        sims = entry.get("sims") or {}
        items: list[dict[str, Any]] = []
        for iid in entry.get("item_ids") or []:
            rec = self._item_records.get(iid)
            if not rec:
                continue
            item_out = dict(rec)
            item_out["bookmarked"] = iid in bm_set
            item_out["deck_role"] = roles.get(iid) or "anchor"
            item_out["deck_sim"] = sims.get(iid)
            items.append(item_out)

        return {
            "index": idx,
            "total": total,
            "is_latest": idx == total - 1,
            "id": entry["id"],
            "ts": entry["ts"],
            "filters": entry.get("filters") or {},
            "filter_summary": entry.get("filter_summary") or "전체",
            "preset": entry.get("preset") or "balanced",
            "round": int(entry.get("round") or 1),
            "seen_count": int(entry.get("seen_count") or len(items)),
            "pool_total": int(entry.get("pool_total") or len(items)),
            "items": items,
            "bookmarks": bm_list,
        }

    def list_history(self) -> dict[str, Any]:
        with self._lock:
            bm_set = set(self._bookmarks)
            total = len(self._history)
            entries: list[dict[str, Any]] = []
            for idx, entry in enumerate(self._history):
                iids = entry.get("item_ids") or []
                entries.append(
                    {
                        "index": idx,
                        "id": entry["id"],
                        "ts": entry["ts"],
                        "filter_summary": entry.get("filter_summary") or "전체",
                        "preset": entry.get("preset") or "balanced",
                        "round": int(entry.get("round") or 1),
                        "seen_count": int(entry.get("seen_count") or len(iids)),
                        "pool_total": int(entry.get("pool_total") or len(iids)),
                        "item_ids": list(iids),
                        "bookmarked_ids": [iid for iid in iids if iid in bm_set],
                    }
                )
        return {"total": total, "entries": entries}

    def get_history_entry(self, index: int) -> dict[str, Any]:
        return self._hydrate_history_entry(index)

    def clear_history(self) -> dict[str, Any]:
        with self._lock:
            self._history = []
            self._save_state()
        return {"ok": True, "total": 0}

    def reset_deck(self, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        fkey = self._filter_key(filters)
        with self._lock:
            self._decks.pop(fkey, None)
            self._save_state()
        return {"ok": True, "round": 1, "seen_count": 0}

    def draw_deck_batch(
        self,
        *,
        filters: dict[str, Any] | None = None,
        preset: str = "balanced",
        seen_ids: list[str] | None = None,
        recent_ids: list[str] | None = None,
        count: int = 4,
        resume: bool = False,
    ) -> dict[str, Any]:
        flt = filters or {}
        pool_res = self.list_items(
            standard=str(flt.get("standard") or ""),
            domain=str(flt.get("domain") or ""),
            source=str(flt.get("source") or ""),
            pat=str(flt.get("pat") or ""),
            hops=str(flt.get("hops") or ""),
            b_tag=str(flt.get("b_tag") or ""),
            bookmarked_only=bool(flt.get("bookmarked_only")),
            q=str(flt.get("q") or ""),
        )
        pool: list[dict[str, Any]] = pool_res["items"]
        pool_total = len(pool)
        preset_name = preset if preset in self.engine.presets else "balanced"
        if pool_total == 0:
            return {
                "items": [],
                "pool_total": 0,
                "seen_count": 0,
                "round": 1,
                "round_reset": False,
                "preset": preset_name,
                "bookmarks": pool_res["bookmarks"],
            }

        pool_by_id = {it["item_id"]: it for it in pool}
        fkey = self._filter_key(flt)

        with self._lock:
            deck_state = self._decks.get(fkey) or {
                "round": 1,
                "seen_ids": [],
                "recent_ids": [],
                "recent_roles": {},
                "recent_sims": {},
            }
            saved_round = max(1, int(deck_state.get("round") or 1))
            saved_seen = [x for x in (deck_state.get("seen_ids") or []) if x in pool_by_id]
            saved_recent = [x for x in (deck_state.get("recent_ids") or []) if x in pool_by_id]

            # Resume last viewed batch without advancing seen_ids (on page reload / mobile sync)
            if resume and saved_recent:
                roles = deck_state.get("recent_roles") or {}
                sims = deck_state.get("recent_sims") or {}
                out_items = []
                for iid in saved_recent:
                    item_out = dict(pool_by_id[iid])
                    item_out["deck_role"] = roles.get(iid) or "anchor"
                    item_out["deck_sim"] = sims.get(iid)
                    out_items.append(item_out)
                return {
                    "items": out_items,
                    "pool_total": pool_total,
                    "seen_count": min(len(set(saved_seen)), pool_total),
                    "round": saved_round,
                    "round_reset": False,
                    "preset": preset_name,
                    "bookmarks": pool_res["bookmarks"],
                    "history_index": len(self._history) - 1 if self._history else -1,
                    "history_total": len(self._history),
                }

            effective_seen = (
                [str(x) for x in seen_ids if str(x) in pool_by_id]
                if seen_ids is not None
                else saved_seen
            )
            effective_recent = (
                [str(x) for x in recent_ids if str(x) in pool_by_id]
                if recent_ids is not None
                else saved_recent
            )

            seen_set = set(effective_seen)
            recent_set = set(effective_recent)

            unseen = [it for it in pool if it["item_id"] not in seen_set]
            round_reset = False
            if not unseen:
                round_reset = True
                saved_round += 1
                seen_set = set()
                unseen = list(pool)

            unseen_non_recent = [it for it in unseen if it["item_id"] not in recent_set]
            anchor_candidates = unseen_non_recent if unseen_non_recent else unseen
            anchor = random.choice(anchor_candidates)
            anchor_id = anchor["item_id"]

            _, _, hits = self.engine.search_neighbors(
                seed_ids=[anchor_id],
                preset=preset_name,
                top_k=len(self.engine.items),
            )
            sim_map: dict[str, dict[str, float | None]] = {}
            for h in hits:
                iid = h.item.item_id
                if iid in pool_by_id:
                    sim_map[iid] = {
                        "all": round(float(h.sim_all), 3),
                        "a": round(float(h.sim_a), 3) if h.sim_a is not None else None,
                        "b": round(float(h.sim_b), 3) if h.sim_b is not None else None,
                        "c": round(float(h.sim_c), 3) if h.sim_c is not None else None,
                    }

            remaining = [it for it in pool if it["item_id"] != anchor_id]
            target = min(max(1, int(count)), pool_total)

            selected: list[tuple[dict[str, Any], str, dict[str, float | None] | None]] = [
                (anchor, "anchor", None)
            ]
            chosen_ids: set[str] = {anchor_id}

            # Pick 2 closest partners (3 similar total: anchor + 2 similar)
            sim_slots = min(2, max(0, target - 1))
            if remaining and sim_slots > 0:
                ranked_sim = sorted(
                    remaining,
                    key=lambda it: (
                        0 if it["item_id"] not in seen_set else 1,
                        0 if it["item_id"] not in recent_set else 1,
                        -(sim_map.get(it["item_id"], {}).get("all") or 0.0),
                        random.random(),
                    ),
                )
                for cand in ranked_sim[:sim_slots]:
                    cid = cand["item_id"]
                    selected.append((cand, "similar", sim_map.get(cid)))
                    chosen_ids.add(cid)

            # Pick 1 wildcard (farthest from anchor in balanced space, strictly within filtered pool)
            if len(selected) < target:
                leftover = [it for it in remaining if it["item_id"] not in chosen_ids]
                if leftover:
                    ranked_wild = sorted(
                        leftover,
                        key=lambda it: (
                            0 if it["item_id"] not in seen_set else 1,
                            0 if it["item_id"] not in recent_set else 1,
                            (sim_map.get(it["item_id"], {}).get("all") or 0.0),
                            random.random(),
                        ),
                    )
                    wc = ranked_wild[0]
                    selected.append((wc, "wildcard", sim_map.get(wc["item_id"])))
                    chosen_ids.add(wc["item_id"])

            out_items: list[dict[str, Any]] = []
            new_recent_ids: list[str] = []
            new_roles: dict[str, str] = {}
            new_sims: dict[str, dict[str, float | None] | None] = {}
            for rec, role, sim_info in selected:
                iid = rec["item_id"]
                seen_set.add(iid)
                new_recent_ids.append(iid)
                new_roles[iid] = role
                new_sims[iid] = sim_info
                item_out = dict(rec)
                item_out["deck_role"] = role
                item_out["deck_sim"] = sim_info
                out_items.append(item_out)

            self._decks[fkey] = {
                "round": saved_round,
                "seen_ids": sorted(seen_set),
                "recent_ids": new_recent_ids,
                "recent_roles": new_roles,
                "recent_sims": new_sims,
            }
            seen_count_now = min(len(seen_set), pool_total)
            hist_entry = {
                "id": f"h_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}",
                "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "filters": dict(flt),
                "filter_summary": self._summarize_filters(flt),
                "preset": preset_name,
                "round": saved_round,
                "seen_count": seen_count_now,
                "pool_total": pool_total,
                "item_ids": new_recent_ids,
                "roles": new_roles,
                "sims": new_sims,
            }
            self._history.append(hist_entry)
            if len(self._history) > MAX_HISTORY_ENTRIES:
                self._history = self._history[-MAX_HISTORY_ENTRIES:]
            self._save_state()

            return {
                "items": out_items,
                "pool_total": pool_total,
                "seen_count": seen_count_now,
                "round": saved_round,
                "round_reset": round_reset,
                "preset": preset_name,
                "bookmarks": pool_res["bookmarks"],
                "history_index": len(self._history) - 1,
                "history_total": len(self._history),
            }

    def get_standards_payload(self, ids: list[str] | None = None) -> dict[str, Any]:
        target_ids = ids if ids else sorted(self.engine.standards.keys())
        out: dict[str, Any] = {}
        for raw in target_ids:
            sid = raw.strip()
            if not sid:
                continue
            if sid not in self.engine.standards:
                pref = f"10통과{sid}"
                if pref in self.engine.standards:
                    sid = pref
                else:
                    continue
            std_obj = self.engine.standards[sid]
            out[sid] = {
                "generate": project_standard(std_obj, "generate"),
                "audit": project_standard(std_obj, "audit"),
            }
        return {"standards": out}


class ReusableBlockedHTTPServer(ThreadingHTTPServer):
    """Avoid Windows SO_REUSEADDR stale-server hijack on port 8765."""

    allow_reuse_address = os.name != "nt"
    daemon_threads = True


def make_handler(app: ViewerApp, web_dir: Path = WEB_DIR) -> type[BaseHTTPRequestHandler]:
    index_path = web_dir / "index.html"

    class ViewerHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, status: int, body: bytes, content_type: str, cache_control: str = "no-store") -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache_control)
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            obj = json.loads(raw.decode("utf-8"))
            return obj if isinstance(obj, dict) else {}

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            if path in ("/", "/index.html"):
                if not index_path.exists():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "index.html not found"})
                    return
                self._send_bytes(
                    HTTPStatus.OK,
                    index_path.read_bytes(),
                    "text/html; charset=utf-8",
                    cache_control="no-cache",
                )
                return

            if path == "/api/health":
                self._send_json(HTTPStatus.OK, app.get_health())
                return

            if path == "/api/meta":
                self._send_json(HTTPStatus.OK, app.get_meta())
                return

            if path == "/api/items":
                bm_flag = ((qs.get("bookmarked_only") or [""])[0]).strip().lower() in ("1", "true", "yes")
                res = app.list_items(
                    standard=(qs.get("standard") or [""])[0].strip(),
                    domain=(qs.get("domain") or [""])[0].strip(),
                    source=(qs.get("source") or [""])[0].strip(),
                    pat=(qs.get("pat") or [""])[0].strip(),
                    hops=(qs.get("hops") or [""])[0].strip(),
                    b_tag=(qs.get("b_tag") or [""])[0].strip(),
                    bookmarked_only=bm_flag,
                    q=(qs.get("q") or [""])[0],
                )
                self._send_json(HTTPStatus.OK, res)
                return

            if path == "/api/standards":
                raw_ids = (qs.get("ids") or [""])[0]
                ids = [x.strip() for x in raw_ids.split(",") if x.strip()] if raw_ids else None
                self._send_json(HTTPStatus.OK, app.get_standards_payload(ids))
                return

            if path == "/api/history":
                self._send_json(HTTPStatus.OK, app.list_history())
                return

            if path == "/api/history/entry":
                try:
                    raw_idx = (qs.get("index") or [""])[0].strip()
                    idx = int(raw_idx)
                    self._send_json(HTTPStatus.OK, app.get_history_entry(idx))
                except (ValueError, IndexError) as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return

            if path.startswith("/api/image/"):
                item_id = unquote(path[len("/api/image/"):]).strip()
                img_path = app.get_image_path(item_id)
                if img_path is None or not img_path.exists():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Image not found for {item_id}"})
                    return
                ctype = mimetypes.guess_type(str(img_path))[0] or "image/png"
                self._send_bytes(
                    HTTPStatus.OK,
                    img_path.read_bytes(),
                    ctype,
                    cache_control="public, max-age=86400",
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/bookmarks/toggle":
                try:
                    body = self._read_json_body()
                    res = app.toggle_bookmark(str(body.get("item_id") or ""))
                    self._send_json(HTTPStatus.OK, res)
                except KeyError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/bookmarks/clear":
                self._read_json_body()
                self._send_json(HTTPStatus.OK, app.clear_bookmarks())
                return

            if path == "/api/deck/next":
                try:
                    body = self._read_json_body()
                    res = app.draw_deck_batch(
                        filters=body.get("filters") if isinstance(body.get("filters"), dict) else {},
                        preset=str(body.get("preset") or "balanced"),
                        seen_ids=body.get("seen_ids") if isinstance(body.get("seen_ids"), list) else None,
                        recent_ids=body.get("recent_ids") if isinstance(body.get("recent_ids"), list) else None,
                        count=int(body.get("count") or 4),
                        resume=bool(body.get("resume")),
                    )
                    self._send_json(HTTPStatus.OK, res)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/deck/reset":
                try:
                    body = self._read_json_body()
                    res = app.reset_deck(
                        filters=body.get("filters") if isinstance(body.get("filters"), dict) else {},
                    )
                    self._send_json(HTTPStatus.OK, res)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/history/clear":
                self._read_json_body()
                self._send_json(HTTPStatus.OK, app.clear_history())
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})

    return ViewerHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    app: ViewerApp | None = None,
) -> ReusableBlockedHTTPServer:
    viewer_app = app or ViewerApp()
    handler = make_handler(viewer_app)
    return ReusableBlockedHTTPServer((host, port), handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vector Toolkit 4-item Visual Browser Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)

    server = create_server(host=args.host, port=args.port)
    print(f"Vector Toolkit Viewer running at http://{args.host}:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
