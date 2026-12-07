"""Lean 2-Stage GEPA Pipeline Runner (Versioned Runs, Zero Redundant Val Evals).

Usage:
    python run_gepa.py --mode smoke
    python run_gepa.py --mode baseline --run-name baseline_r2
    python run_gepa.py --mode gepa --run-name r2_pilot --max-metric-calls 64
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

import gepa.optimize_anything as oa

from agy_lm import (
    AgyCLIModel,
    DEFAULT_GEN_MODEL,
    DEFAULT_JUDGE_MODEL,
    DEFAULT_REFLECTION_MODEL,
    DEFAULT_SOLVER_MODEL,
    QuotaAbortController,
    QuotaExhaustedError,
    resolve_default_agy_agent,
    resolve_default_agy_profile,
)
from anchor_extractor import DEFAULT_CACHE_PATH, collect_batch_anchors, load_anchor_cache
from data_loader import BatchTask, build_topic_disjoint_splits
from dynamic_qd_archive import DynamicQDArchive
from evaluator import EvalDiskCache, make_gepa_evaluator
from hard_gate import format_student_item
from judge_coevolution import build_tripwire_bank, maybe_coevolve_judge
from judges import _as_bool
from moo_strategies import (
    COMPONENT_CHAR_BUDGETS,
    NonDominatedSelector,
    PurifiedReflectionLM,
    QuotaEventStopper,
    RegularizedAcceptanceCriterion,
    SCORE_AXES,
    _trim_to_budget,
    extract_fenced_block_safe,
    select_winner_bootstrap_mdl,
)
from prompts import DEFAULT_GOLDEN_RULES_PROMPT, SEED_CANDIDATE
from trace_logger import RunTraceLogger, UTF8Logger, candidate_fingerprint

RUNS_ROOT = THIS_DIR.parent / "runs"


def _make_run_dir(run_name: str | None, mode: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = run_name.strip() if run_name else f"{mode}_{stamp}"
    out_dir = RUNS_ROOT / slug
    if out_dir.exists():
        out_dir = RUNS_ROOT / f"{slug}_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _evaluate_split(
    candidate: dict[str, str],
    tasks: list[BatchTask],
    gen_lm: AgyCLIModel,
    solver_lm: AgyCLIModel,
    judge_lm: AgyCLIModel,
    trace_logger: RunTraceLogger | None = None,
) -> tuple[float, list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    ev = make_gepa_evaluator(gen_lm, solver_lm, judge_lm, record_store=records, trace_logger=trace_logger)
    scores: list[float] = []
    for t in tasks:
        try:
            sc, _ = ev(candidate, t)
            scores.append(sc)
            si = records[-1]["side_info"]
            print(
                f"  [{t.task_id}] score={sc:.3f} stage={si['stage_stopped']} failed={si['failed_dimensions']}",
                flush=True,
            )
        except QuotaExhaustedError:
            raise
        except Exception as exc:
            scores.append(0.0)
            err_msg = f"실행 예외: {type(exc).__name__}: {exc}"
            err_si = {
                "task_id": t.task_id,
                "standard_id": t.standard_id,
                "variant_id": t.variant_id,
                "stage_stopped": "runtime_error",
                "failed_dimensions": ["runtime_error"],
                "actionable_feedback": err_msg,
            }
            records.append(
                {
                    "task_id": t.task_id,
                    "standard_id": t.standard_id,
                    "score": 0.0,
                    "side_info": err_si,
                    "blueprint": None,
                    "item": None,
                }
            )
            print(f"  [{t.task_id}] ERROR: {err_msg}", flush=True)
    avg = round(sum(scores) / max(1, len(scores)), 4)
    return avg, records


def _export_human_review_sheet(records: list[dict[str, Any]], out_path: Path) -> None:
    """Export a lightweight human review template (Hamel/Shankar + Netflix RART) with full student item preview."""
    sheet = []
    for rec in records:
        si = rec["side_info"]
        item = rec.get("item")
        item_preview = format_student_item(item) if isinstance(item, dict) else ""
        sheet.append(
            {
                "task_id": rec["task_id"],
                "standard_id": si.get("standard_id", ""),
                "variant_id": si.get("variant_id", ""),
                "auto_score": rec["score"],
                "stage_stopped": si.get("stage_stopped", ""),
                "auto_failed_dimensions": si.get("failed_dimensions", []),
                "item_preview": item_preview,
                "auto_feedback": si.get("actionable_feedback", ""),
                "human_pass": None,
                "failure_tags": [],
                "human_rationale": "",
            }
        )
    out_path.write_text(json.dumps(sheet, ensure_ascii=False, indent=2), encoding="utf-8")


def _render_exam_markdown(
    records: list[dict[str, Any]],
    title: str,
    baseline_val_avg: float | None = None,
    gepa_val_avg: float | None = None,
) -> str:
    lines: list[str] = [f"# {title}", ""]
    if baseline_val_avg is not None and gepa_val_avg is not None:
        delta = gepa_val_avg - baseline_val_avg
        lines.extend(
            [
                "## 요약 (Topic-Disjoint Held-Out Valset)",
                f"- **Seed (Candidate 0) 평균 점수:** `{baseline_val_avg:.4f}`",
                f"- **GEPA 진화 후 평균 점수:** `{gepa_val_avg:.4f}` (`{delta:+.4f}`)",
                "",
            ]
        )

    lines.append("## 문항별 채점 요약")
    lines.append("| # | Task ID | 성취기준 | 점수 | 중단 단계 | 탈락 차원 | 출제답 / 솔버답 |")
    lines.append("| :-: | :--- | :--- | :-: | :--- | :--- | :-: |")
    for idx, rec in enumerate(records, 1):
        si = rec["side_info"]
        failed = ", ".join(si.get("failed_dimensions") or []) or "PASS"
        ans_pair = f"{si.get('declared_answer', '-')} / {si.get('solver_answer', '-')}"
        lines.append(
            f"| {idx} | `{rec['task_id']}` | `{si.get('standard_id', '')}` | `{rec['score']:.3f}` "
            f"| `{si.get('stage_stopped', '')}` | {failed} | {ans_pair} |"
        )
    lines.append("")

    for idx, rec in enumerate(records, 1):
        item = rec.get("item")
        si = rec["side_info"]
        lines.append("---")
        lines.append(f"## 문항 {idx}. `{rec['task_id']}` (점수: `{rec['score']:.3f}`)")
        lines.append("")
        if item:
            lines.append(format_student_item(item))
            lines.append("")
            lines.append(f"**정답:** {item.get('answer')}  ")
            lines.append(f"**해설:** {item.get('explanation', '')}")
            lines.append("")
        else:
            lines.append(f"*(단계 `{si.get('stage_stopped', '')}` 탈락 — 완성 문항 미생성)*")
            lines.append("")
        fb_quoted = str(si.get("actionable_feedback", "")).replace("\n", "\n> ")
        lines.append(f"> **진단 피드백:** {fb_quoted}")
        lines.append("")

    return "\n".join(lines)


def _parse_csv_standards(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return parts or None


def run_smoke(
    gen_model: str,
    agy_agent: str | None = None,
    agy_profile_dir: str | None = None,
) -> None:
    resolved_agent = _resolve_agent_arg(agy_agent)
    resolved_profile = resolve_default_agy_profile(agent=resolved_agent, profile_dir=agy_profile_dir)
    print(
        f"[SMOKE] Testing agy CLI + --json-schema with model='{gen_model}' "
        f"(agent={resolved_agent}, profile={resolved_profile})...",
        flush=True,
    )
    lm = AgyCLIModel(model=gen_model, timeout_s=45, agent=resolved_agent, profile_dir=resolved_profile)
    test_schema = {
        "type": "object",
        "required": ["ok", "echo"],
        "properties": {"ok": {"type": "boolean"}, "echo": {"type": "string"}},
    }
    resp = lm('Reply with exact JSON matching schema: {"ok": true, "echo": "gepa_ready"}', json_schema=test_schema)
    print("[SMOKE] Response:", resp)
    print("[SMOKE] Stats:", lm.stats.summary())


def _make_role_callback(trace_logger: RunTraceLogger, role: str, also_reflection: bool = False):
    def _cb(rec: dict[str, Any]) -> None:
        trace_logger.log_lm_call(role, rec)
        if also_reflection:
            trace_logger.log_reflection(rec)

    return _cb


def _resolve_agent_arg(agy_agent: str | None) -> str | None:
    if agy_agent is None:
        return resolve_default_agy_agent()
    cleaned = agy_agent.strip()
    return cleaned or None


def run_baseline(
    gen_model: str,
    solver_model: str,
    judge_model: str,
    train_standards: list[str] | None,
    val_standards: list[str] | None,
    include_mocks: bool,
    run_name: str | None,
    agy_agent: str | None = None,
    agy_profile_dir: str | None = None,
) -> None:
    out_dir = _make_run_dir(run_name, "baseline")
    trace_logger = RunTraceLogger(out_dir)
    _, val_tasks = build_topic_disjoint_splits(
        train_standards=train_standards,
        val_standards=val_standards,
        include_mocks=include_mocks,
    )
    resolved_agent = _resolve_agent_arg(agy_agent)
    resolved_profile = resolve_default_agy_profile(agent=resolved_agent, profile_dir=agy_profile_dir)
    gen_lm = AgyCLIModel(
        model=gen_model,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "gen"),
    )
    solver_lm = AgyCLIModel(
        model=solver_model,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "solver"),
    )
    judge_lm = AgyCLIModel(
        model=judge_model,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "judge"),
    )

    print(
        f"[BASELINE] Evaluating SEED_CANDIDATE on {len(val_tasks)} topic-disjoint val tasks "
        f"(gen={gen_model}, solver={solver_model}, judge={judge_model}) -> {out_dir}",
        flush=True,
    )
    avg, records = _evaluate_split(
        SEED_CANDIDATE, val_tasks, gen_lm, solver_lm, judge_lm, trace_logger=trace_logger
    )
    payload = {
        "run_dir": str(out_dir),
        "gen_model": gen_model,
        "solver_model": solver_model,
        "judge_model": judge_model,
        "include_mocks": include_mocks,
        "val_avg_score": avg,
        "gen_stats": gen_lm.stats.summary(),
        "solver_stats": solver_lm.stats.summary(),
        "judge_stats": judge_lm.stats.summary(),
        "token_ledger": trace_logger.token_ledger_summary(),
        "records": records,
    }
    (out_dir / "baseline_results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "baseline_exam.md").write_text(
        _render_exam_markdown(records, f"GEPA Baseline ({out_dir.name})"),
        encoding="utf-8",
    )
    _export_human_review_sheet(records, out_dir / "human_review_sheet.json")
    trace_logger.write_candidates_history([SEED_CANDIDATE], [avg])
    trace_logger.write_audit_summary(f"Baseline Audit Summary ({out_dir.name})")
    print(f"[BASELINE] Done! val_avg={avg:.4f} | traces & audit saved to {out_dir / 'traces'}", flush=True)


def run_gepa_pipeline(
    gen_model: str,
    solver_model: str,
    judge_model: str,
    reflection_model: str,
    max_metric_calls: int,
    max_workers: int,
    train_standards: list[str] | None,
    val_standards: list[str] | None,
    include_mocks: bool,
    run_name: str | None,
    seed_from_json: str | None = None,
    skip_final_eval: bool = False,
    agy_agent: str | None = None,
    agy_profile_dir: str | None = None,
) -> None:
    out_dir = _make_run_dir(run_name, "gepa")
    trace_logger = RunTraceLogger(out_dir)
    t_start = time.perf_counter()

    seed_candidate = dict(SEED_CANDIDATE)
    if seed_from_json:
        loaded = json.loads(Path(seed_from_json).read_text(encoding="utf-8"))
        cand = loaded.get("best_candidate") if isinstance(loaded, dict) else None
        if isinstance(cand, dict) and set(SEED_CANDIDATE.keys()).issubset(cand.keys()):
            seed_candidate = {k: str(cand[k]) for k in SEED_CANDIDATE}
            print(f"[INIT] Loaded 2-component seed_candidate from {seed_from_json}", flush=True)
        else:
            print(
                f"[WARN] {seed_from_json} does not contain required keys {sorted(SEED_CANDIDATE.keys())}; "
                "falling back to default SEED_CANDIDATE.",
                flush=True,
            )

    train_tasks, val_tasks = build_topic_disjoint_splits(
        train_standards=train_standards,
        val_standards=val_standards,
        include_mocks=include_mocks,
    )
    resolved_agent = _resolve_agent_arg(agy_agent)
    resolved_profile = resolve_default_agy_profile(agent=resolved_agent, profile_dir=agy_profile_dir)
    gen_lm = AgyCLIModel(
        model=gen_model,
        timeout_s=90,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "gen"),
    )
    solver_lm = AgyCLIModel(
        model=solver_model,
        timeout_s=90,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "solver"),
    )
    judge_lm = AgyCLIModel(
        model=judge_model,
        timeout_s=90,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "judge"),
    )
    refl_lm = AgyCLIModel(
        model=reflection_model,
        timeout_s=120,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "reflection", also_reflection=True),
    )

    print(
        f"[STEP 1/2] Running gepa.optimize_anything -> {out_dir}\n"
        f"  train={len(train_tasks)} tasks, val={len(val_tasks)} tasks, include_mocks={include_mocks}\n"
        f"  max_metric_calls={max_metric_calls}, max_workers={max_workers}\n"
        f"  models: gen={gen_model} | solver={solver_model} | judge={judge_model} | refl={reflection_model}",
        flush=True,
    )
    gepa_evaluator = make_gepa_evaluator(gen_lm, solver_lm, judge_lm, trace_logger=trace_logger)
    config = oa.GEPAConfig(
        engine=oa.EngineConfig(
            run_dir=str(out_dir / "gepa_state"),
            seed=42,
            max_metric_calls=max_metric_calls,
            parallel=max_workers > 1,
            max_workers=max_workers,
            candidate_selection_strategy="pareto",
            frontier_type="hybrid",
        ),
        reflection=oa.ReflectionConfig(
            reflection_lm=refl_lm,
            reflection_minibatch_size=2,
            module_selector="round_robin",
        ),
        merge=None,
    )

    result = oa.optimize_anything(
        seed_candidate=seed_candidate,
        evaluator=gepa_evaluator,
        dataset=train_tasks,
        valset=val_tasks,
        objective=(
            "2022 개정 교육과정 통합과학1·2 2단계 사설 문항 생성 프롬프트(z_core_design_prompt, item_realization_prompt)를 진화시켜, "
            "보지 못한 성취기준(Topic-Disjoint)에서도 ① 3단 유효성 게이트(하드게이트·블라인드 솔버·교육과정/경계/과학엄밀성) 100% 통과 "
            "② Z_core 2단계 이상 교차·역추론 깊이 ③ 오개념 기반 매력적 오답 및 단서 100% 활용 ④ 아키타입·도식 충실도 "
            "⑤ 기출 비복제 참신성 및 평가원 문체를 극대화하라."
        ),
        background=(
            "출력 JSON 스키마는 고정 계약으로 강제되므로 스키마 문법을 변형하지 마라. "
            "역할 경계를 엄격히 분리하라: z_core_design_prompt는 Stage 1(추론·마스킹·함정 청사진과 사전 검산)만 다루고, "
            "item_realization_prompt는 Stage 2(발문·자료·<보기>·검산 해설·5지선다 구현)만 다룬다. "
            "Gated Scoring 특성상 유효성 게이트(0.00~0.15) 통과가 품질 점수(0.20~1.00)보다 최우선이므로, "
            "형식·솔버·과학·경계 결함이 있으면 스타일 미세조정보다 먼저 해결하라. "
            "각 컴포넌트 전용 feedback과 생성 산출물(generated_blueprint / generated_item) 트레이스를 대조해 "
            "특정 학습 성취기준을 암기하지 말고 간결하고 일반화 가능한 긍정형 규칙으로 개선하라."
        ),
        config=config,
    )

    best_candidate = result.best_candidate
    baseline_val_avg = round(float(result.val_aggregate_scores[0]), 4) if result.val_aggregate_scores else 0.0
    search_best_val = round(float(max(result.val_aggregate_scores)), 4) if result.val_aggregate_scores else 0.0
    print(
        f"[STEP 1/2] GEPA finished! Seed val={baseline_val_avg:.4f} -> Search best val={search_best_val:.4f} "
        f"({len(result.candidates)} candidates)",
        flush=True,
    )

    # STEP 2: Generate final held-out batch on val_tasks with best_candidate (optional)
    final_records: list[dict[str, Any]] = []
    final_val_avg = search_best_val
    if not skip_final_eval:
        print(f"[STEP 2/2] Producing final val batch ({len(val_tasks)} items) with best_candidate...", flush=True)
        final_val_avg, final_records = _evaluate_split(
            best_candidate, val_tasks, gen_lm, solver_lm, judge_lm, trace_logger=trace_logger
        )
    else:
        print("[STEP 2/2] Skipped final val re-evaluation (--skip-final-eval).", flush=True)

    elapsed_total = round(time.perf_counter() - t_start, 2)
    gepa_summary = {
        "run_dir": str(out_dir),
        "elapsed_seconds": elapsed_total,
        "gen_model": gen_model,
        "solver_model": solver_model,
        "judge_model": judge_model,
        "reflection_model": reflection_model,
        "include_mocks": include_mocks,
        "max_metric_calls": max_metric_calls,
        "train_task_ids": [t.task_id for t in train_tasks],
        "val_task_ids": [t.task_id for t in val_tasks],
        "seed_val_avg": baseline_val_avg,
        "gepa_search_best_val": search_best_val,
        "gepa_final_val_avg": final_val_avg,
        "val_aggregate_scores": result.val_aggregate_scores,
        "num_candidates": len(result.candidates),
        "seed_candidate": seed_candidate,
        "best_candidate": best_candidate,
        "usage": {
            "gen_lm": gen_lm.stats.summary(),
            "solver_lm": solver_lm.stats.summary(),
            "judge_lm": judge_lm.stats.summary(),
            "reflection_lm": refl_lm.stats.summary(),
        },
    }
    (out_dir / "gepa_result.json").write_text(json.dumps(gepa_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if final_records:
        (out_dir / "batch_items.json").write_text(json.dumps(final_records, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "batch_exam.md").write_text(
            _render_exam_markdown(
                final_records,
                f"GEPA 2-Stage 최종 산출물 ({out_dir.name})",
                baseline_val_avg=baseline_val_avg,
                gepa_val_avg=final_val_avg,
            ),
            encoding="utf-8",
        )
        _export_human_review_sheet(final_records, out_dir / "human_review_sheet.json")
    trace_logger.write_candidates_history(result.candidates, result.val_aggregate_scores)
    trace_logger.write_audit_summary(f"GEPA Post-Run Audit Summary ({out_dir.name})")
    print(
        f"[DONE] Total {elapsed_total}s | Seed val={baseline_val_avg:.4f} -> Final val={final_val_avg:.4f} | "
        f"Saved to {out_dir} (traces: {out_dir / 'traces'})",
        flush=True,
    )


def _compress_candidate_prompts(
    candidate: dict[str, str],
    refl_lm: Any,
) -> dict[str, str]:
    """Compress generator prompts by >=30% at round boundary when K=3 stagnant or >2900 chars."""
    compressed: dict[str, str] = {}
    for comp, text in candidate.items():
        budget = COMPONENT_CHAR_BUDGETS.get(comp, 1400)
        target_len = max(300, int(len(text) * 0.65))
        prompt = (
            f"[프롬프트 비대화 정화 압축]\n"
            f"아래 `{comp}` 프롬프트에서 중복 규칙과 사례 특화 패치를 제거하고, "
            f"핵심 보편 규칙만 남기어 {min(budget, target_len)}자 이하로 30% 이상 압축 병합하라.\n\n"
            f"```\n{text}\n```\n\n"
            "압축된 프롬프트 본문만 ``` 블록으로 출력하라."
        )
        raw = refl_lm(prompt)
        inner = extract_fenced_block_safe(raw)
        compressed[comp] = _trim_to_budget(inner, budget) if inner else _trim_to_budget(text, budget)
    return compressed


def _select_human_review_items(
    pool: list[dict[str, Any]],
    target_min: int = 8,
    target_max: int = 12,
) -> list[dict[str, Any]]:
    """Select 8~12 items: 50% highest BPDE + 50% Alternating Selectivity (high-score vs near-miss)."""
    if not pool:
        return []
    # Deduplicate by (task_id, item_stem) preserving latest
    dedup: dict[str, dict[str, Any]] = {}
    for rec in pool:
        item = rec.get("item") or {}
        key = f"{rec.get('task_id', '')}::{str(item.get('stem', ''))[:40]}"
        dedup[key] = rec
    unique = list(dedup.values())
    if len(unique) <= target_max:
        return unique

    half = max(4, target_max // 2)
    # 50% highest BPDE
    by_bpde = sorted(
        unique,
        key=lambda r: -float((r.get("bpc") or {}).get("bpde", 0.0)),
    )
    selected: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for r in by_bpde:
        if len(selected) >= half:
            break
        selected.append(r)
        seen_ids.add(id(r))

    # 50% Alternating Selectivity: high-score (>= 0.80) alternating with near-miss (0.20 <= sc < 0.70)
    remaining = [r for r in unique if id(r) not in seen_ids]
    highs = sorted([r for r in remaining if float(r.get("score", 0.0)) >= 0.80], key=lambda r: -float(r.get("score", 0.0)))
    nears = sorted([r for r in remaining if 0.15 <= float(r.get("score", 0.0)) < 0.80], key=lambda r: -float(r.get("score", 0.0)))
    i_h, i_n = 0, 0
    turn_high = True
    while len(selected) < target_max and (i_h < len(highs) or i_n < len(nears)):
        if turn_high and i_h < len(highs):
            selected.append(highs[i_h])
            seen_ids.add(id(highs[i_h]))
            i_h += 1
        elif (not turn_high) and i_n < len(nears):
            selected.append(nears[i_n])
            seen_ids.add(id(nears[i_n]))
            i_n += 1
        elif i_h < len(highs):
            selected.append(highs[i_h])
            seen_ids.add(id(highs[i_h]))
            i_h += 1
        elif i_n < len(nears):
            selected.append(nears[i_n])
            seen_ids.add(id(nears[i_n]))
            i_n += 1
        turn_high = not turn_high

    for r in remaining:
        if len(selected) >= target_min:
            break
        if id(r) not in seen_ids:
            selected.append(r)
            seen_ids.add(id(r))

    return selected[:target_max]


def _load_human_review_cases(path: Path | None, labeled_round: int) -> list[dict[str, Any]]:
    if path is None:
        return []
    if not path.exists():
        raise FileNotFoundError(f"Human review file not found: {path}")
    rows = json.loads(path.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or r.get("human_pass") is None:
            continue
        cases.append(
            {
                "task_id": r.get("task_id", ""),
                "text": str(r.get("item_preview") or r.get("auto_feedback") or ""),
                "human_pass": _as_bool(r["human_pass"], False),
                "human_rationale": str(r.get("human_rationale") or "").strip(),
                "failure_tags": list(r.get("failure_tags") or []),
                "labeled_round": int(r.get("labeled_round", labeled_round)),
                "drift_revisions": int(r.get("drift_revisions", 0)),
            }
        )
    return cases


def run_coevolve(
    gen_model: str = DEFAULT_GEN_MODEL,
    solver_model: str = DEFAULT_SOLVER_MODEL,
    judge_model: str = DEFAULT_JUDGE_MODEL,
    reflection_model: str = DEFAULT_REFLECTION_MODEL,
    rounds: int = 8,
    max_metric_calls_per_round: int = 16,
    max_workers: int = 1,
    train_standards: list[str] | None = None,
    val_standards: list[str] | None = None,
    include_mocks: bool = True,
    run_name: str | None = None,
    resume_from: str | None = None,
    human_review_path: str | None = None,
    anchor_cache_path: Path = DEFAULT_CACHE_PATH,
    gen_lm: Any | None = None,
    solver_lm: Any | None = None,
    judge_lm: Any | None = None,
    refl_lm: Any | None = None,
    embed_fn: Any | None = None,
    agy_agent: str | None = None,
    agy_profile_dir: str | None = None,
) -> dict[str, Any]:
    """Run 8-round low-quota Staged 2-Stage Coevolution (Plan 2) with checkpoints & rollback."""
    out_dir = _make_run_dir(run_name, "coevolve")
    trace_logger = RunTraceLogger(out_dir)

    train_tasks, val_tasks = build_topic_disjoint_splits(
        train_standards=train_standards,
        val_standards=val_standards,
        include_mocks=include_mocks,
        tasks_per_standard=1,
        use_similarity_anchors=True,
    )
    anchor_cache = load_anchor_cache(anchor_cache_path)
    batch_anchors = collect_batch_anchors(train_tasks + val_tasks)
    tripwires = build_tripwire_bank(batch_anchors, max_items=4)

    abort_controller = (
        getattr(gen_lm, "abort_controller", None)
        or getattr(solver_lm, "abort_controller", None)
        or getattr(judge_lm, "abort_controller", None)
        or getattr(refl_lm, "abort_controller", None)
        or QuotaAbortController()
    )
    resolved_agent = _resolve_agent_arg(agy_agent)
    resolved_profile = resolve_default_agy_profile(agent=resolved_agent, profile_dir=agy_profile_dir)
    gen_lm = gen_lm or AgyCLIModel(
        model=gen_model,
        timeout_s=90,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "gen"),
        abort_controller=abort_controller,
    )
    solver_lm = solver_lm or AgyCLIModel(
        model=solver_model,
        timeout_s=90,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "solver"),
        abort_controller=abort_controller,
    )
    judge_lm = judge_lm or AgyCLIModel(
        model=judge_model,
        timeout_s=90,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "judge"),
        abort_controller=abort_controller,
    )
    refl_lm = refl_lm or AgyCLIModel(
        model=reflection_model,
        timeout_s=120,
        agent=resolved_agent,
        profile_dir=resolved_profile,
        on_call=_make_role_callback(trace_logger, "reflection", also_reflection=True),
        abort_controller=abort_controller,
    )

    state: dict[str, Any] = {
        "round": 0,
        "candidate": dict(SEED_CANDIDATE),
        "golden_rules_prompt": DEFAULT_GOLDEN_RULES_PROMPT,
        "golden_rules_history": [{"round": 0, "golden_rules_prompt": DEFAULT_GOLDEN_RULES_PROMPT, "reason": "seed"}],
        "human_cases": [],
        "coevolutions_done": 0,
        "stagnation_count": 0,
        "prev_val_avg": 0.0,
        "cache_reset_next": False,
        "round_metrics": [],
    }
    qd_archive = DynamicQDArchive(embed_fn=embed_fn)
    eval_cache = EvalDiskCache(out_dir / "eval_cache.json")

    if resume_from:
        res_dir = Path(resume_from)
        ckpt_path = res_dir / "checkpoint.json"
        if not ckpt_path.exists():
            raise FileNotFoundError(f"Resume checkpoint not found: {ckpt_path}")
        loaded = json.loads(ckpt_path.read_text(encoding="utf-8"))
        state.update(loaded)
        qd_path = res_dir / "qd_archive.json"
        if qd_path.exists():
            qd_archive = DynamicQDArchive.load(qd_path, embed_fn=embed_fn)
        prev_cache_path = res_dir / "eval_cache.json"
        if prev_cache_path.exists() and not state.get("cache_reset_next"):
            # Seed Val cache from previous run directory unless cache_reset_next was flagged
            try:
                prev_data = json.loads(prev_cache_path.read_text(encoding="utf-8"))
                if isinstance(prev_data, dict):
                    for ck, cv in prev_data.items():
                        eval_cache.set(ck, cv)
            except Exception:
                pass

    if human_review_path:
        new_cases = _load_human_review_cases(Path(human_review_path), labeled_round=int(state["round"]))
        state["human_cases"].extend(new_cases)
        # New human-reviewed cycle resets per-cycle coevolution quota
        state["coevolutions_done"] = 0

    start_round = int(state["round"]) + 1
    end_round = int(state["round"]) + rounds if resume_from else rounds
    val_pool: list[dict[str, Any]] = []
    round_winners: list[dict[str, str]] = [dict(state["candidate"])]
    round_winner_objs: list[dict[str, dict[str, float]]] = [{}]

    coevolve_boundaries = {
        start_round + max(1, rounds // 3) - 1,
        start_round + max(2, (2 * rounds) // 3) - 1,
    }
    cache_reset_flag = bool(state.get("cache_reset_next", False))
    aborted_due_to_quota = False

    for r in range(start_round, end_round + 1):
        if abort_controller.is_aborted():
            aborted_due_to_quota = True
            break

        round_dir = out_dir / f"round_{r:02d}"
        round_dir.mkdir(parents=True, exist_ok=True)
        round_records: list[dict[str, Any]] = []
        if cache_reset_flag:
            eval_cache.clear()
            cache_reset_flag = False
            state["cache_reset_next"] = False

        gepa_evaluator = make_gepa_evaluator(
            gen_lm=gen_lm,
            solver_lm=solver_lm,
            judge_lm=judge_lm,
            record_store=round_records,
            trace_logger=trace_logger,
            anchor_cache=anchor_cache,
            qd_archive=qd_archive,
            golden_rules_provider=lambda: state["golden_rules_prompt"],
            use_v3=True,
            eval_cache=eval_cache,
        )
        purified_refl = PurifiedReflectionLM(refl_lm)
        utf8_logger = UTF8Logger(round_dir / "gepa_run_log.txt")
        cfg = oa.GEPAConfig(
            engine=oa.EngineConfig(
                run_dir=str(round_dir / "gepa_state"),
                seed=42 + r,
                max_metric_calls=max_metric_calls_per_round,
                parallel=max_workers > 1,
                max_workers=max_workers,
                raise_on_exception=False,
                candidate_selection_strategy=NonDominatedSelector(seed=42 + r),
                acceptance_criterion=RegularizedAcceptanceCriterion(),
                frontier_type="hybrid",
            ),
            reflection=oa.ReflectionConfig(
                reflection_lm=purified_refl,
                reflection_minibatch_size=2,
                module_selector="round_robin",
            ),
            tracking=oa.TrackingConfig(logger=utf8_logger),
            merge=None,
            stop_callbacks=[QuotaEventStopper(abort_controller)],
        )

        with utf8_logger:
            res = oa.optimize_anything(
                seed_candidate=state["candidate"],
                evaluator=gepa_evaluator,
                dataset=train_tasks,
                valset=val_tasks,
                objective="GEPA v3 5축 MOO 통합과학 문항 공진화",
                background=(
                    "2-Stage(Stage 1 Z_core/Z_new/Z_nuisance 청사진 -> Stage 2 문항 구현) 파이프라인. "
                    "모든 지침은 긍정 서술로 작성하며, 성취기준 코드·기출 ID·단과 심화 공식 하드코딩 금지."
                ),
                config=cfg,
            )

        if abort_controller.is_aborted():
            aborted_due_to_quota = True
            break

        # Collect val_pool & per-candidate 5-axis val scores for Bootstrap MDL (filtered by candidate_hash!)
        val_task_ids = {t.task_id for t in val_tasks}
        val_records_this_round = [rec for rec in round_records if rec.get("task_id") in val_task_ids]
        val_pool.extend(val_records_this_round)

        cand_objs_for_boot: list[dict[str, dict[str, float]]] = []
        for _cand in res.candidates:
            ch = candidate_fingerprint(_cand)
            per_task_map = {
                rec["task_id"]: (rec.get("side_info") or {}).get("scores", {k: 0.0 for k in SCORE_AXES})
                for rec in val_records_this_round
                if rec.get("candidate_hash") == ch
            }
            cand_objs_for_boot.append(per_task_map)

        # Populate initial seed's Val scores in Round 1 so final Bootstrap MDL compares fairly against Round 0
        if r == start_round and cand_objs_for_boot and not round_winner_objs[0]:
            round_winner_objs[0] = cand_objs_for_boot[0]

        win_idx = select_winner_bootstrap_mdl(res.candidates, cand_objs_for_boot, n_bootstrap=200, seed=42 + r)
        cand = dict(res.candidates[win_idx])
        win_hash = candidate_fingerprint(cand)
        round_val_avg = (
            round(float(res.val_aggregate_scores[win_idx]), 4)
            if res.val_aggregate_scores and win_idx < len(res.val_aggregate_scores)
            else 0.0
        )

        # Stagnation / Bloat check -> Round-boundary compression + 2.5-pt regression rollback
        next_stagnation = (
            int(state["stagnation_count"]) + 1
            if (round_val_avg - float(state["prev_val_avg"]) < 0.01)
            else 0
        )
        total_chars = sum(len(v) for v in cand.values())
        comp_action = "none"
        if next_stagnation >= 3 or total_chars > 2900:
            tasks_25 = [t for t in val_tasks if t.points >= 2.5] or val_tasks[:2]
            before_25_recs: list[dict[str, Any]] = []
            ev_check = make_gepa_evaluator(
                gen_lm, solver_lm, judge_lm, record_store=before_25_recs, anchor_cache=anchor_cache,
                qd_archive=qd_archive, golden_rules_provider=lambda: state["golden_rules_prompt"],
                use_v3=True, eval_cache=None,
            )
            try:
                for t25 in tasks_25:
                    ev_check(cand, t25)
                compressed_cand = _compress_candidate_prompts(cand, refl_lm)
                after_25_recs: list[dict[str, Any]] = []
                ev_after = make_gepa_evaluator(
                    gen_lm, solver_lm, judge_lm, record_store=after_25_recs, anchor_cache=anchor_cache,
                    qd_archive=qd_archive, golden_rules_provider=lambda: state["golden_rules_prompt"],
                    use_v3=True, eval_cache=None,
                )
                for t25 in tasks_25:
                    ev_after(compressed_cand, t25)
            except QuotaExhaustedError:
                aborted_due_to_quota = True
                break

            regressed = False
            for b_rec, a_rec in zip(before_25_recs, after_25_recs):
                b_si, a_si = b_rec.get("side_info") or {}, a_rec.get("side_info") or {}
                if (
                    (b_si.get("validity_passed") and not a_si.get("validity_passed"))
                    or float(a_rec.get("score", 0.0)) < float(b_rec.get("score", 0.0)) - 1e-6
                    or (
                        float((a_si.get("scores") or {}).get("z_core_depth", 0.0))
                        < float((b_si.get("scores") or {}).get("z_core_depth", 0.0)) - 1e-6
                    )
                ):
                    regressed = True
                    break

            if regressed:
                comp_action = "rollback_2.5pt"
                # Reset stagnation counter on rollback to prevent repeated compression thrashing every round
                next_stagnation = 0
            else:
                cand = compressed_cand
                win_hash = candidate_fingerprint(cand)
                next_stagnation = 0
                comp_action = "compressed"

        # Round-boundary 1-Step Judge Coevolution (max 2 times per cycle)
        bpc_vals = [r_rec.get("bpc") for r_rec in val_records_this_round if isinstance(r_rec.get("bpc"), dict) and r_rec["bpc"].get("bpc_ran")]
        bpc_conflict_rate = (
            sum(1 for b in bpc_vals if b.get("position_conflict")) / len(bpc_vals)
            if bpc_vals
            else 0.0
        )
        judge_updated = False
        tripwire_fpr: float | None = None
        new_rules = state["golden_rules_prompt"]
        j_rep: dict[str, Any] = {}
        if r in coevolve_boundaries and int(state["coevolutions_done"]) < 2:
            try:
                new_rules, judge_updated, j_rep = maybe_coevolve_judge(
                    current_rules=state["golden_rules_prompt"],
                    tripwires=tripwires,
                    anchor_items=batch_anchors[:2],
                    human_cases=state["human_cases"],
                    judge_lm=judge_lm,
                    reflection_lm=refl_lm,
                    current_round=r,
                    bpc_conflict_rate=bpc_conflict_rate,
                    coevolutions_done=int(state["coevolutions_done"]),
                    max_coevolutions=2,
                )
            except QuotaExhaustedError:
                aborted_due_to_quota = True
                break
            tripwire_fpr = (j_rep.get("baseline_health") or {}).get("tripwire_fpr")

        # Commit round state atomically ONLY after all LLM calls in Round r succeeded
        state["stagnation_count"] = next_stagnation
        state["prev_val_avg"] = round_val_avg
        state["candidate"] = cand
        round_winners.append(dict(cand))
        round_winner_objs.append(cand_objs_for_boot[win_idx] if cand_objs_for_boot else {})
        if judge_updated:
            state["golden_rules_prompt"] = new_rules
            state["coevolutions_done"] = int(state["coevolutions_done"]) + 1
            state["golden_rules_history"].append({"round": r, "golden_rules_prompt": new_rules, "report": j_rep})
            cache_reset_flag = True
            state["cache_reset_next"] = True

        # Write human-readable UTF-8 Korean summary for Round r winning candidate (avoids \uXXXX inspection pain)
        win_val_recs = [rec for rec in val_records_this_round if rec.get("candidate_hash") == win_hash] or val_records_this_round
        (round_dir / "val_items_readable.md").write_text(
            _render_exam_markdown(win_val_recs, f"GEPA v3 Round {r:02d} Val Items ({win_hash})"),
            encoding="utf-8",
        )

        qd_archive.step_batch(read_only=False)
        state["round"] = r
        state["round_metrics"].append(
            {
                "round": r,
                "prompt_chars": sum(len(v) for v in state["candidate"].values()),
                "qd_niches": len(qd_archive.niches),
                "tripwire_fpr": tripwire_fpr,
                "judge_updated": judge_updated,
                "compression_action": comp_action,
                "cache_reset_next": cache_reset_flag,
            }
        )
        (out_dir / "checkpoint.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        qd_archive.save(out_dir / "qd_archive.json")
        (out_dir / "golden_rules_history.json").write_text(
            json.dumps(state["golden_rules_history"], ensure_ascii=False, indent=2), encoding="utf-8"
        )

    final_win_idx = select_winner_bootstrap_mdl(round_winners, round_winner_objs, n_bootstrap=200, seed=99)
    final_candidate = round_winners[final_win_idx]

    review_items = _select_human_review_items(val_pool, target_min=8, target_max=12)
    _export_human_review_sheet(review_items, out_dir / "human_review_sheet.json")
    (out_dir / "coevolve_exam.md").write_text(
        _render_exam_markdown(review_items or val_pool[:8], f"GEPA v3 Coevolution Exam ({out_dir.name})"),
        encoding="utf-8",
    )
    trace_logger.write_candidates_history(round_winners)
    trace_logger.write_audit_summary(f"GEPA v3 Coevolution Audit ({out_dir.name})", round_metrics=state["round_metrics"])
    return {
        "run_dir": str(out_dir),
        "best_candidate": final_candidate,
        "golden_rules_prompt": state["golden_rules_prompt"],
        "round_metrics": state["round_metrics"],
        "review_count": len(review_items),
        "aborted_due_to_quota": aborted_due_to_quota,
        "completed_round": int(state["round"]),
        "token_ledger": trace_logger.token_ledger_summary(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="2-Stage Lean GEPA Pipeline Runner")
    parser.add_argument("--mode", choices=["smoke", "baseline", "gepa", "coevolve"], default="gepa")
    parser.add_argument("--run-name", default=None, help="Optional run folder name under 03_gepa/runs/")
    parser.add_argument("--gen-model", default=DEFAULT_GEN_MODEL)
    parser.add_argument("--solver-model", default=DEFAULT_SOLVER_MODEL)
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL)
    parser.add_argument("--reflection-model", default=DEFAULT_REFLECTION_MODEL)
    parser.add_argument(
        "--agy-agent",
        default=None,
        help="Optional agy --agent name (defaults to 'barelm' if installed; pass '' to disable)",
    )
    parser.add_argument(
        "--agy-profile-dir",
        default=None,
        help="Optional isolated USERPROFILE/HOME dir for agy (defaults to ~/.agy_barelm_profile when agent is set; pass '' to disable)",
    )
    parser.add_argument("--max-metric-calls", type=int, default=64)
    parser.add_argument("--rounds", type=int, default=8, help="Number of coevolution rounds (--mode coevolve)")
    parser.add_argument("--max-metric-calls-per-round", type=int, default=16, help="Metric calls per round (--mode coevolve)")
    parser.add_argument("--resume-from", default=None, help="Previous run directory to resume from")
    parser.add_argument("--human-review", default=None, help="human_review_sheet.json with human labels")
    parser.add_argument("--max-workers", type=int, default=2)
    parser.add_argument("--train-standards", default=None, help="Comma-separated train standard IDs")
    parser.add_argument("--val-standards", default=None, help="Comma-separated val standard IDs")
    parser.add_argument(
        "--no-mocks",
        action="store_true",
        help="Exclude mocks2022_250 snippets and use kice2028_37 only",
    )
    parser.add_argument("--seed-from-json", default=None, help="Optional gepa_result.json path to continue from")
    parser.add_argument(
        "--skip-final-eval",
        action="store_true",
        help="Skip Step 2 fresh val re-evaluation after GEPA search completes",
    )
    args = parser.parse_args()

    train_stds = _parse_csv_standards(args.train_standards)
    val_stds = _parse_csv_standards(args.val_standards)
    include_mocks = not args.no_mocks

    if args.mode == "smoke":
        run_smoke(args.gen_model, agy_agent=args.agy_agent, agy_profile_dir=args.agy_profile_dir)
    elif args.mode == "baseline":
        run_baseline(
            gen_model=args.gen_model,
            solver_model=args.solver_model,
            judge_model=args.judge_model,
            train_standards=train_stds,
            val_standards=val_stds,
            include_mocks=include_mocks,
            run_name=args.run_name,
            agy_agent=args.agy_agent,
            agy_profile_dir=args.agy_profile_dir,
        )
    elif args.mode == "coevolve":
        run_coevolve(
            gen_model=args.gen_model,
            solver_model=args.solver_model,
            judge_model=args.judge_model,
            reflection_model=args.reflection_model,
            rounds=args.rounds,
            max_metric_calls_per_round=args.max_metric_calls_per_round,
            max_workers=args.max_workers,
            train_standards=train_stds,
            val_standards=val_stds,
            include_mocks=include_mocks,
            run_name=args.run_name,
            resume_from=args.resume_from,
            human_review_path=args.human_review,
            agy_agent=args.agy_agent,
            agy_profile_dir=args.agy_profile_dir,
        )
    else:
        run_gepa_pipeline(
            gen_model=args.gen_model,
            solver_model=args.solver_model,
            judge_model=args.judge_model,
            reflection_model=args.reflection_model,
            max_metric_calls=args.max_metric_calls,
            max_workers=args.max_workers,
            train_standards=train_stds,
            val_standards=val_stds,
            include_mocks=include_mocks,
            run_name=args.run_name,
            seed_from_json=args.seed_from_json,
            skip_final_eval=args.skip_final_eval,
            agy_agent=args.agy_agent,
            agy_profile_dir=args.agy_profile_dir,
        )


if __name__ == "__main__":
    main()
