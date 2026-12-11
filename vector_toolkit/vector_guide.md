# Block A / B' / C' 수동 활용 치트시트 (`vector_guide.md`)

`C:\Data\vector_toolkit\`는 확정된 `v3_839d` 벡터(`Block A` 820D + `Block B'` 8D + `Block C'` 11D), 행 축(`Block A`, `K=22`), 열 축(`CA'`, `K=11`, `E_G4_15_sphe_K11`)을 원천 데이터 수정 없이 직접 조회·재가중·투영하기 위한 경량 도구 모음입니다.

## 1. 빠른 실행 명령어 (PowerShell, `C:\Data` 기준)

```powershell
# 1) 검증된 7종 프리셋 확인
python vector_toolkit\abc_query.py presets

# 2) 프리셋 기반 유사 기출 Top-10 검색
python vector_toolkit\abc_query.py similar --id kice-2028-sample-11 --preset ca_prime_axis --top-k 10

# 3) 원하는 A:B':C' 비율을 직접 넣어 검색 (예: 내용 50% + 자료 20% + 추론 30%)
python vector_toolkit\abc_query.py similar --id kice-2028-sample-11 --weights 0.5 0.2 0.3 --top-k 5

# 4) 같은 단원(Block A 행) 안에서 순수 제시자료·추론 변형만 검색
python vector_toolkit\abc_query.py similar --id kice-2028-sample-11 --preset same_std_variant --same-row

# 5) 신규 문항 태그만으로 확정 CA'(K=11) 소속 및 최근접 기출 즉시 계산
python vector_toolkit\abc_query.py assign-ca --pat quant_calc --hops 2 --b table,graph --multi-panel --cross --mask 0.5

# 6) 2축 매트릭스 특정 셀 조회 (Primary + Block A Secondary + 복합 표상 참고 + 폴백)
python vector_toolkit\abc_query.py cell --row C02 --col CA_04

# 7) 문항 메타데이터 전체 확인 / 287문항 무결성 자가 점검
python vector_toolkit\abc_query.py info --id kice-2028-sample-11
python vector_toolkit\abc_query.py self-test
```

## 2. 상황별 프리셋 선택표 (`vector_recipes.json`)

| 프리셋 | 블록 에너지 (`A : B' : C'`) | 세부 규칙 | 언제 쓰나? |
|---|---|---|---|
| `default` | `0.40 : 0.30 : 0.30` | 블록별 L2 정규화 후 $\sqrt{w}$ 결합 | 내용·자료·추론을 고루 고려한 일반 유사 문항 검색 |
| `block_a_axis` | `1.00 : 0.00 : 0.00` | `Block A` 820D 단독 (`TF-IDF 0.6 : std 0.2 : disc 0.2`) | 동일 단원·성취기준 개념 문항 검색 |
| `ca_prime_axis` | `0.00 : 0.235 : 0.765` | `w_pat=1.393`, `w_hops=0.775`, 보조 3축 억제(`0.062/0.023/0.017`) | 확정 `CA'` 열 축 기준 단원 횡단 동일 추론·자료 뼈대 검색 |
| `same_std_variant` | `0.00 : 0.40 : 0.60` | `A` 제거, `B'` 비중 상향 | `--same-row`와 함께 같은 단원 내 변형 문항 비교 |
| `cross_unit_structure` | `0.00 : 0.30 : 0.70` | `v3` 고정 기준 공간(`B30:C70`) | 타 단원에서 유사 풀이 구조 문항 발굴 |
| `solving_only` | `0.00 : 0.00 : 1.00` | `Block C'` 11D 단독 | 순수 추론·인지 구조만 비교 |
| `stimulus_only` | `0.00 : 1.00 : 0.00` | `b_multi_panel` 제외 핵심 7D 단독 | 단원·추론 무관하게 순수 제시자료 형태만 비교 |

## 3. 수동 가중치 조정 시 주의할 3가지 규칙
1. **$\sqrt{w}$ 에너지 스케일링 필수**: 블록별 L2 정규화 후 $\sqrt{w_A}, \sqrt{w_B}, \sqrt{w_C}$를 곱해야 코사인 유사도 기여도가 정확히 $w_A : w_B : w_C$가 됩니다(`abc_query.py`가 자동 처리).
2. **보조 복잡도 3축 과가중 금지**: `b_multi_panel`, `c_cross_panel_link`, `c_hidden_masking` 가중치가 `0.3`을 넘으면 추론 원형(`pat_6way`)과 핵심 표상 분별력이 흐려집니다. 구조 검색 시에는 `--use-ca-subweights`를 켜고, 난이도·복합도는 스칼라 필터로 분리하세요.
3. **복합 표상 경계 판별**: `ca_prime_axis`에서는 `w_c=0.765` 비중이 커서 같은 추론 원형끼리 기본 유사도가 높게 깔립니다. 표상이 겹친 경계 문항은 `stimulus_only` 프리셋이나 `secondary_hint.margin`(`< 0.03`이면 근접 경계)을 함께 확인하세요.

## 4. 파이썬 스크립트에서 직접 불러 쓰기

```python
from vector_toolkit.abc_query import VectorToolkit

tk = VectorToolkit()
hits = tk.query_similar("kice-2028-sample-11", weights=(0.5, 0.2, 0.3), top_k=5)
assigned = tk.assign_ca(pat="entity_matching", hops=2, b_tags=["table", "model_spatial"], multi_panel=True, mask=0.5)
```

## 5. 신규 문항 태깅 5대 불변식 (`INV-1~5`)
- **INV-1**: 핵심 표상 7D(`table`, `graph`, `exp_setup`, `model_spatial`, `process_schema`, `photo_illust`, `text_narrative`) 중 최소 1개 필수.
- **INV-2**: 6대 추론 원형(`direct_concept`, `entity_matching`, `causal_mech`, `data_trend`, `quant_calc`, `inquiry_design`) 중 정확히 1개.
- **INV-3**: 추론 홉(`1`, `2`, `3`) 중 정확히 1개 (`direct_concept`은 기본 1홉).
- **INV-4**: `--cross` 사용 시 `--multi-panel` 및 `--hops >= 2` 필요.
- **INV-5**: `--pat entity_matching` 사용 시 `--mask >= 0.5` 및 `--hops >= 2` 필요.
