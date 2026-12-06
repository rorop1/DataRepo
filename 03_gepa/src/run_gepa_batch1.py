"""Phase 2 Lean GEPA 1-Batch Runner.

Usage:
    python run_gepa_batch1.py --mode smoke
    python run_gepa_batch1.py --mode baseline
    python run_gepa_batch1.py --mode gepa
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

# Ensure local imports work when invoked from any cwd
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
from evaluator import SEED_CANDIDATE, format_student_item, make_gepa_evaluator

OUTPUT_DIR = THIS_DIR.parent / "runs"


def _evaluate_split(
    candidate: dict[str, str],
    tasks: list[BatchTask],
    gen_lm: AgyCLIModel,
    solver_lm: AgyCLIModel,
    judge_lm: AgyCLIModel,
) -> tuple[float, list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    ev = make_gepa_evaluator(gen_lm, solver_lm, judge_lm, record_store=records)
    scores: list[float] = []
    for t in tasks:
        sc, _ = ev(candidate, t)
        scores.append(sc)
        print(f"  [{t.task_id}] score={sc:.3f} failed={records[-1]['side_info']['failed_dimensions']}", flush=True)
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
                "auto_score": rec["score"],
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
                f"- **Baseline 평균 점수:** `{baseline_val_avg:.4f}`",
                f"- **GEPA 진화 후 평균 점수:** `{gepa_val_avg:.4f}` (`{delta:+.4f}`)",
                "",
            ]
        )

    lines.append("## 문항별 채점 요약")
    lines.append("| # | Task ID | 성취기준 | 점수 | 탈락 차원 | 출제답 / 솔버답 |")
    lines.append("| :-: | :--- | :--- | :-: | :--- | :-: |")
    for idx, rec in enumerate(records, 1):
        si = rec["side_info"]
        failed = ", ".join(si.get("failed_dimensions") or []) or "PASS"
        ans_pair = f"{si.get('declared_answer', '-')} / {si.get('solver_answer', '-')}"
        lines.append(f"| {idx} | `{rec['task_id']}` | `{si.get('standard_id', '')}` | `{rec['score']:.3f}` | {failed} | {ans_pair} |")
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
            lines.append("*(하드 게이트 탈락 — 유효 JSON 미생성)*")
            lines.append("")
        lines.append(f"> **진단 피드백:** {si.get('actionable_feedback', '')}")
        lines.append("")

    return "\n".join(lines)


def run_smoke(gen_model: str) -> None:
    print(f"[SMOKE] Testing agy CLI with model='{gen_model}'...", flush=True)
    lm = AgyCLIModel(model=gen_model, timeout_s=45)
    resp = lm("Reply with exact JSON: {\"ok\": true}")
    print("[SMOKE] Response:", resp)
    print("[SMOKE] Stats:", lm.stats.summary())


def run_baseline(gen_model: str, solver_model: str, judge_model: str) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _, val_tasks = build_topic_disjoint_splits()
    gen_lm = AgyCLIModel(model=gen_model)
    solver_lm = AgyCLIModel(model=solver_model)
    judge_lm = AgyCLIModel(model=judge_model)

    print(
        f"[BASELINE] Evaluating SEED_CANDIDATE on {len(val_tasks)} topic-disjoint val tasks "
        f"(gen={gen_model}, solver={solver_model}, judge={judge_model})...",
        flush=True,
    )
    avg, records = _evaluate_split(SEED_CANDIDATE, val_tasks, gen_lm, solver_lm, judge_lm)
    payload = {
        "gen_model": gen_model,
        "solver_model": solver_model,
        "judge_model": judge_model,
        "val_avg_score": avg,
        "gen_stats": gen_lm.stats.summary(),
        "solver_stats": solver_lm.stats.summary(),
        "judge_stats": judge_lm.stats.summary(),
        "records": records,
    }
    (OUTPUT_DIR / "baseline_results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "baseline_exam.md").write_text(
        _render_exam_markdown(records, "Phase 2 Baseline Batch 1 (진화 전)"),
        encoding="utf-8",
    )
    _export_human_review_sheet(records, OUTPUT_DIR / "human_review_sheet.json")
    print(f"[BASELINE] Done! val_avg={avg:.4f} | saved to {OUTPUT_DIR}", flush=True)


def run_gepa_pipeline(
    gen_model: str,
    solver_model: str,
    judge_model: str,
    reflection_model: str,
    max_metric_calls: int,
    max_workers: int,
    seed_from_json: str | None = None,
) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()

    seed_candidate = SEED_CANDIDATE
    if seed_from_json:
        loaded = json.loads(Path(seed_from_json).read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("best_candidate"), dict):
            seed_candidate = loaded["best_candidate"]
            print(f"[INIT] Loaded seed_candidate from {seed_from_json} (best_candidate)", flush=True)

    train_tasks, val_tasks = build_topic_disjoint_splits()
    gen_lm = AgyCLIModel(model=gen_model, timeout_s=90)
    solver_lm = AgyCLIModel(model=solver_model, timeout_s=90)
    judge_lm = AgyCLIModel(model=judge_model, timeout_s=90)
    refl_lm = AgyCLIModel(model=reflection_model, timeout_s=120)

    print(
        f"[STEP 1/3] Baseline evaluation on {len(val_tasks)} unseen topic-disjoint val tasks "
        f"(gen={gen_model}, solver={solver_model}, judge={judge_model}, refl={reflection_model})...",
        flush=True,
    )
    baseline_avg, baseline_records = _evaluate_split(seed_candidate, val_tasks, gen_lm, solver_lm, judge_lm)
    (OUTPUT_DIR / "baseline_results.json").write_text(
        json.dumps(
            {
                "val_avg_score": baseline_avg,
                "records": baseline_records,
                "gen_stats": gen_lm.stats.summary(),
                "solver_stats": solver_lm.stats.summary(),
                "judge_stats": judge_lm.stats.summary(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[STEP 1/3] Baseline val_avg = {baseline_avg:.4f}", flush=True)

    print(
        f"[STEP 2/3] Running gepa.optimize_anything (NoMerge, max_metric_calls={max_metric_calls}, max_workers={max_workers})...",
        flush=True,
    )
    gepa_evaluator = make_gepa_evaluator(gen_lm, solver_lm, judge_lm)
    config = oa.GEPAConfig(
        engine=oa.EngineConfig(
            run_dir=str(OUTPUT_DIR / "gepa_run"),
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
        merge=None,  # NoMerge per "When Does GEPA Merge Help?"
    )

    result = oa.optimize_anything(
        seed_candidate=seed_candidate,
        evaluator=gepa_evaluator,
        dataset=train_tasks,
        valset=val_tasks,
        objective=(
            "2022 개정 교육과정 통합과학1·2 사설 문항 생성 프롬프트를 진화시켜, "
            "보지 못한 성취기준(Topic-Disjoint)에서도 ① 하드게이트 통과 ② 블라인드 솔버 정답 일치 및 무모호성 "
            "③ 핵심 명제 정합성 ④ 단과 금지선 준수 ⑤ 과학적 엄밀성 ⑥ 기출 비복제 참신성을 최대화하라."
        ),
        background=(
            "모든 문항은 이미지 없이 순수 텍스트와 Markdown 표/실험과정만으로 풀 수 있어야 하며, "
            "평가원 2028 예시문항 문체(<보기> ㄱ/ㄴ/ㄷ + 5지선다 ①~⑤)를 따른다. "
            "학습 성취기준의 구체적 답이나 사례를 프롬프트에 암기하지 말고, 모든 통합과학 성취기준에 일반화되는 출제 규칙만 개선하라."
        ),
        config=config,
    )

    best_candidate = result.best_candidate
    print(f"[STEP 2/3] GEPA finished! Best val score (during search): {max(result.val_aggregate_scores):.4f}", flush=True)

    # STEP 3: Generate final Batch 1 (all 4 unseen val tasks + 2 train tasks = 6 items) with best_candidate
    final_tasks = val_tasks + train_tasks[:2]
    print(f"[STEP 3/3] Generating final Batch 1 ({len(final_tasks)} items) with evolved candidate...", flush=True)
    final_avg, final_records = _evaluate_split(best_candidate, final_tasks, gen_lm, solver_lm, judge_lm)
    val_only_records = [r for r in final_records if r["task_id"].startswith("val_")]
    gepa_val_avg = round(sum(r["score"] for r in val_only_records) / max(1, len(val_only_records)), 4)

    elapsed_total = round(time.perf_counter() - t_start, 2)
    gepa_summary = {
        "elapsed_seconds": elapsed_total,
        "gen_model": gen_model,
        "solver_model": solver_model,
        "judge_model": judge_model,
        "reflection_model": reflection_model,
        "max_metric_calls": max_metric_calls,
        "baseline_val_avg": baseline_avg,
        "gepa_search_best_val": max(result.val_aggregate_scores),
        "gepa_final_val_avg": gepa_val_avg,
        "gepa_final_batch6_avg": final_avg,
        "val_aggregate_scores": result.val_aggregate_scores,
        "num_candidates": len(result.candidates),
        "seed_candidate": SEED_CANDIDATE,
        "best_candidate": best_candidate,
        "usage": {
            "gen_lm": gen_lm.stats.summary(),
            "solver_lm": solver_lm.stats.summary(),
            "judge_lm": judge_lm.stats.summary(),
            "reflection_lm": refl_lm.stats.summary(),
        },
    }
    (OUTPUT_DIR / "gepa_result.json").write_text(json.dumps(gepa_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "batch1_items.json").write_text(json.dumps(final_records, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "batch1_exam.md").write_text(
        _render_exam_markdown(
            final_records,
            "Phase 2 Lean GEPA 1-Batch 최종 산출물 (6문항)",
            baseline_val_avg=baseline_avg,
            gepa_val_avg=gepa_val_avg,
        ),
        encoding="utf-8",
    )
    _export_human_review_sheet(final_records, OUTPUT_DIR / "human_review_sheet.json")
    print(
        f"[DONE] Total {elapsed_total}s | Baseline val={baseline_avg:.4f} -> GEPA val={gepa_val_avg:.4f} | "
        f"Batch1(6 items) avg={final_avg:.4f}",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 2 Lean GEPA 1-Batch Pipeline")
    parser.add_argument("--mode", choices=["smoke", "baseline", "gepa"], default="gepa")
    parser.add_argument("--gen-model", default=DEFAULT_GEN_MODEL)
    parser.add_argument("--solver-model", default=DEFAULT_SOLVER_MODEL)
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL)
    parser.add_argument("--reflection-model", default=DEFAULT_REFLECTION_MODEL)
    parser.add_argument("--max-metric-calls", type=int, default=24)
    parser.add_argument("--max-workers", type=int, default=2)
    parser.add_argument("--seed-from-json", default=None, help="Optional gepa_result.json path to continue from best_candidate")
    args = parser.parse_args()

    if args.mode == "smoke":
        run_smoke(args.gen_model)
    elif args.mode == "baseline":
        run_baseline(args.gen_model, args.solver_model, args.judge_model)
    else:
        run_gepa_pipeline(
            gen_model=args.gen_model,
            solver_model=args.solver_model,
            judge_model=args.judge_model,
            reflection_model=args.reflection_model,
            max_metric_calls=args.max_metric_calls,
            max_workers=args.max_workers,
            seed_from_json=args.seed_from_json,
        )


if __name__ == "__main__":
    main()
