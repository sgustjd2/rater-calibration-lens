"""(1) 보정 손익 조건 C < τ²(2−λ)/λ 의 격자 예측력, (2) 생성 가정 강건성, (3) 직전 성과 지표로 하는 배정 진단의 검정력.

C: 평가자 간 성과 몫(β·성과의 평가자 평균 분산 가운데 무작위 배정 수준을 넘는 부분)
λ = (τ²+C)/(τ²+C+W/n): 임의절편 수축계수, W: 평가자 내 분산, n: 평가자당 인원
"""
import json
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import grid_sim as g
from assign_fixed import ra

OUT = Path(__file__).resolve().parent.parent / "results"
SEED = 20261206
B, S = 0.40, 0.30


def theory():
    df = ra.load_data()
    z = ((df["performance_true"] - df["performance_true"].mean()) / df["performance_true"].std(ddof=0)).to_numpy()
    rng = np.random.default_rng(SEED)
    between = {}
    for k in g.KEEP:
        v = []
        for _ in range(2000):
            p = z[rng.integers(0, len(z), 500)]
            lab = g.assign(p, k, rng)
            v.append(np.var([p[lab == r].mean() for r in np.unique(lab)], ddof=1))
        between[k] = float(np.mean(v))
    grid = pd.read_csv(OUT / "grid.csv")
    rows = []
    for _, r in grid[grid["direct"] == 0].iterrows():
        C = B ** 2 * max(between[r["keep"]] - between[0.0], 0)
        W = B ** 2 * max(1 - between[r["keep"]], 0) + S ** 2
        t2 = r["sd"] ** 2
        lam = (t2 + C) / (t2 + C + W / 20)
        gain = t2 - ((1 - lam) ** 2 * t2 + lam ** 2 * C)  # 평균제곱오차 감소량
        sim = "개선" if r["hi"] < 0 else "악화" if r["lo"] > 0 else "미확정"
        pred = "개선" if gain > 1e-4 else "악화" if gain < -1e-4 else "중립"
        rows.append({"keep": r["keep"], "sd": r["sd"], "C": C, "tau2": t2, "lambda": lam, "mse_gain": gain, "pred": pred, "sim": sim, "delta": r["delta"]})
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "theory.csv", index=False, encoding="utf-8-sig")
    clear = t[(t["sim"] != "미확정") & (t["pred"] != "중립")]
    summ = {"clear_cells": len(clear), "agree": int((clear["pred"] == clear["sim"]).sum()),
            "corr": float(np.corrcoef(t["mse_gain"], -t["delta"])[0, 1]), "spearman": float(stats.spearmanr(t["mse_gain"], -t["delta"]).statistic)}
    (OUT / "theory.json").write_text(json.dumps(summ), encoding="utf-8")
    print(t.round(4).to_string(index=False)); print(summ)


ROB = [("기준", {}), ("1~5 절단 없음", {"clip": False}), ("평가자 효과 비대칭 분포", {"skew": True}), ("평가자 10명(50명씩)", {"nr": 10}), ("평가자 50명(10명씩)", {"nr": 50}), ("점수를 1~5 정수 등급으로", {"grade": True})]
CHECK_KEEP = (0.0, 0.25, 0.5, 0.75)
DF = None


def init():
    global DF
    warnings.simplefilter("ignore")
    DF = ra.load_data()


def draw(rng, keep, nr):
    n = 500
    s = DF.iloc[rng.integers(0, len(DF), n)].reset_index(drop=True)
    perf = s["performance_true"].to_numpy(float)
    z = (perf - DF["performance_true"].mean()) / DF["performance_true"].std(ddof=0)
    old = ra.N_RATERS
    ra.N_RATERS = nr
    lab = g.assign(perf, keep, rng)
    ra.N_RATERS = old
    return s, perf, z.to_numpy(float) if hasattr(z, "to_numpy") else z, lab


def rob_one(task):
    si, keep, rep = task
    opt = ROB[si][1]
    nr = opt.get("nr", 25)
    rng = np.random.default_rng([SEED, si, int(keep * 100), rep])
    s, perf, z, lab = draw(rng, keep, nr)
    names = np.unique(lab)
    eff = (rng.exponential(1, len(names)) - 1) if opt.get("skew") else rng.normal(0, 1, len(names))
    eff = dict(zip(names, 0.205 * eff))
    score = ra.SCORE_MEAN + B * z + np.array([eff[r] for r in lab]) + rng.normal(0, S, 500)
    if opt.get("grade"):
        score = np.round(np.clip(score, 1, 5))
    elif opt.get("clip", True):
        score = np.round(np.clip(score, 1, 5), 2)
    sim = s[["department", "job_level", "tenure_years"]].copy()
    sim["rater_id"], sim["rating_score"], sim["perf"], sim["tie"] = lab, score, perf, rng.permutation(500)
    fit, _ = ra.fit_random_intercept(sim, ra.MODEL_SPECS["baseline"])
    if fit.status not in {"ok", "boundary_zero"}:
        return None
    adj = sim["rating_score"] - sim["rater_id"].map(fit.effects).astype(float)
    truth, raw, cor = (ra.rank_bottom(sim, x, 100, "tie") for x in (sim["perf"], sim["rating_score"], adj))
    return si, keep, (len(raw & truth) - len(cor & truth)) / 100


def power_one(task):
    keep, rep = task
    rng = np.random.default_rng([SEED, 99, int(keep * 100), rep])
    _, _, z, lab = draw(rng, keep, 25)
    prior = B * z + rng.normal(0, S, 500)  # 배정 전에, 현재 평가자와 무관하게 측정한 직전 성과 지표(신뢰도 0.64)
    return keep, float(stats.f_oneway(*[prior[lab == r] for r in np.unique(lab)]).pvalue)


if __name__ == "__main__":
    import sys
    if "rob" not in sys.argv:
        theory()
    with Pool(initializer=init) as pool:
        r = [x for x in pool.map(rob_one, [(si, k, i) for si in range(len(ROB)) for k in (0.0, 0.5) for i in range(1000)], chunksize=20) if x]
        p = pool.map(power_one, [(k, i) for k in CHECK_KEEP for i in range(2000)], chunksize=50) if "rob" not in sys.argv else None
    r = pd.DataFrame(r, columns=["si", "keep", "delta"])
    o = r.groupby(["si", "keep"])["delta"].agg(["size", "mean", "std"]).reset_index()
    o["name"] = [ROB[i][0] for i in o["si"]]
    o["lo"], o["hi"] = o["mean"] - 1.96 * o["std"] / o["size"] ** .5, o["mean"] + 1.96 * o["std"] / o["size"] ** .5
    o.to_csv(OUT / "robust.csv", index=False, encoding="utf-8-sig")
    if p is not None:
      pw = pd.DataFrame(p, columns=["keep", "p"])
      pw = pw.groupby("keep")["p"].agg(lambda v: (v < 0.05).mean()).reset_index(name="flag_rate")
      pw.to_csv(OUT / "power.csv", index=False, encoding="utf-8-sig")
    print(o.round(4).to_string(index=False))
