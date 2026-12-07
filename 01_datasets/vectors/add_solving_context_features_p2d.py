"""Phase 2-D: Add 4 solving-process & context features to feature_vectors_287.json.

Features added (group: "solving_context"):
  - has_calculation:       0/1 (quantitative calculation / ratio / formula evaluation required)
  - is_multi_material:     0/1 ((가)/(나) multi-panel, table+graph combo, or >=2 figures)
  - is_experiment_design:  0/1 (experiment / inquiry design / variable control context)
  - has_realworld_context: 0/1 (real-world / STS / technology / climate / society context)
"""

import json
import re
from collections import Counter

FV_PATH = r"c:\Data\01_datasets\vectors\feature_vectors_287.json"
KICE_PATH = r"c:\Data\01_datasets\kice2028_37\processed\json\v2_2_kice_2028_samples.json"
MOCKS_PATH = r"c:\Data\01_datasets\mocks2022_250\processed\json\v2_3_mocks_2022.json"

NEW_SCHEMA = [
    {
        "name": "has_calculation",
        "group": "solving_context",
        "desc": "정량 계산·비율·공식 대입 요구 여부 (0/1)",
    },
    {
        "name": "is_multi_material",
        "group": "solving_context",
        "desc": "복합 자료 통합 여부: (가)/(나) 비교, 표+그래프 동시 제시, 또는 그림 2개 이상 (0/1)",
    },
    {
        "name": "is_experiment_design",
        "group": "solving_context",
        "desc": "실험·탐구 설계 및 변인 통제 맥락 여부 (0/1)",
    },
    {
        "name": "has_realworld_context",
        "group": "solving_context",
        "desc": "일상생활·신기술·기후·사회 윤리(STS) 맥락 결합 여부 (0/1)",
    },
]

CALC_KW_RE = re.compile(
    r"(몇\s*배|비율|값은|크기는|구하|계산|속력|가속도|운동량|충격량|"
    r"효율\(%?\)|농도|몰|질량비|밀도|전압|전류|전력|열량|에너지\s*전환\s*효율)"
)
CALC_UNIT_RE = re.compile(
    r"(\d+\s*(m/s|kg|N|J|W|V|A|Ω|%|g|L|mol|cm|km|초|분|시간|℃|K|배)|"
    r"[A-Z]\s*/\s*[A-Z]|\d+\s*/\s*\d+)"
)
EXP_RE = re.compile(
    r"(실험|탐구\s*과정|탐구\s*설계|대조군|변인|조작\s*변인|통제\s*변인|"
    r"시험관|비커|플라스크|가설|결론\s*도출|측정\s*결과)"
)
REALWORLD_RE = re.compile(
    r"(일상생활|생활\s*속|기후\s*변화|지구\s*온난화|온실\s*효과|사막화|"
    r"신재생|태양광|연료\s*전지|빅데이터|인공지능|AI|로봇|IoT|스마트|센서|"
    r"감염병|백신|항생제|내성|미세먼지|플라스틱|재활용|친환경|윤리|사회적|"
    r"안전|에어백|범퍼|헬멧)"
)


def get_question_text(raw_obj: dict, include_bogi_choices: bool = True) -> str:
    q = raw_obj.get("question", {})
    parts = [
        str(q.get("stem", "")),
        str(q.get("stimuli", "")),
        str(q.get("figure_description", "")),
    ]
    if include_bogi_choices:
        parts.append(str(q.get("bogi", "")))
        parts.append(str(q.get("choices", "")))
    return " ".join(parts)


def main() -> None:
    with open(FV_PATH, "r", encoding="utf-8") as f:
        fv = json.load(f)
    with open(KICE_PATH, "r", encoding="utf-8") as f:
        kice = {x["id"]: x for x in json.load(f)}
    with open(MOCKS_PATH, "r", encoding="utf-8") as f:
        mocks = {x["id"]: x for x in json.load(f)}
    raw_map = {**kice, **mocks}

    # Remove existing solving_context cols if re-running idempotently
    new_names = {s["name"] for s in NEW_SCHEMA}
    base_schema = [s for s in fv["vector_schema"] if s["name"] not in new_names]
    base_len = len(base_schema)
    fv["vector_schema"] = base_schema + NEW_SCHEMA
    fv["vector_dim"] = len(fv["vector_schema"])

    counts = {n: Counter() for n in new_names}

    for it in fv["items"]:
        it["vector"] = it["vector"][:base_len]
        raw_obj = raw_map[it["id"]]
        feats = it["features"]

        full_txt = get_question_text(raw_obj, include_bogi_choices=True)
        stim_txt = get_question_text(raw_obj, include_bogi_choices=False)

        has_calc = int(
            bool(CALC_KW_RE.search(full_txt))
            and (
                bool(CALC_UNIT_RE.search(full_txt))
                or feats.get("mat_num_table", 0) == 1
            )
        )
        is_multi_mat = int(
            ("(가)" in stim_txt and "(나)" in stim_txt)
            or (
                feats.get("fmt_표", 0) == 1
                and feats.get("fmt_그래프", 0) == 1
            )
            or feats.get("fig_count", 0) >= 2
        )
        is_exp = int(bool(EXP_RE.search(full_txt)))
        has_real = int(bool(REALWORLD_RE.search(full_txt)))

        vals = {
            "has_calculation": has_calc,
            "is_multi_material": is_multi_mat,
            "is_experiment_design": is_exp,
            "has_realworld_context": has_real,
        }
        for s in NEW_SCHEMA:
            k = s["name"]
            v = vals[k]
            feats[k] = v
            it["vector"].append(v)
            counts[k][v] += 1

    fv["phase"] = "phase_2d_solving_context"

    with open(FV_PATH, "w", encoding="utf-8") as f:
        json.dump(fv, f, ensure_ascii=False, indent=2)

    print(
        f"Updated {FV_PATH}: {len(fv['items'])} items, dim={fv['vector_dim']} (phase={fv['phase']})"
    )
    for s in NEW_SCHEMA:
        k = s["name"]
        print(f"  {k:22s}: {dict(sorted(counts[k].items()))}")


if __name__ == "__main__":
    main()
