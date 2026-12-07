# GEPA Peripheral Guide: LM Calls & Prompt Tips

> 상시 주입되지 않는 참고 문서입니다. 프롬프트 또는 LM 래퍼 수정 시에만 열람하세요.

1. **`barelm` 격리 프로필 (`agy_lm.py`)**
   - `AgyCLIModel` 기본값은 `~/.agy_barelm_profile` + `--agent barelm` + `--disable-slash-commands` + 빈 `cwd`입니다.
   - 하네스 입력 오버헤드를 `14,780 → 2,465 tok (-83.3%)`로 유지합니다.

2. **`call_lm_json` + 1줄 JSON 키 힌트 (`schemas.py`)**
   - `agy --json-schema` 직접 전달 시 내부 멀티턴 루프로 입력·출력이 2~4배 증폭됩니다.
   - `call_lm_json()`은 `json_schema=None` 1차 시도 후 실패 시에만 1회 폴백합니다.
   - 단, 프롬프트에 실제 JSON 키 예시 1줄이 없으면 모델이 임의 키를 만들어 2회 폴백이 발생합니다 (실측 `14,392 → 3,213 tok`, `-71.9%`).

3. **Compact JSON 직렬화 & 정적 프리픽스**
   - 프롬프트에 삽입되는 JSON(`blueprint` 등)은 `json.dumps(..., ensure_ascii=False, separators=(",", ":"))`를 우선합니다.
   - `points` 등 동적 값은 프롬프트 하단에 배치해 앞단 프리픽스 캐시를 유지합니다.

4. **생성/판정 프롬프트 내 글자수 상한 지시 금지**
   - Stage 1 프롬프트에 `"40~80자 압축"` 제약을 추가한 실측에서 `thinking_tokens`가 `1,741 → 2,453 (+40.9%)`로 역증가했습니다.
   - 길이 관리는 생성 프롬프트 지시가 아니라 Reflection 사후 압축(`moo_strategies.py`, `run_gepa.py`)으로 처리합니다.
