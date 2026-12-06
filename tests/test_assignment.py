"""배정 진단: 직전 성과 지표(prior_score)가 평가자별로 뚜렷이 다르면 성과 관련 배정을 의심한다."""
import numpy as np

from app import analysis
from app.demo import generate


def test_random_demo_not_flagged():
    df, _ = generate()
    chk = analysis.analyze(df)["assignment_check"]
    assert chk and not chk["flag"] and chk["p"] > 0.05


def test_performance_sorted_assignment_flagged():
    df, _ = generate(seed=3)
    order = np.argsort(df["prior_score"].to_numpy(), kind="mergesort")
    raters = np.empty(len(df), dtype=object)
    for i, g in enumerate(np.array_split(order, 25)):
        raters[g] = f"R{i + 1:02d}"
    df["rater_id"] = raters
    chk = analysis.analyze(df)["assignment_check"]
    assert chk["flag"] and chk["p"] < 0.001 and chk["eta2"] > chk["expected_eta2"] * 5


def test_without_prior_score_or_bad_values():
    df, _ = generate(seed=4)
    assert analysis.analyze(df.drop(columns="prior_score"))["assignment_check"] is None
    bad = df.copy()
    bad["prior_score"] = bad["prior_score"].astype(object)
    bad.loc[0, "prior_score"] = "없음"
    out = analysis.analyze(bad)
    assert out["assignment_check"] is None and any("prior_score" in w for w in out["warnings"])


def test_korean_alias():
    df, _ = generate(seed=5)
    assert analysis.analyze(df.rename(columns={"prior_score": "직전 성과"}))["assignment_check"] is not None
