import numpy as np
import pandas as pd
import pytest

from app import analysis
from app.demo import generate


def test_recovers_known_rater_effects():
    df, true_effects = generate(n=500, rater_sd=0.35, seed=7)
    result = analysis.analyze(df)
    base = next(m for m in result["models"] if m["model"] == "baseline")
    assert base["status"] == "ok"
    est = {r["rater_id"]: r["effect"] for r in base["raters"]}
    ids = sorted(true_effects)
    corr = np.corrcoef([true_effects[i] for i in ids], [est[i] for i in ids])[0, 1]
    assert corr >= 0.8
    assert 0.2 < base["rater_sd"] < 0.5


def test_ranks_and_turnover_consistent():
    df, _ = generate(n=500, rater_sd=0.2, seed=1)
    result = analysis.analyze(df)
    emp = pd.DataFrame(result["employees"])
    base = next(m for m in result["models"] if m["model"] == "baseline")
    k = base["cutoffs"]["20"]["k"]
    assert k == 100
    raw = set(emp.loc[emp["raw_rank"] <= k, "employee_id"])
    adj = set(emp.loc[emp["rank_baseline"] <= k, "employee_id"])
    assert base["cutoffs"]["20"]["overlap"] == len(raw & adj)
    assert base["cutoffs"]["20"]["turnover"] == pytest.approx(1 - len(raw & adj) / k)
    # 보정 점수 = 원점수 - 평가자 효과
    eff = {r["rater_id"]: r["effect"] for r in base["raters"]}
    row = result["employees"][0]
    assert row["adj_baseline"] == pytest.approx(row["rating_score"] - eff[row["rater_id"]], abs=1e-4)


def test_goal_difficulty_optional():
    df, _ = generate(n=500, rater_sd=0.2, seed=2)
    result = analysis.analyze(df.drop(columns=["goal_difficulty"]))
    assert [m["model"] for m in result["models"]] == ["unadjusted", "baseline"]


def test_ignores_performance_true_column():
    df, _ = generate(n=500, rater_sd=0.2, seed=3)
    a = analysis.analyze(df)
    b = analysis.analyze(df.assign(performance_true=np.arange(len(df))))
    assert a["models"][1]["rater_sd"] == pytest.approx(b["models"][1]["rater_sd"])
    assert "performance_true" not in b["employees"][0]


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d.drop(columns=["rater_id"]), "rater_id"),
    (lambda d: d.assign(employee_id="E1"), "중복"),
    (lambda d: d.assign(rating_score=d["rating_score"].astype(object).where(d.index != 3, "abc")), "숫자"),
    (lambda d: d.assign(rater_id="R01"), "평가자"),
    (lambda d: d.assign(tenure_years=d["tenure_years"].where(d.index != 5)), "결측"),
])
def test_validation_errors(mutate, message):
    df, _ = generate(n=100, rater_sd=0.2, seed=4)
    with pytest.raises(analysis.ValidationError) as e:
        analysis.validate(mutate(df))
    assert any(message in m for m in e.value.errors)


def test_validation_warns_small_raters():
    df, _ = generate(n=100, rater_sd=0.2, seed=5)  # 25명 평가자, 평가자당 4명
    _, warnings = analysis.validate(df)
    assert any("평가자당" in w for w in warnings)


def test_names_pass_through_and_optional():
    df, _ = generate(n=100, rater_sd=0.2, seed=6)
    r = analysis.analyze(df)
    assert r["employees"][0]["employee_name"]
    assert all(x["rater_name"] for x in r["models"][0]["raters"])
    r2 = analysis.analyze(df.drop(columns=["employee_name", "rater_name"]))
    assert "employee_name" not in r2["employees"][0]
    assert r2["models"][1]["rater_sd"] == pytest.approx(r["models"][1]["rater_sd"])


def _base_raters(df):
    return {r["rater_id"]: r for r in analysis.analyze(df)["models"][1]["raters"]}


def test_rater_effect_se_flags_clear_raters_when_effects_are_large():
    df, true_effects = generate(n=500, rater_sd=0.35, seed=7)
    raters = _base_raters(df)
    assert all(r["effect_se"] > 0 for r in raters.values())
    clear = [rid for rid, r in raters.items() if r["clear"]]
    assert len(clear) >= 8  # 효과가 큰 조건에서는 뚜렷한 평가자가 여럿
    # 뚜렷하다고 표시한 평가자의 방향은 실제 효과 방향과 같다
    assert all(np.sign(raters[rid]["effect"]) == np.sign(true_effects[rid]) for rid in clear)


def test_rater_effect_se_rarely_flags_when_no_effect():
    df, _ = generate(n=500, rater_sd=0.0, seed=11)
    raters = _base_raters(df)
    assert sum(r["clear"] for r in raters.values()) <= 2


def test_korean_column_headers_are_accepted():
    """현업 HRIS 내보내기는 한글 열 이름이 흔하다."""
    df, _ = generate(n=200, rater_sd=0.2, seed=21)
    ko = df.rename(columns={"employee_id": "사번", "rater_id": "평가자 사번", "department": "부서", "job_level": "직급",
                            "tenure_years": "근속연수", "rating_score": "평가점수", "goal_difficulty": "목표 난이도",
                            "employee_name": "성명", "rater_name": "평가자명"})
    a = analysis.analyze(df)
    b = analysis.analyze(ko)
    assert b["models"][1]["rater_sd"] == pytest.approx(a["models"][1]["rater_sd"])
    assert b["employees"][0]["employee_name"] == a["employees"][0]["employee_name"]
    assert any("한글 열 이름" in w for w in b["warnings"])


def test_grade_like_scores_warn_about_ties():
    """S/A/B/C/D를 1~5로 옮긴 등급형 점수는 동점이 많아 명단 경계 해석에 주의가 필요하다."""
    df, _ = generate(n=200, rater_sd=0.2, seed=22)
    df["rating_score"] = df["rating_score"].round()
    w = analysis.analyze(df)["warnings"]
    assert any("점수 종류" in x for x in w)
    df2, _ = generate(n=200, rater_sd=0.2, seed=22)
    assert not any("점수 종류" in x for x in analysis.analyze(df2)["warnings"])


def test_ambiguous_alias_columns_are_named_in_warning():
    df, _ = generate(n=200, rater_sd=0.2, seed=23)
    ko = df.rename(columns={"employee_id": "사번", "rating_score": "평가점수"})
    ko.insert(1, "점수", 3.0)  # 같은 표준 열 후보가 둘 → 앞 열이 쓰이고 나머지는 경고에 이름이 나와야 함
    w = analysis.analyze(ko)["warnings"]
    assert any("평가점수" in x and "쓰지 않았습니다" in x for x in w)
