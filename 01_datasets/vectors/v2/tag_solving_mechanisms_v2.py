"""v2 Block C (Solving Mechanism + Reasoning Depth + Choice Demand + List-First Unknown/Masking)
batch tagger using barelm CLI (gemini-4-hydrogen-low).

Incorporates all 4 Method-2 vulnerability fixes + Direction A (`reasoning_hops`, `demand_quant_compare`, `demand_causal_predict`):
  1. Expanded prompt field limits (no mid-table / mid-diagram truncation).
  2. Strict per-item splitting rule for `unk_details` (no grouping like "Ⅰ/Ⅱ" or "X~Z").
  3. `unk_details` generated BEFORE `masking_mode` + strict `(total == 0) == (masking_mode == "none")` check.
  4. Polished `derive_puzzle_tier`: `L2_다중은닉` and `total == 1 -> L1_단일은닉`.
  5. Added `reasoning_hops` (1/2/3), `demand_quant_compare` (0/1), `demand_causal_predict` (0/1).
     `ㄱㄴㄷ` 3 statements and `학생 A/B/C` 3 utterances are treated identically for choice demand.
  6. Consideration 1: `reasoning_hops` 3-way one-hot (3D), `demand_*` (2D), and `unk_*_nl` (4D) each carry 1/sqrt(2) damping for Block C 14D vector.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sqlite3
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from barelm import BareLM, call_barelm_json as _barelm_ask_json

V2_DIR = Path(__file__).resolve().parent
VECTORS_DIR = V2_DIR.parent
UNIFIED_DB = VECTORS_DIR / "unified_287.db"

VALID_PATTERNS = {"concept", "data_trend", "quant_calc", "inquiry_control"}
VALID_MODES = {"none", "matching", "open", "hybrid"}
VALID_HOPS = {1, 2, 3}
DAMP_FACTOR = 1.0 / math.sqrt(2.0)

PROMPT_V2 = """당신은 한국 2022 개정 교육과정 통합과학 수능·학평 문항 분석 전문가입니다.
아래 통합과학 문항들(발문·제시자료·도식묘사·보기·선지·출제의도·해설)을 읽고, 실제 풀이 메커니즘·추론 깊이·선지 요구 사고·은닉 목록·제약 구조를 추출하세요.

[기준 1: 주 풀이유형 primary_pattern_4way — 아래 4개 중 1개 선택]
- "concept": 교과 개념·원리·성질의 확인, 분류, 사례 적용이 풀이의 핵심
- "data_trend": 표·그래프·모식도·지문 자료에서 값의 증감, 대소·간격 변화, 경향성, 조건·순서 추론이 풀이의 핵심
- "quant_calc": 사칙연산·비율·공식 대입·방정식 계산으로 수치나 대상을 역산하는 것이 풀이의 핵심
- "inquiry_control": 가설 검증, 대조군 설정, 조작·통제변인 판단, 실험 설계·측정 타당성 평가가 풀이의 핵심
* 두 유형이 섞여 있으면 정답 도출의 병목이 되는 핵심 사고 1개를 선택하세요.

[기준 2: 복합자료 통합 solve_multi_synthesis (0 또는 1)]
- 서로 다른 정보를 담은 2개 이상의 독립 자료를 교차 연결해야 선지 판단이 가능하면 1, 단일 자료나 설명만으로 판단 가능하면 0.

[기준 3: 추론 연쇄 깊이 reasoning_hops — 1, 2, 3 중 정수 1개 선택]
- 1: 자료의 정보나 교과 개념을 직접 확인·대조하는 1단계 풀이
- 2: 자료 해석 → 원리 연결, 또는 1회 변환·매칭을 거쳐 선지를 판단하는 2단계 풀이
- 3: 복수 조건을 연쇄적으로 엮는 다단계 역추론, 매칭+계산 결합, 연립 계산이 필요한 3단계 이상 풀이
* 은닉 여부와 독립적으로 실제 풀이 단계 수만 기준으로 판단하세요.

[기준 4: 선지 요구 사고 — 각각 0 또는 1]
* 판정 범위: <보기> 진술, 학생 대화 발화, 5지선다 발문·선지 전체를 동일하게 검토하세요.
- demand_quant_compare (0/1): 두 대상·시점·조건 간의 대소(크다/작다/많다/적다/같다/최대/최소), 비율, 순서, 구체적 수치·간격 판별을 요구하면 1, 아니면 0.
- demand_causal_predict (0/1): 원인-결과 논증(~로 인해/~때문에 ~가 일어난다) 또는 조건 변화에 따른 결과 변화 예측(~가 변하면 ~할 것이다)을 요구하면 1, 아니면 0.

[기준 5: List-First 은닉 항목 추출 unk_details]
발문·지문·표·그래프·도식·보기·해설 전체를 스캔하여, **풀이 전에는 알 수 없고 풀이를 통해 정체·값·조건·내용을 특정해야 하는 미지 항목**만 추출하세요.
- 지문·표·도식에 정체나 내용이 이미 명시되어 지칭·연결 용도로만 쓰이는 기호는 제외합니다.
- 실제 은닉 항목 1개당 배열 원소 1개씩 개별 분리하여 넣고(예: ["X", "Y", "Z"], ["Ⅰ", "Ⅱ"]), 동일한 빈칸을 가리키는 기호가 여럿이면 대표 기호 1개만 넣습니다.
- 각 항목은 아래 4종 중 가장 적합한 단 1개 종류에만 배정합니다:
  1. entity (개체·개념 정체 — "무엇인가?"): 정체가 가려진 물질·원소·입자·이온·생물종·권역·천체·장치·교과 용어 빈칸
  2. value (수치·정량값 — "얼마인가?"): 표·식·그래프에서 가려진 숫자·물리량·계수·비율·측정값 빈칸
  3. axis_cond (축·조건·시기 — "어느 조건/축/시기인가?"): 가려진 그래프 축·곡선, 순서 없이 제시된 실험 조건·시기·지질시대
  4. relation (가설·과정·결론 — "어떤 관계/과정/결과인가?"): 가려진 가설, 내용이 가려진 이동·상호작용·변환 과정, 실험·반응의 정성적 결과(색 변화·반응 여부·결론) 빈칸

[기준 6: masking_mode — unk_details를 먼저 완성한 뒤 아래 4개 중 1개 선택]
- "none": unk_details의 4개 배열이 모두 비어 있을 때만 선택 (4개 배열이 모두 비어 있으면 반드시 "none")
- "matching": 제시된 유한 후보군과 미지 항목을 짝짓는 매칭이 중심일 때
- "open": 정해진 후보군 짝짓기 없이 빈칸의 수치·정체·가설·결과를 직접 역추론하거나 계산할 때
- "hybrid": 후보군 짝짓기(matching)와 개방형 역추론(open)이 함께 결합되어 있을 때

[출력 형식]
반드시 아래 키 순서와 스키마의 순수 JSON 배열만 출력하세요(마크다운 코드블록, 부가 설명 금지):
[
  {
    "id": "문항ID",
    "primary_pattern_4way": "concept|data_trend|quant_calc|inquiry_control",
    "solve_multi_synthesis": 0 또는 1,
    "reasoning_hops": 1 또는 2 또는 3,
    "demand_quant_compare": 0 또는 1,
    "demand_causal_predict": 0 또는 1,
    "unk_details": {
      "entity": [],
      "value": [],
      "axis_cond": [],
      "relation": []
    },
    "masking_mode": "none|matching|open|hybrid",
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
    if total == 1:
        return "L1_단일은닉"
    if total >= 3 or (total >= 2 and mode == "matching"):
        return "L2_다중은닉"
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


def _format_stimuli_plain(stim: object) -> str:
    """Render stimuli into clean plain text without leaking raw JSON `kind` tags."""
    if isinstance(stim, str):
        return stim.strip()
    if isinstance(stim, dict):
        stim = [stim]
    if not isinstance(stim, list):
        return str(stim)

    chunks: list[str] = []
    for item in stim:
        if isinstance(item, str):
            s = item.strip()
            if s:
                chunks.append(s)
            continue
        if not isinstance(item, dict):
            chunks.append(str(item))
            continue
        sub: list[str] = []
        if item.get("title"):
            sub.append(f"[{item['title']}]")
        if item.get("text"):
            sub.append(str(item["text"]).strip())
        if item.get("lines"):
            lines = item["lines"]
            if isinstance(lines, list):
                sub.append("\n".join(str(ln) for ln in lines))
            else:
                sub.append(str(lines))
        if item.get("rows"):
            rows = item["rows"]
            if isinstance(rows, list):
                for r in rows:
                    if isinstance(r, list):
                        sub.append("| " + " | ".join(str(c) for c in r) + " |")
                    else:
                        sub.append(str(r))
            else:
                sub.append(str(rows))
        if sub:
            chunks.append("\n".join(sub))
    return "\n\n".join(chunks)


def _format_plain_field(val: object) -> str:
    """Render list/dict fields cleanly without verbose JSON punctuation or truncation."""
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, list):
        return "\n".join(
            f"  - {x}" if isinstance(x, str) else f"  - {json.dumps(x, ensure_ascii=False)}"
            for x in val
        )
    if isinstance(val, dict):
        return "\n".join(f"  - {k}: {v}" for k, v in val.items())
    return str(val)


def format_item_for_prompt(row: dict) -> str:
    q = json.loads(row["question_json"]) if row["question_json"] else {}
    parts = [f"### ID: {row['id']} (성취기준: {row['primary_standard']})"]
    if q.get("stem"):
        parts.append(f"- 발문: {q['stem']}")
    if q.get("stimuli"):
        stim_plain = _format_stimuli_plain(q["stimuli"])
        if stim_plain:
            parts.append(f"- 제시자료:\n{stim_plain}")
    if q.get("figure_description"):
        fd = q["figure_description"]
        if isinstance(fd, (dict, list)):
            fd = _format_plain_field(fd)
        parts.append(f"- 도식묘사: {fd}")
    if q.get("bogi"):
        parts.append(f"- 보기:\n{_format_plain_field(q['bogi'])}")
    if q.get("choices"):
        parts.append(f"- 선지:\n{_format_plain_field(q['choices'])}")
    if row.get("intent"):
        parts.append(f"- 출제의도: {row['intent']}")
    if row.get("explanation"):
        parts.append(f"- 해설: {row['explanation']}")
    return "\n".join(parts)


def tag_batch(
    batch: list[dict],
    model: str,
    max_retries: int = 3,
    lm: BareLM | None = None,
) -> list[dict]:
    body = "\n\n".join(format_item_for_prompt(r) for r in batch)
    prompt = PROMPT_V2 + "\n" + body
    expected_ids = [r["id"] for r in batch]
    ds_map = {r["id"]: r["dataset"] for r in batch}

    def _validate(parsed: Any) -> list[dict]:
        if not isinstance(parsed, list):
            raise ValueError(f"Expected JSON array, got {type(parsed).__name__}")
        by_id = {item["id"]: item for item in parsed if isinstance(item, dict) and "id" in item}
        missing = [eid for eid in expected_ids if eid not in by_id]
        if missing:
            raise ValueError(f"Missing IDs: {missing}")

        records: list[dict] = []
        for eid in expected_ids:
            obj = by_id[eid]
            pat = obj.get("primary_pattern_4way")
            if pat not in VALID_PATTERNS:
                raise ValueError(f"{eid}: invalid primary_pattern_4way={pat}")
            syn = int(obj["solve_multi_synthesis"])
            if syn not in (0, 1):
                raise ValueError(f"{eid}: invalid solve_multi_synthesis={syn}")
            hops = int(obj["reasoning_hops"])
            if hops not in VALID_HOPS:
                raise ValueError(f"{eid}: invalid reasoning_hops={hops}")
            d_cmp = int(obj["demand_quant_compare"])
            if d_cmp not in (0, 1):
                raise ValueError(f"{eid}: invalid demand_quant_compare={d_cmp}")
            d_cau = int(obj["demand_causal_predict"])
            if d_cau not in (0, 1):
                raise ValueError(f"{eid}: invalid demand_causal_predict={d_cau}")

            details_raw = obj.get("unk_details")
            if not isinstance(details_raw, dict):
                raise ValueError(f"{eid}: missing unk_details dict")
            details = {
                k: dedup_list(details_raw.get(k, []))
                for k in ("entity", "value", "axis_cond", "relation")
            }
            counts = {k: len(v) for k, v in details.items()}
            total_unk = sum(counts.values())

            mode = obj.get("masking_mode")
            if mode not in VALID_MODES:
                raise ValueError(f"{eid}: invalid masking_mode={mode}")
            if (total_unk == 0) != (mode == "none"):
                raise ValueError(
                    f"{eid}: masking_mode={mode} inconsistent with total_unk={total_unk} ({details})"
                )

            active_kinds = sum(1 for v in counts.values() if v > 0)
            unk_diversity_norm = round(active_kinds / 4.0, 4)
            matching_strength = (
                1.0 if mode == "hybrid" else (0.5 if mode == "matching" else 0.0)
            )
            puzzle_tier = derive_puzzle_tier(counts, mode)

            nl_features = {
                "unk_entity_nl": nonlinear_scale(counts["entity"]),
                "unk_value_nl": nonlinear_scale(counts["value"]),
                "unk_axis_cond_nl": nonlinear_scale(counts["axis_cond"]),
                "unk_relation_nl": nonlinear_scale(counts["relation"]),
            }
            nl_damped = {
                f"{k}_damped": round(v * DAMP_FACTOR, 6) for k, v in nl_features.items()
            }

            records.append(
                {
                    "id": eid,
                    "dataset": ds_map[eid],
                    "primary_pattern_4way": pat,
                    "solve_multi_synthesis": syn,
                    "reasoning_hops": hops,
                    "demand_quant_compare": d_cmp,
                    "demand_causal_predict": d_cau,
                    "unk_entity_cnt": counts["entity"],
                    "unk_value_cnt": counts["value"],
                    "unk_axis_cond_cnt": counts["axis_cond"],
                    "unk_relation_cnt": counts["relation"],
                    "unk_details": details,
                    "masking_mode": mode,
                    "puzzle_tier": puzzle_tier,
                    "unk_diversity_norm": unk_diversity_norm,
                    "matching_strength": matching_strength,
                    "features": {
                        "reasoning_hops_norm": round((hops - 1) / 2.0, 4),
                        "demand_quant_compare_damped": round(d_cmp * DAMP_FACTOR, 6),
                        "demand_causal_predict_damped": round(d_cau * DAMP_FACTOR, 6),
                        **nl_features,
                        **nl_damped,
                    },
                    "reason": str(obj.get("reason", "")).strip(),
                }
            )
        return records

    retries = max(0, max_retries - 1)
    if lm is not None:
        return lm.ask_json(prompt, model=model, timeout=180.0, retries=retries, validator=_validate)
    return _barelm_ask_json(prompt, model=model, timeout=180.0, retries=retries, validator=_validate)


def load_rows(dataset: str) -> list[dict]:
    con = sqlite3.connect(f"file:{UNIFIED_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    sql = (
        "SELECT id, dataset, primary_standard, standard_domain_name, "
        "question_json, intent, explanation, answer_json "
        "FROM v_items_full"
    )
    params: tuple = ()
    if dataset != "all":
        sql += " WHERE dataset = ?"
        params = (dataset,)
    sql += " ORDER BY id"
    rows = [dict(r) for r in con.execute(sql, params).fetchall()]
    con.close()
    return rows


def load_ids_from_jsonl(paths: list[str]) -> set[str]:
    ids: set[str] = set()
    for p_str in paths:
        p = Path(p_str)
        if not p.is_absolute():
            p = V2_DIR / p
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if "id" in obj:
                    ids.add(obj["id"])
    return ids


def stratified_sample(rows: list[dict], n: int, seed: int) -> list[dict]:
    if n >= len(rows):
        return rows
    rng = random.Random(seed)
    by_dom: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_dom[r["standard_domain_name"] or "UNKNOWN"].append(r)

    doms = sorted(by_dom.keys())
    for d in doms:
        rng.shuffle(by_dom[d])

    selected: list[dict] = []
    idx = 0
    while len(selected) < n:
        progressed = False
        for d in doms:
            if len(selected) >= n:
                break
            if idx < len(by_dom[d]):
                selected.append(by_dom[d][idx])
                progressed = True
        if not progressed:
            break
        idx += 1

    selected.sort(key=lambda r: r["id"])
    return selected


def interleave_for_batches(rows: list[dict], seed: int) -> list[dict]:
    """Stratified shuffle that evenly distributes kice2028_37 and mocks2022_250 across batches
    to prevent anchor drift between hard-only and easy-only batches."""
    rng = random.Random(seed)
    kice = [r for r in rows if r["dataset"] == "kice2028_37"]
    mock = [r for r in rows if r["dataset"] != "kice2028_37"]
    rng.shuffle(kice)
    rng.shuffle(mock)
    if not kice or not mock:
        combined = kice + mock
        rng.shuffle(combined)
        return combined

    # Evenly space the smaller group across the combined sequence
    total = len(kice) + len(mock)
    out: list[dict] = []
    ki, mi = 0, 0
    for pos in range(total):
        # Target cumulative ratio of kice items
        if ki < len(kice) and (mi >= len(mock) or (ki + 0.5) / len(kice) <= (pos + 0.5) / total):
            out.append(kice[ki])
            ki += 1
        else:
            out.append(mock[mi])
            mi += 1
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="v2 Block C batch tagger (barelm)")
    parser.add_argument("--dataset", default="all", choices=["all", "kice2028_37", "mocks2022_250"])
    parser.add_argument("--model", default="gemini-4-hydrogen-low")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--concurrency", type=int, default=4, help="Max concurrent batches on warm BareLM server")
    parser.add_argument("--exclude-jsonl", nargs="*", default=[])
    parser.add_argument("--sample-n", type=int, default=0)
    parser.add_argument("--seen-n", type=int, default=0, help="Sample N from excluded/seen pool (half kice, half mock)")
    parser.add_argument("--unseen-n", type=int, default=0, help="Sample N from unseen pool")
    parser.add_argument("--interleaved-smoke", action="store_true", help="32-item smoke test: 8 kice + 24 mock evenly interleaved (2+6 per batch)")
    parser.add_argument("--no-shuffle-batches", action="store_true", help="Disable stratified batch interleaving")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out", required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = V2_DIR / out_path

    all_rows = load_rows(args.dataset)
    seen_ids = load_ids_from_jsonl(args.exclude_jsonl) if args.exclude_jsonl else set()

    if args.interleaved_smoke:
        # 8 kice2028 + 24 mocks2022 (includes 2 prior demand_quant_compare FP check items + 22 stratified)
        kice_pool = [r for r in all_rows if r["dataset"] == "kice2028_37"]
        mock_pool = [r for r in all_rows if r["dataset"] != "kice2028_37"]
        fp_ids = {"mock-2025-09-g1-16", "mock-2026-09-g1-20"}
        fp_rows = [r for r in mock_pool if r["id"] in fp_ids]
        rem_mock = [r for r in mock_pool if r["id"] not in fp_ids]
        sel_kice = stratified_sample(kice_pool, 8, args.seed + 10)
        sel_mock = fp_rows + stratified_sample(rem_mock, 24 - len(fp_rows), args.seed + 11)
        rows = sel_kice + sel_mock
        print(
            f"Interleaved smoke sample: {len(sel_kice)} kice + {len(sel_mock)} mock (incl. {len(fp_rows)} FP checks) = {len(rows)} items",
            flush=True,
        )
    elif args.seen_n > 0 or args.unseen_n > 0:
        seen_pool = [r for r in all_rows if r["id"] in seen_ids]
        unseen_pool = [r for r in all_rows if r["id"] not in seen_ids]
        seen_kice = [r for r in seen_pool if r["dataset"] == "kice2028_37"]
        seen_mock = [r for r in seen_pool if r["dataset"] != "kice2028_37"]
        k_n = min(args.seen_n // 2, len(seen_kice))
        m_n = args.seen_n - k_n
        sel_seen = stratified_sample(seen_kice, k_n, args.seed) + stratified_sample(seen_mock, m_n, args.seed + 1)
        sel_unseen = stratified_sample(unseen_pool, args.unseen_n, args.seed + 2)
        rows = sorted(sel_seen + sel_unseen, key=lambda r: r["id"])
        print(
            f"Mixed sample: {len(sel_seen)} seen (kice={k_n}, mock={m_n}) + "
            f"{len(sel_unseen)} unseen (from {len(unseen_pool)}) = {len(rows)} items",
            flush=True,
        )
    else:
        rows = [r for r in all_rows if r["id"] not in seen_ids] if seen_ids else all_rows
        if seen_ids:
            print(f"Excluded {len(seen_ids)} prior IDs -> {len(rows)} unseen candidates", flush=True)
        if args.sample_n > 0:
            rows = stratified_sample(rows, args.sample_n, args.seed)
            print(f"Stratified sample selected: {len(rows)} items (seed={args.seed})", flush=True)

    done_ids: set[str] = set()
    if args.resume and out_path.exists():
        done_ids = load_ids_from_jsonl([str(out_path)])
        print(f"Resuming: skipping {len(done_ids)} already-tagged items", flush=True)
    elif out_path.exists() and not args.resume:
        out_path.unlink()

    pending = [r for r in rows if r["id"] not in done_ids]
    if not args.no_shuffle_batches:
        pending = interleave_for_batches(pending, args.seed)
        print("Applied stratified kice/mock batch interleaving (anchor-drift protection)", flush=True)
    print(
        f"Tagging {len(pending)} items in batches of {args.batch_size} "
        f"(concurrency={args.concurrency}) using {args.model}",
        flush=True,
    )

    batches = [pending[i : i + args.batch_size] for i in range(0, len(pending), args.batch_size)]
    n_batches = len(batches)
    t0 = time.time()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with BareLM(model=args.model, concurrency=args.concurrency, timeout=180.0, retries=2) as lm:
        with out_path.open("a", encoding="utf-8") as fout:
            if not batches:
                pass
            elif args.concurrency <= 1 or n_batches == 1:
                for b_idx, batch in enumerate(batches, 1):
                    bt0 = time.time()
                    recs = tag_batch(batch, args.model, lm=lm)
                    for rec in recs:
                        fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fout.flush()
                    print(
                        f"  Batch {b_idx}/{n_batches} ({len(recs)} items) done in {time.time() - bt0:.1f}s",
                        flush=True,
                    )
            else:
                def _run_batch(b_idx: int, batch: list[dict]) -> tuple[int, list[dict], float]:
                    bt0 = time.time()
                    recs = tag_batch(batch, args.model, lm=lm)
                    return b_idx, recs, time.time() - bt0

                with ThreadPoolExecutor(max_workers=min(args.concurrency, n_batches)) as pool:
                    futures = [
                        pool.submit(_run_batch, b_idx, batch)
                        for b_idx, batch in enumerate(batches, 1)
                    ]
                    done_cnt = 0
                    for fut in as_completed(futures):
                        b_idx, recs, dt = fut.result()
                        done_cnt += 1
                        for rec in recs:
                            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        fout.flush()
                        print(
                            f"  Batch {b_idx}/{n_batches} ({len(recs)} items, {done_cnt}/{n_batches}) done in {dt:.1f}s",
                            flush=True,
                        )
        print(f"BareLM summary: {lm.summary()}", flush=True)

    print(f"All done in {time.time() - t0:.1f}s -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
