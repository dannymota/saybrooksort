"""Theorem T ("Theorem E": exact expectation, flat NBMAX=1, PROBE off), Theorem K (blocked vs
flat, kappa band), Theorem V (variance), plus RNG draws/element and msort fallbacks (Theorem G),
all on the C++ comparison-counting fast path (identical less()/RNG sequence to saybrook.py).

* z = (empirical mean - C(n)) / SE for many n, where C(n) is analysis/exact.py's recurrence.
* blocked default (NBMAX=4096, ALPHA=256) vs flat with the SAME seeds (paired difference) and
  vs the exact flat value; kappa vs the Theorem K upper bound 0.138.
* Var(C)/n with an asymptotic CI vs the claimed bound 1.5n (and the 1.34n recursion bound);
  sd/sqrt(n) vs the measured range 0.53-0.82 claimed in the spec.
* the spec's printed exact-table values, and kappa(n) in [0.096, 0.1063] for every
  1000 < n <= 2e4 and for 3000 sampled n <= 2e7.

usage: python exact_check.py [scale]
"""
import math
import random
import sys
import time

import numpy as np

from common import update_results, var_ci, lf, norm_two_sided, ks_uniform
import driver as D
from exact import make, I as I_rbi

FLAT = dict(NBMAX=1, PROBE=0)
BLOCKED = dict(PROBE=0)


def summarize(c, n, exact=None):
    c = c.astype(float)
    S = len(c)
    m = c.mean(); sd = c.std(ddof=1); se = sd / math.sqrt(S)
    v, vse, (vlo, vhi) = var_ci(c)
    r = {"seeds": S, "mean": m, "se": se, "mean_over_n": m / n, "kappa": (m - lf(n)) / n if n > 1 else None,
         "sd": sd, "sd_over_sqrt_n": sd / math.sqrt(n), "var_over_n": v / n,
         "var_over_n_ci95": [vlo / n, vhi / n]}
    if exact is not None:
        z = (m - exact) / se if se > 0 else 0.0
        r.update({"exact": exact, "exact_over_n": exact / n, "diff": m - exact, "z": z, "p_two_sided": norm_two_sided(z)})
    return r


def main():
    scale = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
    t0 = time.time()
    C = make()
    out = {}

    # ---- spec table values (deterministic)
    spec_cn = {1000: 8.6325, 10000: 11.9462, 100000: 15.2728, 1000000: 18.5938, 10000000: 21.9097}
    spec_k = {1000: 0.1031, 10000: 0.1004, 100000: 0.1058, 1000000: 0.1050, 10000000: 0.0989}
    tab = {}
    for n in spec_cn:
        cn = C(n) / n; k = (C(n) - lf(n)) / n
        tab[n] = {"C_over_n": cn, "spec_C_over_n": spec_cn[n], "kappa": k, "spec_kappa": spec_k[n],
                  "match_4dp": abs(cn - spec_cn[n]) < 6e-5 and abs(k - spec_k[n]) < 6e-5}
    out["exact_table_vs_spec"] = tab
    print("table", tab, flush=True)
    ks = [(C(n) - lf(n)) / n for n in range(1001, 20001)]
    rnd = random.Random(2026)
    samp = sorted(rnd.randrange(1001, 20_000_001) for _ in range(3000))
    ks2 = [(C(n) - lf(n)) / n for n in samp]
    out["kappa_range"] = {"all_1000_lt_n_le_2e4": [min(ks), max(ks)],
                          "argmin_argmax_2e4": [1001 + int(np.argmin(ks)), 1001 + int(np.argmax(ks))],
                          "sampled_3000_le_2e7": [min(ks2), max(ks2)], "spec_claim": [0.096, 0.1063],
                          "within_claim": bool(min(ks) >= 0.096 - 5e-5 and max(ks) <= 0.1063 + 5e-5 and
                                               min(ks2) >= 0.096 - 5e-5 and max(ks2) <= 0.1063 + 5e-5)}
    print("kappa range", out["kappa_range"], flush=True)

    # ---- Theorem T: flat empirical mean vs exact recurrence
    plan = [(2, 20000), (3, 20000), (5, 20000), (20, 20000), (32, 20000), (33, 20000), (50, 20000), (100, 20000),
            (200, 10000), (500, 10000), (1000, 8000), (2000, 8000), (5000, 6000), (20000, 4000),
            (100000, 2000), (1000000, 400)]
    flat = {}
    zs = []
    for i, (n, S) in enumerate(plan):
        S = max(50, int(S * scale))
        arr = D.run_counts("random", n, 500_000_000 + i * 1_000_000, S, **FLAT)
        r = summarize(arr[:, 1], n, C(n))
        r["draws_per_element"] = arr[:, 2].mean() / n
        r["msort_groups_total"] = int(arr[:, 4].sum())
        flat[n] = r; zs.append(r["z"])
        print(f"flat n={n:8d} S={S:5d} mean/n={r['mean_over_n']:.5f} exact/n={r['exact_over_n']:.5f} "
              f"z={r['z']:+.2f} var/n={r['var_over_n']:.3f}", flush=True)
    # other input families at two sizes (invariance => same exact mean)
    fam = {}
    for j, f in enumerate(["sorted", "all_equal", "bands14", "strings"]):
        for k, (n, S) in enumerate([(20000, 2000), (100000, 1000)]):
            S = max(50, int(S * scale))
            arr = D.run_counts(f, n, 600_000_000 + j * 10_000_000 + k * 1_000_000, S, **FLAT)
            r = summarize(arr[:, 1], n, C(n))
            fam[f"{f}@{n}"] = r; zs.append(r["z"])
            print(f"flat {f}@{n} z={r['z']:+.2f}", flush=True)
    out["theorem_T_flat_vs_exact"] = {"random_family": flat, "other_families": fam,
                                      "max_abs_z": max(abs(z) for z in zs), "n_tests": len(zs),
                                      "z_normality_ks": ks_uniform([0.5 * math.erfc(-z / math.sqrt(2)) for z in zs])}

    # ---- Theorem K: blocked default vs flat (paired seeds) and vs the exact flat value
    blocked = {}
    for i, (n, S) in enumerate([(20000, 4000), (100000, 2000), (114450, 1000), (1000000, 400), (10000000, 32)]):
        S = max(16, int(S * scale))
        seed0 = 700_000_000 + i * 1_000_000
        chunk = 1 if n >= 10_000_000 else None
        fa = D.run_counts("random", n, seed0, S, chunk=chunk, **FLAT)
        bl = D.run_counts("random", n, seed0, S, chunk=chunk, **BLOCKED)
        rf = summarize(fa[:, 1], n, C(n)); rb = summarize(bl[:, 1], n, C(n))
        d = (bl[:, 1] - fa[:, 1]).astype(float)
        dse = d.std(ddof=1) / math.sqrt(S)
        s = n // 14
        nb = 1
        while nb * 2 <= 4096 and (s + 1) // (nb * 2) >= 256:
            nb *= 2
        blocked[n] = {"nb": nb, "flat": rf, "blocked": rb,
                      "paired_diff_over_n": d.mean() / n, "paired_diff_se_over_n": dse / n,
                      "blocked_minus_exact_flat_over_n": (rb["mean"] - C(n)) / n,
                      "blocked_kappa_le_0.138": rb["kappa"] <= 0.138,
                      "draws_per_element_blocked": bl[:, 2].mean() / n,
                      "msort_groups_total": int(fa[:, 4].sum() + bl[:, 4].sum())}
        print(f"blocked n={n} nb={nb} diff/n={d.mean()/n:+.5f}+-{dse/n:.5f} blocked kappa={rb['kappa']:.5f} "
              f"flat z={rf['z']:+.2f} sd/sqrt n flat={rf['sd_over_sqrt_n']:.3f} blk={rb['sd_over_sqrt_n']:.3f}", flush=True)
    out["theorem_K_blocked_vs_flat"] = blocked

    # ---- Theorem V: variance
    vrows = []
    for n, r in flat.items():
        if n > 32:
            vrows.append({"n": n, "config": "flat", "var_over_n": r["var_over_n"], "ci95": r["var_over_n_ci95"],
                          "sd_over_sqrt_n": r["sd_over_sqrt_n"]})
    for n, r in blocked.items():
        vrows.append({"n": n, "config": "blocked", "var_over_n": r["blocked"]["var_over_n"],
                      "ci95": r["blocked"]["var_over_n_ci95"], "sd_over_sqrt_n": r["blocked"]["sd_over_sqrt_n"]})
    mx = max(vrows, key=lambda x: x["var_over_n"])
    out["theorem_V_variance"] = {"rows": vrows, "max_var_over_n": mx["var_over_n"], "max_at": [mx["n"], mx["config"]],
                                 "bound_1.5n_holds_point": all(v["var_over_n"] <= 1.5 for v in vrows),
                                 "bound_1.5n_holds_ci_upper": all(v["ci95"][1] <= 1.5 for v in vrows),
                                 "recursion_bound_1.34n_holds_point": all(v["var_over_n"] <= 1.34 for v in vrows),
                                 "spec_measured_sd_range": [0.53, 0.82],
                                 "sd_over_sqrt_n_range_n_ge_1e5": [min(v["sd_over_sqrt_n"] for v in vrows if v["n"] >= 100000),
                                                                   max(v["sd_over_sqrt_n"] for v in vrows if v["n"] >= 100000)]}
    print("variance", {k: v for k, v in out["theorem_V_variance"].items() if k != "rows"}, flush=True)
    out["base_case_rbi_exact"] = {n: flat[n]["exact"] == I_rbi(n) if n > 1 else True for n in (2, 3, 5, 20, 32)}
    out["wall_seconds"] = time.time() - t0
    update_results("theorem_T_K_V_exact_blocked_variance", out)


if __name__ == "__main__":
    main()
