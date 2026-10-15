"""Follow-ups to the first pass:

1. Blocked-minus-flat sweep (Theorem K / spec "measured +0.001n to +0.002n over the exact flat
   recurrence"): paired seeds, C++ fast path, many n between 2e4 and 2e6 (+ the special n where the
   per-block Saybrook count alpha' = 2*ALPHA - 1, and 1e7).
2. n = 1e7 flat vs exact recurrence with more seeds (first pass had z = +2.73 with 32 seeds).
3. Replication with fresh seeds and 3x samples of the full-enumeration BALANCE chi-square tests whose
   first-pass p-value was < 0.02 ((8,3): p = 0.005; (8,4): p = 0.016), and of the K=14, n=1000
   first/mid/last triple test (p = 0.014).
"""
import math
import sys
import time
from multiprocessing import Pool

import numpy as np

from common import update_results, lf, WORKERS
import driver as D
from exact import make


def nb_of(n, ALPHA=256, NBMAX=4096):
    s = n // 14
    nb = 1
    while nb * 2 <= NBMAX and (s + 1) // (nb * 2) >= ALPHA:
        nb *= 2
    return nb, (s + 1) / nb


def sweep(C):
    ns = sorted(set([int(round(x)) for x in np.geomspace(20000, 2_000_000, 25)] +
                    [57330, 114450, 228914, 457842, 915698]))     # incl. alpha' ~ 256 and ~ 511 points
    rows = []
    for i, n in enumerate(ns):
        S = 400 if n <= 300_000 else 160
        seed0 = 800_000_000 + i * 1_000_000
        fa = D.run_counts("random", n, seed0, S, NBMAX=1, PROBE=0)
        bl = D.run_counts("random", n, seed0, S, PROBE=0)
        d = (bl[:, 1] - fa[:, 1]).astype(float)
        nb, ap = nb_of(n)
        ex = C(n)
        bse = bl[:, 1].std(ddof=1) / math.sqrt(S)
        r = {"n": n, "nb": nb, "alpha_prime": ap, "seeds": S,
             "blocked_minus_flat_over_n": d.mean() / n, "se_over_n": d.std(ddof=1) / math.sqrt(S) / n,
             "blocked_minus_exact_flat_over_n": (bl[:, 1].mean() - ex) / n, "se2_over_n": bse / n,
             "flat_kappa_exact": (ex - lf(n)) / n, "blocked_kappa": (bl[:, 1].mean() - lf(n)) / n,
             "flat_z_vs_exact": (fa[:, 1].mean() - ex) / (fa[:, 1].std(ddof=1) / math.sqrt(S))}
        rows.append(r)
        print(f"n={n:8d} nb={nb:4d} a'={ap:6.1f} blocked-flat={r['blocked_minus_flat_over_n']:+.5f}"
              f"+-{r['se_over_n']:.5f} kappa_flat={r['flat_kappa_exact']:.4f} kappa_blk={r['blocked_kappa']:.4f} "
              f"flat z={r['flat_z_vs_exact']:+.2f}", flush=True)
    diffs = [r["blocked_minus_flat_over_n"] for r in rows if r["nb"] > 1]
    return {"rows": rows, "range_blocked_minus_flat_over_n": [min(diffs), max(diffs)],
            "n_outside_0.001_0.002": [r["n"] for r in rows if r["nb"] > 1 and not
                                      (0.001 - 2 * r["se_over_n"] <= r["blocked_minus_flat_over_n"] <= 0.002 + 2 * r["se_over_n"])],
            "max_blocked_kappa": max(r["blocked_kappa"] for r in rows), "theorem_K_bound": 0.138,
            "max_abs_flat_z": max(abs(r["flat_z_vs_exact"]) for r in rows)}


def big(C):
    n = 10_000_000
    S = 160
    fa = D.run_counts("random", n, 900_000_000, S, chunk=1, NBMAX=1, PROBE=0)
    bl = D.run_counts("random", n, 900_000_000, S, chunk=1, PROBE=0)
    ex = C(n)
    f = fa[:, 1].astype(float); b = bl[:, 1].astype(float)
    r = {"n": n, "seeds": S, "flat_mean_over_n": f.mean() / n, "exact_over_n": ex / n,
         "flat_z": (f.mean() - ex) / (f.std(ddof=1) / math.sqrt(S)),
         "flat_sd_over_sqrt_n": f.std(ddof=1) / math.sqrt(n), "flat_var_over_n": f.var(ddof=1) / n,
         "blocked_minus_flat_over_n": (b - f).mean() / n, "se_over_n": (b - f).std(ddof=1) / math.sqrt(S) / n,
         "blocked_kappa": (b.mean() - lf(n)) / n, "blocked_sd_over_sqrt_n": b.std(ddof=1) / math.sqrt(n),
         "draws_per_element_blocked": bl[:, 2].mean() / n, "msort_groups_total": int(fa[:, 4].sum() + bl[:, 4].sum())}
    print("1e7:", r, flush=True)
    return r


def balance_replication():
    import balance as B
    out = {}
    with Pool(WORKERS) as pool:
        out["full"] = []
        for (n, K, T) in [(8, 3, 1800000), (8, 4, 3000000)]:
            # fresh seeds (disjoint from balance.py's seed formula)
            parts = pool.map(B._full_worker, [(n, K, 99991 * (i + 7) + 12345, T // (WORKERS * 4)) for i in range(WORKERS * 4)])
            from collections import Counter
            cnt = Counter()
            for p in parts:
                cnt.update(p)
            Ttot = sum(cnt.values())
            M = B.n_labelings(n, K)
            exp = Ttot / M
            obs = list(cnt.values()) + [0] * (M - len(cnt))
            chi = sum((o - exp) ** 2 / exp for o in obs)
            from common import chi2_sf
            r = {"n": n, "K": K, "labelings": M, "samples": Ttot, "chi2": chi, "df": M - 1,
                 "p": chi2_sf(chi, M - 1), "z": (chi - (M - 1)) / math.sqrt(2 * (M - 1))}
            out["full"].append(r)
            print("replication", r, flush=True)
        r = B.marginal_tests(1000, 14, 120000, pool)
        out["k14_n1000_marginals"] = r
        print("replication marg", r, flush=True)
    return out


def tails(C):
    """Theorem V tail statements on large flat samples: Chebyshev P(|C-EC| >= lam sqrt(1.5n)) <= 1/lam^2
    and the sub-Gaussian outline P(|C-EC| >= t) <= 2 exp(-t^2/(130 n)) + 3e-15 n."""
    out = {}
    for i, (n, S) in enumerate([(2000, 40000), (20000, 20000), (200000, 4000)]):
        arr = D.run_counts("random", n, 950_000_000 + i * 1_000_000, S, NBMAX=1, PROBE=0)
        c = arr[:, 1].astype(float)
        ex = C(n)
        dev = np.abs(c - ex)
        sd = c.std(ddof=1)
        z = (c - c.mean()) / sd
        r = {"n": n, "seeds": S, "var_over_n": c.var(ddof=1) / n, "sd_over_sqrt_n": sd / math.sqrt(n),
             "skewness": float((z ** 3).mean()), "excess_kurtosis": float((z ** 4).mean() - 3),
             "max_abs_dev_over_sqrt_n": float(dev.max() / math.sqrt(n)),
             "chebyshev": [{"lambda": lam, "frac_obs": float((dev >= lam * math.sqrt(1.5 * n)).mean()), "bound": 1 / lam ** 2}
                           for lam in (0.5, 1, 1.5, 2, 3)],
             "subgaussian_bound_at_max_dev": 2 * math.exp(-dev.max() ** 2 / (130 * n)) + 3e-15 * n,
             "frac_obs_ge_3sd_vs_normal": [float((np.abs(z) >= 3).mean()), 0.0027],
             "frac_obs_ge_4sd": float((np.abs(z) >= 4).mean())}
        out[str(n)] = r
        print("tails", r, flush=True)
    return out


def main():
    which = sys.argv[1:] or ["sweep", "big", "balance", "tails"]
    t0 = time.time()
    C = make()
    if "tails" in which:
        update_results("theorem_V_tails", tails(C))
    if "balance" in which:
        update_results("theorem_A_balance_replication", balance_replication())
    if "sweep" in which:
        update_results("theorem_K_blocked_minus_flat_sweep", sweep(C))
    if "big" in which:
        update_results("theorem_T_n1e7_rerun", big(C))
    print("wall", time.time() - t0)


if __name__ == "__main__":
    main()
