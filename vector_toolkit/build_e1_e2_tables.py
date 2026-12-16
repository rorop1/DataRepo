"""
Idempotent builder for E1 (choice structure) and E2 (empirical response/distractor stats)
tables and separated pre-exam / post-exam views in unified_v4_287.db.

Design invariants (post doubt-driven-development v2):
- Existing tables (`standards`, `questions`, `fair_vectors`) are NEVER modified.
- `e1_choice_structure`: pure deterministic pre-exam features (no E2-supervised MOO/clustering).
- `e2_choice_observations`: long-format choice-level observations preserving subset bitmasks.
- `e2_item_metrics`: Megastudy single-source core (250 rows) to avoid rank-15 regime discontinuity;
  conditional distractor metrics use `sum(d_i)` as denominator.
- `e2_source_diagnostics`: overlap-only (150 rows) Megastudy vs EBSi diagnostics, excluded from core E2.
- Three separated views (`v_pre_exam_intrinsic`, `v_pre_exam_slotted`, `v_post_exam_analysis`)
  prevent accidental target leakage and preserve strict 1:1 (287-row) item grain.
"""

from __future__ import annotations

import csv
import json
import math
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

DB_PATH = Path(r"C:\Workspace\vector_toolkit\data\unified_v4_287.db")
CSV_PATH = Path(r"C:\Workspace\vector_toolkit\data\error_rate_choices_merged.csv")
SCHEMA_VERSION = "e1_e2_v2.0"

CIRCLED = {"①": 1, "②": 2, "③": 3, "④": 4, "⑤": 5}
ALL7 = [
    frozenset({1}),
    frozenset({2}),
    frozenset({3}),
    frozenset({1, 2}),
    frozenset({1, 3}),
    frozenset({2, 3}),
    frozenset({1, 2, 3}),
]


def strip_choice_prefix(s: str) -> str:
    return re.sub(r"^[①②③④⑤]\s*", "", s.strip()).strip()


def parse_subset_tokens(choice_text: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,，]\s*", choice_text) if p.strip()]


def subset_to_bitmask(s: frozenset[int]) -> int:
    mask = 0
    for elem in s:
        mask |= 1 << (elem - 1)
    return mask


def canonical_equiv_class(adopted_sets: set[frozenset[int]]) -> str:
    omitted = [s for s in ALL7 if s not in adopted_sets]
    if len(omitted) != 2:
        raise ValueError(f"Expected 2 omitted subsets, got {len(omitted)}")
    a, b = sorted(omitted, key=len)
    la, lb = len(a), len(b)
    if la == 1 and lb == 1:
        return "C1_omit_2_singletons"
    if la == 2 and lb == 2:
        return "C2_omit_2_pairs"
    if la == 1 and lb == 2:
        if a.issubset(b):
            return "C3_omit_single_and_containing_pair"
        return "C4_omit_single_and_disjoint_pair"
    if la == 1 and lb == 3:
        return "C5_omit_single_and_triple"
    if la == 2 and lb == 3:
        return "C6_omit_pair_and_triple"
    raise ValueError(f"Unexpected omitted cardinalities: {la}, {lb}")


def compute_conditional_distractor_stats(
    probs: list[float], ans_num: int
) -> tuple[float, float | None, float | None, int, float]:
    """Return (sum_d, concentration, normalized_entropy, max_d_choice, max_d_pct)."""
    d_pairs = [(i + 1, probs[i]) for i in range(5) if (i + 1) != ans_num]
    sum_d = sum(v for _, v in d_pairs)
    max_d_choice, max_d_pct = max(d_pairs, key=lambda kv: (kv[1], -kv[0]))
    if sum_d <= 0.0:
        return sum_d, None, None, max_d_choice, max_d_pct
    conc = max_d_pct / sum_d
    rel = [v / sum_d for _, v in d_pairs if v > 0.0]
    ent = -sum(p * math.log(p) for p in rel) / math.log(4.0)
    return sum_d, conc, ent, max_d_choice, max_d_pct


def hamming_flip_info(
    key_mask: int | None, choice_mask: int | None
) -> tuple[int | None, int | None, str | None]:
    if key_mask is None or choice_mask is None:
        return None, None, None
    xor_val = key_mask ^ choice_mask
    dist = bin(xor_val).count("1")
    if dist != 1:
        return dist, None, None
    pos = int(math.log2(xor_val)) + 1  # 1=ㄱ/A, 2=ㄴ/B, 3=ㄷ/C
    direction = "false_accept" if (choice_mask & xor_val) else "false_reject"
    return dist, pos, direction


def build(db_path: Path = DB_PATH, csv_path: Path = CSV_PATH) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")

    questions = conn.execute("SELECT * FROM questions ORDER BY id").fetchall()
    assert len(questions) == 287, f"Expected 287 questions, found {len(questions)}"

    # 1. Extract E1 deterministic features
    e1_rows = []
    item_choice_masks: dict[str, list[int] | None] = {}
    item_key_mask: dict[str, int | None] = {}
    item_ans_num: dict[str, int] = {}
    by_exam_qnum: dict[tuple[str, int], sqlite3.Row] = {}

    for r in questions:
        iid = r["id"]
        by_exam_qnum[(r["exam_id"], r["q_num"])] = r
        qj = json.loads(r["question_json"])
        ans_raw = json.loads(r["answer_json"])
        ans_num = CIRCLED[ans_raw]
        item_ans_num[iid] = ans_num

        stem = qj.get("stem", "") or ""
        bogi = str(qj.get("bogi", "") or "")
        stimuli = str(qj.get("stimuli", "") or "")
        choices = qj.get("choices", [])
        cleaned = [strip_choice_prefix(c) for c in choices]
        tok_lists = [parse_subset_tokens(c) for c in cleaned]
        all_toks = {t for tl in tok_lists for t in tl}

        is_gnd_sub = bool(all_toks) and all_toks.issubset({"ㄱ", "ㄴ", "ㄷ"})
        is_abc_sub = bool(all_toks) and all_toks.issubset({"A", "B", "C"})
        has_student_text = any("학생" in s for s in (stem, stimuli, bogi))

        mapping: dict[str, int] | None = None
        if is_gnd_sub:
            ptype = "gnd_combo"
            is_gnd, is_sabc, is_other = 1, 0, 0
            mapping = {"ㄱ": 1, "ㄴ": 2, "ㄷ": 3}
        elif is_abc_sub and has_student_text:
            ptype = "student_abc_combo"
            is_gnd, is_sabc, is_other = 0, 1, 0
            mapping = {"A": 1, "B": 2, "C": 3}
        else:
            ptype = "other"
            is_gnd, is_sabc, is_other = 0, 0, 1

        if mapping is not None:
            sets = [frozenset(mapping[t] for t in tl) for tl in tok_lists]
            assert len(sets) == 5 and len(set(sets)) == 5, f"Malformed combo on {iid}"
            masks = [subset_to_bitmask(s) for s in sets]
            item_choice_masks[iid] = masks
            k_mask = masks[ans_num - 1]
            item_key_mask[iid] = k_mask
            pat_bits = "".join("1" if s in sets else "0" for s in ALL7)
            c_class = canonical_equiv_class(set(sets))
            mean_stmts = round(sum(len(s) for s in sets) / 5.0, 2)
            is_combo = 1
            stmt_cnt = 3
            miss_reason = None
        else:
            item_choice_masks[iid] = None
            item_key_mask[iid] = None
            k_mask = None
            pat_bits = None
            c_class = None
            mean_stmts = None
            is_combo = 0
            stmt_cnt = None
            miss_reason = "not_applicable_combo"

        e1_rows.append(
            (
                iid,
                ptype,
                is_gnd,
                is_sabc,
                is_other,
                is_combo,
                stmt_cnt,
                pat_bits,
                c_class,
                mean_stmts,
                ans_num,
                k_mask,
                miss_reason,
                SCHEMA_VERSION,
            )
        )

    # 2. Parse E2 CSV (250 Megastudy + 150 EBSi)
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        csv_rows = list(csv.DictReader(f))
    assert len(csv_rows) == 250, f"Expected 250 CSV rows, found {len(csv_rows)}"

    # Compute per-exam Megastudy mean & population SD
    exam_errs: dict[str, list[float]] = defaultdict(list)
    for row in csv_rows:
        exam_errs[row["exam_id"]].append(100.0 - float(row["mega_correct_rate"]))

    exam_moments: dict[str, tuple[float, float]] = {}
    for eid, errs in exam_errs.items():
        mu = sum(errs) / len(errs)
        var = sum((x - mu) ** 2 for x in errs) / len(errs)
        sd = math.sqrt(var)
        assert sd > 0.0, f"Zero SD for exam {eid}"
        exam_moments[eid] = (mu, sd)

    obs_rows = []
    metric_rows = []
    diag_rows = []

    for row in csv_rows:
        eid = row["exam_id"]
        qn = int(row["q_num"])
        qrow = by_exam_qnum[(eid, qn)]
        iid = qrow["id"]
        ans_num = item_ans_num[iid]
        assert int(row["answer"]) == ans_num, f"Answer mismatch on {iid}"

        c_masks = item_choice_masks[iid]
        k_mask = item_key_mask[iid]

        # Megastudy observations (5 choices)
        mp = [float(row[f"mega_p{i}"]) for i in range(1, 6)]
        m_err = 100.0 - float(row["mega_correct_rate"])
        for c_idx in range(1, 6):
            cmask = c_masks[c_idx - 1] if c_masks is not None else None
            is_k = 1 if c_idx == ans_num else 0
            h_dist, f_pos, f_dir = hamming_flip_info(k_mask, cmask)
            obs_rows.append(
                (
                    iid,
                    eid,
                    "megastudy",
                    c_idx,
                    cmask,
                    is_k,
                    mp[c_idx - 1],
                    h_dist,
                    f_pos,
                    f_dir,
                    None,
                )
            )

        # Core E2 item metrics (Megastudy single-source)
        sum_d, conc, ent, max_d_choice, max_d_pct = compute_conditional_distractor_stats(
            mp, ans_num
        )
        mu, sd = exam_moments[eid]
        err_z = (m_err - mu) / sd
        margin = mp[ans_num - 1] - max_d_pct
        max_d_mask = c_masks[max_d_choice - 1] if c_masks is not None else None
        md_h, md_pos, md_dir = hamming_flip_info(k_mask, max_d_mask)
        low_rel = 1 if (m_err < 5.0 or sum_d < 5.0) else 0
        miss_r = "zero_error_undefined" if sum_d <= 0.0 else None

        metric_rows.append(
            (
                iid,
                eid,
                "megastudy",
                round(m_err, 4),
                round(sum_d, 4),
                round(err_z, 6),
                round(conc, 6) if conc is not None else None,
                round(ent, 6) if ent is not None else None,
                round(margin, 4),
                max_d_choice,
                round(max_d_pct, 4),
                md_h,
                md_pos,
                md_dir,
                low_rel,
                miss_r,
                round(mu, 6),
                round(sd, 6),
                SCHEMA_VERSION,
            )
        )

        # EBSi overlap (150 items)
        if row.get("ebsi_error_rate", "") not in ("", None):
            ebsi_rank = int(row["ebsi_rank"])
            ebsi_err = float(row["ebsi_error_rate"])
            ep = [float(row[f"ebsi_p{i}"]) for i in range(1, 6)]
            for c_idx in range(1, 6):
                cmask = c_masks[c_idx - 1] if c_masks is not None else None
                is_k = 1 if c_idx == ans_num else 0
                h_dist, f_pos, f_dir = hamming_flip_info(k_mask, cmask)
                obs_rows.append(
                    (
                        iid,
                        eid,
                        "ebsi",
                        c_idx,
                        cmask,
                        is_k,
                        ep[c_idx - 1],
                        h_dist,
                        f_pos,
                        f_dir,
                        ebsi_rank,
                    )
                )
            _, e_conc, e_ent, e_max_choice, _ = compute_conditional_distractor_stats(
                ep, ans_num
            )
            agree = 1 if e_max_choice == max_d_choice else 0
            diag_rows.append(
                (
                    iid,
                    eid,
                    ebsi_rank,
                    round(ebsi_err, 4),
                    round(m_err, 4),
                    round(ebsi_err - m_err, 4),
                    round(e_conc, 6) if e_conc is not None else None,
                    round(e_ent, 6) if e_ent is not None else None,
                    e_max_choice,
                    agree,
                    SCHEMA_VERSION,
                )
            )

    # 3. Atomic DDL + Insert + Views
    with conn:
        conn.executescript(
            """
            DROP VIEW IF EXISTS v_post_exam_analysis;
            DROP VIEW IF EXISTS v_pre_exam_slotted;
            DROP VIEW IF EXISTS v_pre_exam_intrinsic;

            DROP TABLE IF EXISTS e2_source_diagnostics;
            DROP TABLE IF EXISTS e2_item_metrics;
            DROP TABLE IF EXISTS e2_choice_observations;
            DROP TABLE IF EXISTS e1_choice_structure;

            CREATE TABLE e1_choice_structure (
                item_id TEXT PRIMARY KEY REFERENCES questions(id),
                presentation_type TEXT NOT NULL
                    CHECK (presentation_type IN ('gnd_combo', 'student_abc_combo', 'other')),
                is_gnd INTEGER NOT NULL CHECK (is_gnd IN (0, 1)),
                is_student_abc INTEGER NOT NULL CHECK (is_student_abc IN (0, 1)),
                is_other INTEGER NOT NULL CHECK (is_other IN (0, 1)),
                is_combo_applicable INTEGER NOT NULL CHECK (is_combo_applicable IN (0, 1)),
                statement_count INTEGER CHECK (statement_count IS NULL OR statement_count >= 2),
                subset_pattern_mask TEXT
                    CHECK (subset_pattern_mask IS NULL OR length(subset_pattern_mask) = 7),
                canonical_equiv_class TEXT,
                mean_statements_per_choice REAL,
                answer_num INTEGER NOT NULL CHECK (answer_num BETWEEN 1 AND 5),
                key_subset_bitmask INTEGER
                    CHECK (key_subset_bitmask IS NULL OR key_subset_bitmask BETWEEN 1 AND 7),
                missing_reason TEXT,
                schema_version TEXT NOT NULL,
                CHECK (is_gnd + is_student_abc + is_other = 1),
                CHECK (
                    (is_combo_applicable = 1 AND subset_pattern_mask IS NOT NULL AND canonical_equiv_class IS NOT NULL)
                    OR
                    (is_combo_applicable = 0 AND subset_pattern_mask IS NULL AND canonical_equiv_class IS NULL)
                )
            );

            CREATE TABLE e2_choice_observations (
                item_id TEXT NOT NULL REFERENCES questions(id),
                exam_id TEXT NOT NULL,
                source TEXT NOT NULL CHECK (source IN ('megastudy', 'ebsi')),
                choice_num INTEGER NOT NULL CHECK (choice_num BETWEEN 1 AND 5),
                subset_bitmask INTEGER
                    CHECK (subset_bitmask IS NULL OR subset_bitmask BETWEEN 1 AND 7),
                is_key INTEGER NOT NULL CHECK (is_key IN (0, 1)),
                share_pct REAL NOT NULL CHECK (share_pct BETWEEN 0.0 AND 100.0),
                hamming_dist_to_key INTEGER
                    CHECK (hamming_dist_to_key IS NULL OR hamming_dist_to_key BETWEEN 0 AND 3),
                flipped_pos INTEGER CHECK (flipped_pos IS NULL OR flipped_pos IN (1, 2, 3)),
                flip_dir TEXT CHECK (flip_dir IS NULL OR flip_dir IN ('false_accept', 'false_reject')),
                ebsi_rank INTEGER CHECK (ebsi_rank IS NULL OR ebsi_rank BETWEEN 1 AND 15),
                PRIMARY KEY (item_id, source, choice_num)
            );

            CREATE TABLE e2_item_metrics (
                item_id TEXT PRIMARY KEY REFERENCES questions(id),
                exam_id TEXT NOT NULL,
                source TEXT NOT NULL CHECK (source = 'megastudy'),
                raw_error_rate REAL NOT NULL CHECK (raw_error_rate BETWEEN 0.0 AND 100.0),
                sum_distractor_pct REAL NOT NULL CHECK (sum_distractor_pct >= 0.0),
                within_exam_error_z REAL NOT NULL,
                cond_distractor_concentration REAL
                    CHECK (cond_distractor_concentration IS NULL OR (cond_distractor_concentration >= 0.2499 AND cond_distractor_concentration <= 1.0001)),
                cond_distractor_entropy REAL
                    CHECK (cond_distractor_entropy IS NULL OR (cond_distractor_entropy >= -0.0001 AND cond_distractor_entropy <= 1.0001)),
                correct_vs_max_distractor_margin REAL NOT NULL,
                max_distractor_choice INTEGER NOT NULL CHECK (max_distractor_choice BETWEEN 1 AND 5),
                max_distractor_pct REAL NOT NULL,
                max_distractor_hamming INTEGER
                    CHECK (max_distractor_hamming IS NULL OR max_distractor_hamming BETWEEN 1 AND 3),
                max_distractor_flipped_pos INTEGER
                    CHECK (max_distractor_flipped_pos IS NULL OR max_distractor_flipped_pos IN (1, 2, 3)),
                max_distractor_flip_dir TEXT
                    CHECK (max_distractor_flip_dir IS NULL OR max_distractor_flip_dir IN ('false_accept', 'false_reject')),
                low_error_reliability_flag INTEGER NOT NULL CHECK (low_error_reliability_flag IN (0, 1)),
                missing_reason TEXT,
                exam_mean_error REAL NOT NULL,
                exam_sd_error REAL NOT NULL CHECK (exam_sd_error > 0.0),
                schema_version TEXT NOT NULL
            );

            CREATE TABLE e2_source_diagnostics (
                item_id TEXT PRIMARY KEY REFERENCES questions(id),
                exam_id TEXT NOT NULL,
                ebsi_rank INTEGER NOT NULL CHECK (ebsi_rank BETWEEN 1 AND 15),
                ebsi_error_rate REAL NOT NULL CHECK (ebsi_error_rate BETWEEN 0.0 AND 100.0),
                mega_error_rate REAL NOT NULL CHECK (mega_error_rate BETWEEN 0.0 AND 100.0),
                ebsi_minus_mega_error_pp REAL NOT NULL,
                ebsi_cond_concentration REAL,
                ebsi_cond_entropy REAL,
                ebsi_max_distractor_choice INTEGER NOT NULL CHECK (ebsi_max_distractor_choice BETWEEN 1 AND 5),
                max_distractor_agree INTEGER NOT NULL CHECK (max_distractor_agree IN (0, 1)),
                schema_version TEXT NOT NULL
            );

            CREATE INDEX idx_e2_obs_exam_source ON e2_choice_observations(exam_id, source);
            CREATE INDEX idx_e2_metrics_exam ON e2_item_metrics(exam_id);
            CREATE INDEX idx_e2_diag_exam ON e2_source_diagnostics(exam_id);
            """
        )

        conn.executemany(
            "INSERT INTO e1_choice_structure VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            e1_rows,
        )
        conn.executemany(
            "INSERT INTO e2_choice_observations VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            obs_rows,
        )
        conn.executemany(
            "INSERT INTO e2_item_metrics VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            metric_rows,
        )
        conn.executemany(
            "INSERT INTO e2_source_diagnostics VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            diag_rows,
        )

        # Separated Read Views (1:1 287-row grain)
        conn.executescript(
            """
            CREATE VIEW v_pre_exam_intrinsic AS
            SELECT
                q.id AS item_id,
                q.dataset,
                q.exam_id,
                fv.primary_standard,
                fv.domain_num,
                fv.dci_primary,
                fv.sp_primary,
                fv.hops,
                fv.pat_6way,
                fv.block_a_json,
                fv.block_b_json,
                fv.block_c_json,
                e1.presentation_type,
                e1.is_gnd,
                e1.is_student_abc,
                e1.is_other,
                e1.is_combo_applicable,
                e1.statement_count,
                e1.subset_pattern_mask,
                e1.canonical_equiv_class,
                e1.mean_statements_per_choice,
                e1.answer_num,
                e1.key_subset_bitmask,
                e1.missing_reason AS e1_missing_reason
            FROM questions q
            JOIN fair_vectors fv ON fv.id = q.id
            JOIN e1_choice_structure e1 ON e1.item_id = q.id;

            CREATE VIEW v_pre_exam_slotted AS
            SELECT
                pre.*,
                q.q_num,
                q.score,
                CASE WHEN q.q_num IS NOT NULL AND q.score IS NOT NULL THEN 1 ELSE 0 END AS has_valid_slot
            FROM v_pre_exam_intrinsic pre
            JOIN questions q ON q.id = pre.item_id;

            CREATE VIEW v_post_exam_analysis AS
            SELECT
                sl.*,
                CASE WHEN m.item_id IS NOT NULL THEN 'observed' ELSE 'unadministered_kice' END AS e2_status,
                m.raw_error_rate,
                m.sum_distractor_pct,
                m.within_exam_error_z,
                m.cond_distractor_concentration,
                m.cond_distractor_entropy,
                m.correct_vs_max_distractor_margin,
                m.max_distractor_choice,
                m.max_distractor_pct,
                m.max_distractor_hamming,
                m.max_distractor_flipped_pos,
                m.max_distractor_flip_dir,
                m.low_error_reliability_flag,
                m.exam_mean_error,
                m.exam_sd_error,
                d.ebsi_rank,
                d.ebsi_error_rate,
                d.ebsi_minus_mega_error_pp,
                d.ebsi_cond_concentration,
                d.ebsi_cond_entropy,
                d.ebsi_max_distractor_choice,
                d.max_distractor_agree
            FROM v_pre_exam_slotted sl
            LEFT JOIN e2_item_metrics m ON m.item_id = sl.item_id
            LEFT JOIN e2_source_diagnostics d ON d.item_id = sl.item_id;
            """
        )

    print(
        f"SUCCESS: e1={len(e1_rows)}, e2_obs={len(obs_rows)}, "
        f"e2_metrics={len(metric_rows)}, e2_diag={len(diag_rows)}"
    )
    conn.close()


if __name__ == "__main__":
    build()
