"""v2 Block B (Domain-Agnostic Visual Grammar + Multi-Panel, List-First)
batch tagger using barelm CLI (gemini-4-hydrogen-low).

Design principles inherited from Block C v2 lessons:
  1. No input truncation (full stem, stimuli, figure_description passed).
  2. List-First extraction (`materials_list`) -> deterministic Python derivation
     of binary format flags, `panel_count`, `is_multi_panel`, `is_numeric_table`,
     and 9D L2-normalized Block B vector (with graph group normalization).
  3. Stratified kice2028_37 / mocks2022_250 batch interleaving (anchor-drift protection).
  4. Positive-definition-only clean prompt (no Pink-elephant negative examples or
     item-specific few-shot hardcoding).
  5. Hard schema + visual-presence consistency checks (`has_figure == 0` cannot emit
     visual diagram types).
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

VALID_TYPES = {
    "table",
    "graph",
    "exp_setup",
    "model_spatial",
    "photo_illust",
    "process_schema",
    "passage",
    "dialogue",
}
VISUAL_TYPES = {"graph", "exp_setup", "model_spatial", "photo_illust", "process_schema"}
NON_TEXT_TYPES = {"table", "graph", "exp_setup", "model_spatial", "photo_illust", "process_schema"}
DAMP_FACTOR = 1.0 / math.sqrt(2.0)

BLOCK_B_V2_NAMES = [
    "fmt_table",
    "fmt_graph_grp",
    "fmt_graph_complex_grp",
    "fmt_exp_setup",
    "fmt_model_spatial",
    "fmt_photo_illust",
    "fmt_process_schema",
    "fmt_passage_d",
    "fmt_dialogue",
    "has_same_type_multi_panel_d",
]

PROMPT_FORMAT_V2 = """당신은 한국 2022 개정 교육과정 통합과학 수능·학평 문항의 제시자료 형식 분석 전문가입니다.
아래 통합과학 문항들(발문·제시자료·도식묘사·그림유무)을 읽고, 문항에 제시된 모든 독립 자료 블록을 교과(물·화·생·지)에 무관한 자료 형식 문법으로 분해하여 추출하세요.

[기준 1: 자료 블록 분해 (List-First `materials_list`)]
- 발문, `[실험 과정]`·`[탐구 과정]` 절차, 짧은 보조 조건을 제외한 독립 제시자료 블록만 순서대로 나열하세요.
- (가), (나), (다) 패널이나 서로 독립된 표·그래프·그림·지문·대화 블록은 각각 개별 원소로 분리합니다.
- 그림 1개 안에 성격이 다른 자료가 함께 있으면 각 블록을 별도로 기록하고, `has_figure=True`이면 도식묘사의 시각 자료를 빠짐없이 추출합니다.
- `has_figure=False`이면 텍스트 기반 유형(`table`, `passage`, `dialogue`)만 사용합니다.

[기준 2: 자료 유형 `type` — 아래 8개 중 가장 적합한 1개 선택]
- "table": 행과 열로 수치·성질·조건·O/X·분류 결과를 정리한 표
- "graph": 좌표축·막대·원·띠·산점도 등으로 변수 간 양적 관계나 비율 분포를 나타낸 자료
- "exp_setup": 비커·시험관·회로·코일·진단 키트 등 실험 수행과 변인 조작 구성을 묘사한 실험 장치도
- "model_spatial": 단면도·지도·분포도·선 스펙트럼, 원자·이온·세포·DNA 모형, 물체 운동·충돌 궤적 등 과학적 구조나 공간·운동 모식도
- "photo_illust": 생물·암석·풍경 사진, 일상 기기·교통수단 외형, 현장 인물 등 실제 모습을 보여 주는 실물 사진·삽화
- "process_schema": 물질 순환, 에너지 전환, 먹이사슬, 유전정보 흐름, 반응 단계 등 화살표 기반 흐름·상호작용 도식
- "passage": 실험·탐구 절차와 별개로 과학 기사·자연 사례·원리 해설을 문단으로 서술한 읽기 지문
- "dialogue": 학생 토론, 교사-학생 문답, 발표·채팅 등 발화로 구성된 대화 자료

[기준 3: 세부 속성 — 각각 0 또는 1]
- `is_complex_graph` (0/1): `graph`일 때 한 그래프 안에 이중 세로축이거나 2개 이상의 곡선·계열을 비교하면 1, 단일 곡선·계열이면 0. (`graph`가 아니면 0)
- `is_numeric_table` (0/1): `table`일 때 물리량·측정값·비율·개수 등 수치가 핵심이면 1, 성질·사례·O/X 등 정성 항목 위주면 0. (`table`이 아니면 0)

[출력 형식]
반드시 아래 키 순서와 스키마의 순수 JSON 배열만 출력하세요(마크다운 코드블록, 부가 설명 금지):
[
  {
    "id": "문항ID",
    "materials_list": [
      {
        "label": "(가) 또는 표/그림/지문/대화 등 간결한 식별자",
        "type": "table|graph|exp_setup|model_spatial|photo_illust|process_schema|passage|dialogue",
        "is_complex_graph": 0 또는 1,
        "is_numeric_table": 0 또는 1
      }
    ],
    "reason": "자료 구성 요약 35자 내외 1문장"
  }
]

[분석 대상 문항]
"""


def l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return [0.0 for _ in vec]
    return [round(x / norm, 6) for x in vec]


def encode_block_b_v2(
    fmt_table: int,
    fmt_graph: int,
    fmt_graph_complex: int,
    fmt_exp_setup: int,
    fmt_model_spatial: int,
    fmt_photo_illust: int,
    fmt_process_schema: int,
    fmt_passage: int,
    fmt_dialogue: int,
    has_same_type_multi_panel: int,
) -> list[float]:
    """Encode Block B (10D) with graph group normalization and L2 normalization."""
    if fmt_graph and fmt_graph_complex:
        g_val, gc_val = DAMP_FACTOR, DAMP_FACTOR
    elif fmt_graph:
        g_val, gc_val = 1.0, 0.0
    else:
        g_val, gc_val = 0.0, 0.0

    raw = [
        float(fmt_table),
        g_val,
        gc_val,
        float(fmt_exp_setup),
        float(fmt_model_spatial),
        float(fmt_photo_illust),
        float(fmt_process_schema),
        float(fmt_passage) * DAMP_FACTOR,
        float(fmt_dialogue),
        float(has_same_type_multi_panel) * DAMP_FACTOR,
    ]
    return l2_normalize(raw)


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


def format_item_for_prompt(row: dict) -> str:
    q = json.loads(row["question_json"]) if row["question_json"] else {}
    has_fig = bool(q.get("has_figure"))
    fig_cnt = len(q.get("figure_refs") or [])
    parts = [
        f"### ID: {row['id']} (has_figure={has_fig}, figure_count={fig_cnt})"
    ]
    if q.get("stem"):
        parts.append(f"- 발문: {q['stem']}")
    if q.get("stimuli"):
        stim_plain = _format_stimuli_plain(q["stimuli"])
        if stim_plain:
            parts.append(f"- 제시자료:\n{stim_plain}")
    if q.get("figure_description"):
        fd = q["figure_description"]
        if isinstance(fd, (dict, list)):
            fd = json.dumps(fd, ensure_ascii=False)
        parts.append(f"- 도식묘사: {fd}")
    return "\n".join(parts)


def tag_batch(
    batch: list[dict],
    model: str,
    max_retries: int = 3,
    lm: BareLM | None = None,
) -> list[dict]:
    body = "\n\n".join(format_item_for_prompt(r) for r in batch)
    prompt = PROMPT_FORMAT_V2 + "\n" + body
    expected_ids = [r["id"] for r in batch]
    ds_map = {r["id"]: r["dataset"] for r in batch}
    fig_map = {
        r["id"]: bool(json.loads(r["question_json"]).get("has_figure"))
        for r in batch
    }

    def _validate(parsed: Any) -> list[dict]:
        if not isinstance(parsed, list):
            raise ValueError(f"Expected JSON array, got {type(parsed).__name__}")
        by_id = {
            item["id"]: item
            for item in parsed
            if isinstance(item, dict) and "id" in item
        }
        missing = [eid for eid in expected_ids if eid not in by_id]
        if missing:
            raise ValueError(f"Missing IDs: {missing}")

        records: list[dict] = []
        for eid in expected_ids:
            obj = by_id[eid]
            mlist_raw = obj.get("materials_list")
            if not isinstance(mlist_raw, list) or len(mlist_raw) == 0:
                raise ValueError(f"{eid}: empty or invalid materials_list")

            mlist: list[dict] = []
            for idx, m in enumerate(mlist_raw):
                if not isinstance(m, dict):
                    raise ValueError(f"{eid}: materials_list[{idx}] not dict")
                mtype = str(m.get("type", "")).strip()
                if mtype not in VALID_TYPES:
                    raise ValueError(f"{eid}: invalid type={mtype}")
                is_cg = int(m.get("is_complex_graph", 0))
                is_nt = int(m.get("is_numeric_table", 0))
                if is_cg not in (0, 1) or is_nt not in (0, 1):
                    raise ValueError(f"{eid}: invalid binary flag in {m}")
                if mtype != "graph" and is_cg != 0:
                    raise ValueError(f"{eid}: is_complex_graph=1 on non-graph {mtype}")
                if mtype != "table" and is_nt != 0:
                    raise ValueError(f"{eid}: is_numeric_table=1 on non-table {mtype}")
                if (not fig_map[eid]) and (mtype in VISUAL_TYPES):
                    raise ValueError(
                        f"{eid}: visual type={mtype} emitted despite has_figure=False"
                    )
                mlist.append(
                    {
                        "label": str(m.get("label", "")).strip() or f"M{idx+1}",
                        "type": mtype,
                        "is_complex_graph": is_cg,
                        "is_numeric_table": is_nt,
                    }
                )

            types_set = {m["type"] for m in mlist}
            fmt_table = int("table" in types_set)
            fmt_graph = int("graph" in types_set)
            fmt_graph_complex = int(
                any(m["type"] == "graph" and m["is_complex_graph"] == 1 for m in mlist)
            )
            fmt_exp_setup = int("exp_setup" in types_set)
            fmt_model_spatial = int("model_spatial" in types_set)
            fmt_photo_illust = int("photo_illust" in types_set)
            fmt_process_schema = int("process_schema" in types_set)
            fmt_passage = int("passage" in types_set)
            fmt_dialogue = int("dialogue" in types_set)
            panel_count = len(mlist)
            is_multi_panel = int(panel_count >= 2)
            non_text_types = [m["type"] for m in mlist if m["type"] in NON_TEXT_TYPES]
            has_same_type_multi_panel = int(
                len(non_text_types) > len(set(non_text_types))
            )
            is_numeric_table = int(
                any(m["type"] == "table" and m["is_numeric_table"] == 1 for m in mlist)
            )

            vec_10d = encode_block_b_v2(
                fmt_table=fmt_table,
                fmt_graph=fmt_graph,
                fmt_graph_complex=fmt_graph_complex,
                fmt_exp_setup=fmt_exp_setup,
                fmt_model_spatial=fmt_model_spatial,
                fmt_photo_illust=fmt_photo_illust,
                fmt_process_schema=fmt_process_schema,
                fmt_passage=fmt_passage,
                fmt_dialogue=fmt_dialogue,
                has_same_type_multi_panel=has_same_type_multi_panel,
            )

            records.append(
                {
                    "id": eid,
                    "dataset": ds_map[eid],
                    "has_figure": int(fig_map[eid]),
                    "materials_list": mlist,
                    "panel_count": panel_count,
                    "is_multi_panel": is_multi_panel,
                    "has_same_type_multi_panel": has_same_type_multi_panel,
                    "is_numeric_table": is_numeric_table,
                    "fmt_table": fmt_table,
                    "fmt_graph": fmt_graph,
                    "fmt_graph_complex": fmt_graph_complex,
                    "fmt_exp_setup": fmt_exp_setup,
                    "fmt_model_spatial": fmt_model_spatial,
                    "fmt_photo_illust": fmt_photo_illust,
                    "fmt_process_schema": fmt_process_schema,
                    "fmt_passage": fmt_passage,
                    "fmt_dialogue": fmt_dialogue,
                    "block_b_10d": vec_10d,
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
        "SELECT id, dataset, primary_standard, standard_domain_name, question_json "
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
    rng = random.Random(seed)
    kice = [r for r in rows if r["dataset"] == "kice2028_37"]
    mock = [r for r in rows if r["dataset"] != "kice2028_37"]
    rng.shuffle(kice)
    rng.shuffle(mock)
    if not kice or not mock:
        combined = kice + mock
        rng.shuffle(combined)
        return combined

    total = len(kice) + len(mock)
    out: list[dict] = []
    ki, mi = 0, 0
    for pos in range(total):
        if ki < len(kice) and (
            mi >= len(mock) or (ki + 0.5) / len(kice) <= (pos + 0.5) / total
        ):
            out.append(kice[ki])
            ki += 1
        else:
            out.append(mock[mi])
            mi += 1
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="v2 Block B format batch tagger (barelm)")
    parser.add_argument("--dataset", default="all", choices=["all", "kice2028_37", "mocks2022_250"])
    parser.add_argument("--model", default="gemini-4-hydrogen-low")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--concurrency", type=int, default=4, help="Max concurrent batches on warm BareLM server")
    parser.add_argument("--exclude-jsonl", nargs="*", default=[])
    parser.add_argument("--interleaved-smoke", action="store_true", help="32-item smoke test: 8 kice + 24 mock")
    parser.add_argument("--sample-kice", type=int, default=None, help="Sample N kice items (-1 for all remaining)")
    parser.add_argument("--sample-mock", type=int, default=None, help="Sample N mock items (-1 for all remaining)")
    parser.add_argument("--no-shuffle-batches", action="store_true")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out", required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = V2_DIR / out_path

    all_rows = load_rows(args.dataset)
    exclude_ids: set[str] = set()
    for p_str in args.exclude_jsonl:
        ep = Path(p_str)
        if not ep.is_absolute():
            ep = V2_DIR / ep
        if ep.exists():
            with ep.open("r", encoding="utf-8") as ef:
                for line in ef:
                    if line.strip():
                        exclude_ids.add(json.loads(line)["id"])
    if exclude_ids:
        all_rows = [r for r in all_rows if r["id"] not in exclude_ids]
        print(f"Excluded {len(exclude_ids)} prior IDs -> {len(all_rows)} unseen candidates", flush=True)

    if args.sample_kice is not None or args.sample_mock is not None:
        kice_pool = [r for r in all_rows if r["dataset"] == "kice2028_37"]
        mock_pool = [r for r in all_rows if r["dataset"] != "kice2028_37"]
        k_n = len(kice_pool) if (args.sample_kice is not None and args.sample_kice < 0) else (args.sample_kice or 0)
        m_n = len(mock_pool) if (args.sample_mock is not None and args.sample_mock < 0) else (args.sample_mock or 0)
        sel_kice = kice_pool if k_n >= len(kice_pool) else stratified_sample(kice_pool, k_n, args.seed + 40)
        sel_mock = mock_pool if m_n >= len(mock_pool) else stratified_sample(mock_pool, m_n, args.seed + 41)
        rows = sel_kice + sel_mock
        print(
            f"Custom stratified sample: {len(sel_kice)} kice + {len(sel_mock)} mock = {len(rows)} items",
            flush=True,
        )
    elif args.interleaved_smoke:
        kice_pool = [r for r in all_rows if r["dataset"] == "kice2028_37"]
        mock_pool = [r for r in all_rows if r["dataset"] != "kice2028_37"]
        if exclude_ids:
            sel_kice = stratified_sample(kice_pool, 8, args.seed + 30)
            sel_mock = stratified_sample(mock_pool, 24, args.seed + 31)
            rows = sel_kice + sel_mock
            print(
                f"Unseen interleaved smoke sample: {len(sel_kice)} kice + {len(sel_mock)} mock = {len(rows)} items",
                flush=True,
            )
        else:
            anchor_kice_ids = {"kice-2028-draft-02", "kice-2028-draft-12", "kice-2028-sample-18"}
            anchor_mock_ids = {"mock-2026-06-g2-24", "mock-2026-09-g2-05"}
            a_kice = [r for r in kice_pool if r["id"] in anchor_kice_ids]
            r_kice = [r for r in kice_pool if r["id"] not in anchor_kice_ids]
            a_mock = [r for r in mock_pool if r["id"] in anchor_mock_ids]
            r_mock = [r for r in mock_pool if r["id"] not in anchor_mock_ids]
            sel_kice = a_kice + stratified_sample(r_kice, 8 - len(a_kice), args.seed + 20)
            sel_mock = a_mock + stratified_sample(r_mock, 24 - len(a_mock), args.seed + 21)
            rows = sel_kice + sel_mock
            print(
                f"Interleaved smoke sample: {len(sel_kice)} kice + {len(sel_mock)} mock "
                f"(incl. {len(a_kice)+len(a_mock)} diagnostic anchors) = {len(rows)} items",
                flush=True,
            )
    else:
        rows = all_rows

    done_ids: set[str] = set()
    if args.resume and out_path.exists():
        with out_path.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    done_ids.add(json.loads(line)["id"])
        print(f"Resuming: skipping {len(done_ids)} already-tagged items", flush=True)
    elif out_path.exists() and not args.resume:
        out_path.unlink()

    pending = [r for r in rows if r["id"] not in done_ids]
    if not args.no_shuffle_batches:
        pending = interleave_for_batches(pending, args.seed)
        print("Applied stratified kice/mock batch interleaving", flush=True)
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
