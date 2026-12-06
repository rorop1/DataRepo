"""Insert compact inline [fig1], [fig2], ... anchors into kice2028_37 stimuli/bogi/choices
and align figure_description per [figN] using `agy -p` (Gemini 4 Hydrogen Low).

- Targets all figure-bearing items (has_figure=True, 32 of 37) in v2_2_kice_2028_samples.json.
- Creates backup: v2_2_kice_2028_samples.pre_fig_anchor_backup.json
- Checkpoints to: fig_anchor_checkpoint.jsonl
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
PROCESSED_DIR = THIS_DIR.parent
IMAGES_DIR = PROCESSED_DIR / "images"

KICE37_JSON_PATH = THIS_DIR / "v2_2_kice_2028_samples.json"
BACKUP_JSON_PATH = THIS_DIR / "v2_2_kice_2028_samples.pre_fig_anchor_backup.json"
CHECKPOINT_PATH = THIS_DIR / "fig_anchor_checkpoint.jsonl"

DEFAULT_MODEL = "Gemini 4 Hydrogen (Low)"

ANCHOR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "stimuli", "bogi", "choices", "figure_description", "fig_count"],
                "properties": {
                    "id": {"type": "string"},
                    "stimuli": {
                        "type": "array",
                        "items": {"type": "object"},
                    },
                    "bogi": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "choices": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "figure_description": {"type": "string"},
                    "fig_count": {"type": "integer"},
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


def normalize_fig_tags(text: str) -> str:
    """Normalize accidental spaces like '[fig 1]' -> '[fig1]'."""
    return re.sub(r"\[fig\s+(\d+)\]", r"[fig\1]", text, flags=re.I)


def extract_fig_tags(obj: Any) -> list[str]:
    blob = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    tags = re.findall(r"\[fig\d+\]", blob)
    seen: list[str] = []
    for t in tags:
        if t not in seen:
            seen.append(t)
    return seen


def build_prompt(batch: list[dict[str, Any]]) -> str:
    entries: list[str] = []
    for x in batch:
        q = x["question"]
        img_abs = str((PROCESSED_DIR / q["question_image"]).resolve())
        entries.append(
            f"### 문항 `{x['id']}` (visual_grade={q.get('visual_grade')})\n"
            f"- PNG 경로 (반드시 read_file로 확인): `{img_abs}`\n"
            f"- 기존 stem: {q.get('stem', '')}\n"
            f"- 기존 stimuli: {json.dumps(q.get('stimuli', []), ensure_ascii=False)}\n"
            f"- 기존 bogi: {json.dumps(q.get('bogi', []), ensure_ascii=False)}\n"
            f"- 기존 choices: {json.dumps(q.get('choices', []), ensure_ascii=False)}\n"
            f"- 기존 figure_description:\n{q.get('figure_description', '')}"
        )

    return (
        "당신은 2028 수능 통합과학 평가원 예시문항 DB의 텍스트-시각자료 정합성을 정비하는 전문가입니다.\n"
        "아래 각 문항의 PNG를 **반드시 모두 `read_file`로 직접 확인**한 뒤, 다음 규칙에 따라 `[fig1]`, `[fig2]`, ... 앵커를 본문/선지에 삽입하고 `figure_description`을 각각 분리·매칭하세요.\n\n"
        "[핵심 규칙 — 반드시 준수]\n"
        "1. **태그 형식**: 공백 없이 `[fig1]`, `[fig2]`, `[fig3]` ... (읽기 순서대로 1부터 순번).\n"
        "2. **문항/선지 내 위치 삽입**:\n"
        "   - PNG에서 그림/그래프/도식/삽화가 놓인 **정확한 자리**에 `[fig1]`, `[fig2]` 등을 삽입하세요.\n"
        "   - 예1 (단일 그래프): `[탐구 결과]\\n[fig1]\\n이에 대한 설명으로...`\n"
        "   - 예2 (복수 자료 (가)/(나)): `(가) [fig1]\\n(나) [fig2]`\n"
        "   - 예3 (선지 ①~⑤가 각각 그림인 경우): 선지에도 `① [fig3]`, `② [fig4]`, ... 형태로 쪼개서 표시하세요.\n"
        "   - 기존 `stimuli`에 `kind: 'table'` 또는 `kind: 'dialogue'` 구조가 있으면 그 구조(`title`, `rows`, `lines`)는 유지하고, 그림이 표 셀 안에 있거나 별도 위치에 있으면 적절한 위치(해당 셀 또는 별도 `{\"kind\": \"passage\", \"text\": \"[fig1]\"}` 등)에 `[figN]`을 넣으세요. 기존 `kind: 'figure_description'` stimuli가 중복으로 있다면 `[fig1]` 앵커로 대체해도 됩니다.\n"
        "   - **기존 본문 텍스트, 마크다운 표, `<보기>`, 선지 텍스트는 임의로 삭제하거나 왜곡하지 마세요.**\n"
        "3. **`figure_description` 분리 서술**:\n"
        "   - 기존 `figure_description`의 정밀한 무스포일러 내용을 최대한 보존하되, 각 `[figN]`마다 줄바꿈으로 분리하여 반드시 `[fig1] ...\\n[fig2] ...` 형식으로 매칭 서술하세요.\n"
        "   - 예: `[fig1] (가) 원형 그래프: ㉠ 74%, ㉡ 24%, 기타 2%...\\n[fig2] (나) 스펙트럼 비교 그림: ...`\n"
        "4. **1:1 정합성 필수**:\n"
        "   - `stimuli` + `bogi` + `choices`에 등장한 모든 `[figN]` 집합과 `figure_description`의 `[figN]` 집합이 **정확히 1:1 일치**해야 합니다.\n"
        "   - `fig_count`는 사용된 `[figN]`의 총 개수입니다.\n\n"
        "---\n"
        + "\n\n".join(entries)
        + "\n---\n"
        "모든 PNG를 `read_file`로 확인한 뒤, 지정된 JSON 스키마(`{\"items\": [...]}`)만 순수 출력하세요."
    )


def call_agy_batch(batch: list[dict[str, Any]], model: str, timeout_s: int = 210) -> tuple[list[dict[str, Any]], float]:
    prompt = build_prompt(batch)
    sandbox = Path(tempfile.gettempdir()) / "agy_kice37_anchor_cwd"
    sandbox.mkdir(parents=True, exist_ok=True)
    schema_path: Path | None = None
    try:
        fd, tmp = tempfile.mkstemp(prefix="kice37_anchor_schema_", suffix=".json", dir=str(sandbox))
        os.close(fd)
        schema_path = Path(tmp)
        schema_path.write_text(json.dumps(ANCHOR_SCHEMA, ensure_ascii=False), encoding="utf-8")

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
                    last_err = f"JSON parse failed: {str(payload.get('response', ''))[:240]}"
                else:
                    last_err = f"status={payload.get('status')} err={payload.get('error')}"
            else:
                last_err = f"rc={proc.returncode} stderr={proc.stderr[:240]}"
            time.sleep(2.0 * (attempt + 1))
        raise RuntimeError(f"kice37 anchor batch failed: {last_err}")
    finally:
        if schema_path and schema_path.exists():
            try:
                schema_path.unlink()
            except OSError:
                pass


def sanitize_item_result(it: dict[str, Any]) -> dict[str, Any]:
    """Normalize any '[fig 1]' -> '[fig1]' across stimuli/bogi/choices/figure_description."""
    raw = json.dumps(it, ensure_ascii=False)
    raw = normalize_fig_tags(raw)
    return json.loads(raw)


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


def apply_sync(done: dict[str, dict[str, Any]]) -> None:
    if not BACKUP_JSON_PATH.exists():
        shutil.copy2(KICE37_JSON_PATH, BACKUP_JSON_PATH)
        print(f"[SYNC] Created backup: {BACKUP_JSON_PATH}", flush=True)

    kice = json.loads(KICE37_JSON_PATH.read_text(encoding="utf-8"))
    updated = 0
    mismatches = []
    for x in kice:
        if x["id"] not in done:
            continue
        r = sanitize_item_result(done[x["id"]])
        q = x["question"]
        q["stimuli"] = r["stimuli"]
        q["bogi"] = r["bogi"]
        q["choices"] = r["choices"]
        q["figure_description"] = r["figure_description"].strip()
        updated += 1

        body_tags = set(extract_fig_tags([q["stimuli"], q["bogi"], q["choices"]]))
        desc_tags = set(extract_fig_tags(q["figure_description"]))
        if not body_tags or body_tags != desc_tags:
            mismatches.append((x["id"], sorted(body_tags), sorted(desc_tags)))

    KICE37_JSON_PATH.write_text(json.dumps(kice, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SYNC] Updated {updated} items in {KICE37_JSON_PATH}", flush=True)
    if mismatches:
        print(f"[WARN] Tag mismatches ({len(mismatches)}):", flush=True)
        for mid, bt, dt in mismatches:
            print(f"  - {mid}: body={bt} vs desc={dt}", flush=True)
    else:
        print("[OK] All updated items have 1:1 matching [figN] tags between text and figure_description!", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Anchor [fig1]/[fig2] tags in kice2028_37 via agy Hydrogen Low")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--apply-sync", action="store_true")
    parser.add_argument("--only-ids", nargs="*", help="Optional subset of item IDs to re-run")
    args = parser.parse_args()

    kice = json.loads(KICE37_JSON_PATH.read_text(encoding="utf-8"))
    done = load_checkpoint()
    if args.only_ids:
        only_set = set(args.only_ids)
        targets = [x for x in kice if x["id"] in only_set]
    else:
        targets = [x for x in kice if (x.get("question") or {}).get("has_figure") and x["id"] not in done]

    if not targets:
        print(f"[DONE] All figure items already anchored ({len(done)} in checkpoint).", flush=True)
        if args.apply_sync:
            apply_sync(done)
        return

    batches = [targets[i : i + args.batch_size] for i in range(0, len(targets), args.batch_size)]
    print(
        f"[START] kice37 fig-anchoring: {len(targets)} items ({len(batches)} batches) | model='{args.model}' | workers={args.workers}",
        flush=True,
    )
    lock = threading.Lock()

    def _run(b_idx: int, batch: list[dict[str, Any]]) -> int:
        ids = [x["id"] for x in batch]
        try:
            items, elapsed = call_agy_batch(batch, args.model)
            valid = [sanitize_item_result(it) for it in items if isinstance(it, dict) and it.get("id") in ids]
            with lock:
                with CHECKPOINT_PATH.open("a", encoding="utf-8") as f:
                    for it in valid:
                        done[it["id"]] = it
                        f.write(json.dumps(it, ensure_ascii=False) + "\n")
            print(
                f"  [B{b_idx+1:02d}/{len(batches):02d}] ok={len(valid)}/{len(batch)} ({elapsed}s) | {ids[0]}..{ids[-1]}",
                flush=True,
            )
            return len(valid)
        except Exception as e:
            print(f"  [B{b_idx+1:02d}/{len(batches):02d}] FAILED: {e}", flush=True)
            return 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(lambda p: _run(*p), enumerate(batches)))

    if args.apply_sync:
        apply_sync(done)


if __name__ == "__main__":
    main()
