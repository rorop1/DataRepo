# Git 추적 및 커밋 운영 규칙 (Git Tracking Policy)

> **목적:** 287문항 기반 `Block A × CA` Vector-Native 폐루프 HITL 파이프라인(`SPEC.md` V3) 전 과정에서 대용량 바이너리·비밀정보 혼입을 막고, 텍스트 데이터·코드·문서의 변경 이력을 깔끔하게 추적하기 위한 규칙입니다.

---

## 1. 추적(Track) vs 제외(Ignore) 기준표

| 구분 | 대상 파일 / 경로 | 기준 및 이유 |
| --- | --- | --- |
| **✅ 반드시 추적** | `*.md`, `*.py`, `*.json`, `*.jsonl`, `*.yaml`, `*.toml`, `.gitignore` | `SPEC.md`, `handoff.md`, `stage_a/`, `vector_toolkit/`, `ca_eval/`, `block_a_prime_eval/`, `block_bc_audit/` 등 모든 텍스트 단일 진실 소스(SSOT) |
| **✅ 추적** | `01_datasets/vectors/v3/*.json`, `01_datasets/*/processed/json/**`, `02_curriculum/standards/**` | SQLite `.db`의 1:1 텍스트 미러(`.json`) 및 성취기준 루브릭 JSON/프리뷰 |
| **✅ 추적** | `01_datasets/kice2028_37/raw/`, `01_datasets/mocks2022_250/raw/` (소형 PDF `< 5MB`) | 이미 추적 중인 소형 원본 기출 PDF |
| **🚫 반드시 제외** | **대용량 PDF (`≥ 5MB`) 및 아카이브**: `02_curriculum/official_pdfs/*.pdf`, `02_curriculum/textbooks/*.pdf`, `Archive/` | 저장소 비대화 방지 (원본·구버전 자산은 로컬 `Archive/` 보관) |
| **🚫 반드시 제외** | **재생성 가능한 바이너리**: `01_datasets/*/processed/images/*.png`, `figures/**/*.png`, `*.db` | PDF에서 재생성 가능한 이미지 및 Diff 불가능한 SQLite 바이너리 (`.db` 수정 시 `.json` 미러와 동기화 후 `.json` 커밋) |
| **🚫 반드시 제외** | **비밀정보·임시파일**: `.env*`, `*.pem`, `*.key`, `__pycache__/`, `*.log`, `*.tmp` | API 키·인증서 및 캐시 유출 방지 |

---

## 2. 새 파일 추가 및 커밋 체크리스트

1. **5MB 용량 게이트:** 새로 추가할 파일이 `5MB` 이상인 바이너리라면 먼저 `.gitignore`에 패턴을 추가하고 추적에서 제외한다.
2. **DB ↔ JSON 미러 원칙:** SQLite `.db`를 수정한 경우 대응하는 `.json` 미러 파일을 동기화해 Git Diff로 변경 내용을 검증할 수 있게 한다.
3. **Atomic Commit 원칙:** 변경 성격에 따라 커밋 접두사를 구분한다 (`docs:`, `data:`, `feat:`, `fix:`, `chore:`).
4. **커밋 전 검증 명령:**
   ```powershell
   git status --short
   git diff --staged --stat
   ```
   스테이징 목록에 `Archive/`, `*.db`, `.env`, 또는 `5MB+` PDF가 없는지 확인 후 커밋한다.
