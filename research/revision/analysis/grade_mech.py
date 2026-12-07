"""정수 등급에서 유지 0.50의 손실이 사라진 이유 확인: 점수 간격(해상도)을 바꿔 선정오류 Δ, 명단 교체율, 경계 동점 비율을 잰다.
가설: 간격이 평가자 효과(약 0.2점)보다 크면 보정이 동점 깨기 수준으로만 작동해 점수 수준(성과 몫)을 덜 지운다."""
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

import grid_sim as g
from assign_fixed import ra

OUT = Path(__file__).resolve().parent.parent / "results"
STEPS = [0.01, 0.25, 0.5, 1.0]
CELLS = [(keep, step) for keep in (0.0, 0.5) for step in STEPS]


def one(task):
    c, rep = task
    keep, step = CELLS[c]
    rng = np.random.default_rng([20261209, c, rep])
    n = 500
    s = g.DF.iloc[rng.integers(0, len(g.DF), n)].reset_index(drop=True)
    perf = s["performance_true"].to_numpy(float)
    z = (perf - g.DF["performance_true"].mean()) / g.DF["performance_true"].std(ddof=0)
    lab = g.assign(perf, keep, rng)
    names = np.unique(lab)
    eff = dict(zip(names, rng.normal(0, 0.205, len(names))))
    score = ra.SCORE_MEAN + ra.PERF_BETA * np.asarray(z, float) + np.array([eff[r] for r in lab]) + rng.normal(0, ra.ERROR_SD, n)
    score = np.clip(np.round(score / step) * step, 1, 5)
    sim = s[["department", "job_level", "tenure_years"]].copy()
    sim["rater_id"], sim["rating_score"], sim["perf"], sim["tie"] = lab, score, perf, rng.permutation(n)
    fit, _ = ra.fit_random_intercept(sim, ra.MODEL_SPECS["baseline"])
    if fit.status not in {"ok", "boundary_zero"}:
        return None
    adj = sim["rating_score"] - sim["rater_id"].map(fit.effects).astype(float)
    truth, raw, cor = (ra.rank_bottom(sim, x, 100, "tie") for x in (sim["perf"], sim["rating_score"], adj))
    cut = np.sort(score)[99]
    return {"cell": c, "delta": (len(raw & truth) - len(cor & truth)) / 100 * -1 + 0.0, "turnover": 1 - len(raw & cor) / 100,
            "tie_share": float((score == cut).sum() / 100), "raw_err": 1 - len(raw & truth) / 100,
            "adj_err": 1 - len(cor & truth) / 100}


if __name__ == "__main__":
    g.init()
    with Pool(initializer=g.init) as pool:
        r = pd.DataFrame([x for x in pool.map(one, [(c, i) for c in range(len(CELLS)) for i in range(1000)], chunksize=20) if x])
    r["dd"] = r["adj_err"] - r["raw_err"]
    o = r.groupby("cell").agg(R=("dd", "size"), raw_err=("raw_err", "mean"), adj_err=("adj_err", "mean"), delta=("dd", "mean"), sd=("dd", "std"),
                              turnover=("turnover", "mean"), tie_share=("tie_share", "mean")).reset_index()
    o["lo"], o["hi"] = o["delta"] - 1.96 * o["sd"] / o["R"] ** .5, o["delta"] + 1.96 * o["sd"] / o["R"] ** .5
    o["keep"], o["step"] = [CELLS[c][0] for c in o["cell"]], [CELLS[c][1] for c in o["cell"]]
    o.to_csv(OUT / "grade_mech.csv", index=False, encoding="utf-8-sig")
    print(o.round(4).to_string(index=False))
