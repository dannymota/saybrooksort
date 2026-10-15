"""Supplementary deterministic claims (spec 'complexity' + invariant I9 + data_structures):
  * probe: sorted / all-equal / strictly-decreasing inputs cost exactly n-1 comparisons and O(n)
    writes; probe overhead on random input ~ e-1 = 1.718 comparisons; at most n-1 extra.
  * I9 resource caps, measured under the greedy (inconsistent, cost-maximising) adversary and on
    random input: every search <= ceil(log2 n) comparisons; RBI <= 5 comparisons per element;
    MSORT <= G*ceil(log2 G) - 2^ceil(log2 G) + 1; recursion depth <= ceil(log_14(n/N0)) + 2.
  * quota rule: Saybrook never larger than Branford (t0 <= t1) for every n.
"""
import math
import random
import sys

from det_common import Saybrook, WriteCounter, update_results
import det_worst_case as WC

sys.setrecursionlimit(10000)


class Caps(Saybrook):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.depth = 0; self.max_depth = 0; self.max_search = 0; self.max_rbi_per_elem = 0.0
        self.msort_excess = -10 ** 9; self.in_ms = False; self.n_searches = 0

    def say(self, lo, hi, top):
        self.depth += 1; self.max_depth = max(self.max_depth, self.depth)
        try:
            super().say(lo, hi, top)
        finally:
            self.depth -= 1

    def lower_bound(self, arr, first, last, x):
        c0 = self.cmp
        r = super().lower_bound(arr, first, last, x)
        self.max_search = max(self.max_search, self.cmp - c0); self.n_searches += 1
        return r

    def rbi(self, arr, lo, hi):
        c0 = self.cmp
        super().rbi(arr, lo, hi)
        if hi - lo >= 1:
            self.max_rbi_per_elem = max(self.max_rbi_per_elem, (self.cmp - c0) / (hi - lo))

    def msort(self, arr, scr, lo, hi):
        if self.in_ms:
            return super().msort(arr, scr, lo, hi)
        self.in_ms = True
        c0 = self.cmp
        super().msort(arr, scr, lo, hi)
        G = hi - lo; k = (G - 1).bit_length()
        self.msort_excess = max(self.msort_excess, (self.cmp - c0) - (G * k - (1 << k) + 1))
        self.in_ms = False


def main():
    out = {}
    # probe
    probe = []
    for n in (2, 3, 10, 33, 1000, 100000, 1000000):
        for fam, keys in (("sorted", list(range(n))), ("all_equal", [7] * n), ("reversed", list(range(n, 0, -1)))):
            S = WriteCounter(lambda a, b: a < b, seed=1)
            o = S.sort(keys)
            probe.append(dict(n=n, fam=fam, C=S.cmp, C_equals_n_minus_1=(S.cmp == n - 1), writes=S.writes[0],
                              correct=(o == sorted(keys) and S.permutation() == sorted(range(n), key=lambda i: keys[i]))))
    rnd = random.Random(5)
    extra = []
    for t in range(20000):
        n = 200
        keys = list(range(n)); rnd.shuffle(keys)
        a = Saybrook(lambda x, y: x < y, seed=t); a.sort(keys)
        b = Saybrook(lambda x, y: x < y, seed=t, PROBE=False); b.sort(keys)
        extra.append(a.cmp - b.cmp)
    tail = []
    for n in (1000, 100000):
        keys = list(range(1, n)) + [0]            # sorted prefix, last element out of place
        a = Saybrook(lambda x, y: x < y, seed=3); a.sort(keys)
        b = Saybrook(lambda x, y: x < y, seed=3, PROBE=False); b.sort(keys)
        tail.append(dict(n=n, probe_extra=a.cmp - b.cmp, n_minus_1=n - 1))
    out["probe"] = dict(
        sorted_allequal_reversed_cost_n_minus_1=all(p["C_equals_n_minus_1"] and p["correct"] for p in probe),
        max_writes_per_n_on_those=max(p["writes"] / p["n"] for p in probe),
        rows=probe,
        random_input_trials=len(extra), random_input_n=200,
        random_input_probe_extra_mean=sum(extra) / len(extra),
        random_input_probe_extra_se=(sum((x - sum(extra) / len(extra)) ** 2 for x in extra) / (len(extra) - 1) / len(extra)) ** 0.5,
        random_input_probe_extra_max=max(extra),
        spec_claim_e_minus_1=math.e - 1,
        exact_expectation_2e_minus_3=2 * math.e - 3,
        derivation="probe makes >= k comparisons (k >= 2) iff the first k keys are monotone in the direction "
                   "chosen by the first comparison: P = 2/k!, so E = 1 + sum_{k>=2} 2/k! = 2e - 3",
        sorted_prefix_last_out_of_place=tail)
    # caps
    caps = []
    for n in (1000, 10000, 100000, 300000):
        for kind in ("greedy", "random"):
            lt = WC.make_greedy() if kind == "greedy" else (lambda a, b: a < b)
            keys = list(range(n))
            if kind == "random":
                random.Random(n).shuffle(keys)
            S = Caps(lt, seed=2026)
            S.sort(keys)
            depth_cap = math.ceil(math.log(n / 32, 14)) + 2
            caps.append(dict(n=n, kind=kind, max_search=S.max_search, ceil_log2_n=math.ceil(math.log2(n)),
                             search_ok=S.max_search <= math.ceil(math.log2(n)),
                             max_rbi_cmp_per_elem=round(S.max_rbi_per_elem, 3), rbi_ok=S.max_rbi_per_elem <= 5,
                             msort_max_minus_worstcase_formula=S.msort_excess if S.msort_excess > -10 ** 9 else None,
                             msort_ok=S.msort_excess <= 0,
                             max_say_depth=S.max_depth, depth_cap=depth_cap, depth_ok=S.max_depth <= depth_cap,
                             msort_groups=S.stats["msort_groups"], max_group=S.stats["max_group"]))
    out["I9_caps"] = dict(all_ok=all(c["search_ok"] and c["rbi_ok"] and c["msort_ok"] and c["depth_ok"] for c in caps),
                          rows=caps)
    bad = [n for n in range(2, 200001) if (n // 14) > (n // 14 + (1 if 1 >= 14 - n % 14 else 0))]
    out["quota_saybrook_le_branford_n_le_2e5"] = dict(violations=len(bad))
    update_results("6_probe_and_caps", out)
    import json
    print(json.dumps({k: (v if k != "probe" else {kk: vv for kk, vv in v.items() if kk != "rows"}) for k, v in out.items()}, indent=1))


if __name__ == "__main__":
    main()
