"""Check (1): Theorem W -- C(n) <= 2 n log2 n + 17 n for every input, every seed, every comparator.

Adversaries
  inconsistent, context-free : random bits (p = .1/.5/.9), always-true, always-false,
                               NaN-mixed floats (10/50/100 %), cyclic (u-v) mod 3 == 1
  inconsistent, adaptive     : 'greedy'  -- inspects the call site (probe / classify / merge /
                               lower_bound / msort) and answers to maximise that step's cost:
                               probe runs to the last pair, every element is classified into
                               block 0, every search goes to the deepest (leftmost) leaf, so every
                               cohort is one collision group, every merge costs a+b-1.
  consistent, adaptive       : 'band-desc' / 'band-asc' -- Doob adversary that knows the seed:
                               key order = lexicographic order of each item's college labels at
                               every recursion level (band map applied per level); items that end
                               up in the same collision group / base case are ordered lazily
                               (msort merges kept balanced, RBI inserts at the leftmost leaf).
                               The final order is then replayed as a *static input* (ranks) with
                               the same seed, which must reproduce the identical comparison count
                               (proves the adversary was consistent) -- and is replayed in C++.
  size-only recurrence       : W_greedy(n) reproduces the greedy adversary's count exactly from
                               sizes alone, so it can be evaluated up to n = 1e9.
"""
import argparse
import json
import math
import os
import random
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

from det_common import (Saybrook, Recorder, lf, bound_W, update_results, compile_cpp, SCRATCH, HERE)

sys.setrecursionlimit(10000)


# ----------------------------------------------------------------- comparators ---
def make_greedy(eps=0.0, rnd=None):
    """Inconsistent adaptive adversary (keys are ids; it never looks at keys).
    eps > 0: each prec decision is flipped with probability eps (local search around
    the greedy strategy -- used to check that greedy is locally maximal)."""
    gf = sys._getframe

    def less(u, v):
        f2 = gf(2)
        n2 = f2.f_code.co_name
        if n2 == "say":                                   # Phase-0 probe, raw less
            loc = f2.f_locals
            if "i" not in loc:
                return False                              # take the non-decreasing branch
            # inside the while loop comparing positions i+1 and i
            i, n = loc["i"], loc["n"]
            return i + 1 == n - 1                         # break only on the very last pair
        if n2 != "prec":
            raise RuntimeError("unexpected caller " + n2)
        x, y = f2.f_locals["x"], f2.f_locals["y"]
        f3 = gf(3)
        n3 = f3.f_code.co_name
        if n3 == "lower_bound":
            D = False                                      # x goes left: deepest leaf, gap lo0
        elif n3 == "msort":
            l3 = f3.f_locals
            D = (l3["hi"] - l3["j"]) > (l3["mid"] - l3["i"])   # take from the fuller side
        elif n3 == "say":
            l3 = f3.f_locals
            if "ie" in l3:                                 # Quadrangle merge
                D = (l3["je"] - l3["j"]) > (l3["ie"] - l3["i"])
            else:                                          # block classification -> block 0
                D = False
        else:
            raise RuntimeError("unexpected caller " + n3)
        if eps and rnd.random() < eps:
            D = not D
        # prec(x, y) == D  <=>  less returns (not D) if x.id < y.id else D
        return (not D) if x[1] < y[1] else D
    return less


def make_band(rec, band):
    """Consistent adaptive (Doob) adversary on top of a Recorder."""
    gf = sys._getframe

    def less(u, v):
        pu, pv = rec.path[u], rec.path[v]
        for a, b in zip(pu, pv):
            if a != b:
                return band[a] < band[b]
        if len(pu) != len(pv):
            raise RuntimeError("prefix paths compared")
        f2 = gf(2)
        if f2.f_code.co_name != "prec":
            raise RuntimeError("probe must be off for the band adversary")
        x, y = f2.f_locals["x"], f2.f_locals["y"]
        f3 = gf(3)
        n3 = f3.f_code.co_name
        if n3 == "lower_bound":
            D = False
        elif n3 == "msort":
            l3 = f3.f_locals
            D = (l3["hi"] - l3["j"]) > (l3["mid"] - l3["i"])
        else:
            raise RuntimeError("tie class compared in " + n3)
        return (not D) if x[1] < y[1] else D
    return less


def perm_ok(S, n):
    p = S.permutation()
    return len(p) == n and sorted(p) == list(range(n))


# --------------------------------------------------------------------- runners ---
def run_ctxfree(kind, n, seed, params):
    rnd = random.Random(seed * 7919 + n + 17 * int(params.get("PROBE", True)))
    keys = list(range(n))
    if kind.startswith("rand"):
        p = {"rand10": 0.1, "rand50": 0.5, "rand90": 0.9}[kind]
        less = lambda a, b: rnd.random() < p
    elif kind == "always_true":
        less = lambda a, b: True
    elif kind == "always_false":
        less = lambda a, b: False
    elif kind.startswith("nan"):
        f = {"nan10": 0.1, "nan50": 0.5, "nan100": 1.0}[kind]
        keys = [float("nan") if rnd.random() < f else rnd.random() for _ in range(n)]
        less = lambda a, b: a < b
    elif kind == "cyclic":
        less = lambda a, b: (a - b) % 3 == 1
    else:
        raise ValueError(kind)
    S = Saybrook(less, seed=seed, **params)
    t0 = time.time()
    S.sort(keys)
    return dict(kind=kind, n=n, seed=seed, params=params, C=S.cmp, perm_ok=perm_ok(S, n),
                msort_groups=S.stats["msort_groups"], max_group=S.stats["max_group"],
                secs=round(time.time() - t0, 2))


def run_greedy(n, seed, params):
    S = Saybrook(make_greedy(), seed=seed, **params)
    t0 = time.time()
    S.sort(list(range(n)))
    return dict(kind="greedy", n=n, seed=seed, params=params, C=S.cmp, perm_ok=perm_ok(S, n),
                msort_groups=S.stats["msort_groups"], max_group=S.stats["max_group"],
                secs=round(time.time() - t0, 2))


def run_epsgreedy(n, seed, eps, params):
    S = Saybrook(make_greedy(eps, random.Random(seed)), seed=seed, **params)
    S.sort(list(range(n)))
    return dict(kind="eps-greedy", n=n, seed=seed, eps=eps, params=params, C=S.cmp, perm_ok=perm_ok(S, n))


BANDS = {
    "band-desc": [13 - c for c in range(14)],   # Saybrook top band: every cohort lands in gap 0 of block 0
    "band-asc": list(range(14)),                # bands14 orientation: every cohort lands in the top gap
}


def run_band(name, n, seed, params, other_seeds=(), dump=None):
    params = dict(params); params["PROBE"] = False
    rec = Recorder(None, seed=seed, **params)
    rec.less_user = make_band(rec, BANDS[name])
    t0 = time.time()
    rec.sort(list(range(n)))
    C1 = rec.cmp
    order = rec.permutation()
    rank = [0] * n
    for r, i in enumerate(order):
        rank[i] = r
    # static replay, same seed: must make exactly the same comparisons (consistency proof)
    S2 = Saybrook(lambda a, b: a < b, seed=seed, **params)
    out = S2.sort(rank)
    replay_same = (S2.cmp == C1) and out == list(range(n))
    p_on = dict(params); p_on["PROBE"] = True
    S3 = Saybrook(lambda a, b: a < b, seed=seed, **p_on)
    S3.sort(rank)
    others = []
    for s in other_seeds:
        S4 = Saybrook(lambda a, b: a < b, seed=s, **p_on)
        S4.sort(rank)
        others.append(S4.cmp)
    if dump:
        with open(dump, "w") as f:
            f.write(" ".join(map(str, rank)))
    return dict(kind=name, n=n, seed=seed, params=params, C=C1, perm_ok=perm_ok(rec, n), C_static_replay=S2.cmp,
                replay_identical=replay_same, C_static_probe_on=S3.cmp,
                C_other_seeds_probe_on=others, msort_groups=rec.stats["msort_groups"],
                max_group=rec.stats["max_group"], secs=round(time.time() - t0, 2), dump=dump)


# ------------------------------------------------- size-only greedy recurrence ---
def make_W(K=14, N0=32, ALPHA=256, NBMAX=4096, GMAX=32):
    N0 = max(N0, K - 1)
    bits = lambda x: x.bit_length()

    @lru_cache(None)
    def rbi(G):          # leftmost-leaf binary insertion: sum_{i=1}^{G-1} bits(i)
        return sum(bits(i) for i in range(1, G))

    @lru_cache(None)
    def msmax(G):        # top-down merge sort, every merge a+b-1
        if G <= 1:
            return 0
        h = G // 2
        return msmax(h) + msmax(G - h) + G - 1

    def grp(G):
        if G < 2:
            return 0
        return rbi(G) if G <= GMAX else msmax(G)

    @lru_cache(None)
    def W(n):
        if n <= 1:
            return 0
        if n <= N0:
            return rbi(n)
        q, r = divmod(n, K)
        t = [q + (1 if c >= K - r else 0) for c in range(K)]
        s = t[0]
        nb = 1
        while nb * 2 <= NBMAX and (s + 1) // (nb * 2) >= ALPHA:
            nb *= 2
        lgnb = nb.bit_length() - 1
        a = ((s + 1) // nb - 1) if nb > 1 else s       # Saybrook slice of block 0
        cost = W(s) + lgnb * (n - s) * (1 if nb > 1 else 0)
        b = t[1]
        cost += W(b)
        if a > 0 and b > 0:
            cost += a + b - 1
        P = a + b
        for c in range(2, K):
            m = t[c]
            cost += m * bits(P) + grp(m)                  # LB over len=P to the leftmost leaf
            P += m
        return cost

    def Wtop(n, probe=True):
        if probe and n == 2:
            return 1                                       # probe accepts the pair as sorted
        return W(n) + ((n - 1) if (probe and n >= 2) else 0)
    return Wtop


# ------------------------------------------------------------------------ C++ ---
def cpp_bin():
    return compile_cpp(os.path.join(HERE, "det_wc_cpp.cpp"), os.path.join(SCRATCH, "det_wc_cpp"))


def cpp(args):
    out = subprocess.check_output([cpp_bin.path] + [str(a) for a in args]).split()
    C, n, perm, srt, stab = (int(z) for z in out)
    return dict(C=C, n=n, perm_ok=bool(perm), sorted_ok=bool(srt), stable_ok=bool(stab))


def ratio_row(d):
    n, C = d["n"], d["C"]
    d["C_over_nlogn"] = C / (n * math.log2(n))
    d["bound"] = bound_W(n)
    d["bound_ratio"] = 2 + 17 / math.log2(n)
    d["slack_per_n"] = (bound_W(n) - C) / n
    d["within_bound"] = C <= bound_W(n)
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--jobs", type=int, default=12)
    args = ap.parse_args()
    os.makedirs(SCRATCH, exist_ok=True)
    cpp_bin.path = cpp_bin()

    default = dict()
    stress = dict(ALPHA=1)            # many blocks: log2 nb = 12 classification comparisons/element
    sizes = [2, 3, 13, 32, 33, 100, 500, 1000, 5000, 7154, 10000, 30000, 100000, 300000]
    big = [1000000]
    if args.quick:
        sizes = [2, 33, 1000, 10000]; big = []
    seeds = [1, 2026, 12345678901234567]

    rows = []
    t_start = time.time()
    with ProcessPoolExecutor(args.jobs) as ex:
        futs = []
        for n in sizes:
            for seed in seeds:
                for kind in ["rand10", "rand50", "rand90", "always_true", "always_false",
                             "nan10", "nan50", "nan100", "cyclic"]:
                    futs.append(ex.submit(run_ctxfree, kind, n, seed, default))
                    futs.append(ex.submit(run_ctxfree, kind, n, seed, dict(PROBE=False)))
                futs.append(ex.submit(run_greedy, n, seed, default))
                if n >= 1000:
                    futs.append(ex.submit(run_greedy, n, seed, stress))
            if n >= 2:
                for name in BANDS:
                    for seed in seeds[:2]:
                        dump = os.path.join(SCRATCH, f"adv_{name}_{n}_{seed}.txt") if n >= 1000 else None
                        futs.append(ex.submit(run_band, name, n, seed, default,
                                              (7, 8, 9) if n >= 1000 else (), dump))
        for n in big:
            futs.append(ex.submit(run_greedy, n, 2026, default))
            futs.append(ex.submit(run_greedy, n, 2026, stress))
            for name in BANDS:
                futs.append(ex.submit(run_band, name, n, 2026, default, (7,),
                                      os.path.join(SCRATCH, f"adv_{name}_{n}_2026.txt")))
        eps_futs = []
        for n, reps in ((1000, 60), (10000, 20), (100000, 4)) if not args.quick else ((1000, 10),):
            for eps in (0.002, 0.02, 0.1, 0.3):
                for r in range(reps):
                    eps_futs.append(ex.submit(run_epsgreedy, n, 1000 + r, eps, default))
        for f in futs:
            rows.append(ratio_row(f.result()))
        eps_rows = [ratio_row(f.result()) for f in eps_futs]
    print("python runs: %d in %.1fs" % (len(rows) + len(eps_rows), time.time() - t_start))

    # size-only recurrence: validate against the greedy runs, then scan to 1e9
    Wd = make_W()
    Ws = make_W(ALPHA=1)
    rec_check = []
    for d in rows:
        if d["kind"] == "greedy":
            W = Ws if d["params"].get("ALPHA") == 1 else Wd
            rec_check.append(dict(n=d["n"], seed=d["seed"], alpha=d["params"].get("ALPHA", 256),
                                  C_run=d["C"], W_recurrence=W(d["n"]), equal=(d["C"] == W(d["n"]))))
    scan = []
    ns = sorted(set([int(round(10 ** (e / 40))) for e in range(8, 601)] + [2 ** k for k in range(1, 50)]
                    + [14 * 2 ** k for k in range(1, 46)] + [29360128, 29360142, 10 ** 9]))
    for n in ns:
        for tag, W in (("default", Wd), ("ALPHA=1", Ws)):
            C = W(n)
            scan.append(dict(n=n, config=tag, W=C, ratio=C / (n * math.log2(n)),
                             slack_per_n=(bound_W(n) - C) / n, gap_to_2nlogn_per_n=(C - 2 * n * math.log2(n)) / n))
    scan_summary = {}
    for tag in ("default", "ALPHA=1"):
        sc = [d for d in scan if d["config"] == tag]
        wr = max(sc, key=lambda d: d["ratio"]); ms = min(sc, key=lambda d: d["slack_per_n"])
        mg = max(sc, key=lambda d: d["gap_to_2nlogn_per_n"])
        tail = [d for d in sc if d["n"] >= 10 ** 12]
        scan_summary[tag] = dict(
            n_range=[sc[0]["n"], sc[-1]["n"]], points=len(sc),
            max_ratio=dict(n=wr["n"], ratio=round(wr["ratio"], 4), bound_ratio_at_n=round(2 + 17 / math.log2(wr["n"]), 4)),
            min_slack_per_n=dict(n=ms["n"], slack=round(ms["slack_per_n"], 3)),
            max_C_minus_2nlogn_over_n=dict(n=mg["n"], value=round(mg["gap_to_2nlogn_per_n"], 3)),
            C_minus_2nlogn_over_n_for_n_ge_1e12=[round(min(d["gap_to_2nlogn_per_n"] for d in tail), 3),
                                                 round(max(d["gap_to_2nlogn_per_n"] for d in tail), 3)])
    greedy_ref = {}
    for d in eps_rows:
        g = Wd(d["n"])
        e = greedy_ref.setdefault("n=%d eps=%g" % (d["n"], d["eps"]), dict(runs=0, greedy_C=g, max_C=0, n_exceeding_greedy=0))
        e["runs"] += 1; e["max_C"] = max(e["max_C"], d["C"]); e["n_exceeding_greedy"] += int(d["C"] > g)
        e["max_C_over_greedy"] = round(e["max_C"] / g, 4)

    # C++: replay static adversarial inputs, context-free inconsistent comparators, NaN, cyclic
    cpp_rows = []
    for d in rows:
        if d.get("dump"):
            r = cpp(["file", d["dump"], d["seed"], 0, 256, 4096])
            cpp_rows.append(dict(kind=d["kind"] + "-static", n=d["n"], seed=d["seed"], C_cpp=r["C"],
                                 C_py=d["C_static_replay"], identical=(r["C"] == d["C_static_replay"]),
                                 sorted_ok=r["sorted_ok"], stable_ok=r["stable_ok"]))
            r2 = cpp(["file", d["dump"], d["seed"], 1, 256, 4096])
            cpp_rows.append(dict(kind=d["kind"] + "-static-probe", n=d["n"], seed=d["seed"], C_cpp=r2["C"],
                                 C_py=d["C_static_probe_on"], identical=(r2["C"] == d["C_static_probe_on"]),
                                 sorted_ok=r2["sorted_ok"], stable_ok=r2["stable_ok"]))
    cpp_inc = []
    cpp_sizes = [1000, 100000, 1000000, 10000000] if not args.quick else [1000, 100000]
    for n in cpp_sizes:
        for seed in [1, 2026]:
            for pr in (1, 0):
                sfx = "" if pr else "-probeoff"
                for pm in [100, 500, 900]:
                    r = cpp(["rand", n, pm, seed, seed + 99, 256, 4096, pr]); r.update(kind=f"cpp-rand{pm//10}" + sfx, seed=seed)
                    cpp_inc.append(ratio_row(r))
                for pm in [100, 500, 1000]:
                    r = cpp(["nan", n, pm, seed, 256, 4096, pr]); r.update(kind=f"cpp-nan{pm//10}" + sfx, seed=seed)
                    cpp_inc.append(ratio_row(r))
                r = cpp(["cyc", n, seed, 256, 4096, pr]); r.update(kind="cpp-cyclic" + sfx, seed=seed)
                cpp_inc.append(ratio_row(r))
                r = cpp(["rand", n, 500, seed, seed + 7, 1, 4096, pr]); r.update(kind="cpp-rand50-ALPHA1" + sfx, seed=seed)
                cpp_inc.append(ratio_row(r))

    allrows = rows + eps_rows + cpp_inc
    worst = max(allrows, key=lambda d: d["C_over_nlogn"])
    worst_big = max((d for d in allrows if d["n"] >= 1000), key=lambda d: d["C_over_nlogn"])
    viol = [d for d in allrows if not d["within_bound"]]
    by_kind = {}
    for d in allrows:
        pr = d.get("params", {})
        k = d["kind"] + ("" if not pr.get("ALPHA") else "-ALPHA%d" % pr["ALPHA"]) + ("-probeoff" if pr.get("PROBE") is False else "")
        e = by_kind.setdefault(k, dict(max_ratio=0, at_n=None, runs=0))
        e["runs"] += 1
        if d["C_over_nlogn"] > e["max_ratio"]:
            e["max_ratio"] = round(d["C_over_nlogn"], 4); e["at_n"] = d["n"]
        if d["n"] >= 1000:
            e["min_slack_per_n_ge_1000"] = round(min(e.get("min_slack_per_n_ge_1000", 1e9), d["slack_per_n"]), 3)

    per_n_greedy = {}
    for d in rows:
        if d["kind"] in ("greedy", "band-desc", "band-asc"):
            key = "%s%s n=%d" % (d["kind"], "-ALPHA1" if d["params"].get("ALPHA") == 1 else "", d["n"])
            per_n_greedy.setdefault(key, dict(C_over_n=round(d["C"] / d["n"], 3),
                                              C_over_nlogn=round(d["C_over_nlogn"], 4),
                                              bound_over_n=round(bound_W(d["n"]) / d["n"], 3),
                                              C_minus_2nlogn_over_n=round((d["C"] - 2 * d["n"] * math.log2(d["n"])) / d["n"], 3)))

    band_rows = [dict(kind=d["kind"], n=d["n"], seed=d["seed"], C_over_n=round(d["C"] / d["n"], 3),
                      replay_identical=d["replay_identical"],
                      C_static_probe_on_over_n=round(d["C_static_probe_on"] / d["n"], 3),
                      C_same_input_other_seeds_over_n=[round(c / d["n"], 3) for c in d["C_other_seeds_probe_on"]])
                 for d in rows if d["kind"].startswith("band")]
    summary = dict(
        claim="C(n) <= 2 n log2 n + 17 n for every seed, every input, every comparator (Theorem W)",
        n_python_runs=len(rows), n_cpp_runs=len(cpp_inc) + len(cpp_rows),
        violations=len(viol), violation_examples=viol[:5],
        all_outputs_are_permutations=all(d["perm_ok"] for d in allrows),
        max_C_over_nlogn_all=dict(value=round(worst["C_over_nlogn"], 4), kind=worst["kind"], n=worst["n"]),
        max_C_over_nlogn_n_ge_1000=dict(value=round(worst_big["C_over_nlogn"], 4), kind=worst_big["kind"],
                                        n=worst_big["n"], bound_ratio_at_n=round(2 + 17 / math.log2(worst_big["n"]), 4)),
        by_adversary=by_kind,
        strongest_adversaries_by_n=per_n_greedy,
        band_adversary_consistency=band_rows,
        recurrence_matches_greedy_runs=all(r["equal"] for r in rec_check),
        recurrence_check=rec_check,
        eps_greedy_local_search=greedy_ref,
        eps_greedy_all_perm_ok=all(d["perm_ok"] for d in eps_rows),
        recurrence_scan=dict(
            summary=scan_summary,
            samples=[dict(n=d["n"], config=d["config"], ratio=round(d["ratio"], 4), slack_per_n=round(d["slack_per_n"], 3),
                          C_minus_2nlogn_over_n=round(d["gap_to_2nlogn_per_n"], 3))
                     for d in scan if d["n"] in (1000, 10 ** 4, 10 ** 5, 10 ** 6, 10 ** 7, 29360128, 10 ** 8, 10 ** 9, 10 ** 12, 10 ** 15)]),
        cpp_static_replay=cpp_rows,
        cpp_static_replay_all_identical=all(r["identical"] for r in cpp_rows),
        cpp_inconsistent=[dict(kind=d["kind"], n=d["n"], seed=d["seed"], C_over_nlogn=round(d["C_over_nlogn"], 4),
                               perm_ok=d["perm_ok"], within_bound=d["within_bound"]) for d in cpp_inc],
    )
    update_results("1_worst_case_bound", summary)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("recurrence_check", "cpp_static_replay", "cpp_inconsistent", "band_adversary_consistency")}, indent=1)[:6000])
    for b in band_rows:
        print(b)


if __name__ == "__main__":
    main()
