# Spec: Curriculum & Item-Archetype Trend Analysis Pipeline — V1

## Objective

Build a reproducible two-stage analysis pipeline that combines three read-only ground-truth sources:
1. `C:\Data\02_curriculum\standards\standards_enriched.json` (31 official 2022 curriculum standards with `core_indicators`, `ring_concepts`, `generation_scope`, and `audit_guards`)
2. `C:\Data\01_datasets\vectors\v2\unified_v2_287.db` (v2 67D fair vectors: 42D Block A + 11D Block B + 14D Block C + format/solving metadata across 287 items; all items unified to single primary standard)
3. Full item texts (`questions.question_json` inside `unified_v2_287.db`)

The pipeline produces machine-readable profiles and human-reviewable overview reports to power the downstream **2-stage item generation workflow**:
- **Stage A (Blueprint Sampling/Design):** Sample/design an item specification from a target standard's profile + compatible cross-standard archetype cluster without mode-collapsing onto existing mock items.
- **Stage B (Reference Retrieval & Generation):** Feed the sampled spec into `search_by_spec` (`unified_v2_287.db`) to retrieve 2–3 reference items and pass compact, grounded design rules to the generator.

### Core Deliverables
1. **1st Priority — Per-Standard Trend Profiles (`standard_profiles.json`):** 31 structured profiles covering deterministic stats across configurable `kice / g2 / g1` tier weight presets + 6 LLM-synthesized grounded design axes (materials/format, discrimination/masking, bogi role split, curriculum coverage gaps & forbidden-depth boundaries, distractor mechanisms, and anti-collapse generation headroom with `--headroom-mode conservative|aggressive` switch).
2. **2nd Priority — Cross-Standard Archetype Cluster Map (`cluster_map.json`):** Deterministic Block B+C (`30:70`, content-agnostic) clustering across all 287 items, producing 8–14 reusable CSAT item archetypes with centroids, exemplar item IDs, tier breakdowns, and borrowing rules.
3. **Human Review Overview (`trend_overview.md` + `standards_md/<std_id>.md`):** Overview-first Markdown report featuring a 6-domain × cluster matrix, 31-standard one-line summary table, outlier/risk highlights (zero/low evidence, KICE-vs-Mock divergence, forbidden-depth proximity), and drill-down links to individual standard files.

---

## Tech Stack

- **Language:** Python 3.12 (existing workspace environment)
- **Deterministic Stats & Clustering:** `sqlite3` (stdlib, read-only URI mode), `numpy 2.3.5`, `scipy 1.18.1`, `scikit-learn 1.9.1`
- **Qualitative Synthesis (Stage 2):** `barelm` (warm `agy acp` server, `ask_json` + strict schema/grounding validator, `concurrency=4`)
- **Testing:** `pytest 9.2.0`

---

## Commands

```powershell
# 1. Run unit & schema tests
pytest C:\Data\01_datasets\trends\tests -v

# 2. Stage 1 (Deterministic — fast, zero LLM calls):
#    Computes exam-tier stratified stats across all presets + Block B+C clustering
python C:\Data\01_datasets\trends\src\compute_stats_and_clusters.py `
  --db C:\Data\01_datasets\vectors\v2\unified_v2_287.db `
  --standards C:\Data\02_curriculum\standards\standards_enriched.json `
  --out-dir C:\Data\01_datasets\trends\outputs

# 3. Stage 2a (Pilot — 4 representative standards via BareLM; run AFTER Stage 1 cluster review)
python C:\Data\01_datasets\trends\src\synthesize_profiles.py `
  --mode pilot `
  --standards 10통과1-02-03,10통과2-03-01,10통과2-03-02,10통과2-03-03 `
  --headroom-mode conservative `
  --concurrency 4

# 4. Stage 2b (Full batch — all 31 standards + cluster labels via BareLM)
python C:\Data\01_datasets\trends\src\synthesize_profiles.py `
  --mode full `
  --headroom-mode conservative `
  --concurrency 4

# 5. Render overview-first human review Markdown + 31 drill-down files
python C:\Data\01_datasets\trends\src\render_overview_md.py `
  --outputs-dir C:\Data\01_datasets\trends\outputs
```

---

## Project Structure

```text
C:\Data\
├── SPEC.md                                           # This specification (V1)
├── docs\intent\curriculum-trend-analysis.md          # Confirmed Statement of Intent
└── 01_datasets\trends\                               # Isolated workspace for trend analysis
    ├── src\
    │   ├── tier_presets.py                           # Exam-tier classifier (kice/g2/g1) & EXAM_TIER_PRESETS
    │   ├── compute_stats_and_clusters.py             # Stage 1: deterministic stats + Block B+C clustering
    │   ├── synthesize_profiles.py                    # Stage 2: BareLM pilot/batch synthesis + grounding validator
    │   └── render_overview_md.py                     # Stage 3: overview-first MD + 31 drill-down MDs
    ├── tests\
    │   ├── test_tier_presets.py                      # Tier classification & preset weighting tests
    │   ├── test_stats_and_clusters.py                # Clustering determinism, bounds & schema tests
    │   └── test_profile_schema.py                    # JSON schema & item-ID grounding validation tests
    └── outputs\
        ├── deterministic_stats.json                  # Stage 1 output: 31 standards × all tier presets
        ├── cluster_map.json                          # Stage 1+2 output: Block B+C archetype clusters
        ├── pilot_profiles.json                       # Stage 2a output: 4 pilot standards for human check
        ├── standard_profiles.json                    # Stage 2b output: all 31 standard profiles
        ├── trend_overview.md                         # Overview-first human review report
        └── standards_md\                             # 31 drill-down Markdown files (<std_id>.md)
```

---

## Data Contracts & Key Design Details

### 1. Exam-Tier Classification & `EXAM_TIER_PRESETS` (`tier_presets.py`)
Derived deterministically from `questions.dataset` and `questions.sub_source` (without altering `unified_v2_287.db`):
- `kice`: `dataset == "kice2028_37"` (37 items: `draft_12` + `exam_25_only` + `exam_25_with_guide`)
- `g2`: `"고2" in sub_source` (100 items: 4 full-range 25-item exams)
- `g1`: `"고1" in sub_source` (150 items: 6 Integrated Science 1 exams)

Configurable presets (mirroring `PRESETS` in `build_fair_vectors_and_db_v2.py`):
```python
EXAM_TIER_PRESETS: dict[str, dict[str, float]] = {
    "kice_anchor":     {"kice": 3.0, "g2": 1.5, "g1": 0.5},  # default
    "fullrange_focus": {"kice": 2.0, "g2": 1.0, "g1": 0.0},  # excludes g1
    "kice_only":       {"kice": 1.0, "g2": 0.0, "g1": 0.0},  # KICE 37 only
    "equal":           {"kice": 1.0, "g2": 1.0, "g1": 1.0},  # raw unweighted
}
```
Every deterministic distribution in `deterministic_stats.json` and `standard_profiles.json` is precomputed for all 4 presets (with `kice_anchor` as the default view), and callers can also recompute custom weights via `tier_presets.py`.

### 2. Sparsity, Co-Primary (Option B-2), & Coverage Flags (Simple Raw Counts — No 4-Tier Grading)
Every standard uses **Option B-2 full-inclusion co-primary accounting** from `questions.standard_ids_json` (all 35 co-primary items are included at weight `1.0` in each of their primary standards, while solo vs. fused items are tracked separately) plus secondary co-occurrence counts (`questions.secondary_standard_ids_json`):
- `counts`: `{primary_total, primary_solo, primary_fused, primary_kice, primary_g2, primary_g1, primary_fused_kice, primary_fused_g2, primary_fused_g1, secondary_total, secondary_kice, secondary_g2, secondary_g1}`
- `solo_primary_item_ids`, `fused_primary_item_ids`, `co_primary_partners` (in Stage 2 prompts, solo items and co-primary fused items are rendered in separate `[4-A]` / `[4-B]` sections)
- `is_sparse`: `primary_total <= 3` (flags low-N standards such as `10통과2-03-03`, `10통과2-03-04`)
- `has_kice`: `primary_kice > 0`

### 3. Block B+C Cross-Standard Clustering (`cluster_map.json`)
- **Feature vector:** `combine_bc(block_b, block_c, weights=(0.30, 0.70))` (25D, L2-normalized), matching the `cross_unit_structure` preset in `SPEC_v2.md`.
- **Stage 1 Inspection Gate:** Stage 1 compares Candidate A (pure unsupervised `AgglomerativeClustering` on Block B+C, `k ∈ [8, 14]`, with/without max-cluster-share cap) vs. Candidate B (2-tier: `primary_pattern_4way` split first, then Block B+C sub-clustering) and outputs diagnostic cluster tables for human selection before Stage 2 runs.
- **Per-cluster fields:** `cluster_id`, `label_ko` (Stage 2), `size`, `tier_counts` (`kice/g2/g1`), `centroid_b`, `centroid_c`, `signature_features` (top Block B & C dims), `dominant_patterns`, `puzzle_tier_dist`, `domain_spread`, `exemplar_ids` (up to 3, KICE prioritized), `borrowing_notes` (Stage 2: when it fits vs. when it should not be borrowed).

### 4. Per-Standard Profile Schema (`standard_profiles.json`)
Each of the 31 records contains:
- **Deterministic Layer:** `standard_id`, `subject`, `domain_num`, `domain_name`, `counts`, `is_sparse`, `has_kice`, `stats_by_preset` (weighted distributions of `primary_pattern_4way`, `puzzle_tier`, `masking_mode`, `reasoning_hops`, `materials`, `secondary_cooccurrence`, `observed_clusters`), `kice_vs_mock_divergence` (numeric delta & flag when KICE and Mock patterns/hops/tiers diverge).
- **Grounded Qualitative Layer (6 Axes, Stage 2 via `BareLM`):**
  - **Item input policy (Qualitative):** Include ALL `kice` + ALL `g2` items for the standard, plus 1 representative `g1` item per distinct `cluster_id` observed in `g1` (keeps max prompt input around 10–12 items even for 20+ item Integrated Science 1 standards).
  1. `material_format_patterns`: recurring visual/text combos + external/real-world physical quantities introduced (`evidence_ids` required)
  2. `discrimination_and_masking`: how 2–2.5pt items create difficulty/masking + explicit KICE vs. Mock style contrast (`evidence_ids` required)
  3. `bogi_role_distribution`: typical ㄱ/ㄴ/ㄷ role split (concept vs. data reading vs. reverse-inference)
  4. `curriculum_gap_and_boundaries`: mapping of each `core_proposition` in `standards_enriched.json` to `tested` (`evidence_ids`) vs. `untested_gap`, plus observed proximity to `audit_guards.forbidden_depth`
  5. `distractor_mechanisms`: concrete false-statement construction patterns (`pattern`, `example_summary`, `evidence_ids`)
  6. `generation_headroom`: controlled by `--headroom-mode` (`conservative` default: untested `standards_enriched` propositions + existing observed/adjacent cluster combinations; `aggressive` optional switch: cross-unit killer cluster borrowing + novel real-world/public-data material ideas), plus `compatible_borrow_clusters` and `incompatible_clusters`.
- **Downstream Blueprint Hooks:**
  - `blueprint_sampling_hints`: valid parameter ranges (`patterns`, `hops`, `puzzle_tiers`, `preferred_clusters`, `compatible_borrow_clusters`) directly usable to construct `search_by_spec` queries.
  - `blueprint_prompt_card`: compact Korean summary (≤350 tokens) for direct generator prompt injection.

---

## Code Style

- Match `C:\Data\01_datasets\vectors\v2\build_fair_vectors_and_db_v2.py`: `from __future__ import annotations`, full type hints, `pathlib.Path`, deterministic JSON output (`ensure_ascii=False, indent=2`), read-only SQLite URI connections (`file:{path}?mode=ro`).
- **Language Policy:** Default Korean, allow English (기본 한국어로 작성하되, 기술 용어·식별자·코드명·스키마 키·필요 시 영어 표현 허용).
- Every LLM-generated claim that references historical items MUST pass a deterministic validator checking that all cited `evidence_ids` actually belong to that standard's item set (zero hallucinated IDs).

Example style snippet:
```python
def classify_exam_tier(dataset: str, sub_source: str) -> str:
    """Classify an item into 'kice', 'g2', or 'g1' deterministically."""
    if dataset == "kice2028_37":
        return "kice"
    if "고2" in sub_source:
        return "g2"
    if "고1" in sub_source:
        return "g1"
    raise ValueError(f"Unknown exam tier: dataset={dataset!r}, sub_source={sub_source!r}")
```

---

## Testing Strategy

- **Framework:** `pytest` under `C:\Data\01_datasets\trends\tests\`
- **Unit tests (`test_tier_presets.py`):** Verify all 287 items map cleanly to `kice` (37) + `g2` (100) + `g1` (150) = 287; verify preset weight normalization and zero-weight exclusion (`fullrange_focus`, `kice_only`).
- **Deterministic pipeline tests (`test_stats_and_clusters.py`):** Verify all 31 standards present, Option B-2 co-primary count invariants (`len(unique_primary_ids) == 287`, `sum(primary_solo) == 252`, `sum(primary_fused) == 70`, `sum(primary_total) == 322`), `is_sparse` / `has_kice` edge cases (`10통과2-03-03` → `primary_total == 0, is_sparse == True`), clustering determinism (identical output on repeat runs), every item assigned to exactly 1 cluster, and `cluster_id` consistency between `deterministic_stats.json` and `cluster_map.json`.
- **Schema & grounding tests (`test_profile_schema.py`):** Verify all 6 qualitative axes present, all cited `evidence_ids` exist in the standard's actual item list, all `compatible_borrow_clusters` / `incompatible_clusters` reference valid `cluster_id`s, and zero-primary standards never fabricate observed item statistics.

---

## Boundaries

- **Always:**
  - Follow `Default Korean, allow English` for all qualitative outputs, cluster labels, prompt cards, and Markdown reports.
  - Open `unified_v2_287.db` strictly in Read-Only mode (`?mode=ro`) and never mutate `standards_enriched.json`.
  - Keep Stage 1 (deterministic Python) and Stage 2 (`BareLM`) cleanly separated so Stage 1 can be re-run in seconds without LLM calls.
  - Validate all LLM JSON outputs with strict schema + item-ID grounding validators before saving.
  - Run `pytest` after every code change.
- **Ask first:**
  - Changing the default `EXAM_TIER_PRESETS` numeric weights or adding/modifying columns in `unified_v2_287.db`.
  - Proceeding from Stage 2a (4-standard pilot) to Stage 2b (full 31-standard batch).
  - Adding any new third-party Python dependencies.
- **Never:**
  - Modify `C:\Data\01_datasets\vectors\v2\unified_v2_287.db`, `C:\Data\01_datasets\vectors\unified_287.db`, or `C:\Data\02_curriculum\standards\standards_enriched.json`.
  - Run VLM image re-analysis on the 287 figures.
  - Edit `C:\Data\03_gepa\` or run item generation during this V1 cycle.

---

## Success Criteria

1. `pytest C:\Data\01_datasets\trends\tests -v` passes 100%.
2. Stage 1 runs deterministically in < 5 seconds and covers all 31 standards × 4 `EXAM_TIER_PRESETS` + 8–14 interpretable Block B+C archetype clusters covering all 287 items.
3. Pilot (4 representative standards: high-N, KICE-vs-Mock divergent, data-heavy, zero-primary) passes human review with zero hallucinated item IDs and accurate curriculum gap detection.
4. Full batch produces all 31 profiles in `standard_profiles.json`, `cluster_map.json`, `trend_overview.md`, and 31 `standards_md/<std_id>.md` files, with zero schema/grounding errors.
5. Human reviewer can inspect the entire 31-standard landscape from `trend_overview.md` (domain×cluster matrix + summary table + risk highlights) without having to read all 31 files sequentially.

---

## Out of Scope (Deferred — V2 Backlog)

- Adding an `exam_tier` column or `EXAM_TIER_PRESETS` directly into `unified_v2_287.db` / `build_fair_vectors_and_db_v2.py` (deferred to V2 if retrieval-time tier weighting is needed).
- Re-classifying `10통과2-03-*` disciplines in Block A (e.g., adding a 5th "integrated" axis or zeroing disciplines).
- Re-analyzing the 287 item figures via multimodal VLM.
- Integrating `standard_profiles.json` and `cluster_map.json` into `C:\Data\03_gepa\` blueprint sampler and running GEPA item generation.

---

## Open Questions

- *(Resolved)* `v2_67d` (Block A 42D, single primary standard per item) synced with `UNIFIED_VECTOR_DB_GUIDE.md` & `handoff.md`.
- *(Resolved)* Default `EXAM_TIER_PRESETS`: `kice_anchor = {"kice": 3.0, "g2": 1.5, "g1": 0.5}`; KICE 37 unified (`draft_12` + `exam_25`).
- *(Resolved)* Drop 4-tier `evidence_level` → raw `counts` + `is_sparse` / `has_kice`.
- *(Resolved)* Qualitative item input: `kice` + `g2` all + `g1` cluster representatives.
- *(Resolved)* `generation_headroom`: default `conservative` + `--headroom-mode aggressive` switch.
- *(Resolved)* Stage 1 inspection gate before Stage 2a pilot (`10통과1-02-03`, `10통과2-03-01`, `10통과2-03-02`, `10통과2-03-03`).
- *(Resolved — 2026-12-10 V1 Complete)* `do_not_generate_guardrails` kept inside `curriculum_gap_and_boundaries` (plus distilled in `blueprint_prompt_card`); `candidate_a_free` (`k=14`) selected for clustering; Stage 1, Stage 2b (31 standards + 14 cluster labels), and Stage 3 (`trend_overview.md` + 31 `standards_md/*.md`) completed with 0 errors and 18/18 pytest passing.
