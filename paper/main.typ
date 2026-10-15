#import "lib.typ": *

#set document(title: "Saybrook Sort", author: "Danny Mota")
#set page(paper: "us-letter", margin: (x: 1in, y: 1in), numbering: "1")
#set text(font: ("Times New Roman", "Times"), size: 10.5pt)
#set par(justify: true, leading: 0.58em)
#set heading(numbering: "1.1")
#show heading.where(level: 1): it => block(above: 1.4em, below: 0.8em)[#text(size: 13pt, weight: "bold")[#it]]
#show heading.where(level: 2): it => block(above: 1.1em, below: 0.6em)[#text(size: 11pt, weight: "bold")[#it]]
#set math.equation(numbering: "(1)")
#show raw.where(block: true): set text(size: 8.2pt)
#show figure.caption: set text(size: 9.5pt)
#show link: set text(fill: rgb("#1f4e9c"))
#show "C++": box[C++]

#align(center)[
  #text(size: 19pt, weight: "bold")[Saybrook Sort]\
  #v(2pt)
  #text(size: 13pt)[Random College Assignment as a Stable Las Vegas Sorting Algorithm]
  #v(8pt)
  #text(size: 11pt)[Danny Mota]
  #v(2pt)
  #text(size: 9.5pt, style: "italic")[October 2026]
]
#v(6pt)

#include "abstract.typ"

#v(4pt)

= Introduction

Since 1962, Yale College has placed every incoming student in one of its residential colleges _before_ the student arrives, "essentially at random" @yam-deans. The policy replaced self-selection, under which the colleges had sorted themselves socially --- one college for the Social Register, another for athletes @yam-deans, two known as "scholarship" colleges @wiki-rc --- and it was designed so that every college is "a microcosm of the larger student population" @yale-college-rc. There are now fourteen colleges @yale-admissions. One of them, Saybrook, is named for the Connecticut town where the Collegiate School that became Yale was founded in 1701 and taught until 1716 @saybrook-about; Saybrook and its neighbour Branford were carved out of a single building, the Memorial Quadrangle @branford-history.

This paper turns that system into a sorting algorithm. The observation behind it is simple: a uniformly random assignment of _elements_ to _colleges_ makes every college an exchangeable random sample of the ranks of the input, whatever the input is. Saybrook sort uses that microcosm property as its one load-bearing mechanism:

+ *Assignment Day.* Deal the $n$ elements uniformly at random, with exact quotas, into $K = 14$ colleges (i.i.d. labels followed by size-restoring random "transfers").
+ *Founding.* Sort Saybrook recursively and freeze it as the skeleton of the output; its quantiles cut the key range into cache-sized blocks.
+ *Quadrangle merge.* Sort Branford --- the one cohort as large as the skeleton --- recursively, and merge it in with one linear pass.
+ *Admission rounds.* Admit the remaining twelve colleges one round at a time: every member binary-searches the list, which stays frozen for the round; members wait in an auxiliary buffer ("Old Campus") grouped by destination gap; members that chose the same gap are ordered by randomized binary insertion ("room draw"); and a comparison-free backward interleave moves everybody in.

*Contributions.* (i) The algorithm above, a stable Las Vegas comparison sort whose output never depends on the random seed. (ii) An analysis that is exact rather than asymptotic. With the sortedness probe off, the comparison count has _the same probability distribution on every input_ of a given length, duplicates included; the probe only adds a deterministic prefix of at most $n - 1$ comparisons. In the single-block configuration the mean satisfies an exact recurrence, $n log_2 n - (1.336 dots 1.347) n$ at every evaluated size, and the variance is $O(n)$. For the default blocked configuration we prove two-sided bounds on the mean. The worst case is a deterministic $O(n log n)$ for every seed (@sec-analysis, proofs in @app-proofs). (iii) A Python reference implementation and a C++17 header that make the same comparisons (as a multiset) and the same random draws, extensive tests, and benchmarks against CPython's TimSort and libc++'s `std::sort` and `std::stable_sort` (@sec-experiments). (iv) A sound-of-sorting style video of the algorithm @sound-of-sorting. (v) An honest novelty assessment (@sec-related). The ingredients are classical. What we claim is the arithmetic admission schedule, in which equal-sized random classes are inserted round by round into a recursively sorted random skeleton, together with its exact analysis.

*What Saybrook sort is not.* It is not adaptive: presorted and low-entropy inputs cost as much as random ones (by design --- that is what input invariance means), so TimSort and pattern-defeating quicksorts beat it on such data by large factors. Its comparison count is on par with the classical stable baseline, merge sort with binary-insertion leaves, and slightly worse than the best known comparison-efficient sorts, which are unstable or move data quadratically. Its niche is stable sorting of large, high-entropy inputs with non-trivial comparisons, where a predictable cost that no input can inflate is valuable. That guarantee assumes the input is chosen without knowledge of the seed, which is why the seed defaults to fresh entropy.

= Yale's residential colleges <sec-yale>

#include "yale.typ"

= The algorithm <sec-algorithm>

#include "algorithm.typ"

= Analysis <sec-analysis>

#include "analysis.typ"

= Implementation <sec-impl>

#include "implementation.typ"

= Experiments <sec-experiments>

#include "results.typ"

= Related work and novelty <sec-related>

#include "related.typ"

= Limitations <sec-limits>

#include "limitations.typ"

= Conclusion

Yale's random assignment was introduced to stop colleges from sorting themselves by type; its stated goal was that every college be a cross-section of the class. Read as an algorithm, that goal is a precise probabilistic statement --- every college is an exchangeable random sample of ranks --- and it is strong enough to carry an entire sort: it makes the cost of every round a fixed function of sizes, which gives an exact, input-independent law for the number of comparisons, keeps collision groups tiny, and balances the blocks cut by the founding college. Saybrook sort is not the fastest sort for cheap keys, nor an adaptive one; it is a stable, predictable, near-comparison-optimal sort whose every phase corresponds to a real mechanism of the residential college system.

#v(6pt)
*Acknowledgments.* The algorithm design, implementation, proofs, experiments and video were developed with Claude (Anthropic) as an AI research assistant, including independent adversarial reviews of the proofs and of the novelty claims. Facts about Yale are drawn from the cited public sources; Yale University is not affiliated with this work.

#bibliography("refs.bib", style: "ieee")

#pagebreak()
#set heading(numbering: "A.1")
#counter(heading).update(0)

= Proofs <app-proofs>
#include "proofs_body.typ"

= Reproducibility <app-repro>
#include "repro.typ"
