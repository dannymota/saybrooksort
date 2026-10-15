"""Python reference vs C++ header: identical comparison counts, RNG draws and output permutations."""
import os, random, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from saybrook import Saybrook

BIN = os.path.join(ROOT, "build", "xcheck")


def run_py(keys, seed, K, N0, ALPHA, NBMAX, GMAX, PROBE):
    S = Saybrook(lambda a, b: a < b, seed=seed, K=K, N0=N0, ALPHA=ALPHA, NBMAX=NBMAX, GMAX=GMAX, PROBE=bool(PROBE))
    out = S.sort(keys)
    assert out == sorted(keys)
    ids = S.permutation()
    assert ids == sorted(range(len(keys)), key=lambda i: keys[i])
    h = 1469598103934665603
    for i in ids:
        h ^= i; h = (h * 1099511628211) & ((1 << 64) - 1)
    return S.cmp, S.rng.draws, h


def main():
    extra = [a for a in sys.argv[1:] if a.startswith("-D")]   # e.g. -DSAYBROOK_NO_INT128 (portable multiply)
    subprocess.check_call(["clang++", "-std=c++17", "-O2", *extra, os.path.join(ROOT, "tests", "xcheck.cpp"), "-o", BIN])
    rnd = random.Random(77); bad = tot = 0
    configs = [(14, 32, 256, 4096, 32, 1), (14, 13, 4, 64, 32, 0), (14, 13, 1, 8, 2, 0),
               (3, 2, 1, 4, 2, 0), (5, 4, 2, 16, 3, 1), (16, 15, 2, 32, 4, 0)]
    with tempfile.TemporaryDirectory() as td:
        kf = os.path.join(td, "keys.txt")
        for n in [0, 1, 2, 3, 5, 13, 14, 15, 33, 40, 200, 1000, 5000, 20000]:
            for fam in ["rand", "dup3", "sorted", "rev", "eq", "bands", "organ"]:
                if fam == "rand": keys = [rnd.randrange(10**12) for _ in range(n)]
                elif fam == "dup3": keys = [rnd.randrange(3) for _ in range(n)]
                elif fam == "sorted": keys = list(range(n))
                elif fam == "rev": keys = list(range(n, 0, -1))
                elif fam == "eq": keys = [7] * n
                elif fam == "organ": keys = list(range(n // 2)) + list(range(n - n // 2, 0, -1))
                else: keys = [(13 - (i % 14)) * n + i for i in range(n)]
                with open(kf, "w") as f: f.write(" ".join(map(str, keys)))
                for cfg in configs:
                    for seed in [1, 12345678901234567]:
                        py = run_py(keys, seed, *cfg)
                        cp = tuple(int(z) for z in subprocess.check_output([BIN, kf, str(seed)] + [str(c) for c in cfg]).split())
                        tot += 1
                        if py != cp:
                            bad += 1; print("MISMATCH", n, fam, cfg, seed, py, cp)
    print(f"xcheck: {tot} cases, {bad} mismatches")
    return bad == 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
