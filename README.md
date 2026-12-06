# Rater Calibration Lens

평가자 성향(관대·엄격)을 혼합모형으로 보정해 **성과개선 면담 명단이 누구에서 누구로 바뀌는지** 보여주고, HR 담당자가 사유를 남겨 명단을 확정하는 검토 도구 PoC입니다. 국민대학교 AI기반 People Analytics 기말 프로젝트.

- 소개: https://sgustjd2.github.io/rater-calibration-lens/
- 데모 (가상 조직 500명): https://sgustjd2.github.io/rater-calibration-lens/app/#summary

> 검토 보조 자료입니다. 자동 적용하지 않으며 징계·보상의 근거가 아닙니다. 데모 데이터는 모두 가상입니다.

## 동작 방식

- GitHub Pages 판은 서버 없이 **브라우저 안에서 Python(Pyodide)** 으로 분석합니다. 올린 파일은 브라우저 밖으로 나가지 않습니다. 처음 열 때 분석 엔진을 내려받느라 20초 안팎 걸립니다.
- 모형: 평가자 랜덤절편 선형 혼합모형(REML), 부서·직급·근속 통제 기본 모형 + 통제 없음 + 목표 난이도 추가 비교.
- 판정: 추정 평가자 차이에 가장 가까운 가상자료 조건의 선정오류 변화로 "참고 가능 / 일괄 보류"를 표시합니다. 평가자 배정이 성과와 얽힌 조건에서는 평가자 차이가 크지 않으면 보정이 선정오류를 키웠습니다.

## 로컬 실행

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # macOS·Linux: .venv/bin/pip
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m uvicorn app.main:app      # http://127.0.0.1:8000 (소개) · /app (앱)
python scripts/build_pages.py                      # site/ 정적 빌드
```

`main`에 푸시하면 `.github/workflows/pages.yml`이 테스트 → 빌드 → Pages 배포를 합니다.

## 구조

| 경로 | 내용 |
|---|---|
| `app/analysis.py` | 검증·MixedLM 적합·순위 지표 |
| `app/pybridge.py` | 요청 처리 (FastAPI와 브라우저 공용) |
| `app/main.py` | FastAPI 라우트 |
| `app/static/` | 소개 페이지, 업무 앱, `pyapi.js`(브라우저 Python) |
| `scripts/build_pages.py` | GitHub Pages 정적 빌드 |
| `prd.md` · `사업성_검토.md` · `현업_사용성_검토.md` | 요구사항·검토 문서 |
