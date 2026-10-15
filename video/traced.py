"""
Instrumented run of the *reference* Saybrook sort for the video.

The algorithm code is not duplicated: `TracedSaybrook` subclasses
`saybrook.Saybrook` and only swaps its two arrays for `TracedList`s (which log
every read/write, slices included) and wraps a few methods to emit comparison
highlights, college colours and phase captions. `run()` checks that the traced
run makes exactly the same comparisons and RNG draws as an untraced run.
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from saybrook import Saybrook, COLLEGES  # noqa: E402

# Bright, distinguishable on black; Saybrook gets its own blue (its colours are blue and gold).
COLLEGE_RGB = [
    (40, 110, 255),   # Saybrook
    (235, 70, 70),    # Branford
    (255, 160, 30),   # Davenport
    (150, 220, 60),   # Grace Hopper
    (180, 90, 255),   # Jonathan Edwards
    (0, 200, 200),    # Pierson
    (255, 105, 180),  # Trumbull
    (120, 170, 255),  # Berkeley
    (255, 225, 60),   # Timothy Dwight
    (60, 210, 120),   # Silliman
    (255, 120, 90),   # Ezra Stiles
    (170, 140, 255),  # Morse
    (90, 230, 230),   # Benjamin Franklin
    (230, 150, 255),  # Pauli Murray
]


class TracedList(list):
    """A list that logs element reads and writes as (op, arr, index[, value]) events."""

    def __init__(self, data, tag, events, owner):
        super().__init__(data)
        self.tag = tag; self.ev = events; self.owner = owner

    def __getitem__(self, i):
        if isinstance(i, slice):
            idx = range(*i.indices(len(self)))
            out = [list.__getitem__(self, j) for j in idx]
            for j, v in zip(idx, out):
                self.ev.append(("get", self.tag, j))
                if v is not None: self.owner.last_pos[v[1]] = (self.tag, j)
            return out
        v = list.__getitem__(self, i)
        j = i if i >= 0 else len(self) + i
        self.ev.append(("get", self.tag, j))
        if v is not None: self.owner.last_pos[v[1]] = (self.tag, j)
        return v

    def __setitem__(self, i, v):
        if isinstance(i, slice):
            idx = range(*i.indices(len(self)))
            vals = list(v)
            assert len(vals) == len(idx)
            for j, x in zip(idx, vals):
                list.__setitem__(self, j, x)
                self.ev.append(("set", self.tag, j, None if x is None else x[0]))
                if x is not None: self.owner.last_pos[x[1]] = (self.tag, j)
            return
        list.__setitem__(self, i, v)
        j = i if i >= 0 else len(self) + i
        self.ev.append(("set", self.tag, j, None if v is None else v[0]))
        if v is not None: self.owner.last_pos[v[1]] = (self.tag, j)

    def raw(self, i):
        return list.__getitem__(self, i)


class TracedSaybrook(Saybrook):
    """Same algorithm as Saybrook; emits video events. Keys must be distinct (the video uses 1..n)."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.events = []
        self.last_pos = {}
        self.key_to_id = {}
        self.frames = []              # stack of dicts describing active say() calls
        self.college_of = {}          # (depth, id) -> college index

    # -------------------------------------------------- arrays & compares ---
    def sort(self, keys):
        n = len(keys)
        assert len(set(keys)) == n, "video tracer needs distinct keys"
        self.key_to_id = {k: i for i, k in enumerate(keys)}
        self.A = TracedList([(keys[i], i) for i in range(n)], "A", self.events, self)
        self.B = TracedList([None] * n, "B", self.events, self)
        for i in range(n): self.last_pos[i] = ("A", i)
        self.say(0, n, True)
        return [x[0] for x in list.__iter__(self.A)]

    def less(self, a, b):
        pa = self.last_pos[self.key_to_id[a]]
        pb = self.last_pos[self.key_to_id[b]]
        self.events.append(("cmp", pa, pb))
        return super().less(a, b)

    # ------------------------------------------------------- phase hooks ---
    def _caption(self, text):
        self.events.append(("phase", text))

    def _color_range(self, lo, hi, rgb):
        for p in range(lo, hi):
            x = self.A.raw(p)
            self.events.append(("vmark", x[0], rgb))

    def _nb_for(self, s):
        nb = 1
        while nb * 2 <= self.NBMAX and (s + 1) // (nb * 2) >= self.ALPHA: nb *= 2
        return nb

    def _prefix(self, upto=None):
        """Caption path for frames[1:upto] (e.g. 'Founding > ' or 'Block 2/4 Branford > ')."""
        fr = self.frames if upto is None else self.frames[:upto]
        out = ""
        for k in range(1, len(fr)):
            f, parent = fr[k], fr[k - 1]
            if f["role"] == "founding":
                out += "Founding > "
            else:
                nb = parent.get("nb", 1)
                out += (f"Block {parent['block'] + 1}/{nb} Branford > " if nb > 1 else "Branford > ")
        return out

    def _blk(self, f):
        nb = f.get("nb", 1)
        return f"Block {f['block'] + 1}/{nb} - " if nb > 1 else ""

    def say(self, lo, hi, top):
        n = hi - lo
        role = "top"
        parent = self.frames[-1] if self.frames else None
        if parent is not None:
            parent["children"] += 1
            role = "founding" if parent["children"] == 1 else "branford"
            if role == "branford":
                parent["block"] += 1
        frame = {"lo": lo, "hi": hi, "depth": len(self.frames) + 1, "children": 0, "block": -1,
                 "role": role, "nb": 1}
        if role == "branford" and n > 1:
            self._caption(self._prefix() + self._blk(parent) + f"Branford ({n}) sorted"
                          + (" by randomized binary insertion" if n <= self.N0 else ""))
        self.frames.append(frame)
        if n > 1:
            pre = self._prefix()
            if role == "top":
                self._caption(f"Assignment Day: {n} students dealt at random into 14 colleges")
            elif n > self.N0:
                who = "Saybrook" if role == "founding" else "Branford"
                self._caption(pre + f"{who}'s own assignment day: {n} students into 14 colleges")
            elif role == "founding":
                self._caption(pre + f"Saybrook ({n}) sorted by randomized binary insertion")
        super().say(lo, hi, top)
        self.frames.pop()
        if n > 1:
            self._color_range(lo, hi, None)          # settled: the sorted range turns white
        if parent is not None and role == "founding" and n >= 1:
            parent["nb"] = self._nb_for(n)
            if parent["nb"] > 1:
                self._caption(self._prefix() + f"Saybrook quantiles split the key range into {parent['nb']} blocks;"
                              " every student finds its block")
        if parent is not None and role == "branford":
            self._caption(self._prefix() + self._blk(parent) + "Quadrangle merge: Saybrook slice + Branford")
        if role == "top":
            self._caption("Commencement")

    def deal(self, n):
        lab, t = super().deal(n)
        lo = self.frames[-1]["lo"]
        depth = self.frames[-1]["depth"]
        for i in range(n):
            x = self.A.raw(lo + i)
            self.college_of[(depth, x[1])] = lab[i]
            self.events.append(("vmark", x[0], COLLEGE_RGB[lab[i]]))
        return lab, t

    def admit(self, base, P, m, lo0):
        fr = self.frames[-1]
        first = self.A.raw(base + P)
        c = self.college_of.get((fr["depth"], first[1]), 2)
        self._caption(self._prefix() + self._blk(fr) + f"admission round {c - 1}/12: {COLLEGES[c]} ({m}) moves in")
        super().admit(base, P, m, lo0)
        self._color_range(base, base + P + m, None)


def run(n=512, seed=2026, params=None, input_seed=7):
    """Return (initial_values, shuffle_events, events, info) for the video."""
    import random
    params = dict(K=14, N0=32, ALPHA=8, NBMAX=8, GMAX=32, PROBE=True) if params is None else params
    rng = random.Random(input_seed)
    arr = list(range(1, n + 1))
    shuffle_events = []
    for i in range(n - 1, 0, -1):
        j = rng.randint(0, i)
        arr[i], arr[j] = arr[j], arr[i]
        shuffle_events.append(("swap", i, j))
    T = TracedSaybrook(lambda a, b: a < b, seed=seed, **params)
    out = T.sort(list(arr))
    R = Saybrook(lambda a, b: a < b, seed=seed, **params)
    ref = R.sort(list(arr))
    assert out == ref == sorted(arr)
    assert T.cmp == R.cmp, (T.cmp, R.cmp)
    assert T.rng.draws == R.rng.draws
    info = {"n": n, "comparisons": T.cmp, "rng_draws": T.rng.draws, "events": len(T.events), "params": params}
    return arr, shuffle_events, T.events, info


if __name__ == "__main__":
    arr, sh, ev, info = run()
    from collections import Counter
    print(info)
    print(Counter(e[0] for e in ev))
    print([e[1] for e in ev if e[0] == "phase"][:40])
