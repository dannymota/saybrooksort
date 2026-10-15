"""Lemma M (microcosm / exchangeability) and the per-round content of Theorem T, measured
on the instrumented Python reference (inst.Inst; saybrook.py unmodified), PROBE off.

Lemma M claims, for EVERY input, conditional on everything revealed before round c:
 (b) the gap-occupancy vector of the cohort is uniform over compositions of m into P'+1 parts
     (P' = P - lo0 list elements that can be searched; lo0 = 1 in blocks h >= 1);
 (c) P(G = k) = C(P'+m-k-1, P'-1) / C(P'+m, P'),  P(G >= k) = prod_{i<k} (m-i)/(P'+m-i) <= (m/(P'+m))^k;
 (d) each member's gap is uniform on {lo0..P}.
Theorem T's tower-property step claims E[round cost | past] = R(P', m) exactly, with search part
m*beta(P'+1) and Var(search) <= m(1+rho)/4; Theorem V gives a per-round variance bound; Theorem G
says groups > GMAX = 32 essentially never occur (observed max 9-12 at n = 1e5..1e6).

Experiments
 A. n = 28 and 42 (K=14, N0=13, flat): full chi-square over ALL compositions, every top-level round,
    inputs rotating over 5 families.
 B. n = 20000 flat (NBMAX=1): marginal law (c), tails, member-gap uniformity (d), per-round cost
    vs R(P', m), per-round variance, founding/Branford/merge components, max group, moves.
 C. n = 20000 blocked default (nb = 4) and ALPHA = 16 (nb = 64): the same with lo0 = 1 rounds.

Member-gap uniformity (d) uses ONE uniformly chosen member per round (conditionally uniform given the
past, hence i.i.d. U(0,1) after randomized PIT). The member choice must be drawn from an independent
stream per worker chunk: with a shared stream, the same cohort index is picked in every chunk, and on
inputs whose order correlates with rank (sorted, bands14, ...) that clusters the samples and makes KS
reject spuriously (this happened in a first run; it is a test artifact, not an algorithm defect).
"""
import math
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool

import numpy as np

from common import (update_results, chi2_gof, ks_uniform, WORKERS, norm_two_sided, chi2_sf, var_ci)
import driver as D
from inst import Inst
from exact import R as R_exact, beta, make, Mg

KMAX = 64
FAMS = ["random", "sorted", "bands14", "all_equal", "strings", "organ_pipe", "few_unique", "reversed"]
GMAX = 32


_pmf_cache = {}


def occ_pmf(Pp, m):
    """P(G = k), k = 0..KMAX-1 (last cell = tail mass), for one gap of a uniform composition of m
    into Pp+1 parts."""
    key = (Pp, m)
    if key in _pmf_cache:
        return _pmf_cache[key]
    out = np.zeros(KMAX)
    if Pp == 0:
        out[min(m, KMAX - 1)] = 1.0
    else:
        lg = math.lgamma
        lC = lambda a, b: lg(a + 1) - lg(b + 1) - lg(a - b + 1)
        den = lC(Pp + m, Pp)
        for k in range(0, min(m, KMAX - 2) + 1):
            out[k] = math.exp(lC(Pp + m - k - 1, Pp - 1) - den)
        s = out.sum()
        out[KMAX - 1] += max(0.0, 1.0 - s)
    _pmf_cache[key] = out
    return out


def tail_exact(Pp, m, k):
    p = 1.0
    for i in range(k):
        if m - i <= 0:
            return 0.0
        p *= (m - i) / (Pp + m - i)
    return p


_R_cache = {}


def R_of(Pp, m):
    key = (Pp, m)
    if key not in _R_cache:
        _R_cache[key] = (R_exact(Pp, m, GMAX), m * beta(Pp + 1) if Pp >= 0 else 0.0)
    return _R_cache[key]


def deep_frac(M):
    d = M.bit_length() - 1
    return 2 * (M - (1 << d)) / M      # fraction of the M outcomes at depth d+1


def _keys(fam, n):
    return D.keys_for(fam, n)


# --------------------------------------------------------------- experiment A
def worker_comp(args):
    n, runs, seed0 = args
    comp = defaultdict(Counter)
    tot = []
    cache = {}
    for r in runs:
        fam = FAMS[r % 5]
        if fam not in cache:
            cache[fam] = _keys(fam, n)
        S = Inst(lambda a, b: a < b, seed=seed0 + r, K=14, N0=13, NBMAX=1, PROBE=False)
        S.sort(cache[fam])
        c = 2
        for (d, base, P, m, lo0, g, s, z) in S.rounds:
            if d == 1:
                occ = tuple(np.bincount(g, minlength=P - lo0 + 1).tolist())
                comp[(c, P - lo0, m)][occ] += 1
                c += 1
        tot.append(S.cmp)
    return comp, tot


def experiment_A(pool, n, T):
    chunks = WORKERS * 4
    per = T // chunks
    parts = pool.map(worker_comp, [(n, range(i * per, (i + 1) * per), 31_000_000 + 1000 * n) for i in range(chunks)])
    comp = defaultdict(Counter)
    tot = []
    for cpart, t in parts:
        for k, v in cpart.items():
            comp[k].update(v)
        tot += t
    rows = []
    for (c, Pp, m), cnt in sorted(comp.items()):
        Ttot = sum(cnt.values())
        ncomp = math.comb(Pp + m, m)
        exp = Ttot / ncomp
        obs = list(cnt.values()) + [0] * (ncomp - len(cnt))
        bad = sum(v for k, v in cnt.items() if sum(k) != m or len(k) != Pp + 1)
        chi = sum((o - exp) ** 2 / exp for o in obs)
        df = ncomp - 1
        rows.append({"round": c, "P_prime": Pp, "m": m, "compositions": ncomp, "samples": Ttot, "seen": len(cnt),
                     "invalid": bad, "chi2": chi, "df": df, "p": chi2_sf(chi, df), "z": (chi - df) / math.sqrt(2 * df),
                     "expected_per_cell": exp})
    tot = np.array(tot, dtype=float)
    Cx = make(N0=13)(n)
    se = tot.std(ddof=1) / math.sqrt(len(tot))
    return {"n": n, "config": "K=14,N0=13,NBMAX=1,PROBE off; inputs rotate over " + ",".join(FAMS[:5]),
            "rounds": rows, "min_p": min(r["p"] for r in rows),
            "mean_C": tot.mean(), "exact_C": Cx, "z_mean_vs_exact": (tot.mean() - Cx) / se}


# ----------------------------------------------------------- experiments B, C
def worker_big(args):
    n, params, runs, seed0, top_detail = args
    rng = np.random.default_rng([seed0, runs[0], 17])   # distinct stream per chunk (independent member picks)
    acc = {}

    def G(name):
        if name not in acc:
            acc[name] = {"occ_obs": np.zeros(KMAX), "occ_exp": np.zeros(KMAX), "edge_obs": np.zeros(KMAX),
                         "edge_exp": np.zeros(KMAX), "tail_bound": np.zeros(KMAX), "u": [], "rounds": 0,
                         "gaps": 0, "members": 0}
        return acc[name]
    per_run = defaultdict(list)
    top = defaultdict(lambda: {"Z": [], "S": [], "member_counts": None})
    cache = {}
    ks = np.arange(KMAX)
    for r in runs:
        fam = FAMS[r % len(FAMS)]
        if fam not in cache:
            cache[fam] = _keys(fam, n)
        S = Inst(lambda a, b: a < b, seed=seed0 + r, PROBE=False, verify=(r == runs[0]), **params)
        S.sort(cache[fam])
        dz = ds = 0.0
        ztop = 0
        c = 2
        for (d, base, P, m, lo0, g, s, z) in S.rounds:
            Pp = P - lo0
            name = f"depth{'1' if d == 1 else '2+'}_lo0={lo0}"
            a = G(name)
            occ = np.bincount(g, minlength=Pp + 1)
            h = np.bincount(np.minimum(occ, KMAX - 1), minlength=KMAX)
            pmf = occ_pmf(Pp, m)
            a["occ_obs"] += h
            a["occ_exp"] += (Pp + 1) * pmf
            a["edge_obs"][min(occ[0], KMAX - 1)] += 1
            a["edge_obs"][min(occ[-1], KMAX - 1)] += 1
            a["edge_exp"] += 2 * pmf
            a["tail_bound"] += (Pp + 1) * (m / (Pp + m)) ** ks if Pp + m > 0 else 0
            j = int(rng.integers(m))
            a["u"].append((g[j] + rng.random()) / (Pp + 1))
            a["rounds"] += 1; a["gaps"] += Pp + 1; a["members"] += m
            Rv, Sv = R_of(Pp, m)
            dz += z - Rv; ds += s - Sv
            if d == 1:
                ztop += z
                if top_detail and lo0 == 0:
                    t = top[(c, Pp, m)]
                    t["Z"].append(z); t["S"].append(s)
                    mc = np.bincount(g, minlength=Pp + 1)
                    t["member_counts"] = mc if t["member_counts"] is None else t["member_counts"] + mc
                    c += 1
        ch = [x for x in S.children if x[0] == 2]
        csay = [x[3] for x in ch if x[1] == 0]                      # founding call starts at lo = 0
        cbr = sum(x[3] for x in ch if x[1] != 0)                    # Branford call(s)
        per_run["C"].append(S.cmp)
        per_run["dZ"].append(dz); per_run["dS"].append(ds)
        per_run["C_S"].append(csay[0] if csay else 0)
        per_run["C_B"].append(cbr)
        per_run["C_rest_top"].append(S.cmp - (csay[0] if csay else 0) - cbr - ztop)
        per_run["max_group"].append(S.stats["max_group"])
        per_run["msort_groups"].append(S.stats["msort_groups"])
        per_run["moves"].append(S.moves); per_run["draws"].append(S.rng.draws)
    return acc, dict(per_run), {k: dict(v) for k, v in top.items()}


def experiment_big(pool, n, params, T, seed0, top_detail):
    chunks = WORKERS * 4
    per = max(1, T // chunks)
    parts = pool.map(worker_big, [(n, params, list(range(i * per, (i + 1) * per)), seed0, top_detail)
                                  for i in range(chunks)])
    acc, per_run, top = {}, defaultdict(list), {}
    for a, pr, tp in parts:
        for k, v in a.items():
            if k not in acc:
                acc[k] = v
            else:
                for f in ("occ_obs", "occ_exp", "edge_obs", "edge_exp", "tail_bound"):
                    acc[k][f] += v[f]
                acc[k]["u"] += v["u"]
                for f in ("rounds", "gaps", "members"):
                    acc[k][f] += v[f]
        for k, v in pr.items():
            per_run[k] += v
        for k, v in tp.items():
            if k not in top:
                top[k] = {"Z": list(v["Z"]), "S": list(v["S"]), "member_counts": v["member_counts"]}
            else:
                top[k]["Z"] += v["Z"]; top[k]["S"] += v["S"]
                top[k]["member_counts"] = top[k]["member_counts"] + v["member_counts"]
    runs = len(per_run["C"])
    res = {"n": n, "params": params, "runs": runs, "inputs": "rotating over " + ",".join(FAMS), "groups": {}}
    for name, a in sorted(acc.items()):
        occ = chi2_gof(a["occ_obs"], a["occ_exp"], ddof=1)          # df = cells - 2 (count + sum constraints)
        edge = chi2_gof(a["edge_obs"], a["edge_exp"])
        obs_tail = a["occ_obs"][::-1].cumsum()[::-1]
        exp_tail = a["occ_exp"][::-1].cumsum()[::-1]
        tails = []
        for k in range(1, 16):
            if exp_tail[k] < 1e-9 and obs_tail[k] == 0:
                break
            tails.append({"k": k, "obs_frac": obs_tail[k] / a["gaps"], "exact_frac": exp_tail[k] / a["gaps"],
                          "bound_frac": a["tail_bound"][k] / a["gaps"],
                          "obs_le_bound": bool(obs_tail[k] <= a["tail_bound"][k] + 3 * math.sqrt(max(a["tail_bound"][k], 1)))})
        u = np.array(a["u"])
        hist = np.bincount(np.minimum((u * 20).astype(int), 19), minlength=20)
        res["groups"][name] = {
            "rounds": a["rounds"], "gaps": a["gaps"], "members": a["members"],
            "occupancy_chi2": occ, "edge_gap_chi2": edge,
            "occupancy_obs_vs_exp_first8": [[float(a["occ_obs"][k]), float(a["occ_exp"][k])] for k in range(8)],
            "max_occupancy_seen": int(np.flatnonzero(a["occ_obs"]).max()),
            "tail_P_G_ge_k": tails,
            "tail_bound_holds_all_k": all(t["obs_le_bound"] for t in tails),
            "member_gap_uniform_ks": ks_uniform(u),
            "member_gap_uniform_chi2_20bins": chi2_gof(hist, np.full(20, len(u) / 20.0)),
        }
        print(f"  [{name}] rounds={a['rounds']} occ chi2 p={occ['p']:.3f} edge p={edge['p']:.3f} "
              f"KS(u) p={res['groups'][name]['member_gap_uniform_ks']['p']:.3f}", flush=True)
    dz = np.array(per_run["dZ"]); dsr = np.array(per_run["dS"])
    res["round_cost_vs_R"] = {
        "mean_sum_Z_minus_R_per_run": dz.mean(), "se": dz.std(ddof=1) / math.sqrt(runs),
        "z": dz.mean() / (dz.std(ddof=1) / math.sqrt(runs)),
        "mean_sum_S_minus_m_beta_per_run": dsr.mean(), "se_S": dsr.std(ddof=1) / math.sqrt(runs),
        "z_S": dsr.mean() / (dsr.std(ddof=1) / math.sqrt(runs))}
    print("  round cost vs R:", res["round_cost_vs_R"], flush=True)
    Cn = np.array(per_run["C"], dtype=float)
    mg = np.array(per_run["max_group"])
    res["max_group"] = {"max": int(mg.max()), "mean": mg.mean(), "hist": {int(k): int(v) for k, v in zip(*np.unique(mg, return_counts=True))},
                        "msort_groups_total": int(np.sum(per_run["msort_groups"]))}
    res["moves_per_element"] = {"mean": np.mean(per_run["moves"]) / n, "min": np.min(per_run["moves"]) / n,
                                "max": np.max(per_run["moves"]) / n}
    res["draws_per_element_python"] = np.mean(per_run["draws"]) / n
    res["mean_C_over_n"] = Cn.mean() / n
    if params.get("NBMAX") == 1:
        C = make()
        q, r = divmod(n, 14)
        t = [q + (1 if c >= 14 - r else 0) for c in range(14)]
        comp = {}
        for key, ex in (("C_S", C(t[0])), ("C_B", C(t[1])), ("C_rest_top", Mg(t[0], t[1]))):
            v = np.array(per_run[key], dtype=float)
            se = v.std(ddof=1) / math.sqrt(runs)
            comp[key] = {"mean": v.mean(), "exact": ex, "se": se, "z": (v.mean() - ex) / se if se > 0 else 0.0}
        comp["C_rest_top"]["meaning"] = "top-level Quadrangle merge (flat: no classification, PROBE off)"
        se = Cn.std(ddof=1) / math.sqrt(runs)
        comp["C_total"] = {"mean": Cn.mean(), "exact": C(n), "se": se, "z": (Cn.mean() - C(n)) / se}
        res["components_vs_exact"] = comp
        print("  components:", comp, flush=True)
    if top:
        rows = []
        for (c, Pp, m), v in sorted(top.items()):
            Z = np.array(v["Z"], dtype=float); Sx = np.array(v["S"], dtype=float)
            Rv, Sv = R_of(Pp, m)
            rho = m / (Pp + 1)
            f = deep_frac(Pp + 1)
            bb = m * f * (1 - f) * (Pp + 1 + m) / (Pp + 2)      # exact Beta-binomial Var(search)
            mc = v["member_counts"]
            cfac = (Pp + 2) / (Pp + 1 + m)
            expc = len(Z) * m / (Pp + 1)
            X2 = float(((mc - expc) ** 2).sum() / expc) * cfac
            rows.append({"round": c, "P": Pp, "m": m, "rho": rho, "runs": len(Z),
                         "mean_Z": Z.mean(), "R_exact": Rv, "z_Z": (Z.mean() - Rv) / (Z.std(ddof=1) / math.sqrt(len(Z))),
                         "mean_S": Sx.mean(), "m_beta": Sv, "z_S": (Sx.mean() - Sv) / (Sx.std(ddof=1) / math.sqrt(len(Z))),
                         "var_S": Sx.var(ddof=1), "var_S_ci95": list(var_ci(Sx)[2]), "var_S_betabinomial_exact": bb,
                         "z_var_S_vs_betabinomial": (Sx.var(ddof=1) - bb) / var_ci(Sx)[1],
                         "var_S_bound_m(1+rho)/4": m * (1 + rho) / 4,
                         "var_Z_per_member": Z.var(ddof=1) / m,
                         "member_gap_chi2_scaled": {"stat": X2, "df": Pp, "p": chi2_sf(X2, Pp), "z": (X2 - Pp) / math.sqrt(2 * Pp)}})
        res["top_rounds_flat"] = rows
        res["top_rounds_summary"] = {
            "max_abs_z_Z": max(abs(r["z_Z"]) for r in rows), "max_abs_z_S": max(abs(r["z_S"]) for r in rows),
            "var_S_point_le_bound_all": all(r["var_S"] <= r["var_S_bound_m(1+rho)/4"] for r in rows),
            "var_S_ci_lower_le_bound_all": all(r["var_S_ci95"][0] <= r["var_S_bound_m(1+rho)/4"] for r in rows),
            "max_abs_z_var_S_vs_betabinomial": max(abs(r["z_var_S_vs_betabinomial"]) for r in rows),
            "min_member_gap_p": min(r["member_gap_chi2_scaled"]["p"] for r in rows),
            "var_Z_per_member_range": [min(r["var_Z_per_member"] for r in rows), max(r["var_Z_per_member"] for r in rows)]}
        print("  top rounds:", res["top_rounds_summary"], flush=True)
    return res


def main():
    scale = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
    t0 = time.time()
    out = {}
    with Pool(WORKERS) as pool:
        out["A_full_compositions"] = []
        for n, T in [(28, 160000), (42, 160000)]:
            r = experiment_A(pool, n, int(T * scale))
            out["A_full_compositions"].append(r)
            print(f"A n={n}: min p={r['min_p']:.4f} z_mean={r['z_mean_vs_exact']:+.2f}",
                  [(x['round'], round(x['p'], 3)) for x in r['rounds']], flush=True)
        print("B flat n=20000", flush=True)
        out["B_flat_20000"] = experiment_big(pool, 20000, dict(NBMAX=1), int(2400 * scale), 41_000_000, True)
        print("C blocked n=20000 (nb=4)", flush=True)
        out["C_blocked_20000"] = experiment_big(pool, 20000, dict(), int(1200 * scale), 42_000_000, False)
        print("C2 blocked n=20000 ALPHA=16 (nb=64)", flush=True)
        out["C2_blocked_20000_alpha16"] = experiment_big(pool, 20000, dict(ALPHA=16), int(800 * scale), 43_000_000, False)
    ps = [r["p"] for a in out["A_full_compositions"] for r in a["rounds"]]
    for k in ("B_flat_20000", "C_blocked_20000", "C2_blocked_20000_alpha16"):
        for g in out[k]["groups"].values():
            ps += [g["occupancy_chi2"]["p"], g["edge_gap_chi2"]["p"], g["member_gap_uniform_ks"]["p"],
                   g["member_gap_uniform_chi2_20bins"]["p"]]
    out["summary"] = {"n_tests": len(ps), "min_p": min(ps), "bonferroni_threshold_0.05": 0.05 / len(ps),
                      "all_p": ps,
                      "pvalue_uniformity": ks_uniform(ps)}
    out["wall_seconds"] = time.time() - t0
    update_results("lemma_M_and_round_law", out)
    print("summary", out["summary"])


if __name__ == "__main__":
    main()
