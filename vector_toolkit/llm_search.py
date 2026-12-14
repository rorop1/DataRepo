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


def _render_neighbors_md(payload: dict[str, Any]) -> str:
    lines: list[str] = []
    q = payload["query"]
    lines.append(
        f"# Neighbors (`{q['preset']}`, weights={q['weights']}, count={payload['count']})"
    )
    lines.append(f"- Seeds: {', '.join(q['items'])}")
    if q.get("filters"):
        lines.append(f"- Filters: `{json.dumps(q['filters'], ensure_ascii=False)}`")
    lines.append("")
    if not payload["neighbors"]:
        lines.append("_No matching neighbors._")
        return "\n".join(lines)
    lines.append("| # | item_id | all | A | B | C | std | DCI | SP | hops | pat | b_tags | mask |")
    lines.append("|---:|---|---:|---:|---:|---:|---|---|---|---:|---|---|---:|")
    for idx, hit in enumerate(payload["neighbors"], start=1):
        sim = hit["similarity"]
        b_tags = ",".join(hit["b_tags"])
        lines.append(
            f"| {idx} | `{hit['item_id']}` | {sim['all']:.3f} | {sim['A']:.3f} | "
            f"{sim['B']:.3f} | {sim['C']:.3f} | `{hit['primary_standard']}` | "
            f"`{hit['dci_primary']}` | `{hit['sp_primary']}` | {hit['hops']} | "
            f"`{hit['pat_6way']}` | `{b_tags}` | {hit['hidden_masking']:.1f} |"
        )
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
        lines.append(
            f"### `{seed['item_id']}` | `{seed['primary_standard']}` | `{seed['dci_primary']}` | "
            f"`{seed['sp_primary']}` | {seed['hops']}hops | `{seed['pat_6way']}`"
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


def _cmd_neighbors(engine: V4SearchEngine, args: argparse.Namespace) -> dict[str, Any]:
    seed_ids = split_cli_tokens(args.items)
    stds = split_cli_tokens(args.std) or None
    b_tags = split_cli_tokens(args.b_tag) or None

    spec, seeds, hits = engine.search_neighbors(
        seed_ids,
        preset=args.preset,
        weights=args.weights,
        top_k=args.top_k,
        stds=stds,
        primary_only=args.primary_only,
        exclude_seed_stds=args.exclude_seed_stds,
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
    if args.min_hops is not None:
        filters["min_hops"] = args.min_hops
    if b_tags:
        filters["b_tags"] = b_tags
    if args.cross_panel is not None:
        filters["cross_panel"] = args.cross_panel
    if args.dataset:
        filters["dataset"] = args.dataset

    neighbors_out: list[dict[str, Any]] = []
    for h in hits:
        rec = engine.format_item_record(
            h.item,
            with_text=args.with_text,
            with_answer=args.with_answer,
        )
        rec["similarity"] = {
            "all": h.sim_all,
            "A": h.sim_a,
            "B": h.sim_b,
            "C": h.sim_c,
        }
        neighbors_out.append(rec)

    return {
        "query": {
            "items": [s.item_id for s in seeds],
            "preset": spec.name,
            "weights": [round(w, 4) for w in spec.weights],
            "use_sp_subweights": spec.use_sp_subweights,
            "b_core_7d_only": spec.b_core_7d_only,
            "top_k": args.top_k,
            "filters": filters,
        },
        "count": len(neighbors_out),
        "neighbors": neighbors_out,
    }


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
            "use_sp_subweights": spec.use_sp_subweights,
            "b_core_7d_only": spec.b_core_7d_only,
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
                "use_sp_subweights": spec.use_sp_subweights,
                "b_core_7d_only": spec.b_core_7d_only,
                "purpose": spec.purpose,
            }
            for name, spec in engine.presets.items()
        },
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

    sub = parser.add_subparsers(dest="command", required=True)

    # neighbors
    p_n = sub.add_parser("neighbors", help="Find top-K similar past items from 1..N seed items")
    p_n.add_argument("--items", nargs="+", required=True, help="Seed item_id(s), comma or space separated")
    p_n.add_argument("--preset", default="balanced", help="Preset name from vector_recipes.json")
    p_n.add_argument("--weights", default=None, help="Custom A:B:C weights (overrides --preset)")
    p_n.add_argument("--top-k", type=int, default=10, help="Number of neighbors to return")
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

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        engine = V4SearchEngine(db_path=args.db, recipes_path=args.recipes)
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
                lines = ["# Vector Presets", "", "| preset | weights | sp_subweights | b_core_7d | purpose |", "|---|---|---:|---:|---|"]
                for name, cfg in payload["presets"].items():
                    lines.append(
                        f"| `{name}` | `{cfg['weights']}` | {cfg['use_sp_subweights']} | "
                        f"{cfg['b_core_7d_only']} | {cfg['purpose']} |"
                    )
                out = "\n".join(lines)
            else:
                out = json.dumps(payload, ensure_ascii=False, indent=2)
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
