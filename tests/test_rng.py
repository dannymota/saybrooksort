"""Known-answer tests for the generator: saybrook.Rng against an independent re-implementation of
SplitMix64 seeding + xoshiro256** + Lemire's unbiased bounded integers (including the rejection
branch, exercised with m = 2^63 + 1), and the C++ Rng (native and portable 128-bit multiply)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from saybrook import Rng  # noqa: E402

MASK = (1 << 64) - 1
MS = [3, 14, (1 << 63) + 1, MASK, (1 << 32) + 7]
SEEDS = [0, 1, 2026, MASK]


def splitmix_state(seed):
    out, z = [], seed
    for _ in range(4):
        z = (z + 0x9E3779B97F4A7C15) & MASK
        x = z
        x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & MASK
        out.append(x ^ (x >> 31))
    return out


def rotl(x, k):
    return ((x << k) | (x >> (64 - k))) & MASK


class Ref:
    def __init__(self, seed): self.s = splitmix_state(seed)

    def next(self):
        s0, s1, s2, s3 = self.s
        result = (rotl((s1 * 5) & MASK, 7) * 9) & MASK
        t = (s1 << 17) & MASK
        s2 ^= s0; s3 ^= s1; s1 ^= s2; s0 ^= s3; s2 ^= t; s3 = rotl(s3, 45)
        self.s = [s0, s1, s2, s3]
        return result

    def bounded(self, m):
        x = self.next(); p = x * m; lo = p & MASK
        if lo < m:
            thresh = ((1 << 64) - m) % m
            while lo < thresh:
                x = self.next(); p = x * m; lo = p & MASK
        return p >> 64


def stream(make):
    out = []
    for seed in SEEDS:
        r = make(seed)
        nxt = r.next64 if hasattr(r, "next64") else r.next
        out += [nxt() for _ in range(200)]
        for m in MS:
            out += [r.bounded(m) for _ in range(500)]
    return out


def main():
    py = stream(Rng)
    ref = stream(Ref)
    assert py == ref, "saybrook.Rng disagrees with the independent reference"
    binary = os.path.join(ROOT, "build", "rng_kat")
    for flags in ([], ["-DSAYBROOK_NO_INT128"]):
        subprocess.check_call(["clang++", "-std=c++17", "-O2", *flags, os.path.join(ROOT, "tests", "rng_kat.cpp"), "-o", binary])
        cpp = [int(x) for x in subprocess.check_output([binary]).split()]
        assert cpp == py, f"C++ Rng {flags} disagrees with Python"
    print(f"rng known-answer tests: {len(py)} outputs agree (Python, independent reference, C++ native, C++ portable)")


if __name__ == "__main__":
    main()
