#!/usr/bin/env python3
"""
Phase 3.5 Evolved Deterministic Code Module (v3):
  1) Code Pre-Extractor v3 (`extract_code_hints_v3`):
     - Keeps all v2 fixes (table kind + spaced MD table, dialogue FP fix, procedure-step filter)
     - Adds Rule/Principle Box detection (`rule_box_cue`) so `[... 규칙]`/`[... 원리]`/`[자료]`
       text blocks paired with tables/graphs trigger `b_text_narrative_hint` & `b_multi_panel_hint`
       while pure `[실험 과정]` steps remain excluded.
     - Adds explicit `inv1_visual_allowed` (`has_figure`) & richer masking/cross cues.
  2) Deterministic 8-Enum Normalizer & Full INV-1~5 Post-Repair (`repair_prediction_v3`):
     - Maps hallucinated aliases (e.g. `b_dialogue` -> `b_text_narrative`)
     - Enforces all 5 canonical Phase-3 Hard Invariants (`INV-1`~`INV-5`).
  3) CLI mode: regenerates `phase35_bench/packets_code_hints_v3.txt` (zero label leakage).
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

CANONICAL_B_TAGS = (
    "b_table",
    "b_graph",
    "b_exp_setup",
    "b_model_spatial",
    "b_process_schema",
    "b_photo_illust",
    "b_text_narrative",
    "b_multi_panel",
)
CANONICAL_B_SET = set(CANONICAL_B_TAGS)
VIS_TAGS = {"b_graph", "b_exp_setup", "b_model_spatial", "b_process_schema", "b_photo_illust"}

CANONICAL_PAT_TAGS = (
    "c_pat_direct_concept",
    "c_pat_entity_matching",
    "c_pat_causal_mech",
    "c_pat_data_trend",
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
_PROC_STEP_RE = re.compile(r"^\s*\([가-바]\)\s*(?:.*?)(?:한다|측정한다|넣는다|관찰한다|비교한다|준비한다|가열한다|연결한다|나타낸다|수집한다|처리한|반복한다|옮긴다|막는다)", re.MULTILINE)
_RULE_BOX_RE = re.compile(r"\[[^\]]*(?:규칙|원리|법칙|조건|설명|자료)[^\]]*\]")
_PANEL_LABEL_RE = re.compile(r"(?:그림|표|자료|그래프)\s*\([가-라]\)|\([가-라]\)\s*(?:는|은)\s*(?:그림|표|그래프|모형|장치)")
_HYP_INQ_RE = re.compile(r"\[가설\]|가설은\s*옳다|대조군|실험군|조작\s*변인|통제\s*변인|종속\s*변인|변인\s*통제")
_MASK_BLANK_RE = re.compile(r"\(빈칸\)|\?|\[\s*[㉠-㉯ⓐ-ⓩ㉮-㉻]\s*\]|\(\s*[㉮-㉻]\s*\)")


def extract_code_hints_v3(cf: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic v3 structural pre-extractor aligned to canonical v3_19d keys (zero label leakage)."""
    has_fig = bool(cf.get("has_figure", False))
    stem = str(cf.get("stem") or "")
    stimuli = str(cf.get("stimuli") or "")
    fig_desc = str(cf.get("figure_description") or "")
    raw_text = str(cf.get("raw_text") or "")
    expl = str(cf.get("explanation") or "")
    full_q = "\n".join([stem, stimuli, fig_desc, raw_text])

    # Count distinct [figN] tags
    fig_ids = sorted(set(re.findall(r"\[fig\d+\]", stimuli + " " + fig_desc)))
    visual_count = len(fig_ids)

    # 1) b_table
    has_table = (
        ('"kind": "table"' in stimuli)
        or ('"type": "table"' in stimuli)
        or bool(_MD_TABLE_SEP_RE.search(full_q))
        or bool(re.search(r"표는|표와 같이|다음 표|\[표\]|표 \(", stem + " " + stimuli))
    )

    # 2) b_graph (requires has_figure)
    has_graph = has_fig and bool(
        re.search(r"그래프|가로축|세로축|x축|y축|꺾은선|곡선|막대|산점도|추세선", fig_desc + " " + stem + " " + stimuli)
    )

    # 3) b_exp_setup (requires has_figure)
    has_exp_setup = has_fig and bool(
        re.search(r"실험\s*장치|비커|시험관|검류계|코일|전원\s*장치|발사\s*장치|백열전등|페트병|전도성\s*측정기", fig_desc + " " + stem)
    )

    # 4) b_text_narrative (dialogue + substantive reading/rule-box, excluding pure [실험 과정] stems)
    is_dialogue_struct = ('"kind": "dialogue"' in stimuli) or bool(_DIALOGUE_TURN_RE.search(full_q))
    is_exp_narrative_fp = bool(_EXP_NARRATIVE_FP_RE.search(stem)) and not is_dialogue_struct
    has_dialogue = is_dialogue_struct or (bool(_SPEECH_QUOTE_RE.search(stem + " " + fig_desc)) and not is_exp_narrative_fp)
    has_rule_box = bool(_RULE_BOX_RE.search(stimuli))
    has_bullet_facts = len(re.findall(r"(?:^|\n|\\n)\s*[•◦]", stimuli)) >= 2 and not bool(re.search(r"\[실험\s*과정\]|\[탐구\s*과정\]", stimuli))
    is_pure_proc = bool(re.search(r"\[실험\s*과정|\[탐구\s*과정|\[탐구\s*활동", stimuli)) and not has_rule_box and not has_dialogue
    has_reading_passage = (not is_pure_proc) and (len(stimuli) >= 260) and (not has_table or has_rule_box or has_dialogue or has_bullet_facts)
    has_text_narrative = has_dialogue or has_rule_box or has_bullet_facts or has_reading_passage

    # 5) b_multi_panel (distinct data/visual/rule panels; ignore pure (가)/(나) procedure steps)
    proc_steps = _PROC_STEP_RE.findall(stimuli)
    panel_refs = _PANEL_LABEL_RE.findall(stem + " " + stimuli)
    # Count structural blocks in stimuli JSON if parseable
    stim_kinds = re.findall(r'"kind":\s*"([^"]+)"', stimuli)
    distinct_modalities = sum([
        int(has_table),
        int(has_graph),
        int(has_exp_setup),
        int(has_dialogue or has_rule_box or has_bullet_facts),
    ])
    has_multi_panel = (
        len(stim_kinds) >= 2
        or visual_count >= 2
        or distinct_modalities >= 2
        or (len(panel_refs) >= 2 and len(proc_steps) == 0)
    )

    # 6) Inquiry / Masking / Calc cues
    has_inquiry_cue = bool(_HYP_INQ_RE.search(full_q + " " + expl))
    unk_syms = []
    if re.search(r"[㉠㉡㉢㉣]", full_q):
        unk_syms.append("㉠㉡㉢")
    if re.search(r"[ⓐⓑⓒ]", full_q):
        unk_syms.append("ⓐⓑⓒ")
    if re.search(r"[㉮㉯㉰]", full_q):
        unk_syms.append("㉮㉯")
    if re.search(r"(?:^|[\s,(])([A-D]|[X-Z])\s*[,와과및~-]\s*([B-E]|[Y-Z])(?:[\s,.)는은이가을를]|$)", full_q):
        unk_syms.append("A/B/C_or_X/Y/Z")
    if re.search(r"[ⅠⅡⅢ]", full_q):
        unk_syms.append("Ⅰ~Ⅲ")
    if re.search(r"순서\s*없이|임의로|중\s*하나", full_q):
        unk_syms.append("순서없이_단서")
    if _MASK_BLANK_RE.search(stimuli):
        unk_syms.append("빈칸_물음표")

    has_calc_cue = bool(re.search(r"=|×|÷|비율|비례|연립|효율|운동량|충격량|이온\s*수|속력|가속도|MJ|kJ", full_q + " " + expl))

    return {
        "has_figure": has_fig,
        "inv1_visual_allowed": has_fig,
        "b_table_hint": has_table,
        "b_graph_hint": has_graph,
        "b_exp_setup_hint": has_exp_setup,
        "b_text_narrative_hint": has_text_narrative,
        "rule_box_cue": has_rule_box,
        "dialogue_cue": has_dialogue,
        "b_multi_panel_hint": has_multi_panel,
        "visual_count": visual_count,
        "inquiry_cue": has_inquiry_cue,
        "unknown_cues": unk_syms,
        "calc_cue": has_calc_cue,
    }


def repair_prediction_v3(pred: Dict[str, Any], has_figure: bool = True) -> Tuple[Dict[str, Any], List[str]]:
    """Deterministic 8-Enum alias normalizer + full canonical INV-1~5 post-repair."""
    repairs: List[str] = []
    out = dict(pred)

    raw_b = out.get("b_tags")
    if not isinstance(raw_b, list):
        raw_b = []
        repairs.append("B_NOT_LIST")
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

    # INV-1: has_figure == False -> no visual tags
    if not has_figure:
        dropped_vis = [t for t in clean_b if t in VIS_TAGS]
        if dropped_vis:
            clean_b = [t for t in clean_b if t not in VIS_TAGS]
            repairs.append(f"INV-1:drop_vis({dropped_vis})")

    core_b = [t for t in clean_b if t != "b_multi_panel"]
    if not core_b:
        clean_b.append("b_text_narrative")
        core_b = ["b_text_narrative"]
        repairs.append("CORE_B_EMPTY->b_text_narrative")
    # Note: AUTO_MULTI_PANEL (forcing b_multi_panel when len(core_b) >= 2) was removed
    # after Phase 4 LLM Eval confirmed single-panel composite figures/table-cell graphics
    # should retain the original E4_A b_multi_panel decision per phase3_schema_v3.md.

    pat = str(out.get("pat", "")).strip()
    if pat not in CANONICAL_PAT_SET:
        repairs.append(f"INVALID_PAT({pat})->c_pat_direct_concept")
        pat = "c_pat_direct_concept"

    try:
        hops = max(1, min(3, int(out.get("hops", 2))))
    except (TypeError, ValueError):
        hops = 2
        repairs.append("INVALID_HOPS->2")

    try:
        cross = 1 if int(out.get("cross", 0)) >= 1 else 0
    except (TypeError, ValueError):
        cross = 0
        repairs.append("INVALID_CROSS->0")

    try:
        mask = float(out.get("mask", 0.0))
    except (TypeError, ValueError):
        mask = 0.0
        repairs.append("INVALID_MASK->0.0")
    mask = min((0.0, 0.5, 1.0), key=lambda x: abs(x - mask))

    # INV-2: cross == 1 -> b_multi_panel == 1
    if cross == 1 and "b_multi_panel" not in clean_b:
        cross = 0
        repairs.append("INV-2:cross->0")

    # INV-3: direct_concept -> hops != 3 and mask <= 0.5
    if pat == "c_pat_direct_concept":
        if hops == 3:
            hops = 2
            repairs.append("INV-3:hops3->2")
        if mask > 0.5:
            mask = 0.5
            repairs.append("INV-3:mask1.0->0.5")

    # INV-5: entity_matching -> mask >= 0.5 and hops >= 2
    if pat == "c_pat_entity_matching":
        if mask < 0.5:
            mask = 0.5
            repairs.append("INV-5:mask0.0->0.5")
        if hops == 1:
            hops = 2
            repairs.append("INV-5:hops1->2")

    # INV-4: hops == 1 -> cross == 0 and mask <= 0.5
    if hops == 1:
        if cross == 1:
            cross = 0
            repairs.append("INV-4:cross->0")
        if mask > 0.5:
            mask = 0.5
            repairs.append("INV-4:mask1.0->0.5")

    out["b_tags"] = clean_b
    out["pat"] = pat
    out["hops"] = hops
    out["cross"] = cross
    out["mask"] = mask
    return out, repairs


def build_v3_bench_packets():
    from phase35_prepare_bench import extract_clean_fields, format_item_clean

    root = Path(r"C:\Data")
    audit_dir = root / "block_bc_audit"
    bench_dir = audit_dir / "phase35_bench"
    db_path = root / r"01_datasets\vectors\v2\unified_v2_287.db"

    bench_24 = json.loads((bench_dir / "bench_24_gold.json").read_text(encoding="utf-8"))
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    q_rows = conn.execute(
        """
        SELECT q.id, q.dataset, q.raw_text, q.question_json, q.answer_json, q.explanation,
               fv.has_figure
        FROM questions q
        JOIN fair_vectors fv ON q.id = fv.id
        """
    ).fetchall()
    q_map = {r["id"]: dict(r) for r in q_rows}

    blocks = []
    hints_map = {}
    for idx, item in enumerate(bench_24, 1):
        cf = extract_clean_fields(q_map[item["id"]])
        hints = extract_code_hints_v3(cf)
        hints_map[item["id"]] = hints
        blocks.append(f"--- [{idx}/24] ---\n" + format_item_clean(cf, include_expl=True, hints=hints))

    out_txt = bench_dir / "packets_code_hints_v3.txt"
    out_json = bench_dir / "bench_24_code_hints_v3.json"
    out_txt.write_text("\n\n".join(blocks), encoding="utf-8")
    out_json.write_text(json.dumps(hints_map, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated {out_txt} ({len(out_txt.read_text(encoding='utf-8'))} chars) and {out_json}")


if __name__ == "__main__":
    build_v3_bench_packets()
