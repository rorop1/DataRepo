import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, r"C:\Workspace\aiglab")
import build_6page_exam_review as b

BASE = b.BASE
SCRATCH = Path(r"C:\Users\rorop1\.gemini\antigravity\brain\7bd525eb-e006-4c28-9ab3-e49855256189\scratch")
REP = json.loads((SCRATCH / "moo_pareto_results.json").read_text(encoding="utf-8"))

# Status tag helper (keep track of bookmark / reserve / non-bookmark / unselected / redesign)
BOOKMARK_SET = {
    "generated_25q/q01_nonmainstream_1.md", "generated_25q/q02_nonmainstream_1.md",
    "generated_25q/q03_nonmainstream_1.md", "generated_25q/q04_nonmainstream_2.md",
    "generated_25q/q05_mainstream.md", "generated_25q/q06_nonmainstream_1.md",
    "generated_25q/q07_nonmainstream_2.md", "generated_25q/q09_mainstream.md",
    "generated_25q/q10_nonmainstream_2.md", "generated_25q/q11_nonmainstream_2.md",
    "generated_25q/q13_nonmainstream_2.md", "generated_25q/q14_mainstream.md",
    "generated_25q/q15_mainstream.md", "generated_25q/q17_nonmainstream_2.md",
    "generated_25q/q18_mainstream.md", "generated_25q/q19_nonmainstream_1.md",
    "generated_25q/q20_mainstream.md", "generated_25q/q21_nonmainstream_1.md",
    "generated_25q/q22_mainstream.md", "generated_25q/q23_mainstream.md",
}
RESERVE_SET = {
    "generated_25q/q01_mainstream.md", "generated_25q/q01_nonmainstream_2.md",
    "generated_25q/q02_mainstream.md", "generated_25q/q02_nonmainstream_2.md",
    "generated_25q/q03_mainstream.md", "generated_25q/q04_mainstream.md",
    "generated_25q/q04_nonmainstream_1.md", "generated_25q/q05_nonmainstream_1.md",
    "generated_25q/q06_mainstream.md", "generated_25q/q06_nonmainstream_2.md",
    "generated_25q/q07_mainstream.md", "generated_25q/q07_nonmainstream_1.md",
    "generated_25q/q09_nonmainstream_1.md", "generated_25q/q09_nonmainstream_2.md",
    "generated_25q/q10_mainstream.md", "generated_25q/q10_nonmainstream_1.md",
    "generated_25q/q11_mainstream.md", "generated_25q/q11_nonmainstream_1.md",
    "generated_25q/q13_nonmainstream_1.md", "generated_25q/q14_nonmainstream_2.md",
    "generated_25q/q15_nonmainstream_2.md", "generated_25q/q17_mainstream.md",
    "generated_25q/q19_mainstream.md", "generated_25q/q20_nonmainstream_1.md",
    "generated_25q/q21_mainstream.md", "generated_25q/q21_nonmainstream_2.md",
    "generated_25q/q22_nonmainstream_2.md", "generated_25q/q23_nonmainstream_1.md",
    "generated_25q/q24_nonmainstream_1.md",
}


def get_status(rel: str) -> str:
    if "redesign" in rel:
        return "★신규변혁"
    if rel.startswith("selected/"):
        return "확정"
    if rel.startswith("unselected/"):
        return "unselected"
    if rel in BOOKMARK_SET:
        return "★북마크"
    if rel in RESERVE_SET:
        return "◆예비"
    return "미북마크"


def render_exam_from_ordered(ordered_rels, out_path: Path, title: str, subtitle_pills: list[str], score_overrides: dict | None = None):
    assert len(ordered_rels) == 25, f"Expected 25 items, got {len(ordered_rels)}"
    score_overrides = score_overrides or {}
    items = {}
    for qnum, rel in enumerate(ordered_rels, 1):
        p = BASE / rel
        raw = p.read_text(encoding="utf-8")
        meta, body = b.parse_frontmatter(raw)
        sec_q, sec_ans, sec_memo, ans_short = b.extract_sections(body)
        if rel in score_overrides:
            sc = score_overrides[rel]
        elif meta.get("score") not in (None, ""):
            sc = float(meta["score"])
        elif "catalase" in rel or "redox" in rel:
            sc = 2.5
        else:
            sc = 2.0

        std = meta.get("primary_standard", "")
        sec_stds = meta.get("secondary_standards", [])
        if isinstance(sec_stds, str):
            sec_stds = [sec_stds] if sec_stds else []

        items[qnum] = {
            "qnum": qnum,
            "file": Path(rel).name,
            "status": get_status(rel),
            "title": meta.get("title", ""),
            "score": sc,
            "std": std,
            "sec_stds": sec_stds,
            "sp": meta.get("sp_primary", ""),
            "hops": meta.get("hops", ""),
            "ans_short": ans_short,
            "q_html": b.md_to_html(sec_q),
            "ans_html": b.md_to_html(sec_ans),
            "memo_html": b.md_to_html(sec_memo),
        }

    html_out = b.build_html(items)
    # Customize title and toolbar pills
    html_out = html_out.replace("<title>통합과학 25문항 6페이지 검수지</title>", f"<title>{title}</title>")
    html_out = html_out.replace("<span>통합과학 25문항 6페이지 검수지</span>", f"<span>{title}</span>")
    html_out = html_out.replace(
        '<div class="p1-center">통합과학 25문항 6페이지 검수지 (총 50.0점)</div>',
        f'<div class="p1-center">{title} (총 {sum(it["score"] for it in items.values()):.1f}점)</div>',
    )
    # Replace the 3 hardcoded pills
    old_pills = (
        '      <span class="tb-pill">★북마크 20 + 확정 4 (Q12·23·24·25)</span>\n'
        '      <span class="tb-pill tb-warn">Q16: ◆예비북마크(q24_nonmainstream_1) 반영</span>\n'
        '      <span class="tb-pill">6쪽: 지1(Q22)·생2(Q23·24)·화1(Q25)</span>'
    )
    new_pills = "\n".join(
        f'      <span class="tb-pill{" tb-warn" if i == 1 else ""}">{txt}</span>'
        for i, txt in enumerate(subtitle_pills)
    )
    html_out = html_out.replace(old_pills, new_pills)

    out_path.write_text(html_out, encoding="utf-8")
    total_sc = sum(it["score"] for it in items.values())
    ans_cnt = Counter(re.search(r"[①②③④⑤]", it["ans_short"]).group(0) for it in items.values() if re.search(r"[①②③④⑤]", it["ans_short"]))
    print(f"OK: {out_path.name} | score={total_sc:.1f} | ans={dict(sorted(ans_cnt.items()))}")
    print("  Page 6:", [(q, items[q]["std"], items[q]["score"], items[q]["file"]) for q in (22, 23, 24, 25)])


# 1) Proposal A (exact 50.0pt Pareto balanced from MOO)
prop_a_ordered = [rel for _, rel, _, _ in REP["proposal_A"]["ordered"]]
render_exam_from_ordered(
    prop_a_ordered,
    BASE / "exam_25q_6pages_proposal_A.html",
    title="통합과학 25문항 6페이지 — 파레토 제안 A (무결성·균형 50.0점)",
    subtitle_pills=[
        "MOO 파레토 최적안 A · F1=93.0 · F6=82.31 (실측 트렌드 3개)",
        "미북마크 2문항 투입 (q15_nonmainstream_1 · q20_nonmainstream_2)",
        "6쪽: 생2(Q22 감염병·Q24 DNA) · 지1(Q23 탄소순환) · 화1(Q25 산화환원)",
    ],
)

# 2) Proposal B (Pareto #1: avg6=74.28, unselected catalase_v3 3-hop killer + 40yr CO2 + marine extinction)
# Build ordered list cleanly following SLOT_01~08:
prop_b_ordered = [
    # Page 1 (Q01~Q04): SLOT_01 (1.5pt x 4)
    "generated_25q/q01_nonmainstream_2.md",   # Q01 1.5 규소 불순물
    "generated_25q/q02_nonmainstream_1.md",   # Q02 1.5 서빙 로봇
    "generated_25q/q03_nonmainstream_1.md",   # Q03 1.5 측정기 물리량
    "generated_25q/q04_nonmainstream_2.md",   # Q04 1.5 판구조론 (SLOT_01 복귀)
    # Page 2 (Q05~Q08): SLOT_01(1) + SLOT_03(3)
    "generated_25q/q05_nonmainstream_1.md",   # Q05 1.5 규산염 3종
    "generated_25q/q06_mainstream.md",        # Q06 2.0 습지 생태계
    "generated_25q/q07_mainstream.md",        # Q07 2.0 대멸종 해양생물 과의 수
    "selected/2026-12-15_nonmainstream_natural_selection_foodchain_B.md", # Q08 2.0 가뭄 자연선택
    # Page 3 (Q09~Q13): SLOT_02(2) + SLOT_04(1) + SLOT_06(2)
    "generated_25q/q09_mainstream.md",        # Q09 2.5 전자기 유도
    "generated_25q/q10_nonmainstream_2.md",   # Q10 1.5 어림·단위
    "generated_25q/q11_nonmainstream_1.md",   # Q11 1.5 태양 온도·에너지 전환
    "selected/2026-12-15_0104_nonmainstream_litmus_ion_migration.md", # Q12 2.0 리트머스 이온이동
    "generated_25q/q13_nonmainstream_2.md",   # Q13 2.5 뉴턴 산꼭대기
    # Page 4 (Q14~Q17): SLOT_04(2) + SLOT_07(2)
    "generated_25q/q14_mainstream.md",        # Q14 2.0 화학결합
    "generated_25q/q23_nonmainstream_1.md",   # Q15 2.5 알칼리·할로젠 (구 23)
    "generated_25q/q24_nonmainstream_1.md",   # Q16 2.5 자동차 충돌 힘-시간 (구 24)
    "generated_25q/q17_nonmainstream_2.md",   # Q17 2.0 발열·흡열
    # Page 5 (Q18~Q21): SLOT_02(1) + SLOT_05(1) + SLOT_07(2)
    "generated_25q/q18_mainstream.md",        # Q18 1.5 에너지 효율
    "generated_25q/q19_nonmainstream_1.md",   # Q19 2.5 DNA 전사 3홉
    "generated_25q/q20_nonmainstream_2.md",   # Q20 2.0* 두 별 최종 내부 구조 (2.5->2.0 보정으로 50.0 맞춤)
    "generated_25q/q21_mainstream.md",        # Q21 2.0 복사 평형·40년 CO2 시계열
    # Page 6 (Q22~Q25): 지1 · 생2 · 화1 (SLOT_05/08 킬러!)
    "generated_25q/q22_nonmainstream_2.md",   # Q22 2.0 생물/감염병 모기·기온 시계열
    "generated_25q/q15_mainstream.md",        # Q23 2.5 지구 물의 순환·해수 성층
    "unselected/2026-12-15_mainstream_metabolism_energy_catalase_v3.md", # Q24 2.5 생물 카탈레이스 3홉 킬러
    "selected/2026-12-15_0103_nonmainstream_redox_stacked_bar.md",       # Q25 2.5 화학 산화환원 3홉 킬러
]
render_exam_from_ordered(
    prop_b_ordered,
    BASE / "exam_25q_6pages_proposal_B.html",
    title="통합과학 25문항 6페이지 — 파레토 제안 B (1위 · 3홉 킬러·실측 트렌드 극대화)",
    subtitle_pills=[
        "MOO 파레토 1위 (avg6=74.28) · F1=97.0 · F3=69.64 · F6=83.44",
        "unselected 3홉 효소(카탈레이스) + 40년 CO₂ + 모기 시계열 투입",
        "6쪽: 생2(Q22 감염병·Q24 카탈레이스) · 지1(Q23 해수성층) · 화1(Q25 산화환원)",
    ],
    score_overrides={"generated_25q/q20_nonmainstream_2.md": 2.0},
)

# 3) Proposal B + Redesign (Target 3선 반영: 판구조론 6쪽 SLOT_08 3홉 지구 킬러 + AI 빅데이터 시계열 SLOT_05!)
prop_b_redesign_ordered = [
    # Page 1 (Q01~Q04): SLOT_01 (1.5pt x 4)
    "generated_25q/q01_nonmainstream_2.md",   # Q01 1.5 규소 불순물
    "generated_25q/q05_nonmainstream_1.md",   # Q02 1.5 규산염 3종
    "generated_25q/q03_nonmainstream_1.md",   # Q03 1.5 측정기 물리량
    "generated_25q/q10_nonmainstream_2.md",   # Q04 1.5 어림·단위
    # Page 2 (Q05~Q08): SLOT_02/03 (1.5pt + 2.0pt x 3)
    "generated_25q/q11_nonmainstream_1.md",   # Q05 1.5 태양 온도·에너지 전환
    "generated_25q/q06_mainstream.md",        # Q06 2.0 습지 생태계
    "generated_25q/q07_mainstream.md",        # Q07 2.0 대멸종 해양생물 과의 수
    "selected/2026-12-15_nonmainstream_natural_selection_foodchain_B.md", # Q08 2.0 가뭄 자연선택
    # Page 3 (Q09~Q13): SLOT_02/04/06
    "generated_25q/q09_mainstream.md",        # Q09 2.0* 전자기 유도
    "generated_25q/q18_mainstream.md",        # Q10 1.5 에너지 효율
    "generated_25q/q14_mainstream.md",        # Q11 2.0 화학결합
    "selected/2026-12-15_0104_nonmainstream_litmus_ion_migration.md", # Q12 2.0 리트머스 이온이동
    "generated_25q/q13_nonmainstream_2.md",   # Q13 2.0* 뉴턴 산꼭대기
    # Page 4 (Q14~Q17): SLOT_04/07 (감염병 생활하수 빅데이터 4쪽 이동!)
    "generated_25q/q14_redesign_wastewater_covid_slot04.md", # Q14 2.0 ★신규변혁 생활하수 코로나19 바이러스 농도 vs 확진자 시계열
    "generated_25q/q23_nonmainstream_1.md",   # Q15 2.5 알칼리·할로젠
    "generated_25q/q24_nonmainstream_1.md",   # Q16 2.5 자동차 충돌 힘-시간
    "generated_25q/q17_nonmainstream_2.md",   # Q17 2.0 발열·흡열
    # Page 5 (Q18~Q21): SLOT_05/07 (실측 빅데이터 트렌드 집결!)
    "generated_25q/q20_nonmainstream_2.md",   # Q18 2.0* 두 별 최종 내부 구조
    "generated_25q/q15_mainstream.md",        # Q19 2.0* 물의 순환·해수 성층
    "generated_25q/q21_mainstream.md",        # Q20 2.0 복사 평형·40년 CO2 시계열
    "generated_25q/q21_redesign_ai_bigdata_slot05.md", # Q21 2.0 ★신규변혁 AI·IoT 스마트 전력망(은닉·기울기 반증형)
    # Page 6 (Q22~Q25): 생2(DNA 전사 3홉 + 카탈레이스 3홉) · 지1(판구조론 단일평면도 3홉) · 화1(산화환원 3홉)
    "generated_25q/q19_nonmainstream_1.md",   # Q22 2.5 생물 DNA 전사 3홉 킬러
    "generated_25q/q23_redesign_plate_tectonics_slot08.md", # Q23 2.5 ★신규변혁 판구조론 단일 평면도 3홉 지구 킬러
    "unselected/2026-12-15_mainstream_metabolism_energy_catalase_v3.md", # Q24 2.5 생물 카탈레이스 3홉 킬러 (유지)
    "selected/2026-12-15_0103_nonmainstream_redox_stacked_bar.md",       # Q25 2.5 화학 산화환원 3홉 킬러 (유지)
]
render_exam_from_ordered(
    prop_b_redesign_ordered,
    BASE / "exam_25q_6pages_proposal_B_redesign.html",
    title="통합과학 25문항 6페이지 — 제안 B + DCI·SP/Block ABC 신규 변혁 통합안",
    subtitle_pills=[
        "신규변혁 3문항: Q14(생활하수 KOWAS) · Q21(AI 기울기반증) · Q23(판구조론 평면도 3홉)",
        "KICE28 실측 트렌드 3축 완성 (Q14 생활하수 · Q20 40년 CO₂ · Q21 AI 전력망)",
        "6쪽 2.5×4 킬러: 생2(Q22 DNA·Q24 카탈레이스) · 지1(Q23 판구조론) · 화1(Q25 산화환원)",
    ],
    score_overrides={
        "generated_25q/q09_mainstream.md": 2.0,
        "generated_25q/q13_nonmainstream_2.md": 2.0,
        "generated_25q/q15_mainstream.md": 2.0,
        "generated_25q/q20_nonmainstream_2.md": 2.0,
    },
)
