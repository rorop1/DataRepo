import json
import math
import os
import random
import re
import sqlite3
from collections import Counter, defaultdict

DB_PATH = r"C:\Data\01_datasets\vectors\v2\unified_v2_287.db"
STD_PATH = r"C:\Data\02_curriculum\standards\standards_enriched.json"
OUT_DIR = r"C:\Data\retag_pilot"

TURN22_IDS = {
    "mock-2026-10-g1-05", "mock-2025-10-g1-03", "mock-2026-03-g2-03",
    "mock-2026-09-g1-02", "mock-2026-09-g2-24", "mock-2025-06-g1-15",
    "kice-2028-sample-14", "mock-2025-06-g1-11", "mock-2025-06-g1-21",
    "mock-2025-09-g1-13", "kice-2028-sample-04", "kice-2028-draft-11",
    "mock-2026-06-g2-25", "mock-2026-09-g2-22", "mock-2026-10-g2-18",
    "mock-2026-03-g2-11", "mock-2026-10-g2-16", "kice-2028-draft-04",
}

STOP_TERMS = {
    "표", "그래프", "이미지", "추론", "화살표", "자료", "모형",
    "물", "빛", "온도", "높이", "과학", "그림", "보기", "학생", "대화",
    "실험", "결과", "과정", "특징", "설명", "비교", "구분", "이해",
    "적용", "분석", "조사", "기술", "노력", "이동", "순환", "장점", "한계",
}

TRIGGER_RULES = {
    "10통과1-01-02": ["기본량", "유도량", "국제단위계", "SI"],
    "10통과1-01-03": ["측정 표준", "어림", "측정값"],
    "10통과1-01-04": ["디지털 신호", "아날로그", "디지털 정보", "디지털 센서"],
    "10통과1-02-04": ["공유 전자쌍", "공유하는 전자쌍", "공유 결합", "이온 결합"],
    "10통과1-03-05": ["엽록체", "미토콘드리아", "리보솜", "세포막", "인지질", "효소", "활성화에너지"],
    "10통과2-01-05": ["반응물의 에너지", "생성물의 에너지", "열을 방출", "열을 흡수", "발열", "흡열"],
    "10통과2-03-01": ["감염병", "진단", "PCR", "신속 항원", "항원", "항체", "방역", "백신", "질병"],
    "10통과2-03-02": ["빅데이터", "데이터 수집", "산점도", "시뮬레이션", "인공지능", "AI", "기계학습", "알고리즘"],
    "10통과2-03-03": ["미래 사회", "첨단 과학", "로봇", "드론", "신소재", "신재생", "스마트", "자율주행", "우주 탐사"],
    "10통과2-03-04": ["윤리", "책임", "사회적 쟁점", "SSI", "개인정보", "저작권", "위험성", "규제", "합의"],
}

PARTICLE_PREFIXES = (
    "은", "는", "이", "가", "을", "를", "의", "에", "로", "으로",
    "와", "과", "도", "만", "까지", "부터", "에서", "에게", "보다",
    "처럼", "같이", "이다", "이고", "이며", "이나", "이란", "라", "로서",
)


def is_hangul(ch: str) -> bool:
    return "\uac00" <= ch <= "\ud7a3"


def valid_korean_boundary(text: str, idx: int, tlen: int) -> bool:
    # Prevent short terms (<= 2 chars) from matching inside compound Hangul words (e.g. 전자기파 -> 전자)
    if tlen > 2:
        return True
    if idx > 0 and is_hangul(text[idx - 1]):
        return False
    end = idx + tlen
    if end < len(text) and is_hangul(text[end]):
        tail = text[end : end + 3]
        if not any(tail.startswith(p) for p in PARTICLE_PREFIXES):
            return False
    return True


def norm_std_id(code: str) -> str:
    return code.strip().strip("[]")


def extract_question_text(raw_text, q_json_str, ans_json_str):
    parts = []
    if raw_text and str(raw_text).strip() not in ("", "None"):
        parts.append(str(raw_text).strip())

    q_obj = None
    if q_json_str and str(q_json_str).strip() not in ("", "None"):
        try:
            q_obj = json.loads(q_json_str)
        except Exception:
            parts.append(str(q_json_str))

    q_clean = {}
    if isinstance(q_obj, dict):
        stem = q_obj.get("stem") or ""
        if stem:
            parts.append(stem)
            q_clean["stem"] = stem
        stimuli = q_obj.get("stimuli") or []
        if stimuli:
            q_clean["stimuli"] = stimuli
            parts.append(json.dumps(stimuli, ensure_ascii=False))
        bogi = q_obj.get("bogi") or q_obj.get("options_bogi") or []
        if bogi:
            q_clean["bogi"] = bogi
            parts.append(json.dumps(bogi, ensure_ascii=False))
        choices = q_obj.get("choices") or q_obj.get("options") or []
        if choices:
            q_clean["choices"] = choices
            parts.append(json.dumps(choices, ensure_ascii=False))
        for k, v in q_obj.items():
            if k not in ("stem", "stimuli", "bogi", "options_bogi", "choices", "options") and v:
                parts.append(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)

    ans_text = ""
    if ans_json_str and str(ans_json_str).strip() not in ("", "None"):
        try:
            ans_obj = json.loads(ans_json_str)
            ans_text = json.dumps(ans_obj, ensure_ascii=False) if not isinstance(ans_obj, str) else ans_obj
        except Exception:
            ans_text = str(ans_json_str)

    full_text = "\n".join(parts)
    if ans_text:
        full_text += "\n" + ans_text + "\n" + ans_text
    return full_text, q_clean, ans_text


def build_vocab(standards):
    term_to_canon = {}
    std_concept_texts = {}

    for s in standards:
        sid = norm_std_id(s["standard_code"])
        ci = s.get("core_indicators") or {}
        rc_list = s.get("ring_concepts") or []
        kw_list = ci.get("curriculum_keywords") or []
        props = [p.get("proposition", "") for p in (ci.get("core_propositions") or [])]

        std_terms = []
        for rc in rc_list:
            canon = (rc.get("canonical_term") or "").strip()
            aliases = rc.get("aliases") or []
            is_sentence = canon.count(" ") >= 3
            if canon and canon not in STOP_TERMS and len(canon) >= 2:
                term_to_canon[canon] = canon
                std_terms.append(canon)
            for al in aliases:
                al = (al or "").strip()
                if not al or al in STOP_TERMS or len(al) < 2:
                    continue
                target = al if is_sentence else canon
                if target and target not in STOP_TERMS:
                    term_to_canon[al] = target
                    std_terms.append(target)

        for kw in kw_list:
            kw = (kw or "").strip()
            clean_kw = re.sub(r"\([^)]*\)", "", kw).strip()
            for cand in (kw, clean_kw):
                if cand and cand not in STOP_TERMS and len(cand) >= 2:
                    term_to_canon.setdefault(cand, cand)
                    std_terms.append(term_to_canon[cand])

        std_concept_texts[sid] = {
            "std_id": sid,
            "standard_text": s.get("standard_text", ""),
            "core_propositions": props,
            "terms": std_terms,
            "profile_text": " ".join(std_terms) + " " + " ".join(props) + " " + s.get("standard_text", ""),
        }

    sorted_surface_terms = sorted(term_to_canon.keys(), key=len, reverse=True)
    return term_to_canon, sorted_surface_terms, std_concept_texts


def span_consuming_match(text, sorted_surface_terms, term_to_canon):
    counts = Counter()
    occupied = [False] * len(text)
    for term in sorted_surface_terms:
        start = 0
        tlen = len(term)
        while True:
            idx = text.find(term, start)
            if idx == -1:
                break
            if not any(occupied[idx : idx + tlen]) and valid_korean_boundary(text, idx, tlen):
                for i in range(idx, idx + tlen):
                    occupied[i] = True
                counts[term_to_canon[term]] += 1
            start = idx + tlen
    return counts


def tfidf_vectors(doc_counters):
    n_docs = len(doc_counters)
    df = Counter()
    for c in doc_counters.values():
        for t in c.keys():
            df[t] += 1
    idf = {t: math.log((n_docs + 1) / (d + 1)) + 1.0 for t, d in df.items() if d / n_docs <= 0.35}
    vecs = {}
    for doc_id, c in doc_counters.items():
        v = {}
        norm_sq = 0.0
        for t, tf in c.items():
            if t in idf:
                w = (1.0 + math.log(tf)) * idf[t]
                v[t] = w
                norm_sq += w * w
        norm = math.sqrt(norm_sq) or 1.0
        vecs[doc_id] = {t: w / norm for t, w in v.items()}
    return vecs


def cosine_sim(v1, v2):
    if len(v1) > len(v2):
        v1, v2 = v2, v1
    return sum(w * v2.get(t, 0.0) for t, w in v1.items())


def verify_85():
    with open(STD_PATH, encoding="utf-8") as f:
        standards = json.load(f)
    term_to_canon, sorted_surface_terms, std_profiles = build_vocab(standards)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM v_items_full").fetchall()}

    item_counters = {}
    item_texts = {}
    for iid, r in rows.items():
        ft, _, _ = extract_question_text(r["raw_text"], r["question_json"], r["answer_json"])
        item_counters[iid] = span_consuming_match(ft, sorted_surface_terms, term_to_canon)
        item_texts[iid] = ft

    combined = dict(item_counters)
    for sid, sp in std_profiles.items():
        sc = span_consuming_match(sp["profile_text"], sorted_surface_terms, term_to_canon)
        for t in sp["terms"]:
            sc[t] += 1
        combined[f"STD::{sid}"] = sc

    vecs = tfidf_vectors(combined)
    std_vecs = {sid: vecs[f"STD::{sid}"] for sid in std_profiles}

    all_retagged = []
    for fn in ["pilot50_step2_retagged.json", "pilot35_step2_retagged.json"]:
        with open(os.path.join(OUT_DIR, fn), encoding="utf-8") as f:
            all_retagged.extend(json.load(f))

    hits_p0 = 0
    hits_all = 0
    misses = []
    for item in all_retagged:
        iid = item["id"]
        iv = vecs[iid]
        scores = sorted(((cosine_sim(iv, sv), sid) for sid, sv in std_vecs.items()), reverse=True)
        top5 = [sid for _, sid in scores[:5]]
        ft = item_texts[iid]
        for sid_trig, kws in TRIGGER_RULES.items():
            if any(kw in ft for kw in kws) and sid_trig not in top5:
                top5.append(sid_trig)
        p_new = item["primary_ordered"]
        if p_new[0] in top5:
            hits_p0 += 1
        else:
            misses.append((iid, p_new[0], top5))
        if all(c in top5 for c in p_new):
            hits_all += 1

    print(f"V2 Step 1 Capture on 85 items: P0={hits_p0}/85, AllPrim={hits_all}/85, Misses={misses}")


if __name__ == "__main__":
    verify_85()
