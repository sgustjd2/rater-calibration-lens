"""성과 계수(기본 0.40)를 바꿔도 배정에 따른 부호가 유지되는지, 계획서의 '원점수·세 모형 공통' 명단 확인."""
import json
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

import grid_sim as g
from assign_fixed import ra

OUT = Path(__file__).resolve().parent.parent / "results"
CELLS = [(b, k) for b in (0.25, 0.55) for k in (0.0, 0.5)]


def one(task):
    c, rep = task
    ra.PERF_BETA, keep = CELLS[c]
    g.CELLS, g.SEED = [(keep, 0.205, 0.0)] * len(CELLS), 20261205
    row = g.one((c, rep))
    return {**row, "beta": CELLS[c][0]} if row else None


def common_lists():
    df = ra.load_data()
    k = 100
    raw = ra.rank_bottom(df, df["rating_score"], k)
    sets = [raw]
    for f in ra.MODEL_SPECS.values():
        fit, _ = ra.fit_random_intercept(df, f)
        sets.append(ra.rank_bottom(df, df["rating_score"] - df["rater_id"].map(fit.effects).astype(float), k))
    return {"common4": len(set.intersection(*sets)), "union4": len(set.union(*sets)), "common3adj": len(set.intersection(*sets[1:]))}


if __name__ == "__main__":
    lists = common_lists()
    with Pool(initializer=g.init) as pool:
        r = pd.DataFrame([x for x in pool.map(one, [(c, i) for c in range(len(CELLS)) for i in range(1000)], chunksize=20) if x])
    r["delta"] = r["adj"] - r["raw"]
    o = r.groupby(["beta", "keep"]).agg(R=("delta", "size"), raw=("raw", "mean"), adj=("adj", "mean"), delta=("delta", "mean"), sd=("delta", "std")).reset_index()
    o["lo"], o["hi"] = o["delta"] - 1.96 * o["sd"] / o["R"] ** .5, o["delta"] + 1.96 * o["sd"] / o["R"] ** .5
    o.to_csv(OUT / "beta.csv", index=False, encoding="utf-8-sig")
    (OUT / "common_lists.json").write_text(json.dumps(lists), encoding="utf-8")
    print(o.round(4).to_string(index=False)); print(lists)
