"""GEPA 0.1.4 compatible MOO selector, regularized acceptance, Bootstrap MDL, and purified ReflectionLM."""

from __future__ import annotations

import random
import re
from typing import Any, Callable

from dynamic_qd_archive import compute_crowding_distances, dominates

SCORE_AXES: tuple[str, ...] = (
    "z_core_depth",
    "z_new_novelty",
    "bogi_distractor",
    "anchor_fidelity",
    "conciseness_and_cleanliness",
)

COMPONENT_CHAR_BUDGETS: dict[str, int] = {
    "z_core_design_prompt": 1500,
    "item_realization_prompt": 1400,
    "golden_rules_prompt": 1000,
}


def non_dominated_indices(
    objective_vectors: list[dict[str, float]],
    axes: tuple[str, ...] = SCORE_AXES,
) -> list[int]:
    """Return indices of all true non-dominated candidates across `axes`."""
    if not objective_vectors:
        return []
    front: list[int] = []
    for i, vec_i in enumerate(objective_vectors):
        if not any(
            j != i and dominates(objective_vectors[j], vec_i, axes)
            for j in range(len(objective_vectors))
        ):
            front.append(i)
    return front


class NonDominatedSelector:
    """GEPA CandidateSelector using true non-dominated Pareto front + clipped NSGA-II crowding."""

    def __init__(
        self,
        axes: tuple[str, ...] = SCORE_AXES,
        seed: int = 42,
        boundary_cap: float = 2.0,
    ) -> None:
        self.axes = axes
        self.rng = random.Random(seed)
        self.boundary_cap = boundary_cap

    def select_candidate_idx(self, state: Any) -> int:
        n = len(getattr(state, "program_candidates", []))
        if n <= 1:
            return 0

        obj_scores: list[dict[str, float]] = list(getattr(state, "prog_candidate_objective_scores", []) or [])
        all_zero_objs = bool(obj_scores) and all(
            all(abs(float(v)) <= 1e-12 for v in d.values()) for d in obj_scores
        )
        if len(obj_scores) != n or all(not d for d in obj_scores) or all_zero_objs:
            full_scores = list(getattr(state, "program_full_scores_val_set", []) or [])
            if len(full_scores) == n:
                best_val = max(full_scores)
                best_idxs = [i for i, s in enumerate(full_scores) if s >= best_val - 1e-9]
                return self.rng.choice(best_idxs)
            return self.rng.randrange(n)

        front_idxs = non_dominated_indices(obj_scores, self.axes)
        if not front_idxs:
            return 0
        if len(front_idxs) == 1:
            return front_idxs[0]

        entries = [{"scores": obj_scores[i]} for i in front_idxs]
        weights = compute_crowding_distances(entries, self.axes, boundary_cap=self.boundary_cap)
        # Ensure strictly positive finite weights for random.choices
        safe_weights = [max(0.1, min(self.boundary_cap * len(self.axes), float(w))) for w in weights]
        return self.rng.choices(front_idxs, weights=safe_weights, k=1)[0]


def _extract_leakage_count(eval_obj: Any) -> int:
    if eval_obj is None:
        return 0
    total = 0
    for traj in getattr(eval_obj, "trajectories", None) or []:
        if isinstance(traj, dict):
            total += int(traj.get("train_ngram_leakage", 0) or 0)
    return total


def _count_valid(eval_obj: Any) -> int:
    if eval_obj is None:
        return 0
    trajs = getattr(eval_obj, "trajectories", None) or []
    explicit_flags = [t.get("validity_passed") for t in trajs if isinstance(t, dict) and "validity_passed" in t]
    if explicit_flags:
        return sum(1 for f in explicit_flags if bool(f))
    scores = list(getattr(eval_obj, "scores", None) or [])
    return sum(1 for s in scores if float(s) >= 0.19)


def _extract_validity_all(eval_obj: Any) -> bool:
    if eval_obj is None:
        return False
    trajs = getattr(eval_obj, "trajectories", None) or []
    explicit_flags = [t.get("validity_passed") for t in trajs if isinstance(t, dict) and "validity_passed" in t]
    if explicit_flags:
        return all(bool(f) for f in explicit_flags)
    scores = list(getattr(eval_obj, "scores", None) or [])
    if not scores:
        return False
    # In evaluator.py, validity_passed yields score >= 0.20 (failed L1/L2/L3-validity <= 0.15)
    return all(float(s) >= 0.19 for s in scores)


def _mean_objectives(eval_obj: Any, axes: tuple[str, ...]) -> dict[str, float]:
    obj_list = list(getattr(eval_obj, "objective_scores", None) or [])
    if not obj_list:
        return {}
    out: dict[str, float] = {}
    for k in axes:
        vals = [float(d.get(k, 0.0)) for d in obj_list if isinstance(d, dict)]
        if vals:
            out[k] = sum(vals) / len(vals)
    return out


class RegularizedAcceptanceCriterion:
    """Acceptance criterion with gate-climbing support, length regularization, and leakage guard."""

    def __init__(
        self,
        axes: tuple[str, ...] = SCORE_AXES,
        eps_discrete: float = 0.02,
        eps_continuous: float = 0.03,
    ) -> None:
        self.axes = axes
        self.eps_discrete = eps_discrete
        self.eps_continuous = eps_continuous
        self._last_reason: str = ""

    def reject_reason(self, proposal: Any, state: Any) -> str:
        return self._last_reason or "Did not satisfy regularized multi-objective acceptance."

    def should_accept(self, proposal: Any, state: Any) -> bool:
        before_scores = list(getattr(proposal, "subsample_scores_before", None) or [])
        after_scores = list(getattr(proposal, "subsample_scores_after", None) or [])
        old_sum = sum(float(x) for x in before_scores)
        new_sum = sum(float(x) for x in after_scores)
        n = max(1, len(after_scores))
        delta_mean = (new_sum - old_sum) / n

        eval_before = getattr(proposal, "eval_before", None)
        eval_after = getattr(proposal, "eval_after", None)

        # 1) Gate-climbing phase (validity not yet reached): reject valid-count regression, accept strict scalar progress
        valid_count_before = _count_valid(eval_before)
        valid_count_after = _count_valid(eval_after)
        if valid_count_after < valid_count_before:
            self._last_reason = (
                f"Rejected validity count regression ({valid_count_before} -> {valid_count_after})."
            )
            return False
        before_valid = _extract_validity_all(eval_before)
        after_valid = _extract_validity_all(eval_after)
        if before_valid and not after_valid:
            self._last_reason = "Rejected regression from valid to invalid state."
            return False
        if not before_valid and not after_valid:
            if new_sum > old_sum + 1e-9:
                return True
            self._last_reason = f"Gate progress did not improve ({old_sum:.3f} -> {new_sum:.3f})."
            return False

        # 2) Train n-gram leakage guard
        leak_before = _extract_leakage_count(eval_before)
        leak_after = _extract_leakage_count(eval_after)
        if leak_after > leak_before:
            self._last_reason = f"Train n-gram leakage increased ({leak_before} -> {leak_after})."
            return False

        # 3) Length regularization (-8% tie-break accept, +15% bloat reject)
        parent_ids = list(getattr(proposal, "parent_program_ids", None) or [0])
        parent_idx = parent_ids[0] if parent_ids else 0
        cands = getattr(state, "program_candidates", []) or []
        old_cand = cands[parent_idx] if 0 <= parent_idx < len(cands) else {}
        new_cand = getattr(proposal, "candidate", {}) or {}
        old_len = sum(len(str(v)) for v in old_cand.values())
        new_len = sum(len(str(v)) for v in new_cand.values())
        len_ratio = (new_len - old_len) / max(1, old_len)

        if len_ratio > 0.15 and delta_mean < 0.05:
            self._last_reason = (
                f"Rejected prompt bloat (+{len_ratio * 100:.1f}% chars) with insufficient gain (Δ={delta_mean:.3f})."
            )
            return False

        if len_ratio <= -0.08 and delta_mean >= -1e-6:
            return True

        # 4) Epsilon-dominance AnyObjectiveImproved on quality axes (blocks noise & tradeoff bloat)
        obj_before = _mean_objectives(eval_before, self.axes)
        obj_after = _mean_objectives(eval_after, self.axes)
        quality_axes = tuple(k for k in self.axes if k != "conciseness_and_cleanliness") or self.axes
        any_improved = False
        if obj_before and obj_after:
            any_improved = any(
                obj_after.get(k, 0.0)
                > obj_before.get(k, 0.0) + (self.eps_continuous if k == "z_new_novelty" else self.eps_discrete)
                for k in quality_axes
            )

        if len_ratio > 0.0:
            if (any_improved and delta_mean >= 0.0) or delta_mean >= 0.02:
                return True
            self._last_reason = (
                f"Rejected prompt growth ({len_ratio:+.2%}) without meaningful gain (Δ={delta_mean:.3f})."
            )
            return False

        if any_improved and delta_mean >= -0.02:
            return True

        if new_sum > old_sum + 1e-9:
            return True

        self._last_reason = f"No objective or scalar improvement (Δ={delta_mean:.3f}, len_ratio={len_ratio:+.2%})."
        return False


def select_winner_bootstrap_mdl(
    candidates: list[dict[str, str]],
    val_task_objectives: list[dict[str, dict[str, float]]],
    axes: tuple[str, ...] = SCORE_AXES,
    n_bootstrap: int = 200,
    seed: int = 42,
) -> int:
    """Select final winning candidate via B=200 bootstrap over 5-axis val scores + MDL tiebreaker."""
    if not candidates:
        return 0
    if len(candidates) == 1:
        return 0

    task_ids = sorted({tid for per_cand in val_task_objectives for tid in per_cand.keys()})
    if not task_ids:
        return min(range(len(candidates)), key=lambda i: sum(len(v) for v in candidates[i].values()))

    rng = random.Random(seed)
    win_counts = [0.0] * len(candidates)

    quality_axes = tuple(k for k in axes if k != "conciseness_and_cleanliness") or axes
    for _ in range(n_bootstrap):
        sample_ids = [rng.choice(task_ids) for _ in range(len(task_ids))]
        boot_scores: list[float] = []
        for idx in range(len(candidates)):
            per_task = val_task_objectives[idx] if idx < len(val_task_objectives) else {}
            axis_means = []
            for tid in sample_ids:
                vec = per_task.get(tid) or {}
                axis_means.append(sum(float(vec.get(k, 0.0)) for k in quality_axes) / len(quality_axes))
            boot_scores.append(sum(axis_means) / len(axis_means))
        max_sc = max(boot_scores)
        winners = [i for i, sc in enumerate(boot_scores) if sc >= max_sc - 1e-4]
        if len(winners) > 1:
            # MDL tiebreaker: shortest total character length
            winner = min(winners, key=lambda i: sum(len(str(v)) for v in candidates[i].values()))
        else:
            winner = winners[0]
        win_counts[winner] += 1.0

    best_wins = max(win_counts)
    tied = [i for i, w in enumerate(win_counts) if w >= best_wins - 1e-6]
    return min(tied, key=lambda i: sum(len(str(v)) for v in candidates[i].values()))


def extract_fenced_block_safe(raw_text: str) -> str:
    """Safely extract prompt text even when nested markdown codeblocks exist."""
    text = (raw_text or "").strip()
    if not text:
        return ""
    lines = text.splitlines()
    # Find first opening fence and last closing fence
    first_fence = next((i for i, ln in enumerate(lines) if ln.strip().startswith("```")), None)
    last_fence = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].strip() == "```"), None)
    if first_fence is not None and last_fence is not None and last_fence > first_fence:
        inner = "\n".join(lines[first_fence + 1 : last_fence]).strip()
        if inner:
            return inner
    return text


def _trim_to_budget(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    lines = text.splitlines()
    kept: list[str] = []
    total = 0
    for ln in lines:
        add = len(ln) + (1 if kept else 0)
        if total + add > max_chars:
            break
        kept.append(ln)
        total += add
    if kept:
        return "\n".join(kept).strip()
    return text[:max_chars].strip()


class PurifiedReflectionLM:
    """ReflectionLM wrapper enforcing component budgets, role isolation, and rule purification."""

    def __init__(
        self,
        base_lm: Callable[[str], str],
        budgets: dict[str, int] | None = None,
        on_reflect: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.base_lm = base_lm
        self.budgets = dict(budgets or COMPONENT_CHAR_BUDGETS)
        self.on_reflect = on_reflect

    def _detect_component(self, prompt: str) -> str:
        # Check current-component header section first (before side_info/examples) so embedded stage1_blueprint never misroutes Stage 2
        header_zone = prompt.split("Here are examples", 1)[0][:1800]
        if any(
            m in header_zone
            for m in ("item_realization_prompt", "집필위원", "statement_truth", "item_realization_prompt_specific_info")
        ):
            return "item_realization_prompt"
        if any(m in header_zone for m in ("z_core_design_prompt", "설계위원", "unknown_symbols_plan")):
            return "z_core_design_prompt"
        if any(m in prompt for m in ("item_realization_prompt", "generated_item", "집필위원", "statement_truth")):
            return "item_realization_prompt"
        if "Z_core" in prompt and ("청사진" in prompt or "unknown_symbols_plan" in prompt or "z_core_design_prompt" in prompt):
            return "z_core_design_prompt"
        return "z_core_design_prompt"

    def __call__(self, prompt: str) -> str:
        comp = self._detect_component(prompt)
        budget = self.budgets.get(comp, 1500)
        role_note = (
            "Stage 1 청사진 설계 원칙만 다루며 Stage 2 시험지 문체 규칙을 침범하지 마라."
            if comp == "z_core_design_prompt"
            else "Stage 2 문항·<보기>·선지 구현 원칙만 다루며 Stage 1 청사진 설계를 침범하지 마라."
        )
        purification_header = (
            f"[컴포넌트 역할 경계 및 프롬프트 정화 규율]\n"
            f"- 대상 컴포넌트: `{comp}` (최대 {budget}자 이내 엄수)\n"
            f"- {role_note}\n"
            f"- 실패 원인을 GENERALIZED_RULE / CASE_PATCH / STYLE_ONLY로 분류하되, "
            f"특정 사례 패치(CASE_PATCH)와 단순 문구 다듬기(STYLE_ONLY)는 폐기하고 보편 규칙(GENERALIZED_RULE)만 반영하라.\n"
            f"- 성취기준 코드(예: 10통과1-...)나 특정 단원 고유명사를 하드코딩하지 마라.\n\n"
        )
        raw_out = self.base_lm(purification_header + prompt)
        extracted = extract_fenced_block_safe(raw_out)
        # Strip accidental classification tags if emitted inline
        extracted = re.sub(r"^(?:GENERALIZED_RULE|CASE_PATCH|STYLE_ONLY)\s*:\s*", "", extracted, flags=re.M).strip()
        bounded = _trim_to_budget(extracted, budget)
        if self.on_reflect is not None:
            self.on_reflect({"component": comp, "raw_len": len(raw_out), "final_len": len(bounded)})
        return f"```\n{bounded}\n```"


class QuotaEventStopper:
    """GEPA stop_callback that halts GEPAEngine immediately when QuotaAbortController is tripped."""

    def __init__(self, abort_controller: Any) -> None:
        self.abort_controller = abort_controller

    def __call__(self, gepa_state: Any) -> bool:
        return bool(self.abort_controller is not None and self.abort_controller.is_aborted())
