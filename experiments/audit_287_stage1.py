#!/usr/bin/env python3
r"""Stage 1 Code Diagnostic for 287 DB Questions (Image Mapping + Dangling Symbol + Integrity).

Checks:
1. Image file mapping:
   - `question_image`: full question PNG existence (exact path & basename fallback).
   - `figure_refs`: cropped figure PNG existence (exact path & basename fallback).
2. Figure / Table structural consistency:
   - `has_figure` vs `figure_description` / `figure_refs`
   - Inline `[figN]` tag alignment
   - Stem visual/table cues vs actual `stimuli`/`figure_description`
   - Table row/column consistency
   - Uncertain OCR wording in `figure_description`
3. Dangling Symbol detection (NFKC-normalized):
   - Symbols/labels in `bogi` + `choices` absent from `stem + stimuli + figure_description + extra_fields`
     (㉠~㉤, (가)~(바), Ⅰ~Ⅴ, ▲●■△○□★☆◆◇◎, ⓐ~ⓔ, indexed vars like t1/t2/P1, standalone A~Z entities, lowercase vars).
   - Symbols in `stem` absent from `stimuli + figure_description + extra_fields`.
   - Symbols in `raw_text` absent from `question_json`.
4. Encoding/OCR artifacts & structural integrity (`choices != 5`, empty stem/answer, U+FFFD, linked-passage cues).

Outputs: `C:\Data\experiments\audit_287_stage1_report.json` + console summary.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(r"C:\Data")
sys.path.insert(0, str(ROOT))

from stage_b.canonical_item import extract_canonical_item, to_plain_text

DB_PATH = ROOT / "01_datasets" / "vectors" / "v3" / "unified_v3_287.db"
DATASETS_DIR = ROOT / "01_datasets"
REPORT_PATH = ROOT / "experiments" / "audit_287_stage1_report.json"

CHEM_OR_SCI_ALLOWLIST = {
    "H2", "O2", "N2", "F2", "Cl2", "Br2", "I2", "O3", "S8", "P4",
    "H2O", "CO2", "SO2", "NO2", "N2O", "NO3", "SO4", "CO3", "PO4", "NH3", "NH4",
    "CH4", "C2H6", "C2H4", "C2H2", "C3H8", "C6H6", "C6H12O6", "C12H22O11",
    "H2O2", "H2SO4", "HNO3", "H2CO3", "H3PO4", "HCl", "NaCl", "KCl", "MgCl2", "CaCl2",
    "NaOH", "KOH", "CaCO3", "Na2CO3", "NaHCO3", "Fe2O3", "Fe3O4", "Al2O3", "SiO2",
    "MgO", "CaO", "CuO", "ZnO", "CuSO4", "AgNO3", "AgCl", "BaSO4", "Na2SO4", "KNO3",
    "NaNO3", "CH3COOH", "C2H5OH", "HCO3", "SO3", "P2O5", "MnO2", "KClO3", "Na2O", "K2O",
    "ATP", "ADP", "DNA", "RNA", "mRNA", "tRNA", "rRNA", "NADH", "FADH2", "NADPH",
    "CO", "NO", "OH", "CN", "pH", "pOH", "PM2", "PM10", "He2", "Li2", "Be2", "B2", "C2", "Ne2",
    "1H", "2H", "3H", "4He", "12C", "13C", "14C", "14N", "16O", "18O", "235U", "238U",
    "U235", "U238", "C14", "K40", "Ar40",
}

RE_CIRCLED_KO = re.compile(r"[㉠㉡㉢㉣㉤㉥㉦]")
RE_CIRCLED_ALPHA = re.compile(r"[ⓐⓑⓒⓓⓔ]")
RE_PAREN_KO = re.compile(r"\((가|나|다|라|마|바)\)")
RE_ROMAN = re.compile(r"[ⅠⅡⅢⅣⅤ]")
RE_MARKER = re.compile(r"[▲●■△○□★☆◆◇◎]")
RE_FIG_TAG = re.compile(r"\[fig\s*\d+\]", re.IGNORECASE)
RE_INDEXED_VAR = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{1,2}\d)(?![A-Za-z0-9])")
RE_NUM_UNIT = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:N|J|W|V|A|K|C|Hz|Pa|dB|m|s|kg|g|cm|km|mm|L|mL|mol|M|Ω|℃|°C)\b"
)
RE_LOWER_VAR = re.compile(
    r"(?<![A-Za-z0-9])([a-z])(?=(?:는|은|가|이|를|을|와|과|의|에|에서|보다|로|도|만))"
)
RE_UNCERTAIN_OCR = re.compile(r"불명확|판독\s*불가|알\s*수\s*없|흐릿|잘\s*보이지|확인\s*어려")
RE_LINKED_CUE = re.compile(r"\[\d+\s*[~～-]\s*\d+\]|앞의\s*문제|위\s*자료")


def nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "")


def index_all_images() -> dict[str, list[Path]]:
    by_name: dict[str, list[Path]] = defaultdict(list)
    for p in DATASETS_DIR.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            by_name[p.name].append(p)
    return by_name


def resolve_image(ds: str, raw_path: str | None, by_name: dict[str, list[Path]]) -> dict[str, Any]:
    if not raw_path or not str(raw_path).strip():
        return {"raw": raw_path, "status": "EMPTY", "resolved": None}
    raw_s = str(raw_path).strip().replace("\\", "/")
    exact = DATASETS_DIR / ds / "processed" / raw_s
    if exact.is_file():
        return {"raw": raw_s, "status": "EXACT_OK", "resolved": str(exact)}
    name = Path(raw_s).name
    cands = by_name.get(name, [])
    ds_cands = [c for c in cands if ds in c.parts]
    if len(ds_cands) == 1:
        return {"raw": raw_s, "status": "PATH_MISMATCH_FOUND_BY_NAME", "resolved": str(ds_cands[0])}
    if len(ds_cands) > 1:
        return {"raw": raw_s, "status": "AMBIGUOUS_NAME_MATCH", "resolved": [str(c) for c in ds_cands]}
    if len(cands) == 1:
        return {"raw": raw_s, "status": "CROSS_DATASET_NAME_MATCH", "resolved": str(cands[0])}
    return {"raw": raw_s, "status": "MISSING", "resolved": None}


def strip_choice_prefix(choice: str) -> str:
    return re.sub(r"^\s*[①②③④⑤1-5][\.\)]?\s*", "", choice or "")


def has_token(tok: str, text_norm: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(tok)}(?![A-Za-z0-9])", text_norm))


def is_composed_of_known_elements(indexed_tok: str, ctx_norm: str) -> bool:
    """Return True if e.g. 'XO2', 'YZ2', 'CD2', 'YX4', 'D2' is a compound of uppercase letters already in context."""
    m = re.fullmatch(r"([A-Z]{1,2})(\d)", indexed_tok)
    if not m:
        return False
    letters = m.group(1)
    # Every letter must be present in context as an element/entity (or O/H/C/N standard element)
    return all(has_token(ch, ctx_norm) or ch in {"O", "H", "C", "N"} for ch in letters) and any(
        has_token(ch, ctx_norm) for ch in letters
    )


def main() -> None:
    by_name = index_all_images()
    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()
    rows = cur.execute(
        "SELECT id, dataset, image_path, raw_text, question_json, answer_json FROM questions ORDER BY id"
    ).fetchall()

    results: list[dict[str, Any]] = []
    flag_counts: Counter[str] = Counter()
    img_q_status: Counter[str] = Counter()
    img_fig_status: Counter[str] = Counter()

    for qid, ds, col_img, raw_text, qj_str, aj_str in rows:
        q = json.loads(qj_str)
        canon = extract_canonical_item(q, include_answer=False)

        content_flags: list[dict[str, Any]] = []
        asset_flags: list[dict[str, Any]] = []

        # 1. Image mapping check
        q_img_res = resolve_image(ds, q.get("question_image") or col_img, by_name)
        img_q_status[q_img_res["status"]] += 1
        if q_img_res["status"] != "EXACT_OK":
            asset_flags.append({"code": f"Q_IMG_{q_img_res['status']}", "severity": "HIGH", "detail": q_img_res})

        fig_refs = q.get("figure_refs") or []
        fig_res_list = []
        for fr in fig_refs:
            fpath = fr.get("image_path") if isinstance(fr, dict) else str(fr)
            fres = resolve_image(ds, fpath, by_name)
            img_fig_status[fres["status"]] += 1
            fig_res_list.append(fres)
            if fres["status"] == "MISSING":
                asset_flags.append({"code": "FIG_IMG_MISSING", "severity": "ASSET_MISSING", "detail": fres})
            elif fres["status"] == "PATH_MISMATCH_FOUND_BY_NAME":
                asset_flags.append({"code": "FIG_IMG_PATH_MISMATCH", "severity": "ASSET_DRIFT", "detail": fres})

        # 2. Structural & Figure consistency
        stem = canon["stem"]
        stim_blocks = canon["stimulus"]
        fig_specs = canon["figure_specs"]
        bogi = canon["bogi"]
        choices = canon["choices"]
        extra_fields = canon.get("extra_fields", {})

        has_fig = bool(q.get("has_figure"))
        fig_desc_text = "\n".join(fig_specs).strip()
        stim_text = "\n".join(stim_blocks).strip()

        if not stem.strip():
            content_flags.append({"code": "EMPTY_STEM", "severity": "HIGH", "detail": "stem is empty"})
        if len(choices) != 5:
            content_flags.append({"code": "CHOICES_NOT_5", "severity": "HIGH", "detail": f"len={len(choices)}"})
        if not aj_str or not str(aj_str).strip():
            content_flags.append({"code": "EMPTY_ANSWER", "severity": "HIGH", "detail": "answer_json is empty"})

        if has_fig and not fig_desc_text:
            content_flags.append({"code": "HAS_FIG_NO_DESC", "severity": "HIGH", "detail": "has_figure=True but figure_description empty"})
        elif has_fig and len(fig_desc_text) < 40:
            content_flags.append({"code": "FIG_DESC_TOO_SHORT", "severity": "MEDIUM", "detail": f"len={len(fig_desc_text)}: {fig_desc_text}"})
        if not has_fig and fig_desc_text:
            content_flags.append({"code": "NO_FIG_FLAG_WITH_DESC", "severity": "LOW", "detail": f"len={len(fig_desc_text)}"})
        if has_fig and not fig_refs:
            asset_flags.append({"code": "HAS_FIG_NO_REFS", "severity": "ASSET_MISSING", "detail": "has_figure=True but figure_refs empty"})

        stem_norm = nfkc(stem)
        has_table = any(isinstance(b, dict) and b.get("rows") for b in (q.get("stimuli") or [])) or ("|" in stim_text and "---" in stim_text)
        if re.search(r"그림|그래프|모식도", stem_norm) and not fig_desc_text and not has_table:
            content_flags.append({"code": "STEM_MENTIONS_FIG_NO_DESC", "severity": "HIGH", "detail": stem[:120]})
        if re.search(r"표는|표와|표\s*\(?가\)?|표\s*\(?나\)?|다음 표", stem_norm):
            if not has_table and "표" not in fig_desc_text:
                content_flags.append({"code": "STEM_MENTIONS_TABLE_NO_TABLE", "severity": "HIGH", "detail": stem[:120]})

        all_text_raw = "\n".join([stem, stim_text, fig_desc_text, "\n".join(bogi), "\n".join(choices)])
        if "\ufffd" in all_text_raw:
            content_flags.append({"code": "UNICODE_REPLACEMENT_CHAR", "severity": "HIGH", "detail": "contains U+FFFD"})

        # Inline [figN] tag check
        all_non_fig = "\n".join([stem, stim_text, "\n".join(bogi), "\n".join(choices)])
        for ft in sorted({m.lower().replace(" ", "") for m in RE_FIG_TAG.findall(nfkc(all_non_fig))}):
            if not fig_desc_text:
                content_flags.append({"code": "DANGLING_FIG_TAG", "severity": "HIGH", "detail": f"{ft} used but figure_description empty"})
            elif ft not in nfkc(fig_desc_text).lower().replace(" ", ""):
                content_flags.append({"code": "FIG_TAG_UNLABELED_IN_DESC", "severity": "MEDIUM", "detail": f"{ft} not tagged in figure_description"})

        # Table cell anomalies
        for idx, blk in enumerate(q.get("stimuli") or []):
            if isinstance(blk, dict) and isinstance(blk.get("rows"), list):
                rows_list = blk["rows"]
                if not rows_list:
                    content_flags.append({"code": "EMPTY_TABLE_ROWS", "severity": "HIGH", "detail": f"stim[{idx}]"})
                else:
                    key_sets = [tuple(r.keys()) for r in rows_list if isinstance(r, dict)]
                    if len(set(key_sets)) > 1:
                        content_flags.append({"code": "INCONSISTENT_TABLE_COLS", "severity": "HIGH", "detail": f"stim[{idx}] variants={len(set(key_sets))}"})

        # Uncertain OCR phrasing in figure_description
        if fig_desc_text and RE_UNCERTAIN_OCR.search(fig_desc_text):
            content_flags.append({"code": "FIG_DESC_UNCERTAIN_OCR", "severity": "HIGH", "detail": fig_desc_text[:120]})

        # Linked passage cue
        if RE_LINKED_CUE.search(stem + "\n" + stim_text):
            content_flags.append({"code": "LINKED_PASSAGE_CUE", "severity": "MEDIUM", "detail": stem[:100]})

        # 3. Dangling Symbol Check (NFKC)
        # Exclude internal extraction_notes from context so it never masks missing symbols (e.g. 'visual_grade C')
        clean_extra = {k: v for k, v in extra_fields.items() if k != "extraction_notes"}
        ctx_raw = "\n".join([stem, stim_text, fig_desc_text, json.dumps(clean_extra, ensure_ascii=False) if clean_extra else ""])
        ctx_norm = nfkc(ctx_raw)

        qry_raw = "\n".join(bogi + [strip_choice_prefix(c) for c in choices])
        qry_norm = nfkc(qry_raw)
        qry_no_units = RE_NUM_UNIT.sub(" ", qry_norm)

        dangling: dict[str, list[str]] = {}

        # Circled Hangul ㉠-㉦
        miss = [s for s in sorted(set(RE_CIRCLED_KO.findall(qry_raw))) if s not in ctx_raw]
        if miss:
            dangling["circled_ko"] = miss

        # Circled Alpha ⓐ-ⓔ
        miss = [s for s in sorted(set(RE_CIRCLED_ALPHA.findall(qry_raw))) if s not in ctx_raw]
        if miss:
            dangling["circled_alpha"] = miss

        # Parenthesized Hangul (가)-(바)
        miss = [f"({m})" for m in sorted(set(RE_PAREN_KO.findall(qry_norm))) if f"({m})" not in ctx_norm]
        if miss:
            dangling["paren_ko"] = miss

        # Roman numerals Ⅰ-Ⅴ
        roman_map = {"Ⅰ": "I", "Ⅱ": "II", "Ⅲ": "III", "Ⅳ": "IV", "Ⅴ": "V"}
        miss = [
            s for s in sorted(set(RE_ROMAN.findall(qry_raw)))
            if s not in ctx_raw and not has_token(roman_map[s], ctx_norm)
        ]
        if miss:
            dangling["roman"] = miss

        # Geometric markers ▲●■...
        miss = [s for s in sorted(set(RE_MARKER.findall(qry_raw))) if s not in ctx_raw]
        if miss:
            dangling["markers"] = miss

        # Indexed variables (t1, t2, P1, etc.), filtering chemical formulas & known-element compounds
        miss = []
        for tok in sorted(set(RE_INDEXED_VAR.findall(qry_norm))):
            if tok in CHEM_OR_SCI_ALLOWLIST or tok.startswith("Q"):
                continue
            if has_token(tok, ctx_norm):
                continue
            if is_composed_of_known_elements(tok, ctx_norm):
                continue
            miss.append(tok)
        if miss:
            dangling["indexed_var"] = miss

        # Standalone uppercase A-Z entities in bogi/choices
        miss_upper = []
        for ch in sorted(set(re.findall(r"(?<![A-Za-z0-9])([A-Z])(?![A-Za-z0-9])", qry_no_units))):
            # Skip glossed units/elements like 산소(O) or K(켈빈) or O(산소)
            if re.search(rf"\({ch}\)|(?<![A-Za-z0-9]){ch}\([가-힣]+\)", qry_no_units):
                continue
            if not has_token(ch, ctx_norm):
                miss_upper.append(ch)
        if miss_upper:
            dangling["entity_upper"] = miss_upper

        # Standalone lowercase variable with Korean particle
        miss_lower = []
        for var in sorted(set(RE_LOWER_VAR.findall(qry_no_units))):
            if not has_token(var, ctx_norm):
                miss_lower.append(var)
        if miss_lower:
            dangling["lower_var"] = miss_lower

        if dangling:
            content_flags.append({"code": "DANGLING_SYMBOL_IN_QUERY", "severity": "HIGH", "detail": dangling})

        # Stem-to-body dangling (circled_ko, paren_ko, roman, markers in stem but not in stim+fig)
        body_raw = "\n".join([stim_text, fig_desc_text, json.dumps(extra_fields, ensure_ascii=False) if extra_fields else ""])
        body_norm = nfkc(body_raw)
        stem_dangling: dict[str, list[str]] = {}
        for name, rx in [("circled_ko", RE_CIRCLED_KO), ("markers", RE_MARKER)]:
            m_list = [s for s in sorted(set(rx.findall(stem))) if s not in body_raw]
            if m_list:
                stem_dangling[name] = m_list
        m_paren = [f"({m})" for m in sorted(set(RE_PAREN_KO.findall(stem_norm))) if f"({m})" not in body_norm]
        if m_paren:
            stem_dangling["paren_ko"] = m_paren
        if stem_dangling:
            content_flags.append({"code": "DANGLING_SYMBOL_IN_STEM", "severity": "HIGH", "detail": stem_dangling})

        # 4. raw_text vs question_json coverage
        if raw_text and raw_text.strip():
            rt_norm = nfkc(raw_text)
            pt_norm = to_plain_text(q, normalize_nfkc=True)
            miss_rt = [s for s in sorted(set(re.findall(r"[㉠㉡㉢㉣㉤ⅠⅡⅢⅣ▲●■]", rt_norm))) if s not in pt_norm]
            if miss_rt:
                content_flags.append({"code": "RAW_TEXT_SYMBOL_MISSING_IN_JSON", "severity": "HIGH", "detail": miss_rt})
            if len(rt_norm) > len(pt_norm) * 1.8 and (len(rt_norm) - len(pt_norm)) > 150:
                content_flags.append({"code": "RAW_TEXT_MUCH_LONGER", "severity": "MEDIUM", "detail": f"raw={len(rt_norm)} vs json={len(pt_norm)}"})

        all_flags = content_flags + asset_flags
        for f in all_flags:
            flag_counts[f["code"]] += 1

        content_high = [f for f in content_flags if f["severity"] == "HIGH"]
        content_med = [f for f in content_flags if f["severity"] == "MEDIUM"]
        if content_high:
            content_tier = "HIGH"
        elif content_med:
            content_tier = "MEDIUM"
        elif content_flags:
            content_tier = "LOW"
        else:
            content_tier = "CLEAN"

        results.append(
            {
                "id": qid,
                "dataset": ds,
                "has_figure": has_fig,
                "question_image_status": q_img_res["status"],
                "question_image_resolved": q_img_res["resolved"],
                "figure_refs_count": len(fig_refs),
                "content_tier": content_tier,
                "content_flags": content_flags,
                "asset_flags": asset_flags,
            }
        )

    high_items = [r for r in results if r["content_tier"] == "HIGH"]
    med_items = [r for r in results if r["content_tier"] == "MEDIUM"]
    content_suspects = [r for r in results if r["content_tier"] in {"HIGH", "MEDIUM"}]
    fig_missing_items = [r for r in results if any(f["code"] == "FIG_IMG_MISSING" for f in r["asset_flags"])]
    no_refs_items = [r for r in results if any(f["code"] == "HAS_FIG_NO_REFS" for f in r["asset_flags"])]

    report = {
        "total_questions": len(results),
        "summary": {
            "question_image_status": dict(img_q_status),
            "figure_refs_status": dict(img_fig_status),
            "content_suspect_total": len(content_suspects),
            "content_suspect_high": len(high_items),
            "content_suspect_medium": len(med_items),
            "content_clean": len(results) - len(content_suspects),
            "asset_fig_missing_items": len(fig_missing_items),
            "asset_has_fig_no_refs_items": len(no_refs_items),
            "flag_counts": dict(flag_counts.most_common()),
        },
        "content_suspect_ids_high": [r["id"] for r in high_items],
        "content_suspect_ids_medium": [r["id"] for r in med_items],
        "items": results,
    }

    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== STAGE 1 CODE DIAGNOSTIC SUMMARY (287 QUESTIONS) ===")
    print(f"Total questions: {len(results)}")
    print(f"1) Original Question Image (`question_image`): {dict(img_q_status)}")
    print(f"2) Cropped Figure Assets (`figure_refs`):      {dict(img_fig_status)}")
    print(f"   - Items with missing cropped figure PNG:    {len(fig_missing_items)} (all KICE?) -> {Counter(r['dataset'] for r in fig_missing_items)}")
    print(f"   - Items with has_figure=True & no refs:     {len(no_refs_items)} -> {[r['id'] for r in no_refs_items]}")
    print(f"3) Content/Symbol Suspects (for Image Audit):  {len(content_suspects)}건 (HIGH={len(high_items)}, MEDIUM={len(med_items)})")
    print(f"   - Clean on Stage 1 code rules:              {len(results) - len(content_suspects)}건")
    print("\nFlag breakdown:")
    for code, cnt in flag_counts.most_common():
        print(f"  {code:34s}: {cnt}")
    print("\n--- CONTENT HIGH SUSPECTS ---")
    for r in high_items:
        fsum = "; ".join(f"{f['code']}={f['detail']}" for f in r["content_flags"])
        print(f"  [{r['id']}] {fsum}")
    print("\n--- CONTENT MEDIUM SUSPECTS ---")
    for r in med_items:
        fsum = "; ".join(f"{f['code']}={f['detail']}" for f in r["content_flags"])
        print(f"  [{r['id']}] {fsum}")


if __name__ == "__main__":
    main()
