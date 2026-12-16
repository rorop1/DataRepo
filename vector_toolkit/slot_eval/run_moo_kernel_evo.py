"""
5-Generation Multi-Objective Evolution (MOO) for Option A:
Continuous Kernel Field Ranking (Observed PosFit Bonus + Projected Cap & Calibration).

Zero-contamination: reads unified_v4_287.db and slot_clusters_v1.json strictly Read-Only.
Evaluates 5 objectives across Full-Pool (287 items, 125 queries) and
Leak-Free 5-Exam LOEO Unseen-Projected Simulation (125 queries):
  1. obs_pos_ndcg10   : Observed positional alignment NDCG@10
  2. crowd_safety     : G1 crowding-out resistance (Top-3 obs, SLOT_01 obs share, worst-case obs)
  3. dual_fit_ret     : Block A + Block BC dual_fit retention vs unconstrained baseline
  4. proj_purity      : Quality & non-zero utility of selected projected items
  5. loeo_unseen_rec10: 5-Exam LOEO recall@10 when held-out exam is masked as projected

Outputs:
  c:/Workspace/vector_toolkit/slot_eval/moo_kernel_evo_report.json
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression

TOOLKIT_DIR = Path(__file__).resolve().parents[1]
if str(TOOLKIT_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLKIT_DIR))

from v4_search import V4SearchEngine, _l2

OUT_REPORT = Path(__file__).resolve().parent / "moo_kernel_evo_report.json"

SLOT_IDS = [f"SLOT_{i:02d}" for i in range(1, 9)]
SLOT_TO_IDX = {s: i for i, s in enumerate(SLOT_IDS)}

OBJ_NAMES = [
    "obs_pos_ndcg10",
    "crowd_safety",
    "dual_fit_ret",
    "proj_purity",
    "loeo_unseen_rec10",
]
TOPSIS_WEIGHTS = np.array([0.24, 0.24, 0.16, 0.14, 0.22], dtype=np.float64)


@dataclass(frozen=True)
class KernelRankCfg:
    name: str
    gen: int
    w_pos: float = 0.0
    pos_gamma: float = 1.0
    max_proj_ratio: float = 1.0
    w_prob: float = 0.0
    min_proj_prob: float = 0.0
    min_obs_top: int = 0
    adaptive_cap: bool = False
    w_score_exact: float = 0.0
    proj_trust: float = 1.0
    alpha_a: float = 0.40

    def key(self) -> tuple[Any, ...]:
        return (
            round(self.w_pos, 4),
            round(self.pos_gamma, 3),
            round(self.max_proj_ratio, 3),
            round(self.w_prob, 4),
            round(self.min_proj_prob, 3),
            int(self.min_obs_top),
            bool(self.adaptive_cap),
            round(self.w_score_exact, 4),
            round(self.proj_trust, 4),
            round(self.alpha_a, 3),
        )


def build_dual_features(items: list[Any], dci_vocab: list[str]) -> np.ndarray:
    n = len(items)
    dci_idx = {d: i for i, d in enumerate(dci_vocab)}
    A_comp = np.zeros((n, len(dci_vocab) + 6 + 5), dtype=np.float64)
    B_mat = np.zeros((n, 8), dtype=np.float64)
    C_mat = np.zeros((n, 11), dtype=np.float64)
    extra = np.zeros((n, 3), dtype=np.float64)
    for i, it in enumerate(items):
        a_dci = np.zeros(len(dci_vocab), dtype=np.float64)
        if it.dci_primary in dci_idx:
            a_dci[dci_idx[it.dci_primary]] = 1.0
        a_dom = np.zeros(6, dtype=np.float64)
        if it.domain_num and 1 <= it.domain_num <= 6:
            a_dom[it.domain_num - 1] = 1.0
        a_disc = np.asarray(it.block_a[815:820], dtype=np.float64)
        A_comp[i] = _l2(np.concatenate([a_dci * 1.2, a_dom * 0.7, a_disc * 0.7]))
        B_mat[i] = _l2(it.block_b)
        C_mat[i] = _l2(it.block_c)
        extra[i] = [it.hops / 3.0, float(it.hidden_masking), float(it.cross_panel_link)]
    return np.hstack([A_comp * math.sqrt(0.40), B_mat * math.sqrt(0.20), C_mat * math.sqrt(0.40), extra * 0.5])


class BenchmarkEnv:
    """Precomputes Full-Pool (287) and 5-Exam LOEO query tensors for fast evaluation."""

    def __init__(self) -> None:
        self.engine = V4SearchEngine()
        sd = self.engine._require_slot_data()
        kf = sd["kernel_field_default"]
        self.sq = float(kf["sigma_q"])
        self.sp = float(kf["sigma_p"])
        self.ss = float(kf["sigma_s"])

        self.item_ids = list(self.engine.item_ids)
        self.id_to_idx = {iid: i for i, iid in enumerate(self.item_ids)}
        self.n_items = len(self.item_ids)
        self.slot_items = sd["items"]
        self.dci_vocab = list(sd["dci_vocab"])

        self.A_mat = np.vstack([self.engine._slot_a_compact[iid] for iid in self.item_ids])
        self.BC_mat = np.vstack([self.engine._slot_bc_compact[iid] for iid in self.item_ids])
        self.is_obs_full = np.array(
            [self.slot_items[iid]["slot_source"] == "observed" for iid in self.item_ids],
            dtype=bool,
        )
        self.scores = np.array(
            [
                float(self.engine.items[iid].score)
                if self.engine.items[iid].score is not None
                else -1.0
                for iid in self.item_ids
            ],
            dtype=np.float64,
        )
        self.datasets = [self.engine.items[iid].dataset for iid in self.item_ids]
        self.exams = [self.engine.items[iid].exam_id for iid in self.item_ids]
        self.dcis = [self.engine.items[iid].dci_primary for iid in self.item_ids]
        self.hops = np.array([int(self.engine.items[iid].hops) for iid in self.item_ids], dtype=int)

        self.obs_indices = np.where(self.is_obs_full)[0]
        self.obs_exams = sorted(set(self.exams[i] for i in self.obs_indices))
        assert len(self.obs_indices) == 125
        assert len(self.obs_exams) == 5

        # Full-pool probs_dual matrix (n_items, 8)
        self.probs_full = np.zeros((self.n_items, 8), dtype=np.float64)
        for i, iid in enumerate(self.item_ids):
            pd = self.slot_items[iid]["probs_dual"]
            for j, sid in enumerate(SLOT_IDS):
                self.probs_full[i, j] = float(pd.get(sid, 0.0))

        # Precompute 125 Full-Pool queries (corresponding to the 125 observed items' (q, score, page))
        self.full_queries: list[dict[str, Any]] = []
        for idx in self.obs_indices:
            iid = self.item_ids[idx]
            rec = self.slot_items[iid]
            q = int(rec["q_num"])
            sc = float(rec["score"])
            pg = int(rec["page"])
            qpack = self._precompute_query(
                obs_idx_pool=self.obs_indices,
                probs_mat=self.probs_full,
                target_q=q,
                target_score=sc,
                target_page=pg,
                true_idx=int(idx),
                true_slot=rec["slot_id"],
                exam_id=self.exams[idx],
            )
            self.full_queries.append(qpack)

        # Precompute 5-Exam LOEO queries (leak-free: hold out 1 exam = 25 items, mask as projected)
        all_items_list = [self.engine.items[iid] for iid in self.item_ids]
        Dual_all = build_dual_features(all_items_list, self.dci_vocab)
        y_all = np.array(
            [SLOT_TO_IDX[self.slot_items[iid]["slot_id"]] for iid in self.item_ids],
            dtype=int,
        )

        self.loeo_queries: list[dict[str, Any]] = []
        for held_exam in self.obs_exams:
            train_obs_idx = np.array(
                [i for i in self.obs_indices if self.exams[i] != held_exam], dtype=int
            )
            held_idx = np.array(
                [i for i in self.obs_indices if self.exams[i] == held_exam], dtype=int
            )
            assert len(train_obs_idx) == 100 and len(held_idx) == 25

            # Fit leak-free LogisticRegression on 100 training observed items
            clf = LogisticRegression(max_iter=800, C=0.8)
            clf.fit(Dual_all[train_obs_idx], y_all[train_obs_idx])
            probs_fold = clf.predict_proba(Dual_all)

            is_obs_fold = np.zeros(self.n_items, dtype=bool)
            is_obs_fold[train_obs_idx] = True

            for idx in held_idx:
                iid = self.item_ids[idx]
                rec = self.slot_items[iid]
                q = int(rec["q_num"])
                sc = float(rec["score"])
                # Infer typical page from train_obs_idx only (leak-free)
                same_q_pages = [
                    self.slot_items[self.item_ids[ti]]["page"]
                    for ti in train_obs_idx
                    if self.slot_items[self.item_ids[ti]]["q_num"] == q
                ]
                inferred_pg = int(round(float(np.mean(same_q_pages)))) if same_q_pages else max(1, min(6, int(math.ceil(q / 4.2))))
                qpack = self._precompute_query(
                    obs_idx_pool=train_obs_idx,
                    probs_mat=probs_fold,
                    target_q=q,
                    target_score=sc,
                    target_page=inferred_pg,
                    true_idx=int(idx),
                    true_slot=rec["slot_id"],
                    exam_id=held_exam,
                    is_obs_override=is_obs_fold,
                )
                self.loeo_queries.append(qpack)

        # Baseline mean dual_fit@10 for dual_fit_ret normalization (alpha_a=0.40, unconstrained)
        self.base_dual_fit_10 = self._compute_baseline_dual_fit()

    def _precompute_query(
        self,
        *,
        obs_idx_pool: np.ndarray,
        probs_mat: np.ndarray,
        target_q: int,
        target_score: float,
        target_page: int,
        true_idx: int,
        true_slot: str,
        exam_id: str,
        is_obs_override: np.ndarray | None = None,
    ) -> dict[str, Any]:
        tq_norm = (target_q - 1.0) / 24.0
        tp_norm = (target_page - 1.0) / 5.0
        ts_norm = (target_score - 1.5) / 1.0

        pos_fit_all = np.zeros(self.n_items, dtype=np.float64)
        weights = np.zeros(len(obs_idx_pool), dtype=np.float64)
        for k, idx in enumerate(obs_idx_pool):
            rec = self.slot_items[self.item_ids[idx]]
            dq = (((rec["q_num"] - 1.0) / 24.0) - tq_norm) / max(self.sq, 1e-4)
            dp = (((rec["page"] - 1.0) / 5.0) - tp_norm) / max(self.sp, 1e-4)
            ds = (((rec["score"] - 1.5) / 1.0) - ts_norm) / max(self.ss, 1e-4)
            w = math.exp(-0.5 * (dq * dq + dp * dp + ds * ds))
            weights[k] = w
            pos_fit_all[idx] = w

        w_sum = float(weights.sum())
        w_norm = (weights / w_sum) if w_sum > 1e-12 else np.ones_like(weights) / len(weights)

        target_a = _l2(w_norm @ self.A_mat[obs_idx_pool])
        target_bc = _l2(w_norm @ self.BC_mat[obs_idx_pool])

        a_fit = self.A_mat @ target_a
        bc_fit = self.BC_mat @ target_bc

        slot_acc = np.zeros(8, dtype=np.float64)
        for k, idx in enumerate(obs_idx_pool):
            sid = self.slot_items[self.item_ids[idx]]["slot_id"]
            slot_acc[SLOT_TO_IDX[sid]] += float(w_norm[k])
        nearest_slot_idx = int(np.argmax(slot_acc))

        is_obs = is_obs_override if is_obs_override is not None else self.is_obs_full
        score_match = np.abs(self.scores - target_score) < 1e-6

        # Ideal observed-only pos_fit DCG@10
        obs_pf_sorted = np.sort(pos_fit_all[is_obs])[::-1][:10]
        discounts = 1.0 / np.log2(np.arange(2, 12, dtype=np.float64))
        ideal_pos_dcg10 = float(np.sum(obs_pf_sorted * discounts))

        n_near_obs = int(np.sum(pos_fit_all[is_obs] >= 0.35))

        return {
            "target_q": target_q,
            "target_score": target_score,
            "target_page": target_page,
            "true_idx": true_idx,
            "true_slot": true_slot,
            "exam_id": exam_id,
            "nearest_slot_idx": nearest_slot_idx,
            "nearest_slot": SLOT_IDS[nearest_slot_idx],
            "is_obs": is_obs,
            "a_fit": a_fit,
            "bc_fit": bc_fit,
            "pos_fit": pos_fit_all,
            "prob_nearest": probs_mat[:, nearest_slot_idx],
            "score_match": score_match,
            "ideal_pos_dcg10": max(ideal_pos_dcg10, 1e-9),
            "n_near_obs": n_near_obs,
        }

    def _compute_baseline_dual_fit(self) -> float:
        vals = []
        for qp in self.full_queries:
            df = 0.40 * qp["a_fit"] + 0.60 * qp["bc_fit"]
            top10 = np.argsort(-df)[:10]
            vals.append(float(np.mean(df[top10])))
        return float(np.mean(vals))

    def rank_query(
        self,
        qp: dict[str, Any],
        cfg: KernelRankCfg,
        top_k: int = 10,
        mask: np.ndarray | None = None,
    ) -> np.ndarray:
        """Apply Option-A ranking policy and return top_k item indices."""
        is_obs = qp["is_obs"]
        dual_fit = cfg.alpha_a * qp["a_fit"] + (1.0 - cfg.alpha_a) * qp["bc_fit"]

        # Observed score
        pos_term = np.power(np.clip(qp["pos_fit"], 0.0, 1.0), cfg.pos_gamma)
        obs_score = dual_fit + cfg.w_pos * pos_term
        if cfg.w_score_exact > 0.0:
            obs_score = obs_score + np.where(qp["score_match"], cfg.w_score_exact, -0.5 * cfg.w_score_exact)

        # Projected score
        proj_score = cfg.proj_trust * dual_fit + cfg.w_prob * qp["prob_nearest"]

        scores = np.where(is_obs, obs_score, proj_score)

        # Eligible mask
        elig = np.ones(self.n_items, dtype=bool) if mask is None else mask.copy()
        if cfg.min_proj_prob > 0.0:
            elig &= is_obs | (qp["prob_nearest"] >= cfg.min_proj_prob)

        obs_cand = np.where(elig & is_obs)[0]
        proj_cand = np.where(elig & (~is_obs))[0]

        obs_sorted = obs_cand[np.argsort(-scores[obs_cand], kind="mergesort")]
        proj_sorted = proj_cand[np.argsort(-scores[proj_cand], kind="mergesort")]

        # Determine effective projected cap
        eff_ratio = cfg.max_proj_ratio
        if cfg.adaptive_cap:
            # If nearby observed items are scarce (< 6), relax projected cap by +0.20 (up to 0.70)
            if qp["n_near_obs"] < 6 or len(obs_sorted) < top_k:
                eff_ratio = min(0.70, eff_ratio + 0.20)
        max_proj = int(math.floor(top_k * eff_ratio + 1e-9))

        # Assemble top_k with optional Top-N observed anchor + projected cap
        selected: list[int] = []
        oi = 0
        pi = 0
        proj_used = 0

        # 1) Top-N observed anchor (if configured)
        anchor_n = min(cfg.min_obs_top, top_k, len(obs_sorted))
        for _ in range(anchor_n):
            selected.append(int(obs_sorted[oi]))
            oi += 1

        # 2) Merge remaining by score while respecting max_proj
        while len(selected) < top_k:
            has_o = oi < len(obs_sorted)
            has_p = (pi < len(proj_sorted)) and (proj_used < max_proj)
            if not has_o and not has_p:
                break
            if has_o and has_p:
                if scores[obs_sorted[oi]] >= scores[proj_sorted[pi]]:
                    selected.append(int(obs_sorted[oi]))
                    oi += 1
                else:
                    selected.append(int(proj_sorted[pi]))
                    pi += 1
                    proj_used += 1
            elif has_o:
                selected.append(int(obs_sorted[oi]))
                oi += 1
            else:
                selected.append(int(proj_sorted[pi]))
                pi += 1
                proj_used += 1

        # 3) Backfill if observed ran out (e.g., strict filter query)
        while len(selected) < top_k and pi < len(proj_sorted):
            selected.append(int(proj_sorted[pi]))
            pi += 1

        return np.array(selected, dtype=int)

    def evaluate(self, cfg: KernelRankCfg) -> dict[str, Any]:
        discounts = 1.0 / np.log2(np.arange(2, 12, dtype=np.float64))

        ndcg_list = []
        top3_obs_ge2 = 0
        slot01_obs_shares = []
        worst_obs_count = 10
        dual_fit_vals = []
        proj_ratios = []
        proj_qual_vals = []
        exact_pos_hits = []
        q1_proj_count = 0

        for qp in self.full_queries:
            top10 = self.rank_query(qp, cfg, top_k=10)
            is_o = qp["is_obs"][top10]
            n_obs = int(np.sum(is_o))
            n_proj = len(top10) - n_obs

            # 1) obs_pos_ndcg10
            dcg = float(np.sum((is_o.astype(np.float64) * qp["pos_fit"][top10]) * discounts[: len(top10)]))
            ndcg_list.append(dcg / qp["ideal_pos_dcg10"])

            # 2) crowd safety components
            if int(np.sum(is_o[:3])) >= 2:
                top3_obs_ge2 += 1
            if qp["nearest_slot"] == "SLOT_01":
                slot01_obs_shares.append(n_obs / 10.0)
            if n_obs < worst_obs_count:
                worst_obs_count = n_obs
            if qp["target_q"] == 1 and qp["target_score"] == 1.5:
                q1_proj_count = n_proj

            # 3) dual_fit retention (evaluated on canonical alpha_a=0.40 dual_fit for fair comparison)
            canon_df = 0.40 * qp["a_fit"][top10] + 0.60 * qp["bc_fit"][top10]
            dual_fit_vals.append(float(np.mean(canon_df)))

            # 4) projected purity
            proj_ratios.append(n_proj / 10.0)
            if n_proj > 0:
                p_idx = top10[~is_o]
                p_df = 0.40 * qp["a_fit"][p_idx] + 0.60 * qp["bc_fit"][p_idx]
                p_pr = qp["prob_nearest"][p_idx]
                proj_qual_vals.append(float(np.mean(0.50 * p_df + 0.50 * p_pr)))

            # Diagnostic: observed items with pos_fit >= 0.70 in top10
            exact_pos_hits.append(int(np.sum(is_o & (qp["pos_fit"][top10] >= 0.70))))

        obs_pos_ndcg10 = float(np.mean(ndcg_list))
        top3_obs_rate = top3_obs_ge2 / len(self.full_queries)
        slot01_obs_share = float(np.mean(slot01_obs_shares)) if slot01_obs_shares else 1.0
        crowd_safety = (
            0.40 * top3_obs_rate
            + 0.35 * min(1.0, slot01_obs_share / 0.60)
            + 0.25 * min(1.0, worst_obs_count / 5.0)
        )
        dual_fit_ret = float(np.mean(dual_fit_vals)) / self.base_dual_fit_10
        mean_proj_ratio = float(np.mean(proj_ratios))
        raw_proj_purity = float(np.mean(proj_qual_vals)) if proj_qual_vals else 0.0
        # Penalize if projected utility collapses below 15% average share
        proj_purity = raw_proj_purity * min(1.0, mean_proj_ratio / 0.15)

        # 5) 5-Exam LOEO Unseen-Projected Recall@10 & KICE Recall@10
        loeo_hits = 0
        loeo_mrr = 0.0
        kice_hits = 0
        kice_total = 0
        for qp in self.loeo_queries:
            top10 = self.rank_query(qp, cfg, top_k=10)
            matches = np.where(top10 == qp["true_idx"])[0]
            hit = len(matches) > 0
            if hit:
                loeo_hits += 1
                loeo_mrr += 1.0 / (int(matches[0]) + 1)
            if "예시문항" in qp["exam_id"]:
                kice_total += 1
                if hit:
                    kice_hits += 1

        loeo_unseen_rec10 = loeo_hits / len(self.loeo_queries)
        kice_unseen_rec10 = kice_hits / max(1, kice_total)
        loeo_unseen_mrr10 = loeo_mrr / len(self.loeo_queries)

        return {
            "name": cfg.name,
            "gen": cfg.gen,
            "cfg": asdict(cfg),
            "objectives": {
                "obs_pos_ndcg10": round(obs_pos_ndcg10, 5),
                "crowd_safety": round(crowd_safety, 5),
                "dual_fit_ret": round(dual_fit_ret, 5),
                "proj_purity": round(proj_purity, 5),
                "loeo_unseen_rec10": round(loeo_unseen_rec10, 5),
            },
            "diagnostics": {
                "top3_obs_rate": round(top3_obs_rate, 4),
                "slot01_obs_share": round(slot01_obs_share, 4),
                "worst_obs_count": int(worst_obs_count),
                "mean_proj_ratio": round(mean_proj_ratio, 4),
                "raw_proj_purity": round(raw_proj_purity, 4),
                "q1_15_proj_in_top10": int(q1_proj_count),
                "avg_high_posfit_obs_in_top10": round(float(np.mean(exact_pos_hits)), 3),
                "kice_unseen_rec10": round(kice_unseen_rec10, 4),
                "loeo_unseen_mrr10": round(loeo_unseen_mrr10, 4),
            },
        }


def compute_pareto_and_topsis(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mat = np.array([[r["objectives"][k] for k in OBJ_NAMES] for r in records], dtype=np.float64)
    n = len(records)

    # Pareto dominance
    is_pareto = np.ones(n, dtype=bool)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            if np.all(mat[j] >= mat[i] - 1e-12) and np.any(mat[j] > mat[i] + 1e-12):
                is_pareto[i] = False
                break

    # TOPSIS on min-max normalized objectives
    mn = mat.min(axis=0)
    mx = mat.max(axis=0)
    span = np.where((mx - mn) > 1e-9, mx - mn, 1.0)
    norm = (mat - mn) / span
    w_norm = norm * TOPSIS_WEIGHTS
    ideal_best = w_norm.max(axis=0)
    ideal_worst = w_norm.min(axis=0)
    d_best = np.linalg.norm(w_norm - ideal_best, axis=1)
    d_worst = np.linalg.norm(w_norm - ideal_worst, axis=1)
    topsis = d_worst / np.maximum(d_best + d_worst, 1e-12)

    for i, r in enumerate(records):
        r["is_pareto"] = bool(is_pareto[i])
        r["topsis"] = round(float(topsis[i]), 5)
    return records


def run_stress_tests(env: BenchmarkEnv, cfg: KernelRankCfg) -> dict[str, Any]:
    """Run targeted stress scenarios on a finalist config."""
    out: dict[str, Any] = {}

    # 1. Q01 1.5pt (worst G1 crowding-out zone)
    q1 = next(qp for qp in env.full_queries if qp["target_q"] == 1 and qp["target_score"] == 1.5)
    top10_q1 = env.rank_query(q1, cfg, top_k=10)
    out["q01_15"] = {
        "obs_count": int(np.sum(q1["is_obs"][top10_q1])),
        "proj_count": int(np.sum(~q1["is_obs"][top10_q1])),
        "top3_sources": ["obs" if q1["is_obs"][i] else "proj" for i in top10_q1[:3]],
        "top5_items": [
            {
                "item_id": env.item_ids[i],
                "dataset": env.datasets[i],
                "src": "obs" if q1["is_obs"][i] else "proj",
                "q_num": env.engine.items[env.item_ids[i]].q_num,
                "score": env.engine.items[env.item_ids[i]].score,
                "pos_fit": round(float(q1["pos_fit"][i]), 3) if q1["is_obs"][i] else None,
            }
            for i in top10_q1[:5]
        ],
    }

    # 2. Q24 2.5pt (killer zone)
    q24 = next(qp for qp in env.full_queries if qp["target_q"] == 24 and qp["target_score"] == 2.5)
    top10_q24 = env.rank_query(q24, cfg, top_k=10)
    out["q24_25"] = {
        "obs_count": int(np.sum(q24["is_obs"][top10_q24])),
        "proj_count": int(np.sum(~q24["is_obs"][top10_q24])),
        "top3_sources": ["obs" if q24["is_obs"][i] else "proj" for i in top10_q24[:3]],
    }

    # 3. Scarce filter test: Q14 2.0pt with min_hops >= 2 & specific DCI (DCI_08)
    q14 = next(qp for qp in env.full_queries if qp["target_q"] == 14 and qp["target_score"] == 2.0)
    mask_scarce = np.array([env.dcis[i] == "DCI_08" and env.hops[i] >= 2 for i in range(env.n_items)], dtype=bool)
    top10_scarce = env.rank_query(q14, cfg, top_k=10, mask=mask_scarce)
    out["scarce_filter_dci08_h2"] = {
        "total_returned": int(len(top10_scarce)),
        "obs_count": int(np.sum(q14["is_obs"][top10_scarce])),
        "proj_count": int(np.sum(~q14["is_obs"][top10_scarce])),
    }
    return out


def main() -> None:
    env = BenchmarkEnv()
    all_records: list[dict[str, Any]] = []
    seen_keys: set[tuple[Any, ...]] = set()
    gen_summaries: list[dict[str, Any]] = []

    def eval_batch(cfgs: list[KernelRankCfg], gen_num: int, desc: str) -> list[dict[str, Any]]:
        batch_recs: list[dict[str, Any]] = []
        for c in cfgs:
            k = c.key()
            if k in seen_keys:
                continue
            seen_keys.add(k)
            rec = env.evaluate(c)
            all_records.append(rec)
            batch_recs.append(rec)
        compute_pareto_and_topsis(all_records)
        gen_recs = [r for r in all_records if r["gen"] == gen_num]
        gen_recs_sorted = sorted(gen_recs, key=lambda r: -r["topsis"])
        best = gen_recs_sorted[0]
        gen_summaries.append(
            {
                "gen": gen_num,
                "description": desc,
                "evaluated_new": len(batch_recs),
                "pareto_count_in_gen": sum(1 for r in gen_recs if r["is_pareto"]),
                "best_name": best["name"],
                "best_topsis": best["topsis"],
                "best_objectives": best["objectives"],
                "best_diagnostics": best["diagnostics"],
                "best_cfg": best["cfg"],
            }
        )
        print(
            f"[Gen {gen_num}] {desc} | new={len(batch_recs):2d} | "
            f"best={best['name']} TOPSIS={best['topsis']:.4f} | "
            f"ndcg={best['objectives']['obs_pos_ndcg10']:.4f} "
            f"crowd={best['objectives']['crowd_safety']:.4f} "
            f"dfRet={best['objectives']['dual_fit_ret']:.4f} "
            f"pPur={best['objectives']['proj_purity']:.4f} "
            f"loeo={best['objectives']['loeo_unseen_rec10']:.4f} "
            f"(KICE={best['diagnostics']['kice_unseen_rec10']:.3f}, Q1_proj={best['diagnostics']['q1_15_proj_in_top10']})"
        )
        return gen_recs_sorted

    # ------------------------------------------------------------------
    # Gen 0: Baseline (Current v4_search.py)
    # ------------------------------------------------------------------
    eval_batch(
        [KernelRankCfg(name="G0_Baseline_Current", gen=0, w_pos=0.0, max_proj_ratio=1.0)],
        gen_num=0,
        desc="Baseline (unconstrained dual_fit)",
    )

    # ------------------------------------------------------------------
    # Gen 1: Linear PosFit Bonus x Hard Projected Cap (25 candidates)
    # ------------------------------------------------------------------
    g1_cfgs = []
    for wp in (0.05, 0.10, 0.15, 0.22, 0.30):
        for cap in (0.20, 0.30, 0.40, 0.50, 0.60):
            g1_cfgs.append(
                KernelRankCfg(
                    name=f"G1_wp{int(wp*100):02d}_cap{int(cap*100):02d}",
                    gen=1,
                    w_pos=wp,
                    max_proj_ratio=cap,
                )
            )
    g1_sorted = eval_batch(g1_cfgs, gen_num=1, desc="Linear PosFit Bonus x Hard Cap")
    g1_parents = [KernelRankCfg(**r["cfg"]) for r in g1_sorted[:5]]

    # ------------------------------------------------------------------
    # Gen 2: Non-linear PosFit (gamma) + Projected Slot-Prob Alignment & Gate
    # ------------------------------------------------------------------
    g2_cfgs = []
    idx_c = 0
    for p in g1_parents[:4]:
        for gamma in (0.7, 1.0, 1.5, 2.0):
            for w_prob in (0.0, 0.08, 0.16, 0.24):
                for min_pp in (0.0, 0.12):
                    if gamma == 1.0 and w_prob == 0.0 and min_pp == 0.0:
                        continue
                    # Keep search focused on promising combinations
                    if w_prob == 0.24 and min_pp == 0.12 and gamma == 0.7:
                        continue
                    idx_c += 1
                    g2_cfgs.append(
                        KernelRankCfg(
                            name=f"G2_{idx_c:02d}_g{int(gamma*10)}_pr{int(w_prob*100):02d}_m{int(min_pp*100):02d}",
                            gen=2,
                            w_pos=p.w_pos,
                            pos_gamma=gamma,
                            max_proj_ratio=p.max_proj_ratio,
                            w_prob=w_prob,
                            min_proj_prob=min_pp,
                        )
                    )
    # Prune duplicates & cap around ~48 diverse candidates
    g2_sorted = eval_batch(g2_cfgs[:56], gen_num=2, desc="Non-linear PosFit + Slot-Prob Alignment")
    g2_parents = [KernelRankCfg(**r["cfg"]) for r in g2_sorted[:5]]

    # ------------------------------------------------------------------
    # Gen 3: Top-N Observed Anchor + Adaptive Cap + Exact Score Bonus
    # ------------------------------------------------------------------
    g3_cfgs = []
    idx_c = 0
    for p in g2_parents[:4]:
        for anchor in (0, 1, 2):
            for adapt in (False, True):
                for w_sc in (0.0, 0.03, 0.06):
                    if anchor == 0 and not adapt and w_sc == 0.0:
                        continue
                    idx_c += 1
                    g3_cfgs.append(
                        KernelRankCfg(
                            name=f"G3_{idx_c:02d}_a{anchor}_ad{int(adapt)}_sc{int(w_sc*100):02d}",
                            gen=3,
                            w_pos=p.w_pos,
                            pos_gamma=p.pos_gamma,
                            max_proj_ratio=p.max_proj_ratio,
                            w_prob=p.w_prob,
                            min_proj_prob=p.min_proj_prob,
                            min_obs_top=anchor,
                            adaptive_cap=adapt,
                            w_score_exact=w_sc,
                        )
                    )
    g3_sorted = eval_batch(g3_cfgs[:56], gen_num=3, desc="Top-N Anchor + Adaptive Cap + Score Match")
    g3_parents = [KernelRankCfg(**r["cfg"]) for r in g3_sorted[:5]]

    # ------------------------------------------------------------------
    # Gen 4: Projected Trust Calibration + Alpha-A Co-Optimization + Crossover
    # ------------------------------------------------------------------
    g4_cfgs = []
    idx_c = 0
    for p in g3_parents[:4]:
        for trust in (0.92, 0.96, 1.00):
            for aa in (0.35, 0.40, 0.45):
                for cap_delta in (-0.10, 0.0, 0.10):
                    new_cap = round(min(0.60, max(0.20, p.max_proj_ratio + cap_delta)), 2)
                    if trust == 1.00 and aa == 0.40 and cap_delta == 0.0:
                        continue
                    idx_c += 1
                    g4_cfgs.append(
                        KernelRankCfg(
                            name=f"G4_{idx_c:02d}_tr{int(trust*100)}_aa{int(aa*100)}_c{int(new_cap*100)}",
                            gen=4,
                            w_pos=p.w_pos,
                            pos_gamma=p.pos_gamma,
                            max_proj_ratio=new_cap,
                            w_prob=p.w_prob,
                            min_proj_prob=p.min_proj_prob,
                            min_obs_top=p.min_obs_top,
                            adaptive_cap=p.adaptive_cap,
                            w_score_exact=p.w_score_exact,
                            proj_trust=trust,
                            alpha_a=aa,
                        )
                    )
    g4_sorted = eval_batch(g4_cfgs[:60], gen_num=4, desc="Proj-Trust Calibration + Alpha-A Co-Opt")
    g4_parents = [KernelRankCfg(**r["cfg"]) for r in g4_sorted[:5]]

    # ------------------------------------------------------------------
    # Gen 5: Fine-Grained Local Polish around Pareto Front
    # ------------------------------------------------------------------
    g5_cfgs = []
    idx_c = 0
    for p in g4_parents[:4]:
        for d_wp in (-0.03, 0.0, 0.03):
            for d_prob in (-0.04, 0.0, 0.04):
                for d_tr in (-0.02, 0.0, 0.02):
                    if d_wp == 0.0 and d_prob == 0.0 and d_tr == 0.0:
                        continue
                    idx_c += 1
                    g5_cfgs.append(
                        KernelRankCfg(
                            name=f"G5_{idx_c:02d}_polish",
                            gen=5,
                            w_pos=round(max(0.02, p.w_pos + d_wp), 3),
                            pos_gamma=p.pos_gamma,
                            max_proj_ratio=p.max_proj_ratio,
                            w_prob=round(max(0.0, p.w_prob + d_prob), 3),
                            min_proj_prob=p.min_proj_prob,
                            min_obs_top=p.min_obs_top,
                            adaptive_cap=p.adaptive_cap,
                            w_score_exact=p.w_score_exact,
                            proj_trust=round(min(1.02, max(0.86, p.proj_trust + d_tr)), 3),
                            alpha_a=p.alpha_a,
                        )
                    )
    eval_batch(g5_cfgs[:60], gen_num=5, desc="Fine-Grained Local Polish & Convergence")

    # Final global ranking across all generations
    compute_pareto_and_topsis(all_records)
    all_sorted = sorted(all_records, key=lambda r: -r["topsis"])
    pareto_all = [r for r in all_sorted if r["is_pareto"]]

    # Select 3 distinct finalist profiles from Pareto front
    champ_balanced = pareto_all[0]
    champ_obs_safe = max(
        pareto_all,
        key=lambda r: 0.45 * r["objectives"]["obs_pos_ndcg10"] + 0.45 * r["objectives"]["crowd_safety"] + 0.10 * r["objectives"]["dual_fit_ret"],
    )
    champ_discovery = max(
        pareto_all,
        key=lambda r: 0.50 * r["objectives"]["loeo_unseen_rec10"] + 0.25 * r["objectives"]["proj_purity"] + 0.25 * r["objectives"]["crowd_safety"],
    )

    stress_results = {
        "baseline": run_stress_tests(env, KernelRankCfg(**all_records[0]["cfg"])),
        "champion_balanced": run_stress_tests(env, KernelRankCfg(**champ_balanced["cfg"])),
        "champion_obs_safe": run_stress_tests(env, KernelRankCfg(**champ_obs_safe["cfg"])),
        "champion_discovery": run_stress_tests(env, KernelRankCfg(**champ_discovery["cfg"])),
    }

    report = {
        "total_evaluated": len(all_records),
        "total_pareto": len(pareto_all),
        "objectives": OBJ_NAMES,
        "topsis_weights": dict(zip(OBJ_NAMES, TOPSIS_WEIGHTS.tolist())),
        "generation_summaries": gen_summaries,
        "finalists": {
            "baseline": all_records[0],
            "champion_balanced": champ_balanced,
            "champion_obs_safe": champ_obs_safe,
            "champion_discovery": champ_discovery,
        },
        "stress_tests": stress_results,
        "top_15_overall": all_sorted[:15],
    }

    OUT_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved report -> {OUT_REPORT} (total={len(all_records)}, pareto={len(pareto_all)})")
    print("\n=== TOP 5 OVERALL ===")
    for rank, r in enumerate(all_sorted[:5], 1):
        o = r["objectives"]
        d = r["diagnostics"]
        print(
            f"#{rank} {r['name']} (Gen {r['gen']}, Pareto={r['is_pareto']}, TOPSIS={r['topsis']:.4f}) | "
            f"ndcg={o['obs_pos_ndcg10']:.4f} crowd={o['crowd_safety']:.4f} "
            f"dfRet={o['dual_fit_ret']:.4f} pPur={o['proj_purity']:.4f} "
            f"loeo={o['loeo_unseen_rec10']:.4f} | KICE={d['kice_unseen_rec10']:.3f} "
            f"S01_obs={d['slot01_obs_share']:.2f} Q1_proj={d['q1_15_proj_in_top10']}"
        )


if __name__ == "__main__":
    main()
