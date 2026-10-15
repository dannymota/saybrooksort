"""Check (3): Doob ablation -- random deal vs deterministic deals (round-robin, prefix).

Spec claims (Theorem D, design/spec.md):
  * any deterministic position-based deal admits inputs costing >= (12/7) n log2 n - O(n)
  * measured at n = 1e5, PROBE off:  round-robin/bands14 27.81n (1.82x of 15.27n),
    prefix/sorted 28.72n (1.88x), prefix/reversed 29.79n, prefix/organ-pipe 22.72n
  * "a deterministic deal is ... about 1.85x worse on adversarial inputs"
Inputs as in analysis/ablate.py / inv.py: bands14 = (13 - i mod 14) n + i (adversary for the
round-robin deal), prefixlow (first n/14 positions hold the smallest keys, rest random),
sorted, reversed, organ pipe; plus random as control. All runs PROBE off.
"""
import math
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from det_common import Saybrook, lf, update_results

sys.setrecursionlimit(10000)

DEALS = ["random", "roundrobin", "prefix"]
FAMS = ["random", "bands14", "prefixlow", "sorted", "reversed", "organ"]


def gen(name, n):
    rnd = random.Random(9)
    if name == "random":
        return [rnd.random() for _ in range(n)]
    if name == "bands14":
        return [(13 - (i % 14)) * n + i for i in range(n)]
    if name == "prefixlow":
        k = n // 14
        return list(range(k)) + [k + rnd.random() * n for _ in range(n - k)]
    if name == "sorted":
        return list(range(n))
    if name == "reversed":
        return list(range(n, 0, -1))
    if name == "organ":
        h = n // 2
        return list(range(h)) + list(range(n - h, 0, -1))
    raise ValueError(name)


def one(deal, fam, n, seed):
    keys = gen(fam, n)
    S = Saybrook(lambda a, b: a < b, seed=seed, PROBE=False, DEAL=deal)
    t0 = time.time()
    out = S.sort(keys)
    ok = out == sorted(keys) and S.permutation() == sorted(range(n), key=lambda i: keys[i])
    return dict(deal=deal, fam=fam, n=n, seed=seed, C=S.cmp, ok=ok, msort_groups=S.stats["msort_groups"],
                max_group=S.stats["max_group"], secs=round(time.time() - t0, 2))


def main():
    ns = [1000, 3000, 10000, 30000, 100000, 300000, 1000000]
    KEY = {("roundrobin", "bands14"), ("prefix", "sorted"), ("prefix", "reversed"), ("random", "random"), ("random", "bands14")}
    jobs = []
    for n in ns:
        seeds = [3, 4, 5] if n <= 100000 else [3]
        for deal in DEALS:
            for fam in FAMS:
                if deal == "random" and fam not in ("random", "bands14", "sorted") and n > 100000:
                    continue
                if n > 300000 and (deal, fam) not in KEY:
                    continue
                for s in seeds:
                    jobs.append((deal, fam, n, s))
    with ProcessPoolExecutor(6) as ex:
        res = list(ex.map(one, *zip(*jobs)))
    agg = {}
    for r in res:
        k = (r["deal"], r["fam"], r["n"])
        a = agg.setdefault(k, dict(C=[], ok=True, msort_groups=0, max_group=0))
        a["C"].append(r["C"]); a["ok"] &= r["ok"]
        a["msort_groups"] = max(a["msort_groups"], r["msort_groups"]); a["max_group"] = max(a["max_group"], r["max_group"])
    table = {}
    for (deal, fam, n), a in sorted(agg.items(), key=lambda kv: (kv[0][2], kv[0][0], kv[0][1])):
        Cm = sum(a["C"]) / len(a["C"])
        L = n * math.log2(n)
        rnd_ref = agg[("random", "random", n)]
        rnd_mean = sum(rnd_ref["C"]) / len(rnd_ref["C"])
        table["%s|%s|%d" % (deal, fam, n)] = dict(
            deal=deal, fam=fam, n=n, seeds=len(a["C"]), C_per_n=round(Cm / n, 3),
            ratio_to_random_deal=round(Cm / rnd_mean, 4),
            C_over_nlogn=round(Cm / L, 4),
            C_minus_12_7_nlogn_per_n=round((Cm - 12 / 7 * L) / n, 3),
            kappa=round((Cm - lf(n)) / n, 4), ok=a["ok"], msort_groups=a["msort_groups"], max_group=a["max_group"])
    # spec table at n = 1e5
    spec = {("roundrobin", "bands14"): 27.81, ("prefix", "sorted"): 28.72, ("prefix", "reversed"): 29.79,
            ("prefix", "organ"): 22.72, ("random", "random"): 15.27}
    spec_cmp = {}
    for (deal, fam), v in spec.items():
        t = table["%s|%s|%d" % (deal, fam, 100000)]
        spec_cmp["%s/%s" % (deal, fam)] = dict(spec_C_per_n=v, measured_C_per_n=t["C_per_n"],
                                               diff=round(t["C_per_n"] - v, 3), measured_ratio=t["ratio_to_random_deal"])
    # worst input per deterministic deal and n; lower-bound check
    worst = {}
    for deal in ("roundrobin", "prefix"):
        for n in ns:
            cands = [t for t in table.values() if t["deal"] == deal and t["n"] == n]
            w = max(cands, key=lambda t: t["C_per_n"])
            worst["%s|%d" % (deal, n)] = dict(worst_input=w["fam"], C_per_n=w["C_per_n"],
                                              ratio_to_random_deal=w["ratio_to_random_deal"],
                                              twelve_sevenths_nlogn_per_n=round(12 / 7 * math.log2(n), 3),
                                              C_minus_12_7_nlogn_per_n=w["C_minus_12_7_nlogn_per_n"],
                                              C_over_nlogn=w["C_over_nlogn"])
    # slope of C/n against log2 n on each deal's adversarial input (asymptotic coefficient of n log2 n)
    slopes = {}
    for deal, fam in (("roundrobin", "bands14"), ("prefix", "sorted"), ("prefix", "reversed"), ("random", "random")):
        pts = [(math.log2(n), table["%s|%s|%d" % (deal, fam, n)]["C_per_n"]) for n in ns if n >= 10000]
        mx = sum(p[0] for p in pts) / len(pts); my = sum(p[1] for p in pts) / len(pts)
        sl = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
        last2 = (pts[-1][1] - pts[-2][1]) / (pts[-1][0] - pts[-2][0])
        slopes["%s/%s" % (deal, fam)] = dict(fit_slope_dC_per_n_dlog2n_n_ge_1e4=round(sl, 3), last_segment_slope=round(last2, 3),
                                             note="includes +(13/14) per doubling of n from block classification "
                                                  "(log2 nb grows until nb = NBMAX at n ~ 2.9e7), wasted when all "
                                                  "non-Saybrook items fall in one block")
    ratio_vs_n = {"%s/%s" % (d, f): {n: table["%s|%s|%d" % (d, f, n)]["ratio_to_random_deal"] for n in ns}
                  for d, f in (("roundrobin", "bands14"), ("prefix", "sorted"), ("prefix", "reversed"))}
    random_deal_invariance = {n: {f: table["random|%s|%d" % (f, n)]["C_per_n"] for f in FAMS
                                  if "random|%s|%d" % (f, n) in table} for n in ns}
    payload = dict(
        claims=["deterministic deal ~1.85x worse on adversarial inputs (measured 1.82x rr/bands14, 1.88x prefix/sorted at 1e5)",
                "Theorem D: every deterministic position-based deal admits inputs with C >= (12/7) n log2 n - O(n)",
                "spec table at n=1e5: rr/bands14 27.81, prefix/sorted 28.72, prefix/reversed 29.79, prefix/organ 22.72, random 15.27"],
        all_outputs_correct=all(r["ok"] for r in res),
        spec_table_n1e5=spec_cmp,
        worst_input_per_deterministic_deal=worst,
        ratio_to_random_deal_vs_n=ratio_vs_n,
        asymptotic_slopes=slopes,
        random_deal_C_per_n_by_family=random_deal_invariance,
        table=table)
    update_results("3_doob_ablation", payload)
    import json
    print(json.dumps({k: v for k, v in payload.items() if k != "table"}, indent=1))
    for k, t in table.items():
        print("%-34s C/n=%7.3f ratio=%.3f C/nlogn=%.3f (C-12/7nlogn)/n=%7.3f msortG=%d maxG=%d ok=%s" % (
            k, t["C_per_n"], t["ratio_to_random_deal"], t["C_over_nlogn"], t["C_minus_12_7_nlogn_per_n"],
            t["msort_groups"], t["max_group"], t["ok"]))


if __name__ == "__main__":
    main()
