"""순서형 모형 비교: 평가자 고정효과를 가진 순서형 로짓(OrderedModel)으로 평가자 효과를 추정해 혼합모형 보정과 비교한다.
(1) 교육 자료: 점수를 0.5점 단위 순서 척도로 바꿔 적합, 평가자 효과(점수 단위로 환산)와 하위 20% 명단을 혼합모형과 대조.
(2) 모의실험: 점수를 1~5 정수 등급으로 만든 조건(N=500, SD 0.205)에서 두 보정의 선정오류 Δ를 비교(무작위·유지 0.50)."""
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.miscmodels.ordinal_model import OrderedModel

import grid_sim as g
from assign_fixed import ra

OUT = Path(__file__).resolve().parent.parent / "results"


def design(df):
    X = pd.get_dummies(df[["rater_id", "department", "job_level"]], drop_first=True).astype(float)
    X["tenure_years"] = df["tenure_years"].to_numpy(float)
    return X


def ordinal_effects(df, grade):
    """평가자 효과(점수 단위): 순서형 로짓의 평가자 더미 계수(평균 0으로 정렬)를 점수 표준편차 기준으로 환산"""
    X = design(df)
    res = OrderedModel(pd.Series(pd.Categorical(grade, ordered=True)), X, distr="logit").fit(method="bfgs", disp=False, maxiter=800)
    coef = res.params[[c for c in X.columns if c.startswith("rater_id_")]]
    raters = sorted(df["rater_id"].unique())
    first = raters[0]
    eff = {first: 0.0}
    for c, v in coef.items():
        eff[c.replace("rater_id_", "")] = float(v)
    m = np.mean(list(eff.values()))
    lat_sd = np.sqrt(np.var(np.asarray(X) @ res.params[: X.shape[1]].to_numpy()) + np.pi ** 2 / 3)
    scale = float(df["rating_score"].std() / lat_sd)
    return {k: (v - m) * scale for k, v in eff.items()}, bool(res.mle_retvals.get("converged", False))


def actual():
    df = ra.load_data()
    grade = (np.round(df["rating_score"].to_numpy() / 0.5) * 0.5)
    eff, conv = ordinal_effects(df, grade)
    fit, _ = ra.fit_random_intercept(df, ra.MODEL_SPECS["baseline"])
    ids = sorted(eff)
    a = np.array([eff[i] for i in ids]); b = np.array([fit.effects[i] for i in ids])
    adj_o = df["rating_score"] - df["rater_id"].map(eff)
    adj_m = df["rating_score"] - df["rater_id"].map(fit.effects)
    raw = ra.rank_bottom(df, df["rating_score"], 100); so = ra.rank_bottom(df, adj_o, 100); sm = ra.rank_bottom(df, adj_m, 100)
    out = {"converged": conv, "categories": int(len(set(grade))), "corr_effects": float(np.corrcoef(a, b)[0, 1]), "sd_ordinal": float(a.std(ddof=1)), "sd_mixed": float(b.std(ddof=1)),
           "turnover_ordinal": 1 - len(raw & so) / 100, "turnover_mixed": 1 - len(raw & sm) / 100, "overlap_ordinal_mixed": len(so & sm)}
    pd.DataFrame([out]).to_csv(OUT / "ordinal_actual.csv", index=False, encoding="utf-8-sig")
    print(out)


def one(task):
    c, rep = task
    keep = (0.0, 0.5)[c]
    rng = np.random.default_rng([20261210, c, rep])
    n = 500
    s = g.DF.iloc[rng.integers(0, len(g.DF), n)].reset_index(drop=True)
    perf = s["performance_true"].to_numpy(float)
    z = (perf - g.DF["performance_true"].mean()) / g.DF["performance_true"].std(ddof=0)
    lab = g.assign(perf, keep, rng)
    names = np.unique(lab)
    eff = dict(zip(names, rng.normal(0, 0.205, len(names))))
    score = ra.SCORE_MEAN + ra.PERF_BETA * np.asarray(z, float) + np.array([eff[r] for r in lab]) + rng.normal(0, ra.ERROR_SD, n)
    grade = np.clip(np.round(score), 1, 5)
    sim = s[["department", "job_level", "tenure_years"]].copy()
    sim["rater_id"], sim["rating_score"], sim["perf"], sim["tie"] = lab, grade, perf, rng.permutation(n)
    try:
        fit, _ = ra.fit_random_intercept(sim, ra.MODEL_SPECS["baseline"])
        eo, conv = ordinal_effects(sim, grade)
    except Exception:
        return None
    if fit.status not in {"ok", "boundary_zero"} or not conv:
        return None
    truth = ra.rank_bottom(sim, sim["perf"], 100, "tie")
    err = lambda adj: 1 - len(ra.rank_bottom(sim, adj, 100, "tie") & truth) / 100
    raw_e = err(sim["rating_score"])
    return {"cell": c, "d_mixed": err(sim["rating_score"] - sim["rater_id"].map(fit.effects).astype(float)) - raw_e,
            "d_ordinal": err(sim["rating_score"] - sim["rater_id"].map(eo)) - raw_e}


if __name__ == "__main__":
    warnings.simplefilter("ignore")
    g.init()
    actual()
    with Pool(initializer=g.init) as pool:
        r = pd.DataFrame([x for x in pool.map(one, [(c, i) for c in range(2) for i in range(400)], chunksize=10) if x])
    o = r.groupby("cell").agg(R=("d_mixed", "size"), mixed=("d_mixed", "mean"), mixed_sd=("d_mixed", "std"), ordinal=("d_ordinal", "mean"), ordinal_sd=("d_ordinal", "std")).reset_index()
    for k in ("mixed", "ordinal"):
        o[f"{k}_lo"] = o[k] - 1.96 * o[f"{k}_sd"] / o["R"] ** .5
        o[f"{k}_hi"] = o[k] + 1.96 * o[f"{k}_sd"] / o["R"] ** .5
    o["keep"] = [(0.0, 0.5)[c] for c in o["cell"]]
    o.to_csv(OUT / "ordinal_sim.csv", index=False, encoding="utf-8-sig")
    print(o.round(4).to_string(index=False))
