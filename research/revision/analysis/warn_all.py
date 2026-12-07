"""수렴 경고가 있는 적합을 뺀 12조건 민감도(하위 20%, 모형 3종). 입력: 제출본 simulation_runs.csv(경로는 인수)."""
import sys
import numpy as np, pandas as pd
r = pd.read_csv(sys.argv[1]); f = r[r.stage == "final"].copy()
f["warn"] = f.warning_count > 0
rows = []
for (s, m), g in f.groupby(["scenario", "model"]):
    c = g[~g.warn]
    def ci(x): return (x.mean(), x.mean() - 1.96 * x.std() / len(x) ** .5, x.mean() + 1.96 * x.std() / len(x) ** .5) if len(x) > 1 else (np.nan,) * 3
    a, cl = ci(g.delta_20), ci(c.delta_20)
    rows.append(dict(scenario=s, model=m, n_all=len(g), warn_share=g.warn.mean(), n_clean=len(c), delta_all=a[0], lo_all=a[1], hi_all=a[2],
                     delta_clean=cl[0], lo_clean=cl[1], hi_clean=cl[2],
                     same_verdict=(np.sign(a[1]) == np.sign(cl[1]) and np.sign(a[2]) == np.sign(cl[2])) if len(c) > 1 else np.nan))
o = pd.DataFrame(rows)
o.to_csv(__file__.replace("analysis\warn_all.py", "results\warn_all.csv").replace("analysis/warn_all.py", "results/warn_all.csv"), index=False, encoding="utf-8-sig")
b = o[o.model == "baseline"]
print(b.round(4).to_string(index=False))
print("clean n<30:", (o.n_clean < 30).sum(), "verdict diff among n>=30:", (~o[o.n_clean >= 30].same_verdict.astype(bool)).sum())
