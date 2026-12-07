"""Stage 0 on-demand past-item Z_core_past / Z_nuisance_past extractor and incremental cache."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from agy_lm import DEFAULT_GEN_MODEL, AgyCLIModel
from data_loader import WORKSPACE_ROOT, build_topic_disjoint_splits
from schemas import call_lm_json, extract_json_object

DEFAULT_CACHE_PATH = WORKSPACE_ROOT / "03_gepa" / "cache" / "anchor_z_cache.json"

ANCHOR_Z_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["z_core_past", "z_nuisance_past"],
    "properties": {
        "z_core_past": {
            "type": "object",
            "additionalProperties": False,
            "required": ["core_proposition", "reasoning_skeleton", "masking_pattern", "trap_logic"],
            "properties": {
                "core_proposition": {"type": "string"},
                "reasoning_skeleton": {"type": "string"},
                "masking_pattern": {"type": "string"},
                "trap_logic": {"type": "string"},
            },
        },
        "z_nuisance_past": {
            "type": "object",
            "additionalProperties": False,
            "required": ["surface_materials", "table_headers", "apparatus_names", "context_setting"],
            "properties": {
                "surface_materials": {"type": "array", "items": {"type": "string"}},
                "table_headers": {"type": "array", "items": {"type": "string"}},
                "apparatus_names": {"type": "array", "items": {"type": "string"}},
                "context_setting": {"type": "string"},
            },
        },
    },
}


def _extract_json(raw: str) -> dict[str, Any]:
    parsed = extract_json_object(raw, expected_keys=("z_core_past", "z_nuisance_past"))
    if parsed is None:
        raise ValueError(f"Could not extract valid JSON object from anchor extractor output: {raw[:200]}")
    return parsed


def extract_anchor_z(anchor: dict[str, Any], lm: Any) -> dict[str, Any]:
    """Extract Z_core_past (reasoning skeleton) and Z_nuisance_past (surface vocabulary) for one anchor."""
    prompt = (
        "다음 통합과학 기출 문항을 분석해 (1) 불변의 추론 골격(z_core_past)과 "
        "(2) 새 문항 출제 시 피해야 할 표면 소재·표 제목·장치 어휘(z_nuisance_past)를 JSON으로 추출하라.\n\n"
        f"[문항 ID: {anchor.get('item_id', '')}]\n"
        f"{anchor.get('snippet', '')}\n\n"
        '출력 JSON 형식: {"z_core_past": {"core_proposition": "...", "reasoning_skeleton": "...", '
        '"masking_pattern": "...", "trap_logic": "..."}, '
        '"z_nuisance_past": {"surface_materials": [], "apparatus_and_setup": [], '
        '"table_headers_or_axes": [], "context_setting": "..."}}'
    )
    raw, parsed, _ = call_lm_json(
        lm,
        prompt,
        ANCHOR_Z_SCHEMA,
        expected_keys=("z_core_past", "z_nuisance_past"),
    )
    if parsed is None:
        raise ValueError(f"Could not extract valid JSON object from anchor extractor output: {raw[:200]}")
    return {
        "item_id": str(anchor.get("item_id", "")),
        "source": str(anchor.get("source", "")),
        "standard_ids": list(anchor.get("standard_ids") or []),
        "z_core_past": parsed.get("z_core_past") or {},
        "z_nuisance_past": parsed.get("z_nuisance_past") or {},
    }


def load_anchor_cache(cache_path: Path = DEFAULT_CACHE_PATH) -> dict[str, dict[str, Any]]:
    if not cache_path.exists():
        return {}
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_anchor_cache(cache: dict[str, dict[str, Any]], cache_path: Path = DEFAULT_CACHE_PATH) -> Path:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    return cache_path


def collect_batch_anchors(tasks: list[Any]) -> list[dict[str, Any]]:
    """Deduplicate all anchor records referenced by a list of BatchTask objects."""
    seen: set[str] = set()
    anchors: list[dict[str, Any]] = []
    for t in tasks:
        meta = getattr(t, "metadata", None) or {}
        for anc in meta.get("anchors") or []:
            iid = str(anc.get("item_id") or "")
            if iid and iid not in seen:
                seen.add(iid)
                anchors.append(anc)
    return anchors


def build_or_update_anchor_cache(
    anchors: list[dict[str, Any]],
    cache_path: Path = DEFAULT_CACHE_PATH,
    lm: Any | None = None,
    force: bool = False,
) -> dict[str, dict[str, Any]]:
    """Incrementally extract Z_core_past / Z_nuisance_past only for uncached anchors."""
    cache = load_anchor_cache(cache_path)
    missing = [a for a in anchors if force or str(a.get("item_id") or "") not in cache]
    if missing:
        if lm is None:
            lm = AgyCLIModel(model=DEFAULT_GEN_MODEL)
        for anc in missing:
            iid = str(anc.get("item_id") or "")
            if not iid:
                continue
            cache[iid] = extract_anchor_z(anc, lm)
            save_anchor_cache(cache, cache_path)
    return cache


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 0 on-demand past-item Z cache builder")
    parser.add_argument("--batch-only", action="store_true", help="Extract only anchors used in current Train4/Val4 batch")
    parser.add_argument("--out", type=Path, default=DEFAULT_CACHE_PATH, help="Output cache JSON path")
    parser.add_argument("--model", type=str, default=DEFAULT_GEN_MODEL, help="agy CLI model name")
    parser.add_argument("--tasks-per-standard", type=int, default=1)
    parser.add_argument("--force", action="store_true", help="Re-extract even if already cached")
    args = parser.parse_args(argv)

    train_tasks, val_tasks = build_topic_disjoint_splits(
        tasks_per_standard=args.tasks_per_standard,
        use_similarity_anchors=True,
    )
    anchors = collect_batch_anchors(train_tasks + val_tasks)
    lm = AgyCLIModel(model=args.model)
    cache = build_or_update_anchor_cache(anchors, cache_path=args.out, lm=lm, force=args.force)
    print(f"Anchor cache ready: {len(cache)} total entries ({len(anchors)} batch anchors) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
