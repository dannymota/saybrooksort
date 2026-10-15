"""Calibration of the BALANCE chi-square tests (Theorem A): the first pass showed several |z| > 2
among 20 chi-square z-scores, in BOTH directions, so check whether the statistic is overdispersed
(which would indicate dependence between consecutive deals). 48 independent replications per (n, K),
Saybrook's deal vs a numpy-permutation control through the identical pipeline: under H0 the z's
have mean ~0 and sd ~1 (slightly below 1 at finite df)."""
import math
from collections import Counter
from multiprocessing import Pool

import numpy as np

from common import update_results, WORKERS
from saybrook import Saybrook


def quotas(n, K):
    q, r = divmod(n, K)
    return [q + (1 if c >= K - r else 0) for c in range(K)]


def one(args):
    n, K, T, seed, ctrl = args
    t = quotas(n, K)
    M = math.factorial(n) // math.prod(math.factorial(x) for x in t)
    cnt = Counter()
    if ctrl:
        rng = np.random.default_rng(seed)
        base = np.repeat(np.arange(K), t)
        for _ in range(T):
            cnt[tuple(rng.permutation(base).tolist())] += 1
    else:
        S = Saybrook(lambda a, b: a < b, seed=seed, K=K)
        for _ in range(T):
            cnt[tuple(S.deal(n)[0])] += 1
    exp = T / M
    obs = list(cnt.values()) + [0] * (M - len(cnt))
    chi = sum((o - exp) ** 2 / exp for o in obs)
    return (chi - (M - 1)) / math.sqrt(2 * (M - 1))


def main():
    out = []
    with Pool(WORKERS) as p:
        for (n, K, T) in [(5, 5, 100000), (6, 4, 100000), (7, 3, 100000)]:
            for ctrl in (0, 1):
                zs = np.array(p.map(one, [(n, K, T, 777 + i * 1013, ctrl) for i in range(48)]))
                r = {"n": n, "K": K, "samples_per_rep": T, "reps": 48, "source": "numpy control" if ctrl else "saybrook deal",
                     "mean_z": zs.mean(), "sd_z": zs.std(ddof=1), "max_abs_z": np.abs(zs).max()}
                out.append(r)
                print(r, flush=True)
    update_results("theorem_A_balance_calibration", {"rows": out})


if __name__ == "__main__":
    main()
