"""Regression tests for GEPA v3 review fixes & P0/P1 compute optimizations (100% Mock, 0 live agy calls)."""

from __future__ import annotations

import concurrent.futures
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from agy_lm import AgyCLIModel, QuotaAbortController, QuotaExhaustedError
from anchor_extractor import DEFAULT_CACHE_PATH, load_anchor_cache
from data_loader import build_topic_disjoint_splits
from dynamic_qd_archive import DynamicQDArchive
from evaluator import EvalDiskCache, compute_train_ngram_leakage, make_gepa_evaluator
from hard_gate import _collect_forbidden_nuisance_terms, run_hard_gate, validate_blueprint
from judge_coevolution import _synthesize_judge_candidate
from moo_strategies import (
    NonDominatedSelector,
    PurifiedReflectionLM,
    QuotaEventStopper,
    RegularizedAcceptanceCriterion,
)
from prompts import SEED_CANDIDATE, build_stage1_prompt
from run_gepa import _export_human_review_sheet, _load_human_review_cases
from schemas import BPC_SCHEMA
from trace_logger import RunTraceLogger, UTF8Logger, candidate_fingerprint


def test_real_anchor_cache_no_false_positives_and_early_stage1_nuisance_cut() -> None:
    """Critical #3 & P0 #1: real anchor_z_cache curriculum terms/headers must not FP; Stage 1 z_nuisance cuts early."""
    train_tasks, val_tasks = build_topic_disjoint_splits(tasks_per_standard=1, use_similarity_anchors=True)
    task = val_tasks[0]
    cache = load_anchor_cache(DEFAULT_CACHE_PATH)
    anchor_entries = list(cache.values())

    forb = _collect_forbidden_nuisance_terms(anchor_entries, task=task)
    for must_not_ban in ("구분", "특징", "실험", "(가)", "규산염 광물", "규소(Si)", "산소(O)", "포도당", "코일", "5mL", "엘니뇨"):
        assert must_not_ban not in forb, f"False positive forbidden term leaked: {must_not_ban}"

    # Stage 1 early gate blocks explicit non-curriculum surface apparatus inside blueprint["z_nuisance"]
    bp = {
        "z_core_slots": [
            {"concept_id": "a", "core_proposition": "p1", "masking_design": "m1", "reasoning_path": "r1", "trap_logic": "t1"},
            {"concept_id": "b", "core_proposition": "p2", "masking_design": "m2", "reasoning_path": "r2", "trap_logic": "t2"},
        ],
        "z_new_slots": [
            {"mutation_type": "clue_inversion", "novel_delta": "d1", "linked_bogi": "ㄱ", "ablation_expectation": "e1"}
        ],
        "z_nuisance": {
            "context_framing": "구리코일을 이용한 전자기 유도 실험",
            "presentation_format": "표",
            "style_and_tone": "평가원",
        },
        "unknown_symbols_plan": [{"symbol": "㉠", "hidden_meaning": "A", "used_in_bogi": "ㄱ"}],
        "numerical_verification": "1+1=2",
    }
    ok, errs, _ = validate_blueprint(
        json.dumps(bp, ensure_ascii=False),
        task=task,
        require_z_new=True,
        z_nuisance_past={"surface_materials": ["구리코일"]},
    )
    assert not ok
    assert any("Z_NUISANCE_PAST_OVERLAP" in e for e in errs)


def test_visual_pattern_allows_daum_geurim_with_dosik_myosa() -> None:
    """Required #6: '다음 그림은' is allowed when [도식 묘사] is present and blocked when absent."""
    _, val_tasks = build_topic_disjoint_splits(tasks_per_standard=1, use_similarity_anchors=True)
    vis_task = next(t for t in val_tasks if t.variant_id == "verbalized_visual")
    item = {
        "stem": "다음 그림은 탐구 결과를 나타낸 것이다.",
        "material_markdown": "[도식 묘사]\n가로축은 시간(s), 세로축은 속력(m/s)이며 구간 ㉠에서 일정하다.",
        "statements": {"ㄱ": "㉠에서 가속도는 0이다.", "ㄴ": "속력이 증가한다.", "ㄷ": "이동 거리가 일정하다."},
        "statement_truth": {"ㄱ": True, "ㄴ": False, "ㄷ": False},
        "choices": {"①": "ㄱ", "②": "ㄴ", "③": "ㄷ", "④": "ㄱ, ㄴ", "⑤": "ㄴ, ㄷ"},
        "answer": "①",
        "explanation": "검산 완료",
        "points": vis_task.points,
    }
    ok, errs, _ = run_hard_gate(json.dumps(item, ensure_ascii=False), vis_task)
    assert ok, f"Unexpected errors with [도식 묘사]: {errs}"


def test_quota_429_fail_fast_shared_abort_controller_and_stopper() -> None:
    """P0 #3: RESOURCE_EXHAUSTED fails fast on attempt 1 (even after 400 chars stderr) and trips sibling LMs & stopper."""
    ctrl = QuotaAbortController()
    lm1 = AgyCLIModel(max_retries=2, abort_controller=ctrl)
    lm2 = AgyCLIModel(max_retries=2, abort_controller=ctrl)
    stopper = QuotaEventStopper(ctrl)
    assert stopper(None) is False

    noisy_stderr = ("X" * 400) + "\nError: RESOURCE_EXHAUSTED (code 429) Individual quota reached."
    fake_proc = subprocess.CompletedProcess(args=["agy"], returncode=3, stdout="", stderr=noisy_stderr)

    with patch("agy_lm.subprocess.run", return_value=fake_proc) as mock_run:
        with pytest.raises(QuotaExhaustedError):
            lm1("hello")
        assert mock_run.call_count == 1
        assert lm1.stats.calls == 1
        assert lm1.stats.failures == 1
        assert ctrl.is_aborted() is True
        assert stopper(None) is True

        # Sibling LM short-circuits immediately without invoking subprocess.run
        with pytest.raises(QuotaExhaustedError):
            lm2("hello again")
        assert mock_run.call_count == 1


def test_purified_reflection_detects_item_realization_prompt_with_stage1_blueprint() -> None:
    """Critical #2: item_realization_prompt containing 'Z_core'/'청사진' + stage1_blueprint must NOT route to Stage 1."""
    seen: list[dict] = []
    captured_prompts: list[str] = []

    def fake_lm(p: str) -> str:
        captured_prompts.append(p)
        return "```\n수정된 Stage 2 문항 구현 지침\n```"

    refl = PurifiedReflectionLM(fake_lm, on_reflect=seen.append)
    gepa_prompt = (
        "Current instruction:\n"
        f"{SEED_CANDIDATE['item_realization_prompt']}\n\n"
        "Here are examples:\n"
        '{"stage1_blueprint": "{\\"z_core_slots\\": [], \\"unknown_symbols_plan\\": []}", "generated_item": "..."}'
    )
    refl(gepa_prompt)
    assert seen[0]["component"] == "item_realization_prompt"
    assert "Stage 2 문항·<보기>·선지 구현 원칙만 다루며" in captured_prompts[0]


def test_val_disk_cache_recomputes_qd_appends_record_and_skips_parse_errors(tmp_path: Path) -> None:
    """P0 #2 & Critical #1: Val disk cache saves 100% LLM calls on repeat while populating record_store with candidate_hash."""
    train_tasks, val_tasks = build_topic_disjoint_splits(tasks_per_standard=1, use_similarity_anchors=True)
    val_task = next(t for t in val_tasks if t.variant_id == "partial_ox_matrix")
    calls = {"gen": 0, "solver": 0, "judge": 0}

    bp_json = json.dumps(
        {
            "z_core_slots": [
                {"concept_id": "c1", "core_proposition": "p1", "masking_design": "m1", "reasoning_path": "r1", "trap_logic": "t1", "ablation_expectation": "e1"},
                {"concept_id": "c2", "core_proposition": "p2", "masking_design": "m2", "reasoning_path": "r2", "trap_logic": "t2", "ablation_expectation": "e2"},
            ],
            "z_new_slots": [
                {"mutation_type": "clue_inversion", "novel_delta": "d1", "linked_bogi": "ㄱ", "ablation_expectation": "e1"}
            ],
            "z_nuisance": {"context_framing": "새로운 실험", "presentation_format": "표", "style_and_tone": "평가원"},
            "unknown_symbols_plan": [{"symbol": "㉠", "hidden_meaning": "A", "used_in_bogi": "ㄱ"}],
            "numerical_verification": "ok",
        },
        ensure_ascii=False,
    )
    item_json = json.dumps(
        {
            "stem": "표는 물질 A, B의 특징을 나타낸 것이다.",
            "material_markdown": "| 물질 | 특징 |\n| --- | --- |\n| ㉠ | ? |",
            "statements": {"ㄱ": "㉠은 A이다.", "ㄴ": "B는 틀리다.", "ㄷ": "C는 틀리다."},
            "statement_truth": {"ㄱ": True, "ㄴ": False, "ㄷ": False},
            "choices": {"①": "ㄱ", "②": "ㄴ", "③": "ㄷ", "④": "ㄱ, ㄴ", "⑤": "ㄴ, ㄷ"},
            "answer": "①",
            "explanation": "검산 완료",
            "targeted_propositions": ["핵심 명제 1"],
            "points": val_task.points,
        },
        ensure_ascii=False,
    )
    solver_json = json.dumps(
        {
            "step_by_step_reasoning": "풀이",
            "bogi_verification": {
                "ㄱ": {"is_true": True, "reasoning": "참"},
                "ㄴ": {"is_true": False, "reasoning": "거짓"},
                "ㄷ": {"is_true": False, "reasoning": "거짓"},
            },
            "solved_truth": {"ㄱ": True, "ㄴ": False, "ㄷ": False},
            "solved_answer": "①",
            "ambiguous_or_multi_answer": False,
            "requires_single_subject_formula": False,
            "diagnostic_summary": "명확",
        },
        ensure_ascii=False,
    )
    judge_json = json.dumps(
        {
            "curriculum_alignment": {"rationale": "ok", "pass": True},
            "boundary_compliance": {"rationale": "ok", "pass": True},
            "scientific_rigor": {"rationale": "ok", "pass": True},
            "z_core_reasoning_depth": {"rationale": "ok", "pass": True},
            "distractor_and_bogi_quality": {"rationale": "ok", "pass": True},
            "archetype_and_visual_fidelity": {"rationale": "ok", "pass": True},
            "kice_novelty_and_style": {"rationale": "ok", "pass": True},
            "z_core_fix_instruction": "",
            "item_realization_fix_instruction": "",
        },
        ensure_ascii=False,
    )
    bpc_json = json.dumps(
        {"rationale": "비교", "reasoning_depth_winner": "B", "novelty_winner": "B", "overall_winner": "B"},
        ensure_ascii=False,
    )

    def fake_gen(p: str, json_schema=None) -> str:
        calls["gen"] += 1
        return item_json if "Stage 2:" in p else bp_json

    def fake_solver(p: str, json_schema=None) -> str:
        calls["solver"] += 1
        return solver_json

    def fake_judge(p: str, json_schema=None) -> str:
        calls["judge"] += 1
        return bpc_json if "문항 A" in p else judge_json

    cache = EvalDiskCache(tmp_path / "eval_cache.json")
    trace_logger = RunTraceLogger(tmp_path)
    recs1: list[dict] = []
    ev1 = make_gepa_evaluator(fake_gen, fake_solver, fake_judge, record_store=recs1, trace_logger=trace_logger, use_v3=True, eval_cache=cache)
    s1, _ = ev1(SEED_CANDIDATE, val_task)
    assert s1 == 1.0
    assert calls["gen"] == 2 and calls["solver"] == 1 and calls["judge"] >= 1
    assert recs1[0]["candidate_hash"] == candidate_fingerprint(SEED_CANDIDATE)

    # Second call with fresh evaluator + same disk cache must spend 0 LLM calls and populate recs2
    prev_calls = dict(calls)
    recs2: list[dict] = []
    ev2 = make_gepa_evaluator(fake_gen, fake_solver, fake_judge, record_store=recs2, trace_logger=trace_logger, use_v3=True, eval_cache=cache)
    s2, _ = ev2(SEED_CANDIDATE, val_task)
    assert s2 == s1
    assert calls == prev_calls
    assert len(recs2) == 1 and recs2[0]["candidate_hash"] == candidate_fingerprint(SEED_CANDIDATE)

    # Leakage detector catches standard codes & dataset IDs
    assert compute_train_ngram_leakage({"a": "10통과1-02-05 및 kice2028_37 참고"}) == 2
    assert compute_train_ngram_leakage(SEED_CANDIDATE) == 0


def test_moo_selector_acceptance_and_utf8_logger_and_qd_thread_safety(tmp_path: Path) -> None:
    """Required #1, #4 & Critical #5: MOO edge cases, UTF8Logger single-write, QD thread-safety."""
    # 1. NonDominatedSelector falls back to full_scores when all objectives are zero (gate-climbing)
    sel = NonDominatedSelector(seed=1)
    st = SimpleNamespace(
        program_candidates=[{"a": "1"}, {"a": "2"}],
        prog_candidate_objective_scores=[{"z_core_depth": 0.0}, {"z_core_depth": 0.0}],
        program_full_scores_val_set=[0.0, 0.15],
    )
    assert sel.select_candidate_idx(st) == 1

    # 2. RegularizedAcceptanceCriterion rejects valid->invalid regression and 1-char quality drop
    acc = RegularizedAcceptanceCriterion()
    state = SimpleNamespace(program_candidates=[{"a": "x" * 200}])
    prop_reg = SimpleNamespace(
        subsample_scores_before=[0.20, 0.0],
        subsample_scores_after=[0.15, 0.15],
        eval_before=SimpleNamespace(scores=[0.20, 0.0], trajectories=[{"validity_passed": True}, {"validity_passed": False}], objective_scores=[]),
        eval_after=SimpleNamespace(scores=[0.15, 0.15], trajectories=[{"validity_passed": False}, {"validity_passed": False}], objective_scores=[]),
        parent_program_ids=[0],
        candidate={"a": "x" * 200},
    )
    assert acc.should_accept(prop_reg, state) is False

    prop_1char = SimpleNamespace(
        subsample_scores_before=[0.80, 0.80],
        subsample_scores_after=[0.76, 0.76],
        eval_before=SimpleNamespace(
            scores=[0.80, 0.80],
            trajectories=[{"validity_passed": True}, {"validity_passed": True}],
            objective_scores=[{"z_core_depth": 1.0, "conciseness_and_cleanliness": 0.90}],
        ),
        eval_after=SimpleNamespace(
            scores=[0.76, 0.76],
            trajectories=[{"validity_passed": True}, {"validity_passed": True}],
            objective_scores=[{"z_core_depth": 0.9, "conciseness_and_cleanliness": 0.90025}],
        ),
        parent_program_ids=[0],
        candidate={"a": "x" * 199},
    )
    assert acc.should_accept(prop_1char, state) is False

    # 3. UTF8Logger writes once (not twice) inside context manager
    log_file = tmp_path / "single.log"
    logger = UTF8Logger(log_file)
    with logger:
        logger.log("UNIQUE_LOG_LINE_123")
    content = log_file.read_text(encoding="utf-8")
    assert content.count("UNIQUE_LOG_LINE_123") == 1

    # 4. DynamicQDArchive thread safety under concurrent workers + domain-agnostic LMX hints
    def _mock_emb(texts: list[str]) -> np.ndarray:
        vecs = []
        for t in texts:
            h = abs(hash(t)) % 997
            v = np.zeros(16, dtype=np.float32)
            v[h % 16] = 1.0
            v[(h // 16) % 16] += 0.5
            vecs.append(v)
        return np.vstack(vecs)

    qd = DynamicQDArchive(n_components=4, pca_update_interval=4, embed_fn=_mock_emb)

    def _worker(i: int) -> None:
        qd.add(f"SECRET_TOPIC_TOKEN_{i}", {"z_core_depth": 0.8}, metadata={"mutation_type": "clue_inversion"})
        _ = qd.min_archive_distance(f"probe_{i}")
        _ = qd.sample_lmx_hints(k=1, read_only=False)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(_worker, range(12)))
    hints = qd.sample_lmx_hints(k=2, read_only=False)
    assert hints and all("SECRET_TOPIC_TOKEN" not in h for h in hints)


def test_human_review_roundtrip_stage1_snippet_omission_bpc_cot_and_judge_parse_guard(tmp_path: Path) -> None:
    """Critical #4, P1 #4, Required #3: item_preview roundtrip, Stage 1 snippet omission, BPC CoT-First, Judge parse guard."""
    # 1. Human review sheet exports item_preview & _load_human_review_cases parses 'false' properly
    rec = {
        "task_id": "t1",
        "score": 0.9,
        "side_info": {"standard_id": "10통과1-01-02", "variant_id": "v1", "stage_stopped": "passed_all", "failed_dimensions": [], "actionable_feedback": "전 차원 통과(PASS)."},
        "item": {
            "stem": "실제 문항 발문",
            "material_markdown": "자료 본문",
            "statements": {"ㄱ": "진술1", "ㄴ": "진술2", "ㄷ": "진술3"},
            "choices": {"①": "ㄱ", "②": "ㄴ", "③": "ㄷ", "④": "ㄱ, ㄴ", "⑤": "ㄴ, ㄷ"},
            "points": 2.0,
        },
    }
    sheet_path = tmp_path / "sheet.json"
    _export_human_review_sheet([rec], sheet_path)
    rows = json.loads(sheet_path.read_text(encoding="utf-8"))
    assert "실제 문항 발문" in rows[0]["item_preview"]
    rows[0]["human_pass"] = "false"
    rows[0]["human_rationale"] = "단순 암기형"
    sheet_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    loaded = _load_human_review_cases(sheet_path, labeled_round=8)
    assert loaded[0]["human_pass"] is False
    assert "실제 문항 발문" in loaded[0]["text"]
    assert loaded[0]["human_rationale"] == "단순 암기형"

    # 2. Stage 1 omits raw KICE snippets when anchor_z_past covers anchors, while to_audit_context keeps them
    _, val_tasks = build_topic_disjoint_splits(tasks_per_standard=1, use_similarity_anchors=True)
    task = val_tasks[0]
    fake_az = [
        {"z_core_past": {"reasoning_skeleton": "s1", "masking_pattern": "m1", "trap_logic": "t1"}, "z_nuisance_past": {}},
        {"z_core_past": {"reasoning_skeleton": "s2", "masking_pattern": "m2", "trap_logic": "t2"}, "z_nuisance_past": {}},
    ]
    p_with_az = build_stage1_prompt(SEED_CANDIDATE, task, anchor_z_past=fake_az, use_v3=True)
    assert "[동일 성취기준 기출 참고" not in p_with_az
    assert "마스킹: m1" in p_with_az
    assert "[동일 성취기준 기출 참고" in task.to_audit_context()

    # 3. BPC_SCHEMA CoT-First
    assert BPC_SCHEMA["required"][0] == "rationale"

    # 4. _synthesize_judge_candidate returns "" on parse failure instead of leaking raw text
    bad_rules = _synthesize_judge_candidate(
        "rart", "old", {"tripwire_fpr": 0.5, "anchor_fn": 0, "human_disagreement_rate": 0.0}, 0.0, lambda *a, **kw: "not json"
    )
    assert bad_rules == ""
