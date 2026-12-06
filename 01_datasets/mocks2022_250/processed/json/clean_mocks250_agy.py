"""Low-cost ($0) Vision-Grounded Cleaner for mocks2022_250 using `agy -p` (Hydrogen Low).

Reads each item's cropped PNG (`processed/images/*.png`) alongside the existing
noisy JSON text, injects critical few-shot rules from `extraction_diff_fewshot.jsonl`
and 2 golden `kice2028_37` examples, and produces clean, no-spoiler structured JSON.

Features:
  - Batch processing (default 5 items / agy call) + ThreadPool parallelism
  - JSONL checkpointing (`clean_checkpoint.jsonl`) for safe resume
  - 3-tier Visual Triage: A (full no-spoiler text/table), B (2-3 line structure),
    C (non-verbalizable skip), NONE (no figure)
  - Automated 10-rule Python QA audit + targeted retry on flagged items
  - Atomic sync to `v2_3_mocks_2022.json` (with backup) and `mocks250.db`

Usage:
    python clean_mocks250_agy.py --pilot 5
    python clean_mocks250_agy.py --workers 4 --batch-size 5
    python clean_mocks250_agy.py --apply-sync
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
PROCESSED_DIR = THIS_DIR.parent
DATASET_DIR = PROCESSED_DIR.parent
WORKSPACE_ROOT = DATASET_DIR.parents[1]

MOCKS_JSON_PATH = THIS_DIR / "v2_3_mocks_2022.json"
BACKUP_JSON_PATH = THIS_DIR / "v2_3_mocks_2022.raw_backup.json"
CHECKPOINT_PATH = THIS_DIR / "clean_checkpoint.jsonl"
MOCKS_DB_PATH = PROCESSED_DIR / "db" / "mocks250.db"
IMAGES_DIR = PROCESSED_DIR / "images"
FEWSHOT_DIFF_PATH = WORKSPACE_ROOT / "04_docs_refs" / "guides" / "extraction_qa" / "extraction_diff_fewshot.jsonl"
KICE37_PATH = WORKSPACE_ROOT / "01_datasets" / "kice2028_37" / "processed" / "json" / "v2_2_kice_2028_samples.json"

DEFAULT_MODEL = "Gemini 4 Hydrogen (Low)"
DEFAULT_RETRY_MODEL = "Gemini 4 Hydrogen (Medium)"

BATCH_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "id",
                    "stem",
                    "stimuli_text",
                    "bogi",
                    "choices",
                    "has_figure",
                    "visual_grade",
                    "visual_desc",
                    "extraction_notes",
                ],
                "properties": {
                    "id": {"type": "string"},
                    "stem": {"type": "string"},
                    "stimuli_text": {"type": "string"},
                    "bogi": {"type": "array", "items": {"type": "string"}},
                    "choices": {"type": "array", "items": {"type": "string"}},
                    "has_figure": {"type": "boolean"},
                    "visual_grade": {"type": "string", "enum": ["A", "B", "C", "NONE"]},
                    "visual_desc": {"type": "string"},
                    "extraction_notes": {"type": "string"},
                },
            },
        }
    },
}

# Automated QA regexes from extraction_qa_guide.md
PUA_RE = re.compile(r"[\ue000-\uf8ff]")
DRIFT_SUB_RE = re.compile(r"(?:이다|한다|된다)\.\s*[0-9](?:\s+[0-9])?$")
EMPTY_PAREN_RE = re.compile(r"\(\s*\)")
EMPTY_SYMBOL_RE = re.compile(r"(?:^|\n)\s*,\s*,|ㄱ\.\s+는\s|‘\s*’|'\s*'")
FOOTER_RE = re.compile(r"(구\s*영역|과학탐구\s*영역|확인\s*사항|통\s*합\s*과\s*학)")
LEADING_NUM_RE = re.compile(r"^\s*\d{1,2}\.\s+")
TRAILING_PTS_RE = re.compile(r"\s*\[\s*\d+(?:\.\d+)?\s*점\s*\]\s*$")


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = (raw_text or "").strip()
    if not text:
        return None
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S | re.I)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    decoder = json.JSONDecoder()
    found: list[dict[str, Any]] = []
    idx = 0
    while idx < len(text):
        brace = text.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end = decoder.raw_decode(text, brace)
            if isinstance(obj, dict):
                found.append(obj)
            idx = end
        except json.JSONDecodeError:
            idx = brace + 1
    return found[-1] if found else None


def load_critical_fewshot_rules() -> str:
    if not FEWSHOT_DIFF_PATH.exists():
        return ""
    lines = ["[37문항 전수 대조에서 추출한 필수 교정 규칙 (Critical Few-Shot)]"]
    for raw in FEWSHOT_DIFF_PATH.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        row = json.loads(raw)
        if row.get("severity") == "critical":
            lines.append(f"- ({', '.join(row.get('error_types', []))}) {row['rule']}")
    return "\n".join(lines)


def load_kice37_golden_examples() -> str:
    if not KICE37_PATH.exists():
        return ""
    kice = json.loads(KICE37_PATH.read_text(encoding="utf-8"))
    picked = [x for x in kice if x.get("id") in ("kice-2028-sample-01", "kice-2028-sample-12")]
    blocks = ["[37문항 모범 추출 Few-Shot 예시 (이 포맷과 정밀도를 모방)]"]
    for ex in picked:
        q = ex["question"]
        sample = {
            "id": ex["id"],
            "stem": q.get("stem", ""),
            "stimuli_text": "\n".join(s.get("text", "") for s in (q.get("stimuli") or [])),
            "bogi": q.get("bogi", []),
            "choices": q.get("choices", []),
            "has_figure": bool(q.get("has_figure")),
        }
        blocks.append(json.dumps(sample, ensure_ascii=False))
    return "\n".join(blocks)


def audit_cleaned_item(item: dict[str, Any]) -> list[str]:
    """Run automated QA rules from extraction_qa_guide.md on a cleaned item."""
    issues: list[str] = []
    stem = str(item.get("stem") or "").strip()
    stim = str(item.get("stimuli_text") or "").strip()
    bogi = item.get("bogi") or []
    choices = item.get("choices") or []
    vgrade = str(item.get("visual_grade") or "NONE").upper()
    vdesc = str(item.get("visual_desc") or "").strip()

    blob = "\n".join([stem, stim, "\n".join(str(b) for b in bogi), "\n".join(str(c) for c in choices), vdesc])

    if not stem:
        issues.append("EMPTY_STEM")
    if PUA_RE.search(blob):
        issues.append("PUA_UNICODE")
    if FOOTER_RE.search(blob):
        issues.append("FOOTER_OR_SIDEBAR")
    if EMPTY_PAREN_RE.search(blob) or EMPTY_SYMBOL_RE.search(blob):
        issues.append("INLINE_SYMBOL_DROPPED")
    if len(bogi) not in (0, 3):
        issues.append(f"BAD_BOGI_COUNT:{len(bogi)}")
    if len(choices) != 5:
        issues.append(f"BAD_CHOICES_COUNT:{len(choices)}")
    if any(DRIFT_SUB_RE.search(str(b).strip()) for b in bogi):
        issues.append("SUBSCRIPT_DRIFT")
    if vgrade in ("A", "B") and len(vdesc) < 15:
        issues.append(f"MISSING_VISUAL_DESC_FOR_GRADE_{vgrade}")
    return issues


def post_normalize_item(item: dict[str, Any]) -> dict[str, Any]:
    """Deterministic light cleanup (strip leading item numbers & trailing points from stem)."""
    out = dict(item)
    stem = str(out.get("stem") or "").strip()
    stem = LEADING_NUM_RE.sub("", stem)
    stem = TRAILING_PTS_RE.sub("", stem).strip()
    out["stem"] = stem
    out["stimuli_text"] = str(out.get("stimuli_text") or "").strip()
    out["bogi"] = [str(b).strip() for b in (out.get("bogi") or []) if str(b).strip()]
    out["choices"] = [str(c).strip() for c in (out.get("choices") or []) if str(c).strip()]
    out["has_figure"] = bool(out.get("has_figure", False))
    vgrade = str(out.get("visual_grade") or "NONE").upper()
    if vgrade not in ("A", "B", "C", "NONE"):
        vgrade = "NONE"
    out["visual_grade"] = vgrade
    out["visual_desc"] = "" if vgrade in ("C", "NONE") else str(out.get("visual_desc") or "").strip()
    out["extraction_notes"] = str(out.get("extraction_notes") or "").strip()
    return out


def build_batch_prompt(
    batch: list[dict[str, Any]],
    rules_text: str,
    golden_text: str,
    extra_feedback: dict[str, list[str]] | None = None,
) -> str:
    entries: list[str] = []
    for m in batch:
        q = m["question"]
        img_rel = q.get("question_image", "")
        img_abs = str((PROCESSED_DIR / img_rel).resolve())
        noisy = {
            "id": m["id"],
            "noisy_stem": q.get("stem", ""),
            "noisy_stimuli": "\n".join(str(s.get("text") or "") for s in (q.get("stimuli") or [])),
            "noisy_bogi": q.get("bogi", []),
            "noisy_choices": q.get("choices", []),
        }
        fb = (extra_feedback or {}).get(m["id"])
        fb_line = f"\n  - 이전 자동 QA 실패 사유(반드시 수정): {fb}" if fb else ""
        entries.append(
            f"### 문항 `{m['id']}`\n"
            f"- PNG 파일 경로 (반드시 read_file 호출): `{img_abs}`{fb_line}\n"
            f"- 기존 깨진 추출 텍스트 참고:\n{json.dumps(noisy, ensure_ascii=False)}"
        )

    return (
        "당신은 2022 개정 교육과정 통합과학 기출 문항 정밀 복원 전문가입니다.\n"
        "아래 각 문항의 PNG 파일 경로를 **반드시 모두 `read_file`로 직접 읽고** 육안 대조하여, "
        "깨진 텍스트·누락된 발문·인라인 도형(○, △, □, ●, ▲, ■, →)·분수((분자)/(분모))·아래/윗첨자(H₂O, cm³, t₁)·"
        "밑줄 범위(㉠ [밑줄: ...])·Markdown 표('| ... |')·말풍선 대화를 100% 복원하세요.\n\n"
        "[시각 자료 3등급 선별(visual_grade) 및 한국어 무스포일러 묘사 규칙]\n"
        "- `A`: 표, 수치/추이 그래프, 입자·세포·분자 모형, 말풍선 대화, 핵심 라벨 도식 → 한국어로 축·단위·원시 수치·개수·라벨 위치를 정밀 기술.\n"
        "- `B`: 순환도, 지질/별 단면도, 실험 장치 배치도 → 노드-간선(A→B)·층상 순서·배치 요약 2~3줄 한국어 기술.\n"
        "- `C`: 단순 장식 삽화, 실사 사진, 이미지 전용 선지(복잡한 모눈종이/지도 등 텍스트화 불가) → visual_desc를 빈 문자열('')로 둠.\n"
        "- `NONE`: 그림/도판 없음 → visual_desc를 빈 문자열('')로 둠.\n"
        "- **[최우선 금지]** 이미지에 적혀 있지 않은 물리량 이름·단위·정답 추론 결과를 visual_desc에 절대 스포일러하지 마세요.\n"
        "- `stem`에서 맨 앞 문항 번호('1. ', '24. ')와 맨 뒤 배점('[2점]', '[2.5점]')은 제거하되, 도입 문장 + 하단 질문 + '(단, ...)' 단서는 빠짐없이 합치세요.\n\n"
        f"{rules_text}\n\n"
        f"{golden_text}\n\n"
        "---\n"
        + "\n\n".join(entries)
        + "\n---\n"
        "모든 문항 PNG를 `read_file`로 확인한 뒤, 지정된 JSON 스키마(`{\"items\": [...]}`)만 순수 출력하세요."
    )


def call_agy_vision_batch(
    batch: list[dict[str, Any]],
    model: str,
    rules_text: str,
    golden_text: str,
    timeout_s: int = 180,
    max_retries: int = 2,
    extra_feedback: dict[str, list[str]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    prompt = build_batch_prompt(batch, rules_text, golden_text, extra_feedback=extra_feedback)
    sandbox = Path(tempfile.gettempdir()) / "agy_mocks250_cwd"
    sandbox.mkdir(parents=True, exist_ok=True)

    schema_path: Path | None = None
    try:
        fd, tmp = tempfile.mkstemp(prefix="mocks_schema_", suffix=".json", dir=str(sandbox))
        os.close(fd)
        schema_path = Path(tmp)
        schema_path.write_text(json.dumps(BATCH_OUTPUT_SCHEMA, ensure_ascii=False), encoding="utf-8")

        cmd = [
            "agy",
            "--model",
            model,
            "--output-format",
            "json",
            "--disable-slash-commands",
            "--dangerously-skip-permissions",
            "--add-dir",
            str(IMAGES_DIR),
            "--json-schema",
            str(schema_path),
            "--print-timeout",
            f"{timeout_s}s",
            "-p",
            prompt,
        ]

        last_err = ""
        for attempt in range(max_retries + 1):
            t0 = time.perf_counter()
            try:
                proc = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    cwd=str(sandbox),
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    capture_output=True,
                    timeout=timeout_s + 30,
                )
            except subprocess.TimeoutExpired:
                last_err = f"timeout after {timeout_s}s"
                continue

            elapsed = round(time.perf_counter() - t0, 2)
            if proc.returncode == 0 and proc.stdout.strip():
                try:
                    payload = json.loads(proc.stdout)
                except json.JSONDecodeError:
                    payload = {"status": "SUCCESS", "response": proc.stdout}
                if payload.get("status") == "SUCCESS":
                    parsed = extract_json_object(str(payload.get("response", "")))
                    if parsed and isinstance(parsed.get("items"), list):
                        normalized = [post_normalize_item(x) for x in parsed["items"] if isinstance(x, dict)]
                        meta = {"elapsed_s": elapsed, "usage": payload.get("usage") or {}}
                        return normalized, meta
                    last_err = f"JSON parse failed: {str(payload.get('response', ''))[:200]}"
                else:
                    last_err = f"status={payload.get('status')} error={payload.get('error')}"
            else:
                last_err = f"rc={proc.returncode} stderr={proc.stderr[:200]}"

            if attempt < max_retries:
                time.sleep(2.0 * (attempt + 1))

        raise RuntimeError(f"Batch failed after retries ({[m['id'] for m in batch]}): {last_err}")
    finally:
        if schema_path is not None and schema_path.exists():
            try:
                schema_path.unlink()
            except OSError:
                pass


def load_checkpoint(path: Path = CHECKPOINT_PATH) -> dict[str, dict[str, Any]]:
    done: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if isinstance(row, dict) and row.get("id"):
                done[row["id"]] = row
        except json.JSONDecodeError:
            continue
    return done


def sync_to_json_and_db(cleaned_map: dict[str, dict[str, Any]]) -> None:
    """Apply cleaned items to v2_3_mocks_2022.json (with backup) and mocks250.db."""
    if not BACKUP_JSON_PATH.exists():
        shutil.copy2(MOCKS_JSON_PATH, BACKUP_JSON_PATH)
        print(f"[SYNC] Created backup: {BACKUP_JSON_PATH}", flush=True)

    mocks = json.loads(MOCKS_JSON_PATH.read_text(encoding="utf-8"))
    updated_count = 0
    for m in mocks:
        cid = m["id"]
        if cid not in cleaned_map:
            continue
        c = cleaned_map[cid]
        q = m["question"]
        q["stem"] = c["stem"]
        q["stimuli"] = [{"kind": "passage", "text": c["stimuli_text"]}] if c["stimuli_text"] else []
        q["bogi"] = c["bogi"]
        q["choices"] = c["choices"]
        q["has_figure"] = bool(c["has_figure"])
        q["visual_grade"] = c["visual_grade"]
        q["figure_description"] = c["visual_desc"]
        q["extraction_notes"] = c.get("extraction_notes", "")
        m["verified"] = "agy_vision_v1"
        updated_count += 1

    MOCKS_JSON_PATH.write_text(json.dumps(mocks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SYNC] Updated {updated_count}/{len(mocks)} items in {MOCKS_JSON_PATH}", flush=True)

    # Sync rendered clean text to mocks250.db
    if MOCKS_DB_PATH.exists():
        con = sqlite3.connect(str(MOCKS_DB_PATH))
        cur = con.cursor()
        # Match by image_path filename (guaranteed 1:1 with question_image)
        img_to_clean: dict[str, dict[str, Any]] = {}
        for m in mocks:
            if m["id"] in cleaned_map:
                fname = Path(m["question"].get("question_image", "")).name
                if fname:
                    img_to_clean[fname] = cleaned_map[m["id"]]

        rows = cur.execute("SELECT id, image_path FROM questions").fetchall()
        db_updated = 0
        for row_id, img_path in rows:
            fname = Path(str(img_path or "")).name
            if fname not in img_to_clean:
                continue
            c = img_to_clean[fname]
            parts = [c["stem"]]
            if c["stimuli_text"]:
                parts.append(c["stimuli_text"])
            if c["visual_desc"]:
                parts.append(f"[도식 묘사]\n{c['visual_desc']}")
            if c["bogi"]:
                parts.append("<보기>\n" + "\n".join(c["bogi"]))
            if c["choices"]:
                parts.append("\n".join(c["choices"]))
            raw_text = "\n\n".join(p for p in parts if p)
            issues = audit_cleaned_item(c)
            warn_str = ",".join(issues) if issues else ""
            cur.execute(
                "UPDATE questions SET raw_text = ?, status = ?, warnings = ? WHERE id = ?",
                (raw_text, "cleaned_agy_v1", warn_str, row_id),
            )
            db_updated += 1
        con.commit()
        con.close()
        print(f"[SYNC] Updated {db_updated} rows in {MOCKS_DB_PATH}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean mocks2022_250 using agy CLI (Hydrogen Low)")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--retry-model", default=DEFAULT_RETRY_MODEL)
    parser.add_argument("--batch-size", type=int, default=5)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--pilot", type=int, default=0, help="Run only N items (includes flagged items first)")
    parser.add_argument("--retry-flagged", action="store_true", help="Retry QA-flagged items from checkpoint")
    parser.add_argument("--apply-sync", action="store_true", help="Sync checkpoint to v2_3_mocks_2022.json & mocks250.db")
    parser.add_argument("--reset-checkpoint", action="store_true")
    args = parser.parse_args()

    if args.reset_checkpoint and CHECKPOINT_PATH.exists():
        CHECKPOINT_PATH.unlink()

    mocks = json.loads(MOCKS_JSON_PATH.read_text(encoding="utf-8"))
    mocks_by_id = {m["id"]: m for m in mocks}
    done = load_checkpoint()

    if args.apply_sync and not args.pilot and not args.retry_flagged:
        sync_to_json_and_db(done)
        return

    rules_text = load_critical_fewshot_rules()
    golden_text = load_kice37_golden_examples()
    ckpt_lock = threading.Lock()

    def _save_items(items: list[dict[str, Any]]) -> None:
        with ckpt_lock:
            with CHECKPOINT_PATH.open("a", encoding="utf-8") as f:
                for it in items:
                    done[it["id"]] = it
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")

    if args.retry_flagged:
        flagged_feedback: dict[str, list[str]] = {}
        for cid, it in done.items():
            iss = audit_cleaned_item(it)
            if iss:
                flagged_feedback[cid] = iss
        print(f"[RETRY] Found {len(flagged_feedback)} QA-flagged items to retry with '{args.retry_model}'", flush=True)
        retry_targets = [mocks_by_id[cid] for cid in flagged_feedback if cid in mocks_by_id]
        for m in retry_targets:
            try:
                res, meta = call_agy_vision_batch(
                    [m],
                    model=args.retry_model,
                    rules_text=rules_text,
                    golden_text=golden_text,
                    timeout_s=120,
                    extra_feedback=flagged_feedback,
                )
                _save_items(res)
                iss_after = audit_cleaned_item(res[0]) if res else ["NO_OUTPUT"]
                print(f"  [RETRY] {m['id']} ({meta['elapsed_s']}s) -> issues={iss_after}", flush=True)
            except Exception as e:
                print(f"  [RETRY ERR] {m['id']}: {e}", flush=True)
        if args.apply_sync:
            sync_to_json_and_db(done)
        return

    # Select pending items
    pending = [m for m in mocks if m["id"] not in done]
    if args.pilot > 0:
        # Prioritize known broken items in pilot
        priority_ids = ["mock-2025-10-g1-24", "mock-2025-09-g1-13", "mock-2026-06-g1-16"]
        prioritized = [m for m in pending if m["id"] in priority_ids]
        others = [m for m in pending if m["id"] not in priority_ids]
        pending = (prioritized + others)[: args.pilot]

    if not pending:
        print(f"[DONE] All {len(mocks)} items already in checkpoint ({len(done)} total).", flush=True)
        if args.apply_sync:
            sync_to_json_and_db(done)
        return

    batches = [pending[i : i + args.batch_size] for i in range(0, len(pending), args.batch_size)]
    print(
        f"[START] Pending={len(pending)} items ({len(batches)} batches of {args.batch_size}) | "
        f"model='{args.model}' | workers={args.workers}",
        flush=True,
    )
    t_all = time.perf_counter()

    def _run_one(b_idx: int, batch: list[dict[str, Any]]) -> tuple[int, int, int]:
        ids = [m["id"] for m in batch]
        try:
            items, meta = call_agy_vision_batch(batch, args.model, rules_text, golden_text)
            valid_items = [it for it in items if it.get("id") in ids]
            _save_items(valid_items)
            qa_flags = sum(1 for it in valid_items if audit_cleaned_item(it))
            print(
                f"  [B{b_idx+1:02d}/{len(batches):02d}] ok={len(valid_items)}/{len(batch)} "
                f"qa_flags={qa_flags} ({meta['elapsed_s']}s) | {ids[0]}..{ids[-1]}",
                flush=True,
            )
            return len(valid_items), qa_flags, 0
        except Exception as e:
            print(f"  [B{b_idx+1:02d}/{len(batches):02d}] FAILED ({ids[0]}..{ids[-1]}): {e}", flush=True)
            return 0, 0, len(batch)

    total_ok = total_flags = total_err = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(_run_one, idx, b) for idx, b in enumerate(batches)]
        for fut in concurrent.futures.as_completed(futs):
            ok_n, fl_n, er_n = fut.result()
            total_ok += ok_n
            total_flags += fl_n
            total_err += er_n

    elapsed_all = round(time.perf_counter() - t_all, 1)
    print(
        f"[SUMMARY] {elapsed_all}s | ok={total_ok}, qa_flags={total_flags}, errs={total_err} | "
        f"checkpoint_total={len(done)}/{len(mocks)}",
        flush=True,
    )
    if args.apply_sync:
        sync_to_json_and_db(done)


if __name__ == "__main__":
    main()
