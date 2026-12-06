"""부서별 오분류(기준 성과 하위가 아닌데 선정) 차이(보정−원점수)의 95% 몬테카를로 구간. 부분 비무작위 0.50, SD 0.205."""
import warnings
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

import grid_sim as g

OUT = Path(__file__).resolve().parent.parent / "results"

if __name__ == "__main__":
    c = g.CELLS.index((0.5, 0.205, 0.0))
    with Pool(initializer=g.init) as pool:
        r = pd.DataFrame([x for x in pool.map(g.one, [(c, i) for i in range(1000)], chunksize=10) if x])
    rows = []
    for d in sorted(k.split("|")[1] for k in r.columns if k.startswith("fp_raw|")):
        diff = r[f"fp_adj|{d}"] - r[f"fp_raw|{d}"]
        se = diff.std(ddof=1) / len(diff) ** .5
        rows.append({"dept": d, "raw": r[f"fp_raw|{d}"].mean(), "adj": r[f"fp_adj|{d}"].mean(), "diff": diff.mean(), "lo": diff.mean() - 1.96 * se, "hi": diff.mean() + 1.96 * se})
    pd.DataFrame(rows).to_csv(OUT / "group_ci.csv", index=False, encoding="utf-8-sig")
    print(pd.DataFrame(rows).round(4).to_string(index=False))
