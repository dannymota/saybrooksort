"""Theorem B (balanced blocks) and block-size tails, on the Python reference (PROBE off).

Block h of the top-level call holds the alpha_h = r_{h+1} - r_h Saybrook members of its slice plus
every non-Saybrook item ranked between sigma_h and sigma_{h+1}. Saybrook's ranks are a uniform
s-subset of [n] (Theorem A + Lemma M(a)), so the non-Saybrook gaps between consecutive Saybrook
ranks form a uniform composition of N = n - s into s + 1 parts, and

    size_h = alpha_h + K_h,  K_h = sum of j_h consecutive parts,  j_h = alpha_h + [h = 0]  (block 0 owns the
    leading gap, the last block the trailing one, which replaces the gap above sigma_nb; sum_h j_h = s + 1),
    P(K = k) = C(k + j - 1, j - 1) C(N - k + s - j, s - j) / C(N + s, s).

We record the actual top-level block sizes (from the ADMIT calls of the depth-1 call) and test:
 * the empirical law of block sizes against this exact law (chi-square, mean z);
 * Theorem B: P(size_h > 28 alpha_h) <= exp(-alpha_h / 4) (made visible with ALPHA = 4, 8);
 * the spec's "blocks hold 14*ALPHA..28*ALPHA = 3,584-7,168 items w.h.p. (<= 7168)" at default ALPHA;
 * Var(q_h nb) <= 1.1/ALPHA and the KL size-bias  E KL(q || uniform) <= 1.6/ALPHA bits (Theorem K).
"""
import math
import sys
import time
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

from common import update_results, chi2_gof, WORKERS, ks_uniform
import driver as D
from saybrook import Saybrook

FAMS = ["random", "sorted", "bands14", "all_equal", "reversed", "few_unique"]


class BlockRec(Saybrook):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.depth = 0
        self.top = {}

    def say(self, lo, hi, top):
        self.depth += 1
        try:
            super().say(lo, hi, top)
        finally:
            self.depth -= 1

    def admit(self, base, P, m, lo0):
        if self.depth == 1:
            self.top[base] = max(self.top.get(base, 0), P + m)
        super().admit(base, P, m, lo0)


def layout(n, K=14, ALPHA=256, NBMAX=4096):
    q, r = divmod(n, K)
    s = q  # t_0 (remainder seats go to the youngest colleges)
    nb = 1
    while nb * 2 <= NBMAX and (s + 1) // (nb * 2) >= ALPHA:
        nb *= 2
    rr = [0] + [(h * (s + 1)) // nb - 1 for h in range(1, nb)] + [s]
    alpha = [rr[h + 1] - rr[h] for h in range(nb)]
    j = [alpha[h] + (h == 0) for h in range(nb)]          # gaps: block 0 also owns the leading gap; sum = s + 1
    assert sum(j) == s + 1 and sum(alpha) == s
    return s, nb, alpha, j


def size_pmf(n, s, alpha, j):
    """Exact pmf of the block size alpha + K over its support (array index = size)."""
    N = n - s
    lg = math.lgamma
    lC = lambda a, b: lg(a + 1) - lg(b + 1) - lg(a - b + 1)
    den = lC(N + s, s)
    ks = np.arange(0, N + 1)
    with np.errstate(all="ignore"):
        lp = np.array([lC(k + j - 1, j - 1) + lC(N - k + s - j, s - j) - den for k in ks])
    p = np.exp(lp)
    out = np.zeros(alpha + N + 1)
    out[alpha:] = p
    return out


def worker(args):
    n, params, runs, seed0 = args
    cache = {}
    res = []
    for r in runs:
        fam = FAMS[r % len(FAMS)]
        if fam not in cache:
            cache[fam] = D.keys_for(fam, n)
        S = BlockRec(lambda a, b: a < b, seed=seed0 + r, PROBE=False, **params)
        out = S.sort(cache[fam])
        sizes = [S.top[b] for b in sorted(S.top)]
        res.append((sizes, S.stats["max_group"], S.stats["msort_groups"]))
    return res


def run(pool, n, params, T, seed0):
    chunks = WORKERS * 4
    per = max(1, T // chunks)
    parts = pool.map(worker, [(n, params, range(i * per, (i + 1) * per), seed0) for i in range(chunks)])
    sizes = np.array([x[0] for p in parts for x in p], dtype=np.int64)    # runs x nb
    maxg = np.array([x[1] for p in parts for x in p]); msg = int(sum(x[2] for p in parts for x in p))
    ALPHA = params.get("ALPHA", 256)
    s, nb, alpha, j = layout(n, ALPHA=ALPHA)
    assert sizes.shape[1] == nb, (sizes.shape, nb)
    assert (sizes.sum(axis=1) == n).all()
    runs = sizes.shape[0]
    # exact law per distinct (alpha, j)
    types = defaultdict(list)
    for h in range(nb):
        types[(alpha[h], j[h])].append(h)
    tests, tail_rows = [], []
    obs_tail = exp_tail = 0.0
    bound_sum = 0.0
    pit = []
    rng = np.random.default_rng(seed0)
    for (a, jj), hs in sorted(types.items()):
        pmf = size_pmf(n, s, a, jj)
        obs = np.bincount(sizes[:, hs].ravel(), minlength=len(pmf))[:len(pmf)]
        exp = pmf * runs * len(hs)
        lo, hi = np.flatnonzero(exp > 1e-6)[[0, -1]]
        g = chi2_gof(obs[lo:hi + 1], exp[lo:hi + 1])
        mean_exact = float((np.arange(len(pmf)) * pmf).sum())
        v = sizes[:, hs].ravel().astype(float)
        se = v.std(ddof=1) / math.sqrt(len(v))
        thr = 28 * a
        p_exact = float(pmf[thr + 1:].sum())
        p_obs = float((v > thr).mean())
        tests.append({"alpha": a, "parts": jj, "blocks": len(v), "chi2": g, "mean_obs": v.mean(), "mean_exact": mean_exact,
                      "z_mean": (v.mean() - mean_exact) / se, "sd_obs": v.std(ddof=1),
                      "sd_exact": math.sqrt(float(((np.arange(len(pmf)) - mean_exact) ** 2 * pmf).sum()))})
        tail_rows.append({"alpha": a, "parts": jj, "threshold_28alpha": thr, "P_obs": p_obs, "P_exact": p_exact,
                          "bound_exp(-alpha/4)": math.exp(-a / 4), "blocks": len(v),
                          "exact_le_bound": p_exact <= math.exp(-a / 4)})
        obs_tail += (v > thr).sum(); exp_tail += p_exact * len(v); bound_sum += math.exp(-a / 4) * len(v)
        cdf = np.cumsum(pmf)
        vi = v.astype(int)
        lowcdf = np.where(vi > 0, cdf[np.maximum(vi - 1, 0)], 0.0)
        pit += list(lowcdf + rng.random(len(vi)) * pmf[vi])          # randomized PIT, exact U(0,1)
    flat = sizes.ravel()
    q = sizes / n
    kl = (q * np.log2(np.maximum(q * nb, 1e-300))).sum(axis=1)          # KL(q || uniform) in bits
    res = {"n": n, "params": params, "runs": runs, "s": s, "nb": nb, "alpha_range": [min(alpha), max(alpha)],
           "inputs": "rotating over " + ",".join(FAMS),
           "per_type": tests, "tails_P_size_gt_28alpha": tail_rows,
           "pooled_tail": {"obs": obs_tail, "exact_expected": exp_tail, "bound_expected": bound_sum},
           "pit_uniformity_ks": ks_uniform(pit),
           "block_size_min_max_seen": [int(flat.min()), int(flat.max())],
           "mean_block": float(flat.mean()),
           "frac_blocks_gt_28ALPHA": float((flat > 28 * ALPHA).mean()),
           "frac_blocks_lt_14ALPHA": float((flat < 14 * ALPHA).mean()),
           "frac_runs_with_block_gt_28ALPHA": float((sizes > 28 * ALPHA).any(axis=1).mean()),
           "frac_blocks_gt_2x_own_mean": float((sizes > 2 * (n / nb)).mean()),
           "var_q_nb": float(((q * nb - 1) ** 2).mean()), "bound_1.1_over_ALPHA": 1.1 / ALPHA,
           "mean_KL_bits": float(kl.mean()), "bound_1.6_over_ALPHA": 1.6 / ALPHA,
           "max_collision_group": {"max": int(maxg.max()), "mean": float(maxg.mean()),
                                   "hist": {int(k): int(v) for k, v in zip(*np.unique(maxg, return_counts=True))},
                                   "msort_groups_total": msg}}
    print(f"n={n} {params} nb={nb} alpha={min(alpha)}..{max(alpha)} runs={runs} "
          f"chi2 p={[round(t['chi2']['p'], 3) for t in tests]} zmean={[round(t['z_mean'], 2) for t in tests]} "
          f"PIT p={res['pit_uniformity_ks']['p']:.3f} >28A={res['frac_blocks_gt_28ALPHA']:.3f} "
          f"<14A={res['frac_blocks_lt_14ALPHA']:.3f} range={res['block_size_min_max_seen']} "
          f"tail obs/exact/bound={obs_tail:.0f}/{exp_tail:.1f}/{bound_sum:.1f} KL={res['mean_KL_bits']:.5f}", flush=True)
    return res


def main():
    scale = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
    t0 = time.time()
    out = {}
    plan = [("default_n20000", 20000, {}, 1200), ("default_n57330_alpha_eq_ALPHA", 57330, {}, 320),
            ("default_n100000", 100000, {}, 320), ("default_n114450_alpha_eq_2ALPHA-1", 114450, {}, 320),
            ("ALPHA4_n20000", 20000, {"ALPHA": 4}, 1200), ("ALPHA8_n20000", 20000, {"ALPHA": 8}, 1200),
            ("ALPHA16_n50000", 50000, {"ALPHA": 16}, 400)]
    with Pool(WORKERS) as pool:
        for i, (name, n, params, T) in enumerate(plan):
            out[name] = run(pool, n, params, max(WORKERS * 4, int(T * scale)), 51_000_000 + i * 100_000)
    out["wall_seconds"] = time.time() - t0
    update_results("theorem_B_block_sizes", out)


if __name__ == "__main__":
    main()
