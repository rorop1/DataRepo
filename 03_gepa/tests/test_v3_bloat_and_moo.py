"""Tests for Task 5: GEPA 0.1.4 MOO selector, regularized acceptance, Bootstrap MDL, and PurifiedReflectionLM."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from pathlib import Path

import gepa.optimize_anything as oa

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from moo_strategies import (  # noqa: E402
    NonDominatedSelector,
    PurifiedReflectionLM,
    RegularizedAcceptanceCriterion,
    extract_fenced_block_safe,
    non_dominated_indices,
    select_winner_bootstrap_mdl,
)


def _obj(a: float, b: float, c: float = 0.7, d: float = 0.7, e: float = 0.7) -> dict[str, float]:
    return {
        "z_core_depth": a,
        "z_new_novelty": b,
        "bogi_distractor": c,
        "anchor_fidelity": d,
        "conciseness_and_cleanliness": e,
    }


def test_non_dominated_selector_picks_interior_candidates() -> None:
    # 0: extreme A, 1: interior balanced, 2: extreme B, 3: dominated
    objs = [
        _obj(0.95, 0.20),
        _obj(0.75, 0.75),
        _obj(0.20, 0.95),
        _obj(0.40, 0.40),
    ]
    front = non_dominated_indices(objs)
    assert front == [0, 1, 2]

    state = SimpleNamespace(
        program_candidates=[{"p": "0"}, {"p": "1"}, {"p": "2"}, {"p": "3"}],
        prog_candidate_objective_scores=objs,
        program_full_scores_val_set=[0.6, 0.75, 0.6, 0.4],
    )
    selector = NonDominatedSelector(seed=123)
    picks = {selector.select_candidate_idx(state) for _ in range(40)}
    assert 3 not in picks
    assert 1 in picks  # Interior balanced non-dominated candidate IS selected


def test_regularized_acceptance_gate_climbing_and_bloat_guards() -> None:
    crit = RegularizedAcceptanceCriterion()
    state = SimpleNamespace(
        program_candidates=[{"z_core_design_prompt": "a" * 100, "item_realization_prompt": "b" * 100}]
    )

    # 1) Gate climbing (0.0 -> 0.05 -> 0.15) accepted even when validity_passed == False
    p_gate = SimpleNamespace(
        subsample_scores_before=[0.0, 0.05],
        subsample_scores_after=[0.05, 0.15],
        eval_before=SimpleNamespace(scores=[0.0, 0.05], objective_scores=[{}], trajectories=[]),
        eval_after=SimpleNamespace(scores=[0.05, 0.15], objective_scores=[{}], trajectories=[]),
        candidate={"z_core_design_prompt": "a" * 100, "item_realization_prompt": "b" * 100},
        parent_program_ids=[0],
    )
    assert crit.should_accept(p_gate, state) is True

    # 2) -8% shorter at tie score -> accepted
    p_shorter = SimpleNamespace(
        subsample_scores_before=[0.80, 0.80],
        subsample_scores_after=[0.80, 0.80],
        eval_before=SimpleNamespace(scores=[0.80, 0.80], objective_scores=[_obj(0.8, 0.8)], trajectories=[{"train_ngram_leakage": 0}]),
        eval_after=SimpleNamespace(scores=[0.80, 0.80], objective_scores=[_obj(0.8, 0.8)], trajectories=[{"train_ngram_leakage": 0}]),
        candidate={"z_core_design_prompt": "a" * 90, "item_realization_prompt": "b" * 90},
        parent_program_ids=[0],
    )
    assert crit.should_accept(p_shorter, state) is True

    # 3) +20% bloat with < +0.05 gain -> rejected
    p_bloat = SimpleNamespace(
        subsample_scores_before=[0.80, 0.80],
        subsample_scores_after=[0.81, 0.81],
        eval_before=SimpleNamespace(scores=[0.80, 0.80], objective_scores=[_obj(0.8, 0.8)], trajectories=[{"train_ngram_leakage": 0}]),
        eval_after=SimpleNamespace(scores=[0.81, 0.81], objective_scores=[_obj(0.81, 0.81)], trajectories=[{"train_ngram_leakage": 0}]),
        candidate={"z_core_design_prompt": "a" * 130, "item_realization_prompt": "b" * 130},
        parent_program_ids=[0],
    )
    assert crit.should_accept(p_bloat, state) is False
    assert "bloat" in crit.reject_reason(p_bloat, state).lower()

    # 4) Train n-gram leakage increase -> rejected
    p_leak = SimpleNamespace(
        subsample_scores_before=[0.80, 0.80],
        subsample_scores_after=[0.90, 0.90],
        eval_before=SimpleNamespace(scores=[0.80, 0.80], objective_scores=[_obj(0.8, 0.8)], trajectories=[{"train_ngram_leakage": 0}]),
        eval_after=SimpleNamespace(scores=[0.90, 0.90], objective_scores=[_obj(0.9, 0.9)], trajectories=[{"train_ngram_leakage": 2}]),
        candidate={"z_core_design_prompt": "a" * 100, "item_realization_prompt": "b" * 100},
        parent_program_ids=[0],
    )
    assert crit.should_accept(p_leak, state) is False


def test_purified_reflection_nested_codeblocks_and_gepa_optimize_anything(tmp_path: Path) -> None:
    nested = "설명입니다.\n```\n규칙 1: 표 작성\n```markdown\n| A | B |\n```\n규칙 2: 검산\n```\n끝"
    extracted = extract_fenced_block_safe(nested)
    assert "규칙 1: 표 작성" in extracted
    assert "| A | B |" in extracted
    assert "규칙 2: 검산" in extracted

    refl = PurifiedReflectionLM(lambda p: "```\n" + ("보편 규칙\n" * 300) + "```")
    out = refl("z_core_design_prompt 청사진 Z_core")
    inner = extract_fenced_block_safe(out)
    assert len(inner) <= 1500

    # End-to-end compatibility with gepa.optimize_anything (no ValueError/AssertionError)
    def mock_eval(candidate: dict[str, str], example: dict[str, str]):
        sc = 0.65 if "보편" in candidate["z_core_design_prompt"] else 0.50
        return sc, {"scores": _obj(sc, sc), "train_ngram_leakage": 0}

    cfg = oa.GEPAConfig(
        engine=oa.EngineConfig(
            run_dir=str(tmp_path / "gepa_run"),
            max_metric_calls=6,
            parallel=False,
            raise_on_exception=True,
            candidate_selection_strategy=NonDominatedSelector(),
            acceptance_criterion=RegularizedAcceptanceCriterion(),
        ),
        reflection=oa.ReflectionConfig(
            reflection_lm=refl,
            reflection_minibatch_size=2,
        ),
    )
    res = oa.optimize_anything(
        seed_candidate={"z_core_design_prompt": "초기 Z_core", "item_realization_prompt": "초기 문항"},
        evaluator=mock_eval,
        dataset=[{"id": "t1"}, {"id": "t2"}],
        valset=[{"id": "v1"}, {"id": "v2"}],
        objective="5축 MOO 최적화",
        config=cfg,
    )
    assert len(res.candidates) >= 1


def test_bootstrap_mdl_winner_selection() -> None:
    cands = [
        {"z_core_design_prompt": "긴 프롬프트 " * 50, "item_realization_prompt": "x" * 200},
        {"z_core_design_prompt": "짧은 프롬프트", "item_realization_prompt": "y" * 50},
        {"z_core_design_prompt": "약한 프롬프트", "item_realization_prompt": "z" * 20},
    ]
    # Cand 0 and Cand 1 tie on val_task_objectives -> Cand 1 wins via MDL tiebreaker
    val_objs = [
        {"v1": _obj(0.8, 0.8), "v2": _obj(0.8, 0.8)},
        {"v1": _obj(0.8, 0.8), "v2": _obj(0.8, 0.8)},
        {"v1": _obj(0.5, 0.5), "v2": _obj(0.5, 0.5)},
    ]
    winner_idx = select_winner_bootstrap_mdl(cands, val_objs, n_bootstrap=200)
    assert winner_idx == 1


def test_extract_validity_all_requires_all_items_valid() -> None:
    from moo_strategies import _extract_validity_all

    partial_eval = SimpleNamespace(
        scores=[0.25, 0.05],
        trajectories=[{"validity_passed": True}, {"validity_passed": False}],
        objective_scores=[_obj(0.5, 0.5), _obj(0.0, 0.0, 0.0, 0.0, 0.0)],
    )
    assert _extract_validity_all(partial_eval) is False

    all_valid_eval = SimpleNamespace(
        scores=[0.25, 0.80],
        trajectories=[{"validity_passed": True}, {"validity_passed": True}],
        objective_scores=[_obj(0.5, 0.5), _obj(0.8, 0.8)],
    )
    assert _extract_validity_all(all_valid_eval) is True


def test_regularized_acceptance_epsilon_dominance_blocks_noise_and_tradeoff_bloat() -> None:
    crit = RegularizedAcceptanceCriterion()
    state = SimpleNamespace(
        program_candidates=[{"z_core_design_prompt": "a" * 500, "item_realization_prompt": "b" * 500}]
    )

    # A) +12% lateral bloat with tiny continuous novelty jitter (+0.005 < 0.03) -> MUST reject
    p_noise_bloat = SimpleNamespace(
        subsample_scores_before=[0.80, 0.80],
        subsample_scores_after=[0.80, 0.80],
        eval_before=SimpleNamespace(scores=[0.80, 0.80], objective_scores=[_obj(0.8, 0.700)], trajectories=[{"validity_passed": True}]),
        eval_after=SimpleNamespace(scores=[0.80, 0.80], objective_scores=[_obj(0.8, 0.705)], trajectories=[{"validity_passed": True}]),
        candidate={"z_core_design_prompt": "a" * 560, "item_realization_prompt": "b" * 560},
        parent_program_ids=[0],
    )
    assert crit.should_accept(p_noise_bloat, state) is False

    # B) +10% bloat with negative delta_mean (-0.03) -> MUST reject
    p_tradeoff_bloat = SimpleNamespace(
        subsample_scores_before=[0.80, 0.80],
        subsample_scores_after=[0.77, 0.77],
        eval_before=SimpleNamespace(scores=[0.80, 0.80], objective_scores=[_obj(0.7, 0.7, 0.8)], trajectories=[{"validity_passed": True}]),
        eval_after=SimpleNamespace(scores=[0.77, 0.77], objective_scores=[_obj(0.8, 0.7, 0.6)], trajectories=[{"validity_passed": True}]),
        candidate={"z_core_design_prompt": "a" * 550, "item_realization_prompt": "b" * 550},
        parent_program_ids=[0],
    )
    assert crit.should_accept(p_tradeoff_bloat, state) is False

    # C) +8% length with genuine multi-objective & mean gain (+0.05, z_core +0.25) -> MUST accept
    p_genuine = SimpleNamespace(
        subsample_scores_before=[0.75, 0.75],
        subsample_scores_after=[0.80, 0.80],
        eval_before=SimpleNamespace(scores=[0.75, 0.75], objective_scores=[_obj(0.50, 0.7)], trajectories=[{"validity_passed": True}]),
        eval_after=SimpleNamespace(scores=[0.80, 0.80], objective_scores=[_obj(0.75, 0.7)], trajectories=[{"validity_passed": True}]),
        candidate={"z_core_design_prompt": "a" * 540, "item_realization_prompt": "b" * 540},
        parent_program_ids=[0],
    )
    assert crit.should_accept(p_genuine, state) is True


def test_gepa_contract_rejects_lateral_bloat_in_engine(tmp_path: Path) -> None:
    call_idx = {"n": 0}

    def mock_eval(candidate: dict[str, str], example: dict[str, str]):
        call_idx["n"] += 1
        # Simulate +0.004 archive_dist jitter on longer candidate with identical quality
        novelty = 0.704 if len(candidate["z_core_design_prompt"]) > 100 else 0.700
        return 0.75, {
            "validity_passed": True,
            "train_ngram_leakage": 0,
            "scores": _obj(0.75, novelty),
        }

    seed = {"z_core_design_prompt": "a" * 100, "item_realization_prompt": "b" * 100}
    # Propose +12% longer candidate (224 vs 200 chars)
    refl = PurifiedReflectionLM(lambda p: "```\n" + ("a" * 124) + "\n```")
    cfg = oa.GEPAConfig(
        engine=oa.EngineConfig(
            run_dir=str(tmp_path / "gepa_contract"),
            max_metric_calls=6,
            parallel=False,
            raise_on_exception=True,
            candidate_selection_strategy=NonDominatedSelector(seed=42),
            acceptance_criterion=RegularizedAcceptanceCriterion(),
            frontier_type="hybrid",
        ),
        reflection=oa.ReflectionConfig(
            reflection_lm=refl,
            reflection_minibatch_size=2,
        ),
    )
    res = oa.optimize_anything(
        seed_candidate=seed,
        evaluator=mock_eval,
        dataset=[{"id": "t1"}, {"id": "t2"}],
        valset=[{"id": "v1"}, {"id": "v2"}],
        objective="5축 MOO 노이즈 비대 차단 계약",
        config=cfg,
    )
    assert len(res.candidates) == 1


def test_r3_coevolve_round02_replay_rejects_lateral_bloat() -> None:
    import json

    cand_file = Path(__file__).resolve().parents[1] / "runs" / "r3_coevolve_cycle1" / "round_02" / "gepa_state" / "candidates.json"
    if not cand_file.exists():
        import pytest

        pytest.skip("r3_coevolve_cycle1 round_02 fixture not present")

    cands = json.loads(cand_file.read_text(encoding="utf-8"))
    assert len(cands) >= 2
    base_cand, bloat_cand = cands[0], cands[1]

    crit = RegularizedAcceptanceCriterion()
    state = SimpleNamespace(program_candidates=[base_cand])
    proposal = SimpleNamespace(
        subsample_scores_before=[1.0, 0.0],
        subsample_scores_after=[1.0, 0.0],
        eval_before=SimpleNamespace(
            scores=[1.0, 0.0],
            objective_scores=[_obj(1.0, 0.780, 1.0, 1.0), _obj(0.0, 0.0, 0.0, 0.0, 0.0)],
            trajectories=[{"validity_passed": True}, {"validity_passed": False}],
        ),
        eval_after=SimpleNamespace(
            scores=[1.0, 0.0],
            objective_scores=[_obj(1.0, 0.785, 1.0, 1.0), _obj(0.0, 0.0, 0.0, 0.0, 0.0)],
            trajectories=[{"validity_passed": True}, {"validity_passed": False}],
        ),
        candidate=bloat_cand,
        parent_program_ids=[0],
    )
    assert crit.should_accept(proposal, state) is False

    # Bootstrap MDL also picks shorter seed when Val 4-axis quality is tied
    val_objs = [
        {"v0": _obj(0.0, 0.0, 0.0, 0.0, 0.12), "v2": _obj(1.0, 0.780, 1.0, 1.0, 0.47)},
        {"v0": _obj(0.0, 0.0, 0.0, 0.0, 0.10), "v2": _obj(1.0, 0.780, 1.0, 1.0, 0.41)},
    ]
    assert select_winner_bootstrap_mdl([base_cand, bloat_cand], val_objs, n_bootstrap=200) == 0


def test_v3_full_pipeline_moo_contract_e2e(tmp_path: Path) -> None:
    """Full E2E contract: make_gepa_evaluator(use_v3=True) + DynamicQDArchive + EvalDiskCache + oa.optimize_anything + Bootstrap MDL."""
    import hashlib
    import json
    from dataclasses import replace

    import numpy as np

    from data_loader import build_topic_disjoint_splits
    from dynamic_qd_archive import DynamicQDArchive
    from evaluator import EvalDiskCache, candidate_fingerprint, make_gepa_evaluator
    from moo_strategies import SCORE_AXES
    from trace_logger import RunTraceLogger

    _, val_all = build_topic_disjoint_splits(include_mocks=True, tasks_per_standard=1)
    val_tasks = [t for t in val_all if t.variant_id == "partial_ox_matrix"][:2] or val_all[:2]
    train_tasks = [replace(t, split="train", task_id=f"train_e2e_{i}") for i, t in enumerate(val_tasks)]

    def mock_embed_fn(texts: list[str]) -> np.ndarray:
        vecs = []
        for t in texts:
            digest = hashlib.sha256(t.encode("utf-8")).digest()
            raw = [((b / 255.0) * 2.0 - 1.0) for b in digest[:16]]
            norm = max(1e-9, sum(x * x for x in raw) ** 0.5)
            vecs.append([x / norm for x in raw])
        return np.asarray(vecs, dtype=np.float32)

    calls = {"gen": 0, "solver": 0, "judge": 0, "bpc": 0, "refl": 0}

    def stateful_gen(prompt: str, json_schema=None) -> str:
        calls["gen"] += 1
        tag = "v3" if ("V3_VALID_RULE" in prompt or "(v3)" in prompt) else "seed"
        if "Stage 2:" in prompt:
            return json.dumps(
                {
                    "stem": f"표는 세 가지 물질 A~C의 성질을 나타낸 것이다({tag}). 이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?",
                    "material_markdown": "| 물질 | 결합 종류 | 수용액 전기 전도성 |\n| --- | --- | --- |\n| A | ㉠ | 있음 |\n| B | ㉡ | 없음 |\n| C | ㉠ | ? |\n(단, A~C는 염화 나트륨, 설탕, 염화 칼슘 중 하나이다.)",
                    "statements": {
                        "ㄱ": "㉠은 이온 결합이다.",
                        "ㄴ": "B는 ㉡에 해당하며 고체 상태에서 전기 전도성이 없다.",
                        "ㄷ": "C의 수용액 전기 전도성은 없다.",
                    },
                    "explanation": "ㄱ: 참. ㄴ: 참. ㄷ: 거짓.",
                    "statement_truth": {"ㄱ": True, "ㄴ": True, "ㄷ": False},
                    "choices": {"①": "ㄱ", "②": "ㄷ", "③": "ㄱ, ㄴ", "④": "ㄴ, ㄷ", "⑤": "ㄱ, ㄴ, ㄷ"},
                    "answer": "③",
                    "targeted_propositions": ["이온 결합과 공유 결합의 성질 비교"],
                    "points": 2.5,
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "z_core_slots": [
                    {
                        "concept_id": "10통과1-02-05.a",
                        "core_proposition": f"이온 결합과 공유 결합 차이 ({tag})",
                        "masking_design": "표 일부 셀을 ㉠, ㉡으로 비워 교차 추론 유도",
                        "reasoning_path": "단서 1과 단서 2를 결합해 A~C를 유일 결정",
                        "trap_logic": "금속-비금속 혼동 유도",
                        "ablation_expectation": "제거 시 ㉠ 판별 불가",
                    },
                    {
                        "concept_id": "10통과1-02-05.b",
                        "core_proposition": "수용액 전기 전도성 차이",
                        "masking_design": "전기 전도성 셀을 '?'로 결측",
                        "reasoning_path": "결합 종류 결정 후 전기 전도성 역추론",
                        "trap_logic": "고체 상태 전도성 오개념",
                        "ablation_expectation": "제거 시 ㄴ 진위 판별 불가",
                    },
                ],
                "z_new_slots": [
                    {
                        "mutation_type": "clue_inversion",
                        "novel_delta": f"전기 전도성으로부터 결합 종류 역추론 ({tag})",
                        "linked_bogi": "ㄴ",
                        "ablation_expectation": "제거 시 단순 암기 문항으로 회귀",
                    }
                ],
                "z_nuisance": {
                    "context_framing": f"미지 시료 A~C 탐구 ({tag})",
                    "presentation_format": "부분 결측 O/X 매트릭스 표",
                    "style_and_tone": "평가원 건조 문체",
                },
                "unknown_symbols_plan": [
                    {"symbol": "㉠", "hidden_meaning": "이온 결합", "used_in_bogi": "ㄱ"},
                    {"symbol": "㉡", "hidden_meaning": "공유 결합", "used_in_bogi": "ㄴ"},
                ],
                "numerical_verification": "시료 3종 유일 결정 확인",
            },
            ensure_ascii=False,
        )

    def stateful_solver(prompt: str, json_schema=None) -> str:
        calls["solver"] += 1
        is_valid = "(v3)" in prompt
        return json.dumps(
            {
                "step_by_step_reasoning": "교차 추론 검산",
                "bogi_verification": {
                    "ㄱ": {"reasoning": "참", "is_true": True},
                    "ㄴ": {"reasoning": "참", "is_true": is_valid},
                    "ㄷ": {"reasoning": "거짓", "is_true": False},
                },
                "solved_truth": {"ㄱ": True, "ㄴ": is_valid, "ㄷ": False},
                "solved_answer": "③" if is_valid else "①",
                "ambiguous_or_multi_answer": False,
                "requires_single_subject_formula": False,
                "diagnostic_summary": "정상" if is_valid else "ㄴ 불일치",
            },
            ensure_ascii=False,
        )

    def stateful_judge(prompt: str, json_schema=None) -> str:
        if "문항 A" in prompt:
            calls["bpc"] += 1
            return json.dumps(
                {"rationale": "B가 더 깊음", "reasoning_depth_winner": "B", "novelty_winner": "B", "overall_winner": "B"},
                ensure_ascii=False,
            )
        calls["judge"] += 1
        return json.dumps(
            {
                d: {"rationale": "ok", "pass": True}
                for d in (
                    "curriculum_alignment",
                    "boundary_compliance",
                    "scientific_rigor",
                    "z_core_reasoning_depth",
                    "distractor_and_bogi_quality",
                    "archetype_and_visual_fidelity",
                    "kice_novelty_and_style",
                )
            }
            | {"z_core_fix_instruction": "", "item_realization_fix_instruction": ""},
            ensure_ascii=False,
        )

    seed = {
        "z_core_design_prompt": "초기 Z_core 설계 원칙: " + ("핵심 개념을 구조화하라. " * 20),
        "item_realization_prompt": "초기 문항 구현 원칙: " + ("평가원 문체로 작성하라. " * 20),
    }

    def stateful_refl(prompt: str) -> str:
        calls["refl"] += 1
        if calls["refl"] == 1:
            return "```\nV3_VALID_RULE: " + seed["z_core_design_prompt"] + "\n```"
        # +10% lateral bloat (<= 15%, so only epsilon-dominance blocks it, not the >15% rule)
        return "```\n" + seed["item_realization_prompt"] + ("간결성 없는 미사여구 추가. " * 4) + "\n```"

    qd = DynamicQDArchive(embed_fn=mock_embed_fn)
    cache = EvalDiskCache(tmp_path / "eval_cache.json")
    trace_logger = RunTraceLogger(tmp_path)
    round_records: list[dict] = []

    ev = make_gepa_evaluator(
        gen_lm=stateful_gen,
        solver_lm=stateful_solver,
        judge_lm=stateful_judge,
        record_store=round_records,
        trace_logger=trace_logger,
        qd_archive=qd,
        golden_rules_provider=lambda: "긍정 규칙만 사용",
        use_v3=True,
        eval_cache=cache,
    )

    qd_events: list[tuple[str, int, int]] = []

    def observed_eval(candidate, example):
        before_n = len(qd.niches)
        sc, si = ev(candidate, example)
        qd_events.append((example.split, before_n, len(qd.niches)))
        return sc, si

    cfg = oa.GEPAConfig(
        engine=oa.EngineConfig(
            run_dir=str(tmp_path / "gepa_state"),
            seed=42,
            max_metric_calls=12,
            parallel=False,
            raise_on_exception=True,
            candidate_selection_strategy=NonDominatedSelector(seed=42),
            acceptance_criterion=RegularizedAcceptanceCriterion(),
            frontier_type="hybrid",
        ),
        reflection=oa.ReflectionConfig(
            reflection_lm=PurifiedReflectionLM(stateful_refl),
            reflection_minibatch_size=2,
            module_selector="round_robin",
        ),
        merge=None,
    )
    res = oa.optimize_anything(
        seed_candidate=seed,
        evaluator=observed_eval,
        dataset=train_tasks,
        valset=val_tasks,
        objective="GEPA v3 5축 MOO 통합 관통 계약",
        config=cfg,
    )

    assert len(res.candidates) == 2  # Iter 1 accepted, Iter 2 (+10% bloat) rejected by epsilon-dominance
    assert calls["bpc"] >= 2  # Val-only BPC ran
    assert any(sp == "train" and after > before for sp, before, after in qd_events)
    assert not any(sp == "val" and after > before for sp, before, after in qd_events)

    val_task_ids = {t.task_id for t in val_tasks}
    val_records = [r for r in round_records if r.get("task_id") in val_task_ids]
    cand_objs_for_boot = [
        {
            r["task_id"]: (r.get("side_info") or {}).get("scores", {k: 0.0 for k in SCORE_AXES})
            for r in val_records
            if r.get("candidate_hash") == candidate_fingerprint(c)
        }
        for c in res.candidates
    ]
    assert all(len(m) == len(val_tasks) for m in cand_objs_for_boot)
    assert select_winner_bootstrap_mdl(res.candidates, cand_objs_for_boot, n_bootstrap=200, seed=42) == 1

    # Verify EvalDiskCache hit spends 0 LLM calls and still appends to record_store
    prev_calls = dict(calls)
    cached_records: list[dict] = []
    ev_cached = make_gepa_evaluator(
        gen_lm=stateful_gen,
        solver_lm=stateful_solver,
        judge_lm=stateful_judge,
        record_store=cached_records,
        trace_logger=trace_logger,
        qd_archive=qd,
        golden_rules_provider=lambda: "긍정 규칙만 사용",
        use_v3=True,
        eval_cache=cache,
    )
    sc_cached, _ = ev_cached(res.candidates[1], val_tasks[0])
    assert sc_cached == 1.0
    assert calls == prev_calls
    assert len(cached_records) == 1
