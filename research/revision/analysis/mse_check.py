"""2.6 식이 틀린 칸의 원인 확인: 식이 예측하는 것(평균제곱오차)과 실제 결과(하위 20% 선정오류)를 같은 모의실험에서 함께 잰다.
또 본 실행에서 수렴 경고가 있었던 적합을 빼고 사전 판정 조건의 Δ를 다시 계산한다."""
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

import grid_sim as g
from assign_fixed import ra

OUT = Path(__file__).resolve().parent.parent / "results"
CELLS = [(0.5, 0.15), (0.5, 0.205), (0.75, 0.35)]


def one(task):
    c, rep = task
    keep, sd = CELLS[c]
    rng = np.random.default_rng([20261208, c, rep])
    n = 500
    s = g.DF.iloc[rng.integers(0, len(g.DF), n)].reset_index(drop=True)
    perf = s["performance_true"].to_numpy(float)
    z = (perf - g.DF["performance_true"].mean()) / g.DF["performance_true"].std(ddof=0)
    lab = g.assign(perf, keep, rng)
    names = np.unique(lab)
    eff = dict(zip(names, rng.normal(0, sd, len(names))))
    target = ra.SCORE_MEAN + ra.PERF_BETA * np.asarray(z, float)
    score = target + np.array([eff[r] for r in lab]) + rng.normal(0, ra.ERROR_SD, n)  # 절단·반올림 없이 식과 같은 조건
    sim = s[["department", "job_level", "tenure_years"]].copy()
    sim["rater_id"], sim["rating_score"], sim["perf"], sim["tie"] = lab, score, perf, rng.permutation(n)
    fit, _ = ra.fit_random_intercept(sim, ra.MODEL_SPECS["baseline"])
    if fit.status not in {"ok", "boundary_zero"}:
        return None
    adj = sim["rating_score"] - sim["rater_id"].map(fit.effects).astype(float)
    err_raw, err_adj = (score - target) , (adj.to_numpy() - target)
    tail = np.asarray(z, float) <= np.quantile(z, 0.3)  # 하위 선정이 걸린 아래쪽 30%
    truth, raw, cor = (ra.rank_bottom(sim, x, 100, "tie") for x in (sim["perf"], sim["rating_score"], adj))
    return {"cell": c, "mse_gain": np.mean(err_raw ** 2) - np.mean(err_adj ** 2), "mse_gain_tail": np.mean(err_raw[tail] ** 2) - np.mean(err_adj[tail] ** 2),
            "sel_delta": (len(raw & truth) - len(cor & truth)) / 100}


if __name__ == "__main__":
    g.init()
    with Pool(initializer=g.init) as pool:
        r = pd.DataFrame([x for x in pool.map(one, [(c, i) for c in range(len(CELLS)) for i in range(1000)], chunksize=20) if x])
    o = r.groupby("cell").agg(R=("sel_delta", "size"), mse_gain=("mse_gain", "mean"), mse_gain_tail=("mse_gain_tail", "mean"), sel_gain=("sel_delta", "mean")).reset_index()
    o["keep"], o["sd"] = [CELLS[c][0] for c in o["cell"]], [CELLS[c][1] for c in o["cell"]]
    o.to_csv(OUT / "mse_check.csv", index=False, encoding="utf-8-sig")
    runs = pd.read_csv(OUT / "sim_fixed" / "simulation_runs.csv")
    f = runs[(runs["stage"] == "final") & (runs["scenario"] == "N500_SD0.15_partial_nonrandom") & (runs["model"] == "baseline")]
    clean = f[(f["warning_count"] == 0) & (f["optimizer"] == "bfgs")]["delta_20"]
    pd.DataFrame([{"all": len(f), "all_delta": f["delta_20"].mean(), "clean": len(clean), "clean_delta": clean.mean(),
                   "clean_se": clean.std(ddof=1) / len(clean) ** .5}]).to_csv(OUT / "warn_sens.csv", index=False, encoding="utf-8-sig")
    print(o.round(4).to_string(index=False)); print(pd.read_csv(OUT / "warn_sens.csv").round(4).to_string(index=False))
