#!/usr/bin/env python3
"""V2-2 Extraction & Verification Pipeline for 01_Main Sample (37 KICE 2028 items).

Reads read-only PDFs from:
  G:\\내 드라이브\\Data\\raw\\01_Main Sample\\
Validates against V1:
  G:\\내 드라이브\\Data\\processed\\rubric\\v1\\domains.json
  G:\\내 드라이브\\Data\\processed\\rubric\\v1\\standards.json
Writes:
  G:\\내 드라이브\\Data\\processed\\rubric\\v2\\v2_2_kice_2028_samples.json
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from pathlib import Path
from typing import Any

import pdfplumber
from PIL import Image

BASE_DIR = Path(__file__).resolve().parents[4]
RAW_DIR = BASE_DIR / "01_datasets" / "kice2028_37" / "raw"
PROCESSED_DIR = BASE_DIR / "01_datasets" / "kice2028_37" / "processed"
V1_DIR = BASE_DIR / "02_curriculum" / "standards"
V2_DIR = PROCESSED_DIR / "json"
IMAGES_DIR = PROCESSED_DIR / "images"
FIGURES_SUBDIR = Path("figures")
FIGURES_DIR = PROCESSED_DIR / FIGURES_SUBDIR

EXAM_PDF = RAW_DIR / "2028학년도_수능_예시문항_평가원_통합과학_문제지.pdf"
ANSWER_PDF = RAW_DIR / "2028학년도_수능_예시문항_평가원_통합과학_정답표.pdf"
GUIDE_PDF = RAW_DIR / "2028예시문항안내자료집_최종.1.1.pdf"
DRAFT_PDF = RAW_DIR / "[붙임] 2028 대학입시제도 개편안에 따른 통합사회·통합과학 예시문항 안내_★.2.pdf"
OUT_JSON = V2_DIR / "v2_2_kice_2028_samples.json"

SECONDARY_STANDARD_MAP: dict[str, list[str]] = {
    "kice-2028-sample-01": ["10통과2-02-03"],
    "kice-2028-sample-02": ["10통과1-01-01"],
    "kice-2028-sample-13": ["10통과1-02-02"],
    "kice-2028-sample-14": ["10통과1-02-03"],
    "kice-2028-draft-09": ["10통과2-01-04"],
    "kice-2028-draft-12": ["10통과1-01-04"],
}

SECONDARY_STANDARD_RATIONALE: dict[str, str] = {
    "kice-2028-sample-01": "표의 해양쓰레기·외래생물 유입과 생태계 평형(10통과2-02-02)이 중심이지만, 표의 ㉠ ‘지구 온난화’와 <보기> ㄷ(‘기온 상승으로 북극이끼 서식지 상실’)이 10통과2-02-03(지구온난화가 지구 환경에 미치는 영향)과 직접 겹친다.",
    "kice-2028-sample-02": "1 m 측정 표준의 변천(10통과1-01-03)이 공식 매핑이나, 진공에서 빛이 진행하는 거리를 이용한 현대적 길이 측정 방법과 시간 측정 기술 필요성(<보기> ㄴ)을 직접 물어 10통과1-01-01과 경계가 겹친다.",
    "kice-2028-sample-13": "우주 구성 원소와 별 S 스펙트럼 분석(10통과1-02-01)으로만 분류되어 있으나, <보기> ㄴ(‘우주를 구성하는 ㉡의 대부분은 별 내부의 핵융합 반응으로 만들어졌다’)이 10통과1-02-02의 핵심 성취기준을 직접 평가한다.",
    "kice-2028-sample-14": "공유·이온 결합 물질의 전기 전도성(10통과1-02-04)만 매핑되어 있으나, 문항 전반의 2·3주기 전자껍질 전자 배치 규칙과 <보기> ㄱ(‘전자 2개를 잃어 Ne 전자 배치 형성’)은 10통과1-02-03의 핵심 내용이다.",
    "kice-2028-draft-09": "공식 매핑은 공유 결합(10통과1-02-04)과 효소·물질대사(10통과1-03-05) 2건이지만, [가설 2] ‘과산화 수소수는 산성을 띨 것이다’와 <보기> ㄷ(BTB 지시약 색 변화 비교)이 10통과2-01-04(산·염기 특징과 지시약)에 직접 해당한다.",
    "kice-2028-draft-12": "공식 안내상 빅데이터 활용(10통과2-03-02)으로 분류되었으나, 실제로는 디지털 센서로 교실 내 기온·기압·습도 변화를 측정하고 스마트 기기로 디지털 데이터를 수집·그래프화하는 과정이 10통과1-01-04(디지털 정보 변환)와도 강하게 겹친다.",
}


def build_standard_tagging(item_id: str) -> dict[str, Any]:
    """Build standard_tagging metadata matching v2_3 schema."""
    rationale = SECONDARY_STANDARD_RATIONALE.get(item_id)
    return {
        "method": "kice_official",
        "confidence": "medium" if rationale else "high",
        "rationale": rationale,
    }

# HWP / PDF math Unicode normalization map
UNICODE_REPLACEMENTS = str.maketrans({
    "": ",",
    "": ".",
    "": "/",
    "": "<",
    "": ">",
    "": "=",
    "": "+",
    "": "-",
    "×": "×",
    "÷": "÷",
    "⋅": "·",
    "∙": "·",
    "󰠐": "|",
    "󰋯": "•",
    "": "•",
    "": "(",
    "": ")",
    "": "l",
    "": "x",
    "": "y",
    "": "z",
    "": "d",
    "": "t",
    "": "v",
    "": "g",
    "": "n",
    "": "p",
    "": "q",
    "": "A",
    "": "B",
    "": "C",
    "": "D",
    "": "E",
    "": "F",
    "": "G",
    "": "H",
    "": "I",
    "": "J",
    "": "K",
    "": "L",
    "": "M",
    "": "N",
    "": "O",
    "": "P",
    "": "Q",
    "": "R",
    "": "S",
    "": "T",
    "": "U",
    "": "V",
    "": "W",
    "": "X",
    "": "Y",
    "": "Z",
    "": "0",
    "": "1",
    "": "2",
    "": "3",
    "": "4",
    "": "5",
    "": "6",
    "": "7",
    "": "8",
    "": "9",
})

# Visually transcribed embedded-image / figure stimuli for the 12 draft items (Option A)
DRAFT_VISUAL_STIMULI: dict[int, list[dict[str, Any]]] = {
    1: [
        {
            "kind": "table",
            "title": "지구, 동물 세포, 리튬(Li) 원자의 핵 비교 자료",
            "rows": [
                {"구분": "지구", "모형": "지구 내부 단면 모형(중심부 '핵' 표시)", "핵의 지름(m)": "x"},
                {"구분": "동물 세포", "모형": "동물 세포 모형(내부 구형 '핵' 표시)", "핵의 지름(m)": "y"},
                {"구분": "리튬(Li) 원자", "모형": "중심 +3 원자핵과 2개·1개 전자 껍질 모형", "핵의 지름(m)": "z"},
            ],
        },
        {
            "kind": "dialogue",
            "lines": [
                {"speaker": "학생 A", "text": "핵의 지름은 모두 길이에 해당하는 기본량으로 나타내."},
                {"speaker": "학생 B", "text": "x > y > z야."},
                {"speaker": "학생 C", "text": "핵의 부피는 핵의 지름과 같은 단위로 표현돼."},
            ],
        },
    ],
    2: [
        {
            "kind": "figure_description",
            "text": "(가) 고온의 기체 방전관에서 관찰한 수소, 헬륨, 탄소의 방출 선 스펙트럼. (나) 별 S의 연속 스펙트럼 위에 검은 흡수선이 나타난 흡수 스펙트럼으로, 수소·헬륨의 스펙트럼 선 위치는 모두 일치하나 탄소의 일부 선 위치는 나타나지 않음.",
        }
    ],
    3: [
        {
            "kind": "passage",
            "text": "(가) 그림과 같이 쇠구슬 발사 장치와 모눈종이를 설치하고 동일한 쇠구슬 A와 B를 준비한다.\n(나) 쇠구슬 발사 장치를 이용해 A를 가만히 떨어뜨리는 순간 B를 수평 방향으로 발사하고, A와 B의 운동을 스마트 기기로 촬영한다.\n(다) 운동 분석 프로그램을 이용해 A, B의 시간에 따른 연직 방향과 수평 방향의 운동을 그래프로 각각 나타낸다.\n[실험 결과] Ⅰ, Ⅱ, Ⅲ은 (다)의 결과 중 일부를 나타낸 것이다. (Ⅰ: 시간-이동 거리 아래로 볼록 포물선, Ⅱ: 시간-속력 일정한 수평 직선, Ⅲ: 시간-속력 원점을 지나는 비례 직선)",
        }
    ],
    4: [
        {
            "kind": "passage",
            "text": "[실험 과정]\n(가) 그림과 같이 코일에 검류계를 연결한다.\n(나) 자석의 N극을 아래로 하고, 코일로부터 높이 h에서 코일의 중심축을 따라 자석을 가만히 놓는다. (p점은 코일 위쪽 진입 직전, q점은 코일 아래쪽 통과 직후 위치)\n(다) 자석의 N극이 p점을 지나는 순간 검류계 바늘이 움직이는 방향을 관찰한다.\n(라) 자석의 S극이 q점을 지나는 순간 검류계 바늘이 움직이는 방향을 관찰한다.\n[실험 결과] (다)의 결과: 검류계 바늘이 (+) 방향으로 약 5눈금 움직임.",
        }
    ],
    5: [
        {
            "kind": "passage",
            "text": "[가설] 지구 및 생명 현상에서 산화 환원 반응이 일어나면 [ ㉠ ]\n[탐구 과정] 산화 환원과 관련한 지구 및 생명 현상 (가)~(다)에서 일어나는 산화 환원 반응의 화학 반응식과 이 반응이 일어날 때 주위로 열을 흡수 또는 방출하는지 조사한다. ((가) 호상철광층의 형성, (나) 식물의 광합성, (다) 산화 헤모글로빈의 형성)\n[결론] 가설은 옳다.",
        },
        {
            "kind": "table",
            "title": "[탐구 결과]",
            "rows": [
                {"현상": "(가)", "화학 반응식": "4Fe + 3O2 -> 2Fe2O3", "열의 출입": "방출"},
                {"현상": "(나)", "화학 반응식": "6CO2 + 6H2O -> C6H12O6 + 6O2", "열의 출입": "(빈칸)"},
                {"현상": "(다)", "화학 반응식": "Hb + O2 -> HbO2", "열의 출입": "방출"},
            ],
        },
    ],
    6: [
        {
            "kind": "passage",
            "text": "(가) HCl 수용액과 NaOH 수용액을 각각 50mL 준비한다.\n(나) (가)에서 준비한 두 가지 수용액의 부피를 표와 같이 달리하여 혼합한 용액 Ⅰ~Ⅲ을 만들고, 각 혼합 용액의 최고 온도를 측정한다.\n(다) Ⅰ~Ⅲ에 BTB 용액을 각각 2~3방울 넣은 후 혼합 용액의 색을 관찰한다.",
        },
        {
            "kind": "table",
            "title": "혼합 용액 Ⅰ~Ⅲ 부피표",
            "rows": [
                {"혼합 용액": "Ⅰ", "HCl 수용액의 부피(mL)": "15", "NaOH 수용액의 부피(mL)": "5"},
                {"혼합 용액": "Ⅱ", "HCl 수용액의 부피(mL)": "10", "NaOH 수용액의 부피(mL)": "10"},
                {"혼합 용액": "Ⅲ", "HCl 수용액의 부피(mL)": "5", "NaOH 수용액의 부피(mL)": "15"},
            ],
        },
        {
            "kind": "table",
            "title": "[실험 결과 및 자료]",
            "rows": [
                {"혼합 용액": "Ⅰ", "최고 온도(℃)": "t1", "혼합 용액의 색": "㉠", "이온 모형": "(빈칸)", "모든 이온 수": "12N"},
                {"혼합 용액": "Ⅱ", "최고 온도(℃)": "(빈칸)", "혼합 용액의 색": "파란색", "이온 모형": "▲ 2개, ● 2개, ■ 4개 (총 8개)", "모든 이온 수": "x"},
                {"혼합 용액": "Ⅲ", "최고 온도(℃)": "t2", "혼합 용액의 색": "(빈칸)", "이온 모형": "(빈칸)", "모든 이온 수": "y"},
            ],
        },
    ],
    7: [
        {
            "kind": "passage",
            "text": "[탐구 과정]\n(가) 부피가 500mL로 동일한 페트병 A와 B를 준비하여 20℃의 물을 각각 250mL씩 채운다.\n(나) 물과 반응하면 이산화 탄소가 발생하는 고체 조각 2개를 B에만 넣은 직후, 근거리 무선 통신 온도계를 끼운 고무마개로 A와 B의 입구를 막는다.\n(다) 빛의 세기가 일정한 백열전등을 설치하고, 전등으로부터 20cm 떨어진 곳에 A와 B를 나란히 놓는다.\n(라) 근거리 무선 통신 온도계를 스마트 기기에 연결하고 전등을 켠 후, A와 B에서 나타나는 온도를 1분 간격으로 10분 동안 측정한다.\n(마) (라)에서 측정한 각각의 페트병 내의 온도 변화를 ㉠과 ㉡의 그래프로 나타낸다.\n[탐구 결과] 경과 시간(0~10분)에 따른 온도 그래프: ㉠(점선)이 ㉡(실선)보다 더 높은 온도(약 29℃ vs 약 26℃)로 상승함.\n[결론] 대기 중 이산화 탄소의 양이 많을수록 온실 효과는 ( ㉮ )된다.",
        }
    ],
    8: [
        {
            "kind": "passage",
            "title": "내연 기관 자동차와 전기 자동차의 에너지 전환",
            "text": "• ㉠ 내연 기관에서 사용하는 화석 연료에는 모두 탄소(C)가 포함됨.\n• 내연 기관 자동차: 공급받은 연료의 에너지 100E0 -> 발생한 열에너지 79E0, 장치에 필요한 전기 에너지 E0, 주행에 사용하는 에너지 20E0.\n• 전기 자동차: 공급받은 전기 에너지 25E0 -> 발생한 열에너지 8E0, 장치에 필요한 전기 에너지 E0, 주행에 사용하는 에너지 16E0.",
        },
        {
            "kind": "dialogue",
            "lines": [
                {"speaker": "학생 A", "text": "㉠이 연소하는 과정에서 온실 기체가 발생해."},
                {"speaker": "학생 B", "text": "공급받은 에너지를 주행에 사용하는 에너지로 전환하는 과정에서의 에너지 효율은 내연 기관 자동차가 전기 자동차보다 커."},
                {"speaker": "학생 C", "text": "같은 양의 에너지를 공급받았을 때 버려지는 열에너지가 많을수록 에너지 효율은 낮아져."},
            ],
        },
    ],
    9: [
        {
            "kind": "passage",
            "text": "[가설 1] 감자즙에는 ⓐ 과산화 수소 분해 반응을 촉진하는 효소가 있을 것이다.\n[가설 2] 과산화 수소수는 산성을 띨 것이다.\n[준비물] 4홈판, 스포이트, 과산화 수소수, 감자즙, BTB 용액\n[실험 과정] (가) 4홈판의 A~C에는 각각 과산화 수소수 3mL를 넣고, D에는 증류수 3mL를 넣는다. (나) A에는 증류수, B에는 감자즙, C와 D에는 각각 BTB 용액을 2~3방울 넣는다. (다) A~D에서 기포 생성 여부와 용액의 색 변화를 관찰한다.",
        },
        {
            "kind": "table",
            "title": "[실험 결과]",
            "rows": [
                {"구분": "A (과산화 수소수+증류수)", "기포 생성 여부": "생성 안 됨", "색깔": "투명"},
                {"구분": "B (과산화 수소수+감자즙)", "기포 생성 여부": "생성됨", "색깔": "?"},
                {"구분": "C (과산화 수소수+BTB 용액)", "기포 생성 여부": "생성 안 됨", "색깔": "노란색"},
                {"구분": "D (증류수+BTB 용액)", "기포 생성 여부": "생성 안 됨", "색깔": "녹색"},
            ],
        },
    ],
    10: [
        {
            "kind": "passage",
            "text": "• X 감수성 세균은 항생제에 노출되었을 때 죽을 가능성이 높다.\n• 항생제 X에 대한 내성은 돌연변이에 의해 생기고, 다음 세대로 유전된다.\n• X가 없는 조건에서 X 내성 세균과 X 감수성 세균의 증식 속도는 동일하다.\n• 그림은 X 처리 여부에 따라 X 내성 세균과 X 감수성 세균의 비율이 변화하는 과정을 나타낸 것이다. ((가)에 X 내성 세균 2개와 X 감수성 세균 8개 -> 'X 처리' 후 (나)에 X 내성 세균 2개와 X 감수성 세균 1개 -> 'X 처리 안 함' 후 (다) '?')",
        }
    ],
    11: [
        {
            "kind": "passage",
            "text": "• ⓐ의 합성에 이용되는 아미노산은 약 20종류이다.\n• ⓐ를 구성하는 아미노산의 종류와 결합 순서는 ⓑ에 있는 유전정보에 의해 결정된다. ⓑ에서 연속된 2개의 염기가 1개의 아미노산에 대한 정보를 갖는다면 최대 16종류의 아미노산을 지정할 수 있고, 연속된 3개의 염기가 1개의 아미노산에 대한 정보를 갖는다면 최대 64종류의 아미노산을 지정할 수 있다.\n• 오른쪽 모식도: DNA(이중 나선) -> RNA(단일 가닥) -> 단백질(아미노산 사슬).",
        }
    ],
    12: [
        {
            "kind": "passage",
            "text": "(가) 어느 날 오후, 교실 내의 기온, 기압, 절대 습도, 이슬점을 측정하는 디지털 센서를 설치한다.\n(나) 디지털 센서와 스마트 기기를 근거리 무선 통신으로 연결한 후, 스마트 기기가 기상 데이터를 30초 간격으로 수신하도록 설정한다.\n(다) 스마트 기기에 기록된 <자료 1>의 기상 데이터를 이용하여 <자료 2>와 같이 ( ㉠ )하고, <자료 2>의 경향성을 해석한다.\n[결론] 공기 중 단위 부피당 수증기량(절대 습도)이 많을수록 이슬점은 대체로 ( ㉡ )한다.",
        },
        {
            "kind": "table",
            "title": "<자료 1> 기상 데이터",
            "rows": [
                {"연번": "1", "기온(℃)": "27.7", "기압(hPa)": "997.5", "절대 습도(g/m3)": "11.2", "이슬점(℃)": "12.8"},
                {"연번": "110", "기온(℃)": "26.9", "기압(hPa)": "997.5", "절대 습도(g/m3)": "12.3", "이슬점(℃)": "14.2"},
                {"연번": "111", "기온(℃)": "27.1", "기압(hPa)": "997.5", "절대 습도(g/m3)": "12.8", "이슬점(℃)": "14.8"},
                {"연번": "112", "기온(℃)": "27.2", "기압(hPa)": "997.5", "절대 습도(g/m3)": "13.1", "이슬점(℃)": "15.1"},
                {"연번": "113", "기온(℃)": "27.2", "기압(hPa)": "997.5", "절대 습도(g/m3)": "13.0", "이슬점(℃)": "15.0"},
                {"연번": "114", "기온(℃)": "27.2", "기압(hPa)": "997.5", "절대 습도(g/m3)": "12.8", "이슬점(℃)": "14.8"},
                {"연번": "200", "기온(℃)": "27.8", "기압(hPa)": "997.3", "절대 습도(g/m3)": "11.3", "이슬점(℃)": "12.9"},
            ],
        },
        {
            "kind": "figure_description",
            "text": "<자료 2> 연번 1~200에 따른 4개 그래프 A~D: A(27.0~28.0℃, 110 부근 최저 -> 기온), B(997.3~997.7 hPa -> 기압), C(11.5~13.0 g/m3, 112 부근 최고 -> 절대 습도), D(13.0~15.0℃, 112 부근 최고 -> 이슬점).",
        },
    ],
}


def norm(text: str) -> str:
    """Normalize HWP/PDF math Unicode glyphs and whitespace."""
    if not text:
        return ""
    s = text.translate(UNICODE_REPLACEMENTS)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def load_v1_maps() -> tuple[set[str], dict[str, str]]:
    with open(V1_DIR / "domains.json", encoding="utf-8") as f:
        domains = {d["id"] for d in json.load(f)}
    with open(V1_DIR / "standards.json", encoding="utf-8") as f:
        std_to_domain = {s["id"]: s["parent_id"] for s in json.load(f)}
    return domains, std_to_domain


def parse_answer_table() -> dict[int, tuple[str, float]]:
    answers: dict[int, tuple[str, float]] = {}
    with pdfplumber.open(ANSWER_PDF) as pdf:
        txt = norm(pdf.pages[0].extract_text() or "")
    for m in re.finditer(r"(\d{1,2})\s+([①②③④⑤])\s+(1\.5|2\.5|2|1|3)", txt):
        answers[int(m.group(1))] = (m.group(2), float(m.group(3)))
    return answers


def parse_appendix_standards() -> dict[int, list[str]]:
    mapping: dict[int, list[str]] = {}
    with pdfplumber.open(GUIDE_PDF) as pdf:
        for pno in (20, 21):
            for tbl in pdf.pages[pno - 1].extract_tables():
                for row in tbl:
                    if row and row[0] and row[0].strip().isdigit():
                        qno = int(row[0].strip())
                        codes = re.findall(r"10통과\d-\d{2}-\d{2}", " ".join(c or "" for c in row))
                        if codes:
                            mapping[qno] = codes
    return mapping


def parse_guide_8_details() -> dict[int, dict[str, Any]]:
    """Extract content_area, behavior_area, intent, evaluation_elements for the 8 detailed items."""
    details: dict[int, dict[str, Any]] = {}
    pairs = [
        (4, 4, 5),
        (21, 6, 7),
        (23, 8, 9),
        (16, 10, 11),
        (6, 12, 13),
        (25, 14, 15),
        (9, 16, 17),
        (7, 18, 19),
    ]
    with pdfplumber.open(GUIDE_PDF) as pdf:
        for qno, _, info_p in pairs:
            txt = norm(pdf.pages[info_p - 1].extract_text() or "")
            lines = [l.strip() for l in txt.splitlines() if l.strip()]
            # Remove vertical sidebar single-char noise lines
            clean_lines = [l for l in lines if l not in {"Ⅰ", "Ⅱ", "과", "학", "탐", "구", "영", "역", "시", "험", "의", "성", "격,", "평", "가", "목", "표,", "예", "시", "문", "항"}]
            joined = "\n".join(clean_lines)

            content_m = re.search(r"내용\s*영역\s+(.+)", joined)
            behavior_m = re.search(r"행동\s*영역\s+(.+)", joined)
            intent_m = re.search(r"출제\s*의도\s*\n(.*?)(?=\n주요\s*평가|\n교수)", joined, re.S)
            eval_m = re.search(r"주요\s*평가\s*및\s*학습\s*요소\s*\n(.*?)(?=\n교수)", joined, re.S)

            def clean_bullets(block: str) -> list[str]:
                items = []
                for part in re.split(r"(?:^|\n)[•]\s*", block.strip()):
                    p = re.sub(r"\s+", " ", part).strip()
                    if p:
                        items.append(p)
                return items

            intent_text = ""
            if intent_m:
                intent_text = " ".join(clean_bullets(intent_m.group(1)))

            details[qno] = {
                "content_area": content_m.group(1).strip() if content_m else None,
                "behavior_area": behavior_m.group(1).strip() if behavior_m else None,
                "intent": intent_text or None,
                "evaluation_elements": clean_bullets(eval_m.group(1)) if eval_m else [],
                "guide_pages": [info_p - 1, info_p, 20 if qno <= 12 else 21],
            }
    return details


def split_question_block(block: str) -> dict[str, Any]:
    """Split a numbered exam question block into stem, stimuli, bogi, choices."""
    text = norm(block)
    # Remove trailing page numbers / copyright footer
    text = re.sub(r"\n?\d+\s+이\s*문제지에\s*관한.*$", "", text, flags=re.S).strip()
    text = re.sub(r"\n?\d+\s*$", "", text).strip()

    # Extract choices starting from ①
    choices: list[str] = []
    choice_idx = text.find("①")
    body = text
    if choice_idx != -1:
        choice_str = text[choice_idx:].replace("\n", " ")
        body = text[:choice_idx].strip()
        parts = re.split(r"(?=[①②③④⑤])", choice_str)
        choices = [p.strip() for p in parts if p.strip() and p.strip()[0] in "①②③④⑤"]

    # Extract <보 기>
    bogi: list[str] = []
    bogi_m = re.search(r"<\s*보\s*기\s*>\s*\n(.*)", body, re.S)
    if bogi_m:
        bogi_raw = bogi_m.group(1).strip()
        body = body[: bogi_m.start()].strip()
        for m in re.split(r"(?=(?:^|\n)[ㄱㄴㄷ]\.\s)", bogi_raw):
            item = re.sub(r"\s+", " ", m).strip()
            if item:
                bogi.append(item)

    # First sentence/paragraph up to first newline break or full prompt
    lines = [l.strip() for l in body.splitlines() if l.strip()]
    # Join lines into clean passage
    passage = "\n".join(lines)
    # Stem = first sentence or lines before [실험/자료] or question prompt
    stem = lines[0] if lines else ""
    stimuli = [{"kind": "passage", "text": passage}] if passage else []
    return {
        "stem": stem,
        "stimuli": stimuli,
        "bogi": bogi,
        "choices": choices,
    }


def extract_exam_25(std_to_domain: dict[str, str]) -> list[dict[str, Any]]:
    answers = parse_answer_table()
    app_stds = parse_appendix_standards()
    details_8 = parse_guide_8_details()

    col_chunks: list[tuple[int, str]] = []
    with pdfplumber.open(EXAM_PDF) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            w, h = page.width, page.height
            for box in [(0, 40, w / 2, h - 35), (w / 2, 40, w, h - 35)]:
                t = page.crop(box).extract_text() or ""
                # Strip header lines on page 1
                t = re.sub(r"^.*?\(통합과학\)\s*\n", "", t, flags=re.S)
                col_chunks.append((pno, t))

    # Concatenate with page markers
    combined = ""
    for pno, t in col_chunks:
        combined += f"\n<<PAGE:{pno}>>\n" + t

    # Split by question number at line start
    matches = list(re.finditer(r"(?m)^(\d{1,2})\.\s+", combined))
    items: list[dict[str, Any]] = []
    for i, m in enumerate(matches):
        qno = int(m.group(1))
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(combined)
        raw_block = combined[start:end]
        page_m = re.findall(r"<<PAGE:(\d+)>>", combined[:start])
        exam_page = int(page_m[-1]) if page_m else 1
        clean_block = re.sub(r"<<PAGE:\d+>>\n?", "", raw_block).strip()

        parsed_q = split_question_block(clean_block)
        stds = app_stds.get(qno, [])
        doms = list(dict.fromkeys(std_to_domain[s] for s in stds))
        ans, score = answers[qno]
        detail = details_8.get(qno, {})

        q_img_rel = f"images/2028학년도_수능_예시문항_평가원_Q{qno:02d}.png"
        fig_pattern = str(FIGURES_DIR / f"2028학년도_수능_예시문항_평가원_Q{qno:02d}_fig*.png")
        fig_files = sorted(glob.glob(fig_pattern))
        fig_refs = [
            {
                "image_path": f"{FIGURES_SUBDIR.as_posix()}/{Path(fp).name}",
                "source_file": EXAM_PDF.name,
                "page": exam_page,
            }
            for fp in fig_files
        ]

        item_id = f"kice-2028-sample-{qno:02d}"
        items.append({
            "id": item_id,
            "type": "assessment",
            "source_type": "csat_2028_sample",
            "sub_source": "exam_25_with_guide" if detail else "exam_25_only",
            "domain_ids": doms,
            "standard_ids": stds,
            "secondary_standard_ids": SECONDARY_STANDARD_MAP.get(item_id, []),
            "content_area": detail.get("content_area"),
            "behavior_area": detail.get("behavior_area"),
            "item_type": "선다형",
            "score": score,
            "question": {
                "stem": parsed_q["stem"],
                "stimuli": parsed_q["stimuli"],
                "bogi": parsed_q["bogi"],
                "choices": parsed_q["choices"],
                "question_image": q_img_rel,
                "has_figure": len(fig_refs) > 0,
                "figure_refs": fig_refs,
            },
            "answer": ans,
            "intent": detail.get("intent"),
            "evaluation_elements": detail.get("evaluation_elements", []),
            "standard_tagging": build_standard_tagging(item_id),
            "verified": True,
            "source": {
                "exam_file": EXAM_PDF.name,
                "exam_page": exam_page,
                "guide_file": GUIDE_PDF.name,
                "guide_pages": detail.get("guide_pages", [20 if qno <= 12 else 21]),
            },
        })
    return items


def extract_draft_12(std_to_domain: dict[str, str]) -> list[dict[str, Any]]:
    page_pairs = [
        (1, 6, 7), (2, 8, 9), (3, 11, 12), (4, 14, 15),
        (5, 17, 18), (6, 19, 20), (7, 21, 22), (8, 23, 24),
        (9, 26, 27), (10, 28, 29), (11, 30, 31), (12, 32, 33),
    ]
    items: list[dict[str, Any]] = []
    with pdfplumber.open(DRAFT_PDF) as pdf:
        for qno, q_pno, info_pno in page_pairs:
            q_txt = norm(pdf.pages[q_pno - 1].extract_text() or "")
            info_txt = norm(pdf.pages[info_pno - 1].extract_text() or "")

            # Parse question page (stem after ▣, bogi, choices)
            stem_m = re.search(r"▣\s*(.+?)(?=\n(?:[①-⑤]|이에\s*대한|이\s*자료에|제시한|\[|<보|$))", q_txt, re.S)
            stem = re.sub(r"\s+", " ", stem_m.group(1)).strip() if stem_m else ""
            # Also capture prompt line before choices/bogi if different from stem
            prompt_m = re.search(r"(이에\s*대한\s*설명으로.*?\?|이\s*자료에\s*대한\s*설명으로.*?\?|제시한\s*내용이.*?\?)", q_txt, re.S)
            if prompt_m:
                prompt_clean = re.sub(r"\s+", " ", prompt_m.group(1)).strip()
                if prompt_clean not in stem:
                    stem = f"{stem} {prompt_clean}".strip()

            bogi: list[str] = []
            bogi_m = re.search(r"<\s*보\s*기\s*>\s*\n(.*?)(?=\n①)", q_txt, re.S)
            if bogi_m:
                for m in re.split(r"(?=(?:^|\n)[ㄱㄴㄷ]\.\s)", bogi_m.group(1).strip()):
                    item = re.sub(r"\s+", " ", m).strip()
                    if item:
                        bogi.append(item)

            choices: list[str] = []
            c_idx = q_txt.find("①")
            if c_idx != -1:
                c_block = q_txt[c_idx:].splitlines()[0]
                choices = [p.strip() for p in re.split(r"(?=[①②③④⑤])", c_block) if p.strip() and p.strip()[0] in "①②③④⑤"]

            # Parse info page
            stds = re.findall(r"10통과\d-\d{2}-\d{2}", info_txt)
            doms = list(dict.fromkeys(std_to_domain[s] for s in stds))
            content_m = re.search(r"내용\s*요소\s+(.+)", info_txt)
            behavior_m = re.search(r"행동\s*영역\s+(.+?)(?=\n개발\s*의도)", info_txt, re.S)
            intent_m = re.search(r"개발\s*의도\s*및\s*취지\s*\n(.*?)(?=\n정답)", info_txt, re.S)
            ans_m = re.search(r"정답\s*([①②③④⑤])", info_txt)
            eval_m = re.search(r"주요\s*평가\s*및\s*탐구\s*요소\s*\n(.*?)(?=\n교수|$)", info_txt, re.S)

            def clean_bullets(block: str) -> list[str]:
                res = []
                for part in re.split(r"(?:^|\n)[•]\s*", block.strip()):
                    p = re.sub(r"\s+", " ", part).strip()
                    p = re.sub(r"(한국교육과정평가원|•\d+)$", "", p).strip()
                    if p:
                        res.append(p)
                return res

            behavior_clean = None
            if behavior_m:
                b_lines = [l.strip() for l in behavior_m.group(1).splitlines() if l.strip() and l.strip() not in {"통", "합", "과", "학"}]
                behavior_clean = " ".join(b_lines)

            intent_clean = None
            if intent_m:
                i_lines = [l.strip() for l in intent_m.group(1).splitlines() if l.strip() and l.strip() not in {"통", "합", "과", "학"}]
                intent_clean = " ".join(i_lines)

            q_img_rel = f"images/2028학년도_수능_예시문항_시안_Q{qno:02d}.png"
            fig_pattern = str(FIGURES_DIR / f"2028학년도_수능_예시문항_시안_Q{qno:02d}_fig*.png")
            fig_files = sorted(glob.glob(fig_pattern))
            fig_refs = [
                {
                    "image_path": f"{FIGURES_SUBDIR.as_posix()}/{Path(fp).name}",
                    "source_file": DRAFT_PDF.name,
                    "page": q_pno,
                }
                for fp in fig_files
            ]

            item_id = f"kice-2028-draft-{qno:02d}"
            items.append({
                "id": item_id,
                "type": "assessment",
                "source_type": "csat_2028_draft",
                "sub_source": "draft_12",
                "domain_ids": doms,
                "standard_ids": stds,
                "secondary_standard_ids": SECONDARY_STANDARD_MAP.get(item_id, []),
                "content_area": content_m.group(1).strip() if content_m else None,
                "behavior_area": behavior_clean,
                "item_type": "선다형",
                "score": None,
                "question": {
                    "stem": stem,
                    "stimuli": DRAFT_VISUAL_STIMULI[qno],
                    "bogi": bogi,
                    "choices": choices,
                    "question_image": q_img_rel,
                    "has_figure": len(fig_refs) > 0,
                    "figure_refs": fig_refs,
                },
                "answer": ans_m.group(1) if ans_m else None,
                "intent": intent_clean,
                "evaluation_elements": clean_bullets(eval_m.group(1)) if eval_m else [],
                "standard_tagging": build_standard_tagging(item_id),
                "verified": True,
                "source": {
                    "exam_file": DRAFT_PDF.name,
                    "exam_page": q_pno,
                    "guide_file": DRAFT_PDF.name,
                    "guide_pages": [info_pno],
                },
            })
    return items


def verify_dataset(items: list[dict[str, Any]], v1_domains: set[str], v1_stds: set[str]) -> None:
    assert len(items) == 37, f"Expected 37 items, got {len(items)}"
    errors: list[str] = []
    for it in items:
        iid = it["id"]
        if not it["domain_ids"] or any(d not in v1_domains for d in it["domain_ids"]):
            errors.append(f"{iid}: invalid domain_ids {it['domain_ids']}")
        if not it["standard_ids"] or any(s not in v1_stds for s in it["standard_ids"]):
            errors.append(f"{iid}: invalid standard_ids {it['standard_ids']}")
        sec = it.get("secondary_standard_ids")
        if not isinstance(sec, list) or any(s not in v1_stds for s in sec):
            errors.append(f"{iid}: invalid secondary_standard_ids {sec}")
        elif set(sec) & set(it["standard_ids"]):
            errors.append(f"{iid}: secondary_standard_ids overlaps standard_ids {sec}")
        st = it.get("standard_tagging")
        if not isinstance(st, dict) or st.get("confidence") not in {"high", "medium"}:
            errors.append(f"{iid}: invalid standard_tagging {st}")
        elif sec and not (isinstance(st.get("rationale"), str) and st["rationale"].strip()):
            errors.append(f"{iid}: secondary_standard_ids requires non-empty standard_tagging.rationale")
        q = it["question"]
        if not q["stem"]:
            errors.append(f"{iid}: empty stem")
        if len(q["choices"]) != 5:
            errors.append(f"{iid}: expected 5 choices, got {len(q['choices'])}")
        if it["answer"] not in {"①", "②", "③", "④", "⑤"}:
            errors.append(f"{iid}: invalid answer {it['answer']}")

        q_img_path = PROCESSED_DIR / q["question_image"]
        if not q_img_path.exists():
            errors.append(f"{iid}: missing question_image {q_img_path}")
        else:
            with Image.open(q_img_path) as im:
                if im.mode != "L":
                    errors.append(f"{iid}: question_image not grayscale (mode={im.mode})")

        for ref in q["figure_refs"]:
            fp = PROCESSED_DIR / ref["image_path"]
            if not fp.exists():
                errors.append(f"{iid}: missing figure {fp}")
            else:
                with Image.open(fp) as im:
                    if im.mode != "L":
                        errors.append(f"{iid}: figure {fp.name} not grayscale (mode={im.mode})")

    if errors:
        raise RuntimeError("Verification failed:\n" + "\n".join(errors))
    print(f"VERIFICATION PASSED: {len(items)} items (25 sample + 12 draft), 100% V1 ID match, all images grayscale (mode=L).")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()

    v1_domains, std_to_domain = load_v1_maps()
    v1_stds = set(std_to_domain.keys())

    if args.verify_only:
        with open(OUT_JSON, encoding="utf-8") as f:
            items = json.load(f)
        verify_dataset(items, v1_domains, v1_stds)
        return

    V2_DIR.mkdir(parents=True, exist_ok=True)
    exam_items = extract_exam_25(std_to_domain)
    draft_items = extract_draft_12(std_to_domain)
    all_items = exam_items + draft_items

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)
    print(f"Wrote {len(all_items)} items to {OUT_JSON}")
    verify_dataset(all_items, v1_domains, v1_stds)


if __name__ == "__main__":
    main()
