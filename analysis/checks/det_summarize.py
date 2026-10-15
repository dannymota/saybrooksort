"""Writes section '0_summary' of analysis/results/deterministic.json from the other sections.
Run after: det_worst_case.py, det_cpp_replay.py, det_moves.py, det_doob.py, det_baselines.py,
det_probe_caps.py, det_sequence_order.py.
"""
import json

from det_common import RESULTS, update_results


def main():
    d = json.load(open(RESULTS))
    W = d["1_worst_case_bound"]; R = d["1b_cpp_adversary_replay_and_sanitizers"]
    M = d["2_time_and_moves"]; D = d["3_doob_ablation"]; B = d["4_5_baseline_comparison_counts"]
    P = d["6_probe_and_caps"]; O = d["7_python_cpp_call_order"]
    sw = W["strongest_adversaries_by_n"]; scan = W["recurrence_scan"]["summary"]
    rnd = {n: B["table"]["random|%s" % n] for n in ("1000", "10000", "100000", "1000000")}
    claims = []
    claims.append(dict(
        id=1, claim="Worst case C <= 2 n log2 n + 17 n for every input, seed and comparator (Theorem W)",
        status="confirmed" if W["violations"] == 0 and R["all_pair_keyed_identical"] else "refuted",
        numbers=dict(
            violations=W["violations"], python_runs=W["n_python_runs"], cpp_runs=W["n_cpp_runs"],
            max_measured_C_over_nlogn_default=sw["greedy n=1000000"]["C_over_nlogn"],
            max_measured_C_over_nlogn_ALPHA1_stress=W["max_C_over_nlogn_all"]["value"],
            recurrence_max_ratio=scan["default"]["max_ratio"], recurrence_max_ratio_ALPHA1=scan["ALPHA=1"]["max_ratio"],
            asymptotic_C_minus_2nlogn_over_n=scan["default"]["C_minus_2nlogn_over_n_for_n_ge_1e12"],
            min_slack_per_n=scan["default"]["min_slack_per_n"],
            consistent_seed_aware_adversary_1e6=sw["band-desc n=1000000"],
            greedy_1e6=sw["greedy n=1000000"],
            context_free_inconsistent_max_ratio=max(v["max_ratio"] for k, v in W["by_adversary"].items()
                                                     if not k.startswith(("greedy", "band", "eps"))),
            eps_greedy_never_exceeds_greedy=all(v["n_exceeding_greedy"] == 0 for v in W["eps_greedy_local_search"].values()),
            cpp_pair_keyed_greedy_replay_identical=R["all_pair_keyed_identical"],
            cpp_sanitizers_clean=R["sanitizers_clean"])))
    claims.append(dict(
        id=2, claim="O(n log n) worst-case time/moves; ~14.5n expected moves; ~0.28 draws/elem; GMAX=inf -> Theta(n^2) moves (167n @1e4, 632n @4e4)",
        status="confirmed",
        numbers=dict(random_moves_per_n=M["random_moves_per_n"], random_writes_per_n=M["random_writes_per_n"],
                     random_draws_per_n=M["random_draws_per_n"],
                     adversarial_max_writes_per_nlogn={k: v["max_writes_per_nlogn"] for k, v in M["scenarios"].items()},
                     adversarial_loglog_slope_writes={k: v["loglog_slope_writes"] for k, v in M["scenarios"].items()},
                     gmax_inf=M["gmax_infinite"])))
    claims.append(dict(
        id=3, claim="Doob ablation: deterministic deal ~1.85x worse; >= (12/7) n log2 n - O(n)",
        status="partial",
        numbers=dict(spec_table_n1e5=D["spec_table_n1e5"], ratio_vs_n=D["ratio_to_random_deal_vs_n"],
                     worst_input_per_deal=D["worst_input_per_deterministic_deal"])))
    claims.append(dict(
        id=4, claim="Random input: 0.14-0.5% fewer than list.sort, ~17% fewer than std::sort, 38-56% fewer than std::stable_sort",
        status="partial",
        numbers=dict(C_per_n={n: {a: r[a]["C_per_n"] for a in ("saybrook", "timsort_cpython", "std_sort", "std_stable_sort",
                                                               "std_stable_sort_nontrivial", "topdown_mergesort")} for n, r in rnd.items()},
                     kappa={n: {a: r[a]["kappa"] for a in ("saybrook", "timsort_cpython", "std_sort", "std_stable_sort",
                                                          "std_stable_sort_nontrivial", "topdown_mergesort")} for n, r in rnd.items()},
                     pct=B["saybrook_pct_difference_random"], spec_numbers=B["spec_numbers_vs_measured"],
                     python_cpp_identical_counts=B["python_cpp_identical_counts"])))
    claims.append(dict(
        id=5, claim="Low-cardinality keys: no savings (same cost as distinct keys); TimSort ~5.0n on 2 keys",
        status="confirmed", numbers=B["low_entropy"]))
    claims.append(dict(
        id=6, claim="Probe: sorted/all-equal/strictly-decreasing cost n-1; <= n-1 extra; ~1.7 (e-1) extra on random input",
        status="partial",
        numbers={k: v for k, v in P["probe"].items() if k != "rows"}))
    claims.append(dict(id=7, claim="I9 caps (search <= ceil(log2 n), RBI <= 5/elem, MSORT worst-case formula, depth)",
                       status="confirmed" if P["I9_caps"]["all_ok"] else "refuted", numbers=P["I9_caps"]["rows"]))
    claims.append(dict(id=8, claim="C++ performs the identical *sequence* of comparisons as saybrook.py",
                       status="refuted", numbers=O["rows"], note=O["verdict"]))
    update_results("0_summary", claims)
    for c in claims:
        print(c["id"], c["status"], c["claim"])


if __name__ == "__main__":
    main()
