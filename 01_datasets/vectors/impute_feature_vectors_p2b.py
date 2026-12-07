"""Phase 2-B: Impute draft_12 scores (with user overrides) and G1 150 full-range item numbers.

Preserves `score_observed == 0` and `item_num_fullrange_observed == 0` flags
so observed-only vs imputed analyses can be toggled cleanly.
"""

import json
from collections import Counter
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

JSON_PATH = r"c:\Data\01_datasets\vectors\feature_vectors_287.json"

# Confirmed draft_12 scores (Tuple A prediction + user overrides: draft-02=1.5, draft-08=2.0)
DRAFT_12_SCORES = {
    "kice-2028-draft-01": 1.5,
    "kice-2028-draft-02": 1.5,
    "kice-2028-draft-03": 2.0,
    "kice-2028-draft-04": 2.5,
    "kice-2028-draft-05": 2.0,
    "kice-2028-draft-06": 2.0,
    "kice-2028-draft-07": 2.5,
    "kice-2028-draft-08": 2.0,
    "kice-2028-draft-09": 2.0,
    "kice-2028-draft-10": 2.5,
    "kice-2028-draft-11": 2.0,
    "kice-2028-draft-12": 2.0,
}

# Difficulty/structure features for predicting item_num_fullrange (CV R2=0.3475, MAE=4.810 on n=125)
ITEM_NUM_FEATS = [
    "score",
    "fmt_그래프",
    "is_multi_axis_graph",
    "text_char_len",
    "mat_num_table",
    "domain_oh_1",
]


def set_feat(item: dict, name_to_idx: dict, key: str, value) -> None:
    item["features"][key] = value
    item["vector"][name_to_idx[key]] = value


def main() -> None:
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    names = [s["name"] for s in data["vector_schema"]]
    name_to_idx = {n: i for i, n in enumerate(names)}
    items = data["items"]

    # 1. Apply draft_12 scores (keeping score_observed = 0)
    draft_updated = 0
    for it in items:
        if it["id"] in DRAFT_12_SCORES:
            sc = DRAFT_12_SCORES[it["id"]]
            set_feat(it, name_to_idx, "score", sc)
            # Keep score_observed = 0
            set_feat(it, name_to_idx, "score_observed", 0)
            it.setdefault("raw", {})["score_imputed_method"] = (
                "tuple_a_logreg_plus_user_override_02_08"
            )
            draft_updated += 1

    # 2. Train Ridge on 125 observed full-range items (exam_25 + g2_100)
    train_items = [
        it for it in items if it["features"]["item_num_fullrange_observed"] == 1
    ]
    X_tr = np.array(
        [[it["features"][k] for k in ITEM_NUM_FEATS] for it in train_items],
        dtype=float,
    )
    y_tr = np.array(
        [it["features"]["item_num_fullrange"] for it in train_items],
        dtype=float,
    )

    model = make_pipeline(StandardScaler(), Ridge(alpha=5.0))
    model.fit(X_tr, y_tr)

    # 3. Predict item_num_fullrange for all unobserved items (G1 150 + draft_12, keeping item_num_fullrange_observed = 0)
    unobs_items = [it for it in items if it["features"]["item_num_fullrange_observed"] == 0]
    X_unobs = np.array(
        [[it["features"][k] for k in ITEM_NUM_FEATS] for it in unobs_items],
        dtype=float,
    )
    preds_cont = model.predict(X_unobs)

    g1_preds = []
    draft_preds = []
    for it, raw_pred in zip(unobs_items, preds_cont):
        num_int = int(np.clip(round(float(raw_pred)), 1, 25))
        set_feat(it, name_to_idx, "item_num_fullrange", num_int)
        set_feat(it, name_to_idx, "item_num_fullrange_observed", 0)
        it.setdefault("raw", {})["item_num_fullrange_imputed_cont"] = round(
            float(raw_pred), 3
        )
        it["raw"]["item_num_fullrange_imputed_method"] = (
            "ridge_alpha5_difficulty_5d_from_125"
        )
        if it["features"]["exam_oh_g1"] == 1:
            g1_preds.append((it, float(raw_pred), num_int))
        else:
            draft_preds.append((it, float(raw_pred), num_int))

    data["phase"] = "phase_2b_imputed"
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Updated {JSON_PATH} (phase={data['phase']})")
    print(f"draft_12 score updated: {draft_updated}/12 (score_observed=0 preserved)")
    print(
        "draft_12 score counts:",
        dict(sorted(Counter(DRAFT_12_SCORES.values()).items())),
    )

    ints = [p[2] for p in g1_preds]
    print(
        f"G1 item_num_fullrange imputed: {len(g1_preds)}/150 "
        f"(min={min(ints)}, max={max(ints)}, mean={np.mean(ints):.2f}, std={np.std(ints):.2f})"
    )
    for sc in [1.5, 2.0, 2.5]:
        sub = [p[2] for p in g1_preds if p[0]["features"]["score"] == sc]
        print(
            f"  G1 score={sc}: n={len(sub)}, mean_fullrange={np.mean(sub):.2f}, "
            f"range=[{min(sub)}, {max(sub)}]"
        )

    none_score = sum(1 for it in items if it["features"]["score"] is None)
    none_full = sum(
        1 for it in items if it["features"]["item_num_fullrange"] is None
    )
    print(f"draft_12 item_num_fullrange imputed: {len(draft_preds)}/12")
    print(
        f"Remaining None -> score: {none_score}/287, item_num_fullrange: {none_full}/287"
    )


if __name__ == "__main__":
    main()
