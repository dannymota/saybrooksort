"""Randomized Python-vs-C++ identity check over the whole Params space (K 3..16, N0, ALPHA,
NBMAX, GMAX 0..64, PROBE), many seeds and input shapes. Uses tests/xcheck.cpp (built into
build/cpp_adversarial/). Compares comparisons, RNG draws and the FNV hash of the permutation.

    python3 tests/cpp_adversarial/xcheck_params.py [cases]
"""
import os, random, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from xcheck import run_py  # noqa: E402

BIN = os.path.join(ROOT, "build", "cpp_adversarial", "xcheck_bin")


def keys_for(fam, n, rnd):
    if fam == "rand": return [rnd.randrange(10**12) for _ in range(n)]
    if fam == "dup2": return [rnd.randrange(2) for _ in range(n)]
    if fam == "dup5": return [rnd.randrange(5) for _ in range(n)]
    if fam == "sorted_tail": return list(range(n - 1)) + [rnd.randrange(n + 1)] if n else []
    if fam == "rev_eq": return list(range(n, 0, -1))[:-1] + [1] if n else []
    if fam == "eq": return [3] * n
    if fam == "neg": return [rnd.randrange(-2**62, 2**62) for _ in range(n)]
    raise ValueError(fam)


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    subprocess.check_call(["clang++", "-std=c++17", "-O2", os.path.join(ROOT, "tests", "xcheck.cpp"), "-o", BIN])
    rnd = random.Random(2026)
    bad = 0
    with tempfile.TemporaryDirectory() as td:
        kf = os.path.join(td, "keys.txt")
        for c in range(cases):
            K = rnd.randint(3, 16)
            N0 = rnd.choice([0, 1, 2, K - 1, K, 13, 32, rnd.randint(0, 60)])
            ALPHA = rnd.choice([1, 1, 2, 3, 5, 16, 256])
            NBMAX = rnd.choice([1, 2, 3, 4, 8, 16, 64, 4096, 65536])
            GMAX = rnd.choice([0, 1, 2, 3, 5, 8, 32, 64])
            PROBE = rnd.randint(0, 1)
            n = rnd.choice([2, 3, rnd.randint(2, 60), rnd.randint(2, 600), rnd.randint(2, 4000)])
            fam = rnd.choice(["rand", "dup2", "dup5", "sorted_tail", "rev_eq", "eq", "neg"])
            seed = rnd.choice([0, 1, 2**64 - 1, rnd.getrandbits(64)])
            keys = keys_for(fam, n, rnd)
            with open(kf, "w") as f:
                f.write(" ".join(map(str, keys)))
            cfg = (K, N0, ALPHA, NBMAX, GMAX, PROBE)
            py = run_py(keys, seed, *cfg)
            cp = tuple(int(z) for z in subprocess.check_output([BIN, kf, str(seed)] + [str(x) for x in cfg]).split())
            if py != cp:
                bad += 1
                print("MISMATCH", n, fam, cfg, seed, py, cp)
    print(f"xcheck_params: {cases} cases, {bad} mismatches")
    return bad == 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
