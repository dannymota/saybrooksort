"""Shared helpers for the DETERMINISTIC-claim checks (analysis/checks/det_*).

Nothing here changes the algorithm: the Saybrook subclasses below only *observe*
(they call the parent method and record what it returned), so the comparison and
RNG sequences are exactly those of saybrook.py.
Results go to analysis/results/deterministic.json (one top-level section per script).
"""
import fcntl
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for _p in (ROOT, os.path.join(ROOT, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from saybrook import Saybrook, lf  # noqa: E402

RESULTS = os.path.join(ROOT, "analysis", "results", "deterministic.json")
SCRATCH = os.environ.get("SB_SCRATCH") or os.path.join(ROOT, "build", "det_checks_scratch")
os.makedirs(SCRATCH, exist_ok=True)


def bound_W(n):
    """Theorem W: 2 n log2 n + 17 n."""
    return 2 * n * math.log2(n) + 17 * n


def update_results(section, payload):
    """Locked read-modify-write of one top-level section of deterministic.json."""
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    with open(RESULTS + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        data = {}
        if os.path.exists(RESULTS):
            with open(RESULTS) as f:
                data = json.load(f)
        data[section] = payload
        data = {k: data[k] for k in sorted(data)}
        tmp = RESULTS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, RESULTS)
        fcntl.flock(lk, fcntl.LOCK_UN)


class Recorder(Saybrook):
    """Records, for every item id, the list of college labels it received at each
    recursion level ("band path"). Behaviour-identical to Saybrook."""

    def sort(self, keys):
        self.path = [[] for _ in range(len(keys))]
        self._lo = []
        return super().sort(keys)

    def say(self, lo, hi, top):
        self._lo.append(lo)
        try:
            super().say(lo, hi, top)
        finally:
            self._lo.pop()

    def deal(self, n):
        lab, t = super().deal(n)
        lo = self._lo[-1]
        A = self.A
        for i in range(n):
            self.path[A[lo + i][1]].append(lab[i])
        return lab, t


class CountList(list):
    """list that counts element writes (item assignment and slice assignment)."""
    __slots__ = ("ctr",)

    def __setitem__(self, k, v):
        if isinstance(k, slice):
            self.ctr[0] += len(range(*k.indices(len(self))))
        else:
            self.ctr[0] += 1
        list.__setitem__(self, k, v)


class WriteCounter(Saybrook):
    """Same algorithm; A and B are CountLists so every element write into A or B is
    counted (deal/block scatters, copy-backs, merges, RBI shifts, MSORT incl. its
    copy-back, shuffles' swaps, staging, move-in). Mirrors Saybrook.sort exactly."""

    def sort(self, keys):
        n = len(keys)
        self.writes = [0]
        A = CountList((keys[i], i) for i in range(n)); A.ctr = self.writes
        B = CountList([None] * n); B.ctr = self.writes
        self.A, self.B = A, B
        self.say(0, n, True)
        return [x[0] for x in self.A]


def compile_cpp(src, out, extra=()):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = ["clang++", "-std=c++17", "-O2", "-I", ROOT, src, "-o", out] + list(extra)
    subprocess.check_call(cmd)
    return out
