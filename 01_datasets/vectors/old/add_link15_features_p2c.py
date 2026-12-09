"""Phase 2-C: Add Proposal 1 15-curriculum link features (4 binary dimensions) to feature_vectors_287.json.

Features added:
  - link_15_물: 0/1 (15교육과정 물리 연계 여부)
  - link_15_화: 0/1 (15교육과정 화학 연계 여부)
  - link_15_생: 0/1 (15교육과정 생명과학 연계 여부)
  - link_15_지: 0/1 (15교육과정 지구과학 연계 여부)
"""

import json
from collections import Counter

FV_PATH = r"c:\Data\01_datasets\vectors\feature_vectors_287.json"
KICE_PATH = r"c:\Data\01_datasets\kice2028_37\processed\json\v2_2_kice_2028_samples.json"
MOCKS_PATH = r"c:\Data\01_datasets\mocks2022_250\processed\json\v2_3_mocks_2022.json"

# Deterministic 25 standards -> {discipline: level} (1=구, 2=Ⅰ, 3=Ⅱ)
DET_LINK: dict[str, dict[str, int]] = {
    "10통과1-01-01": {"물": 1},
    "10통과1-01-02": {"물": 1},
    "10통과1-01-03": {"물": 1},
    "10통과1-01-04": {"물": 1},
    "10통과1-02-01": {"지": 2},
    "10통과1-02-03": {"화": 2},
    "10통과1-02-04": {"화": 2},
    "10통과1-02-06": {"물": 2},
    "10통과1-03-01": {"지": 1},
    "10통과1-03-02": {"지": 2},
    "10통과1-03-03": {"물": 3},
    "10통과1-03-04": {"물": 2},
    "10통과1-03-05": {"생": 3},
    "10통과1-03-06": {"생": 3},
    "10통과2-01-01": {"지": 2},
    "10통과2-01-03": {"화": 2},
    "10통과2-01-04": {"화": 2},
    "10통과2-01-05": {"화": 2},
    "10통과2-02-01": {"생": 2},
    "10통과2-02-02": {"생": 2},
    "10통과2-02-03": {"지": 2},
    "10통과2-02-04": {"물": 2},
    "10통과2-02-05": {"물": 2},
    "10통과2-03-02": {},
    "10통과2-03-03": {},
    "10통과2-03-04": {},
}

ALIGN_15_TO_22_STANDARDS = {"10통과1-02-01", "10통과2-03-02", "10통과2-03-04"}

NEW_SCHEMA = [
    {"name": "link_15_물", "group": "curriculum_15_link", "desc": "15과정 물리 연계 여부 (0/1)"},
    {"name": "link_15_화", "group": "curriculum_15_link", "desc": "15과정 화학 연계 여부 (0/1)"},
    {"name": "link_15_생", "group": "curriculum_15_link", "desc": "15과정 생명과학 연계 여부 (0/1)"},
    {"name": "link_15_지", "group": "curriculum_15_link", "desc": "15과정 지구과학 연계 여부 (0/1)"},
]


def get_full_text(obj: dict) -> str:
    parts = [str(obj.get("stem") or obj.get("question") or "")]
    stim = obj.get("stimuli")
    if isinstance(stim, list):
        for st in stim:
            if isinstance(st, dict):
                parts.append(str(st.get("text", "")))
                if st.get("rows"):
                    parts.append(str(st.get("rows")))
                if st.get("lines"):
                    parts.append(str(st.get("lines")))
    for k in ("passage", "bogi", "options"):
        if obj.get(k):
            parts.append(str(obj.get(k)))
    return " ".join(parts)


def resolve_branching(std: str, text: str, item_feats: dict) -> dict[str, int]:
    res: dict[str, int] = {}
    if std == "10통과1-02-02":
        has_solar = any(w in text for w in ("태양계", "미행성", "원시 지구", "원시 태양", "성운", "마그마 바다"))
        has_star = any(w in text for w in ("핵융합", "초신성", "적색 거성", "적색거성", "주계열", "별의 내부", "빅뱅", "수소와 헬륨"))
        if has_solar:
            res["지"] = 3
        elif has_star:
            res["지"] = 2
        else:
            res["지"] = 2
    elif std == "10통과1-02-05":
        if item_feats.get("disc_생", 0) == 1 or any(w in text for w in ("단백질", "아미노산", "핵산", "DNA", "RNA", "뉴클레오타이드")):
            res["생"] = 3
        if item_feats.get("disc_지", 0) == 1 or any(w in text for w in ("규산염", "사면체", "SiO", "지각")):
            res["지"] = 3
        if not res:
            res["지"] = 3
    elif std == "10통과2-01-02":
        has_evo = any(w in text for w in ("변이", "자연선택", "자연 선택", "항생제", "내성", "적응", "핀치", "진화"))
        has_div = any(w in text for w in ("생물다양성", "생물 다양성", "유전적 다양성", "종 다양성", "생태계 다양성", "보전"))
        if has_evo:
            res["생"] = 3
        elif has_div:
            res["생"] = 2
        else:
            res["생"] = 3
    elif std == "10통과2-02-06":
        if any(w in text for w in ("연료 전지", "수소 연료")):
            res["화"] = max(res.get("화", 0), 3)
        if any(w in text for w in ("조력", "파력", "해양 에너지")):
            res["지"] = max(res.get("지", 0), 3)
        if any(w in text for w in ("효율", "태양광", "태양 전지", "발전", "에너지 전환", "열병합", "전선", "자동차")):
            res["물"] = max(res.get("물", 0), 2)
        if not res:
            res["물"] = 2
    elif std == "10통과2-03-01":
        # 생Ⅰ·Ⅱ 공통; 분자진단(PCR/핵산/항원/항체) 포함 시 생Ⅱ(3), 일반 역학/생태 탐구 시 생Ⅰ(2)
        if any(w in text for w in ("PCR", "중합효소", "핵산", "항원", "항체")):
            res["생"] = 3
        else:
            res["생"] = 2
    return res


def main() -> None:
    with open(FV_PATH, "r", encoding="utf-8") as f:
        fv = json.load(f)
    with open(KICE_PATH, "r", encoding="utf-8") as f:
        kice = {x["id"]: x for x in json.load(f)}
    with open(MOCKS_PATH, "r", encoding="utf-8") as f:
        mocks = {x["id"]: x for x in json.load(f)}
    raw_map = {**kice, **mocks}

    # Remove existing curriculum_15_link cols if re-running idempotently
    new_names = {s["name"] for s in NEW_SCHEMA}
    base_schema = [s for s in fv["vector_schema"] if s["name"] not in new_names]
    base_len = len(base_schema)
    fv["vector_schema"] = base_schema + NEW_SCHEMA
    fv["vector_dim"] = len(fv["vector_schema"])

    counts = {n: Counter() for n in new_names}

    for it in fv["items"]:
        it["vector"] = it["vector"][:base_len]
        raw = it["raw"]
        all_stds = raw.get("standard_ids", []) + raw.get("secondary_standard_ids", [])
        text = get_full_text(raw_map[it["id"]])

        merged: dict[str, int] = {"물": 0, "화": 0, "생": 0, "지": 0}
        for std in all_stds:
            if std in DET_LINK:
                sub = DET_LINK[std]
            else:
                sub = resolve_branching(std, text, it["features"])
            for k, v in sub.items():
                if v > merged[k]:
                    merged[k] = v

        it["features"].pop("has_15_ii", None)
        it["features"].pop("has_15_legacy", None)

        if raw.get("primary_standard") in ALIGN_15_TO_22_STANDARDS:
            vals = {
                f"link_15_{d}": int(it["features"][f"disc_{d}"])
                for d in ("물", "화", "생", "지")
            }
        else:
            vals = {
                "link_15_물": 1 if merged["물"] > 0 else 0,
                "link_15_화": 1 if merged["화"] > 0 else 0,
                "link_15_생": 1 if merged["생"] > 0 else 0,
                "link_15_지": 1 if merged["지"] > 0 else 0,
            }
        for s in NEW_SCHEMA:
            k = s["name"]
            v = vals[k]
            it["features"][k] = v
            it["vector"].append(v)
            counts[k][v] += 1

    fv["phase"] = "phase_2c_link15"
    with open(FV_PATH, "w", encoding="utf-8") as f:
        json.dump(fv, f, ensure_ascii=False, indent=2)

    print(f"Updated {FV_PATH}: {len(fv['items'])} items, dim={fv['vector_dim']} (phase={fv['phase']})")
    for s in NEW_SCHEMA:
        k = s["name"]
        print(f"  {k:16s}: {dict(sorted(counts[k].items()))}")


if __name__ == "__main__":
    main()
