"""Input families shared by the tests and benchmarks (deterministic given seed)."""

import math
import random


def _rng(seed):
    return random.Random(seed)


def random_perm(n, seed=0):
    a = list(range(n)); _rng(seed).shuffle(a); return a

def random_dups(n, seed=0):          # ~n/8 distinct keys
    r = _rng(seed); m = max(1, n // 8); return [r.randrange(m) for _ in range(n)]

def few_unique(n, seed=0):           # 16 distinct keys
    r = _rng(seed); return [r.randrange(16) for _ in range(n)]

def all_equal(n, seed=0):
    return [7] * n

def sorted_asc(n, seed=0):
    return list(range(n))

def sorted_desc(n, seed=0):
    return list(range(n, 0, -1))

def nearly_sorted(n, seed=0):        # 1% random swaps
    r = _rng(seed); a = list(range(n))
    for _ in range(max(1, n // 100) if n else 0):
        i, j = r.randrange(n), r.randrange(n); a[i], a[j] = a[j], a[i]
    return a

def sorted_random_tail(n, seed=0):   # sorted prefix + 1% random appended
    if n == 0: return []
    r = _rng(seed); k = max(1, n // 100)
    return list(range(n - k)) + [r.randrange(n) for _ in range(k)]

def organ_pipe(n, seed=0):
    h = n // 2; return list(range(h)) + list(range(n - h, 0, -1))

def sawtooth(n, seed=0):             # ~sqrt(n) ascending runs
    w = max(1, int(math.isqrt(n))); return [i % w for i in range(n)]

def random_runs(n, seed=0):          # concatenated ascending runs of random length ~ U[1, 2*sqrt n]
    r = _rng(seed); a = list(range(n)); r.shuffle(a); out = []; i = 0
    while i < n:
        L = r.randint(1, 2 * max(1, int(math.isqrt(n)))); out.extend(sorted(a[i:i + L])); i += L
    return out

def interleaved_streams(n, seed=0, k=8):  # k sorted streams interleaved at random
    r = _rng(seed); vals = random_perm(n, seed + 1)
    streams = [sorted(vals[i::k]) for i in range(k)]
    idx = [0] * k; out = []
    live = [s for s in range(k) if streams[s]]
    while live:
        s = r.choice(live); out.append(streams[s][idx[s]]); idx[s] += 1
        if idx[s] == len(streams[s]): live.remove(s)
    return out

def outward(n, seed=0):              # each element is a new prefix min or max
    if n == 0: return []
    r = _rng(seed); lo = hi = 0; out = [0]
    for _ in range(n - 1):
        if r.random() < 0.5: hi += r.randint(1, 3); out.append(hi)
        else: lo -= r.randint(1, 3); out.append(lo)
    return out

def block_shuffled(n, seed=0):       # sorted blocks of size sqrt(n), blocks shuffled
    w = max(1, int(math.isqrt(n))); blocks = [list(range(i, min(n, i + w))) for i in range(0, n, w)]
    _rng(seed).shuffle(blocks); return [x for b in blocks for x in b]


FAMILIES = {
    "random": random_perm, "random_dups": random_dups, "few_unique": few_unique,
    "all_equal": all_equal, "sorted": sorted_asc, "reversed": sorted_desc,
    "nearly_sorted": nearly_sorted, "sorted+tail": sorted_random_tail,
    "organ_pipe": organ_pipe, "sawtooth": sawtooth, "random_runs": random_runs,
    "interleaved8": interleaved_streams, "outward": outward, "block_shuffled": block_shuffled,
}
