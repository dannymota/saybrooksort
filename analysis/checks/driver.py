"""Input families + the C++ comparison-counting fast path (count_driver.cpp).

run_counts(family, n, seed0, nseeds, **params) returns an int64 array with columns
(seed, comparisons, rng_draws, transfers, msort_groups), computed by the C++ header,
which makes the identical less()/RNG sequence as saybrook.py. crosscheck() verifies
that identity on the exact inputs used here.
"""
from __future__ import annotations

import hashlib
import os
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from common import HERE, ROOT, SCRATCH, WORKERS

import inputs as IN  # noqa: E402  (ROOT is on sys.path via common)

BIN = os.path.join(SCRATCH, "count_driver")
DATA = os.path.join(SCRATCH, "keys")
CACHE = os.path.join(SCRATCH, "cache")
os.makedirs(DATA, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)

DEFAULT = dict(K=14, N0=32, ALPHA=256, NBMAX=4096, GMAX=32, PROBE=1)


def bands14(n, seed=0):
    """Adversary for the round-robin deal (as in analysis/inv.py)."""
    return [(13 - (i % 14)) * n + i for i in range(n)]


def strings(n, seed=0):
    """Random short strings over a 3-letter alphabet (many duplicates, long common prefixes)."""
    r = random.Random(1000 + seed)
    return ["k" + "".join(r.choice("abc") for _ in range(r.randint(3, 9))) for _ in range(n)]


def random_b(n, seed=0):
    """An independent second random permutation (null control for the two-sample tests)."""
    return IN.random_perm(n, seed + 7919)


FAMILIES = dict(IN.FAMILIES)
FAMILIES["bands14"] = bands14
FAMILIES["strings"] = strings
FAMILIES["random_b"] = random_b


def keys_for(family, n, inst=0):
    return FAMILIES[family](n, inst)


def build():
    src = os.path.join(HERE, "count_driver.cpp")
    hdr = os.path.join(ROOT, "saybrook.hpp")
    if (not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(src)
            or os.path.getmtime(BIN) < os.path.getmtime(hdr)):
        subprocess.check_call(["clang++", "-std=c++17", "-O2", src, "-o", BIN])
    return BIN


def keyfile(family, n, inst=0):
    keys = keys_for(family, n, inst)
    typ = "str" if isinstance(keys[0], str) else "int"
    body = "\n".join(map(str, keys))
    h = hashlib.sha1(body.encode()).hexdigest()[:12]
    path = os.path.join(DATA, f"{family}_{n}_{inst}_{h}.txt")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(f"{typ}\n{n}\n{body}\n")
    return path


def _run_chunk(args):
    path, s0, ns, p = args
    out = subprocess.run([BIN, path, str(s0), str(ns), str(p["K"]), str(p["N0"]), str(p["ALPHA"]),
                          str(p["NBMAX"]), str(p["GMAX"]), str(int(p["PROBE"]))],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"count_driver failed ({out.returncode}): {out.stderr.strip()} args={args}")
    rows = [list(map(int, ln.split())) for ln in out.stdout.strip().splitlines()]
    return rows


def run_counts(family, n, seed0, nseeds, inst=0, chunk=None, **params):
    build()
    p = dict(DEFAULT); p.update(params)
    path = keyfile(family, n, inst)
    tag = hashlib.sha1(f"{os.path.basename(path)}|{seed0}|{nseeds}|{sorted(p.items())}".encode()).hexdigest()[:16]
    cp = os.path.join(CACHE, f"{family}_{n}_{tag}.npy")
    if os.path.exists(cp):
        return np.load(cp)
    if chunk is None:
        chunk = max(1, min(200, nseeds // (2 * WORKERS) or 1))
    jobs = [(path, s, min(chunk, seed0 + nseeds - s), p) for s in range(seed0, seed0 + nseeds, chunk)]
    with ThreadPoolExecutor(WORKERS) as ex:
        rows = [r for part in ex.map(_run_chunk, jobs) for r in part]
    arr = np.array(rows, dtype=np.int64)
    assert len(arr) == nseeds
    np.save(cp, arr)
    return arr


def crosscheck(family, n, seeds, inst=0, **params):
    """Python reference vs C++ driver on the same keys/seeds: comparisons, draws, transfers."""
    from saybrook import Saybrook
    p = dict(DEFAULT); p.update(params)
    keys = keys_for(family, n, inst)
    res = []
    for s in seeds:
        S = Saybrook(lambda a, b: a < b, seed=s, K=p["K"], N0=p["N0"], ALPHA=p["ALPHA"], NBMAX=p["NBMAX"],
                     GMAX=p["GMAX"], PROBE=bool(p["PROBE"]))
        out = S.sort(keys)
        assert out == sorted(keys)
        cpp = _run_chunk((keyfile(family, n, inst), s, 1, p))[0]
        res.append((S.cmp, S.rng.draws, S.stats["transfers"]) == (cpp[1], cpp[2], cpp[3]))
    return all(res), len(res)
