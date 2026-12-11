#!/usr/bin/env python3
"""
Phase 3.5: Prepare Stratified 24-Item Blind Benchmark + 6 Non-Overlapping Few-Shot Anchors
and 3 Code-Preprocessed Packet Variants (Zero Label Leakage).
"""

import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
AUDIT_DIR = ROOT / "block_bc_audit"
OUT_DIR = AUDIT_DIR / "phase35_bench"
OUT_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = ROOT / r"01_datasets\vectors\v2\unified_v2_287.db"
MASTER_PATH = AUDIT_DIR / "pilot_75_v3_master.json"

PATS_6 = [
    "c_pat_direct_concept",
    "c_pat_entity_matching",
    "c_pat_causal_mech",
    "c_pat_data_trend",
    "c_pat_quant_calc",
    "c_pat_inquiry_design",
]


def safe_json_load(s):
    if not s:
        return {}
    if isinstance(s, (dict, list)):
        return s
    try:
        return json.loads(s)
    except Exception:
        return {}


def extract_clean_fields(q_row: dict) -> dict:
    qj = safe_json_load(q_row.get("question_json"))
    aj = safe_json_load(q_row.get("answer_json"))

    stem = ""
    stimuli = ""
    fig_desc = ""
    bogi = ""
    choices = ""

    if isinstance(qj, dict):
        stem = str(qj.get("stem") or qj.get("question") or "")
        st = qj.get("stimuli") or qj.get("stimulus") or qj.get("materials") or ""
        if isinstance(st, (dict, list)):
            stimuli = json.dumps(st, ensure_ascii=False)
        else:
            stimuli = str(st)
        fd = qj.get("figure_description") or qj.get("figures") or qj.get("visual_description") or ""
        if isinstance(fd, (dict, list)):
            fig_desc = json.dumps(fd, ensure_ascii=False)
        else:
            fig_desc = str(fd)
        bg = qj.get("bogi") or qj.get("options_gnd") or ""
        if isinstance(bg, (dict, list)):
            bogi = json.dumps(bg, ensure_ascii=False)
        else:
            bogi = str(bg)
        ch = qj.get("choices") or ""
        if isinstance(ch, (dict, list)):
            choices = json.dumps(ch, ensure_ascii=False)
        else:
            choices = str(ch)

    raw_text = str(q_row.get("raw_text") or "").strip()
    if not stem and raw_text:
        stem = raw_text[:600]

    ans = ""
    expl = str(q_row.get("explanation") or "").strip()
    if isinstance(aj, dict):
        ans = str(aj.get("answer") or aj.get("correct_answer") or "")
        if not expl:
            expl = str(aj.get("explanation") or aj.get("solution") or "")
    elif isinstance(aj, str):
        ans = aj

    return {
        "id": q_row["id"],
        "has_figure": bool(q_row["has_figure"]),
        "stem": stem.strip(),
        "stimuli": stimuli.strip(),
        "figure_description": fig_desc.strip(),
        "bogi": bogi.strip(),
        "choices": choices.strip(),
        "raw_text": raw_text,
        "answer": ans.strip(),
        "explanation": expl.strip(),
    }


def compute_code_hints(cf: dict) -> dict:
    """Deterministic Code Pre-extractor (Step 1) — zero label leakage, purely from raw item fields."""
    full_q = "\n".join([cf["stem"], cf["stimuli"], cf["figure_description"], cf["raw_text"]])
    expl = cf["explanation"]

    has_fig = cf["has_figure"]
    # Table syntax detection
    has_table = bool(
        re.search(r"\|[-:]+\|", full_q)
        or re.search(r"표는|표와 같이|다음 표|\[표\]|표 \(", full_q)
        or ('"type": "table"' in cf["stimuli"])
    )
    # Graph syntax detection (only if has_fig)
    has_graph_kw = bool(
        has_fig
        and re.search(r"그래프|가로축|세로축|x축|y축|곡선|막대|산점도|추세선|변화량|시간에 따른", cf["figure_description"] + " " + cf["stem"] + " " + cf["stimuli"])
    )
    # Experimental setup keywords
    has_exp_kw = bool(
        has_fig
        and re.search(r"실험 장치|비커|시험관|검류계|코일|전원 장치|가열|발사|전도성|측정기", cf["figure_description"] + " " + cf["stem"])
    )
    # Dialogue / narrative detection
    has_dialogue = bool(re.search(r"학생\s*[A-C가-다]|교사\s*:|대화|말풍선", full_q))
    # Panel count heuristic
    panel_markers = set(re.findall(r"\((가|나|다)\)", cf["stem"] + " " + cf["stimuli"] + " " + cf["figure_description"]))
    distinct_blocks = sum([
        int(has_table),
        int(has_graph_kw),
        int(has_exp_kw),
        int(has_dialogue),
    ])
    multi_panel_hint = (len(panel_markers) >= 2) or (distinct_blocks >= 2)

    # Hypothesis / inquiry keywords
    has_hyp_kw = bool(re.search(r"가설|대조군|실험군|조작\s*변인|통제\s*변인|종속\s*변인|탐구\s*설계", full_q + " " + expl))

    # Unknown / masked symbols
    unk_syms = []
    if re.search(r"[㉠㉡㉢㉣]", full_q):
        unk_syms.append("㉠㉡㉢")
    if re.search(r"[ⓐⓑⓒ]", full_q):
        unk_syms.append("ⓐⓑⓒ")
    if re.search(r"(?:^|[\s,(])([A-D])\s*[,와과및~-]\s*([B-E])(?:[\s,.)는은이가을를]|$)", full_q):
        unk_syms.append("A/B/C")
    if re.search(r"[ⅠⅡⅢ]", full_q):
        unk_syms.append("Ⅰ~Ⅲ")
    if re.search(r"순서\s*없이|임의로|어느\s*하나", full_q):
        unk_syms.append("순서없이_매칭단서")

    # Calc / formula signal in explanation
    has_calc_kw = bool(re.search(r"=|×|÷|비율|비례|연립|효율|운동량|충격량|몰수|이온\s*수|전력|저항|속력|가속도", expl))

    return {
        "has_figure": has_fig,
        "inv1_visual_allowed": has_fig,
        "table_signal": has_table,
        "graph_signal": has_graph_kw,
        "exp_setup_signal": has_exp_kw,
        "dialogue_signal": has_dialogue,
        "panel_markers": sorted(panel_markers),
        "multi_panel_hint": multi_panel_hint,
        "hypothesis_inquiry_signal": has_hyp_kw,
        "unknown_symbol_signals": unk_syms,
        "calc_signal_in_expl": has_calc_kw,
    }


def select_stratified_24_and_fewshot_6(master: list, q_map: dict):
    by_pat = defaultdict(list)
    for r in master:
        by_pat[r["gold_pat_6way"]].append(r)

    bench_24 = []
    fewshot_6 = []

    for pat in PATS_6:
        pool = by_pat[pat]
        # Score items for diversity in bench_24: prefer covering different hops, cross, has_fig, kice+mock
        selected = []
        used_ids = set()

        # Sort deterministically by id first
        pool_sorted = sorted(pool, key=lambda x: x["id"])

        # Greedy diversity pick for 4 bench items
        seen_hops = set()
        seen_cross = set()
        seen_ds = set()
        seen_fig = set()
        for _ in range(4):
            best = None
            best_score = -1
            for item in pool_sorted:
                if item["id"] in used_ids:
                    continue
                h = item["gold_hops"]
                cr = int(item["v3_block_c"][9])
                ds = item["dataset"]
                hf = bool(q_map[item["id"]]["has_figure"])
                sc = (
                    (3 if h not in seen_hops else 0)
                    + (2 if cr not in seen_cross else 0)
                    + (2 if ds not in seen_ds else 0)
                    + (1 if hf not in seen_fig else 0)
                )
                if sc > best_score:
                    best_score = sc
                    best = item
            selected.append(best)
            used_ids.add(best["id"])
            seen_hops.add(best["gold_hops"])
            seen_cross.add(int(best["v3_block_c"][9]))
            seen_ds.add(best["dataset"])
            seen_fig.add(bool(q_map[best["id"]]["has_figure"]))

        bench_24.extend(selected)

        # Pick 1 clean non-overlapping few-shot prototype from remaining pool
        rem = [x for x in pool_sorted if x["id"] not in used_ids]
        # Prefer a KICE or clear representative item
        rem.sort(key=lambda x: (0 if x["dataset"] == "kice2028_37" else 1, x["id"]))
        fewshot_6.append(rem[0])

    return bench_24, fewshot_6


def format_item_clean(cf: dict, include_expl: bool = True, hints: dict = None) -> str:
    lines = [f"### ITEM: {cf['id']} | has_figure={cf['has_figure']}"]
    if hints is not None:
        lines.append(f"[CODE_HINTS] {json.dumps(hints, ensure_ascii=False)}")
    if cf["stem"]:
        lines.append(f"[발문] {cf['stem'][:500]}")
    if cf["stimuli"]:
        lines.append(f"[제시자료] {cf['stimuli'][:900]}")
    if cf["figure_description"]:
        lines.append(f"[그림묘사] {cf['figure_description'][:900]}")
    if cf["bogi"]:
        lines.append(f"[보기] {cf['bogi'][:500]}")
    if cf["choices"]:
        lines.append(f"[선지] {cf['choices'][:350]}")
    if not cf["stimuli"] and not cf["figure_description"] and cf["raw_text"]:
        lines.append(f"[원문] {cf['raw_text'][:900]}")
    if include_expl:
        lines.append(f"[정답] {cf['answer']}")
        lines.append(f"[해설] {cf['explanation'][:900]}")
    return "\n".join(lines)


def main():
    with open(MASTER_PATH, encoding="utf-8") as f:
        master = json.load(f)

    conn = sqlite3.connect(DB_PATH)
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

    bench_24, fewshot_6 = select_stratified_24_and_fewshot_6(master, q_map)

    assert len(bench_24) == 24
    assert len(fewshot_6) == 6
    assert set(x["id"] for x in bench_24).isdisjoint(set(x["id"] for x in fewshot_6))

    # Save gold key (NEVER shown to subagents!)
    with open(OUT_DIR / "bench_24_gold.json", "w", encoding="utf-8") as f:
        json.dump(bench_24, f, ensure_ascii=False, indent=2)

    # Save few-shot prototypes (with gold tags, non-overlapping!)
    fs_out = []
    for item in fewshot_6:
        cf = extract_clean_fields(q_map[item["id"]])
        fs_out.append({
            "id": item["id"],
            "packet": format_item_clean(cf, include_expl=True),
            "gold": {
                "v3_block_b": item["v3_block_b"],
                "v3_block_c": item["v3_block_c"],
                "gold_pat_6way": item["gold_pat_6way"],
                "gold_hops": item["gold_hops"],
                "note": item.get("note", ""),
            },
        })
    with open(OUT_DIR / "fewshot_6_anchors.json", "w", encoding="utf-8") as f:
        json.dump(fs_out, f, ensure_ascii=False, indent=2)

    # Build 3 blind packet files for bench_24
    raw_no_expl_blocks = []
    clean_with_expl_blocks = []
    code_hints_blocks = []
    hints_map = {}

    for idx, item in enumerate(bench_24, 1):
        cf = extract_clean_fields(q_map[item["id"]])
        hints = compute_code_hints(cf)
        hints_map[item["id"]] = hints

        raw_no_expl_blocks.append(f"--- [{idx}/24] ---\n" + format_item_clean(cf, include_expl=False))
        clean_with_expl_blocks.append(f"--- [{idx}/24] ---\n" + format_item_clean(cf, include_expl=True))
        code_hints_blocks.append(f"--- [{idx}/24] ---\n" + format_item_clean(cf, include_expl=True, hints=hints))

    (OUT_DIR / "packets_raw_no_expl.txt").write_text("\n\n".join(raw_no_expl_blocks), encoding="utf-8")
    (OUT_DIR / "packets_clean_with_expl.txt").write_text("\n\n".join(clean_with_expl_blocks), encoding="utf-8")
    (OUT_DIR / "packets_code_hints.txt").write_text("\n\n".join(code_hints_blocks), encoding="utf-8")
    with open(OUT_DIR / "bench_24_code_hints.json", "w", encoding="utf-8") as f:
        json.dump(hints_map, f, ensure_ascii=False, indent=2)

    print("=== Phase 3.5 Bench 24 Prepared ===")
    print("Pat dist:", Counter(x["gold_pat_6way"] for x in bench_24))
    print("Hops dist:", Counter(x["gold_hops"] for x in bench_24))
    print("Dataset dist:", Counter(x["dataset"] for x in bench_24))
    print("has_figure dist:", Counter(bool(q_map[x["id"]]["has_figure"]) for x in bench_24))
    print("cross_panel_link dist:", Counter(int(x["v3_block_c"][9]) for x in bench_24))
    print("hidden_masking dist:", Counter(float(x["v3_block_c"][10]) for x in bench_24))
    print("Packet sizes (chars):",
          len("\n\n".join(raw_no_expl_blocks)),
          len("\n\n".join(clean_with_expl_blocks)),
          len("\n\n".join(code_hints_blocks)))
    print("Bench IDs:", [x["id"] for x in bench_24])
    print("Fewshot IDs:", [x["id"] for x in fewshot_6])


if __name__ == "__main__":
    main()
