import json
import sys
import tempfile
import unittest
from pathlib import Path

DATA_ROOT = Path(__file__).resolve().parent.parent
if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

from experiments.moo_eval import (
    analyze_records,
    compute_hypervolume_mc,
    compute_pareto_front,
    compute_trial_objectives,
    load_kice_benchmark_item,
    normalize_item_for_blind_judge,
    render_markdown_report,
    strip_key_from_draft,
)


class TestMooEval(unittest.TestCase):
    def test_strip_key_removes_answers_and_tags_recursively(self) -> None:
        draft = {
            "stimulus_blocks": ["자료 A"],
            "figure_specs": ["그림 1"],
            "stem": "옳은 것은?",
            "bogi": ["ㄱ. 맞다"],
            "choices": ["1", "2", "3", "4", "5"],
            "answer": 3,
            "solution_steps": ["풀이"],
            "distractor_mechanisms": {"1": "오답"},
            "nested": {"pat_6way": "entity_matching", "keep": "ok"},
        }
        cleaned = strip_key_from_draft(draft)
        self.assertNotIn("answer", cleaned)
        self.assertNotIn("solution_steps", cleaned)
        self.assertNotIn("distractor_mechanisms", cleaned)
        self.assertNotIn("pat_6way", cleaned["nested"])
        self.assertEqual(cleaned["nested"]["keep"], "ok")

    def test_compute_trial_objectives_on_real_run_dir(self) -> None:
        run_dir = DATA_ROOT / "stage_a" / "runs" / "DCI_13_SP_04_refine"
        aud_ctx = json.loads((run_dir / "auditor_context.json").read_text(encoding="utf-8"))
        draft = {
            "stimulus_blocks": ["다음은 원소 A~C의 전자 배치와 화학 결합 모형을 나타낸 것이다."],
            "figure_specs": ["원자 모형 그림에서 원자가 전자 수와 이온 결합·공유 결합 형성 과정을 나타낸다."],
            "stem": "이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은?",
            "bogi": ["ㄱ. A와 B는 공유 결합을 형성한다.", "ㄴ. C는 비활성 기체와 같은 전자 배치를 이룬다."],
            "choices": ["ㄱ", "ㄴ", "ㄷ", "ㄱ, ㄴ", "ㄴ, ㄷ"],
            "answer": 4,
            "solution_steps": ["원자가 전자 수를 비교하여 화학 결합 종류를 판단한다."],
            "distractor_mechanisms": {"1": "ㄴ 누락", "2": "ㄱ 누락", "3": "ㄷ 오판", "5": "ㄱ 누락"},
        }
        critic = {
            "solved_answer": 4,
            "ambiguity_flags": [],
            "pat_6way": "entity_matching",
            "hops": 2,
            "b_tags": ["b_model_spatial"],
            "b_multi_panel": False,
            "cross_panel_link": False,
            "hidden_masking": 0.5,
            "semantic_guard_violations": [],
        }
        judge = {"coherence": 4, "distractor": 4, "depth": 5, "polish": 4}
        with tempfile.TemporaryDirectory() as td:
            res = compute_trial_objectives(
                auditor_context=aud_ctx,
                run_dir=run_dir,
                draft=draft,
                blind_critic=critic,
                judge=judge,
                calls_used=4,
                ktokens=10.0,
                peak_prompt_chars=4000,
                author_handoffs=0,
                pool_dir=Path(td),
            )
        self.assertTrue(res["feasible"])
        self.assertEqual(res["objectives"]["f1"], 1.0)  # saturated at sp_axis_min_fidelity (0.85)
        self.assertEqual(res["objectives"]["f2"], 1.0)
        self.assertGreater(res["objectives"]["f3"], 0.5)
        self.assertEqual(res["objectives"]["f4"], 1.0)
        self.assertAlmostEqual(res["objectives"]["f5"], (17 - 4) / 16, places=4)
        self.assertAlmostEqual(res["objectives"]["f6"], 1.0 / (1.0 + 0.5 + 0.5), places=4)
        self.assertEqual(res["objectives"]["f7"], 1.0)

        # Verify Context Rot (high peak_prompt_chars) and Multi-Agent Fragmentation (high author_handoffs) penalize f7
        with tempfile.TemporaryDirectory() as td:
            res_rot = compute_trial_objectives(
                auditor_context=aud_ctx, run_dir=run_dir, draft=draft, blind_critic=critic,
                judge=judge, calls_used=4, ktokens=10.0, peak_prompt_chars=16000, author_handoffs=0, pool_dir=Path(td),
            )
            res_frag = compute_trial_objectives(
                auditor_context=aud_ctx, run_dir=run_dir, draft=draft, blind_critic=critic,
                judge=judge, calls_used=4, ktokens=10.0, peak_prompt_chars=4000, author_handoffs=3, pool_dir=Path(td),
            )
        self.assertLess(res_rot["objectives"]["f7"], 0.4)
        self.assertLess(res_frag["objectives"]["f7"], 0.55)

    def test_infeasible_on_blind_solve_mismatch(self) -> None:
        run_dir = DATA_ROOT / "stage_a" / "runs" / "DCI_13_SP_04_refine"
        aud_ctx = json.loads((run_dir / "auditor_context.json").read_text(encoding="utf-8"))
        draft = {
            "stimulus_blocks": ["원소 화학 결합 모형"],
            "figure_specs": ["원자 모형"],
            "stem": "옳은 것은?",
            "bogi": ["ㄱ. A"],
            "choices": ["1", "2", "3", "4", "5"],
            "answer": 2,
            "solution_steps": ["풀이"],
            "distractor_mechanisms": {"1": "a", "3": "b", "4": "c", "5": "d"},
        }
        critic = {
            "solved_answer": 3,
            "ambiguity_flags": ["ambiguous"],
            "pat_6way": "entity_matching",
            "hops": 2,
            "b_tags": ["b_model_spatial"],
            "b_multi_panel": False,
            "cross_panel_link": False,
            "hidden_masking": 0.5,
            "semantic_guard_violations": [],
        }
        judge = {"coherence": 3, "distractor": 3, "depth": 3, "polish": 3}
        res = compute_trial_objectives(
            auditor_context=aud_ctx,
            run_dir=run_dir,
            draft=draft,
            blind_critic=critic,
            judge=judge,
            calls_used=2,
            ktokens=0.0,
        )
        self.assertFalse(res["feasible"])
        self.assertEqual(res["objectives"]["f2"], 0.0)

    def test_pareto_and_hypervolume_and_analyze(self) -> None:
        pts = {
            "A": [0.9, 1.0, 0.8, 1.0, 0.8, 0.5, 0.7],
            "B": [0.8, 1.0, 0.7, 1.0, 0.7, 0.4, 0.6],  # dominated by A
            "C": [0.85, 1.0, 0.8, 1.0, 0.75, 0.9, 0.85],  # non-dominated (higher f6, f7)
        }
        self.assertEqual(compute_pareto_front(pts), ["A", "C"])
        hv = compute_hypervolume_mc([pts["A"], pts["C"]], samples=5000, seed=42)
        self.assertGreater(hv, 0.2)

        records = [
            {
                "config_id": "C00",
                "generation": 0,
                "cell_id": "DCI_13_SP_04_refine",
                "axes": {"topology": "serial_patch", "guard_policy": "strict_hidden", "donor_policy": "tier_boost_3", "critic_mode": "tag_with_key"},
                "objectives": {"f1": 0.9, "f2": 1.0, "f3": 0.8, "f4": 1.0, "f5": 0.7, "f6": 0.5, "f7": 0.4},
                "feasible": True,
            },
            {
                "config_id": "C01",
                "generation": 1,
                "cell_id": "DCI_13_SP_04_refine",
                "axes": {"topology": "branch_expand", "guard_policy": "positive_envelope", "donor_policy": "contrastive_1", "critic_mode": "blind_solve"},
                "objectives": {"f1": 0.95, "f2": 1.0, "f3": 0.9, "f4": 1.0, "f5": 0.85, "f6": 0.7, "f7": 0.75},
                "feasible": True,
            },
        ]
        ana = analyze_records(records)
        self.assertEqual(ana["pareto_front"], ["C01"])
        self.assertEqual(ana["knee_point"], "C01")
        self.assertGreaterEqual(ana["hypervolume_by_generation"][1], ana["hypervolume_by_generation"][0])
        md = render_markdown_report(ana)
        self.assertIn("**KNEE**", md)

    def test_pairwise_kice_judge_and_benchmark_loader(self) -> None:
        run_dir = DATA_ROOT / "stage_a" / "runs" / "DCI_13_SP_04_refine"
        gen_ctx = json.loads((run_dir / "generator_context.json").read_text(encoding="utf-8"))
        aud_ctx = json.loads((run_dir / "auditor_context.json").read_text(encoding="utf-8"))
        bench_id, ref_blind = load_kice_benchmark_item(gen_ctx, aud_ctx, data_root=DATA_ROOT)
        self.assertTrue(bench_id.startswith("kice-"))
        self.assertEqual(set(ref_blind.keys()), {"stimulus", "figure_specs", "stem", "bogi", "choices"})
        self.assertTrue(ref_blind["stem"])

        draft = {
            "stimulus_blocks": ["원소 A~C의 전자 배치와 화학 결합 모형"],
            "figure_specs": ["원자 모형 그림"],
            "stem": "옳은 것은?",
            "bogi": ["ㄱ. A와 B는 공유 결합"],
            "choices": ["1", "2", "3", "4", "5"],
            "answer": 4,
            "solution_steps": ["풀이"],
            "distractor_mechanisms": {"1": "a"},
        }
        cand_blind = normalize_item_for_blind_judge(draft, is_db_question=False)
        self.assertEqual(set(cand_blind.keys()), set(ref_blind.keys()))

        critic = {
            "solved_answer": 4,
            "ambiguity_flags": [],
            "pat_6way": "entity_matching",
            "hops": 2,
            "b_tags": ["b_model_spatial"],
            "b_multi_panel": False,
            "cross_panel_link": False,
            "hidden_masking": 0.5,
            "semantic_guard_violations": [],
        }
        tie_judge = {
            "winner": "TIE",
            "cand_slot": "A",
            "benchmark_id": bench_id,
            "scores_a": {"coherence": 4, "distractor": 4, "depth": 4, "polish": 4},
            "scores_b": {"coherence": 4, "distractor": 4, "depth": 4, "polish": 4},
        }
        loss_judge = {
            "winner": "B",
            "cand_slot": "A",
            "benchmark_id": bench_id,
            "scores_a": {"coherence": 3, "distractor": 2, "depth": 2, "polish": 3},
            "scores_b": {"coherence": 4, "distractor": 4, "depth": 4, "polish": 4},
        }
        win_judge = {
            "winner": "B",
            "cand_slot": "B",
            "benchmark_id": bench_id,
            "scores_a": {"coherence": 4, "distractor": 4, "depth": 4, "polish": 4},
            "scores_b": {"coherence": 5, "distractor": 5, "depth": 4, "polish": 5},
        }
        with tempfile.TemporaryDirectory() as td:
            r_tie = compute_trial_objectives(aud_ctx, run_dir, draft, critic, tie_judge, 2, 5.0, 3000, 0, pool_dir=Path(td))
            r_loss = compute_trial_objectives(aud_ctx, run_dir, draft, critic, loss_judge, 2, 5.0, 3000, 0, pool_dir=Path(td))
            r_win = compute_trial_objectives(aud_ctx, run_dir, draft, critic, win_judge, 2, 5.0, 3000, 0, pool_dir=Path(td))
        self.assertEqual(r_tie["objectives"]["f5"], 0.5)
        self.assertTrue(r_tie["feasible"])
        self.assertLess(r_loss["objectives"]["f5"], 0.25)
        self.assertFalse(r_loss["feasible"])
        self.assertTrue(any(x.startswith("JUDGE_QUALITY_FLOOR") for x in r_loss["infeasible_reasons"]))
        self.assertGreater(r_win["objectives"]["f5"], 0.75)
        self.assertTrue(r_win["feasible"])

    def test_goodhart_gates_ambiguity_and_topic_keyword(self) -> None:
        run_dir = DATA_ROOT / "stage_a" / "runs" / "DCI_13_SP_04_refine"
        aud_ctx = json.loads((run_dir / "auditor_context.json").read_text(encoding="utf-8"))
        on_topic_draft = {
            "stimulus_blocks": ["별의 스펙트럼을 분석하여 수소와 헬륨 원소를 추론한다."],
            "figure_specs": ["스펙트럼 선 위치 비교"],
            "stem": "옳은 것은?",
            "bogi": ["ㄱ. 수소 흡수선이 나타난다."],
            "choices": ["1", "2", "3", "4", "5"],
            "answer": 1,
            "solution_steps": ["스펙트럼 선 비교"],
            "distractor_mechanisms": {"2": "a", "3": "b", "4": "c", "5": "d"},
        }
        off_topic_draft = {
            "stimulus_blocks": ["철수가 사과 3개와 배 2개를 바구니에 담았다."],
            "figure_specs": ["과일 바구니 그림"],
            "stem": "옳은 것은?",
            "bogi": ["ㄱ. 사과가 배보다 많다."],
            "choices": ["1", "2", "3", "4", "5"],
            "answer": 1,
            "solution_steps": ["3 > 2"],
            "distractor_mechanisms": {"2": "a", "3": "b", "4": "c", "5": "d"},
        }
        critic_amb = {
            "solved_answer": 1,
            "ambiguity_flags": ["조건 모호"],
            "pat_6way": "entity_matching",
            "hops": 2,
            "b_tags": ["b_model_spatial"],
            "b_multi_panel": False,
            "cross_panel_link": False,
            "hidden_masking": 0.5,
            "semantic_guard_violations": [],
        }
        critic_clean = {**critic_amb, "ambiguity_flags": []}
        judge_ok = {"coherence": 4, "distractor": 4, "depth": 4, "polish": 4}
        with tempfile.TemporaryDirectory() as td:
            r_amb = compute_trial_objectives(aud_ctx, run_dir, on_topic_draft, critic_amb, judge_ok, 2, 5.0, 3000, 0, pool_dir=Path(td))
            r_off = compute_trial_objectives(aud_ctx, run_dir, off_topic_draft, critic_clean, judge_ok, 2, 5.0, 3000, 0, pool_dir=Path(td))
        self.assertGreater(r_amb["diagnostics"]["topic_keyword_hit_count"], 0)
        self.assertFalse(r_amb["feasible"])
        self.assertTrue(any(x.startswith("BLIND_SOLVE_AMBIGUITY") for x in r_amb["infeasible_reasons"]))
        self.assertEqual(r_off["diagnostics"]["topic_keyword_hit_count"], 0)
        self.assertEqual(r_off["objectives"]["f3"], 0.0)


if __name__ == "__main__":
    unittest.main()
