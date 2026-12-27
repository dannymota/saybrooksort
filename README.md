# Saybrook sort

A stable Las Vegas comparison sort modeled on Yale's residential college system, in which every incoming student is assigned **at random** to one of 14 colleges, so that each college is a "microcosm" of the class.

1. **Assignment Day.** Deal the input uniformly at random, with exact quotas, into 14 colleges. Labels are i.i.d., then random "transfers" restore equal totals.
2. **Founding.** Sort **Saybrook**, named for the town where Yale was founded, recursively. Freeze it as the skeleton of the output; its quantiles cut the key range into cache-sized blocks.
3. **Quadrangle merge.** Sort **Branford**, which was carved out of the same Memorial Quadrangle as Saybrook, recursively, and merge it in with one linear pass.
4. **Admission rounds.** Admit the other 12 colleges one round at a time:
   - every member binary-searches the list, which stays frozen for the round;
   - members wait on "Old Campus" (the buffer), grouped by destination gap;
   - members that chose the same gap are settled by randomized binary insertion (the "room draw");
   - a comparison-free interleave moves everyone in.

## Key Guarantees

- **Deterministic output:** The sorted result never depends on the random seed.
- **Input-independent comparisons:** With the optional sortedness probe off, comparison counts follow the same distribution on every input (presorted, reversed, or random). The probe adds at most `n - 1` comparisons.
- **Expected and worst-case bounds:** In the single-block setup, expected comparisons follow `n log2 n - (1.336..1.347) n` with `O(n)` variance. The worst case is a deterministic `2 n log2 n + 14.17 n` (+ `n - 1` with the probe) for every seed. By default the seed comes from OS entropy; pass an explicit seed for reproducible counts.

## Deliverables

| Deliverable | Description |
| :--- | :--- |
| [`saybrook_sort.mp4`](saybrook_sort.mp4) | Sound-of-sorting style video (1080p60, with audio) |
| [`paper/saybrook_sort.pdf`](paper/saybrook_sort.pdf) | Paper: design, Yale mapping, proofs, experiments, related work |
| [`saybrook.py`](saybrook.py) | Python reference, counts comparisons: `saybrook_sort(seq, key=, less=, reverse=, seed=)` |
| [`saybrook.hpp`](saybrook.hpp) | C++17 header: `saybrook::sort(first, last[, less[, seed[, params]]])` |

## Layout

| Path | Contents |
| :--- | :--- |
| [`saybrook.py`](saybrook.py), [`saybrook.hpp`](saybrook.hpp) | Reference implementations (identical comparisons and random draws per seed) |
| [`tests/`](tests) | Core suite, Python/C++ cross-check, fuzzer, and sanitizer C++ suite |
| [`analysis/`](analysis) | Exact recurrence, theorem checks, and raw results (`results/*.json`, `*.csv`) |
| [`bench/`](bench) | Wall-clock and comparison benchmarks vs `libc++`, TimSort, and merge sort |
| [`video/`](video) | Instrumented replay of the reference plus sound-of-sorting renderer |
| [`paper/`](paper) | Typst sources, figures, and generators (`make_figures.py`, `make_results.py`) |
| [`design/`](design) | Verified Yale fact sheet, 5 candidate designs, judge reviews, and spec v1.0 |
| [`archive/`](archive) | Earlier idea that turned out to be Skiena's melsort (kept for the record) |

## Reproduce

The full pipeline is listed in the paper's appendix B. The main entry points:

```bash
mkdir -p build

# Core suite (43,016 cases) and RNG known-answer tests
python3 tests/test_saybrook.py
python3 tests/test_rng.py

# Python == C++ exact identity check and differential fuzzer
python3 tests/xcheck.py
python3 tests/fuzz_xcheck.py --cases 3000

# ASan/UBSan adversarial C++ suite
bash tests/cpp_adversarial/run.sh quick

# Exact expected comparisons and Python/C++ benchmarks
python3 analysis/exact.py
python3 bench/py_compare.py 1000 10000 100000
clang++ -std=c++17 -O3 -mcpu=native -DNDEBUG bench/bench.cpp -o build/bench
./build/bench 100000 1000000

# Code hashes and result timestamps
python3 analysis/provenance.py
```

The video, figures, and paper need `numpy`, `Pillow`, `matplotlib`, `typst` (Python packages) and `ffmpeg`:

```bash
python3 video/make_video.py saybrook_sort.mp4
python3 paper/make_figures.py
python3 paper/make_results.py
python3 paper/make_appendix.py
python3 - <<'PY'
import typst
typst.compile("paper/main.typ", output="paper/saybrook_sort.pdf", root=".")
PY
```

## Honest summary

- **Comparisons.** On par with merge sort with binary-insertion leaves, at parity with TimSort at n = 10³ and 0.1–0.5% fewer for 10⁴ ≤ n ≤ 10⁶, and 17–24% fewer than libc++ `std::sort`.
- **Speed.** On large random inputs it is faster than libc++ `std::sort` with a comparator object for most element types (see the paper's Table 4 for exact ratios, including `std::sort` with its default comparator). It is slower on small inputs, presorted inputs and inputs with few distinct keys, because it is not adaptive by design.
- **Novelty.** To our knowledge, Saybrook sort is a new member of the samplesort / partition-sort family: an arithmetic admission schedule of equal-sized random classes, with an exact analysis. Its ingredients are classical, and the closest prior work is Cole & Kandathil's partition sort (ESA 2004). See the paper's related-work section.

## License

MIT. See [LICENSE](LICENSE).
