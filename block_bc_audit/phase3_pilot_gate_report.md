# Phase 3: 20문항 파일럿 게이트 검증 보고서 (`v3_19d`)

- **파일럿 게이트 판정:** **PASS ✅** (기준: 모든 핵심 축 일치도 ≥ 85%, 하드 불변식 위반 0건, 단일 패턴 점유율 ≤ 50%)
- **하드 불변식 위반 (`INV-1~5`):** `0건`
- **종합 파일럿 일치도:** **98.9%**

| 검증 축 | 파일럿 일치도 | Cohen's $\kappa$ | 게이트(≥85%) |
|---|---:|---:|---|
| `Block B'` (8D 평균) | 99.4% | — | PASS |
| `primary_reasoning_6way` | 100.0% | 1.000 | PASS |
| `reasoning_hops` (1/2/3) | 100.0% | 1.000 | PASS |
| `c_cross_panel_link` | 100.0% | — | PASS |
| `c_hidden_masking` (유무) | 95.0% | — | PASS |

## 파일럿 6-way 추론 원형 분포 (과포화 해소 확인)

- `c_pat_entity_matching`: 6건 (30%)
- `c_pat_direct_concept`: 5건 (25%)
- `c_pat_causal_mech`: 3건 (15%)
- `c_pat_data_trend`: 2건 (10%)
- `c_pat_quant_calc`: 2건 (10%)
- `c_pat_inquiry_design`: 2건 (10%)
