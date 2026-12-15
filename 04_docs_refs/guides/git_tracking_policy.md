# Git 추적 정책

| 구분 | 대상 | 이유 |
| --- | --- | --- |
| **추적** | `*.md`, `*.py`, `*.json`, `*.jsonl`, `*.html`, `.gitignore` | 코드·문서·설정·로그 SSOT (`rank4_studio/`, `vector_toolkit/`, `03_vectors/centroids/`) |
| **추적** | `01_datasets/*/raw/*.pdf` (`< 5MB`) | 소형 기출 원본 PDF |
| **제외** | `Archive/`, `02_curriculum/official_pdfs/*.pdf`, `02_curriculum/textbooks/*.pdf` | 대용량 PDF 및 과거 아카이브 |
| **제외** | `01_datasets/*/processed/images/*.png`, `01_datasets/*/processed/db/*.db` | 재생성 가능한 이미지·구형 DB |
| **제외** | `.env*`, `*.pem`, `*.key`, `__pycache__/`, `.pytest_cache/`, `*.tmp`, `*.log` | 비밀정보 및 캐시 |

- 새 바이너리가 `5MB` 이상이면 먼저 `.gitignore`에 등록합니다.
- 커밋 접두사: `docs:`, `data:`, `feat:`, `fix:`, `chore:`.
