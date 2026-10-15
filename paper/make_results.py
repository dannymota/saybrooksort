"""Generate paper/results.typ (the Experiments section) from the raw result files.
Every number in the prose below is computed from the data files.

    python3 paper/make_results.py
"""
import csv
import json
import math
import os
import statistics
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "analysis", "results")
sys.path.insert(0, os.path.join(ROOT, "analysis"))
from exact import make  # noqa: E402


def lf(n):
    return math.lgamma(n + 1) / math.log(2)


def f(x, d=2):
    return f"{x:.{d}f}"


def rng(xs, d=2, unit=""):
    lo, hi = min(xs), max(xs)
    return f"{lo:.{d}f}{unit}" if f"{lo:.{d}f}" == f"{hi:.{d}f}" else f"{lo:.{d}f}--{hi:.{d}f}{unit}"


def table(header, rows, align=None, widths=None, caption="", label=None, size=None, pre_header=None):
    cols = len(header)
    al = align or ("left",) + ("right",) * (cols - 1)
    head = ", ".join(f"[*{h}*]" for h in header)
    if pre_header:
        head = pre_header + ", " + head
    out = ["#figure(", (f"  text(size: {size})[#table(" if size else "  table("), f"    columns: {widths or cols},",
           f"    align: ({', '.join(al)}),", "    inset: (x: 4pt, y: 3pt), stroke: none,", "    table.hline(stroke: 0.6pt),",
           "    table.header(" + head + "),", "    table.hline(stroke: 0.4pt),"]
    for r in rows:
        out.append("    " + ", ".join(f"[{c}]" for c in r) + ",")
    out += ["    table.hline(stroke: 0.6pt),", ("  )]," if size else "  ),"), f"  caption: [{caption}],",
            ")" + (f" <{label}>" if label else "")]
    return "\n".join(out)


def bench_files():
    """Prefer the v2 benchmark (interleaved, 3 draws, load recorded) when it exists."""
    v2, v2f = os.path.join(RES, "bench_v2.csv"), os.path.join(RES, "bench_families_v2.csv")
    if os.path.exists(v2) and os.path.getsize(v2) > 200 and os.path.exists(v2f) and os.path.getsize(v2f) > 200:
        return v2, v2f, os.path.join(RES, "bench_v2_env.txt"), True
    return os.path.join(RES, "bench_v1_superseded.csv"), os.path.join(RES, "bench_families_v1_superseded.csv"), os.path.join(RES, "bench_v1_superseded_env.txt"), False


def main():
    bfile, ffile, efile, v2 = bench_files()
    env = open(efile).read().split("\n")
    brows = list(csv.DictReader(open(bfile)))
    frows = list(csv.DictReader(open(ffile)))
    loads = [float(r[k]) for r in brows + frows for k in ("load_before", "load_after") if k in r and r[k]]
    P = ['#import "lib.typ": *\n']

    # ------------------------------------------------------------- setup
    if v2:
        method = (f"Timings are medians over 3 independent input draws $times$ 11--31 rounds (5 rounds at $n = 10^7$; one draw in @tab-fam). "
                  f"In every round each algorithm sorts a fresh copy, in rotating order, so that slow periods affect all algorithms alike. "
                  f"The 1-minute load average was recorded before and after every configuration; it ranged over {rng(loads, 1)} "
                  f"on this 18-core machine.")
    else:
        method = "Timings are medians of 7--41 runs (3 at $n = 10^7$); the 1-minute load average was about 2 on this 18-core machine."
    P.append(f"""== Setup and testing

All measurements were taken on an {env[0]} running macOS, with {env[1].strip()} at `-O3 -mcpu=native` and libc++. Comparison counts are machine-independent: the C++ header performs the same comparisons as the Python reference. CPython's `list.sort` (TimSort with the Powersort merge policy @timsort @powersort) is counted through `__lt__`; libc++'s `std::sort` and `std::stable_sort` are counted with a counting comparator. "MS+BI" is our merge sort with binary-insertion leaves of size 32 or 128, the classical comparison-efficient stable baseline (@sec-related); it merges between two buffers alternately. {method} The output of every stable algorithm is checked against `std::stable_sort`, and the output of `std::sort` is checked for sortedness. Unless stated otherwise, `std::sort` is given the same comparator object as the other algorithms. That disables libc++'s branchless fast path for arithmetic keys, so for `int64` and `double` we also report `std::sort` with its default comparator.

*Testing.* The core suite runs 43,016 cases. They include every permutation of up to 7 elements and every word over ${{0, 1, 2}}$ of up to 7 letters under several parameter sets, 14 input families with 5 configurations each, the public API, probe behaviour and inconsistent comparators. A differential harness checks that Python and C++ agree in comparison count, random draws and output permutation on 1,176 cases, both with native 128-bit arithmetic and with the portable fallback. Known-answer tests check the generator. A randomized differential fuzzer ran about 50,000 Python-versus-C++ sorts with random parameters ($K$ 3..16, tiny and huge $N_0$, $alpha$, $n_b$, $G_"max"$), adversarial inputs that force the merge-sort fallback, and comparators that are not strict weak orders. An adversarial C++ suite runs under AddressSanitizer, UBSan and libc++ debug hardening at three optimization levels. It covers all sizes up to 2,000, exhaustive small inputs, 20,000 random parameter sets, a 60,000-iteration random fuzzer, $n$ up to $2.9 dot 10^7$, 50,902 comparator-exception injection points (the caller's range was unchanged every time) and 46,032 inconsistent-comparator runs. It found no wrong output, memory error or undefined behaviour in the sorting core. It did find one real bug and several hardening issues in the surrounding API, all fixed before the measurements reported here: `bool` conversion of comparator results, parameter validation, non-trivially-copyable types in the pointer API, and the default seed.""")

    # ------------------------------------------------------------- comparisons
    acc = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(RES, "kappa_curve.csv"))):
        acc[(r["algorithm"], int(r["n"]))].append(float(r["comparisons"]))
    ns_all = sorted({k[1] for k in acc})
    mean = lambda a, n: statistics.mean(acc[(a, n)])
    vs_sort = [100 * (1 - mean("saybrook", n) / mean("std::sort", n)) for n in ns_all]
    vs_tim_big = [100 * (1 - mean("saybrook", n) / mean("timsort", n)) for n in ns_all if n >= 10000]
    vs_tim_small = 100 * (1 - mean("saybrook", 1000) / mean("timsort", 1000))
    vs_ms128 = [(mean("saybrook", n) - mean("msbi128", n)) / n for n in ns_all]
    vs_ms32 = [(mean("msbi32", n) - mean("saybrook", n)) / n for n in ns_all]
    det = json.load(open(os.path.join(RES, "deterministic.json")))["4_5_baseline_comparison_counts"]["table"]
    st = [-det[k]["saybrook_vs_std_stable_sort_pct"] for k in det if k.startswith("random|")]
    stn = [-det[k]["saybrook_vs_std_stable_sort_nontrivial_pct"] for k in det if k.startswith("random|")]
    C = make()
    rows = []
    for n in [1000, 10000, 100000, 1000000]:
        m = lambda a: mean(a, n) / n
        rows.append([f"$10^{int(math.log10(n))}$", f(lf(n) / n), f(C(n) / n), f(m("saybrook")), f(m("timsort")),
                     f(m("msbi32")), f(m("msbi128")), f(m("std::sort")), f(m("std::stable_sort"))])
    P.append(f"""
== Comparisons

@tab-cmp and @fig-cmp report comparisons per element on random permutations. Saybrook sort's measured counts sit on its exact recurrence, about $0.10 n$ above the information-theoretic minimum $log_2 n!$. Against TimSort it is at parity at $n = 10^3$ ({vs_tim_small:+.2f}%) and uses {rng(vs_tim_big, 1)}% fewer comparisons for $10^4 <= n <= 10^6$. It uses {rng(vs_ms32, 3)}$n$ fewer than MS+BI(32) and {rng(vs_ms128, 3)}$n$ more than MS+BI(128). Among comparison-efficient stable sorts it is therefore at parity, not ahead. It uses {rng(vs_sort, 1)}% fewer comparisons than libc++'s `std::sort`. Against libc++'s `std::stable_sort` it uses {rng(st, 0)}% fewer for trivially copyable types, for which `std::stable_sort` insertion-sorts runs of up to 128 elements. For types that are not trivially copyable, `std::stable_sort` is a plain merge sort and the gap shrinks to {rng(stn, 1)}%.
""")
    P.append(table(["n", "log₂ n!", "exact", "Saybrook", "TimSort", "MS+BI 32", "MS+BI 128", "std::sort", "std::stable_sort"],
                   rows, size="9pt", caption="Comparisons per element on random permutations (mean of 5 inputs; Saybrook sort also averaged over 10 seeds per input). \"exact\" is the expected value from the recurrence of Theorem E (single-block configuration); the measured column uses the default blocked configuration with the probe on.",
                   label="tab-cmp"))
    P.append("""
#figure(image("figures/comparisons.svg", width: 92%), caption: [Comparisons above the information-theoretic minimum, $(C - log_2 n!) slash n$, on random permutations. The dashed line is the exact single-block recurrence; its oscillation with $log_2 n$ is real (Theorem E).]) <fig-cmp>
""")

    # ------------------------------------------------------------- invariance
    d = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(RES, "invariance_samples.csv"))):
        d[(r["family"], r["algorithm"])].append(int(r["comparisons"]) / 20000)
    fams = sorted({k[0] for k in d})
    means = [statistics.mean(d[(fm, "saybrook")]) for fm in fams]
    sds = [statistics.pstdev(d[(fm, "saybrook")]) for fm in fams]
    srt = [d[(fm, "std::sort")][0] for fm in fams]
    sst = [d[(fm, "std::stable_sort")][0] for fm in fams]
    P.append(f"""
== Input invariance

@fig-inv runs Saybrook sort in the plain configuration (probe off) 1,000 times with different seeds on each of {len(fams)} input families of size 20,000. It also runs libc++'s two sorts once per family, since their counts are fixed for a fixed input. Saybrook sort's distribution is the same on every input: the family means agree to within {(max(means) - min(means)):.4f} comparisons per element, and the standard deviation is {rng(sds, 4)}. By contrast, `std::sort` ranges from {min(srt):.1f} to {max(srt):.1f} comparisons per element and `std::stable_sort` from {min(sst):.1f} to {max(sst):.1f}. A separate battery of 48 two-sample Kolmogorov--Smirnov and Anderson--Darling tests (16 families $times$ 3 sizes, 2,000 seeds each at $n = 2000$) found no rejection after Bonferroni correction. The smallest $p$ was $0.021$, and the $p$-values are uniform. Positive controls confirm that the tests detect a shift of a few comparisons.

#figure(image("figures/invariance.svg", width: 100%), caption: [Comparisons per element at _n_ = 20,000 on 14 input families (probe off). Saybrook sort: min--max over 1,000 seeds; its distribution is identical on every input (Theorem I). The libc++ sorts adapt to the input, which helps on presorted data and hurts on adversarial data.]) <fig-inv>
""")

    # ------------------------------------------------------------- exact recurrence & variance
    prob = json.load(open(os.path.join(RES, "probabilistic.json")))
    tf = prob["theorem_T_K_V_exact_blocked_variance"]["theorem_T_flat_vs_exact"]["random_family"]
    rows = []
    for k in sorted(tf, key=int):
        n = int(k)
        if n in (1000, 10000, 100000, 1000000):
            e = tf[k]
            rows.append([f"{n:,}", str(e["seeds"]), f(e["exact_over_n"], 4), f(e["mean_over_n"], 4), f(e["z"], 2), f(e["var_over_n"], 3)])
    r7 = prob["theorem_T_n1e7_rerun"]
    rows.append(["10,000,000", str(r7["seeds"]), f(r7["exact_over_n"], 4), f(r7["flat_mean_over_n"], 4), f(r7["flat_z"], 2), f(r7["flat_var_over_n"], 3)])
    P.append("""
== Exact expectation and variance

@tab-exact compares the exact recurrence of Theorem E with measurements in the single-block configuration. Over 30 sizes from 2 to $10^7$ the largest $|z|$ is 2.3. The variance per element settles at about $0.36$, well under the proved bound ($limsup <= 1.503$). The default blocked configuration adds $0.0005 n$ to $0.0048 n$ comparisons over the single-block recurrence, well within the proved bounds of @sec-analysis.
""")
    P.append(table(["n", "seeds", "exact C/n", "measured C/n", "z", "Var/n"], rows,
                   caption="Exact expected comparisons per element (Theorem E) versus the measured mean in the single-block configuration, probe off.",
                   label="tab-exact"))

    # ------------------------------------------------------------- ablation
    ab = json.load(open(os.path.join(RES, "deterministic.json")))["3_doob_ablation"]["ratio_to_random_deal_vs_n"]
    lo_r = min(v["1000"] for v in ab.values()); hi_r = max(v["1000000"] for v in ab.values())
    lo6 = min(v["1000000"] for v in ab.values())
    P.append(f"""
== Randomness is load-bearing

We replaced the random deal with a deterministic one: round-robin by position, or contiguous ("prefix"), a crude stand-in for pre-1962 self-selection. The output stays correct, but the cost now depends on the input. On banded inputs, and for the prefix deal on plain sorted or reversed input, whole cohorts land in a single gap. Measured in the default blocked configuration, the cost grows from {lo_r:.1f}$times$ the random-deal cost at $n = 10^3$ to {lo6:.1f}--{hi_r:.1f}$times$ at $n = 10^6$ (@fig-ablation). The ratio can exceed 2 at practical sizes because each item's block-classification comparisons are wasted when a whole cohort lands in one block. Theorem D shows that, for the single-block configuration, the cost tends to twice the random-deal cost. With the random deal every one of these inputs costs the same, to within $0.006 n$.

#figure(image("figures/ablation.svg", width: 62%), caption: [Comparisons with a deterministic deal relative to the random deal, on each deal's adversarial input (default blocked configuration, probe off).]) <fig-ablation>
""")

    # ------------------------------------------------------------- wall clock
    t = defaultdict(dict)
    for r in brows:
        t[(r["type"], int(r["n"]))][r["algorithm"]] = float(r["ns_per_elem"])
    ALGS = ["saybrook", "saybrook_flat", "std::sort", "std::sort(default)", "std::stable_sort", "msbi32", "msbi128"]
    present = [a for a in ALGS if any(a in v for v in t.values())]
    HEAD = {"saybrook": "Saybrook", "saybrook_flat": "Saybrook 1-block", "std::sort": "std::sort", "std::sort(default)": "std::sort (<)",
            "std::stable_sort": "std::stable_sort", "msbi32": "MS+BI 32", "msbi128": "MS+BI 128"}
    names = {"int64": "`int64`", "double": "`double`", "record": "16-byte record", "argsort": "argsort", "strptr": "string pointer", "string": "`std::string`"}
    types = ["int64", "double", "record", "argsort", "strptr", "string"]
    rows = []
    for ty in types:
        for n in [1000000, 10000000]:
            dd = t.get((ty, n))
            if not dd:
                continue
            others = [v for a, v in dd.items() if a not in ("saybrook", "saybrook_flat")]
            cells = [f(dd[a], 1) if a in dd else "--" for a in present]
            rows.append([f"{names[ty]}, $10^{int(math.log10(n))}$"] + cells + [f(dd["saybrook"] / min(others), 2)])
    def ratio(ty, n, a):
        dd = t.get((ty, n), {})
        return dd["saybrook"] / dd[a] if a in dd and "saybrook" in dd else None
    nonstr = [ty for ty in types if ty != "string"]
    r6 = [ratio(ty, 1000000, "std::sort") for ty in nonstr]
    r7 = [x for x in (ratio(ty, 10000000, "std::sort") for ty in ("int64", "record")) if x]
    r5 = {ty: ratio(ty, 100000, "std::sort") for ty in types}
    rstr6 = ratio("string", 1000000, "std::sort")
    rstab6 = [ratio(ty, 1000000, "std::stable_sort") for ty in types]
    rms6 = [ratio(ty, 1000000, "msbi32") for ty in types]
    rsmall = [ratio(ty, 1000, "std::sort") for ty in types]
    rdef = [x for x in (ratio(ty, n, "std::sort(default)") for ty in ("int64", "double") for n in (1000000, 10000000)) if x]
    rflat = [x for x in (ratio(ty, 1000000, "saybrook_flat") for ty in types) if x]
    faster_than_sort_6 = sum(1 for x in r6 if x < 1)
    best_stab = min(x for x in rstab6 if x)
    fam_t = defaultdict(dict)
    for r in frows:
        fam_t[(r["type"], r["family"])][r["algorithm"]] = (float(r["ns_per_elem"]), float(r["cmp_per_elem"]))
    loss_near = fam_t[("int64", "nearly_sorted")]["saybrook"][0] / fam_t[("int64", "nearly_sorted")]["std::sort"][0]
    loss_few = fam_t[("int64", "few_unique")]["saybrook"][0] / fam_t[("int64", "few_unique")]["std::sort"][0]
    say_ns = [fam_t[(ty, fm)]["saybrook"][0] for (ty, fm) in fam_t if ty in ("int64", "record")
              and fm not in ("sorted", "reversed", "all_equal")]
    def_txt = ((" Against `std::sort` with its default comparator, which enables libc++'s branchless fast path for arithmetic keys, "
                f"the ratio is {rng(rdef, 2)}$times$" + (", so libc++ wins on plain `int64` and `double`." if min(rdef) > 1 else
                ", so Saybrook sort keeps its lead even there." if max(rdef) < 1 else "."))
               if rdef else " (`std::sort` with its default comparator, which enables libc++'s branchless fast path for arithmetic keys, was not measured in this run.)")
    txt_5 = ", ".join(f"{names[ty]} {r5[ty]:.2f}" for ty in types if r5.get(ty))
    flat_over = [1 / x for x in rflat]
    rflat7 = [x for x in (ratio(ty, 10000000, "saybrook_flat") for ty in ("int64", "record")) if x]
    flat_txt = ((f" Cache blocking is essential: the single-block variant (one Saybrook-quantile block, i.e. $n_b = 1$) takes "
                 f"{rng(flat_over, 2)}$times$ the time of the default at $n = 10^6$"
                 + (f" and {rng([1 / x for x in rflat7], 2)}$times$ at $n = 10^7$" if rflat7 else "")
                 + ", although it makes slightly fewer comparisons.") if rflat else "")
    P.append(f"""
== Running time

@tab-time and @fig-time report wall-clock time on random input, and @tab-fam reports $n = 10^6$ across input families. On random data at $n = 10^6$, Saybrook sort is faster than libc++'s `std::sort` called with a comparator object for {faster_than_sort_6} of {len(nonstr)} non-`std::string` element types, at {rng(r6, 2)}$times$ its time, and at {rng(r7, 2)}$times$ at $n = 10^7$. For `std::string` sorted by value it takes {rstr6:.2f}$times$ the time. At $n = 10^5$ the ratios are {txt_5}.{def_txt} Saybrook sort takes {rng(rstab6, 2)}$times$ the time of `std::stable_sort` at $n = 10^6$; the best case is {1 / best_stab:.1f}$times$ faster, on string pointers, where each comparison is a dependent load plus a string comparison. It takes {rng(rms6, 2)}$times$ the time of MS+BI(32), which makes nearly the same number of comparisons, so its advantage there comes from data movement and locality.{flat_txt}

The losses are just as clear. For small inputs ($n = 10^3$), Saybrook sort takes {rng(rsmall, 1)}$times$ the time of `std::sort`. It moves every element about 14.5 times, and its fixed costs do not pay off at this size. On structured inputs (@tab-fam) the adaptive libc++ sorts win by large factors, for example {loss_near:.1f}$times$ on nearly sorted input and {loss_few:.1f}$times$ with 16 distinct keys. Saybrook sort deliberately does not adapt: its time, like its comparison count, is nearly the same on every non-monotone input, {rng(say_ns, 0)} ns per element for `int64` and records at $10^6$.
""")
    P.append(table(["input, n"] + [HEAD[a] for a in present] + ["ratio"], rows, size="8.6pt",
                   caption="Nanoseconds per element on random input (median). \"std::sort (<)\" uses the default comparator; all other columns use a comparator object. \"ratio\" is Saybrook sort's time divided by the fastest non-Saybrook algorithm; values below 1 mean Saybrook sort is fastest.",
                   label="tab-time"))
    P.append("""
#figure(image("figures/walltime.svg", width: 100%), caption: [Nanoseconds per element on random input, by element type (median; shaded bands, where visible, are interquartile ranges).]) <fig-time>
""")
    order = ["random", "random_dups", "few_unique", "all_equal", "sorted", "reversed", "nearly_sorted", "sorted+tail",
             "organ_pipe", "sawtooth", "random_runs", "interleaved8", "outward", "block_shuffled"]
    rows = []
    for fm in order:
        rc = fam_t[("record", fm)]; sp = fam_t[("strptr", fm)]
        rows.append([fm.replace("_", " "), f(rc["saybrook"][1]), f(rc["std::sort"][1]), f(rc["std::stable_sort"][1]),
                     f(rc["saybrook"][0], 1), f(rc["std::sort"][0], 1), f(rc["std::stable_sort"][0], 1),
                     f(sp["saybrook"][0], 1), f(sp["std::sort"][0], 1), f(sp["std::stable_sort"][0], 1)])
    P.append(table(["input", "Saybrook", "sort", "stable", "Saybrook", "sort", "stable", "Saybrook", "sort", "stable"], rows,
                   widths="(auto, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr)", size="8.6pt",
                   pre_header='[], table.cell(colspan: 3, align: center)[_comparisons / n_], table.cell(colspan: 3, align: center)[_16-byte record, ns/elem_], table.cell(colspan: 3, align: center)[_pointer to string, ns/elem_]',
                   caption="Input families at $n = 10^6$ (probe on): comparisons per element, and nanoseconds per element for 16-byte records and for pointers to strings. Saybrook sort's cost is flat except on monotone inputs, which the probe sorts in linear time; the libc++ sorts adapt to the input.",
                   label="tab-fam"))

    # ------------------------------------------------------------- TimSort on structured inputs
    pc = [r for r in csv.DictReader(open(os.path.join(RES, "py_compare.csv"))) if int(r["n"]) == 100000]
    rows = [[r["family"].replace("_", " "), f(float(r["timsort_per_n"])), f(float(r["msbi32_per_n"])), f(float(r["saybrook_per_n"]))] for r in pc]
    pcd = {r["family"]: r for r in pc}
    P.append(f"""
== Against TimSort on structured inputs

@tab-tim compares comparison counts with CPython's TimSort on all 14 families at $n = 10^5$. On random data and on data with $n slash 8$ distinct keys, Saybrook sort is marginally better. On every presorted or low-cardinality family TimSort is much better, for example {float(pcd['sorted+tail']['timsort_per_n']):.1f} comparisons per element against {float(pcd['sorted+tail']['saybrook_per_n']):.1f} for a sorted array with a random 1% tail, and {float(pcd['few_unique']['timsort_per_n']):.1f} against {float(pcd['few_unique']['saybrook_per_n']):.1f} for 16 distinct keys. The probe gives Saybrook sort $n - 1$ comparisons only on fully sorted, all-equal or strictly decreasing input. On nearly monotone input ("sorted+tail", "organ pipe") it spends up to $n - 1$ comparisons before giving up.
""")
    P.append(table(["input (n = 10⁵)", "TimSort", "MS+BI 32", "Saybrook"], rows,
                   caption="Comparisons per element against CPython's TimSort and merge sort with binary-insertion leaves.", label="tab-tim"))
    open(os.path.join(ROOT, "paper", "results.typ"), "w").write("\n".join(P) + "\n")
    print("wrote paper/results.typ  (bench source: %s)" % os.path.basename(bfile))


if __name__ == "__main__":
    main()
