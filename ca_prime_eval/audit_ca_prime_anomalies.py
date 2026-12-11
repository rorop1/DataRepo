#!/usr/bin/env python3
"""
Phase 5 Anomaly Audit: Tier 1 / Tier 2 / Tier 3 Outlier Classification for Finalized CA' (E_G4_15_sphe_K11)
===========================================================================================================
Mutually exclusive 3-tier classification across all 287 items:
  - Tier 1 (Critical):
      * T1_NEG_SIL_CAND: sil_cand < 0.0 (geometrically closer to neighbor CA')
      * T1_DC_HOPS2: direct_concept with hops != 1 (structural hops mismatch in CA_05)
      * T1_CATCHALL_MISMATCH: sil_cand < 0.10 AND b7_sim < 0.30 (residual catch-all absorption)
  - Tier 2 (Boundary & Canonical Conflict, excl. Tier 1):
      * T2_NEG_SIL_CANON: sil_canon < 0.0 in canonical unweighted v3_19d space
      * T2_TIGHT_MARGIN: Top1-Top2 centroid similarity margin < 0.03
      * T2_WEAK_SIL_CAND: 0.0 <= sil_cand < 0.25
  - Tier 3 (Mild / Minority Profile, excl. Tier 1 & 2):
      * T3_RARE_FORMAT: b7_sim < 0.35 (correct reasoning column, rare stimulus format)
      * T3_MINORITY_HOPS3: hops == 3 inside a 2-hop-dominant column (CA_01/07/08/10)
      * T3_MOD_MARGIN: 0.03 <= margin < 0.05
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import silhouette_samples

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
OUT_DIR = ROOT / "ca_prime_eval"
sys.path.insert(0, str(OUT_DIR))
import run_moo_ca_prime as moo

FC_PATH = OUT_DIR / "ca_prime_final_clusters.json"
MASTER_PATH = ROOT / r"block_bc_audit\master_287_v3_19d.json"


def main():
    fc = json.load(open(FC_PATH, encoding="utf-8"))
    master = {r["id"]: r for r in json.load(open(MASTER_PATH, encoding="utf-8"))}
    items_fc = fc["items"]
    cm = fc["cluster_meta"]

    ids = sorted(master.keys())
    N = len(ids)
    K = fc["K"]

    Xb = np.array([master[i]["v3_block_b"] for i in ids], dtype=np.float64)
    Xc = np.array([master[i]["v3_block_c"] for i in ids], dtype=np.float64)
    X_cand = moo.build_feature_matrix(Xb, Xc, fc["projection_spec"]["sub_weights"])
    X_canon = moo.build_feature_matrix(
        Xb, Xc,
        {"w_b": 0.30, "w_pat": 1.0, "w_hops": 1.0, "w_multi_panel": 1.0, "w_cross": 1.0, "w_mask": 1.0},
    )

    lbl = np.array([int(items_fc[i]["primary"].split("_")[1]) - 1 for i in ids], dtype=int)
    s_cand = silhouette_samples(X_cand, lbl, metric="cosine")
    s_canon = silhouette_samples(X_canon, lbl, metric="cosine")

    # Core Block B' (7D) similarity to cluster's own Block B' 7D centroid
    Xb7 = moo.l2_norm_rows(Xb[:, :7])
    Cb7 = np.zeros((K, 7), dtype=np.float64)
    for c in range(K):
        v = Xb7[lbl == c].mean(axis=0)
        Cb7[c] = v / (np.linalg.norm(v) or 1.0)
    b7_sim = np.array([float(Xb7[i] @ Cb7[lbl[i]]) for i in range(N)], dtype=np.float64)

    tiers = {"Tier1": [], "Tier2": [], "Tier3": [], "Clean": []}
    reason_cnt = Counter()
    ca_tier_cnt = defaultdict(Counter)

    for i, iid in enumerate(ids):
        r = master[iid]
        it = items_fc[iid]
        ca = it["primary"]
        sec_ca = it["secondary_hint"]["ca"]
        margin = float(it["secondary_hint"]["margin"])
        sc = float(s_cand[i])
        sn = float(s_canon[i])
        b7 = float(b7_sim[i])
        pat = r["pat_6way"]
        hops = int(r["hops"])

        t1_reasons = []
        if sc < 0.0:
            t1_reasons.append("T1_NEG_SIL_CAND")
        if pat == "c_pat_direct_concept" and hops != 1:
            t1_reasons.append("T1_DC_HOPS2")
        if sc < 0.10 and b7 < 0.30:
            t1_reasons.append("T1_CATCHALL_MISMATCH")

        t2_reasons = []
        if sn < 0.0:
            t2_reasons.append("T2_NEG_SIL_CANON")
        if margin < 0.03:
            t2_reasons.append("T2_TIGHT_MARGIN")
        if 0.0 <= sc < 0.25:
            t2_reasons.append("T2_WEAK_SIL_CAND")

        t3_reasons = []
        if b7 < 0.35:
            t3_reasons.append("T3_RARE_FORMAT")
        if hops == 3 and ca in ("CA_01", "CA_07", "CA_08", "CA_10"):
            t3_reasons.append("T3_MINORITY_HOPS3")
        if 0.03 <= margin < 0.05:
            t3_reasons.append("T3_MOD_MARGIN")

        if t1_reasons:
            tier = "Tier1"
            reasons = t1_reasons + t2_reasons
        elif t2_reasons:
            tier = "Tier2"
            reasons = t2_reasons + t3_reasons
        elif t3_reasons:
            tier = "Tier3"
            reasons = t3_reasons
        else:
            tier = "Clean"
            reasons = []

        for rc in reasons:
            reason_cnt[rc] += 1
        ca_tier_cnt[ca][tier] += 1

        rec = {
            "id": iid,
            "dataset": r["dataset"],
            "block_a": it["block_a_primary"],
            "ca_primary": ca,
            "ca_nearest": sec_ca,
            "tier": tier,
            "reasons": reasons,
            "sil_cand": round(sc, 4),
            "sil_canon": round(sn, 4),
            "margin": round(margin, 4),
            "b7_sim": round(b7, 4),
            "pat_6way": pat.replace("c_pat_", ""),
            "hops": hops,
            "b_tags": r["b_tags"],
        }
        tiers[tier].append(rec)

    # Sort each tier by severity (sil_cand ascending, then b7_sim ascending)
    for t in ("Tier1", "Tier2", "Tier3"):
        tiers[t].sort(key=lambda x: (x["sil_cand"], x["b7_sim"], x["margin"]))

    summary = {
        "N": N,
        "model": fc["source_model"],
        "counts": {k: len(v) for k, v in tiers.items()},
        "reason_counts": dict(reason_cnt.most_common()),
        "by_cluster": {f"CA_{c+1:02d}": dict(ca_tier_cnt[f"CA_{c+1:02d}"]) for c in range(K)},
    }

    out_json = {"summary": summary, "tiers": {k: tiers[k] for k in ("Tier1", "Tier2", "Tier3")}}
    p_json = OUT_DIR / "ca_prime_tiered_anomalies.json"
    with open(p_json, "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)

    # Write Markdown report
    lines = [
        "# CA' (`E_G4_15_sphe_K11`) 이상치 Tier 1 / 2 / 3 분류 리포트",
        "",
        f"- **대상**: 287문항 전체 (`CA_01~CA_11`)",
        f"- **분포**: **Tier 1 (Critical) {len(tiers['Tier1'])}건** · **Tier 2 (Boundary/Conflict) {len(tiers['Tier2'])}건** · **Tier 3 (Mild/Minority) {len(tiers['Tier3'])}건** · **Clean {len(tiers['Clean'])}건 ({len(tiers['Clean'])/N*100:.1f}%)**",
        "",
        "## 1. 열(`CA'`)별 이상치 분포",
        "| 열 ID | 레이블 | 총 문항 | Tier 1 | Tier 2 | Tier 3 | Clean |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for c in range(K):
        cid = f"CA_{c+1:02d}"
        tc = ca_tier_cnt[cid]
        lines.append(
            f"| `{cid}` | {cm[cid]['label_ko']} | {cm[cid]['n']} | {tc['Tier1']} | {tc['Tier2']} | {tc['Tier3']} | {tc['Clean']} |"
        )

    for tkey, title in [
        ("Tier1", "2. Tier 1 — Critical (즉시 확인·주의 대상)"),
        ("Tier2", "3. Tier 2 — Boundary & Canonical Conflict (경계·표준공간 충돌군)"),
        ("Tier3", "4. Tier 3 — Mild / Minority Profile (군집 귀속 정상, 내부 소수 특성)"),
    ]:
        lines += [
            "",
            f"## {title} ({len(tiers[tkey])}건)",
            "| 문항 ID | 행×열 (인접열) | sil(후보/고정) | margin | b7_sim | 원형/홉 | 표상 (`b_tags`) | 사유 |",
            "|---|---|---:|---:|---:|---|---|---|",
        ]
        for x in tiers[tkey]:
            bt = ", ".join(b.replace("b_", "") for b in x["b_tags"])
            rs = ", ".join(x["reasons"])
            lines.append(
                f"| `{x['id']}` | `{x['block_a']}`×`{x['ca_primary']}` (`→{x['ca_nearest']}`) | "
                f"{x['sil_cand']:+.3f} / {x['sil_canon']:+.3f} | {x['margin']:.3f} | {x['b7_sim']:.2f} | "
                f"{x['pat_6way']} ({x['hops']}홉) | {bt} | `{rs}` |"
            )

    p_md = OUT_DIR / "ca_prime_tiered_anomalies.md"
    with open(p_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("=== CA' ANOMALY TIERING SUMMARY ===")
    print("Counts:", summary["counts"])
    print("Reasons:", summary["reason_counts"])
    print("\n--- TIER 1 ITEMS ---")
    for x in tiers["Tier1"]:
        print(f"  {x['id']:22s} | {x['ca_primary']}->{x['ca_nearest']} | sc={x['sil_cand']:+.3f} sn={x['sil_canon']:+.3f} b7={x['b7_sim']:.2f} m={x['margin']:.3f} | {x['pat_6way']} h={x['hops']} | {x['reasons']}")
    print("\n--- TIER 2 ITEMS (top 15) ---")
    for x in tiers["Tier2"][:15]:
        print(f"  {x['id']:22s} | {x['ca_primary']}->{x['ca_nearest']} | sc={x['sil_cand']:+.3f} sn={x['sil_canon']:+.3f} b7={x['b7_sim']:.2f} m={x['margin']:.3f} | {x['pat_6way']} h={x['hops']} | {x['reasons']}")
    print(f"  ... total Tier 2 = {len(tiers['Tier2'])}")
    print("\n--- TIER 3 ITEMS (top 10) ---")
    for x in tiers["Tier3"][:10]:
        print(f"  {x['id']:22s} | {x['ca_primary']}->{x['ca_nearest']} | sc={x['sil_cand']:+.3f} sn={x['sil_canon']:+.3f} b7={x['b7_sim']:.2f} m={x['margin']:.3f} | {x['pat_6way']} h={x['hops']} | {x['reasons']}")
    print(f"  ... total Tier 3 = {len(tiers['Tier3'])}")
    print(f"\n[SAVED] {p_json}")
    print(f"[SAVED] {p_md}")


if __name__ == "__main__":
    main()
