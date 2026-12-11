import json
import os

OUT_DIR = r"C:\Data\retag_pilot"

P50_PATCHES = {
    "mock-2025-06-g1-02": {
        "primary_ordered": ["10통과1-01-02"],
        "secondary": ["10통과1-01-01"],
        "discipline": ["물"],
    },
    "kice-2028-draft-02": {
        "discipline": ["지"],
    },
    "kice-2028-sample-13": {
        "discipline": ["지"],
    },
    "mock-2026-09-g1-05": {
        "discipline": ["지"],
    },
    "mock-2026-10-g1-06": {
        "discipline": ["지"],
    },
    "mock-2026-03-g2-02": {
        "discipline": ["지"],
    },
    "mock-2025-09-g1-07": {
        "secondary": [],
    },
    "mock-2026-09-g1-21": {
        "secondary": [],
    },
    "mock-2026-10-g2-02": {
        "primary_ordered": ["10통과1-03-02"],
        "secondary": ["10통과1-03-01"],
    },
    "kice-2028-sample-17": {
        "secondary": [],
    },
    "mock-2026-10-g2-14": {
        "primary_ordered": ["10통과2-01-03"],
        "secondary": ["10통과2-01-01"],
        "discipline": ["화", "지"],
    },
    "mock-2026-09-g2-16": {
        "secondary": [],
    },
    "kice-2028-sample-06": {
        "secondary": [],
    },
}

P35_PATCHES = {
    "mock-2025-06-g1-04": {
        "primary_ordered": ["10통과1-01-03"],
        "secondary": ["10통과1-01-01"],
    },
    "kice-2028-draft-12": {
        "primary_ordered": ["10통과1-01-04"],
        "secondary": ["10통과2-03-02"],
        "discipline": ["물", "2-03"],
    },
}


def apply_patches(filename, patches):
    path = os.path.join(OUT_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    changed = 0
    for item in data:
        iid = item["id"]
        if iid in patches:
            for k, v in patches[iid].items():
                item[k] = v
            changed += 1
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"{filename}: patched {changed} items (total {len(data)})")


def main():
    apply_patches("pilot50_step2_retagged.json", P50_PATCHES)
    apply_patches("pilot35_step2_retagged.json", P35_PATCHES)

    # Combine all 193 items (18 + 50 + 35 + 40 + 50) and run schema + borrowing audit
    with open(r"C:\Data\02_curriculum\standards\standards_enriched.json", "r", encoding="utf-8") as f:
        valid_stds = {s["id"] for s in json.load(f)}
    valid_discs = {"물", "화", "생", "지", "2-03"}

    all_items = []
    for fn in [
        "turn22_step2_retagged.json",
        "pilot50_step2_retagged.json",
        "pilot35_step2_retagged.json",
        "pilot40_step2_retagged.json",
        "batch1_50_step2_retagged.json",
    ]:
        with open(os.path.join(OUT_DIR, fn), "r", encoding="utf-8") as f:
            all_items.extend(json.load(f))

    ids = [x["id"] for x in all_items]
    assert len(ids) == len(set(ids)), "Duplicate IDs found!"

    schema_errors = []
    borrowing_flags = []
    for r in all_items:
        qid = r["id"]
        po = r.get("primary_ordered", [])
        sec = r.get("secondary", [])
        disc = r.get("discipline", [])
        if not po or not all(c in valid_stds for c in po):
            schema_errors.append((qid, "primary", po))
        if not all(c in valid_stds for c in sec):
            schema_errors.append((qid, "secondary", sec))
        if set(po) & set(sec):
            schema_errors.append((qid, "overlap", po, sec))
        if not disc or not all(d in valid_discs for d in disc):
            schema_errors.append((qid, "disc", disc))
        if len(disc) >= 2 and len(po) == 1 and not sec:
            if po[0] not in ("10통과1-02-05", "10통과2-02-04") and not po[0].startswith("10통과2-03-"):
                borrowing_flags.append((qid, po, disc))

    with open(os.path.join(OUT_DIR, "retagged_193_v21.json"), "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)

    print(f"Combined 193 items: count={len(all_items)}, unique={len(set(ids))}, schema_errors={len(schema_errors)}, borrowing_flags={borrowing_flags}")


if __name__ == "__main__":
    main()
