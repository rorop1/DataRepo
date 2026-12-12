#!/usr/bin/env python3
"""Stage 2 Full 287-Item Multimodal Image Audit Runner via local `agy` CLI.

Splits all 287 questions into 29 chunks (~10 items each), invokes `agy` in parallel
(`--model gemini-4-hydrogen-low`, max_workers=6) to visually inspect every original PNG
against `canonical_item` JSON, validates 100% ID coverage per chunk, and aggregates into
`C:\Data\experiments\audit_287_vision_report.json`.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(r"C:\Data")
sys.path.insert(0, str(ROOT))

from stage_b.canonical_item import extract_canonical_item

DB_PATH = ROOT / "01_datasets" / "vectors" / "v3" / "unified_v3_287.db"
STAGE1_PATH = ROOT / "experiments" / "audit_287_stage1_report.json"
WORK_DIR = ROOT / "experiments" / "audit_287_vision"
FINAL_REPORT = ROOT / "experiments" / "audit_287_vision_report.json"

MODEL = "gemini-4-hydrogen-low"
CHUNK_SIZE = 10
MAX_WORKERS = 6
MAX_RETRIES = 2
TIMEOUT_SEC = 240


def build_chunks() -> list[dict[str, Any]]:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    stage1 = json.loads(STAGE1_PATH.read_text(encoding="utf-8"))
    s1_by_id = {it["id"]: it for it in stage1["items"]}

    conn = sqlite3.connect(str(DB_PATH))
    rows = conn.execute(
        "SELECT id, dataset, question_json, answer_json FROM questions ORDER BY id"
    ).fetchall()

    items = []
    for qid, ds, qj_str, aj_str in rows:
        q = json.loads(qj_str)
        canon = extract_canonical_item(q, include_answer=False)
        if "extra_fields" in canon and isinstance(canon["extra_fields"], dict):
            ef = {k: v for k, v in canon["extra_fields"].items() if k != "extraction_notes"}
            if ef:
                canon["extra_fields"] = ef
            else:
                canon.pop("extra_fields", None)
        s1 = s1_by_id[qid]
        items.append(
            {
                "id": qid,
                "dataset": ds,
                "question_image_path": s1["question_image_resolved"],
                "has_figure": bool(q.get("has_figure")),
                "stage1_flags": [f["code"] for f in s1["content_flags"]],
                "canonical_item": canon,
                "answer_json": aj_str,
            }
        )

    assert len(items) == 287
    chunks = []
    for i in range(0, len(items), CHUNK_SIZE):
        cnum = i // CHUNK_SIZE + 1
        sub = items[i : i + CHUNK_SIZE]
        cfile = WORK_DIR / f"chunk_{cnum:02d}.json"
        rfile = WORK_DIR / f"result_{cnum:02d}.json"
        cfile.write_text(json.dumps(sub, ensure_ascii=False, indent=2), encoding="utf-8")
        chunks.append(
            {
                "num": cnum,
                "chunk_file": cfile,
                "result_file": rfile,
                "ids": [x["id"] for x in sub],
            }
        )
    return chunks


def validate_result(rfile: Path, expected_ids: list[str]) -> tuple[bool, str]:
    if not rfile.is_file():
        return False, "result file missing"
    try:
        data = json.loads(rfile.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"json parse error: {e}"
    if not isinstance(data, list):
        return False, "not a json list"
    got_ids = [x.get("id") for x in data if isinstance(x, dict)]
    if set(got_ids) != set(expected_ids) or len(got_ids) != len(expected_ids):
        missing = sorted(set(expected_ids) - set(got_ids))
        extra = sorted(set(got_ids) - set(expected_ids))
        return False, f"id mismatch missing={missing} extra={extra}"
    valid_v = {"KEEP", "MINOR_PATCH", "MAJOR_FIX"}
    for x in data:
        if x.get("verdict") not in valid_v:
            return False, f"invalid verdict on {x.get('id')}: {x.get('verdict')}"
    return True, "ok"


def run_chunk(ch: dict[str, Any]) -> tuple[int, bool, str]:
    cnum = ch["num"]
    cfile: Path = ch["chunk_file"]
    rfile: Path = ch["result_file"]
    expected_ids: list[str] = ch["ids"]

    ok, _ = validate_result(rfile, expected_ids)
    if ok:
        return cnum, True, "cached"

    prompt = (
        f"You are auditing {len(expected_ids)} Korean high-school Integrated Science exam questions "
        f"against their original PNG images.\n"
        f"1. Read `{cfile}`.\n"
        f"2. For EVERY SINGLE item in `{cfile}` (all {len(expected_ids)} items, 0 skipped), "
        f"read its PNG image at `question_image_path` and carefully compare the PNG image against `canonical_item` "
        f"(`stem`, `stimulus`, `figure_specs`, `bogi`, `choices`).\n"
        f"3. Check specifically for:\n"
        f"   - Numeric / unit / subscript / superscript / inequality / ratio errors (e.g., 12 N vs 10 N, 10^-10 vs 10^-9)\n"
        f"   - Missing or misread labels/symbols (㉠~㉤, (가)(나), A~Z, Ⅰ~Ⅲ, ▲●■, arrows, axis labels)\n"
        f"   - Table structure errors (shifted cells, merged cells, missing headers/values)\n"
        f"   - Figure/graph description (`figure_specs`) factual errors or missing critical visual info needed to solve the question "
        f"(note: short descriptions for purely decorative illustrations are FINE -> KEEP)\n"
        f"   - Missing/corrupted text in stem, stimulus, bogi, choices, underline ranges, `(단, ...)` conditions, or missing shared passage from linked questions\n"
        f"   - IGNORE trivial spacing, removed score tags like `[2점]`, or harmless Unicode subscript normalization (`t1` vs `t₁`) if unambiguous.\n"
        f"4. Classify EVERY item as:\n"
        f"   - `KEEP`: All essential facts, numbers, symbols, tables, and visual info match the PNG.\n"
        f"   - `MINOR_PATCH`: Small typo, subscript/unit polish, minor wording or figure detail enhancement (solvable as-is).\n"
        f"   - `MAJOR_FIX`: Missing critical info, wrong number/symbol/table cell, wrong/missing key graph/figure data, or broken linked-question reference.\n"
        f"5. Write a valid UTF-8 JSON array containing ALL {len(expected_ids)} items to `{rfile}` with exact keys:\n"
        f"   `id`, `verdict` (`KEEP`|`MINOR_PATCH`|`MAJOR_FIX`), `issue_types` (list of short English codes), "
        f"`findings` (concise Korean description, or '이상 없음' for KEEP), `proposed_diff` (exact field & fix in Korean, or '' for KEEP).\n"
        f"6. Verify `{rfile}` contains all {len(expected_ids)} exact IDs before finishing. Keep your final stdout message to 1 line."
    )

    last_err = ""
    for attempt in range(1, MAX_RETRIES + 1):
        t0 = time.time()
        try:
            proc = subprocess.run(
                [
                    "agy",
                    "--dangerously-skip-permissions",
                    "--model",
                    MODEL,
                    "--print-timeout",
                    f"{TIMEOUT_SEC}s",
                    "-p",
                    prompt,
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SEC + 30,
            )
            ok, msg = validate_result(rfile, expected_ids)
            dt = time.time() - t0
            if ok:
                return cnum, True, f"ok in {dt:.1f}s (attempt {attempt})"
            last_err = f"attempt {attempt} ({dt:.1f}s) rc={proc.returncode} validate={msg}"
        except subprocess.TimeoutExpired:
            last_err = f"attempt {attempt} timeout>{TIMEOUT_SEC}s"
        except Exception as e:
            last_err = f"attempt {attempt} exc={e}"
    return cnum, False, last_err


def main() -> None:
    chunks = build_chunks()
    print(f"Starting Stage 2 Vision Audit: {len(chunks)} chunks (287 items), model={MODEL}, workers={MAX_WORKERS}", flush=True)
    t_start = time.time()
    failed = []
    done = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futs = {ex.submit(run_chunk, ch): ch for ch in chunks}
        for fut in as_completed(futs):
            cnum, ok, info = fut.result()
            done += 1
            status = "PASS" if ok else "FAIL"
            print(f"[{done:02d}/{len(chunks):02d}] Chunk {cnum:02d}: {status} — {info}", flush=True)
            if not ok:
                failed.append((cnum, info))

    # Aggregate whatever succeeded
    all_results: list[dict[str, Any]] = []
    for ch in chunks:
        ok, _ = validate_result(ch["result_file"], ch["ids"])
        if ok:
            all_results.extend(json.loads(ch["result_file"].read_text(encoding="utf-8")))

    all_results.sort(key=lambda x: x["id"])
    verdicts = Counter(x["verdict"] for x in all_results)
    issue_counts = Counter(t for x in all_results for t in (x.get("issue_types") or []))

    summary = {
        "total_expected": 287,
        "total_audited": len(all_results),
        "failed_chunks": failed,
        "elapsed_sec": round(time.time() - t_start, 1),
        "verdict_counts": dict(verdicts),
        "issue_type_counts": dict(issue_counts.most_common()),
        "major_fix_ids": [x["id"] for x in all_results if x["verdict"] == "MAJOR_FIX"],
        "minor_patch_ids": [x["id"] for x in all_results if x["verdict"] == "MINOR_PATCH"],
        "items": all_results,
    }
    FINAL_REPORT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== STAGE 2 FULL VISION AUDIT COMPLETE ===", flush=True)
    print(f"Audited: {len(all_results)}/287 in {summary['elapsed_sec']}s | Failed chunks: {len(failed)}", flush=True)
    print(f"Verdicts: {dict(verdicts)}", flush=True)
    print(f"MAJOR_FIX ({len(summary['major_fix_ids'])}): {summary['major_fix_ids']}", flush=True)
    print(f"MINOR_PATCH ({len(summary['minor_patch_ids'])}): {summary['minor_patch_ids']}", flush=True)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
