# CA' (`E_G4_15_sphe_K11`) 이상치 91문항 LLM 전수조사 리포트

- **전수 감사 완료**: **91 / 91문항** (Tier 1: 20 · Tier 2: 29 · Tier 3: 42, 누락·중복 0건)
- **전체 판정**: **OK 65건 (71.4%)** · **MINOR_BOUNDARY 19건 (20.9%)** · **REASSIGN_CA 0건 (0.0%)** · **TAG_ERROR 7건 (7.7%)**

## 1. Tier별 판정 집계
| Tier | 총 문항 | OK | MINOR_BOUNDARY | REASSIGN_CA | TAG_ERROR |
|---|---:|---:|---:|---:|---:|
| Tier1 | 20 | 10 | 5 | 0 | 5 |
| Tier2 | 29 | 16 | 11 | 0 | 2 |
| Tier3 | 42 | 39 | 3 | 0 | 0 |

## 2. TAG_ERROR (원천 v3_19d 태그 오류, 7건)
| 문항 ID | Tier | 현재 CA' | 제안 CA' | 태그 수정안 (`tag_fix`) | 근거 |
|---|---|---|---|---|---|
| `kice-2028-draft-02` | Tier1 | `CA_05` | `CA_04` | `pat=entity_matching` | (가)의 원소별 방출 스펙트럼과 (나)의 별 S 흡수 스펙트럼 선 위치를 교차 대조(cross=1, hops=2)해 구성 원소를 판별하는 문항이므로 direct_concept가 아니라 entity_matching(CA_04)으로 수정해야 한다. |
| `mock-2025-09-g1-02` | Tier1 | `CA_05` | `CA_02` | `b_tags=['b_photo_illust', 'b_text_narrative'] (remove b_model_spatial)` | 제시문과 선지의 그림(적혈구·수소 원자·고양이 등)은 공간 구조 해석용 모형이 아닌 단순 보조 삽화이므로 b_model_spatial을 제거하고 지문·삽화 기반 직접 개념(CA_02)으로 분류하는 것이 타당하다. |
| `mock-2026-03-g2-20` | Tier1 | `CA_05` | `CA_05` | `hops=2 -> hops=1` | 기체 방전관 방출 스펙트럼 개념과 원소별 선 위치 일치 여부를 직접 확인하는 1홉 직접 개념 문항임에도 hops=2로 과대 태깅되었으므로 hops=1로 수정하고 CA_05를 유지해야 한다. |
| `mock-2026-10-g2-07` | Tier1 | `CA_03` | `CA_02` | `pat=direct_concept, hops=1` | ㄱ·ㄷ은 단순 1홉 개념 확인이고 ㄴ도 석회 가루 중화 진술로 토양 A가 산성임만 1단계로 판별해 2홉 연쇄 추론이 없으므로, 지문·삽화 기반 1홉 직접 개념 문항(CA_02)으로 수정해야 합니다. |
| `mock-2026-10-g2-08` | Tier1 | `CA_05` | `CA_05` | `hops=1` | 성운 A와 수소의 스펙트럼 선 위치 대조(ㄱ)와 방출 스펙트럼·원소 분석 개념 확인(ㄴ·ㄷ) 모두 단일 단계로 해결되므로 hops=1로 바로잡고 CA_05를 유지하는 것이 타당합니다. |
| `mock-2026-06-g1-22` | Tier2 | `CA_01` | `CA_11` | `pat=entity_matching` | 상보적 염기 결합 규칙과 연속 염기 개수 표를 조합해 가려진 DNA 9쌍의 전체 염기서열을 역추적하는 3홉 논리 퍼즐이므로 causal_mech(CA_01)가 아니라 entity_matching 기반 CA_11로 재분류해야 한다. |
| `mock-2026-09-g1-21` | Tier2 | `CA_01` | `CA_11` | `pat=causal_mech -> pat=entity_matching` | DNA 주형 가닥 판별, 상보적 염기 서열(Ⅰ·Ⅱ) 복원, 코돈표 대조를 통한 ㉠(ⓒ) 및 (가)(번역) 추론으로 이루어진 전형적인 3홉 복합 개체 매칭 퍼즐이므로 pat을 entity_matching으로 수정하고 CA_11로 재배정해야 한다. |

## 3. REASSIGN_CA (태그는 정상이나 열 재배정 권장, 0건)
| 문항 ID | Tier | 현재 CA' | 제안 CA' | 근거 |
|---|---|---|---|---|
