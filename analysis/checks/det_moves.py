"""Check (2): O(n log n) worst-case time / data movement; ~14.5n expected moves.

Measured on the Python reference (operation counts, no wall clock):
  C       comparisons
  moves   saybrook.py's own `moves` counter (scatters, copy-backs, merge, staging, move-in,
          RBI shifts -- excludes MSORT and shuffle writes)
  writes  every element write into A or B (CountList instrumentation: includes MSORT,
          its copy-back, and shuffle swaps)
  draws   64-bit RNG draws
Scenarios
  random          random permutation, default (random deal)
  greedy          inconsistent context-aware adversary (every cohort one huge group -> MSORT)
  band-desc       consistent seed-aware Doob adversary (static input replayed with its seed)
  prefix/sorted   deterministic contiguous deal, sorted input, PROBE off (Doob ablation)
  rr/bands14      deterministic round-robin deal, bands14 input, PROBE off
  *-noGMAX        the same two ablations with GMAX = infinity (spec: Theta(n^2) moves)
"""
import json
import math
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from det_common import Saybrook, Recorder, WriteCounter, update_results
import det_worst_case as WC

sys.setrecursionlimit(10000)
INF = 10 ** 18


def bands14(n):
    return [(13 - (i % 14)) * n + i for i in range(n)]


def band_desc_input(n, seed):
    rec = Recorder(None, seed=seed, PROBE=False)
    rec.less_user = WC.make_band(rec, WC.BANDS["band-desc"])
    rec.sort(list(range(n)))
    rank = [0] * n
    for r, i in enumerate(rec.permutation()):
        rank[i] = r
    return rank


def one(scen, n, seed=2026):
    lt = lambda a, b: a < b
    params = {}
    if scen == "random":
        keys = list(range(n)); random.Random(n).shuffle(keys)
    elif scen == "greedy":
        keys = list(range(n)); lt = WC.make_greedy()
    elif scen == "band-desc":
        keys = band_desc_input(n, seed); params = dict(PROBE=False)
    elif scen.startswith("prefix/sorted"):
        keys = list(range(n)); params = dict(DEAL="prefix", PROBE=False)
    elif scen.startswith("rr/bands14"):
        keys = bands14(n); params = dict(DEAL="roundrobin", PROBE=False)
    else:
        raise ValueError(scen)
    if scen.endswith("-noGMAX"):
        params["GMAX"] = INF
    S = WriteCounter(lt, seed=seed, **params)
    t0 = time.time()
    out = S.sort(keys)
    ok = sorted(S.permutation()) == list(range(n))
    if scen not in ("greedy",):
        ok = ok and out == sorted(keys)
    L = n * math.log2(n)
    return dict(scenario=scen, n=n, C=S.cmp, moves=S.moves, writes=S.writes[0], draws=S.rng.draws,
                C_per_n=S.cmp / n, moves_per_n=S.moves / n, writes_per_n=S.writes[0] / n,
                writes_per_nlogn=S.writes[0] / L, draws_per_n=S.rng.draws / n,
                msort_groups=S.stats["msort_groups"], max_group=S.stats["max_group"], ok=ok,
                secs=round(time.time() - t0, 2))


def slope(rows, key):
    xs = [math.log(r["n"]) for r in rows]; ys = [math.log(max(r[key], 1)) for r in rows]
    mx = sum(xs) / len(xs); my = sum(ys) / len(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)


def main():
    ns = [1000, 3000, 10000, 30000, 100000, 300000, 1000000]
    jobs = []
    for n in ns:
        jobs.append(("random", n))
        if n <= 300000:
            for sc in ("greedy", "band-desc", "prefix/sorted", "rr/bands14"):
                jobs.append((sc, n))
    for n in (2500, 5000, 10000, 20000, 40000):
        jobs.append(("prefix/sorted-noGMAX", n)); jobs.append(("rr/bands14-noGMAX", n))
    with ProcessPoolExecutor(6) as ex:
        res = list(ex.map(one, *zip(*jobs)))
    by = {}
    for r in res:
        by.setdefault(r["scenario"], []).append(r)
    summary = {}
    for sc, rows in by.items():
        rows.sort(key=lambda r: r["n"])
        summary[sc] = dict(
            all_ok=all(r["ok"] for r in rows),
            loglog_slope_writes=round(slope(rows, "writes"), 4),
            loglog_slope_moves=round(slope(rows, "moves"), 4),
            loglog_slope_C=round(slope(rows, "C"), 4),
            max_writes_per_nlogn=round(max(r["writes_per_nlogn"] for r in rows), 4),
            rows=[{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items() if k != "scenario"} for r in rows])
    # quadratic check for GMAX = inf: moves/n should grow linearly in n
    quad = {}
    for sc in ("prefix/sorted-noGMAX", "rr/bands14-noGMAX"):
        rows = by[sc]
        quad[sc] = dict(moves_per_n={r["n"]: round(r["moves_per_n"], 1) for r in rows},
                        moves_over_n2={r["n"]: round(r["moves"] / r["n"] ** 2, 5) for r in rows},
                        loglog_slope_moves=round(slope(rows, "moves"), 3))
    rnd = by["random"]
    payload = dict(
        claims=["Time O(n log n) deterministic worst case for all comparison and data-movement work",
                "Expected moves ~14.5n total (measured 14.46-14.52n)",
                "Worst-case moves O(n log n), only through MSORT of oversize groups",
                "Without the GMAX cap a deterministic deal gives Theta(n^2) moves: 167n at n=1e4, 632n at n=4e4",
                "RNG: about 0.28 64-bit draws per element"],
        random_moves_per_n={r["n"]: round(r["moves_per_n"], 3) for r in rnd},
        random_writes_per_n={r["n"]: round(r["writes_per_n"], 3) for r in rnd},
        random_draws_per_n={r["n"]: round(r["draws_per_n"], 4) for r in rnd},
        scenarios=summary,
        gmax_infinite=quad,
    )
    update_results("2_time_and_moves", payload)
    for sc, s in summary.items():
        print(sc, {k: v for k, v in s.items() if k != "rows"})
        for r in s["rows"]:
            print("   n=%-8d C/n=%7.3f moves/n=%8.3f writes/n=%8.3f writes/nlogn=%6.3f draws/n=%.4f msortG=%d maxG=%d ok=%s %ss" % (
                r["n"], r["C_per_n"], r["moves_per_n"], r["writes_per_n"], r["writes_per_nlogn"], r["draws_per_n"],
                r["msort_groups"], r["max_group"], r["ok"], r["secs"]))
    print(json.dumps(quad, indent=1))


if __name__ == "__main__":
    main()
