#!/usr/bin/env python3
"""Manual query, re-weighting, CA' projection, and 2-axis cell toolkit for Block A/B'/C' (v3_839d).

Reads finalized artifacts under C:\\Data strictly Read-Only.
Zero external dependencies (Python standard library only).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

TOOLKIT_DIR = Path(__file__).resolve().parent
DATA_ROOT = TOOLKIT_DIR.parent
RECIPES_PATH = TOOLKIT_DIR / "vector_recipes.json"

PAT_SHORT_TO_FULL = {
    "direct_concept": "c_pat_direct_concept",
    "entity_matching": "c_pat_entity_matching",
    "causal_mech": "c_pat_causal_mech",
    "data_trend": "c_pat_data_trend",
    "quant_calc": "c_pat_quant_calc",
    "inquiry_design": "c_pat_inquiry_design",
}

B_SHORT_TO_FULL = {
    "table": "b_table",
    "graph": "b_graph",
    "exp_setup": "b_exp_setup",
    "model_spatial": "b_model_spatial",
    "process_schema": "b_process_schema",
    "photo_illust": "b_photo_illust",
    "text_narrative": "b_text_narrative",
    "multi_panel": "b_multi_panel",
}


def l2_norm(vec: list[float]) -> float:
    return math.sqrt(sum(v * v for v in vec))


def l2_normalize(vec: list[float]) -> list[float]:
    n = l2_norm(vec)
    if n <= 1e-12:
        return [0.0] * len(vec)
    return [v / n for v in vec]


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class VectorToolkit:
    """Reusable loader and query engine for v3_839d Block A/B'/C' vectors."""

    def __init__(self, data_root: Path = DATA_ROOT, recipes_path: Path = RECIPES_PATH) -> None:
        self.data_root = Path(data_root)
        self.recipes = json.loads(Path(recipes_path).read_text(encoding="utf-8"))
        paths = self.recipes["paths"]

        fv = json.loads((self.data_root / paths["vectors_json"]).read_text(encoding="utf-8"))
        self.items: dict[str, dict[str, Any]] = {it["id"]: it for it in fv["items"]}
        self.item_ids: list[str] = [it["id"] for it in fv["items"]]

        self.block_a_clusters = json.loads(
            (self.data_root / paths["block_a_clusters"]).read_text(encoding="utf-8")
        )
        self.ca_clusters = json.loads(
            (self.data_root / paths["ca_prime_clusters"]).read_text(encoding="utf-8")
        )
        self.ca_centroids_doc = json.loads(
            (self.data_root / paths["ca_prime_centroids"]).read_text(encoding="utf-8")
        )
        self.matrix = json.loads(
            (self.data_root / paths["matrix_json"]).read_text(encoding="utf-8")
        )

        self.b_dims: list[str] = self.recipes["block_b_dims"]
        self.c_dims: list[str] = self.recipes["block_c_dims"]
        self.ca_sub_w: dict[str, float] = self.recipes["ca_prime_projection_spec"]["sub_weights"]
        self.ca_centroids: dict[str, list[float]] = self.ca_centroids_doc["centroids"]

    def _subweighted_b(self, b_raw: list[float], use_ca_subweights: bool, b_core_7d_only: bool) -> list[float]:
        if b_core_7d_only:
            w = [1.0] * 7 + [0.0]
        elif use_ca_subweights:
            w = [1.0] * 7 + [self.ca_sub_w["w_multi_panel"]]
        else:
            w = [1.0] * 8
        return l2_normalize([x * wi for x, wi in zip(b_raw, w)])

    def _subweighted_c(self, c_raw: list[float], use_ca_subweights: bool) -> list[float]:
        if use_ca_subweights:
            w = (
                [self.ca_sub_w["w_pat"]] * 6
                + [self.ca_sub_w["w_hops"]] * 3
                + [self.ca_sub_w["w_cross"], self.ca_sub_w["w_mask"]]
            )
        else:
            w = [1.0] * 11
        return l2_normalize([x * wi for x, wi in zip(c_raw, w)])

    def build_item_vector(
        self,
        item_id: str,
        weights: tuple[float, float, float] = (0.40, 0.30, 0.30),
        use_ca_subweights: bool = False,
        b_core_7d_only: bool = False,
    ) -> list[float]:
        it = self.items[item_id]
        wa, wb, wc = weights
        if wa < 0 or wb < 0 or wc < 0 or (wa + wb + wc) <= 0:
            raise ValueError(f"Invalid weights: {weights}")
        total = wa + wb + wc
        wa, wb, wc = wa / total, wb / total, wc / total

        va = l2_normalize(it["block_a"]) if wa > 0 else [0.0] * 820
        vb = (
            self._subweighted_b(it["v3_block_b_raw"], use_ca_subweights, b_core_7d_only)
            if wb > 0
            else [0.0] * 8
        )
        vc = self._subweighted_c(it["v3_block_c_raw"], use_ca_subweights) if wc > 0 else [0.0] * 11

        sa, sb, sc = math.sqrt(wa), math.sqrt(wb), math.sqrt(wc)
        combined = [x * sa for x in va] + [x * sb for x in vb] + [x * sc for x in vc]
        return l2_normalize(combined)

    def project_bc_to_ca_space(self, b_raw: list[float], c_raw: list[float]) -> list[float]:
        """Project raw 8D Block B' + 11D Block C' into the frozen E_G4_15_sphe_K11 19D CA' space."""
        wb = self.ca_sub_w["w_b"]
        wc = 1.0 - wb
        vb = self._subweighted_b(b_raw, use_ca_subweights=True, b_core_7d_only=False)
        vc = self._subweighted_c(c_raw, use_ca_subweights=True)
        sb, sc = math.sqrt(wb), math.sqrt(wc)
        return l2_normalize([x * sb for x in vb] + [x * sc for x in vc])

    def resolve_preset(self, preset_name: str) -> tuple[tuple[float, float, float], bool, bool]:
        presets = self.recipes["presets"]
        if preset_name not in presets:
            raise KeyError(f"Unknown preset '{preset_name}'. Available: {list(presets.keys())}")
        p = presets[preset_name]
        w = tuple(float(x) for x in p["weights"])
        return (w[0], w[1], w[2]), bool(p["use_ca_subweights"]), bool(p["b_core_7d_only"])

    def query_similar(
        self,
        item_id: str,
        preset: str | None = "default",
        weights: tuple[float, float, float] | None = None,
        use_ca_subweights: bool = False,
        b_core_7d_only: bool = False,
        top_k: int = 10,
        same_row: bool = False,
        same_col: bool = False,
        dataset_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        if item_id not in self.items:
            raise KeyError(f"Item ID not found: {item_id}")

        if weights is None:
            w, p_ca, p_b7 = self.resolve_preset(preset or "default")
            use_ca_subweights = use_ca_subweights or p_ca
            b_core_7d_only = b_core_7d_only or p_b7
        else:
            w = weights

        q_vec = self.build_item_vector(item_id, w, use_ca_subweights, b_core_7d_only)
        q_row = self.ca_clusters["items"][item_id]["block_a_primary"]
        q_col = self.ca_clusters["items"][item_id]["primary"]

        scored: list[tuple[float, str]] = []
        for oid in self.item_ids:
            if oid == item_id:
                continue
            if dataset_filter and self.items[oid].get("dataset") != dataset_filter:
                continue
            if same_row and self.ca_clusters["items"][oid]["block_a_primary"] != q_row:
                continue
            if same_col and self.ca_clusters["items"][oid]["primary"] != q_col:
                continue
            ovec = self.build_item_vector(oid, w, use_ca_subweights, b_core_7d_only)
            scored.append((dot(q_vec, ovec), oid))

        scored.sort(key=lambda t: (-t[0], t[1]))
        results: list[dict[str, Any]] = []
        for sim, oid in scored[:top_k]:
            it = self.items[oid]
            ca_info = self.ca_clusters["items"][oid]
            results.append(
                {
                    "id": oid,
                    "similarity": round(sim, 4),
                    "dataset": it.get("dataset"),
                    "primary_standard": it.get("primary_standard"),
                    "block_a_row": ca_info["block_a_primary"],
                    "ca_col": ca_info["primary"],
                    "pat_6way": it.get("pat_6way"),
                    "hops": it.get("hops"),
                    "b_tags": it.get("b_tags"),
                }
            )
        return results

    def assign_ca(
        self,
        pat: str,
        hops: int,
        b_tags: list[str],
        multi_panel: bool = False,
        cross_panel_link: bool = False,
        hidden_masking: float = 0.0,
        top_k: int = 5,
    ) -> dict[str, Any]:
        pat_full = PAT_SHORT_TO_FULL.get(pat, pat)
        if pat_full not in self.c_dims[:6]:
            raise ValueError(f"Invalid pat '{pat}'. Valid: {list(PAT_SHORT_TO_FULL.keys())}")
        if hops not in (1, 2, 3):
            raise ValueError(f"Invalid hops '{hops}'. Must be 1, 2, or 3.")
        if hidden_masking not in (0.0, 0.5, 1.0):
            raise ValueError(f"Invalid mask '{hidden_masking}'. Must be 0.0, 0.5, or 1.0.")

        norm_b: list[str] = []
        for t in b_tags:
            t_clean = t.strip()
            if not t_clean:
                continue
            full = B_SHORT_TO_FULL.get(t_clean, t_clean)
            if full not in self.b_dims:
                raise ValueError(f"Invalid b tag '{t_clean}'. Valid: {list(B_SHORT_TO_FULL.keys())}")
            if full == "b_multi_panel":
                multi_panel = True
            else:
                norm_b.append(full)

        warnings: list[str] = []
        if not norm_b:
            raise ValueError("INV-1 violation: at least one core Block B' tag is required.")
        if pat_full == "c_pat_direct_concept" and hops != 1:
            warnings.append("INV-3 note: direct_concept is normally 1-hop.")
        if cross_panel_link and (not multi_panel or hops < 2):
            warnings.append("INV-4 warning: cross_panel_link=1 requires multi_panel=1 and hops>=2.")
        if pat_full == "c_pat_entity_matching" and (hidden_masking < 0.5 or hops < 2):
            warnings.append("INV-5 warning: entity_matching requires hidden_masking>=0.5 and hops>=2.")

        b_raw = [1.0 if d in norm_b else 0.0 for d in self.b_dims[:7]] + [1.0 if multi_panel else 0.0]
        c_raw = (
            [1.0 if d == pat_full else 0.0 for d in self.c_dims[:6]]
            + [1.0 if hops == 1 else 0.0, 1.0 if hops == 2 else 0.0, 1.0 if hops == 3 else 0.0]
            + [1.0 if cross_panel_link else 0.0, float(hidden_masking)]
        )

        q19 = self.project_bc_to_ca_space(b_raw, c_raw)
        c_scores = sorted(
            ((dot(q19, cvec), cid) for cid, cvec in self.ca_centroids.items()),
            key=lambda t: (-t[0], t[1]),
        )
        best_sim, best_ca = c_scores[0]
        sec_sim, sec_ca = c_scores[1]

        # Nearest existing items in the same 19D CA' space
        item_scores: list[tuple[float, str]] = []
        for oid in self.item_ids:
            it = self.items[oid]
            o19 = self.project_bc_to_ca_space(it["v3_block_b_raw"], it["v3_block_c_raw"])
            item_scores.append((dot(q19, o19), oid))
        item_scores.sort(key=lambda t: (-t[0], t[1]))

        nearest = [
            {
                "id": oid,
                "similarity": round(sim, 4),
                "ca_col": self.ca_clusters["items"][oid]["primary"],
                "block_a_row": self.ca_clusters["items"][oid]["block_a_primary"],
                "b_tags": self.items[oid]["b_tags"],
            }
            for sim, oid in item_scores[:top_k]
        ]

        return {
            "assigned_ca": best_ca,
            "label_ko": self.matrix["col_meta"][best_ca]["label_ko"],
            "sim_primary": round(best_sim, 4),
            "secondary_hint": {
                "ca": sec_ca,
                "label_ko": self.matrix["col_meta"][sec_ca]["label_ko"],
                "sim": round(sec_sim, 4),
                "margin": round(best_sim - sec_sim, 4),
            },
            "warnings": warnings,
            "nearest_items": nearest,
        }

    def inspect_cell(self, row: str, col: str) -> dict[str, Any]:
        if row not in self.matrix["cells"]:
            raise KeyError(f"Unknown Block A row '{row}'. Valid: {sorted(self.matrix['cells'].keys())}")
        if col not in self.matrix["cells"][row]:
            raise KeyError(f"Unknown CA' col '{col}'. Valid: {sorted(self.matrix['col_meta'].keys())}")

        cell = self.matrix["cells"][row][col]
        col_meta = self.matrix["col_meta"][col]
        row_meta = self.matrix["row_meta"][row]

        # Lightweight rule-based composite-format reference:
        # Same Block A row + same dominant pat_6way + holds a core b_tag characteristic of this CA' col
        dom_pat = col_meta["dominant_pat"]
        col_core_b = self._dominant_b_tags_for_col(col)
        primary_set = set(cell["items"])
        composite_refs: list[dict[str, Any]] = []
        for oid in self.item_ids:
            if oid in primary_set:
                continue
            ca_info = self.ca_clusters["items"][oid]
            if ca_info["block_a_primary"] != row:
                continue
            it = self.items[oid]
            if it["pat_6way"] != dom_pat:
                continue
            overlap = sorted(set(it["b_tags"]) & col_core_b)
            if overlap:
                composite_refs.append(
                    {
                        "id": oid,
                        "primary_ca": ca_info["primary"],
                        "shared_core_b": overlap,
                        "b_tags": it["b_tags"],
                    }
                )

        return {
            "row": row,
            "row_meta": row_meta,
            "col": col,
            "col_meta": col_meta,
            "cell": cell,
            "composite_format_refs": composite_refs,
        }

    def _dominant_b_tags_for_col(self, col: str) -> set[str]:
        # Extract core B' tags with centroid weight >= 0.15 in this CA' column
        cvec = self.ca_centroids[col]
        return {self.b_dims[i] for i in range(7) if cvec[i] >= 0.15}

    def item_info(self, item_id: str) -> dict[str, Any]:
        if item_id not in self.items:
            raise KeyError(f"Item ID not found: {item_id}")
        it = self.items[item_id]
        ca_info = self.ca_clusters["items"][item_id]
        ba_items = self.block_a_clusters.get("items", {})
        ba_sec = ba_items.get(item_id, {}).get("secondary", []) if isinstance(ba_items, dict) else []
        return {
            "id": item_id,
            "dataset": it["dataset"],
            "primary_standard": it["primary_standard"],
            "block_a_primary": ca_info["block_a_primary"],
            "block_a_secondary": ba_sec,
            "ca_primary": ca_info["primary"],
            "ca_label_ko": self.matrix["col_meta"][ca_info["primary"]]["label_ko"],
            "ca_sim_primary": ca_info["sim_primary"],
            "ca_secondary_hint": ca_info["secondary_hint"],
            "pat_6way": it["pat_6way"],
            "hops": it["hops"],
            "b_tags": it["b_tags"],
            "b_multi_panel": it["b_multi_panel"],
            "cross_panel_link": it["cross_panel_link"],
            "hidden_masking": it["hidden_masking"],
        }

    def run_self_test(self) -> dict[str, Any]:
        # 1. Verify 287/287 CA' centroid reprojection agreement
        matches = 0
        mismatches: list[str] = []
        for oid in self.item_ids:
            it = self.items[oid]
            q19 = self.project_bc_to_ca_space(it["v3_block_b_raw"], it["v3_block_c_raw"])
            best_ca = max(self.ca_centroids.items(), key=lambda kv: dot(q19, kv[1]))[0]
            expected = self.ca_clusters["items"][oid]["primary"]
            if best_ca == expected:
                matches += 1
            else:
                mismatches.append(f"{oid}: expected={expected}, got={best_ca}")

        # 2. Verify all presets produce unit-norm 839D vectors
        sample_id = self.item_ids[0]
        preset_ok: dict[str, bool] = {}
        for pname in self.recipes["presets"]:
            w, p_ca, p_b7 = self.resolve_preset(pname)
            vec = self.build_item_vector(sample_id, w, p_ca, p_b7)
            preset_ok[pname] = len(vec) == 839 and abs(l2_norm(vec) - 1.0) < 1e-6

        return {
            "total_items": len(self.item_ids),
            "ca_reprojection_matches": matches,
            "ca_reprojection_exact": matches == len(self.item_ids),
            "mismatches": mismatches[:10],
            "presets_verified": preset_ok,
            "all_passed": matches == len(self.item_ids) and all(preset_ok.values()),
        }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Block A/B'/C' (v3_839d) manual vector query, CA' projection & cell lookup CLI"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("presets", help="List available validated presets")

    p_sim = sub.add_parser("similar", help="Find Top-K similar items by preset or custom weights")
    p_sim.add_argument("--id", required=True, help="Query question ID (e.g., kice-2028-sample-11)")
    p_sim.add_argument("--preset", default="default", help="Preset name (ignored if --weights is set)")
    p_sim.add_argument("--weights", nargs=3, type=float, metavar=("WA", "WB", "WC"), help="Custom A B' C' energy weights")
    p_sim.add_argument("--use-ca-subweights", action="store_true", help="Apply E_G4_15_sphe_K11 sub-weights to B'/C'")
    p_sim.add_argument("--b-core-only", action="store_true", help="Exclude b_multi_panel from Block B'")
    p_sim.add_argument("--same-row", action="store_true", help="Restrict to same Block A row")
    p_sim.add_argument("--same-col", action="store_true", help="Restrict to same CA' column")
    p_sim.add_argument("--dataset", default=None, help="Filter by dataset (e.g., kice2028, mocks2022)")
    p_sim.add_argument("--top-k", type=int, default=10, help="Number of results (default 10)")
    p_sim.add_argument("--json", action="store_true", dest="as_json", help="Output raw JSON")

    p_ca = sub.add_parser("assign-ca", help="Project Block B'/C' tags into frozen CA' (K=11) space")
    p_ca.add_argument("--pat", required=True, help="6-way pattern (e.g., quant_calc, entity_matching)")
    p_ca.add_argument("--hops", required=True, type=int, choices=[1, 2, 3], help="Reasoning hops (1, 2, or 3)")
    p_ca.add_argument("--b", required=True, help="Comma-separated Block B' tags (e.g., table,graph)")
    p_ca.add_argument("--multi-panel", action="store_true", help="Set b_multi_panel=1")
    p_ca.add_argument("--cross", action="store_true", help="Set c_cross_panel_link=1")
    p_ca.add_argument("--mask", type=float, default=0.0, choices=[0.0, 0.5, 1.0], help="c_hidden_masking (0.0, 0.5, 1.0)")
    p_ca.add_argument("--top-k", type=int, default=5, help="Nearest existing items to return")
    p_ca.add_argument("--json", action="store_true", dest="as_json", help="Output raw JSON")

    p_cell = sub.add_parser("cell", help="Inspect a Block A x CA' matrix cell")
    p_cell.add_argument("--row", required=True, help="Block A row ID (C00~C21)")
    p_cell.add_argument("--col", required=True, help="CA' column ID (CA_01~CA_11)")
    p_cell.add_argument("--json", action="store_true", dest="as_json", help="Output raw JSON")

    p_info = sub.add_parser("info", help="Show full Block A/B'/C' metadata for an item")
    p_info.add_argument("--id", required=True, help="Question ID")
    p_info.add_argument("--json", action="store_true", dest="as_json", help="Output raw JSON")

    sub.add_parser("self-test", help="Verify 287/287 CA' reprojection and all presets")

    args = parser.parse_args()
    tk = VectorToolkit()

    if args.cmd == "presets":
        for name, spec in tk.recipes["presets"].items():
            w = spec["weights"]
            print(f"- {name:22s} | A:B':C' = {w[0]:.3f}:{w[1]:.3f}:{w[2]:.3f} | {spec['purpose']}")
        return 0

    if args.cmd == "similar":
        res = tk.query_similar(
            item_id=args.id,
            preset=args.preset,
            weights=tuple(args.weights) if args.weights else None,
            use_ca_subweights=args.use_ca_subweights,
            b_core_7d_only=args.b_core_only,
            top_k=args.top_k,
            same_row=args.same_row,
            same_col=args.same_col,
            dataset_filter=args.dataset,
        )
        if args.as_json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            mode = f"weights={args.weights}" if args.weights else f"preset={args.preset}"
            print(f"[Query] {args.id} ({mode}, top_k={args.top_k})")
            for i, r in enumerate(res, 1):
                print(
                    f"  {i:2d}. {r['id']:22s} sim={r['similarity']:.4f} | "
                    f"{r['block_a_row']} x {r['ca_col']} | {r['pat_6way'].replace('c_pat_', '')}({r['hops']}h) | {','.join(r['b_tags'])}"
                )
        return 0

    if args.cmd == "assign-ca":
        res = tk.assign_ca(
            pat=args.pat,
            hops=args.hops,
            b_tags=args.b.split(","),
            multi_panel=args.multi_panel,
            cross_panel_link=args.cross,
            hidden_masking=args.mask,
            top_k=args.top_k,
        )
        if args.as_json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"[Assigned CA'] {res['assigned_ca']} ({res['label_ko']}) | sim={res['sim_primary']:.4f}")
            sh = res["secondary_hint"]
            print(f"[Secondary Hint] {sh['ca']} ({sh['label_ko']}) | sim={sh['sim']:.4f} | margin={sh['margin']:.4f}")
            for wmsg in res["warnings"]:
                print(f"[Warning] {wmsg}")
            print("[Nearest Items]")
            for i, r in enumerate(res["nearest_items"], 1):
                print(f"  {i}. {r['id']:22s} sim={r['similarity']:.4f} | {r['block_a_row']} x {r['ca_col']} | {','.join(r['b_tags'])}")
        return 0

    if args.cmd == "cell":
        res = tk.inspect_cell(args.row, args.col)
        if args.as_json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            c = res["cell"]
            print(f"[Cell] {res['row']} x {res['col']} ({res['col_meta']['label_ko']})")
            print(f"  Tier: {c['density_tier']} | Count: {c['count']} (KICE {c['kice_count']}, Mock {c['mock_count']})")
            print(f"  Anchor Medoid: {c['anchor_medoid']} | KICE Anchors: {c['kice_anchors']}")
            print(f"  Primary Items ({len(c['items'])}): {c['items']}")
            print(f"  Block A Secondary Bridges ({len(c['secondary_bridge_items'])}): {c['secondary_bridge_items']}")
            print(f"  Composite-Format Refs ({len(res['composite_format_refs'])}): {[r['id'] for r in res['composite_format_refs']]}")
            print(f"  Nearest CA' Fallbacks: {c['nearest_ca_fallbacks']}")
        return 0

    if args.cmd == "info":
        res = tk.item_info(args.id)
        if args.as_json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "self-test":
        res = tk.run_self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["all_passed"] else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
