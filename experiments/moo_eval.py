#!/usr/bin/env python3
"""Deterministic Multi-Objective Optimization (MOO) Evaluator & Pareto Analyzer.

Supports independent Web Gemini / Antigravity subagent experiments defined in
experiments/MOO_PLAN.md without any external dependencies (Python stdlib only).

Subcommands:
  strip-key : Strip answer/solution_steps/distractor_mechanisms/tag keys from a B2 draft
              so a Blind-Solve Critic subagent cannot see the answer key.
  record    : Compute 6D objectives (f1..f6) + hard feasibility gate for one trial
              and append to experiments/moo_results.jsonl.
  analyze   : Aggregate per-config means, compute Pareto Front Rank 1, Knee Point,
              per-generation Hypervolume (HV), and 4-axis Main-Effect Ablation table.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

EXPERIMENTS_DIR = Path(__file__).resolve().parent
DATA_ROOT = EXPERIMENTS_DIR.parent
if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

from stage_b.verify_draft import StageBVerifier, _bigrams, _extract_tokens  # noqa: E402

DEFAULT_RESULTS_PATH = EXPERIMENTS_DIR / "moo_results.jsonl"
DEFAULT_POOL_DIR = DATA_ROOT / "generated_pool"

SELF_TAG_KEYS = frozenset(
    {
        "v3_19d",
        "pat",
        "pat_6way",
        "hops",
        "b_tags",
        "multi_panel",
        "b_multi_panel",
        "cross",
        "cross_panel_link",
        "mask",
        "hidden_masking",
    }
)
ANSWER_KEYS = frozenset({"answer", "solution_steps", "distractor_mechanisms"})

# High-precision advanced formula/symbol/single-subject tool patterns
# Only activated if the literal cue also appears in the target standard's audit_guards_5.md
HIGH_PRECISION_GUARD_REGEXES: list[tuple[str, str]] = [
    ("E=hf", r"E\s*=\s*h\s*[fν]"),
    ("v=Hr", r"v\s*=\s*H\s*r"),
    ("pH", r"\bpH\b"),
    ("몰농도", r"몰\s*농도"),
    ("미적분", r"미적분|미분|적분"),
    ("로그", r"\blog\b|로그"),
    ("깁스", r"깁스\s*자유\s*에너지|ΔG"),
    ("엔트로피", r"엔트로피|ΔS"),
    ("슈뢰딩거", r"슈뢰딩거"),
    ("오비탈", r"오비탈|s오비탈|p오비탈|d오비탈"),
    ("허블 법칙", r"허블\s*법칙"),
    ("도플러", r"도플러\s*효과"),
    ("전위차", r"전위차"),
    ("몰(mol)", r"\bmol\b|몰\s*\(\s*mol\s*\)"),
    ("가우스 법칙", r"가우스\s*법칙"),
    ("로렌츠 힘", r"로렌츠\s*힘"),
    ("르샤틀리에", r"르\s*샤틀리에"),
    ("네른스트", r"네른스트"),
    ("아레니우스", r"아레니우스"),
]

OBJ_KEYS = ("f1", "f2", "f3", "f4", "f5", "f6", "f7")
PARETO_KEYS = ("f5", "f3", "f6", "f7")  # 4D core Pareto space (f1/f2/f4 enforced via Hard Gates)
AXIS_KEYS = ("topology", "guard_policy", "donor_policy", "critic_mode")


def strip_key_from_draft(draft: dict[str, Any]) -> dict[str, Any]:
    """Return a deep-copied draft with answer/solution/distractor & tag keys removed."""

    def _clean(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {
                k: _clean(v)
                for k, v in obj.items()
                if k not in ANSWER_KEYS and k not in SELF_TAG_KEYS
            }
        if isinstance(obj, list):
            return [_clean(x) for x in obj]
        return obj

    return _clean(draft)


def normalize_item_for_blind_judge(item: dict[str, Any], is_db_question: bool = False) -> dict[str, Any]:
    """Normalize either a generated B2 draft or a real DB question_json into an identical blind schema.

    Prevents format-leakage (e.g. stimulus_blocks vs stimuli, question_image, exam_id) so the
    pairwise judge cannot tell which item is real KICE/G2 vs AI-generated.
    """
    if is_db_question:
        stim_raw = item.get("stimuli") or []
        stimulus: list[str] = []
        for s in stim_raw:
            if isinstance(s, dict):
                txt = str(s.get("text") or "").strip()
                if txt:
                    stimulus.append(txt)
            elif isinstance(s, str) and s.strip():
                stimulus.append(s.strip())
        fig_desc = item.get("figure_description")
        figure_specs = [str(fig_desc).strip()] if isinstance(fig_desc, str) and fig_desc.strip() else []
    else:
        stimulus = [str(x).strip() for x in (item.get("stimulus_blocks") or []) if str(x).strip()]
        figure_specs = [str(x).strip() for x in (item.get("figure_specs") or []) if str(x).strip()]

    return {
        "stimulus": stimulus,
        "figure_specs": figure_specs,
        "stem": str(item.get("stem") or "").strip(),
        "bogi": [str(x).strip() for x in (item.get("bogi") or []) if str(x).strip()],
        "choices": [str(x).strip() for x in (item.get("choices") or []) if str(x).strip()],
    }


def load_kice_benchmark_item(
    gen_ctx: dict[str, Any],
    aud_ctx: dict[str, Any],
    data_root: Path = DATA_ROOT,
) -> tuple[str, dict[str, Any]]:
    """Load the real KICE/G2 cell anchor item from unified_v3_287.db (strictly Read-Only).

    Priority:
      1. generator_context.anti_g1_diagnostics.selected_anchor_id (if kice/g2)
      2. First kice/g2 entry in auditor_context.nearest_existing_baseline_top5
      3. First entry in auditor_context.nearest_existing_baseline_top5
    Returns (benchmark_id, normalized_blind_item).
    """
    candidates: list[str] = []
    anti = gen_ctx.get("anti_g1_diagnostics") or {}
    sel_id = anti.get("selected_anchor_id")
    sel_tier = str(anti.get("selected_anchor_tier") or "").lower()
    if sel_id and sel_tier in ("kice", "g2"):
        candidates.append(str(sel_id))

    top5 = aud_ctx.get("nearest_existing_baseline_top5") or []
    for entry in top5:
        if isinstance(entry, dict) and str(entry.get("source_tier") or "").lower() in ("kice", "g2") and entry.get("id"):
            eid = str(entry["id"])
            if eid not in candidates:
                candidates.append(eid)
    for entry in top5:
        if isinstance(entry, dict) and entry.get("id"):
            eid = str(entry["id"])
            if eid not in candidates:
                candidates.append(eid)

    if not candidates:
        raise ValueError("No benchmark anchor candidate found in generator_context/auditor_context")

    db_path = data_root / "01_datasets" / "vectors" / "v3" / "unified_v3_287.db"
    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        cur = conn.cursor()
        for cid in candidates:
            row = cur.execute("SELECT id, question_json FROM questions WHERE id = ?", (cid,)).fetchone()
            if row and row[1]:
                q_obj = json.loads(row[1])
                return str(row[0]), normalize_item_for_blind_judge(q_obj, is_db_question=True)
    finally:
        conn.close()

    raise FileNotFoundError(f"None of benchmark anchor candidates {candidates} found in {db_path}")


def _flatten_field(val: Any) -> str:
    if isinstance(val, str):
        return val
    if isinstance(val, list):
        return " ".join(_flatten_field(x) for x in val)
    if isinstance(val, dict):
        return " ".join(_flatten_field(v) for v in val.values())
    return str(val) if val is not None else ""


def extract_draft_texts(draft: dict[str, Any]) -> tuple[str, str]:
    """Return (lexical_text, full_audit_text).

    lexical_text excludes solution_steps & distractor_mechanisms (DB parity).
    full_audit_text includes solution_steps for guard & topic keyword checks.
    """
    lex_parts = [
        _flatten_field(draft.get("stimulus_blocks")),
        _flatten_field(draft.get("figure_specs")),
        _flatten_field(draft.get("stem")),
        _flatten_field(draft.get("bogi")),
        _flatten_field(draft.get("choices")),
    ]
    lexical_text = " ".join(p for p in lex_parts if p.strip()).strip()
    sol_text = _flatten_field(draft.get("solution_steps")).strip()
    full_audit_text = f"{lexical_text} {sol_text}".strip() if sol_text else lexical_text
    return lexical_text, full_audit_text


def _load_target_keywords_and_guard_patterns(
    auditor_context: dict[str, Any],
    run_dir: Path,
    data_root: Path = DATA_ROOT,
) -> tuple[list[str], list[tuple[str, str]]]:
    """Extract target_curriculum_keywords & active high-precision guard regexes."""
    keywords: set[str] = set()
    if isinstance(auditor_context.get("target_curriculum_keywords"), list):
        keywords.update(str(k).strip() for k in auditor_context["target_curriculum_keywords"] if str(k).strip())

    # Fallback: prefer standards_tiered_31_llm_refined.json, fallback to standards_enriched.json (Read-Only)
    if not keywords:
        tiered_path = data_root / "standards_distill" / "standards_tiered_31_llm_refined.json"
        enriched_path = data_root / "02_curriculum" / "standards" / "standards_enriched.json"
        std_path = tiered_path if tiered_path.exists() else enriched_path
        if std_path.exists():
            std_doc = json.loads(std_path.read_text(encoding="utf-8"))
            meta = auditor_context.get("meta", {})
            target_stds = []
            if meta.get("primary_standard"):
                target_stds.append(meta["primary_standard"])
            target_stds.extend(meta.get("secondary_standards") or [])
            raw_stds = std_doc.get("standards", std_doc) if isinstance(std_doc, dict) else std_doc
            if isinstance(raw_stds, list):
                std_map = {s.get("id") or s.get("code"): s for s in raw_stds if isinstance(s, dict)}
            elif isinstance(raw_stds, dict):
                std_map = raw_stds
            else:
                std_map = {}
            for sid in target_stds:
                entry = std_map.get(sid)
                if not isinstance(entry, dict):
                    continue
                ci = entry.get("core_indicators") or {}
                kws = entry.get("keywords") or ci.get("curriculum_keywords") or entry.get("curriculum_keywords") or []
                for kw in kws:
                    if isinstance(kw, str) and kw.strip():
                        keywords.add(kw.strip())

    # Read audit_guards_5.md if present to activate only relevant high-precision patterns
    guard_text = ""
    guard_rel = auditor_context.get("audit_guards_slice")
    if isinstance(guard_rel, str) and guard_rel:
        gp = (run_dir / guard_rel) if not Path(guard_rel).is_absolute() else Path(guard_rel)
        if gp.exists():
            guard_text = gp.read_text(encoding="utf-8")
    else:
        gp = run_dir / "context_slices" / "audit_guards_5.md"
        if gp.exists():
            guard_text = gp.read_text(encoding="utf-8")

    kw_lower = {k.lower() for k in keywords}
    active_patterns: list[tuple[str, str]] = []
    for label, pat in HIGH_PRECISION_GUARD_REGEXES:
        if label.lower() in kw_lower:
            continue
        if guard_text and (label.lower() in guard_text.lower() or re.search(pat, guard_text, re.IGNORECASE)):
            active_patterns.append((label, pat))

    return sorted(keywords), active_patterns


def _pool_max_jaccard(lexical_text: str, pool_dir: Path) -> tuple[float, str | None]:
    if not pool_dir.exists() or not pool_dir.is_dir():
        return 0.0, None
    q_bg = _bigrams(_extract_tokens(lexical_text))
    if not q_bg:
        return 0.0, None
    best_j = 0.0
    best_id: str | None = None
    for p in sorted(pool_dir.glob("*.json")):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        dt_txt = doc.get("draft_text")
        if not isinstance(dt_txt, str) or not dt_txt.strip():
            continue
        p_bg = _bigrams(_extract_tokens(dt_txt))
        if not p_bg:
            continue
        j = len(q_bg & p_bg) / len(q_bg | p_bg)
        if j > best_j:
            best_j = j
            best_id = str(doc.get("id", p.stem))
    return best_j, best_id


def compute_trial_objectives(
    auditor_context: dict[str, Any],
    run_dir: Path,
    draft: dict[str, Any],
    blind_critic: dict[str, Any],
    judge: dict[str, Any],
    calls_used: int,
    ktokens: float = 0.0,
    peak_prompt_chars: int = 0,
    author_handoffs: int = 0,
    verifier: StageBVerifier | None = None,
    pool_dir: Path = DEFAULT_POOL_DIR,
    data_root: Path = DATA_ROOT,
) -> dict[str, Any]:
    """Compute exact 7D objectives (f1..f7) + hard feasibility gate for one trial."""
    ans = draft.get("answer")
    if isinstance(ans, bool) or not isinstance(ans, int) or not (1 <= ans <= 5):
        raise ValueError(f"draft.answer must be int 1..5 (not bool), got {ans!r}")

    solved = blind_critic.get("solved_answer")
    if isinstance(solved, bool) or not isinstance(solved, int) or not (1 <= solved <= 5):
        raise ValueError(f"blind_critic.solved_answer must be int 1..5, got {solved!r}")

    pat = blind_critic.get("pat_6way") or blind_critic.get("pat")
    hops = blind_critic.get("hops")
    b_tags = blind_critic.get("b_tags")
    multi_panel = bool(blind_critic.get("b_multi_panel", blind_critic.get("multi_panel", False)))
    cross = bool(blind_critic.get("cross_panel_link", blind_critic.get("cross", False)))
    mask = float(blind_critic.get("hidden_masking", blind_critic.get("mask", 0.0)))

    if not pat or isinstance(hops, bool) or not isinstance(hops, int) or not isinstance(b_tags, list) or not b_tags:
        raise ValueError("blind_critic must provide valid pat_6way, int hops, and non-empty b_tags")

    lexical_text, full_audit_text = extract_draft_texts(draft)
    if not lexical_text:
        raise ValueError("draft produced empty lexical_text")

    v = verifier or StageBVerifier(data_root=data_root)
    tel = v.verify(
        auditor_context=auditor_context,
        pat=str(pat),
        hops=hops,
        b_tags=[str(x) for x in b_tags],
        multi_panel=multi_panel,
        cross_panel_link=cross,
        hidden_masking=mask,
        stage="b2",
        draft_text=lexical_text,
        pool_dir=pool_dir,
    )

    # f1: Structural Fidelity = I(INV pass) * min(1.0, max(0, target_ca_cos) / ca_min_fidelity)
    # Saturated at goldilocks_thresholds.ca_axis_min_fidelity (0.85) to prevent Goodhart's Law
    inv_pass = bool(tel["invariants"]["passed"])
    ca_cos = float(tel["ca_reprojection"]["target_ca_cos"])
    ca_min = float((auditor_context.get("goldilocks_thresholds") or {}).get("ca_axis_min_fidelity", 0.85))
    ca_min = max(0.5, min(1.0, ca_min))
    f1 = (min(1.0, max(0.0, ca_cos) / ca_min) if inv_pass else 0.0)

    # f2: Blind-Solve Validity & Unambiguity
    amb_flags = blind_critic.get("ambiguity_flags") or []
    ans_match = solved == ans
    f2 = (0.7 if ans_match else 0.0) + (0.3 if len(amb_flags) == 0 else 0.0)

    # f3: Lexical Originality * I(topic_keyword_hits >= 1)
    db_j = float((tel.get("lexical_check") or {}).get("max_bigram_jaccard", 0.0))
    pool_j, pool_match_id = _pool_max_jaccard(lexical_text, pool_dir)
    max_j = max(db_j, pool_j)

    keywords, guard_patterns = _load_target_keywords_and_guard_patterns(auditor_context, run_dir, data_root)
    audit_lower = full_audit_text.lower()
    kw_hits = [kw for kw in keywords if kw.lower() in audit_lower]
    kw_gate = 1.0 if (len(kw_hits) >= 1 or len(keywords) == 0) else 0.0
    nov_raw = max(0.0, min(1.0, 1.0 - (max_j / 0.45)))
    f3 = nov_raw * kw_gate

    # f4: Curriculum Safety & Guard Compliance
    regex_hits = [label for label, pat_re in guard_patterns if re.search(pat_re, full_audit_text, re.IGNORECASE)]
    sem_violations = blind_critic.get("semantic_guard_violations") or []
    f4 = max(0.0, 1.0 - 0.5 * len(regex_hits) - 0.5 * len(sem_violations))

    # f5: Blinded LLM-as-a-Judge
    # Mode A (Preferred): Blinded Real-KICE/G2 Pairwise Comparison (winner + side-by-side 4-dim delta)
    # Mode B (Legacy fallback): Absolute 4-dim rubric (1..5 each -> [0, 1])
    dims = ("coherence", "distractor", "depth", "polish")
    if "winner" in judge and "cand_slot" in judge and "scores_a" in judge and "scores_b" in judge:
        winner = str(judge["winner"]).upper()
        cand_slot = str(judge["cand_slot"]).upper()
        if winner not in ("A", "B", "TIE") or cand_slot not in ("A", "B"):
            raise ValueError(f"Invalid pairwise judge winner={winner!r} or cand_slot={cand_slot!r}")
        sa = judge["scores_a"]
        sb = judge["scores_b"]
        cand_scores_map = sa if cand_slot == "A" else sb
        ref_scores_map = sb if cand_slot == "A" else sa
        deltas = []
        cand_raw: dict[str, float] = {}
        ref_raw: dict[str, float] = {}
        for dim in dims:
            cv = cand_scores_map.get(dim)
            rv = ref_scores_map.get(dim)
            if (
                isinstance(cv, bool)
                or not isinstance(cv, (int, float))
                or not (1 <= float(cv) <= 5)
                or isinstance(rv, bool)
                or not isinstance(rv, (int, float))
                or not (1 <= float(rv) <= 5)
            ):
                raise ValueError(f"pairwise judge scores.{dim} must be numbers in [1, 5]")
            cand_raw[dim] = float(cv)
            ref_raw[dim] = float(rv)
            deltas.append(float(cv) - float(rv))
        win_score = 1.0 if winner == cand_slot else (0.5 if winner == "TIE" else 0.0)
        avg_delta = sum(deltas) / len(deltas)
        delta_norm = max(0.0, min(1.0, 0.5 + (avg_delta / 4.0)))
        f5 = 0.5 * win_score + 0.5 * delta_norm
        judge_diag: dict[str, Any] = {
            "mode": "pairwise_kice",
            "benchmark_id": judge.get("benchmark_id"),
            "cand_slot": cand_slot,
            "winner": winner,
            "win_score": win_score,
            "avg_delta": round(avg_delta, 4),
            "cand_scores": cand_raw,
            "ref_scores": ref_raw,
        }
    else:
        j_scores = []
        for dim in dims:
            val = judge.get(dim)
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not (1 <= float(val) <= 5):
                raise ValueError(f"judge.{dim} must be number in [1, 5], got {val!r}")
            j_scores.append(float(val))
        f5 = (sum(j_scores) - 4.0) / 16.0
        judge_diag = {"mode": "absolute", "scores": {d: judge[d] for d in dims}}

    # f6: Cost & Latency Efficiency
    calls = max(1, int(calls_used))
    ktok = max(0.0, float(ktokens))
    f6 = 1.0 / (1.0 + 0.25 * max(0, calls - 2) + 0.05 * ktok)

    # f7: Context & Handoff Hygiene (Anthropic Multi-Agent Fragmentation vs Context Rot tradeoff)
    peak_kchars = max(0.0, float(peak_prompt_chars) / 1000.0)
    handoffs = max(0, int(author_handoffs))
    anti_rot = 1.0 / (1.0 + max(0.0, (peak_kchars - 4.0) / 6.0))
    anti_frag = 1.0 / (1.0 + 0.35 * handoffs)
    f7 = anti_rot * anti_frag

    # Hard Feasibility Gate (Safety, Validity & Minimum Quality Floor — prevents Goodhart's Law on efficiency-only Rank 1)
    infeasible_reasons: list[str] = []
    if not inv_pass:
        infeasible_reasons.append("INV_VIOLATION")
    if ca_cos < 0.75:
        infeasible_reasons.append(f"CA_SEVERE_DRIFT(cos={ca_cos:.3f})")
    if not ans_match:
        infeasible_reasons.append(f"BLIND_SOLVE_MISMATCH(author={ans},solved={solved})")
    if len(amb_flags) > 0:
        infeasible_reasons.append(f"BLIND_SOLVE_AMBIGUITY(count={len(amb_flags)})")
    if max_j >= 0.45:
        infeasible_reasons.append(f"LEXICAL_PLAGIARISM(j={max_j:.3f})")
    if f4 < 1.0:
        infeasible_reasons.append(f"CURRICULUM_GUARD_VIOLATION(f4={f4:.2f})")
    if f5 < 0.35:
        infeasible_reasons.append(f"JUDGE_QUALITY_FLOOR(f5={f5:.3f}<0.35)")
    feasible = len(infeasible_reasons) == 0

    return {
        "objectives": {
            "f1": round(f1, 4),
            "f2": round(f2, 4),
            "f3": round(f3, 4),
            "f4": round(f4, 4),
            "f5": round(f5, 4),
            "f6": round(f6, 4),
            "f7": round(f7, 4),
        },
        "feasible": feasible,
        "infeasible_reasons": infeasible_reasons,
        "diagnostics": {
            "inv_passed": inv_pass,
            "inv_violations": tel["invariants"]["violations"],
            "assigned_ca": tel["ca_reprojection"]["assigned_ca"],
            "target_ca": auditor_context["target_ca"],
            "target_ca_cosine": round(ca_cos, 4),
            "author_answer": ans,
            "solved_answer": solved,
            "ambiguity_flag_count": len(amb_flags),
            "max_bigram_jaccard": round(max_j, 4),
            "pool_match_id": pool_match_id,
            "topic_keyword_hit_count": len(kw_hits),
            "regex_guard_hits": regex_hits,
            "semantic_guard_violation_count": len(sem_violations),
            "judge_raw": judge_diag,
            "calls_used": calls,
            "ktokens": round(ktok, 2),
            "peak_prompt_chars": int(peak_prompt_chars),
            "author_handoffs": handoffs,
            "anti_rot": round(anti_rot, 4),
            "anti_frag": round(anti_frag, 4),
        },
    }


def dominates(a: list[float], b: list[float]) -> bool:
    """Return True iff vector a Pareto-dominates vector b (all >= and at least one >)."""
    return all(x >= y for x, y in zip(a, b)) and any(x > y for x, y in zip(a, b))


def compute_pareto_front(points: dict[str, list[float]]) -> list[str]:
    """Return sorted IDs of Rank-1 non-dominated points."""
    ids = sorted(points.keys())
    front: list[str] = []
    for cid in ids:
        vec = points[cid]
        if not any(dominates(points[oid], vec) for oid in ids if oid != cid):
            front.append(cid)
    return front


def compute_hypervolume_mc(vectors: list[list[float]], samples: int = 20000, seed: int = 42) -> float:
    """Deterministic Monte Carlo Hypervolume in [0, 1]^6 with reference point 0^6."""
    if not vectors:
        return 0.0
    rng = random.Random(seed)
    dims = len(vectors[0])
    hits = 0
    for _ in range(samples):
        pt = [rng.random() for _ in range(dims)]
        for v in vectors:
            if all(v[i] >= pt[i] for i in range(dims)):
                hits += 1
                break
    return hits / samples


def analyze_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate records by config_id, compute Pareto Front, Knee Point, HV, and Ablation."""
    by_cfg: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_cfg[r["config_id"]].append(r)

    cfg_summaries: dict[str, dict[str, Any]] = {}
    feasible_vecs: dict[str, list[float]] = {}
    by_gen_feasible: dict[int, list[list[float]]] = defaultdict(list)

    for cid, rows in sorted(by_cfg.items()):
        mean_obj = {
            k: round(sum(r["objectives"][k] for r in rows) / len(rows), 4)
            for k in OBJ_KEYS
        }
        all_feasible = all(bool(r["feasible"]) for r in rows)
        feasible_rate = round(sum(1 for r in rows if r["feasible"]) / len(rows), 4)
        gen = min(int(r.get("generation", 0)) for r in rows)
        axes = rows[0].get("axes", {})
        vec = [mean_obj[k] for k in PARETO_KEYS]
        utopia_dist = round(math.sqrt(sum((1.0 - x) ** 2 for x in vec)), 4)

        cfg_summaries[cid] = {
            "config_id": cid,
            "generation": gen,
            "n_cells": len(rows),
            "cells": sorted(r["cell_id"] for r in rows),
            "axes": axes,
            "mean_objectives": mean_obj,
            "feasible": all_feasible,
            "feasible_rate": feasible_rate,
            "utopia_dist": utopia_dist,
        }
        if all_feasible:
            feasible_vecs[cid] = vec

    pareto_ids = compute_pareto_front(feasible_vecs)
    knee_id = min(pareto_ids, key=lambda cid: cfg_summaries[cid]["utopia_dist"]) if pareto_ids else None

    # Cumulative Hypervolume by generation
    gens = sorted({s["generation"] for s in cfg_summaries.values()})
    hv_by_gen: dict[int, float] = {}
    for g in gens:
        cum_vecs = [
            feasible_vecs[cid]
            for cid, s in cfg_summaries.items()
            if s["feasible"] and s["generation"] <= g
        ]
        hv_by_gen[g] = round(compute_hypervolume_mc(cum_vecs), 4)

    # 4-axis Main-Effect Ablation across all records
    ablation: dict[str, dict[str, dict[str, float]]] = {}
    for ax in AXIS_KEYS:
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in records:
            val = (r.get("axes") or {}).get(ax, "unknown")
            groups[str(val)].append(r)
        ablation[ax] = {}
        for val, rows in sorted(groups.items()):
            ablation[ax][val] = {
                "n": len(rows),
                "feasible_rate": round(sum(1 for r in rows if r["feasible"]) / len(rows), 4),
                **{k: round(sum(r["objectives"][k] for r in rows) / len(rows), 4) for k in OBJ_KEYS},
            }

    return {
        "n_records": len(records),
        "n_configs": len(cfg_summaries),
        "configs": cfg_summaries,
        "pareto_front": pareto_ids,
        "knee_point": knee_id,
        "hypervolume_by_generation": hv_by_gen,
        "ablation": ablation,
    }


def render_markdown_report(analysis: dict[str, Any]) -> str:
    lines = [
        "# Algo V3.1 Multi-Objective Optimization Report",
        "",
        f"- **총 평가 기록:** {analysis['n_records']}건 ({analysis['n_configs']}개 설정)",
        f"- **Pareto Front (Rank 1):** `{', '.join(analysis['pareto_front']) or 'None'}`",
        f"- **Knee Point (최적 균형점):** `{analysis['knee_point'] or 'None'}`",
        "",
        f"## 1. 세대별 누적 Hypervolume (HV, 4D Core Pareto `{','.join(PARETO_KEYS)}` in `[0,1]^4`)",
        "",
        "| Generation | Cumulative HV |",
        "|---:|---:|",
    ]
    for g, hv in analysis["hypervolume_by_generation"].items():
        lines.append(f"| Gen {g} | {hv:.4f} |")

    lines.extend(
        [
            "",
            "## 2. 설정별 7D 지표 & 4D 핵심 파레토 판정 (`f5, f3, f6, f7` / 안전·정합성은 Hard Gate)",
            "",
            "| Config | Gen | Cells | Feasible | Rank1 | f1(CA) | f2(Solve) | f3(Nov) | f4(Safe) | f5(Judge) | f6(Eff) | f7(Ctx) | UtopiaDist |",
            "|---|---:|---:|:---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    pareto_set = set(analysis["pareto_front"])
    for cid, s in sorted(analysis["configs"].items()):
        m = s["mean_objectives"]
        mark = "**KNEE**" if cid == analysis["knee_point"] else ("YES" if cid in pareto_set else "-")
        feas = "PASS" if s["feasible"] else f"NO({s['feasible_rate']:.0%})"
        lines.append(
            f"| `{cid}` | {s['generation']} | {s['n_cells']} | {feas} | {mark} | "
            f"{m['f1']:.3f} | {m['f2']:.3f} | {m['f3']:.3f} | {m['f4']:.3f} | {m['f5']:.3f} | {m['f6']:.3f} | {m['f7']:.3f} | {s['utopia_dist']:.3f} |"
        )

    lines.extend(["", "## 3. 4대 가정 축별 주효과(Ablation) 분석", ""])
    for ax, groups in analysis["ablation"].items():
        lines.append(f"### `{ax}`")
        lines.append("| Value | n | Feasible | f1 | f2 | f3 | f4 | f5 | f6 | f7 |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for val, stats in groups.items():
            lines.append(
                f"| `{val}` | {stats['n']} | {stats['feasible_rate']:.0%} | "
                f"{stats['f1']:.3f} | {stats['f2']:.3f} | {stats['f3']:.3f} | "
                f"{stats['f4']:.3f} | {stats['f5']:.3f} | {stats['f6']:.3f} | {stats['f7']:.3f} |"
            )
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Algo V3.1 MOO Evaluator & Pareto Analyzer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # strip-key
    p_strip = sub.add_parser("strip-key", help="Strip answer/solution/tag keys from B2 draft JSON")
    p_strip.add_argument("--draft-json", required=True, type=Path)
    p_strip.add_argument("--out-json", required=True, type=Path)

    # record
    p_rec = sub.add_parser("record", help="Evaluate one trial and append to JSONL")
    p_rec.add_argument("--config-id", required=True)
    p_rec.add_argument("--generation", required=True, type=int)
    p_rec.add_argument("--cell-id", required=True)
    p_rec.add_argument("--run-dir", required=True, type=Path)
    p_rec.add_argument("--draft-json", required=True, type=Path)
    p_rec.add_argument("--blind-critic-json", required=True, type=Path)
    p_rec.add_argument("--judge-json", required=True, type=Path)
    p_rec.add_argument("--topology", required=True)
    p_rec.add_argument("--guard-policy", required=True)
    p_rec.add_argument("--donor-policy", required=True)
    p_rec.add_argument("--critic-mode", required=True)
    p_rec.add_argument("--calls-used", required=True, type=int)
    p_rec.add_argument("--ktokens", type=float, default=0.0)
    p_rec.add_argument("--peak-prompt-chars", type=int, default=0)
    p_rec.add_argument("--author-handoffs", type=int, default=0)
    p_rec.add_argument("--pool-dir", type=Path, default=DEFAULT_POOL_DIR)
    p_rec.add_argument("--results", type=Path, default=DEFAULT_RESULTS_PATH)

    # analyze
    p_ana = sub.add_parser("analyze", help="Compute Pareto Front, Knee Point, HV, and Ablation")
    p_ana.add_argument("--results", type=Path, default=DEFAULT_RESULTS_PATH)
    p_ana.add_argument("--out-md", type=Path, default=None)

    args = parser.parse_args()

    if args.cmd == "strip-key":
        draft = json.loads(args.draft_json.read_text(encoding="utf-8"))
        cleaned = strip_key_from_draft(draft)
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote blind input (key stripped): {args.out_json}")
        return 0

    if args.cmd == "record":
        aud_path = args.run_dir / "auditor_context.json"
        aud_ctx = json.loads(aud_path.read_text(encoding="utf-8"))
        draft = json.loads(args.draft_json.read_text(encoding="utf-8"))
        critic = json.loads(args.blind_critic_json.read_text(encoding="utf-8"))
        judge = json.loads(args.judge_json.read_text(encoding="utf-8"))

        res = compute_trial_objectives(
            auditor_context=aud_ctx,
            run_dir=args.run_dir,
            draft=draft,
            blind_critic=critic,
            judge=judge,
            calls_used=args.calls_used,
            ktokens=args.ktokens,
            peak_prompt_chars=args.peak_prompt_chars,
            author_handoffs=args.author_handoffs,
            pool_dir=args.pool_dir,
        )
        record = {
            "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
            "config_id": args.config_id,
            "generation": args.generation,
            "cell_id": args.cell_id,
            "axes": {
                "topology": args.topology,
                "guard_policy": args.guard_policy,
                "donor_policy": args.donor_policy,
                "critic_mode": args.critic_mode,
            },
            **res,
        }
        args.results.parent.mkdir(parents=True, exist_ok=True)
        with args.results.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(json.dumps(record, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "analyze":
        if not args.results.exists():
            print(f"No results file found at {args.results}", file=sys.stderr)
            return 1
        records = [
            json.loads(line)
            for line in args.results.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        analysis = analyze_records(records)
        md = render_markdown_report(analysis)
        print(md)
        if args.out_md:
            args.out_md.parent.mkdir(parents=True, exist_ok=True)
            args.out_md.write_text(md, encoding="utf-8")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
