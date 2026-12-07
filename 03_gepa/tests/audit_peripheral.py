"""On-demand peripheral audit script (NOT collected by default `pytest 03_gepa/tests`).

Run manually when reviewing prompt/LM changes:
    python 03_gepa/tests/audit_peripheral.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from moo_strategies import COMPONENT_CHAR_BUDGETS  # noqa: E402
from prompts import SEED_CANDIDATE  # noqa: E402

PROMPT_FILES = ("prompts.py", "judges.py", "judge_coevolution.py", "anchor_extractor.py")
CHAR_LIMIT_RE = re.compile(r"\d+\s*(?:~|-)?\s*\d*\s*자\s*(?:이내|이하|압축)")


def run_audit() -> None:
    print("=== GEPA Peripheral Audit (Advisory Only) ===")

    print("\n[1] SEED_CANDIDATE lengths vs budget:")
    for comp, text in SEED_CANDIDATE.items():
        budget = COMPONENT_CHAR_BUDGETS.get(comp, "N/A")
        print(f"  - {comp}: {len(text)} chars (budget={budget})")

    print("\n[2] Char-limit directives in generation/judge prompts (thinking bloat risk):")
    char_hits: list[str] = []
    for fname in PROMPT_FILES:
        lines = (SRC_DIR / fname).read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, 1):
            if CHAR_LIMIT_RE.search(line):
                char_hits.append(f"  - {fname}:{idx}: {line.strip()}")
    if char_hits:
        print("\n".join(char_hits))
    else:
        print("  - None")

    print("\n[3] json.dumps(..., indent=2) in prompt modules (compact serialization check):")
    indent_hits: list[str] = []
    for fname in PROMPT_FILES:
        lines = (SRC_DIR / fname).read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, 1):
            if "json.dumps" in line and "indent=" in line:
                indent_hits.append(f"  - {fname}:{idx}: {line.strip()}")
    if indent_hits:
        print("\n".join(indent_hits))
    else:
        print("  - None")


if __name__ == "__main__":
    run_audit()
