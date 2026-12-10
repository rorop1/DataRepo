# BareLM ACP 재설계 인계서 (`handoff_barelm.md`)

> **작성일:** 2026-12-09 16:25 (KST)  
> **용도:** 이 세션에서 완료한 `barelm` 패키지·스킬·호출부 마이그레이션 내역만 요약 (`Block A vs Block B 작업 순서` 세션 복귀용)

---

## 1. 핵심 변경 요약

구형 가짜 프로필(`~/.agy_barelm_profile` + `USERPROFILE`/`HOME` 변조 + 건별 `agy` subprocess)을 전면 폐기하고, **공식 `agy acp` 웜 서버 기반 Python 패키지**(`barelm 0.2.0`, editable 설치 완료)로 교체했습니다.

- **백엔드:** `agy acp --agent barelm --include-default-customizations=false --stdio` (단일 프로세스 웜 서버 + 독립 `session/new` 병렬 멀티플렉싱, `USERPROFILE` 무변조, Windows 32KB argv 한계 없음)
- **JSON 강제:** `agy --json-schema` 미사용(4-turn 루프 회피) → `parse_json_response()` + `validator` + 자동 재시도
- **동시성:** 호출자 지정 상한(기본 `concurrency=4`) + AIMD 적응형 조절(429/타임아웃 시 절반 축소, 연속 성공 시 회복)
- **토큰/에러 추적:**
  - `lm.last_usage`, `lm.total_usage`, `lm.call_count`, `lm.error_count`, `lm.throttle_count` 자동 누적
  - `lm.summary()` 1줄 요약 반환 (`errors > 0` 또는 `throttles > 0`일 때만 `log_file` 경로 포함)
  - 자동 일별 JSONL 로깅 (stdout 오염 0): `C:\Users\rorop1\.gemini\logs\barelm\YYYY-MM-DD.jsonl` (`event: "call"` + `event: "batch_summary"`)

---

## 2. 수정·생성된 파일

### A. `barelm` 스킬 & 패키지 (`C:\Users\rorop1\.gemini\config\skills\barelm\`)
- [barelm.py](file:///C:/Users/rorop1/.gemini/config/skills/barelm/barelm.py): `BareLM`, `call_barelm`, `call_barelm_json`, `parse_json_response`, `_AdaptiveLimiter`, 자동 JSONL 로깅, `lm.summary()`
- [pyproject.toml](file:///C:/Users/rorop1/.gemini/config/skills/barelm/pyproject.toml): 외부 의존성 0, `pip install -e` 설치 완료
- [SKILL.md](file:///C:/Users/rorop1/.gemini/config/skills/barelm/SKILL.md): 원샷 코드 예시 중심의 미니멀 스킬 (청크 패킹 `~5-10 items per prompt`, `lm.summary()` 유도)
- [test_barelm_contract.py](file:///C:/Users/rorop1/.gemini/config/skills/barelm/test_barelm_contract.py): 계약 테스트 (`--offline` 5/5 PASS, 토큰 소모 0)

### B. 워크스페이스 마이그레이션 파일 (`C:\Data\01_datasets\vectors\v2\`)
- [tag_format_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_format_v2.py): **호출부만** `BareLM` 웜 서버로 교체 (`+31/-103`줄). `PROMPT_FORMAT_V2`, 10D 스키마, 인코딩·검증 로직은 **일절 미수정**.
- [tag_solving_mechanisms_v2.py](file:///C:/Data/01_datasets/vectors/v2/tag_solving_mechanisms_v2.py): **호출부만** `BareLM` 웜 서버로 교체 (`+31/-103`줄). `PROMPT_V2`, 검증·인코딩 로직은 **일절 미수정**.

---

## 3. 검증 결과

- **오프라인 계약 테스트 (`--offline`):** 5/5 PASS (`adaptive_limiter`, `fail_closed`, `parse_json`, `usage_tracking`, `jsonl_logging` + `summary()`)
- **라이브 스모크 테스트 (`gemini-4-hydrogen-low`, 재시도 0건):**
  - Block B + C 5문항: `BLOCK_B_OK (10.67s)` + `BLOCK_C_OK (9.61s)` = 총 `20.62s`
  - Block B + C 1문항(`kice-2028-draft-01`): Block B `5,470` tokens(`8.27s`), Block C `5,801` tokens(`3.14s`), 합계 `11,271` tokens
  - 자동 JSONL 로깅 검증 (Block B 1문항): `5,403` tokens(`7.31s`), [2026-12-09.jsonl](file:///C:/Users/rorop1/.gemini/logs/barelm/2026-12-09.jsonl)에 `call` + `batch_summary` 2줄 정상 기록 확인

---

## 4. 다른 세션에서 바로 참고할 사항

- **기존 CLI 실행법 동일:** `tag_format_v2.py` / `tag_solving_mechanisms_v2.py`는 기존 인자 그대로 실행하면 내부적으로 `BareLM` 웜 서버를 사용합니다.
- **새 스크립트 작성 시:**
  ```python
  from barelm import BareLM, call_barelm, call_barelm_json

  with BareLM(model="gemini-4-hydrogen-low", concurrency=4) as lm:
      items = lm.map(chunk_prompts, as_json=True, validator=check_fn)
      print(lm.summary())
  ```
- **미정리 항목:** 구형 `~/.agy_barelm_profile` 폴더는 아직 디스크에 남아 있음(사용자 확인 후 삭제 가능).
