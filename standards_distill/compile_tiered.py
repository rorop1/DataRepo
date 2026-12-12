#!/usr/bin/env python3
"""Coverage-Tiered (Mainstream Option 1, V2) Compiler & Evaluator for standards_enriched.json.

Reads 02_curriculum/standards/standards_enriched.json strictly Read-Only.
Features:
  - 3-tier coverage-weighted stratification (tier1 4~5/5, tier2 3/5, tier3 1~2/5)
  - df>=4 cautions routed properly to tier1_core_4to5.cautions
  - Adaptive SSI/case-based tier3 role when tier1 concepts < 5
  - Parenthesis-safe trimming + deterministic boilerplate removal + publisher/page stripping
  - Improved forbidden deduplication + automated 100%-recall evaluator

Zero external dependencies (Python stdlib only).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DATA_ROOT = Path(__file__).resolve().parent.parent
SOURCE_PATH = DATA_ROOT / "02_curriculum" / "standards" / "standards_enriched.json"
DEFAULT_SRC = SOURCE_PATH

PUB_RE = re.compile(r"(?:동아출판|미래엔|비상교육|지학사|천재교과서)")
PAGE_RE = re.compile(r"\bp\.\s*\d+(?:[-~]\d+)?")


def _clean_publishers(text: str) -> str:
    """Remove publisher names, page refs, and boilerplate publisher/scope clauses."""
    t = text.strip()
    t = re.sub(r"\([^)]*(?:동아출판|미래엔|비상교육|지학사|천재교과서)[^)]*\)", "", t)
    t = re.sub(
        r"^(?:5종\s*중\s*)?(?:(?:동아출판|미래엔|비상교육|지학사|천재교과서)[·,\s]*|[1-4]종(?:\s*교과서)?|일부\s*교과서|개별\s*출판사|단독\s*교과서)[^,]*?(?:이므로|되어\s*있으므로|다루므로|제시되므로|나타나므로|한정되므로|수록되어|단독\s*모형·해석이므로)[,\s]*",
        "",
        t,
    )
    t = re.sub(
        r"^(?:교과서별로\s*[^,]*?다루므로|특정\s*교과서[^,]*?(?:이므로|수록되어))[,\s]*",
        "",
        t,
    )
    t = re.sub(
        r"(?:동아출판|미래엔|비상교육|지학사|천재교과서)(?:\s*[·,/]\s*(?:동아출판|미래엔|비상교육|지학사|천재교과서))*",
        "소수 사례",
        t,
    )
    t = PAGE_RE.sub("", t)
    # Trim only safe end-of-sentence boilerplate (avoid mid-sentence deletion that leaves dangling particles like '~라는 로')
    t = re.sub(r"본\s*성취기준의\s*허용\s*범위\s*\(([^)]+)\)\s*까지만(?:\s*출제해야\s*함)?\.?$", r"\1 수준까지만", t)
    t = re.sub(r"본\s*성취기준의\s*허용\s*범위인\s*", "", t)
    t = re.sub(r"허용\s*범위까지만\s*출제해야\s*함\.?$", "허용 범위까지만", t)
    t = re.sub(r"수준까지만\s*출제해야\s*함\.?$", "수준까지만", t)
    t = re.sub(r"까지만\s*출제해야\s*함\.?$", "까지만", t)
    t = re.sub(r"\s*출제해야\s*함\.?$", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,;·")
    return t


def _split_top_level(text: str) -> list[str]:
    """Split on top-level commas/semicolons ONLY outside parentheses."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in "([":
            depth += 1
            buf.append(ch)
        elif ch in ")]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch in ",;" and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _compact_role(role: str, tier: int) -> str:
    """Trim redundant trailing boilerplate without leaving dangling endings or cutting safety constraints."""
    t = _clean_publishers(role)
    # Strip complete trailing verb phrases (including preceding '하는 데/할 때') cleanly
    t = re.sub(
        r"\s*(?:하는\s*데|할\s*때)?\s*(?:탐구\s*문항에\s*|문항에\s*|정성적으로만\s*|정성적으로\s*|간략히\s*)?(?:활용한다|사용한다|적용한다|제시한다|판정한다)\.?$",
        "",
        t,
    )
    t = re.sub(r"\s*(?:으로만|으로|로만|로)\s*(?:활용|사용|언급|서술)\.?$", "", t)
    t = re.sub(r"\s*(?:하는|되는)\s*(?:대표\s*)?(?:맥락|사례|보조\s*개념|서술\s*용어|맥락\s*어휘)$", "", t)
    t = re.sub(r"\s*맥락으로만$", "", t)
    # Never leave a dangling connective or postposition
    t = re.sub(r"\s*(?:하는\s*데|할\s*때|을|를|의|에서|으로|로|에)$", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" .·")
    # NOTE: Removed blind comma-truncation on tier 3 because it dropped embedded safety constraints (e.g., 10통과2-02-06 열효율).
    return t


def _compact_verb(verb: str) -> str:
    t = _clean_publishers(verb)
    t = re.sub(r"하기$", "", t).strip()
    return t


_KO_STOP = {"이용한", "중심의", "기반", "과정", "관련", "위한", "따른", "대한", "통한", "벗어난"}


def _token_set(text: str) -> set[str]:
    out: set[str] = set()
    for raw in re.findall(r"[가-힣A-Za-z0-9]+", text.lower()):
        tok = raw
        if len(tok) >= 3 and re.fullmatch(r"[가-힣]+", tok):
            tok = re.sub(r"(?:에서|으로|까지|부터|의|을|를|이|가|은|는|와|과|에|로|도|만)$", "", tok)
        if len(tok) >= 2 and tok not in _KO_STOP:
            out.add(tok)
    return out


def _dedup_forbidden(ag: dict[str, Any]) -> list[str]:
    """Deduplicate forbidden_depth + forbidden_single_subject_tools + depth_exceeds_boundaries."""
    raw_items: list[str] = []
    for x in ag.get("forbidden_depth", []):
        if isinstance(x, str) and x.strip():
            raw_items.append(_clean_publishers(x))
    for x in ag.get("forbidden_single_subject_tools", []):
        if isinstance(x, str) and x.strip():
            raw_items.append(_clean_publishers(x))
    for d in ag.get("depth_exceeds_boundaries", []):
        if isinstance(d, dict) and d.get("exceeds"):
            raw_items.append(_clean_publishers(str(d["exceeds"])))

    kept: list[str] = []
    all_kept_tokens: set[str] = set()
    for item in sorted(raw_items, key=lambda s: -len(s)):
        toks = {t for t in _token_set(item) if len(t) >= 2}
        if not toks:
            continue
        # Stage 1 keeps strict 100%-recall subset dedup only; semantic merging is delegated to Stage 2 LLM
        if toks.issubset(all_kept_tokens):
            continue
        kept.append(item)
        all_kept_tokens.update(toks)
    return kept


def compile_standard(s: dict[str, Any]) -> dict[str, Any]:
    """Compile one enriched standard dict into Coverage-Tiered Spec V2 (No-Semantic)."""
    ci = s.get("core_indicators") or {}
    gs = s.get("generation_scope") or {}
    ag = s.get("audit_guards") or {}

    t1_props, t2_props, t3_props = [], [], []
    for p in ci.get("core_propositions", []):
        if isinstance(p, dict):
            df = int(p.get("df", 5))
            txt = _clean_publishers(str(p.get("proposition", "")))
        else:
            df = 5
            txt = _clean_publishers(str(p))
        entry = f"[{df}/5] {txt}"
        if df >= 4:
            t1_props.append(entry)
        elif df == 3:
            t2_props.append(entry)
        else:
            t3_props.append(entry)

    t1_concepts, t2_concepts, t3_concepts = [], [], []
    for r in s.get("ring_concepts", []):
        df = int(r.get("df", 3))
        term = str(r.get("canonical_term", "")).strip()
        role = _compact_role(str(r.get("allowed_role", "")), tier=1 if df >= 4 else (2 if df == 3 else 3))
        entry = f"{term}[{df}/5]: {role}" if role else f"{term}[{df}/5]"
        if df >= 4:
            t1_concepts.append(entry)
        elif df == 3:
            t2_concepts.append(entry)
        else:
            t3_concepts.append(entry)

    t1_vis, t2_vis, t3_vis = [], [], []
    for v in s.get("consensus_semi_verbs", []):
        df = int(v.get("df", 3))
        vk = str(v.get("visual_kind", "visual")).strip()
        cv = _compact_verb(str(v.get("canonical_semi_verb", "")))
        entry = f"[{vk}·{df}/5] {cv}"
        if df >= 4:
            t1_vis.append(entry)
        elif df == 3:
            t2_vis.append(entry)
        else:
            t3_vis.append(entry)

    # Route cautions accurately by df (4~5 -> tier1, 3 -> tier2, 1~2 -> tier3)
    t1_cautions, t2_cautions, t3_cautions = [], [], []
    for w in ag.get("textbook_exceeds_warnings", []):
        if not isinstance(w, dict):
            continue
        pubs = w.get("publishers") or []
        df = max(1, min(5, len(pubs))) if isinstance(pubs, list) and pubs else 1
        topic = _clean_publishers(str(w.get("term_or_topic", "")))
        risk = _clean_publishers(str(w.get("risk", "")))
        entry = f"{topic}[{df}/5]: {risk}"
        if df >= 4:
            t1_cautions.append(entry)
        elif df == 3:
            t2_cautions.append(entry)
        else:
            t3_cautions.append(entry)

    design_rules = [_clean_publishers(str(x)) for x in gs.get("A_design_rules", []) if str(x).strip()]

    # Adaptive tier3 role for case-diverse standards (Option 1: 4 standards —
    # 10통과1-01-03, 10통과1-01-04, 10통과2-03-02, 10통과2-03-04):
    # trigger when tier1 concepts < 5 OR (tier1 <= 12 and tier3 >= 2.0 * tier1)
    is_case_diverse = len(t1_concepts) < 5 or (
        len(t1_concepts) <= 12 and len(t3_concepts) >= 2.0 * max(1, len(t1_concepts))
    )
    t3_mode = "occasional_example_pool" if is_case_diverse else "occasional_variation"
    if is_case_diverse:
        t3_role = "Occasional Example Pools (가끔의 예시 풀) — 교과서마다 다른 예시를 쓰는 단원이므로, 가끔의 변주나 원리 설명 예시로 1~2개만 골라 활용한다(전체 암기·단독 출제 금지)."
    else:
        t3_role = "Occasional Variation (가끔의 변주) — 1~2종 교과서에 나온 항목으로, 가끔의 변주로 사용할 수 있지만 단독 출제하거나 핵심 개념처럼 다루지 않는다."

    tier1: dict[str, Any] = {
        "role": "The Core (필수 핵심) — 4~5종 교과서 공통 핵심으로, 본문과 문항의 중심 뼈대로 반드시 사용한다.",
        "propositions": t1_props,
        "concepts": t1_concepts,
        "visual_tasks": t1_vis,
    }
    if t1_cautions:
        tier1["cautions"] = t1_cautions

    tier2: dict[str, Any] = {
        "role": "Selective Variation (선택 변주) — 3종 교과서 채택 항목으로, 변별력 강화나 보조 변주가 필요할 때 선택적으로 활용한다.",
        "propositions": t2_props,
        "concepts": t2_concepts,
        "visual_tasks": t2_vis,
    }
    if t2_cautions:
        tier2["cautions"] = t2_cautions

    tier3: dict[str, Any] = {
        "mode": t3_mode,
        "role": t3_role,
        "concepts": t3_concepts,
        "cautions": t3_cautions,
        "visual_tasks": t3_vis,
    }
    if t3_props:
        tier3["propositions"] = t3_props

    return {
        "id": s["id"],
        "domain": s.get("domain_name", ""),
        "standard": s.get("standard_text", ""),
        "keywords": ci.get("curriculum_keywords", []),
        "quant_ceiling": _clean_publishers(str(gs.get("quant_ceiling", ""))),
        "design_rules": design_rules,
        "tier1_core_4to5": tier1,
        "tier2_sub_3": tier2,
        "tier3_fringe_1to2_avoid": tier3,
        "forbidden": _dedup_forbidden(ag),
    }


def _extract_numeric_tokens(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?(?:\s*:\s*\d+(?:\.\d+)?)?|\d+\^[A-Za-z0-9-]+", text))


def _unbalanced_parens(strings: list[str]) -> list[str]:
    bad: list[str] = []
    for s in strings:
        if s.count("(") != s.count(")"):
            bad.append(s[:60])
    return bad


def evaluate_compiled(orig: dict[str, Any], comp: dict[str, Any], mode_label: str = "no_semantic") -> dict[str, Any]:
    """Run deterministic fidelity & hygiene eval comparing compiled spec against original."""
    orig_str = json.dumps(orig, ensure_ascii=False)
    comp_str = json.dumps(comp, ensure_ascii=False)
    orig_len = len(orig_str)
    comp_len = len(comp_str)

    pub_leaks = PUB_RE.findall(comp_str)
    page_leaks = PAGE_RE.findall(comp_str)

    t1 = comp["tier1_core_4to5"]
    t2 = comp["tier2_sub_3"]
    t3 = comp["tier3_fringe_1to2_avoid"]

    orig_props = len(orig.get("core_indicators", {}).get("core_propositions", []))
    comp_props = len(t1.get("propositions", [])) + len(t2.get("propositions", [])) + len(t3.get("propositions", []))

    orig_rings = [str(r.get("canonical_term", "")).strip() for r in orig.get("ring_concepts", [])]
    comp_ring_str = " ".join(t1.get("concepts", []) + t2.get("concepts", []) + t3.get("concepts", []))
    missing_rings = [t for t in orig_rings if t not in comp_ring_str]

    orig_vis = len(orig.get("consensus_semi_verbs", []))
    comp_vis = len(t1.get("visual_tasks", [])) + len(t2.get("visual_tasks", [])) + len(t3.get("visual_tasks", []))

    orig_warns = len(orig.get("audit_guards", {}).get("textbook_exceeds_warnings", []))
    comp_warns = len(t1.get("cautions", [])) + len(t2.get("cautions", [])) + len(t3.get("cautions", []))

    num_src = " ".join(
        [
            str(orig.get("generation_scope", {}).get("quant_ceiling", "")),
            *[
                str(p.get("proposition", "")) if isinstance(p, dict) else str(p)
                for p in orig.get("core_indicators", {}).get("core_propositions", [])
            ],
        ]
    )
    orig_nums = _extract_numeric_tokens(num_src)
    comp_nums = _extract_numeric_tokens(comp_str)
    missing_nums = sorted(orig_nums - comp_nums)

    ag = orig.get("audit_guards", {})
    forb_src = " ".join(
        [
            *ag.get("forbidden_depth", []),
            *ag.get("forbidden_single_subject_tools", []),
            *[str(d.get("exceeds", "")) for d in ag.get("depth_exceeds_boundaries", []) if isinstance(d, dict)],
        ]
    )
    forb_toks = {t for t in _token_set(forb_src) if len(t) >= 2}
    comp_forb_toks = _token_set(" ".join(comp.get("forbidden", [])))
    missing_forb_toks = sorted(forb_toks - comp_forb_toks)
    forb_recall = 1.0 if not forb_toks else round(len(forb_toks & comp_forb_toks) / len(forb_toks), 4)

    all_strs = (
        t1.get("concepts", [])
        + t2.get("concepts", [])
        + t3.get("concepts", [])
        + t1.get("cautions", [])
        + t2.get("cautions", [])
        + t3.get("cautions", [])
    )
    unbal = _unbalanced_parens(all_strs)
    broken_allow = sum(1 for x in all_strs if re.search(r"허용\s*까지만", x))
    dangling_ends = sum(
        1 for x in all_strs if re.search(r"(?:하는\s*데|할\s*때|허용되며|소개하며|을|를|의)\s*$|라는\s+로\b", x)
    )
    tier3_char_share = round(len(json.dumps(t3, ensure_ascii=False)) / max(1, comp_len), 3)

    return {
        "id": orig["id"],
        "mode": mode_label,
        "orig_chars": orig_len,
        "comp_chars": comp_len,
        "compression_pct": round((1 - comp_len / orig_len) * 100, 1),
        "publisher_leaks": len(pub_leaks),
        "page_leaks": len(page_leaks),
        "unbalanced_parens": len(unbal),
        "broken_allow_phrases": broken_allow,
        "dangling_endings": dangling_ends,
        "tier3_char_share": tier3_char_share,
        "props_coverage": f"{comp_props}/{orig_props}",
        "ring_coverage": f"{len(orig_rings) - len(missing_rings)}/{len(orig_rings)}",
        "missing_rings": missing_rings,
        "visual_coverage": f"{comp_vis}/{orig_vis}",
        "warning_coverage": f"{comp_warns}/{orig_warns}",
        "numeric_recall": 1.0 if not orig_nums else round(len(orig_nums - set(missing_nums)) / len(orig_nums), 4),
        "missing_nums": missing_nums,
        "forbidden_token_recall": forb_recall,
        "missing_forb_tokens": missing_forb_toks,
        "forbidden_lines": len(comp.get("forbidden", [])),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile or evaluate Coverage-Tiered Spec V2")
    parser.add_argument("--ids", nargs="*", default=None, help="Specific standard IDs (default: all 31)")
    parser.add_argument("--out-json", default=None, help="Output compiled JSON path")
    parser.add_argument("--eval-existing", default=None, help="Evaluate an existing compiled JSON file instead of compiling")
    parser.add_argument("--mode-label", default="no_semantic", help="Mode label for eval report")
    parser.add_argument("--eval-json", default=None, help="Optional eval report JSON path")
    args = parser.parse_args(argv)

    data = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in data}

    if args.eval_existing:
        compiled_list = json.loads(Path(args.eval_existing).read_text(encoding="utf-8"))
        eval_list = [evaluate_compiled(by_id[c["id"]], c, mode_label=args.mode_label) for c in compiled_list]
    else:
        target_ids = args.ids if args.ids else [s["id"] for s in data]
        compiled_list = []
        eval_list = []
        for sid in target_ids:
            if sid not in by_id:
                raise SystemExit(f"Unknown standard ID: {sid}")
            orig = by_id[sid]
            comp = compile_standard(orig)
            compiled_list.append(comp)
            eval_list.append(evaluate_compiled(orig, comp, mode_label=args.mode_label))
        if args.out_json:
            out_path = Path(args.out_json)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(compiled_list, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.eval_json:
        ev_path = Path(args.eval_json)
        ev_path.parent.mkdir(parents=True, exist_ok=True)
        ev_path.write_text(json.dumps(eval_list, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(eval_list, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
