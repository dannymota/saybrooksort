"""
Saybrook sort -- reference implementation (Python).

A stable Las Vegas comparison sort modeled on Yale's residential college
system, in which every incoming student is randomly assigned to one of 14
colleges so that each college is a "microcosm" of the class.

    1. Assignment Day   deal the elements uniformly at random, with exact quotas,
                        into K = 14 colleges (i.i.d. labels + balancing transfers).
    2. Founding         sort Saybrook (college 0) recursively -- Saybrook is named
                        for the town where Yale was founded -- and freeze it as
                        the skeleton of the output.
    3. Blocks           cut the key range at Saybrook quantiles (cache blocking).
    4. Per block:
       a. Branford      sort Branford (college 1) recursively and merge it 1:1 with
                        the Saybrook slice (the two colleges were carved out of
                        the same Memorial Quadrangle).
       b. Admission     admit colleges 2..13 one round at a time: every member
                        binary-searches the frozen list, waits in the "Old Campus"
                        buffer grouped by destination gap, ties inside a gap are
                        settled by randomized binary insertion (room draw), and a
                        comparison-free backward interleave moves everyone in.

Every comparison is one call to less(); ties are broken by original index, so
the result is stable. The comparison count has the same distribution for every
input of a given length (random assignment makes every college an exchangeable
random sample of ranks).

This file follows `design/spec.md` (v1.0) exactly: for the same seed and
parameters the C++ header `saybrook.hpp` makes the same comparisons (the same
multiset of less() calls, hence the same count), the same RNG draws and the same
output permutation (checked by tests/xcheck.py). The C++ version interleaves
eight independent binary searches, so the *order* of its less() calls differs,
which matters only for a stateful comparator.
"""

from __future__ import annotations

import math
import os

__all__ = ["saybrook_sort", "Saybrook", "Rng", "COLLEGES", "lf"]

M64 = (1 << 64) - 1

# College index -> name. Index order = founding order (1933 colleges first).
COLLEGES = [
    "Saybrook", "Branford", "Davenport", "Grace Hopper", "Jonathan Edwards",
    "Pierson", "Trumbull", "Berkeley", "Timothy Dwight", "Silliman",
    "Ezra Stiles", "Morse", "Benjamin Franklin", "Pauli Murray",
]


class Rng:
    """xoshiro256** seeded by SplitMix64; bounded() is Lemire's unbiased method."""

    def __init__(self, seed):
        z = seed & M64
        s = []
        for _ in range(4):
            z = (z + 0x9E3779B97F4A7C15) & M64
            x = z
            x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & M64
            x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & M64
            s.append(x ^ (x >> 31))
        self.s = s
        self.draws = 0

    def next64(self):
        s = self.s
        r = (((s[1] * 5) & M64) << 7 | ((s[1] * 5) & M64) >> 57) & M64
        r = (r * 9) & M64
        t = (s[1] << 17) & M64
        s[2] ^= s[0]; s[3] ^= s[1]; s[1] ^= s[2]; s[0] ^= s[3]
        s[2] ^= t
        s[3] = ((s[3] << 45) | (s[3] >> 19)) & M64
        self.draws += 1
        return r

    def bounded(self, m):
        """Uniform integer in [0, m), m >= 1."""
        x = self.next64(); p = x * m; l = p & M64
        if l < m:
            t = ((1 << 64) - m) % m
            while l < t:
                x = self.next64(); p = x * m; l = p & M64
        return p >> 64


class Saybrook:
    """One sorting run. `less(a, b)` is a strict weak order on keys.

    Parameters (see design/spec.md):
      K      number of colleges (3..16), default 14
      N0     base-case size (forced >= K-1), default 32
      ALPHA  minimum Saybrook members per block, default 256
      NBMAX  maximum number of blocks (power of two), default 4096
      GMAX   largest collision group settled by binary insertion, default 32
      PROBE  top-level O(n) check for sorted / strictly-decreasing input
      DEAL   'random' (default) or the deterministic ablations 'roundrobin', 'prefix'
    seed     64-bit PRNG seed; None (default) draws one from os.urandom. The expected-cost
             guarantees hold for inputs chosen without knowledge of the seed.
    """

    def __init__(self, less, seed=None, K=14, N0=32, ALPHA=256, NBMAX=4096, GMAX=32,
                 PROBE=True, DEAL="random"):
        if not 3 <= K <= 16:
            raise ValueError("K must be in 3..16")
        if ALPHA < 1:
            raise ValueError("ALPHA must be >= 1")
        if not 1 <= NBMAX <= 65536:
            raise ValueError("NBMAX must be in 1..65536")
        if DEAL not in ("random", "roundrobin", "prefix"):
            raise ValueError("DEAL must be 'random', 'roundrobin' or 'prefix'")
        self.less_user = less
        self.K = K; self.N0 = max(N0, K - 1)
        self.ALPHA = ALPHA; self.NBMAX = NBMAX; self.GMAX = GMAX
        self.PROBE = PROBE; self.DEAL = DEAL
        if seed is None:  # fresh entropy: an adversary cannot precompute the deal
            seed = int.from_bytes(os.urandom(8), "little")
        self.seed = seed
        self.rng = Rng(seed)
        self.cmp = 0
        self.moves = 0
        self.stats = {"msort_groups": 0, "max_group": 0, "transfers": 0}

    def less(self, a, b):
        self.cmp += 1
        return self.less_user(a, b)

    def prec(self, x, y):
        """x before y in (key, id) order -- exactly one call to less()."""
        if x[1] < y[1]:
            return not self.less(y[0], x[0])
        return self.less(x[0], y[0])

    # ------------------------------------------------------------ public ---
    def sort(self, keys):
        n = len(keys)
        self.A = [(keys[i], i) for i in range(n)]
        self.B = [None] * n
        self.say(0, n, True)
        return [x[0] for x in self.A]

    def permutation(self):
        """Original indices in sorted order (valid after sort())."""
        return [x[1] for x in self.A]

    # ----------------------------------------------------------- helpers ---
    def shuffle(self, arr, lo, hi):
        for i in range(hi - lo - 1, 0, -1):
            j = self.rng.bounded(i + 1)
            arr[lo + i], arr[lo + j] = arr[lo + j], arr[lo + i]

    def lower_bound(self, arr, first, last, x):
        """STL lower_bound form (mandatory: its decision tree is two-level)."""
        ln = last - first
        while ln > 0:
            half = ln >> 1
            if self.prec(arr[first + half], x):
                first += half + 1; ln -= half + 1
            else:
                ln = half
        return first

    def rbi(self, arr, lo, hi):
        """Randomized binary insertion: shuffle, then binary insertion."""
        self.shuffle(arr, lo, hi)
        for i in range(lo + 1, hi):
            x = arr[i]
            p = self.lower_bound(arr, lo, i, x)
            if p < i:
                arr[p + 1:i + 1] = arr[p:i]; self.moves += i - p
                arr[p] = x

    def msort(self, arr, scr, lo, hi):
        """Top-down merge sort of arr[lo:hi] using scr[lo:hi] as scratch."""
        n = hi - lo
        if n <= 1:
            return
        mid = lo + n // 2
        self.msort(arr, scr, lo, mid); self.msort(arr, scr, mid, hi)
        i, j, w = lo, mid, lo
        while i < mid and j < hi:
            if self.prec(arr[j], arr[i]): scr[w] = arr[j]; j += 1
            else: scr[w] = arr[i]; i += 1
            w += 1
        while i < mid: scr[w] = arr[i]; i += 1; w += 1
        while j < hi: scr[w] = arr[j]; j += 1; w += 1
        arr[lo:hi] = scr[lo:hi]

    # ------------------------------------------- Phase 1: Assignment Day ---
    def deal(self, n):
        """Uniformly random balanced labeling of n positions with K colleges."""
        K = self.K
        q, r = divmod(n, K)
        t = [q + (1 if c >= K - r else 0) for c in range(K)]
        if self.DEAL == "roundrobin":          # ablation: deterministic deal
            return [K - 1 - (i % K) for i in range(n)], t
        if self.DEAL == "prefix":              # ablation: contiguous deal
            lab = []
            for c in range(K): lab.extend([c] * t[c])
            return lab, t
        lab = [0] * n
        i = 0
        while i < n:                           # i.i.d. labels from 4-bit nibbles (rejection of v >= K)
            x = self.rng.next64()
            for k in range(16):
                v = (x >> (4 * k)) & 15
                if v < K:
                    lab[i] = v; i += 1
                    if i == n: break
        N = [0] * K
        for v in lab: N[v] += 1
        # BALANCE ("transfers keep every college's total the same"): pick a uniformly random
        # position; a member of an over-full college transfers to the lowest-indexed under-full
        # college. Position-symmetric => the result is uniform over balanced labelings.
        excess = sum(max(0, N[c] - t[c]) for c in range(K))
        d = 0
        while excess > 0:
            p = self.rng.bounded(n)
            c = lab[p]
            if N[c] > t[c]:
                while N[d] >= t[d]: d += 1
                lab[p] = d; N[c] -= 1; N[d] += 1; excess -= 1
                self.stats["transfers"] += 1
        return lab, t

    # --------------------------------------------------- main recursion ---
    def say(self, lo, hi, top):
        A, B, K = self.A, self.B, self.K
        n = hi - lo
        if n <= 1:
            return
        # Phase 0: probe (top level only): already non-decreasing, or strictly decreasing
        if top and self.PROBE:
            if self.less(A[lo + 1][0], A[lo][0]):
                i = 1
                while i + 1 < n and self.less(A[lo + i + 1][0], A[lo + i][0]): i += 1
                if i == n - 1:
                    A[lo:hi] = A[lo:hi][::-1]; return
            else:
                i = 1
                while i + 1 < n and not self.less(A[lo + i + 1][0], A[lo + i][0]): i += 1
                if i == n - 1:
                    return
        if n <= self.N0:
            self.rbi(A, lo, hi); return
        # Phase 1: deal + stable scatter by college, copy back
        lab, t = self.deal(n)
        off = [0] * K
        acc = 0
        for c in range(K): off[c] = acc; acc += t[c]
        o = off[:]
        for i in range(n):
            c = lab[i]; B[lo + o[c]] = A[lo + i]; o[c] += 1
        A[lo:hi] = B[lo:hi]; self.moves += 2 * n
        s = t[0]
        # Phase 2: founding -- Saybrook sorted recursively
        self.say(lo, lo + s, False)
        # Phase 3: blocks cut at Saybrook quantiles
        nb = 1
        while nb * 2 <= self.NBMAX and (s + 1) // (nb * 2) >= self.ALPHA: nb *= 2
        r = [0] + [(h * (s + 1)) // nb - 1 for h in range(1, nb)] + [s]
        lg = nb.bit_length() - 1
        tree = [None] * nb
        if nb > 1:
            idx = [1]
            def build(k):
                if k < nb:
                    build(2 * k); tree[k] = A[lo + r[idx[0]]]; idx[0] += 1; build(2 * k + 1)
            build(1)
        blk = [0] * n
        h = 0
        for p in range(s):
            while h + 1 < nb and r[h + 1] <= p: h += 1
            blk[p] = h
        if nb > 1:
            for i in range(s, n):
                x = A[lo + i]; j = 1
                for _ in range(lg):
                    j = 2 * j + (1 if self.prec(tree[j], x) else 0)
                blk[i] = j - nb
        col = [0] * n
        for c in range(K):
            for p in range(off[c], off[c] + t[c]): col[p] = c
        cnt = [[0] * K for _ in range(nb)]
        for i in range(n): cnt[blk[i]][col[i]] += 1
        start = [[0] * K for _ in range(nb)]
        bstart = [0] * (nb + 1)
        acc = 0
        for hh in range(nb):
            bstart[hh] = acc
            for c in range(K): start[hh][c] = acc; acc += cnt[hh][c]
        bstart[nb] = acc
        for i in range(n):
            hh, c = blk[i], col[i]
            B[lo + start[hh][c]] = A[lo + i]; start[hh][c] += 1
        A[lo:hi] = B[lo:hi]; self.moves += 2 * n
        # Phase 4: per block -- Branford, Quadrangle merge, admission rounds
        for hh in range(nb):
            base = lo + bstart[hh]
            a = cnt[hh][0]; b = cnt[hh][1]
            self.say(base + a, base + a + b, False)
            i, j, w = base, base + a, base
            ie, je = base + a, base + a + b
            if hh >= 1 and a > 0:              # the block's splitter is its minimum: no comparison
                B[w] = A[i]; i += 1; w += 1
            while i < ie and j < je:
                if self.prec(A[j], A[i]): B[w] = A[j]; j += 1
                else: B[w] = A[i]; i += 1
                w += 1
            while i < ie: B[w] = A[i]; i += 1; w += 1
            while j < je: B[w] = A[j]; j += 1; w += 1
            A[base:base + a + b] = B[base:base + a + b]; self.moves += 2 * (a + b)
            P = a + b
            lo0 = 1 if hh >= 1 else 0
            for c in range(2, K):
                m = cnt[hh][c]
                if m:
                    self.admit(base, P, m, lo0); P += m

    def admit(self, base, P, m, lo0):
        """Admit the cohort A[base+P, base+P+m) into the sorted list A[base, base+P)."""
        A, B = self.A, self.B
        cb = base + P
        # 1. search: every member binary-searches the frozen list
        gaps = [self.lower_bound(A, base + lo0, base + P, A[cb + k]) - base for k in range(m)]
        # 2. stage on Old Campus: stable counting sort by destination gap
        cnt = [0] * (P + 2)
        for g in gaps: cnt[g + 1] += 1
        for g in range(1, P + 2): cnt[g] += cnt[g - 1]
        gB = [0] * m
        for k in range(m):
            g = gaps[k]; pos = cnt[g]; cnt[g] += 1
            B[cb + pos] = A[cb + k]; gB[pos] = g
        self.moves += m
        # 3. room draw: settle members that share a gap
        k = 0
        while k < m:
            j = k + 1
            while j < m and gB[j] == gB[k]: j += 1
            G = j - k
            if G > self.stats["max_group"]: self.stats["max_group"] = G
            if G >= 2:
                if G <= self.GMAX:
                    self.rbi(B, cb + k, cb + j)
                else:
                    self.stats["msort_groups"] += 1
                    self.shuffle(B, cb + k, cb + j)
                    self.msort(B, A, cb + k, cb + j)
            k = j
        # 4. move-in: backward interleave, zero comparisons
        i = P - 1; k = m - 1; w = P + m - 1
        while k >= 0:
            g = gB[k]
            while i >= g:
                A[base + w] = A[base + i]; w -= 1; i -= 1
            A[base + w] = B[cb + k]; w -= 1; k -= 1
        self.moves += P + m


def saybrook_sort(seq, key=None, less=None, reverse=False, seed=None, **params):
    """Return a new stably sorted list (like sorted()).

    key     -- optional key function
    less    -- optional strict-weak-order predicate on keys (default: <)
    reverse -- sort descending (still stable: equal keys keep input order)
    seed    -- PRNG seed (default: fresh OS entropy); the output never depends on it,
               only the cost does. Pass an integer for reproducible comparison counts.
    params  -- K, N0, ALPHA, NBMAX, GMAX, PROBE (see Saybrook)
    """
    seq = list(seq)
    keys = [key(x) for x in seq] if key is not None else seq
    lt = less if less is not None else (lambda a, b: a < b)
    if reverse:
        base_lt = lt
        lt = lambda a, b: base_lt(b, a)
    s = Saybrook(lt, seed=seed, **params)
    s.sort(keys)
    return [seq[i] for i in s.permutation()]


def lf(n):
    """log2(n!)"""
    return math.lgamma(n + 1) / math.log(2)


if __name__ == "__main__":
    import random, sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    rnd = random.Random(1)
    keys = [rnd.random() for _ in range(n)]
    S = Saybrook(lambda a, b: a < b, seed=7)
    out = S.sort(keys)
    assert out == sorted(keys)
    print(f"n={n}  C/n={S.cmp / n:.4f}  (C - log2 n!)/n={(S.cmp - lf(n)) / n:.4f}  "
          f"(C - n log2 n)/n={(S.cmp - n * math.log2(n)) / n:.4f}  stats={S.stats}  moves/n={S.moves / n:.2f}")
