# Stage 1 결정론 통계 & Block B+C 클러스터링 리포트

## 0. 글로벌 요약

| 항목 | 값 |
|---|---|
| 벡터 스키마 / 공동주성취 정책 | `v2_67d` / `full_inclusion_b2` (단독 + 융합 모두 1.0 반영) |
| 전체 문항 수 / 주성취 총 배정 수 | **287문항** (단독 `252` + 공동주성취 `35`) → 총 주성취 배정 **322건** |
| 시험 티어 분포 | `KICE 37` / `G2 100` / `G1 150` |
| 기본 가중 프리셋 | `kice_anchor` (`3.0 : 1.5 : 0.5`) |
| 활성 클러스터링 | `candidate_a_free` (k=14, cosine sil=`0.3341`, min=11, max=40 [13.9%], purity=`99.0%`) |
| 희소 성취기준 (`primary <= 3`) | 2개: `10통과2-03-03`, `10통과2-03-04` |
| 평가원 미출제 성취기준 (`KICE = 0`) | 4개: `10통과1-01-04`, `10통과2-02-04`, `10통과2-03-03`, `10통과2-03-04` |
| 평가원 vs 학평 괴리 감지 | 22개: `10통과1-01-01`, `10통과1-02-03`, `10통과1-02-04`, `10통과1-02-05`, `10통과1-02-06`, `10통과1-03-01`, `10통과1-03-02`, `10통과1-03-04`, `10통과1-03-05`, `10통과1-03-06`, `10통과2-01-01`, `10통과2-01-02`, `10통과2-01-03`, `10통과2-01-04`, `10통과2-01-05`, `10통과2-02-01`, `10통과2-02-02`, `10통과2-02-03`, `10통과2-02-05`, `10통과2-02-06`, `10통과2-03-01`, `10통과2-03-02` |

---

## 1. 31개 성취기준별 결정론 통계 요약 (`kice_anchor` 기준)

> **표기:** `주(단독+융합)` = 주성취 총합(단독/공동주성취) | `선지(equal)` = 원표본 선지형식 비율 | `홉(전/K)` = `kice_anchor` 평균 홉 / `kice_only` 평균 홉

| 성취기준 | 대단원 | 주(단+융) | K/G2/G1 | 부 | 선지형식 (`equal`) | 주요 풀이 (`kice_anchor`) | 퍼즐 (`kice_anchor`) | 홉(전/K) | 괴리 | 주요 클러스터 |
|---|---|---:|---:|---:|---|---|---|---:|:---:|---|
| `10통과1-01-01` | 1.과학의 기초 | 7 (5+2) | 1/0/6 | 4 | ㄱㄴㄷ 71% / 학생 14% / 5지 14% | `concept` 92%, `data_trend` 8% | `L0_공개` 50%, `L2_다중은닉` 50% | 1.00 / 1.00 | **YES** | `CA_03` 50%, `CA_02` 33% |
| `10통과1-01-02` | 1.과학의 기초 | 16 (9+7) | 3/5/8 | 3 | ㄱㄴㄷ 75% / 학생 12% / 5지 12% | `concept` 83%, `quant_calc` 15% | `L0_공개` 73%, `L2_다중은닉` 15% | 1.17 / 1.33 | - | `CA_02` 34%, `CA_03` 29% |
| `10통과1-01-03` | 1.과학의 기초 | 12 (6+6) | 1/4/7 | 4 | ㄱㄴㄷ 75% / 학생 25% | `concept` 96%, `quant_calc` 4% | `L0_공개` 88%, `L1_단일은닉` 12% | 1.04 / 1.00 | - | `CA_06` 60%, `CA_11` 16% |
| `10통과1-01-04` | 1.과학의 기초 | 12 (9+3) | 0/2/10 | 4 | ㄱㄴㄷ 92% / 5지 8% | `concept` 100% | `L0_공개` 88%, `L2_다중은닉` 12% | 1.00 / - | N/A | `CA_02` 50%, `CA_06` 25% |
| `10통과1-02-01` | 2.물질과 규칙성 | 16 (15+1) | 2/3/11 | 0 | ㄱㄴㄷ 94% / 학생 6% | `concept` 62%, `data_trend` 38% | `L0_공개` 47%, `L1_단일은닉` 34% | 1.59 / 1.50 | - | `CA_07` 38%, `CA_03` 28% |
| `10통과1-02-02` | 2.물질과 규칙성 | 16 (11+5) | 2/5/9 | 3 | ㄱㄴㄷ 94% / 5지 6% | `concept` 97%, `data_trend` 3% | `L0_공개` 44%, `L2_다중은닉` 33% | 1.58 / 1.50 | - | `CA_01` 47%, `CA_03` 19% |
| `10통과1-02-03` | 2.물질과 규칙성 | 21 (15+6) | 2/6/13 | 6 | ㄱㄴㄷ 86% / 5지 14% | `concept` 72%, `data_trend` 19% | `L2_다중은닉` 51%, `L1_단일은닉` 42% | 2.02 / 2.50 | **YES** | `CA_01` 56%, `CA_04` 14% |
| `10통과1-02-04` | 2.물질과 규칙성 | 14 (11+3) | 2/4/8 | 7 | ㄱㄴㄷ 93% / 5지 7% | `concept` 56%, `inquiry_control` 22% | `L3_복합연쇄` 53%, `L0_공개` 19% | 2.00 / 2.00 | **YES** | `CA_08` 31%, `CA_01` 22% |
| `10통과1-02-05` | 2.물질과 규칙성 | 22 (18+4) | 3/5/14 | 5 | ㄱㄴㄷ 86% / 학생 9% / 5지 5% | `concept` 81%, `quant_calc` 13% | `L2_다중은닉` 47%, `L1_단일은닉` 21% | 1.83 / 2.33 | **YES** | `CA_01` 26%, `CA_03` 23% |
| `10통과1-02-06` | 2.물질과 규칙성 | 11 (9+2) | 1/2/8 | 3 | ㄱㄴㄷ 82% / 학생 9% / 5지 9% | `concept` 95%, `inquiry_control` 5% | `L2_다중은닉` 45%, `L0_공개` 35% | 1.40 / 2.00 | **YES** | `CA_01` 30%, `CA_02` 30% |
| `10통과1-03-01` | 3.시스템과 상호작용 | 15 (14+1) | 1/4/10 | 1 | ㄱㄴㄷ 87% / 5지 13% | `concept` 86%, `data_trend` 14% | `L3_복합연쇄` 39%, `L0_공개` 25% | 1.75 / 2.00 | **YES** | `CA_05` 54%, `CA_04` 14% |
| `10통과1-03-02` | 3.시스템과 상호작용 | 12 (12+0) | 1/3/8 | 0 | ㄱㄴㄷ 83% / 5지 17% | `concept` 74%, `data_trend` 26% | `L0_공개` 70%, `L1_단일은닉` 30% | 1.61 / 2.00 | **YES** | `CA_01` 35%, `CA_07` 26% |
| `10통과1-03-03` | 3.시스템과 상호작용 | 14 (12+2) | 3/5/6 | 0 | ㄱㄴㄷ 86% / 학생 7% / 5지 7% | `data_trend` 56%, `concept` 28% | `L0_공개` 59%, `L2_다중은닉` 31% | 2.05 / 2.00 | - | `CA_04` 31%, `CA_07` 18% |
| `10통과1-03-04` | 3.시스템과 상호작용 | 11 (10+1) | 1/4/6 | 0 | ㄱㄴㄷ 73% / 5지 27% | `quant_calc` 50%, `concept` 25% | `L0_공개` 62%, `L1_단일은닉` 21% | 2.04 / 2.00 | **YES** | `CA_09` 50%, `CA_04` 25% |
| `10통과1-03-05` | 3.시스템과 상호작용 | 17 (14+3) | 2/6/9 | 2 | ㄱㄴㄷ 100% | `concept` 41%, `inquiry_control` 41% | `L1_단일은닉` 33%, `L0_공개` 26% | 1.79 / 1.50 | **YES** | `CA_10` 41%, `CA_01` 33% |
| `10통과1-03-06` | 3.시스템과 상호작용 | 10 (8+2) | 2/4/4 | 2 | ㄱㄴㄷ 100% | `concept` 29%, `data_trend` 29% | `L3_복합연쇄` 54%, `L2_다중은닉` 25% | 2.29 / 2.00 | **YES** | `CA_05` 29%, `CA_10` 21% |
| `10통과2-01-01` | 4.변화와 다양성 | 9 (8+1) | 1/4/4 | 0 | ㄱㄴㄷ 89% / 5지 11% | `data_trend` 68%, `concept` 32% | `L2_다중은닉` 55%, `L0_공개` 36% | 1.82 / 2.00 | **YES** | `CA_07` 41%, `CA_04` 23% |
| `10통과2-01-02` | 4.변화와 다양성 | 14 (11+3) | 2/5/7 | 1 | ㄱㄴㄷ 86% / 학생 7% / 5지 7% | `concept` 68%, `data_trend` 32% | `L0_공개` 44%, `L1_단일은닉` 29% | 1.76 / 2.00 | **YES** | `CA_05` 38%, `CA_04` 29% |
| `10통과2-01-03` | 4.변화와 다양성 | 8 (5+3) | 2/4/2 | 3 | ㄱㄴㄷ 100% | `concept` 54%, `inquiry_control` 23% | `L0_공개` 38%, `L1_단일은닉` 38% | 1.81 / 2.50 | **YES** | `CA_11` 27%, `CA_07` 23% |
| `10통과2-01-04` | 4.변화와 다양성 | 10 (10+0) | 2/6/2 | 4 | ㄱㄴㄷ 90% / 5지 10% | `quant_calc` 78%, `concept` 19% | `L3_복합연쇄` 69%, `L1_단일은닉` 22% | 2.81 / 3.00 | **YES** | `CA_14` 78%, `CA_05` 9% |
| `10통과2-01-05` | 4.변화와 다양성 | 8 (6+2) | 2/4/2 | 0 | ㄱㄴㄷ 62% / 학생 12% / 5지 25% | `concept` 62%, `inquiry_control` 38% | `L1_단일은닉` 69%, `L0_공개` 27% | 1.62 / 2.00 | **YES** | `CA_10` 38%, `CA_02` 27% |
| `10통과2-02-01` | 5.환경과 에너지 | 6 (4+2) | 1/4/1 | 0 | ㄱㄴㄷ 100% | `concept` 100% | `L0_공개` 68%, `L1_단일은닉` 16% | 1.32 / 1.00 | **YES** | `CA_02` 37%, `CA_05` 32% |
| `10통과2-02-02` | 5.환경과 에너지 | 4 (3+1) | 1/2/1 | 0 | ㄱㄴㄷ 100% | `concept` 77%, `data_trend` 23% | `L3_복합연쇄` 46%, `L2_다중은닉` 31% | 1.31 / 1.00 | **YES** | `CA_06` 46%, `CA_04` 23% |
| `10통과2-02-03` | 5.환경과 에너지 | 10 (8+2) | 3/5/2 | 4 | ㄱㄴㄷ 80% / 학생 10% / 5지 10% | `data_trend` 54%, `quant_calc` 26% | `L3_복합연쇄` 43%, `L2_다중은닉` 37% | 2.14 / 2.33 | **YES** | `CA_04` 60%, `CA_09` 26% |
| `10통과2-02-04` | 5.환경과 에너지 | 4 (3+1) | 0/4/0 | 0 | ㄱㄴㄷ 100% | `concept` 50%, `quant_calc` 50% | `L0_공개` 75%, `L1_단일은닉` 25% | 1.50 / - | N/A | `CA_09` 50%, `CA_12` 50% |
| `10통과2-02-05` | 5.환경과 에너지 | 6 (5+1) | 2/4/0 | 0 | ㄱㄴㄷ 100% | `inquiry_control` 62%, `concept` 38% | `L0_공개` 75%, `L1_단일은닉` 25% | 2.00 / 2.00 | **YES** | `CA_10` 62%, `CA_08` 38% |
| `10통과2-02-06` | 5.환경과 에너지 | 6 (3+3) | 2/4/0 | 2 | ㄱㄴㄷ 50% / 학생 17% / 5지 33% | `quant_calc` 100% | `L0_공개` 62%, `L1_단일은닉` 38% | 2.00 / 2.00 | **YES** | `CA_09` 100% |
| `10통과2-03-01` | 6.과학과 미래 사회 | 4 (2+2) | 1/3/0 | 0 | ㄱㄴㄷ 100% | `concept` 60%, `data_trend` 40% | `L2_다중은닉` 40%, `L3_복합연쇄` 40% | 2.20 / 3.00 | **YES** | `CA_04` 40%, `CA_08` 40% |
| `10통과2-03-02` | 6.과학과 미래 사회 | 6 (5+1) | 2/4/0 | 0 | ㄱㄴㄷ 100% | `data_trend` 88%, `concept` 12% | `L0_공개` 62%, `L3_복합연쇄` 25% | 1.62 / 2.00 | **YES** | `CA_04` 88%, `CA_06` 12% |
| `10통과2-03-03` | 6.과학과 미래 사회 | 0 (0+0) | 0/0/0 | 1 | - | - | - | - / - | N/A | - |
| `10통과2-03-04` | 6.과학과 미래 사회 | 1 (1+0) | 0/1/0 | 1 | ㄱㄴㄷ 100% | `concept` 100% | `L1_단일은닉` 100% | 1.00 / - | N/A | `CA_06` 100% |

---

## 2. 평가원 vs 학평 괴리 감지 성취기준 (`is_divergent = True`)

| 성취기준 | 대단원 | K/G2/G1 | `hops_delta` (KICE-Mock) | `pattern_tvd` | `puzzle_tier_tvd` | 평가원 주요 풀이 | 학평 주요 풀이 (`equal`) |
|---|---|---:|---:|---:|---:|---|---|
| `10통과1-01-01` | 1.과학의 기초 | 1/0/6 | +0.00 | 0.17 | 1.00 | `concept` 100% | `concept` 86%, `data_trend` 14% |
| `10통과1-02-03` | 2.물질과 규칙성 | 2/6/13 | +0.66 | 0.39 | 0.68 | `concept` 50%, `data_trend` 50% | `concept` 76%, `data_trend` 14% |
| `10통과1-02-04` | 2.물질과 규칙성 | 2/4/8 | +0.00 | 0.83 | 0.50 | `inquiry_control` 50%, `quant_calc` 50% | `concept` 71%, `inquiry_control` 14% |
| `10통과1-02-05` | 2.물질과 규칙성 | 3/5/14 | +0.75 | 0.33 | 0.53 | `concept` 67%, `quant_calc` 33% | `concept` 82%, `data_trend` 14% |
| `10통과1-02-06` | 2.물질과 규칙성 | 1/2/8 | +0.80 | 0.10 | 0.70 | `concept` 100% | `concept` 91%, `inquiry_control` 9% |
| `10통과1-03-01` | 3.시스템과 상호작용 | 1/4/10 | +0.36 | 0.14 | 0.79 | `concept` 100% | `concept` 87%, `data_trend` 13% |
| `10통과1-03-02` | 3.시스템과 상호작용 | 1/3/8 | +0.45 | 1.00 | 0.91 | `data_trend` 100% | `concept` 92%, `data_trend` 8% |
| `10통과1-03-04` | 3.시스템과 상호작용 | 1/4/6 | +0.10 | 1.00 | 0.50 | `data_trend` 100% | `quant_calc` 55%, `concept` 36% |
| `10통과1-03-05` | 3.시스템과 상호작용 | 2/6/9 | -0.37 | 0.87 | 0.67 | `inquiry_control` 100% | `concept` 59%, `inquiry_control` 24% |
| `10통과1-03-06` | 3.시스템과 상호작용 | 2/4/4 | -0.50 | 0.75 | 0.88 | `concept` 50%, `inquiry_control` 50% | `data_trend` 40%, `concept` 30% |
| `10통과2-01-01` | 4.변화와 다양성 | 1/4/4 | +0.25 | 0.38 | 0.75 | `data_trend` 100% | `data_trend` 67%, `concept` 33% |
| `10통과2-01-02` | 4.변화와 다양성 | 2/5/7 | +0.50 | 0.25 | 0.33 | `concept` 50%, `data_trend` 50% | `concept` 71%, `data_trend` 29% |
| `10통과2-01-03` | 4.변화와 다양성 | 2/4/2 | +1.33 | 1.00 | 0.67 | `inquiry_control` 50%, `quant_calc` 50% | `concept` 75%, `inquiry_control` 12% |
| `10통과2-01-04` | 4.변화와 다양성 | 2/6/2 | +0.25 | 0.38 | 0.50 | `quant_calc` 100% | `quant_calc` 70%, `concept` 20% |
| `10통과2-01-05` | 4.변화와 다양성 | 2/4/2 | +0.67 | 0.17 | 0.67 | `concept` 50%, `inquiry_control` 50% | `concept` 62%, `inquiry_control` 38% |
| `10통과2-02-01` | 5.환경과 에너지 | 1/4/1 | -0.40 | 0.00 | 0.40 | `concept` 100% | `concept` 100% |
| `10통과2-02-02` | 5.환경과 에너지 | 1/2/1 | -0.67 | 0.33 | 1.00 | `concept` 100% | `concept` 75%, `data_trend` 25% |
| `10통과2-02-03` | 5.환경과 에너지 | 3/5/2 | +0.48 | 0.52 | 0.86 | `data_trend` 33%, `inquiry_control` 33% | `data_trend` 60%, `quant_calc` 20% |
| `10통과2-02-05` | 5.환경과 에너지 | 2/4/0 | +0.00 | 0.25 | 0.50 | `concept` 50%, `inquiry_control` 50% | `inquiry_control` 67%, `concept` 33% |
| `10통과2-02-06` | 5.환경과 에너지 | 2/4/0 | +0.00 | 0.00 | 0.75 | `quant_calc` 100% | `quant_calc` 100% |
| `10통과2-03-01` | 6.과학과 미래 사회 | 1/3/0 | +1.33 | 1.00 | 1.00 | `data_trend` 100% | `concept` 75%, `data_trend` 25% |
| `10통과2-03-02` | 6.과학과 미래 사회 | 2/4/0 | +0.75 | 0.25 | 0.50 | `data_trend` 100% | `data_trend` 83%, `concept` 17% |

---

## 3. Block B+C 문항 원형 클러스터 카탈로그 (`candidate_a_free`, k=14)

| ID | 문항수 (비중) | K/G2/G1 | 주요 풀이유형 | 퍼즐 티어 분포 | 평균 홉 | 복합종합 | 핵심 시그니처 피처 | 대표 문항 ID |
|---|---:|---:|---|---|---:|---:|---|---|
| `CA_01` | 40 (13.9%) | 2/12/26 | `concept` 40건(100%) | `L2_다중은닉` 21건(52%), `L0_공개` 10건(25%) | 2.00 | 30% | B: `fmt_model_spatial`, `has_same_type_multi_panel_d` / C: `pat_concept`, `hops_2_d` | `kice-2028-sample-11`, `kice-2028-sample-04`, `mock-2025-09-g1-06` |
| `CA_02` | 30 (10.4%) | 1/9/20 | `concept` 30건(100%) | `L0_공개` 27건(90%), `L1_단일은닉` 2건(7%) | 1.00 | 3% | B: `fmt_photo_illust`, `fmt_passage_d` / C: `pat_concept`, `hops_1_d` | `kice-2028-sample-05`, `mock-2025-06-g1-06`, `mock-2025-10-g1-10` |
| `CA_03` | 27 (9.4%) | 3/5/19 | `concept` 27건(100%) | `L0_공개` 17건(63%), `L1_단일은닉` 6건(22%) | 1.00 | 4% | B: `fmt_model_spatial`, `has_same_type_multi_panel_d` / C: `pat_concept`, `hops_1_d` | `kice-2028-sample-03`, `kice-2028-draft-02`, `mock-2025-09-g1-04` |
| `CA_04` | 25 (8.7%) | 10/10/5 | `data_trend` 24건(96%), `inquiry_control` 1건(4%) | `L0_공개` 10건(40%), `L3_복합연쇄` 7건(28%) | 1.96 | 72% | B: `fmt_graph_grp`, `fmt_graph_complex_grp` / C: `pat_data_trend`, `hops_2_d` | `kice-2028-sample-06`, `kice-2028-sample-18`, `mock-2026-10-g2-13` |
| `CA_05` | 23 (8.0%) | 4/8/11 | `concept` 23건(100%) | `L1_단일은닉` 7건(30%), `L2_다중은닉` 7건(30%) | 2.00 | 43% | B: `fmt_process_schema`, `fmt_passage_d` / C: `pat_concept`, `hops_2_d` | `kice-2028-draft-11`, `kice-2028-draft-10`, `mock-2026-10-g1-18` |
| `CA_06` | 21 (7.3%) | 2/4/15 | `concept` 21건(100%) | `L0_공개` 13건(62%), `L1_단일은닉` 5건(24%) | 1.00 | 10% | B: `fmt_table_grp`, `fmt_dialogue` / C: `pat_concept`, `hops_1_d` | `kice-2028-sample-02`, `kice-2028-sample-01`, `mock-2025-10-g1-03` |
| `CA_07` | 19 (6.6%) | 4/6/9 | `data_trend` 17건(89%), `quant_calc` 2건(11%) | `L3_복합연쇄` 6건(32%), `L1_단일은닉` 6건(32%) | 2.16 | 63% | B: `fmt_model_spatial`, `has_same_type_multi_panel_d` / C: `pat_data_trend`, `hops_2_d` | `kice-2028-sample-22`, `kice-2028-sample-13`, `mock-2026-03-g2-13` |
| `CA_08` | 18 (6.3%) | 1/9/8 | `concept` 18건(100%) | `L3_복합연쇄` 6건(33%), `L2_다중은닉` 6건(33%) | 2.00 | 39% | B: `fmt_table_grp`, `fmt_exp_setup` / C: `pat_concept`, `hops_2_d` | `kice-2028-draft-04`, `mock-2026-09-g2-10`, `mock-2026-06-g2-20` |
| `CA_09` | 16 (5.6%) | 2/10/4 | `quant_calc` 16건(100%) | `L0_공개` 8건(50%), `L1_단일은닉` 6건(38%) | 2.06 | 50% | B: `fmt_model_spatial`, `fmt_process_schema` / C: `pat_quant_calc`, `hops_2_d` | `kice-2028-sample-10`, `kice-2028-draft-08`, `mock-2026-09-g1-19` |
| `CA_10` | 15 (5.2%) | 4/6/5 | `inquiry_control` 15건(100%) | `L1_단일은닉` 7건(47%), `L0_공개` 5건(33%) | 1.87 | 47% | B: `fmt_table_grp`, `fmt_exp_setup` / C: `pat_inquiry_control`, `hops_2_d` | `kice-2028-sample-23`, `kice-2028-draft-05`, `mock-2026-03-g2-16` |
| `CA_11` | 15 (5.2%) | 0/7/8 | `concept` 15건(100%) | `L0_공개` 10건(67%), `L1_단일은닉` 4건(27%) | 1.00 | 0% | B: `fmt_passage_d` / C: `pat_concept`, `hops_1_d` | `mock-2025-06-g1-05`, `mock-2026-06-g2-16`, `mock-2026-09-g1-23` |
| `CA_12` | 14 (4.9%) | 0/5/9 | `concept` 14건(100%) | `L0_공개` 12건(86%), `L1_단일은닉` 2건(14%) | 1.00 | 0% | B: `fmt_process_schema` / C: `pat_concept`, `hops_1_d` | `mock-2025-09-g1-05`, `mock-2025-10-g1-04`, `mock-2026-06-g1-09` |
| `CA_13` | 13 (4.5%) | 0/3/10 | `data_trend` 13건(100%) | `L3_복합연쇄` 6건(46%), `L2_다중은닉` 3건(23%) | 2.38 | 46% | B: `fmt_table_grp`, `fmt_table_numeric_grp` / C: `pat_data_trend`, `unk_entity_nl_d` | `mock-2026-10-g1-22`, `mock-2026-10-g1-10`, `mock-2026-09-g1-08` |
| `CA_14` | 11 (3.8%) | 4/6/1 | `quant_calc` 11건(100%) | `L3_복합연쇄` 8건(73%), `L0_공개` 1건(9%) | 3.00 | 55% | B: `fmt_table_grp`, `fmt_table_numeric_grp` / C: `pat_quant_calc`, `hops_3_d` | `kice-2028-sample-24`, `kice-2028-draft-06`, `mock-2026-03-g2-25` |

---

## 4. 6대단원 × 14클러스터 분포 매트릭스 (N=287)

| 대단원 | CA_01 | CA_02 | CA_03 | CA_04 | CA_05 | CA_06 | CA_07 | CA_08 | CA_09 | CA_10 | CA_11 | CA_12 | CA_13 | CA_14 | 합계 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. 과학의 기초 | . | 16 | 4 | . | . | 8 | . | . | 2 | . | 4 | 2 | 2 | . | **38** |
| 2. 물질과 규칙성 | 23 | 4 | 17 | 1 | 4 | 4 | 9 | 9 | . | 5 | 2 | 7 | 3 | 2 | **90** |
| 3. 시스템과 상호작용 | 16 | 3 | 4 | 7 | 11 | 4 | 5 | 3 | 7 | 3 | 2 | 3 | 5 | 2 | **75** |
| 4. 변화와 다양성 | 1 | 5 | 1 | 6 | 6 | 2 | 3 | 3 | . | 3 | 5 | . | 3 | 7 | **45** |
| 5. 환경과 에너지 | . | 2 | 1 | 5 | 2 | 1 | 2 | 1 | 7 | 4 | 2 | 2 | . | . | **29** |
| 6. 과학과 미래 사회 | . | . | . | 6 | . | 2 | . | 2 | . | . | . | . | . | . | **10** |

---

## 5. 31개 성취기준 상세 통계 (프리셋 비교 · 자료형식 · 융합/부성취 파트너)

### [10통과1-01-01] — 통합과학1 / 과학의 기초
> 자연을 시간과 공간에서 기술할 수 있음을 알고, 길이와 시간 측정의 현대적 방법과 다양한 규모의 측정 사례를 조사할 수 있다.

- **표본:** 주성취 **7** (단독 `5` / 공동주성취 `2` | `KICE 1` / `G2 0` / `G1 6`) | 부성취 **4** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `4`문항 (KICE `1`, G2 `0`, G1 클러스터 대표 `3`)
- **공동주성취 융합 파트너:** `10통과1-01-02` (2문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 67%, `table` 67%, `dialogue` 50%, `photo_illust` 33%, `passage` 25%
- **선지형식 (`equal`):** ㄱㄴㄷ 71% / 학생 14% / 5지 14% | **은닉모드 (`kice_anchor`):** `none` 50%, `open` 50%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `0%` / 정량 `92%` / 인과 `0%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-01-03` 8%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 7, 'total_weight': 6.0, 'ess': 3.4286}, hops=1.0) | `fullrange_focus` (ESS={'active_items': 1, 'total_weight': 2.0, 'ess': 1.0}, hops=1.0) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=1.0) | `equal` (ESS={'active_items': 7, 'total_weight': 7.0, 'ess': 7.0}, hops=1.0)

### [10통과1-01-02] — 통합과학1 / 과학의 기초
> 과학 탐구에서 중요한 기본량의 의미를 알고, 자연 현상을 기술하는 데 단위가 가지는 의미와 적용사례를 설명할 수 있다.

- **표본:** 주성취 **16** (단독 `9` / 공동주성취 `7` | `KICE 3` / `G2 5` / `G1 8`) | 부성취 **3** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `11`문항 (KICE `3`, G2 `5`, G1 클러스터 대표 `3`)
- **공동주성취 융합 파트너:** `10통과1-01-03` (3문항), `10통과1-01-01` (2문항), `10통과2-02-06` (1문항), `10통과1-01-04` (1문항)
- **주요 자료형식 (`kice_anchor`):** `photo_illust` 44%, `table` 44%, `dialogue` 29%, `model_spatial` 29%, `passage` 12%
- **선지형식 (`equal`):** ㄱㄴㄷ 75% / 학생 12% / 5지 12% | **은닉모드 (`kice_anchor`):** `none` 73%, `open` 27%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `7%` / 정량 `44%` / 인과 `2%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-01-04` 15%, `10통과1-01-03` 12%, `10통과1-01-01` 2%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 16, 'total_weight': 20.5, 'ess': 10.441}, hops=1.1707) | `fullrange_focus` (ESS={'active_items': 8, 'total_weight': 11.0, 'ess': 7.1176}, hops=1.1818) | `kice_only` (ESS={'active_items': 3, 'total_weight': 3.0, 'ess': 3.0}, hops=1.3333) | `equal` (ESS={'active_items': 16, 'total_weight': 16.0, 'ess': 16.0}, hops=1.125)

### [10통과1-01-03] — 통합과학1 / 과학의 기초
> 과학 탐구에서 측정과 어림의 의미를 알고, 일상생활의 여러 가지 상황에서 측정 표준의 유용성과 필요성을 논증할 수 있다.

- **표본:** 주성취 **12** (단독 `6` / 공동주성취 `6` | `KICE 1` / `G2 4` / `G1 7`) | 부성취 **4** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `10`문항 (KICE `1`, G2 `4`, G1 클러스터 대표 `5`)
- **공동주성취 융합 파트너:** `10통과1-01-02` (3문항), `10통과1-01-04` (2문항), `10통과1-03-05` (1문항)
- **주요 자료형식 (`kice_anchor`):** `table` 56%, `photo_illust` 40%, `dialogue` 32%, `passage` 20%, `model_spatial` 4%
- **선지형식 (`equal`):** ㄱㄴㄷ 75% / 학생 25% | **은닉모드 (`kice_anchor`):** `none` 88%, `open` 12%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `24%` / 정량 `60%` / 인과 `24%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-01-01` 40%, `10통과1-01-02` 8%, `10통과1-02-05` 4%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 12, 'total_weight': 12.5, 'ess': 7.9114}, hops=1.04) | `fullrange_focus` (ESS={'active_items': 5, 'total_weight': 6.0, 'ess': 4.5}, hops=1.0) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=1.0) | `equal` (ESS={'active_items': 12, 'total_weight': 12.0, 'ess': 12.0}, hops=1.0833)

### [10통과1-01-04] — 통합과학1 / 과학의 기초
> 자연에서 일어나는 다양한 변화를 측정⋅분석하여 정보를 산출함을 알고, 이러한 정보를 디지털로 변환하는 기술을 정보 통신에 활용하여 현대 문명에 미친 영향을 인식한다.

- **표본:** 주성취 **12** (단독 `9` / 공동주성취 `3` | `KICE 0` / `G2 2` / `G1 10`) | 부성취 **4** | `is_sparse=False`, `has_kice=False`
- **Stage 2 정성입력 샘플:** 전문 `7`문항 (KICE `0`, G2 `2`, G1 클러스터 대표 `5`)
- **공동주성취 융합 파트너:** `10통과1-01-03` (2문항), `10통과1-01-02` (1문항)
- **주요 자료형식 (`kice_anchor`):** `photo_illust` 75%, `passage` 44%, `table` 19%, `graph` 12%, `process_schema` 12%
- **선지형식 (`equal`):** ㄱㄴㄷ 92% / 5지 8% | **은닉모드 (`kice_anchor`):** `none` 88%, `matching` 6%, `open` 6%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `19%` / 정량 `25%` / 인과 `12%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-01-01` 19%, `10통과1-02-06` 19%, `10통과1-01-02` 6%, `10통과1-01-03` 6%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 12, 'total_weight': 8.0, 'ess': 9.1429}, hops=1.0) | `fullrange_focus` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=1.0) | `kice_only` (ESS={'active_items': 0, 'total_weight': 0.0, 'ess': 0.0}, hops=None) | `equal` (ESS={'active_items': 12, 'total_weight': 12.0, 'ess': 12.0}, hops=1.0)

### [10통과1-02-01] — 통합과학1 / 물질과 규칙성
> 천체에서 방출되는 빛의 스펙트럼을 분석하여 우주 초기에 형성된 원소와 천체의 구성 물질을 추론할 수 있다.

- **표본:** 주성취 **16** (단독 `15` / 공동주성취 `1` | `KICE 2` / `G2 3` / `G1 11`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `9`문항 (KICE `2`, G2 `3`, G1 클러스터 대표 `4`)
- **공동주성취 융합 파트너:** `10통과1-02-02` (1문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 88%, `graph` 28%, `process_schema` 12%, `exp_setup` 9%, `dialogue` 3%
- **선지형식 (`equal`):** ㄱㄴㄷ 94% / 학생 6% | **은닉모드 (`kice_anchor`):** `none` 47%, `open` 34%, `matching` 12%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `69%` / 정량 `44%` / 인과 `0%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-02-02` 25%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 16, 'total_weight': 16.0, 'ess': 9.3091}, hops=1.5938) | `fullrange_focus` (ESS={'active_items': 5, 'total_weight': 7.0, 'ess': 4.4545}, hops=1.7143) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=1.5) | `equal` (ESS={'active_items': 16, 'total_weight': 16.0, 'ess': 16.0}, hops=1.5)

### [10통과1-02-02] — 통합과학1 / 물질과 규칙성
> 우주 초기의 원소들로부터 태양계의 재료이면서 생명체를 구성하는 원소들이 형성되는 과정을 통해 지구와 생명의 역사가 우주 역사의 일부분임을 해석할 수 있다.

- **표본:** 주성취 **16** (단독 `11` / 공동주성취 `5` | `KICE 2` / `G2 5` / `G1 9`) | 부성취 **3** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `12`문항 (KICE `2`, G2 `5`, G1 클러스터 대표 `5`)
- **공동주성취 융합 파트너:** `10통과1-02-03` (4문항), `10통과1-02-01` (1문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 69%, `table` 19%, `process_schema` 17%, `graph` 14%, `passage` 3%
- **선지형식 (`equal`):** ㄱㄴㄷ 94% / 5지 6% | **은닉모드 (`kice_anchor`):** `none` 44%, `matching` 33%, `open` 14%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `42%` / 정량 `72%` / 인과 `14%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-02-04` 11%, `10통과1-02-05` 8%, `10통과2-02-03` 8%, `10통과1-02-03` 6%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 16, 'total_weight': 18.0, 'ess': 10.2857}, hops=1.5833) | `fullrange_focus` (ESS={'active_items': 7, 'total_weight': 9.0, 'ess': 6.2308}, hops=1.5556) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=1.5) | `equal` (ESS={'active_items': 16, 'total_weight': 16.0, 'ess': 16.0}, hops=1.625)

### [10통과1-02-03] — 통합과학1 / 물질과 규칙성
> 세상을 구성하는 원소들의 성질이 주기성을 나타내는 현상을 통해 자연의 규칙성을 도출하고, 지구와 생명체를 구성하는 주요 원소들이 결합을 형성하는 이유를 해석할 수 있다.

- **표본:** 주성취 **21** (단독 `15` / 공동주성취 `6` | `KICE 2` / `G2 6` / `G1 13`) | 부성취 **6** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `14`문항 (KICE `2`, G2 `6`, G1 클러스터 대표 `6`)
- **공동주성취 융합 파트너:** `10통과1-02-02` (4문항), `10통과1-02-04` (1문항), `10통과1-02-05` (1문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 65%, `table` 26%, `graph` 14%, `passage` 9%, `exp_setup` 2%
- **선지형식 (`equal`):** ㄱㄴㄷ 86% / 5지 14% | **은닉모드 (`kice_anchor`):** `open` 65%, `matching` 30%, `hybrid` 2%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `40%` / 정량 `49%` / 인과 `12%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-02-04` 21%, `10통과1-02-05` 7%, `10통과2-02-03` 7%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 21, 'total_weight': 21.5, 'ess': 13.3022}, hops=2.0233) | `fullrange_focus` (ESS={'active_items': 8, 'total_weight': 10.0, 'ess': 7.1429}, hops=2.1) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.5) | `equal` (ESS={'active_items': 21, 'total_weight': 21.0, 'ess': 21.0}, hops=1.9048)

### [10통과1-02-04] — 통합과학1 / 물질과 규칙성
> 인류의 생존에 필수적인 물, 산소, 소금 등이 만들어지는 결합의 차이를 이해하고 각 물질의 성질과 관련지어 설명할 수 있다.

- **표본:** 주성취 **14** (단독 `11` / 공동주성취 `3` | `KICE 2` / `G2 4` / `G1 8`) | 부성취 **7** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `11`문항 (KICE `2`, G2 `4`, G1 클러스터 대표 `5`)
- **공동주성취 융합 파트너:** `10통과1-03-05` (1문항), `10통과1-02-06` (1문항), `10통과1-02-03` (1문항)
- **주요 자료형식 (`kice_anchor`):** `table` 75%, `exp_setup` 41%, `model_spatial` 25%, `passage` 19%, `process_schema` 3%
- **선지형식 (`equal`):** ㄱㄴㄷ 93% / 5지 7% | **은닉모드 (`kice_anchor`):** `open` 44%, `matching` 28%, `none` 19%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `50%` / 정량 `38%` / 인과 `22%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-02-03` 34%, `10통과2-01-04` 19%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 14, 'total_weight': 16.0, 'ess': 8.8276}, hops=2.0) | `fullrange_focus` (ESS={'active_items': 6, 'total_weight': 8.0, 'ess': 5.3333}, hops=2.0) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.0) | `equal` (ESS={'active_items': 14, 'total_weight': 14.0, 'ess': 14.0}, hops=2.0)

### [10통과1-02-05] — 통합과학1 / 물질과 규칙성
> 지각과 생명체를 구성하는 물질들이 기본 단위체의 결합을 통해서 형성된다는 것을 규산염 광물, 단백질과 핵산의 예를 통해 설명할 수 있다.

- **표본:** 주성취 **22** (단독 `18` / 공동주성취 `4` | `KICE 3` / `G2 5` / `G1 14`) | 부성취 **5** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `15`문항 (KICE `3`, G2 `5`, G1 클러스터 대표 `7`)
- **공동주성취 융합 파트너:** `10통과1-03-06` (1문항), `10통과1-02-06` (1문항), `10통과1-02-03` (1문항), `10통과2-03-01` (1문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 66%, `passage` 28%, `table` 26%, `process_schema` 19%, `exp_setup` 6%
- **선지형식 (`equal`):** ㄱㄴㄷ 86% / 학생 9% / 5지 5% | **은닉모드 (`kice_anchor`):** `matching` 36%, `open` 34%, `none` 19%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `36%` / 정량 `21%` / 인과 `0%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-02-04` 2%, `10통과1-02-06` 2%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 22, 'total_weight': 23.5, 'ess': 13.2275}, hops=1.8298) | `fullrange_focus` (ESS={'active_items': 8, 'total_weight': 11.0, 'ess': 7.1176}, hops=1.9091) | `kice_only` (ESS={'active_items': 3, 'total_weight': 3.0, 'ess': 3.0}, hops=2.3333) | `equal` (ESS={'active_items': 22, 'total_weight': 22.0, 'ess': 22.0}, hops=1.6818)

### [10통과1-02-06] — 통합과학1 / 물질과 규칙성
> 지구를 구성하는 물질을 전기적 성질에 따라 구분할 수 있고, 물질의 전기적 성질을 응용하여 일상생활과 첨단기술에서 다양한 소재로 활용됨을 인식한다.

- **표본:** 주성취 **11** (단독 `9` / 공동주성취 `2` | `KICE 1` / `G2 2` / `G1 8`) | 부성취 **3** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `8`문항 (KICE `1`, G2 `2`, G1 클러스터 대표 `5`)
- **공동주성취 융합 파트너:** `10통과1-02-05` (1문항), `10통과1-02-04` (1문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 60%, `passage` 40%, `photo_illust` 30%, `dialogue` 15%, `table` 15%
- **선지형식 (`equal`):** ㄱㄴㄷ 82% / 학생 9% / 5지 9% | **은닉모드 (`kice_anchor`):** `open` 50%, `none` 35%, `matching` 10%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `35%` / 정량 `40%` / 인과 `5%`
- **부성취 동시출현 (`kice_anchor`):** `10통과2-02-06` 15%, `10통과1-02-05` 5%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 11, 'total_weight': 10.0, 'ess': 6.4516}, hops=1.4) | `fullrange_focus` (ESS={'active_items': 3, 'total_weight': 4.0, 'ess': 2.6667}, hops=1.5) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=2.0) | `equal` (ESS={'active_items': 11, 'total_weight': 11.0, 'ess': 11.0}, hops=1.2727)

### [10통과1-03-01] — 통합과학1 / 시스템과 상호작용
> 지구시스템은 태양계라는 시스템의 구성요소임을 알고, 지구시스템을 구성하는 권역들 간의 물질 순환과 에너지 흐름의 결과로 나타나는 현상을 논증할 수 있다.

- **표본:** 주성취 **15** (단독 `14` / 공동주성취 `1` | `KICE 1` / `G2 4` / `G1 10`) | 부성취 **1** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `10`문항 (KICE `1`, G2 `4`, G1 클러스터 대표 `5`)
- **공동주성취 융합 파트너:** `10통과2-01-02` (1문항)
- **주요 자료형식 (`kice_anchor`):** `process_schema` 64%, `table` 32%, `graph` 29%, `passage` 25%, `photo_illust` 11%
- **선지형식 (`equal`):** ㄱㄴㄷ 87% / 5지 13% | **은닉모드 (`kice_anchor`):** `hybrid` 36%, `none` 25%, `open` 21%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `64%` / 정량 `43%` / 인과 `46%`
- **부성취 동시출현 (`kice_anchor`):** `10통과2-01-04` 11%, `10통과2-02-03` 11%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 15, 'total_weight': 14.0, 'ess': 9.561}, hops=1.75) | `fullrange_focus` (ESS={'active_items': 5, 'total_weight': 6.0, 'ess': 4.5}, hops=1.8333) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=2.0) | `equal` (ESS={'active_items': 15, 'total_weight': 15.0, 'ess': 15.0}, hops=1.6667)

### [10통과1-03-02] — 통합과학1 / 시스템과 상호작용
> 지권의 변화를 판구조론 관점에서 해석하고, 에너지 흐름의 결과로 발생하는 지권의 변화가 지구시스템에 미치는 영향을 추론할 수 있다.

- **표본:** 주성취 **12** (단독 `12` / 공동주성취 `0` | `KICE 1` / `G2 3` / `G1 8`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `8`문항 (KICE `1`, G2 `3`, G1 클러스터 대표 `4`)
- **공동주성취 융합 파트너:** 없음
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 91%, `photo_illust` 13%, `dialogue` 4%, `passage` 4%, `table` 4%
- **선지형식 (`equal`):** ㄱㄴㄷ 83% / 5지 17% | **은닉모드 (`kice_anchor`):** `none` 70%, `open` 30%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `17%` / 정량 `30%` / 인과 `35%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-03-01` 4%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 12, 'total_weight': 11.5, 'ess': 7.4507}, hops=1.6087) | `fullrange_focus` (ESS={'active_items': 4, 'total_weight': 5.0, 'ess': 3.5714}, hops=1.6) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=2.0) | `equal` (ESS={'active_items': 12, 'total_weight': 12.0, 'ess': 12.0}, hops=1.5833)

### [10통과1-03-03] — 통합과학1 / 시스템과 상호작용
> 중력의 작용으로 인한 지구 표면과 지구 주위의 다양한 운동을 설명할 수 있다.

- **표본:** 주성취 **14** (단독 `12` / 공동주성취 `2` | `KICE 3` / `G2 5` / `G1 6`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `12`문항 (KICE `3`, G2 `5`, G1 클러스터 대표 `4`)
- **공동주성취 융합 파트너:** `10통과2-02-05` (1문항), `10통과1-03-04` (1문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 59%, `exp_setup` 54%, `graph` 23%, `table` 8%, `dialogue` 3%
- **선지형식 (`equal`):** ㄱㄴㄷ 86% / 학생 7% / 5지 7% | **은닉모드 (`kice_anchor`):** `none` 59%, `matching` 31%, `open` 10%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `64%` / 정량 `85%` / 인과 `36%`
- **부성취 동시출현 (`kice_anchor`):** 없음
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 14, 'total_weight': 19.5, 'ess': 9.566}, hops=2.0513) | `fullrange_focus` (ESS={'active_items': 8, 'total_weight': 11.0, 'ess': 7.1176}, hops=2.0909) | `kice_only` (ESS={'active_items': 3, 'total_weight': 3.0, 'ess': 3.0}, hops=2.0) | `equal` (ESS={'active_items': 14, 'total_weight': 14.0, 'ess': 14.0}, hops=2.0)

### [10통과1-03-04] — 통합과학1 / 시스템과 상호작용
> 상호작용이 없을 때 물체가 가속되지 않음을 알고, 충격량과 운동량의 관계를 충돌 관련 안전장치와 스포츠에 적용할 수 있다.

- **표본:** 주성취 **11** (단독 `10` / 공동주성취 `1` | `KICE 1` / `G2 4` / `G1 6`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `8`문항 (KICE `1`, G2 `4`, G1 클러스터 대표 `3`)
- **공동주성취 융합 파트너:** `10통과1-03-03` (1문항)
- **주요 자료형식 (`kice_anchor`):** `graph` 71%, `model_spatial` 50%, `exp_setup` 25%, `photo_illust` 25%, `dialogue` 12%
- **선지형식 (`equal`):** ㄱㄴㄷ 73% / 5지 27% | **은닉모드 (`kice_anchor`):** `none` 62%, `open` 21%, `matching` 17%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `71%` / 정량 `96%` / 인과 `25%`
- **부성취 동시출현 (`kice_anchor`):** 없음
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 11, 'total_weight': 12.0, 'ess': 7.3846}, hops=2.0417) | `fullrange_focus` (ESS={'active_items': 5, 'total_weight': 6.0, 'ess': 4.5}, hops=2.1667) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=2.0) | `equal` (ESS={'active_items': 11, 'total_weight': 11.0, 'ess': 11.0}, hops=1.9091)

### [10통과1-03-05] — 통합과학1 / 시스템과 상호작용
> 생명 시스템을 유지하기 위해서 다양한 화학 반응과 물질 출입이 필요함을 이해하고, 일상생활에서 활용되는 화학 반응 사례를 조사하여 발표할 수 있다.

- **표본:** 주성취 **17** (단독 `14` / 공동주성취 `3` | `KICE 2` / `G2 6` / `G1 9`) | 부성취 **2** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `14`문항 (KICE `2`, G2 `6`, G1 클러스터 대표 `6`)
- **공동주성취 융합 파트너:** `10통과1-02-04` (1문항), `10통과1-03-06` (1문항), `10통과1-01-03` (1문항)
- **주요 자료형식 (`kice_anchor`):** `table` 67%, `model_spatial` 44%, `exp_setup` 23%, `graph` 10%, `process_schema` 5%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `matching` 38%, `none` 26%, `open` 26%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `59%` / 정량 `33%` / 인과 `36%`
- **부성취 동시출현 (`kice_anchor`):** `10통과2-01-04` 15%, `10통과1-03-06` 5%, `10통과1-02-05` 3%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 17, 'total_weight': 19.5, 'ess': 11.2667}, hops=1.7949) | `fullrange_focus` (ESS={'active_items': 8, 'total_weight': 10.0, 'ess': 7.1429}, hops=1.8) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=1.5) | `equal` (ESS={'active_items': 17, 'total_weight': 17.0, 'ess': 17.0}, hops=1.8235)

### [10통과1-03-06] — 통합과학1 / 시스템과 상호작용
> 생명 시스템의 유지에 필요한 세포 내 정보의 흐름을 유전자로부터 단백질이 만들어지는 과정을 중심으로 설명할 수 있다.

- **표본:** 주성취 **10** (단독 `8` / 공동주성취 `2` | `KICE 2` / `G2 4` / `G1 4`) | 부성취 **2** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `8`문항 (KICE `2`, G2 `4`, G1 클러스터 대표 `2`)
- **공동주성취 융합 파트너:** `10통과1-02-05` (1문항), `10통과1-03-05` (1문항)
- **주요 자료형식 (`kice_anchor`):** `process_schema` 79%, `table` 64%, `passage` 21%, `exp_setup` 4%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `matching` 43%, `hybrid` 32%, `open` 25%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `64%` / 정량 `18%` / 인과 `21%`
- **부성취 동시출현 (`kice_anchor`):** 없음
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 10, 'total_weight': 14.0, 'ess': 7.0}, hops=2.2857) | `fullrange_focus` (ESS={'active_items': 6, 'total_weight': 8.0, 'ess': 5.3333}, hops=2.25) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.0) | `equal` (ESS={'active_items': 10, 'total_weight': 10.0, 'ess': 10.0}, hops=2.4)

### [10통과2-01-01] — 통합과학2 / 변화와 다양성
> 지질시대를 통해 지구 환경이 끊임없이 변화해 왔으며 이러한 환경 변화가 생물다양성에 미치는 영향을 추론할 수 있다.

- **표본:** 주성취 **9** (단독 `8` / 공동주성취 `1` | `KICE 1` / `G2 4` / `G1 4`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `8`문항 (KICE `1`, G2 `4`, G1 클러스터 대표 `3`)
- **공동주성취 융합 파트너:** `10통과2-01-03` (1문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 55%, `graph` 32%, `passage` 14%, `photo_illust` 9%, `table` 9%
- **선지형식 (`equal`):** ㄱㄴㄷ 89% / 5지 11% | **은닉모드 (`kice_anchor`):** `matching` 59%, `none` 36%, `open` 5%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `45%` / 정량 `36%` / 인과 `23%`
- **부성취 동시출현 (`kice_anchor`):** 없음
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 9, 'total_weight': 11.0, 'ess': 6.3684}, hops=1.8182) | `fullrange_focus` (ESS={'active_items': 5, 'total_weight': 6.0, 'ess': 4.5}, hops=1.8333) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=2.0) | `equal` (ESS={'active_items': 9, 'total_weight': 9.0, 'ess': 9.0}, hops=1.7778)

### [10통과2-01-02] — 통합과학2 / 변화와 다양성
> 변이의 발생과 자연선택 과정을 통해 생물의 진화가 일어나고, 진화의 과정을 통해 생물다양성이 형성되었음을 추론할 수 있다.

- **표본:** 주성취 **14** (단독 `11` / 공동주성취 `3` | `KICE 2` / `G2 5` / `G1 7`) | 부성취 **1** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `13`문항 (KICE `2`, G2 `5`, G1 클러스터 대표 `6`)
- **공동주성취 융합 파트너:** `10통과1-03-01` (1문항), `10통과2-02-01` (1문항), `10통과2-02-03` (1문항)
- **주요 자료형식 (`kice_anchor`):** `passage` 47%, `graph` 32%, `model_spatial` 21%, `process_schema` 18%, `table` 12%
- **선지형식 (`equal`):** ㄱㄴㄷ 86% / 학생 7% / 5지 7% | **은닉모드 (`kice_anchor`):** `none` 44%, `matching` 29%, `open` 26%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `29%` / 정량 `56%` / 인과 `71%`
- **부성취 동시출현 (`kice_anchor`):** 없음
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 14, 'total_weight': 17.0, 'ess': 9.3226}, hops=1.7647) | `fullrange_focus` (ESS={'active_items': 7, 'total_weight': 9.0, 'ess': 6.2308}, hops=1.8889) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.0) | `equal` (ESS={'active_items': 14, 'total_weight': 14.0, 'ess': 14.0}, hops=1.5714)

### [10통과2-01-03] — 통합과학2 / 변화와 다양성
> 자연과 인류의 역사에 큰 변화를 가져온 광합성, 화석 연료 사용, 철의 제련 등에서 공통점을 찾아 산화와 환원을 이해하고, 생활 주변의 다양한 변화를 산화와 환원의 특징과 규칙성으로 분석할 수 있다.

- **표본:** 주성취 **8** (단독 `5` / 공동주성취 `3` | `KICE 2` / `G2 4` / `G1 2`) | 부성취 **3** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `8`문항 (KICE `2`, G2 `4`, G1 클러스터 대표 `2`)
- **공동주성취 융합 파트너:** `10통과2-01-05` (2문항), `10통과2-01-01` (1문항)
- **주요 자료형식 (`kice_anchor`):** `model_spatial` 46%, `photo_illust` 35%, `table` 35%, `passage` 27%, `exp_setup` 15%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `none` 38%, `open` 38%, `hybrid` 23%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `23%` / 정량 `23%` / 인과 `35%`
- **부성취 동시출현 (`kice_anchor`):** `10통과2-02-06` 12%, `10통과1-02-04` 4%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 8, 'total_weight': 13.0, 'ess': 6.1455}, hops=1.8077) | `fullrange_focus` (ESS={'active_items': 6, 'total_weight': 8.0, 'ess': 5.3333}, hops=1.875) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.5) | `equal` (ESS={'active_items': 8, 'total_weight': 8.0, 'ess': 8.0}, hops=1.5)

### [10통과2-01-04] — 통합과학2 / 변화와 다양성
> 대표적인 산⋅염기 물질의 특징을 알고, 산과 염기를 혼합할 때 나타나는 중화 반응을 생활 속에서 이용할 수 있다.

- **표본:** 주성취 **10** (단독 `10` / 공동주성취 `0` | `KICE 2` / `G2 6` / `G1 2`) | 부성취 **4** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `10`문항 (KICE `2`, G2 `6`, G1 클러스터 대표 `2`)
- **공동주성취 융합 파트너:** 없음
- **주요 자료형식 (`kice_anchor`):** `table` 91%, `graph` 31%, `model_spatial` 19%, `passage` 9%
- **선지형식 (`equal`):** ㄱㄴㄷ 90% / 5지 10% | **은닉모드 (`kice_anchor`):** `open` 59%, `hybrid` 31%, `matching` 9%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `34%` / 정량 `81%` / 인과 `9%`
- **부성취 동시출현 (`kice_anchor`):** `10통과2-01-03` 9%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 10, 'total_weight': 16.0, 'ess': 8.0}, hops=2.8125) | `fullrange_focus` (ESS={'active_items': 8, 'total_weight': 10.0, 'ess': 7.1429}, hops=2.8) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=3.0) | `equal` (ESS={'active_items': 10, 'total_weight': 10.0, 'ess': 10.0}, hops=2.8)

### [10통과2-01-05] — 통합과학2 / 변화와 다양성
> 생활 주변에서 에너지를 흡수하거나 방출하는 현상을 찾아 에너지의 흡수 방출이 우리 생활에 어떻게 이용되는지 토의할 수 있다.

- **표본:** 주성취 **8** (단독 `6` / 공동주성취 `2` | `KICE 2` / `G2 4` / `G1 2`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `8`문항 (KICE `2`, G2 `4`, G1 클러스터 대표 `2`)
- **공동주성취 융합 파트너:** `10통과2-01-03` (2문항)
- **주요 자료형식 (`kice_anchor`):** `photo_illust` 50%, `table` 38%, `dialogue` 35%, `passage` 27%, `model_spatial` 23%
- **선지형식 (`equal`):** ㄱㄴㄷ 62% / 학생 12% / 5지 25% | **은닉모드 (`kice_anchor`):** `open` 69%, `none` 27%, `hybrid` 4%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `35%` / 정량 `42%` / 인과 `73%`
- **부성취 동시출현 (`kice_anchor`):** `10통과2-01-03` 12%, `10통과2-01-04` 12%, `10통과1-02-04` 4%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 8, 'total_weight': 13.0, 'ess': 6.1455}, hops=1.6154) | `fullrange_focus` (ESS={'active_items': 6, 'total_weight': 8.0, 'ess': 5.3333}, hops=1.625) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.0) | `equal` (ESS={'active_items': 8, 'total_weight': 8.0, 'ess': 8.0}, hops=1.5)

### [10통과2-02-01] — 통합과학2 / 환경과 에너지
> 생태계 구성요소를 이해하고 생물과 환경 사이의 상호 관계를 설명할 수 있다.

- **표본:** 주성취 **6** (단독 `4` / 공동주성취 `2` | `KICE 1` / `G2 4` / `G1 1`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `6`문항 (KICE `1`, G2 `4`, G1 클러스터 대표 `1`)
- **공동주성취 융합 파트너:** `10통과2-02-02` (1문항), `10통과2-01-02` (1문항)
- **주요 자료형식 (`kice_anchor`):** `passage` 95%, `photo_illust` 53%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `none` 68%, `matching` 32%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `0%` / 정량 `0%` / 인과 `32%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-03-05` 16%, `10통과2-01-02` 16%, `10통과2-01-04` 16%, `10통과2-01-03` 5%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 6, 'total_weight': 9.5, 'ess': 4.9452}, hops=1.3158) | `fullrange_focus` (ESS={'active_items': 5, 'total_weight': 6.0, 'ess': 4.5}, hops=1.3333) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=1.0) | `equal` (ESS={'active_items': 6, 'total_weight': 6.0, 'ess': 6.0}, hops=1.3333)

### [10통과2-02-02] — 통합과학2 / 환경과 에너지
> 먹이 관계와 생태 피라미드를 중심으로 생태계 평형이 유지되는 과정을 이해하고, 환경의 변화가 생태계에 미칠 수 있는 영향에 대해 협력적으로 소통할 수 있다.

- **표본:** 주성취 **4** (단독 `3` / 공동주성취 `1` | `KICE 1` / `G2 2` / `G1 1`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `4`문항 (KICE `1`, G2 `2`, G1 클러스터 대표 `1`)
- **공동주성취 융합 파트너:** `10통과2-02-01` (1문항)
- **주요 자료형식 (`kice_anchor`):** `table` 46%, `passage` 31%, `process_schema` 31%, `graph` 23%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `hybrid` 46%, `matching` 31%, `none` 23%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `31%` / 정량 `23%` / 인과 `31%`
- **부성취 동시출현 (`kice_anchor`):** `10통과2-02-03` 46%, `10통과2-01-02` 23%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 4, 'total_weight': 6.5, 'ess': 3.0727}, hops=1.3077) | `fullrange_focus` (ESS={'active_items': 3, 'total_weight': 4.0, 'ess': 2.6667}, hops=1.25) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=1.0) | `equal` (ESS={'active_items': 4, 'total_weight': 4.0, 'ess': 4.0}, hops=1.5)

### [10통과2-02-03] — 통합과학2 / 환경과 에너지
> 온실효과 강화로 인한 지구온난화의 메커니즘을 이해하고, 엘니뇨, 사막화 등과 같은 현상이 지구 환경과 인간 생활에 미치는 영향과 대처 방안을 분석할 수 있다.

- **표본:** 주성취 **10** (단독 `8` / 공동주성취 `2` | `KICE 3` / `G2 5` / `G1 2`) | 부성취 **4** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `10`문항 (KICE `3`, G2 `5`, G1 클러스터 대표 `2`)
- **공동주성취 융합 파트너:** `10통과2-02-06` (1문항), `10통과2-01-02` (1문항)
- **주요 자료형식 (`kice_anchor`):** `graph` 60%, `process_schema` 43%, `dialogue` 20%, `exp_setup` 17%, `model_spatial` 14%
- **선지형식 (`equal`):** ㄱㄴㄷ 80% / 학생 10% / 5지 10% | **은닉모드 (`kice_anchor`):** `matching` 46%, `hybrid` 26%, `none` 17%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `71%` / 정량 `100%` / 인과 `71%`
- **부성취 동시출현 (`kice_anchor`):** 없음
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 10, 'total_weight': 17.5, 'ess': 7.9032}, hops=2.1429) | `fullrange_focus` (ESS={'active_items': 8, 'total_weight': 11.0, 'ess': 7.1176}, hops=2.1818) | `kice_only` (ESS={'active_items': 3, 'total_weight': 3.0, 'ess': 3.0}, hops=2.3333) | `equal` (ESS={'active_items': 10, 'total_weight': 10.0, 'ess': 10.0}, hops=2.0)

### [10통과2-02-04] — 통합과학2 / 환경과 에너지
> 태양에서 수소 핵융합 반응을 통해 질량 일부가 에너지로 바뀌고, 그중 일부가 지구에서 에너지 흐름을 일으키며 다양한 에너지로 전환되는 과정을 추론할 수 있다.

- **표본:** 주성취 **4** (단독 `3` / 공동주성취 `1` | `KICE 0` / `G2 4` / `G1 0`) | 부성취 **0** | `is_sparse=False`, `has_kice=False`
- **Stage 2 정성입력 샘플:** 전문 `4`문항 (KICE `0`, G2 `4`, G1 클러스터 대표 `0`)
- **공동주성취 융합 파트너:** `10통과2-02-06` (1문항)
- **주요 자료형식 (`kice_anchor`):** `process_schema` 100%, `table` 25%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `none` 75%, `open` 25%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `25%` / 정량 `75%` / 인과 `25%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-02-06` 25%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 4, 'total_weight': 6.0, 'ess': 4.0}, hops=1.5) | `fullrange_focus` (ESS={'active_items': 4, 'total_weight': 4.0, 'ess': 4.0}, hops=1.5) | `kice_only` (ESS={'active_items': 0, 'total_weight': 0.0, 'ess': 0.0}, hops=None) | `equal` (ESS={'active_items': 4, 'total_weight': 4.0, 'ess': 4.0}, hops=1.5)

### [10통과2-02-05] — 통합과학2 / 환경과 에너지
> 발전기에서 운동 에너지가 전기 에너지로 전환되는 과정을 이해하고, 열원으로서 화석 연료, 핵에너지를 이용하는 발전소가 인간 생활에 미치는 영향을 조사⋅발표할 수 있다.

- **표본:** 주성취 **6** (단독 `5` / 공동주성취 `1` | `KICE 2` / `G2 4` / `G1 0`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `6`문항 (KICE `2`, G2 `4`, G1 클러스터 대표 `0`)
- **공동주성취 융합 파트너:** `10통과1-03-03` (1문항)
- **주요 자료형식 (`kice_anchor`):** `exp_setup` 100%, `table` 38%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `none` 75%, `open` 25%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `50%` / 정량 `88%` / 인과 `50%`
- **부성취 동시출현 (`kice_anchor`):** 없음
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 6, 'total_weight': 12.0, 'ess': 5.3333}, hops=2.0) | `fullrange_focus` (ESS={'active_items': 6, 'total_weight': 8.0, 'ess': 5.3333}, hops=2.0) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.0) | `equal` (ESS={'active_items': 6, 'total_weight': 6.0, 'ess': 6.0}, hops=2.0)

### [10통과2-02-06] — 통합과학2 / 환경과 에너지
> 에너지 효율의 의미와 중요성을 이해하고, 지속가능한 발전과 지구 환경 문제 해결에 신재생 에너지 기술을 활용하는 방안을 탐색할 수 있다.

- **표본:** 주성취 **6** (단독 `3` / 공동주성취 `3` | `KICE 2` / `G2 4` / `G1 0`) | 부성취 **2** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `6`문항 (KICE `2`, G2 `4`, G1 클러스터 대표 `0`)
- **공동주성취 융합 파트너:** `10통과2-02-03` (1문항), `10통과1-01-02` (1문항), `10통과2-02-04` (1문항)
- **주요 자료형식 (`kice_anchor`):** `process_schema` 62%, `table` 50%, `dialogue` 25%
- **선지형식 (`equal`):** ㄱㄴㄷ 50% / 학생 17% / 5지 33% | **은닉모드 (`kice_anchor`):** `none` 62%, `open` 38%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `38%` / 정량 `100%` / 인과 `25%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-02-06` 12%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 6, 'total_weight': 12.0, 'ess': 5.3333}, hops=2.0) | `fullrange_focus` (ESS={'active_items': 6, 'total_weight': 8.0, 'ess': 5.3333}, hops=2.0) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.0) | `equal` (ESS={'active_items': 6, 'total_weight': 6.0, 'ess': 6.0}, hops=2.0)

### [10통과2-03-01] — 통합과학2 / 과학과 미래 사회
> 감염병의 진단, 추적 등을 사례로 과학의 유용성을 설명하고, 미래 사회 문제 해결에서 과학의 필요성에 대해 논증할 수 있다.

- **표본:** 주성취 **4** (단독 `2` / 공동주성취 `2` | `KICE 1` / `G2 3` / `G1 0`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `4`문항 (KICE `1`, G2 `3`, G1 클러스터 대표 `0`)
- **공동주성취 융합 파트너:** `10통과2-03-02` (1문항), `10통과1-02-05` (1문항)
- **주요 자료형식 (`kice_anchor`):** `graph` 60%, `exp_setup` 20%, `photo_illust` 20%, `table` 20%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `hybrid` 40%, `matching` 40%, `none` 20%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `60%` / 정량 `0%` / 인과 `60%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-01-04` 20%, `10통과1-02-05` 20%, `10통과2-03-04` 20%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 4, 'total_weight': 7.5, 'ess': 3.5714}, hops=2.2) | `fullrange_focus` (ESS={'active_items': 4, 'total_weight': 5.0, 'ess': 3.5714}, hops=2.2) | `kice_only` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=3.0) | `equal` (ESS={'active_items': 4, 'total_weight': 4.0, 'ess': 4.0}, hops=2.0)

### [10통과2-03-02] — 통합과학2 / 과학과 미래 사회
> 빅데이터를 과학기술사회에서 사용하고 있는 사례를 조사하고, 빅데이터 활용의 장점과 문제점을 추론할 수 있다.

- **표본:** 주성취 **6** (단독 `5` / 공동주성취 `1` | `KICE 2` / `G2 4` / `G1 0`) | 부성취 **0** | `is_sparse=False`, `has_kice=True`
- **Stage 2 정성입력 샘플:** 전문 `6`문항 (KICE `2`, G2 `4`, G1 클러스터 대표 `0`)
- **공동주성취 융합 파트너:** `10통과2-03-01` (1문항)
- **주요 자료형식 (`kice_anchor`):** `graph` 100%, `table` 25%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `none` 62%, `hybrid` 25%, `open` 12%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `75%` / 정량 `88%` / 인과 `38%`
- **부성취 동시출현 (`kice_anchor`):** `10통과1-01-04` 25%, `10통과2-02-03` 12%, `10통과2-03-04` 12%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 6, 'total_weight': 12.0, 'ess': 5.3333}, hops=1.625) | `fullrange_focus` (ESS={'active_items': 6, 'total_weight': 8.0, 'ess': 5.3333}, hops=1.625) | `kice_only` (ESS={'active_items': 2, 'total_weight': 2.0, 'ess': 2.0}, hops=2.0) | `equal` (ESS={'active_items': 6, 'total_weight': 6.0, 'ess': 6.0}, hops=1.5)

### [10통과2-03-03] — 통합과학2 / 과학과 미래 사회
> 인공지능 로봇, 사물인터넷 등과 같이 과학기술의 발전을 인간 삶과 환경 개선에 활용하는 사례를 찾고, 이러한 과학기술의 발전이 미래 사회에 미치는 유용성과 한계를 예측할 수 있다.

- **표본:** 주성취 **0** (단독 `0` / 공동주성취 `0` | `KICE 0` / `G2 0` / `G1 0`) | 부성취 **1** | `is_sparse=True`, `has_kice=False`
- **Stage 2 정성입력 샘플:** 전문 `0`문항 (KICE `0`, G2 `0`, G1 클러스터 대표 `0`)
- **공동주성취 융합 파트너:** 없음
- **주요 자료형식 (`kice_anchor`):** -
- **선지형식 (`equal`):** - | **은닉모드 (`kice_anchor`):** -
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `-` / 정량 `-` / 인과 `-`
- **부성취 동시출현 (`kice_anchor`):** 없음
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 0, 'total_weight': 0.0, 'ess': 0.0}, hops=None) | `fullrange_focus` (ESS={'active_items': 0, 'total_weight': 0.0, 'ess': 0.0}, hops=None) | `kice_only` (ESS={'active_items': 0, 'total_weight': 0.0, 'ess': 0.0}, hops=None) | `equal` (ESS={'active_items': 0, 'total_weight': 0.0, 'ess': 0.0}, hops=None)

### [10통과2-03-04] — 통합과학2 / 과학과 미래 사회
> 과학기술의 발전 과정에서 발생할 수 있는 과학 관련 사회적 쟁점(SSI)과 과학기술 이용에서 과학 윤리의 중요성에 대해 논증할 수 있다.

- **표본:** 주성취 **1** (단독 `1` / 공동주성취 `0` | `KICE 0` / `G2 1` / `G1 0`) | 부성취 **1** | `is_sparse=True`, `has_kice=False`
- **Stage 2 정성입력 샘플:** 전문 `1`문항 (KICE `0`, G2 `1`, G1 클러스터 대표 `0`)
- **공동주성취 융합 파트너:** 없음
- **주요 자료형식 (`kice_anchor`):** `dialogue` 100%
- **선지형식 (`equal`):** ㄱㄴㄷ 100% | **은닉모드 (`kice_anchor`):** `open` 100%
- **복합종합/정량비교/인과예측 (`kice_anchor`):** 종합 `0%` / 정량 `0%` / 인과 `0%`
- **부성취 동시출현 (`kice_anchor`):** `10통과2-03-03` 100%
- **프리셋별 ESS / 평균 홉:** `kice_anchor` (ESS={'active_items': 1, 'total_weight': 1.5, 'ess': 1.0}, hops=1.0) | `fullrange_focus` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=1.0) | `kice_only` (ESS={'active_items': 0, 'total_weight': 0.0, 'ess': 0.0}, hops=None) | `equal` (ESS={'active_items': 1, 'total_weight': 1.0, 'ess': 1.0}, hops=1.0)
