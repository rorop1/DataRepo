"""v2 Block B (10D Format Grammar) Tag Quality Auditor (`audit_format_v2.py`).

Performs:
  1. Integrity & 287-item distribution + Block A / Block B(v1 7D vs v2 10D) / Block C(14D) comparison
     (unique patterns, Top-1 cluster, normalized entropy H_n, pairwise cosine, exact collision,
      cross-block orthogonality r(A,B) / r(B,C), and Leave-One-Feature-Out (LOFO) analysis).
  2. Deterministic Cross-Field Sanity Rules:
     - `has_fig_no_visual` (separating `has_fig_dialogue_only` speech-bubble figures)
     - `md_table_no_table` (stimuli table / markdown table present but fmt_table=0)
     - `dialogue_stim_no_dialogue` (stimuli kind=dialogue present but fmt_dialogue=0)
     - `exp_proc_with_passage` ([실험 과정]/[탐구 과정] present with fmt_passage=1)
     - `spectrum_anchor_drift` ('스펙트럼' present but fmt_model_spatial=0 or fmt_graph=1)
     - `high_panel_count` (panel_count >= 5 for over-splitting check)
     - `photo_with_exp_or_model_overlap` (informational check)
  3. v1 (`format_tags_287.jsonl`) <-> v2 (`format_tags_v2_287.jsonl`) Diff Summary.

Reads v1/v2 DBs and JSONLs strictly Read-Only.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

V2_DIR = Path(__file__).resolve().parent
VECTORS_DIR = V2_DIR.parent
V1_DB = VECTORS_DIR / "unified_287.db"
V1_FORMAT_JSONL = VECTORS_DIR / "format_tags_287.jsonl"
V2_DB = V2_DIR / "unified_v2_287.db"
DEFAULT_IN = V2_DIR / "format_tags_v2_287.jsonl"
DEFAULT_OUT = V2_DIR / "audit_format_v2_287.json"

VISUAL_TYPES = {"graph", "exp_setup", "model_spatial", "photo_illust", "process_schema"}
DIM_NAMES_10D = [
    "fmt_table",
    "fmt_graph_grp",
    "fmt_graph_complex_grp",
    "fmt_exp_setup",
    "fmt_model_spatial",
    "fmt_photo_illust",
    "fmt_process_schema",
    "fmt_passage_d",
    "fmt_dialogue",
    "has_same_type_multi_panel_d",
]

RE_EXP_PROC = re.compile(r"\[(실험|탐구)\s*(과정|활동|방법)\]")
RE_MD_TABLE = re.compile(r"\|[\s:-]+\|")
RE_SPECTRUM = re.compile(r"스펙트럼")
RE_SPEECH_BUBBLE = re.compile(r"(말풍선|대화하는\s*장면|학생\s*[A-C가-다].*말하고|토론하는\s*모습|채팅\s*화면|메신저)")


def load_jsonl_by_id(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                obj = json.loads(line)
                out[obj["id"]] = obj
    return out


def load_raw_items() -> dict[str, dict]:
    con = sqlite3.connect(f"file:{V1_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT id, dataset, question_json FROM v_items_full ORDER BY id"
    ).fetchall()
    con.close()
    out: dict[str, dict] = {}
    for r in rows:
        q = json.loads(r["question_json"])
        out[r["id"]] = {
            "id": r["id"],
            "dataset": r["dataset"],
            "has_figure": bool(q.get("has_figure")),
            "stem": q.get("stem", "") or "",
            "stimuli": q.get("stimuli") or [],
            "figure_description": q.get("figure_description") or "",
        }
    return out


def load_v2_blocks() -> tuple[dict[str, list[float]], dict[str, list[float]], dict[str, list[float]]]:
    con = sqlite3.connect(f"file:{V2_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT id, block_a_json, block_b_json, block_c_json FROM fair_vectors ORDER BY id"
    ).fetchall()
    con.close()
    a_map, b_old_map, c_map = {}, {}, {}
    for r in rows:
        a_map[r["id"]] = json.loads(r["block_a_json"])
        b_old_map[r["id"]] = json.loads(r["block_b_json"])
        c_map[r["id"]] = json.loads(r["block_c_json"])
    return a_map, b_old_map, c_map


def l2_norm(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n > 0 else [0.0 for _ in v]


def pairwise_cos(vecs: list[list[float]]) -> list[float]:
    n = len(vecs)
    sims: list[float] = []
    for i in range(n):
        vi = vecs[i]
        for j in range(i + 1, n):
            vj = vecs[j]
            sims.append(sum(a * b for a, b in zip(vi, vj)))
    return sims


def pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return num / (dx * dy) if dx > 0 and dy > 0 else 0.0


def block_stats(vecs: list[list[float]]) -> dict:
    n = len(vecs)
    rounded = [tuple(round(x, 4) for x in v) for v in vecs]
    cnt = Counter(rounded)
    uniq = len(cnt)
    top1 = cnt.most_common(1)[0][1]
    h = -sum((c / n) * math.log2(c / n) for c in cnt.values())
    h_n = h / math.log2(n) if n > 1 else 0.0
    sims = pairwise_cos(vecs)
    mean_c = sum(sims) / len(sims)
    std_c = math.sqrt(sum((s - mean_c) ** 2 for s in sims) / len(sims))
    coll = sum(1 for s in sims if s >= 0.9999) / len(sims) * 100.0
    zeros = sum(1 for v in vecs if sum(x * x for x in v) == 0.0)
    return {
        "uniq": uniq,
        "top1": top1,
        "H_n": round(h_n, 4),
        "mean_cos": round(mean_c, 4),
        "std_cos": round(std_c, 4),
        "coll_pct": round(coll, 3),
        "zeros": zeros,
        "sims": sims,
    }


def extract_stimuli_text_and_kinds(stimuli: list) -> tuple[str, set[str], bool]:
    texts: list[str] = []
    kinds: set[str] = set()
    has_table_struct = False
    for s in stimuli:
        if isinstance(s, dict):
            k = str(s.get("kind", "")).strip().lower()
            if k:
                kinds.add(k)
            if k == "table" or "rows" in s:
                has_table_struct = True
            for field in ("title", "text"):
                val = s.get(field)
                if isinstance(val, str) and val.strip():
                    texts.append(val)
            if isinstance(s.get("lines"), list):
                texts.extend(str(x) for x in s["lines"])
        elif isinstance(s, str):
            texts.append(s)
    full = "\n".join(texts)
    if RE_MD_TABLE.search(full):
        has_table_struct = True
    return full, kinds, has_table_struct


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit v2 Block B 10D format tags (N=287)")
    parser.add_argument("--in", dest="in_path", default=str(DEFAULT_IN))
    parser.add_argument("--out", dest="out_path", default=str(DEFAULT_OUT))
    args = parser.parse_args()

    in_path = Path(args.in_path)
    out_path = Path(args.out_path)

    v2_map = load_jsonl_by_id(in_path)
    raw_map = load_raw_items()
    v1_map = load_jsonl_by_id(V1_FORMAT_JSONL)
    a_map, b_old_map, c_map = load_v2_blocks()

    ids = sorted(raw_map.keys())
    assert set(v2_map.keys()) == set(ids), f"ID mismatch: {len(v2_map)} vs {len(ids)}"

    # 1. Block comparison & LOFO
    vecs_a = [a_map[i] for i in ids]
    vecs_b_old = [b_old_map[i] for i in ids]
    vecs_b_new = [v2_map[i]["block_b_10d"] for i in ids]
    vecs_c = [c_map[i] for i in ids]

    st_a = block_stats(vecs_a)
    st_b_old = block_stats(vecs_b_old)
    st_b_new = block_stats(vecs_b_new)
    st_c = block_stats(vecs_c)

    r_ab = round(pearson(st_a["sims"], st_b_new["sims"]), 4)
    r_bc = round(pearson(st_b_new["sims"], st_c["sims"]), 4)
    r_ab_old = round(pearson(st_a["sims"], st_b_old["sims"]), 4)
    r_bc_old = round(pearson(st_b_old["sims"], st_c["sims"]), 4)

    print("=== 1. BLOCK COMPARISON (N=287) ===")
    for name, st, extra in [
        ("Block A (11D)", st_a, ""),
        ("Block C (14D)", st_c, ""),
        ("Block B Old (7D)", st_b_old, f"r(A)={r_ab_old:+.3f}, r(C)={r_bc_old:+.3f}"),
        ("Block B New (10D)", st_b_new, f"r(A)={r_ab:+.3f}, r(C)={r_bc:+.3f}"),
    ]:
        print(
            f"  {name:18s}: uniq={st['uniq']:3d}/287, top1={st['top1']:2d}, "
            f"H_n={st['H_n']:.4f}, cos={st['mean_cos']:.3f}±{st['std_cos']:.3f}, "
            f"coll={st['coll_pct']:.2f}%, zero={st['zeros']}  {extra}"
        )

    # LOFO analysis on 10D raw weighted components
    lofo_rows = []
    # Reconstruct pre-normalized weighted components from binary flags
    raw_cols = []
    for i in ids:
        rec = v2_map[i]
        # Exact same weights as encode_block_b_v2
        g_cnt = rec["fmt_graph"] + rec["fmt_graph_complex"]
        g_w = (1.0 / math.sqrt(g_cnt)) if g_cnt > 0 else 0.0
        d = 1.0 / math.sqrt(2.0)
        raw_cols.append([
            float(rec["fmt_table"]),
            float(rec["fmt_graph"]) * g_w,
            float(rec["fmt_graph_complex"]) * g_w,
            float(rec["fmt_exp_setup"]),
            float(rec["fmt_model_spatial"]),
            float(rec["fmt_photo_illust"]),
            float(rec["fmt_process_schema"]),
            float(rec["fmt_passage"]) * d,
            float(rec["fmt_dialogue"]),
            float(rec["has_same_type_multi_panel"]) * d,
        ])

    # Column-wise Pearson for max_r
    col_vecs = [[row[k] for row in raw_cols] for k in range(10)]
    print("\n=== 2. LOFO FEATURE CONTRIBUTION (N=287) ===")
    for k, dname in enumerate(DIM_NAMES_10D):
        dropped = [l2_norm([row[j] for j in range(10) if j != k]) for row in raw_cols]
        st_d = block_stats(dropped)
        du = st_d["uniq"] - st_b_new["uniq"]
        dc = st_d["coll_pct"] - st_b_new["coll_pct"]
        dh = st_d["H_n"] - st_b_new["H_n"]
        max_r = max(abs(pearson(col_vecs[k], col_vecs[j])) for j in range(10) if j != k)
        fire = sum(1 for x in col_vecs[k] if x > 0)
        lofo_rows.append({
            "dim": dname,
            "fire_cnt": fire,
            "fire_pct": round(fire / len(ids) * 100, 1),
            "delta_uniq": du,
            "delta_coll_pct": round(dc, 3),
            "delta_H_n": round(dh, 4),
            "zero_after_drop": st_d["zeros"],
            "max_abs_r": round(max_r, 3),
        })
        print(
            f"  {dname:28s}: fire={fire:3d} ({fire/len(ids)*100:4.1f}%) | "
            f"Δuniq={du:+3d}, Δcoll={dc:+6.3f}%, ΔH_n={dh:+.4f}, zero={st_d['zeros']}, max|r|={max_r:.2f}"
        )

    # 3. Deterministic Audit Rules
    flags: dict[str, list[dict]] = defaultdict(list)
    for iid in ids:
        raw = raw_map[iid]
        rec = v2_map[iid]
        stim_text, stim_kinds, has_table_struct = extract_stimuli_text_and_kinds(raw["stimuli"])
        fd = raw["figure_description"]
        fd_str = json.dumps(fd, ensure_ascii=False) if isinstance(fd, (dict, list)) else str(fd)
        all_text = f"{raw['stem']}\n{stim_text}\n{fd_str}"
        mtypes = [m["type"] for m in rec["materials_list"]]
        has_visual = any(t in VISUAL_TYPES for t in mtypes)

        # Rule 1: has_figure=True but no visual type
        if raw["has_figure"] and not has_visual:
            is_bubble = bool(RE_SPEECH_BUBBLE.search(fd_str)) and rec["fmt_dialogue"] == 1
            rule_name = "has_fig_dialogue_only" if is_bubble else "has_fig_no_visual"
            flags[rule_name].append({
                "id": iid,
                "types": mtypes,
                "fd_head": fd_str[:160],
                "reason": rec["reason"],
            })

        # Rule 2: table in stimuli but fmt_table=0
        if has_table_struct and rec["fmt_table"] == 0:
            flags["md_table_no_table"].append({
                "id": iid,
                "types": mtypes,
                "stim_kinds": sorted(stim_kinds),
                "reason": rec["reason"],
            })

        # Rule 3: dialogue in stimuli but fmt_dialogue=0
        if "dialogue" in stim_kinds and rec["fmt_dialogue"] == 0:
            flags["dialogue_stim_no_dialogue"].append({
                "id": iid,
                "types": mtypes,
                "reason": rec["reason"],
            })

        # Rule 4: [실험 과정]/[탐구 과정] with fmt_passage=1
        if RE_EXP_PROC.search(all_text) and rec["fmt_passage"] == 1:
            flags["exp_proc_with_passage"].append({
                "id": iid,
                "types": mtypes,
                "stem": raw["stem"][:100],
                "reason": rec["reason"],
            })

        # Rule 5: spectrum anchor check
        if RE_SPECTRUM.search(all_text):
            if rec["fmt_model_spatial"] == 0 or rec["fmt_graph"] == 1:
                flags["spectrum_anchor_drift"].append({
                    "id": iid,
                    "types": mtypes,
                    "fd_head": fd_str[:160],
                    "reason": rec["reason"],
                })

        # Rule 6: high panel_count >= 5
        if rec["panel_count"] >= 5:
            flags["high_panel_count"].append({
                "id": iid,
                "panel_count": rec["panel_count"],
                "materials_list": rec["materials_list"],
                "reason": rec["reason"],
            })

    print("\n=== 3. DETERMINISTIC AUDIT FLAGS ===")
    for rule in [
        "has_fig_no_visual",
        "has_fig_dialogue_only",
        "md_table_no_table",
        "dialogue_stim_no_dialogue",
        "exp_proc_with_passage",
        "spectrum_anchor_drift",
        "high_panel_count",
    ]:
        items = flags.get(rule, [])
        print(f"  [{rule}] count={len(items)}")
        for it in items:
            print(f"    - {it}")

    # 4. v1 <-> v2 Diff
    pairs = [
        ("fmt_표", "fmt_table"),
        ("fmt_그래프", "fmt_graph"),
        ("is_multi_axis_graph", "fmt_graph_complex"),
        ("fmt_실험도", "fmt_exp_setup"),
        ("fmt_대화", "fmt_dialogue"),
        ("fmt_글", "fmt_passage"),
    ]
    v1_v2_diff = {}
    print("\n=== 4. v1 <-> v2 DIFF SUMMARY (N=287) ===")
    for k1, k2 in pairs:
        both1, only1, only2, both0 = [], [], [], []
        for iid in ids:
            v1v = int(v1_map[iid].get(k1, 0))
            v2v = int(v2_map[iid].get(k2, 0))
            if v1v and v2v:
                both1.append(iid)
            elif v1v and not v2v:
                only1.append(iid)
            elif not v1v and v2v:
                only2.append(iid)
            else:
                both0.append(iid)
        agree = (len(both1) + len(both0)) / len(ids) * 100.0
        v1_v2_diff[f"{k1}_vs_{k2}"] = {
            "agree_pct": round(agree, 1),
            "both1": len(both1),
            "only_v1": len(only1),
            "only_v2": len(only2),
            "only_v1_sample": only1[:8],
            "only_v2_sample": only2[:8],
        }
        print(
            f"  {k1:19s} vs {k2:18s}: agree={agree:5.1f}% | "
            f"both1={len(both1):3d}, only_v1={len(only1):3d}, only_v2={len(only2):3d}"
        )

    # Top-10 most common 10D patterns
    pattern_cnt = Counter(
        tuple(
            d.replace("fmt_", "")
            for d in [
                "fmt_table",
                "fmt_graph",
                "fmt_graph_complex",
                "fmt_exp_setup",
                "fmt_model_spatial",
                "fmt_photo_illust",
                "fmt_process_schema",
                "fmt_passage",
                "fmt_dialogue",
                "has_same_type_multi_panel",
            ]
            if v2_map[iid][d]
        )
        for iid in ids
    )
    print("\n=== 5. TOP-10 FORMAT COMBINATIONS (N=287) ===")
    for pat, cnt in pattern_cnt.most_common(10):
        print(f"  {cnt:3d} ({cnt/len(ids)*100:4.1f}%): {', '.join(pat)}")

    report = {
        "n_items": len(ids),
        "block_comparison": {
            "block_a_11d": {k: v for k, v in st_a.items() if k != "sims"},
            "block_c_14d": {k: v for k, v in st_c.items() if k != "sims"},
            "block_b_old_7d": {
                **{k: v for k, v in st_b_old.items() if k != "sims"},
                "r_with_a": r_ab_old,
                "r_with_c": r_bc_old,
            },
            "block_b_new_10d": {
                **{k: v for k, v in st_b_new.items() if k != "sims"},
                "r_with_a": r_ab,
                "r_with_c": r_bc,
            },
        },
        "lofo": lofo_rows,
        "deterministic_flags": dict(flags),
        "v1_v2_diff": v1_v2_diff,
        "top_patterns": [{"pattern": list(p), "count": c} for p, c in pattern_cnt.most_common(15)],
    }
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved audit report -> {out_path}")


if __name__ == "__main__":
    main()
