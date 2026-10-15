# Ablation (computed from the exact flat recurrence): merging Branford vs admitting it as a round,
# and merging a third college as well.   python3 analysis/ablation_branford.py
import sys, math
from functools import lru_cache
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from exact import I, Mg, R, lf, make
sys.setrecursionlimit(100000)
def variant(nmerge, K=14, N0=32, GMAX=32):
    # colleges 1..nmerge-1 ... generalize: first `nmerge` colleges are sorted recursively and merged one by one
    @lru_cache(None)
    def C(n):
        if n <= 1: return 0.0
        if n <= N0: return I(n)
        q, r = divmod(n, K)
        t = [q + (1 if c >= K - r else 0) for c in range(K)]
        cost = C(t[0]); P = t[0]
        for c in range(1, K):
            if c < nmerge:
                cost += C(t[c]) + Mg(P, t[c])
            else:
                cost += R(P, t[c], GMAX)
            P += t[c]
        return cost
    return C
base = make()
for name, C in [("Branford admitted (nmerge=1)", variant(1)), ("default (nmerge=2)", variant(2)), ("also merge college 2 (nmerge=3)", variant(3))]:
    print(name, ' '.join('%d:%.4f' % (n, (C(n) - lf(n)) / n) for n in [10**4, 10**5, 10**6, 10**7]))
print("check exact.make", ' '.join('%d:%.4f' % (n, (base(n) - lf(n)) / n) for n in [10**4, 10**5, 10**6, 10**7]))
