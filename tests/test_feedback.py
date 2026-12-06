"""외부 검토(Gemini) 의견 반영: 식별 열 경고, 손익 조건, 포함 확률, 배정 함수 재발 방지."""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from app import analysis
from app.demo import generate


def test_identifying_columns_warned_and_not_returned():
    df, _ = generate(seed=11)
    df["전화번호"], df["주민등록번호"] = "010-0000-0000", "000000-0000000"
    out = analysis.analyze(df)
    assert any("식별" in w and "전화번호" in w for w in out["warnings"])
    assert "전화번호" not in out["employees"][0] and "주민등록번호" not in out["employees"][0]


def test_tradeoff_breakeven_matches_formula():
    out = analysis.analyze(generate()[0])
    t, base = out["tradeoff"], next(m for m in out["models"] if m["model"] == "baseline")
    tau2, w, n = base["rater_variance"], base["residual_variance"], out["profile"]["n"] / out["profile"]["raters"]
    assert t["c_star_sd"] == pytest_approx(math.sqrt(math.sqrt(tau2) * math.sqrt(tau2 + 2 * w / n)))
    lam, gain = analysis.calibration_gain(tau2, t["c_star_sd"] ** 2, w, n)
    assert abs(gain) < 1e-9 and 0 < lam < 1  # 손익분기에서 이득 0
    assert analysis.calibration_gain(tau2, 0.0, w, n)[1] > 0 > analysis.calibration_gain(tau2, 4 * t["c_star_sd"] ** 2, w, n)[1]


def pytest_approx(x):
    import pytest
    return pytest.approx(x, rel=1e-9)


def test_inclusion_probability_consistent_with_ranks():
    emp = pd.DataFrame(analysis.analyze(generate()[0])["employees"])
    assert emp["incl_20"].between(0, 1).all()
    inside, outside = emp[emp["rank_baseline"] <= 100], emp[emp["rank_baseline"] > 100]
    assert inside["incl_20"].mean() > 0.6 > outside["incl_20"].mean()
    # 같은 입력이면 같은 값 (고정 시드)
    again = pd.DataFrame(analysis.analyze(generate()[0])["employees"])
    assert (emp["incl_20"] == again["incl_20"]).all()


def test_research_assignment_function_keeps_design():
    # 1차 코드는 부분 비무작위 배정이 무작위와 같았다(오류). 수정본이 설계(잔류 0.52, 평가자 간 성과 몫)를 지키는지 확인한다.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "revision" / "analysis"))
    import assign_fixed
    rng = np.random.default_rng(3)
    perf = rng.normal(size=500)
    eta = {}
    for mode in ("random", "partial_nonrandom"):
        v = []
        for _ in range(150):
            lab = assign_fixed.assign_raters(perf, 500, mode, rng)
            assert all((lab == r).sum() == 20 for r in set(lab))
            m = np.array([perf[lab == r].mean() for r in sorted(set(lab))])
            v.append((20 * (m - perf.mean()) ** 2).sum() / ((perf - perf.mean()) ** 2).sum())
        eta[mode] = float(np.mean(v))
    assert eta["partial_nonrandom"] > 4 * eta["random"]
