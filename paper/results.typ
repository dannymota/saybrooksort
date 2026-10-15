#import "lib.typ": *

== Setup and testing

All measurements were taken on an Apple M5 Max running macOS, with Apple clang version 21.0.0 (clang-2100.3.34.2) at `-O3 -mcpu=native` and libc++. Comparison counts are machine-independent: the C++ header performs the same comparisons as the Python reference. CPython's `list.sort` (TimSort with the Powersort merge policy @timsort @powersort) is counted through `__lt__`; libc++'s `std::sort` and `std::stable_sort` are counted with a counting comparator. "MS+BI" is our merge sort with binary-insertion leaves of size 32 or 128, the classical comparison-efficient stable baseline (@sec-related); it merges between two buffers alternately. Timings are medians over 3 independent input draws $times$ 11--31 rounds (5 rounds at $n = 10^7$; one draw in @tab-fam). In every round each algorithm sorts a fresh copy, in rotating order, so that slow periods affect all algorithms alike. The 1-minute load average was recorded before and after every configuration; it ranged over 2.5--3.4 on this 18-core machine. The output of every stable algorithm is checked against `std::stable_sort`, and the output of `std::sort` is checked for sortedness. Unless stated otherwise, `std::sort` is given the same comparator object as the other algorithms. That disables libc++'s branchless fast path for arithmetic keys, so for `int64` and `double` we also report `std::sort` with its default comparator.

*Testing.* The core suite runs 43,016 cases. They include every permutation of up to 7 elements and every word over ${0, 1, 2}$ of up to 7 letters under several parameter sets, 14 input families with 5 configurations each, the public API, probe behaviour and inconsistent comparators. A differential harness checks that Python and C++ agree in comparison count, random draws and output permutation on 1,176 cases, both with native 128-bit arithmetic and with the portable fallback. Known-answer tests check the generator. A randomized differential fuzzer ran about 50,000 Python-versus-C++ sorts with random parameters ($K$ 3..16, tiny and huge $N_0$, $alpha$, $n_b$, $G_"max"$), adversarial inputs that force the merge-sort fallback, and comparators that are not strict weak orders. An adversarial C++ suite runs under AddressSanitizer, UBSan and libc++ debug hardening at three optimization levels. It covers all sizes up to 2,000, exhaustive small inputs, 20,000 random parameter sets, a 60,000-iteration random fuzzer, $n$ up to $2.9 dot 10^7$, 50,902 comparator-exception injection points (the caller's range was unchanged every time) and 46,032 inconsistent-comparator runs. It found no wrong output, memory error or undefined behaviour in the sorting core. It did find one real bug and several hardening issues in the surrounding API, all fixed before the measurements reported here: `bool` conversion of comparator results, parameter validation, non-trivially-copyable types in the pointer API, and the default seed.

== Comparisons

@tab-cmp and @fig-cmp report comparisons per element on random permutations. Saybrook sort's measured counts sit on its exact recurrence, about $0.10 n$ above the information-theoretic minimum $log_2 n!$. Against TimSort it is at parity at $n = 10^3$ (+0.08%) and uses 0.1--0.5% fewer comparisons for $10^4 <= n <= 10^6$. It uses 0.007--0.026$n$ fewer than MS+BI(32) and 0.017--0.036$n$ more than MS+BI(128). Among comparison-efficient stable sorts it is therefore at parity, not ahead. It uses 16.6--23.6% fewer comparisons than libc++'s `std::sort`. Against libc++'s `std::stable_sort` it uses 35--58% fewer for trivially copyable types, for which `std::stable_sort` insertion-sorts runs of up to 128 elements. For types that are not trivially copyable, `std::stable_sort` is a plain merge sort and the gap shrinks to 0.6--5.5%.

#figure(
  text(size: 9pt)[#table(
    columns: 9,
    align: (left, right, right, right, right, right, right, right, right),
    inset: (x: 4pt, y: 3pt), stroke: none,
    table.hline(stroke: 0.6pt),
    table.header([*n*], [*log₂ n!*], [*exact*], [*Saybrook*], [*TimSort*], [*MS+BI 32*], [*MS+BI 128*], [*std::sort*], [*std::stable_sort*]),
    table.hline(stroke: 0.4pt),
    [$10^3$], [8.53], [8.63], [8.64], [8.64], [8.64], [8.60], [11.31], [20.43],
    [$10^4$], [11.85], [11.95], [11.95], [12.00], [11.97], [11.93], [14.93], [18.35],
    [$10^5$], [15.17], [15.27], [15.27], [15.32], [15.29], [15.25], [18.74], [35.08],
    [$10^6$], [18.49], [18.59], [18.60], [18.62], [18.60], [18.57], [22.30], [29.89],
    table.hline(stroke: 0.6pt),
  )],
  caption: [Comparisons per element on random permutations (mean of 5 inputs; Saybrook sort also averaged over 10 seeds per input). "exact" is the expected value from the recurrence of Theorem E (single-block configuration); the measured column uses the default blocked configuration with the probe on.],
) <tab-cmp>

#figure(image("figures/comparisons.svg", width: 92%), caption: [Comparisons above the information-theoretic minimum, $(C - log_2 n!) slash n$, on random permutations. The dashed line is the exact single-block recurrence; its oscillation with $log_2 n$ is real (Theorem E).]) <fig-cmp>


== Input invariance

@fig-inv runs Saybrook sort in the plain configuration (probe off) 1,000 times with different seeds on each of 14 input families of size 20,000. It also runs libc++'s two sorts once per family, since their counts are fixed for a fixed input. Saybrook sort's distribution is the same on every input: the family means agree to within 0.0006 comparisons per element, and the standard deviation is 0.0044--0.0048. By contrast, `std::sort` ranges from 2.0 to 35.3 comparisons per element and `std::stable_sort` from 5.0 to 42.6. A separate battery of 48 two-sample Kolmogorov--Smirnov and Anderson--Darling tests (16 families $times$ 3 sizes, 2,000 seeds each at $n = 2000$) found no rejection after Bonferroni correction. The smallest $p$ was $0.021$, and the $p$-values are uniform. Positive controls confirm that the tests detect a shift of a few comparisons.

#figure(image("figures/invariance.svg", width: 100%), caption: [Comparisons per element at _n_ = 20,000 on 14 input families (probe off). Saybrook sort: min--max over 1,000 seeds; its distribution is identical on every input (Theorem I). The libc++ sorts adapt to the input, which helps on presorted data and hurts on adversarial data.]) <fig-inv>


== Exact expectation and variance

@tab-exact compares the exact recurrence of Theorem E with measurements in the single-block configuration. Over 30 sizes from 2 to $10^7$ the largest $|z|$ is 2.3. The variance per element settles at about $0.36$, well under the proved bound ($limsup <= 1.503$). The default blocked configuration adds $0.0005 n$ to $0.0048 n$ comparisons over the single-block recurrence, well within the proved bounds of @sec-analysis.

#figure(
  table(
    columns: 6,
    align: (left, right, right, right, right, right),
    inset: (x: 4pt, y: 3pt), stroke: none,
    table.hline(stroke: 0.6pt),
    table.header([*n*], [*seeds*], [*exact C/n*], [*measured C/n*], [*z*], [*Var/n*]),
    table.hline(stroke: 0.4pt),
    [1,000], [8000], [8.6325], [8.6326], [0.37], [0.362],
    [100,000], [2000], [15.2728], [15.2728], [-0.13], [0.379],
    [1,000,000], [400], [18.5938], [18.5938], [-0.29], [0.374],
    [10,000,000], [160], [21.9097], [21.9097], [0.45], [0.365],
    table.hline(stroke: 0.6pt),
  ),
  caption: [Exact expected comparisons per element (Theorem E) versus the measured mean in the single-block configuration, probe off.],
) <tab-exact>

== Randomness is load-bearing

We replaced the random deal with a deterministic one: round-robin by position, or contiguous ("prefix"), a crude stand-in for pre-1962 self-selection. The output stays correct, but the cost now depends on the input. On banded inputs, and for the prefix deal on plain sorted or reversed input, whole cohorts land in a single gap. Measured in the default blocked configuration, the cost grows from 1.4$times$ the random-deal cost at $n = 10^3$ to 2.0--2.2$times$ at $n = 10^6$ (@fig-ablation). The ratio can exceed 2 at practical sizes because each item's block-classification comparisons are wasted when a whole cohort lands in one block. Theorem D shows that, for the single-block configuration, the cost tends to twice the random-deal cost. With the random deal every one of these inputs costs the same, to within $0.006 n$.

#figure(image("figures/ablation.svg", width: 62%), caption: [Comparisons with a deterministic deal relative to the random deal, on each deal's adversarial input (default blocked configuration, probe off).]) <fig-ablation>


== Running time

@tab-time and @fig-time report wall-clock time on random input, and @tab-fam reports $n = 10^6$ across input families. On random data at $n = 10^6$, Saybrook sort is faster than libc++'s `std::sort` called with a comparator object for 5 of 5 non-`std::string` element types, at 0.69--0.89$times$ its time, and at 0.76--0.81$times$ at $n = 10^7$. For `std::string` sorted by value it takes 1.17$times$ the time. At $n = 10^5$ the ratios are `int64` 0.97, `double` 0.81, 16-byte record 1.04, argsort 0.84, string pointer 0.79, `std::string` 0.88. Against `std::sort` with its default comparator, which enables libc++'s branchless fast path for arithmetic keys, the ratio is 2.21--2.31$times$, so libc++ wins on plain `int64` and `double`. Saybrook sort takes 0.29--1.03$times$ the time of `std::stable_sort` at $n = 10^6$; the best case is 3.4$times$ faster, on string pointers, where each comparison is a dependent load plus a string comparison. It takes 0.28--0.83$times$ the time of MS+BI(32), which makes nearly the same number of comparisons, so its advantage there comes from data movement and locality. Cache blocking is essential: the single-block variant (one Saybrook-quantile block, i.e. $n_b = 1$) takes 1.22--2.05$times$ the time of the default at $n = 10^6$ and 2.56--2.75$times$ at $n = 10^7$, although it makes slightly fewer comparisons.

The losses are just as clear. For small inputs ($n = 10^3$), Saybrook sort takes 1.5--4.1$times$ the time of `std::sort`. It moves every element about 14.5 times, and its fixed costs do not pay off at this size. On structured inputs (@tab-fam) the adaptive libc++ sorts win by large factors, for example 6.6$times$ on nearly sorted input and 3.8$times$ with 16 distinct keys. Saybrook sort deliberately does not adapt: its time, like its comparison count, is nearly the same on every non-monotone input, 33--40 ns per element for `int64` and records at $10^6$.

#figure(
  text(size: 8.6pt)[#table(
    columns: 9,
    align: (left, right, right, right, right, right, right, right, right),
    inset: (x: 4pt, y: 3pt), stroke: none,
    table.hline(stroke: 0.6pt),
    table.header([*input, n*], [*Saybrook*], [*Saybrook 1-block*], [*std::sort*], [*std::sort (<)*], [*std::stable_sort*], [*MS+BI 32*], [*MS+BI 128*], [*ratio*]),
    table.hline(stroke: 0.4pt),
    [`int64`, $10^6$], [32.8], [41.3], [39.4], [14.2], [33.6], [40.4], [43.6], [2.31],
    [`int64`, $10^7$], [35.0], [89.8], [46.3], [15.8], [39.3], [45.1], [48.6], [2.22],
    [`double`, $10^6$], [34.8], [42.5], [50.1], [15.8], [46.7], [57.1], [60.7], [2.21],
    [16-byte record, $10^6$], [36.0], [50.4], [40.5], [--], [44.1], [43.7], [47.7], [0.89],
    [16-byte record, $10^7$], [38.5], [106.0], [47.4], [--], [53.3], [49.1], [51.5], [0.81],
    [argsort, $10^6$], [38.9], [56.2], [50.3], [--], [71.0], [82.5], [86.1], [0.77],
    [string pointer, $10^6$], [152.8], [314.1], [182.2], [--], [527.0], [543.2], [526.8], [0.84],
    [`std::string`, $10^6$], [154.4], [282.7], [132.0], [--], [150.1], [185.0], [194.7], [1.17],
    table.hline(stroke: 0.6pt),
  )],
  caption: [Nanoseconds per element on random input (median). "std::sort (<)" uses the default comparator; all other columns use a comparator object. "ratio" is Saybrook sort's time divided by the fastest non-Saybrook algorithm; values below 1 mean Saybrook sort is fastest.],
) <tab-time>

#figure(image("figures/walltime.svg", width: 100%), caption: [Nanoseconds per element on random input, by element type (median; shaded bands, where visible, are interquartile ranges).]) <fig-time>

#figure(
  text(size: 8.6pt)[#table(
    columns: (auto, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr, 1fr),
    align: (left, right, right, right, right, right, right, right, right, right),
    inset: (x: 4pt, y: 3pt), stroke: none,
    table.hline(stroke: 0.6pt),
    table.header([], table.cell(colspan: 3, align: center)[_comparisons / n_], table.cell(colspan: 3, align: center)[_16-byte record, ns/elem_], table.cell(colspan: 3, align: center)[_pointer to string, ns/elem_], [*input*], [*Saybrook*], [*sort*], [*stable*], [*Saybrook*], [*sort*], [*stable*], [*Saybrook*], [*sort*], [*stable*]),
    table.hline(stroke: 0.4pt),
    [random], [18.60], [22.10], [29.90], [37.2], [41.0], [45.1], [144.1], [176.9], [472.4],
    [random dups], [18.59], [20.52], [29.89], [36.8], [38.3], [42.7], [162.3], [176.3], [402.0],
    [few unique], [18.60], [5.25], [28.59], [36.5], [8.9], [15.7], [123.4], [48.2], [182.7],
    [all equal], [1.00], [2.00], [7.98], [1.3], [0.7], [4.3], [3.0], [4.3], [22.3],
    [sorted], [1.00], [2.00], [7.98], [1.3], [0.5], [4.4], [2.8], [3.8], [28.7],
    [reversed], [1.00], [3.00], [37.02], [1.8], [0.8], [13.8], [3.4], [6.6], [101.5],
    [nearly sorted], [18.60], [15.64], [14.89], [38.5], [5.6], [6.4], [108.6], [35.3], [121.3],
    [sorted+tail], [19.59], [24.66], [8.23], [39.2], [10.5], [4.9], [109.0], [55.9], [47.6],
    [organ pipe], [19.10], [53.74], [23.00], [38.4], [29.4], [9.0], [110.7], [197.8], [81.0],
    [sawtooth], [18.60], [16.86], [14.05], [36.2], [10.6], [5.3], [115.9], [60.8], [131.9],
    [random runs], [18.60], [23.95], [13.96], [36.4], [28.7], [26.4], [112.2], [113.2], [158.2],
    [interleaved8], [18.60], [21.79], [24.17], [38.1], [26.3], [19.8], [108.2], [92.2], [143.6],
    [outward], [18.60], [17.18], [26.01], [38.0], [27.0], [11.8], [107.3], [87.2], [109.0],
    [block shuffled], [18.60], [23.20], [12.60], [39.7], [9.4], [5.3], [108.2], [52.7], [83.2],
    table.hline(stroke: 0.6pt),
  )],
  caption: [Input families at $n = 10^6$ (probe on): comparisons per element, and nanoseconds per element for 16-byte records and for pointers to strings. Saybrook sort's cost is flat except on monotone inputs, which the probe sorts in linear time; the libc++ sorts adapt to the input.],
) <tab-fam>

== Against TimSort on structured inputs

@tab-tim compares comparison counts with CPython's TimSort on all 14 families at $n = 10^5$. On random data and on data with $n slash 8$ distinct keys, Saybrook sort is marginally better. On every presorted or low-cardinality family TimSort is much better, for example 1.2 comparisons per element against 16.3 for a sorted array with a random 1% tail, and 7.9 against 15.3 for 16 distinct keys. The probe gives Saybrook sort $n - 1$ comparisons only on fully sorted, all-equal or strictly decreasing input. On nearly monotone input ("sorted+tail", "organ pipe") it spends up to $n - 1$ comparisons before giving up.

#figure(
  table(
    columns: 4,
    align: (left, right, right, right),
    inset: (x: 4pt, y: 3pt), stroke: none,
    table.hline(stroke: 0.6pt),
    table.header([*input (n = 10⁵)*], [*TimSort*], [*MS+BI 32*], [*Saybrook*]),
    table.hline(stroke: 0.4pt),
    [random], [15.32], [15.29], [15.27],
    [random dups], [15.32], [15.29], [15.27],
    [few unique], [7.86], [14.96], [15.27],
    [all equal], [1.00], [8.92], [1.00],
    [sorted], [1.00], [8.92], [1.00],
    [reversed], [1.00], [9.74], [1.00],
    [nearly sorted], [2.70], [13.76], [15.27],
    [sorted+tail], [1.21], [9.01], [16.26],
    [organ pipe], [2.00], [9.83], [15.77],
    [sawtooth], [6.28], [13.58], [15.28],
    [random runs], [9.21], [13.45], [15.28],
    [interleaved8], [9.53], [12.40], [15.27],
    [outward], [4.94], [12.31], [15.27],
    [block shuffled], [1.22], [12.41], [15.28],
    table.hline(stroke: 0.6pt),
  ),
  caption: [Comparisons per element against CPython's TimSort and merge sort with binary-insertion leaves.],
) <tab-tim>
