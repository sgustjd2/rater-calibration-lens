"""부분 비무작위 배정 수정본.

1차 코드(run_analysis.assign_raters)는 이미 무작위로 섞은 라벨의 절반을 '유지'해서
부분 비무작위 배정이 완전 무작위와 같았다. 계획서 설계대로 성과순 25개 집단에 평가자를 하나씩 주고,
각 집단의 절반은 유지하며 나머지 표지를 모아 다시 배정한다(원집단 잔류 기대값 0.5 + 0.5/25 = 0.52).
"""
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))
import run_analysis as ra  # noqa: E402

_original = ra.assign_raters


def assign_raters(perf, n, mode, rng):
    if mode == "random":
        return _original(perf, n, mode, rng)
    nr = ra.N_RATERS
    names = rng.permutation([f"R{i:02d}" for i in range(1, nr + 1)])
    assigned = np.empty(n, dtype="<U3")
    free = []
    for name, group in zip(names, np.array_split(np.argsort(perf, kind="mergesort"), nr)):
        assigned[group] = name
        free.extend(rng.permutation(group)[len(group) // 2:])
    free = np.asarray(free)
    assigned[free] = rng.permutation(assigned[free])
    return assigned


ra.assign_raters = assign_raters


def check():
    rng = np.random.default_rng(1)
    for n in (500, 1000):
        keep, eta = [], {"random": [], "partial_nonrandom": []}
        for _ in range(300):
            perf = rng.normal(size=n)
            groups = np.array_split(np.argsort(perf, kind="mergesort"), 25)
            for mode in eta:
                lab = assign_raters(perf, n, mode, rng)
                assert all((lab == r).sum() == n // 25 for r in set(lab)) and len(set(lab)) == 25
                m = np.array([perf[lab == r].mean() for r in set(lab)])
                eta[mode].append((n // 25 * (m - perf.mean()) ** 2).sum() / ((perf - perf.mean()) ** 2).sum())
                if mode == "partial_nonrandom":
                    keep.append(np.mean([max(np.unique(lab[g], return_counts=True)[1]) / len(g) for g in groups]))
        e = {k: float(np.mean(v)) for k, v in eta.items()}
        print(f"N={n} 원집단 잔류율 {np.mean(keep):.3f}  평가자 간 성과 eta2: 무작위 {e['random']:.3f}, 부분 비무작위 {e['partial_nonrandom']:.3f}")
        assert 0.50 < np.mean(keep) < 0.54 and e["partial_nonrandom"] > 4 * e["random"]


if __name__ == "__main__":
    check()
    print("OK")
