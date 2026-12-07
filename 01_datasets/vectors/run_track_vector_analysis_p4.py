"""Phase 4 Vector Analysis for Track 1-1 (No-Fig Hotspots), Track 1-2 (With-Fig Hotspots), and Track 2 (Blue-Ocean Strategy).

Reuses fair feature scaling and specs from run_extraction_variants_p3.py.
"""

import json
import math
from collections import Counter
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

from run_extraction_variants_p3 import (
    CONTENT_SPEC,
    DOMAIN_NAMES,
    FORMAT_SOLVING_SPEC,
    FV_PATH,
    INV_SQRT2,
    build_fair_features,
    mat,
)

OUT_JSON = r"c:\Data\01_datasets\vectors\track_vector_results.json"
OUT_MD = r"c:\Data\01_datasets\vectors\track_vector_report.md"


def best_kmeans(X: np.ndarray, k_range: range) -> tuple[KMeans, int, float]:
    """Select KMeans k maximizing silhouette score."""
    best_k, best_sil, best_km = None, -1.0, None
    for k in k_range:
        if k >= len(X):
            continue
        km = KMeans(n_clusters=k, random_state=42, n_init=30).fit(X)
        sil = float(silhouette_score(X, km.labels_))
        if sil > best_sil:
            best_k, best_sil, best_km = k, sil, km
    return best_km, int(best_k), round(best_sil, 4)


def summarize_cluster(sub: list[dict], full_cols: list[str]) -> dict:
    dom_c = Counter(int(it["f"]["domain_num"]) for it in sub)
    top_dom, top_cnt = dom_c.most_common(1)[0]
    disc_means = {d: float(np.mean([it["f"][f"disc_{d}"] for it in sub])) for d in ("물", "화", "생", "지")}
    top_disc = "/".join(
        f"{d}({v:.2f})" for d, v in sorted(disc_means.items(), key=lambda x: -x[1]) if v >= 0.25
    ) or "융합"

    feat_means = {c: round(float(np.mean([it["f"][c] for it in sub])), 3) for c in full_cols}
    active_tags = [
        c for c in (
            "fmt_표", "fmt_그래프", "is_multi_axis_graph", "fmt_모식도", "fmt_글", "fmt_대화",
            "mat_num_table", "mat_rel_graph", "is_bogi_gnd", "has_calculation",
            "is_multi_material", "is_experiment_design", "has_realworld_context",
        )
        if feat_means.get(c, 0.0) >= 0.45
    ]
    obs_sc = [it["f"]["score"] for it in sub if it["f"]["score_observed"] == 1]
    kice_ids = [it["id"] for it in sub if it["dataset"] == "kice2028_37"]
    mock_ids = [it["id"] for it in sub if it["dataset"] != "kice2028_37"]
    return {
        "n": len(sub),
        "mocks": len(mock_ids),
        "kice": len(kice_ids),
        "top_domain": f"D{top_dom}({DOMAIN_NAMES[top_dom]} {top_cnt}/{len(sub)})",
        "top_disc": top_disc,
        "legacy_15_rate": round(float(np.mean([it["f"]["is_legacy_15_continuous"] for it in sub])), 3),
        "mean_obs_score": round(float(np.mean(obs_sc)), 3) if obs_sc else None,
        "obs_score_n": len(obs_sc),
        "active_tags": active_tags,
        "kice_ids": kice_ids,
        "sample_mock_ids": mock_ids[:4],
        "feat_means": feat_means,
    }


def analyze_track_hotspots(
    items: list[dict],
    spec: list[tuple[str, float]],
    k_range: range,
    track_total_kice: int,
    track_total_mocks: int,
) -> dict:
    X = mat(items, spec)
    km, best_k, sil = best_kmeans(X, k_range)
    cols = [c for c, _ in spec]

    clusters = []
    for cid in range(best_k):
        idx = [i for i, lbl in enumerate(km.labels_) if int(lbl) == cid]
        sub = [items[i] for i in idx]
        # Nearest item to cluster centroid as medoid exemplar
        dists = np.linalg.norm(X[idx] - km.cluster_centers_[cid], axis=1)
        medoid_id = sub[int(np.argmin(dists))]["id"]
        info = summarize_cluster(sub, cols)
        kice_lift = (info["kice"] / max(1, track_total_kice)) - (info["mocks"] / max(1, track_total_mocks))
        info["cluster_id"] = cid
        info["kice_lift"] = round(float(kice_lift), 4)
        info["medoid_id"] = medoid_id
        clusters.append(info)

    clusters.sort(key=lambda x: (-x["n"], -x["kice"]))

    # Observed score centroid separation (2.5 vs 1.5)
    hi = [i for i, it in enumerate(items) if it["f"]["score_observed"] == 1 and it["f"]["score"] >= 2.5]
    lo = [i for i, it in enumerate(items) if it["f"]["score_observed"] == 1 and it["f"]["score"] <= 1.5]
    score_diff_top = []
    if len(hi) >= 3 and len(lo) >= 3:
        mu_hi = X[hi].mean(axis=0)
        mu_lo = X[lo].mean(axis=0)
        for col_idx, (c, w) in enumerate(spec):
            a = np.array([items[i]["f"][c] for i in hi], dtype=float)
            b = np.array([items[i]["f"][c] for i in lo], dtype=float)
            sd = math.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2.0)
            d = (a.mean() - b.mean()) / sd if sd > 1e-9 else 0.0
            score_diff_top.append({
                "feature": c,
                "weighted_delta": round(float(mu_hi[col_idx] - mu_lo[col_idx]), 4),
                "cohens_d": round(float(d), 3),
                "hi_25_mean": round(float(a.mean()), 3),
                "lo_15_mean": round(float(b.mean()), 3),
            })
        score_diff_top.sort(key=lambda x: -abs(x["cohens_d"]))

    return {
        "n": len(items),
        "kice_n": track_total_kice,
        "mocks_n": track_total_mocks,
        "best_k": best_k,
        "silhouette": sil,
        "clusters": clusters,
        "obs_hi_25_n": len(hi),
        "obs_lo_15_n": len(lo),
        "score_separation": score_diff_top[:10],
    }


def analyze_blue_ocean(fair_items: list[dict]) -> dict:
    # Unified space for Track 2 Blue-Ocean strategy
    space_spec = CONTENT_SPEC + FORMAT_SOLVING_SPEC + [("text_char_len_mm", 1.0)]
    X_all = mat(fair_items, space_spec)
    kice_idx = [i for i, it in enumerate(fair_items) if it["dataset"] == "kice2028_37"]
    mock_idx = [i for i, it in enumerate(fair_items) if it["dataset"] != "kice2028_37"]

    X_kice = X_all[kice_idx]
    X_mocks = X_all[mock_idx]

    # 1. Global 2028 trend direction vector
    trend_vec = X_kice.mean(axis=0) - X_mocks.mean(axis=0)
    trend_norm = float(np.linalg.norm(trend_vec)) or 1.0
    trend_unit = trend_vec / trend_norm

    top_trend_axes = sorted(
        [
            {"feature": c, "weighted_shift": round(float(trend_vec[i]), 4)}
            for i, (c, _) in enumerate(space_spec)
        ],
        key=lambda x: -abs(x["weighted_shift"]),
    )[:12]

    # 2. Realistic prototype search scored by (a) min_dist to existing items, (b) trend_alignment, (c) kice_nn_dist
    gap_spec = CONTENT_SPEC[:6] + FORMAT_SOLVING_SPEC
    X_exist = mat(fair_items, gap_spec)
    X_kice_gap = X_exist[kice_idx]
    # Project trend_vec onto gap_spec indices
    gap_trend = np.concatenate([trend_vec[:6], trend_vec[len(CONTENT_SPEC):len(CONTENT_SPEC) + len(FORMAT_SOLVING_SPEC)]])
    gap_trend_unit = gap_trend / (float(np.linalg.norm(gap_trend)) or 1.0)
    mean_exist = X_exist.mean(axis=0)

    candidates = []
    for dom in range(1, 7):
        dom_vec = [INV_SQRT2 if i == dom else 0.0 for i in range(1, 7)]
        for fmt_type in ("표", "글", "그래프_단일", "그래프_다축", "모식도"):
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
                            elif fmt_type == "글":
                                fs_map["fmt_글"] = 1.0
                            elif fmt_type == "그래프_단일":
                                fs_map["fmt_그래프"] = 1.0
                                fs_map["mat_rel_graph"] = 1.0
                            elif fmt_type == "그래프_다축":
                                fs_map["fmt_그래프"] = 1.0
                                fs_map["is_multi_axis_graph"] = 1.0
                                fs_map["mat_rel_graph"] = 1.0
                            elif fmt_type == "모식도":
                                fs_map["fmt_모식도"] = 1.0
                            fs_map["is_bogi_gnd"] = float(bogi)
                            fs_map["has_calculation"] = float(calc)
                            fs_map["is_multi_material"] = 1.0 if (calc + exp >= 2) else 0.0
                            fs_map["is_experiment_design"] = float(exp)
                            fs_map["has_realworld_context"] = float(real)
                            fs_vec = [fs_map[k] * w for k, w in FORMAT_SOLVING_SPEC]
                            vec = np.array(dom_vec + fs_vec, dtype=float)

                            min_dist = float(np.linalg.norm(X_exist - vec, axis=1).min())
                            kice_min_dist = float(np.linalg.norm(X_kice_gap - vec, axis=1).min())
                            delta_from_mean = vec - mean_exist
                            trend_cos = float(
                                np.dot(delta_from_mean, gap_trend_unit)
                                / (float(np.linalg.norm(delta_from_mean)) or 1.0)
                            )
                            # Blue-ocean score: reward emptiness (min_dist) + 2028 alignment (trend_cos)
                            bo_score = min_dist + 0.6 * trend_cos
                            candidates.append({
                                "domain": f"D{dom}({DOMAIN_NAMES[dom]})",
                                "fmt": fmt_type,
                                "track": "Track1-1(그림X)" if fmt_type in ("표", "글") else "Track1-2(그림O)",
                                "bogi": bogi,
                                "calc": calc,
                                "exp": exp,
                                "realworld": real,
                                "min_dist": round(min_dist, 4),
                                "kice_min_dist": round(kice_min_dist, 4),
                                "trend_cos": round(trend_cos, 4),
                                "blue_ocean_score": round(bo_score, 4),
                            })

    candidates.sort(key=lambda x: (-x["blue_ocean_score"], -x["min_dist"]))

    # 3. Existing 2028 Frontier items furthest from all 250 mocks
    kice_frontiers = []
    for ki in kice_idx:
        dists = np.linalg.norm(X_mocks - X_all[ki], axis=1)
        nn3 = np.sort(dists)[:3]
        nn3_ids = [fair_items[mock_idx[j]]["id"] for j in np.argsort(dists)[:3]]
        it = fair_items[ki]
        kice_frontiers.append({
            "id": it["id"],
            "domain": DOMAIN_NAMES[int(it["f"]["domain_num"])],
            "has_fig": it["f"]["has_fig"],
            "nn3_mock_dist": round(float(nn3.mean()), 4),
            "nn3_mock_ids": nn3_ids,
        })
    kice_frontiers.sort(key=lambda x: -x["nn3_mock_dist"])

    return {
        "trend_norm": round(trend_norm, 4),
        "top_trend_axes": top_trend_axes,
        "blue_ocean_track1_1_top10": [c for c in candidates if c["track"] == "Track1-1(그림X)"][:10],
        "blue_ocean_track1_2_top12": [c for c in candidates if c["track"] == "Track1-2(그림O)"][:12],
        "kice_frontiers_top10": kice_frontiers[:10],
    }


def write_md(res: dict) -> None:
    t11 = res["track1_1"]
    t12 = res["track1_2"]
    t2 = res["track2_blue_ocean"]
    lines = [
        "# Track 1-1 · Track 1-2 · Track 2 전용 벡터 분석 결과",
        "",
        "## Track 1-1: 그림 없는 문항의 Hotspot (`fig_count == 0`, n=50)",
        f"- **최적 군집 수:** `k={t11['best_k']}` (Silhouette=`{t11['silhouette']}`), `2028={t11['kice_n']}` / `모고={t11['mocks_n']}`",
        "",
        "| 군집 | 문항 수 (모고/2028) | 2028 Lift | 대표 단원 · 교과 | 핵심 형식·풀이 태그 | 관측배점 평균 | 대표 문항(Medoid) |",
        "|---|---:|---:|---|---|---:|---|",
    ]
    for c in t11["clusters"]:
        sc = f"{c['mean_obs_score']:.3f}" if c["mean_obs_score"] is not None else "-"
        lines.append(
            f"| C{c['cluster_id']} | {c['n']} ({c['mocks']}/{c['kice']}) | {c['kice_lift']:+.3f} | "
            f"{c['top_domain']} · {c['top_disc']} | {', '.join(c['active_tags']) or '기본형'} | {sc} | `{c['medoid_id']}` |"
        )
    lines.extend([
        "",
        f"### Track 1-1 고배점(`2.5점 n={t11['obs_hi_25_n']}` vs `1.5점 n={t11['obs_lo_15_n']}`) 벡터 분리 상위",
        "| 피처 | Cohen's d | 2.5점 평균 | 1.5점 평균 |",
        "|---|---:|---:|---:|",
    ])
    for s in t11["score_separation"]:
        lines.append(f"| `{s['feature']}` | {s['cohens_d']:+.3f} | {s['hi_25_mean']:.3f} | {s['lo_15_mean']:.3f} |")

    lines.extend([
        "",
        "---",
        "",
        "## Track 1-2: 그림 있는 문항의 Hotspot (`fig_count > 0`, n=237)",
        f"- **최적 군집 수:** `k={t12['best_k']}` (Silhouette=`{t12['silhouette']}`), `2028={t12['kice_n']}` / `모고={t12['mocks_n']}`",
        "",
        "| 군집 | 문항 수 (모고/2028) | 2028 Lift | 대표 단원 · 교과 | 핵심 형식·풀이 태그 | 관측배점 평균 | 대표 문항(Medoid) |",
        "|---|---:|---:|---|---|---:|---|",
    ])
    for c in t12["clusters"]:
        sc = f"{c['mean_obs_score']:.3f}" if c["mean_obs_score"] is not None else "-"
        lines.append(
            f"| C{c['cluster_id']} | {c['n']} ({c['mocks']}/{c['kice']}) | {c['kice_lift']:+.3f} | "
            f"{c['top_domain']} · {c['top_disc']} | {', '.join(c['active_tags']) or '기본형'} | {sc} | `{c['medoid_id']}` |"
        )
    lines.extend([
        "",
        f"### Track 1-2 고배점(`2.5점 n={t12['obs_hi_25_n']}` vs `1.5점 n={t12['obs_lo_15_n']}`) 벡터 분리 상위",
        "| 피처 | Cohen's d | 2.5점 평균 | 1.5점 평균 |",
        "|---|---:|---:|---:|",
    ])
    for s in t12["score_separation"]:
        lines.append(f"| `{s['feature']}` | {s['cohens_d']:+.3f} | {s['hi_25_mean']:.3f} | {s['lo_15_mean']:.3f} |")

    lines.extend([
        "",
        "---",
        "",
        "## Track 2: 블루오션 전략 (2028 벡터 외삽 × 공간 공백 점수)",
        f"- **전체 2028 이동 벡터 크기:** `{t2['trend_norm']}`",
        "",
        "### 2-1. 2028 거시 이동 벡터 상위 축 (`weighted_shift`)",
        "| 피처 | 가중 이동량 |",
        "|---|---:|",
    ])
    for a in t2["top_trend_axes"]:
        lines.append(f"| `{a['feature']}` | {a['weighted_shift']:+.4f} |")

    lines.extend([
        "",
        "### 2-2. 블루오션 전략 Top 12 (그림 포함 Track 1-2 기준, `blue_ocean_score = min_dist + 0.6 * trend_cos`)",
        "| 단원 | 형식 | ㄱㄴㄷ | 계산 | 실험 | 실생활 | 공백거리(`min_dist`) | 2028정합(`trend_cos`) | 블루오션 점수 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for c in t2["blue_ocean_track1_2_top12"]:
        lines.append(
            f"| {c['domain']} | {c['fmt']} | {c['bogi']} | {c['calc']} | {c['exp']} | {c['realworld']} | "
            f"{c['min_dist']:.3f} | {c['trend_cos']:+.3f} | **{c['blue_ocean_score']:.3f}** |"
        )

    lines.extend([
        "",
        "### 2-3. 블루오션 전략 Top 10 (무그림 Track 1-1 기준)",
        "| 단원 | 형식 | ㄱㄴㄷ | 계산 | 실험 | 실생활 | 공백거리(`min_dist`) | 2028정합(`trend_cos`) | 블루오션 점수 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for c in t2["blue_ocean_track1_1_top10"]:
        lines.append(
            f"| {c['domain']} | {c['fmt']} | {c['bogi']} | {c['calc']} | {c['exp']} | {c['realworld']} | "
            f"{c['min_dist']:.3f} | {c['trend_cos']:+.3f} | **{c['blue_ocean_score']:.3f}** |"
        )

    lines.extend([
        "",
        "### 2-4. 기존 모고 대비 최원거리 2028 선도 문항 Top 10 (`nn3_mock_dist`)",
        "| 2028 문항 ID | 단원 | 그림 | 모고 NN3 거리 | 최근접 모고 3개 |",
        "|---|---|---:|---:|---|",
    ])
    for f in t2["kice_frontiers_top10"]:
        lines.append(
            f"| `{f['id']}` | {f['domain']} | {f['has_fig']} | {f['nn3_mock_dist']:.3f} | {', '.join(f['nn3_mock_ids'])} |"
        )

    with open(OUT_MD, "w", encoding="utf-8") as fp:
        fp.write("\n".join(lines) + "\n")


def main() -> None:
    with open(FV_PATH, "r", encoding="utf-8") as f:
        fv = json.load(f)
    fair_items = build_fair_features(fv["items"])

    t11_items = [it for it in fair_items if it["f"]["has_fig"] == 0]
    t12_items = [it for it in fair_items if it["f"]["has_fig"] == 1]

    # Track 1-1 spec excludes figure-only columns
    t11_fmt_spec = [
        (c, w)
        for c, w in FORMAT_SOLVING_SPEC
        if c not in ("fmt_그래프", "is_multi_axis_graph", "fmt_모식도")
    ] + [("text_char_len_mm", 1.0)]
    t11_spec = CONTENT_SPEC + t11_fmt_spec

    # Track 1-2 spec uses full content + format/solving + normalized fig_count
    max_fig = max(float(it["f"]["fig_count"]) for it in t12_items)
    for it in t12_items:
        it["f"]["fig_count_mm"] = (float(it["f"]["fig_count"]) - 1.0) / max(1.0, max_fig - 1.0)
    t12_spec = CONTENT_SPEC + FORMAT_SOLVING_SPEC + [("fig_count_mm", 1.0), ("text_char_len_mm", 1.0)]

    t11_res = analyze_track_hotspots(
        t11_items,
        t11_spec,
        range(4, 9),
        sum(1 for x in t11_items if x["dataset"] == "kice2028_37"),
        sum(1 for x in t11_items if x["dataset"] != "kice2028_37"),
    )
    t12_res = analyze_track_hotspots(
        t12_items,
        t12_spec,
        range(6, 13),
        sum(1 for x in t12_items if x["dataset"] == "kice2028_37"),
        sum(1 for x in t12_items if x["dataset"] != "kice2028_37"),
    )
    t2_res = analyze_blue_ocean(fair_items)

    res = {"track1_1": t11_res, "track1_2": t12_res, "track2_blue_ocean": t2_res}
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    write_md(res)
    print(f"Wrote {OUT_JSON} and {OUT_MD}")
    print(f"Track 1-1: n={t11_res['n']}, k={t11_res['best_k']}, sil={t11_res['silhouette']}")
    print(f"Track 1-2: n={t12_res['n']}, k={t12_res['best_k']}, sil={t12_res['silhouette']}")
    print(f"Track 2  : trend_norm={t2_res['trend_norm']}, top1_bo={t2_res['blue_ocean_track1_2_top12'][0]['domain']} {t2_res['blue_ocean_track1_2_top12'][0]['fmt']} score={t2_res['blue_ocean_track1_2_top12'][0]['blue_ocean_score']}")


if __name__ == "__main__":
    main()
