"""
Deterministic pre-render normalizer for KICE canonical exam JSON.

Responsibilities (preprocess.md):
  1. One-time safe backup of the original JSON into `old/<stem>.orig.bak.json`
     (never overwrites an existing `.orig.bak.json`).
  2. Apply ONLY 100% deterministic, zero-edge-case text normalizations in-place:
       - Integer point notation: [2.0점] -> [2점], [3.0점] -> [3점] (keeps [1.5점], [2.5점])
       - Temperature typo: ^°C / ^℃ -> ℃
       - Fullwidth bogi: 〈보기〉 -> <보기>
       - Range tilde outside $...$: ASCII '~' between tokens -> KICE '∼'
       - Unicode sub/superscripts outside $...$ -> <sub>/<sup>
       - Stray inline backticks outside $...$: `foo` -> foo
  3. Run read-only `warning.py` afterwards so ONLY ambiguous, context-dependent
     items (e.g. untagged algebraic variables, missing/mismatched scores) are
     surfaced for LLM/human review.

Usage:
  python preprocess.py exams/exam01/exam_25q_6pages_final_exam01.json
  python preprocess.py exams/exam01/exam_25q_6pages_final_exam01.json --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import warning as warn_mod

INLINE_MATH_RE = re.compile(r"(\$[^$\n]+\$)")
INT_SCORE_RE = re.compile(r"\[(\d+)\.0점\]")
FULLWIDTH_BOGI_RE = re.compile(r"〈\s*보\s*기\s*〉")
TILDE_BETWEEN_RE = re.compile(
    r"(?<=[0-9A-Za-z가-힣ⅠⅡⅢⅣⅤ㉠-㉣\)])\s*~\s*(?=[0-9A-Za-z가-힣ⅠⅡⅢⅣⅤ㉠-㉣\(])"
)
SUB_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")
SUP_MAP = str.maketrans(
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ",
    "0123456789+-abcdefghijklmnoprstuvwxyz",
)
UNICODE_SUB_RE = re.compile(r"([₀₁₂₃₄₅₆₇₈₉₊₋]+)")
UNICODE_SUP_RE = re.compile(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ]+)")
STRAY_BACKTICK_RE = re.compile(r"`([^`\n]+)`")


def _normalize_non_math_segment(seg: str, counts: dict[str, int]) -> str:
    def _sub(pat: re.Pattern[str], repl: Any, key: str, s: str) -> str:
        new_s, n = pat.subn(repl, s)
        if n:
            counts[key] = counts.get(key, 0) + n
        return new_s

    seg = _sub(INT_SCORE_RE, r"[\1점]", "int_score_dot0", seg)
    if "^°C" in seg or "^℃" in seg:
        n = seg.count("^°C") + seg.count("^℃")
        seg = seg.replace("^°C", "℃").replace("^℃", "℃")
        counts["caret_celsius"] = counts.get("caret_celsius", 0) + n
    seg = _sub(FULLWIDTH_BOGI_RE, "<보기>", "fullwidth_bogi", seg)
    seg = _sub(TILDE_BETWEEN_RE, "∼", "ascii_tilde", seg)
    seg = _sub(UNICODE_SUB_RE, lambda m: f"<sub>{m.group(1).translate(SUB_MAP)}</sub>", "unicode_sub", seg)
    seg = _sub(UNICODE_SUP_RE, lambda m: f"<sup>{m.group(1).translate(SUP_MAP)}</sup>", "unicode_sup", seg)
    seg = _sub(STRAY_BACKTICK_RE, r"\1", "stray_backtick", seg)
    return seg


def normalize_text(text: str, counts: dict[str, int]) -> str:
    if not text:
        return text
    parts = INLINE_MATH_RE.split(text)
    for i in range(0, len(parts), 2):
        if parts[i]:
            parts[i] = _normalize_non_math_segment(parts[i], counts)
    return "".join(parts)


def preprocess_exam_data(data: dict[str, Any], include_fig_desc: bool = False) -> dict[str, int]:
    counts: dict[str, int] = {}
    for it in data.get("items") or []:
        qj = it.get("question_json")
        if not isinstance(qj, dict):
            continue
        for s in qj.get("stimuli") or []:
            if isinstance(s, dict) and isinstance(s.get("text"), str):
                s["text"] = normalize_text(s["text"], counts)
        if isinstance(qj.get("stem"), str):
            qj["stem"] = normalize_text(qj["stem"], counts)
        if isinstance(qj.get("bogi"), list):
            qj["bogi"] = [normalize_text(b, counts) if isinstance(b, str) else b for b in qj["bogi"]]
        if isinstance(qj.get("choices"), list):
            qj["choices"] = [normalize_text(c, counts) if isinstance(c, str) else c for c in qj["choices"]]
        if include_fig_desc and isinstance(qj.get("figure_description"), str):
            qj["figure_description"] = normalize_text(qj["figure_description"], counts)
    return counts


def ensure_original_backup(json_path: Path) -> tuple[Path, bool]:
    backup_dir = json_path.parent / "old"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_path = backup_dir / f"{json_path.stem}.orig.bak{json_path.suffix}"
    if backup_path.exists():
        return backup_path, False
    shutil.copy2(json_path, backup_path)
    return backup_path, True


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic pre-render normalizer for KICE canonical exam JSON.")
    ap.add_argument("input", type=Path, help="Canonical exam JSON file to normalize in-place")
    ap.add_argument("--dry-run", action="store_true", help="Report deterministic changes and warnings without writing")
    ap.add_argument("--no-backup", action="store_true", help="Skip automatic one-time backup to old/<stem>.orig.bak.json")
    ap.add_argument("--include-fig-desc", action="store_true", help="Also normalize figure_description text")
    ap.add_argument("--strict", action="store_true", help="Exit with code 1 if any body warnings remain after normalization")
    args = ap.parse_args()

    if not args.input.exists():
        print(f"ERROR: File not found: {args.input}", file=sys.stderr)
        return 2

    raw_text = args.input.read_text(encoding="utf-8")
    data = json.loads(raw_text)
    counts = preprocess_exam_data(data, include_fig_desc=args.include_fig_desc)
    total_fixes = sum(counts.values())

    if args.dry_run:
        print(f"[DRY-RUN] {args.input.name}: {total_fixes} deterministic fix(es) would apply: {counts}")
    else:
        if not args.no_backup and total_fixes > 0:
            bak_path, created = ensure_original_backup(args.input)
            state = "created" if created else "preserved existing"
            print(f"[BACKUP] {state}: {bak_path}")
        if total_fixes > 0:
            args.input.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"[OK] Applied {total_fixes} deterministic fix(es) to {args.input.name}: {counts}")
        else:
            print(f"[OK] {args.input.name}: 0 deterministic fixes needed")

    warns = [w for w in warn_mod.lint_exam_json(data) if w.zone == "body"]
    if not warns:
        print(f"[CHECK] {args.input.name}: 0 remaining body warnings")
        return 0
    print(f"[CHECK] {args.input.name}: {len(warns)} remaining body warning(s) for LLM/manual review:")
    for w in warns:
        q_lbl = f"Q{w.qnum:02d}" if w.qnum else "DOC"
        print(f"  - {q_lbl} [{w.zone:7s}] {w.code:22s}: {w.detail}")
    return 1 if args.strict else 0


if __name__ == "__main__":
    raise SystemExit(main())
