#!/usr/bin/env python3
"""Stage B Approved Item Pool Ingest CLI (SPEC-algo-v31 §3.2 / SPEC-algo-v32).

Validates a Human-Gate approved B2 draft + isolated blind tags via StageBVerifier
and ingests its 820D+8D+11D vectors, flattened lexical text, and metadata into
generated_pool/<item_id>.json so subsequent items check vector + lexical overlap
against previously approved items (closed loop).

Zero external dependencies (Python stdlib only).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

STAGE_B_DIR = Path(__file__).resolve().parent
DATA_ROOT = STAGE_B_DIR.parent
if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

from stage_b.verify_draft import (  # noqa: E402
    DEFAULT_GENERATED_POOL,
    StageBVerifier,
    extract_draft_texts,
    validate_and_extract_blind_tags,
    validate_draft_schema,
)

ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _assert_finite_vec(vec: list[float], expected_len: int, name: str) -> list[float]:
    if not isinstance(vec, list) or len(vec) != expected_len:
        raise ValueError(f"Vector '{name}' length mismatch: expected {expected_len}, got {len(vec) if isinstance(vec, list) else type(vec).__name__}")
    out = [float(x) for x in vec]
    if not all(math.isfinite(x) for x in out):
        raise ValueError(f"Vector '{name}' contains non-finite values.")
    return out


def ingest_item(
    *,
    auditor_context: dict[str, Any],
    draft_doc: dict[str, Any],
    blind_doc: dict[str, Any],
    item_id: str,
    pool_dir: Path = DEFAULT_GENERATED_POOL,
    force: bool = False,
    allow_human_cleared_revise: bool = False,
    data_root: Path = DATA_ROOT,
) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    """Validate and atomically write an approved item into pool_dir/<item_id>.json."""
    if not ITEM_ID_RE.match(item_id):
        raise ValueError(f"Invalid item_id '{item_id}': must match ^[A-Za-z0-9_-]+$ (no path traversal).")

    pool_dir = Path(pool_dir)
    out_path = pool_dir / f"{item_id}.json"
    if out_path.exists() and not force:
        raise FileExistsError(f"Pool item '{out_path}' already exists. Pass --force to overwrite.")

    draft_errors = validate_draft_schema(draft_doc, stage="b2")
    if draft_errors:
        raise ValueError("Invalid B2 draft JSON: " + " | ".join(draft_errors))

    blind_norm, blind_errors = validate_and_extract_blind_tags(blind_doc)
    if blind_errors:
        raise ValueError("Invalid blind-tags JSON: " + " | ".join(blind_errors))

    lexical_text, audit_text = extract_draft_texts(draft_doc, stage="b2")
    if not lexical_text.strip():
        raise ValueError("Extracted draft_text is empty.")

    verifier = StageBVerifier(data_root=data_root)
    exclude_ids = {item_id} if force else None
    report = verifier.verify(
        auditor_context=auditor_context,
        pat=blind_norm["pat"],
        hops=blind_norm["hops"],
        b_tags=blind_norm["b_tags"],
        multi_panel=blind_norm["multi_panel"],
        cross_panel_link=blind_norm["cross_panel_link"],
        hidden_masking=blind_norm["hidden_masking"],
        stage="b2",
        draft_text=lexical_text,
        audit_text=audit_text,
        pool_dir=pool_dir,
        exclude_pool_ids=exclude_ids,
        author_answer=draft_doc.get("answer"),
        solved_answer=blind_norm["solved_answer"],
        ambiguity_flags=blind_norm["ambiguity_flags"],
        semantic_guard_violations=blind_norm["semantic_guard_violations"],
    )

    verdict = report["verdict"]
    if verdict == "FAIL":
        raise ValueError(f"Cannot ingest FAIL item '{item_id}': {'; '.join(report['reasons'])}")
    if verdict == "REVISE":
        if not allow_human_cleared_revise:
            raise ValueError(
                f"Item '{item_id}' has verdict REVISE ({'; '.join(report['reasons'])}). "
                "Pass --allow-human-cleared-revise only after explicit human review."
            )
        inv_ok = bool(report["invariants"]["passed"])
        fid_ok = bool(report["ca_reprojection"]["fidelity_pass"])
        lex_ok = (report.get("lexical_check") or {}).get("status") != "LEXICAL_OVERLAP_WARNING"
        if not (inv_ok and fid_ok and lex_ok):
            raise ValueError(
                f"REVISE item '{item_id}' does not meet minimum clearance requirements "
                f"(invariants={inv_ok}, fidelity={fid_ok}, lexical_ok={lex_ok})."
            )

    meta = auditor_context["meta"]
    target_row = meta["resolved_block_a_row"]
    target_ca = auditor_context["target_ca"]
    block_a_vec = _assert_finite_vec(verifier.block_a_centroids[target_row], 820, "block_a")
    b_raw, c_raw, _, _ = verifier.build_bc_raw(
        pat=blind_norm["pat"],
        hops=blind_norm["hops"],
        b_tags=blind_norm["b_tags"],
        multi_panel=blind_norm["multi_panel"],
        cross_panel_link=blind_norm["cross_panel_link"],
        hidden_masking=blind_norm["hidden_masking"],
    )
    b_raw = _assert_finite_vec(b_raw, 8, "v3_block_b_raw")
    c_raw = _assert_finite_vec(c_raw, 11, "v3_block_c_raw")

    record: dict[str, Any] = {
        "id": item_id,
        "block_a": block_a_vec,
        "v3_block_b_raw": b_raw,
        "v3_block_c_raw": c_raw,
        "draft_text": lexical_text,
        "meta": {
            "block_a_row": target_row,
            "target_ca": target_ca,
            "mode": meta.get("resolved_mode"),
            "primary_standard": meta.get("primary_standard"),
            "ingested_at": dt.datetime.now().isoformat(timespec="seconds"),
            "verdict": verdict,
        },
    }

    pool_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(out_path)
    return out_path, record, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest Human-Gate approved B2 item into generated_pool/")
    parser.add_argument("--run-dir", default=None, help="Stage A run directory containing auditor_context.json")
    parser.add_argument("--auditor-context", default=None, help="Explicit path to auditor_context.json")
    parser.add_argument("--draft-json", required=True, help="Approved B2 draft JSON file")
    parser.add_argument("--blind-tags-json", required=True, help="Isolated Blind Critic JSON file")
    parser.add_argument("--item-id", required=True, help="Unique item ID matching ^[A-Za-z0-9_-]+$")
    parser.add_argument("--pool-dir", default=str(DEFAULT_GENERATED_POOL), help="Target generated_pool directory")
    parser.add_argument("--force", action="store_true", help="Overwrite existing pool item (excludes self during check)")
    parser.add_argument(
        "--allow-human-cleared-revise",
        action="store_true",
        help="Allow ingesting REVISE item after human review (still requires invariants, fidelity, and no plagiarism)",
    )

    args = parser.parse_args(argv)

    if args.auditor_context:
        aud_path = Path(args.auditor_context)
    elif args.run_dir:
        aud_path = Path(args.run_dir) / "auditor_context.json"
    else:
        parser.error("Either --run-dir or --auditor-context is required.")

    aud_ctx = json.loads(aud_path.read_text(encoding="utf-8"))
    draft_doc = json.loads(Path(args.draft_json).read_text(encoding="utf-8"))
    blind_doc = json.loads(Path(args.blind_tags_json).read_text(encoding="utf-8"))

    try:
        out_path, record, report = ingest_item(
            auditor_context=aud_ctx,
            draft_doc=draft_doc,
            blind_doc=blind_doc,
            item_id=args.item_id,
            pool_dir=Path(args.pool_dir),
            force=args.force,
            allow_human_cleared_revise=args.allow_human_cleared_revise,
        )
    except (ValueError, FileExistsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "status": "INGESTED",
                "item_id": record["id"],
                "path": str(out_path),
                "verdict": report["verdict"],
                "cell": f"{record['meta']['block_a_row']}x{record['meta']['target_ca']}",
                "mode": record["meta"]["mode"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
