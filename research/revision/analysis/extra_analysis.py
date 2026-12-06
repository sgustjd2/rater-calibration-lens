"""최종본 보강 분석: 가정 점검, 불확실성, 대안 추정, 집단별 선정률, 추가 시뮬레이션.

기존 analysis/run_analysis.py의 자료 적재·적합·순위 함수를 그대로 불러 쓴다(원본 수정 없음).
직원 행 단위 값은 출력·저장하지 않고 집계만 저장한다.

실행: python extra_analysis.py   (numpy 2.2.6, pandas 2.3.3, scipy 1.15.3, statsmodels 0.15.0)
"""
from __future__ import annotations

import json
import sys
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "analysis"))
import run_analysis as ra  # noqa: E402
import assign_fixed  # noqa: E402,F401  부분 비무작위 배정 수정본으로 교체

import statsmodels.formula.api as smf  # noqa: E402
from statsmodels.stats.diagnostic import het_breuschpagan  # noqa: E402
from statsmodels.stats.outliers_influence import variance_inflation_factor  # noqa: E402

OUT = HERE.parent / "results"
SEED = 20261203
BOOT = 1000
REPS = 1000
BASE = ra.MODEL_SPECS["baseline"]
DF = None


def init():
    global DF
    warnings.simplefilter("ignore")
    DF = ra.load_data()


def bottom(df, score, share=0.2, id_col="employee_id"):
    return ra.rank_bottom(df, score, int(round(len(df) * share)), id_col)


def actual(df):
    res = {}
    fit, m = ra.fit_random_intercept(df, BASE)
    effects = df["rater_id"].map(fit.effects).astype(float)
    adj = df["rating_score"] - effects
    raw_set, adj_set = bottom(df, df["rating_score"]), bottom(df, adj)

    # 평가자별 평균 차이(일원분산분석)와 등분산
    groups = [g["rating_score"].to_numpy() for _, g in df.groupby("rater_id")]
    f, p = stats.f_oneway(*groups)
    gm = df["rating_score"].mean()
    ssb = sum(len(g) * (g.mean() - gm) ** 2 for g in groups)
    res["anova"] = {"F": f, "p": p, "df1": len(groups) - 1, "df2": len(df) - len(groups),
                    "eta2": ssb / ((df["rating_score"] - gm) ** 2).sum()}
    lw, lp = stats.levene(*groups, center="median")
    res["levene"] = {"W": lw, "p": lp}

    # 평가자 분산의 우도비 검정 (ML, 경계 혼합 카이제곱)
    lr = {}
    for name, formula in ra.MODEL_SPECS.items():
        ols = smf.ols(formula, df).fit()
        mix = smf.mixedlm(formula, df, groups=df["rater_id"]).fit(reml=False, method="bfgs")
        stat = max(2 * (mix.llf - ols.llf), 0.0)
        lr[name] = {"LR": stat, "p": 0.5 * stats.chi2.sf(stat, 1)}
    res["lr_test"] = lr

    # 잔차·평가자 절편 가정
    resid = df["rating_score"] - m.model.exog @ m.fe_params.to_numpy() - effects
    blup = np.array(list(fit.effects.values()))
    bp = het_breuschpagan(resid, m.model.exog)
    sw = stats.shapiro(resid)
    swu = stats.shapiro(blup)
    res["diag"] = {"resid_skew": stats.skew(resid), "resid_kurt": stats.kurtosis(resid),
                   "shapiro_W": sw.statistic, "shapiro_p": sw.pvalue, "bp_LM": bp[0], "bp_p": bp[1],
                   "blup_shapiro_W": swu.statistic, "blup_shapiro_p": swu.pvalue,
                   "ceiling_n": int((df["rating_score"] == 5).sum())}
    x = m.model.exog
    names = m.model.exog_names
    vif = {n: variance_inflation_factor(x, i) for i, n in enumerate(names) if n != "Intercept"}
    res["vif_max"] = max(vif.values())
    res["vif_tenure"] = vif.get("tenure_years")
    pd.DataFrame({"resid": resid, "fitted": df["rating_score"] - resid}).sample(frac=1, random_state=SEED) \
        .to_csv(OUT / "diag_points.csv", index=False)  # 식별자 없는 잔차·적합값 (그림용)
    pd.DataFrame({"effect": np.sort(blup)}).to_csv(OUT / "blup_sorted.csv", index=False)

    # 평가자 절편의 불확실성 → 명단 안정성 (조건부 분포에서 5,000회 추출)
    rng = np.random.default_rng(SEED)
    raters = sorted(fit.effects)
    n_r = df.groupby("rater_id").size().reindex(raters).to_numpy()
    tau2, s2 = fit.rater_variance, fit.residual_variance
    sd = np.sqrt(tau2 * s2 / (n_r * tau2 + s2))
    mean = np.array([fit.effects[r] for r in raters])
    idx = pd.Categorical(df["rater_id"], categories=raters).codes
    y = df["rating_score"].to_numpy()
    ids = df["employee_id"].to_numpy()
    order_id = np.argsort(ids, kind="mergesort")
    rank_id = np.empty(len(df), int)
    rank_id[order_id] = np.arange(len(df))
    k = 100
    count = np.zeros(len(df))
    turn = []
    raw_mask = np.isin(ids, list(raw_set))
    for _ in range(5000):
        s = y - rng.normal(mean, sd)[idx]
        sel = np.lexsort((rank_id, s))[:k]
        count[sel] += 1
        turn.append(1 - raw_mask[sel].sum() / k)
    prob = count / 5000
    new = np.isin(ids, list(adj_set - raw_set))
    out = np.isin(ids, list(raw_set - adj_set))
    res["stability"] = {
        "swapped_each_way": int(new.sum()),
        "new_in_ge80": int((prob[new] >= 0.8).sum()), "new_in_50_80": int(((prob[new] >= 0.5) & (prob[new] < 0.8)).sum()),
        "out_stay_out_ge80": int((prob[out] <= 0.2).sum()),
        "kept_ge80": int((prob[raw_mask & np.isin(ids, list(adj_set))] >= 0.8).sum()),
        "kept_n": len(raw_set & adj_set),
        "turnover_mean": float(np.mean(turn)), "turnover_lo": float(np.percentile(turn, 2.5)), "turnover_hi": float(np.percentile(turn, 97.5)),
    }

    # 모수적 부트스트랩: 평가자 SD·ICC 95% 구간
    with Pool(initializer=init) as pool:
        boots = pool.map(boot_one, range(BOOT), chunksize=10)
    b = np.array([v for v in boots if v is not None])
    res["bootstrap"] = {"B": BOOT, "valid": len(b),
                        "sd_lo": float(np.percentile(b[:, 0], 2.5)), "sd_hi": float(np.percentile(b[:, 0], 97.5)),
                        "icc_lo": float(np.percentile(b[:, 1], 2.5)), "icc_hi": float(np.percentile(b[:, 1], 97.5))}

    # 대안 추정: 평가자 고정효과(더미) 보정, 5점 응답 제외 적합
    ols = smf.ols(BASE + " + C(rater_id)", df).fit()
    coef = {r: ols.params.get(f"C(rater_id)[T.{r}]", 0.0) for r in raters}
    mc = np.mean(list(coef.values()))
    fe_adj = df["rating_score"] - df["rater_id"].map(coef).astype(float) + mc
    fe_set = bottom(df, fe_adj)
    sub = df[df["rating_score"] < 5].reset_index(drop=True)
    cfit, _ = ra.fit_random_intercept(sub, BASE)
    cadj = df["rating_score"] - df["rater_id"].map(cfit.effects).astype(float)
    c_set = bottom(df, cadj)
    res["alt"] = {
        "fe": {"turnover_vs_raw": 1 - len(fe_set & raw_set) / k, "overlap_with_mixed": len(fe_set & adj_set),
               "spearman_with_mixed": float(pd.Series(fe_adj).corr(adj, method="spearman"))},
        "no_ceiling": {"rater_sd": cfit.rater_variance ** 0.5, "turnover_vs_raw": 1 - len(c_set & raw_set) / k,
                       "overlap_with_mixed": len(c_set & adj_set)},
    }
    s = np.sort(y)
    res["tie_at_boundary"] = int((y == s[k - 1]).sum())

    # 집단별 선정률 (원점수 / 보정)
    d = df.copy()
    d["age_band"] = pd.cut(d["age"], [0, 34, 44, 200], labels=["34세 이하", "35~44세", "45세 이상"]).astype(str)
    d["raw"] = d["employee_id"].isin(raw_set)
    d["adj"] = d["employee_id"].isin(adj_set)
    rows = []
    for col, label in [("department", "부서"), ("job_level", "직급"), ("age_band", "연령대")]:
        for g, t in d.groupby(col):
            rows.append({"구분": label, "집단": g, "인원": len(t), "원점수": int(t["raw"].sum()), "보정": int(t["adj"].sum()),
                         "원점수율": t["raw"].mean(), "보정율": t["adj"].mean()})
    pd.DataFrame(rows).to_csv(OUT / "group_rates.csv", index=False, encoding="utf-8-sig")
    res["base"] = {"rater_sd": tau2 ** 0.5, "icc": fit.icc, "turnover": 1 - len(raw_set & adj_set) / k,
                   "effect_min": float(mean.min()), "effect_max": float(mean.max())}
    return res


def boot_one(i):
    fit, m = ra.fit_random_intercept(DF, BASE)
    rng = np.random.default_rng([SEED, 1, i])
    raters = sorted(fit.effects)
    u = rng.normal(0, fit.rater_variance ** 0.5, len(raters))
    idx = pd.Categorical(DF["rater_id"], categories=raters).codes
    d = DF.copy()
    d["rating_score"] = m.model.exog @ m.fe_params.to_numpy() + u[idx] + rng.normal(0, fit.residual_variance ** 0.5, len(d))
    f, _ = ra.fit_random_intercept(d, BASE)
    if f.status not in {"ok", "boundary_zero"}:
        return None
    return f.rater_variance ** 0.5, f.icc


# 추가 시뮬레이션 (N=500, 기본 통제모형): 생성 가정을 바꿔 결론이 유지되는지 확인
SCEN = [
    ("기준(재현)", "partial", 0.15, 0.30, 0.0),
    ("개인 오차 작게(0.20)", "partial", 0.15, 0.20, 0.0),
    ("개인 오차 크게(0.45)", "partial", 0.15, 0.45, 0.0),
    ("평가자 효과가 팀 성과와 음(-0.7)", "partial", 0.15, 0.30, -0.7),
    ("평가자 효과가 팀 성과와 양(+0.7)", "partial", 0.15, 0.30, 0.7),
    ("성과순 완전 배정, 효과 0", "sorted", 0.0, 0.30, 0.0),
    ("성과순 완전 배정, 효과 0.15", "sorted", 0.15, 0.30, 0.0),
    ("성과순 완전 배정, 효과 0.35", "sorted", 0.35, 0.30, 0.0),
    ("부분 비무작위, 효과 0.205(교육용 추정치)", "partial", 0.205, 0.30, 0.0),
    ("부분 비무작위, 효과 0.28(추정 구간 상단)", "partial", 0.28, 0.30, 0.0),
    ("무작위, 효과 0.205(교육용 추정치)", "random", 0.205, 0.30, 0.0),
]


def sim_one(task):
    si, rep = task
    _, mode, rsd, esd, rho = SCEN[si]
    rng = np.random.default_rng([SEED, 2, si, rep])
    n, nr = 500, ra.N_RATERS
    smp = DF.iloc[rng.integers(0, len(DF), n)].reset_index(drop=True)
    perf = smp["performance_true"].to_numpy(float)
    z = (perf - DF["performance_true"].mean()) / DF["performance_true"].std(ddof=0)
    if mode == "sorted":
        codes = np.empty(n, int)
        for lab, g in zip(rng.permutation(nr), np.array_split(np.argsort(perf, kind="mergesort"), nr)):
            codes[g] = lab
        labels = np.array([f"R{c + 1:02d}" for c in codes])
    else:
        labels = ra.assign_raters(perf, n, "random" if mode == "random" else "partial_nonrandom", rng)
        codes = np.array([int(x[1:]) - 1 for x in labels])
    noise = rng.normal(size=nr)
    if rho:
        team = np.array([z[codes == r].mean() for r in range(nr)])
        team = (team - team.mean()) / team.std()
        noise = rho * team + (1 - rho ** 2) ** 0.5 * noise
    effect = rsd * noise
    score = np.round(np.clip(ra.SCORE_MEAN + ra.PERF_BETA * z + effect[codes] + rng.normal(0, esd, n), 1, 5), 2)
    sim = smp[["department", "job_level", "tenure_years"]].copy()
    sim["rater_id"], sim["rating_score"], sim["perf"] = labels, score, perf
    sim["tie"] = rng.permutation(n)
    fit, _ = ra.fit_random_intercept(sim, BASE)
    if fit.status not in {"ok", "boundary_zero"}:
        return si, None
    adj = sim["rating_score"] - sim["rater_id"].map(fit.effects).astype(float)
    out = []
    for share in (0.1, 0.2, 0.3):
        k = int(n * share)
        truth = bottom(sim, sim["perf"], share, "tie")
        er = 1 - len(bottom(sim, sim["rating_score"], share, "tie") & truth) / k
        ea = 1 - len(bottom(sim, adj, share, "tie") & truth) / k
        out += [er, ea]
    return si, out


def extra_sim():
    with Pool(initializer=init) as pool:
        res = pool.map(sim_one, [(s, r) for s in range(len(SCEN)) for r in range(REPS)], chunksize=20)
    rows = []
    for si, (name, mode, rsd, esd, rho) in enumerate(SCEN):
        a = np.array([v for s, v in res if s == si and v is not None])
        for j, cut in enumerate((10, 20, 30)):
            er, ea = a[:, 2 * j], a[:, 2 * j + 1]
            d = ea - er
            se = d.std(ddof=1) / len(d) ** 0.5
            lo, hi = d.mean() - 1.96 * se, d.mean() + 1.96 * se
            rows.append({"조건": name, "배정": mode, "평가자SD": rsd, "오차SD": esd, "상관": rho, "선정비율": cut, "R": len(d),
                         "원점수오류": er.mean(), "보정오류": ea.mean(), "delta": d.mean(), "lo": lo, "hi": hi,
                         "판정": "개선" if hi < 0 else "악화" if lo > 0 else "미확정"})
    pd.DataFrame(rows).to_csv(OUT / "extra_simulation.csv", index=False, encoding="utf-8-sig")
    return rows


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    init()
    if "sim" not in sys.argv:
        res = actual(DF)
        (OUT / "extra.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=1, default=float))
    rows = extra_sim()
    print(pd.DataFrame(rows).query("선정비율==20")[["조건", "R", "원점수오류", "보정오류", "delta", "lo", "hi", "판정"]].to_string(index=False))
    print(pd.read_csv(OUT / "group_rates.csv").to_string(index=False))
