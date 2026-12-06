# 분석 코드와 집계 결과

- `analysis/run_analysis.py` 1차(2026-10) 분석 코드. **부분 비무작위 배정 함수에 오류가 있다**(결과적으로 완전 무작위). 수정본이 아래 `revision/`이다.
- `revision/analysis/assign_fixed.py` 수정한 배정 함수와 확인(원집단 잔류율 0.520). `run_fixed_sim.py` 12조건 재실행, `extra_analysis.py` 가정 점검·불확실성·추가 조건, `grid_sim.py` 배정 강도×평가자 효과 격자.
- `results/` 1차 집계, `revision/results/` 수정 후 집계.

수업 원자료(`project#5/5_PAproject_5_4_rater.xlsx`)와 직원 행 단위 결과는 올리지 않는다. 원자료가 있는 폴더 구조(이 저장소와 같은 위치의 상위 폴더에 `project#5/`)에서만 다시 실행된다.
