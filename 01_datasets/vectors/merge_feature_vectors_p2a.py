"""Merge Phase 2-A objective features (Proposal 2 compact) into feature_vectors_287.json.

Active compact format/material block (6 dims):
  - fmt_표 (0/1)
  - fmt_그래프_단일다축 (0=없음, 1=단일, 2=다축)
  - fmt_모식도 (0/1)
  - fmt_대화_글 (0=없음, 1=글, 2=대화)
  - mat_num_table (0/1)
  - mat_rel_graph (0/1)

Original 15D format tags are preserved under item["raw"]["format_15d"].
"""

import json
from pathlib import Path
from typing import Any

KICE_PATH = Path(r"c:\Data\01_datasets\kice2028_37\processed\json\v2_2_kice_2028_samples.json")
MOCKS_PATH = Path(r"c:\Data\01_datasets\mocks2022_250\processed\json\v2_3_mocks_2022.json")
FORMAT_TAGS_PATH = Path(r"c:\Data\01_datasets\vectors\format_tags_287.jsonl")
VECTORS_PATH = Path(r"c:\Data\01_datasets\vectors\feature_vectors_287.json")

CIRCLED_TO_IDX = {"①": 0, "②": 1, "③": 2, "④": 3, "⑤": 4}

NEW_OR_GAP_STANDARDS = {
    "10통과1-01-01",
    "10통과1-01-02",
    "10통과1-01-03",
    "10통과1-01-04",
    "10통과1-02-06",
    "10통과2-01-01",
    "10통과2-02-01",
    "10통과2-02-02",
    "10통과2-02-06",
    "10통과2-03-01",
    "10통과2-03-02",
    "10통과2-03-03",
    "10통과2-03-04",
}

OLD_P2A_NAMES = {
    "bogi_true_count",
    "is_legacy_15_continuous",
    "fmt_표",
    "fmt_그래프",
    "fmt_모식도",
    "fmt_실험도",
    "fmt_대화",
    "fmt_글",
    "is_multi_axis_graph",
    "raw_x1_quant_table",
    "raw_x2_visual_graph",
    "raw_x3_exp_process",
    "raw_x4_text_case",
    "raw_x_primary",
    "mat_num_table",
    "mat_rel_graph",
    "mat_phenom_list",
    "fmt_그래프_단일다축",
    "fmt_대화_글",
    "has_table",
}

P2A_COMPACT_SCHEMA: list[dict[str, str]] = [
    {"name": "is_legacy_15_continuous", "group": "curriculum", "desc": "1 if 2015-curriculum legacy exam continuity exists, 0 if 2022-new/gap"},
    {"name": "fmt_표", "group": "format_compact", "desc": "Table present (0/1)"},
    {"name": "fmt_그래프", "group": "format_compact", "desc": "Graph present (0/1)"},
    {"name": "is_multi_axis_graph", "group": "format_compact", "desc": "Multi-axis/multi-series graph (0/1)"},
    {"name": "fmt_모식도", "group": "format_compact", "desc": "Diagram/model/illustration present (0/1)"},
    {"name": "fmt_글", "group": "format_compact", "desc": "Expository prose passage present (0/1)"},
    {"name": "fmt_대화", "group": "format_compact", "desc": "Student/teacher dialogue format present (0/1)"},
    {"name": "mat_num_table", "group": "material_nature", "desc": "<원자료_수치테이블> (0/1)"},
    {"name": "mat_rel_graph", "group": "material_nature", "desc": "<원자료_관계그래프> (0/1)"},
]


def parse_bogi_true_count(item: dict[str, Any], is_bogi_gnd: int) -> int | None:
    q = item.get("question") or {}
    choices = q.get("choices") or []
    ans = (item.get("answer") or "").strip()
    if ans not in CIRCLED_TO_IDX or not choices:
        return None
    chosen = choices[CIRCLED_TO_IDX[ans]]
    has_gnd_choices = any(c for c in choices if any(ch in c for ch in ("ㄱ", "ㄴ", "ㄷ")))
    has_abc_choices = (
        not has_gnd_choices
        and len(choices) == 5
        and all(any(ch in c for ch in ("A", "B", "C")) for c in choices)
        and any("," in c for c in choices)
    )
    if not (is_bogi_gnd or has_gnd_choices or has_abc_choices):
        return None
    body = chosen.lstrip("①②③④⑤ ").strip()
    parts = [p.strip() for p in body.split(",") if p.strip()]
    return len(parts) if 1 <= len(parts) <= 3 else None


def main() -> None:
    with KICE_PATH.open("r", encoding="utf-8") as f:
        raw_items = {x["id"]: x for x in json.load(f)}
    with MOCKS_PATH.open("r", encoding="utf-8") as f:
        for x in json.load(f):
            raw_items[x["id"]] = x

    fmt_tags: dict[str, dict[str, Any]] = {}
    with FORMAT_TAGS_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rec = json.loads(line)
                fmt_tags[rec["id"]] = rec

    with VECTORS_PATH.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    base_schema = [col for col in payload["vector_schema"] if col["name"] not in OLD_P2A_NAMES]
    full_schema = base_schema + P2A_COMPACT_SCHEMA

    for rec in payload["items"]:
        iid = rec["id"]
        raw = raw_items[iid]
        feats = rec["features"]
        primary_std = rec["raw"]["primary_standard"]

        # Remove any old P2A keys from active features dict
        for k in list(feats.keys()):
            if k in OLD_P2A_NAMES:
                del feats[k]

        ft = fmt_tags[iid]
        rec["raw"]["format_15d"] = {k: int(v) for k, v in ft.items() if k != "id"}

        feats["is_legacy_15_continuous"] = 0 if primary_std in NEW_OR_GAP_STANDARDS else 1
        feats["fmt_표"] = int(ft["fmt_표"])
        feats["fmt_그래프"] = int(ft["fmt_그래프"])
        feats["is_multi_axis_graph"] = int(ft["is_multi_axis_graph"])
        feats["fmt_모식도"] = int(ft["fmt_모식도"])
        feats["fmt_글"] = int(ft["fmt_글"])
        feats["fmt_대화"] = int(ft["fmt_대화"])
        feats["mat_num_table"] = int(ft["mat_num_table"])
        feats["mat_rel_graph"] = int(ft["mat_rel_graph"])

        rec["vector"] = [feats[col["name"]] for col in full_schema]

    payload["phase"] = "phase_2a_compact"
    payload["vector_dim"] = len(full_schema)
    payload["vector_schema"] = full_schema

    with VECTORS_PATH.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Updated {VECTORS_PATH}: {len(payload['items'])} items, dim={len(full_schema)}")


if __name__ == "__main__":
    main()
