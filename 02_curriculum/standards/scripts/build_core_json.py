"""Extract Markdown-rendered core fields from standards_enriched.json into standards_core.json.

Preserves standards_enriched.json untouched as the full archive.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(r"C:\Data\02_curriculum\standards")
SRC_PATH = ROOT / "standards_enriched.json"
OUT_PATH = ROOT / "standards_core.json"


def extract_core(rec: dict) -> dict:
    ci = rec.get("core_indicators", {})
    gs = rec.get("generation_scope", {})
    ag = rec.get("audit_guards", {})

    semi_verbs = []
    for sv in rec.get("consensus_semi_verbs", []):
        entry = {
            "visual_kind": sv["visual_kind"],
            "canonical_semi_verb": sv["canonical_semi_verb"],
            "df": sv["df"],
            "example_visuals": sv.get("example_visuals", [])[:3],
            "linked_terms": sv.get("linked_terms", []),
        }
        semi_verbs.append(entry)

    ring_concepts = []
    for rc in rec.get("ring_concepts", []):
        entry = {
            "canonical_term": rc["canonical_term"],
            "df": rc["df"],
            "allowed_role": rc["allowed_role"],
        }
        if rc.get("aliases"):
            entry["aliases"] = rc["aliases"]
        ring_concepts.append(entry)

    return {
        "id": rec["id"],
        "subject": rec.get("subject", ""),
        "domain_name": rec["domain_name"],
        "standard_text": rec["standard_text"],
        "explanation": rec["explanation"],
        "core_indicators": {
            "curriculum_keywords": ci.get("curriculum_keywords", []),
            "allowed_verbs": ci.get("allowed_verbs", []),
            "core_propositions": [
                {"df": cp["df"], "proposition": cp["proposition"]}
                for cp in ci.get("core_propositions", [])
            ],
        },
        "ring_concepts": ring_concepts,
        "consensus_semi_verbs": semi_verbs,
        "generation_scope": {
            "quant_ceiling": gs.get("quant_ceiling", ""),
            "allowed_material_depth": gs.get("allowed_material_depth", []),
            "safe_A_facts": gs.get("safe_A_facts", []),
            "A_design_rules": gs.get("A_design_rules", []),
        },
        "audit_guards": {
            "depth_exceeds_boundaries": ag.get("depth_exceeds_boundaries", []),
            "forbidden_depth": ag.get("forbidden_depth", []),
            "forbidden_single_subject_tools": ag.get("forbidden_single_subject_tools", []),
            "textbook_exceeds_warnings": [
                {
                    "term_or_topic": w["term_or_topic"],
                    "publishers": w.get("publishers", []),
                    "snippet": w["snippet"],
                    "risk": w["risk"],
                }
                for w in ag.get("textbook_exceeds_warnings", [])
            ],
        },
    }


def main() -> None:
    records = json.loads(SRC_PATH.read_text(encoding="utf-8"))
    core_records = [extract_core(r) for r in records]
    OUT_PATH.write_text(
        json.dumps(core_records, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    src_b = SRC_PATH.stat().st_size
    out_b = OUT_PATH.stat().st_size
    src_c = len(json.dumps(records, ensure_ascii=False))
    out_c = len(json.dumps(core_records, ensure_ascii=False))
    print(f"Wrote {len(core_records)} records -> {OUT_PATH}")
    print(f"File bytes: {src_b:,}B -> {out_b:,}B ({out_b - src_b:+,}B, {(out_b - src_b) / src_b * 100:+.1f}%)")
    print(f"Compact chars: {src_c:,} -> {out_c:,} ({out_c - src_c:+,}, {(out_c - src_c) / src_c * 100:+.1f}%)")


if __name__ == "__main__":
    main()
