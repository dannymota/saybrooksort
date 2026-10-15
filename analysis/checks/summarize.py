"""Collect the verdicts of all probabilistic checks into the "claims" section of
analysis/results/probabilistic.json (run after the other check scripts).

Status vocabulary: confirmed / refuted / partial (some sub-claims fail or only hold where measured).
"""
import json
import math

from common import RESULTS, update_results


def main():
    d = json.load(open(RESULTS))
    claims = []

    def add(cid, claim, status, numbers, source):
        claims.append({"id": cid, "claim": claim, "status": status, "numbers": numbers, "source_section": source})

    # ---------------- Theorem A
    A = d["theorem_A_balance"]; Ar = d.get("theorem_A_balance_replication", {}); Ac = d.get("theorem_A_balance_calibration", {})
    full = A["full_enumeration_chi2"]; marg = A["k14_marginal_tests"]
    add("A1", "Theorem A: labeling after BALANCE is uniform over balanced labelings",
        "confirmed",
        {"full_enumeration": [{"n": r["n"], "K": r["K"], "labelings": r["labelings"], "samples": r["samples"],
                               "p": round(r["p"], 4), "z": round(r["z"], 2)} for r in full],
         "k14_marginals": [{"n": r["n"], "pos_x_label_p": round(r["position_x_label"]["p"], 4),
                            "first_mid_last_p": round(r["triple_first_mid_last"]["p"], 4)} for r in marg],
         "replications_of_lowest_p": [{"n": r["n"], "K": r["K"], "samples": r["samples"], "p": round(r["p"], 4)}
                                      for r in Ar.get("full", [])],
         "calibration_sd_of_z_over_48_reps": [round(r["sd_z"], 3) for r in Ac.get("rows", []) if r["source"] == "saybrook deal"],
         "unbalanced_or_impossible_outputs": A["summary"]["any_impossible_or_unbalanced"]},
        "theorem_A_balance")
    tr = A["transfers"]
    add("A2", "Expected number of transfers ~ 1.44 sqrt(n) (~118 = 1.8% at n = 6700)", "confirmed",
        {"rows": [{"n": r["n"], "mean": round(r["mean_transfers"], 2), "exact": round(r["exact_expectation"], 2),
                   "z": round(r["z_vs_exact"], 2), "exact_over_sqrt_n": round(r["exact_over_sqrt_n"], 4)} for r in tr]},
        "theorem_A_balance.transfers")
    add("A3", "BALANCE needs at most 14E expected draws; RANDOMNESS section: 'about 14*1.44 sqrt(n) draws'",
        "partial",
        {"draws_per_transfer": [round(r["attempts_per_transfer"], 2) for r in tr],
         "note": "the <= 14E bound holds; the 'about 14 x 1.44 sqrt(n)' estimate overstates the actual ~4.4 x 1.44 sqrt(n) by ~3.2x"},
        "theorem_A_balance.transfers")

    # ---------------- Lemma M
    M = d["lemma_M_and_round_law"]
    comp = M["A_full_compositions"]
    add("M1", "Lemma M(b): given the past, the cohort's gap-occupancy vector is uniform over compositions",
        "confirmed",
        {"n28_min_p": round(comp[0]["min_p"], 4), "n42_min_p": round(comp[1]["min_p"], 4),
         "rounds_tested": sum(len(c["rounds"]) for c in comp)}, "lemma_M_and_round_law.A_full_compositions")
    occ = {}
    for k in ("B_flat_20000", "C_blocked_20000", "C2_blocked_20000_alpha16"):
        for g, v in M[k]["groups"].items():
            occ[f"{k}/{g}"] = {"occupancy_p": round(v["occupancy_chi2"]["p"], 4), "edge_p": round(v["edge_gap_chi2"]["p"], 4),
                               "tail_bound_holds": v["tail_bound_holds_all_k"],
                               "member_gap_KS_p": round(v["member_gap_uniform_ks"]["p"], 4),
                               "member_gap_chi2_p": round(v["member_gap_uniform_chi2_20bins"]["p"], 4)}
    add("M2", "Lemma M(c): P(G=k) = C(P+m-k-1,P-1)/C(P+m,P); P(G>=k) = prod (m-i)/(P+m-i) <= (m/(P+m))^k "
              "(with P -> P-1 in blocks h >= 1)", "confirmed", occ, "lemma_M_and_round_law.*.groups")
    add("M3", "Lemma M(d): each member's gap is uniform on {lo0..P}", "confirmed",
        {"see": "member_gap_KS_p / member_gap_chi2_p in M2",
         "top_round_full_member_chi2_min_p": round(M["B_flat_20000"]["top_rounds_summary"]["min_member_gap_p"], 4),
         "all_lemma_M_tests": M["summary"]["n_tests"], "min_p": M["summary"]["min_p"],
         "bonferroni_threshold": M["summary"]["bonferroni_threshold_0.05"],
         "pvalue_uniformity_p": M["summary"]["pvalue_uniformity"]["p"]}, "lemma_M_and_round_law.summary")

    # ---------------- Theorem I
    I = d["theorem_I_input_invariance"]
    rows = {}
    for n, v in I["sizes"].items():
        rows[n] = {f: {"ks_p": round(r["vs_random"]["ks_p_perm"], 4), "ad_p": round(r["vs_random"]["ad_p_perm"], 4),
                       "z_mean": round(r["welch_z_mean"], 2)} for f, r in v["families"].items() if f != "random"}
        rows[n]["_max_abs_mean_diff_over_n"] = v["max_abs_mean_diff_over_n"]
        rows[n]["_positive_controls"] = {k: {"shift": round(c["mean_shift"], 1), "ks_p": c["ks_p_perm"], "ad_p": c["ad_p_perm"]}
                                         for k, c in v["positive_controls"].items()}
    add("I1", "Theorem I (PROBE off): the law of C is the same for every input of size n", "confirmed",
        {"seeds_per_family": {n: v["families"]["random"]["seeds"] for n, v in I["sizes"].items()},
         "families": len(I["sizes"]["2000"]["families"]), "tests": rows,
         "summary": I["summary"], "python_eq_cpp_on_all_inputs": all(I["crosscheck_python_eq_cpp"].values())},
        "theorem_I_input_invariance")
    pr = I["probe_cost_random_order"]
    add("I2", "PROBE add-on costs ~1.7 comparisons on random input (Theorem I: E p(X) ~ e - 1)", "refuted",
        {"measured_mean": round(pr["mean"], 4), "se": round(pr["se"], 4), "exact_2e_minus_3": round(pr["two_e_minus_3"], 4),
         "claimed_e_minus_1": round(pr["spec_claim_e_minus_1"], 4), "z_vs_claim": round(pr["z_vs_spec_e_minus_1"], 1),
         "min_cost": pr["min"],
         "reason": "for n >= 3 the probe always makes >= 2 comparisons; P(cost >= j+1) = 2/(j+1)!, so E = 1 + 2(e-2) = 2e-3"},
        "theorem_I_input_invariance.probe_cost_random_order")

    # ---------------- Theorem T / E
    T = d["theorem_T_K_V_exact_blocked_variance"]
    big = d.get("theorem_T_n1e7_rerun")
    zrows = {str(n): round(r["z"], 2) for n, r in T["theorem_T_flat_vs_exact"]["random_family"].items()}
    zrows.update({k: round(r["z"], 2) for k, r in T["theorem_T_flat_vs_exact"]["other_families"].items()})
    if big:
        zrows["10000000 (160 seeds)"] = round(big["flat_z"], 2)
    sweep = d.get("theorem_K_blocked_minus_flat_sweep", {})
    add("T1", "Theorem T (flat NBMAX=1, PROBE off): E C(n) equals the exact recurrence (analysis/exact.py)", "confirmed",
        {"z_scores": zrows, "max_abs_z": max(abs(z) for z in zrows.values()),
         "sweep_flat_max_abs_z_29_more_n": sweep.get("max_abs_flat_z"),
         "components_n20000": {k: round(v["z"], 2) for k, v in M["B_flat_20000"]["components_vs_exact"].items()},
         "per_round_E[Z|past]=R(P,m)_z": {"flat": round(M["B_flat_20000"]["round_cost_vs_R"]["z"], 2),
                                          "blocked_nb4": round(M["C_blocked_20000"]["round_cost_vs_R"]["z"], 2),
                                          "blocked_nb64": round(M["C2_blocked_20000_alpha16"]["round_cost_vs_R"]["z"], 2)},
         "top_rounds_max_abs_z": M["B_flat_20000"]["top_rounds_summary"]["max_abs_z_Z"]},
        "theorem_T_K_V_exact_blocked_variance.theorem_T_flat_vs_exact")
    add("T2", "Spec tables: exact C/n and kappa at 1e3..1e7; kappa in [0.096, 0.1063] for 1000 < n <= 2e4 and sampled n <= 2e7",
        "confirmed", {"table_match_4dp": all(v["match_4dp"] for v in T["exact_table_vs_spec"].values()),
                      "kappa_range": T["kappa_range"]}, "theorem_T_K_V_exact_blocked_variance.kappa_range")

    # ---------------- Theorem K
    K = T["theorem_K_blocked_vs_flat"]
    srows = sweep.get("rows", [])
    add("K1", "Blocked default minus exact flat: 'measured +0.001n to +0.002n'", "refuted" if srows else "partial",
        {"range_over_n_per_n": sweep.get("range_blocked_minus_flat_over_n"),
         "n_values": len(srows), "outside_[0.001,0.002]": sweep.get("n_outside_0.001_0.002"),
         "examples": {str(r["n"]): [round(r["blocked_minus_flat_over_n"], 5), round(r["se_over_n"], 5), r["nb"], round(r["alpha_prime"], 1)]
                      for r in srows if r["n"] in (57330, 76624, 100000, 114450, 928318, 1000000)} if srows else None,
         "at_1e7": round(big["blocked_minus_flat_over_n"], 5) if big else K["10000000"]["paired_diff_over_n"],
         "at_spec_points": {"100000": round(K["100000"]["paired_diff_over_n"], 5), "1000000": round(K["1000000"]["paired_diff_over_n"], 5)},
         "note": "+0.001..0.002n holds at the spec's two sizes (1e5, 1e6) but the overhead depends on n through the "
                 "rounding term E_q eps(M_h) - eps(P+1); it reaches ~+0.0048n when alpha' ~ ALPHA (e.g. n = 57330)"},
        "theorem_K_blocked_minus_flat_sweep")
    mk = max([r["blocked_kappa"] for r in srows] + [K[n]["blocked"]["kappa"] for n in K])
    add("K2", "Theorem K: log2 n! <= E C <= log2 n! + 0.138 n (blocked, ALPHA=256)", "confirmed",
        {"max_blocked_kappa_seen": round(mk, 5), "min_kappa_seen": round(min([r["flat_kappa_exact"] for r in srows] or [0.096]), 5)},
        "theorem_K_blocked_minus_flat_sweep")

    # ---------------- Theorem V
    V = T["theorem_V_variance"]; Vt = d.get("theorem_V_tails", {})
    add("V1", "Theorem V: Var C(n) <= 1.5 n (flat, n >= N0); recursion bound 1.34 n", "confirmed",
        {"max_var_over_n": round(V["max_var_over_n"], 4), "at": V["max_at"],
         "var_over_n_by_n": {f'{r["n"]}/{r["config"]}': round(r["var_over_n"], 4) for r in V["rows"]},
         "ci_upper_le_1.5": V["bound_1.5n_holds_ci_upper"]}, "theorem_T_K_V_exact_blocked_variance.theorem_V_variance")
    add("V2", "Measured standard deviation 0.53-0.82 sqrt(n) at 1e5 and 1e6", "confirmed",
        {"sd_over_sqrt_n_at_1e5_1e6": {f'{r["n"]}/{r["config"]}': round(r["sd_over_sqrt_n"], 3) for r in V["rows"]
                                         if r["n"] in (100000, 1000000)},
         "at_1e7": [round(big["flat_sd_over_sqrt_n"], 3), round(big["blocked_sd_over_sqrt_n"], 3)] if big else None,
         "note": "inside the quoted range at 1e5/1e6 (0.60-0.65) and at 1e7 with 160 seeds (0.60 flat, 0.66 blocked); "
                 "the 32-seed 1e7 row in theorem_V_variance (0.48-0.50) is a noisy small-sample estimate"},
        "theorem_T_K_V_exact_blocked_variance.theorem_V_variance")
    top = M["B_flat_20000"]["top_rounds_summary"]
    add("V3", "Per-round search variance <= m(1+rho)/4 (Beta-binomial); per-member round variance 3.76 (rho=1/2) .. 0.74 (rho=1/13)",
        "confirmed", {"var_S_ci_lower_le_bound_all_rounds": top["var_S_ci_lower_le_bound_all"],
                      "max_abs_z_var_S_vs_exact_betabinomial": round(top["max_abs_z_var_S_vs_betabinomial"], 2),
                      "measured_var_Z_per_member_range": [round(x, 3) for x in top["var_Z_per_member_range"]]},
        "lemma_M_and_round_law.B_flat_20000.top_rounds_flat")
    if Vt:
        add("V4", "Chebyshev tail P(|C-EC| >= lam sqrt(1.5n)) <= 1/lam^2 (and sub-Gaussian outline)", "confirmed",
            {n: {"frac_ge_2sqrt(1.5n)": [c for c in v["chebyshev"] if c["lambda"] == 2][0]["frac_obs"],
                 "skewness": round(v["skewness"], 3), "excess_kurtosis": round(v["excess_kurtosis"], 3),
                 "max_dev_over_sqrt_n": round(v["max_abs_dev_over_sqrt_n"], 2)} for n, v in Vt.items()},
            "theorem_V_tails")

    # ---------------- Theorem B, G
    B = d.get("theorem_B_block_sizes", {})
    if B:
        lawp = {k: [round(t["chi2"]["p"], 3) for t in v["per_type"]] for k, v in B.items() if isinstance(v, dict) and "per_type" in v}
        tails = {k: v["pooled_tail"] for k, v in B.items() if isinstance(v, dict) and "pooled_tail" in v}
        add("B1", "Block sizes: exact law (uniform Saybrook rank subset) and Theorem B tail P(block > 28 alpha') <= exp(-alpha'/4)",
            "confirmed", {"chi2_p_per_block_type": lawp, "pooled_tail_obs_exact_bound": tails,
                          "pit_p": {k: round(v["pit_uniformity_ks"]["p"], 3) for k, v in B.items() if isinstance(v, dict) and "pit_uniformity_ks" in v}},
            "theorem_B_block_sizes")
        b57 = B.get("default_n57330_alpha_eq_ALPHA", {}); b114 = B.get("default_n114450_alpha_eq_2ALPHA-1", {})
        add("B2", "'Blocks hold 14*ALPHA..28*ALPHA = 3,584-7,168 items w.h.p.' / 'blocks stay cache-sized (<= 7168 items) w.h.p.'",
            "refuted",
            {"n114450_frac_blocks_gt_7168": b114.get("frac_blocks_gt_28ALPHA"), "n114450_max_block": b114.get("block_size_min_max_seen"),
             "n57330_frac_blocks_lt_3584": b57.get("frac_blocks_lt_14ALPHA"),
             "note": "3,584-7,168 is the range of the MEAN block size 14 alpha' (alpha' in [ALPHA, 2 ALPHA)); individual blocks "
                     "fluctuate by ~sqrt(182 alpha') around it, so near alpha' = 2 ALPHA - 1 about half exceed 7,168 and near "
                     "alpha' = ALPHA about half are below 3,584. Theorem B's actual statement (no block > 2x its mean) holds."},
            "theorem_B_block_sizes")
        kl = {k: [round(v["mean_KL_bits"], 5), v["bound_1.6_over_ALPHA"], round(v["var_q_nb"], 5), v["bound_1.1_over_ALPHA"]]
              for k, v in B.items() if isinstance(v, dict) and "mean_KL_bits" in v}
        add("B3", "Theorem K/B: E KL(q||uniform) <= 1.6/ALPHA bits per element-round; Var(q_h nb) <= 1.1/ALPHA", "confirmed",
            {"[KL, bound, Var(q nb), bound]": kl}, "theorem_B_block_sizes")
        mg = {k: v["max_collision_group"] for k, v in B.items() if isinstance(v, dict) and "max_collision_group" in v}
    else:
        mg = {}
    mg["flat_n20000_python"] = M["B_flat_20000"]["max_group"]
    msg_cpp = sum(r.get("msort_groups_total", 0) for r in T["theorem_T_flat_vs_exact"]["random_family"].values())
    add("G1", "Theorem G: no collision group > GMAX=32 w.h.p. (observed max 9-12 at n = 1e5..1e6)", "confirmed",
        {"msort_fallbacks_in_all_cpp_flat_runs": msg_cpp, "max_group_by_experiment": {k: v["max"] for k, v in mg.items()},
         "max_group_hist_n20000": mg["flat_n20000_python"]["hist"]},
        "lemma_M_and_round_law / theorem_B_block_sizes")
    add("X1", "Element moves ~14.5n (measured 14.46-14.52n); RNG ~0.28 draws/element", "partial",
        {"moves_per_element_python_flat_n20000": M["B_flat_20000"]["moves_per_element"],
         "draws_per_element_cpp": {str(n): round(r.get("draws_per_element", float("nan")), 4)
                                   for n, r in T["theorem_T_flat_vs_exact"]["random_family"].items() if int(n) >= 1000},
         "note": "moves at n=2e4 are 14.53-14.56n, just above the quoted measured range (n-dependent); draws 0.27-0.31/element"},
        "lemma_M_and_round_law.B_flat_20000")
    update_results("claims", claims)
    for c in claims:
        print(f'{c["id"]:3s} {c["status"]:9s} {c["claim"]}')


if __name__ == "__main__":
    main()
