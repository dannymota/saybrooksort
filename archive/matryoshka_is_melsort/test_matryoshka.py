import itertools
import random
from bisect import bisect_left, bisect_right

from matryoshka import distribute, matryoshka_sort


def lis_len(a, strict=True):
    tails = []
    for x in a:
        i = (bisect_left if strict else bisect_right)(tails, x)
        if i == len(tails):
            tails.append(x)
        else:
            tails[i] = x
    return len(tails)


def lds_len(a, strict=True):
    return lis_len([-x for x in a], strict)


def check_invariant(a):
    """Re-run phase 1 step by step and assert the nesting invariant after every insert."""
    piles = []  # (lo, hi)
    for x in a:
        i = 0
        while i < len(piles) and piles[i][0] <= x < piles[i][1]:
            i += 1
        if i == len(piles):
            piles.append([x, x])
        elif x >= piles[i][1]:
            piles[i][1] = x
        else:
            piles[i][0] = x
        for j in range(1, len(piles)):
            assert piles[j - 1][0] <= piles[j][0] and piles[j][1] <= piles[j - 1][1], (a, piles)


def gen_inputs(rng):
    for n in list(range(0, 9)) + [10, 17, 31, 64, 100, 257, 1000]:
        for _ in range(30 if n < 100 else 5):
            yield [rng.random() for _ in range(n)]
            yield [rng.randint(0, 3) for _ in range(n)]          # heavy duplicates
            yield [rng.randint(0, n) for _ in range(n)]
            yield sorted(rng.randint(0, 9) for _ in range(n))
            yield sorted((rng.randint(0, 9) for _ in range(n)), reverse=True)


def test_sorts_correctly():
    rng = random.Random(1)
    cnt = 0
    for a in gen_inputs(rng):
        assert matryoshka_sort(a) == sorted(a), a
        cnt += 1
    # exhaustive small permutations / multisets
    for n in range(0, 8):
        for p in itertools.permutations(range(n)):
            assert matryoshka_sort(list(p)) == sorted(p)
            cnt += 1
    for n in range(0, 7):
        for p in itertools.product(range(3), repeat=n):
            assert matryoshka_sort(list(p)) == sorted(p)
            cnt += 1
    return cnt


def test_stable():
    rng = random.Random(2)
    cnt = 0
    for n in [0, 1, 2, 5, 13, 50, 200, 2000]:
        for _ in range(200 if n < 200 else 20):
            keys = [rng.randint(0, max(1, n // 4)) for _ in range(n)]
            items = list(zip(keys, range(n)))
            got = matryoshka_sort(items, key=lambda t: t[0])
            assert got == sorted(items, key=lambda t: t[0]), items
            cnt += 1
    for n in range(0, 7):
        for p in itertools.product(range(3), repeat=n):
            items = list(zip(p, range(n)))
            assert matryoshka_sort(items, key=lambda t: t[0]) == sorted(items, key=lambda t: t[0])
            cnt += 1
    return cnt


def test_piles_sorted_and_invariant():
    rng = random.Random(3)
    cnt = 0
    for a in gen_inputs(rng):
        for p in distribute(a):
            assert p == sorted(p)
        check_invariant(a)
        cnt += 1
    return cnt


def test_pile_bound():
    """Theorem: for distinct keys, k <= min(LIS, LDS)."""
    rng = random.Random(4)
    cnt = 0
    for n in range(1, 9):
        for p in itertools.permutations(range(n)):
            k = len(distribute(p))
            assert k <= min(lis_len(p), lds_len(p)), p
            cnt += 1
    for n in [100, 1000, 10000]:
        for _ in range(20):
            a = rng.sample(range(10 * n), n)
            assert len(distribute(a)) <= min(lis_len(a), lds_len(a))
            cnt += 1
    return cnt


def test_outward_is_one_pile():
    rng = random.Random(5)
    for _ in range(200):
        n = rng.randint(1, 500)
        lo = hi = 0.0
        a = [0.0]
        for _ in range(n - 1):
            if rng.random() < 0.5:
                hi += rng.random(); a.append(hi)
            else:
                lo -= rng.random(); a.append(lo)
        assert len(distribute(a)) == 1
    return 200


if __name__ == "__main__":
    for t in [test_sorts_correctly, test_stable, test_piles_sorted_and_invariant,
              test_pile_bound, test_outward_is_one_pile]:
        print(f"{t.__name__}: {t()} cases passed")
