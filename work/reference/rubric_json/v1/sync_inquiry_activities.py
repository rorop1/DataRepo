"""Project canonical inquiry_activities from domains.json into standards.json (Option 3 hybrid).

Usage:
    python sync_inquiry_activities.py

Edit `domains.json` (canonical source) whenever an inquiry activity text or
`mapped_standard_ids` changes, then re-run this script to update `standards.json`.
"""

import json
from collections import defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DOMAINS_PATH = BASE_DIR / "domains.json"
STANDARDS_PATH = BASE_DIR / "standards.json"


def sync() -> None:
    domains = json.loads(DOMAINS_PATH.read_text(encoding="utf-8"))
    standards = json.loads(STANDARDS_PATH.read_text(encoding="utf-8"))

    valid_std_ids = {s["id"] for s in standards}
    std_to_activities: dict[str, list[dict]] = defaultdict(list)

    for domain in domains:
        dom_std_ids = set(domain["standard_ids"])
        for act in domain.get("inquiry_activities", []):
            if not isinstance(act, dict):
                raise ValueError(
                    f"Expected dict in {domain['id']}.inquiry_activities, got {type(act).__name__}"
                )
            act_id = act["id"]
            text = act["text"]
            mapped = act["mapped_standard_ids"]
            for sid in mapped:
                if sid not in valid_std_ids:
                    raise ValueError(f"{act_id} references unknown standard_id: {sid}")
                if sid not in dom_std_ids:
                    raise ValueError(
                        f"{act_id} references standard_id {sid} outside domain {domain['id']}"
                    )
                shared_with = [other for other in mapped if other != sid]
                std_to_activities[sid].append(
                    {
                        "id": act_id,
                        "text": text,
                        "shared_with": shared_with,
                    }
                )

    updated_standards = []
    for s in standards:
        # Place inquiry_activities right after explanation for readability
        new_s = {}
        inserted = False
        for k, v in s.items():
            if k == "inquiry_activities":
                continue
            new_s[k] = v
            if k == "explanation":
                new_s["inquiry_activities"] = std_to_activities.get(s["id"], [])
                inserted = True
        if not inserted:
            new_s["inquiry_activities"] = std_to_activities.get(s["id"], [])
        updated_standards.append(new_s)

    STANDARDS_PATH.write_text(
        json.dumps(updated_standards, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    total_links = sum(len(s["inquiry_activities"]) for s in updated_standards)
    mapped_stds = sum(1 for s in updated_standards if s["inquiry_activities"])
    print(
        f"Synced {len(domains)} domains -> {len(updated_standards)} standards "
        f"({mapped_stds} standards with activities, {total_links} total links)."
    )


if __name__ == "__main__":
    sync()
