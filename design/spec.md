# ERRATA (v1.1) — read first

This is the v1.0 design specification produced by the design panel. **The paper (`paper/saybrook_sort.pdf`) supersedes it.** The algorithm (pseudocode, tie rules, RNG consumption order) is unchanged and is what `saybrook.py` / `saybrook.hpp` implement. The following v1.0 statements are wrong or stale; the corrected values come from the reviewed proofs (`paper/proofs.typ`) and the checks in `analysis/results/`.

| v1.0 statement | Correction |
|---|---|
| Python and C++ make "identical comparison sequences" | The **multiset** and count of `less()` calls, the RNG draws and the output permutation are identical. The C++ 8-way interleaved searches change only the call order, which matters only for stateful comparators. |
| Probe costs about e − 1 ≈ 1.7 comparisons on random input | 2e − 3 ≈ 2.44 |
| Blocks hold 3,584–7,168 items, or ≤ 7,168 items, w.h.p. | That is the range of the **mean** block size. Theorem B: no block exceeds about twice its mean (≈ 14.3k items), except with probability ≤ 2n·e^(−64). |
| Blocked overhead +0.001n to +0.002n over flat | Measured +0.0005n to +0.0048n. Proved bound: E C ≤ log2 n! + 0.2760n for all n, and 0.1643n + o(n) asymptotically. |
| BALANCE takes about 14·1.44√n draws | About 4.3 draws per transfer. Expected transfers ≈ 1.44√n. |
| Worst case 2n log2 n + 17n | Proved: 2n log2 n + 14.17n, plus n − 1 for the probe. The flat configuration gives 7/6·n. |
| Var C ≤ 1.5n for all n ≥ N0 | Proved for the flat configuration: ≤ 2.93n for all n, and lim sup Var/n ≤ 1.503. Measured 0.36–0.44n. No exponential tail is proved. |
| Exact recurrence / κ ∈ [0.096, 0.1063]; upper bound 0.132n / 0.138n | Exact recurrence for the flat configuration only. Computed κ ∈ [0.0959, 0.1063] for n ≥ 10^3. Proved: κ ≤ 0.2575 for all n and ≤ 0.1489 + o(1) asymptotically. κ(n) oscillates with log2 n and does not converge to a constant. |
| Size-bias 1.6/α, Var(q·nb) 1.1/α | The proofs use 2/(α ln 2) ≈ 2.89/α. |
| Deterministic deal costs (12/7) n log2 n; about 1.85× | 2n log2 n − 12.54n, asymptotically 2× (Theorem D). Measured 1.4× at 10^3 to 2.0–2.2× at 10^6 in the blocked configuration. |
| Theorem G / Lemma L / exponential tails | Not proved. Observed: no merge-sort fallback on random-deal runs. |
| Default seed 2026 | Both convenience APIs now draw a fresh seed from OS entropy. Explicit seeds remain reproducible. |
| Ids become uint64 when n ≥ 2^32 | The C++ header supports n < 2^32 and rejects larger n. The Python reference has no limit. |
| Video: n = 2048, 8 blocks | n = 512, ALPHA = 8, NBMAX = 8, giving 4 blocks. |
| Wall-clock tables | Superseded by `analysis/results/bench*.csv` and the paper. |
| Parameter checks | Now enforced: 3 ≤ K ≤ 16, ALPHA ≥ 1, 1 ≤ NBMAX ≤ 65536, valid DEAL. Theorem B's clause on mean block size assumes NBMAX is a power of two (the default, 4096, is). |
| Scratchpad file paths (validation prototypes) | Those prototypes were superseded by `saybrook.py` and `saybrook.hpp` in this repository. |

---

## name

Saybrook Sort: random college assignment, then admission into a founding skeleton

## pitch

Saybrook Sort is a stable Las Vegas comparison sort built on one mechanism: a uniformly random, quota-balanced assignment of elements to Yale's 14 residential colleges, followed by "admission" of the colleges into a frozen founding skeleton.

**How it works**
- **Assignment.** Every element is dealt to a college. Labels are drawn i.i.d. from a seeded PRNG. Size-restoring "transfers" then make each college exactly floor(n/14) or ceil(n/14) elements, and the resulting labeling is uniform over all balanced labelings.
- **Founding.** Saybrook is named for the town where Yale was founded. It is sorted first, by recursion, and frozen as the skeleton. Its quantiles cut the key range into cache-sized blocks.
- **Quadrangle merge.** Branford was carved with Saybrook out of the Memorial Quadrangle, and it is the only cohort the same size as the skeleton. It is sorted recursively and linearly merged in.
- **Admission rounds.** The other 12 colleges are admitted one per round, with cohort-to-list ratios 1/2, ..., 1/13. In each round:
  - every member does one two-level binary search in the list, which is frozen for that round;
  - members are staged by destination gap in an auxiliary buffer ("Old Campus");
  - members that land in the same gap are ordered by randomized binary insertion;
  - a backward interleave that makes no comparisons moves everyone in.

**Why the randomness matters.** Random assignment makes every college an exchangeable random sample of ranks. So the expected cost of each round, given everything before it, is a fixed function of sizes alone.

**Proved properties**
- The comparison count has the same distribution on every input, duplicates included.
- Its mean follows an exact recurrence: log2 n! + (0.096..0.106)n, i.e. n log2 n − (1.33..1.35)n.
- Variance is at most 1.5n.
- The worst case is deterministic, for every seed: 2n log2 n + 17n comparisons and O(n log n) time.

**Measured results**
- Comparisons:
  - 0.14–0.5% fewer than CPython's list.sort;
  - 17% fewer than libc++ std::sort;
  - 38–56% fewer than libc++ std::stable_sort.
- C++17 wall-clock against libc++:
  - 1.1–1.45x faster than std::sort and 1.2–1.4x faster than std::stable_sort on 16-byte records with a comparator lambda;
  - up to 5.3x faster than std::stable_sort with string-pointer comparators.
- A deterministic deal (the pre-1962 self-selection analogue) is provably and measurably about 1.85x worse on adversarial inputs.

## chosen_base_design

Base: the "microcosm" design (founding-platform admission rounds), which all three judges ranked first.

**Retained from microcosm**
- All 14 colleges are dealt uniformly at random with exact quotas.
- Saybrook is the recursively sorted skeleton and its quantiles are the block splitters.
- Branford is merged at ratio 1:1.
- Twelve admission rounds, each a batched binary search into the frozen list followed by a rebuild that makes no comparisons.
- Collision groups are ordered by randomized binary insertion (RBI); groups larger than GMAX go to a shuffled merge sort.
- Stability comes from a single-call (key, id) order.

**Changes that fix the judges' fatal flaws and weaknesses**

(1) **Heuristic add-ons removed.** The census/legacy classifier and the presortedness-triggered Powersort hand-off had six or more tuned constants and broke the invariance theorem, so both are gone. They are replaced by one exact O(n) probe: a top-level scan for non-decreasing or strictly decreasing input. It adds at most n−1 comparisons, costs about 1.7 comparisons on random input, and its effect on every theorem is a stated additive term. Run-adaptivity and low-entropy savings are now honestly listed as non-goals.

(2) **Worst-case constant corrected.** It was understated at 1.17 n log n. Now proved: at most 2 n log2 n + 17n comparisons for every input, every seed, and even inconsistent comparators.

(3) **Block size-bias term bounded.** Previously unproved. Now:
- block-overflow probability at most n·e^{−ALPHA/4};
- KL size-bias loss at most 1.6/ALPHA bits per element-round;
- measured +0.001n to +0.002n over the exact flat recurrence.

(4) **BALANCE simplified.** It is now "uniform random position; a member of an over-full college transfers to the lowest-indexed under-full college". It is position-symmetric, so the orbit argument proves uniformity, and it is about 4x cheaper in C++.

(5) **Search made exact.** It is the STL lower_bound form, which is two-level for every size (checked exhaustively for M ≤ 5000). For blocks h ≥ 1 the impossible gap 0 is excluded (lo0 = 1), because the block's splitter is known to be its minimum. The cost law per search is therefore exactly β(M).

(6) **Metaphor slips fixed.**
- "Old Campus" is now the staging buffer that holds exactly one college's cohort, grouped by destination gap. Before, halls were key ranges, which inverted the real per-college mapping.
- Cache blocks are plain engineering and carry no Yale name.
- Admission order follows founding years, but we do not claim it matches Yale's waves (7, +1, +1, +1, +2, +2), and we prove the order is cost-irrelevant.
- Quota remainder seats go to the youngest colleges, so Saybrook is never larger than Branford, matching the Memorial Quadrangle split in which Saybrook got the smaller part.

(7) **Spec made fully deterministic.** The PRNG, bounded-integer method, search form and RNG consumption order are fully specified. As a result the Python and C++ implementations make identical comparison sequences.

**Validation prototypes written for this design**
- Python reference: <session scratchpad>/final/sb.py
- Exact recurrence: .../scratchpad/final/exact.py
- C++17 header: .../scratchpad/final/saybrook.hpp
- Python/C++ identity harness: .../scratchpad/final/xcheck.py and xcheck.cpp. All 660 cases with n ≥ 2 match exactly in comparisons, RNG draws and output permutation.
- Benchmarks: .../scratchpad/final/bench2.cpp
- Invariance and variance: .../scratchpad/final/invc.cpp
- Doob ablation: .../scratchpad/final/ablate.py
- Deal uniformity: .../scratchpad/final/unif.py
- Constants: .../scratchpad/final/lam.py

## grafted_ideas

Ideas taken from the other designs, with what each became here:

- **From "comparisons" (judge rank 2).**
  - (a) The two-level decision-tree view of binary search. Every search is the STL lower_bound form, so each search's cost law is exactly ⌈log2 M⌉ − Bernoulli(2^⌈log2 M⌉/M − 1), with mean β(M). That gives an exact per-round cost and the Beta-binomial variance bound (Var of the round's search cost ≤ m(1+ρ)/4).
  - (b) Rényi-style exchangeability as the formal statement of what random assignment buys, adapted to batches. Conditioned on the past, a cohort occupies a uniformly random m-subset of the P+m slots.
  - (c) Old Campus staging. First-years wait in per-gap halls bounded above by a FroCo (a skeleton element) and move in by a linear pass. Here that is the staging buffer B plus the backward interleave.
  - Not taken: slack-aligned exact insertion. It would lower κ from 0.10 toward 0.058, but its bookkeeping costs 150–400 ns per element and it does not visualize as array reads and writes. It is noted as future work.
- **From "hardware".**
  - Stable "oracle" scatters: classify into a byte/short array, count, prefix-sum, scatter.
  - Branch-free Eytzinger classification, interleaved 8 ways.
  - A copy-back buffer discipline.
  - The redraw/fallback idea, here as a structural cap: GMAX plus merge sort, and NBMAX caps the classification depth.
  - Not taken: the position-direction-bit classifier. After the deal, members of different colleges are compared and their relative input order cannot be recovered from positions, so ids are needed anyway and the trick would add complexity for no gain.
- **From "adaptive".**
  - The fixed-versus-random ablation as the paper's showcase that randomness is load-bearing. Here it is Theorem D: any deterministic position-based deal admits inputs costing ≥ (12/7) n log2 n − O(n). The Doob experiment measured 27.8n and 28.7n against 15.27n at n = 10^5.
- **From "fidelity".**
  - An explicit table of deliberately unused facts.
  - Chronological honesty about founding order.
  - The (13/14)^L-style microcosm tail bounds, here as hypergeometric/Chernoff bounds on block sizes.
  - Not taken: the entryway hint. It needs a position-stratified sample, and a stratified sample is regular on sorted input, which destroys input-invariance.

## metaphor_mapping

- {"yale_fact": "In 1962 the Doob committee replaced self-selection with assigning incoming students to colleges 'essentially at random', ending the 'unseemly competition for bodies'. Under self-selection colleges had become type-sorted (Davenport for the Social Register, JE for artists, Calhoun for athletes, and so on).", "algorithm_element": "Phase 1 deal. Each element gets a college label from the seeded PRNG, independent of keys and positions. This is the load-bearing mechanism: it makes the rank→college map uniform for every input (Lemma M), which gives input invariance, the exact recurrence, tiny collision groups and balanced blocks. The pre-1962 analogue is any deterministic deal that depends only on positions. Theorem D gives an input costing ≥ (12/7) n log2 n − O(n), and Θ(n²) moves without the group cap. Measured at n=10^5: 27.8n (round-robin deal) and 28.7n (prefix deal), against 15.27n with the random deal.", "source_url": "http://archives.yalealumnimagazine.com/issues/00_05/deans.html"}
- {"yale_fact": "Yale 'makes every effort to represent the diversity of the entire undergraduate community within every residential college', so each college is 'a microcosm of the larger student population'. The viewbooks add that if X% of students come from the West Coast, about X% of each college does.", "algorithm_element": "Lemma M (microcosm/exchangeability). For every input, each college is a uniformly random t_c-subset of the ≺-ranks. Given everything revealed before round c, college c occupies a uniformly random m-subset of the P+m slots of list ∪ cohort. Consequences: each member's target gap is uniform; gap occupancy is uniform over compositions (Pólya), with P(G≥k) ≤ (m/(P+m))^k; and Saybrook's quantiles track the global quantiles, so blocks are balanced.", "source_url": "https://housing.yale.edu/undergraduate-housing/residential-colleges"}
- {"yale_fact": "In 1973 Yale distributed freshmen among its colleges 'always maintaining in each a 2 to 1 male-female ratio, as well as set numbers of scholarship and non-scholarship, private and public school students'.", "algorithm_element": "Exact quotas t_c = floor(n/14) + [c ≥ 14 − (n mod 14)]. Exact sizes do three things: recursion sizes are deterministic (≤ ceil(n/14)), which gives the deterministic depth and worst-case bound; the expectation recurrence is exact; and remainder seats go to the youngest colleges, so Saybrook is never larger than Branford.", "source_url": "https://www.thecrimson.com/article/1973/6/14/they-do-things-better-at-yale/"}
- {"yale_fact": "Dean Melanie Boyd: 'Housing transfers need to balance out across the colleges... The total numbers in each college should stay the same, even as a small set of students move.' Transfers are rare: in 2025 the Dean's Office approved 53 of 72 requests.", "algorithm_element": "BALANCE (transfers). Labels start i.i.d.; then repeatedly a uniformly random position is drawn, and if its college is over quota the member transfers to the lowest-indexed college still under quota, until every total is exact. The expected number of transfers is ≈1.44√n, which is ≈118 students (1.8%) at n=6,700. The procedure is position-symmetric, so the final labeling is uniform over all balanced labelings (orbit lemma, Theorem A).", "source_url": "https://yaledailynews.com/blog/2023/03/02/yale-deans-office-sees-83-residential-college-transfer-requests/"}
- {"yale_fact": "Incoming students are assigned before they arrive. Results are released at one moment (July 15, 2026, noon EDT) and then frozen: 'Once housing has been assigned, no requests for changes will be considered.'", "algorithm_element": "In each call, all labels (and transfers) are drawn before any comparison is made and are never revised. Because the deal ignores comparison outcomes, the partition is independent of the input. The proofs of Lemma M and Theorem I condition on this fixed partition.", "source_url": "https://college.yale.edu/welcome-yale-college/new-student-dates-deadlines"}
- {"yale_fact": "Saybrook is named for the Connecticut town (now Old Saybrook) where the Collegiate School, later Yale College, was founded in 1701 and taught from 1707 to 1716 before the school moved to New Haven.", "algorithm_element": "Founding (Phase 2). Saybrook is the only college sorted on the whole input, recursively, by Saybrook Sort itself. Its sorted roster is frozen as the skeleton that every other college is admitted into. Its quantiles σ_h are the block splitters, and each σ_h is known to be its block's minimum, which removes one search outcome per member and one merge comparison per block. Its size, floor(n/14), sets the recursion depth (log_14 n).", "source_url": "https://saybrook.yale.edu/about-saybrook/about-saybrook"}
- {"yale_fact": "Saybrook and Branford were carved out of James Gamble Rogers's Memorial Quadrangle: Branford got the larger part and Saybrook the smaller, and every facility had to be built twice. A shared Saybrook/Branford Room survives.", "algorithm_element": "Quadrangle merge (Phase 4b). Branford's block members are sorted independently, recursively ('built twice'), and then joined to the Saybrook slice by one linear merge through the buffer (the shared room). Proposition Q shows this is the only cohort for which recursive sorting plus merging beats insertion. Merge loss at ratio 1 is ≈0 bits per element, against ε̄+λ(1) ≈ 0.25 for insertion. At ratio 1/2 insertion wins (0.17 against 0.10+0.245).", "source_url": "https://branford.yale.edu/about/history"}
- {"yale_fact": "Most first-years live on Old Campus in halls set aside for their college and move into the college itself as sophomores.", "algorithm_element": "Staging (ADMIT step 2) and move-in (step 4). Round c's cohort, which belongs to exactly one college, is staged in the auxiliary buffer B, grouped into 'halls' by destination gap (a stable counting sort). It then moves into the main array by a backward interleave that makes no comparisons, so the sorted prefix grows by one college per round.", "source_url": "https://college.yale.edu/first-year-and-new-student-resources/housing-advising-and-camp-yale-form"}
- {"yale_fact": "FroCos are seniors chosen by each college to live among first-years. Their housing is assigned separately and they are removed from the room draw.", "algorithm_element": "Each staged hall g is bounded above by list element L[g], a resident of the frozen list who is never re-compared in this round. In the move-in, hall g is written immediately before L[g]. (A light structural correspondence.)", "source_url": "https://housing.yale.edu/undergraduate-housing/room-draw/room-draw-policies"}
- {"yale_fact": "The upper-level room draw gives each group a random selection appointment, and groups then pick suites in that order.", "algorithm_element": "Room draw (ADMIT step 3). A collision group (members that targeted the same gap) is shuffled with the PRNG, giving each member a random appointment. Members then choose their places in that order by binary insertion. The shuffle is load-bearing: it makes the group's cost law depend only on its size, so the round cost given the past is exactly R(P,m).", "source_url": "https://college.yale.edu/life-at-yale/living-on-campus/housing-draw"}
- {"yale_fact": "Every incoming undergraduate is assigned to one college and stays affiliated with it for all four years and beyond; students keep their identity.", "algorithm_element": "Student IDs. Each item carries its original index for life, and the order ≺ on (key, id) is decided with one call to less. That makes the sort stable and makes duplicates distinct, so the cost law does not depend on duplicates.", "source_url": "https://housing.yale.edu/undergraduate-housing/residential-colleges"}
- {"yale_fact": "Yale has 14 residential colleges, opened in waves: seven in 1933 (Branford, Calhoun/Grace Hopper, Davenport, Jonathan Edwards, Pierson, Saybrook, Trumbull), Berkeley in 1934, Timothy Dwight in 1935, Silliman in 1940, Morse and Ezra Stiles in 1962, and Benjamin Franklin and Pauli Murray in 2017.", "algorithm_element": "K = 14 sets the cohort ratios 1/2..1/13 and the recursion shrink factor of 14. Rounds admit colleges in founding-year order, alphabetical within a year: Davenport, Grace Hopper, Jonathan Edwards, Pierson, Trumbull, Berkeley, Timothy Dwight, Silliman, Ezra Stiles, Morse, Benjamin Franklin, Pauli Murray. Exchangeability proves this order is cost-irrelevant; it serves only as a canonical, reproducible order. We admit one college per round, not Yale's waves, because waves would raise collision loss.", "source_url": "https://www.yalealumnimagazine.com/articles/2108-how-the-colleges-were-born"}
- {"yale_fact": "Saybrook's colors are blue and gold.", "algorithm_element": "Visualization only, not an algorithmic claim. In the sound-of-sorting video, Saybrook members are drawn in blue with gold outlines and the other colleges get 13 distinct hues.", "source_url": "https://saybrook.yale.edu/about-saybrook/college-arms-and-badge"}

## saybrook_role

**Grounding fact.** Saybrook is named for the town where the Collegiate School (Yale) was founded in 1701 and where it taught from 1707 to 1716. Every later class joined an institution founded there. (https://saybrook.yale.edu/about-saybrook/about-saybrook)

**Saybrook is the founding college**, and that is an algorithmic role, not a label. It does five jobs no other college does:
1. **Only whole-input sort.** It is the only college sorted on the whole input, recursively, by Saybrook Sort itself. The recursion depth ⌈log_14(n/N0)⌉ + 1 comes from Saybrook's size, floor(n/14).
2. **Frozen skeleton.** Its sorted roster is the skeleton: the first list in every block, which Branford is merged into and the other twelve colleges are admitted into. No Saybrook member is ever re-compared for placement after the founding sort.
3. **Block splitters.** Its quantiles σ_h, at Saybrook ranks r_h = floor(h(s+1)/nb) − 1, are the block splitters. Each block's starting list is exactly its own contiguous Saybrook slice, an inherited random sample of that key range, with nothing resampled.
4. **Known block minimum.** Every splitter is known to be the minimum of its block. Members of block h ≥ 1 therefore search over P_h outcomes instead of P_h+1, and the Quadrangle merge emits σ_h without a comparison. The total number of search outcomes then equals the flat case exactly, which is what makes the blocked cost bound tight.
5. **Balance via the microcosm property.** Saybrook's members are a uniform random sample of ranks (Lemma M), so the blocks it defines are balanced with probability ≥ 1 − n·e^{−64} for ALPHA = 256 (Theorem B).

**Branford, the secondary distinguished college.** Branford was carved with Saybrook out of the Memorial Quadrangle, with every facility built twice. It is the only cohort the same size as the skeleton. It is sorted independently and merged 1:1 (Proposition Q). The quota rule never gives Saybrook a remainder seat, so Saybrook is never the larger of the pair, matching the fact that it got the smaller part of the Quadrangle.

**Facts deliberately not used** (to avoid decoration):
- legacy pins;
- the Tyng Cup and Harkness Cup;
- the Saybrook Strip;
- Heads of College terms;
- the 2026 second draw;
- the 2025 hall re-solve;
- the Killingworth court and Wrexham Tower;
- sister houses;
- the Squiche;
- Paul Hudak / Haskell;
- the four colleges that house first-years directly.

## algorithm_pseudocode

SAYBROOK SORT, specification v1.0
Python and C++17 implementations of this text produce identical comparison sequences, RNG draws and outputs for the same seed. This has been verified on 660 cases.

INPUT: a[0..n); a strict weak order less(u,v) on keys; a 64-bit seed.
OUTPUT: the stable sorted permutation of a.

=== 0. PRIMITIVES ===
All arithmetic below is mod 2^64. Python must mask with & (2^64−1).

0.1 RNG: xoshiro256**, seeded by SplitMix64.
  seed:
    z ← seed
    for i = 0..3:
      z ← z + 0x9E3779B97F4A7C15
      x ← z
      x ← (x ⊕ (x≫30))·0xBF58476D1CE4E5B9
      x ← (x ⊕ (x≫27))·0x94D049BB133111EB
      s[i] ← x ⊕ (x≫31)
  next64():
    r ← rotl(s1·5, 7)·9
    t ← s1≪17
    s2 ⊕= s0;  s3 ⊕= s1;  s1 ⊕= s2;  s0 ⊕= s3;  s2 ⊕= t;  s3 ← rotl(s3, 45)
    return r
  bounded(m), for m ≥ 1, uniform on [0,m) (Lemire, unbiased):
    x ← next64(); p ← x·m as a 128-bit product; l ← p mod 2^64
    if l < m:
      t ← (2^64 − m) mod m
      while l < t: x ← next64(); p ← x·m; l ← p mod 2^64
    return p ≫ 64
  shuffle(arr, lo, hi):
    for i = hi−lo−1 down to 1: j ← bounded(i+1); swap arr[lo+i], arr[lo+j]

0.2 Items and order.
  An item is (key, id), where id is the original index (uint32; uint64 if n ≥ 2^32).
  PREC(x, y) means x ≺ y and makes exactly one call to less:
    if x.id < y.id: return NOT less(y.key, x.key)
    else:           return less(x.key, y.key)
  Branch-free C++ form: sw ← x.id < y.id; return less((sw?y:x).key, (sw?x:y).key) XOR sw.

0.3 LB(arr, first, last, x): STL lower_bound form; this exact form is mandatory.
  len ← last − first
  while len > 0:
    half ← len ≫ 1
    if PREC(arr[first+half], x): first ← first + half + 1; len ← len − half − 1
    else: len ← half
  return first
  It returns first + #{y in the range : y ≺ x}. Over M = len+1 outcomes every leaf is at depth floor(log2 M) or ceil(log2 M).
  Branch-free equivalent: c ← PREC(...); first += (half+1)&(−c); len ← half − (c & ~len & 1).

0.4 RBI(arr, lo, hi), randomized binary insertion:
  shuffle(arr, lo, hi)
  for i = lo+1 .. hi−1:
    x ← arr[i]; p ← LB(arr, lo, i, x)
    move arr[p..i) one slot right; arr[p] ← x

0.5 MSORT(arr, scr, lo, hi), top-down merge sort:
  if hi − lo ≤ 1: return
  mid ← lo + (hi − lo) div 2
  MSORT(arr, scr, lo, mid); MSORT(arr, scr, mid, hi)
  merge arr[lo,mid) and arr[mid,hi) into scr[lo,hi), taking the right head iff PREC(right head, left head)
  copy scr[lo,hi) → arr[lo,hi)

=== PARAMETERS (defaults) ===
- K = 14 colleges (3 ≤ K ≤ 16).
- N0 = 32, forced up to at least K−1.
- ALPHA = 256.
- NBMAX = 4096 (a power of 2).
- GMAX = 32.
- PROBE = on.

College indices:
  0 Saybrook, 1 Branford, 2 Davenport, 3 Grace Hopper, 4 Jonathan Edwards, 5 Pierson, 6 Trumbull,
  7 Berkeley, 8 Timothy Dwight, 9 Silliman, 10 Ezra Stiles, 11 Morse, 12 Benjamin Franklin, 13 Pauli Murray.

=== TOP LEVEL ===
SAYBROOK_SORT(a, less, seed):
  rng ← RNG(seed)
  A[i] ← (a[i], i) for all i
  B ← n-item scratch array
  SAY(0, n, top=true)
  return [A[i].key]

=== SAY(lo, hi, top): sort A[lo..hi) by ≺, using B[lo..hi) as scratch ===
n ← hi − lo; if n ≤ 1: return

PHASE 0, probe (only when top and PROBE):
  if less(A[lo+1].key, A[lo].key):
    i ← 1; while i+1 < n and less(A[lo+i+1].key, A[lo+i].key): i ← i+1
    if i = n−1: reverse A[lo..hi); return          // strictly decreasing
  else:
    i ← 1; while i+1 < n and NOT less(A[lo+i+1].key, A[lo+i].key): i ← i+1
    if i = n−1: return                             // non-decreasing, already stable-sorted

BASE CASE: if n ≤ N0: RBI(A, lo, hi); return

PHASE 1, Assignment Day:
  q ← n div K; r ← n mod K
  t_c ← q + [c ≥ K − r] for c = 0..K−1
  i.i.d. labels:
    i ← 0
    while i < n:
      x ← next64()
      for k = 0..15:
        v ← (x ≫ 4k) & 15
        if v < K: lab[i] ← v; i ← i+1; if i = n: break
  N_c ← #{i : lab[i] = c}
  E ← Σ_c max(0, N_c − t_c)
  d ← 0
  BALANCE (transfers):
    while E > 0:
      p ← bounded(n); c ← lab[p]
      if N_c > t_c:
        while N_d ≥ t_d: d ← d+1
        lab[p] ← d; N_c ← N_c−1; N_d ← N_d+1; E ← E−1
  off_c ← t_0 + … + t_{c−1}
  stable scatter: for i = 0..n−1 in increasing order: B[lo + off_{lab[i]}] ← A[lo+i]; off_{lab[i]} ← off_{lab[i]} + 1
  copy B[lo..hi) → A[lo..hi)
  Now college c occupies [lo+Off_c, lo+Off_c+t_c), where Off_c = t_0+…+t_{c−1}, with members in input order.

PHASE 2, Founding:
  s ← t_0
  SAY(lo, lo+s, false)

PHASE 3, Blocks (cache blocking; no Yale counterpart claimed):
  nb ← 1; while 2·nb ≤ NBMAX and (s+1) div (2·nb) ≥ ALPHA: nb ← 2·nb
  r_0 ← 0; r_h ← (h·(s+1) div nb) − 1 for h = 1..nb−1; r_nb ← s
  σ_h ← A[lo + r_h] for h = 1..nb−1
  if nb > 1:
    Eytzinger tree T[1..nb−1]:
      FILL(k): if k < nb: FILL(2k); T[k] ← σ_next; next ← next+1; FILL(2k+1)
      start with next = 1 and call FILL(1)
    classify every position i in [s, n), in increasing order:
      j ← 1
      repeat log2(nb) times: j ← 2j + [PREC(T[j], A[lo+i])]
      blk[i] ← j − nb
    for every Saybrook position p in [0, s): blk[p] ← the h with r_h ≤ p < r_{h+1}
  else:
    blk[i] ← 0 for all i
  col[i] ← the c with Off_c ≤ i < Off_c + t_c
  cnt[h][c] ← #{i : blk[i] = h and col[i] = c}
  st[h][c] ← exclusive prefix sums of cnt in (h, then c) lexicographic order
  stable scatter: for i = 0..n−1 in increasing order: B[lo + st[blk[i]][col[i]]] ← A[lo+i]; st[blk[i]][col[i]] ← st[blk[i]][col[i]] + 1
  copy B → A
  When nb = 1 this scatter is the identity and may be skipped.
  Layout: block h occupies [base_h, base_h + Σ_c cnt[h][c]), and inside it are its sorted Saybrook slice, then colleges 1, 2, …, K−1 (each in input order).

PHASE 4, for each block h = 0..nb−1 in increasing order (base ← base_h, a ← cnt[h][0], b ← cnt[h][1]):
  4a Branford:
    SAY(base+a, base+a+b, false)
  4b Quadrangle merge: merge the Saybrook slice A[base, base+a) with Branford A[base+a, base+a+b) into B[base, base+a+b):
    if h ≥ 1 and a > 0: emit the Saybrook head first, without a comparison (σ_h is the block minimum)
    then repeatedly take the Branford head iff PREC(Branford head, Saybrook head)
    when one side is exhausted, copy the rest
    copy B[base, base+a+b) → A
  4c Admission rounds:
    P ← a + b; lo0 ← (h ≥ 1 ? 1 : 0)
    for c = 2..K−1:
      m ← cnt[h][c]
      if m > 0: ADMIT(base, P, m, lo0); P ← P + m

ADMIT(base, P, m, lo0):
  L = A[base, base+P) is sorted; the cohort is A[cb, cb+m), where cb = base + P.
  1 Search:
    for k = 0..m−1: g_k ← LB(A, base+lo0, base+P, A[cb+k]) − base        // g_k ∈ [lo0, P]
    L is frozen for the whole round.
  2 Stage on Old Campus: stable counting sort of the cohort by g into B[cb, cb+m):
    cnt[0..P+1] ← 0; for each k: cnt[g_k + 1] ← cnt[g_k + 1] + 1; take prefix sums
    for k = 0..m−1: pos ← cnt[g_k]; cnt[g_k] ← cnt[g_k] + 1; B[cb+pos] ← A[cb+k]; gB[pos] ← g_k
  3 Room draw: scan B[cb, cb+m) for maximal runs [u, v) of equal gB. For each run with G = v−u ≥ 2, in increasing u:
    if G ≤ GMAX: RBI(B, cb+u, cb+v)
    else: shuffle(B, cb+u, cb+v); MSORT(B, A, cb+u, cb+v)    // A's cohort region is free scratch
  4 Move-in (zero comparisons):
    i ← P−1; k ← m−1; w ← P+m−1
    while k ≥ 0:
      g ← gB[k]
      while i ≥ g: A[base+w] ← A[base+i]; w ← w−1; i ← i−1      // C++: one memmove per run
      A[base+w] ← B[cb+k]; w ← w−1; k ← k−1
    Invariant: w = i + k + 1 ≥ i, so no unread list element is overwritten.

TIE RULES: every tie is broken by student id inside PREC. The probe uses raw less (non-decreasing means stable-sorted; strictly decreasing has no ties, so reversing is stable).

RNG CONSUMPTION ORDER (fixed): for each call with n > N0, in this order:
  1. label nibbles;
  2. BALANCE draws;
  3. the Saybrook recursion;
  4. then for each block in order: the Branford recursion, then for each round, the group shuffles in increasing gap order.
Base calls draw their shuffle. The probe draws nothing.

CONFIGURATIONS
- "Plain": PROBE off (used by the invariance theorem).
- "Flat": NBMAX = 1 (used by the exact theorem).
- Default: both on.
- Video: N0=32, ALPHA=16, NBMAX=8, n=2048, giving 8 blocks.
- Exhaustive tests: K=3, N0=2, ALPHA=1, NBMAX=4, GMAX=2.

C++17 API
  saybrook::sort(first, last, less, seed, Params{})
  - Direct mode, when T is trivially copyable and sizeof(T) ≤ 32: Item = {T key; uint32 id}.
  - Indirect mode otherwise: Item = {uint32 id} with key = first[id]. After sorting, apply the permutation with one move per element. The comparison sequence is identical in both modes.
  Allowed optimizations (none of them changes the set of comparisons):
  - 8-way interleaved branch-free LB and classification;
  - memmove runs in the move-in;
  - copies of the splitters in T.

=== VIDEO MAPPING (single array A plus buffer B with copy-back; sound pitch ∝ value of each accessed item) ===
- P0 probe: a left-to-right compare sweep. On random input it stops after about 2 comparisons; on sorted input it is one full sweep and the video ends.
- P1 deal:
  - bars are tinted by college (Saybrook in blue with a gold outline);
  - about 1.44√n bars blink and change hue (the transfers);
  - 14 write cursors fill B, so B becomes 14 noisy segments, each a "microcosm" with the same value histogram as the whole;
  - a copy-back sweep follows.
- P2 founding: the leftmost 1/14 of the array replays the whole choreography at 1/14 scale (fractal) and ends as a smooth ramp.
- P3 blocks:
  - each non-Saybrook bar triggers log2(nb) comparison flashes hopping inside the Saybrook ramp;
  - one scatter into B and a copy-back follow;
  - the array becomes nb noisy steps (a staircase), each starting with a short ramp.
- P4, block by block from left to right:
  - Branford's segment is sorted (a mini fractal or an insertion sort);
  - two adjacent ramps merge through B and are copied back;
  - then 12 rounds. In each round, about log2(P) comparison flashes per member narrow down inside the block's ramp; the cohort drops into B grouped by gap, with tiny insertion sorts for collisions; a right-to-left sweep then stretches the ramp to absorb the cohort. Noise shrinks one college-width per round until the block is a clean ramp.
- The final frame is one ramp.
- Instrumentation: the Python reference emits events cmp(arrA, i, arrB, j) for each less() call (splitter reads are reported at their A positions), write(arr, i), and phase(name) markers. Replaying the event stream reproduces the final array.

## data_structures

**Main arrays**
- A[0..n): items (key, id), with id uint32 (uint64 if n ≥ 2^32). This is the main array, the only one the video shows.
- B[0..n): items. This is the auxiliary buffer ("Old Campus"); everything written to it is copied back or moved back into A.

**Side tables** (integers, not elements; the video may show them as tints)
- lab[0..n) uint8: college labels of the current call. Each call reuses the shared array; a call only needs it until its own scatter.
- blk[0..n) uint16: block index (< NBMAX = 4096). Reused the same way.
- cnt[nb][K] and st[nb][K]: uint32 counters per call. Size ≤ 4096·14·4 bytes = 229 KB at the maximum. They are local to the call because Branford recursion happens inside the block loop.
- T[1..nb−1]: splitter tree in Eytzinger layout. C++ stores copies of the items; Python stores positions in A, so visual reads map to array positions.
- gap[0..m), gB[0..m), cntg[0..P+2): uint32 work arrays for ADMIT. One shared allocation of size n (n+2 for cntg) is enough, because ADMIT never recurses.
- RNG state: 4×uint64, plus a draw counter used in tests.

**Memory**
- 2n·(sizeof(key)+4) bytes for A and B, plus 3n bytes for lab and blk, plus 12n bytes for the ADMIT arrays in the simple layout (these can be capped at the maximum block size).
- Recursion stack ≤ ⌈log_14(n/N0)⌉ + 2 frames.

**Copy discipline**
- The input is copied into A once at the start and written back to the user's array once at the end. If the comparator throws, the user's array is untouched (strong guarantee in direct mode).

**Visualization event protocol (Python reference)**
- tracer.cmp(('A'|'B', i), ('A'|'B', j)) on every less() call;
- tracer.write(('A'|'B', i), item);
- tracer.phase(name, lo, hi).
- Required invariant: the number of cmp events equals the comparison counter.

**Statistics returned**
- comparisons, RNG draws, transfers, msort_groups, max_group, moves.

## invariants

The invariants below hold for every seed. Notation: ≺ is the order (key, then id).

- **I0 (single-call total order).** PREC(x,y) = [x ≺ y], where x ≺ y ⇔ less(x.key,y.key) ∨ (¬less(y.key,x.key) ∧ x.id<y.id). ≺ is a strict total order on items, and each evaluation calls less once.
- **I1 (deal).** After Phase 1, A[lo..hi) is a permutation of its input. College c occupies the contiguous range [Off_c, Off_c+t_c) with its members in input order, and its size is exactly t_c.
- **I2 (founding).** After Phase 2, A[lo..lo+s) is ≺-sorted (induction).
- **I3 (blocks).** Take σ_0 = −∞ and σ_nb = +∞. Then block h = {x : σ_h ⪯ x ≺ σ_{h+1}}, i.e. blocks are consecutive ≺-intervals laid out in increasing h. The Saybrook slice of block h is exactly Saybrook ∩ block h, already sorted, and for h ≥ 1 its first element σ_h is the block minimum.
- **I4 (list).** Let L_c be the list at the start of round c in block h: L_c = A[base, base+P) is the ≺-sorted union of the block's Saybrook slice and its members of colleges 1..c−1. The cohort region A[base+P, base+P+m) holds exactly the block's college-c members.
- **I5 (search).** g_k = #{y ∈ L : y ≺ x_k}. For h ≥ 1, L[0] ≺ x_k is already known, so searching L[1..P) and adding 1 gives the same value. Every member with gap g lies strictly between L[g−1] and L[g].
- **I6 (staging).** After step 2, B[cb..cb+m) holds the cohort grouped by non-decreasing gap, and gB[j] is the gap of B[cb+j]. After step 3, each group is ≺-sorted and gB is unchanged, because a group is homogeneous in gap.
- **I7 (move-in).** Throughout step 4, w = i + k + 1, and A positions > w are final. On exit (k = −1), w = i and A[base..base+i] are already in place. The result is group 0, L[0], group 1, …, L[P−1], group P, which is ≺-sorted.
- **I8 (sizes).** Recursive calls have size t_0 = floor(n/K) < n (Saybrook) or b_h ≤ t_1 ≤ ceil(n/K) < n (Branford in block h). Collision-group sorts have size ≤ m ≤ ceil(n/K).
- **I9 (resource caps).** Every search makes ≤ ⌈log2 n⌉ comparisons. Classification makes exactly log2 nb ≤ log2 NBMAX = 12 comparisons per element. RBI makes ≤ 5 comparisons per element (G ≤ 32), and MSORT ≤ ⌈log2 G⌉ per element. All loops are bounded independently of comparator answers.
- **I10 (obliviousness).** All labels of a call are fixed before any comparison of that call. Comparison outcomes never influence any random choice. They only decide which list position is probed next and which gap an element gets, so group sizes depend on outcomes while the draws themselves stay independent.

## correctness_proof_outline

Model and notation. RNG analysis treats next64 as i.i.d. uniform. All correctness statements hold for every RNG outcome. β(M) = floor(log2 M) + 2(M − 2^floor(log2 M))/M and ε(M) = β(M) − log2 M ∈ [0, 0.0861]. I(G) = Σ_{i=2..G} β(i). MS(G) = MS(floor(G/2)) + MS(ceil(G/2)) + Mg(floor(G/2), ceil(G/2)). J(G) = I(G) if G ≤ GMAX, else MS(G). Mg(a,b) = a+b−a/(b+1)−b/(a+1). H is the binary entropy.

PART A: CORRECTNESS (deterministic, every seed)

L1 (order). ≺ is a strict total order and PREC decides it with one call.
- If x.id<y.id: x≺y ⇔ key_x ≤ key_y ⇔ ¬less(y,x).
- If x.id>y.id: x≺y ⇔ key_x < key_y.
- Ids are distinct, so ≺ is total. The ≺-sorted arrangement is unique and equals the stable sorted order: it sorts by key and orders equivalent keys by original index.

L2 (probe). A non-decreasing input is already stably sorted. A strictly decreasing input has no equivalent pairs, so its reversal is the unique stable order.

L3 (RBI, MSORT). Shuffling permutes the elements. In binary insertion the invariant is "arr[lo..i) is ≺-sorted". LB returns lo + #{y ≺ x}, so inserting there preserves sortedness. MSORT is a standard merge sort.

L4 (deal).
- The scatter is a permutation, with colleges contiguous in input order.
- BALANCE changes a label only from an over-full college to an under-full one, never over-filling a target, and it decrements E. While E>0 an over-full college has a member, so a single draw succeeds with probability ≥ (t_c+1)/n ≥ 1/14. Hence BALANCE terminates with probability 1, after at most 14E expected draws, and leaves exactly t_c members per college.

L5 (blocks). In Eytzinger layout, T is a perfect BST whose in-order sequence is σ_1..σ_{nb−1}. The descent goes right iff σ_j ≺ x, so it ends at leaf nb + #{h ≥ 1 : σ_h ≺ x}. For Saybrook members, block membership by rank is consistent with I3. The stable scatter lays the blocks out in increasing order of ≺-interval.

L6 (Quadrangle merge). This is the merge of two ≺-sorted lists. For h ≥ 1, emitting σ_h first is correct because σ_h ≺ every member of block h.

L7 (round). Assume I4.
- LB gives exact gap ranks (I5).
- Every element of group g lies in the open ≺-interval (L[g−1], L[g]), so for a group member z and a list element L[i]: z ≺ L[i] ⇔ g ≤ i.
- Groups are sorted internally (L3), and for groups g < g' every member of g is ≺ L[g] ⪯ L[g'−1] ≺ every member of g'.
- Hence "group 0, L[0], group 1, …, L[P−1], group P" is ≺-sorted. I7 shows the backward interleave writes exactly this sequence in place, never overwriting an unread element: when it copies L[i] to position w we have w ≥ i, and positions > i have already been read.
- So I4 holds for the next round.

THEOREM 1 (correctness, Las Vegas, stability). For every input, every strict weak order and every seed, SAY(0,n) leaves A ≺-sorted. The output is therefore the unique stable sorted permutation, independent of the seed.
- Proof by strong induction on n. The base case and the probe are L2–L3.
- Otherwise L4 gives the deal, I2 the founding, L5 the blocks, the induction hypothesis Branford, L6 the merge, L7 the rounds. Blocks are consecutive ≺-intervals laid out in order, so the concatenation is sorted.
- Termination follows from I8.
- Robustness: if less is not a strict weak order (e.g. NaN), every loop is still bounded (I9), so the algorithm terminates within the bounds of Theorem W and outputs a permutation of the input.

PART B: WHAT RANDOM ASSIGNMENT BUYS (theorems and proof outlines)

THEOREM A (uniform balanced deal). The labeling after BALANCE is uniform over the multinomial(n; t_0..t_{K−1}) balanced labelings.
- Proof: i.i.d. labels are exchangeable. Each BALANCE step draws a uniform position and decides from that position's label and the counts only. So for any permutation π of positions, the output composed with π has the same law as the output.
- An S_n-invariant law supported on the single S_n-orbit of labelings with counts t is uniform.
- Expected number of transfers: Σ_c E(N_c−t_c)^+ ≈ 14·√(n·(1/14)(13/14))/√(2π) ≈ 1.44√n.
- Empirical check: χ² over all 210 labelings (n=7, K=3) gave z=−0.47; over 180 labelings (n=6, K=4), z=−0.77.

LEMMA M (microcosm/exchangeability). Fix any input and let Λ(r) be the college of the item of ≺-rank r. By Theorem A and the input-independence of the deal (I10), Λ is uniform over balanced labelings of the ranks, for every input. Consequences:
- (a) Each college is a uniform t_c-subset of ranks.
- (b) Let F_{c−1} be everything revealed before round c: Saybrook's and Branford's sorted order, earlier rounds, and the recursive calls. Conditional on F_{c−1}, college c's ranks form a uniform m-subset of the P+m slots of L ∪ cohort. Hence the gap-occupancy vector is uniform over compositions of m into P+1 parts.
- (c) The marginal law of one gap's occupancy is P(G=k) = C(P+m−k−1, P−1)/C(P+m, P), and P(G ≥ k) = Π_{i<k}(m−i)/(P+m−i) ≤ (m/(P+m))^k.
- (d) Each member's gap is uniform on {0..P}, or on {1..P_h} within block h ≥ 1.
- Proof: a uniform labeling conditioned on the induced order among colleges 0..c−1 leaves college c's positions uniform among the remaining slots of the union (exchangeability). Stars and bars then gives (b) and (c).

THEOREM I (input invariance, plain configuration: PROBE off).
For every n, the law of the comparison count C(X) is the same for every input X of size n. This includes inputs with duplicates, because ≺ makes all items distinct.
- Proof by strong induction. The base case is a uniform shuffle followed by binary insertion, whose cost depends only on the relative-rank sequence, which is uniform.
- For n > N0, every cost component is either a function of Λ, or the cost of a call that receives fresh randomness and whose law, by induction, depends only on its size:
  - classification costs exactly log2 nb per element;
  - the merge depends on the Saybrook/Branford interleaving pattern;
  - each search depends only on the target gap and the list size, not on processing order;
  - collision groups are shuffled before being sorted;
  - the recursive calls.
- Draws consumed after a data-dependent stopping time are still i.i.d. (strong Markov property of i.i.d. sequences).
- Λ's law is input-free, so C's law is input-free.
- With PROBE on: C = p(X) + 1[probe fails]·C_core, where p(X) ∈ [1, n−1] is deterministic, and on random-order input E p(X) ≈ e−1.
- Note: shuffling and then running any deterministic sort is also input-invariant. Our claim is that the invariance comes for free from the deal the algorithm needs anyway, together with T, V, B and G below.

THEOREM T (exact expectation, flat configuration NBMAX=1, PROBE off).
  C(n) = 0 for n ≤ 1
  C(n) = I(n) for 2 ≤ n ≤ N0
  C(n) = C(t_0) + C(t_1) + Mg(t_0, t_1) + Σ_{c=2}^{K−1} R(P_c, t_c) otherwise,
  where P_c = t_0+…+t_{c−1} and R(P,m) = m·β(P+1) + (P+1)·Σ_{k=2}^{m} P(G=k)·J(k).
- Proof: the tower property over F_{c−1}.
  - E[merge] = Mg because the interleaving is uniform: the expected tail left when one list runs out is a/(b+1) + b/(a+1).
  - E[search cost | F_{c−1}] = Σ_g E[G_g]·depth(g) = m·β(P+1), because every gap has E G_g = m/(P+1) and LB is two-level.
  - E[Σ_g J(G_g)] = (P+1)·E J(G), by Lemma M(c) and linearity.
  - The shuffled group cost has mean J(G): each insertion's relative rank is uniform, giving β(i).
- Numbers. κ(n) := (C(n) − log2 n!)/n is:
  | n | κ(n) |
  |---|---|
  | 10^3 | 0.1031 |
  | 10^4 | 0.1004 |
  | 10^5 | 0.1058 |
  | 10^6 | 0.1050 |
  | 10^7 | 0.0989 |
  Over all 1000 < n ≤ 2·10^4 and 3000 sampled n ≤ 2·10^7, κ ∈ [0.096, 0.1063]. So C(n) = n log2 n − (1.33..1.35)n + O(log n).
- Simulation matches within 2 standard errors on 8 input families.

LEMMA L (per-round loss, explains the constant). ℓ(P,m) := R(P,m) − log2((P+m)!/P!) = m·[ε(P+1) + λ(ρ)] + O(1), with ρ = m/(P+1) and
  λ(ρ) = E[J(G)]/ρ − [(1+ρ)·log2(1+ρ)/ρ − 1/ln 2],  G ~ Geometric(q = ρ/(1+ρ)).
- λ(1)=0.190, λ(1/2)=0.114, λ(1/3)=0.081, …, λ(1/13)=0.021, and Σ_{c=2}^{13} λ(1/c) = 0.549.
- The finite-size check matches to within 10^{-4}: for (P,m) = (20000, 10000), ℓ/m = 0.1878 against 0.0739 + 0.1140.
- Since log2 n! telescopes exactly over the same steps, κ(n) = ε̄(n) + Λ_14 + o(1), where Λ_14 = 0.549/12 = 0.0457 and ε̄ ∈ [0, 0.0861] is a weighted average of rounding terms. This is why κ oscillates with frac(log2 n).

PROPOSITION Q (Quadrangle optimality: merge versus insert). Admitting a cohort of ratio ρ by insertion loses ε̄ + λ(ρ) per member. Sorting it recursively and merging loses κ + μ(ρ), where μ(ρ) = (1+1/ρ)(1 − H(ρ/(1+ρ))).
- At ρ = 1: 0.10 + 0 against 0.057 + 0.19 = 0.25, so merging wins.
- At ρ = 1/2: 0.10 + 0.245 against 0.057 + 0.114 = 0.17, so insertion wins.
- Branford is therefore the unique cohort that should be merged.

THEOREM K (two-sided bound, all configurations).
- Lower bound: log2 n! ≤ E C(n). By Yao's principle the expectation on a random input is ≥ log2 n!, and by Theorem I it is the same on every input.
- Upper bound: E C(n) ≤ log2 n! + κ̄n + O(n·log N0/N0), with κ̄ = [(12/14)·0.0861 + 0.549/14]/(12/14) = 0.132 for flat, plus 1.6/ALPHA for blocks (0.138 at ALPHA = 256).
- Proof: sum Lemma L with ε ≤ 0.0861; merge and base-case losses are O(log) per call; recursion multiplies by 1/(1 − 2/14).
- Blocks: a member of block h pays exactly log2 nb + β(M_h), where M_h counts the outcomes in block h and Σ M_h = P+1. Hence
  E[blocked] − E[flat] = m·KL(q‖uniform_nb) + m·(E_q ε(M_h) − ε(P+1)), with q_h = M_h/(P+1).
- By Theorem B, Var(q_h·nb) ≤ 1.1/ALPHA, so E·KL ≤ χ²/ln 2 ≤ 1.6/ALPHA per element-round. Measured blocked minus flat: +0.001n to +0.002n.

THEOREM V (variance, flat). Var C(n) ≤ 1.5n for n ≥ N0.
- Decomposition: C = C_S + C_B + C_M + Σ_c Z_c. C_S and C_B are independent of Λ (their laws are input-free) and of round randomness. C_M is F_1-measurable. E[Z_c | F_{c−1}] = R_c is constant, so the Z_c − R_c are martingale differences and all cross terms vanish.
- Var(Z_c | F_{c−1}) ≤ 2·Var(#members in shallow gaps) + 2·Var(Σ_g J(G_g)) + E[RBI variance].
  - The first term is Beta-binomial: ≤ 2·m(1+ρ)/4.
  - The second: J is increasing and, under the uniform composition, E[J(G_2) | G_1 = k] is decreasing in k, so covariances are ≤ 0 (Chebyshev's sum inequality). It is therefore ≤ 2(P+1)·E J(G)².
  - Per member this totals 3.76 (ρ = 1/2) down to 0.74 (ρ = 1/13), i.e. 1.149n per level.
- Recursion: V(n) ≤ V(t_0) + V(t_1) + 1.149n + O(n/N0), so V(n) ≤ 1.34n + O(n/N0).
- Measured standard deviation: 0.53–0.82·√n at 10^5 and 10^6 (C++, 30 seeds), on random, sorted, reversed, all-equal, dup2, bands14 and organ-pipe inputs.
- Chebyshev: P(|C − EC| ≥ λ√(1.5n)) ≤ 1/λ².
- Exponential tail (outline): a Doob martingale over members in Pólya order has differences ≤ 1 + ρ + 6, except on the event of Theorem G. A typical-bounded-differences inequality (Warnke 2016) then gives P(|C−EC| ≥ t) ≤ 2exp(−t²/(130n)) + 3·10^{−15}n.

THEOREM B (balanced blocks). Saybrook's ranks form a uniform s-subset of [n]. A block with α' ≥ ALPHA Saybrook members exceeds 28α' elements only if some window of 28α' consecutive ranks contains fewer than α' Saybrook ranks. That count is hypergeometric with mean 2α'. By Hoeffding (1963) domination and Chernoff, its probability is ≤ e^{−α'/4}. A union bound over n windows gives P(any block > 2× its mean) ≤ n·e^{−64} at ALPHA = 256, so blocks stay cache-sized (≤ 7168 items) w.h.p.

THEOREM G (small groups). By Lemma M(c) with m/(P+m) ≤ 1/3 (round 2 is the worst), P(any collision group > GMAX = 32 anywhere in the recursion) ≤ 14n·3^{−33} ≤ 2.6·10^{−15}·n. RBI therefore handles every group w.h.p., giving expected O(n) moves per level. Observed maximum group size: 9–12 at n = 10^5–10^6.

THEOREM D (Doob: randomness is necessary). Let any deal be a deterministic function of positions with the same quotas. An adversary who knows it sets the keys of college c's members in band c (bands increasing with admission order). Then:
- every cohort lands in the top gap;
- each member pays ≥ log2 P − 1 for its search plus ≈ log2 m for the merge sort of its group;
- so C ≥ (12/7)·n·log2 n − O(n).
- Without GMAX, RBI on groups of size n/14 would make Θ(n²) moves.
Measured at n = 10^5 (probe off):
| Deal | Input | C/n | Ratio to random deal (15.27n) |
|---|---|---|---|
| Round-robin | bands14 | 27.81 | 1.82× |
| Prefix | sorted | 28.72 | 1.88× |
| Prefix | reversed | 29.79 | — |
| Prefix | organ-pipe | 22.72 | — |
Moves without the cap: 167n at n = 10^4 and 632n at n = 4·10^4.

THEOREM W (deterministic worst case: every input, every seed, any comparator). C(n) ≤ 2n·log2 n + 17n.
- Per level, each admitted member pays ≤ 12 (classification) + ⌈log2 n⌉ (search) + ⌈log2 n⌉ (its group's sort).
- Saybrook and Branford pay a merge share ≤ 1, plus their recursion.
- W(n) ≤ W(floor(n/14)) + W(ceil(n/14)) + (12/7)·n·log2 n + 13.9n (+n for the probe at top level only) solves to the bound.
- Time is O(n log n): counting sorts and the interleave cost O(P+m) per round, i.e. ≤ 13·(block size) per block. Merge sorts cost O(G log G). The levels shrink geometrically.
- RNG rejection loops (Lemire, BALANCE) terminate with probability 1, with < 2 and ≤ 14 expected draws per success respectively. They contain no comparisons.

## stability_argument

The sort is stable.

**Why the output is stable**
- Every item carries its original index (its student ID) for life.
- Every placement decision in the algorithm is a PREC evaluation of the total order ≺ on (key, id). That covers block classification, Quadrangle merge choices, admission searches, RBI and MSORT.
- PREC evaluates ≺ exactly with one less() call (Lemma L1).
- Theorem 1 shows the final array is ≺-sorted. Under ≺, items with equivalent keys appear in increasing id order, which is their input order. That is exactly the stable sort.

**The one exception: the probe**
- The probe uses raw keys, but it only (a) accepts a non-decreasing input as already sorted, or (b) reverses a strictly decreasing input. A strictly decreasing input has no equal pairs, so reversing it cannot reorder equal keys. Both cases are stable.

**Randomness never affects stability**
- Shuffles inside collision groups and base cases permute elements before they are sorted by ≺. They can change the cost but not the final order.

**Duplicates**
- Because ids make every item distinct, duplicates neither help nor hurt. The cost law is identical with and without them (Theorem I, verified on the all-equal and dup2 families).

**Verification plan**
- Tag every record with its input position and compare the output with Python's sorted() and std::stable_sort, which are both stable references.
- Run this on all exhaustive small cases and on randomized large ones.

## complexity

COMPARISONS (calls to less; counted the same way as TimSort and libc++)

**Expected cost, every input.**
- Flat configuration (exact, Theorem T): C(n) = log2 n! + κ(n)·n, with κ ∈ [0.096, 0.1063] for 10^3 < n ≤ 2·10^7, oscillating with frac(log2 n). That is n log2 n − (1.33..1.35)n + O(log n).
- Exact values of C/n:
  | n | C/n |
  |---|---|
  | 10^3 | 8.6325 |
  | 10^4 | 11.9462 |
  | 10^5 | 15.2728 |
  | 10^6 | 18.5938 |
  | 10^7 | 21.9097 |
- Default blocked configuration, measured:
  | n | C/n | κ |
  |---|---|---|
  | 10^5 | 15.2735 | 0.1064 |
  | 10^6 | 18.5952 | 0.1063 |
  These were measured in both C++ and Python with identical counts, over 30 seeds.
- Proved band (Theorem K): log2 n! ≤ EC ≤ log2 n! + 0.138n + o(n).
- Asymptotic decomposition: κ = ε̄(n) + 0.0457 + o(1).

**Distribution.**
- Identical for every input, including duplicates (Theorem I).
- Var ≤ 1.5n proved; measured standard deviation 0.53–0.82√n.
- Chebyshev and sub-Gaussian tails (Theorem V). Example: at n = 10^6, the 27,000-comparison margin over TimSort is about 30 standard deviations.

**Probe add-on.**
- At most n−1 extra comparisons; about 1.7 on random input.
- Sorted, all-equal and strictly decreasing inputs cost n−1 comparisons and O(n) time.

**Deterministic worst case** (every input, every seed, even inconsistent comparators): at most 2n log2 n + 17n (Theorem W).

**Deterministic best case:** n−1 (via the probe). Without the probe the cost is never below Σ(⌈log2(·)⌉ − 1)-type lower envelopes, i.e. about n log2 n − O(n).

TIME
- O(n log n) deterministic worst case for all comparison and data-movement work.
- Θ(n log n) expected.
- RNG loops terminate with probability 1 and use about 0.28 64-bit draws per element in total.

ELEMENT MOVES
Per level, expected:
| Step | Moves |
|---|---|
| Deal scatter + copy-back | 2n |
| Block scatter + copy-back | 2n |
| Quadrangle merge + copy-back | 4n/14 |
| Rounds (Σ_c (P_c + 2m_c) = 114n/14) | 8.1n |
| RBI shifts | small |
Total ≈ 14.5n including recursion (measured 14.46–14.52n). Worst case O(n log n), only through the merge sort of oversize groups (probability ≤ 2.6·10^{−15}·n).

SPACE
- 2n items, plus 3n bytes of labels and block ids, plus ≤ 3n uint32 of work arrays (cappable to the block size), plus O(NBMAX·K) counters.
- Recursion depth ≤ ⌈log_14(n/N0)⌉ + 2. Not in place.

RANDOMNESS
- Per call: n/14 64-bit draws for labels (4.6 bits/element), about 14·1.44√n draws for BALANCE, plus group and base shuffles.
- Total ≈ 0.28 draws per element over the whole recursion (measured).

CACHE
- Blocks hold 14·ALPHA..28·ALPHA = 3,584–7,168 items (86–172 KB for 24-byte items) w.h.p. (Theorem B), so all round work is L2-resident on the M5 Max.

DEPENDENCE ON K
Exact κ, averaged over n = 10^5..10^7:
| K | 4 | 8 | 12 | 14 | 16 |
|---|---|---|---|---|---|
| κ | 0.156 | 0.123 | 0.107 | 0.103 | 0.099 |
Moves grow by about (K/2)·n per level. Yale's 14 is a reasonable point on this trade-off between comparisons and moves; it is not a comparison tax.

## parameters

Defaults:
- K = 14. Fixed by the 14 colleges. Cohort ratios are 1/2..1/13 and recursion shrinks by a factor of 14. See the K-ablation table: κ falls slowly with K while moves rise linearly. Allowed range 3..16, because labels come from 4-bit nibbles.
- N0 = 32 (forced ≥ K−1 so every college is non-empty). The base case is randomized binary insertion (RBI). The exact κ is insensitive to N0 between 13 and 64 (differences under 0.0005). 32 keeps insertion moves per element small.
- ALPHA = 256. Minimum Saybrook members per block, so a block holds 3.6k–7.2k items. This gives the Chernoff exponent e^{−ALPHA/4} and a KL size-bias of at most 1.6/ALPHA = 0.006.
- NBMAX = 4096. Caps classification at 12 comparisons per element, which is needed for the 2n log2 n + 17n worst case. It reaches the maximum near n ≈ 1.5·10^7.
- GMAX = 32. Groups up to 32 use RBI, which costs at most 5 comparisons per element and keeps moves O(G²) per group. Larger groups use a shuffled merge sort. Oversize groups occur with probability ≤ 2.6·10^{−15}·n under the random deal, and only in ablations under deterministic deals.
- PROBE = on (top level only).
- Ids are uint32, or uint64 when n ≥ 2^32.
- Seed: a caller-supplied uint64, default 2026. For adversarial settings use a secret seed (e.g. from OS entropy). The worst-case bounds hold even if the seed is known.

Configurations:
- Plain: PROBE off. Used for the invariance theorem.
- Flat: NBMAX = 1. Used for the exact recurrence.
- Video: n = 2048, ALPHA = 16, NBMAX = 8. Gives 8 blocks of about 256 items and 12 rounds of about 18 members each.
- Exhaustive tests: K = 3, N0 = 2, ALPHA = 1, NBMAX = 4, GMAX = 2.
- Second exhaustive config: K = 14, N0 = 13, ALPHA = 1, NBMAX = 8, GMAX = 2.
- Ablation: DEAL ∈ {random (default), roundrobin lab[i] = K−1−(i mod K), prefix contiguous}. This is a test-only switch.

## target_inputs_and_expected_wins

Measurement setup:
- Machine: Apple M5 Max, clang++ 21 (Apple clang 2100.3.34.2), -O3 -mcpu=native, libc++.
- Implementation: the C++17 validation header at scratchpad/final/saybrook.hpp. Its comparison counts are identical to the Python reference.
- Timings: medians of 5–7 runs on a shared machine (load average 2.3–3.3). All of them must be re-measured on a quiet machine.

1) COMPARISON COUNT on any non-presorted input, any key type (random doubles, lambda counting comparator):

| Algorithm | C/n at 10^5 | C/n at 10^6 |
|---|---|---|
| Saybrook | 15.273 | 18.595 |
| CPython TimSort | 15.319 | 18.622 |
| libc++ std::sort | 18.555 | 22.321 |
| libc++ std::stable_sort | 35.103 | 29.900 |

The information bound log2 n! is 15.167n and 18.489n.
- **Against TimSort:** 0.29% fewer at 10^5 and 0.14% fewer at 10^6 (0.5% at 10^4).
- **Against libc++ std::sort:** about 17% fewer.
- **Against libc++ std::stable_sort:** 38–56% fewer. Its insertion-sorted blocks of up to 128 elements inflate its count for trivially copyable types; for std::string keys it was measured at n lg n − 0.86..−1.24n, so the margin there is 0.1–0.5n.
- The same holds on adversarial inputs, because our cost law is input-invariant. McIlroy-style killers can push introsort toward its heapsort fallback; Saybrook is unaffected.

2) WALL-CLOCK, stable sort of records with a user comparator:

| Workload | n | Saybrook (ns/elem) | std::sort | std::stable_sort |
|---|---|---|---|---|
| 16-byte {u64 key, payload}, lambda | 10^5 | 35.9–38.6 | 44–56 | 43.5–47.7 |
| same | 10^6 | 36.2 | 39.7 | 44.3 |
| same | 10^7 | 38.1 | 47.7 | 52.8 |
| const std::string* (≈40 chars), deref comparator | 10^5 | 108 | 124 | 256 |
| same | 10^6 | 176 | 224–235 | 905–938 |

- 16-byte records: 1.10–1.45x faster than std::sort and 1.21–1.39x faster than std::stable_sort.
- String pointers: 1.14–1.33x faster than std::sort and 2.4–5.3x faster than std::stable_sort. This is the expensive-comparator regime (argsort, pointer sorts), where the comparison savings turn into time.

3) PREDICTABILITY / ROBUSTNESS
- Seven input families at 10^5 and 10^6 have means within ±0.0005n of each other, including sorted with the probe off, all-equal, two values, the bands14 adversary and organ pipe.
- Standard deviation ≤ 0.82√n, so run-to-run cost is essentially constant.
- No input can degrade the expected cost.

PARITY OR LOSS (reported honestly)
- **u64 with a lambda:** 0.88–1.30x, roughly parity.
- **u64 with std::less:** 2.2–4x slower. libc++ uses a branchless std::sort and a radix-like stable_sort for arithmetic keys with the default comparator.
- **Presorted-but-not-monotone inputs** (runs, 1% swaps, sawtooth): the full n log2 n − 1.34n is paid, while TimSort/Powersort can be near linear.
- **Low-cardinality keys:** no savings. The cost is the same as distinct keys, whereas TimSort uses 5.0n for 2 keys and pdqsort-style sorts are adaptive.
- **Cheap keys at small n (< 10^4):** overheads dominate.

## benchmark_plan

IMPLEMENTATIONS
- Python reference, following the spec exactly: comparison counting plus an optional tracer.
- C++17 header, with direct and indirect modes.
- CI check that both agree exactly (comparisons, RNG draws, output id hash) on a fixed corpus.

BASELINES
- libc++ std::sort and std::stable_sort (clang++ 21, -O3 -mcpu=native), each with both the default comparator and a lambda.
- A textbook top-down mergesort in C++ (n lg n − 1.26n), so the comparison against libc++ stable_sort is not a straw man.
- CPython 3.15 list.sort. It is TimSort with the Powersort merge policy since 3.11; it is used for comparison counts via a counting __lt__ and as a Python wall-clock reference.
- Randomized binary insertion: comparison counts only, n ≤ 10^5. It has κ ≈ 0.058 and shows the floor of insertion-based schemes.
- Optional: vendored pdqsort and a C++ TimSort port, for wall clock.

METRICS
- Comparisons: report C/n, κ = (C − log2 n!)/n, and (C − n log2 n)/n. Use mean and standard deviation over 30–100 seeds for Saybrook, and 3 input draws for the deterministic baselines.
- Wall clock: median and IQR of at least 11 runs, ns per element. Pin to performance cores (taskpolicy/QoS user-interactive), warm caches, and record load average. Quiet machine required.
- Element moves: instrumented.
- Peak memory.
- RNG draws per element.
- Phase breakdown: deal, scatter, founding, classify, Branford, merge, rounds. The current profile at 10^6 is 1/1.3/2.5/5.6/2.3/0.6/22.8 ms.

SIZES
- n ∈ {10^3, 3·10^3, 10^4, …, 10^7}, plus n = 2^k and 1.5·2^k (k = 14..23) to show the oscillation of κ.
- 10^8 for a C++ memory smoke test.

INPUT FAMILIES
- random permutation; random doubles;
- few distinct values (2, 16, 256, √n); Zipf(1.1);
- sorted; reversed; all-equal; organ pipe; sawtooth (period 1000); 1% random swaps; 100 runs;
- bands14 (adversary for the round-robin deal);
- prefix-low (adversary for the prefix deal);
- McIlroy antiqsort against libc++ std::sort.

ELEMENT TYPES
- u64 (std::less and lambda);
- 16-byte and 64-byte records with lambda;
- const std::string* with a dereferencing comparator;
- std::string (indirect mode);
- double containing NaN, for robustness only.

ABLATIONS (each isolates one claim)
- (a) Deal ∈ {random, round-robin, prefix} on all families with the probe off. This is the Doob experiment: expect a 1.8–1.9x comparison blow-up on adversarial families, and Θ(n²) moves with GMAX = ∞.
- (b) NBMAX ∈ {1, 4096}: flat versus blocked, plotted against the exact recurrence; also the effect on wall clock.
- (c) K ∈ {4, 8, 14, 16}: comparisons versus moves trade-off.
- (d) GMAX ∈ {32, ∞}, N0 ∈ {13, 32, 64}, PROBE on/off.
- (e) Branford merged versus admitted as a ratio-1 round (validates Proposition Q).

PLOTS FOR THE PAPER
- κ(n) measured versus the exact formula.
- Per-family mean ± sd (invariance).
- Histogram of C over 1000 seeds with a normal overlay and the variance bound.
- Wall-clock bars per workload.
- The Doob ablation table.
- Video frames per phase.

## test_plan

1) **Primitives.**
- RNG known-answer vectors: the first 8 next64() outputs for seeds 0, 1 and 2026, shared between the Python and C++ suites.
- bounded() rejection path: m = 2^63 + 1 and m = 3, with a distribution χ² test.
- PREC truth table: equal keys with both id orders, unequal keys, and the irreflexive case.
- LB: exhaustively check that it returns the rank, that it is two-level, and that its mean equals β(M) for M ≤ 5000 (already passes).

2) **Deal.**
- Quotas are exact for every n mod 14.
- χ² uniformity over all balanced labelings: (n, K) = (7, 3) and (6, 4), 2·10^5 samples (passes: z = −0.47 and −0.77).
- Average transfers ≈ 1.44√n.

3) **Exhaustive correctness and stability.**
- Configuration K=3, N0=2, ALPHA=1, NBMAX=4, GMAX=2:
  - all permutations for n ≤ 8;
  - all words over {0,1,2} for n ≤ 10;
  - 3 seeds each.
- Configuration K=14, N0=13, ALPHA=1, NBMAX=8, GMAX=2: all binary words for n = 14..18, with 2 seeds.
- Stability check: output ids must equal sorted(range(n), key=keys).

4) **Randomized tests.**
- 10^4 cases with n uniform in [0, 5000], over all families, types and seeds, against Python sorted and std::stable_sort.
- C++ sizes up to 10^7, checking is_sorted and stability on {key, input index} records.

5) **Cross-implementation identity.**
- Python and C++ must agree on comparison count, RNG draw count and the FNV hash of the output id permutation.
- Corpus: n ∈ {2, 3, 5, 14, 15, 40, 200, 1000, 5000, 20000} × 6 families × 5 configurations × 2 seeds. Currently 660/660 pass; the only mismatches were n = 1 harness artifacts.

6) **Statistical theorem checks.**
- Invariance: per-family mean C within 4 standard errors of the pooled mean (30–100 seeds) at 10^5 and 10^6 (passes).
- Exact recurrence: flat-configuration mean within 4 SE of C(n) at n ∈ {2·10^4, 10^5}.
- Variance ≤ 1.5n.
- Max group ≤ 32 and block size ≤ 2× its mean in every run.

7) **Forced paths.**
- GMAX = 2 to exercise MSORT and the scratch reuse.
- ALPHA = 1 to force many blocks and the lo0 = 1 path.
- Deterministic deals to create oversize groups and check the worst-case bound C ≤ 2n log2 n + 17n.
- n = N0+1 and every n mod 14 residue.
- Probe edge cases: n = 2, a descending pair, a sorted prefix with the last element out of place.

8) **Robustness.**
- A comparator returning random bits must still terminate, output a permutation, and stay under the comparison bound.
- NaN doubles must not crash.
- A C++ comparator that throws mid-sort must leave the user's array unchanged.
- Indirect mode on std::string must make the same comparison count as direct mode on equivalent keys.

9) **Visualization trace.**
- The number of events equals the comparison count.
- Replaying writes reproduces A.
- The video configuration produces 8 blocks and 12 rounds per block.

10) **Performance regression.** Run the benchmark subset at 10^6 in CI on the M5 Max and flag regressions above 10%.

## novelty_claim

**What we claim is plausibly new** is the founding-skeleton admission mechanism and its exact, input-independent analysis. The mechanism has five parts:
- (i) A uniformly random, quota-balanced K-labeling, made by i.i.d. labels plus position-symmetric transfers.
- (ii) One class is sorted recursively and frozen as the skeleton. Its quantiles also serve as cache-block splitters, and each splitter is used as its block's known minimum.
- (iii) The unique equal-size second class is sorted recursively and linearly merged in.
- (iv) The remaining K−2 classes are admitted one per round at arithmetic ratios 1/2, …, 1/(K−1), meaning cohorts of constant size n/14 rather than PESort-style geometric growth. In each round:
  - each member does an independent two-level binary search in the list frozen for that round;
  - collision groups are ordered by randomized binary insertion;
  - the list is rebuilt by a backward interleave that makes no comparisons.
- (v) The analytic consequence: because the classes are exchangeable random rank-subsets, every round's expected cost given the whole past is a deterministic function R(P,m) of sizes. From this we get:
  - an exact expected-comparison recurrence valid for every input, duplicates included (κ = 0.096–0.106);
  - an exact per-round loss decomposition ε(P+1) + λ(m/(P+1));
  - a merge-versus-insert crossover that singles out the ratio-1 cohort;
  - an O(n) variance bound via a martingale over rounds and negative association of compositions;
  - a Doob-type lower bound showing that every deterministic deal can be forced to (12/7) n log2 n.
  All of this holds for an algorithm with O(n) expected moves per level, cache-sized blocks with high probability, and a deterministic stable O(n log n) worst case without any fallback trigger.

**What we explicitly do not claim as new**
- Input-invariance as such: shuffling and then running any deterministic sort has it.
- Samplesort skeletons or retained samples (Frazer–McKellar).
- Binary insertion and its exact average, or two-level decision trees.
- Batched insertion as an idea (Ford–Johnson batches, PESort, leapfrogging samplesort, prefix-doubling randomized incremental sorting).
- Linear merging and Hwang–Lin size-ratio considerations.
- The single-call (key, id) stable order.
- Eytzinger branch-free classification.
- The sortedness probe.

**Confidence.** Medium. Two judges searched and found no algorithm with equal exchangeable cohorts at arithmetic ratios inserted into a frozen recursively sorted random skeleton with an exact input-invariant recurrence, and our own spot search found none. A deeper search is needed before publication, on the queries "batched binary insertion random cohorts", "multi-insertion into sorted sample" and "proportion extend randomized".

**Not claimed: a new comparison record.** The design is 0.04–0.05n worse than randomized binary insertion, MergeInsertion and (1,2)-Insertion, which have quadratic moves or are unstable. It beats TimSort only by 0.14–0.5%.

## closest_prior_art

- Frazer & McKellar, 'Samplesort: a sampling approach to minimal storage tree sorting', JACM 1970: a recursively sorted random sample kept as the skeleton/pivots. We differ by using the sample as the starting list for batched insertion of random cohorts.
- Albacea, 'Leapfrogging samplesort' (1995; generalized 2018): a sorted part S partitions an unsorted chunk of size ≤ |S|+1. It is deterministic, partition-based and grows geometrically.
- Chen, 'Proportion Extend Sort', SIAM J. Comput. 2001; Cole & Kandathil, ESA 2004 (average-case analysis); Chen, 'Symmetry Partition Sort' 2007: grows a sorted prefix by a constant proportion using quicksort-style partitioning. Deterministic, with no input-invariant exact law.
- Ford & Johnson, merge-insertion (1959); Knuth, TAOCP Vol. 3 §5.3.1; Stober & Weiß, 'On the Average Case of MergeInsertion', Theory Comput. Syst. 2020: insertion in batches into a main chain, two-level binary-insertion decision trees, average n lg n − 1.4005n, quadratic moves in an array realization.
- Binary insertion sort (Steinhaus; Knuth §5.2.1): randomized, it has an exact input-invariant law, average n lg n − 1.386n, but Θ(n²) moves.
- Hwang & Lin, 'A simple algorithm for merging two disjoint linearly ordered sets', SIAM J. Comput. 1972: merging by binary insertion across size ratios (merge versus insert).
- Bender, Farach-Colton & Mosteiro, 'Insertion sort is O(n log n)' / library sort (2004/2006): random insertion order into a gapped array, O(n log n) w.h.p., unstable, no exact comparison law.
- Blelloch, Gu, Shun & Sun, 'Parallelism in Randomized Incremental Algorithms', SPAA 2016 / J. ACM 2020: comparison sorting by random-order incremental insertion, processed in rounds and analyzed by backwards analysis. Its goal is parallel depth, not exact constants.
- Iwama & Teruyama, '(1,2)-Insertion', WADS 2017 (n lg n − 1.4106n average); Edelkamp & Weiß, QuickXsort/QuickMergesort with a MergeInsertion base (n lg n − 1.3999n average, O(n log n) time, unstable).
- Manacher (1979): merging combined with merge-insertion, beating Ford–Johnson for large n.
- Sanders & Winkel, 'Super Scalar Sample Sort', ESA 2004; Axtmann, Witt, Ferizovic & Sanders, IPS4o (2017/2022): branch-free Eytzinger classification, oracle arrays, cache-sized buckets. These are engineering components we reuse.
- Peters, TimSort (2002), and Munro & Wild, Powersort (ESA 2018; CPython ≥ 3.11 merge policy): the adaptive baselines. Saybrook is not run-adaptive.
- Folklore: shuffle-then-sort / randomized quicksort, which gives input-invariant cost laws. This is why invariance alone is not claimed as new.

## risks_and_mitigations

1. **Thin comparison margin over TimSort** (0.027–0.06n, i.e. 0.14–0.5%).
   - The margin is statistically certain: about 30 standard deviations at n = 10^6.
   - The paper should lead with exactness, input-invariance, and wins over libc++ std::sort and std::stable_sort, not with TimSort.

2. **Not adaptive.**
   - Runs, near-sorted inputs and low-cardinality keys get no benefit beyond the O(n) probe.
   - Report these losses openly.
   - Future work, kept out of v1 to protect the theorems: Saybrook-based legacy classes for duplicates, and slack-aligned exact insertion (κ ≈ 0.058).

3. **Wall clock on cheap keys.**
   - With std::less on arithmetic types, libc++ takes special paths and Saybrook is 2–4× slower.
   - Always report both default-comparator and lambda/record results.
   - The claimed regime is comparator-based record and pointer sorting.
   - Rounds take 63% of time; further engineering (16-way interleave, prefetch, radix gap grouping) is optional and does not change comparisons.

4. **Noisy benchmarks.** Load average was 2.3–3.3. Re-measure on a quiet, pinned machine with medians, IQR and at least 11 runs; the wall-clock claims are provisional until then.

5. **Novelty risk.**
   - Reviewers may read the rounds as batched binary insertion: PESort, leapfrogging samplesort, Ford–Johnson batches, BGSS rounds.
   - Mitigations: precise positioning (arithmetic exchangeable cohorts into a frozen skeleton, plus an exact input-invariant recurrence, plus the merge-insert crossover and variance and Doob theorems); citing all of these works; a deeper literature search before submission.

6. **Proof gaps.** The blocked configuration's expectation is bounded rather than exact (+0.001–0.002n measured). Its variance and the exponential tail are outlined only, and the tail constants are loose. Mitigations:
   - state the exact theorems for the flat configuration;
   - give the blocked configuration as a bounded perturbation (Theorem K) with an empirical overlay;
   - keep the Chebyshev-based tail as the rigorous statement.

7. **Ideal-RNG model versus xoshiro256\*\*.** The theorems assume ideal randomness. Mitigations:
   - empirical invariance and uniformity tests;
   - correctness and the worst-case bound hold for every seed;
   - use a secret seed against adaptive adversaries.

8. **Spec fidelity across languages.** Any deviation in LB form, nibble order, BALANCE rule or RNG order breaks the identical-trace property. A CI cross-check corpus (660 cases already passing) catches this.

9. **Memory.** The algorithm needs 2n items plus ids plus about 15 bytes per element of side tables, and is not in place.
   - Indirect mode handles large or non-trivial T.
   - The ADMIT work arrays can be capped at the maximum block size.

10. **Comparator contract.** less must be a strict weak order.
    - Without one (e.g. NaN keys), the result is unspecified but the algorithm terminates with a bounded comparison count.
    - In C++, exception safety comes from copy-in/copy-out.

11. **Metaphor overreach.** Only mappings with a functional role are claimed, cache blocks are explicitly unmapped, and an unused-facts list is published.

12. **One-day scope.**
    - Python core is about 200 lines (done, as sb.py).
    - C++ header is about 250 lines (done, as saybrook.hpp), plus indirect mode and the tracer.
    - The remaining day goes to tests, benchmarks and the video renderer.

