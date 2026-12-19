import json
import re
import sqlite3

db_path = r"C:\Workspace\vector_toolkit\data\unified_v4_287.db"
conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

rows = [dict(r) for r in cur.execute("SELECT * FROM questions").fetchall()]
conn.close()

print(f"=== unified_v4_287.db ({len(rows)} rows) ===")
print("Columns:", list(rows[0].keys()))

by_ds = {}
for r in rows:
    ds = r["dataset"]
    by_ds.setdefault(ds, []).append(r)

for ds, items in by_ds.items():
    lens_stem, lens_exp, lens_fig = [], [], []
    stim_kinds = {}
    q_keys_set = set()
    n_bogi_empty = 0
    n_stim_empty = 0
    n_fig_empty = 0
    n_choices_not_5 = 0
    n_ans_null = 0
    n_exp_null = 0
    n_score_nonnull = 0
    n_std_nonempty = 0
    n_intent_nonnull = 0
    n_img_nonnull = 0
    n_latex = 0
    n_sup_sub = 0
    n_bad_sym = 0
    suspicious_table = 0
    suspicious_fig = 0
    suspicious_bogi = 0
    sample_stim = None
    sample_fig = None
    sample_img = None
    sample_ans = set()

    for r in items:
        qj = json.loads(r["question_json"]) if r["question_json"] else {}
        q_keys_set.update(qj.keys())
        stem = str(qj.get("stem", "") or "")
        stims = qj.get("stimuli") or []
        bogi = qj.get("bogi") or []
        choices = qj.get("choices") or []
        fig = str(qj.get("figure_description", "") or "")
        exp = str(r.get("explanation") or "")

        lens_stem.append(len(stem))
        if exp:
            lens_exp.append(len(exp))
        if fig.strip():
            lens_fig.append(len(fig))
            if not sample_fig:
                sample_fig = fig[:180]
        else:
            n_fig_empty += 1

        if not bogi:
            n_bogi_empty += 1
        if not stims:
            n_stim_empty += 1
        for s in stims:
            k = s.get("kind", "NONE") if isinstance(s, dict) else type(s).__name__
            stim_kinds[k] = stim_kinds.get(k, 0) + 1
            if not sample_stim and isinstance(s, dict):
                sample_stim = str(s)[:200]

        if len(choices) != 5:
            n_choices_not_5 += 1
        if not r.get("answer_json"):
            n_ans_null += 1
        else:
            sample_ans.add(str(r["answer_json"])[:15])
        if not exp:
            n_exp_null += 1
        if r.get("score") is not None:
            n_score_nonnull += 1
        std = r.get("standard_ids_json")
        if std and std != "[]":
            n_std_nonempty += 1
        if r.get("intent"):
            n_intent_nonnull += 1
        if r.get("image_path"):
            n_img_nonnull += 1
            if not sample_img:
                sample_img = r["image_path"]

        full = stem + " " + fig + " " + exp + " " + str(r["question_json"])
        if "\ufffd" in full:
            n_bad_sym += 1
        if "$" in full or "\\" in full:
            n_latex += 1
        if re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻₀₁₂₃₄₅₆₇₈₉]", full):
            n_sup_sub += 1

        if re.search(r"표\s*는|표\s*와|표\s*에|다음\s*표", stem) and not any((isinstance(s, dict) and s.get("kind") == "table") for s in stims):
            suspicious_table += 1
        if re.search(r"그림\s*은|그림\s*과|그림\s*에|다음\s*그림|그래프", stem) and not fig.strip():
            suspicious_fig += 1
        if re.search(r"보기", stem) and not bogi:
            suspicious_bogi += 1

    print(f"\n--- dataset={ds} (n={len(items)}) ---")
    print(f"q_keys={sorted(q_keys_set)}")
    print(f"stem avg={sum(lens_stem)/len(items):.1f}, min={min(lens_stem)}, max={max(lens_stem)}")
    print(f"exp  non-null={len(items)-n_exp_null}, avg={sum(lens_exp)/max(1,len(lens_exp)):.1f}")
    print(f"fig  non-empty={len(items)-n_fig_empty}, avg={sum(lens_fig)/max(1,len(lens_fig)):.1f}")
    print(f"stim empty={n_stim_empty}, kinds={stim_kinds}")
    print(f"bogi empty={n_bogi_empty}")
    print(f"choices!=5: {n_choices_not_5}")
    print(f"score_nonnull={n_score_nonnull}, std_nonempty={n_std_nonempty}, intent_nonnull={n_intent_nonnull}, img_nonnull={n_img_nonnull}")
    print(f"bad_sym={n_bad_sym}, has_latex={n_latex}, has_sup_sub={n_sup_sub}")
    print(f"suspicious: table={suspicious_table}, fig={suspicious_fig}, bogi={suspicious_bogi}")
    print(f"sample_img={sample_img}")
    print(f"sample_ans={sorted(sample_ans)[:8]}")
    print(f"sample_stim={sample_stim}")
    print(f"sample_fig={sample_fig}")
