"""Track 1 LLM Search/Generate/Audit CLI over unified_v4_287.db.

Usage examples (PowerShell 5.1 & POSIX safe):
  python vector_toolkit/llm_search.py neighbors --items "mock-2026-09-g2-07,kice-2028-draft-09" --preset structure --top-k 10
  python vector_toolkit/llm_search.py standards --stds "10통과1-02-04,10통과1-03-05" --role generate
  python vector_toolkit/llm_search.py standards --stds "10통과1-02-04,10통과1-03-05" --role audit
  python vector_toolkit/llm_search.py fusion-pack --items "mock-2026-09-g2-07,kice-2028-draft-09" --stds "10통과1-02-04,10통과1-03-05" --preset structure --role generate
  python vector_toolkit/llm_search.py presets
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

# Ensure CWD-independent import of vector_toolkit
_SCRIPT_DIR = Path(__file__).resolve().parent
_DATA_ROOT = _SCRIPT_DIR.parent
if str(_DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(_DATA_ROOT))

from vector_toolkit.v4_search import (  # noqa: E402
    DEFAULT_DB_PATH,
    DEFAULT_RECIPES_PATH,
    DEFAULT_SLOT_CLUSTERS_PATH,
    VALID_ROLES,
    V4SearchEngine,
    split_cli_tokens,
)


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _fmt_sim(val: float | None) -> str:
    return f"{val:.3f}" if val is not None else "-"


def _render_neighbors_md(payload: dict[str, Any]) -> str:
    lines: list[str] = []
    q = payload["query"]
    active_w = payload.get("active_weights") or {}
    status = payload.get("support_status")
    status_str = f", status=`{status}`" if status else ""
    w_disp = active_w if active_w else q["weights"]
    lines.append(
        f"# Neighbors (`{q['preset']}`, active_weights={w_disp}, count={payload['count']}{status_str})"
    )
    if q.get("items"):
        lines.append(
            f"- Seeds (Content A): {', '.join(q['items'])}"
            if q.get("structure_items")
            else f"- Seeds: {', '.join(q['items'])}"
        )
    if q.get("structure_items"):
        lines.append(f"- Structure Seeds (Practice B+C): {', '.join(q['structure_items'])}")
    if q.get("query_attrs"):
        lines.append(f"- Query Attrs: `{json.dumps(q['query_attrs'], ensure_ascii=False)}`")
    if q.get("filters"):
        lines.append(f"- Filters: `{json.dumps(q['filters'], ensure_ascii=False)}`")
    lines.append("")

    show_e1 = "E1" in active_w or any(h["similarity"].get("E1") is not None for h in payload["neighbors"])
    show_d = "D" in active_w or any(h["similarity"].get("D") is not None for h in payload["neighbors"])

    def _table_header() -> list[str]:
        cols = ["#", "item_id", "all", "A", "B", "C"]
        aligns = ["---:", "---", "---:", "---:", "---:", "---:"]
        if show_e1:
            cols.append("E1")
            aligns.append("---:")
        if show_d:
            cols.append("D")
            aligns.append("---:")
            cols.append("P/Q/Sc")
            aligns.append("---")
        cols.extend(["대단원", "성취기준", "hops", "유형", "자료", "은닉", "오답률"])
        aligns.extend(["---", "---", "---:", "---", "---", "---:", "---:"])
        return ["| " + " | ".join(cols) + " |", "|" + "|".join(aligns) + "|"]

    def _table_row(idx_label: str, hit: dict[str, Any]) -> str:
        sim = hit["similarity"]
        b_tags = ",".join(t.removeprefix("b_") for t in hit["b_tags"])
        err_s = f"{hit['error_rate']:.1f}%" if hit.get("error_rate") is not None else "-"
        dom_s = hit.get("domain") or "-"
        cells = [
            idx_label,
            f"`{hit['item_id']}`",
            _fmt_sim(sim.get("all")),
            _fmt_sim(sim.get("A")),
            _fmt_sim(sim.get("B")),
            _fmt_sim(sim.get("C")),
        ]
        if show_e1:
            cells.append(_fmt_sim(sim.get("E1")))
        if show_d:
            cells.append(_fmt_sim(sim.get("D")))
            p_s = f"P{hit['page_num']}" if hit.get("page_num") is not None else "-"
            q_s = f"Q{hit['q_num']:02d}" if hit.get("q_num") is not None else "-"
            sc_s = f"{hit['score']:.1f}" if hit.get("score") is not None else "-"
            est_prefix = "~" if hit.get("slot_source") == "estimated" else ""
            cells.append(f"`{est_prefix}{p_s}/{q_s}/{sc_s}`")
        cells.extend(
            [
                dom_s,
                f"`{hit['primary_standard']}`",
                str(hit["hops"]),
                f"`{hit['pat_6way']}`",
                f"`{b_tags}`",
                f"{hit['hidden_masking']:.1f}",
                err_s,
            ]
        )
        return "| " + " | ".join(cells) + " |"

    if not payload["neighbors"]:
        if status == "abstain_no_support":
            min_s = q.get("filters", {}).get("min_sim")
            lines.append(
                f"_Abstained (`abstain_no_support`): no candidates met threshold (min_sim={min_s})._"
            )
            best = payload.get("best_below_threshold")
            if best:
                lines.append("")
                lines.append("### Best Below Threshold (참고용)")
                lines.extend(_table_header())
                lines.append(_table_row("ref", best))
        else:
            lines.append("_No matching neighbors._")
        return "\n".join(lines)

    lines.extend(_table_header())
    for idx, hit in enumerate(payload["neighbors"], start=1):
        lines.append(_table_row(str(idx), hit))
    if any("question" in h for h in payload["neighbors"]):
        lines.append("")
        lines.append("## Neighbor Texts")
        for hit in payload["neighbors"]:
            qobj = hit.get("question")
            if not qobj:
                continue
            lines.append(f"### `{hit['item_id']}` (`{hit['primary_standard']}`)")
            lines.append("```json")
            lines.append(json.dumps(qobj, ensure_ascii=False, indent=2))
            lines.append("```")
    return "\n".join(lines)


def _render_standards_md(payload: dict[str, Any]) -> str:
    lines: list[str] = [f"# Standards (role=`{payload['role']}`, count={payload['count']})", ""]
    for std in payload["standards"]:
        lines.append(f"## `{std['id']}` — {std.get('domain', '')}")
        lines.append(f"- **성취기준:** {std.get('standard_text', '')}")
        if std.get("explanation"):
            lines.append(f"- **해설:** {std['explanation']}")
        lines.append("```json")
        rest = {
            k: v
            for k, v in std.items()
            if k not in ("id", "subject", "parent_id", "domain", "standard_text", "explanation")
        }
        lines.append(json.dumps(rest, ensure_ascii=False, indent=2))
        lines.append("```")
        lines.append("")
    return "\n".join(lines)


def _render_fusion_pack_md(payload: dict[str, Any]) -> str:
    lines: list[str] = [
        f"# Fusion Pack (preset=`{payload['query']['preset']}`, role=`{payload['query']['role']}`)",
        f"- **Audit follow-up:** `{payload['audit_cmd']}`",
        "",
        "## 1. Seed Items",
    ]
    for seed in payload["seeds"]:
        err_s = f" | 오답률 {seed['error_rate']:.1f}%" if seed.get("error_rate") is not None else ""
        b_tags = ",".join(t.removeprefix("b_") for t in seed["b_tags"])
        lines.append(
            f"### `{seed['item_id']}` | {seed.get('domain', '')} | `{seed['primary_standard']}` | "
            f"{seed['hops']}hops | `{seed['pat_6way']}` | `{b_tags}` | mask={seed['hidden_masking']:.1f}{err_s}"
        )
        lines.append("```json")
        lines.append(json.dumps(seed, ensure_ascii=False, indent=2))
        lines.append("```")
    lines.append("")
    lines.append("## 2. Structural / Balanced Neighbors")
    lines.append(
        _render_neighbors_md(
            {
                "query": payload["query"],
                "count": len(payload["neighbors"]),
                "neighbors": payload["neighbors"],
            }
        )
    )
    lines.append("")
    lines.append("## 3. Target Standards")
    lines.append(
        _render_standards_md(
            {
                "role": payload["query"]["role"],
                "count": len(payload["standards"]),
                "standards": payload["standards"],
            }
        )
    )
    return "\n".join(lines)


def _format_neighbor_hit(
    engine: V4SearchEngine,
    h: Any,
    *,
    with_text: bool,
    with_answer: bool,
) -> dict[str, Any]:
    rec = engine.format_item_record(
        h.item,
        with_text=with_text,
        with_answer=with_answer,
    )
    sim_dict: dict[str, Any] = {
        "all": h.sim_all,
        "A": h.sim_a,
        "B": h.sim_b,
        "C": h.sim_c,
    }
    if h.sim_e1 is not None:
        sim_dict["E1"] = h.sim_e1
    if h.sim_d is not None:
        sim_dict["D"] = h.sim_d
    rec["similarity"] = sim_dict
    return rec


def _cmd_neighbors(engine: V4SearchEngine, args: argparse.Namespace) -> dict[str, Any]:
    seed_ids = split_cli_tokens(args.items) or None
    struct_ids = split_cli_tokens(args.structure_items) or None
    exclude_ids = split_cli_tokens(args.exclude_items) or None
    stds = split_cli_tokens(args.std) or None
    b_tags = split_cli_tokens(args.b_tag) or None
    query_b_tags = split_cli_tokens(args.query_b_tags) or None

    query_c: dict[str, Any] = {}
    if args.query_pat is not None:
        query_c["pat_6way"] = args.query_pat
    if args.query_hops is not None:
        query_c["hops"] = args.query_hops
    if args.query_masking is not None:
        query_c["hidden_masking"] = args.query_masking
    if args.query_cross_panel is not None:
        query_c["cross_panel_link"] = args.query_cross_panel

    query_e1: dict[str, Any] = {}
    if args.query_pres is not None:
        query_e1["presentation_type"] = args.query_pres
    if args.query_equiv is not None:
        query_e1["canonical_equiv_class"] = args.query_equiv

    query_slot: dict[str, Any] = {}
    if args.target_q is not None:
        query_slot["q_num"] = args.target_q
    if args.target_page is not None:
        query_slot["page_num"] = args.target_page
    if args.target_score is not None:
        query_slot["score"] = args.target_score

    spec, seeds, hits = engine.search_neighbors(
        seed_ids,
        structure_seed_ids=struct_ids,
        query_b_tags=query_b_tags,
        query_c=query_c or None,
        query_e1=query_e1 or None,
        query_slot=query_slot or None,
        preset=args.preset,
        weights=args.weights,
        w_e1=args.w_e1,
        w_d=args.w_d,
        top_k=args.top_k,
        stds=stds,
        primary_only=args.primary_only,
        exclude_seed_stds=args.exclude_seed_stds,
        exclude_items=exclude_ids,
        min_sim=args.min_sim,
        max_sim=args.max_sim,
        min_hops=args.min_hops,
        b_tags=b_tags,
        cross_panel=args.cross_panel,
        dataset=args.dataset,
        include_seeds=args.include_seeds,
    )

    filters: dict[str, Any] = {}
    if stds:
        filters["stds"] = [engine.normalize_std_id(s) for s in stds]
        filters["primary_only"] = bool(args.primary_only)
    if args.exclude_seed_stds:
        filters["exclude_seed_stds"] = True
    if exclude_ids:
        filters["exclude_items"] = exclude_ids
    if args.min_sim is not None:
        filters["min_sim"] = args.min_sim
    if args.max_sim is not None:
        filters["max_sim"] = args.max_sim
    if args.min_hops is not None:
        filters["min_hops"] = args.min_hops
    if b_tags:
        filters["b_tags"] = b_tags
    if args.cross_panel is not None:
        filters["cross_panel"] = args.cross_panel
    if args.dataset:
        filters["dataset"] = args.dataset

    query_attrs: dict[str, Any] = {}
    if query_b_tags:
        query_attrs["b_tags"] = query_b_tags
    if query_c:
        query_attrs["C"] = query_c
    if query_e1:
        query_attrs["E1"] = query_e1
    if query_slot:
        query_attrs["D"] = query_slot

    neighbors_out = [
        _format_neighbor_hit(engine, h, with_text=args.with_text, with_answer=args.with_answer)
        for h in hits
    ]

    meta = engine.last_search_meta
    best_below_hit = meta.get("best_below_threshold")
    best_below_out = (
        _format_neighbor_hit(engine, best_below_hit, with_text=False, with_answer=False)
        if best_below_hit is not None
        else None
    )

    query_obj: dict[str, Any] = {
        "items": [s.item_id for s in seeds],
        "preset": spec.name,
        "weights": [round(w, 4) for w in spec.weights],
        "mode": spec.mode,
        "top_k": args.top_k,
        "filters": filters,
    }
    if struct_ids:
        query_obj["structure_items"] = struct_ids
    if query_attrs:
        query_obj["query_attrs"] = query_attrs

    out_payload: dict[str, Any] = {
        "query": query_obj,
        "active_weights": meta.get("active_weights", {}),
        "support_status": meta.get("support_status"),
        "total_candidates": meta.get("total_candidates", len(neighbors_out)),
        "count": len(neighbors_out),
        "neighbors": neighbors_out,
    }
    if meta.get("n_skipped_missing_slot"):
        out_payload["n_skipped_missing_slot"] = meta["n_skipped_missing_slot"]
    if best_below_out is not None:
        out_payload["best_below_threshold"] = best_below_out
    return out_payload


def _cmd_standards(engine: V4SearchEngine, args: argparse.Namespace) -> dict[str, Any]:
    std_ids = split_cli_tokens(args.stds) or None
    records = engine.get_standards(std_ids, role=args.role)
    return {
        "role": args.role,
        "count": len(records),
        "standards": records,
    }


def _cmd_fusion_pack(engine: V4SearchEngine, args: argparse.Namespace) -> dict[str, Any]:
    seed_ids = split_cli_tokens(args.items)
    if len(seed_ids) > 4:
        raise ValueError(f"fusion-pack accepts 1..4 seed items, got {len(seed_ids)}")
    seeds = engine.resolve_seed_items(seed_ids)

    raw_stds = split_cli_tokens(args.stds)
    if raw_stds:
        target_std_ids = list(dict.fromkeys(engine.normalize_std_id(s) for s in raw_stds))
    else:
        target_std_ids = list(
            dict.fromkeys(s.primary_standard for s in seeds if s.primary_standard)
        )

    b_tags = split_cli_tokens(args.b_tag) or None
    neighbor_stds = target_std_ids if args.filter_by_stds else None

    spec, seeds, hits = engine.search_neighbors(
        seed_ids,
        preset=args.preset,
        weights=args.weights,
        top_k=args.top_k,
        stds=neighbor_stds,
        min_hops=args.min_hops,
        b_tags=b_tags,
        cross_panel=args.cross_panel,
        dataset=args.dataset,
        include_seeds=False,
    )

    seed_records = [
        engine.format_item_record(s, with_text=True, with_answer=args.with_answer)
        for s in seeds
    ]
    neighbor_records: list[dict[str, Any]] = []
    for h in hits:
        rec = engine.format_item_record(
            h.item,
            with_text=args.neighbors_with_text,
            with_answer=args.with_answer,
        )
        rec["similarity"] = {
            "all": h.sim_all,
            "A": h.sim_a,
            "B": h.sim_b,
            "C": h.sim_c,
        }
        neighbor_records.append(rec)

    std_records = engine.get_standards(target_std_ids, role=args.role)
    stds_csv = ",".join(target_std_ids)
    audit_cmd = f'python vector_toolkit/llm_search.py standards --stds "{stds_csv}" --role audit'

    return {
        "query": {
            "items": [s.item_id for s in seeds],
            "stds": target_std_ids,
            "preset": spec.name,
            "weights": [round(w, 4) for w in spec.weights],
            "mode": spec.mode,
            "role": args.role,
            "top_k": args.top_k,
            "filter_by_stds": bool(args.filter_by_stds),
        },
        "seeds": seed_records,
        "neighbors": neighbor_records,
        "standards": std_records,
        "audit_cmd": audit_cmd,
    }


def _cmd_presets(engine: V4SearchEngine) -> dict[str, Any]:
    return {
        "count": len(engine.presets),
        "presets": {
            name: {
                "weights": [round(w, 4) for w in spec.weights],
                "mode": spec.mode,
                "purpose": spec.purpose,
            }
            for name, spec in engine.presets.items()
        },
    }


def _render_slot_md(payload: dict[str, Any]) -> str:
    mode = payload.get("mode")
    lines: list[str] = []
    if mode == "list":
        lines.append(
            f"# Exam-Slot Summary (`{payload['champion_name']}`, observed={payload['observed_count']}, projected={payload['projected_count']})"
        )
        lines.append("")
        lines.append("| slot | 설명 | Q범위 | 배점 | 실측(KICE) | 투영 | 평균 hops | 평균 은닉 |")
        lines.append("|---|---|---|---:|---:|---:|---:|---:|")
        for s in payload["slots"]:
            lines.append(
                f"| `{s['slot_id']}` | {s['label_ko']} | Q{s['q_min']:02d}-Q{s['q_max']:02d} | {s['score']} | "
                f"{s['n_observed']}({s['n_kice']}) | {s['n_projected']} | {s['avg_hops']:.2f} | {s['avg_masking']:.2f} |"
            )
        return "\n".join(lines)

    q = payload["query"]
    if mode == "discrete_slot":
        lines.append(f"# Slot Search: `{q['slot_id']}` — {q['label_ko']} (count={payload['count']})")
    else:
        sc_str = f", score={q['target_score']}" if q.get("target_score") is not None else ""
        proj_str = f", max_proj={q['max_proj_ratio']:.2f}" if q.get("include_projected") else ""
        lines.append(
            f"# Kernel Field Search: `Q{q['target_q']:02d}` (P{q['target_page']}{sc_str}, αA={q['alpha_a']:.2f}{proj_str}, nearest=`{q['nearest_slot']}`, count={payload['count']})"
        )
    lines.append("")
    if not payload["hits"]:
        lines.append("_No matching items._")
        return "\n".join(lines)
    lines.append("| # | item_id | src | slot | P/Q/Sc | rank | PosFit | AFit | BCFit | 대단원 | 성취기준 | hops | 유형 | 자료 | 은닉 | 오답률 |")
    lines.append("|---:|---|---|---|---|---:|---:|---:|---:|---|---|---:|---|---|---:|---:|")
    for idx, h in enumerate(payload["hits"], start=1):
        p_str = f"P{h['page']}" if h.get("page") is not None else "-"
        q_str = f"Q{h['q_num']:02d}" if h.get("q_num") is not None else "-"
        s_str = f"{h['score']:.1f}" if h.get("score") is not None else "-"
        pos_s = f"{h['pos_fit']:.2f}" if h.get("pos_fit") is not None else "-"
        src_s = "obs" if h["slot_source"] == "observed" else "proj"
        b_tags = ",".join(t.removeprefix("b_") for t in h["b_tags"])
        err_s = f"{h['error_rate']:.1f}%" if h.get("error_rate") is not None else "-"
        dom_s = h.get("domain") or "-"
        lines.append(
            f"| {idx} | `{h['item_id']}` | {src_s} | `{h['slot_id']}` | `{p_str}/{q_str}/{s_str}` | "
            f"{h['rank_score']:.3f} | {pos_s} | {h['a_fit']:.3f} | {h['bc_fit']:.3f} | "
            f"{dom_s} | `{h['primary_standard']}` | {h['hops']} | `{h['pat_6way']}` | `{b_tags}` | {h['hidden_masking']:.1f} | {err_s} |"
        )
    if any("question" in h for h in payload["hits"]):
        lines.append("")
        lines.append("## Item Texts")
        for h in payload["hits"]:
            qobj = h.get("question")
            if not qobj:
                continue
            lines.append(f"### `{h['item_id']}` (`{h['slot_id']}`, `{h['primary_standard']}`)")
            lines.append("```json")
            lines.append(json.dumps(qobj, ensure_ascii=False, indent=2))
            lines.append("```")
    return "\n".join(lines)


def _cmd_slot(engine: V4SearchEngine, args: argparse.Namespace) -> dict[str, Any]:
    if args.list:
        data = engine.list_slots()
        data["mode"] = "list"
        return data

    has_slot = bool(args.slot)
    has_q = args.target_q is not None
    if has_slot == has_q:
        raise ValueError("Specify exactly one of --list, --slot <SLOT_ID>, or --target-q <1..25>")

    stds = split_cli_tokens(args.std) or None
    dcis = split_cli_tokens(args.dci) or None
    b_tags = split_cli_tokens(args.b_tag) or None

    if has_slot:
        slot_meta, hits = engine.search_by_slot(
            args.slot,
            include_projected=args.include_projected,
            min_prob=args.min_prob,
            top_k=args.top_k,
            stds=stds,
            primary_only=args.primary_only,
            dcis=dcis,
            min_hops=args.min_hops,
            b_tags=b_tags,
            cross_panel=args.cross_panel,
            dataset=args.dataset,
        )
        mode = "discrete_slot"
        query_meta = {
            "slot_id": slot_meta["slot_id"],
            "label_ko": slot_meta["label_ko"],
            "include_projected": args.include_projected,
            "min_prob": args.min_prob,
        }
    else:
        query_meta, hits = engine.search_by_kernel(
            args.target_q,
            target_score=args.target_score,
            target_page=args.target_page,
            alpha_a=args.alpha_a,
            sigma_q=args.sigma_q,
            sigma_p=args.sigma_p,
            sigma_s=args.sigma_s,
            include_projected=args.include_projected,
            max_proj_ratio=args.max_proj_ratio,
            w_pos=args.w_pos,
            top_k=args.top_k,
            stds=stds,
            primary_only=args.primary_only,
            dcis=dcis,
            min_hops=args.min_hops,
            b_tags=b_tags,
            cross_panel=args.cross_panel,
            dataset=args.dataset,
        )
        mode = "kernel_field"

    records = []
    for h in hits:
        rec = engine.format_item_record(
            h.item,
            with_text=args.with_text,
            with_answer=args.with_answer,
        )
        rec.update(
            {
                "slot_id": h.slot_id,
                "slot_source": h.slot_source,
                "page": h.page,
                "rank_score": h.rank_score,
                "pos_fit": h.pos_fit,
                "a_fit": h.a_fit,
                "bc_fit": h.bc_fit,
                "prob_dual": h.prob_dual,
                "prob_a": h.prob_a,
                "prob_bc": h.prob_bc,
            }
        )
        records.append(rec)

    return {
        "mode": mode,
        "query": query_meta,
        "count": len(records),
        "hits": records,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="llm_search.py",
        description="Track 1 LLM search, role-separated standards, and fusion-pack CLI over unified_v4_287.db.",
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Path to unified_v4_287.db")
    parser.add_argument(
        "--recipes",
        type=Path,
        default=DEFAULT_RECIPES_PATH,
        help="Path to vector_recipes.json",
    )
    parser.add_argument(
        "--slots-json",
        type=Path,
        default=DEFAULT_SLOT_CLUSTERS_PATH,
        help="Path to slot_clusters_v1.json",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # neighbors
    p_n = sub.add_parser("neighbors", help="Find top-K similar past items via late-fusion (A cosine, B Jaccard, C Gower, E1, D slot)")
    p_n.add_argument("--items", nargs="+", default=None, help="Seed item_id(s) (optional if --query-* / --target-* attributes are given)")
    p_n.add_argument("--structure-items", nargs="+", default=None, help="Optional orthogonal Practice/Structure (Block B+C+E1) seed item_id(s)")
    p_n.add_argument("--query-b-tags", nargs="+", default=None, help="Query Block B tag(s) for Jaccard similarity (overrides/seedless)")
    p_n.add_argument("--query-pat", default=None, help="Query Block C pat_6way for Gower similarity")
    p_n.add_argument("--query-hops", type=int, default=None, help="Query Block C hops (1..3) for Gower similarity")
    p_n.add_argument("--query-masking", type=float, default=None, help="Query Block C hidden_masking (0.0..1.0) for Gower similarity")
    p_n.add_argument("--query-cross-panel", type=int, choices=[0, 1], default=None, help="Query Block C cross_panel_link (0 or 1)")
    p_n.add_argument("--query-pres", default=None, help="Query Block E1 presentation_type (gnd_combo, student_abc_combo, other)")
    p_n.add_argument("--query-equiv", default=None, help="Query Block E1 canonical_equiv_class (C1..C6)")
    p_n.add_argument("--target-q", type=int, default=None, help="Query Block D target question number (1..25)")
    p_n.add_argument("--target-page", type=int, default=None, help="Query Block D target page (1..6)")
    p_n.add_argument("--target-score", type=float, default=None, help="Query Block D target score (1.5, 2.0, 2.5)")
    p_n.add_argument("--preset", default="balanced", help="Preset name from vector_recipes.json")
    p_n.add_argument("--weights", default=None, help="Custom A:B:C weights (overrides --preset)")
    p_n.add_argument("--w-e1", type=float, default=None, help="Optional weight for Block E1 (auto 0.15 when --query-pres/--query-equiv set)")
    p_n.add_argument("--w-d", type=float, default=None, help="Optional weight for Block D slot distance (auto 0.25 when --target-* set)")
    p_n.add_argument("--top-k", type=int, default=10, help="Number of neighbors to return")
    p_n.add_argument("--min-sim", type=float, default=None, help="Minimum combined similarity (all) for band-pass search")
    p_n.add_argument("--max-sim", type=float, default=None, help="Maximum combined similarity (all) for band-pass search")
    p_n.add_argument("--exclude-items", nargs="+", default=None, help="Item ID(s) to exclude from results")
    p_n.add_argument("--std", nargs="+", default=None, help="Filter by standard ID(s)")
    p_n.add_argument("--primary-only", action="store_true", help="Match --std against primary_standard only")
    p_n.add_argument("--exclude-seed-stds", action="store_true", help="Exclude candidates sharing seed primary_standard")
    p_n.add_argument("--min-hops", type=int, default=None, help="Minimum reasoning hops (1..3)")
    p_n.add_argument("--b-tag", nargs="+", default=None, help="Required b_tag(s) (AND semantics)")
    p_n.add_argument("--cross-panel", type=int, choices=[0, 1], default=None, help="Filter by cross_panel_link (0 or 1)")
    p_n.add_argument("--dataset", default=None, help="Filter by dataset (e.g. kice2028, mocks2022)")
    p_n.add_argument("--include-seeds", action="store_true", help="Include seed items in results")
    p_n.add_argument("--with-text", action="store_true", help="Include sanitized question_json text")
    p_n.add_argument("--with-answer", action="store_true", help="Include answer/intent/explanation")
    p_n.add_argument("--format", choices=["json", "md"], default="json", help="Output format")

    # standards
    p_s = sub.add_parser("standards", help="Query standards with role separation (generate / audit / full)")
    p_s.add_argument("--stds", nargs="+", default=None, help="Standard ID(s) (omit for all 31)")
    p_s.add_argument("--role", choices=list(VALID_ROLES), default="generate", help="Projection role")
    p_s.add_argument("--format", choices=["json", "md"], default="json", help="Output format")

    # fusion-pack
    p_f = sub.add_parser("fusion-pack", help="One-shot bundle: seeds + neighbors + role-projected standards")
    p_f.add_argument("--items", nargs="+", required=True, help="1..4 seed item_id(s), comma or space separated")
    p_f.add_argument("--stds", nargs="+", default=None, help="Target standard ID(s); defaults to seed primary standards")
    p_f.add_argument("--preset", default="structure", help="Preset name for neighbor search")
    p_f.add_argument("--weights", default=None, help="Custom A:B:C weights (overrides --preset)")
    p_f.add_argument("--role", choices=list(VALID_ROLES), default="generate", help="Role for standards section")
    p_f.add_argument("--top-k", type=int, default=8, help="Number of neighbors to include")
    p_f.add_argument("--filter-by-stds", action="store_true", help="Restrict neighbor search to --stds")
    p_f.add_argument("--min-hops", type=int, default=None, help="Minimum reasoning hops for neighbors")
    p_f.add_argument("--b-tag", nargs="+", default=None, help="Required b_tag(s) for neighbors")
    p_f.add_argument("--cross-panel", type=int, choices=[0, 1], default=None, help="Filter neighbors by cross_panel_link")
    p_f.add_argument("--dataset", default=None, help="Filter neighbors by dataset")
    p_f.add_argument("--neighbors-with-text", action="store_true", help="Include sanitized question text for neighbors")
    p_f.add_argument("--with-answer", action="store_true", help="Include answer/intent/explanation")
    p_f.add_argument("--format", choices=["json", "md"], default="json", help="Output format")

    # presets
    p_p = sub.add_parser("presets", help="List available vector presets from vector_recipes.json")
    p_p.add_argument("--format", choices=["json", "md"], default="json", help="Output format")

    # slot (3rd axis: discrete SLOT_01..08 + continuous 1..25 kernel field)
    p_sl = sub.add_parser(
        "slot",
        help="Search by Exam-Slot (SLOT_01..08) or continuous 1..25 kernel field (Block A/B/C read-only)",
    )
    p_sl.add_argument("--list", action="store_true", help="List all 8 discrete exam slots with metadata")
    p_sl.add_argument("--slot", default=None, help="Discrete slot ID (e.g. SLOT_08 or 8)")
    p_sl.add_argument("--target-q", type=int, default=None, help="Target question number (1..25) for continuous kernel search")
    p_sl.add_argument("--target-score", type=float, default=None, help="Optional target score (1.5, 2.0, or 2.5)")
    p_sl.add_argument("--target-page", type=int, default=None, help="Optional target page (1..6); inferred from target-q if omitted")
    p_sl.add_argument("--alpha-a", type=float, default=None, help="Kernel blend weight for Block A vs BC (default 0.40)")
    p_sl.add_argument("--sigma-q", type=float, default=None, help="Kernel bandwidth for q_num (default 0.14)")
    p_sl.add_argument("--sigma-p", type=float, default=None, help="Kernel bandwidth for page (default 0.25)")
    p_sl.add_argument("--sigma-s", type=float, default=None, help="Kernel bandwidth for score (default 0.15)")
    p_sl.add_argument("--include-projected", action="store_true", help="Include 162 projected G1/draft items alongside 125 observed full-range items")
    p_sl.add_argument("--max-proj-ratio", type=float, default=0.40, help="Max projected item ratio in top-K for kernel search when --include-projected is set (default 0.40)")
    p_sl.add_argument("--w-pos", type=float, default=0.13, help="Observed PosFit^1.5 bonus weight in kernel search (default 0.13)")
    p_sl.add_argument("--min-prob", type=float, default=0.15, help="Min dual probability for projected items in discrete --slot search")
    p_sl.add_argument("--top-k", type=int, default=15, help="Max items to return")
    p_sl.add_argument("--std", nargs="+", default=None, help="Filter by standard ID(s)")
    p_sl.add_argument("--primary-only", action="store_true", help="Match --std against primary_standard only")
    p_sl.add_argument("--dci", nargs="+", default=None, help="Filter by DCI cluster ID(s) (e.g. DCI_18)")
    p_sl.add_argument("--min-hops", type=int, default=None, help="Minimum reasoning hops (1..3)")
    p_sl.add_argument("--b-tag", nargs="+", default=None, help="Required b_tag(s) (AND semantics)")
    p_sl.add_argument("--cross-panel", type=int, choices=[0, 1], default=None, help="Filter by cross_panel_link (0 or 1)")
    p_sl.add_argument("--dataset", default=None, help="Filter by dataset")
    p_sl.add_argument("--with-text", action="store_true", help="Include sanitized question_json text")
    p_sl.add_argument("--with-answer", action="store_true", help="Include answer/intent/explanation")
    p_sl.add_argument("--format", choices=["json", "md"], default="json", help="Output format")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        engine = V4SearchEngine(
            db_path=args.db,
            recipes_path=args.recipes,
            slot_clusters_path=args.slots_json,
        )
        if args.command == "neighbors":
            payload = _cmd_neighbors(engine, args)
            out = _render_neighbors_md(payload) if args.format == "md" else json.dumps(payload, ensure_ascii=False, indent=2)
        elif args.command == "standards":
            payload = _cmd_standards(engine, args)
            out = _render_standards_md(payload) if args.format == "md" else json.dumps(payload, ensure_ascii=False, indent=2)
        elif args.command == "fusion-pack":
            payload = _cmd_fusion_pack(engine, args)
            out = _render_fusion_pack_md(payload) if args.format == "md" else json.dumps(payload, ensure_ascii=False, indent=2)
        elif args.command == "presets":
            payload = _cmd_presets(engine)
            if args.format == "md":
                lines = ["# Vector Presets", "", "| preset | weights | mode | purpose |", "|---|---|---|---|"]
                for name, cfg in payload["presets"].items():
                    lines.append(
                        f"| `{name}` | `{cfg['weights']}` | `{cfg['mode']}` | {cfg['purpose']} |"
                    )
                out = "\n".join(lines)
            else:
                out = json.dumps(payload, ensure_ascii=False, indent=2)
        elif args.command == "slot":
            payload = _cmd_slot(engine, args)
            out = _render_slot_md(payload) if args.format == "md" else json.dumps(payload, ensure_ascii=False, indent=2)
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    try:
        print(out)
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
