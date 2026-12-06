import json, os, re, glob
import pytest

SHARDS_DIR = r"C:\Data\02_curriculum\standards\enriched_shards"
STANDARDS_PATH = r"C:\Data\02_curriculum\standards\standards.json"
TMP_ROOT = r"C:\Data\02_curriculum\standards\tmp_s033"
VALID_PUBLISHERS = {"동아출판", "미래엔", "비상교육", "지학사", "천재교과서"}

# New Atlas (42p) Part 2.9: Mandatory forbidden-tool keywords by standard_id
NEW_ATLAS_FORBIDDEN_BY_SID = {
    "10통과1-02-03": ["전기음성도", "이온화 에너지"],
    "10통과1-02-05": ["구조식", "화학식"],
    "10통과1-02-06": ["접합", "정류", "증폭"],
    "10통과1-03-03": ["F=ma", "역학적 에너지"],
    "10통과1-03-04": ["운동량 보존"],
    "10통과1-03-06": ["주형 가닥", "염기 수"],
    "10통과2-01-03": ["산화수"],
    "10통과2-01-04": ["pH", "몰 농도", "몰농도", "브뢴스테드"],
    "10통과2-01-05": ["엔탈피", "열화학", "헤스"],
    "10통과2-02-04": ["E=mc", "질량결손", "질량 결손"],
    "10통과2-02-05": ["유도기전력", "패러데이"],
}

with open(STANDARDS_PATH, encoding="utf-8") as f:
    ORIG_STANDARDS = {s["id"]: s for s in json.load(f)}

def get_shard_paths():
    target_sid = os.environ.get("S033_SID")
    if target_sid:
        p = os.path.join(SHARDS_DIR, f"{target_sid}.json")
        return [p] if os.path.exists(p) else []
    return sorted(glob.glob(os.path.join(SHARDS_DIR, "*.json")))

SHARD_PATHS = get_shard_paths()

@pytest.mark.parametrize("shard_path", SHARD_PATHS, ids=lambda p: os.path.basename(p))
def test_schema_and_original_preservation(shard_path):
    with open(shard_path, encoding="utf-8") as f:
        rec = json.load(f)
    sid = rec["id"]
    assert sid in ORIG_STANDARDS, f"Unknown standard id: {sid}"
    orig = ORIG_STANDARDS[sid]
    for k in ("standard_text", "explanation", "achievement_levels"):
        assert rec.get(k) == orig.get(k), f"Original field modified: {k}"

    for k in ("core_indicators", "ring_concepts", "consensus_semi_verbs", "generation_scope", "audit_guards"):
        assert k in rec, f"Missing enriched block: {k}"
    for legacy in ("exam_boundary", "textbook_exceeds_warnings", "a_boundary_hint"):
        assert legacy not in rec, f"Legacy unsplit block still present: {legacy}"

    assert len(rec["core_indicators"]["curriculum_keywords"]) >= 3
    assert len(rec["core_indicators"]["core_propositions"]) >= 2
    assert len(rec["core_indicators"]["allowed_verbs"]) >= 2
    assert len(rec["ring_concepts"]) >= 2
    assert len(rec["consensus_semi_verbs"]) >= 1

@pytest.mark.parametrize("shard_path", SHARD_PATHS, ids=lambda p: os.path.basename(p))
def test_df2_consensus_invariants(shard_path):
    with open(shard_path, encoding="utf-8") as f:
        rec = json.load(f)

    for rc in rec["ring_concepts"]:
        pubs = rc["publishers"]
        assert len(pubs) == len(set(pubs)), f"Duplicate publishers in ring {rc['canonical_term']}"
        assert set(pubs).issubset(VALID_PUBLISHERS), f"Invalid publisher in ring: {pubs}"
        assert rc["df"] == len(pubs) and rc["df"] >= 2, f"Ring df<2: {rc['canonical_term']} ({rc['df']})"

    for sv in rec["consensus_semi_verbs"]:
        pubs = sv["publishers"]
        assert len(pubs) == len(set(pubs)), f"Duplicate publishers in semi_verb {sv['canonical_semi_verb']}"
        assert set(pubs).issubset(VALID_PUBLISHERS), f"Invalid publisher in semi_verb: {pubs}"
        assert sv["df"] == len(pubs) and sv["df"] >= 2, f"Semi-verb df<2: {sv['canonical_semi_verb']} ({sv['df']})"

@pytest.mark.parametrize("shard_path", SHARD_PATHS, ids=lambda p: os.path.basename(p))
def test_new_atlas_boundaries_and_a_bridge(shard_path):
    with open(shard_path, encoding="utf-8") as f:
        rec = json.load(f)
    sid = rec["id"]
    gs = rec["generation_scope"]
    ag = rec["audit_guards"]
    assert gs["quant_ceiling"].strip(), "generation_scope.quant_ceiling empty"
    assert len(gs["allowed_material_depth"]) >= 1, "generation_scope.allowed_material_depth empty"
    assert len(gs["safe_A_facts"]) >= 2, "generation_scope.safe_A_facts < 2"
    assert len(gs["A_design_rules"]) >= 2, "generation_scope.A_design_rules < 2"
    assert len(ag["depth_exceeds_boundaries"]) >= 1, "audit_guards.depth_exceeds_boundaries empty"

    # Check New Atlas Part 2.9 mandatory forbidden tools if applicable
    if sid in NEW_ATLAS_FORBIDDEN_BY_SID:
        forbid_blob = " ".join(ag["forbidden_depth"] + ag["forbidden_single_subject_tools"]).lower()
        forbid_blob_nosp = re.sub(r"\s+", "", forbid_blob)
        required_any = NEW_ATLAS_FORBIDDEN_BY_SID[sid]
        matched = any(re.sub(r"\s+", "", kw).lower() in forbid_blob_nosp for kw in required_any)
        assert matched, f"{sid} missing New Atlas Part 2.9 forbidden tool keywords {required_any}"


@pytest.mark.parametrize("shard_path", SHARD_PATHS, ids=lambda p: os.path.basename(p))
def test_no_negation_blindness_or_cross_chapter_pink_elephants(shard_path):
    """Ensure generation_scope & ring_concepts are negation-free and audit_guards has no cross-chapter pink elephants."""
    with open(shard_path, encoding="utf-8") as f:
        rec = json.load(f)
    sid = rec["id"]
    short_sid = sid.replace("10통과", "")
    neg_pat = re.compile(r"금지|하지\s*마|배제|차단|불가|않는다|않도록|말고")
    sid_ref_pat = re.compile(r"[12]-0[1-3]-0[1-6]")

    # 1. No parenthetical negation clutter in ring_concepts.allowed_role
    paren_neg = re.compile(r"\([^)]*(?:금지|제외|불가|미다룸|다루지|배제|차단)[^)]*\)")
    bad_rings = [rc["canonical_term"] for rc in rec["ring_concepts"] if paren_neg.search(rc["allowed_role"])]
    assert not bad_rings, f"{sid} ring_concepts.allowed_role still has parenthetical negations: {bad_rings[:5]}"

    # 2. Positive framing in generation_scope (quant_ceiling & A_design_rules)
    gs = rec["generation_scope"]
    qc = gs["quant_ceiling"]
    assert not neg_pat.search(qc), f"{sid} generation_scope.quant_ceiling contains negation: {qc}"
    bad_rules = [g for g in gs["A_design_rules"] if neg_pat.search(g)]
    assert not bad_rules, f"{sid} generation_scope.A_design_rules contains negation: {bad_rules[:2]}"

    # 3. No cross-chapter standard ID references in audit_guards.forbidden_single_subject_tools
    ag = rec["audit_guards"]
    cross_refs = [
        item for item in ag["forbidden_single_subject_tools"]
        if any(ref != short_sid for ref in sid_ref_pat.findall(item))
    ]
    assert not cross_refs, f"{sid} audit_guards.forbidden_single_subject_tools has cross-chapter pink elephants: {cross_refs[:3]}"

    # 4. Zero phantom internal citations (New Atlas / Part 2.x / Part 3) anywhere in shard
    full_blob = json.dumps(rec, ensure_ascii=False)
    atlas_pat = re.compile(r"(?:New\s*)?Atlas|아틀라스|Part\s*[23](?:\.\d+)?", re.I)
    assert not atlas_pat.search(full_blob), f"{sid} contains phantom Atlas/Part citation"

    # 5. Zero schema jargon or textbook page citations in generation_scope
    gs_blob = json.dumps(gs, ensure_ascii=False)
    assert "consensus_semi_verbs" not in gs_blob, f"{sid} generation_scope leaks consensus_semi_verbs jargon"
    assert not re.search(r"(?:동아|미래엔|비상|지학사|천재)[가-힣]*\s*\(?p\.\d+", gs_blob), f"{sid} generation_scope leaks textbook page citation"
    bad_facts = [f for f in gs["safe_A_facts"] if re.search(r"금지|하지\s*마|배제|제외|불가", f)]
    assert not bad_facts, f"{sid} generation_scope.safe_A_facts contains negation: {bad_facts[:2]}"

@pytest.mark.parametrize("shard_path", SHARD_PATHS, ids=lambda p: os.path.basename(p))
def test_ring_textbook_grounding_rate(shard_path):
    """If tmp_s033/{sid}/manifest.json exists, >=90% of claimed (ring_term, publisher) pairs must appear in raw text."""
    with open(shard_path, encoding="utf-8") as f:
        rec = json.load(f)
    sid = rec["id"]
    man_path = os.path.join(TMP_ROOT, sid, "manifest.json")
    if not os.path.exists(man_path):
        pytest.skip(f"No tmp manifest for {sid}")
    with open(man_path, encoding="utf-8") as f:
        man = json.load(f)
    pub_texts = {}
    for pub, info in man["publishers"].items():
        if os.path.exists(info["raw_text_path"]):
            with open(info["raw_text_path"], encoding="utf-8") as f:
                pub_texts[pub] = re.sub(r"\s+", "", f.read()).lower()
    total = 0
    hits = 0
    misses = []
    for rc in rec["ring_concepts"]:
        expanded = []
        for t in [rc["canonical_term"]] + rc.get("aliases", []):
            for part in re.split(r"[(),/·]", t):
                part = re.sub(r"\s+", "", part).strip().lower()
                if len(part) >= 2:
                    expanded.append(part)
        for pub in rc["publishers"]:
            if pub not in pub_texts:
                continue
            total += 1
            if any(tok in pub_texts[pub] for tok in expanded):
                hits += 1
            else:
                misses.append((rc["canonical_term"], pub))
    if total > 0:
        rate = hits / total
        assert rate >= 0.90, f"{sid} ring grounding rate {rate:.1%} < 90%; misses={misses[:5]}"

def test_full_31_coverage_gate():
    """Run only when S033_FULL_GATE=1 to verify all 31 shards are present before merge."""
    if os.environ.get("S033_FULL_GATE") != "1":
        pytest.skip("Set S033_FULL_GATE=1 for final 31-shard merge gate")
    present = {os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(SHARDS_DIR, "*.json"))}
    missing = sorted(set(ORIG_STANDARDS.keys()) - present)
    assert not missing, f"Missing {len(missing)} shards: {missing}"
