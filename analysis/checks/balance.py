"""Theorem A (uniform balanced deal) and the transfer count of BALANCE, on saybrook.py.

(1) Full chi-square over every balanced labeling for several small (n, K).
(2) K = 14 (the real configuration, too many labelings to enumerate):
    (a) joint law of the labels at three positions (first, middle, last) against the exact
        multivariate-hypergeometric law of a uniform balanced labeling;
    (b) position x label contingency table: (n-1)/n * X^2 ~ chi2((n-1)(K-1)) under uniformity
        (sampling-without-replacement covariance).
(3) Transfers: empirical mean vs the exact E sum_c (N_c - t_c)^+ with N ~ Multinomial(n, 1/K),
    vs the spec's 1.44 sqrt(n); BALANCE attempts (bounded() calls) per transfer vs the spec's
    "at most 14E expected draws" / "about 14*1.44 sqrt(n) draws".
"""
import math
import sys
import time
from collections import Counter
from itertools import permutations
from multiprocessing import Pool

import numpy as np

from common import update_results, chi2_gof, chi2_sf, WORKERS, binom_logpmf
from saybrook import Saybrook


def quotas(n, K):
    q, r = divmod(n, K)
    return [q + (1 if c >= K - r else 0) for c in range(K)]


def n_labelings(n, K):
    t = quotas(n, K)
    return math.factorial(n) // math.prod(math.factorial(x) for x in t)


def _full_worker(args):
    n, K, seed, T = args
    S = Saybrook(lambda a, b: a < b, seed=seed, K=K)
    c = Counter()
    for _ in range(T):
        c[tuple(S.deal(n)[0])] += 1
    return c


def full_chi2(n, K, T, pool):
    chunks = WORKERS * 4
    parts = pool.map(_full_worker, [(n, K, 7919 * (i + 1) + 31 * n + K, T // chunks) for i in range(chunks)])
    cnt = Counter()
    for p in parts:
        cnt.update(p)
    Ttot = (T // chunks) * chunks
    t = quotas(n, K)
    M = n_labelings(n, K)
    bad = [lab for lab in cnt if Counter(lab) != Counter({c: t[c] for c in range(K) if t[c]})]
    exp = Ttot / M
    obs = list(cnt.values()) + [0] * (M - len(cnt))
    chi = sum((o - exp) ** 2 / exp for o in obs)
    df = M - 1
    return {"n": n, "K": K, "quotas": t, "labelings": M, "samples": Ttot, "seen": len(cnt),
            "unbalanced_outputs": len(bad), "chi2": chi, "df": df, "p": chi2_sf(chi, df),
            "z": (chi - df) / math.sqrt(2 * df), "min_count": min(obs), "max_count": max(obs), "expected": exp}


def _marg_worker(args):
    n, K, seed, T = args
    S = Saybrook(lambda a, b: a < b, seed=seed, K=K)
    tab = np.zeros((n, K), dtype=np.int64)
    trip = Counter()
    pos = (0, n // 2, n - 1)
    ar = np.arange(n)
    for _ in range(T):
        lab = S.deal(n)[0]
        tab[ar, lab] += 1
        trip[(lab[pos[0]], lab[pos[1]], lab[pos[2]])] += 1
    return tab, trip


def marginal_tests(n, K, T, pool):
    chunks = WORKERS * 2
    parts = pool.map(_marg_worker, [(n, K, 104729 * (i + 1) + n, T // chunks) for i in range(chunks)])
    Ttot = (T // chunks) * chunks
    tab = sum(p[0] for p in parts)
    trip = Counter()
    for p in parts:
        trip.update(p[1])
    t = quotas(n, K)
    pi = np.array(t) / n
    E = Ttot * pi[None, :]
    nz = E[0] > 0
    X2 = float((((tab - E) ** 2)[:, nz] / E[:, nz]).sum())
    k_eff = int(nz.sum())
    df = (n - 1) * (k_eff - 1)
    stat = X2 * (n - 1) / n
    pos_table = {"chi2_scaled": stat, "df": df, "p": chi2_sf(stat, df), "z": (stat - df) / math.sqrt(2 * df),
                 "impossible_cells_hit": int(tab[:, ~nz].sum())}
    # exact law of the labels at (first, middle, last)
    cells, obs, exp = [], [], []
    denom = n * (n - 1) * (n - 2)
    imposs = 0
    for c1 in range(K):
        for c2 in range(K):
            for c3 in range(K):
                pr = t[c1] * (t[c2] - (c2 == c1)) * (t[c3] - (c3 == c1) - (c3 == c2)) / denom
                o = trip.get((c1, c2, c3), 0)
                if pr <= 0:
                    imposs += o
                    continue
                obs.append(o); exp.append(Ttot * pr)
    g = chi2_gof(obs, exp)
    g["impossible_cells_hit"] = imposs
    return {"n": n, "K": K, "samples": Ttot, "position_x_label": pos_table, "triple_first_mid_last": g}


def exact_transfers(n, K):
    t = quotas(n, K)
    p = 1.0 / K
    tot = 0.0
    for c in range(K):
        s = 0.0
        for k in range(t[c] + 1, n + 1):
            lp = binom_logpmf(k, n, p)
            if lp < -60 and k > n * p:
                break
            s += (k - t[c]) * math.exp(lp)
        tot += s
    return tot


def _transfer_worker(args):
    n, K, seed, T = args
    S = Saybrook(lambda a, b: a < b, seed=seed, K=K)
    calls = [0]
    orig = S.rng.bounded

    def counted(m):
        calls[0] += 1
        return orig(m)
    S.rng.bounded = counted
    tr, at = [], []
    for _ in range(T):
        b0 = S.stats["transfers"]; c0 = calls[0]
        S.deal(n)
        tr.append(S.stats["transfers"] - b0); at.append(calls[0] - c0)
    return tr, at


def transfers(n, K, T, pool):
    chunks = WORKERS * 2
    parts = pool.map(_transfer_worker, [(n, K, 15485863 + 977 * i + n, max(1, T // chunks)) for i in range(chunks)])
    tr = np.array([x for p in parts for x in p[0]], dtype=float)
    at = np.array([x for p in parts for x in p[1]], dtype=float)
    ex = exact_transfers(n, K)
    se = tr.std(ddof=1) / math.sqrt(len(tr))
    spec = 1.44 * math.sqrt(n)
    normal_approx = K * math.sqrt(n * (1 / K) * (1 - 1 / K)) / math.sqrt(2 * math.pi)
    return {"n": n, "K": K, "deals": len(tr), "mean_transfers": tr.mean(), "se": se,
            "exact_expectation": ex, "z_vs_exact": (tr.mean() - ex) / se,
            "spec_1.44_sqrt_n": spec, "normal_approx_K_sd_over_sqrt2pi": normal_approx,
            "mean_over_sqrt_n": tr.mean() / math.sqrt(n), "exact_over_sqrt_n": ex / math.sqrt(n),
            "fraction_of_n": tr.mean() / n,
            "mean_balance_attempts": at.mean(), "attempts_per_transfer": at.sum() / max(1.0, tr.sum()),
            "spec_bound_14E_attempts": 14 * tr.mean()}


def main():
    t0 = time.time()
    scale = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
    out = {}
    with Pool(WORKERS) as pool:
        full = []
        for (n, K, T) in [(7, 3, 400000), (6, 4, 400000), (8, 3, 600000), (5, 5, 200000), (9, 3, 1000000),
                          (8, 4, 1000000), (6, 6, 400000), (7, 14, 1000000), (10, 4, 1000000)]:
            if n_labelings(n, K) > 20000:
                continue
            r = full_chi2(n, K, int(T * scale), pool)
            full.append(r)
            print("full", r, flush=True)
        out["full_enumeration_chi2"] = full
        marg = []
        for (n, K, T) in [(15, 14, 400000), (30, 14, 400000), (100, 14, 200000), (1000, 14, 40000)]:
            r = marginal_tests(n, K, int(T * scale), pool)
            marg.append(r)
            print("marg", r, flush=True)
        out["k14_marginal_tests"] = marg
        trs = []
        for (n, T) in [(100, 200000), (1000, 50000), (6700, 10000), (10000, 8000), (100000, 1600)]:
            r = transfers(n, 14, int(T * scale), pool)
            trs.append(r)
            print("transfers", r, flush=True)
        out["transfers"] = trs
    ps = [r["p"] for r in full] + [r["position_x_label"]["p"] for r in marg] + \
         [r["triple_first_mid_last"]["p"] for r in marg]
    out["summary"] = {"n_tests": len(ps), "min_p": min(ps),
                      "any_impossible_or_unbalanced": any(r["unbalanced_outputs"] for r in full) or
                      any(r["position_x_label"]["impossible_cells_hit"] or r["triple_first_mid_last"]["impossible_cells_hit"]
                          for r in marg),
                      "max_abs_transfer_z": max(abs(r["z_vs_exact"]) for r in trs)}
    out["wall_seconds"] = time.time() - t0
    update_results("theorem_A_balance", out)
    print("summary", out["summary"])


if __name__ == "__main__":
    main()
