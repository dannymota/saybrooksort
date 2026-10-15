# Input-invariance + exact-recurrence check (probe off), flat and blocked configurations.
import math, random, sys, statistics
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from saybrook import Saybrook, lf
from exact import make

def gen(name, n, rnd):
    if name == 'random': return [rnd.random() for _ in range(n)]
    if name == 'sorted': return list(range(n))
    if name == 'reversed': return list(range(n, 0, -1))
    if name == 'allequal': return [0] * n
    if name == 'dup2': return [rnd.randrange(2) for _ in range(n)]
    if name == 'organ': h = n // 2; return list(range(h)) + list(range(n - h, 0, -1))
    if name == 'bands14': return [(13 - (i % 14)) * n + i for i in range(n)]   # adversary for round-robin deal
    if name == 'sawtooth': return [i % 1000 for i in range(n)]

n = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
seeds = int(sys.argv[2]) if len(sys.argv) > 2 else 12
nbmax = int(sys.argv[3]) if len(sys.argv) > 3 else 4096
C = make()
print('exact flat kappa=%.4f  C/n=%.4f' % ((C(n) - lf(n)) / n, C(n) / n))
rnd = random.Random(5)
for name in ['random', 'sorted', 'reversed', 'allequal', 'dup2', 'organ', 'bands14', 'sawtooth']:
    keys = gen(name, n, rnd)
    vals = []
    for sd in range(seeds):
        S = Saybrook(lambda a, b: a < b, seed=1000 + sd, PROBE=False, NBMAX=nbmax)
        out = S.sort(keys)
        ref = sorted(range(n), key=lambda i: keys[i])
        assert [x[1] for x in S.A] == ref, name
        vals.append(S.cmp / n)
    print('%-9s mean C/n=%.4f  sd(C)=%.1f  kappa=%.4f' % (name, statistics.mean(vals), statistics.pstdev(vals) * n,
                                                  statistics.mean(vals) - lf(n) / n))
