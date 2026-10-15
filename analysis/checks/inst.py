"""Instrumented subclass of the Python reference (saybrook.py is NOT modified).

Inst records, for every ADMIT round: recursion depth, base, list size P, cohort size m,
lo0, every member's gap (relative to lo0, computed by a separate bisect on (key, id)
tuples, which is exactly the order PREC decides -- it does not touch the comparison
counter), the round's search cost (the exact LB leaf depth of each member's gap, computed
by replaying the STL lower_bound loop on integers), and the round's total comparisons
(measured by the reference's own counter around super().admit). Group (room-draw) cost =
total - search. It also records the comparisons used by the depth-2 child calls
(Saybrook founding and Branford) of the top-level call.
"""
from bisect import bisect_left

import numpy as np

from saybrook import Saybrook


def lb_cost(length, targets):
    """Comparisons made by the STL lower_bound loop over `length` elements when the answer
    is targets[k] (0..length), vectorized."""
    t = np.asarray(targets, dtype=np.int64)
    first = np.zeros_like(t)
    ln = np.full_like(t, length)
    cost = np.zeros_like(t)
    while True:
        act = ln > 0
        if not act.any():
            break
        half = ln >> 1
        right = act & (first + half < t)
        cost += act
        first = np.where(right, first + half + 1, first)
        ln = np.where(act, np.where(right, ln - half - 1, half), 0)
    assert (first == t).all()
    return cost


class Inst(Saybrook):
    def __init__(self, *a, verify=False, **kw):
        super().__init__(*a, **kw)
        self.depth = 0
        self.rounds = []     # (depth, base, P, m, lo0, gaps_rel, search_cost, total_cost)
        self.children = []   # (depth, lo, hi, cost) for depth <= 2
        self.verify = verify

    def say(self, lo, hi, top):
        self.depth += 1
        c0 = self.cmp
        try:
            super().say(lo, hi, top)
        finally:
            d = self.depth
            self.depth -= 1
        if d <= 2:
            self.children.append((d, lo, hi, self.cmp - c0))

    def admit(self, base, P, m, lo0):
        A = self.A
        L = A[base + lo0: base + P]
        g = np.fromiter((bisect_left(L, A[base + P + k]) for k in range(m)), dtype=np.int64, count=m)
        search = int(lb_cost(P - lo0, g).sum())
        if self.verify:   # replay the reference's own search on the frozen list, then restore the counter
            c0 = self.cmp
            gg = [self.lower_bound(A, base + lo0, base + P, A[base + P + k]) - base - lo0 for k in range(m)]
            assert self.cmp - c0 == search and gg == g.tolist(), "instrumentation mismatch"
            self.cmp = c0
        c0 = self.cmp
        super().admit(base, P, m, lo0)
        self.rounds.append((self.depth, base, P, m, lo0, g, search, self.cmp - c0))
