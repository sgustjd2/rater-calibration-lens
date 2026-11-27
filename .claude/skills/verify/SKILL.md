---
name: verify
description: 이 프로젝트의 완료 확인 절차. 기능 완료나 커밋 전, "다 됐다"고 말하기 전에 실행한다. pytest, 가드레일 검색, 서버 스모크, 브라우저 확인 순서.
---

# verify

순서대로 실행하고 각 단계 결과(통과/실패와 근거)를 보고한다. 하나라도 실패하면 완료라고 말하지 않는다.

1. 테스트
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -q
   ```
2. 가드레일 검색 — 결과가 비어 있어야 한다.
   - Grep `performance_true` in `app/analysis.py`, `app/main.py`
   - Grep `to_csv|to_excel|open\(.*['"]w` in `app/` (업로드 저장 금지; demo 생성 스크립트 예외)
3. 서버 스모크 — `preview_start` name `app` → `/api/demo` 응답에 `models` 3개, 각 `status`가 ok 또는 boundary_zero.
4. 브라우저 흐름 — `/app`에서 데모 시작 → KPI 표시 → 컷오프 30% 변경 → 바뀐 사람 1명 결정·사유 입력 → CSV 내보내기 버튼 동작. 콘솔 오류 0. 1280px, 1024px 스크린샷 각 1장.
5. `TASKS.md`의 해당 항목 체크.
