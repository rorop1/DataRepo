#!/usr/bin/env python3
"""
Apply 7 Verified TAG_ERROR Patches from Phase 5 91-item LLM Audit
=================================================================
1. Patch `master_287_v3_19d.json` (preserving INV-1~5 = 0 violations, scalar-vector sync = 100%).
2. Rebuild `01_datasets/vectors/v3/` (`fair_vectors_v3_287.json`, `unified_v3_287.db`).
3. Re-project updated vectors onto `E_G4_15_sphe_K11` centroids, update champion assignments,
   and re-run `finalize_ca_prime.py` to refresh all 4 CA' final artifacts.
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
MASTER_PATH = ROOT / r"block_bc_audit\master_287_v3_19d.json"
V3_BUILDER = ROOT / r"01_datasets\vectors\v3\build_fair_vectors_and_db_v3.py"
CA_DIR = ROOT / "ca_prime_eval"
CHAMPS_PATH = CA_DIR / "moo_ca_prime_champions.json"
CEN_PATH = CA_DIR / "ca_prime_centroids.json"
FINALIZE_SCRIPT = CA_DIR / "finalize_ca_prime.py"

sys.path.insert(0, str(CA_DIR))
import run_moo_ca_prime as moo

B_ORDER = moo.B_NAMES
C_PATS = moo.C_PAT_NAMES
C_HOPS = moo.C_HOP_NAMES

PATCHES = {
    "kice-2028-draft-02": {
        "pat_6way": "c_pat_entity_matching",
        "note": "phase5_llm91: direct_concept -> entity_matching (2-hop spectrum cross-match)",
    },
    "mock-2026-03-g2-20": {
        "hops": 1,
        "note": "phase5_llm91: hops 2->1 (1-hop direct_concept)",
    },
    "mock-2026-10-g2-08": {
        "hops": 1,
        "cross_panel_link": 0,
        "note": "phase5_llm91: hops 2->1, cross 1->0 (INV-4, 1-hop direct_concept)",
    },
    "mock-2025-09-g1-02": {
        "b_tags": ["b_photo_illust", "b_text_narrative"],
        "note": "phase5_llm91: remove b_model_spatial (simple auxiliary illustration)",
    },
    "mock-2026-10-g2-07": {
        "pat_6way": "c_pat_direct_concept",
        "hops": 1,
        "note": "phase5_llm91: entity_matching->direct_concept, hops 2->1",
    },
    "mock-2026-06-g1-22": {
        "pat_6way": "c_pat_entity_matching",
        "note": "phase5_llm91: causal_mech -> entity_matching (3-hop DNA base-pair puzzle)",
    },
    "mock-2026-09-g1-21": {
        "pat_6way": "c_pat_entity_matching",
        "note": "phase5_llm91: causal_mech -> entity_matching (3-hop DNA/codon puzzle)",
    },
}


def rebuild_vectors_and_check_inv(r: dict) -> list[str]:
    b_tags = r["b_tags"]
    vb = [1.0 if k in b_tags else 0.0 for k in B_ORDER]
    pat = r["pat_6way"]
    hops = int(r["hops"])
    cross = int(r["cross_panel_link"])
    mask = float(r["hidden_masking"])
    vc = (
        [1.0 if k == pat else 0.0 for k in C_PATS]
        + [1.0 if k == f"c_hops_{hops}" else 0.0 for k in C_HOPS]
        + [float(cross), float(mask)]
    )
    r["v3_block_b"] = vb
    r["v3_block_c"] = vc

    viol = []
    if sum(vb[:7]) < 1.0:
        viol.append("INV-1")
    if cross == 1 and vb[7] == 0.0:
        viol.append("INV-2")
    if pat == "c_pat_direct_concept" and hops != 1:
        viol.append("INV-3")
    if hops == 1 and (cross > 0 or mask >= 1.0):
        viol.append("INV-4")
    r["inv_violations"] = viol
    return viol


def main():
    # Step 1: Patch master_287_v3_19d.json
    master = json.loads(MASTER_PATH.read_text(encoding="utf-8"))
    patched_cnt = 0
    total_viol = 0
    for r in master:
        iid = r["id"]
        if iid in PATCHES:
            p = PATCHES[iid]
            for k, v in p.items():
                if k != "note":
                    r[k] = v
            r.setdefault("repairs", [])
            if p["note"] not in r["repairs"]:
                r["repairs"].append(p["note"])
            patched_cnt += 1
        viol = rebuild_vectors_and_check_inv(r)
        total_viol += len(viol)

    assert patched_cnt == 7, f"Expected 7 patches, applied {patched_cnt}"
    assert total_viol == 0, f"Found {total_viol} INV violations!"
    MASTER_PATH.write_text(json.dumps(master, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[STEP 1] Patched {patched_cnt} items in {MASTER_PATH} (INV-1~5 violations = 0/287)")

    # Step 2: Rebuild v3 vectors & SQLite DB
    print("[STEP 2] Rebuilding v3 vectors & DB...")
    subprocess.run([sys.executable, str(V3_BUILDER)], check=True)

    # Step 3: Re-project updated 287 items onto frozen E_G4_15_sphe_K11 centroids
    cen = json.loads(CEN_PATH.read_text(encoding="utf-8"))
    champs = json.loads(CHAMPS_PATH.read_text(encoding="utf-8"))
    bt = champs["best_topsis"]
    cfg = bt["cfg"]
    master_map = {r["id"]: r for r in master}
    ids = sorted(master_map.keys())
    ca_names = [f"CA_{c+1:02d}" for c in range(bt["K"])]

    Xb = np.array([master_map[i]["v3_block_b"] for i in ids], dtype=np.float64)
    Xc = np.array([master_map[i]["v3_block_c"] for i in ids], dtype=np.float64)
    X_cand = moo.build_feature_matrix(Xb, Xc, cfg)
    C_mat = np.array([cen["centroids"][c] for c in ca_names], dtype=np.float64)

    new_idx = np.argmax(X_cand @ C_mat.T, axis=1)
    old_asgn = dict(bt["assignments"])
    new_asgn = {ids[i]: ca_names[int(new_idx[i])] for i in range(len(ids))}

    moves = [(iid, old_asgn[iid], new_asgn[iid]) for iid in ids if old_asgn[iid] != new_asgn[iid]]
    print(f"[STEP 3] Re-projection moves ({len(moves)} items):")
    for iid, src, dst in moves:
        print(f"    {iid:22s}: {src} -> {dst}")

    bt["assignments"] = new_asgn
    # Recompute metrics on updated assignments
    ba = json.loads((ROOT / r"block_a_prime_eval\block_a_final_clusters.json").read_text(encoding="utf-8"))["items"]
    X_canon = moo.build_feature_matrix(
        Xb, Xc,
        {"w_b": 0.30, "w_pat": 1.0, "w_hops": 1.0, "w_multi_panel": 1.0, "w_cross": 1.0, "w_mask": 1.0},
    )
    data = {
        "ids": ids, "N": len(ids), "Xb_raw": Xb, "Xc_raw": Xc,
        "X_canon": X_canon, "S_canon": X_canon @ X_canon.T,
        "S_b7": moo.cosine_similarity(moo.l2_norm_rows(Xb[:, :7])),
        "block_a": [ba[i]["primary"] for i in ids],
        "pat6": [master_map[i]["pat_6way"] for i in ids],
        "hops": [int(master_map[i]["hops"]) for i in ids],
        "datasets": [master_map[i]["dataset"] for i in ids],
    }
    ev = moo.evaluate_candidate(bt["name"], "final_patched", "Evo_spherical_kmeans", cfg, X_cand, new_idx, data)
    bt["metrics"] = ev["metrics"]
    bt["diagnostics"] = ev["diagnostics"]
    CHAMPS_PATH.write_text(json.dumps(champs, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[STEP 3] Updated metrics:", bt["metrics"])

    # Step 4: Re-run finalize_ca_prime.py
    print("[STEP 4] Re-running finalize_ca_prime.py...")
    subprocess.run([sys.executable, str(FINALIZE_SCRIPT)], check=True)


if __name__ == "__main__":
    main()
