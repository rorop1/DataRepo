"""v2 Block C Tag Quality Auditor (`audit_tags_v2.py`).

Combines:
  1. [Mainstream] Deterministic Cross-Field Sanity Rules:
     - Internal tag contradictions (masking/unk mismatch, tier vs hops, zero-complexity h3, etc.)
     - Format & v1 metadata cross-checks (table/graph vs concept+h1, v1 calc/inquiry/multi-material)
     - Raw text cue checks (comparison/inquiry cues in stem/bogi/choices)
     - List-First `unk_details` hygiene (grouped tokens, simple label leaks, cross-kind duplicates)
  2. [Contrarian 1] Cross-View k-NN Disagreement:
     - Finds Top-K neighbors in independent Block A+B (content+format) space and flags items
       whose Block C tags strongly disagree with their A+B neighbors or are isolated in Block C.
  3. Optional 2-Pass Consistency Diff (`--pass2`):
     - Compares Pass 1 vs Pass 2 JSONL (e.g., `kice2028_37_pass2.jsonl`) and boosts priority
       for any unstable items.

Reads v1 DB and raw feature JSON strictly Read-Only.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from build_fair_vectors_and_db_v2 import (
    DAMP,
    PATTERNS,
    V1_DB,
    V1_RAW_JSON,
    V2_DIR,
    combine_blocks,
    l2_normalize,
)

# Regex patterns for raw text & unk_details checks
RE_COMPARE_STRONG = re.compile(
    r"(보다\s*(크다|작다|많다|적다|높다|낮다|길다|짧다|빠르다|느리다|강하다|약하다|멀다|가깝다)"
    r"|가장\s*(크|작|많|적|높|낮|길|짧|빠르|느리|강하|약하)"
    r"|\d+\s*배(이다|보다|\s)"
    r"|비율은|최댓값|최솟값|최대이다|최소이다|같다\.)"
)
RE_COMPARE_WEAK = re.compile(
    r"(보다|크다|작다|많다|적다|높다|낮다|같다|비율|배|최대|최소|순서|먼저|나중|증가|감소|수치|값|몇|얼마|\d)"
)
RE_INQUIRY_STRONG = re.compile(
    r"(조작\s*변인|통제\s*변인|종속\s*변인|대조군|실험군|가설을\s*검증|가설\s*설정|실험\s*설계|탐구\s*과정)"
)
RE_UNK_GROUPED = re.compile(r"[/~,·]|(?:\s및\s)")
RE_UNK_LABEL_LEAK = re.compile(
    r"^(물체|학생|실험|지점|구간|그림|자료|표)\s*[\(\[]?[A-Za-z가-힣0-9ⅠⅡⅢ]+[\)\]]?$"
)

SEVERITY_WEIGHT = {"HIGH": 4, "MED": 2, "LOW": 1}


def load_jsonl(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            out[obj["id"]] = obj
    return out


def load_v1_context() -> tuple[dict[str, dict], dict[str, dict]]:
    raw_fv = json.loads(V1_RAW_JSON.read_text(encoding="utf-8"))
    raw_map = {item["id"]: item["features"] for item in raw_fv["items"]}

    con = sqlite3.connect(f"file:{V1_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    q_map = {
        r["id"]: dict(r)
        for r in con.execute(
            "SELECT id, dataset, primary_standard, standard_domain_name, "
            "question_json, intent, explanation FROM v_items_full"
        ).fetchall()
    }
    con.close()
    return raw_map, q_map


def build_blocks_for_item(rf: dict, tg: dict) -> tuple[list[float], list[float], list[float]]:
    raw_a = [
        float(rf[f"domain_oh_{i}"]) + 0.5 * float(rf[f"sec_domain_oh_{i}"])
        for i in range(1, 7)
    ] + [
        float(rf[f"disc_{d}"]) + 0.5 * float(rf[f"sec_disc_{d}"])
        for d in ("물", "화", "생", "지")
    ] + [float(rf["has_secondary_std"])]
    va = l2_normalize(raw_a)

    raw_b = [
        float(rf["fmt_표"]),
        float(rf["fmt_모식도"]),
        float(rf["fmt_그래프"]) * DAMP,
        float(rf["is_multi_axis_graph"]) * DAMP,
        float(rf["fmt_글"]) * DAMP,
        float(rf["fmt_대화"]) * DAMP,
    ]
    vb = l2_normalize(raw_b)

    tf = tg["features"]
    hops = int(tg["reasoning_hops"])
    raw_c = (
        [1.0 if tg["primary_pattern_4way"] == p else 0.0 for p in PATTERNS]
        + [float(tg["solve_multi_synthesis"])]
        + [DAMP if hops == k else 0.0 for k in (1, 2, 3)]
        + [
            float(tf["demand_quant_compare_damped"]),
            float(tf["demand_causal_predict_damped"]),
        ]
        + [
            float(tf[f"unk_{k}_nl_damped"])
            for k in ("entity", "value", "axis_cond", "relation")
        ]
    )
    vc = l2_normalize(raw_c)
    return va, vb, vc


def dot(u: list[float], v: list[float]) -> float:
    return sum(a * b for a, b in zip(u, v))


def cosine(u: list[float], v: list[float]) -> float:
    nu = math.sqrt(dot(u, u))
    nv = math.sqrt(dot(v, v))
    if nu == 0.0 or nv == 0.0:
        return 0.0
    return dot(u, v) / (nu * nv)


def extract_choice_text(q_obj: dict) -> str:
    parts: list[str] = []
    if q_obj.get("bogi"):
        bogi = q_obj["bogi"]
        parts.append(json.dumps(bogi, ensure_ascii=False) if isinstance(bogi, (dict, list)) else str(bogi))
    if q_obj.get("choices"):
        parts.append(" ".join(str(c) for c in q_obj["choices"]))
    # Include dialogue lines if student dialogue item
    if q_obj.get("stimuli"):
        stim = q_obj["stimuli"]
        stim_s = json.dumps(stim, ensure_ascii=False) if isinstance(stim, (dict, list)) else str(stim)
        if "학생" in (q_obj.get("stem") or "") or "학생 A" in stim_s:
            parts.append(stim_s)
    return " ".join(parts)


def run_sanity_rules(
    qid: str, tg: dict, rf: dict, q_row: dict
) -> list[dict]:
    flags: list[dict] = []

    def add(code: str, sev: str, msg: str) -> None:
        flags.append({"code": code, "severity": sev, "weight": SEVERITY_WEIGHT[sev], "msg": msg})

    pat = tg["primary_pattern_4way"]
    syn = int(tg["solve_multi_synthesis"])
    hops = int(tg["reasoning_hops"])
    d_cmp = int(tg["demand_quant_compare"])
    d_cau = int(tg["demand_causal_predict"])
    mode = tg["masking_mode"]
    tier = tg["puzzle_tier"]
    details = tg.get("unk_details") or {}
    counts = {k: len(details.get(k, [])) for k in ("entity", "value", "axis_cond", "relation")}
    total_unk = sum(counts.values())
    active_kinds = sum(1 for v in counts.values() if v > 0)

    # --- A. Internal tag contradictions ---
    if (total_unk == 0) != (mode == "none"):
        add("R_INTERNAL_MASK_MISMATCH", "HIGH", f"total_unk={total_unk} vs masking_mode={mode}")

    if tier in ("L2_다중은닉", "L3_복합연쇄") and hops == 1:
        add("R_INTERNAL_TIER_HOPS_LOW", "HIGH", f"tier={tier}인데 reasoning_hops=1")

    if (
        tier == "L0_공개"
        and syn == 0
        and d_cmp == 0
        and d_cau == 0
        and pat == "concept"
        and hops == 3
    ):
        add("R_INTERNAL_ZERO_COMPLEXITY_H3", "HIGH", "L0+concept+syn0+demand0인데 reasoning_hops=3")

    if mode == "hybrid" and active_kinds <= 1 and total_unk <= 1:
        add("R_INTERNAL_HYBRID_ONE_KIND", "MED", f"masking_mode=hybrid인데 total_unk={total_unk}, kinds={active_kinds}")

    if pat == "quant_calc" and hops == 1:
        add("R_INTERNAL_CALC_H1", "MED", "primary_pattern=quant_calc인데 reasoning_hops=1")

    # --- B. Format & v1 metadata cross-checks ---
    has_table_or_graph = (float(rf.get("fmt_표", 0)) > 0) or (float(rf.get("fmt_그래프", 0)) > 0)
    if has_table_or_graph and pat == "concept" and hops == 1 and d_cmp == 0 and total_unk == 0:
        add("R_FMT_DATA_CONCEPT_H1", "MED", "표/그래프 포함 문항인데 concept+h1+cmp0+L0")

    v1_calc = int(float(rf.get("has_calculation", 0)) > 0)
    if v1_calc == 1 and pat == "concept" and hops == 1:
        add("R_V1_CALC_CONFLICT", "MED", "v1 has_calculation=1인데 concept+h1")
    elif v1_calc == 0 and pat == "quant_calc":
        add("R_V1_CALC_REVERSE", "LOW", "v1 has_calculation=0인데 quant_calc로 태깅")

    v1_inq = int(float(rf.get("is_experiment_design", 0)) > 0)
    if v1_inq == 1 and pat != "inquiry_control":
        add("R_V1_INQUIRY_CONFLICT", "MED", f"v1 is_experiment_design=1인데 pat={pat}")

    v1_multi = int(float(rf.get("is_multi_material", 0)) > 0)
    if v1_multi == 1 and syn == 0 and hops >= 2:
        add("R_V1_MULTI_MAT_CONFLICT", "LOW", "v1 is_multi_material=1 & hops>=2인데 syn=0")

    # --- C. Raw text cue checks ---
    q_obj = json.loads(q_row["question_json"]) if q_row.get("question_json") else {}
    choice_text = extract_choice_text(q_obj)
    full_text = " ".join(
        [
            str(q_obj.get("stem") or ""),
            choice_text,
            str(q_row.get("intent") or ""),
            str(q_row.get("explanation") or ""),
        ]
    )

    m_cmp = RE_COMPARE_STRONG.search(choice_text)
    if d_cmp == 0 and m_cmp:
        add("R_TEXT_COMPARE_MISSED", "MED", f"demand_quant_compare=0인데 보기/선지에 '{m_cmp.group(0)}' 존재")
    elif d_cmp == 1 and not RE_COMPARE_WEAK.search(choice_text + " " + str(q_obj.get("stem") or "")):
        add("R_TEXT_COMPARE_NO_CUE", "LOW", "demand_quant_compare=1인데 발문/보기/선지에 비교·수치 단서 없음")

    inq_hits = RE_INQUIRY_STRONG.findall(full_text)
    if pat != "inquiry_control" and len(inq_hits) >= 2:
        add("R_TEXT_INQUIRY_CUE", "MED", f"pat={pat}인데 탐구/변인 단서 {len(inq_hits)}회({inq_hits[:2]})")

    # --- D. List-First unk_details hygiene ---
    seen_across_kinds: dict[str, str] = {}
    for kind, toks in details.items():
        for tok in toks:
            if RE_UNK_GROUPED.search(tok):
                add("R_UNK_GROUPED_TOKEN", "HIGH", f"unk_details.{kind} 묶어쓰기 의심: '{tok}'")
            if RE_UNK_LABEL_LEAK.match(tok):
                add("R_UNK_LABEL_LEAK", "HIGH", f"unk_details.{kind} 단순 라벨 누수 의심: '{tok}'")
            if tok in seen_across_kinds and seen_across_kinds[tok] != kind:
                add(
                    "R_UNK_CROSS_KIND_DUP",
                    "HIGH",
                    f"동일 토큰 '{tok}'이 {seen_across_kinds[tok]}와 {kind}에 중복 배정",
                )
            seen_across_kinds[tok] = kind

    return flags


def run_cross_view_knn(
    tags_map: dict[str, dict],
    blocks_map: dict[str, tuple[list[float], list[float], list[float]]],
    k: int = 5,
    min_ab_cos: float = 0.75,
) -> tuple[dict[str, list[dict]], dict]:
    ids = sorted(tags_map.keys())
    ab_vecs = {
        qid: combine_blocks(blocks_map[qid][0], blocks_map[qid][1], [], (0.5, 0.5, 0.0))
        for qid in ids
    }
    c_vecs = {qid: blocks_map[qid][2] for qid in ids}

    flags_by_id: dict[str, list[dict]] = defaultdict(list)
    stats = {
        "n_items": len(ids),
        "k": k,
        "min_ab_cos": min_ab_cos,
        "eligible_items": 0,
        "pat_disagree_cnt": 0,
        "hops_outlier_cnt": 0,
        "blockc_drop_cnt": 0,
        "blockc_isolated_cnt": 0,
    }

    if len(ids) <= k:
        return flags_by_id, stats

    for qid in ids:
        # 1) Top-k neighbors in A+B (content+format) space
        ab_sims: list[tuple[float, str]] = []
        for oid in ids:
            if oid == qid:
                continue
            ab_sims.append((cosine(ab_vecs[qid], ab_vecs[oid]), oid))
        ab_sims.sort(key=lambda x: x[0], reverse=True)
        nbrs = ab_sims[:k]
        mean_ab = sum(s for s, _ in nbrs) / k

        if mean_ab >= min_ab_cos:
            stats["eligible_items"] += 1
            nbr_ids = [oid for _, oid in nbrs]
            nbr_pats = Counter(tags_map[oid]["primary_pattern_4way"] for oid in nbr_ids)
            top_pat, top_cnt = nbr_pats.most_common(1)[0]
            my_pat = tags_map[qid]["primary_pattern_4way"]
            if top_pat != my_pat and top_cnt >= math.ceil(k * 0.8):
                stats["pat_disagree_cnt"] += 1
                flags_by_id[qid].append(
                    {
                        "code": "KNN_PAT_DISAGREE",
                        "severity": "MED",
                        "weight": SEVERITY_WEIGHT["MED"],
                        "msg": (
                            f"A+B 이웃 Top-{k}(cos={mean_ab:.2f}) 중 {top_cnt}/{k}개가 "
                            f"{top_pat}인데 본 문항은 {my_pat} (이웃={nbr_ids[:3]})"
                        ),
                    }
                )

            nbr_hops = [int(tags_map[oid]["reasoning_hops"]) for oid in nbr_ids]
            mean_hops = sum(nbr_hops) / k
            my_hops = int(tags_map[qid]["reasoning_hops"])
            if abs(my_hops - mean_hops) >= 1.2:
                stats["hops_outlier_cnt"] += 1
                flags_by_id[qid].append(
                    {
                        "code": "KNN_HOPS_OUTLIER",
                        "severity": "MED",
                        "weight": SEVERITY_WEIGHT["MED"],
                        "msg": (
                            f"A+B 이웃 Top-{k}(cos={mean_ab:.2f}) 평균 hops={mean_hops:.2f} "
                            f"vs 본 문항 hops={my_hops} (이웃={nbr_ids[:3]})"
                        ),
                    }
                )

            mean_c_nbr = sum(cosine(c_vecs[qid], c_vecs[oid]) for oid in nbr_ids) / k
            if mean_c_nbr < 0.35:
                stats["blockc_drop_cnt"] += 1
                flags_by_id[qid].append(
                    {
                        "code": "KNN_BLOCKC_COS_DROP",
                        "severity": "MED",
                        "weight": SEVERITY_WEIGHT["MED"],
                        "msg": (
                            f"A+B 이웃(cos={mean_ab:.2f}) 대비 Block C 평균 유사도 급락({mean_c_nbr:.2f})"
                        ),
                    }
                )

        # 2) Block C 1-NN isolation (meaningful when corpus >= 60)
        if len(ids) >= 60:
            best_c = max(cosine(c_vecs[qid], c_vecs[oid]) for oid in ids if oid != qid)
            if best_c < 0.72:
                stats["blockc_isolated_cnt"] += 1
                flags_by_id[qid].append(
                    {
                        "code": "KNN_BLOCKC_ISOLATED",
                        "severity": "LOW",
                        "weight": SEVERITY_WEIGHT["LOW"],
                        "msg": f"전체 Block C 공간 1-NN 유사도가 매우 낮음({best_c:.2f})",
                    }
                )

    return flags_by_id, stats


def run_pass2_diff(
    tags_p1: dict[str, dict], tags_p2: dict[str, dict]
) -> tuple[dict[str, list[dict]], dict]:
    shared = sorted(set(tags_p1.keys()) & set(tags_p2.keys()))
    flags_by_id: dict[str, list[dict]] = defaultdict(list)
    agree = Counter()

    for qid in shared:
        a, b = tags_p1[qid], tags_p2[qid]
        if a["primary_pattern_4way"] == b["primary_pattern_4way"]:
            agree["pattern"] += 1
        else:
            flags_by_id[qid].append(
                {
                    "code": "P2_PAT_FLIP",
                    "severity": "HIGH",
                    "weight": 5,
                    "msg": f"2-pass pattern 불일치: p1={a['primary_pattern_4way']} vs p2={b['primary_pattern_4way']}",
                }
            )

        h_diff = abs(int(a["reasoning_hops"]) - int(b["reasoning_hops"]))
        if h_diff == 0:
            agree["hops"] += 1
        else:
            sev = "HIGH" if h_diff >= 2 else "MED"
            flags_by_id[qid].append(
                {
                    "code": "P2_HOPS_FLIP",
                    "severity": sev,
                    "weight": SEVERITY_WEIGHT[sev],
                    "msg": f"2-pass hops 불일치: p1={a['reasoning_hops']} vs p2={b['reasoning_hops']}",
                }
            )

        for field, code in [
            ("solve_multi_synthesis", "P2_SYN_FLIP"),
            ("demand_quant_compare", "P2_CMP_FLIP"),
            ("demand_causal_predict", "P2_CAU_FLIP"),
            ("puzzle_tier", "P2_TIER_FLIP"),
            ("masking_mode", "P2_MODE_FLIP"),
        ]:
            if a[field] == b[field]:
                agree[field] += 1
            else:
                flags_by_id[qid].append(
                    {
                        "code": code,
                        "severity": "MED",
                        "weight": SEVERITY_WEIGHT["MED"],
                        "msg": f"2-pass {field} 불일치: p1={a[field]} vs p2={b[field]}",
                    }
                )

    n = len(shared) or 1
    summary = {
        "shared_n": len(shared),
        "exact_match_all_core": sum(1 for qid in shared if qid not in flags_by_id),
        "agreement_rates": {k: round(agree[k] / n, 4) for k in (
            "pattern",
            "hops",
            "solve_multi_synthesis",
            "demand_quant_compare",
            "demand_causal_predict",
            "puzzle_tier",
            "masking_mode",
        )},
        "unstable_ids": sorted(flags_by_id.keys()),
    }
    return flags_by_id, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit v2 Block C tags (Sanity Rules + Cross-View k-NN + optional Pass2 diff)")
    parser.add_argument("--tags", required=True, help="Primary tagged JSONL path")
    parser.add_argument("--pass2", default="", help="Optional pass-2 JSONL path (e.g. kice2028_37_pass2.jsonl)")
    parser.add_argument("--knn-k", type=int, default=5)
    parser.add_argument("--min-ab-cos", type=float, default=0.75)
    parser.add_argument("--top-n", type=int, default=20, help="Number of top suspect items to print")
    parser.add_argument("--out-json", default="", help="Optional output path for full JSON audit report")
    args = parser.parse_args()

    tags_path = Path(args.tags)
    if not tags_path.is_absolute():
        tags_path = V2_DIR / tags_path

    tags_map = load_jsonl(tags_path)
    raw_map, q_map = load_v1_context()

    blocks_map = {
        qid: build_blocks_for_item(raw_map[qid], tg)
        for qid, tg in tags_map.items()
        if qid in raw_map
    }

    # 1. Mainstream: Deterministic Cross-Field Sanity Rules
    all_flags: dict[str, list[dict]] = defaultdict(list)
    for qid, tg in tags_map.items():
        if qid in raw_map and qid in q_map:
            all_flags[qid].extend(run_sanity_rules(qid, tg, raw_map[qid], q_map[qid]))

    # 2. Contrarian 1: Cross-View k-NN Disagreement
    knn_flags, knn_stats = run_cross_view_knn(
        tags_map, blocks_map, k=args.knn_k, min_ab_cos=args.min_ab_cos
    )
    for qid, flist in knn_flags.items():
        all_flags[qid].extend(flist)

    # 3. Optional Pass-2 Diff
    p2_summary = None
    if args.pass2:
        p2_path = Path(args.pass2)
        if not p2_path.is_absolute():
            p2_path = V2_DIR / p2_path
        tags_p2 = load_jsonl(p2_path)
        p2_flags, p2_summary = run_pass2_diff(tags_map, tags_p2)
        for qid, flist in p2_flags.items():
            all_flags[qid].extend(flist)

    # Aggregate rankings
    rule_counts = Counter()
    ranked: list[dict] = []
    for qid, flist in all_flags.items():
        if not flist:
            continue
        score = sum(f["weight"] for f in flist)
        for f in flist:
            rule_counts[f["code"]] += 1
        tg = tags_map[qid]
        q_row = q_map[qid]
        q_obj = json.loads(q_row["question_json"]) if q_row.get("question_json") else {}
        ranked.append(
            {
                "id": qid,
                "dataset": tg["dataset"],
                "primary_standard": q_row["primary_standard"],
                "score": score,
                "high_cnt": sum(1 for f in flist if f["severity"] == "HIGH"),
                "tags": {
                    "pat": tg["primary_pattern_4way"],
                    "syn": tg["solve_multi_synthesis"],
                    "hops": tg["reasoning_hops"],
                    "cmp": tg["demand_quant_compare"],
                    "cau": tg["demand_causal_predict"],
                    "tier": tg["puzzle_tier"],
                    "mode": tg["masking_mode"],
                    "unk_details": tg["unk_details"],
                },
                "reason": tg.get("reason", ""),
                "stem_snippet": str(q_obj.get("stem") or "")[:120],
                "flags": flist,
            }
        )

    ranked.sort(key=lambda x: (x["score"], x["high_cnt"], x["dataset"].startswith("kice")), reverse=True)

    # Console report
    print(f"=== v2 Tag Audit Report ({tags_path.name}, N={len(tags_map)}) ===")
    print(f"Flagged items: {len(ranked)}/{len(tags_map)} ({len(ranked)/max(len(tags_map),1)*100:.1f}%)")
    print("Rule hit counts:")
    for code, cnt in rule_counts.most_common():
        print(f"  - {code}: {cnt}")
    print(
        f"Cross-View k-NN (k={knn_stats['k']}, min_ab_cos={knn_stats['min_ab_cos']}): "
        f"eligible={knn_stats['eligible_items']}/{knn_stats['n_items']}, "
        f"pat_disagree={knn_stats['pat_disagree_cnt']}, "
        f"hops_outlier={knn_stats['hops_outlier_cnt']}, "
        f"blockc_drop={knn_stats['blockc_drop_cnt']}, "
        f"blockc_isolated={knn_stats['blockc_isolated_cnt']}"
    )
    if p2_summary:
        print(
            f"Pass-2 Consistency (shared={p2_summary['shared_n']}): "
            f"exact_all={p2_summary['exact_match_all_core']}/{p2_summary['shared_n']}, "
            f"rates={p2_summary['agreement_rates']}"
        )

    print(f"\n--- Top {min(args.top_n, len(ranked))} Suspect Items ---")
    for idx, item in enumerate(ranked[: args.top_n], 1):
        t = item["tags"]
        print(
            f"[{idx:02d}] {item['id']} ({item['dataset']}, {item['primary_standard']}) "
            f"score={item['score']} | {t['pat']} syn={t['syn']} h={t['hops']} "
            f"cmp={t['cmp']} cau={t['cau']} {t['tier']}/{t['mode']}"
        )
        print(f"     reason: {item['reason']}")
        print(f"     stem  : {item['stem_snippet']}")
        for f in item["flags"]:
            print(f"     * [{f['severity']}] {f['code']}: {f['msg']}")

    if args.out_json:
        out_p = Path(args.out_json)
        if not out_p.is_absolute():
            out_p = V2_DIR / out_p
        report = {
            "tags_file": str(tags_path),
            "total_items": len(tags_map),
            "flagged_items": len(ranked),
            "rule_counts": dict(rule_counts),
            "knn_stats": knn_stats,
            "pass2_summary": p2_summary,
            "suspects": ranked,
        }
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSaved full JSON report -> {out_p}")


if __name__ == "__main__":
    main()
