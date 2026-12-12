#!/usr/bin/env python3
"""Stage B1/B2 Closed-Loop Telemetry Verifier (SPEC.md V3 / SPEC-algo-v31 & v32).

Verifies a B1 (stimulus) or B2 (full item) draft against:
  1) Draft & Blind-Tags JSON schema validation + recursive self-tagging block
  2) Hard Invariants (INV-1 ~ INV-5) on v3_19d tags
  3) Blind-Solve integrity (solved_answer match, ambiguity_flags, semantic_guard_violations)
  4) Target CA Reprojection & Fidelity (ca_axis cosine >= 0.85 + exact CA match + secondary margin)
  5) Goldilocks Novelty Band (default 40:30:30 cosine in [0.50, 0.82] vs 287 DB + generated_pool/)
  6) Lexical Overlap Check (word bigram Jaccard vs 287 DB + generated_pool/, dead-zone 0)
  7) Topic Keyword & Precision Guard Scan (+ --generator-safe full redaction)

Zero external dependencies (Python stdlib + vector_toolkit.abc_query).
Reads all source assets under C:\\Data strictly Read-Only.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import math
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

STAGE_B_DIR = Path(__file__).resolve().parent
DATA_ROOT = STAGE_B_DIR.parent
if str(DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_ROOT))

from vector_toolkit.abc_query import (  # noqa: E402
    B_SHORT_TO_FULL,
    PAT_SHORT_TO_FULL,
    VectorToolkit,
    dot,
    l2_normalize,
)

DEFAULT_GENERATED_POOL = DATA_ROOT / "generated_pool"

FORBIDDEN_SELF_TAG_KEYS = frozenset(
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


def _extract_tokens(text: str) -> list[str]:
    return re.findall(r"[가-힣A-Za-z0-9]+", text.lower())


def _bigrams(tokens: list[str]) -> set[tuple[str, str]]:
    if len(tokens) < 2:
        return {(t, "") for t in tokens}
    return {(tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1)}


def _flatten_value(val: Any) -> list[str]:
    if isinstance(val, str):
        s = val.strip()
        return [s] if s else []
    if isinstance(val, list):
        out: list[str] = []
        for item in val:
            out.extend(_flatten_value(item))
        return out
    if isinstance(val, dict):
        out = []
        for v in val.values():
            out.extend(_flatten_value(v))
        return out
    return []


def _flatten_question_json(qj: Any) -> str:
    if isinstance(qj, str):
        return qj
    if not isinstance(qj, dict):
        return ""
    parts: list[str] = []
    for key in ("stem", "stimuli", "bogi", "choices", "figure_description"):
        val = qj.get(key)
        if isinstance(val, str):
            parts.append(val)
        elif isinstance(val, list):
            parts.extend(str(x) for x in val)
        elif isinstance(val, dict):
            parts.append(json.dumps(val, ensure_ascii=False))
    return " ".join(parts)


def find_forbidden_tag_keys(obj: Any, path: str = "$") -> list[str]:
    """Recursively find any self-tagging keys in a draft JSON tree."""
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            cur = f"{path}.{k}"
            if k in FORBIDDEN_SELF_TAG_KEYS:
                hits.append(cur)
            hits.extend(find_forbidden_tag_keys(v, cur))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(find_forbidden_tag_keys(item, f"{path}[{idx}]"))
    return hits


def validate_draft_schema(draft: dict[str, Any], stage: str) -> list[str]:
    """Validate B1 or B2 draft JSON schema per SPEC-algo-v31 §3.2."""
    errors: list[str] = []
    if not isinstance(draft, dict):
        return ["Draft JSON root must be an object."]

    tag_hits = find_forbidden_tag_keys(draft)
    if tag_hits:
        errors.append(f"Self-tagging keys forbidden in draft JSON: {', '.join(tag_hits)}")

    stim = draft.get("stimulus_blocks")
    if not isinstance(stim, list) or not stim or not _flatten_value(stim):
        errors.append("Draft requires non-empty list 'stimulus_blocks'.")

    figs = draft.get("figure_specs")
    if not isinstance(figs, list):
        errors.append("Draft requires list 'figure_specs' (may be [] for text-only CA_02).")

    if stage == "b1":
        isp = draft.get("intended_solution_path")
        if not isinstance(isp, list) or not _flatten_value(isp):
            errors.append("B1 draft requires non-empty list 'intended_solution_path'.")
        vs = draft.get("variation_summary")
        if not isinstance(vs, str) or not vs.strip():
            errors.append("B1 draft requires non-empty string 'variation_summary'.")
    elif stage == "b2":
        stem = draft.get("stem")
        if not isinstance(stem, str) or not stem.strip():
            errors.append("B2 draft requires non-empty string 'stem'.")
        bogi = draft.get("bogi")
        if not isinstance(bogi, list):
            errors.append("B2 draft requires list 'bogi'.")
        choices = draft.get("choices")
        if (
            not isinstance(choices, list)
            or len(choices) != 5
            or any(not isinstance(c, str) or not c.strip() for c in choices)
        ):
            errors.append("B2 draft requires 'choices' with exactly 5 non-empty strings.")
        ans = draft.get("answer")
        if isinstance(ans, bool) or not isinstance(ans, int) or ans not in (1, 2, 3, 4, 5):
            errors.append("B2 draft requires integer 'answer' in 1..5 (bool rejected).")
        steps = draft.get("solution_steps")
        if not isinstance(steps, list) or not _flatten_value(steps):
            errors.append("B2 draft requires non-empty list 'solution_steps'.")
        dm = draft.get("distractor_mechanisms")
        if not isinstance(dm, dict):
            errors.append("B2 draft requires dict 'distractor_mechanisms'.")
        elif not isinstance(ans, bool) and isinstance(ans, int) and ans in (1, 2, 3, 4, 5):
            expected_keys = {str(i) for i in range(1, 6) if i != ans}
            actual_keys = {str(k) for k in dm.keys()}
            if actual_keys != expected_keys:
                errors.append(
                    f"B2 'distractor_mechanisms' keys must match non-answer choices {sorted(expected_keys)}, "
                    f"got {sorted(actual_keys)}."
                )
            else:
                empty_vals = [k for k, v in dm.items() if not isinstance(v, str) or not v.strip()]
                if empty_vals:
                    errors.append(f"B2 'distractor_mechanisms' has empty explanation for keys: {empty_vals}.")
    return errors


def validate_and_extract_blind_tags(blind: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Validate canonical blind_tags.json / blind_critic.json and normalize fields."""
    errors: list[str] = []
    if not isinstance(blind, dict):
        return {}, ["Blind tags JSON root must be an object."]

    pat = blind.get("pat_6way") or blind.get("pat")
    if not isinstance(pat, str) or not pat.strip():
        errors.append("Blind tags require non-empty string 'pat_6way' (or 'pat').")

    hops = blind.get("hops")
    if isinstance(hops, bool) or not isinstance(hops, int) or hops not in (1, 2, 3):
        errors.append("Blind tags require integer 'hops' in {1, 2, 3} (bool rejected).")

    b_tags = blind.get("b_tags")
    if not isinstance(b_tags, list) or not [x for x in b_tags if isinstance(x, str) and x.strip()]:
        errors.append("Blind tags require non-empty list[str] 'b_tags'.")

    mp_raw = blind.get("b_multi_panel") if "b_multi_panel" in blind else blind.get("multi_panel")
    if not isinstance(mp_raw, bool):
        errors.append("Blind tags require boolean 'b_multi_panel' (or 'multi_panel').")

    cp_raw = blind.get("cross_panel_link") if "cross_panel_link" in blind else blind.get("cross")
    if not isinstance(cp_raw, bool):
        errors.append("Blind tags require boolean 'cross_panel_link' (or 'cross').")

    hm_raw = blind.get("hidden_masking") if "hidden_masking" in blind else blind.get("mask")
    if isinstance(hm_raw, bool) or not isinstance(hm_raw, (int, float)) or float(hm_raw) not in (0.0, 0.5, 1.0):
        errors.append("Blind tags require float 'hidden_masking' (or 'mask') in {0.0, 0.5, 1.0}.")

    solved_answer = blind.get("solved_answer")
    if solved_answer is not None and (
        isinstance(solved_answer, bool) or not isinstance(solved_answer, int) or solved_answer not in (1, 2, 3, 4, 5)
    ):
        errors.append("Blind tags optional 'solved_answer' must be integer 1..5 when present.")

    ambiguity_flags = blind.get("ambiguity_flags")
    if ambiguity_flags is not None and not isinstance(ambiguity_flags, list):
        errors.append("Blind tags optional 'ambiguity_flags' must be a list when present.")

    sem_guards = blind.get("semantic_guard_violations")
    if sem_guards is not None and not isinstance(sem_guards, list):
        errors.append("Blind tags optional 'semantic_guard_violations' must be a list when present.")

    norm = {
        "pat": str(pat).strip() if isinstance(pat, str) else "",
        "hops": int(hops) if isinstance(hops, int) and not isinstance(hops, bool) else 0,
        "b_tags": [str(x).strip() for x in b_tags if isinstance(x, str) and x.strip()] if isinstance(b_tags, list) else [],
        "multi_panel": bool(mp_raw) if isinstance(mp_raw, bool) else False,
        "cross_panel_link": bool(cp_raw) if isinstance(cp_raw, bool) else False,
        "hidden_masking": float(hm_raw) if isinstance(hm_raw, (int, float)) and not isinstance(hm_raw, bool) else 0.0,
        "solved_answer": solved_answer if isinstance(solved_answer, int) and not isinstance(solved_answer, bool) else None,
        "ambiguity_flags": list(ambiguity_flags) if isinstance(ambiguity_flags, list) else [],
        "semantic_guard_violations": list(sem_guards) if isinstance(sem_guards, list) else [],
    }
    return norm, errors


def extract_draft_texts(draft: dict[str, Any], stage: str) -> tuple[str, str]:
    """Return (lexical_text, audit_text) per SPEC-algo-v31 §3.2."""
    lex_parts: list[str] = []
    lex_parts.extend(_flatten_value(draft.get("stimulus_blocks")))
    lex_parts.extend(_flatten_value(draft.get("figure_specs")))
    if stage == "b2":
        lex_parts.extend(_flatten_value(draft.get("stem")))
        lex_parts.extend(_flatten_value(draft.get("bogi")))
        lex_parts.extend(_flatten_value(draft.get("choices")))
    lexical_text = " ".join(lex_parts).strip()

    audit_parts = [lexical_text] if lexical_text else []
    audit_parts.extend(_flatten_value(draft.get("solution_steps")))
    if stage == "b1":
        audit_parts.extend(_flatten_value(draft.get("intended_solution_path")))
    audit_text = " ".join(audit_parts).strip()
    return lexical_text, audit_text


def _is_valid_finite_vec(vec: Any, expected_len: int) -> bool:
    if not isinstance(vec, list) or len(vec) != expected_len:
        return False
    for x in vec:
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            return False
        if not math.isfinite(float(x)):
            return False
    return True


class StageBVerifier:
    def __init__(self, data_root: Path = DATA_ROOT) -> None:
        self.data_root = Path(data_root)
        self.tk = VectorToolkit(data_root=self.data_root)
        self.block_a_centroids_path = self.data_root / "block_a_prime_eval" / "block_a_centroids_k22_h3.json"
        self.v3_db_path = self.data_root / "01_datasets" / "vectors" / "v3" / "unified_v3_287.db"
        tiered_path = self.data_root / "standards_distill" / "standards_tiered_31_llm_refined.json"
        enriched_path = self.data_root / "02_curriculum" / "standards" / "standards_enriched.json"
        self.standards_path = tiered_path if tiered_path.exists() else enriched_path
        ba_doc = json.loads(self.block_a_centroids_path.read_text(encoding="utf-8"))
        self.block_a_centroids: dict[str, list[float]] = ba_doc["centroids"]

    def _load_db_texts(self) -> dict[str, str]:
        con = sqlite3.connect(f"file:{self.v3_db_path}?mode=ro", uri=True)
        rows = con.execute("SELECT id, raw_text, question_json FROM questions").fetchall()
        con.close()
        out: dict[str, str] = {}
        for iid, rt, qj_raw in rows:
            txt = ""
            if qj_raw:
                try:
                    txt = _flatten_question_json(json.loads(qj_raw))
                except Exception:
                    txt = qj_raw
            if not txt and rt:
                txt = rt
            out[iid] = txt
        return out

    def _load_curriculum_keywords_fallback(self, std_ids: list[str]) -> list[str]:
        if not std_ids or not self.standards_path.exists():
            return []
        try:
            raw = json.loads(self.standards_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        by_id: dict[str, dict[str, Any]] = {}
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, dict):
                    sid = entry.get("id") or entry.get("standard_id")
                    if sid:
                        by_id[str(sid)] = entry
        elif isinstance(raw, dict):
            if "standards" in raw and isinstance(raw["standards"], list):
                for entry in raw["standards"]:
                    if isinstance(entry, dict):
                        sid = entry.get("id") or entry.get("standard_id")
                        if sid:
                            by_id[str(sid)] = entry
            else:
                for k, v in raw.items():
                    if isinstance(v, dict):
                        by_id[str(k)] = v

        kws: list[str] = []
        seen: set[str] = set()
        for sid in std_ids:
            entry = by_id.get(sid)
            if not entry:
                continue
            ci = entry.get("core_indicators") or {}
            cand = entry.get("keywords") or ci.get("curriculum_keywords") or entry.get("curriculum_keywords") or []
            for kw in cand:
                if isinstance(kw, str) and kw.strip() and kw.strip() not in seen:
                    seen.add(kw.strip())
                    kws.append(kw.strip())
        return kws

    def _load_generated_pool_entries(
        self,
        pool_dir: Path,
        exclude_pool_ids: set[str] | None = None,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        if not pool_dir.exists() or not pool_dir.is_dir():
            return [], []
        excluded = exclude_pool_ids or set()
        entries: list[dict[str, Any]] = []
        warnings: list[str] = []
        for p in sorted(pool_dir.glob("*.json")):
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except Exception as exc:
                warnings.append(f"Skipped unreadable pool file '{p.name}': {exc}")
                continue
            if not isinstance(doc, dict):
                warnings.append(f"Skipped non-object pool file '{p.name}'.")
                continue
            pid = doc.get("id")
            if not isinstance(pid, str) or not pid.strip():
                warnings.append(f"Skipped pool file '{p.name}': missing valid 'id'.")
                continue
            if pid in excluded:
                continue
            if not (
                _is_valid_finite_vec(doc.get("block_a"), 820)
                and _is_valid_finite_vec(doc.get("v3_block_b_raw"), 8)
                and _is_valid_finite_vec(doc.get("v3_block_c_raw"), 11)
            ):
                warnings.append(
                    f"Skipped corrupted pool file '{p.name}' (id={pid}): invalid/non-finite vector dimensions (expected 820, 8, 11)."
                )
                continue
            entries.append(doc)
        return entries, warnings

    def build_bc_raw(
        self,
        pat: str,
        hops: int,
        b_tags: list[str],
        multi_panel: bool,
        cross_panel_link: bool,
        hidden_masking: float,
    ) -> tuple[list[float], list[float], list[str], list[str]]:
        violations: list[str] = []
        warnings: list[str] = []

        pat_full = PAT_SHORT_TO_FULL.get(pat, pat)
        if pat_full not in self.tk.c_dims[:6]:
            violations.append(f"INV-2 violation: invalid pat '{pat}' (valid: {list(PAT_SHORT_TO_FULL.keys())})")
        if hops not in (1, 2, 3):
            violations.append(f"INV-2 violation: invalid hops '{hops}' (must be 1, 2, or 3)")
        if hidden_masking not in (0.0, 0.5, 1.0):
            violations.append(f"INV-2 violation: invalid mask '{hidden_masking}' (must be 0.0, 0.5, or 1.0)")

        norm_b: list[str] = []
        for t in b_tags:
            tc = t.strip()
            if not tc:
                continue
            full = B_SHORT_TO_FULL.get(tc, tc)
            if full not in self.tk.b_dims:
                violations.append(f"INV-1 violation: unknown b_tag '{tc}'")
                continue
            if full == "b_multi_panel":
                multi_panel = True
            elif full not in norm_b:
                norm_b.append(full)

        if not norm_b:
            violations.append("INV-1 violation: at least one core Block B' tag is required.")
        if pat_full == "c_pat_direct_concept" and hops != 1:
            violations.append("INV-3 violation: direct_concept must have hops=1.")
        if cross_panel_link and (not multi_panel or hops < 2):
            violations.append("INV-4 violation: cross_panel_link=1 requires multi_panel=1 and hops>=2.")
        if pat_full == "c_pat_entity_matching" and (hidden_masking < 0.5 or hops < 2):
            violations.append("INV-5 violation: entity_matching requires hidden_masking>=0.5 and hops>=2.")

        b_raw = [1.0 if d in norm_b else 0.0 for d in self.tk.b_dims[:7]] + [1.0 if multi_panel else 0.0]
        c_raw = (
            [1.0 if d == pat_full else 0.0 for d in self.tk.c_dims[:6]]
            + [1.0 if hops == 1 else 0.0, 1.0 if hops == 2 else 0.0, 1.0 if hops == 3 else 0.0]
            + [1.0 if cross_panel_link else 0.0, float(hidden_masking)]
        )
        return b_raw, c_raw, violations, warnings

    def verify(
        self,
        auditor_context: dict[str, Any],
        pat: str,
        hops: int,
        b_tags: list[str],
        multi_panel: bool = False,
        cross_panel_link: bool = False,
        hidden_masking: float = 0.0,
        stage: str = "b2",
        draft_text: str | None = None,
        audit_text: str | None = None,
        pool_dir: Path = DEFAULT_GENERATED_POOL,
        exclude_pool_ids: set[str] | None = None,
        author_answer: int | None = None,
        solved_answer: int | None = None,
        ambiguity_flags: list[Any] | None = None,
        semantic_guard_violations: list[Any] | None = None,
    ) -> dict[str, Any]:
        meta = auditor_context["meta"]
        target_row = meta["resolved_block_a_row"]
        target_ca = auditor_context["target_ca"]
        target_centroid = auditor_context["target_ca_centroid_19d"]
        th = auditor_context["goldilocks_thresholds"]

        b_raw, c_raw, inv_violations, inv_warnings = self.build_bc_raw(
            pat=pat,
            hops=hops,
            b_tags=b_tags,
            multi_panel=multi_panel,
            cross_panel_link=cross_panel_link,
            hidden_masking=hidden_masking,
        )

        # 1) CA Reprojection & Fidelity
        q19 = self.tk.project_bc_to_ca_space(b_raw, c_raw)
        c_scores = sorted(
            ((dot(q19, cvec), cid) for cid, cvec in self.tk.ca_centroids.items()),
            key=lambda t: (-t[0], t[1]),
        )
        assigned_sim, assigned_ca = c_scores[0]
        sec_sim, sec_ca = c_scores[1]
        target_ca_cos = dot(q19, target_centroid)
        fidelity_min = float(th.get("ca_axis_min_fidelity", 0.85))
        fidelity_pass = target_ca_cos >= fidelity_min
        exact_ca_match = assigned_ca == target_ca

        # 2) Goldilocks Novelty Band (default 40:30:30 using Block A row centroid + draft B'/C')
        va = l2_normalize(self.block_a_centroids[target_row])
        vb = self.tk._subweighted_b(b_raw, use_ca_subweights=False, b_core_7d_only=False)
        vc = self.tk._subweighted_c(c_raw, use_ca_subweights=False)
        sa, sb, sc = math.sqrt(0.40), math.sqrt(0.30), math.sqrt(0.30)
        q839 = l2_normalize([x * sa for x in va] + [x * sb for x in vb] + [x * sc for x in vc])

        scored: list[tuple[float, str, str, str]] = []
        for oid in self.tk.item_ids:
            ovec = self.tk.build_item_vector(oid, (0.40, 0.30, 0.30), False, False)
            row_id = self.tk.ca_clusters["items"][oid]["block_a_primary"]
            col_id = self.tk.ca_clusters["items"][oid]["primary"]
            scored.append((dot(q839, ovec), oid, "db_287", f"{row_id}x{col_id}"))

        pool_entries, pool_warnings = self._load_generated_pool_entries(pool_dir, exclude_pool_ids=exclude_pool_ids)
        for pitem in pool_entries:
            pva = l2_normalize(pitem["block_a"])
            pvb = self.tk._subweighted_b(pitem["v3_block_b_raw"], False, False)
            pvc = self.tk._subweighted_c(pitem["v3_block_c_raw"], False)
            pvec = l2_normalize([x * sa for x in pva] + [x * sb for x in pvb] + [x * sc for x in pvc])
            pmeta = pitem.get("meta") if isinstance(pitem.get("meta"), dict) else {}
            prow = pmeta.get("block_a_row")
            pcol = pmeta.get("target_ca")
            pcell = f"{prow}x{pcol}" if prow and pcol else "pool"
            scored.append((dot(q839, pvec), pitem["id"], "generated_pool", pcell))

        scored.sort(key=lambda t: (-t[0], t[1]))
        top3 = [
            {
                "id": oid,
                "source": src,
                "similarity": round(sim, 4),
                "cell": cell,
            }
            for sim, oid, src, cell in scored[:3]
        ]

        max_sim = scored[0][0] if scored else 0.0
        band_low, band_high = th.get("default_40_30_30_band", [0.50, 0.82])
        plag_above = float(th.get("plagiarism_warning_above", 0.88))
        drift_below = float(th.get("drift_warning_below", 0.35))

        if max_sim > plag_above:
            goldilocks_status = "PLAGIARISM_WARNING"
        elif max_sim > band_high:
            goldilocks_status = "HIGH_SIMILARITY_CAUTION"
        elif max_sim >= band_low:
            goldilocks_status = "GOLDILOCKS_PASS"
        elif max_sim >= drift_below:
            goldilocks_status = "LOW_SIMILARITY_CAUTION"
        else:
            goldilocks_status = "DRIFT_WARNING"

        # 3) Lexical Overlap Check (287 DB + generated_pool, dead-zone 0)
        lexical_check: dict[str, Any] | None = None
        if draft_text and draft_text.strip():
            d_bg = _bigrams(_extract_tokens(draft_text))
            db_texts = self._load_db_texts()
            lex_scores: list[tuple[float, str, str]] = []
            for oid, otxt in db_texts.items():
                o_bg = _bigrams(_extract_tokens(otxt))
                if not d_bg or not o_bg:
                    continue
                jacc = len(d_bg & o_bg) / len(d_bg | o_bg)
                lex_scores.append((jacc, oid, "db_287"))
            for pitem in pool_entries:
                ptxt = pitem.get("draft_text")
                if not isinstance(ptxt, str) or not ptxt.strip():
                    continue
                p_bg = _bigrams(_extract_tokens(ptxt))
                if not d_bg or not p_bg:
                    continue
                jacc = len(d_bg & p_bg) / len(d_bg | p_bg)
                lex_scores.append((jacc, pitem["id"], "generated_pool"))
            lex_scores.sort(key=lambda t: (-t[0], t[1]))
            top_lex = [
                {"id": oid, "source": src, "bigram_jaccard": round(sc_val, 4)}
                for sc_val, oid, src in lex_scores[:3]
            ]
            max_lex = lex_scores[0][0] if lex_scores else 0.0
            if max_lex >= 0.45:
                lex_status = "LEXICAL_OVERLAP_WARNING"
            elif max_lex >= 0.30:
                lex_status = "LEXICAL_CAUTION"
            else:
                lex_status = "LEXICAL_PASS"
            lexical_check = {
                "max_bigram_jaccard": round(max_lex, 4),
                "status": lex_status,
                "top3": top_lex,
            }

        # 4) Topic Keyword & Precision Guard Scan
        scan_text = (audit_text if audit_text is not None else draft_text) or ""
        std_ids = [s for s in [meta.get("primary_standard"), *(meta.get("secondary_standards") or [])] if s]
        target_kws = auditor_context.get("target_curriculum_keywords")
        if target_kws is None:
            target_kws = self._load_curriculum_keywords_fallback(std_ids)
        matched_kws: list[str] = []
        if scan_text.strip() and target_kws:
            lower_scan = scan_text.lower()
            matched_kws = [kw for kw in target_kws if isinstance(kw, str) and kw.strip() and kw.lower() in lower_scan]
        topic_keyword_check = {
            "checked": bool(scan_text.strip() and target_kws),
            "hit_count": len(matched_kws),
            "matched_keywords": matched_kws,
        }

        guard_patterns = auditor_context.get("guard_scan_patterns") or []
        guard_hits: list[str] = []
        if scan_text.strip() and guard_patterns:
            for pat_str in guard_patterns:
                if not isinstance(pat_str, str) or not pat_str.strip():
                    continue
                try:
                    if re.search(pat_str, scan_text, flags=re.IGNORECASE):
                        guard_hits.append(pat_str)
                except re.error:
                    if pat_str.lower() in scan_text.lower():
                        guard_hits.append(pat_str)
        guard_scan = {
            "guard_hit_count": len(guard_hits),
            "guard_hits": guard_hits,
        }

        # 5) Blind-Solve Integrity Check (V3.2)
        amb_list = list(ambiguity_flags or [])
        sem_list = list(semantic_guard_violations or [])
        answer_mismatch = (
            stage == "b2"
            and author_answer is not None
            and solved_answer is not None
            and solved_answer != author_answer
        )
        blind_solve_check = {
            "checked": (solved_answer is not None) or bool(amb_list) or bool(sem_list),
            "author_answer": author_answer,
            "solved_answer": solved_answer,
            "answer_match": None if (author_answer is None or solved_answer is None) else (solved_answer == author_answer),
            "ambiguity_flag_count": len(amb_list),
            "ambiguity_flags": amb_list,
            "semantic_guard_violation_count": len(sem_list),
            "semantic_guard_violations": sem_list,
        }

        # 6) Overall Gate Verdict (Unconditional plagiarism FAIL + all-mode STRUCTURAL_NOVELTY_PASS)
        if (
            stage == "b2"
            and goldilocks_status in ("PLAGIARISM_WARNING", "HIGH_SIMILARITY_CAUTION")
            and lexical_check is not None
            and lexical_check["status"] == "LEXICAL_PASS"
        ):
            goldilocks_status = "STRUCTURAL_NOVELTY_PASS"

        reasons: list[str] = []
        fail_flags = False
        revise_flags = False

        if inv_violations:
            reasons.extend(inv_violations)
            fail_flags = True
        if not exact_ca_match:
            reasons.append(f"CA mismatch: assigned={assigned_ca} vs target={target_ca}")
            revise_flags = True
        if not fidelity_pass:
            reasons.append(f"CA fidelity below threshold: {target_ca_cos:.4f} < {fidelity_min}")
            fail_flags = True

        if answer_mismatch:
            reasons.append(f"BLIND_SOLVE_MISMATCH: solved_answer={solved_answer} != author_answer={author_answer}")
            fail_flags = True
        if amb_list:
            reasons.append(f"BLIND_SOLVE_AMBIGUITY: {len(amb_list)} ambiguity flag(s)")
            fail_flags = True
        if sem_list:
            reasons.append(f"SEMANTIC_GUARD_VIOLATION: {len(sem_list)} violation(s)")
            fail_flags = True

        goldilocks_blocking = stage == "b2"
        if goldilocks_blocking:
            if goldilocks_status in ("PLAGIARISM_WARNING", "DRIFT_WARNING"):
                reasons.append(f"Goldilocks failure: {goldilocks_status} (max_sim={max_sim:.4f})")
                fail_flags = True
            elif goldilocks_status in ("HIGH_SIMILARITY_CAUTION", "LOW_SIMILARITY_CAUTION"):
                reasons.append(f"Goldilocks caution: {goldilocks_status} (max_sim={max_sim:.4f})")
                revise_flags = True

        if lexical_check:
            if lexical_check["status"] == "LEXICAL_OVERLAP_WARNING":
                reasons.append(f"High lexical overlap: max_bigram_jaccard={lexical_check['max_bigram_jaccard']}")
                if stage == "b2":
                    fail_flags = True
                else:
                    revise_flags = True
            elif lexical_check["status"] == "LEXICAL_CAUTION" and stage == "b2":
                reasons.append(f"Moderate lexical overlap: max_bigram_jaccard={lexical_check['max_bigram_jaccard']}")
                revise_flags = True

        if topic_keyword_check["checked"] and topic_keyword_check["hit_count"] == 0:
            reasons.append("Topic keyword mismatch: topic_keyword_hits=0")
            revise_flags = True

        if guard_hits:
            reasons.append(f"Guard scan hits ({len(guard_hits)}): {', '.join(guard_hits)}")
            revise_flags = True

        if fail_flags:
            verdict = "FAIL"
        elif revise_flags:
            verdict = "REVISE"
        else:
            verdict = "PASS"

        return {
            "verified_at": dt.datetime.now().isoformat(timespec="seconds"),
            "stage": stage,
            "target": {
                "block_a_row": target_row,
                "target_ca": target_ca,
                "ca_label": meta.get("resolved_ca_label"),
                "mode": meta.get("resolved_mode"),
            },
            "draft_tags": {
                "pat": PAT_SHORT_TO_FULL.get(pat, pat),
                "hops": hops,
                "b_tags": [B_SHORT_TO_FULL.get(t.strip(), t.strip()) for t in b_tags if t.strip()],
                "multi_panel": multi_panel,
                "cross_panel_link": cross_panel_link,
                "hidden_masking": hidden_masking,
            },
            "invariants": {
                "passed": len(inv_violations) == 0,
                "violations": inv_violations,
                "warnings": inv_warnings,
            },
            "blind_solve_check": blind_solve_check,
            "ca_reprojection": {
                "assigned_ca": assigned_ca,
                "assigned_label": self.tk.matrix["col_meta"][assigned_ca]["label_ko"],
                "assigned_cos": round(assigned_sim, 4),
                "target_ca_cos": round(target_ca_cos, 4),
                "exact_ca_match": exact_ca_match,
                "fidelity_threshold": fidelity_min,
                "fidelity_pass": fidelity_pass,
                "secondary_hint": {
                    "ca": sec_ca,
                    "sim": round(sec_sim, 4),
                    "margin": round(assigned_sim - sec_sim, 4),
                },
            },
            "goldilocks": {
                "status": goldilocks_status,
                "max_similarity": round(max_sim, 4),
                "band": [band_low, band_high],
                "plagiarism_above": plag_above,
                "drift_below": drift_below,
                "nearest_top3": top3,
            },
            "lexical_check": lexical_check,
            "topic_keyword_check": topic_keyword_check,
            "guard_scan": guard_scan,
            "pool_warnings": pool_warnings,
            "verdict": verdict,
            "reasons": reasons,
        }


def sanitize_report_for_generator(report: dict[str, Any]) -> dict[str, Any]:
    """Remove forbidden guard pattern strings from report for --generator-safe output."""
    safe = copy.deepcopy(report)
    redacted_terms: set[str] = set()
    gs = safe.get("guard_scan")
    if isinstance(gs, dict):
        for hit in gs.pop("guard_hits", []) or []:
            if isinstance(hit, str) and hit:
                redacted_terms.add(hit)
    tkc = safe.get("topic_keyword_check")
    if isinstance(tkc, dict) and redacted_terms and isinstance(tkc.get("matched_keywords"), list):
        tkc["matched_keywords"] = [
            kw for kw in tkc["matched_keywords"] if not any(rt in str(kw) for rt in redacted_terms)
        ]
    bs = safe.get("blind_solve_check")
    if isinstance(bs, dict) and bs.get("semantic_guard_violations"):
        bs["semantic_guard_violations"] = ["[REDACTED_FOR_GENERATOR]"] * len(bs["semantic_guard_violations"])
    safe_reasons: list[str] = []
    for r in safe.get("reasons", []):
        if r.startswith("Guard scan hits"):
            safe_reasons.append("Audit guard review required (see auditor telemetry)")
        else:
            safe_reasons.append(r)
    safe["reasons"] = safe_reasons
    return safe


def render_telemetry_md(rep: dict[str, Any]) -> str:
    t = rep["target"]
    ca = rep["ca_reprojection"]
    gl = rep["goldilocks"]
    inv = rep["invariants"]
    lines = [
        f"# Stage {rep['stage'].upper()} Telemetry Card — `{t['block_a_row']} × {t['target_ca']}` (`{rep['verdict']}`)",
        "",
        f"- **종합 판정**: **`{rep['verdict']}`**"
        + (f" — {'; '.join(rep['reasons'])}" if rep["reasons"] else " (전 항목 통과)"),
        f"- **INV-1~5 불변식**: `{'PASS' if inv['passed'] else 'FAIL'}`"
        + (f" ({', '.join(inv['violations'])})" if inv["violations"] else ""),
        f"- **목표 `CA` 재투영**: 배정 `{ca['assigned_ca']}` ({ca['assigned_label']}) · 목표 `{t['target_ca']}` 유사도 **`{ca['target_ca_cos']:.4f}`** (기준 `>= {ca['fidelity_threshold']}`, `{'PASS' if ca['fidelity_pass'] else 'FAIL'}`) · 2순위 `{ca['secondary_hint']['ca']}` (margin=`{ca['secondary_hint']['margin']:.4f}`)",
        f"- **골디락스 밴드 (`default 40:30:30`)**: **`{gl['status']}`** (최근접 유사도 `{gl['max_similarity']:.4f}`, 권장 `{gl['band']}`)",
    ]

    bs = rep.get("blind_solve_check")
    if bs and bs.get("checked"):
        lines.append(
            f"- **블라인드 풀이 검수**: answer_match=`{bs['answer_match']}` · ambiguity=`{bs['ambiguity_flag_count']}` · semantic_guards=`{bs['semantic_guard_violation_count']}`"
        )

    tkc = rep.get("topic_keyword_check")
    if tkc and tkc.get("checked"):
        lines.append(f"- **성취기준 키워드 매칭**: `{tkc['hit_count']}`건")

    gs = rep.get("guard_scan")
    if gs and gs.get("guard_hit_count", 0) > 0:
        if "guard_hits" in gs:
            lines.append(f"- **정밀 가드 스캔**: `{gs['guard_hit_count']}`건 ({', '.join(gs['guard_hits'])})")
        else:
            lines.append(f"- **정밀 가드 스캔**: `{gs['guard_hit_count']}`건 (세부 내역은 감사자 텔레메트리 참조)")

    lines += [
        "",
        "## 최근접 기존 기출 Top-3",
        "",
        "| 순위 | 문항 ID | 출처 | 셀 | 유사도 |",
        "|---:|---|---|---|---:|",
    ]
    for i, item in enumerate(gl["nearest_top3"], 1):
        lines.append(f"| {i} | `{item['id']}` | `{item['source']}` | `{item['cell']}` | `{item['similarity']:.4f}` |")

    if rep["lexical_check"]:
        lc = rep["lexical_check"]
        lines += [
            "",
            f"## 텍스트 중복 검사 (`{lc['status']}`, 최대 바이그램 Jaccard=`{lc['max_bigram_jaccard']:.4f}`)",
            "",
            *[f"- `{x['id']}` ({x.get('source', 'db_287')}): `{x['bigram_jaccard']:.4f}`" for x in lc["top3"]],
        ]

    if rep.get("pool_warnings"):
        lines += ["", "## Pool Warnings", "", *[f"- {w}" for w in rep["pool_warnings"]]]

    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage B1/B2 Closed-Loop Telemetry Verifier (SPEC V3.1/V3.2)")
    parser.add_argument("--run-dir", default=None, help="Stage A run directory containing auditor_context.json")
    parser.add_argument("--auditor-context", default=None, help="Explicit path to auditor_context.json")
    parser.add_argument("--stage", choices=["b1", "b2"], default="b2", help="Verification stage (b1 or b2)")
    parser.add_argument("--draft-json", default=None, help="B1/B2 draft JSON file (must NOT contain self-tag keys)")
    parser.add_argument("--blind-tags-json", default=None, help="Isolated Blind Critic JSON file (required with --draft-json)")
    parser.add_argument("--pat", default=None, help="[Legacy manual mode] 6-way reasoning pattern")
    parser.add_argument("--hops", type=int, choices=[1, 2, 3], default=None, help="[Legacy manual mode] Reasoning hops")
    parser.add_argument("--b", default=None, help="[Legacy manual mode] Comma-separated Block B' tags")
    parser.add_argument("--multi-panel", action="store_true", help="[Legacy manual mode] Set b_multi_panel=1")
    parser.add_argument("--cross", action="store_true", help="[Legacy manual mode] Set cross_panel_link=1")
    parser.add_argument("--mask", type=float, default=None, help="[Legacy manual mode] hidden_masking (0.0, 0.5, or 1.0)")
    parser.add_argument("--draft-text", default=None, help="[Legacy manual mode] Draft question/stimulus text")
    parser.add_argument("--draft-file", default=None, help="[Legacy manual mode] Path to text/md file containing draft text")
    parser.add_argument("--pool-dir", default=str(DEFAULT_GENERATED_POOL), help="generated_pool directory")
    parser.add_argument("--generator-safe", action="store_true", help="Redact guard_hits strings from stdout/JSON/MD")
    parser.add_argument("--out-json", default=None, help="Optional output path for JSON telemetry report")
    parser.add_argument("--out-md", default=None, help="Optional output path for Markdown telemetry card")
    parser.add_argument("--strict", action="store_true", help="Exit with non-zero status on FAIL/REVISE")

    args = parser.parse_args(argv)

    if args.auditor_context:
        aud_path = Path(args.auditor_context)
    elif args.run_dir:
        aud_path = Path(args.run_dir) / "auditor_context.json"
    else:
        parser.error("Either --run-dir or --auditor-context is required.")

    aud_ctx = json.loads(aud_path.read_text(encoding="utf-8"))

    author_answer: int | None = None
    solved_answer: int | None = None
    ambiguity_flags: list[Any] = []
    semantic_guard_violations: list[Any] = []
    audit_text: str | None = None

    manual_tag_flags_used = any(
        [
            args.pat is not None,
            args.hops is not None,
            args.b is not None,
            args.multi_panel,
            args.cross,
            args.mask is not None,
        ]
    )

    if args.draft_json:
        if not args.blind_tags_json:
            parser.error("--blind-tags-json is required when --draft-json is provided (self-tagging is blocked).")
        if manual_tag_flags_used:
            parser.error("Manual tag flags (--pat/--hops/--b/--multi-panel/--cross/--mask) cannot be combined with --draft-json.")

        draft_doc = json.loads(Path(args.draft_json).read_text(encoding="utf-8"))
        draft_errors = validate_draft_schema(draft_doc, args.stage)
        if draft_errors:
            parser.error("Invalid draft JSON: " + " | ".join(draft_errors))

        blind_doc = json.loads(Path(args.blind_tags_json).read_text(encoding="utf-8"))
        blind_norm, blind_errors = validate_and_extract_blind_tags(blind_doc)
        if blind_errors:
            parser.error("Invalid blind-tags JSON: " + " | ".join(blind_errors))

        pat = blind_norm["pat"]
        hops = blind_norm["hops"]
        b_tags = blind_norm["b_tags"]
        multi_panel = blind_norm["multi_panel"]
        cross = blind_norm["cross_panel_link"]
        mask = blind_norm["hidden_masking"]
        solved_answer = blind_norm["solved_answer"]
        ambiguity_flags = blind_norm["ambiguity_flags"]
        semantic_guard_violations = blind_norm["semantic_guard_violations"]
        if args.stage == "b2":
            author_answer = draft_doc.get("answer")

        draft_text, audit_text = extract_draft_texts(draft_doc, args.stage)
        if not draft_text.strip():
            parser.error(f"Non-empty extracted draft_text is required for stage={args.stage}.")
    else:
        if args.blind_tags_json:
            blind_doc = json.loads(Path(args.blind_tags_json).read_text(encoding="utf-8"))
            blind_norm, blind_errors = validate_and_extract_blind_tags(blind_doc)
            if blind_errors:
                parser.error("Invalid blind-tags JSON: " + " | ".join(blind_errors))
            pat = blind_norm["pat"]
            hops = blind_norm["hops"]
            b_tags = blind_norm["b_tags"]
            multi_panel = blind_norm["multi_panel"]
            cross = blind_norm["cross_panel_link"]
            mask = blind_norm["hidden_masking"]
            solved_answer = blind_norm["solved_answer"]
            ambiguity_flags = blind_norm["ambiguity_flags"]
            semantic_guard_violations = blind_norm["semantic_guard_violations"]
        else:
            pat = args.pat
            hops = args.hops
            b_tags = [x.strip() for x in args.b.split(",") if x.strip()] if args.b else []
            multi_panel = bool(args.multi_panel)
            cross = bool(args.cross)
            mask = float(args.mask) if args.mask is not None else 0.0

        if not pat or hops is None or not b_tags:
            parser.error("Draft tags (--pat, --hops, --b or --draft-json + --blind-tags-json) are required.")

        draft_text = args.draft_text
        if args.draft_file:
            draft_text = Path(args.draft_file).read_text(encoding="utf-8")

    verifier = StageBVerifier()
    report = verifier.verify(
        auditor_context=aud_ctx,
        pat=pat,
        hops=int(hops),
        b_tags=b_tags,
        multi_panel=multi_panel,
        cross_panel_link=cross,
        hidden_masking=float(mask),
        stage=args.stage,
        draft_text=draft_text,
        audit_text=audit_text,
        pool_dir=Path(args.pool_dir),
        author_answer=author_answer,
        solved_answer=solved_answer,
        ambiguity_flags=ambiguity_flags,
        semantic_guard_violations=semantic_guard_violations,
    )

    out_report = sanitize_report_for_generator(report) if args.generator_safe else report
    md_card = render_telemetry_md(out_report)
    print(md_card)

    if args.out_json:
        Path(args.out_json).write_text(json.dumps(out_report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.out_md:
        Path(args.out_md).write_text(md_card, encoding="utf-8")

    if args.strict and report["verdict"] != "PASS":
        return 1 if report["verdict"] == "FAIL" else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
