"""배정 강도(원집단 유지 비율)×평가자 SD 격자, 공변량 직접효과 조건, 부서별 오분류, 본 실행의 경고·반복별 분포.

실행: python grid_sim.py   (N=500, 평가자 25명, 하위 20%)
"""
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from assign_fixed import ra

OUT = Path(__file__).resolve().parent.parent / "results"
SEED, REPS = 20261204, 1000
KEEP = (0.0, 0.25, 0.5, 0.75, 1.0)
SDS = (0.0, 0.15, 0.205, 0.28, 0.35)
CELLS = [(k, s, 0.0) for k in KEEP for s in SDS] + [(0.0, 0.205, 0.15), (0.5, 0.205, 0.15)]  # 마지막 값: 부서 직접효과 SD
DF = None


def init():
    global DF
    warnings.simplefilter("ignore")
    DF = ra.load_data()


def assign(perf, keep, rng):
    n, nr = len(perf), ra.N_RATERS
    names = rng.permutation([f"R{i:02d}" for i in range(1, nr + 1)])
    lab = np.empty(n, dtype="<U3")
    free = []
    for name, g in zip(names, np.array_split(np.argsort(perf, kind="mergesort"), nr)):
        lab[g] = name
        free.extend(rng.permutation(g)[int(round(len(g) * keep)):])
    free = np.asarray(free, dtype=int)
    if len(free):
        lab[free] = rng.permutation(lab[free])
    return lab


def one(task):
    c, rep = task
    keep, sd, direct = CELLS[c]
    rng = np.random.default_rng([SEED, c, rep])
    n = 500
    s = DF.iloc[rng.integers(0, len(DF), n)].reset_index(drop=True)
    perf = s["performance_true"].to_numpy(float)
    z = (perf - DF["performance_true"].mean()) / DF["performance_true"].std(ddof=0)
    lab = assign(perf, keep, rng)
    names = [f"R{i:02d}" for i in range(1, ra.N_RATERS + 1)]
    eff = dict(zip(names, rng.normal(0, sd, ra.N_RATERS)))
    deps = sorted(DF["department"].unique())
    dep = dict(zip(deps, rng.normal(0, direct, len(deps))))
    score = ra.SCORE_MEAN + ra.PERF_BETA * z + np.array([eff[r] for r in lab]) + s["department"].map(dep).to_numpy() + rng.normal(0, ra.ERROR_SD, n)
    sim = s[["department", "job_level", "tenure_years"]].copy()
    sim["rater_id"], sim["rating_score"], sim["perf"] = lab, np.round(np.clip(score, 1, 5), 2), perf
    sim["tie"] = rng.permutation(n)
    fit, _ = ra.fit_random_intercept(sim, ra.MODEL_SPECS["baseline"])
    if fit.status not in {"ok", "boundary_zero"}:
        return None
    adj = sim["rating_score"] - sim["rater_id"].map(fit.effects).astype(float)
    truth, raw, cor = (ra.rank_bottom(sim, x, 100, "tie") for x in (sim["perf"], sim["rating_score"], adj))
    row = {"cell": c, "keep": keep, "sd": sd, "direct": direct, "raw": 1 - len(raw & truth) / 100, "adj": 1 - len(cor & truth) / 100}
    if keep == 0.5 and sd == 0.205 and direct == 0.0:  # 부서별: 잘못 포함된 인원 / 부서 인원
        for d in deps:
            ids = set(sim.loc[sim["department"] == d, "tie"])
            row[f"fp_raw|{d}"] = len((raw - truth) & ids) / max(len(ids), 1)
            row[f"fp_adj|{d}"] = len((cor - truth) & ids) / max(len(ids), 1)
    return row


if __name__ == "__main__":
    init()
    with Pool(initializer=init) as pool:
        r = pd.DataFrame([x for x in pool.map(one, [(c, i) for c in range(len(CELLS)) for i in range(REPS)], chunksize=20) if x])
    r["delta"] = r["adj"] - r["raw"]
    g = r.groupby(["cell", "keep", "sd", "direct"])
    out = g.agg(R=("delta", "size"), raw=("raw", "mean"), adj=("adj", "mean"), delta=("delta", "mean"), sdd=("delta", "std"),
                worse=("delta", lambda x: (x > 0).mean())).reset_index()
    out["lo"], out["hi"] = out["delta"] - 1.96 * out["sdd"] / out["R"] ** .5, out["delta"] + 1.96 * out["sdd"] / out["R"] ** .5
    out.to_csv(OUT / "grid.csv", index=False, encoding="utf-8-sig")
    fp = r[(r["keep"] == .5) & (r["sd"] == .205) & (r["direct"] == 0)]
    cols = [c for c in fp.columns if c.startswith("fp_")]
    fp[cols].mean().rename("rate").reset_index().to_csv(OUT / "group_falsepos.csv", index=False, encoding="utf-8-sig")
    runs = pd.read_csv(OUT / "sim_fixed" / "simulation_runs.csv")
    f = runs[runs["stage"] == "final"]
    p = f[(f["scenario"] == "N500_SD0.15_partial_nonrandom") & (f["model"] == "baseline")]["delta_20"]
    info = pd.DataFrame([{"fits": len(f), "warn_fits": int((f["warning_count"] > 0).sum()), "fallback_fits": int((f["optimizer"] != "bfgs").sum()),
                          "failed": int((~f["fit_status"].isin(["ok", "boundary_zero"])).sum()), "boundary": int((f["fit_status"] == "boundary_zero").sum()),
                          "pre_better": (p < 0).mean(), "pre_same": (p == 0).mean(), "pre_worse": (p > 0).mean()}])
    info.to_csv(OUT / "run_quality.csv", index=False, encoding="utf-8-sig")
    print(out[["keep", "sd", "direct", "R", "raw", "adj", "delta", "lo", "hi", "worse"]].round(4).to_string(index=False))
    print(fp[cols].mean().round(4).to_string()); print(info.round(3).T.to_string())
