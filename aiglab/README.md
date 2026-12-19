# `aiglab/` — 문항 출제 초안·기록 작업 공간

LLM 문항 출제·변형·융합 작업의 초안 파일과 실행 기록을 저장하는 전용 폴더입니다.

- **출제 산출물·메모:** 이 폴더(`aiglab/`) 아래에만 작성·보관합니다.

## 디렉터리 구조

- **루트 (공용 파이프라인·도구):** `db_profiler.py`(+ `db_profiler_guide.md`), `preprocess.py`, `warning.py`(+ `preprocess.md`), `render_kice_pdf_py.py`, `panel_combiner.py`, `kice_mpl_font.py`
- **`kice_render_assets/`:** 평가원 스타일 폰트·레퍼런스·가이드 에셋
- **`exams/`:** 시험지별 정본 JSON, 출력 PDF, `figures_*`, `scripts/`, 검수용 크롭(`*_kice_crops/`, Git 추적 제외)
- **`unused/`:** 교체·보류된 백업 문항 JSON 모음
- **`LabforJSJ N제/`:** 별도 N제 데이터
- **`old/`:** 과거 블루프린트·HTML·초기 `selected/` 초안 보관
