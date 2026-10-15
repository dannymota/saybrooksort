"""Shared helpers for the probabilistic checks (no scipy available: the needed
distribution functions and two-sample tests are implemented here with numpy).

Every check script writes one section of analysis/results/probabilistic.json via
update_results(); the file is read-modify-written under an fcntl lock so the
scripts can run concurrently.
"""
from __future__ import annotations

import fcntl
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ANALYSIS = os.path.join(ROOT, "analysis")
RESULTS = os.path.join(ANALYSIS, "results", "probabilistic.json")
for p in (ROOT, ANALYSIS):
    if p not in sys.path:
        sys.path.insert(0, p)

SCRATCH = os.environ.get("SB_SCRATCH") or os.path.join(ROOT, "build", "checks_scratch")
os.makedirs(SCRATCH, exist_ok=True)

WORKERS = int(os.environ.get("SB_WORKERS", "8"))


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        if math.isnan(f) or math.isinf(f):
            return str(f)
        return f
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    return o


def update_results(section, data):
    """Write data under key `section` of probabilistic.json (locked read-modify-write)."""
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    lock = os.path.join(SCRATCH, "probabilistic.json.lock")   # keep analysis/results clean
    with open(lock, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            cur = {}
            if os.path.exists(RESULTS):
                with open(RESULTS) as f:
                    try:
                        cur = json.load(f)
                    except json.JSONDecodeError:
                        cur = {}
            cur[section] = _clean(data)
            tmp = RESULTS + ".tmp"
            with open(tmp, "w") as f:
                json.dump(cur, f, indent=1, sort_keys=False)
            os.replace(tmp, RESULTS)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


# ----------------------------------------------------------------- distributions
def norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def norm_two_sided(z):
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gser(a, x):
    s = term = 1.0 / a
    ap = a
    for _ in range(100000):
        ap += 1.0
        term *= x / ap
        s += term
        if abs(term) < abs(s) * 1e-15:
            break
    return s * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gcf(a, x):
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 100000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny: d = tiny
        c = b + an / c
        if abs(c) < tiny: c = tiny
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gammaincc(a, x):
    """Regularized upper incomplete gamma Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gser(a, x)
    return _gcf(a, x)


def chi2_sf(x, df):
    return gammaincc(df / 2.0, x / 2.0)


def binom_logpmf(k, n, p):
    if k < 0 or k > n:
        return -math.inf
    return (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
            + (k * math.log(p) if k else 0.0) + ((n - k) * math.log1p(-p) if n - k else 0.0))


def chi2_gof(obs, exp, min_exp=5.0, ddof=0):
    """Pearson chi-square goodness of fit; cells with expected < min_exp are pooled
    (in order) so that every pooled cell has expected >= min_exp."""
    obs = np.asarray(obs, dtype=float)
    exp = np.asarray(exp, dtype=float)
    O, E = [], []
    ao = ae = 0.0
    for o, e in zip(obs, exp):
        ao += o; ae += e
        if ae >= min_exp:
            O.append(ao); E.append(ae); ao = ae = 0.0
    if ae > 0 or ao > 0:
        if E:
            O[-1] += ao; E[-1] += ae
        else:
            O.append(ao); E.append(ae)
    O = np.array(O); E = np.array(E)
    stat = float(((O - E) ** 2 / E).sum())
    df = len(O) - 1 - ddof
    return {"chi2": stat, "df": int(df), "p": chi2_sf(stat, df) if df > 0 else float("nan"),
            "z": (stat - df) / math.sqrt(2 * df) if df > 0 else float("nan"), "cells": int(len(O))}


# ------------------------------------------------------- two-sample tests (exact-ish)
def kolmogorov_sf(lam):
    if lam <= 0:
        return 1.0
    s = 0.0
    for j in range(1, 200):
        t = 2 * (-1) ** (j - 1) * math.exp(-2 * j * j * lam * lam)
        s += t
        if abs(t) < 1e-16:
            break
    return min(1.0, max(0.0, s))


def _prep_pooled(x, y):
    x = np.asarray(x, dtype=float); y = np.asarray(y, dtype=float)
    pooled = np.concatenate([x, y])
    order = np.argsort(pooled, kind="mergesort")
    v = pooled[order]
    starts = np.flatnonzero(np.r_[True, v[1:] != v[:-1]])
    lens = np.diff(np.r_[starts, len(v)])
    lab = np.r_[np.ones(len(x)), np.zeros(len(y))][order]   # 1 = sample x, in sorted order
    return v, starts, lens, lab


def _ks_from_lab(lab2d, starts, nx, ny):
    f1 = np.add.reduceat(lab2d, starts, axis=1)
    lens = np.diff(np.r_[starts, lab2d.shape[1]])
    c1 = np.cumsum(f1, axis=1) / nx
    c2 = np.cumsum(lens[None, :] - f1, axis=1) / ny
    return np.abs(c1 - c2).max(axis=1)


def _ad_from_lab(lab2d, starts, lens, nx, ny):
    """Scholz-Stephens (1987) k-sample A^2_akN (version for ties), k = 2."""
    N = nx + ny
    f1 = np.add.reduceat(lab2d, starts, axis=1)          # (P, L)
    f2 = lens[None, :] - f1
    B = np.cumsum(lens) - lens / 2.0                      # (L,)
    M1 = np.cumsum(f1, axis=1) - f1 / 2.0
    M2 = np.cumsum(f2, axis=1) - f2 / 2.0
    den = B * (N - B) - N * lens / 4.0
    ok = den > 0
    l = lens[ok]; B = B[ok]; den = den[ok]
    s1 = (l[None, :] * (N * M1[:, ok] - nx * B[None, :]) ** 2 / den[None, :]).sum(axis=1) / nx
    s2 = (l[None, :] * (N * M2[:, ok] - ny * B[None, :]) ** 2 / den[None, :]).sum(axis=1) / ny
    return (N - 1) / (N * N) * (s1 + s2)


def ad_sigma(ns):
    """Std. dev. of A^2_kN under H0 (Scholz-Stephens), for standardizing."""
    k = len(ns); N = sum(ns)
    H = sum(1.0 / n for n in ns)
    hs = np.cumsum(1.0 / np.arange(1, N))           # hs[i-1] = h_i
    h = float(hs[-1])                                 # h_{N-1}
    i = np.arange(1, N - 1)
    g = float(((h - hs[i - 1]) / (N - i)).sum())      # sum_{i<j<N} 1/((N-i) j)
    a = (4 * g - 6) * (k - 1) + (10 - 6 * g) * H
    b = (2 * g - 4) * k ** 2 + 8 * h * k + (2 * g - 14 * h - 4) * H - 8 * h + 4 * g - 6
    c = (6 * h + 2 * g - 2) * k ** 2 + (4 * h - 4 * g + 6) * k + (2 * h - 6) * H + 4 * h
    d = (2 * h + 6) * k ** 2 - 4 * h * k
    var = (a * N ** 3 + b * N ** 2 + c * N + d) / ((N - 1) * (N - 2) * (N - 3))
    return math.sqrt(var)


def two_sample(x, y, perms=2000, seed=0):
    """KS and Anderson-Darling two-sample tests with permutation p-values
    (valid with ties) plus the asymptotic KS p-value (conservative with ties)."""
    x = np.asarray(x, dtype=float); y = np.asarray(y, dtype=float)
    nx, ny = len(x), len(y)
    v, starts, lens, lab = _prep_pooled(x, y)
    D = float(_ks_from_lab(lab[None, :], starts, nx, ny)[0])
    A = float(_ad_from_lab(lab[None, :], starts, lens, nx, ny)[0])
    rng = np.random.default_rng(seed)
    cntD = cntA = 0
    done = 0
    while done < perms:
        b = min(250, perms - done)
        L = np.array([rng.permutation(lab) for _ in range(b)])
        Dp = _ks_from_lab(L, starts, nx, ny)
        Ap = _ad_from_lab(L, starts, lens, nx, ny)
        cntD += int((Dp >= D - 1e-12).sum()); cntA += int((Ap >= A - 1e-12).sum())
        done += b
    ne = nx * ny / (nx + ny)
    lam = (math.sqrt(ne) + 0.12 + 0.11 / math.sqrt(ne)) * D
    sig = ad_sigma([nx, ny])
    return {"n_x": nx, "n_y": ny, "ks_D": D, "ks_p_asymptotic": kolmogorov_sf(lam),
            "ks_p_perm": (cntD + 1) / (perms + 1), "ad_A2": A, "ad_T": (A - 1.0) / sig,
            "ad_p_perm": (cntA + 1) / (perms + 1), "perms": perms}


def welch_z(x, y):
    x = np.asarray(x, dtype=float); y = np.asarray(y, dtype=float)
    se = math.sqrt(x.var(ddof=1) / len(x) + y.var(ddof=1) / len(y))
    z = (x.mean() - y.mean()) / se if se > 0 else 0.0
    return z, norm_two_sided(z)


def var_ci(x, conf_z=1.96):
    """Sample variance with an asymptotic (kurtosis-corrected) CI."""
    x = np.asarray(x, dtype=float)
    S = len(x)
    m = x.mean()
    s2 = x.var(ddof=1)
    m4 = ((x - m) ** 4).mean()
    v = (m4 - s2 * s2 * (S - 3) / (S - 1)) / S
    se = math.sqrt(max(v, 0.0))
    return s2, se, (s2 - conf_z * se, s2 + conf_z * se)


def ks_uniform(u):
    """One-sample KS of u against U(0,1), asymptotic p-value."""
    u = np.sort(np.asarray(u, dtype=float))
    n = len(u)
    i = np.arange(1, n + 1)
    D = max((i / n - u).max(), (u - (i - 1) / n).max())
    lam = (math.sqrt(n) + 0.12 + 0.11 / math.sqrt(n)) * D
    return {"n": n, "D": float(D), "p": kolmogorov_sf(lam)}


def fisher_combine(ps):
    ps = [max(p, 1e-300) for p in ps]
    stat = -2 * sum(math.log(p) for p in ps)
    return {"stat": stat, "df": 2 * len(ps), "p": chi2_sf(stat, 2 * len(ps))}


def lf(n):
    return math.lgamma(n + 1) / math.log(2)
