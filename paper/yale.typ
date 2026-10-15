#import "lib.typ": *

Yale College houses its roughly 6,700 undergraduates in fourteen residential colleges @yale-admissions. The system was funded by Edward Harkness on the Oxford--Cambridge model; the first seven colleges, Saybrook among them, opened on 25 September 1933, followed by Berkeley (1934), Timothy Dwight (1935), Silliman (1940), Morse and Ezra Stiles (1962), and Benjamin Franklin and Pauli Murray (2017) @yam-born. Four mechanisms of the system matter for this paper.

*Random, balanced assignment.* Until 1962 students chose colleges after their first year, and the colleges became socially type-sorted. In 1962 the Doob committee ended "the unseemly competition for bodies" by assigning incoming students to colleges "essentially at random" @yam-deans. Today every student is randomly assigned to one of the fourteen colleges before arriving @yale-admissions, and Yale "makes every effort to represent the diversity of the entire undergraduate community within every residential college", so that each is "a microcosm of the larger student population" @yale-college-rc. The randomization is constrained: in 1973 Yale described keeping fixed ratios and set numbers of particular student groups in every college @crimson-1973. Assignments are released at one moment and then frozen; no change requests are considered @yale-dates.

*Transfers that keep totals fixed.* Students may later request a transfer, granted only for compelling reasons and when the target college has space @yale-regs-housing. As a dean put it, transfers "need to balance out across the colleges" and "the total numbers in each college should stay the same" @ydn-transfers-2023.

*Old Campus, then move-in.* Most first-years live on Old Campus, in halls set aside for their college, and move into the college itself as sophomores @yale-housing-rc. Upper-level rooms are chosen through a draw in which each group receives a random selection appointment @yale-draw.

*Saybrook and Branford.* Saybrook is named for the town (now Old Saybrook) where the Collegiate School, later Yale College, was founded in 1701 and taught from 1707 to 1716 before moving to New Haven @saybrook-about @yam-newhaven. Saybrook and Branford were carved out of one building, James Gamble Rogers's Memorial Quadrangle: Branford received the larger part and Saybrook the smaller, and every facility had to be built twice @branford-history. Saybrook's colours are blue and gold @saybrook-arms.

@tab-mapping lists how each mechanism becomes part of the algorithm. We deliberately did _not_ use facts that would have been decoration only (the Tyng Cup, the Saybrook Strip, sister houses, legacy requests, the buttery); every row of the table is load-bearing in the algorithm or its analysis.

#figure(
  table(
    columns: (1.15fr, 1.6fr),
    align: (left, left),
    inset: 5pt,
    stroke: 0.4pt + luma(170),
    table.header([*Yale mechanism*], [*Saybrook sort*]),
    [Random assignment to colleges since 1962, "essentially at random" @yam-deans @yale-admissions],
    [Phase 1: every element gets a college label from a seeded PRNG, independent of keys and positions. This is the mechanism every theorem rests on.],
    [Each college a "microcosm" of the class @yale-college-rc],
    [Lemma M: for every input, each college is a uniformly random set of ranks; given the past, each cohort occupies a uniformly random subset of the slots of list $union$ cohort.],
    [Fixed numbers per college @crimson-1973; transfers keep totals equal @ydn-transfers-2023],
    [Exact quotas $t_c = floor(n/14) + [c >= 14 - (n mod 14)]$, reached by random position-symmetric transfers (BALANCE). Uniform over balanced labelings (Theorem A).],
    [Assignments released at once, then frozen @yale-dates],
    [All labels are drawn before any comparison and never revised; the partition is independent of the input.],
    [Saybrook, named for Yale's founding town @saybrook-about],
    [_Founding_: Saybrook is the only college sorted on the whole input (recursively); its sorted roster is the frozen skeleton every other college joins, and its quantiles are the block splitters.],
    [Saybrook and Branford carved from one Memorial Quadrangle; facilities built twice @branford-history],
    [_Quadrangle merge_: Branford, the only cohort the size of the skeleton, is sorted independently ("built twice") and joined by one linear merge, the size ratio at which merging beats insertion.],
    [Old Campus halls per college, then move-in @yale-housing-rc],
    [_Staging_: a round's cohort (exactly one college) waits in the auxiliary buffer grouped by destination gap, then moves in by a comparison-free backward interleave.],
    [Room draw by random appointment @yale-draw],
    [_Room draw_: members that chose the same gap are shuffled (random appointments), then placed by binary insertion.],
    [Affiliation for life @yale-housing-rc],
    [Every element carries its original index; ties are broken by it, so the sort is stable and duplicates are distinct.],
    [Fourteen colleges, opened in waves @yam-born],
    [$K = 14$; rounds admit colleges in founding order (Davenport, Grace Hopper, ..., Pauli Murray). Since all cohorts are exchangeable random sets of nearly equal size, the order affects the cost only through the $plus.minus 1$ differences in cohort sizes.],
  ),
  caption: [From residential college system to algorithm. Saybrook's blue and gold are used only in the video.],
) <tab-mapping>
