# Doob ablation: random deal vs deterministic deals (probe off).
import math, random, sys, time
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from saybrook import Saybrook, lf
from inv import gen

class Kt:
    __slots__ = ('v',)
    cnt = 0
    def __init__(s, v): s.v = v
    def __lt__(s, o): Kt.cnt += 1; return s.v < o.v
def tim(keys): Kt.cnt = 0; sorted([Kt(x) for x in keys]); return Kt.cnt

n = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
rnd = random.Random(9)
fams = ['random', 'sorted', 'reversed', 'organ', 'bands14', 'sawtooth', 'prefixlow']
for name in fams:
    if name == 'prefixlow':   # first n/14 positions hold the smallest keys, rest random: adversary for prefix deal
        k = n // 14
        keys = list(range(k)) + [k + rnd.random() * n for _ in range(n - k)]
    else:
        keys = gen(name, n, rnd)
    row = []
    for deal in ['random', 'roundrobin', 'prefix']:
        S = Saybrook(lambda a, b: a < b, seed=3, PROBE=False, DEAL=deal)
        t0 = time.time()
        out = S.sort(keys)
        assert out == sorted(keys)
        row.append('%s=%.2f(ms%d,%.1fs)' % (deal, S.cmp / n, S.stats['msort_groups'], time.time() - t0))
    print('%-9s tim=%.2f  ' % (name, tim(keys) / n) + '  '.join(row))
print('n lg n - 1.4427n = %.2f' % (math.log2(n) - 1.4427))
