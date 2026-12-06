"""Enrich kice2028_37 visual/material descriptions (`visual_grade` + Korean no-spoiler `figure_description`)
using `agy -p` (Gemini 4 Hydrogen Low), preserving already-verified clean text.

Syncs enriched visual descriptions to:
  - `01_datasets/kice2028_37/processed/json/v2_2_kice_2028_samples.json` (with backup)
  - `01_datasets/kice2028_37/processed/db/pilot_kice25.json` (matching items)
  - `01_datasets/kice2028_37/processed/db/pilot_kice25.db` (`questions.raw_text` + `status`)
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

KICE37_JSON_PATH = THIS_DIR / "v2_2_kice_2028_samples.json"
BACKUP_JSON_PATH = THIS_DIR / "v2_2_kice_2028_samples.pre_visual_backup.json"
CHECKPOINT_PATH = THIS_DIR / "visual_enrich_checkpoint.jsonl"
PILOT25_JSON_PATH = PROCESSED_DIR / "db" / "pilot_kice25.json"
PILOT25_DB_PATH = PROCESSED_DIR / "db" / "pilot_kice25.db"
IMAGES_DIR = PROCESSED_DIR / "images"

DEFAULT_MODEL = "Gemini 4 Hydrogen (Low)"

VISUAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "visual_grade", "visual_desc", "notes"],
                "properties": {
                    "id": {"type": "string"},
                    "visual_grade": {"type": "string", "enum": ["A", "B", "C", "NONE"]},
                    "visual_desc": {"type": "string"},
                    "notes": {"type": "string"},
                },
            },
        }
    },
}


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


def build_prompt(batch: list[dict[str, Any]]) -> str:
    entries: list[str] = []
    for x in batch:
        q = x["question"]
        img_abs = str((PROCESSED_DIR / q["question_image"]).resolve())
        entries.append(
            f"### 문항 `{x['id']}`\n"
            f"- PNG 파일 경로 (반드시 read_file 호출): `{img_abs}`\n"
            f"- 기존 발문: {q.get('stem', '')}\n"
            f"- 기존 보기: {json.dumps(q.get('bogi', []), ensure_ascii=False)}"
        )

    return (
        "당신은 2028 수능 통합과학 평가원 예시문항의 시각 자료(도식·그래프·실험장치·표)를 "
        "무스포일러 한국어 텍스트로 정밀 기술하는 전문가입니다.\n"
        "아래 각 문항의 PNG를 **반드시 모두 `read_file`로 직접 읽고** 시각 자료만 구조화해 기술하세요.\n\n"
        "[시각 자료 3등급 선별(visual_grade) 및 무스포일러 원칙]\n"
        "- `A`: 표, 수치/추이 그래프, 입자·세포·분자 모형, 말풍선 대화, 핵심 라벨 도식 → 축 이름·단위·원시 수치·개수(구역별 1개씩 정확 카운트)·라벨 위치를 한국어로 정밀 기술.\n"
        "- `B`: 순환도, 지질/별 단면도, 실험 장치 배치도 → 노드-간선(A→B)·층상 순서·장치 배치 요약 2~3줄 한국어 기술.\n"
        "- `C`: 단순 장식 삽화, 실사 사진, 이미지 전용 선지(복잡한 모눈종이/지도 등 텍스트화 불가) → visual_desc를 빈 문자열('')로 둠.\n"
        "- `NONE`: 그림/도판 없음 → visual_desc를 빈 문자열('')로 둠.\n"
        "- **[최우선 금지]** 이미지에 적혀 있지 않은 물리량 이름·단위·시대명·정답 매핑을 절대 스포일러하지 말고, 관측 가능한 시각 사실만 건조하게 기술하세요.\n\n"
        "---\n"
        + "\n\n".join(entries)
        + "\n---\n"
        "모든 PNG를 `read_file`로 확인한 뒤, 지정된 JSON 스키마(`{\"items\": [...]}`)만 순수 출력하세요."
    )


def call_agy_batch(batch: list[dict[str, Any]], model: str, timeout_s: int = 180) -> tuple[list[dict[str, Any]], float]:
    prompt = build_prompt(batch)
    sandbox = Path(tempfile.gettempdir()) / "agy_kice37_cwd"
    sandbox.mkdir(parents=True, exist_ok=True)
    schema_path: Path | None = None
    try:
        fd, tmp = tempfile.mkstemp(prefix="kice37_schema_", suffix=".json", dir=str(sandbox))
        os.close(fd)
        schema_path = Path(tmp)
        schema_path.write_text(json.dumps(VISUAL_SCHEMA, ensure_ascii=False), encoding="utf-8")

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
        for attempt in range(3):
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
                last_err = f"timeout {timeout_s}s"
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
                        return parsed["items"], elapsed
                    last_err = f"JSON parse failed: {str(payload.get('response', ''))[:200]}"
                else:
                    last_err = f"status={payload.get('status')} err={payload.get('error')}"
            else:
                last_err = f"rc={proc.returncode} stderr={proc.stderr[:200]}"
            time.sleep(2.0 * (attempt + 1))
        raise RuntimeError(f"kice37 batch failed: {last_err}")
    finally:
        if schema_path and schema_path.exists():
            try:
                schema_path.unlink()
            except OSError:
                pass


def load_checkpoint() -> dict[str, dict[str, Any]]:
    done: dict[str, dict[str, Any]] = {}
    if not CHECKPOINT_PATH.exists():
        return done
    for ln in CHECKPOINT_PATH.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        try:
            row = json.loads(ln)
            if isinstance(row, dict) and row.get("id"):
                done[row["id"]] = row
        except json.JSONDecodeError:
            continue
    return done


def sync_all(done: dict[str, dict[str, Any]]) -> None:
    if not BACKUP_JSON_PATH.exists():
        shutil.copy2(KICE37_JSON_PATH, BACKUP_JSON_PATH)
        print(f"[SYNC] Created backup: {BACKUP_JSON_PATH}", flush=True)

    kice = json.loads(KICE37_JSON_PATH.read_text(encoding="utf-8"))
    img_to_visual: dict[str, dict[str, Any]] = {}
    updated = 0
    for x in kice:
        q = x["question"]
        if x["id"] in done:
            v = done[x["id"]]
            grade = str(v.get("visual_grade") or "NONE").upper()
            desc = "" if grade in ("C", "NONE") else str(v.get("visual_desc") or "").strip()
            q["visual_grade"] = grade
            q["figure_description"] = desc
            updated += 1
        elif not q.get("has_figure"):
            q["visual_grade"] = "NONE"
            q["figure_description"] = ""
        fname = Path(str(q.get("question_image") or "")).name
        if fname:
            img_to_visual[fname] = {
                "visual_grade": q.get("visual_grade", "NONE"),
                "figure_description": q.get("figure_description", ""),
            }

    KICE37_JSON_PATH.write_text(json.dumps(kice, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SYNC] Updated {updated} figure items in {KICE37_JSON_PATH}", flush=True)

    # Sync pilot_kice25.json
    if PILOT25_JSON_PATH.exists():
        p25 = json.loads(PILOT25_JSON_PATH.read_text(encoding="utf-8"))
        rows = p25.get("questions", p25) if isinstance(p25, dict) else p25
        if isinstance(rows, list):
            p_upd = 0
            for r in rows:
                fname = Path(str(r.get("image_path") or "")).name
                if fname in img_to_visual:
                    v = img_to_visual[fname]
                    r["visual_grade"] = v["visual_grade"]
                    r["figure_description"] = v["figure_description"]
                    p_upd += 1
            PILOT25_JSON_PATH.write_text(json.dumps(p25, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[SYNC] Updated {p_upd} items in {PILOT25_JSON_PATH}", flush=True)

    # Sync pilot_kice25.db (append [도식 묘사] if not already present)
    if PILOT25_DB_PATH.exists():
        con = sqlite3.connect(str(PILOT25_DB_PATH))
        cur = con.cursor()
        db_upd = 0
        for row_id, raw_text, img_path in cur.execute("SELECT id, raw_text, image_path FROM questions").fetchall():
            fname = Path(str(img_path or "")).name
            v = img_to_visual.get(fname)
            if not v or not v["figure_description"]:
                continue
            base = re.sub(r"\n*\[도식 묘사\][\s\S]*$", "", str(raw_text or "")).strip()
            new_text = f"{base}\n\n[도식 묘사]\n{v['figure_description']}"
            cur.execute(
                "UPDATE questions SET raw_text = ?, status = ? WHERE id = ?",
                (new_text, "visual_enriched_v1", row_id),
            )
            db_upd += 1
        con.commit()
        con.close()
        print(f"[SYNC] Updated {db_upd} rows in {PILOT25_DB_PATH}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich kice2028_37 visuals via agy Hydrogen Low")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--batch-size", type=int, default=5)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--apply-sync", action="store_true")
    args = parser.parse_args()

    kice = json.loads(KICE37_JSON_PATH.read_text(encoding="utf-8"))
    done = load_checkpoint()
    targets = [x for x in kice if (x.get("question") or {}).get("has_figure") and x["id"] not in done]

    if not targets:
        print(f"[DONE] All figure items already enriched ({len(done)} in checkpoint).", flush=True)
        if args.apply_sync:
            sync_all(done)
        return

    batches = [targets[i : i + args.batch_size] for i in range(0, len(targets), args.batch_size)]
    print(f"[START] kice37 visual enrichment: {len(targets)} items ({len(batches)} batches) | model='{args.model}'", flush=True)
    lock = threading.Lock()

    def _run(b_idx: int, batch: list[dict[str, Any]]) -> int:
        ids = [x["id"] for x in batch]
        try:
            items, elapsed = call_agy_batch(batch, args.model)
            valid = [it for it in items if isinstance(it, dict) and it.get("id") in ids]
            with lock:
                with CHECKPOINT_PATH.open("a", encoding="utf-8") as f:
                    for it in valid:
                        done[it["id"]] = it
                        f.write(json.dumps(it, ensure_ascii=False) + "\n")
            print(f"  [K{b_idx+1:02d}/{len(batches):02d}] ok={len(valid)}/{len(batch)} ({elapsed}s) | {ids[0]}..{ids[-1]}", flush=True)
            return len(valid)
        except Exception as e:
            print(f"  [K{b_idx+1:02d}/{len(batches):02d}] FAILED: {e}", flush=True)
            return 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(lambda p: _run(*p), enumerate(batches)))

    if args.apply_sync:
        sync_all(done)


if __name__ == "__main__":
    main()
