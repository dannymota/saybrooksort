# Exact expected comparisons of flat Saybrook sort (NBMAX=1, probe off), per the final spec.
import math, sys
from functools import lru_cache
sys.setrecursionlimit(100000)

def beta(M):  # mean cost of STL lower_bound over M equiprobable outcomes
    d = M.bit_length() - 1
    return d + 2 * (M - (1 << d)) / M

@lru_cache(None)
def I(G):     # randomized binary insertion of G items
    return sum(beta(i) for i in range(2, G + 1))

def Mg(a, b):
    if a == 0 or b == 0: return 0.0
    return a + b - a / (b + 1) - b / (a + 1)

@lru_cache(None)
def MS(G):    # top-down mergesort, random order
    if G <= 1: return 0.0
    h = G // 2
    return MS(h) + MS(G - h) + Mg(h, G - h)

def lf(n): return math.lgamma(n + 1) / math.log(2)
def lC(a, b): return lf(a) - lf(b) - lf(a - b)

def R(P, m, GMAX):
    if m == 0: return 0.0
    if P == 0:
        return I(m) if m <= GMAX else MS(m)
    cost = m * beta(P + 1)
    tot = 0.0
    for c in range(2, m + 1):
        lp = lC(P + m - c - 1, P - 1) - lC(P + m, P)
        p = 2.0 ** lp
        tot += p * (I(c) if c <= GMAX else MS(c))
        if p < 1e-18: break
    return cost + (P + 1) * tot

def make(K=14, N0=32, GMAX=32):
    N0 = max(N0, K - 1)
    @lru_cache(None)
    def C(n):
        if n <= 1: return 0.0
        if n <= N0: return I(n)
        q, r = divmod(n, K)
        t = [q + (1 if c >= K - r else 0) for c in range(K)]
        cost = C(t[0]) + C(t[1]) + Mg(t[0], t[1])
        P = t[0] + t[1]
        for c in range(2, K):
            cost += R(P, t[c], GMAX); P += t[c]
        return cost
    return C

if __name__ == '__main__':
    for N0 in [13, 16, 32, 64]:
        C = make(N0=N0)
        row = []
        for n in [1000, 10000, 20000, 100000, 1000000, 10000000]:
            c = C(n)
            row.append('%d:%.4f' % (n, (c - lf(n)) / n))
        print('N0=%d kappa' % N0, ' '.join(row))
    C = make()
    for n in [10**3, 10**4, 10**5, 10**6, 10**7]:
        c = C(n)
        print('n=%d C/n=%.4f  (C - n lg n)/n=%.4f  kappa=%.4f' % (n, c / n, (c - n * math.log2(n)) / n, (c - lf(n)) / n))
