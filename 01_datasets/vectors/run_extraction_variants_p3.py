"""Phase 3 Extraction Experiment (Fair & Doubt-Reconciled): Variations A, B, C on 287x47 matrix.

Reconciled Fairness & Preprocessing Rules:
  1. Binary (0/1): unscaled [0, 1] (`fmt_글`, `fmt_대화`, `fmt_그래프`, `is_multi_axis_graph` split cleanly).
  2. Paired/grouped binary blocks (`fmt_글/대화`, `fmt_그래프/다축`): weighted by 1/sqrt(2).
  3. Primary vs. Secondary fair blocks (`domain_fair_1..6`, `disc_fair_물/화/생/지`):
     stored separately (`domain_oh_*` / `sec_domain_oh_*`, `disc_*` / `sec_disc_*`),
     combined via max(primary, 0.5 * secondary) + block L2 normalization, weighted by 1/sqrt(2),
     with `has_secondary_std` preserved; redundant `link_15_*` removed, `is_legacy_15_continuous` kept.
  4. Continuous (`text_char_len`, `score`, `item_num_fullrange`): MinMax [0, 1]; observed-only gates for score/item_num comparisons.
  5. Variation A: 6x5 = 30 cells; Variation B: Track 1 = (fig_count == 0), Cohen's d / MinMax ranking;
     Variation C: Fair-scaled NN3 matching + realistic Max-Min gap.
"""

import json
import math
from collections import Counter, defaultdict
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

FV_PATH = r"c:\Data\01_datasets\vectors\feature_vectors_287.json"
OUT_JSON = r"c:\Data\01_datasets\vectors\extraction_variants_results.json"
OUT_MD = r"c:\Data\01_datasets\vectors\extraction_variants_full_report.md"

INV_SQRT2 = 1.0 / math.sqrt(2.0)

DOMAIN_NAMES = {
    1: "과학의 기초",
    2: "물질과 규칙성",
    3: "시스템과 상호작용",
    4: "변화와 다양성",
    5: "환경과 에너지",
    6: "과학과 미래사회",
}

CONTENT_SPEC = [
    ("domain_fair_1", INV_SQRT2),
    ("domain_fair_2", INV_SQRT2),
    ("domain_fair_3", INV_SQRT2),
    ("domain_fair_4", INV_SQRT2),
    ("domain_fair_5", INV_SQRT2),
    ("domain_fair_6", INV_SQRT2),
    ("disc_fair_물", INV_SQRT2),
    ("disc_fair_화", INV_SQRT2),
    ("disc_fair_생", INV_SQRT2),
    ("disc_fair_지", INV_SQRT2),
    ("has_secondary_std", 1.0),
    ("is_legacy_15_continuous", 1.0),
]

FORMAT_SOLVING_SPEC = [
    ("fmt_표", 1.0),
    ("fmt_그래프", INV_SQRT2),
    ("is_multi_axis_graph", INV_SQRT2),
    ("fmt_모식도", 1.0),
    ("fmt_글", INV_SQRT2),
    ("fmt_대화", INV_SQRT2),
    ("mat_num_table", 1.0),
    ("mat_rel_graph", 1.0),
    ("is_bogi_gnd", 1.0),
    ("has_calculation", 1.0),
    ("is_multi_material", 1.0),
    ("is_experiment_design", 1.0),
    ("has_realworld_context", 1.0),
]


def build_fair_features(items: list[dict]) -> list[dict]:
    """Compute fair-scaled feature dicts without mutating source JSON."""
    lens = [float(it["features"]["text_char_len"]) for it in items]
    min_len, max_len = min(lens), max(lens)
    span_len = max(1.0, max_len - min_len)

    out = []
    for it in items:
        f = it["features"]
        ff = dict(f)
        raw_dom = [
            max(float(f[f"domain_oh_{k}"]), 0.5 * float(f[f"sec_domain_oh_{k}"]))
            for k in range(1, 7)
        ]
        dom_norm = math.sqrt(sum(v * v for v in raw_dom)) or 1.0
        for k, v in zip(range(1, 7), raw_dom):
            ff[f"domain_fair_{k}"] = v / dom_norm
        raw_disc = [
            max(float(f[f"disc_{d}"]), 0.5 * float(f[f"sec_disc_{d}"]))
            for d in ("물", "화", "생", "지")
        ]
        d_norm = math.sqrt(sum(v * v for v in raw_disc)) or 1.0
        for d, v in zip(("물", "화", "생", "지"), raw_disc):
            ff[f"disc_fair_{d}"] = v / d_norm
        ff["text_char_len_mm"] = (float(f["text_char_len"]) - min_len) / span_len
        ff["score_norm"] = (float(f["score"]) - 1.5) / 1.0
        ff["item_num_fullrange_norm"] = (float(f["item_num_fullrange"]) - 1.0) / 24.0
        ff["has_fig"] = 1 if int(f["fig_count"]) > 0 else 0
        out.append({"id": it["id"], "dataset": it["dataset"], "f": ff})
    return out


def mat(fair_items: list[dict], spec: list[tuple[str, float]]) -> np.ndarray:
    return np.array(
        [[float(it["f"][col]) * w for col, w in spec] for it in fair_items],
        dtype=float,
    )


def describe_content_cluster(sub: list[dict]) -> str:
    dom_c = Counter(int(it["f"]["domain_num"]) for it in sub)
    top_dom, top_cnt = dom_c.most_common(1)[0]
    disc_means = {d: np.mean([it["f"][f"disc_{d}"] for it in sub]) for d in ("물", "화", "생", "지")}
    top_discs = [
        f"{d}({disc_means[d]:.1f})"
        for d in sorted(disc_means, key=lambda k: -disc_means[k])
        if disc_means[d] >= 0.25
    ]
    leg = np.mean([it["f"]["is_legacy_15_continuous"] for it in sub])
    leg_tag = "+15통과연계" if leg >= 0.5 else "+22신규"
    return f"D{top_dom}({DOMAIN_NAMES[top_dom]} {top_cnt}/{len(sub)}) · {'/'.join(top_discs[:2]) or '융합'}{leg_tag}"


def describe_fmt_cluster(sub: list[dict]) -> str:
    check_cols = [
        ("표", "fmt_표"),
        ("그래프", "fmt_그래프"),
        ("다축그래프", "is_multi_axis_graph"),
        ("모식도", "fmt_모식도"),
        ("글", "fmt_글"),
        ("대화", "fmt_대화"),
        ("수치표", "mat_num_table"),
        ("관계추론", "mat_rel_graph"),
        ("계산", "has_calculation"),
        ("복합자료", "is_multi_material"),
        ("실험설계", "is_experiment_design"),
        ("실생활", "has_realworld_context"),
    ]
    means = {lbl: np.mean([it["f"][col] for it in sub]) for lbl, col in check_cols}
    tags = [lbl for lbl, v in sorted(means.items(), key=lambda x: -x[1]) if v >= 0.45]
    return " + ".join(tags[:4]) if tags else "기본형"


def run_variation_a(fair_items: list[dict]) -> dict:
    Xc = mat(fair_items, CONTENT_SPEC)
    Xf = mat(fair_items, FORMAT_SOLVING_SPEC)

    km_c = KMeans(n_clusters=6, random_state=42, n_init=30).fit(Xc)
    km_f = KMeans(n_clusters=5, random_state=42, n_init=30).fit(Xf)

    sil_c = round(float(silhouette_score(Xc, km_c.labels_)), 4)
    sil_f = round(float(silhouette_score(Xf, km_f.labels_)), 4)

    c_groups = defaultdict(list)
    f_groups = defaultdict(list)
    for it, lc, lf in zip(fair_items, km_c.labels_, km_f.labels_):
        c_groups[int(lc)].append(it)
        f_groups[int(lf)].append(it)

    c_labels = {k: describe_content_cluster(v) for k, v in sorted(c_groups.items())}
    f_labels = {k: describe_fmt_cluster(v) for k, v in sorted(f_groups.items())}

    grid = defaultdict(lambda: {"total": 0, "mocks": 0, "kice": 0, "obs_scores": [], "no_fig": 0, "kice_ids": [], "mock_ids": []})
    for it, lc, lf in zip(fair_items, km_c.labels_, km_f.labels_):
        cell = grid[(int(lc), int(lf))]
        cell["total"] += 1
        if it["dataset"] == "kice2028_37":
            cell["kice"] += 1
            cell["kice_ids"].append(it["id"])
        else:
            cell["mocks"] += 1
            cell["mock_ids"].append(it["id"])
        if it["f"]["score_observed"] == 1:
            cell["obs_scores"].append(it["f"]["score"])
        if it["f"]["has_fig"] == 0:
            cell["no_fig"] += 1

    all_cells, hotspots, emerging_2028, gaps = [], [], [], []
    for lc in range(6):
        for lf in range(5):
            cell = grid[(lc, lf)]
            tot, m_cnt, k_cnt = cell["total"], cell["mocks"], cell["kice"]
            kice_lift = (k_cnt / 37.0) - (m_cnt / 250.0)
            mean_obs_sc = round(float(np.mean(cell["obs_scores"])), 3) if cell["obs_scores"] else None
            track = "Track1(무그림·생성기친화)" if cell["no_fig"] >= max(1, tot * 0.5) else "Track2(그림·시각포함)"
            entry = {
                "content_cluster": lc,
                "content_desc": c_labels[lc],
                "format_cluster": lf,
                "format_desc": f_labels[lf],
                "total": tot,
                "mocks": m_cnt,
                "kice": k_cnt,
                "kice_lift": round(kice_lift, 4),
                "mean_obs_score": mean_obs_sc,
                "track": track,
                "kice_ids": cell["kice_ids"],
                "sample_mock_ids": cell["mock_ids"][:5],
            }
            all_cells.append(entry)
            if tot >= 12:
                hotspots.append(entry)
            if k_cnt >= 2 and kice_lift >= 0.025:
                emerging_2028.append(entry)
            if tot <= 1:
                no_fig_rate = np.mean([1 if x["f"]["has_fig"] == 0 else 0 for x in f_groups[lf]])
                entry["track"] = "Track1(무그림·생성기친화)" if no_fig_rate >= 0.5 else "Track2(그림·시각포함)"
                gaps.append(entry)

    all_cells.sort(key=lambda x: (-x["total"], x["content_cluster"], x["format_cluster"]))
    hotspots.sort(key=lambda x: -x["total"])
    emerging_2028.sort(key=lambda x: -x["kice_lift"])
    gaps.sort(key=lambda x: (x["total"], x["content_cluster"], x["format_cluster"]))

    return {
        "silhouette_content_6": sil_c,
        "silhouette_format_5": sil_f,
        "content_clusters": c_labels,
        "format_clusters": f_labels,
        "non_empty_cells": sum(1 for lc in range(6) for lf in range(5) if grid[(lc, lf)]["total"] > 0),
        "zero_cells": sum(1 for lc in range(6) for lf in range(5) if grid[(lc, lf)]["total"] == 0),
        "all_cells_30": all_cells,
        "top_hotspots": hotspots,
        "emerging_2028": emerging_2028,
        "gaps": gaps,
    }


def run_variation_b(fair_items: list[dict]) -> dict:
    # Tightened Track 1: has_fig == 0 (zero figure generation required)
    t1 = [it for it in fair_items if it["f"]["has_fig"] == 0]
    t2 = [it for it in fair_items if it["f"]["has_fig"] == 1]

    t1_cells = Counter((int(it["f"]["domain_num"]), int(it["f"]["fmt_표"]), int(it["f"]["is_experiment_design"]), int(it["f"]["has_calculation"])) for it in t1)
    t1_hotspots = []
    for (dom, tbl, exp, calc), cnt in t1_cells.most_common():
        sub = [it for it in t1 if (int(it["f"]["domain_num"]), int(it["f"]["fmt_표"]), int(it["f"]["is_experiment_design"]), int(it["f"]["has_calculation"])) == (dom, tbl, exp, calc)]
        obs_sc = [x["f"]["score"] for x in sub if x["f"]["score_observed"] == 1]
        t1_hotspots.append({
            "domain": f"D{dom}({DOMAIN_NAMES[dom]})",
            "fmt_표": tbl,
            "exp": exp,
            "calc": calc,
            "count": cnt,
            "kice_cnt": sum(1 for x in sub if x["dataset"] == "kice2028_37"),
            "mean_obs_score": round(float(np.mean(obs_sc)), 3) if obs_sc else None,
        })

    # Track 1 score levers on OBSERVED scores only, ranked by standardized Cohen's d
    t1_hi = [it for it in t1 if it["f"]["score_observed"] == 1 and it["f"]["score"] >= 2.5]
    t1_lo = [it for it in t1 if it["f"]["score_observed"] == 1 and it["f"]["score"] <= 1.5]
    lever_cols = [c for c, _ in FORMAT_SOLVING_SPEC] + ["is_multi_std", "text_char_len_mm"]
    t1_levers = []
    for c in lever_cols:
        a = np.array([x["f"][c] for x in t1_hi], dtype=float)
        b = np.array([x["f"][c] for x in t1_lo], dtype=float)
        pooled_sd = math.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2.0) if (len(a) > 1 and len(b) > 1) else 1.0
        d = (a.mean() - b.mean()) / pooled_sd if pooled_sd > 1e-9 else 0.0
        t1_levers.append({
            "feature": c,
            "hi_25_mean": round(float(a.mean()), 3),
            "lo_15_mean": round(float(b.mean()), 3),
            "mm_diff": round(float(a.mean() - b.mean()), 3),
            "cohens_d": round(float(d), 3),
        })
    t1_levers.sort(key=lambda x: -abs(x["cohens_d"]))

    t2_kice = [it for it in t2 if it["dataset"] == "kice2028_37"]
    t2_mocks = [it for it in t2 if it["dataset"] != "kice2028_37"]
    t2_shifts = []
    for c in lever_cols + ["is_legacy_15_continuous"]:
        a = np.array([x["f"][c] for x in t2_kice], dtype=float)
        b = np.array([x["f"][c] for x in t2_mocks], dtype=float)
        t2_shifts.append({
            "feature": c,
            "kice_mean": round(float(a.mean()), 3),
            "mocks_mean": round(float(b.mean()), 3),
            "mm_diff": round(float(a.mean() - b.mean()), 3),
        })
    t2_shifts.sort(key=lambda x: -abs(x["mm_diff"]))

    t2_combo = Counter((int(it["f"]["domain_num"]), int(it["f"]["is_experiment_design"]), int(it["f"]["has_calculation"]), int(it["f"]["has_realworld_context"])) for it in t2)
    t2_sparse = []
    for dom in range(1, 7):
        for exp, calc, real in [(1, 1, 0), (1, 0, 1), (0, 1, 1), (1, 0, 0), (0, 1, 0), (0, 0, 1)]:
            cnt = t2_combo[(dom, exp, calc, real)]
            if cnt <= 1:
                t2_sparse.append({"domain": f"D{dom}({DOMAIN_NAMES[dom]})", "exp": exp, "calc": calc, "realworld": real, "count": cnt})

    return {
        "track1_n": len(t1),
        "track1_kice_n": sum(1 for x in t1 if x["dataset"] == "kice2028_37"),
        "track1_obs_hi_n": len(t1_hi),
        "track1_obs_lo_n": len(t1_lo),
        "track2_n": len(t2),
        "track2_kice_n": len(t2_kice),
        "track1_hotspots": t1_hotspots,
        "track1_score_levers_obs": t1_levers,
        "track2_kice_shifts": t2_shifts,
        "track2_sparse_total": len(t2_sparse),
        "track2_sparse_all": t2_sparse,
    }


def run_variation_c(fair_items: list[dict]) -> dict:
    kice = [it for it in fair_items if it["dataset"] == "kice2028_37"]
    mocks = [it for it in fair_items if it["dataset"] != "kice2028_37"]

    space_spec = CONTENT_SPEC + FORMAT_SOLVING_SPEC
    X_m = mat(mocks, space_spec)
    X_k = mat(kice, space_spec)

    drift_cols = [c for c, _ in FORMAT_SOLVING_SPEC] + ["is_multi_std", "text_char_len_mm", "score_norm", "item_num_fullrange_norm"]
    deltas = {c: [] for c in drift_cols}
    nn_examples = []

    for idx_k, it_k in enumerate(kice):
        dom = int(it_k["f"]["domain_num"])
        cand_idx = [i for i, m in enumerate(mocks) if int(m["f"]["domain_num"]) == dom]
        if len(cand_idx) < 3:
            cand_idx = list(range(len(mocks)))
        dists = np.linalg.norm(X_m[cand_idx] - X_k[idx_k], axis=1)
        top3 = [cand_idx[j] for j in np.argsort(dists)[:3]]
        nn_mocks = [mocks[j] for j in top3]

        for c in drift_cols:
            if c == "score_norm" and it_k["f"]["score_observed"] == 0:
                continue
            if c == "item_num_fullrange_norm":
                obs_nn = [m["f"][c] for m in nn_mocks if m["f"]["item_num_fullrange_observed"] == 1]
                if it_k["f"]["item_num_fullrange_observed"] == 0 or not obs_nn:
                    continue
                deltas[c].append(float(it_k["f"][c]) - float(np.mean(obs_nn)))
                continue
            m_mean = float(np.mean([m["f"][c] for m in nn_mocks]))
            deltas[c].append(float(it_k["f"][c]) - m_mean)

        nn_examples.append({
            "kice_id": it_k["id"],
            "domain": DOMAIN_NAMES[dom],
            "nn_ids": [m["id"] for m in nn_mocks],
            "fair_dist_mean": round(float(np.mean(np.sort(dists)[:3])), 3),
        })

    drift_summary = []
    for c in drift_cols:
        arr = np.array(deltas[c], dtype=float)
        drift_summary.append({
            "feature": c,
            "n_compared": len(arr),
            "mean_delta_01": round(float(arr.mean()), 4),
            "pos_count": int((arr > 0.15).sum()),
            "neg_count": int((arr < -0.15).sum()),
        })
    drift_summary.sort(key=lambda x: -abs(x["mean_delta_01"]))

    # Realistic Max-Min Gap: match against actual FORMAT_SOLVING_SPEC + weighted domain_oh
    gap_spec = CONTENT_SPEC[:6] + FORMAT_SOLVING_SPEC
    X_exist = mat(fair_items, gap_spec)

    # Enumerate realistic prototypes (including is_bogi_gnd=1 and realistic mat_num_table/mat_rel_graph modes)
    candidates = []
    for dom in range(1, 7):
        dom_vec = [INV_SQRT2 if i == dom else 0.0 for i in range(1, 7)]
        for fmt_type in ("표", "그래프_단일", "그래프_다축", "모식도", "글"):
            for bogi in (0, 1):
                for calc in (0, 1):
                    for exp in (0, 1):
                        for real in (0, 1):
                            if calc + exp + real == 0:
                                continue
                            if dom == 6 and calc == 1 and real == 0:
                                continue
                            fs_map = {k: 0.0 for k, _ in FORMAT_SOLVING_SPEC}
                            if fmt_type == "표":
                                fs_map["fmt_표"] = 1.0
                                fs_map["mat_num_table"] = 1.0 if calc else 0.0
                            elif fmt_type == "그래프_단일":
                                fs_map["fmt_그래프"] = 1.0
                                fs_map["mat_rel_graph"] = 1.0
                            elif fmt_type == "그래프_다축":
                                fs_map["fmt_그래프"] = 1.0
                                fs_map["is_multi_axis_graph"] = 1.0
                                fs_map["mat_rel_graph"] = 1.0
                            elif fmt_type == "모식도":
                                fs_map["fmt_모식도"] = 1.0
                            elif fmt_type == "글":
                                fs_map["fmt_글"] = 1.0
                            fs_map["is_bogi_gnd"] = float(bogi)
                            fs_map["has_calculation"] = float(calc)
                            fs_map["is_multi_material"] = 1.0 if (calc + exp >= 2) else 0.0
                            fs_map["is_experiment_design"] = float(exp)
                            fs_map["has_realworld_context"] = float(real)
                            fs_vec = [fs_map[k] * w for k, w in FORMAT_SOLVING_SPEC]
                            vec = np.array(dom_vec + fs_vec, dtype=float)
                            min_d = float(np.linalg.norm(X_exist - vec, axis=1).min())
                            candidates.append({
                                "domain": f"D{dom}({DOMAIN_NAMES[dom]})",
                                "format": fmt_type,
                                "bogi_gnd": bogi,
                                "calc": calc,
                                "exp": exp,
                                "realworld": real,
                                "min_fair_dist": round(min_d, 3),
                                "track": "Track1(무그림·생성기친화)" if fmt_type in ("표", "글") else "Track2(그림·시각포함)",
                            })

    candidates.sort(key=lambda x: (-x["min_fair_dist"], x["domain"]))
    nn_examples.sort(key=lambda x: -x["fair_dist_mean"])

    t1_gaps = [c for c in candidates if c["track"].startswith("Track1")][:15]
    t2_gaps = [c for c in candidates if c["track"].startswith("Track2")][:15]

    return {
        "drift_summary": drift_summary,
        "all_kice_nn3": nn_examples,
        "furthest_kice_items": nn_examples[:10],
        "max_min_gaps_track1": t1_gaps,
        "max_min_gaps_track2": t2_gaps,
        "max_min_gaps_top12": candidates[:12],
    }


def write_markdown_report(res: dict) -> None:
    va = res["variation_a"]
    vb = res["variation_b"]
    vc = res["variation_c"]

    lines = [
        "# 287문항 추출 실험 전체 결과 보고서 (변이 A · B · C)",
        "",
        f"- **데이터셋:** `feature_vectors_287.json` (`{res['meta']['total_items']}`문항 × `{res['meta']['vector_dim']}`차원, `{res['meta']['phase']}`)",
        "- **공정성 기준:** 중복·잡음 제거(`link_15_*` 포함) 및 `fmt_글`/`fmt_대화`·`fmt_그래프`/`is_multi_axis_graph` 이진 분리(`1/√2`), 주/부 출제기준(`domain_oh_*`/`sec_domain_oh_*`) 및 주/부 교과(`disc_*`/`sec_disc_*`) 분리 저장 + 연산 시 `max(주, 0.5·부)` 및 블록 L2 정규화(`domain_fair_*`, `disc_fair_*` + `has_secondary_std`), `is_legacy_15_continuous` 유지, 연속형 `MinMax [0, 1]`, 배점/문항번호 관측치 게이팅",
        "",
        "---",
        "",
        "## 변이 A — 2축 직교 매트릭스 (`내용 6군집 × 형식·풀이 5군집 = 30셀`)",
        "",
        f"- **군집 품질(Silhouette):** 내용 축 `{va['silhouette_content_6']}`, 형식·풀이 축 `{va['silhouette_format_5']}`",
        f"- **셀 분포:** 활성 셀 `{va['non_empty_cells']}/30`, 완전 공백 `{va['zero_cells']}/30`",
        "",
        "### A-1. 내용 군집(C0~C5) & 형식·풀이 군집(F0~F4) 정의",
        "",
        "| 내용 군집 | 프로파일 | 형식·풀이 군집 | 프로파일 |",
        "|---|---|---|---|",
    ]
    for i in range(6):
        c_str = f"**C{i}** | {va['content_clusters'][i]}"
        f_str = f"**F{i}** | {va['format_clusters'][i]}" if i < 5 else "- | -"
        lines.append(f"| {c_str} | {f_str} |")

    lines.extend([
        "",
        "### A-2. 전체 30셀 분포표 (빈도 내림차순)",
        "",
        "| 셀 | 내용 군집 | 형식·풀이 군집 | 전체 | 모고(250) | 2028(37) | 2028 Lift | 관측배점 평균 | 트랙 | 2028 예시문항 ID |",
        "|---|---|---|---:|---:|---:|---:|---:|---|---|",
    ])
    for c in va["all_cells_30"]:
        sc = f"{c['mean_obs_score']:.3f}" if c["mean_obs_score"] is not None else "-"
        kids = ", ".join(c["kice_ids"]) if c["kice_ids"] else "-"
        lines.append(
            f"| C{c['content_cluster']}×F{c['format_cluster']} | {c['content_desc']} | {c['format_desc']} | "
            f"{c['total']} | {c['mocks']} | {c['kice']} | {c['kice_lift']:+.3f} | {sc} | {c['track']} | {kids} |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 변이 B — 트랙 선분리 (`Track 1 무그림 50문항` vs `Track 2 그림포함 237문항`)",
        "",
        f"- **Track 1 (`fig_count == 0`):** `{vb['track1_n']}`문항 (`kice={vb['track1_kice_n']}`)",
        f"- **Track 2 (`fig_count > 0`):** `{vb['track2_n']}`문항 (`kice={vb['track2_kice_n']}`)",
        "",
        "### B-1. Track 1 전체 조합 테이블 (단원 × 표 × 실험설계 × 계산)",
        "",
        "| 단원 | 표 | 실험설계 | 정량계산 | 문항 수 | 2028 예시 | 관측배점 평균 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for h in vb["track1_hotspots"]:
        sc = f"{h['mean_obs_score']:.3f}" if h["mean_obs_score"] is not None else "-"
        lines.append(f"| {h['domain']} | {h['fmt_표']} | {h['exp']} | {h['calc']} | {h['count']} | {h['kice_cnt']} | {sc} |")

    lines.extend([
        "",
        f"### B-2. Track 1 관측 배점 상승 레버 (`2.5점 n={vb['track1_obs_hi_n']}` vs `1.5점 n={vb['track1_obs_lo_n']}`, Cohen's d 순)",
        "",
        "| 피처 | Cohen's d | 0~1 차이 | 2.5점 평균 | 1.5점 평균 |",
        "|---|---:|---:|---:|---:|",
    ])
    for l in vb["track1_score_levers_obs"]:
        lines.append(f"| `{l['feature']}` | {l['cohens_d']:+.3f} | {l['mm_diff']:+.3f} | {l['hi_25_mean']:.3f} | {l['lo_15_mean']:.3f} |")

    lines.extend([
        "",
        "### B-3. Track 2에서의 2028 vs 기존 모고 변화",
        "",
        "| 피처 | 0~1 차이 | 2028 평균 | 모고 평균 |",
        "|---|---:|---:|---:|",
    ])
    for s in vb["track2_kice_shifts"]:
        lines.append(f"| `{s['feature']}` | {s['mm_diff']:+.3f} | {s['kice_mean']:.3f} | {s['mocks_mean']:.3f} |")

    lines.extend([
        "",
        f"### B-4. Track 2 희소 블루오션 조합 (`n ≤ 1`, 총 {vb['track2_sparse_total']}개)",
        "",
        "| 단원 | 실험설계 | 정량계산 | 실생활맥락 | 기존 문항 수 |",
        "|---|---:|---:|---:|---:|",
    ])
    for sp in vb["track2_sparse_all"]:
        lines.append(f"| {sp['domain']} | {sp['exp']} | {sp['calc']} | {sp['realworld']} | {sp['count']} |")

    lines.extend([
        "",
        "---",
        "",
        "## 변이 C — `kice2028_37` 앵커 대조 ($\Delta v$) & 현실적 Max-Min 공백",
        "",
        "### C-1. 2028 예시문항 이동 벡터 ($\Delta v = v_{2028} - \\bar{v}_{NN3\\_mocks}$, 관측치 게이팅)",
        "",
        "| 피처 | 비교 표본 수 | 평균 변화량(0~1) | 상승 문항 | 하락 문항 |",
        "|---|---:|---:|---:|---:|",
    ])
    for d in vc["drift_summary"]:
        lines.append(f"| `{d['feature']}` | {d['n_compared']} | {d['mean_delta_01']:+.4f} | {d['pos_count']} | {d['neg_count']} |")

    lines.extend([
        "",
        "### C-2. 현실적 Max-Min 미개척 공백 Top 15 (Track 1 / Track 2 분리)",
        "",
        "#### Track 1 (무그림·생성기 친화 공백 Top 15)",
        "| 단원 | 형식 | ㄱㄴㄷ | 계산 | 실험 | 실생활 | 최소 공정거리 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    for g in vc["max_min_gaps_track1"]:
        lines.append(f"| {g['domain']} | {g['format']} | {g['bogi_gnd']} | {g['calc']} | {g['exp']} | {g['realworld']} | {g['min_fair_dist']:.3f} |")

    lines.extend([
        "",
        "#### Track 2 (그림·시각 포함 공백 Top 15)",
        "| 단원 | 형식 | ㄱㄴㄷ | 계산 | 실험 | 실생활 | 최소 공정거리 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    for g in vc["max_min_gaps_track2"]:
        lines.append(f"| {g['domain']} | {g['format']} | {g['bogi_gnd']} | {g['calc']} | {g['exp']} | {g['realworld']} | {g['min_fair_dist']:.3f} |")

    lines.extend([
        "",
        "### C-3. 전체 2028 예시 37문항별 최근접 기출 3개 매칭 (이질도 내림차순)",
        "",
        "| 2028 문항 ID | 단원 | 공정 거리 | 최근접 모고 Top 3 |",
        "|---|---|---:|---|",
    ])
    for fk in vc["all_kice_nn3"]:
        lines.append(f"| `{fk['kice_id']}` | {fk['domain']} | {fk['fair_dist_mean']:.3f} | {', '.join(fk['nn_ids'])} |")

    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main() -> None:
    with open(FV_PATH, "r", encoding="utf-8") as f:
        fv = json.load(f)
    fair_items = build_fair_features(fv["items"])

    res = {
        "meta": {"total_items": len(fair_items), "vector_dim": fv["vector_dim"], "phase": "phase_3_fair_reconciled"},
        "variation_a": run_variation_a(fair_items),
        "variation_b": run_variation_b(fair_items),
        "variation_c": run_variation_c(fair_items),
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    write_markdown_report(res)
    print(f"Wrote JSON -> {OUT_JSON}")
    print(f"Wrote MD   -> {OUT_MD}")

    print("=== VARIATION A (Fair 6x5 Orthogonal Matrix) ===")
    va = res["variation_a"]
    print(f"Silhouette -> Content(6): {va['silhouette_content_6']}, Format(5): {va['silhouette_format_5']}")
    print(f"Cells: {va['non_empty_cells']} non-empty / {va['zero_cells']} zero (total 30)")
    print("Top Hotspots:")
    for h in va["top_hotspots"][:5]:
        print(f"  [C{h['content_cluster']} x F{h['format_cluster']}] n={h['total']} (mocks={h['mocks']}, kice={h['kice']}, obs_score={h['mean_obs_score']}) | {h['track']} | {h['content_desc']} x {h['format_desc']}")
    print("2028 Emerging:")
    for e in va["emerging_2028"][:5]:
        print(f"  [C{e['content_cluster']} x F{e['format_cluster']}] kice={e['kice']}, mocks={e['mocks']}, lift={e['kice_lift']:+.3f} | {e['content_desc']} x {e['format_desc']}")
    print(f"Zero/One-item Gaps: {len(va['gaps'])} cells")
    for g in va["gaps"][:5]:
        print(f"  [C{g['content_cluster']} x F{g['format_cluster']}] n={g['total']} | {g['track']} | {g['content_desc']} x {g['format_desc']}")

    print("\n=== VARIATION B (Fair Track Pre-Split: has_fig == 0 vs 1) ===")
    vb = res["variation_b"]
    print(f"Track1(no fig): {vb['track1_n']} (kice={vb['track1_kice_n']}) | Track2(has fig): {vb['track2_n']} (kice={vb['track2_kice_n']})")
    print("Track 1 Hotspots:")
    for h in vb["track1_hotspots"]:
        print(f"  {h['domain']} tbl={h['fmt_표']} exp={h['exp']} calc={h['calc']} -> n={h['count']} (kice={h['kice_cnt']}, obs_score={h['mean_obs_score']})")
    print(f"Track 1 Observed Score Levers (2.5 n={vb['track1_obs_hi_n']} vs 1.5 n={vb['track1_obs_lo_n']}):")
    for l in vb["track1_score_levers_obs"][:5]:
        print(f"  {l['feature']:22s}: d={l['cohens_d']:+.3f} (mm_diff={l['mm_diff']:+.3f}, 2.5={l['hi_25_mean']}, 1.5={l['lo_15_mean']})")
    print("Track 2 KICE2028 Shifts:")
    for s in vb["track2_kice_shifts"][:5]:
        print(f"  {s['feature']:22s}: mm_diff={s['mm_diff']:+.3f} (kice={s['kice_mean']}, mocks={s['mocks_mean']})")

    print("\n=== VARIATION C (Fair KICE2028 Anchor Drift & Realistic Max-Min Gap) ===")
    vc = res["variation_c"]
    print("Top Drift (0~1 MinMax Delta, observed-gated):")
    for d in vc["drift_summary"][:8]:
        print(f"  {d['feature']:24s}: n={d['n_compared']:2d} mean_delta={d['mean_delta_01']:+.4f} (pos={d['pos_count']}, neg={d['neg_count']})")
    print("Furthest KICE2028 Items:")
    for fk in vc["furthest_kice_items"][:4]:
        print(f"  {fk['kice_id']} ({fk['domain']}) fair_dist={fk['fair_dist_mean']}")
    print("Top Realistic Max-Min Gaps:")
    for mg in vc["max_min_gaps_top12"][:6]:
        print(f"  {mg['domain']} | {mg['format']} | bogi={mg['bogi_gnd']} calc={mg['calc']} exp={mg['exp']} real={mg['realworld']} | min_dist={mg['min_fair_dist']} | {mg['track']}")


if __name__ == "__main__":
    main()
