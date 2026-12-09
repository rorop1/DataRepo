"""50-item stratified dryrun comparing Proposal 2 enhancement methods:
  - Method 1 (m1): List-First 4-area scan + Python dedup counts + nonlinear diminishing scale (10D)
  - Method 2 (m2): List-First + masking_mode (none/matching/open/hybrid) + puzzle_tier (L0~L3)
                   + unk_diversity_norm + matching_strength (12D)

Uses barelm CLI (gemini-4-hydrogen-low).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sqlite3
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path

V2_DIR = Path(__file__).resolve().parent
VECTORS_DIR = V2_DIR.parent
UNIFIED_DB = VECTORS_DIR / "unified_287.db"

VALID_PATTERNS = {"concept", "data_trend", "quant_calc", "inquiry_control"}
VALID_MODES = {"none", "matching", "open", "hybrid"}

# Curated kice2028_37 items (15 items covering diverse patterns & prior edge cases)
CURATED_KICE_IDS = [
    "kice-2028-draft-01",
    "kice-2028-draft-03",
    "kice-2028-draft-06",
    "kice-2028-draft-07",
    "kice-2028-draft-12",
    "kice-2028-sample-02",
    "kice-2028-sample-04",
    "kice-2028-sample-10",
    "kice-2028-sample-12",
    "kice-2028-sample-14",
    "kice-2028-sample-15",
    "kice-2028-sample-16",
    "kice-2028-sample-17",
    "kice-2028-sample-23",
    "kice-2028-sample-24",
]

COMMON_HEADER = """당신은 한국 2022 개정 교육과정 통합과학 수능·학평 문항 분석 전문가입니다.
아래 통합과학 문항들(발문·제시자료·도식묘사·보기·선지·출제의도·해설)을 읽고, 실제 풀이 메커니즘과 **진짜 은닉(마스킹/미지 대상) 목록**을 엄격하게 추출하세요.

[공통 1: 주 풀이유형 primary_pattern_4way — 반드시 아래 4개 중 1개만 선택]
- "concept": 교과 개념 확인·분류·비교·원리 적용이 핵심 (자료가 있어도 단순 예시/시각화 수준)
- "data_trend": 표·그래프·모식도·지문 자료에서 값의 증감, 대소 비교, 경향성, 정체/순서 추론이 핵심
- "quant_calc": 단순 숫자 읽기가 아니라 사칙연산·비율·공식 대입·수치 계산이 정답 도출의 핵심
- "inquiry_control": 가설 검증·대조군·조작/통제변인·실험 설계 타당성·측정 방법 판단이 핵심

[공통 2: 복합자료 통합 solve_multi_synthesis (0 또는 1)]
- 2개 이상의 독립 자료((가)/(나), 표+그래프, 그림+제시문 등)를 서로 교차 연결·통합해야만 선지 판단이 가능하면 1, 아니면 0.

[공통 3: List-First 4영역 스캔 규칙 — 숫자를 세지 말고 실제 은닉 항목 목록만 정확히 추출!]
반드시 다음 4영역을 순서대로 모두 확인하세요:
  (1) 발문·지문 속 빈칸/미지 대상  (2) 표·그래프 속 빈칸·미지수·가려진 축/곡선
  (3) 도식·이온모형 속 미지 기호(▲, ●, ■, ○, △, □ 등)  (4) 보기·해설에서 정체/값을 추론하는 대상

**단순 라벨 제외 절대 원칙:**
- 이미 정체가 공개되어 단순히 지칭만 하는 이름표("물체 A, B", "지점 A, B", "실험 (가), (나)", "학생 A, B, C", 단순 시각 표기 "t₁, t₂")는 **절대 넣지 마세요**.
- 단, `t₁, t₂`라도 그 수치/대소/순서를 미지수로 구해야 하면 포함하세요.
- 각 은닉 항목은 아래 4종 중 가장 적합한 **단 1개 종류에만** 넣으세요(중복 배정 금지):
  1. entity (개체 정체 은닉 — "이게 무엇인가?"): 미지 원소(X/Y/Z), 미지 물질(A/B/C), 도식 속 미지 이온/입자(▲, ●, ■), 미지 생물종·권역·천체 등
  2. value (수치·빈칸 마스킹 — "얼마인가?"): 표·식·그래프에서 가려진 숫자·물리량·계수·비율·색깔 빈칸(㉠, ㉡, a, b, x, y, ? 등)
  3. axis_cond (축·조건·시기 마스킹 — "어느 조건/축/시기인가?"): 그래프 축/곡선(Ⅰ, Ⅱ, Ⅲ), 순서 없이 제시된 실험 조건·시기·지질시대((가)/(나)) 매칭
  4. relation (가설·관계·과정 마스킹 — "어떤 관계/과정/결론인가?"): 가려진 가설 ㉠, 화살표 이동/상호작용 과정(㉠~㉢), 반응 결과/결론 빈칸
"""

PROMPT_M1 = COMMON_HEADER + """
[출력 형식 — 방안 1 (List-First)]
반드시 아래 스키마의 순수 JSON 배열만 출력하세요(마크다운 코드블록, 부가 설명 금지):
[
  {
    "id": "문항ID",
    "primary_pattern_4way": "concept|data_trend|quant_calc|inquiry_control",
    "solve_multi_synthesis": 0 또는 1,
    "unk_details": {
      "entity": [],
      "value": [],
      "axis_cond": [],
      "relation": []
    },
    "reason": "판정 근거 40자 내외 1문장"
  }
]

[분석 대상 문항]
"""

PROMPT_M2 = COMMON_HEADER + """
[방안 2 추가 라벨: masking_mode — 반드시 아래 4개 중 1개만 선택]
- "none": 4종 은닉 항목이 모두 비어 있는 공개형 문항
- "matching": 후보군을 주고 "순서 없이" 짝짓는 매칭 중심 문항 (예: A~C는 기권·수권·지권 중 하나, 그래프 Ⅰ~Ⅲ 매칭)
- "open": 후보군 매칭 없이 빈칸 수치·개념·가설·결과를 직접 역추론/계산하는 개방형 문항
- "hybrid": 후보군 매칭과 개방형 빈칸/수치 역추론이 함께 결합된 복합 연쇄 문항 (예: 원소 X~Z 매칭 + 미지수 a 계산)

[출력 형식 — 방안 2 (List-First + 제약 구조)]
반드시 아래 스키마의 순수 JSON 배열만 출력하세요(마크다운 코드블록, 부가 설명 금지):
[
  {
    "id": "문항ID",
    "primary_pattern_4way": "concept|data_trend|quant_calc|inquiry_control",
    "solve_multi_synthesis": 0 또는 1,
    "masking_mode": "none|matching|open|hybrid",
    "unk_details": {
      "entity": [],
      "value": [],
      "axis_cond": [],
      "relation": []
    },
    "reason": "판정 근거 40자 내외 1문장"
  }
]

[분석 대상 문항]
"""


def nonlinear_scale(cnt: int) -> float:
    if cnt <= 0:
        return 0.0
    if cnt == 1:
        return 0.50
    if cnt == 2:
        return 0.80
    return 1.00


def derive_puzzle_tier(counts: dict[str, int], mode: str) -> str:
    total = sum(counts.values())
    active_kinds = sum(1 for v in counts.values() if v > 0)
    if total == 0:
        return "L0_공개"
    if active_kinds >= 2 or mode == "hybrid":
        return "L3_복합연쇄"
    if total >= 3 or mode == "matching":
        return "L2_다중매칭"
    return "L1_단일은닉"


def dedup_list(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in raw:
        s = str(item).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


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

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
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


def load_stratified_50(seed: int = 42) -> list[dict]:
    con = sqlite3.connect(f"file:{UNIFIED_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    all_rows = [
        dict(r)
        for r in con.execute(
            "SELECT id, dataset, primary_standard, standard_domain_name, question_json, intent, explanation, answer_json FROM v_items_full ORDER BY id"
        ).fetchall()
    ]
    con.close()

    by_id = {r["id"]: r for r in all_rows}
    selected = [by_id[qid] for qid in CURATED_KICE_IDS if qid in by_id]

    # Stratify 35 items from mocks2022_250 by standard_domain_name
    rng = random.Random(seed)
    mocks = [r for r in all_rows if r["dataset"] == "mocks2022_250"]
    by_dom: dict[str, list[dict]] = defaultdict(list)
    for r in mocks:
        by_dom[r["standard_domain_name"] or "기타"].append(r)

    target_mocks = 50 - len(selected)
    doms = sorted(by_dom.keys())
    for d in doms:
        rng.shuffle(by_dom[d])

    picked_mocks: list[dict] = []
    idx = 0
    while len(picked_mocks) < target_mocks:
        d = doms[idx % len(doms)]
        if by_dom[d]:
            picked_mocks.append(by_dom[d].pop())
        idx += 1

    picked_mocks.sort(key=lambda r: r["id"])
    return selected + picked_mocks


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--method", required=True, choices=["m1", "m2"])
    parser.add_argument("--model", default="gemini-4-hydrogen-low")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    out_path = V2_DIR / args.out
    items = load_stratified_50(seed=42)
    prompt_header = PROMPT_M1 if args.method == "m1" else PROMPT_M2
    req_keys = (
        {"id", "primary_pattern_4way", "solve_multi_synthesis", "unk_details"}
        if args.method == "m1"
        else {"id", "primary_pattern_4way", "solve_multi_synthesis", "masking_mode", "unk_details"}
    )

    print(
        f"[{args.method}] Loaded {len(items)} stratified items (15 kice + 35 mocks, model={args.model})",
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
                    if args.method == "m2":
                        mode = str(rec["masking_mode"]).strip()
                        if mode not in VALID_MODES:
                            raise ValueError(f"Invalid masking_mode '{mode}' in {rec.get('id')}")
                    if not isinstance(rec["unk_details"], dict):
                        raise ValueError(f"unk_details not dict in {rec.get('id')}")
                break
            except Exception as e:
                last_err = e
                parsed = None
                print(f"  [{args.method}] Batch {i//args.batch_size + 1} attempt {attempt} failed: {e}", flush=True)
        if parsed is None:
            raise RuntimeError(f"[{args.method}] Batch {i//args.batch_size + 1} failed after retries: {last_err}")

        by_id = {str(x["id"]): x for x in parsed}
        for row in batch:
            qid = row["id"]
            rec = by_id[qid]
            det_raw = rec["unk_details"]
            details = {
                "entity": dedup_list(det_raw.get("entity")),
                "value": dedup_list(det_raw.get("value")),
                "axis_cond": dedup_list(det_raw.get("axis_cond")),
                "relation": dedup_list(det_raw.get("relation")),
            }
            counts = {k: len(v) for k, v in details.items()}
            feats = {
                "unk_entity_nl": nonlinear_scale(counts["entity"]),
                "unk_value_nl": nonlinear_scale(counts["value"]),
                "unk_axis_cond_nl": nonlinear_scale(counts["axis_cond"]),
                "unk_relation_nl": nonlinear_scale(counts["relation"]),
            }

            clean = {
                "id": qid,
                "dataset": row["dataset"],
                "primary_pattern_4way": str(rec["primary_pattern_4way"]).strip(),
                "solve_multi_synthesis": int(bool(rec["solve_multi_synthesis"])),
                "unk_entity_cnt": counts["entity"],
                "unk_value_cnt": counts["value"],
                "unk_axis_cond_cnt": counts["axis_cond"],
                "unk_relation_cnt": counts["relation"],
                "unk_details": details,
                "features": feats,
                "reason": str(rec.get("reason", "")).strip(),
            }
            if args.method == "m2":
                mode = str(rec["masking_mode"]).strip()
                # Consistency guard: if total==0, force mode="none"
                if sum(counts.values()) == 0:
                    mode = "none"
                elif mode == "none":
                    mode = "open"
                active_kinds = sum(1 for v in counts.values() if v > 0)
                match_strength = 0.0 if mode in ("none", "open") else (0.5 if mode == "matching" else 1.0)
                clean["masking_mode"] = mode
                clean["puzzle_tier"] = derive_puzzle_tier(counts, mode)
                clean["features"]["unk_diversity_norm"] = active_kinds / 4.0
                clean["features"]["matching_strength"] = match_strength
            results.append(clean)

        dt = time.perf_counter() - t0
        print(
            f"  [{args.method}] Batch {i//args.batch_size + 1}/{total_batches} done ({len(batch)} items, {dt:.1f}s)",
            flush=True,
        )

    with out_path.open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"[{args.method}] Wrote {len(results)} records to {out_path}", flush=True)


if __name__ == "__main__":
    main()
