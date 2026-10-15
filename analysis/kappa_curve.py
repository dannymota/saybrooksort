"""Comparison counts vs n on random permutations (5 inputs per n) for the comparisons figure.
    python3 analysis/kappa_curve.py  ->  analysis/results/kappa_curve.csv
"""
import csv, math, os, random, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "build", "kappa_driver")
subprocess.check_call(["clang++", "-std=c++17", "-O2", os.path.join(ROOT, "analysis", "kappa_driver.cpp"), "-o", BIN])


class Counted:
    __slots__ = ("v",); n = 0
    def __init__(self, v): self.v = v
    def __lt__(self, o): Counted.n += 1; return self.v < o.v


rows = []
for n in [1000, 3000, 10000, 30000, 100000, 300000, 1000000]:
    for r in range(5):
        keys = list(range(n)); random.Random(1000 * n + r).shuffle(keys)
        Counted.n = 0; sorted(Counted(x) for x in keys); rows.append((n, r, "timsort", Counted.n))
        out = subprocess.run([BIN, "10"], input=f"{n} " + " ".join(map(str, keys)), capture_output=True, text=True, check=True).stdout
        for line in out.split():
            alg, c = line.split(","); rows.append((n, r, alg, float(c)))
    print(n, flush=True)
with open(os.path.join(ROOT, "analysis", "results", "kappa_curve.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["n", "input", "algorithm", "comparisons"]); w.writerows(rows)
