"""
Matryoshka sort -- a stable, adaptive comparison sort built on nested
double-ended piles.

Phase 1 (distribution)
    Scan the input once. Every pile is a sorted deque that only ever grows
    at its two ends: an element may join a pile if it is a new minimum
    (prepend) or a new maximum (append) of that pile.

    Greedy rule: put x on the OUTERMOST pile whose half-open interval
    [lo, hi) does not contain x; if x lies inside every pile, open a new
    innermost pile.

    Invariant (the "Matryoshka invariant"): the piles' intervals are nested,
        lo[0] <= lo[1] <= ... <= lo[k-1]  and  hi[0] >= hi[1] >= ... >= hi[k-1].
    Hence "x is inside pile i" is monotone in i (true for a prefix of piles),
    so the target pile is found by ONE binary search over two flat arrays --
    no trees, no heaps.

Phase 2 (merge)
    Each pile is a sorted run. Runs are merged adjacently (pile order) with
    the Powersort merge policy, which is near-optimal for run lengths and
    keeps the sort stable.

Complexity: O(n log k) comparisons, k = number of piles, where
    1 <= k <= min(LIS, LDS) for distinct keys (proved in README).
k == 1 for any "outward" input (each element is a new min or max of the
prefix), e.g. sorted, reversed, and zig-zags that expand from the middle.
"""

from __future__ import annotations


# ---------------------------------------------------------------- phase 1 ---

def distribute(a, key=None):
    """Return the list of piles (each a sorted list) in nesting order."""
    kf = key if key is not None else (lambda v: v)
    lo_keys = []      # lo_keys[i] = key of current min of pile i  (non-decreasing in i)
    hi_keys = []      # hi_keys[i] = key of current max of pile i  (non-increasing in i)
    left = []         # left[i]  = prepended elements, in push order (descending)
    right = []        # right[i] = appended elements, in push order (ascending)

    for x in a:
        kx = kf(x)
        # Binary search for the first pile that does NOT contain kx,
        # where "contains" means lo <= kx < hi (half-open => stability).
        l, r = 0, len(lo_keys)
        while l < r:
            m = (l + r) >> 1
            if lo_keys[m] <= kx and kx < hi_keys[m]:
                l = m + 1          # inside pile m -> answer is deeper
            else:
                r = m
        i = l
        if i == len(lo_keys):      # inside every pile: new innermost doll
            lo_keys.append(kx)
            hi_keys.append(kx)
            left.append([])
            right.append([x])
        elif not (kx < hi_keys[i]):  # kx >= hi: new max -> append
            hi_keys[i] = kx
            right[i].append(x)
        else:                       # kx < lo: new min -> prepend
            lo_keys[i] = kx
            left[i].append(x)

    return [l_[::-1] + r_ for l_, r_ in zip(left, right)]


# ---------------------------------------------------------------- phase 2 ---

def _merge(a, b, kf):
    """Stable merge: on ties, elements of `a` (the earlier run) come first."""
    out = []
    i = j = 0
    na, nb = len(a), len(b)
    while i < na and j < nb:
        if kf(b[j]) < kf(a[i]):
            out.append(b[j]); j += 1
        else:
            out.append(a[i]); i += 1
    out.extend(a[i:]); out.extend(b[j:])
    return out


def _node_power(n, s1, n1, n2):
    """Powersort node power for adjacent runs [s1, s1+n1) and [s1+n1, s1+n1+n2)."""
    a2 = 2 * s1 + n1          # 2 * midpoint of run 1
    b2 = 2 * (s1 + n1) + n2   # 2 * midpoint of run 2
    p = 0
    while True:               # find first bit where a2/(2n) and b2/(2n) differ
        p += 1
        a2 *= 2; b2 *= 2
        if a2 // (2 * n) != b2 // (2 * n):
            return p
        a2 %= 2 * n; b2 %= 2 * n


def merge_runs(runs, kf):
    """Merge adjacent sorted runs with the Powersort policy (stable)."""
    runs = [r for r in runs if r]
    if not runs:
        return []
    n = sum(map(len, runs))
    stack = []                # entries: (start, run, power)
    start = 0
    cur = runs[0]
    cur_start = 0
    for nxt in runs[1:]:
        p = _node_power(n, cur_start, len(cur), len(nxt))
        while stack and stack[-1][2] > p:
            s, r, _ = stack.pop()
            cur = _merge(r, cur, kf)
            cur_start = s
        stack.append((cur_start, cur, p))
        cur_start = cur_start + len(cur)
        cur = nxt
    while stack:
        s, r, _ = stack.pop()
        cur = _merge(r, cur, kf)
    return cur


def matryoshka_sort(a, key=None):
    kf = key if key is not None else (lambda v: v)
    return merge_runs(distribute(a, key), kf)


def pile_count(a):
    return len(distribute(a))


if __name__ == "__main__":
    import random
    xs = [random.randint(0, 50) for _ in range(30)]
    print(xs)
    print(distribute(xs))
    print(matryoshka_sort(xs))
    assert matryoshka_sort(xs) == sorted(xs)
