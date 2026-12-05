# Git 추적 및 커밋 운영 규칙 (Git Tracking Policy)

> **목적:** V1(37문항) → V2(Option B 학습 코드) → V3(250+837문항 확장) 전 과정에서 대용량 바이너리·비밀정보 혼입을 막고, 텍스트 데이터·코드·문서의 변경 이력을 깔끔하게 추적하기 위한 규칙입니다.

---

## 1. 추적(Track) vs 제외(Ignore) 기준표

| 구분 | 대상 파일 / 경로 | 기준 및 이유 |
| --- | --- | --- |
| **✅ 반드시 추적** | `*.md`, `*.py`, `*.json`, `*.jsonl`, `*.yaml`, `*.toml`, `.gitignore` | 기획서, 가이드, 스크립트, 스키마, `(A, B, Z)` 데이터셋, Q-Matrix, Few-Shot 등 모든 텍스트 단일 진실 소스(SSOT) |
| **✅ 추적** | `work/*/outputs/*.jsonl`, `work/*/outputs/*.json` | V1~V3 산출물 (`text_items`, `atomic_cards`, `ab_pairs`, `q_matrix`, `z_seeds`, `z_dump` 등) |
| **✅ 추적** | `work/pilot37/db/*.json`, `work/reference/rubric_json/**` | SQLite `.db`의 1:1 텍스트 미러(`.json`) 및 루브릭 JSON/추출 스크립트 |
| **✅ 추적** | `Z extract papers/*.html`, `*.md` / `fewshot/*` / 소형 기출 PDF(`< 5MB`, `raw/01_Main Sample/`, `raw/03_mocks_2022/`) | 리서치 합성 문서, 소형 검증 이미지, 이미 추적 중인 소형 원본 기출 PDF |
| **🚫 반드시 제외** | **대용량 PDF (`≥ 5MB`)**: `raw/통합과학 선별 기출 문제집*.pdf`, `work/reference/rubric_pdf/*.pdf`, `Archive/` | 저장소 비대화 방지 (원본 로컬 보관, 필요 시 텍스트/JSON만 발췌해 추적) |
| **🚫 반드시 제외** | **재생성 가능한 바이너리**: `work/*/images/*.png`, `*.jpg`, `work/*/db/*.db` | PDF에서 재생성 가능한 문항 크롭 이미지 및 Diff 불가능한 SQLite 바이너리 (`.db` 수정 시 반드시 `.json` 미러와 동기화 후 `.json`을 커밋) |
| **🚫 반드시 제외** | **모델 가중치·체크포인트**: `*.safetensors`, `*.bin`, `*.pt`, `*.ckpt`, `*.gguf`, `*.zip`, `*.tar.gz` | V2 LoRA 가중치·모델 체크포인트는 GCP 버킷/로컬 스토리지 관리 |
| **🚫 반드시 제외** | **비밀정보·임시파일**: `.env*`, `*.pem`, `*.key`, `__pycache__/`, `*.log`, `*.tmp` | API 키·인증서 유출 방지 |

---

## 2. 향후 새 파일 추가 시 체크리스트 (에이전트·사용자 공통)

1. **5MB 용량 게이트:** 새로 추가할 파일이 `5MB` 이상인 바이너리(PDF, 이미지 묶음, 압축파일, 체크포인트)라면 먼저 [.gitignore](file:///C:/Data/.gitignore)에 패턴을 추가하고 추적에서 제외한다.
2. **DB ↔ JSON 미러 원칙:** SQLite `.db`를 수정한 경우 반드시 대응하는 `.json` 미러 파일을 동기화해 Git Diff로 변경 내용을 검증할 수 있게 한다.
3. **Atomic Commit 원칙:** 서로 성격이 다른 변경(예: 문서/가이드 vs 데이터 정제 vs 코드 구현)은 한 커밋에 섞지 않고 논리적 단위로 분리한다.
   - `docs:` 문서, 계획서, 가이드, 정책
   - `data:` 기출 JSON/JSONL, Few-Shot, Q-Matrix, `Z` 시드 추가·수정
   - `feat:` V2 파이프라인·스크립트 신규 기능
   - `fix:` 버그·추출 오류 수정
   - `chore:` `.gitignore`, 폴더 정비, 설정 변경
4. **커밋 전 3초 검증 명령:**
   ```powershell
   git status --short
   git diff --staged --stat
   ```
   스테이징 목록에 `Archive/`, `*.db`, `*.safetensors`, `.env`, 또는 `5MB+` PDF가 없는지 확인 후 커밋한다.
