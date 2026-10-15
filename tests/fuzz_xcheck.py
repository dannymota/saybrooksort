"""Differential fuzzer for Saybrook sort.

Checks, on randomized cases (n, key distribution, comparator, seed and ALL parameters):
  (a) Python reference output == sorted() and the permutation is the stable one (for strict weak orders);
      for inconsistent comparators (hash-random, NaN) the output must still be a permutation;
      metamorphic: with PROBE off the whole trace depends only on the stable rank order, so the input and its
      stable-rank relabeling must give identical comparison counts, RNG draws and permutations;
      Theorem W bound: comparisons <= 2 n log2 n + 17 n.
  (b) Python vs C++ (tests/xcheck_fuzz.cpp, built on saybrook.hpp): identical comparison counts, RNG draws,
      BALANCE transfers, msort-group counts and output permutations; plus C++ saybrook::sort direct mode and
      indirect mode must match the Sorter's comparison count and permutation.
  (c) saybrook_sort() API semantics vs sorted(): key=, less=, reverse=, tuples, strings, mixed numeric types,
      objects that only define __lt__, iterables, no mutation, seed-independence, exception propagation.
It also runs fixed pathological parameter sets (GMAX=1, N0=K-1 or below, ALPHA=1, NBMAX=1, ...) and inputs built
to create oversize collision groups (seed-aware band adversary against the random deal, and band adversaries
against the deterministic DEAL ablations), and a few out-of-range parameter probes (reported, not fatal).

usage: python3 tests/fuzz_xcheck.py [--cases N] [--seed S] [--api N] [--asan] [--no-cpp] [--no-patho] [--no-probes]
                                    [--quiet] [--chunk N]
  default: 6000 random cases + ~4300 pathological cases + 1500 API cases (about 70 s on an M-series Mac).
  --asan builds a second driver with -fsanitize=address,undefined and also runs every cross-checked case with n <= 5000.
  SAYBROOK_IMPL=/path/to/saybrook.py runs the fuzzer against another implementation (used for mutation testing).
Every failure is printed, and the first failure of each kind is shrunk (ddmin on the key list) to a REPRO line.
Exit status 0 iff no in-spec failure was found (out-of-range probes are reported as NOTE lines only).
"""
from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
if os.environ.get("SAYBROOK_IMPL"):   # mutation testing of this fuzzer: load another saybrook.py
    import importlib.util
    _spec = importlib.util.spec_from_file_location("saybrook", os.environ["SAYBROOK_IMPL"])
    _mod = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_mod); sys.modules["saybrook"] = _mod
from saybrook import Saybrook, saybrook_sort  # noqa: E402
import inputs  # noqa: E402

M64 = (1 << 64) - 1
INT_MIN, INT_MAX = -(1 << 63), (1 << 63) - 1


# ------------------------------------------------------------------ comparators (mirrored in C++) ---
def mix64(z):
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
    return z ^ (z >> 31)


def hash_less(a, b):  # deterministic, NOT a strict weak order
    return (mix64(((a & M64) * 0x9E3779B97F4A7C15 + (b & M64)) & M64) >> 63) == 1


LESS = {
    0: lambda a, b: a < b,
    1: lambda a, b: a > b,
    2: lambda a, b: (a >> 3) < (b >> 3),
    3: hash_less,
    4: lambda a, b: abs(a) < abs(b),
    5: lambda a, b: a % 7 < b % 7,
    6: lambda a, b: len(a) < len(b),
}
# stable reference for the strict-weak-order modes: (key function, reverse)
REF = {0: (lambda x: x, False), 1: (lambda x: x, True), 2: (lambda x: x >> 3, False), 4: (abs, False),
       5: (lambda x: x % 7, False), 6: (len, False)}
MODES = {"i": [0, 0, 0, 0, 1, 2, 3, 4, 5], "d": [0, 0, 0, 1], "s": [0, 0, 1, 6]}


def fnv(ids):
    h = 1469598103934665603
    for i in ids:
        h ^= i
        h = (h * 1099511628211) & M64
    return h


class Cov(Saybrook):
    """Saybrook with coverage counters (does not change any comparison or draw)."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.cov_lo0 = 0   # admissions into blocks h >= 1  (=> nb > 1)
        self.cov_p0 = 0    # admissions into an empty list (block 0 without Saybrook/Branford members)

    def admit(self, base, P, m, lo0):
        self.cov_lo0 += lo0 == 1
        self.cov_p0 += P == 0
        return super().admit(base, P, m, lo0)


# ------------------------------------------------------------------------------- case model ---
class Case:
    __slots__ = ("cid", "seed", "p", "kt", "mode", "keys", "fam", "xcheck")

    def __init__(self, cid, seed, p, kt, mode, keys, fam):
        self.cid, self.seed, self.p, self.kt, self.mode, self.keys, self.fam = cid, seed, p, kt, mode, keys, fam
        self.xcheck = p.get("DEAL", "random") == "random"   # C++ implements only the random deal

    def consistent(self):
        if self.mode == 3:
            return False
        if self.kt == "d" and any(x != x for x in self.keys):
            return False
        return True

    def describe(self, maxkeys=60):
        k = self.keys if len(self.keys) <= maxkeys else ("<%d keys>" % len(self.keys))
        return "cid=%d fam=%s kt=%s mode=%d seed=%d params=%s n=%d keys=%r" % (
            self.cid, self.fam, self.kt, self.mode, self.seed, self.p, len(self.keys), k)


def py_params(p):
    return dict(K=p["K"], N0=p["N0"], ALPHA=p["ALPHA"], NBMAX=p["NBMAX"], GMAX=p["GMAX"], PROBE=p["PROBE"],
                DEAL=p.get("DEAL", "random"))


def run_py(case, keys=None):
    keys = case.keys if keys is None else keys
    S = Cov(LESS[case.mode], seed=case.seed, **py_params(case.p))
    out = S.sort(keys)
    return S, out


# ----------------------------------------------------------------------------- generators ---
def gen_params(rnd):
    K = 14 if rnd.random() < 0.3 else rnd.randint(3, 16)
    N0 = rnd.choice([0, 1, K - 2, K - 1, K - 1, K, K + 1, 32, rnd.randint(2, 40), rnd.randint(2, 100)])
    ALPHA = rnd.choice([1, 1, 1, 1, 2, 2, 3, 4, 5, 8, 16, 64, 256, rnd.randint(1, 40)])
    NBMAX = 1 << rnd.choice([0, 0, 1, 1, 2, 2, 3, 3, 4, 5, 6, 7, 8, 10, 12, 13, 16])
    if rnd.random() < 0.03:   # a non-power of two is valid (nb is still a power of two <= NBMAX); 0 is rejected
        NBMAX = rnd.choice([3, 5, 6, 12, 100, 1000])
    GMAX = rnd.choice([0, 1, 1, 2, 2, 3, 4, 5, 8, 16, 32, 64, 1000, rnd.randint(1, 40)])
    PROBE = rnd.random() < 0.5
    r = rnd.random()
    DEAL = "random" if r < 0.86 else ("roundrobin" if r < 0.93 else "prefix")
    return dict(K=K, N0=N0, ALPHA=ALPHA, NBMAX=NBMAX, GMAX=GMAX, PROBE=PROBE, DEAL=DEAL)


def gen_n(rnd, p):
    n0 = max(p["N0"], p["K"] - 1)
    r = rnd.random()
    if r < 0.15:   # thresholds: base case boundary, K multiples and residues
        return max(0, rnd.choice([n0 - 1, n0, n0 + 1, n0 + 2, p["K"] * rnd.randint(1, 6) + rnd.randint(-1, p["K"])]))
    if r < 0.45:
        return rnd.randint(0, 60)
    if r < 0.75:
        return rnd.randint(61, 400)
    if r < 0.93:
        return rnd.randint(401, 3000)
    if r < 0.99:
        return rnd.randint(3001, 15000)
    return rnd.randint(15001, 40000)


def adversarial_bands(n, p, seed, rnd, order):
    """Seed-aware adversary: simulate the deals of the founding chain (top call, then its Saybrook call, ...)
    exactly as SAY will draw them, and give each college's members a contiguous rank band. With order='admission'
    (Saybrook lowest, college K-1 highest) every cohort lands in the top gap of its block -> one group of size m."""
    S = Saybrook(lambda a, b: a < b, seed=seed, **py_params(p))

    def build(m):  # ranks 0..m-1 for the m positions of one SAY call
        if m <= S.N0:
            r = list(range(m)); rnd.shuffle(r); return r
        lab, t = S.deal(m)
        sub = build(t[0])                      # the founding call draws next
        K = S.K
        if order == "admission": band_order = list(range(K))
        elif order == "reverse": band_order = list(range(K - 1, -1, -1))
        else: band_order = list(range(K)); rnd.shuffle(band_order)
        ranks = [0] * m; si = 0; nxt = {c: 0 for c in range(K)}
        inner = rnd.choice(["asc", "desc", "rand"])
        cnt = [0] * K
        for v in lab: cnt[v] += 1
        if cnt != list(t):                        # broken deal (only under mutation testing): give up on the adversary
            r = list(range(m)); rnd.shuffle(r); return r
        lo = {}; acc = 0
        for c in band_order: lo[c] = acc; acc += cnt[c]
        perm = {c: list(range(cnt[c])) for c in range(1, K)}
        for c in perm:
            if inner == "desc": perm[c].reverse()
            elif inner == "rand": rnd.shuffle(perm[c])
        for i in range(m):
            c = lab[i]
            if c == 0: ranks[i] = lo[0] + sub[si]; si += 1
            else: ranks[i] = lo[c] + perm[c][nxt[c]]; nxt[c] += 1
        return ranks

    return build(n)


def gen_int_keys(rnd, n, fam, mode, case_seed, p):
    lo = INT_MIN + 1 if mode == 4 else INT_MIN
    if fam == "wide": return [rnd.randint(lo, INT_MAX) for _ in range(n)]
    if fam == "small": R = rnd.choice([1, 2, 3, 5, 16, max(1, n // 8)]); return [rnd.randrange(R) - R // 2 for _ in range(n)]
    if fam == "equal": return [rnd.randint(-5, 5)] * n
    if fam == "sorted": return sorted(rnd.randrange(10 * n + 1) for _ in range(n))
    if fam == "sorted_dups": return sorted(rnd.randrange(n // 4 + 1) for _ in range(n))
    if fam == "rev_strict": return list(range(n, 0, -1))
    if fam == "rev_dups": return sorted((rnd.randrange(n // 4 + 1) for _ in range(n)), reverse=True)
    if fam == "sorted_last_out": a = list(range(n)); a[-1:] = [-1] if n else []; return a
    if fam == "rev_last_out": a = list(range(n, 0, -1)); a[-1:] = [n + 5] if n else []; return a
    if fam == "rev_first_tie": a = list(range(n, 0, -1)); a[1:2] = [n] if n > 1 else a[1:2]; return a
    if fam == "extremes": return [rnd.choice([lo, INT_MAX, 0, -1, 1, lo + 1, INT_MAX - 1]) for _ in range(n)]
    if fam.startswith("fam:"):   # (inputs.py: nearly_sorted/sorted+tail raise and outward returns [0] at n = 0)
        return inputs.FAMILIES[fam[4:]](n, seed=rnd.randrange(1000)) if n > 0 else []
    if fam.startswith("adv:"):
        ranks = adversarial_bands(n, p, case_seed, rnd, fam[4:])
        d = rnd.choice([1, 1, 1, 2, 7])                     # optional duplicates (ties then broken by id)
        sign = -1 if mode == 1 else 1                       # keep the adversary aligned with the comparator
        if mode in (2,): return [sign * (r // d) * 8 for r in ranks]
        return [sign * (r // d) for r in ranks]
    raise ValueError(fam)


INT_FAMS = (["wide"] * 4 + ["small"] * 3 + ["equal", "sorted", "sorted_dups", "rev_strict", "rev_dups", "sorted_last_out",
            "rev_last_out", "rev_first_tie", "extremes"] + ["fam:" + f for f in inputs.FAMILIES]
            + ["adv:admission"] * 3 + ["adv:reverse"] * 2 + ["adv:random"])


def gen_float_keys(rnd, n, fam):
    if fam == "rand": return [rnd.random() for _ in range(n)]
    if fam == "dups": return [rnd.choice([0.0, -0.0, 0.5, -1.5, 1e300, -1e-300, 3.0]) for _ in range(n)]
    if fam == "special": return [rnd.choice([float("inf"), float("-inf"), 0.0, -0.0, 1.0, rnd.uniform(-1, 1)]) for _ in range(n)]
    if fam == "nan": return [float("nan") if rnd.random() < 0.1 else rnd.uniform(-9, 9) for _ in range(n)]
    if fam == "sorted": return sorted(rnd.uniform(-1, 1) for _ in range(n))
    if fam == "big": return [rnd.choice([-1, 1]) * rnd.random() * 2.0 ** rnd.randint(-1070, 1023) for _ in range(n)]
    raise ValueError(fam)


FLOAT_FAMS = ["rand", "rand", "dups", "special", "nan", "sorted", "big"]


def gen_str_keys(rnd, n, fam, mode):
    if fam == "ab": return ["".join(rnd.choice("ab") for _ in range(rnd.randint(0, 4))) for _ in range(n)]
    if fam == "ascii": return ["".join(chr(rnd.randint(32, 126)) for _ in range(rnd.randint(0, 6))) for _ in range(n)]
    if fam == "uni" and mode != 6:
        al = "aZéÿĀ中\U0001F600"
        return ["".join(rnd.choice(al) for _ in range(rnd.randint(0, 3))) for _ in range(n)]
    if fam == "sorted": return sorted("%06d" % rnd.randrange(n + 1) for _ in range(n))
    return ["k%d" % rnd.randrange(n // 3 + 1) for _ in range(n)]


STR_FAMS = ["ab", "ab", "ascii", "uni", "sorted", "dups"]


def gen_case(rnd, cid, p=None, n=None, kt=None, fam=None, mode=None, seed=None):
    p = p or gen_params(rnd)
    n = gen_n(rnd, p) if n is None else n
    kt = kt or rnd.choice("iiiiiidds")
    mode = rnd.choice(MODES[kt]) if mode is None else mode
    if seed is None:
        seed = rnd.choice([0, 1, 2026, M64, -1, -rnd.randrange(1 << 64), (1 << 64) + rnd.randrange(1000),
                           rnd.randrange(1 << 64), rnd.randrange(1 << 64), rnd.randrange(1000)])
    if kt == "i":
        fam = fam or rnd.choice(INT_FAMS)
        keys = gen_int_keys(rnd, n, fam, mode, seed, p)
    elif kt == "d":
        fam = fam or rnd.choice(FLOAT_FAMS)
        keys = gen_float_keys(rnd, n, fam)
    else:
        fam = fam or rnd.choice(STR_FAMS)
        keys = gen_str_keys(rnd, n, fam, mode)
    return Case(cid, seed, p, kt, mode, keys, fam)


def pathological_cases(rnd, start_id):
    """Fixed sweeps over degenerate parameters and oversize-collision inputs (all cross-checked if random deal)."""
    out = []
    cid = start_id
    for K in (3, 4, 7, 13, 14, 15, 16):
        for (N0, ALPHA, NBMAX, GMAX) in ((K - 1, 1, 1, 1), (K - 1, 1, 4096, 1), (0, 1, 2, 1), (K - 1, 1, 8, 2),
                                         (K - 1, 1, 1, 32), (K - 2, 2, 64, 1), (K - 1, 1, 1 << 16, 3), (K, 3, 16, 1000)):
            for PROBE in (False, True):
                p = dict(K=K, N0=N0, ALPHA=ALPHA, NBMAX=NBMAX, GMAX=GMAX, PROBE=PROBE, DEAL="random")
                for n in (K - 1, K, K + 1, 2 * K, 3 * K - 1, 5 * K + 3, 60, 200, 1000):
                    for fam in ("wide", "small", "adv:admission", "adv:reverse"):
                        out.append(gen_case(rnd, cid, p=dict(p), n=max(0, n), kt="i", fam=fam, mode=0)); cid += 1
                out.append(gen_case(rnd, cid, p=dict(p), n=3000, kt="i", fam="adv:admission", mode=0)); cid += 1
                out.append(gen_case(rnd, cid, p=dict(p), n=500, kt="i", fam="wide", mode=3)); cid += 1
    # deterministic deals + their adversaries (Python only): oversize groups by construction
    for DEAL in ("roundrobin", "prefix"):
        for K in (3, 14, 16):
            for GMAX in (1, 2, 32):
                p = dict(K=K, N0=K - 1, ALPHA=1, NBMAX=8, GMAX=GMAX, PROBE=False, DEAL=DEAL)
                for fam in ("adv:admission", "adv:reverse", "sorted", "rev_strict", "fam:organ_pipe"):
                    out.append(gen_case(rnd, cid, p=dict(p), n=2000, kt="i", fam=fam, mode=0)); cid += 1
    return out


# --------------------------------------------------------------------------- C++ driver ---
def build_cpp(outdir, asan=False):
    exe = os.path.join(outdir, "xcheck_fuzz_asan" if asan else "xcheck_fuzz")
    cmd = ["clang++", "-std=c++17", os.path.join(ROOT, "tests", "xcheck_fuzz.cpp"), "-o", exe]
    cmd += ["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined"] if asan else ["-O2"]
    subprocess.check_call(cmd)
    return exe


def encode_key(kt, x):
    if kt == "i": return str(x)
    if kt == "d": return repr(x)
    return "x" + x.encode("utf-8").hex()


def write_batch(path, cases):
    with open(path, "w") as f:
        f.write("%d\n" % len(cases))
        for c in cases:
            p = c.p
            f.write("%d %d %d %d %d %d %d %d %s %d %d\n" % (c.cid, c.seed & M64, p["K"], p["N0"], p["ALPHA"], p["NBMAX"],
                                                          p["GMAX"], int(p["PROBE"]), c.kt, c.mode, len(c.keys)))
            f.write(" ".join(encode_key(c.kt, x) for x in c.keys))
            f.write("\n")


def run_cpp(exe, cases, tmpdir, timeout=600):
    """Returns {cid: tuple of 9 ints} and a list of (case, error) for crashes/timeouts."""
    res, errs = {}, []
    todo = list(cases)
    while todo:
        path = os.path.join(tmpdir, "batch.txt")
        write_batch(path, todo)
        try:
            pr = subprocess.run([exe, "batch", path], capture_output=True, text=True, timeout=timeout)
            rc, so, se = pr.returncode, pr.stdout, pr.stderr
        except subprocess.TimeoutExpired as e:
            rc, so, se = "timeout", (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), ""
        for line in so.splitlines():
            z = [int(t) for t in line.split()]
            res[z[0]] = tuple(z[1:])
        if rc == 0:
            break
        done = sum(1 for c in todo if c.cid in res)
        if done >= len(todo):
            break
        bad = todo[done]
        errs.append((bad, "C++ driver rc=%s stderr=%s" % (rc, se.strip()[-800:])))
        todo = todo[done + 1:]
    return res, errs


# ------------------------------------------------------------------------------ checking ---
class Report:
    def __init__(self, quiet=False):
        self.fail = []      # in-spec failures: (kind, text)
        self.claims = []    # spec-claim violations
        self.notes = []     # out-of-range parameter findings
        self.quiet = quiet
        self.first = {}     # kind -> first failing Case (for shrinking)
        self.cov = dict(cases=0, xchecked=0, msort=0, transfers=0, lo0=0, p0=0, probe_hit=0, inconsistent=0,
                        oversize=0, metamorphic=0, cmp_total=0, max_n=0)

    def bad(self, kind, text, case=None):
        self.fail.append((kind, text))
        if case is not None and kind not in self.first:
            self.first[kind] = case
        if not self.quiet:
            print("FAIL[%s] %s" % (kind, text[:2000]))


def theorem_w(n):
    return 2 * n * math.log2(n) + 17 * n if n >= 2 else 0


def check_python(case, rep):
    """(a): correctness/stability vs sorted(); returns the Python signature tuple for the cross-check."""
    n = len(case.keys)
    try:
        S, out = run_py(case)
    except Exception as e:  # noqa: BLE001
        rep.bad("py-exception", "%s: %r" % (case.describe(), e), case)
        return None
    perm = S.permutation() if n else []
    if sorted(perm) != list(range(n)):
        rep.bad("py-not-permutation", case.describe(), case)
        return None
    if out != [case.keys[i] for i in perm] and case.consistent():
        rep.bad("py-output-vs-perm", case.describe(), case)
    if case.consistent():
        kf, rev = REF[case.mode]
        ref = sorted(range(n), key=lambda i: kf(case.keys[i]), reverse=rev)
        if perm != ref:
            rep.bad("py-not-stable-sorted", case.describe(), case)
        if case.mode == 0 and out != sorted(case.keys):
            rep.bad("py-output-vs-sorted", case.describe(), case)
    if n >= 2 and S.cmp > theorem_w(n):
        rep.claims.append(("theorem-W", "C=%d > 2n log2 n + 17n=%.0f: %s" % (S.cmp, theorem_w(n), case.describe(20))))
    # metamorphic: PROBE off => trace is a function of the stable rank order only
    if case.consistent() and not case.p["PROBE"] and n >= 2 and (case.cid % 3 == 0):
        kf, rev = REF[case.mode]
        order = sorted(range(n), key=lambda i: kf(case.keys[i]), reverse=rev)
        rank = [0] * n
        for r, i in enumerate(order): rank[i] = r
        S2 = Cov(LESS[0], seed=case.seed, **py_params(case.p))
        S2.sort(rank)
        rep.cov["metamorphic"] += 1
        if (S2.cmp, S2.rng.draws, S2.permutation()) != (S.cmp, S.rng.draws, perm):
            rep.bad("py-rank-invariance", "cmp %d vs %d, draws %d vs %d: %s" % (S.cmp, S2.cmp, S.rng.draws, S2.rng.draws,
                                                                                 case.describe()), case)
    c = rep.cov
    c["cases"] += 1; c["cmp_total"] += S.cmp; c["max_n"] = max(c["max_n"], n)
    c["msort"] += S.stats["msort_groups"] > 0
    c["oversize"] += S.stats["max_group"] > 32
    c["transfers"] += S.stats["transfers"] > 0
    c["lo0"] += S.cov_lo0 > 0
    c["p0"] += S.cov_p0 > 0
    c["inconsistent"] += not case.consistent()
    c["probe_hit"] += case.p["PROBE"] and n >= 2 and S.rng.draws == 0 and S.cmp == n - 1 and n > max(case.p["N0"], case.p["K"] - 1)
    return (S.cmp, S.rng.draws, S.stats["transfers"], S.stats["msort_groups"], fnv(perm) if n >= 2 else fnv(range(n)))


def check_cross(case, py, cpp, rep):
    rep.cov["xchecked"] += 1
    cmp1, draws, tr, msg, h1, cmp2, h2, cmp3, h3 = cpp
    if py != (cmp1, draws, tr, msg, h1):
        rep.bad("py-vs-cpp", "py(cmp,draws,transfers,msort_groups,hash)=%s cpp=%s: %s" % (py, (cmp1, draws, tr, msg, h1),
                                                                                         case.describe()), case)
    if (cmp2, h2) != (cmp1, h1):
        rep.bad("cpp-sort-direct-vs-Sorter", "Sorter (%d,%d) vs saybrook::sort direct (%d,%d): %s" % (
            cmp1, h1, cmp2, h2, case.describe()), case)
    if (cmp3, h3) != (cmp1, h1):
        rep.bad("cpp-sort-indirect-vs-Sorter", "Sorter (%d,%d) vs saybrook::sort indirect (%d,%d): %s" % (
            cmp1, h1, cmp3, h3, case.describe()), case)


# ----------------------------------------------------------------------------- (c) API ---
class LtOnly:
    """Defines only __lt__; any other rich comparison is a test failure (sorted() uses only <)."""
    __slots__ = ("v", "tag")

    def __init__(self, v, tag): self.v, self.tag = v, tag
    def __lt__(self, o): return self.v < o.v
    def __gt__(self, o): raise AssertionError("__gt__ used")
    def __le__(self, o): raise AssertionError("__le__ used")
    def __ge__(self, o): raise AssertionError("__ge__ used")
    def __repr__(self): return "L(%r,%r)" % (self.v, self.tag)


class Boom(Exception):
    pass


def same_objects(a, b):
    return len(a) == len(b) and all(x is y for x, y in zip(a, b))


def api_fuzz(rnd, count, rep):
    ok = 0
    for it in range(count):
        n = rnd.choice([0, 1, 2, 3, rnd.randint(0, 40), rnd.randint(0, 400), rnd.randint(0, 3000)])
        kind = rnd.choice(["tuple", "str", "mixed", "ltonly", "nested", "records", "bool"])
        if kind == "tuple": seq = [(rnd.randrange(5), rnd.choice("abc")) for _ in range(n)]
        elif kind == "str": seq = ["".join(rnd.choice("aAbBé") for _ in range(rnd.randint(0, 3))) for _ in range(n)]
        elif kind == "mixed":
            pool = [0, 1, -1, 0.5, -0.0, 0.0, 2 ** 53, float(2 ** 53), 2 ** 53 + 1, 2 ** 64, 1e20, True, False,
                    Fraction(1, 3), Fraction(-7, 2), 10 ** 30, float("inf"), -float("inf")]
            seq = [rnd.choice(pool) for _ in range(n)]
        elif kind == "ltonly": seq = [LtOnly(rnd.randrange(6), i) for i in range(n)]
        elif kind == "nested": seq = [tuple(rnd.randrange(3) for _ in range(rnd.randint(0, 3))) for _ in range(n)]
        elif kind == "bool": seq = [rnd.random() < 0.5 for _ in range(n)]
        else: seq = [{"k": rnd.randrange(7), "i": i} for i in range(n)]
        params = {}
        if rnd.random() < 0.5:
            p = gen_params(rnd); p.pop("DEAL") if rnd.random() < 0.5 else None
            params = p
        seed = rnd.randrange(1 << 64)
        reverse = rnd.random() < 0.4
        variant = rnd.choice(["plain", "key", "less", "key+less"])
        key = less = None
        kw = {}
        if kind == "records":
            key = lambda r: r["k"]; variant = "key" if variant in ("plain", "key") else "key+less"  # noqa: E731
        elif variant in ("key", "key+less"):
            key = {"tuple": lambda t: t[0], "str": str.lower, "mixed": lambda x: -x, "ltonly": lambda o: o,
                   "nested": len, "bool": lambda b: not b}[kind]
        if variant in ("less", "key+less"):
            if kind == "str" or (kind == "nested" and key is None):
                less = lambda a, b: len(a) < len(b); refkey = len  # noqa: E731
            elif kind == "tuple" and key is None: less = lambda a, b: a[1] < b[1]; refkey = lambda t: t[1]  # noqa: E731
            else: less = lambda a, b: a < b; refkey = None  # noqa: E731
        if key is not None: kw["key"] = key
        if reverse: kw["reverse"] = True
        # reference: sorted() with the composed key
        if less is not None and refkey is not None:
            rk = (lambda x: refkey(key(x))) if key is not None else refkey
        else:
            rk = key
        ref = sorted(seq, key=rk, reverse=reverse) if rk is not None else sorted(seq, reverse=reverse)
        before = list(seq)
        src_kind = rnd.choice(["list", "tuple", "gen"])
        src = seq if src_kind == "list" else tuple(seq) if src_kind == "tuple" else (x for x in seq)
        calls = [0]
        if "key" in kw:
            k0 = kw["key"]
            kw["key"] = lambda x, k0=k0: (calls.__setitem__(0, calls[0] + 1), k0(x))[1]
        try:
            got = saybrook_sort(src, less=less, seed=seed, **kw, **params)
        except Exception as e:  # noqa: BLE001
            rep.bad("api-exception", "kind=%s variant=%s reverse=%s params=%s n=%d: %r" % (kind, variant, reverse, params, n, e))
            continue
        tag = "kind=%s variant=%s reverse=%s src=%s params=%s n=%d" % (kind, variant, reverse, src_kind, params, n)
        if not same_objects(got, ref):
            rep.bad("api-vs-sorted", tag + (" seq=%r" % (seq,) if n <= 40 else ""))
            continue
        if got is seq or not same_objects(seq, before):
            rep.bad("api-mutation", tag)
        if "key" in kw and calls[0] != n:
            rep.bad("api-key-calls", "%s: key called %d times for n=%d" % (tag, calls[0], n))
        ok += 1
    # fixed semantics: seed independence, exception propagation, empty/singletons, iterables
    data = [(rnd.randrange(4), i) for i in range(2000)]
    outs = {tuple(saybrook_sort(data, key=lambda t: t[0], seed=s)) for s in [0, 1, M64, 2026, 12345]}
    if len(outs) != 1: rep.bad("api-seed-dependence", "outputs differ across seeds")
    for n in (0, 1):
        if saybrook_sort([object()] * n) is None or len(saybrook_sort(range(n))) != n:
            rep.bad("api-trivial", "n=%d" % n)
    if saybrook_sort("dcba") != ["a", "b", "c", "d"]: rep.bad("api-iterable", "string input")
    if saybrook_sort({3: 0, 1: 0, 2: 0}) != [1, 2, 3]: rep.bad("api-iterable", "dict input")
    lst = [5, 3, 1, 4, 2] * 20
    cnt = [0]

    def raising(a, b):
        cnt[0] += 1
        if cnt[0] == 50: raise Boom()
        return a < b
    try:
        saybrook_sort(lst, less=raising); rep.bad("api-exception-swallowed", "comparator exception not propagated")
    except Boom:
        if lst != [5, 3, 1, 4, 2] * 20: rep.bad("api-mutation", "input changed after comparator exception")
    try:
        saybrook_sort([1, "a", 2, "b"] * 10)
        rep.bad("api-typeerror", "mixed int/str did not raise (sorted() raises TypeError)")
    except TypeError:
        pass
    return ok + 6


# --------------------------------------------------------------------- out-of-range probes ---
def out_of_range_probes(exe, rep):
    """Parameters outside the documented ranges / C++-only API probes. Reported as notes (not fatal)."""
    # Python: ALPHA = 0 (no validation; splitter index r_1 = -1)
    keys = [1, 0, 2, 3]   # minimal: r_1 = (s+1)//nb - 1 = -1, so the splitter is read from outside the range
    try:
        out = Saybrook(lambda a, b: a < b, seed=0, K=3, N0=2, ALPHA=0, NBMAX=4, GMAX=2, PROBE=False).sort(keys)
        rep.notes.append(("py-ALPHA=0", "keys=%r -> %r (sorted? %s)" % (keys, out, out == sorted(keys))))
    except Exception as e:  # noqa: BLE001
        rep.notes.append(("py-ALPHA=0", "keys=%r -> %r" % (keys, e)))
    for K in (1, 2, 17):
        try:
            Saybrook(lambda a, b: a < b, K=K); rep.notes.append(("py-K=%d" % K, "accepted"))
        except ValueError:
            pass
    try:
        Saybrook(lambda a, b: a < b, DEAL="round-robin").sort([3, 1, 2] * 20)
        rep.notes.append(("py-DEAL", "unknown DEAL value 'round-robin' silently runs the random deal"))
    except ValueError:
        pass
    if exe is None:
        return
    for name in ("int_returning_less", "k1", "k2", "k17", "alpha0", "nbmax_2pow17"):
        try:
            pr = subprocess.run([exe, "probe", name], capture_output=True, text=True, timeout=15)
            txt = (pr.stdout.strip() or "") + (" rc=%d" % pr.returncode)
            if pr.returncode < 0: txt += " (killed by signal %d)" % -pr.returncode
        except subprocess.TimeoutExpired:
            txt = "probe %s: TIMEOUT after 15s (infinite loop)" % name
        if pr_ok(txt):
            continue
        rep.notes.append(("cpp-" + name, txt))


def pr_ok(txt):
    return ": OK" in txt


# ------------------------------------------------------------------------------ shrinking ---
def shrink(case, still_fails, budget=400):
    """ddmin-style shrink of the key list (and n) while still_fails(case') holds."""
    keys = list(case.keys)
    chunk = max(1, len(keys) // 2)
    tries = 0
    while chunk >= 1 and tries < budget:
        i, progressed = 0, False
        while i < len(keys) and tries < budget:
            cand = keys[:i] + keys[i + chunk:]
            tries += 1
            c2 = Case(case.cid, case.seed, case.p, case.kt, case.mode, cand, case.fam)
            if still_fails(c2):
                keys, progressed = cand, True
            else:
                i += chunk
        if not progressed:
            chunk //= 2
    return Case(case.cid, case.seed, case.p, case.kt, case.mode, keys, case.fam)


# ----------------------------------------------------------------------------------- main ---
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=20261013)
    ap.add_argument("--api", type=int, default=1500)
    ap.add_argument("--asan", action="store_true", help="also run the batch through an ASan/UBSan build")
    ap.add_argument("--no-cpp", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--chunk", type=int, default=400)
    ap.add_argument("--no-probes", action="store_true", help="skip the out-of-range parameter probes")
    ap.add_argument("--no-patho", action="store_true", help="skip the fixed pathological sweeps")
    args = ap.parse_args()
    rnd = random.Random(args.seed)
    rep = Report(args.quiet)
    t0 = time.time()
    tmp = tempfile.mkdtemp(prefix="saybrook_fuzz_")
    try:
        exe = None if args.no_cpp else build_cpp(tmp)
        exe_asan = build_cpp(tmp, asan=True) if (args.asan and not args.no_cpp) else None
        cases = [gen_case(rnd, i) for i in range(args.cases)]
        if not args.no_patho:
            cases += pathological_cases(rnd, len(cases))
        print("generated %d cases (%d random + %d pathological) in %.1fs" % (len(cases), args.cases,
                                                                           len(cases) - args.cases, time.time() - t0))
        for lo in range(0, len(cases), args.chunk):
            chunk = cases[lo:lo + args.chunk]
            xc = [c for c in chunk if c.xcheck]
            cpp, errs = ({}, []) if exe is None else run_cpp(exe, xc, tmp)
            for c, e in errs:
                rep.bad("cpp-crash", "%s: %s" % (e, c.describe()), c)
            if exe_asan is not None:
                _, errs2 = run_cpp(exe_asan, [c for c in xc if len(c.keys) <= 5000], tmp)
                for c, e in errs2:
                    rep.bad("cpp-asan", "%s: %s" % (e, c.describe()), c)
            for c in chunk:
                py = check_python(c, rep)
                if py is not None and c.xcheck and exe is not None and c.cid in cpp:
                    check_cross(c, py, cpp[c.cid], rep)
            if not args.quiet:
                print("  %d/%d cases, %d failures, %.1fs" % (min(lo + args.chunk, len(cases)), len(cases), len(rep.fail),
                                                           time.time() - t0))
        napi = api_fuzz(rnd, args.api, rep)
        if not args.no_probes:
            out_of_range_probes(exe, rep)
        # shrink the first failure of each kind to a minimal key list and print it as a repro
        for kind, case in rep.first.items():
            def still_fails(c2, kind=kind):
                r2 = Report(quiet=True)
                py = check_python(c2, r2)
                if kind.startswith("cpp-crash") or kind.startswith("cpp-asan"):
                    _, e2 = run_cpp(exe_asan if kind == "cpp-asan" else exe, [c2], tmp, timeout=60)
                    return bool(e2)
                if not kind.startswith("py-") or kind == "py-vs-cpp":
                    if py is None or exe is None: return False
                    res, e2 = run_cpp(exe, [c2], tmp, timeout=60)
                    if e2 or c2.cid not in res: return False
                    check_cross(c2, py, res[c2.cid], r2)
                return any(k == kind for k, _ in r2.fail)
            small = shrink(case, still_fails)
            print("REPRO[%s] %s" % (kind, small.describe(maxkeys=200)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    cv = rep.cov
    print("\n=== saybrook differential fuzz: %d sort cases (%d cross-checked vs C++, %d metamorphic), %d API cases, %.1fs ==="
          % (cv["cases"], cv["xchecked"], cv["metamorphic"], napi, time.time() - t0))
    print("coverage: msort-path=%d oversize(>32)=%d transfers=%d blocks(lo0=1)=%d empty-list-admit=%d probe-accepted=%d "
          "inconsistent-cmp=%d max_n=%d total_cmp=%d" % (cv["msort"], cv["oversize"], cv["transfers"], cv["lo0"], cv["p0"],
                                                         cv["probe_hit"], cv["inconsistent"], cv["max_n"], cv["cmp_total"]))
    kinds = {}
    for k, _ in rep.fail: kinds[k] = kinds.get(k, 0) + 1
    print("in-spec failures: %d %s" % (len(rep.fail), kinds or ""))
    for k, t in rep.claims[:10]: print("CLAIM[%s] %s" % (k, t))
    print("spec-claim violations: %d" % len(rep.claims))
    for k, t in rep.notes: print("NOTE[%s] %s" % (k, t))
    return 0 if not rep.fail else 1


if __name__ == "__main__":
    sys.exit(main())
