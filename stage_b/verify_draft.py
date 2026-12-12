#!/usr/bin/env python3
"""Stage B1/B2 Closed-Loop Telemetry Verifier (SPEC.md V3).

Verifies a B1 (stimulus) or B2 (full item) draft against:
  1) Hard Invariants (INV-1 ~ INV-5) on v3_19d tags
  2) Target CA Reprojection & Fidelity (ca_axis cosine >= 0.85 + exact CA match + secondary margin)
  3) Goldilocks Novelty Band (default 40:30:30 cosine in [0.50, 0.82] vs 287 DB + generated_pool/)
  4) Optional Lexical Overlap Check (word bigram Jaccard vs 287 DB when draft text is provided)

Zero external dependencies (Python stdlib + vector_toolkit.abc_query).
Reads all source assets under C:\\Data strictly Read-Only.
"""

from __future__ import annotations

import argparse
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

BLOCK_A_CENTROIDS_PATH = DATA_ROOT / "block_a_prime_eval" / "block_a_centroids_k22_h3.json"
V3_DB_PATH = DATA_ROOT / "01_datasets" / "vectors" / "v3" / "unified_v3_287.db"
DEFAULT_GENERATED_POOL = DATA_ROOT / "generated_pool"


def _extract_tokens(text: str) -> list[str]:
    return re.findall(r"[가-힣A-Za-z0-9]+", text.lower())


def _bigrams(tokens: list[str]) -> set[tuple[str, str]]:
    if len(tokens) < 2:
        return {(t, "") for t in tokens}
    return {(tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1)}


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


class StageBVerifier:
    def __init__(self, data_root: Path = DATA_ROOT) -> None:
        self.data_root = Path(data_root)
        self.tk = VectorToolkit(data_root=self.data_root)
        ba_doc = json.loads(BLOCK_A_CENTROIDS_PATH.read_text(encoding="utf-8"))
        self.block_a_centroids: dict[str, list[float]] = ba_doc["centroids"]

    def _load_db_texts(self) -> dict[str, str]:
        con = sqlite3.connect(f"file:{V3_DB_PATH}?mode=ro", uri=True)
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

    def _load_generated_pool_vectors(self, pool_dir: Path) -> list[dict[str, Any]]:
        if not pool_dir.exists() or not pool_dir.is_dir():
            return []
        entries: list[dict[str, Any]] = []
        for p in sorted(pool_dir.glob("*.json")):
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(doc, dict):
                continue
            if all(k in doc for k in ("id", "block_a", "v3_block_b_raw", "v3_block_c_raw")):
                entries.append(doc)
        return entries

    def _build_bc_raw(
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
        pool_dir: Path = DEFAULT_GENERATED_POOL,
    ) -> dict[str, Any]:
        meta = auditor_context["meta"]
        target_row = meta["resolved_block_a_row"]
        target_ca = auditor_context["target_ca"]
        target_centroid = auditor_context["target_ca_centroid_19d"]
        th = auditor_context["goldilocks_thresholds"]

        b_raw, c_raw, inv_violations, inv_warnings = self._build_bc_raw(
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

        scored: list[tuple[float, str, str]] = []
        for oid in self.tk.item_ids:
            ovec = self.tk.build_item_vector(oid, (0.40, 0.30, 0.30), False, False)
            scored.append((dot(q839, ovec), oid, "db_287"))

        for pitem in self._load_generated_pool_vectors(pool_dir):
            pva = l2_normalize(pitem["block_a"])
            pvb = self.tk._subweighted_b(pitem["v3_block_b_raw"], False, False)
            pvc = self.tk._subweighted_c(pitem["v3_block_c_raw"], False)
            pvec = l2_normalize([x * sa for x in pva] + [x * sb for x in pvb] + [x * sc for x in pvc])
            scored.append((dot(q839, pvec), pitem["id"], "generated_pool"))

        scored.sort(key=lambda t: (-t[0], t[1]))
        top3 = []
        for sim, oid, src in scored[:3]:
            row_id = self.tk.ca_clusters["items"][oid]["block_a_primary"] if src == "db_287" else "pool"
            col_id = self.tk.ca_clusters["items"][oid]["primary"] if src == "db_287" else "pool"
            top3.append(
                {
                    "id": oid,
                    "source": src,
                    "similarity": round(sim, 4),
                    "cell": f"{row_id}x{col_id}",
                }
            )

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

        # 3) Optional Lexical Overlap Check
        lexical_check: dict[str, Any] | None = None
        if draft_text and draft_text.strip():
            d_bg = _bigrams(_extract_tokens(draft_text))
            db_texts = self._load_db_texts()
            lex_scores: list[tuple[float, str]] = []
            for oid, otxt in db_texts.items():
                o_bg = _bigrams(_extract_tokens(otxt))
                if not d_bg or not o_bg:
                    continue
                jacc = len(d_bg & o_bg) / len(d_bg | o_bg)
                lex_scores.append((jacc, oid))
            lex_scores.sort(key=lambda t: (-t[0], t[1]))
            top_lex = [{"id": oid, "bigram_jaccard": round(sc_val, 4)} for sc_val, oid in lex_scores[:3]]
            max_lex = lex_scores[0][0] if lex_scores else 0.0
            lexical_check = {
                "max_bigram_jaccard": round(max_lex, 4),
                "status": "LEXICAL_OVERLAP_WARNING" if max_lex >= 0.45 else "LEXICAL_PASS",
                "top3": top_lex,
            }

        # 4) Overall Gate Verdict
        # Stage B1 validates INV-1~5 + CA reprojection fidelity (Goldilocks is informational at B1).
        # At Stage B2 in refine mode, identical row+tag structure naturally scores >0.88 on tag vectors;
        # when draft_text is provided and lexically novel (Jaccard < 0.25), classify as STRUCTURAL_REFINE_PASS.
        if (
            stage == "b2"
            and meta.get("resolved_mode") == "refine"
            and goldilocks_status in ("PLAGIARISM_WARNING", "HIGH_SIMILARITY_CAUTION")
            and lexical_check is not None
            and lexical_check["max_bigram_jaccard"] < 0.25
        ):
            goldilocks_status = "STRUCTURAL_REFINE_PASS"

        reasons: list[str] = []
        if inv_violations:
            reasons.extend(inv_violations)
        if not exact_ca_match:
            reasons.append(f"CA mismatch: assigned={assigned_ca} vs target={target_ca}")
        if not fidelity_pass:
            reasons.append(f"CA fidelity below threshold: {target_ca_cos:.4f} < {fidelity_min}")

        goldilocks_blocking = stage == "b2"
        if goldilocks_blocking:
            if goldilocks_status in ("PLAGIARISM_WARNING", "DRIFT_WARNING"):
                reasons.append(f"Goldilocks failure: {goldilocks_status} (max_sim={max_sim:.4f})")
            elif goldilocks_status in ("HIGH_SIMILARITY_CAUTION", "LOW_SIMILARITY_CAUTION"):
                reasons.append(f"Goldilocks caution: {goldilocks_status} (max_sim={max_sim:.4f})")
        if lexical_check and lexical_check["status"] != "LEXICAL_PASS":
            reasons.append(f"High lexical overlap: max_bigram_jaccard={lexical_check['max_bigram_jaccard']}")

        if (
            inv_violations
            or not fidelity_pass
            or (goldilocks_blocking and goldilocks_status in ("PLAGIARISM_WARNING", "DRIFT_WARNING"))
        ):
            verdict = "FAIL"
        elif (
            not exact_ca_match
            or (goldilocks_blocking and goldilocks_status not in ("GOLDILOCKS_PASS", "STRUCTURAL_REFINE_PASS"))
            or (lexical_check and lexical_check["status"] != "LEXICAL_PASS")
        ):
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
            "verdict": verdict,
            "reasons": reasons,
        }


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
            *[f"- `{x['id']}`: `{x['bigram_jaccard']:.4f}`" for x in lc["top3"]],
        ]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage B1/B2 Closed-Loop Telemetry Verifier (SPEC.md V3)")
    parser.add_argument("--run-dir", default=None, help="Stage A run directory containing auditor_context.json")
    parser.add_argument("--auditor-context", default=None, help="Explicit path to auditor_context.json")
    parser.add_argument("--stage", choices=["b1", "b2"], default="b2", help="Verification stage (b1 or b2)")
    parser.add_argument("--draft-json", default=None, help="JSON file with pat, hops, b_tags, multi_panel, cross, mask, draft_text")
    parser.add_argument("--pat", default=None, help="6-way reasoning pattern (e.g., entity_matching)")
    parser.add_argument("--hops", type=int, choices=[1, 2, 3], default=None, help="Reasoning hops (1, 2, or 3)")
    parser.add_argument("--b", default=None, help="Comma-separated Block B' tags (e.g., graph,model_spatial)")
    parser.add_argument("--multi-panel", action="store_true", help="Set b_multi_panel=1")
    parser.add_argument("--cross", action="store_true", help="Set cross_panel_link=1")
    parser.add_argument("--mask", type=float, default=None, help="hidden_masking (0.0, 0.5, or 1.0)")
    parser.add_argument("--draft-text", default=None, help="Draft question/stimulus text for lexical overlap check")
    parser.add_argument("--draft-file", default=None, help="Path to text/md file containing draft text")
    parser.add_argument("--pool-dir", default=str(DEFAULT_GENERATED_POOL), help="generated_pool directory")
    parser.add_argument("--out-json", default=None, help="Optional output path for JSON telemetry report")
    parser.add_argument("--out-md", default=None, help="Optional output path for Markdown telemetry card")
    parser.add_argument("--strict", action="store_true", help="Exit with non-zero status on FAIL/REVISE")

    args = parser.parse_args()

    if args.auditor_context:
        aud_path = Path(args.auditor_context)
    elif args.run_dir:
        aud_path = Path(args.run_dir) / "auditor_context.json"
    else:
        parser.error("Either --run-dir or --auditor-context is required.")

    aud_ctx = json.loads(aud_path.read_text(encoding="utf-8"))

    draft_cfg: dict[str, Any] = {}
    if args.draft_json:
        draft_cfg = json.loads(Path(args.draft_json).read_text(encoding="utf-8"))

    pat = args.pat or draft_cfg.get("pat") or draft_cfg.get("pat_6way")
    hops = args.hops if args.hops is not None else draft_cfg.get("hops")
    if args.b:
        b_tags = [x.strip() for x in args.b.split(",") if x.strip()]
    else:
        b_tags = draft_cfg.get("b_tags", [])
    multi_panel = bool(args.multi_panel or draft_cfg.get("multi_panel") or draft_cfg.get("b_multi_panel"))
    cross = bool(args.cross or draft_cfg.get("cross") or draft_cfg.get("cross_panel_link"))
    mask = args.mask if args.mask is not None else float(draft_cfg.get("mask", draft_cfg.get("hidden_masking", 0.0)))

    if not pat or hops is None or not b_tags:
        parser.error("Draft tags (--pat, --hops, --b or --draft-json) are required.")

    draft_text = args.draft_text or draft_cfg.get("draft_text")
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
        pool_dir=Path(args.pool_dir),
    )

    md_card = render_telemetry_md(report)
    print(md_card)

    if args.out_json:
        Path(args.out_json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.out_md:
        Path(args.out_md).write_text(md_card, encoding="utf-8")

    if args.strict and report["verdict"] != "PASS":
        return 1 if report["verdict"] == "FAIL" else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
