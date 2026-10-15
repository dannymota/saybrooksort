"""Comparison counts: Saybrook sort vs CPython's list.sort (TimSort with the Powersort merge policy)
and stable merge sort with binary-insertion leaves (32 / 128).

    python3 bench/py_compare.py [n ...]   -> analysis/results/py_compare.csv
"""
import csv
import math
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from saybrook import Saybrook, lf  # noqa: E402
from inputs import FAMILIES  # noqa: E402


class Counted:
    __slots__ = ("v",)
    n = 0

    def __init__(self, v): self.v = v

    def __lt__(self, o):
        Counted.n += 1
        return self.v < o.v


def timsort_cmp(keys):
    Counted.n = 0
    sorted(Counted(k) for k in keys)
    return Counted.n


def msbi_cmp(keys, leaf):
    """Stable top-down merge sort with binary-insertion leaves of size <= leaf; returns comparisons."""
    cnt = [0]
    a = list(keys)

    def lt(x, y):
        cnt[0] += 1
        return x < y

    def rec(lo, hi):
        n = hi - lo
        if n <= leaf:
            for i in range(lo + 1, hi):
                x = a[i]; l, ln = lo, i - lo
                while ln > 0:
                    h = ln >> 1
                    if lt(x, a[l + h]): ln = h
                    else: l += h + 1; ln -= h + 1
                a[l + 1:i + 1] = a[l:i]; a[l] = x
            return
        mid = lo + n // 2
        rec(lo, mid); rec(mid, hi)
        out = []; i, j = lo, mid
        while i < mid and j < hi:
            if lt(a[j], a[i]): out.append(a[j]); j += 1
            else: out.append(a[i]); i += 1
        out.extend(a[i:mid]); out.extend(a[j:hi]); a[lo:hi] = out

    rec(0, len(a))
    assert a == sorted(keys)
    return cnt[0]


def saybrook_cmp(keys, seed, **kw):
    S = Saybrook(lambda a, b: a < b, seed=seed, **kw)
    out = S.sort(keys)
    assert out == sorted(keys)
    return S.cmp


def main(sizes):
    out = os.path.join(ROOT, "analysis", "results", "py_compare.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    rows = []
    for n in sizes:
        seeds = 5 if n <= 100000 else 2
        for fam, gen in FAMILIES.items():
            keys = gen(n, seed=1)
            t = timsort_cmp(keys)
            m32, m128 = msbi_cmp(keys, 32), msbi_cmp(keys, 128)
            s = [saybrook_cmp(keys, 1000 + i) for i in range(seeds)]
            row = dict(n=n, family=fam, log2_factorial_per_n=lf(n) / n, timsort_per_n=t / n,
                       msbi32_per_n=m32 / n, msbi128_per_n=m128 / n,
                       saybrook_per_n=statistics.mean(s) / n, saybrook_sd=statistics.pstdev(s) if len(s) > 1 else 0.0,
                       ratio=statistics.mean(s) / t if t else float("nan"))
            rows.append(row)
            print(f"{n:>8} {fam:<15} TimSort {t / n:8.3f}  MSBI32 {m32 / n:8.3f}  MSBI128 {m128 / n:8.3f}  "
                  f"Saybrook {row['saybrook_per_n']:8.3f}  log2(n!)/n {row['log2_factorial_per_n']:.3f}", flush=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print("wrote", out)


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or [1000, 10000, 100000])
