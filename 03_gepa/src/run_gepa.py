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
)
from data_loader import BatchTask, build_topic_disjoint_splits
from evaluator import make_gepa_evaluator
from hard_gate import format_student_item
from prompts import SEED_CANDIDATE
from trace_logger import RunTraceLogger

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
    """Export a lightweight human review template (Hamel/Shankar + Netflix RART)."""
    sheet = []
    for rec in records:
        si = rec["side_info"]
        sheet.append(
            {
                "task_id": rec["task_id"],
                "standard_id": si.get("standard_id", ""),
                "variant_id": si.get("variant_id", ""),
                "auto_score": rec["score"],
                "stage_stopped": si.get("stage_stopped", ""),
                "auto_failed_dimensions": si.get("failed_dimensions", []),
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


def run_smoke(gen_model: str) -> None:
    print(f"[SMOKE] Testing agy CLI + --json-schema with model='{gen_model}'...", flush=True)
    lm = AgyCLIModel(model=gen_model, timeout_s=45)
    test_schema = {
        "type": "object",
        "required": ["ok", "echo"],
        "properties": {"ok": {"type": "boolean"}, "echo": {"type": "string"}},
    }
    resp = lm('Reply with exact JSON matching schema: {"ok": true, "echo": "gepa_ready"}', json_schema=test_schema)
    print("[SMOKE] Response:", resp)
    print("[SMOKE] Stats:", lm.stats.summary())


def run_baseline(
    gen_model: str,
    solver_model: str,
    judge_model: str,
    train_standards: list[str] | None,
    val_standards: list[str] | None,
    include_mocks: bool,
    run_name: str | None,
) -> None:
    out_dir = _make_run_dir(run_name, "baseline")
    trace_logger = RunTraceLogger(out_dir)
    _, val_tasks = build_topic_disjoint_splits(
        train_standards=train_standards,
        val_standards=val_standards,
        include_mocks=include_mocks,
    )
    gen_lm = AgyCLIModel(model=gen_model)
    solver_lm = AgyCLIModel(model=solver_model)
    judge_lm = AgyCLIModel(model=judge_model)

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
    gen_lm = AgyCLIModel(model=gen_model, timeout_s=90)
    solver_lm = AgyCLIModel(model=solver_model, timeout_s=90)
    judge_lm = AgyCLIModel(model=judge_model, timeout_s=90)
    refl_lm = AgyCLIModel(model=reflection_model, timeout_s=120, on_call=trace_logger.log_reflection)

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


def main() -> None:
    parser = argparse.ArgumentParser(description="2-Stage Lean GEPA Pipeline Runner")
    parser.add_argument("--mode", choices=["smoke", "baseline", "gepa"], default="gepa")
    parser.add_argument("--run-name", default=None, help="Optional run folder name under 03_gepa/runs/")
    parser.add_argument("--gen-model", default=DEFAULT_GEN_MODEL)
    parser.add_argument("--solver-model", default=DEFAULT_SOLVER_MODEL)
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL)
    parser.add_argument("--reflection-model", default=DEFAULT_REFLECTION_MODEL)
    parser.add_argument("--max-metric-calls", type=int, default=64)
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
        run_smoke(args.gen_model)
    elif args.mode == "baseline":
        run_baseline(
            gen_model=args.gen_model,
            solver_model=args.solver_model,
            judge_model=args.judge_model,
            train_standards=train_stds,
            val_standards=val_stds,
            include_mocks=include_mocks,
            run_name=args.run_name,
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
        )


if __name__ == "__main__":
    main()
