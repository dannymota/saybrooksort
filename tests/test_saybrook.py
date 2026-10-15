"""Core test suite for the Python reference (run: python3 tests/test_saybrook.py)."""
import itertools
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from saybrook import Saybrook, saybrook_sort, lf  # noqa: E402
from inputs import FAMILIES  # noqa: E402

SMALL = dict(K=3, N0=2, ALPHA=1, NBMAX=4, GMAX=2)          # exercises every phase at tiny n
SMALL14 = dict(K=14, N0=13, ALPHA=1, NBMAX=8, GMAX=2)
CONFIGS = [{}, SMALL, SMALL14, dict(K=5, N0=4, ALPHA=2, NBMAX=16, GMAX=3),
           dict(K=16, N0=15, ALPHA=1, NBMAX=32, GMAX=4, PROBE=False)]


def check_stable(keys, **params):
    S = Saybrook(lambda a, b: a < b, **params)
    out = S.sort(keys)
    assert out == sorted(keys), (keys, params)
    perm = S.permutation()
    assert perm == sorted(range(len(keys)), key=lambda i: keys[i]), (keys, params)
    return S


def test_exhaustive_permutations():
    cnt = 0
    for cfg in (SMALL, SMALL14, dict(K=4, N0=3, ALPHA=1, NBMAX=2, GMAX=1)):
        for n in range(0, 8):
            for p in itertools.permutations(range(n)):
                for seed in (1, 2):
                    check_stable(list(p), seed=seed, **cfg); cnt += 1
    return cnt


def test_exhaustive_multisets():
    cnt = 0
    for cfg in (SMALL, SMALL14):
        for n in range(0, 8):
            for p in itertools.product(range(3), repeat=n):
                check_stable(list(p), seed=n, **cfg); cnt += 1
    return cnt


def test_families_all_configs():
    cnt = 0
    for name, gen in FAMILIES.items():
        for n in [2, 3, 13, 14, 15, 31, 32, 33, 100, 449, 1000, 4097]:
            keys = gen(n, seed=n)
            for cfg in CONFIGS:
                check_stable(keys, seed=7, **cfg); cnt += 1
    return cnt


def test_large_random():
    cnt = 0
    for n in [20000, 100000]:
        for kind in ["float", "dup16", "strings"]:
            rnd = random.Random(n)
            if kind == "float": keys = [rnd.random() for _ in range(n)]
            elif kind == "dup16": keys = [rnd.randrange(16) for _ in range(n)]
            else: keys = ["%x" % rnd.randrange(1 << 20) for _ in range(n)]
            check_stable(keys, seed=n); cnt += 1
    return cnt


def test_public_api():
    rnd = random.Random(3)
    recs = [(rnd.randrange(50), i, "x%d" % i) for i in range(3000)]
    assert saybrook_sort(recs, key=lambda r: r[0]) == sorted(recs, key=lambda r: r[0])
    assert saybrook_sort(recs, key=lambda r: r[0], reverse=True) == sorted(recs, key=lambda r: r[0], reverse=True)
    words = ["%d" % rnd.randrange(10**6) for _ in range(2000)]
    assert saybrook_sort(words, less=lambda a, b: len(a) < len(b)) == sorted(words, key=len)
    assert saybrook_sort([]) == [] and saybrook_sort([5]) == [5]
    assert saybrook_sort((3, 1, 2)) == [1, 2, 3]
    # output never depends on the seed
    keys = [rnd.randrange(100) for _ in range(5000)]
    outs = {tuple(saybrook_sort(list(zip(keys, range(5000))), key=lambda t: t[0], seed=s)) for s in range(5)}
    assert len(outs) == 1
    return 6


def test_comparison_accounting():
    """C/n near log2(n!)/n + 0.1 on random input; deterministic worst-case bound on every family."""
    cnt = 0
    for n in [5000, 50000]:
        for name, gen in FAMILIES.items():
            keys = gen(n, seed=1)
            for seed in (11, 12):
                S = check_stable(keys, seed=seed, PROBE=False)
                assert S.cmp <= 2 * n * math.log2(n) + 17 * n, (name, n, S.cmp)
                assert S.cmp >= lf(n) - 1e-6 * n if len(set(keys)) == n else True
                cnt += 1
    rnd = random.Random(9)
    keys = [rnd.random() for _ in range(50000)]
    S = check_stable(keys, seed=5, PROBE=False)
    kappa = (S.cmp - lf(50000)) / 50000
    assert 0.06 < kappa < 0.16, kappa
    return cnt + 1


def test_input_invariance_spot():
    """Same comparison count distribution on every input: with a fixed seed, the count is identical
    across inputs that induce the same rank order (relabeling-invariance), and close in mean otherwise."""
    n = 3000
    rnd = random.Random(4)
    perm = list(range(n)); rnd.shuffle(perm)
    a = [perm[i] for i in range(n)]
    b = [math.exp(perm[i] / 300.0) for i in range(n)]          # same rank order, different values
    for seed in range(5):
        sa = check_stable(a, seed=seed, PROBE=False).cmp
        sb = check_stable(b, seed=seed, PROBE=False).cmp
        assert sa == sb
    means = []
    for name in ["random", "sorted", "reversed", "all_equal", "few_unique", "organ_pipe"]:
        keys = FAMILIES[name](n, seed=2)
        cs = [check_stable(keys, seed=100 + s, PROBE=False).cmp for s in range(30)]
        means.append(sum(cs) / len(cs))
    spread = (max(means) - min(means)) / n
    assert spread < 0.1, means   # sd of the mean is ~sqrt(1.5n/30)/n ~ 0.004
    return 11


def test_probe():
    for n in [2, 10, 1000]:
        S = check_stable(list(range(n)), seed=1); assert S.cmp == n - 1
        S = check_stable(list(range(n, 0, -1)), seed=1); assert S.cmp == n - 1
        S = check_stable([1] * n, seed=1); assert S.cmp == n - 1
    return 9


def test_inconsistent_comparator_terminates():
    """A random (non-transitive) comparator must not hang or lose elements."""
    rnd = random.Random(8)
    cnt = 0
    for n in [10, 100, 2000]:
        for cfg in CONFIGS:
            keys = list(range(n))
            S = Saybrook(lambda a, b: rnd.random() < 0.5, seed=3, **cfg)
            out = S.sort(keys)
            assert sorted(out) == keys
            assert S.cmp <= 2 * n * math.log2(n) + 17 * n + 64
            cnt += 1
    return cnt


def test_deterministic_deals_still_correct():
    cnt = 0
    for deal in ["roundrobin", "prefix"]:
        for name, gen in FAMILIES.items():
            keys = gen(3000, seed=5)
            check_stable(keys, seed=1, DEAL=deal); cnt += 1
    return cnt


if __name__ == "__main__":
    import time
    total = 0
    for t in [test_exhaustive_permutations, test_exhaustive_multisets, test_families_all_configs, test_large_random,
              test_public_api, test_comparison_accounting, test_input_invariance_spot, test_probe,
              test_inconsistent_comparator_terminates, test_deterministic_deals_still_correct]:
        t0 = time.time(); c = t(); total += c
        print(f"PASS {t.__name__}: {c} cases ({time.time() - t0:.1f}s)")
    print(f"ALL PASSED: {total} cases")
