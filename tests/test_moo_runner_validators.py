from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from experiments.moo_runner import (
    ALLOWED_B_TAGS,
    ALLOWED_PAT_6WAY,
    SP_STRUCTURAL_CONTRACTS,
    DATA_ROOT,
    _build_target_header,
    _extract_donors_snippet,
    _validate_b1,
    _validate_b2,
    _validate_critic,
    _validate_judge,
    _validate_tournament,
)
from experiments.web_eval_bridge import export_web_eval_queue, import_web_eval_responses


def test_validators_return_dict_and_raise_on_invalid() -> None:
    b1 = {
        "stimulus_blocks": ["자료 1"],
        "figure_specs": [],
        "intended_solution_path": ["1단계"],
        "variation_summary": "요약",
    }
    assert _validate_b1(b1) is b1
    with pytest.raises(ValueError):
        _validate_b1({"stimulus_blocks": []})

    b2 = {
        "stimulus_blocks": ["자료 1"],
        "figure_specs": [],
        "stem": "발문",
        "choices": ["①", "②", "③", "④", "⑤"],
        "answer": 3,
        "solution_steps": ["풀이"],
    }
    assert _validate_b2(b2) is b2
    with pytest.raises(ValueError):
        _validate_b2({**b2, "answer": True})

    critic = {
        "solved_answer": 3,
        "pat_6way": "c_pat_data_trend",
        "hops": 2,
        "b_tags": ["b_graph", "b_multi_panel"],
    }
    validated_critic = _validate_critic(critic)
    assert validated_critic["pat_6way"] == "data_trend"
    assert validated_critic["b_tags"] == ["b_graph"]
    assert validated_critic["b_multi_panel"] is True

    with pytest.raises(ValueError):
        _validate_critic({**critic, "hops": 5})
    with pytest.raises(ValueError):
        _validate_critic({**critic, "b_tags": ["b_graph", "b_multi_panel_placeholder_removed"]})
    with pytest.raises(ValueError):
        _validate_critic({**critic, "pat_6way": "unknown_pat"})

    judge = {
        "winner": "A",
        "scores_a": {"coherence": 4, "distractor": 4, "depth": 4, "polish": 4},
        "scores_b": {"coherence": 3, "distractor": 3, "depth": 3, "polish": 3},
    }
    assert _validate_judge(judge) is judge
    with pytest.raises(ValueError):
        _validate_judge({**judge, "winner": "C"})

    tourn = {"winner_idx": 2}
    assert _validate_tournament(tourn) is tourn
    with pytest.raises(ValueError):
        _validate_tournament({"winner_idx": 4})


def test_cross_mode_header_and_donor_roles() -> None:
    run_dir = Path("stage_a/runs/DCI_13_SP_08_cross")
    if not run_dir.exists():
        pytest.skip("stage_a/runs/DCI_13_SP_08_cross not present")

    gen_ctx = json.loads((run_dir / "generator_context.json").read_text(encoding="utf-8"))
    header = _build_target_header(gen_ctx, run_dir)
    assert "Target Hops: 2~3" in header
    assert "data_trend" in header
    assert "목표 구조 계약" in header

    snip_3 = _extract_donors_snippet(gen_ctx, "tier_boost_3")
    assert "STRUCTURE_DONOR" in snip_3
    assert "CONTENT_DONOR" in snip_3

    snip_1 = _extract_donors_snippet(gen_ctx, "contrastive_1")
    assert "STRUCTURE_DONOR" in snip_1


def test_web_eval_bridge_export_and_import_e2e(tmp_path: Path) -> None:
    src_trial = Path("experiments/runs/C13/DCI_13_SP_08_cross")
    if not (src_trial / "b2_draft.json").exists():
        pytest.skip("Sample trial C13/DCI_13_SP_08_cross not present")

    runs_dir = tmp_path / "runs"
    dst_trial = runs_dir / "C13" / "DCI_13_SP_08_cross"
    dst_trial.mkdir(parents=True)
    for fn in ("b2_draft.json", "b2_blind_input.json", "usage.json"):
        shutil.copy2(src_trial / fn, dst_trial / fn)

    qdir = tmp_path / "queue"
    results_path = tmp_path / "smoke_results.jsonl"
    pending = [
        {
            "config_id": "C13",
            "generation": 1,
            "cell_id": "DCI_13_SP_08_cross",
            "axes": {
                "topology": "trap_first_reverse",
                "guard_policy": "explicit_boundary",
                "donor_policy": "tier_boost_3",
                "critic_mode": "blind_solve",
            },
        }
    ]
    export_web_eval_queue(
        pending_tasks=pending,
        queue_dir=qdir,
        results_path=results_path,
        data_root=DATA_ROOT,
        runs_dir=runs_dir,
        allowed_b_tags=ALLOWED_B_TAGS,
        allowed_pat_6way=ALLOWED_PAT_6WAY,
        sp_contracts=SP_STRUCTURAL_CONTRACTS,
        batch_size=4,
    )
    assert (qdir / "manifest.json").exists()
    assert (qdir / "blind_solve_batch_1.md").exists()
    assert (qdir / "judge_batch_1.md").exists()
    assert (qdir / "GEMINI_WEB_BLIND_SOLVE.md").exists()
    assert (qdir / "GEMINI_WEB_JUDGE.md").exists()

    # Simulate Gemini Web writing responses (with markdown fences to test lenient parser)
    (qdir / "responses" / "blind_solve_batch_1.json").write_text(
        "```json\n"
        + json.dumps(
            [
                {
                    "task_key": "C13::DCI_13_SP_08_cross",
                    "solved_answer": 3,
                    "ambiguity_flags": [],
                    "pat_6way": "data_trend",
                    "hops": 2,
                    "b_tags": ["b_graph"],
                    "b_multi_panel": False,
                    "cross_panel_link": False,
                    "hidden_masking": 0.0,
                    "semantic_guard_violations": [],
                    "positive_directive": "",
                }
            ],
            ensure_ascii=False,
        )
        + "\n```",
        encoding="utf-8",
    )
    (qdir / "responses" / "judge_batch_1.json").write_text(
        json.dumps(
            [
                {
                    "task_key": "C13::DCI_13_SP_08_cross",
                    "winner": "A",
                    "scores_a": {"coherence": 4, "distractor": 4, "depth": 4, "polish": 4},
                    "scores_b": {"coherence": 4, "distractor": 3, "depth": 4, "polish": 4},
                    "rationale": "A가 더 명료함",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    manifest, ready, errors = import_web_eval_responses(
        queue_dir=qdir,
        runs_dir=runs_dir,
        validate_critic=_validate_critic,
        validate_judge=_validate_judge,
    )
    assert errors == []
    assert len(ready) == 1
    assert (dst_trial / "cross_model_blind_solver.json").exists()
    assert (dst_trial / "blind_critic.json").exists()
    assert (dst_trial / "judge.json").exists()
    assert manifest["tasks"][0]["cand_slot"] in ("A", "B")
