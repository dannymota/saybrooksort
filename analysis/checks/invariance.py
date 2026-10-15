"""Theorem I (input invariance, PROBE off): the law of the comparison count C(X) is the
same for every input X of size n.

For n in {2000, 20000, 100000} and 16 input families (+ an independent second random
permutation as a null control), sort each family's fixed input instance with S seeds
(disjoint seed ranges per family, so samples are independent) on the C++ fast path,
and compare each family's distribution with the 'random' family by two-sample KS and
Anderson-Darling tests (permutation p-values, valid with ties) and a Welch z on means.
Positive controls (sizes n+1, n+2, n+4 vs n) show the tests' power to detect a shift of
~log2 n comparisons. Also measures the PROBE add-on cost on random-order inputs.

usage: python invariance.py [S_small] [S_large]
"""
import math
import sys
import time

import numpy as np

from common import (update_results, two_sample, welch_z, ks_uniform, fisher_combine, lf)
import driver as D
from saybrook import Saybrook

FAMS = ["random", "random_b", "sorted", "reversed", "all_equal", "few_unique", "random_dups",
        "organ_pipe", "sawtooth", "interleaved8", "bands14", "strings", "nearly_sorted",
        "sorted+tail", "random_runs", "outward", "block_shuffled"]


def main():
    S_small = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    S_large = int(sys.argv[2]) if len(sys.argv) > 2 else 600
    plan = [(2000, S_small), (20000, S_small), (100000, S_large)]
    t0 = time.time()
    D.build()
    # 1) fast path == reference on these exact inputs (PROBE off)
    xc = {}
    for f in FAMS:
        ok1, k1 = D.crosscheck(f, 2000, [11, 12], PROBE=0)
        ok2, k2 = D.crosscheck(f, 20000, [13], PROBE=0)
        xc[f] = ok1 and ok2
    print("crosscheck python==C++ :", all(xc.values()), xc, flush=True)

    out = {"config": "default blocked (K=14,N0=32,ALPHA=256,NBMAX=4096,GMAX=32), PROBE off",
           "crosscheck_python_eq_cpp": xc, "sizes": {}}
    allp_ks, allp_ad = [], []
    for ni, (n, S) in enumerate(plan):
        data = {}
        for fi, f in enumerate(FAMS):
            seed0 = (fi + 1) * 10_000_000 + ni * 1_000_000
            arr = D.run_counts(f, n, seed0, S, PROBE=0)
            data[f] = arr
        ref = data["random"][:, 1].astype(float)
        rows = {}
        for f in FAMS:
            c = data[f][:, 1].astype(float)
            row = {"seeds": int(len(c)), "mean_C_over_n": c.mean() / n, "sd_C": c.std(ddof=1),
                   "sd_over_sqrt_n": c.std(ddof=1) / math.sqrt(n), "kappa": (c.mean() - lf(n)) / n,
                   "msort_groups_total": int(data[f][:, 4].sum())}
            if f != "random":
                tst = two_sample(c, ref, perms=2000, seed=fi * 7 + ni)
                z, pz = welch_z(c, ref)
                row.update({"vs_random": tst, "welch_z_mean": z, "welch_p_mean": pz,
                            "mean_diff_over_n": (c.mean() - ref.mean()) / n,
                            "sd_ratio": c.std(ddof=1) / ref.std(ddof=1)})
                allp_ks.append(tst["ks_p_perm"]); allp_ad.append(tst["ad_p_perm"])
            rows[f] = row
            print(f"n={n:6d} {f:15s} C/n={row['mean_C_over_n']:.5f} sd/sqrt(n)={row['sd_over_sqrt_n']:.3f}"
                  + (f"  KS p={row['vs_random']['ks_p_perm']:.3f} AD p={row['vs_random']['ad_p_perm']:.3f}"
                     f" z={row['welch_z_mean']:+.2f}" if f != "random" else ""), flush=True)
        # positive controls: random input of size n+d vs size n (shift ~ d*log2 n comparisons)
        pos = {}
        for d in (1, 2, 4):
            arr = D.run_counts("random", n + d, 90_000_000 + ni * 1_000_000 + d * 100_000, S, PROBE=0)
            c = arr[:, 1].astype(float)
            tst = two_sample(c, ref, perms=2000, seed=99 + d)
            z, _ = welch_z(c, ref)
            pos[f"n+{d}"] = {"mean_shift": c.mean() - ref.mean(), "shift_in_sd": (c.mean() - ref.mean()) / ref.std(ddof=1),
                             "ks_p_perm": tst["ks_p_perm"], "ad_p_perm": tst["ad_p_perm"], "welch_z": z}
            print(f"   positive control n+{d}: shift={pos[f'n+{d}']['mean_shift']:.1f} "
                  f"KS p={tst['ks_p_perm']:.4f} AD p={tst['ad_p_perm']:.4f} z={z:.2f}", flush=True)
        means = np.array([rows[f]["mean_C_over_n"] for f in FAMS])
        out["sizes"][str(n)] = {"families": rows, "positive_controls": pos,
                                "max_abs_mean_diff_over_n": float(np.abs(means - rows["random"]["mean_C_over_n"]).max()),
                                "spread_of_family_means_over_n": float(means.max() - means.min()),
                                "min_ks_p": min(rows[f]["vs_random"]["ks_p_perm"] for f in FAMS if f != "random"),
                                "min_ad_p": min(rows[f]["vs_random"]["ad_p_perm"] for f in FAMS if f != "random")}
    ntests = len(allp_ks)
    out["summary"] = {
        "n_tests_per_statistic": ntests,
        "ks_pvalues_uniformity": ks_uniform(allp_ks), "ad_pvalues_uniformity": ks_uniform(allp_ad),
        "fisher_ks": fisher_combine(allp_ks), "fisher_ad": fisher_combine(allp_ad),
        "min_ks_p": min(allp_ks), "min_ad_p": min(allp_ad),
        "bonferroni_alpha_0.05_threshold": 0.05 / ntests,
        "any_rejection_after_bonferroni": bool(min(min(allp_ks), min(allp_ad)) < 0.05 / ntests),
    }
    print("summary:", out["summary"], flush=True)

    # 2) PROBE add-on: cost on random-order input (spec claims ~1.7, "E p(X) ~ e-1")
    rnd = np.random.default_rng(5)
    costs = []
    for i in range(20000):
        keys = list(rnd.permutation(40))
        a = Saybrook(lambda x, y: x < y, seed=i, PROBE=True); a.sort(keys)
        b = Saybrook(lambda x, y: x < y, seed=i, PROBE=False); b.sort(keys)
        costs.append(a.cmp - b.cmp)
    costs = np.array(costs, dtype=float)
    exact = 1 + sum(2.0 / math.factorial(j + 1) for j in range(1, 39))  # n=40 distinct keys
    out["probe_cost_random_order"] = {
        "n": 40, "instances": len(costs), "mean": costs.mean(), "se": costs.std(ddof=1) / math.sqrt(len(costs)),
        "exact_mean_distinct_keys": exact, "two_e_minus_3": 2 * math.e - 3, "spec_claim_e_minus_1": math.e - 1,
        "z_vs_exact": (costs.mean() - exact) / (costs.std(ddof=1) / math.sqrt(len(costs))),
        "z_vs_spec_e_minus_1": (costs.mean() - (math.e - 1)) / (costs.std(ddof=1) / math.sqrt(len(costs))),
        "min": costs.min(), "max": costs.max()}
    print("probe:", out["probe_cost_random_order"], flush=True)
    out["wall_seconds"] = time.time() - t0
    update_results("theorem_I_input_invariance", out)


if __name__ == "__main__":
    main()
