"""수정한 배정으로 12개 조건 모의실험(예비 200회 + 본 1,000회, 원래 시드)을 병렬로 다시 실행한다."""
import warnings
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

import assign_fixed
from assign_fixed import ra

OUT = Path(__file__).resolve().parent.parent / "results" / "sim_fixed"
DF = None


def init():
    global DF
    warnings.simplefilter("ignore")
    DF = ra.load_data()


def one(task):
    scenario, rep, seed = task
    return ra.simulate_one(DF, scenario, rep, seed)


if __name__ == "__main__":
    assign_fixed.check()
    OUT.mkdir(parents=True, exist_ok=True)
    tasks = [(s, r, seed) for stage, reps, seed in (("pilot", 200, ra.SEED_PILOT), ("final", 1000, ra.SEED_FINAL))
             for s in ra.scenarios(stage) for r in range(1, reps + 1)]
    with Pool(initializer=init) as pool:
        rows = [rec for out in pool.imap(one, tasks, chunksize=10) for rec in out]
    pd.DataFrame(rows).to_csv(OUT / "simulation_runs.csv", index=False, encoding="utf-8-sig")
    ra.RESULTS = OUT
    _, s = ra.summarize_simulation()
    old = pd.read_csv(Path(ra.__file__).resolve().parents[1] / "results" / "simulation_summary.csv")
    keys = ["stage", "scenario", "model", "cutoff_pct"]
    m = s.merge(old, on=keys, suffixes=("", "_old"))
    rnd = m[m["assignment"] == "random"]
    print("무작위 조건 1차 결과와의 최대 차이:", float((rnd["delta_mean"] - rnd["delta_mean_old"]).abs().max()))
    print(s.query("stage=='final' and cutoff_pct==20")[["scenario", "model", "valid_reps", "raw_error_mean", "adjusted_error_mean", "delta_mean", "mc_low_95", "mc_high_95", "classification", "boundary_rate"]].to_string(index=False))
