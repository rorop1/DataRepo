"""
Phase 3.5 Finalized Deterministic Code Module (v2):
  1) Code Pre-Extractor v2 (`extract_code_hints_v2`):
     - Fixes `kind == "table"` + spaced Markdown tables (`| --- |`)
     - Fixes `dialogue` false positive on narrative experiment stems (`학생 A가 수행한 탐구`)
     - Ignores `(가)/(나)/(다)` procedure steps when estimating `multi_panel`
     - Aligns hint keys strictly to canonical `v3_19d` names
  2) Deterministic 8-Enum Normalizer & INV-1~5 Post-Repair (`repair_prediction_v3`):
     - Maps hallucinated aliases (e.g. `b_dialogue` -> `b_text_narrative`)
     - Enforces INV-1 (non-empty valid `b_tags`), INV-2 (valid single `pat`),
       INV-3 (`cross == 1` requires `b_multi_panel`), INV-4 (`hops in {1,2,3}`),
       INV-5 (`mask in {0.0, 0.5, 1.0}`)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

CANONICAL_B_TAGS = (
    "b_table",
    "b_graph",
    "b_model_spatial",
    "b_process_schema",
    "b_exp_setup",
    "b_photo_illust",
    "b_text_narrative",
    "b_multi_panel",
)
CANONICAL_B_SET = set(CANONICAL_B_TAGS)

CANONICAL_PAT_TAGS = (
    "c_pat_direct_concept",
    "c_pat_entity_matching",
    "c_pat_data_trend",
    "c_pat_causal_mech",
    "c_pat_quant_calc",
    "c_pat_inquiry_design",
)
CANONICAL_PAT_SET = set(CANONICAL_PAT_TAGS)

B_TAG_ALIAS_MAP = {
    "b_dialogue": "b_text_narrative",
    "b_dialog": "b_text_narrative",
    "b_text": "b_text_narrative",
    "b_narrative": "b_text_narrative",
    "b_diagram": "b_model_spatial",
    "b_spatial": "b_model_spatial",
    "b_schema": "b_process_schema",
    "b_process": "b_process_schema",
    "b_experiment": "b_exp_setup",
    "b_photo": "b_photo_illust",
    "b_illust": "b_photo_illust",
    "b_multipanel": "b_multi_panel",
}

_MD_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$", re.MULTILINE)
_DIALOGUE_TURN_RE = re.compile(r"(?:^|\n)\s*(?:학생\s*[A-Z가-힣]|교사|철수|영희|민수)\s*[:：]", re.MULTILINE)
_SPEECH_QUOTE_RE = re.compile(r"(?:학생\s*[A-Z가-힣]\s*:\s*['\"“])|(?:말풍선|대화)")
_EXP_NARRATIVE_FP_RE = re.compile(r"학생\s*[A-Z가-힣][이가은는]\s*(?:수행한|설계한|진행한|실험한)\s*(?:탐구|실험)")
_PROC_STEP_RE = re.compile(r"^\s*\([가-바]\)\s*(?:.*?)(?:한다|측정한다|넣는다|관찰한다|비교한다|준비한다|가열한다|연결한다)", re.MULTILINE)
_PANEL_LABEL_RE = re.compile(r"(?:그림|표|자료|그래프)\s*\([가-라]\)|\([가-라]\)\s*(?:는|은)\s*(?:그림|표|그래프|모형|장치)")
_MASK_ENTITY_RE = re.compile(r"[㉠-㉯ⓐ-ⓩ]|\([가-다]\)|[A-D]\s*(?:와|과|,)\s*[B-D]")


def _collect_text(item: Dict[str, Any]) -> str:
    parts: List[str] = []
    for k in ("stem", "stimulus", "text", "question", "passage", "choices_text"):
        v = item.get(k)
        if isinstance(v, str) and v.strip():
            parts.append(v)
    choices = item.get("choices")
    if isinstance(choices, list):
        parts.extend(str(c) for c in choices if c)
    figs = item.get("figures") or item.get("visuals") or []
    if isinstance(figs, list):
        for f in figs:
            if isinstance(f, dict):
                for fk in ("caption", "description", "ocr_text", "alt_text"):
                    fv = f.get(fk)
                    if isinstance(fv, str) and fv.strip():
                        parts.append(fv)
    return "\n".join(parts)


def extract_code_hints_v2(item: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic v2 structural pre-extractor aligned to canonical v3_19d keys."""
    text = _collect_text(item)
    figs = item.get("figures") or item.get("visuals") or []
    fig_kinds = [
        str(f.get("kind") or f.get("type") or "").lower()
        for f in figs
        if isinstance(f, dict)
    ]

    # 1) b_table: explicit kind=="table" OR spaced Markdown table separator
    has_table = (
        any("table" in fk or "표" in fk for fk in fig_kinds)
        or bool(_MD_TABLE_SEP_RE.search(text))
        or ("<table" in text.lower())
    )

    # 2) b_graph: explicit kind=="graph"/"chart" or axis/graph cues
    has_graph = (
        any(any(w in fk for w in ("graph", "chart", "plot", "그래프")) for fk in fig_kinds)
        or bool(re.search(r"그래프|가로축|세로축|x축|y축", text))
    )

    # 3) b_exp_setup: experiment apparatus/procedure cues
    has_exp_setup = (
        any(any(w in fk for w in ("exp", "setup", "apparatus", "실험")) for fk in fig_kinds)
        or bool(re.search(r"\[실험\s*과정\]|실험\s*장치|탐구\s*과정|대조군|변인\s*통제", text))
    )

    # 4) b_text_narrative (with dialogue false-positive fix)
    is_dialogue_turn = bool(_DIALOGUE_TURN_RE.search(text))
    is_exp_narrative_fp = bool(_EXP_NARRATIVE_FP_RE.search(text)) and not is_dialogue_turn
    has_dialogue = is_dialogue_turn or (bool(_SPEECH_QUOTE_RE.search(text)) and not is_exp_narrative_fp)
    has_text_narrative = has_dialogue or len(text) >= 160 or bool(re.search(r"\[자료\]|\[탐구\s*과정\]|\[실험\s*과정\]", text))

    # 5) b_multi_panel (ignore (가)/(나)/(다) procedure steps; require >=2 distinct visual/data panels)
    proc_steps = _PROC_STEP_RE.findall(text)
    panel_refs = _PANEL_LABEL_RE.findall(text)
    visual_panel_count = len(figs)
    if visual_panel_count >= 2:
        has_multi_panel = True
    elif len(panel_refs) >= 2 and len(proc_steps) == 0:
        has_multi_panel = True
    else:
        has_multi_panel = False

    # 6) masking cue (for LLM Single-Layer 0.5 vs Multi-Layer 1.0 rubric)
    mask_symbols = sorted(set(_MASK_ENTITY_RE.findall(text)))

    return {
        "b_table_hint": has_table,
        "b_graph_hint": has_graph,
        "b_exp_setup_hint": has_exp_setup,
        "b_text_narrative_hint": has_text_narrative,
        "b_multi_panel_hint": has_multi_panel,
        "dialogue_cue": has_dialogue,
        "procedure_step_count": len(proc_steps),
        "visual_count": visual_panel_count,
        "mask_symbol_count": len(mask_symbols),
    }


def repair_prediction_v3(pred: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """
    Deterministic 8-Enum alias normalizer + INV-1~5 validator/repairer.
    Returns (repaired_pred, list_of_repairs_applied).
    """
    repairs: List[str] = []
    out = dict(pred)

    # Normalize b_tags (8-Enum guard)
    raw_b = out.get("b_tags")
    if not isinstance(raw_b, list):
        raw_b = []
        repairs.append("INV-1:b_tags_not_list")
    clean_b: List[str] = []
    for tag in raw_b:
        t = str(tag).strip()
        if t in CANONICAL_B_SET:
            if t not in clean_b:
                clean_b.append(t)
        elif t in B_TAG_ALIAS_MAP:
            mapped = B_TAG_ALIAS_MAP[t]
            repairs.append(f"ENUM:{t}->{mapped}")
            if mapped not in clean_b:
                clean_b.append(mapped)
        else:
            repairs.append(f"ENUM_DROP:{t}")

    if not clean_b:
        clean_b = ["b_text_narrative"]
        repairs.append("INV-1:empty_b_tags->b_text_narrative")

    # INV-2: valid single pat
    pat = str(out.get("pat", "")).strip()
    if pat not in CANONICAL_PAT_SET:
        repairs.append(f"INV-2:invalid_pat({pat})->c_pat_direct_concept")
        pat = "c_pat_direct_concept"

    # INV-4: hops in {1, 2, 3}
    try:
        hops = int(out.get("hops", 2))
    except (TypeError, ValueError):
        hops = 2
        repairs.append("INV-4:non_int_hops->2")
    if hops < 1:
        repairs.append(f"INV-4:clamp_hops({hops}->1)")
        hops = 1
    elif hops > 3:
        repairs.append(f"INV-4:clamp_hops({hops}->3)")
        hops = 3

    # INV-3: cross in {0, 1} and cross==1 requires b_multi_panel
    try:
        cross = int(out.get("cross", 0))
    except (TypeError, ValueError):
        cross = 0
        repairs.append("INV-3:non_int_cross->0")
    cross = 1 if cross >= 1 else 0
    if cross == 1 and "b_multi_panel" not in clean_b:
        cross = 0
        repairs.append("INV-3:cross=1_without_b_multi_panel->0")

    # INV-5: mask in {0.0, 0.5, 1.0}
    try:
        mask = float(out.get("mask", 0.0))
    except (TypeError, ValueError):
        mask = 0.0
        repairs.append("INV-5:non_float_mask->0.0")
    allowed_masks = (0.0, 0.5, 1.0)
    if mask not in allowed_masks:
        nearest = min(allowed_masks, key=lambda x: abs(x - mask))
        repairs.append(f"INV-5:snap_mask({mask}->{nearest})")
        mask = nearest

    out["b_tags"] = clean_b
    out["pat"] = pat
    out["hops"] = hops
    out["cross"] = cross
    out["mask"] = mask
    return out, repairs


def audit_runs_dir(runs_dir: str | Path) -> Dict[str, Any]:
    runs_path = Path(runs_dir)
    summary: Dict[str, Any] = {}
    for fp in sorted(runs_path.glob("*.json")):
        data = json.loads(fp.read_text(encoding="utf-8"))
        items = data.get("items", []) if isinstance(data, dict) else data
        total = len(items)
        clean = 0
        repair_log: List[Tuple[str, List[str]]] = []
        for it in items:
            _, reps = repair_prediction_v3(it)
            if not reps:
                clean += 1
            else:
                repair_log.append((str(it.get("id")), reps))
        summary[fp.stem] = {
            "total": total,
            "raw_clean": clean,
            "raw_clean_ratio": round(clean / total, 4) if total else 0.0,
            "repairs_needed": len(repair_log),
            "sample_repairs": repair_log[:5],
        }
    return summary


if __name__ == "__main__":
    import sys

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("phase35_runs")
    res = audit_runs_dir(target)
    print(json.dumps(res, ensure_ascii=False, indent=2))
