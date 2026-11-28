# Rater Calibration Lens — 프로젝트 규칙

평가자 효과를 보정해 성과개선 면담 명단 변화를 보여주는 PoC. 요구사항은 `prd.md`, 진행 체크리스트는 `TASKS.md`.

## 명령 (PowerShell, 프로젝트 루트)

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

소개 페이지: http://127.0.0.1:8000 (검색 노출) · 업무 앱: http://127.0.0.1:8000/app (noindex) · 실행·브라우저 확인은 `.claude/launch.json`의 `app` 설정으로 `preview_start`.

## 구조

- `app/analysis.py` 검증·MixedLM 적합·순위 지표. 순수 함수. 근거 코드 `_reference/기말제출물/analysis/run_analysis.py`
- `app/demo.py` 가상 데모 데이터 (기말 생성식, 고정 시드)
- `app/main.py` FastAPI + 정적 파일 (요청 처리 본체는 `app/pybridge.py`, 브라우저 배포판과 공용)
- `scripts/build_pages.py` GitHub Pages 정적 빌드 → `site/` (브라우저 Pyodide 실행, `app/static/pyapi.js`)
- `app/static/` landing.html·landing.css·story.js(소개, `/`) · index.html·app.css·app.js(앱, `/app`) · assets/(실제 화면 캡처) — 빌드 도구·UI·차트 라이브러리 추가 금지
- `data/evidence.json` 기말 시뮬레이션 요약
- `_reference/` 기말 제출 패키지. **읽기 전용** (권한으로 수정 차단)

## 가드레일 (hook이 일부 강제)

- `performance_true`는 `app/analysis.py`, `app/main.py`에 등장하면 안 된다 (post-edit hook 차단).
- 업로드 데이터는 디스크에 쓰지 않는다.
- 수업 원자료(xlsx)를 저장소에 넣지 않는다. 데모는 가상 데이터만.
- 화면에 "검토 보조 자료, 자동 적용 아님, 징계·보상 근거 아님" 고지를 유지한다.
- 모형 공식·REML·optimizer 순서·경계 0 처리는 기말 코드와 같게 유지한다. 바꾸면 이유를 TASKS.md에 적는다.

## 작업 방식

- 각 기능은 테스트 먼저 (`test-driven-development` 스킬). 통계 로직은 알려진 효과를 넣은 가상 데이터로 검증.
- 완료 주장 전 `/verify` 스킬 실행 (`verification-before-completion`).
- Stop hook이 `pytest`를 돌린다. 실패하면 끝내지 말고 고친다.

## 에이전트·스킬 매핑

| 언제 | 사용 |
|---|---|
| analysis.py 변경 후 | `stats-reviewer` 에이전트 (기말 코드와 일치·가드레일 검토) |
| UI 변경 후 | `ui-reviewer` 에이전트 (WCAG 2.2 AA·1440/1280/1024 반응형) |
| 화면 디자인·문구 | `unslop` 스킬(디자인 패스) + `korean-copy` 스킬(문구) |
| UI 최종 점검 | `web-design-guidelines` 스킬 |
| 완료 확인 | `/verify` (프로젝트 스킬) |
| 브라우저 확인 | 내장 브라우저 `preview_start` (localhost) |

## 디자인 기본값

ERP형 구조(GNB·LNB·조회조건·목록-상세·상태바) + HR SaaS형 표현(사람 우선 셀: 이니셜 아바타·이름·사번, 옅은 상태 pill, 우측 상세 패널). 회색 바탕 #f4f5f7 + 흰 카드, 강조 파랑 #2b62d9 한 색, Pretendard(폴백 맑은 고딕), Lucide 아이콘. 핵심 시각화는 보정 보드(원점수 순위 × 보정 순위, 면담 경계선). 화면 문구는 `korean-copy` 스킬 규칙. 그라데이션·큰 그림자·pill 버튼·모노스페이스 라벨·번호 섹션 라벨 금지. 모션은 200ms 이하 + `prefers-reduced-motion`.
