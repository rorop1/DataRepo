#!/usr/bin/env python3
"""Stage A V3 Context Packager CLI (SPEC.md V3 — Vector-Native Closed-Loop HITL).

Features:
  - 3 target modes: refine (dense anchor), cross (Dual-Donor white-space), bridge (fusion/boundary)
  - 4 Anti-G1-Bias rules:
      1) Anchor Override (KICE -> G2 -> G1 closest to SP centroid)
      2) Tiered Donor Reranking (kice=1.20, g2=1.08, g1=0.95)
      3) Weighted Effective Density (3*kice + 2*g2 + 1*g1)
      4) Auto cross-pollination fallback for G1-only cells
  - Timing-split & role-split outputs:
      - generator_context.json (Stage B1/B2 Generator only; zero audit_guards)
      - auditor_context.json   (B1 Critic / Human Gate; SP centroid + Goldilocks baseline + guards)
      - context_slices/b1_scope_1to4.md        (Lossless flattened 1~4 for B1)
      - context_slices/b2_core_propositions.md (Core propositions + quant ceiling for B2)
      - context_slices/audit_guards_5.md       (Section 5 guards for Critic/Gate)
      - human_brief.md                         (1-page HITL #1 brief with 2-3 Recipe Cards)

Reads all source assets under C:\\Data strictly Read-Only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

STAGE_A_DIR = Path(__file__).resolve().parent
DATA_ROOT = STAGE_A_DIR.parent
if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

from vector_toolkit.abc_query import VectorToolkit, dot  # noqa: E402

STANDARDS_ENRICHED_PATH = DATA_ROOT / "02_curriculum" / "standards" / "standards_enriched.json"
STANDARDS_TIERED_PATH = DATA_ROOT / "standards_distill" / "standards_tiered_31_llm_refined.json"
V3_DB_PATH = DATA_ROOT / "01_datasets" / "vectors" / "v3" / "unified_v3_287.db"

TIER_BOOST: dict[str, float] = {"kice": 1.20, "g2": 1.08, "g1": 0.95}
HIGH_VALUE_CROSS_COLS: list[str] = ["SP_08", "SP_07", "SP_04", "SP_10", "SP_01", "SP_11", "SP_03"]

# Map Block B' tags to visual_kind keywords used in consensus_semi_verbs
B_TAG_TO_VISUAL_KINDS: dict[str, set[str]] = {
    "b_table": {"table"},
    "b_graph": {"graph", "scale_axis"},
    "b_exp_setup": {"photo", "diagram", "table"},
    "b_model_spatial": {"diagram", "scale_axis"},
    "b_process_schema": {"timeline", "diagram", "flowchart"},
    "b_photo_illust": {"photo"},
    "b_text_narrative": {"text", "dialogue"},
}


def source_tier(item_id: str) -> str:
    if item_id.startswith("kice-"):
        return "kice"
    if "-g2-" in item_id:
        return "g2"
    if "-g1-" in item_id:
        return "g1"
    return "g1"


def weighted_density(item_ids: list[str]) -> int:
    weights = {"kice": 3, "g2": 2, "g1": 1}
    return sum(weights[source_tier(i)] for i in item_ids)


def tier_counts(item_ids: list[str]) -> dict[str, int]:
    c = {"kice": 0, "g2": 0, "g1": 0}
    for i in item_ids:
        c[source_tier(i)] += 1
    return c


def normalize_std_id(raw: str) -> str:
    s = raw.strip().strip("[]")
    if s.startswith("10통과"):
        return s
    return f"10통과{s}"


def short_std_id(raw: str) -> str:
    s = raw.strip().strip("[]")
    return s[4:] if s.startswith("10통과") else s


def safe_json_loads(val: str | None) -> Any:
    if not val:
        return None
    try:
        return json.loads(val)
    except Exception:
        return val


class StageAPackagerV3:
    def __init__(self, data_root: Path = DATA_ROOT, standards_source: str = "tiered") -> None:
        self.data_root = Path(data_root)
        self.tk = VectorToolkit(data_root=self.data_root)

        tiered_path = self.data_root / "standards_distill" / "standards_tiered_31_llm_refined.json"
        enriched_path = self.data_root / "02_curriculum" / "standards" / "standards_enriched.json"
        if standards_source == "tiered" and tiered_path.exists():
            src_path = tiered_path
            self.standards_source = "tiered_31_llm_refined"
        else:
            src_path = enriched_path
            self.standards_source = "enriched"

        se_list = json.loads(src_path.read_text(encoding="utf-8"))
        self.standards_by_id: dict[str, dict[str, Any]] = {
            normalize_std_id(entry["id"]): entry for entry in se_list
        }

        self.db_items: dict[str, dict[str, Any]] = self._load_db_questions()

    def _load_db_questions(self) -> dict[str, dict[str, Any]]:
        con = sqlite3.connect(f"file:{V3_DB_PATH}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        rows = con.execute(
            """
            SELECT id, dataset, sub_source, exam_id, q_num, score,
                   raw_text, question_json, answer_json, intent, explanation
            FROM questions
            """
        ).fetchall()
        con.close()
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            out[r["id"]] = {
                "id": r["id"],
                "dataset": r["dataset"],
                "exam_id": r["exam_id"],
                "q_num": r["q_num"],
                "score": r["score"],
                "raw_text": r["raw_text"] or "",
                "question_json": safe_json_loads(r["question_json"]),
                "answer": safe_json_loads(r["answer_json"]),
                "intent": r["intent"] or "",
                "explanation": r["explanation"] or "",
            }
        return out

    def resolve_row_for_standard(self, std_id: str) -> str:
        short = short_std_id(std_id)
        best_row = None
        best_cnt = -1
        for row_id, rmeta in self.tk.matrix["row_meta"].items():
            for s, cnt in rmeta.get("top_stds", []):
                if short_std_id(s) == short and cnt > best_cnt:
                    best_cnt = cnt
                    best_row = row_id
        if best_row is None:
            raise KeyError(f"No Block A row found containing standard '{std_id}'")
        return best_row

    def item_preview_text(self, item_id: str, max_len: int = 240) -> str:
        db = self.db_items.get(item_id, {})
        txt = db.get("raw_text") or ""
        if not txt and isinstance(db.get("question_json"), dict):
            txt = db["question_json"].get("stem") or ""
        flat = " ".join(txt.split())
        return flat[:max_len] + ("..." if len(flat) > max_len else "")

    def build_full_item_card(self, item_id: str, role: str = "donor") -> dict[str, Any]:
        it = self.tk.items[item_id]
        sp_item = self.tk.sp_clusters["items"][item_id]
        db = self.db_items.get(item_id, {})
        card: dict[str, Any] = {
            "id": item_id,
            "role": role,
            "source_tier": source_tier(item_id),
            "dataset": it["dataset"],
            "exam_id": db.get("exam_id"),
            "q_num": db.get("q_num"),
            "score": db.get("score"),
            "primary_standard": normalize_std_id(it["primary_standard"]),
            "dci_row": sp_item["dci_primary"],
            "sp_col": sp_item["primary"],
            "sim_primary": sp_item["sim_primary"],
            "secondary_hint": sp_item["secondary_hint"],
            "v3_19d": {
                "pat_6way": it["pat_6way"],
                "hops": it["hops"],
                "b_tags": it["b_tags"],
                "b_multi_panel": it["b_multi_panel"],
                "cross_panel_link": it["cross_panel_link"],
                "hidden_masking": it["hidden_masking"],
            },
            "question_json": db.get("question_json"),
            "answer": db.get("answer"),
        }
        if db.get("intent"):
            card["intent"] = db["intent"]
        if db.get("explanation"):
            card["explanation"] = db["explanation"]
        return card

    # --- Anti-G1-Bias Rule 1: Anchor Override (KICE -> G2 -> G1) ---
    def select_tier_prioritized_anchor(
        self, item_ids: list[str], sp_col: str | None = None
    ) -> tuple[str | None, bool, str | None]:
        """Returns (chosen_id, override_applied, raw_geometric_anchor_id)."""
        if not item_ids:
            return None, False, None

        def sp_sim(iid: str) -> float:
            if sp_col and sp_col in self.tk.sp_centroids:
                it = self.tk.items[iid]
                v19 = self.tk.project_bc_to_sp_space(it["v3_block_b_raw"], it["v3_block_c_raw"])
                return dot(v19, self.tk.sp_centroids[sp_col])
            return float(self.tk.sp_clusters["items"][iid]["sim_primary"])

        raw_best = max(item_ids, key=lambda i: (sp_sim(i), i))
        for tier in ("kice", "g2", "g1"):
            pool = [i for i in item_ids if source_tier(i) == tier]
            if pool:
                chosen = max(pool, key=lambda i: (sp_sim(i), i))
                override = source_tier(raw_best) == "g1" and tier in ("kice", "g2")
                return chosen, override, raw_best
        return raw_best, False, raw_best

    # --- Anti-G1-Bias Rule 2: Tiered Donor Reranking ---
    def find_cross_structure_donors(self, target_row: str, target_sp: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Find top cross-unit Structure Donors closest to target SP centroid, boosted for KICE/G2."""
        cvec = self.tk.sp_centroids[target_sp]
        scored: list[tuple[float, float, str]] = []
        for oid in self.tk.item_ids:
            sp_info = self.tk.sp_clusters["items"][oid]
            if sp_info["dci_primary"] == target_row:
                continue
            if sp_info["primary"] != target_sp:
                continue
            it = self.tk.items[oid]
            v19 = self.tk.project_bc_to_sp_space(it["v3_block_b_raw"], it["v3_block_c_raw"])
            sim = dot(v19, cvec)
            boosted = sim * TIER_BOOST[source_tier(oid)]
            scored.append((boosted, sim, oid))
        scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
        donors: list[dict[str, Any]] = []
        for boosted, sim, oid in scored[:top_k]:
            card = self.build_full_item_card(oid, role="structure_donor_cross_unit")
            card["sp_centroid_cos"] = round(sim, 4)
            card["tier_boosted_score"] = round(boosted, 4)
            donors.append(card)
        return donors

    def find_content_donors(self, target_row: str, target_std: str | None, top_k: int = 2) -> list[dict[str, Any]]:
        """Find best KICE/G2-prioritized Content Donors inside the target Block A row."""
        row_items = [
            oid for oid in self.tk.item_ids if self.tk.sp_clusters["items"][oid]["dci_primary"] == target_row
        ]
        if target_std:
            norm_s = normalize_std_id(target_std)
            std_items = [
                oid for oid in row_items if normalize_std_id(self.tk.items[oid]["primary_standard"]) == norm_s
            ]
            if std_items:
                row_items = std_items
        scored: list[tuple[float, float, str]] = []
        for oid in row_items:
            sim = float(self.tk.sp_clusters["items"][oid]["sim_primary"])
            boosted = sim * TIER_BOOST[source_tier(oid)]
            scored.append((boosted, sim, oid))
        scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
        return [self.build_full_item_card(oid, role="content_donor_same_row") for _, _, oid in scored[:top_k]]

    def find_tiered_similar_neighbors(
        self, anchor_id: str, preset: str = "default", top_k: int = 5, same_row: bool = False
    ) -> list[dict[str, Any]]:
        raw_hits = self.tk.query_similar(anchor_id, preset=preset, top_k=max(20, top_k * 3), same_row=same_row)
        reranked: list[dict[str, Any]] = []
        for h in raw_hits:
            t = source_tier(h["id"])
            h2 = dict(h)
            h2["source_tier"] = t
            h2["tier_boosted_score"] = round(h["similarity"] * TIER_BOOST[t], 4)
            reranked.append(h2)
        reranked.sort(key=lambda r: (-r["tier_boosted_score"], -r["similarity"], r["id"]))
        return reranked[:top_k]

    def list_top_cells(self, top_n: int = 15, require_kice: bool = False) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for row_id, cols in self.tk.matrix["cells"].items():
            rmeta = self.tk.matrix["row_meta"][row_id]
            for col_id, c in cols.items():
                if c["count"] <= 0:
                    continue
                if require_kice and c["kice_count"] <= 0:
                    continue
                tc = tier_counts(c["items"])
                wd = weighted_density(c["items"])
                chosen, override, _ = self.select_tier_prioritized_anchor(c["items"], col_id)
                rows.append(
                    {
                        "row": row_id,
                        "col": col_id,
                        "col_label": self.tk.matrix["col_meta"][col_id]["label_ko"],
                        "top_stds": [s for s, _ in rmeta["top_stds"]],
                        "count": c["count"],
                        "tier_counts": tc,
                        "weighted_density": wd,
                        "density_tier": c["density_tier"],
                        "anchor_id": chosen,
                        "anchor_tier": source_tier(chosen) if chosen else None,
                        "anchor_override": override,
                        "secondary_bridges": len(c["secondary_bridge_items"]),
                    }
                )
        rows.sort(key=lambda r: (-r["weighted_density"], -r["tier_counts"]["kice"], -r["count"], r["row"], r["col"]))
        return rows[:top_n]

    # --- Timing-Split Context Slice Renderers (Lossless-Meaning Flattened) ---
    def _prioritize_visual_verbs(self, vverbs: list[dict[str, Any]], target_sp: str | None) -> list[dict[str, Any]]:
        if not target_sp or target_sp not in self.tk.sp_centroids:
            return vverbs
        dom_b = self.tk._dominant_b_tags_for_col(target_sp)
        preferred_kinds: set[str] = set()
        for bt in dom_b:
            preferred_kinds |= B_TAG_TO_VISUAL_KINDS.get(bt, set())
        if not preferred_kinds:
            return vverbs
        return sorted(
            vverbs,
            key=lambda v: (0 if v.get("visual_kind") in preferred_kinds else 1, -int(v.get("df", 0))),
        )

    @staticmethod
    def _is_tiered_entry(s: dict[str, Any]) -> bool:
        return "tier1_core_4to5" in s

    def _extract_curriculum_keywords(self, std_ids: list[str]) -> list[str]:
        kws: list[str] = []
        seen: set[str] = set()
        for sid in std_ids:
            s = self.standards_by_id.get(sid)
            if not s:
                continue
            cand = s.get("keywords") or (s.get("core_indicators") or {}).get("curriculum_keywords") or []
            for kw in cand:
                if isinstance(kw, str) and kw.strip() and kw.strip() not in seen:
                    seen.add(kw.strip())
                    kws.append(kw.strip())
        return kws

    def _prioritize_tiered_visuals(self, vlist: list[str], target_sp: str | None) -> list[str]:
        if not target_sp or target_sp not in self.tk.sp_centroids:
            return vlist
        dom_b = self.tk._dominant_b_tags_for_col(target_sp)
        preferred_kinds: set[str] = set()
        for bt in dom_b:
            preferred_kinds |= B_TAG_TO_VISUAL_KINDS.get(bt, set())
        if not preferred_kinds:
            return vlist

        def _is_pref(entry: str) -> int:
            head = entry.split("]", 1)[0].lstrip("[").split("·", 1)[0].strip()
            return 0 if head in preferred_kinds else 1

        return sorted(vlist, key=_is_pref)

    def render_b1_scope_1to4(self, primary_std: str, secondary_stds: list[str], target_sp: str | None) -> str:
        blocks: list[str] = []
        ordered = [(primary_std, "PRIMARY — 평가 핵심 성취기준")] + [
            (s, "SECONDARY — 보조/융합 연결 성취기준") for s in secondary_stds if s != primary_std
        ]
        for sid, role_label in ordered:
            s = self.standards_by_id.get(sid)
            if not s:
                continue
            if self._is_tiered_entry(s):
                t1 = s["tier1_core_4to5"]
                t2 = s["tier2_sub_3"]
                t3 = s["tier3_fringe_1to2_avoid"]
                t3_mode = t3.get("mode", "occasional_variation")
                t3_tag = "Occasional Example Pools (가끔의 예시 풀)" if t3_mode in ("example_pool", "occasional_example_pool") else "Occasional Variation (가끔의 변주)"
                lines = [
                    f"# [{s['id']}] {s.get('domain', '')} ({role_label})",
                    f"- 성취기준: {s.get('standard', '')}",
                    f"- 핵심어: {', '.join(s.get('keywords', []))}",
                    f"- 정량상한: {s.get('quant_ceiling', '')}",
                    "",
                    "## 설계 원칙",
                    *[f"- {r}" for r in s.get("design_rules", [])],
                    "",
                    f"## Tier 1 — The Core (4~5/5)",
                    f"> {t1.get('role', '')}",
                    *[f"- [명제] {p}" for p in t1.get("propositions", [])],
                    *[f"- [개념] {c}" for c in t1.get("concepts", [])],
                    *[f"- [시각] {v}" for v in self._prioritize_tiered_visuals(t1.get("visual_tasks", []), target_sp)],
                    "",
                    f"## Tier 2 — Selective Variation (3/5)",
                    f"> {t2.get('role', '')}",
                    *[f"- [명제] {p}" for p in t2.get("propositions", [])],
                    *[f"- [개념] {c}" for c in t2.get("concepts", [])],
                    *[f"- [시각] {v}" for v in self._prioritize_tiered_visuals(t2.get("visual_tasks", []), target_sp)],
                    "",
                    f"## Tier 3 — {t3_tag} (1~2/5, mode={t3_mode})",
                    f"> {t3.get('role', '')}",
                    *[f"- [명제] {p}" for p in t3.get("propositions", [])],
                    *[f"- [개념] {c}" for c in t3.get("concepts", [])],
                    *[f"- [시각] {v}" for v in self._prioritize_tiered_visuals(t3.get("visual_tasks", []), target_sp)],
                    "",
                ]
                blocks.append("\n".join(lines))
                continue

            ci = s["core_indicators"]
            props = [
                f"({p.get('df','')}/5) {p.get('proposition','')}" if isinstance(p, dict) else str(p)
                for p in ci.get("core_propositions", [])
            ]
            ring = [f"{r['canonical_term']}({r['df']}): {r['allowed_role']}" for r in s.get("ring_concepts", [])]
            vverbs_sorted = self._prioritize_visual_verbs(s.get("consensus_semi_verbs", []), target_sp)
            vverbs = [f"[{v['visual_kind']}/{v['df']}] {v['canonical_semi_verb']}" for v in vverbs_sorted]
            gs = s.get("generation_scope", {})

            lines = [
                f"# [{s['id']}] {s['domain_name']} ({role_label})",
                f"- 성취기준: {s['standard_text']}",
                f"- 해설: {s['explanation']}",
                "",
                "## 1. 핵심 지표",
                f"- 핵심어: {', '.join(ci.get('curriculum_keywords', []))}",
                f"- 허용동사: {', '.join(ci.get('allowed_verbs', []))}",
                *[f"- {p}" for p in props],
                "",
                "## 2. 주변 개념",
                *[f"- {r}" for r in ring],
                "",
                "## 3. 시각 자료 Semi-Verbs" + (f" (`{target_sp}` 표상 우선 정렬)" if target_sp else ""),
                *[f"- {v}" for v in vverbs],
                "",
                "## 4. 생성기 허용 범위 (`generation_scope`)",
                f"- 정량상한: {gs.get('quant_ceiling', '')}",
                *[f"- {d['material']}: {d['allowed']}" for d in gs.get("allowed_material_depth", [])],
                *[f"- [안전A] {x}" for x in gs.get("safe_A_facts", [])],
                *[f"- [원칙] {x}" for x in gs.get("A_design_rules", [])],
                "",
            ]
            blocks.append("\n".join(lines))
        return "\n".join(blocks).strip() + "\n"

    def render_b2_core_propositions(self, primary_std: str, secondary_stds: list[str]) -> str:
        blocks: list[str] = []
        ordered = [(primary_std, "PRIMARY")] + [(s, "SECONDARY") for s in secondary_stds if s != primary_std]
        for sid, role in ordered:
            s = self.standards_by_id.get(sid)
            if not s:
                continue
            if self._is_tiered_entry(s):
                t1 = s["tier1_core_4to5"]
                t2 = s["tier2_sub_3"]
                t3 = s["tier3_fringe_1to2_avoid"]
                t3_mode = t3.get("mode", "occasional_variation")
                t3_tag = "Occasional Example Pools (가끔의 예시 풀)" if t3_mode in ("example_pool", "occasional_example_pool") else "Occasional Variation (가끔의 변주)"
                lines = [
                    f"# [{s['id']}] {s.get('domain', '')} ({role}) — Tiered 스펙",
                    f"- 성취기준: {s.get('standard', '')}",
                    f"- 핵심어: {', '.join(s.get('keywords', []))}",
                    f"- 정량상한: {s.get('quant_ceiling', '')}",
                    "## 설계 원칙",
                    *[f"- {r}" for r in s.get("design_rules", [])],
                    "## Tier 1 — The Core (4~5/5)",
                    f"> {t1.get('role', '')}",
                    *[f"- {p}" for p in t1.get("propositions", [])],
                    *[f"- [개념] {c}" for c in t1.get("concepts", [])],
                    *[f"- [시각] {v}" for v in t1.get("visual_tasks", [])],
                    "## Tier 2 — Selective Variation (3/5)",
                    f"> {t2.get('role', '')}",
                    *[f"- {p}" for p in t2.get("propositions", [])],
                    *[f"- [개념] {c}" for c in t2.get("concepts", [])],
                    *[f"- [시각] {v}" for v in t2.get("visual_tasks", [])],
                    f"## Tier 3 — {t3_tag} (1~2/5, mode={t3_mode})",
                    f"> {t3.get('role', '')}",
                    *[f"- {p}" for p in t3.get("propositions", [])],
                    *[f"- [개념] {c}" for c in t3.get("concepts", [])],
                    *[f"- [시각] {v}" for v in t3.get("visual_tasks", [])],
                    "",
                ]
                blocks.append("\n".join(lines))
                continue

            props = [
                f"({p.get('df','')}/5) {p.get('proposition','')}" if isinstance(p, dict) else str(p)
                for p in s["core_indicators"].get("core_propositions", [])
            ]
            lines = [
                f"# [{s['id']}] {s['domain_name']} ({role}) — Stage B2 경량 슬라이스",
                f"- 성취기준: {s['standard_text']}",
                f"- 정량상한: {s.get('generation_scope', {}).get('quant_ceiling', '')}",
                "## 핵심 명제",
                *[f"- {p}" for p in props],
                "",
            ]
            blocks.append("\n".join(lines))
        return "\n".join(blocks).strip() + "\n"

    def render_audit_guards_5(self, std_ids: list[str]) -> str:
        blocks: list[str] = []
        for sid in std_ids:
            s = self.standards_by_id.get(sid)
            if not s:
                continue
            if self._is_tiered_entry(s):
                t1 = s["tier1_core_4to5"]
                t2 = s["tier2_sub_3"]
                t3 = s["tier3_fringe_1to2_avoid"]
                t3_mode = t3.get("mode", "occasional_variation")
                all_cautions = (
                    [f"[T1주의] {c}" for c in t1.get("cautions", [])]
                    + [f"[T2주의] {c}" for c in t2.get("cautions", [])]
                    + [f"[T3주의] {c}" for c in t3.get("cautions", [])]
                )
                lines = [
                    f"# [{s['id']}] {s.get('domain', '')} — 검수 경계 (Audit/Gate & Explicit Boundary)",
                    "## 절대 금지 경계 (forbidden)",
                    *[f"- [금지] {f}" for f in s.get("forbidden", [])],
                ]
                if all_cautions:
                    lines.append("## 출제 주의사항 (cautions)")
                    lines.extend([f"- {c}" for c in all_cautions])
                lines.append(f"## Tier 3 유형 경계 (mode={t3_mode})")
                lines.append(f"- {t3.get('role', '')}")
                if t3_mode in ("avoid", "occasional_variation") and t3.get("concepts"):
                    t3_terms = [c.split("[", 1)[0].strip() for c in t3["concepts"]]
                    lines.append(f"- [가끔의 변주 — 단독 출제·핵심화 금지 용어] {', '.join(t3_terms)}")
                lines.append("")
                blocks.append("\n".join(lines))
                continue

            ag = s.get("audit_guards", {})
            tb_warn = [
                f"{w.get('term_or_topic','')}({','.join(w.get('publishers',[]))}): {w.get('risk','')}"
                for w in ag.get("textbook_exceeds_warnings", [])
                if isinstance(w, dict)
            ]
            lines = [
                f"# [{s['id']}] {s['domain_name']} — 5. 검수 경계 (Audit/Gate Only)",
                *[f"- [초과] {d['material']} -> {d['exceeds']}" for d in ag.get("depth_exceeds_boundaries", [])],
                f"- [심화금지] {' / '.join(ag.get('forbidden_depth', []))}",
                f"- [단과도구금지] {' / '.join(ag.get('forbidden_single_subject_tools', []))}",
                *[f"- [교과서주의] {w}" for w in tb_warn],
                "",
            ]
            blocks.append("\n".join(lines))
        return "\n".join(blocks).strip() + "\n"

    def _build_recipe_cards(self, row_id: str, primary_std: str, target_sp: str | None) -> list[dict[str, Any]]:
        """Auto-generate up to 3 concrete HITL #1 Recipe Cards: refine, cross, bridge."""
        cards: list[dict[str, Any]] = []
        row_cells = self.tk.matrix["cells"][row_id]

        # 1) Best Refine recipe (highest weighted density cell with KICE or G2)
        ranked_active = []
        for cid, cell in row_cells.items():
            if cell["count"] > 0:
                tc = tier_counts(cell["items"])
                wd = weighted_density(cell["items"])
                ranked_active.append((wd, tc["kice"], cell["count"], cid, cell, tc))
        ranked_active.sort(key=lambda t: (-t[0], -t[1], -t[2], t[3]))

        if ranked_active:
            wd, k_cnt, cnt, cid, cell, tc = ranked_active[0]
            anchor_id, override, raw_med = self.select_tier_prioritized_anchor(cell["items"], cid)
            cards.append(
                {
                    "option": "Option 1 (refine — 밀집 고품질 변형)",
                    "mode": "refine",
                    "target_sp": cid,
                    "sp_label": self.tk.matrix["col_meta"][cid]["label_ko"],
                    "weighted_density": wd,
                    "tier_counts": tc,
                    "base_item_id": anchor_id,
                    "base_tier": source_tier(anchor_id) if anchor_id else None,
                    "anchor_override": override,
                    "raw_medoid": raw_med,
                    "rationale": f"행 내 가중 밀도 1위(WD={wd}, KICE {tc['kice']}/G2 {tc['g2']}/G1 {tc['g1']}). 검증된 앵커 뼈대에서 맥락·변인·수치 변형.",
                }
            )

        # 2) Best Cross recipe (high-value empty/sparse SP column + cross-unit KICE Structure Donor)
        cross_col = None
        if target_sp and row_cells[target_sp]["count"] <= 2:
            cross_col = target_sp
        else:
            for cand_col in HIGH_VALUE_CROSS_COLS:
                if row_cells[cand_col]["count"] == 0:
                    cross_col = cand_col
                    break
            if cross_col is None:
                for cand_col in HIGH_VALUE_CROSS_COLS:
                    if row_cells[cand_col]["count"] <= 2:
                        cross_col = cand_col
                        break

        if cross_col:
            s_donors = self.find_cross_structure_donors(row_id, cross_col, top_k=2)
            c_donors = self.find_content_donors(row_id, primary_std, top_k=1)
            if s_donors:
                cards.append(
                    {
                        "option": "Option 2 (cross — 공백/희소 셀 이중 도너 교배)",
                        "mode": "cross",
                        "target_sp": cross_col,
                        "sp_label": self.tk.matrix["col_meta"][cross_col]["label_ko"],
                        "cell_current_count": row_cells[cross_col]["count"],
                        "content_donor_id": c_donors[0]["id"] if c_donors else None,
                        "structure_donor_id": s_donors[0]["id"],
                        "structure_donor_tier": s_donors[0]["source_tier"],
                        "structure_donor_row": s_donors[0]["dci_row"],
                        "rationale": f"`{row_id} × {cross_col}`는 현재 {row_cells[cross_col]['count']}건인 블루오션 셀. 타 단원 `{s_donors[0]['source_tier'].upper()}` 앵커(`{s_donors[0]['id']}`) 뼈대를 `{primary_std}` 내용에 이식.",
                    }
                )

        # 3) Best Bridge recipe (Block A Secondary bridge OR tight CA secondary_hint margin < 0.03)
        bridge_item = None
        bridge_col = None
        bridge_reason = ""
        for cid, cell in row_cells.items():
            if cell["secondary_bridge_items"]:
                entry = cell["secondary_bridge_items"][0]
                bridge_item = entry["id"] if isinstance(entry, dict) else entry
                bridge_col = cid
                bridge_reason = f"`Block A` 다중 성취기준 융합 브리지(`{bridge_item}`) 기반 교과 융합 문항 설계."
                break
        if not bridge_item:
            # Check tight CA secondary_hint margin in this row
            tight = []
            for oid in self.tk.item_ids:
                info = self.tk.sp_clusters["items"][oid]
                if info["dci_primary"] == row_id and info["secondary_hint"]["margin"] < 0.05:
                    tight.append((info["secondary_hint"]["margin"], oid, info["primary"], info["secondary_hint"]["sp"]))
            if tight:
                tight.sort()
                margin, oid, p_sp, s_sp = tight[0]
                bridge_item = oid
                bridge_col = p_sp
                bridge_reason = f"복합 표상 경계 문항(`{oid}`, `{p_sp}↔{s_sp}`, margin={margin:.3f}) 기반 복합 자료 문항 설계."

        if bridge_item and bridge_col:
            cards.append(
                {
                    "option": "Option 3 (bridge — 융합·복합표상 경계 확장)",
                    "mode": "bridge",
                    "target_sp": bridge_col,
                    "sp_label": self.tk.matrix["col_meta"][bridge_col]["label_ko"],
                    "base_item_id": bridge_item,
                    "base_tier": source_tier(bridge_item),
                    "rationale": bridge_reason,
                }
            )

        return cards

    def package(
        self,
        topic: str | None = None,
        standard: str | None = None,
        sp_filter: str | None = None,
        hops_filter: int | None = None,
        mode: str = "auto",
        secondary_standards: list[str] | None = None,
    ) -> dict[str, Any]:
        if not topic and not standard:
            raise ValueError("Either --topic (DCI_00~DCI_21) or --standard (e.g., 1-02-01) is required.")

        row_id = topic or self.resolve_row_for_standard(standard or "")
        if row_id not in self.tk.matrix["cells"]:
            raise KeyError(f"Unknown Block A row '{row_id}'. Valid: DCI_00~DCI_21")

        row_meta = self.tk.matrix["row_meta"][row_id]
        row_std_ids = [normalize_std_id(s) for s, _ in row_meta["top_stds"]]
        primary_std = normalize_std_id(standard) if standard else row_std_ids[0]
        if secondary_standards:
            sec_stds = [normalize_std_id(s) for s in secondary_standards if normalize_std_id(s) != primary_std]
        else:
            sec_stds = [s for s in row_std_ids if s != primary_std][:1] if not standard else []
        all_target_stds = [primary_std] + sec_stds

        # Resolve target SP column if omitted (pick highest weighted-density active col)
        row_cells = self.tk.matrix["cells"][row_id]
        if sp_filter:
            if sp_filter not in self.tk.matrix["col_meta"]:
                raise KeyError(f"Unknown SP column '{sp_filter}'")
            target_sp = sp_filter
        else:
            active_cols = [
                (weighted_density(c["items"]), c["kice_count"], cid)
                for cid, c in row_cells.items()
                if c["count"] > 0
            ]
            active_cols.sort(key=lambda t: (-t[0], -t[1], t[2]))
            target_sp = active_cols[0][2] if active_cols else "SP_04"

        cell = row_cells[target_sp]
        cell_tc = tier_counts(cell["items"])
        cell_wd = weighted_density(cell["items"])

        # Auto-resolve mode (including Anti-G1 Rule 4: G1-only cell triggers cross fallback)
        resolved_mode = mode
        g1_only_auto_cross = False
        if mode == "auto":
            if cell["count"] == 0 or (cell["count"] <= 2 and cell_tc["kice"] == 0):
                resolved_mode = "cross"
            elif cell_tc["kice"] == 0 and cell_tc["g2"] == 0 and cell_tc["g1"] > 0:
                resolved_mode = "cross"
                g1_only_auto_cross = True
            else:
                resolved_mode = "refine"

        # Anti-G1 Rule 1: Anchor Override inside cell
        anchor_id, anchor_override, raw_medoid = self.select_tier_prioritized_anchor(cell["items"], target_sp)

        # Build mode-specific donors
        donors: dict[str, Any] = {"mode": resolved_mode, "content_donors": [], "structure_donors": [], "bridge_donors": []}
        nearest_baseline: list[dict[str, Any]] = []

        if resolved_mode == "refine":
            if anchor_id:
                donors["structure_donors"].append(self.build_full_item_card(anchor_id, role="primary_anchor_refine"))
                neighbors = self.find_tiered_similar_neighbors(anchor_id, preset="default", top_k=5, same_row=False)
                nearest_baseline = neighbors
                for nb in neighbors[:2]:
                    donors["content_donors"].append(self.build_full_item_card(nb["id"], role="tiered_neighbor"))
            if cell_tc["kice"] == 0:
                # Extra safety: attach 1 cross-unit KICE structure reference when cell has 0 KICE
                donors["structure_donors"].extend(self.find_cross_structure_donors(row_id, target_sp, top_k=1))

        elif resolved_mode == "cross":
            donors["content_donors"] = self.find_content_donors(row_id, primary_std, top_k=2)
            donors["structure_donors"] = self.find_cross_structure_donors(row_id, target_sp, top_k=3)
            if donors["content_donors"]:
                nearest_baseline = self.find_tiered_similar_neighbors(
                    donors["content_donors"][0]["id"], preset="default", top_k=5, same_row=False
                )

        elif resolved_mode == "bridge":
            cell_bundle = self.tk.inspect_cell(row_id, target_sp)
            for entry in cell["secondary_bridge_items"][:2]:
                bid = entry["id"] if isinstance(entry, dict) else entry
                if bid in self.tk.items:
                    donors["bridge_donors"].append(self.build_full_item_card(bid, role="block_a_secondary_bridge"))
            for cref in cell_bundle["composite_format_refs"][:2]:
                donors["bridge_donors"].append(self.build_full_item_card(cref["id"], role="composite_format_ref"))
            if anchor_id:
                donors["structure_donors"].append(self.build_full_item_card(anchor_id, role="primary_anchor"))
                nearest_baseline = self.find_tiered_similar_neighbors(anchor_id, preset="default", top_k=5)

        recipe_cards = self._build_recipe_cards(row_id, primary_std, target_sp)

        suggested_base = (
            donors["structure_donors"][0]["id"]
            if donors["structure_donors"]
            else (donors["content_donors"][0]["id"] if donors["content_donors"] else None)
        )

        anti_g1_diag = {
            "cell_tier_counts": cell_tc,
            "cell_weighted_density": cell_wd,
            "anchor_override_applied": anchor_override,
            "raw_geometric_medoid": raw_medoid,
            "selected_anchor_id": anchor_id,
            "selected_anchor_tier": source_tier(anchor_id) if anchor_id else None,
            "g1_only_auto_cross_triggered": g1_only_auto_cross,
            "tier_boost_weights": TIER_BOOST,
        }

        meta = {
            "schema_version": "stage_a_v3",
            "spec_baseline": "SPEC.md V3 (Vector-Native Closed-Loop HITL, DCI 22 x SP 11)",
            "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
            "query": {
                "topic": topic,
                "standard": normalize_std_id(standard) if standard else None,
                "sp_filter": sp_filter,
                "hops_filter": hops_filter,
                "requested_mode": mode,
            },
            "resolved_dci_row": row_id,
            "resolved_target_sp": target_sp,
            "resolved_sp_label": self.tk.matrix["col_meta"][target_sp]["label_ko"],
            "resolved_mode": resolved_mode,
            "primary_standard": primary_std,
            "secondary_standards": sec_stds,
            "row_total_items": row_meta["n"],
            "standards_source": self.standards_source,
        }

        inferred_hops = (
            hops_filter
            if hops_filter is not None
            else (
                self.tk.items[suggested_base]["hops"]
                if suggested_base and suggested_base in self.tk.items
                else 2
            )
        )

        generator_context = {
            "meta": meta,
            "anti_g1_diagnostics": anti_g1_diag,
            "donors": donors,
            "context_slices": {
                "stage_b1_inject": "context_slices/b1_scope_1to4.md",
                "stage_b2_inject": "context_slices/b2_core_propositions.md",
                "note": "audit_guards are intentionally excluded from generator_context.json",
            },
            "recipe_proposals": recipe_cards,
            "hitl_overrides": {
                "status": "PENDING_HITL_1",
                "selected_option": 1,
                "mode": resolved_mode,
                "base_item_id": suggested_base,
                "primary_standard": primary_std,
                "secondary_standards": sec_stds,
                "target_sp": target_sp,
                "target_hops": inferred_hops,
                "target_dci": "",
                "variation_axes": {
                    "context": "",
                    "variables": "",
                    "numerical_regime": "",
                    "representation_shift": "",
                },
                "radicals": [],
            },
        }

        auditor_context = {
            "meta": meta,
            "target_sp": target_sp,
            "target_sp_centroid_19d": self.tk.sp_centroids[target_sp],
            "goldilocks_thresholds": {
                "sp_axis_min_fidelity": 0.85,
                "default_40_30_30_band": [0.50, 0.82],
                "plagiarism_warning_above": 0.88,
                "drift_warning_below": 0.35,
            },
            "nearest_existing_baseline_top5": nearest_baseline[:5],
            "target_curriculum_keywords": self._extract_curriculum_keywords(all_target_stds),
            "audit_guards_slice": "context_slices/audit_guards_5.md",
        }

        b1_slice = self.render_b1_scope_1to4(primary_std, sec_stds, target_sp)
        b2_slice = self.render_b2_core_propositions(primary_std, sec_stds)
        audit_slice = self.render_audit_guards_5(all_target_stds)
        human_brief = self._render_human_brief(generator_context, len(b1_slice), len(b2_slice), len(audit_slice))

        return {
            "generator_context": generator_context,
            "auditor_context": auditor_context,
            "b1_slice": b1_slice,
            "b2_slice": b2_slice,
            "audit_slice": audit_slice,
            "human_brief": human_brief,
        }

    def _render_human_brief(
        self, gctx: dict[str, Any], b1_chars: int, b2_chars: int, audit_chars: int
    ) -> str:
        m = gctx["meta"]
        ag = gctx["anti_g1_diagnostics"]
        tc = ag["cell_tier_counts"]
        lines = [
            f"# Stage A V3 Human Brief — `{m['resolved_dci_row']}` × `{m['resolved_target_sp']}` (`{m['resolved_mode']}`)",
            "",
            f"- **주 성취기준 (`PRIMARY`)**: `{m['primary_standard']}`"
            + (f" · **부 성취기준**: {', '.join(f'`{s}`' for s in m['secondary_standards'])}" if m["secondary_standards"] else ""),
            f"- **목표 열 (`CA`)**: `{m['resolved_target_sp']}` ({m['resolved_sp_label']})",
            f"- **Anti-G1 진단**: 셀 구성 `KICE {tc['kice']} / G2 {tc['g2']} / G1 {tc['g1']}` (가중 밀도 **WD={ag['cell_weighted_density']}**) · "
            f"앵커 승격: `{'적용 (' + str(ag['raw_geometric_medoid']) + ' → ' + str(ag['selected_anchor_id']) + ')' if ag['anchor_override_applied'] else '해당없음'}`"
            + (" · `G1 단독 → cross 자동 전환`" if ag["g1_only_auto_cross_triggered"] else ""),
            f"- **타이밍별 컨텍스트 슬라이스 준비 완료**: `B1 (1~4번)` {b1_chars:,}자 · `B2 (핵심명제)` {b2_chars:,}자 · `Critic/Gate (5번)` {audit_chars:,}자",
            "",
            "## 1. 추천 레시피 카드 (HITL #1 선택안)",
        ]
        for card in gctx["recipe_proposals"]:
            lines.append(f"### {card['option']}")
            lines.append(f"- **목표 열**: `{card['target_sp']}` ({card['sp_label']})")
            if card["mode"] == "cross":
                lines.append(
                    f"- **이중 도너**: Content `{card['content_donor_id']}` + Structure `{card['structure_donor_id']}` (`{card['structure_donor_tier'].upper()}`, `{card['structure_donor_row']}`)"
                )
            else:
                lines.append(
                    f"- **출발 앵커**: `{card['base_item_id']}` (`{(card.get('base_tier') or '').upper()}`)"
                )
            lines.append(f"- **추천 근거**: {card['rationale']}")
            lines.append("")

        lines.append("## 2. 현재 모드(`" + m["resolved_mode"] + "`) 추출 도너 요약")
        donors = gctx["donors"]
        for label, key in [
            ("Structure Donors (추론·표상 뼈대)", "structure_donors"),
            ("Content Donors (단원·내용 맥락)", "content_donors"),
            ("Bridge Donors (융합·복합표상)", "bridge_donors"),
        ]:
            dlist = donors.get(key, [])
            if not dlist:
                continue
            lines.append(f"### {label}")
            for d in dlist:
                v3 = d["v3_19d"]
                lines.append(
                    f"- **`{d['id']}`** [`{d['source_tier'].upper()}`, `{d['dci_row']}×{d['sp_col']}`] "
                    f"{v3['pat_6way'].replace('c_pat_', '')} {v3['hops']}홉 / `{', '.join(v3['b_tags'])}`"
                )
                lines.append(f"  - 미리보기: {self.item_preview_text(d['id'], 260)}")
            lines.append("")

        lines.append("## 3. HITL #1 확정 체크리스트 (`generator_context.json` → `hitl_overrides`)")
        ov = gctx["hitl_overrides"]
        lines.append(f"- `selected_option`: `1 | 2 | 3` (현재 기본: `{ov['mode']}`, `base_item_id={ov['base_item_id']}`)")
        lines.append(f"- `target_dci`: *(평가할 핵심 명제 지정)*")
        lines.append(f"- `variation_axes`: `context` / `variables` / `numerical_regime` / `representation_shift`")
        lines.append(f"- `radicals`: `[]` *(차별화 핵심 조건 1~2개)*")
        lines.append("")
        return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage A V3 Context Packager CLI (SPEC.md V3)")
    parser.add_argument("--list-cells", action="store_true", help="List top cells ranked by Anti-G1 weighted density")
    parser.add_argument("--require-kice", action="store_true", help="With --list-cells, only cells with KICE >= 1")
    parser.add_argument("--top-n", type=int, default=15, help="Number of cells to list")
    parser.add_argument("--topic", default=None, help="Block A row ID (DCI_00~DCI_21)")
    parser.add_argument("--standard", default=None, help="Primary standard ID (e.g., 1-02-01)")
    parser.add_argument("--secondary-standards", default=None, help="Comma-separated secondary standard IDs")
    parser.add_argument("--sp", default=None, help="Target SP column ID (SP_01~SP_11)")
    parser.add_argument("--hops", type=int, choices=[1, 2, 3], default=None, help="Target hops (1, 2, or 3)")
    parser.add_argument("--mode", choices=["auto", "refine", "cross", "bridge"], default="auto", help="Target mode")
    parser.add_argument(
        "--standards-source",
        choices=["tiered", "enriched"],
        default="tiered",
        help="Curriculum standards source (default: tiered = standards_tiered_31_llm_refined.json)",
    )
    parser.add_argument("--out-dir", default=None, help="Output directory")

    args = parser.parse_args()
    packager = StageAPackagerV3(standards_source=args.standards_source)

    if args.list_cells:
        cells = packager.list_top_cells(top_n=args.top_n, require_kice=args.require_kice)
        print(f"[Top {len(cells)} Cells by Weighted Density 3*KICE+2*G2+1*G1] (require_kice={args.require_kice})")
        for i, c in enumerate(cells, 1):
            tc = c["tier_counts"]
            ov = " [OVERRIDE]" if c["anchor_override"] else ""
            print(
                f"  {i:2d}. {c['row']} x {c['col']} ({c['col_label']}) | "
                f"WD={c['weighted_density']:2d} (K:{tc['kice']} G2:{tc['g2']} G1:{tc['g1']}) | "
                f"anchor={c['anchor_id']}({(c['anchor_tier'] or '').upper()}){ov}"
            )
        return 0

    sec_list = [s.strip() for s in args.secondary_standards.split(",") if s.strip()] if args.secondary_standards else None
    pkg = packager.package(
        topic=args.topic,
        standard=args.standard,
        sp_filter=args.sp,
        hops_filter=args.hops,
        mode=args.mode,
        secondary_standards=sec_list,
    )

    m = pkg["generator_context"]["meta"]
    if args.out_dir:
        out_dir = Path(args.out_dir)
    else:
        slug = f"{m['resolved_dci_row']}_{m['resolved_target_sp']}_{m['resolved_mode']}"
        out_dir = STAGE_A_DIR / "runs" / slug

    slices_dir = out_dir / "context_slices"
    slices_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "generator_context.json").write_text(
        json.dumps(pkg["generator_context"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "auditor_context.json").write_text(
        json.dumps(pkg["auditor_context"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "human_brief.md").write_text(pkg["human_brief"], encoding="utf-8")
    (slices_dir / "b1_scope_1to4.md").write_text(pkg["b1_slice"], encoding="utf-8")
    (slices_dir / "b2_core_propositions.md").write_text(pkg["b2_slice"], encoding="utf-8")
    (slices_dir / "audit_guards_5.md").write_text(pkg["audit_slice"], encoding="utf-8")

    ag = pkg["generator_context"]["anti_g1_diagnostics"]
    print(
        f"[Stage A V3 Packaged] {m['resolved_dci_row']} x {m['resolved_target_sp']} "
        f"(mode={m['resolved_mode']}, WD={ag['cell_weighted_density']}, override={ag['anchor_override_applied']})"
    )
    print(f"  - out_dir: {out_dir}")
    print(f"  - slices:  b1={len(pkg['b1_slice']):,}c | b2={len(pkg['b2_slice']):,}c | audit={len(pkg['audit_slice']):,}c")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
