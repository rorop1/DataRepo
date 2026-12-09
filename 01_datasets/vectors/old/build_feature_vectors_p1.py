"""Phase 1 feature vector extraction for 287 Integrated Science items (KICE 37 + Mocks 250).

Extracts deterministic / observed features + item-level discipline classification
for cross-discipline standards (10통과1-02-05, 10통과2-03-02/03/04).
Outputs: c:/Data/01_datasets/feature_vectors_287.json
"""

import json
import re
from pathlib import Path
from typing import Any

STANDARDS_PATH = Path(r"c:\Data\02_curriculum\standards\standards_enriched.json")
KICE_PATH = Path(r"c:\Data\01_datasets\kice2028_37\processed\json\v2_2_kice_2028_samples.json")
MOCKS_PATH = Path(r"c:\Data\01_datasets\mocks2022_250\processed\json\v2_3_mocks_2022.json")
OUTPUT_PATH = Path(r"c:\Data\01_datasets\vectors\feature_vectors_287.json")

# Base standard -> discipline mapping (물, 화, 생, 지).
# Note: 10통과2-02-04 is classified as 물 (Physics) per user specification.
# 10통과1-02-05 and 10통과2-03-02/03/04 are resolved at the item level below.
STD_TO_DISC: dict[str, tuple[str, ...]] = {
    "10통과1-01-01": ("물",),
    "10통과1-01-02": ("물",),
    "10통과1-01-03": ("물",),
    "10통과1-01-04": ("물",),
    "10통과1-02-01": ("지",),
    "10통과1-02-02": ("지",),
    "10통과1-02-03": ("화",),
    "10통과1-02-04": ("화",),
    "10통과1-02-05": ("지", "생"),  # overridden per item
    "10통과1-02-06": ("물",),
    "10통과1-03-01": ("지",),
    "10통과1-03-02": ("지",),
    "10통과1-03-03": ("물",),
    "10통과1-03-04": ("물",),
    "10통과1-03-05": ("생",),
    "10통과1-03-06": ("생",),
    "10통과2-01-01": ("지",),
    "10통과2-01-02": ("생",),
    "10통과2-01-03": ("화",),
    "10통과2-01-04": ("화",),
    "10통과2-01-05": ("화",),
    "10통과2-02-01": ("생",),
    "10통과2-02-02": ("생",),
    "10통과2-02-03": ("지",),
    "10통과2-02-04": ("물",),
    "10통과2-02-05": ("물",),
    "10통과2-02-06": ("물",),
    "10통과2-03-01": ("생", "2-03"),
    "10통과2-03-02": ("2-03",),  # overridden per item
    "10통과2-03-03": ("2-03",),  # overridden per item
    "10통과2-03-04": ("2-03",),  # overridden per item
}

# Explicit item-level discipline overrides for 10통과1-02-05 and 10통과2-03-02/03/04
ITEM_DISC_OVERRIDE: dict[str, tuple[str, ...]] = {
    "kice-2028-sample-04": ("지", "물"),
    "kice-2028-sample-06": ("지", "2-03"),
    "kice-2028-sample-19": ("생",),
    "kice-2028-draft-11": ("생",),
    "kice-2028-draft-12": ("지", "2-03"),
    "mock-2025-06-g1-16": ("지",),
    "mock-2025-06-g1-17": ("지", "생"),
    "mock-2025-06-g1-18": ("생",),
    "mock-2025-06-g1-20": ("생",),
    "mock-2025-09-g1-13": ("지",),
    "mock-2025-10-g1-18": ("지",),
    "mock-2026-03-g2-05": ("지", "생"),
    "mock-2026-03-g2-11": ("2-03",),
    "mock-2026-03-g2-19": ("생", "2-03"),
    "mock-2026-06-g1-05": ("생",),
    "mock-2026-06-g1-16": ("화", "지"),
    "mock-2026-06-g1-20": ("생",),
    "mock-2026-06-g1-22": ("생",),
    "mock-2026-06-g1-23": ("생",),
    "mock-2026-06-g2-01": ("지",),
    "mock-2026-06-g2-07": ("생",),
    "mock-2026-06-g2-25": ("지", "2-03"),
    "mock-2026-09-g1-11": ("지",),
    "mock-2026-09-g1-12": ("생",),
    "mock-2026-09-g2-09": ("지", "2-03"),
    "mock-2026-09-g2-22": ("생", "2-03"),
    "mock-2026-10-g1-16": ("지", "생"),
    "mock-2026-10-g2-03": ("지", "생"),
    "mock-2026-10-g2-21": ("물", "지", "2-03"),
}

DISC_TO_INT = {"물": 1, "화": 2, "생": 3, "지": 4}

DOMAIN_ORDER = [
    "과학의 기초",
    "물질과 규칙성",
    "시스템과 상호작용",
    "변화와 다양성",
    "환경과 에너지",
    "과학과 미래 사회",
]

VECTOR_SCHEMA: list[dict[str, str]] = [
    {"name": "std_code_num", "group": "curriculum", "desc": "Primary standard code index (1..31)"},
    {"name": "domain_num", "group": "domain", "desc": "1..6 domain index"},
    {"name": "domain_oh_1", "group": "domain_onehot", "desc": "과학의 기초"},
    {"name": "domain_oh_2", "group": "domain_onehot", "desc": "물질과 규칙성"},
    {"name": "domain_oh_3", "group": "domain_onehot", "desc": "시스템과 상호작용"},
    {"name": "domain_oh_4", "group": "domain_onehot", "desc": "변화와 다양성"},
    {"name": "domain_oh_5", "group": "domain_onehot", "desc": "환경과 에너지"},
    {"name": "domain_oh_6", "group": "domain_onehot", "desc": "과학과 미래 사회"},
    {"name": "sec_domain_oh_1", "group": "sec_domain_onehot", "desc": "Secondary standard domain: 과학의 기초 (0/1)"},
    {"name": "sec_domain_oh_2", "group": "sec_domain_onehot", "desc": "Secondary standard domain: 물질과 규칙성 (0/1)"},
    {"name": "sec_domain_oh_3", "group": "sec_domain_onehot", "desc": "Secondary standard domain: 시스템과 상호작용 (0/1)"},
    {"name": "sec_domain_oh_4", "group": "sec_domain_onehot", "desc": "Secondary standard domain: 변화와 다양성 (0/1)"},
    {"name": "sec_domain_oh_5", "group": "sec_domain_onehot", "desc": "Secondary standard domain: 환경과 에너지 (0/1)"},
    {"name": "sec_domain_oh_6", "group": "sec_domain_onehot", "desc": "Secondary standard domain: 과학과 미래 사회 (0/1)"},
    {"name": "disc_물", "group": "discipline_multihot", "desc": "Physics involved (0/1)"},
    {"name": "disc_화", "group": "discipline_multihot", "desc": "Chemistry involved (0/1)"},
    {"name": "disc_생", "group": "discipline_multihot", "desc": "Biology involved (0/1)"},
    {"name": "disc_지", "group": "discipline_multihot", "desc": "Earth Science involved (0/1)"},
    {"name": "sec_disc_물", "group": "sec_discipline_multihot", "desc": "Secondary standard Physics involved (0/1)"},
    {"name": "sec_disc_화", "group": "sec_discipline_multihot", "desc": "Secondary standard Chemistry involved (0/1)"},
    {"name": "sec_disc_생", "group": "sec_discipline_multihot", "desc": "Secondary standard Biology involved (0/1)"},
    {"name": "sec_disc_지", "group": "sec_discipline_multihot", "desc": "Secondary standard Earth Science involved (0/1)"},
    {"name": "is_multi_std", "group": "complexity", "desc": "Multiple primary standards (0/1)"},
    {"name": "has_secondary_std", "group": "complexity", "desc": "Has secondary_standard_ids (0/1)"},
    {"name": "exam_oh_g1", "group": "exam_onehot", "desc": "고1 학평 (0/1)"},
    {"name": "exam_oh_g2", "group": "exam_onehot", "desc": "고2 학평 (0/1)"},
    {"name": "exam_oh_kice", "group": "exam_onehot", "desc": "평가원 (0/1)"},
    {"name": "score", "group": "score", "desc": "Observed score (1.5, 2.0, 2.5, or None for draft_12)"},
    {"name": "score_observed", "group": "score", "desc": "Score observed flag (0/1)"},
    {"name": "item_num_fullrange", "group": "item_num", "desc": "Observed full-range item number (1..25 for exam_25 + 고2, else None)"},
    {"name": "item_num_fullrange_observed", "group": "item_num", "desc": "Full-range item number observed flag (0/1)"},
    {"name": "is_bogi_gnd", "group": "structure", "desc": "ㄱ/ㄴ/ㄷ <보기> format (0/1)"},
    {"name": "fig_count", "group": "structure", "desc": "Number of figures referenced"},
    {"name": "has_table", "group": "structure", "desc": "Contains markdown/text table (0/1)"},
    {"name": "text_char_len", "group": "structure", "desc": "Total character length of stem + stimuli + bogi"},
]


def parse_item_num(item_id: str) -> int:
    m = re.search(r"-(\d+)$", item_id)
    if not m:
        raise ValueError(f"Cannot parse item number from id: {item_id}")
    return int(m.group(1))


def extract_text_features(q: dict[str, Any]) -> dict[str, int]:
    bogi = q.get("bogi") or []
    is_bogi_gnd = 1 if (len(bogi) > 0 and any(str(b).lstrip().startswith(("ㄱ", "ㄴ", "ㄷ")) for b in bogi)) else 0

    fig_refs = q.get("figure_refs") or []
    has_fig = 1 if (q.get("has_figure") or len(fig_refs) > 0) else 0
    fig_count = len(fig_refs) if fig_refs else (1 if has_fig else 0)

    stimuli = q.get("stimuli") or []
    stim_texts = [s.get("text", "") for s in stimuli if isinstance(s, dict)]
    full_text = "\n".join([q.get("stem", "")] + stim_texts + [str(b) for b in bogi])

    has_table = 1 if ("| ---" in full_text or "|---" in full_text or re.search(r"^\|.+\|", full_text, re.M)) else 0
    text_char_len = len(re.sub(r"\s+", "", full_text))
    return {
        "is_bogi_gnd": is_bogi_gnd,
        "has_fig": has_fig,
        "fig_count": fig_count,
        "has_table": has_table,
        "text_char_len": text_char_len,
    }


def main() -> None:
    with STANDARDS_PATH.open("r", encoding="utf-8") as f:
        standards = json.load(f)

    std_meta: dict[str, dict[str, Any]] = {}
    for idx, s in enumerate(standards, start=1):
        code = s["standard_code"].strip("[]")
        parts = code.replace("10통과", "").split("-")
        subj_num = int(parts[0])
        sub_std_idx = int(parts[2])
        domain_num = DOMAIN_ORDER.index(s["domain_name"]) + 1
        std_meta[code] = {
            "std_code_num": idx,
            "subject_num": subj_num,
            "domain_num": domain_num,
            "domain_name": s["domain_name"],
            "sub_std_idx": sub_std_idx,
        }

    with KICE_PATH.open("r", encoding="utf-8") as f:
        kice_items = json.load(f)
    with MOCKS_PATH.open("r", encoding="utf-8") as f:
        mock_items = json.load(f)

    records: list[dict[str, Any]] = []
    combined = [("kice2028_37", x) for x in kice_items] + [("mocks2022_250", x) for x in mock_items]

    for dataset_name, item in combined:
        item_id = item["id"]
        sub_source = item.get("sub_source", "")
        std_ids = item.get("standard_ids") or []
        sec_ids = item.get("secondary_standard_ids") or []
        primary_std = std_ids[0]
        meta = std_meta[primary_std]

        # Exam classification
        if dataset_name == "kice2028_37":
            exam_type_num = 3
            exam_type_detail = 3 if sub_source == "draft_12" else 4
            exam_oh = [0, 0, 1]
        elif "고1" in sub_source:
            exam_type_num = 1
            exam_type_detail = 1
            exam_oh = [1, 0, 0]
        elif "고2" in sub_source:
            exam_type_num = 2
            exam_type_detail = 2
            exam_oh = [0, 1, 0]
        else:
            raise ValueError(f"Unknown exam type for {item_id}: {sub_source}")

        # Discipline multi-hot + primary
        if item_id in ITEM_DISC_OVERRIDE:
            discs = ITEM_DISC_OVERRIDE[item_id]
        else:
            disc_set: list[str] = []
            for sid in std_ids:
                for d in STD_TO_DISC[sid]:
                    if d not in disc_set:
                        disc_set.append(d)
            discs = tuple(disc_set)

        disc_primary = DISC_TO_INT[discs[0]]
        disc_mh = {d: (1 if d in discs else 0) for d in ("물", "화", "생", "지")}

        sec_disc_set: list[str] = []
        for sid in sec_ids:
            for d in STD_TO_DISC.get(sid, ()):
                if d not in sec_disc_set:
                    sec_disc_set.append(d)
        sec_disc_mh = {d: (1 if d in sec_disc_set else 0) for d in ("물", "화", "생", "지")}

        # Score (observed only)
        score = item.get("score")
        score_observed = 1 if score is not None else 0
        score_norm = round((float(score) - 1.5) / 1.0, 4) if score_observed else None

        # Item number (observed full-range only for exam_25 + 고2)
        item_num_raw = parse_item_num(item_id)
        is_fullrange = exam_type_detail in (2, 4)
        item_num_fullrange = item_num_raw if is_fullrange else None
        item_num_fullrange_norm = round((item_num_raw - 1) / 24.0, 4) if is_fullrange else None
        item_num_fullrange_observed = 1 if is_fullrange else 0

        # Domain one-hot (primary + secondary)
        domain_oh = [1 if i == meta["domain_num"] else 0 for i in range(1, 7)]
        sec_domain_nums = {std_meta[sid]["domain_num"] for sid in sec_ids if sid in std_meta}
        sec_domain_oh = [1 if i in sec_domain_nums else 0 for i in range(1, 7)]

        # Structure features
        txt_feats = extract_text_features(item.get("question") or {})

        features: dict[str, Any] = {
            "std_code_num": meta["std_code_num"],
            "domain_num": meta["domain_num"],
            "domain_oh_1": domain_oh[0],
            "domain_oh_2": domain_oh[1],
            "domain_oh_3": domain_oh[2],
            "domain_oh_4": domain_oh[3],
            "domain_oh_5": domain_oh[4],
            "domain_oh_6": domain_oh[5],
            "sec_domain_oh_1": sec_domain_oh[0],
            "sec_domain_oh_2": sec_domain_oh[1],
            "sec_domain_oh_3": sec_domain_oh[2],
            "sec_domain_oh_4": sec_domain_oh[3],
            "sec_domain_oh_5": sec_domain_oh[4],
            "sec_domain_oh_6": sec_domain_oh[5],
            "disc_물": disc_mh["물"],
            "disc_화": disc_mh["화"],
            "disc_생": disc_mh["생"],
            "disc_지": disc_mh["지"],
            "sec_disc_물": sec_disc_mh["물"],
            "sec_disc_화": sec_disc_mh["화"],
            "sec_disc_생": sec_disc_mh["생"],
            "sec_disc_지": sec_disc_mh["지"],
            "is_multi_std": 1 if len(std_ids) > 1 else 0,
            "has_secondary_std": 1 if len(sec_ids) > 0 else 0,
            "exam_oh_g1": exam_oh[0],
            "exam_oh_g2": exam_oh[1],
            "exam_oh_kice": exam_oh[2],
            "score": float(score) if score_observed else None,
            "score_observed": score_observed,
            "item_num_fullrange": item_num_fullrange,
            "item_num_fullrange_observed": item_num_fullrange_observed,
            "is_bogi_gnd": txt_feats["is_bogi_gnd"],
            "fig_count": txt_feats["fig_count"],
            "has_table": txt_feats["has_table"],
            "text_char_len": txt_feats["text_char_len"],
        }

        vector = [features[col["name"]] for col in VECTOR_SCHEMA]

        records.append({
            "id": item_id,
            "dataset": dataset_name,
            "sub_source": sub_source,
            "raw": {
                "standard_ids": std_ids,
                "secondary_standard_ids": sec_ids,
                "primary_standard": primary_std,
                "domain_name": meta["domain_name"],
                "disciplines": list(discs),
            },
            "features": features,
            "vector": vector,
        })

    payload = {
        "phase": "phase_1_observed",
        "total_items": len(records),
        "vector_dim": len(VECTOR_SCHEMA),
        "vector_schema": VECTOR_SCHEMA,
        "items": records,
    }
    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Wrote {len(records)} items (dim={len(VECTOR_SCHEMA)}) to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
