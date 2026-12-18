# `kice_render_assets` — 평가원 PDF 렌더링 & 도판 예시 통합 패키지 (Tier 1 + Tier 2)

`C:\Workspace\aiglab\exam_25q_6pages_final_v4.html`을 실제 평가원(KICE) B4 2단 시험지 PDF 수준으로 렌더링하고 도판을 생성하기 위해 `C:\Workspace\Archive`에서 회수한 핵심 자산 모음입니다. (총 394개 파일, 약 104.4 MB)

## 폴더 구성

| 폴더 | 파일 수 | 용량 | 포함 내용 및 용도 |
| :--- | :---: | :---: | :--- |
| `fonts/hft_ttf/` | 13 | 21.3 MB | HFT → TTF 직접 변환 폰트 (`TEJMJ` 신명 중명조, `SMJ`/`ENSMJI` 한양신명조, `GMJ`/`ENGMJI` 한양견명조, `TEJGT` 신명 중고딕, `JGT`/`ENJGTI` 한양중고딕, `TESGR`/`HCSGRP` 신그래픽, `TEDNR`/`HCDNR` 디나루, `TEGMJ` 신명 견명조) |
| `fonts/native_ttf/` | 5 | 41.5 MB | 원본 TTF (`HYHWPEQ.TTF` 수식·과학기호, `batang.ttf`, `H2HDRM.TTF`, `malgun.ttf`, `malgunbd.ttf`) |
| `guides/` | 5 | 0.03 MB | `item_font_guide.md`(문항 본문 타이포/LaTeX 규칙), `chrome_font_ref.md`(시험지 틀 폰트), `hft_rendering_differences_report.md` + `conversion_stats.json`(베이스라인 보정), `cropguide_b4_layout_spec.md`(B4 `842×1191pt` 프레임 실측 좌표) |
| `eq_pua/` | 4 | 0.07 MB | `HYHWPEQ` PUA 매핑(`hyhwpeq_pua_map.json`, `kice_exception_mapping.csv`, `kice_exception_rules.md`, `hyhwpeq_pua_preview.png`) |
| `figures_287/kice2028_37/` | 43 | 3.1 MB | 2028 수능 통합과학 예시문항(시안 12 + 평가원 31) 공식 도판 PNG |
| `figures_287/mocks2022_250/` | 276 | 32.3 MB | 2022 개정 통합과학 학평 10회차(250문항) 도판 PNG |
| `fewshot_archetypes/` | 16 | 1.8 MB | 시각 아키타입별 큐레이션 대표 예시 16종 (이중축 3패널, 3D 물리장치, 판구조 단면, DNA 이중나선, 스펙트럼, 산화환원, 이온 모식도 등) |
| `layout_refs/` | 11 | 2.3 MB | 2028 통합과학 6페이지 양식 텍스트, `평가원 과탐 양식.hwp`, 실제 평가원 페이지 스냅샷(`template-1~3.png`, `exam-1~4.png`), 2021 6월 물리학Ⅰ·화학Ⅱ 원본 PDF |
| `layout_refs/chem2_2021_06_crops/` | 21 | 2.1 MB | 실제 평가원 화학Ⅱ 300 DPI 문항 크롭 `q01.png`~`q20.png` + `manifest.json` (시각 검수 골드 레퍼런스) |

## Tier 3 (미복사 — 필요 시 원위치 직접 참조)
- 과탐 10년치 기출 도판 4,212장: `C:\Workspace\Archive\legacy_kice_10yr\processed\figures\`
- 무손실 SVG 폰트 외곽선: `C:\Workspace\Archive\hwp_format\hft to ttf\svg\`, `nonhft font file\svg\`
