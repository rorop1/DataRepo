# 통합과학1·2 문항 생성기 데이터 파이프라인 가이드 (V1·V2 완료 · V2.5~V4 로드맵)

이 문서는 **2022 개정 교육과정 통합과학1·통합과학2** 기반 문항 생성기 프로젝트의 다음 세션을 위한 인수인계 가이드입니다.

---

## 1. 프로젝트 의도 (Confirmed Intent)

- **최종 목표:** 통합과학1·2 문항 생성기 구축 (PostgreSQL 하이브리드 검색 + LLM 검색 도구 연동 + 향후 개인 참여형 문항 축적 및 파인튜닝)
- **핵심 아키텍처 원칙:**
  1. **엔티티 분리 + 세세한 ID(`id` / `parent_id`) 연결:** LLM이 필요한 `id`만 점진적으로 로드(Progressive Disclosure)하도록 파일·레코드를 분리한다.
  2. **공식 원문 100% 보존:** V1 기준 데이터는 교육과정·성취수준 PDF 원문을 그대로 유지한다(줄바꿈·머리글·쪽번호 노이즈만 정제).
  3. **단계적 확장:**
     - `V1`: 교육과정·성취수준 기준 JSON (완료)
     - `V2`: JSON 데이터셋 단계적 축적 (`V2-2` `raw\01_Main Sample` 37문항 JSON화 **[완료·검수 완료]** → `V2-3` `raw\03_mocks_2022` 학평 250문항 JSON화 **[완료·검수 완료]**; 나머지 보류 소스는 필요 시 편입)
     - `V2.5` *(V2 기준 Out of Scope)*: **수식·유니코드 깨짐 일괄 정제** 선행 후 **PostgreSQL 하이브리드 검색 DB** 구축 (관계형 필터 + 키워드 BM25/`pg_trgm` + `pgvector` + RRF)
     - `V3`: LLM 검색 도구 연동 + 문항 생성 시행착오 및 데이터/검색 고도화
     - `V4+` *(완전 Out of Scope)*: 개인 참여(크라우드소싱), 선호도 로그(DPO/ORPO), LLM 파인튜닝(SFT 1·2차) *(단, V2 JSON 및 V2.5 DB 스키마에 `source_type`, `verified` 확장 컬럼만 미리 확보)*
  4. **인간 평가자 가드레일 (Human-in-the-Loop Gate):** 각 단계·데이터 소스·필드 편입 전 *"이걸 다 넣는 게 맞는가?"*를 점검하고, **추천안 3가지 제시 → 인간 평가자 판단**으로 채택/보류/제외를 결정한다.
- **경로 규칙:** 워크스페이스 루트는 `C:\Data\`이며, 모든 추출 스크립트(`extract_v1.py`, `extract_v2_2.py`, `extract_v2_3.py`)는 `Path(__file__).resolve().parents[3]` 기반 상대 경로로 정규화되어 드라이브 경로에 독립적이다.
- **불변 제약:** `raw\` 아래 원본 파일은 절대 수정하지 않는다.

---

## 2. V1 완료 현황 (Current Baseline)

### 생성된 산출물 (`processed\rubric\v1\`)
| 파일 | 내용 | 건수 | 비고 |
|---|---|---|---|
| `domains.json` | 영역 메타, 내용 체계, 탐구 활동, 적용 시 고려 사항, 영역별 성취수준(A~E × 3범주) | **6건** | 통합과학1 3영역 + 통합과학2 3영역 (유니코드/PUA 깨짐 0건) |
| `standards.json` | 성취기준 원문, 성취기준 해설, 성취기준별 성취수준 | **31건** | 통합과학1 16건 + 통합과학2 15건 (유니코드/PUA 깨짐 0건) |
| `extract_v1.py` | V1 추출 파이프라인 스크립트 (`pdfplumber` 기반) | 1개 | 경로 정규화 완료(`Path(__file__).resolve().parents[3]`), 재실행 가능 |

### 다음 세션이 반드시 알아야 할 V1 데이터 특성
1. **기준 교육과정 PDF:** `raw\02_reference\rubric\[별책9]22개정과학과교육과정.pdf`(교육부 고시 제2022-33호)를 단일 기준으로 사용한다.
2. **3수준 성취기준 예외:** `10통과2-03-01`, `10통과2-03-02` 2건은 원문 기준 3수준(`A / C / E`, `level_scale: 3`)이다. 나머지 29건은 모두 5수준(`A / B / C / D / E`, `level_scale: 5`)이다.
3. **묶음 해설 / 해설 없음:**
   - `10통과1-03-01`, `10통과1-03-02`는 원문에 `[10통과1-03-01∼02]` 묶음 해설로 되어 있어 양쪽 모두에 저장하고 `explanation_shared_with` 필드로 표시했다.
   - `10통과1-01-03`, `10통과2-01-01`, `10통과2-02-02`, `10통과2-02-03`, `10통과2-03-01`, `10통과2-03-03`, `10통과2-03-04` 7건은 원문 `(가) 성취기준 해설`이 없으므로 `explanation: null`이다.
4. **단원 귀속 정보:** `<탐구 활동>`과 `(나) 성취기준 적용 시 고려 사항`은 교육과정 원문이 영역(단원) 단위이므로 `domains.json`에 저장되어 있으며, `standards.json`의 `parent_id`로 연결된다.

---

## 3. V2 가이드 — JSON 데이터셋 단계적 축적

### V2 목표 및 단계 구분
V2에서는 V1의 `domain_id` / `standard_id`를 외래 키로 참조하는 **구조화된 JSON 데이터셋을 단계적으로 축적**하는 데 집중한다.

1. **V2-2 (완료 & 검수 완료): `01_Main Sample` JSON화 (37문항)**
   - 산출물:
     - `processed\rubric\v2\v2_2_kice_2028_samples.json` (**37건**: 평가원 본 예시문항 25건 + 개편안 시안 12건, 이미지 속 텍스트/표/대화 전사, `secondary_standard_ids` 6건, `standard_tagging` [`method: "kice_official"`, `confidence: "high"` 31건 / `"medium"` 6건 및 6건 `rationale` 이관 완료] 포함)
     - `processed\rubric\v2\extract_v2_2.py` (추출·검증 스크립트; `SECONDARY_STANDARD_RATIONALE`, `standard_tagging` 검증 및 상대 경로 정규화 반영, `--verify-only` 통과)
     - `processed\images\2028학년도_수능_예시문항_{평가원_Q01..Q25, 시안_Q01..Q12}.png` (37건 전체 흑백 `mode: L`)
     - `processed\figures\통합과학 exampe figures\2028학년도_수능_예시문항_*_fig*.png` (43건 전체 흑백 `mode: L`)
   - 검수 상태: 인간 평가자 검수 및 `standard_tagging.rationale` 이관 완료.
   - 원본 경로: `raw\01_Main Sample` (평가원 공식 예시문항·안내자료집·개편안 시안 PDF 대상)
2. **V2-3 (1차 완료 & 검수 완료: `03_mocks_2022` 학평 10회분 250문항 JSON화 / 잔여 소스 보류):**
   - **완료 산출물 (`03_mocks_2022` 통합과학 10회분 250문항):**
     - `processed\rubric\v2\v2_3_mocks_2022.json` (**250건**: 원문·정답·배점·공식 `intent`·공식 `explanation`·이미지/그림 경로 + V1 `standard_ids`/`secondary_standard_ids`/`domain_ids` 매핑 [`high` 205건 / `medium` 45건]; `behavior_area`/`content_area`는 `null`, `verified: false` 상태)
     - `processed\rubric\v2\v2_3_standard_tags.json` (250건 `standard_ids` 근거·확신도·`secondary_standard_ids` 저장본)
     - `processed\rubric\v2\extract_v2_3.py` (추출·병합·검증 스크립트; 상대 경로 정규화 반영, `--verify-only` 통과)
   - 검수 상태: 인간 평가자 검수 완료.
   - **잔여 보류 소스 (필요 시 V3 시행착오 중 선별 편입):**
     - **공식 예시 평가도구** (`(고)2022개정_11_과학과_성취수준.pdf`, 통합과학1 p.45~122, 통합과학2 p.137~202) — *장황·실효성 부족으로 V2-1에서 보류*
     - **기타 기출·보강 소스** (`선별 기출 문제집(1·2부)`, 최소 성취수준 보장지도 자료, 단원별 대표 오개념 DB 등)

### V2-1 스키마 설계 및 PDF 파싱 주의사항 (`p.45~51` 점검 결과)
- **스키마 선택안 (가드레일 검토 대상):**
  - **안 2 (문항·루브릭 핵심 단일 JSON):** `v2_1_official_assessments.json`에 핵심 문항·루브릭·채점 시 고려 사항·예시 답안만 단일 저장.
  - **안 3 (2-파일 분리형):** `v2_1_official_assessments.json`(핵심 문항·루브릭·예시 답안) + `v2_1_official_notes.json`(`development_notes` 등 부가 원문, 동일 `id`로 연결)로 분리 저장.
- **확장용 훅(Hook) 필드:** 모든 레코드에 `source_type`(`official_rubric` | `csat_2028_sample` | `main_20` | `edu_office_exam` | `user_contributed` | `synthetic_verified`)과 `verified` (`boolean`)를 포함한다.
- **PDF 파싱 유의사항:**
  1. **수식/기호 유니코드 깨짐 정제:** PDF 추출 시 HWP/수학 기호(``, ``, `` 등)가 혼입되므로(예: `Wh = (mAh × V) / 1000`), 추출 파이프라인에서 정규화/정제 처리가 필요하다.
  2. **V1 기준 참조 원칙:** 성취기준별 성취수준(A~E)은 V1 `standards.json`을 단일 원천으로 삼고, V2 JSON에서는 `standard_ids` 외래 키로 참조한다.

### V2 완료 기준 (Definition of Done)
- 모든 레코드의 `domain_id`와 `standard_ids`가 V1 `domains.json` / `standards.json`의 실제 ID와 100% 매칭된다.
- 이미지/표/그래프가 포함된 문항은 모두 텍스트 설명 또는 페이지·이미지 참조(`page`, `bbox` 또는 추출 이미지 경로)를 남긴다.
- 자동 검증 스크립트로 스키마·필수 필드·ID 무결성 검사를 통과한다.

---

## 4. HWP 서식·폰트 자산 (`hwp_format\`)

평가원 서식·폰트 자료는 워크스페이스 루트 `hwp_format\`에 모여 있다.

### 디렉토리 구조 및 핵심 산출물
- `hwp_format\item_font_guide.md`: KICE 과탐 문항 본문 전용 폰트·타이포그래피 가이드 (문항 부위별 4개 폰트 패밀리, `HYhwpEQ` ↔ LaTeX 대응표, HFT→TTF 대체 매핑).
- `hwp_format\chrome_font_ref.md`: 시험지 외곽(표지·머리말·쪽번호 등) 참고 문서.
- `hwp_format\hft to ttf\`: HFT → TTF/SVG 패밀리 병합 변환본 (`ttf\` 13종: `GMJ.ttf`, `JGT.ttf`, `SMJ.ttf`, `HCDNR.ttf`, `HCSGRP.ttf`, `TEDNR.ttf`, `TEGMJ.ttf`, `TEJGT.ttf`, `TEJMJ.ttf`, `TESGR.ttf`, `ENGMJI.ttf`, `ENJGTI.ttf`, `ENSMJI.ttf` 및 `svg\` 13종, `conversion_stats.json`, `hft rendering_differences_report.md`).
- `hwp_format\nonhft font file\`: 원본 TTF/SVG 자산 (`ttf\` 5종: `batang.ttf`, `H2HDRM.TTF`, `HYHWPEQ.TTF`, `malgun.ttf`, `malgunbd.ttf` 및 `svg\` 5종).
- `hwp_format\raw\`: 원본 HWP/PDF 기출(`2021학년도 대수능_6월 모의평가_문제지_물리학Ⅰ.hwp/.pdf`, `화학Ⅱ.hwp/.pdf`) 및 `chem2_2021_06_crops\` (`q01.png`~`q20.png`, `manifest.json`).

---

## 5. V2.5 · V3 가이드 & V4+ Out of Scope

### 5.1 V2.5 — 통합 데이터 정제 및 PostgreSQL 하이브리드 검색 DB 구축 *(V2 Out of Scope)*
- **사전 정제 단계 (Pre-V2.5 수식·유니코드 정제):**
  - 진단 결과: `v1` (`domains.json`, `standards.json`) 깨짐 0건, `v2_2_kice_2028_samples.json` PUA 20건(`\ue04f`, `\ue06d`, `\ue0e5`, `\ue0e6`, `\ue0ec`), `v2_3_mocks_2022.json` PUA 0건 / 전각 물결표 `～` 1건 확인.
  - `HYHWPEQ.TTF`(`hwp_format\nonhft font file\ttf\HYHWPEQ.TTF`) 및 원본 문항 크롭 이미지(`processed\images\*.png`)를 대조하여 PUA·수식·첨자 깨짐을 일괄 정제하고, 검증 스크립트에 `PUA 0건` assertion을 추가한다.
- **핵심 원칙:** 메타데이터·루브릭 본문은 `JSONB`에 저장하되, **코사인 유사도 계산까지 `JSONB` 배열로 직접 수행하지 않는다.** (인덱스 미지원으로 대용량 시 급격히 느려짐)
- **하이브리드 검색 아키텍처:** **관계형/메타데이터 필터**(`standard_id`, `target_levels`, `item_type`) + **키워드 검색**(BM25 / `pg_trgm`) + **`pgvector` 코사인 유사도**(`hnsw`, `<=>`)를 **RRF(Reciprocal Rank Fusion)**로 결합한다.
- **권장 테이블 구성 (PostgreSQL + `pgvector` + `pg_trgm`/BM25):**
  - `rubric_domains (id TEXT PK, subject TEXT, data JSONB, embedding vector(dim))`
  - `rubric_standards (id TEXT PK, domain_id TEXT FK, subject TEXT, data JSONB, embedding vector(dim))`
  - `assessment_items (id TEXT PK, source_type TEXT, domain_id TEXT FK, standard_ids TEXT[], secondary_standard_ids TEXT[], target_levels TEXT[], data JSONB, embedding vector(dim), verified BOOLEAN)` *(검색 시 `standard_ids` 주 매칭 + `secondary_standard_ids` 보조 가중치로 활용 가능)*
  - 벡터 인덱스: `CREATE INDEX ON ... USING hnsw (embedding vector_cosine_ops);`
  - JSONB 인덱스: `GIN` 인덱스 (`data @> '...'` 필터링용)
  - 키워드 인덱스: `pg_trgm` GIN 인덱스 또는 BM25 인덱스

### 5.2 V3 — LLM 검색 도구 연동 및 문항 생성 시행착오
DB 구축 완료 후, LLM에게 검색 도구를 제공해 실제 문항 생성 품질과 검색 효율을 검증·고도화한다.
1. **2단계 도구 인터페이스:** 1차 `요약 카드 검색`(경량 메타·핵심 소재) → 2차 `상세 조회`(`get_detail(id)`)로 토큰 낭비와 노이즈를 통제한다.
2. **점진적 컨텍스트 로딩 (Progressive Disclosure):**
   - **1단계 (라우팅/검색):** 사용자 요청으로 `rubric_standards`에서 하이브리드 검색 Top-K `standard_id` 선택.
   - **2단계 (기준 로드):** 선택된 `standards` 1~2건 + `parent_id`에 해당하는 `domains`의 `considerations`·`content_system`·해당 등급 `domain_achievement_levels`만 로드.
   - **3단계 (예시 로드):** 해당 `standard_id`와 `target_level`에 맞는 `assessments` 1~3건을 few-shot으로 로드해 문항·루브릭 생성.

### 5.3 V4 이후 (완전 Out of Scope)
- **개인 참여(크라우드소싱):** 사용자 문항 등록·수정 및 검수(`verified=true`) 후 인덱스 편입.
- **선호도 로그 축적:** AI 생성 결과 채택/수정/폐기(`prompt_context`, `chosen`, `rejected`) 로그 저장.
- **파인튜닝(SFT 1·2차 · DPO/ORPO):** V1→V2 SFT, 난이도 분기(A↔C↔E) 합성 데이터, 선호도 로그 기반 DPO 정렬.

---

## 6. 다음 세션 시작 체크리스트 (Next Session Kickoff)

1. **V1 / V2-2 / V2-3 무결성 확인 (누적 287문항):** `processed\rubric\v1\domains.json`(6), `standards.json`(31), `processed\rubric\v2\v2_2_kice_2028_samples.json`(37), `v2_3_mocks_2022.json`(250) 존재 및 `extract_v2_2.py --verify-only`, `extract_v2_3.py --verify-only` 통과 확인 *(검수 완료)*.
2. **V2.5 진입 전 수식·유니코드 정제 완료:** `v2_2` PUA 20건(`\ue04f`, `\ue06d`, `\ue0e5`, `\ue0e6`, `\ue0ec`)과 `v2_3` 전각 `～` 1건 및 비-PUA 수식·첨자 깨짐을 `HYHWPEQ.TTF`(`hwp_format\nonhft font file\ttf\HYHWPEQ.TTF`) 및 원본 크롭 이미지(`processed\images\*.png`)와 대조해 정제하고, 검증 스크립트에 `PUA 0건` assertion을 추가한다.
3. **V2.5 PostgreSQL 하이브리드 검색 DB 구축:** 정제 완료 후 Docker 기반 PostgreSQL(`pgvector` + `pg_trgm`/BM25 + RRF) 구축으로 진행. 잔여 보류 소스(`선별 기출 문제집` 등)는 V3 중 부족한 성취기준 확인 시 선별 편입.
