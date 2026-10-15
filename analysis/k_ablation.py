"""K-ablation (computed): exact flat expected comparisons for K in {4, 8, 12, 14, 16}, and measured
element moves per element (Python reference, n = 100,000, one seed).
    python3 analysis/k_ablation.py  ->  analysis/results/k_ablation.json"""
import json, math, os, random, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, ROOT)
from exact import make
from saybrook import Saybrook, lf

out = {}
for K in [4, 8, 12, 14, 16]:
    C = make(K=K)
    kap = [(C(n) - lf(n)) / n for n in (10**5, 3 * 10**5, 10**6, 3 * 10**6, 10**7)]
    keys = list(range(100000)); random.Random(1).shuffle(keys)
    S = Saybrook(lambda a, b: a < b, seed=7, K=K, PROBE=False)
    assert S.sort(keys) == sorted(keys)
    out[K] = {"kappa_mean_1e5_1e7": statistics.mean(kap), "moves_per_n_1e5": S.moves / 100000}
    print(K, out[K])
json.dump(out, open(os.path.join(ROOT, "analysis", "results", "k_ablation.json"), "w"), indent=1)
