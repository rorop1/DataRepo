# Stage A V3 Human Brief — `DCI_18` × `SP_07` (`bridge`)

- **주 성취기준 (`PRIMARY`)**: `10통과2-01-04`
- **목표 열 (`CA`)**: `SP_07` (정량 계산·수치 추론 (2~3홉))
- **Anti-G1 진단**: 셀 구성 `KICE 2 / G2 4 / G1 1` (가중 밀도 **WD=15**) · 앵커 승격: `해당없음`
- **타이밍별 컨텍스트 슬라이스 준비 완료**: `B1 (1~4번)` 3,878자 · `B2 (핵심명제)` 3,585자 · `Critic/Gate (5번)` 919자

## 1. 추천 레시피 카드 (HITL #1 선택안)
### Option 1 (refine — 밀집 고품질 변형)
- **목표 열**: `SP_07` (정량 계산·수치 추론 (2~3홉))
- **출발 앵커**: `kice-2028-draft-06` (`KICE`)
- **추천 근거**: 행 내 가중 밀도 1위(WD=15, KICE 2/G2 4/G1 1). 검증된 앵커 뼈대에서 맥락·변인·수치 변형.

### Option 2 (cross — 공백/희소 셀 이중 도너 교배)
- **목표 열**: `SP_08` (자료 경향·그래프 해석 (2~3홉))
- **이중 도너**: Content `kice-2028-draft-06` + Structure `kice-2028-sample-06` (`KICE`, `DCI_03`)
- **추천 근거**: `DCI_18 × SP_08`는 현재 0건인 블루오션 셀. 타 단원 `KICE` 앵커(`kice-2028-sample-06`) 뼈대를 `10통과2-01-04` 내용에 이식.

### Option 3 (bridge — 융합·복합표상 경계 확장)
- **목표 열**: `SP_02` (직접 개념·지문/대화형 (1홉))
- **출발 앵커**: `mock-2026-10-g2-07` (`G2`)
- **추천 근거**: `Block A` 다중 성취기준 융합 브리지(`mock-2026-10-g2-07`) 기반 교과 융합 문항 설계.

## 2. 현재 모드(`bridge`) 추출 도너 요약
### Structure Donors (추론·표상 뼈대)
- **`kice-2028-draft-06`** [`KICE`, `DCI_18×SP_07`] quant_calc 3홉 / `b_table, b_model_spatial, b_multi_panel`
  - 미리보기: 다음은 중화 반응 실험이다. 이에 대한 설명으로 옳은 것만을 <보기>에서 있는 대로 고른 것은? (단, 혼합 전 모든 수용액의 온도는 같고, 혼합 용액의 부피는 혼합 전 각 수용액의 부피의 합과 같다.)

## 3. HITL #1 확정 체크리스트 (`generator_context.json` → `hitl_overrides`)
- `selected_option`: `1 | 2 | 3` (현재 기본: `bridge`, `base_item_id=kice-2028-draft-06`)
- `target_dci`: *(평가할 핵심 명제 지정)*
- `variation_axes`: `context` / `variables` / `numerical_regime` / `representation_shift`
- `radicals`: `[]` *(차별화 핵심 조건 1~2개)*
