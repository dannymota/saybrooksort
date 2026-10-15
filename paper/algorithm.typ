#import "lib.typ": *

*Items and order.* Each input element becomes an item $(k, i)$: its key and its original index (the student's lifelong ID). Items are compared by the order $x prec y$ that sorts by key and breaks ties by index. A single call to the user's `less` decides it:
$ x prec y quad <==> quad cases(not "less"(k_y, k_x) & "if" i_x < i_y, "less"(k_x, k_y) & "otherwise.") $
All indices are distinct, so $prec$ is a strict total order whenever `less` is a strict weak order, and the $prec$-sorted arrangement is exactly the stable sorted order. Every comparison the algorithm makes is one evaluation of $prec$, and we count comparisons as calls to `less`, the same way as for TimSort and libc++.

*Search.* All binary searches use the STL `lower_bound` form, which returns the number of list elements $prec x$. Its decision tree over $M$ possible outcomes has all leaves on two adjacent levels. With uniformly random outcomes it therefore costs exactly
$ beta(M) = floor(log_2 M) + 2 (M - 2^(floor(log_2 M))) / M $
comparisons on average. This is the minimum possible, and it is $log_2 M + epsilon(M)$ with $0 <= epsilon(M) <= 0.0861$.

*Overview.* @fig-stills shows the phases on a random permutation of 512 elements, and @lst-algo gives the pseudocode. A call `SAY(lo, hi)` sorts `A[lo..hi)` using the same range of an auxiliary buffer `B` (Old Campus). Ranges of at most $N_0$ items are sorted by randomized binary insertion (RBI): shuffle, then binary insertion.

#figure(
  grid(columns: 2, gutter: 6pt,
    image("figures/still_5.5.png", width: 100%), image("figures/still_12.png", width: 100%),
    [(a) Assignment Day: random deal; the buffer holds 14 microcosms],
    [(b) Founding done: Saybrook (left) is a sorted ramp],
    image("figures/still_20.png", width: 100%), image("figures/still_45.png", width: 100%),
    [(c) Blocks cut at Saybrook quantiles],
    [(d) Admission rounds; settled students turn white],
  ),
  caption: [Frames from the video ($n = 512$). The colours are the colleges; red marks the accesses in the current frame. The lower panel is the auxiliary buffer ("Old Campus"): coloured slots hold students waiting to move in, and grey slots are stale copies.],
) <fig-stills>

#figure(
  align(left, ```
SAY(lo, hi):                                  // sort A[lo..hi) by ≺, scratch B[lo..hi)
  n ← hi − lo;  if n ≤ 1 return
  if top-level and PROBE:
      if A is non-decreasing: return;  if A is strictly decreasing: reverse A, return
  if n ≤ N0: RBI(A, lo, hi); return
  // Phase 1 — Assignment Day
  t_c ← ⌊n/K⌋ + [c ≥ K − (n mod K)]                        // quotas; Saybrook = college 0
  lab[i] ← i.i.d. uniform on {0..K−1}    // 4-bit nibbles of next64(), reject v ≥ K
  BALANCE: while some college is over quota:
      p ← uniform position
      if lab[p] is over quota: lab[p] ← lowest-indexed college under quota
  stable scatter by college into B, copy back        // colleges contiguous, input order kept
  // Phase 2 — Founding
  s ← t_0;  SAY(lo, lo + s)                    // Saybrook, sorted recursively, then frozen
  // Phase 3 — Blocks (cache blocking)
  nb ← largest power of 2 ≤ NBMAX with ⌊(s+1)/nb⌋ ≥ ALPHA
  σ_h ← Saybrook member of rank ⌊h(s+1)/nb⌋ − 1 (h = 1..nb−1)   // block splitters
  classify each other item by Eytzinger descent over σ  // log2 nb comparisons
  stable scatter by (block, college) into B, copy back
  // Phase 4 — per block h, list L ← its Saybrook slice (σ_h is its minimum)
  for h = 0..nb−1:
      SAY(Branford's members of block h)                 // Branford sorted recursively
      merge Branford into L, emitting σ_h first     // Quadrangle merge
      for c = 2..K−1: ADMIT(L, college c's members)  // twelve admission rounds

ADMIT(L[0..P), cohort[0..m)):                   // L is sorted and frozen for the round
  g_k ← LB(L[lo0..P), cohort_k) for each member k  // lo0 = 1 in blocks h ≥ 1
  stable counting sort of the cohort by g into B    // Old Campus, grouped by gap
  for each maximal group of equal g with G ≥ 2 members:  // room draw
      if G ≤ GMAX: RBI(group) else: shuffle(group); MERGESORT(group)
  backward interleave from the right end of A[base..base+P+m):
      group P, L[P−1], group P−1, ..., L[0], group 0  // zero comparisons
  ```),
  caption: [Saybrook sort. Every comparison is one evaluation of $prec$. All random draws come from one seeded xoshiro256\*\* generator @xoshiro, with Lemire's unbiased bounded integers @lemire. Draws are consumed in a fixed order, so the Python and C++ implementations make identical draws.],
  kind: raw,
  supplement: [Listing],
) <lst-algo>

*Phases in detail.*

_Assignment Day._ Labels are drawn i.i.d. and then corrected to the exact quotas $t_c$. A uniformly random position is drawn repeatedly; if its college is over quota, that member transfers to the lowest-indexed college still under quota. Because the procedure treats every position alike, the final labeling is uniform over all balanced labelings (Theorem A). About $1.44 sqrt(n)$ transfers are needed in expectation. Remainder seats go to the youngest colleges, so Saybrook is never larger than Branford, as in the Memorial Quadrangle split.

_Founding._ Saybrook, about $n/14$ items, is sorted by a recursive call and never compared for placement again. The recursion has depth $ceil(log_(14)(n/N_0)) + O(1)$.

_Blocks._ When Saybrook is large, $n_b - 1$ evenly spaced Saybrook members cut the key range into $n_b$ blocks. Each block holds about $n slash n_b$ items; with the default $alpha = 256$ the _mean_ block size is 3.6--7.2k items, and with overwhelming probability no block exceeds about twice its mean (Theorem B). Each non-Saybrook item finds its block in $log_2 n_b$ branch-free comparisons @ssss @ips4o. Every splitter $sigma_h$ is known to be the minimum of block $h$. Searches in block $h >= 1$ therefore exclude the gap below it ($"lo"_0 = 1$), and the merge emits $sigma_h$ without a comparison. As a result, a block search has exactly as many possible outcomes as the corresponding search in the single-block configuration, and blocking adds only $0.0005 n$ to $0.0048 n$ comparisons in our measurements (@sec-experiments).

_Quadrangle merge._ Branford's members of the block are sorted recursively, then merged with the Saybrook slice in one linear pass. The two lists have the same expected size, the ratio at which a linear merge beats batched binary insertion. The exact recurrence confirms this (computed, not proved): admitting Branford as a thirteenth round instead raises $kappa(n)$ from $0.1004, 0.1058, 0.1050, 0.0989$ to $0.1132, 0.1161, 0.1151, 0.1121$ at $n = 10^4, dots, 10^7$, and also merging Davenport (ratio $1 slash 2$) makes it worse ($0.1143, 0.1231, 0.1216, 0.1128$).

_Admission rounds._ Colleges $2, dots, 13$ are admitted in founding order. When college $c$ is admitted, the list holds $c$ colleges, so the cohort-to-list ratio is $1 slash c$. Every member does one `lower_bound` search into the frozen list, independently of the other members. Members are staged in `B` grouped by gap. Groups of two or more ("collisions") are shuffled and sorted by binary insertion; this is rare and cheap, because the expected number of members per gap is below one. Finally a backward interleave rebuilds the list in place without comparisons. It writes each group immediately before the list element that bounds it from above.

*Parameters.* $K = 14$; $N_0 = 32$; $alpha = 256$ (minimum Saybrook members per block); $n_b <= 4096$; $G_"max" = 32$; the top-level sortedness probe is on. The seed is a 64-bit integer, drawn from operating-system entropy unless the caller passes one (all experiments pass explicit seeds). The output never depends on the seed; the seed only affects the cost. The number of colleges trades comparisons against data movement. With the exact recurrence (computed), the mean $kappa$ over $10^5 <= n <= 10^7$ is $0.156$, $0.123$, $0.107$, $0.103$, $0.099$ for $K = 4, 8, 12, 14, 16$, while element moves per element (measured at $n = 10^5$) are $13.9$, $12.5$, $13.7$, $14.5$, $15.3$. Yale's $K = 14$ is a reasonable point on this curve.
