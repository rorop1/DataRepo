#!/usr/bin/env python3
"""
Aggregate 91-item Full Tier 1/2/3 LLM Audit Verdicts for Finalized CA' (E_G4_15_sphe_K11)
=========================================================================================
Reads:
  C:\Data\ca_prime_eval\llm_audit_91\audit_batch_01_verdict.json ~ 04_verdict.json
Writes:
  C:\Data\ca_prime_eval\llm_audit_91\ca_prime_llm_audit_91_report.json
  C:\Data\ca_prime_eval\llm_audit_91\ca_prime_llm_audit_91_report.md
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"C:\Data")
CA_DIR = ROOT / "ca_prime_eval"
AUDIT_DIR = CA_DIR / "llm_audit_91"
TIER_PATH = CA_DIR / "ca_prime_tiered_anomalies.json"


def main():
    tiered = json.loads(TIER_PATH.read_text(encoding="utf-8"))
    tier_map = {}
    for tkey in ("Tier1", "Tier2", "Tier3"):
        for r in tiered["tiers"][tkey]:
            tier_map[r["id"]] = r

    all_verdicts = []
    for b in range(1, 5):
        p = AUDIT_DIR / f"audit_batch_{b:02d}_verdict.json"
        assert p.exists(), f"Missing verdict file: {p}"
        data = json.loads(p.read_text(encoding="utf-8"))
        for row in data:
            row["batch"] = f"batch_{b:02d}"
            # Canonicalize tier from ground truth map
            if row["id"] in tier_map:
                row["tier"] = tier_map[row["id"]]["tier"]
                row["reasons"] = tier_map[row["id"]]["reasons"]
                row["block_a"] = tier_map[row["id"]]["block_a"]
            all_verdicts.append(row)

    seen_ids = [r["id"] for r in all_verdicts]
    assert len(seen_ids) == len(set(seen_ids)), "Duplicate IDs found!"
    missing = set(tier_map.keys()) - set(seen_ids)
    extra = set(seen_ids) - set(tier_map.keys())
    assert not missing and not extra, f"Mismatch! missing={missing}, extra={extra}"
    assert len(all_verdicts) == 91, f"Expected 91 verdicts, got {len(all_verdicts)}"

    overall = Counter(r["verdict"] for r in all_verdicts)
    by_tier = defaultdict(Counter)
    by_ca = defaultdict(Counter)
    for r in all_verdicts:
        by_tier[r["tier"]][r["verdict"]] += 1
        by_ca[r["current_ca"]][r["verdict"]] += 1

    tag_errors = [r for r in all_verdicts if r["verdict"] == "TAG_ERROR"]
    reassigns = [r for r in all_verdicts if r["verdict"] == "REASSIGN_CA"]
    boundaries = [r for r in all_verdicts if r["verdict"] == "MINOR_BOUNDARY"]

    summary = {
        "total_audited": len(all_verdicts),
        "overall_verdicts": dict(overall),
        "by_tier": {t: dict(by_tier[t]) for t in ("Tier1", "Tier2", "Tier3")},
        "by_ca": {k: dict(v) for k, v in sorted(by_ca.items())},
        "tag_errors": tag_errors,
        "reassign_ca": reassigns,
        "minor_boundary_count": len(boundaries),
    }
    p_json = AUDIT_DIR / "ca_prime_llm_audit_91_report.json"
    p_json.write_text(json.dumps({"summary": summary, "verdicts": all_verdicts}, ensure_ascii=False, indent=2), encoding="utf-8")

    # Markdown report
    lines = [
        "# CA' (`E_G4_15_sphe_K11`) 이상치 91문항 LLM 전수조사 리포트",
        "",
        f"- **전수 감사 완료**: **91 / 91문항** (Tier 1: 20 · Tier 2: 29 · Tier 3: 42, 누락·중복 0건)",
        f"- **전체 판정**: **OK {overall['OK']}건 ({overall['OK']/91*100:.1f}%)** · **MINOR_BOUNDARY {overall['MINOR_BOUNDARY']}건 ({overall['MINOR_BOUNDARY']/91*100:.1f}%)** · **REASSIGN_CA {overall['REASSIGN_CA']}건 ({overall['REASSIGN_CA']/91*100:.1f}%)** · **TAG_ERROR {overall['TAG_ERROR']}건 ({overall['TAG_ERROR']/91*100:.1f}%)**",
        "",
        "## 1. Tier별 판정 집계",
        "| Tier | 총 문항 | OK | MINOR_BOUNDARY | REASSIGN_CA | TAG_ERROR |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for t in ("Tier1", "Tier2", "Tier3"):
        c = by_tier[t]
        tot = sum(c.values())
        lines.append(
            f"| {t} | {tot} | {c['OK']} | {c['MINOR_BOUNDARY']} | {c['REASSIGN_CA']} | {c['TAG_ERROR']} |"
        )

    lines += [
        "",
        f"## 2. TAG_ERROR (원천 v3_19d 태그 오류, {len(tag_errors)}건)",
        "| 문항 ID | Tier | 현재 CA' | 제안 CA' | 태그 수정안 (`tag_fix`) | 근거 |",
        "|---|---|---|---|---|---|",
    ]
    for r in sorted(tag_errors, key=lambda x: (x["tier"], x["id"])):
        lines.append(
            f"| `{r['id']}` | {r['tier']} | `{r['current_ca']}` | `{r.get('suggested_ca') or '-'}` | `{r.get('tag_fix') or '-'}` | {r['rationale']} |"
        )

    lines += [
        "",
        f"## 3. REASSIGN_CA (태그는 정상이나 열 재배정 권장, {len(reassigns)}건)",
        "| 문항 ID | Tier | 현재 CA' | 제안 CA' | 근거 |",
        "|---|---|---|---|---|",
    ]
    for r in sorted(reassigns, key=lambda x: (x["tier"], x["id"])):
        lines.append(
            f"| `{r['id']}` | {r['tier']} | `{r['current_ca']}` | `{r.get('suggested_ca') or '-'}` | {r['rationale']} |"
        )

    p_md = AUDIT_DIR / "ca_prime_llm_audit_91_report.md"
    p_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("=== 91-ITEM FULL LLM AUDIT SUMMARY ===")
    print("Overall:", dict(overall))
    for t in ("Tier1", "Tier2", "Tier3"):
        print(f"  {t:5s}:", dict(by_tier[t]))
    print(f"\n--- TAG_ERROR ({len(tag_errors)}) ---")
    for r in sorted(tag_errors, key=lambda x: (x["tier"], x["id"])):
        print(f"  [{r['tier']}] {r['id']:22s} | {r['current_ca']}->{r.get('suggested_ca')} | fix={r.get('tag_fix')} | {r['rationale']}")
    print(f"\n--- REASSIGN_CA ({len(reassigns)}) ---")
    for r in sorted(reassigns, key=lambda x: (x["tier"], x["id"])):
        print(f"  [{r['tier']}] {r['id']:22s} | {r['current_ca']}->{r.get('suggested_ca')} | {r['rationale']}")
    print(f"\n[SAVED] {p_json}")
    print(f"[SAVED] {p_md}")


if __name__ == "__main__":
    main()
