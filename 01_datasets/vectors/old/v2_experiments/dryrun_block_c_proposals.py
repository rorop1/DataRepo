"""Dryrun script comparing Block C Proposal 1 (8D compact) and Proposal 2 (10D 4-kind breakdown)
using barelm CLI (gemini-4-hydrogen-low).

Usage:
  python dryrun_block_c_proposals.py --mode p1 --dataset kice2028_37 --out dryrun_p1_37.jsonl
  python dryrun_block_c_proposals.py --mode p2 --dataset kice2028_37 --out dryrun_p2_37.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

V2_DIR = Path(__file__).resolve().parent
VECTORS_DIR = V2_DIR.parent
UNIFIED_DB = VECTORS_DIR / "unified_287.db"

COMMON_RULES = """당신은 한국 2022 개정 교육과정 통합과학 수능·학평 문항 분석 전문가입니다.
아래 통합과학 문항들(발문·제시자료·도식묘사·보기·선지·출제의도·해설)을 읽고, 각 문항의 실제 풀이 메커니즘과 **진짜 은닉(마스킹/미지 대상)**을 엄격하게 판정하세요.

[공통 1: 주 풀이유형 primary_pattern_4way — 반드시 아래 4개 중 1개만 선택]
- "concept": 교과 개념 확인·분류·비교·원리 적용이 핵심인 문항 (자료가 있어도 단순 예시/시각화 수준)
- "data_trend": 표·그래프·모식도·지문 자료에서 값의 증감, 대소 비교, 경향성, 정체/순서 추론이 핵심인 문항 (복잡한 계산·실험설계 아님)
- "quant_calc": 단순 숫자 읽기가 아니라 사칙연산·비율·공식 대입·수치 계산이 정답 도출의 핵심인 문항
- "inquiry_control": 가설 검증·대조군·조작/통제변인·실험 설계 타당성·측정 방법 판단이 핵심인 문항

[공통 2: 복합자료 통합 solve_multi_synthesis (0 또는 1)]
- 2개 이상의 독립 자료((가)/(나), 표+그래프, 그림+제시문 등)를 서로 교차 연결·통합해야만 선지 판단이 가능하면 1.
- 단일 자료거나, 자료가 여러 개여도 각각 따로 보고 풀리면 0.

[공통 3: 마스킹/미지 대상 카운트 절대 원칙 — 단순 라벨 제외!]
- 단순히 대상을 부르거나 구별하기 위해 붙인 이름표(이미 정체가 공개된 "물체 A, B", "실험 (가), (나)", "지점 A, B", "구간 Ⅰ, Ⅱ", "학생 A, B, C")는 **절대 카운트하지 마세요 (0)**.
- 오직 출제자가 **정체·수치·조건·관계를 일부러 가려놓아서, 수험생이 자료와 개념으로 역추론·매칭해야 하는 진짜 미지/마스킹 항목만** 세세요.
- 예시(카운트 0): "그림은 질량이 2kg인 물체 A와 3kg인 물체 B의 운동을 나타낸 것이다" → A, B는 단순 이름표이므로 0.
- 예시(카운트 > 0): "표는 임의의 원소 X, Y, Z의 전자 수와 ㉠을 나타낸 것이다(단, X~Z는 O, Na, Mg 중 하나)" → 정체 숨긴 원소 3개 + 빈칸 ㉠ 1개.
"""

PROMPT_P1 = COMMON_RULES + """
[제안 1 카운트 항목 (정수 >= 0)]
1. masking_cnt: 표·그래프·식·지문·모식도에서 수치·조건·축·가설·과정 등을 의도적으로 가린 마스킹 슬롯의 개수 (예: 빈칸 ㉠, ㉡, 미지수 a, b, 가려진 축/곡선 Ⅰ·Ⅱ, 빈칸 가설 등).
2. unknown_entity_cnt: 정체를 숨겨놓아 자료로 역추론해야 하는 독립 미지 개체(미지 원소 X/Y/Z, 미지 물질 A/B, 미지 이온, 미지 생물종/지질시대/권역 등)의 개수.
   * 주의: 개체 정체 은닉(X, Y, Z)은 unknown_entity_cnt에만 세고 masking_cnt에 중복 합산하지 마세요.
3. masked_items: masking_cnt에 센 실제 항목 이름 배열 (없으면 []).
4. unknown_entities: unknown_entity_cnt에 센 실제 항목 이름 배열 (없으면 []).
5. reason: 판정 근거를 40자 내외 한 문장으로 작성.

[출력 형식]
반드시 아래 스키마의 순수 JSON 배열만 출력하세요(마크다운 코드블록, 부가 설명 금지):
[
  {
    "id": "문항ID",
    "primary_pattern_4way": "concept|data_trend|quant_calc|inquiry_control",
    "solve_multi_synthesis": 0 또는 1,
    "masking_cnt": 0,
    "unknown_entity_cnt": 0,
    "masked_items": [],
    "unknown_entities": [],
    "reason": "한 줄 근거"
  }
]

[분석 대상 문항]
"""

PROMPT_P2 = COMMON_RULES + """
[제안 2 종류별 4분해 카운트 항목 (각각 정수 >= 0, 중복 카운트 금지 — 각 은닉 항목은 가장 적합한 1개 종류에만 배정)]
1. unk_entity_cnt (개체 정체 은닉 — "이게 무엇인가?"): 정체를 숨겨 역추론해야 하는 미지 원소(X/Y/Z), 미지 물질(A/B/C), 이온, 생물종, 권역, 입자, 천체 등.
2. unk_value_cnt (수치·빈칸 마스킹 — "얼마인가?"): 표·식·그래프에서 가려진 숫자·물리량·계수·비율 빈칸(㉠, ㉡, a, b, x, y, ? 등).
3. unk_axis_cond_cnt (축·조건·시기 마스킹 — "어느 조건/축/시기인가?"): 그래프 축/곡선 Ⅰ·Ⅱ가 무엇인지 숨김, 실험 조건 (가)/(나)나 엘니뇨·라니냐/지질시대 시기를 순서 없이 제시해 매칭해야 함.
4. unk_relation_cnt (가설·관계·과정 마스킹 — "어떤 관계/과정/결론인가?"): 빈칸 가설 ㉠, 화살표 상호작용·이동 과정 A/B, 반응 결과/결론을 가려놓아 추론해야 함.
5. unk_details: 각 종류별로 실제 카운트한 항목 이름 배열 {"entity": [], "value": [], "axis_cond": [], "relation": []}.
6. reason: 판정 근거를 40자 내외 한 문장으로 작성.

[출력 형식]
반드시 아래 스키마의 순수 JSON 배열만 출력하세요(마크다운 코드블록, 부가 설명 금지):
[
  {
    "id": "문항ID",
    "primary_pattern_4way": "concept|data_trend|quant_calc|inquiry_control",
    "solve_multi_synthesis": 0 또는 1,
    "unk_entity_cnt": 0,
    "unk_value_cnt": 0,
    "unk_axis_cond_cnt": 0,
    "unk_relation_cnt": 0,
    "unk_details": {"entity": [], "value": [], "axis_cond": [], "relation": []},
    "reason": "한 줄 근거"
  }
]

[분석 대상 문항]
"""

VALID_PATTERNS = {"concept", "data_trend", "quant_calc", "inquiry_control"}


def format_item_for_prompt(row: dict) -> str:
    q = json.loads(row["question_json"]) if row["question_json"] else {}
    parts = [f"### ID: {row['id']} (성취기준: {row['primary_standard']})"]
    if q.get("stem"):
        parts.append(f"- 발문: {q['stem']}")
    if q.get("stimuli"):
        stim = q["stimuli"]
        if isinstance(stim, (dict, list)):
            stim = json.dumps(stim, ensure_ascii=False)
        parts.append(f"- 제시자료: {str(stim)[:750]}")
    if q.get("figure_description"):
        fd = q["figure_description"]
        if isinstance(fd, (dict, list)):
            fd = json.dumps(fd, ensure_ascii=False)
        parts.append(f"- 도식묘사: {str(fd)[:650]}")
    if q.get("bogi"):
        bogi = q["bogi"]
        if isinstance(bogi, (dict, list)):
            bogi = json.dumps(bogi, ensure_ascii=False)
        parts.append(f"- 보기: {str(bogi)[:400]}")
    if q.get("choices"):
        parts.append(f"- 선지: {json.dumps(q['choices'], ensure_ascii=False)[:300]}")
    if row.get("intent"):
        parts.append(f"- 출제의도: {str(row['intent'])[:250]}")
    if row.get("explanation"):
        parts.append(f"- 해설: {str(row['explanation'])[:450]}")
    return "\n".join(parts)


def extract_json_array(text: str) -> list[dict]:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"No JSON array found in output:\n{text[:400]}")
    return json.loads(text[start : end + 1])


def call_barelm(prompt: str, model: str) -> str:
    profile = str(Path.home() / ".agy_barelm_profile")
    env = os.environ.copy()
    env["USERPROFILE"] = profile
    env["HOME"] = profile

    with tempfile.TemporaryDirectory() as tmpdir:
        proc = subprocess.run(
            [
                "agy",
                "--agent",
                "barelm",
                "--model",
                model,
                "--disable-slash-commands",
                "-p",
                prompt,
            ],
            cwd=tmpdir,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            shell=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"barelm exited {proc.returncode}: stderr={proc.stderr[:400]} stdout={proc.stdout[:400]}"
            )
        return proc.stdout


def load_items(dataset: str) -> list[dict]:
    con = sqlite3.connect(f"file:{UNIFIED_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    if dataset == "all":
        rows = con.execute(
            "SELECT id, dataset, primary_standard, question_json, intent, explanation, answer_json FROM v_items_full ORDER BY id"
        ).fetchall()
    else:
        rows = con.execute(
            "SELECT id, dataset, primary_standard, question_json, intent, explanation, answer_json FROM v_items_full WHERE dataset = ? ORDER BY id",
            (dataset,),
        ).fetchall()
    con.close()
    return [dict(r) for r in rows]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=["p1", "p2"])
    parser.add_argument("--dataset", default="kice2028_37", choices=["kice2028_37", "mocks2022_250", "all"])
    parser.add_argument("--model", default="gemini-4-hydrogen-low")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    out_path = V2_DIR / args.out
    items = load_items(args.dataset)
    prompt_header = PROMPT_P1 if args.mode == "p1" else PROMPT_P2
    req_keys = (
        {"id", "primary_pattern_4way", "solve_multi_synthesis", "masking_cnt", "unknown_entity_cnt"}
        if args.mode == "p1"
        else {
            "id",
            "primary_pattern_4way",
            "solve_multi_synthesis",
            "unk_entity_cnt",
            "unk_value_cnt",
            "unk_axis_cond_cnt",
            "unk_relation_cnt",
        }
    )

    print(
        f"[{args.mode}] Loaded {len(items)} items (dataset={args.dataset}, model={args.model}, batch_size={args.batch_size})",
        flush=True,
    )

    results: list[dict] = []
    total_batches = (len(items) + args.batch_size - 1) // args.batch_size
    for i in range(0, len(items), args.batch_size):
        batch = items[i : i + args.batch_size]
        expected_ids = [b["id"] for b in batch]
        prompt = prompt_header + "\n\n".join(format_item_for_prompt(b) for b in batch)

        t0 = time.perf_counter()
        parsed = None
        last_err = None
        for attempt in range(1, 4):
            try:
                raw_out = call_barelm(prompt, args.model)
                parsed = extract_json_array(raw_out)
                got_ids = [str(x.get("id", "")) for x in parsed]
                if set(got_ids) != set(expected_ids):
                    raise ValueError(f"ID mismatch: expected={expected_ids}, got={got_ids}")
                for rec in parsed:
                    missing = req_keys - set(rec.keys())
                    if missing:
                        raise ValueError(f"Missing keys {missing} in {rec.get('id')}")
                    pat = str(rec["primary_pattern_4way"]).strip()
                    if pat not in VALID_PATTERNS:
                        raise ValueError(f"Invalid pattern '{pat}' in {rec.get('id')}")
                break
            except Exception as e:
                last_err = e
                parsed = None
                print(f"  [{args.mode}] Batch {i//args.batch_size + 1} attempt {attempt} failed: {e}", flush=True)
        if parsed is None:
            raise RuntimeError(f"[{args.mode}] Batch {i//args.batch_size + 1} failed after retries: {last_err}")

        by_id = {str(x["id"]): x for x in parsed}
        for qid in expected_ids:
            rec = by_id[qid]
            if args.mode == "p1":
                clean = {
                    "id": qid,
                    "primary_pattern_4way": str(rec["primary_pattern_4way"]).strip(),
                    "solve_multi_synthesis": int(bool(rec["solve_multi_synthesis"])),
                    "masking_cnt": max(0, int(rec["masking_cnt"])),
                    "unknown_entity_cnt": max(0, int(rec["unknown_entity_cnt"])),
                    "masked_items": list(rec.get("masked_items") or []),
                    "unknown_entities": list(rec.get("unknown_entities") or []),
                    "reason": str(rec.get("reason", "")).strip(),
                }
            else:
                details = rec.get("unk_details") if isinstance(rec.get("unk_details"), dict) else {}
                clean = {
                    "id": qid,
                    "primary_pattern_4way": str(rec["primary_pattern_4way"]).strip(),
                    "solve_multi_synthesis": int(bool(rec["solve_multi_synthesis"])),
                    "unk_entity_cnt": max(0, int(rec["unk_entity_cnt"])),
                    "unk_value_cnt": max(0, int(rec["unk_value_cnt"])),
                    "unk_axis_cond_cnt": max(0, int(rec["unk_axis_cond_cnt"])),
                    "unk_relation_cnt": max(0, int(rec["unk_relation_cnt"])),
                    "unk_details": {
                        "entity": list(details.get("entity") or []),
                        "value": list(details.get("value") or []),
                        "axis_cond": list(details.get("axis_cond") or []),
                        "relation": list(details.get("relation") or []),
                    },
                    "reason": str(rec.get("reason", "")).strip(),
                }
            results.append(clean)
        dt = time.perf_counter() - t0
        print(
            f"  [{args.mode}] Batch {i//args.batch_size + 1}/{total_batches} done ({len(batch)} items, {dt:.1f}s)",
            flush=True,
        )

    with out_path.open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"[{args.mode}] Wrote {len(results)} records to {out_path}", flush=True)


if __name__ == "__main__":
    main()
