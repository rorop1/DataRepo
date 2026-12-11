import json
import os
import sys
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Data\block_a_prime_eval")
import run_multiconnect_moo_evo as rme

OUT_DIR = r"C:\Data\block_a_prime_eval"
rep = json.load(open(os.path.join(OUT_DIR, "multiconnect_moo_evo_report.json"), encoding="utf-8"))

data = rme.load_data()
scores = rme.build_score_matrices(data)
ens_keys = rep["ensemble_keys"]
base_mats = [scores[k] / (scores[k].max(axis=1, keepdims=True) + 1e-9) for k in ens_keys]

targets = {
    "Evo_Gen2_g09_a0.51_r0.51_k2_h0": "block_a_multiconnect_evo_gen2_g09.json",
    "Evo_Gen2_g14_a0.56_r0.48_k2_h0": "block_a_multiconnect_evo_gen2_g14.json",
}

by_name = {c["name"]: c for c in rep["top10_topsis"]}
for cname, fname in targets.items():
    meta = by_name[cname]
    g = meta["genome"]
    genome = (
        np.array(g["weights"], dtype=np.float64),
        float(g["abs_th"]),
        float(g["ratio_th"]),
        int(g["max_k"]),
        bool(g["use_1hop_gate"]),
    )
    res = rme.eval_genome(genome, base_mats, data, "Export", 0)
    assert res["multi_items"] == meta["multi_items"], f"Mismatch {cname}: {res['multi_items']} vs {meta['multi_items']}"
    assert abs(res["f1_bridge"] - meta["f1_bridge"]) < 1e-4

    items_map = {}
    for i, iid in enumerate(data["ids"]):
        md = res["memberships"][i]
        tot = sum(md.values()) or 1.0
        c1 = int(data["primary"][i])
        secs = [
            {"cluster": f"C{c:02d}", "weight": round(w / tot, 4)}
            for c, w in sorted(md.items(), key=lambda x: -x[1])
            if c != c1
        ]
        items_map[iid] = {
            "primary": f"C{c1:02d}",
            "primary_weight": round(md[c1] / tot, 4),
            "secondary": secs,
        }

    out_path = os.path.join(OUT_DIR, fname)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "model_name": cname,
                "base_clusters": "E06_Spec_nn15_k22 + H3_HITL_4",
                "ensemble_keys": ens_keys,
                "metrics": {k: meta[k] for k in ["m1_bridge_recall", "m2_multi_prec", "f1_bridge", "m3_eff_cov", "m4_w_purity", "m5_parsimony", "m6_size_fair", "multi_items", "extra_links", "topsis", "cheb"]},
                "genome": g,
                "items": items_map,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"[SAVED] {out_path} | multi={meta['multi_items']} | rec={meta['m1_bridge_recall']} | prc={meta['m2_multi_prec']} | F1={meta['f1_bridge']}")
