import json, os, re, subprocess
try:
    import pymupdf
except ImportError:
    pymupdf = None

TARGET_SIDS = args.get("sids") or ([args["sid"]] if "sid" in args else [])
if not TARGET_SIDS:
    raise ValueError("Either 'sid' or 'sids' must be provided in args")

SCRATCH_DIR = args.get("scratch_dir", r"C:\Data\02_curriculum\standards\tmp_s033")
SHARDS_DIR = args.get("shards_dir", r"C:\Data\02_curriculum\standards\enriched_shards")
PREVIEWS_DIR = args.get("previews_dir", r"C:\Data\02_curriculum\standards\preview")
SINGLE_SHARD_OUT = args.get("shard_out")
SINGLE_PREVIEW_OUT = args.get("preview_out")
SKIP_EXISTING = args.get("skip_existing", True)
RESUME_FROM_MAP = args.get("resume_from_map", True)
CONCURRENCY = max(1, int(args.get("concurrency", 1)))
NEW_ATLAS_PDF = args.get("new_atlas_pdf", r"C:\Data\02_curriculum\official_pdfs\Atlas_New_예시문항_분석서_2028.pdf")

_ATLAS_PAGES_CACHE = None

def _extract_pdf_pages(pdf_path: str) -> list:
    global _ATLAS_PAGES_CACHE
    if pdf_path == NEW_ATLAS_PDF and _ATLAS_PAGES_CACHE is not None:
        return _ATLAS_PAGES_CACHE
    if pymupdf is not None:
        doc = pymupdf.open(pdf_path)
        pages = [doc[i].get_text("text") for i in range(len(doc))]
    else:
        script = (
            "import json, sys, pymupdf; "
            "doc = pymupdf.open(sys.argv[1]); "
            "print(json.dumps([doc[i].get_text('text') for i in range(len(doc))]))"
        )
        py_exe = r"C:\Users\rorop1\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
        exe = py_exe if os.path.exists(py_exe) else "python"
        out = subprocess.check_output([exe, "-c", script, pdf_path], text=True, encoding="utf-8")
        pages = json.loads(out)
    if pdf_path == NEW_ATLAS_PDF:
        _ATLAS_PAGES_CACHE = pages
    return pages

NEW_ATLAS_PART29_BY_SID = {
    "10통과1-02-03": "전기음성도·이온화 에너지 추세 (1·17족 중심)",
    "10통과1-02-05": "규산염·단백질·핵산의 구조식·화학식",
    "10통과1-02-06": "p-n 접합, 다이오드·트랜지스터 정류·증폭 동작 원리",
    "10통과1-03-03": "F=ma, 역학적 에너지 보존 정량 (맥락 한정)",
    "10통과1-03-04": "운동량 보존 법칙 정량 계산 (맥락 한정)",
    "10통과1-03-06": "주형 가닥 판정, 전사 RNA 염기 수 계산 (전사·번역 정성까지)",
    "10통과2-01-03": "산화수 계산·증감",
    "10통과2-01-04": "pH 정량 계산, 브뢴스테드-로리 정의, 몰 농도·중화 적정 곡선 정량 (아레니우스 정의만)",
    "10통과2-01-05": "엔탈피(ΔH), 열화학 반응식, 헤스 법칙",
    "10통과2-02-04": "E=mc², 질량결손 정량 (정성적으로만)",
    "10통과2-02-05": "유도기전력 정량(패러데이 법칙, 정성적으로만)",
}

def load_new_atlas_context(sid: str) -> str:
    """Extract New Atlas (42p) Part 2.9 scoped ONLY to sid, Part 2.10, and Part 3 item dissections for sid."""
    if not os.path.exists(NEW_ATLAS_PDF):
        return "(New Atlas PDF not found)"
    pages = _extract_pdf_pages(NEW_ATLAS_PDF)
    chunks = []
    # Scoped Part 2.9: inject ONLY the forbidden tool directly relevant to sid (avoid cross-chapter pink elephants)
    scoped_29 = NEW_ATLAS_PART29_BY_SID.get(sid)
    if scoped_29:
        chunks.append(f"[New Atlas Part 2.9 — {sid} 직결 검수 항목]\n- {scoped_29}")
    else:
        chunks.append(f"[New Atlas Part 2.9 — {sid}] 본 성취기준에 직결된 12종 단과 금지 항목 없음(타 단원 항목 언급 불필요).")

    # Part 3 (p.18-33): find item sections mentioning sid or mapped via v2_2_kice_2028_samples.json
    item_nums = set()
    v2_path = r"C:\Data\01_datasets\kice2028_37\processed\json\v2_2_kice_2028_samples.json"
    if os.path.exists(v2_path):
        with open(v2_path, encoding="utf-8") as f:
            for it in json.load(f):
                if it.get("sub_source", "").startswith("exam_25") and sid in (it.get("standard_ids") or []):
                    m_num = re.search(r"(\d+)$", it["id"])
                    if m_num:
                        item_nums.add(int(m_num.group(1)))

    part3_text = "\n".join(f"[p.{pg}]\n{pages[pg-1]}" for pg in range(17, min(34, len(pages)+1)))
    matched_sections = []
    if item_nums:
        sec_pat = re.compile(r"(?m)^(\d{1,2})번\s*[·ㆍ]")
        matches = list(sec_pat.finditer(part3_text))
        for idx, mt in enumerate(matches):
            num = int(mt.group(1))
            if num in item_nums:
                start = mt.start()
                end = matches[idx + 1].start() if idx + 1 < len(matches) else len(part3_text)
                matched_sections.append(part3_text[start:end].strip()[:1800])
    if matched_sections:
        chunks.append(f"[New Atlas Part 3 해당 성취기준 예시문항 해부 ({sorted(item_nums)}번)]\n" + "\n---\n".join(matched_sections))
    else:
        chunks.append(f"[New Atlas Part 3] {sid}는 평가원 본 예시 25문항 중 미출제 성취기준 (Part 2.10 참고).")
    return "\n\n".join(chunks)

TERM_FILTER_SCHEMA = {
    "type": "object",
    "properties": {
        "core_terms": {"type": "array", "items": {"type": "string"}},
        "ring_terms": {"type": "array", "items": {"type": "string"}},
        "dropped_noise_count": {"type": "integer"}
    },
    "required": ["core_terms", "ring_terms", "dropped_noise_count"]
}

PUBLISHER_MAP_SCHEMA = {
    "type": "object",
    "properties": {
        "publisher": {"type": "string"},
        "core_propositions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "proposition": {"type": "string"},
                    "linked_core_terms": {"type": "array", "items": {"type": "string"}},
                    "pages": {"type": "array", "items": {"type": "integer"}}
                },
                "required": ["proposition", "linked_core_terms", "pages"]
            }
        },
        "ring_propositions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "term": {"type": "string"},
                    "proposition": {"type": "string"},
                    "pages": {"type": "array", "items": {"type": "integer"}}
                },
                "required": ["term", "proposition", "pages"]
            }
        },
        "semi_verbs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "page": {"type": "integer"},
                    "visual_kind": {"type": "string", "enum": ["graph", "table", "diagram", "scale_axis", "photo", "timeline"]},
                    "title_or_axes": {"type": "string"},
                    "implied_semi_verb": {"type": "string"},
                    "linked_terms": {"type": "array", "items": {"type": "string"}},
                    "micro_visual_cue": {"type": "string"}
                },
                "required": ["page", "visual_kind", "title_or_axes", "implied_semi_verb", "linked_terms", "micro_visual_cue"]
            }
        },
        "depth_exceeds_candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "term_or_topic": {"type": "string"},
                    "page": {"type": "integer"},
                    "snippet": {"type": "string"},
                    "reason": {"type": "string"}
                },
                "required": ["term_or_topic", "page", "snippet", "reason"]
            }
        }
    },
    "required": ["publisher", "core_propositions", "ring_propositions", "semi_verbs", "depth_exceeds_candidates"]
}

REDUCE_SCHEMA = {
    "type": "object",
    "properties": {
        "core_indicators": {
            "type": "object",
            "properties": {
                "curriculum_keywords": {"type": "array", "items": {"type": "string"}},
                "core_propositions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "proposition": {"type": "string"},
                            "publishers": {"type": "array", "items": {"type": "string"}}
                        },
                        "required": ["proposition", "publishers"]
                    }
                },
                "allowed_verbs": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["curriculum_keywords", "core_propositions", "allowed_verbs"]
        },
        "ring_concepts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "canonical_term": {"type": "string"},
                    "aliases": {"type": "array", "items": {"type": "string"}},
                    "publishers": {"type": "array", "items": {"type": "string"}},
                    "allowed_role": {"type": "string"}
                },
                "required": ["canonical_term", "aliases", "publishers", "allowed_role"]
            }
        },
        "consensus_semi_verbs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "visual_kind": {"type": "string"},
                    "canonical_semi_verb": {"type": "string"},
                    "example_visuals": {"type": "array", "items": {"type": "string"}},
                    "publishers": {"type": "array", "items": {"type": "string"}},
                    "linked_terms": {"type": "array", "items": {"type": "string"}}
                },
                "required": ["visual_kind", "canonical_semi_verb", "example_visuals", "publishers", "linked_terms"]
            }
        },
        "generation_scope": {
            "type": "object",
            "properties": {
                "quant_ceiling": {"type": "string"},
                "allowed_material_depth": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "material": {"type": "string"},
                            "allowed": {"type": "string"}
                        },
                        "required": ["material", "allowed"]
                    }
                },
                "safe_A_facts": {"type": "array", "items": {"type": "string"}},
                "A_design_rules": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["quant_ceiling", "allowed_material_depth", "safe_A_facts", "A_design_rules"]
        },
        "audit_guards": {
            "type": "object",
            "properties": {
                "depth_exceeds_boundaries": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "material": {"type": "string"},
                            "exceeds": {"type": "string"}
                        },
                        "required": ["material", "exceeds"]
                    }
                },
                "forbidden_depth": {"type": "array", "items": {"type": "string"}},
                "forbidden_single_subject_tools": {"type": "array", "items": {"type": "string"}},
                "textbook_exceeds_warnings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "term_or_topic": {"type": "string"},
                            "publishers": {"type": "array", "items": {"type": "string"}},
                            "snippet": {"type": "string"},
                            "risk": {"type": "string"}
                        },
                        "required": ["term_or_topic", "publishers", "snippet", "risk"]
                    }
                }
            },
            "required": ["depth_exceeds_boundaries", "forbidden_depth", "forbidden_single_subject_tools", "textbook_exceeds_warnings"]
        }
    },
    "required": ["core_indicators", "ring_concepts", "consensus_semi_verbs", "generation_scope", "audit_guards"]
}

KO_PARTICLES = r"(?:에서는|으로는|에게는|에서|으로|에게|까지|부터|처럼|보다|이다|이며|이고|은|는|이|가|을|를|의|에|로|와|과|도|만|들)"

def build_pattern(terms):
    parts = []
    for t in terms:
        esc = re.escape(t)
        esc = esc.replace(r"\ ", r"\s+")
        parts.append(rf"(?<![가-힣a-zA-Z0-9]){esc}(?=$|[^가-힣a-zA-Z0-9]|{KO_PARTICLES}(?=$|[^가-힣a-zA-Z0-9]))")
    return re.compile("|".join(parts)) if parts else None

def _infer_terms_from_highlighted(scratch_dir: str, sid: str, pubs: list):
    core_set, ring_set = set(), set()
    for pub in pubs:
        hl_path = os.path.join(scratch_dir, sid, pub, "highlighted.txt")
        if os.path.exists(hl_path):
            with open(hl_path, encoding="utf-8") as f:
                txt = f.read()
            core_set.update(re.findall(r"\[\[CORE:([^\]]+)\]\]", txt))
            ring_set.update(re.findall(r"\[\[RING2\+:([^\]]+)\]\]", txt))
    return sorted(core_set), sorted(ring_set)

async def process_one_sid(SID: str):
    SHARD_OUT = SINGLE_SHARD_OUT if (SINGLE_SHARD_OUT and len(TARGET_SIDS) == 1) else os.path.join(SHARDS_DIR, f"{SID}.json")
    PREVIEW_OUT = SINGLE_PREVIEW_OUT if (SINGLE_PREVIEW_OUT and len(TARGET_SIDS) == 1) else os.path.join(PREVIEWS_DIR, f"{SID}.md")

    if SKIP_EXISTING and os.path.exists(SHARD_OUT) and os.path.exists(PREVIEW_OUT):
        log(f"[{SID}] Skipped existing shard & preview")
        return {"sid": SID, "status": "skipped_existing", "shard_out": SHARD_OUT, "preview_out": PREVIEW_OUT}

    manifest_path = os.path.join(SCRATCH_DIR, SID, "manifest.json")
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)

    std = manifest["standard"]
    pubs = list(manifest["publishers"].keys())
    map_path = os.path.join(SCRATCH_DIR, SID, "map_results.json")

    resumed = False
    map_results = None
    if RESUME_FROM_MAP and os.path.exists(map_path):
        try:
            with open(map_path, encoding="utf-8") as f:
                loaded_map = json.load(f)
            if isinstance(loaded_map, list) and {r.get("publisher") for r in loaded_map} == set(pubs):
                map_results = loaded_map
                resumed = True
        except Exception:
            map_results = None

    if resumed:
        core_terms, ring_terms = _infer_terms_from_highlighted(SCRATCH_DIR, SID, pubs)
        log(f"[{SID}] Resumed from existing map_results.json (5 pubs) -> skipping Phase 1 & 2 (core~={len(core_terms)}, ring~={len(ring_terms)})")
    else:
        # =====================================================================
        # PHASE 1: Term Noise Filter (LLM) + 2-Color Pre-Highlighting (Python)
        # =====================================================================
        phase(f"[{SID}] Phase 1: 2-Color Term Filter & Pre-Highlighting")

        cand_lines = [
            f"{c['term']} | df={c['df']}/5 | tf={c['tf']} | curr={'Y' if c['in_curriculum'] else 'N'}"
            for c in manifest["df2_candidates"]
        ]

        filter_prompt = f"""너는 2022 개정 통합과학 교육과정 분석가다.
아래 성취기준 [{SID}]에 대해 5종 교과서에서 자동 추출된 df>=2 명사구 후보 목록에서 **비과학 일반어/조사/어미/동사조각**('있다', '다양한', '따른', '가지', '우리', '다음', '생각', '활동', '하는' 등)을 모두 제거하고, 과학 개념·측정 도구·단위·사례·현상 명사구만 남겨 2분류하라.

[성취기준] {std['standard_text']}
[해설] {std['explanation']}
[탐구활동] {json.dumps(std['inquiry_activities'], ensure_ascii=False)}
[성취수준 A] {std['achievement_levels']['A']}

[분류 규칙]
- core_terms: 위 성취기준·해설·탐구활동·성취수준 A~E에 직접 명시된 핵심 과학 용어/구
- ring_terms: 교육과정 원문에는 없지만 5종 교과서 중 2종 이상(df>=2)에 공통 등장하는 과학 개념·측정 도구·사례·단위·현상 명사구 (빠짐없이 포함!)

[후보 목록 ({len(cand_lines)}건)]
""" + "\n".join(cand_lines)

        filtered = await agent(filter_prompt, schema=TERM_FILTER_SCHEMA, role=f"{SID} Phase1 Filter", model="flash")
        core_terms = sorted(set(filtered["core_terms"]), key=len, reverse=True)
        ring_terms = sorted(set(t for t in filtered["ring_terms"] if t not in core_terms), key=len, reverse=True)
        log(f"[{SID}] Filtered terms: core={len(core_terms)}, ring={len(ring_terms)}, dropped={filtered['dropped_noise_count']}")

        term_to_tag = {}
        for t in core_terms:
            term_to_tag[t] = "CORE"
        for t in ring_terms:
            if t not in term_to_tag:
                term_to_tag[t] = "RING2+"

        all_sorted_terms = sorted(term_to_tag.keys(), key=len, reverse=True)
        hl_pat = build_pattern(all_sorted_terms)

        def highlight_text(text: str) -> str:
            if not hl_pat:
                return text
            def repl(m):
                matched = m.group(0)
                norm = re.sub(r"\s+", " ", matched)
                tag = term_to_tag.get(norm)
                if not tag:
                    norm_nosp = re.sub(r"\s+", "", matched)
                    for k, v in term_to_tag.items():
                        if re.sub(r"\s+", "", k) == norm_nosp:
                            tag = v
                            break
                tag = tag or "RING2+"
                return f"[[{tag}:{matched}]]"
            return hl_pat.sub(repl, text)

        hl_paths = {}
        for pub in pubs:
            raw_path = manifest["publishers"][pub]["raw_text_path"]
            with open(raw_path, encoding="utf-8") as f:
                raw_txt = f.read()
            hl_txt = highlight_text(raw_txt)
            hl_path = os.path.join(SCRATCH_DIR, SID, pub, "highlighted.txt")
            with open(hl_path, "w", encoding="utf-8") as f:
                f.write(hl_txt)
            hl_paths[pub] = hl_path

        # =====================================================================
        # PHASE 2: Parallel 5-Publisher VLM Map (Highlighted Text + Page PNGs)
        # =====================================================================
        phase(f"[{SID}] Phase 2: Parallel 5-Publisher VLM Map")

        def make_map_agent(pub):
            pinfo = manifest["publishers"][pub]
            img_paths = [p["image_path"] for p in pinfo["pages"] if p["image_path"]]
            img_list = "\n".join(f"- {ip}" for ip in img_paths)
            prompt = f"""너는 통합과학 교과서 정밀 분석 에이전트다. 출판사 **{pub}**의 성취기준 `[{SID}]` 섹션을 분석한다.

[필수 작업 절차]
1. 먼저 `read_file`로 아래 2색 하이라이트 텍스트(`[[CORE:...]]`, `[[RING2+:...]]`)를 읽어라:
   - {hl_paths[pub]}
2. 이어서 아래 **모든 페이지 이미지(PNG)**를 `read_file`로 직접 눈으로 확인해 그래프·표·도식·규모 축(scale bar)·사진·타임라인을 **단 1개도 빠짐없이** `semi_verbs`로 추출하라:
{img_list}

[성취기준 참고]
- 성취기준: {std['standard_text']}
- 해설: {std['explanation']}
- 성취수준 A: {std['achievement_levels']['A']}

[추출 규칙]
- `core_propositions`: `[[CORE]]` 용어 기반 핵심 명제 문장 (간결·정확, 페이지 번호 필수)
- `ring_propositions`: `[[RING2+]]` 용어(예: 측정 도구·단위·사례)가 본문에서 어떤 맥락/역할로 서술되었는지
- `semi_verbs`: 교과서에 제시된 모든 시각 자료(그래프/표/도식/규모축/사진/타임라인)를 **"학생이 그 자료에서 수행해야 하는 해석 행위(semi-verb)"**로 구조화하라. (예: `10^n 로그 스케일 축에서 미시·거시 물체 크기 배수 비교하기`, `원자시계·해시계 사진으로 시간 측정 정밀도 변천 파악하기`)
- `depth_exceeds_candidates`: 통합과학 출제선(개수·비율·정성 비교)을 넘어 물리학Ⅰ/지구과학Ⅰ/고등 수학(로그 방정식, 상대론 수식, 파동 공식 대입 등)으로 과도하게 들어간 서술이나 심화 박스가 있으면 원문 스니펫과 함께 보고하라. 없으면 빈 배열.
"""
            return agent(prompt, schema=PUBLISHER_MAP_SCHEMA, role=f"{SID} Map-{pub}", model="flash")

        map_results = await parallel(pubs, make_map_agent)
        for r in map_results:
            log(f"[{SID}] Map done: {r['publisher']} | core_props={len(r['core_propositions'])}, ring_props={len(r['ring_propositions'])}, semi_verbs={len(r['semi_verbs'])}, exceeds={len(r['depth_exceeds_candidates'])}")

        with open(map_path, "w", encoding="utf-8") as f:
            json.dump(map_results, f, ensure_ascii=False, indent=2)

    # =====================================================================
    # PHASE 3: Hybrid Reduce (LLM Consensus Alignment + Python Verification)
    # =====================================================================
    phase(f"[{SID}] Phase 3: Consensus Reduce & Deterministic Verification")

    new_atlas_ctx = load_new_atlas_context(SID)

    reduce_prompt = f"""너는 5종 통합과학 교과서의 Map 결과를 통합하는 Consensus Reducer다.
아래 5종 출판사(`동아출판`, `미래엔`, `비상교육`, `지학사`, `천재교과서`)의 Map 결과와 교육과정 원문, 그리고 **최신 New Atlas(42p) 출제선·함정 근거**를 바탕으로, 유의어와 동일 시각 자료(`semi_verb`)를 병합해 최종 보강 JSON을 작성하라.

[엄격 규칙]
1. `publishers` 배열에는 반드시 실제 Map 결과에서 근거가 확인된 출판사 이름만 정확히 기입하라 (과장/추측 금지).
2. `ring_concepts`와 `consensus_semi_verbs`는 **반드시 2종 이상(len(publishers) >= 2)**에 공통 등장한 항목만 채택하라. `ring_concepts[].allowed_role`은 괄호 부정어 없이 긍정적 허용 역할만 서술하라.
3. `generation_scope`(`quant_ceiling`, `allowed_material_depth`, `safe_A_facts`, `A_design_rules`)는 문항 생성기 전용이며, 부정어(`금지`, `하지 마`, `차단`, `배제` 등), 내부 문서 표기(`New Atlas`, `Part 2.x/3`, `consensus_semi_verbs`), 교과서 출판사/페이지 번호(`p.18` 등) 없이 **100% 긍정적 허용 범위 및 설계 원칙**으로 작성하라.
4. `audit_guards`(`depth_exceeds_boundaries`, `forbidden_depth`, `forbidden_single_subject_tools`, `textbook_exceeds_warnings`)는 검수기(Audit) 전용이며, **본 성취기준({SID})과 직접 관련된 항목만** 간결하게 기입하고 내부 문서 표기(`New Atlas`, `Part 2.x/3`)나 타 단원 개념을 넣지 마라.
5. `generation_scope.safe_A_facts`에는 `consensus_semi_verbs` 중 `A` 원자료로 안전하게 줄 수 있는 형태를 순수 과학적 설명만으로 연결하라.

[New Atlas (42p 완전판) 해당 성취기준 출제선·함정 근거]
{new_atlas_ctx}

[교육과정 원문]
- ID: {SID} ({std['domain_name']})
- 성취기준: {std['standard_text']}
- 해설: {std['explanation']}
- 탐구활동: {json.dumps(std['inquiry_activities'], ensure_ascii=False)}
- 성취수준 A~E: {json.dumps(std['achievement_levels'], ensure_ascii=False)}

[5종 교과서 Map 결과]
{json.dumps(map_results, ensure_ascii=False)}
"""

    reduced = await agent(reduce_prompt, schema=REDUCE_SCHEMA, role=f"{SID} Phase3 Reducer", model="flash")

    valid_pubs = set(pubs)
    dropped_ring = []
    kept_ring = []
    for rc in reduced["ring_concepts"]:
        rc["publishers"] = [p for p in dict.fromkeys(rc["publishers"]) if p in valid_pubs]
        rc["df"] = len(rc["publishers"])
        if rc["df"] >= 2:
            kept_ring.append(rc)
        else:
            dropped_ring.append(rc["canonical_term"])
    reduced["ring_concepts"] = sorted(kept_ring, key=lambda x: (-x["df"], x["canonical_term"]))

    dropped_sv = []
    kept_sv = []
    for sv in reduced["consensus_semi_verbs"]:
        sv["publishers"] = [p for p in dict.fromkeys(sv["publishers"]) if p in valid_pubs]
        sv["df"] = len(sv["publishers"])
        if sv["df"] >= 2:
            kept_sv.append(sv)
        else:
            dropped_sv.append(sv["canonical_semi_verb"])
    reduced["consensus_semi_verbs"] = sorted(kept_sv, key=lambda x: (-x["df"], x["visual_kind"]))

    for cp in reduced["core_indicators"]["core_propositions"]:
        cp["publishers"] = [p for p in dict.fromkeys(cp["publishers"]) if p in valid_pubs]
        cp["df"] = len(cp["publishers"])

    final_record = dict(std)
    final_record.update({
        "enrichment_meta": {
            "pipeline": "algo_b_spec2_resumed" if resumed else "algo_b_spec2_pilot",
            "textbook_publishers": pubs,
            "total_pages_scanned": sum(v["page_count"] for v in manifest["publishers"].values()),
            "raw_df2_candidates": manifest["df2_candidates_count"],
            "filtered_core_terms": len(core_terms),
            "filtered_ring_terms": len(ring_terms),
            "dropped_ring_lt2": dropped_ring,
            "dropped_semi_verb_lt2": dropped_sv
        },
        "core_indicators": reduced["core_indicators"],
        "ring_concepts": reduced["ring_concepts"],
        "consensus_semi_verbs": reduced["consensus_semi_verbs"],
        "generation_scope": reduced["generation_scope"],
        "audit_guards": reduced["audit_guards"]
    })

    os.makedirs(os.path.dirname(SHARD_OUT), exist_ok=True)
    with open(SHARD_OUT, "w", encoding="utf-8") as f:
        json.dump(final_record, f, ensure_ascii=False, indent=2)

    md = [
        f"# [{SID}] {std['domain_name']} — S0.33 Algo B 보강 프리뷰",
        "",
        f"- **성취기준:** {std['standard_text']}",
        f"- **해설:** {std['explanation']}",
        f"- **스캔 범위:** 5종 교과서 총 {final_record['enrichment_meta']['total_pages_scanned']}쪽 (`df≥2` 원시 후보 {manifest['df2_candidates_count']} → 정제 Core {len(core_terms)} / Ring {len(ring_terms)})",
        "",
        "## 1. Core 지표 (`core_indicators`)",
        f"- **핵심어:** {', '.join(final_record['core_indicators']['curriculum_keywords'])}",
        f"- **허용 동사:** {', '.join(final_record['core_indicators']['allowed_verbs'])}",
        "- **핵심 명제:**"
    ]
    for cp in final_record["core_indicators"]["core_propositions"]:
        md.append(f"  - ({cp['df']}/5종) {cp['proposition']} — *{', '.join(cp['publishers'])}*")

    md += ["", "## 2. 주변 개념 (`ring_concepts`, `df ≥ 2`)", "| 개념 | 유의어/표기 | 출판사 수 | 허용 역할 |", "|---|---|---|---|"]
    for rc in final_record["ring_concepts"]:
        md.append(f"| {rc['canonical_term']} | {', '.join(rc['aliases']) or '-'} | {rc['df']}/5 ({', '.join(rc['publishers'])}) | {rc['allowed_role']} |")

    md += ["", "## 3. 시각 자료 Semi-Verbs (`consensus_semi_verbs`, `df ≥ 2`)", "| 유형 | Semi-Verb (자료 해석 행위) | 출판사 수 | 대표 자료 예시 | 연결 개념 |", "|---|---|---|---|---|"]
    for sv in final_record["consensus_semi_verbs"]:
        md.append(f"| `{sv['visual_kind']}` | {sv['canonical_semi_verb']} | {sv['df']}/5 ({', '.join(sv['publishers'])}) | {', '.join(sv['example_visuals'][:3])} | {', '.join(sv['linked_terms'])} |")

    gs = final_record["generation_scope"]
    ag = final_record["audit_guards"]
    md += [
        "",
        "## 4. 생성기 허용 범위 (`generation_scope` — 100% 긍정, Generator 주입)",
        f"- **허용 정량 상한 (`quant_ceiling`):** {gs['quant_ceiling']}",
        "- **소재별 허용 깊이 (`allowed_material_depth`):**",
    ]
    for r in gs["allowed_material_depth"]:
        md.append(f"  - **{r['material']}** — ✅ {r['allowed']}")
    md += [
        "- **안전한 `A` 원자료 (`safe_A_facts`):**",
    ] + [f"  - {x}" for x in gs["safe_A_facts"]] + [
        "- **`A` 설계 원칙 (`A_design_rules`):**",
    ] + [f"  - {x}" for x in gs["A_design_rules"]]

    md += [
        "",
        "## 5. 검수기 전용 경계 (`audit_guards` — Audit/Judge Only, 생성기 미주입)",
        "- **소재별 심화 초과 경계 (`depth_exceeds_boundaries`):**",
    ]
    for r in ag["depth_exceeds_boundaries"]:
        md.append(f"  - **{r['material']}** — 🔍 초과 경계: {r['exceeds']}")
    md += [
        "- **심화 초과 항목 (`forbidden_depth`):** " + (" / ".join(ag["forbidden_depth"]) if ag["forbidden_depth"] else "(해당 없음)"),
        "- **본 성취기준 직결 단과 도구 (`forbidden_single_subject_tools`):** " + (", ".join(ag["forbidden_single_subject_tools"]) if ag["forbidden_single_subject_tools"] else "(본 성취기준 직결 단과 도구 없음)"),
        "- **교과서 출제선 초과 주의 (`textbook_exceeds_warnings`):**",
    ]
    if ag["textbook_exceeds_warnings"]:
        for w in ag["textbook_exceeds_warnings"]:
            md.append(f"  - **{w['term_or_topic']}** ({', '.join(w['publishers'])}): \"{w['snippet']}\" → *{w['risk']}*")
    else:
        md.append("  - (특이 초과 서술 없음)")

    os.makedirs(os.path.dirname(PREVIEW_OUT), exist_ok=True)
    with open(PREVIEW_OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    log(f"[{SID}] Saved shard -> {SHARD_OUT} (resumed={resumed})")
    return {
        "sid": SID,
        "status": "ok",
        "resumed_from_map": resumed,
        "shard_out": SHARD_OUT,
        "preview_out": PREVIEW_OUT,
        "core_props": len(final_record["core_indicators"]["core_propositions"]),
        "ring_concepts": len(final_record["ring_concepts"]),
        "consensus_semi_verbs": len(final_record["consensus_semi_verbs"]),
        "exceeds_warnings": len(final_record["audit_guards"]["textbook_exceeds_warnings"]),
        "dropped_ring_lt2": dropped_ring,
        "dropped_semi_verb_lt2": dropped_sv
    }

if CONCURRENCY == 1 or len(TARGET_SIDS) == 1:
    results = await pipeline(TARGET_SIDS, process_one_sid)
else:
    results = []
    for i in range(0, len(TARGET_SIDS), CONCURRENCY):
        chunk = TARGET_SIDS[i:i + CONCURRENCY]
        results.extend(await parallel(chunk, process_one_sid))

print(json.dumps(results, ensure_ascii=False, indent=2))
