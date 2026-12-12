#!/usr/bin/env python3
"""Unit & closed-loop E2E tests for stage_b/verify_draft.py and stage_b/pool_ingest.py."""

from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from stage_b import pool_ingest, verify_draft

DATA_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_RUN_DIR = DATA_ROOT / "stage_a" / "runs" / "DCI_13_SP_04_refine"
SAMPLE_DRAFT_PATH = DATA_ROOT / "experiments" / "runs" / "C13" / "DCI_13_SP_04_refine" / "b2_draft.json"
SAMPLE_BLIND_PATH = DATA_ROOT / "experiments" / "runs" / "C13" / "DCI_13_SP_04_refine" / "blind_critic.json"


class TestStageBVerifierAndPoolIngest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.aud_ctx = json.loads((SAMPLE_RUN_DIR / "auditor_context.json").read_text(encoding="utf-8"))
        cls.sample_draft = json.loads(SAMPLE_DRAFT_PATH.read_text(encoding="utf-8"))
        cls.sample_blind = json.loads(SAMPLE_BLIND_PATH.read_text(encoding="utf-8"))

    def test_v32_draft_and_blind_tags_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "report.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = verify_draft.main(
                    [
                        "--run-dir",
                        str(SAMPLE_RUN_DIR),
                        "--stage",
                        "b2",
                        "--draft-json",
                        str(SAMPLE_DRAFT_PATH),
                        "--blind-tags-json",
                        str(SAMPLE_BLIND_PATH),
                        "--pool-dir",
                        str(Path(tmp) / "pool"),
                        "--out-json",
                        str(out_json),
                        "--strict",
                    ]
                )
            self.assertEqual(rc, 0)
            rep = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(rep["verdict"], "PASS")
            self.assertTrue(rep["invariants"]["passed"])
            self.assertTrue(rep["sp_reprojection"]["fidelity_pass"])
            self.assertEqual(rep["blind_solve_check"]["answer_match"], True)
            self.assertEqual(rep["lexical_check"]["status"], "LEXICAL_PASS")
            self.assertIn(rep["goldilocks"]["status"], ("GOLDILOCKS_PASS", "STRUCTURAL_NOVELTY_PASS"))

    def test_recursive_self_tagging_and_bool_answer_blocked(self) -> None:
        bad_draft = copy.deepcopy(self.sample_draft)
        bad_draft["nested"] = {"v3_19d": {"pat": "entity_matching"}}
        errs = verify_draft.validate_draft_schema(bad_draft, "b2")
        self.assertTrue(any("Self-tagging" in e for e in errs))

        bool_draft = copy.deepcopy(self.sample_draft)
        bool_draft["answer"] = True
        errs2 = verify_draft.validate_draft_schema(bool_draft, "b2")
        self.assertTrue(any("answer" in e for e in errs2))

    def test_blind_solve_ambiguity_and_mismatch_fail(self) -> None:
        verifier = verify_draft.StageBVerifier(data_root=DATA_ROOT)
        lex_text, aud_text = verify_draft.extract_draft_texts(self.sample_draft, "b2")
        with tempfile.TemporaryDirectory() as tmp:
            rep = verifier.verify(
                auditor_context=self.aud_ctx,
                pat=self.sample_blind["pat_6way"],
                hops=self.sample_blind["hops"],
                b_tags=self.sample_blind["b_tags"],
                multi_panel=self.sample_blind["b_multi_panel"],
                cross_panel_link=self.sample_blind["cross_panel_link"],
                hidden_masking=self.sample_blind["hidden_masking"],
                stage="b2",
                draft_text=lex_text,
                audit_text=aud_text,
                pool_dir=Path(tmp),
                author_answer=2,
                solved_answer=3,
                ambiguity_flags=["복수정답 의심"],
            )
            self.assertEqual(rep["verdict"], "FAIL")
            self.assertTrue(any("BLIND_SOLVE_MISMATCH" in r for r in rep["reasons"]))
            self.assertTrue(any("BLIND_SOLVE_AMBIGUITY" in r for r in rep["reasons"]))

    def test_generator_safe_redacts_guard_hits(self) -> None:
        aud = copy.deepcopy(self.aud_ctx)
        aud["guard_scan_patterns"] = ["스펙트럼"]
        with tempfile.TemporaryDirectory() as tmp:
            aud_path = Path(tmp) / "aud.json"
            aud_path.write_text(json.dumps(aud, ensure_ascii=False), encoding="utf-8")
            out_json = Path(tmp) / "safe.json"
            out_md = Path(tmp) / "safe.md"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = verify_draft.main(
                    [
                        "--auditor-context",
                        str(aud_path),
                        "--stage",
                        "b2",
                        "--draft-json",
                        str(SAMPLE_DRAFT_PATH),
                        "--blind-tags-json",
                        str(SAMPLE_BLIND_PATH),
                        "--pool-dir",
                        str(Path(tmp) / "pool"),
                        "--generator-safe",
                        "--out-json",
                        str(out_json),
                        "--out-md",
                        str(out_md),
                    ]
                )
            self.assertEqual(rc, 0)
            stdout_txt = buf.getvalue()
            json_txt = out_json.read_text(encoding="utf-8")
            md_txt = out_md.read_text(encoding="utf-8")
            self.assertNotIn("스펙트럼", stdout_txt)
            self.assertNotIn("스펙트럼", json_txt)
            self.assertNotIn("스펙트럼", md_txt)
            parsed = json.loads(json_txt)
            self.assertEqual(parsed["verdict"], "REVISE")
            self.assertEqual(parsed["guard_scan"]["guard_hit_count"], 1)
            self.assertNotIn("guard_hits", parsed["guard_scan"])

    def test_pool_ingest_closed_loop_and_force_no_self_collision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pool_dir = Path(tmp) / "pool"
            # 1) Path traversal blocked
            with self.assertRaises(ValueError):
                pool_ingest.ingest_item(
                    auditor_context=self.aud_ctx,
                    draft_doc=self.sample_draft,
                    blind_doc=self.sample_blind,
                    item_id="../escape",
                    pool_dir=pool_dir,
                )

            # 2) Clean ingest succeeds
            out_path, record, report = pool_ingest.ingest_item(
                auditor_context=self.aud_ctx,
                draft_doc=self.sample_draft,
                blind_doc=self.sample_blind,
                item_id="gen-20261212-001",
                pool_dir=pool_dir,
            )
            self.assertTrue(out_path.exists())
            self.assertEqual(len(record["block_a"]), 820)
            self.assertEqual(len(record["v3_block_b_raw"]), 8)
            self.assertEqual(len(record["v3_block_c_raw"]), 11)
            self.assertEqual(report["verdict"], "PASS")

            # 3) Identical 2nd item gets blocked as LEXICAL_OVERLAP_WARNING (FAIL) by pool closed loop!
            with self.assertRaises(ValueError) as ctx:
                pool_ingest.ingest_item(
                    auditor_context=self.aud_ctx,
                    draft_doc=self.sample_draft,
                    blind_doc=self.sample_blind,
                    item_id="gen-20261212-002",
                    pool_dir=pool_dir,
                )
            self.assertIn("FAIL", str(ctx.exception))

            # 4) Duplicate without --force fails; with --force succeeds without self-collision
            with self.assertRaises(FileExistsError):
                pool_ingest.ingest_item(
                    auditor_context=self.aud_ctx,
                    draft_doc=self.sample_draft,
                    blind_doc=self.sample_blind,
                    item_id="gen-20261212-001",
                    pool_dir=pool_dir,
                    force=False,
                )
            out_path2, _, report2 = pool_ingest.ingest_item(
                auditor_context=self.aud_ctx,
                draft_doc=self.sample_draft,
                blind_doc=self.sample_blind,
                item_id="gen-20261212-001",
                pool_dir=pool_dir,
                force=True,
            )
            self.assertEqual(out_path2, out_path)
            self.assertEqual(report2["verdict"], "PASS")

    def test_corrupted_pool_file_skipped_with_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pool_dir = Path(tmp) / "pool"
            pool_dir.mkdir()
            (pool_dir / "bad.json").write_text(
                json.dumps({"id": "bad", "block_a": [1.0, float("nan")], "v3_block_b_raw": [0], "v3_block_c_raw": [0]}),
                encoding="utf-8",
            )
            verifier = verify_draft.StageBVerifier(data_root=DATA_ROOT)
            lex_text, aud_text = verify_draft.extract_draft_texts(self.sample_draft, "b2")
            rep = verifier.verify(
                auditor_context=self.aud_ctx,
                pat=self.sample_blind["pat_6way"],
                hops=self.sample_blind["hops"],
                b_tags=self.sample_blind["b_tags"],
                multi_panel=self.sample_blind["b_multi_panel"],
                cross_panel_link=self.sample_blind["cross_panel_link"],
                hidden_masking=self.sample_blind["hidden_masking"],
                stage="b2",
                draft_text=lex_text,
                audit_text=aud_text,
                pool_dir=pool_dir,
            )
            self.assertEqual(rep["verdict"], "PASS")
            self.assertEqual(len(rep["pool_warnings"]), 1)


if __name__ == "__main__":
    unittest.main()
