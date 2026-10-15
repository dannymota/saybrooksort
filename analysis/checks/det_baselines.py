"""Checks (4) and (5): comparison counts against baselines.

(4) random input (random doubles, n in 1e3..1e6): Saybrook (C++ header, identical counts to
    saybrook.py; re-verified here on a subset) vs CPython list.sort (TimSort + Powersort merge
    policy, counted via __lt__), libc++ std::sort, std::stable_sort (double = trivially
    copyable -> 128-element insertion-sort leaves; also a non-trivially-copyable wrapper),
    and a textbook top-down merge sort.  Reports C/n and kappa = (C - log2 n!)/n.
(5) low-entropy inputs (few_unique = 16 keys, random_dups = n/8 keys, plus 2 keys and sqrt(n)
    keys): the same algorithms; also the multiset information bound log2(n! / prod m_i!).
Spec claims checked:
    Saybrook C/n = 15.273 (1e5), 18.595 (1e6); TimSort 15.319 / 18.622; std::sort 18.555 / 22.321;
    std::stable_sort 35.103 / 29.900.  "0.14-0.5% fewer than list.sort (0.5% at 1e4, 0.29% at 1e5,
    0.14% at 1e6)", "17% fewer than std::sort", "38-56% fewer than std::stable_sort",
    "low-cardinality keys: no savings (same cost as distinct keys); TimSort uses 5.0n for 2 keys".
"""
import json
import math
import os
import random
import statistics
import subprocess
import sys
import time
from array import array
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from det_common import Saybrook, lf, update_results, compile_cpp, SCRATCH, HERE

DRAWS = 3


class Kt:
    __slots__ = ("v",)
    cnt = 0

    def __init__(self, v):
        self.v = v

    def __lt__(self, o):
        Kt.cnt += 1
        return self.v < o.v


def gen(fam, n, draw):
    r = random.Random(1000003 * draw + n)
    if fam == "random":
        return "d", [r.random() for _ in range(n)]
    if fam == "few_unique":                    # inputs.py: 16 distinct keys
        return "i", [r.randrange(16) for _ in range(n)]
    if fam == "random_dups":                   # inputs.py: ~n/8 distinct keys
        m = max(1, n // 8); return "i", [r.randrange(m) for _ in range(n)]
    if fam == "two_keys":
        return "i", [r.randrange(2) for _ in range(n)]
    if fam == "sqrt_keys":
        m = max(1, math.isqrt(n)); return "i", [r.randrange(m) for _ in range(n)]
    raise ValueError(fam)


def path_for(fam, n, draw):
    return os.path.join(SCRATCH, "bl_%s_%d_%d.bin" % (fam, n, draw))


def timsort_count(fam, n, draw):
    _, keys = gen(fam, n, draw)
    objs = [Kt(x) for x in keys]
    Kt.cnt = 0
    objs.sort()
    return (fam, n, draw, Kt.cnt)


def py_saybrook(fam, n, draw, seed):
    _, keys = gen(fam, n, draw)
    S = Saybrook(lambda a, b: a < b, seed=seed)
    S.sort(keys)
    return (fam, n, draw, seed, S.cmp)


def multiset_bound(keys):
    n = len(keys)
    return lf(n) - sum(lf(m) for m in Counter(keys).values())


def main():
    binp = compile_cpp(os.path.join(HERE, "det_baselines.cpp"), os.path.join(SCRATCH, "det_baselines"))
    ns = [1000, 10000, 100000, 1000000]
    fams = ["random", "few_unique", "random_dups", "two_keys", "sqrt_keys"]
    meta = {}
    for fam in fams:
        for n in ns:
            for d in range(DRAWS):
                typ, keys = gen(fam, n, d)
                p = path_for(fam, n, d)
                array("d" if typ == "d" else "q", keys).tofile(open(p, "wb"))
                meta[(fam, n, d)] = (typ, multiset_bound(keys) if typ == "i" else lf(n), len(set(keys)))
    t0 = time.time()
    cpp = {}
    for (fam, n, d), (typ, _, _) in meta.items():
        nseeds = 30 if n <= 100000 else 20
        out = subprocess.check_output([binp, path_for(fam, n, d), typ, str(nseeds)])
        cpp[(fam, n, d)] = json.loads(out)
    print("C++ done %.1fs" % (time.time() - t0))
    with ProcessPoolExecutor(6) as ex:
        tim = list(ex.map(timsort_count, *zip(*[(f, n, d) for (f, n, d) in meta])))
        # cross-check: Python reference makes the same number of comparisons as the C++ header
        xjobs = [(f, n, d, 1000 + s) for f in fams for n in (1000, 10000, 100000) for d in (0,) for s in (0, 1)]
        xs = list(ex.map(py_saybrook, *zip(*xjobs)))
    print("Python done %.1fs" % (time.time() - t0))
    tim = {(f, n, d): c for f, n, d, c in tim}
    xcheck = []
    for f, n, d, seed, c in xs:
        cc = cpp[(f, n, d)]["saybrook"][seed - 1000]
        xcheck.append(dict(fam=f, n=n, seed=seed, py=c, cpp=cc, equal=(c == cc)))

    algos = ["saybrook", "timsort_cpython", "std_sort", "std_stable_sort", "std_stable_sort_nontrivial", "topdown_mergesort"]
    table = {}
    for fam in fams:
        for n in ns:
            vals = {a: [] for a in algos}
            sd_say = []
            stable_ok = True
            info = []
            for d in range(DRAWS):
                c = cpp[(fam, n, d)]
                vals["saybrook"].append(statistics.mean(c["saybrook"]))
                sd_say.append(statistics.pstdev(c["saybrook"]))
                stable_ok &= c["saybrook_stable_ok"]
                vals["timsort_cpython"].append(tim[(fam, n, d)])
                for a in ("std_sort", "std_stable_sort", "std_stable_sort_nontrivial", "topdown_mergesort"):
                    vals[a].append(c[a])
                info.append(meta[(fam, n, d)][1])
            row = dict(n=n, distinct_keys=meta[(fam, n, 0)][2], saybrook_stable_ok=stable_ok,
                       saybrook_sd_over_sqrt_n=round(statistics.mean(sd_say) / math.sqrt(n), 3),
                       log2_nfact_per_n=round(lf(n) / n, 4),
                       info_bound_per_n=round(statistics.mean(info) / n, 4))
            for a in algos:
                m = statistics.mean(vals[a])
                row[a] = dict(C_per_n=round(m / n, 4), kappa=round((m - lf(n)) / n, 4),
                              C_minus_info_per_n=round((m - statistics.mean(info)) / n, 4))
            s = statistics.mean(vals["saybrook"])
            for a in algos[1:]:
                row["saybrook_vs_" + a + "_pct"] = round(100 * (s / statistics.mean(vals[a]) - 1), 3)
            table["%s|%d" % (fam, n)] = row
    spec = {"saybrook": {100000: 15.273, 1000000: 18.595}, "timsort_cpython": {100000: 15.319, 1000000: 18.622},
            "std_sort": {100000: 18.555, 1000000: 22.321}, "std_stable_sort": {100000: 35.103, 1000000: 29.900}}
    spec_cmp = {}
    for a, d in spec.items():
        for n, v in d.items():
            spec_cmp["%s@%d" % (a, n)] = dict(spec=v, measured=table["random|%d" % n][a]["C_per_n"])
    pct = {n: {k: table["random|%d" % n][k] for k in table["random|%d" % n] if k.startswith("saybrook_vs_")} for n in ns}
    low = {}
    for fam in ("few_unique", "random_dups", "two_keys", "sqrt_keys"):
        for n in ns:
            r = table["%s|%d" % (fam, n)]
            low["%s|%d" % (fam, n)] = dict(
                saybrook_C_per_n=r["saybrook"]["C_per_n"],
                saybrook_minus_random_input_C_per_n=round(r["saybrook"]["C_per_n"] - table["random|%d" % n]["saybrook"]["C_per_n"], 4),
                timsort_C_per_n=r["timsort_cpython"]["C_per_n"],
                std_sort_C_per_n=r["std_sort"]["C_per_n"],
                std_stable_sort_C_per_n=r["std_stable_sort"]["C_per_n"],
                info_bound_per_n=r["info_bound_per_n"],
                saybrook_vs_timsort_pct=r["saybrook_vs_timsort_cpython_pct"])
    from exact import make as exact_make
    Cx = exact_make()
    exact_ref = {n: dict(exact_flat_C_per_n=round(Cx(n) / n, 4), exact_flat_kappa=round((Cx(n) - lf(n)) / n, 4),
                         measured_default_C_per_n=table["random|%d" % n]["saybrook"]["C_per_n"],
                         measured_default_kappa=table["random|%d" % n]["saybrook"]["kappa"]) for n in ns}
    std_sort_draws = {n: [round(cpp[("random", n, d)]["std_sort"] / n, 4) for d in range(DRAWS)] for n in ns}
    payload = dict(
        exact_recurrence_reference=exact_ref,
        std_sort_C_per_n_each_draw=std_sort_draws,
        setup=dict(compiler="Apple clang 21.0.0 (clang-2100.3.34.2), -std=c++17 -O2, libc++",
                   python=sys.version.split()[0], draws_per_n=DRAWS,
                   saybrook_seeds="30 per draw (20 at 1e6), default params (PROBE on)",
                   comparator="counting lambda (C++), counting __lt__ (CPython list.sort)"),
        python_cpp_identical_counts=all(x["equal"] for x in xcheck), xcheck=xcheck,
        spec_numbers_vs_measured=spec_cmp,
        saybrook_pct_difference_random=pct,
        low_entropy=low,
        table=table)
    update_results("4_5_baseline_comparison_counts", payload)
    print(json.dumps({k: v for k, v in payload.items() if k not in ("table", "xcheck")}, indent=1))
    for k, r in table.items():
        print(k, {a: r[a]["C_per_n"] for a in algos}, "kappa", {a: r[a]["kappa"] for a in algos})


if __name__ == "__main__":
    main()
