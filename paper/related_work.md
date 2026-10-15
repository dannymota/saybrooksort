> Source notes written by the adversarial novelty judge (with verified citations). The paper's section is `paper/related.typ`, which is authoritative.

# Related work

Saybrook sort belongs to the old family "sort part of the input, then place the rest by binary search against it."

**Retained-sample sorts.** Samplesort [FM70] sorts a random sample and inserts the rest of the input into it by binary search, or equivalently by multiway partitioning. Apers [Ape78] sorts the sample recursively.

Chen's proportion-extend family [Che01, Che06] deterministically and in place grows a sorted prefix geometrically, by quicksort-style partitioning against its median.

Albacea's leapfrogging samplesort [Alb95, Alb12] doubles a sorted sample each stage (1→3→7→…). The 2012 analysis makes the samples nested *random* subsets, chosen without comparisons. It derives only an "estimate" of the expected cost and leaves the exact expectation explicitly open.

By our own arithmetic, for n = 2^k − 1 that estimate is nk − 2n + k, below lg n!, so it cannot be the true mean.

The closest single-round precedent is Cole and Kandathil's *partition sort* [CK04]. It recursively sorts the first ⌊n/γ⌋ items into S, binary-searches every remaining item into S (implemented as recursive median partitioning), buckets the items by gap, and insertion-sorts each bucket. The analysis uses the exact uniform-gap search cost and an exact gap-occupancy count. Saybrook's round step is this operation with a different bucket sorter.

Their result is only an *upper bound*: n·plog(n+1) − 1.193n on average over random permutations, for γ = 2. The worst case is Θ(n log² n).

**Rounds against a frozen structure.** Library sort [BFM06] inserts a random permutation in doubling rounds. Each new element searches the support positions frozen at the start of its round.

Blelloch, Gu, Shun and Sun [BGSS20, §2.3] process "Type 3" incremental algorithms in doubling rounds. In their BST-sorting illustration, all keys of a round search the tree as it stood at the round's start, and keys that land in the same leaf are resolved afterwards.

Public code already implements the complete round primitive. aphitorite's library sort for the ArrayV visualizer [Aph20] works as follows:
- freezes the sorted prefix for a round;
- runs an independent upper-bound binary search for each newcomer;
- counts newcomers per gap and scatters them by prefix sums;
- binary-insertion-sorts each gap group;
- uses O(n) extra memory and is stable.

It was committed on 21 Dec 2020 with R = 2 and became "Simplified Library Sort" with R = 4 in Sept 2021. It uses input-order prefixes with geometric growth, has no analysis, and its moves are quadratic on reverse-sorted input.

In geometry, BRIO [ACR03] inserts *random* rounds of geometrically growing size.

**Comparison-efficient sorting.** MergeInsertion [FJ59] inserts elements in Jacobsthal-sized batches into a chain that changes after every insertion. It is not frozen per round. Its known average-case upper bound is n lg n − 1.4005n [SW20]. (1,2)-Insertion reaches n lg n − 1.4106n [IT17]. Sergeev [Ser20] shows that log₂ n! + o(n) comparisons suffice, using group insertion.

Two results bear directly on our constant:
- Edelkamp, Weiß and Wild [EWW20, Thm 9.1] prove that mergesort with Θ(log n)-size base cases inherits the base sorter's linear term. The idea is credited to Reinhardt [Rei92].
- Binary insertion has average n lg n − (1.386 ± 0.005)n [EWW20, Prop 9.3].

So a *stable, deterministic* O(n log n)-time algorithm with average n lg n − 1.38n + o(n) already follows from the literature. At practical sizes our own exact computation of top-down mergesort with binary-insertion leaves gives these values at n = 2^20:

| leaf size k | κ |
|---|---|
| 32 | 1.333 |
| 64 | 1.352 |
| 128 | 1.366 |

Saybrook's κ is 1.33–1.35.

Merge-versus-insert trade-offs go back to Hwang and Lin [HL72, FFS98, EIT18].

**Engineering.** The Eytzinger, branch-free classifier comes from Super Scalar Sample Sort and IPS⁴o [SW04, AWFS22]. Our adaptive baselines are TimSort and Powersort [Pet02, MW18].

**Randomization.** Shuffling and then running any deterministic sort gives a comparison-count law that is the same on every input. A single-comparator-call (key, index) tie-break keeps the result stable.

Combine that with mergesort using binary-insertion leaves. The result is a stable Las Vegas sort with an input-invariant law and an exact mean recurrence (the mergesort recurrence with exact merge and binary-insertion terms). Its worst case is O(n log n) and its κ is 1.33–1.37.

We know of no paper that presents this specific composition. Every ingredient is published, however, and the composition is immediate. **Input invariance, exactness, stability and a deterministic O(n log n) worst case are therefore not, even jointly, what distinguishes Saybrook sort.**

## What is new and what is not

**Not new:**
- a random or retained sorted skeleton, sorted recursively;
- binary search into a frozen sorted list followed by sorting gap groups (one round [CK04]; multiple frozen rounds [BFM06, BGSS20, Aph20]);
- comparison-free rebuilding by gap counts [Aph20];
- random subsets as rounds [Alb12, ACR03];
- exact uniform-gap binary-search costs [Knu98, EWW20];
- Eytzinger classification;
- input invariance via randomization;
- a stable sort with κ ≈ 1.34 and an O(n log n) worst case;
- a comparison-count record (Saybrook holds none).

**Plausibly new** (none of four independent searches of literature, code hosts and package registries found it):
1. An *arithmetic* admission schedule. Equal-size, exactly balanced, exchangeable random classes enter one per round at cohort/list ratios 1/2, …, 1/13. All prior multi-round schemes we found are geometric.
2. Pairing a recursively sorted skeleton class with the single equal-size class, merged linearly, before the insertion rounds.
3. The analysis that exchangeability enables:
   - an *exact* expected-comparison recurrence R(P, m) for the whole scheme, valid on every input including duplicates (the closest prior analyses are bounds [CK04] or estimates [Alb12]);
   - the per-round loss decomposition;
   - the O(n) variance bound via a martingale over rounds;
   - the lower bound for deterministic deals.

The contribution is a new member of the partition-sort / samplesort family with an unusually complete exact analysis, not a new paradigm or capability.

## Recommended abstract wording

> *Saybrook sort is a stable Las Vegas comparison sort in the samplesort/partition-sort family. It deals the input into 14 exactly balanced random classes, sorts one recursively as a frozen skeleton, merges a second, and admits the remaining twelve one per round: each member binary-searches the list frozen for that round, and same-gap groups are ordered and interleaved without further comparisons. Unlike prior round-based schemes, which grow geometrically, the cohorts are equal-sized exchangeable random rank subsets, so each round's expected cost depends only on sizes. This yields an exact recurrence for the mean, n log₂ n − (1.33–1.35)n on every input, together with an O(n) variance bound and a deterministic O(n log n) worst case. Its comparison count is comparable to that of mergesort with binary-insertion leaves and is not a record.*

Avoid the following phrases:
- "first input-invariant stable sort";
- "new comparison record";
- "novel round/batched-insertion mechanism";
- "first exact analysis of batched insertion" (this one is only safe if qualified: "for this arithmetic scheme").

Add mergesort with binary-insertion leaves (k = 32, 64) as a comparison-count baseline.

## References

- [ACR03] N. Amenta, S. Choi, G. Rote. Incremental constructions con BRIO. *SoCG 2003*, 211–219. https://doi.org/10.1145/777792.777824
- [Alb95] E. A. Albacea. Leapfrogging samplesort. *ACSC 1995*, LNCS 1023, 1–9. https://doi.org/10.1007/3-540-60688-2_30
- [Alb12] E. A. Albacea. Average-case analysis of leapfrogging samplesort. *Philippine Science Letters* 5(1):14–16, 2012. https://scienggj.org/2012/2012n1.5p3.pdf
- [Ape78] P. M. G. Apers. Recursive samplesort. *BIT* 18(2):125–132, 1978. https://doi.org/10.1007/BF01931688 (abstract only seen)
- [Aph20] aphitorite. LibrarySort.java (commit ef3a3cda, 2020-12-21), later SimplifiedLibrarySort.java (commit f16be0ad, 2021-09-09), ArrayV, MIT licence. https://github.com/Gaming32/ArrayV/blob/main/src/main/java/io/github/arrayv/sorts/insert/SimplifiedLibrarySort.java
- [AWFS22] M. Axtmann, S. Witt, D. Ferizovic, P. Sanders. Engineering in-place (shared-memory) sorting algorithms. *ACM TOPC* 9(1), 2022.
- [BFM06] M. A. Bender, M. Farach-Colton, M. A. Mosteiro. Insertion sort is O(n log n). *Theory Comput. Syst.* 39(3):391–397, 2006. https://arxiv.org/abs/cs/0407003
- [BGSS20] G. E. Blelloch, Y. Gu, J. Shun, Y. Sun. Parallelism in randomized incremental algorithms. *J. ACM* 67(5):27, 2020. https://doi.org/10.1145/3402819
- [Che01] J.-C. Chen. Proportion extend sort. *SIAM J. Comput.* 31(1):323–330, 2001. https://doi.org/10.1137/S0097539798342903
- [Che06] J.-C. Chen. Efficient sample sort and the average case analysis of PEsort. *Theoret. Comput. Sci.* 369(1–3):44–66, 2006. https://doi.org/10.1016/j.tcs.2006.07.017 (abstract only seen)
- [CK04] R. Cole, D. C. Kandathil. The average case analysis of partition sorts. *ESA 2004*, LNCS 3221, 240–251. https://geocities.ws/kandathil/writings/sort.pdf
- [EIT18] S. Ehara, K. Iwama, J. Teruyama. Small complexity gaps for comparison-based sorting. In *Adventures Between Lower Bounds and Higher Altitudes*, LNCS 11011, 280–296, 2018. https://doi.org/10.1007/978-3-319-98355-4_16
- [EWW20] S. Edelkamp, A. Weiß, S. Wild. QuickXsort: a fast sorting scheme in theory and practice. *Algorithmica* 82:509–588, 2020. https://arxiv.org/abs/1811.01259
- [FFS98] W. Fernandez de la Vega, A. M. Frieze, M. Santha. Average-case analysis of the merging algorithm of Hwang and Lin. *Algorithmica* 22(4):483–489, 1998. https://doi.org/10.1007/PL00009235
- [FJ59] L. R. Ford, S. M. Johnson. A tournament problem. *Amer. Math. Monthly* 66(5):387–389, 1959.
- [FM70] W. D. Frazer, A. C. McKellar. Samplesort: a sampling approach to minimal storage tree sorting. *J. ACM* 17(3):496–507, 1970. https://doi.org/10.1145/321592.321600
- [HL72] F. K. Hwang, S. Lin. A simple algorithm for merging two disjoint linearly ordered sets. *SIAM J. Comput.* 1(1):31–39, 1972. https://doi.org/10.1137/0201004
- [IT17] K. Iwama, J. Teruyama. Improved average complexity for comparison-based sorting. *WADS 2017*, LNCS 10389, 485–496. https://arxiv.org/abs/1705.00849
- [Knu98] D. E. Knuth. *The Art of Computer Programming*, Vol. 3, 2nd ed., §5.3.1. Addison-Wesley, 1998.
- [MW18] J. I. Munro, S. Wild. Nearly-optimal mergesorts. *ESA 2018*, LIPIcs 112, 63:1–63:16.
- [Pet02] T. Peters. listsort.txt. https://github.com/python/cpython/blob/main/Objects/listsort.txt
- [Rei92] K. Reinhardt. Sorting in-place with a worst case complexity of n log n − 1.3n + O(log n) comparisons and εn log n + O(1) transports. *ISAAC 1992*, LNCS 650, 489–498. (Not read; content as reported in [EWW20, CK04].)
- [Ser20] I. S. Sergeev. On the asymptotic complexity of sorting. *ECCC* TR20-096, 2020. https://eccc.weizmann.ac.il/report/2020/096
- [SW04] P. Sanders, S. Winkel. Super scalar sample sort. *ESA 2004*, LNCS 3221, 784–796.
- [SW20] F. Stober, A. Weiß. On the average case of MergeInsertion. *Theory Comput. Syst.* 64:1197–1224, 2020. https://link.springer.com/article/10.1007/s00224-020-09987-4
