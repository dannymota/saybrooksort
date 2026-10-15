#import "lib.typ": *

All artifacts are in the accompanying repository:

#table(
  columns: (auto, 1fr), inset: 4pt, stroke: 0.4pt + luma(170),
  [`saybrook.py`], [Reference implementation with comparison counting; `saybrook_sort(seq, key=, less=, reverse=, seed=)`],
  [`saybrook.hpp`], [C++17 header; `saybrook::sort(first, last[, less[, seed[, params]]])`],
  [`tests/`], [Core suite, generator known-answer tests, Python↔C++ identity check, differential fuzzer, adversarial C++ suite],
  [`analysis/`], [Exact recurrence (`exact.py`), ablations, theorem checks (`checks/`), raw results and provenance (`results/`)],
  [`bench/`], [`bench.cpp` (wall-clock and comparison counts vs libc++ and MS+BI), `py_compare.py` (vs CPython's sort)],
  [`video/`], [Instrumented replay of the reference (`traced.py`) and renderer (`render.py`)],
  [`paper/`], [Typst sources; `make_figures.py`, `make_results.py` and `make_appendix.py` regenerate the data-driven parts],
  [`design/`], [Design specification (with errata), verified Yale fact sheet, the five candidate designs and their reviews],
)

#v(4pt)
```
python3 tests/test_saybrook.py && python3 tests/test_rng.py && python3 tests/xcheck.py
python3 tests/fuzz_xcheck.py --cases 3000 && bash tests/cpp_adversarial/run.sh quick
python3 analysis/exact.py && python3 analysis/ablation_branford.py && python3 analysis/k_ablation.py
(cd analysis/checks && for s in det_*.py; do python3 $s; done && python run_all.py)
python3 analysis/kappa_curve.py && python3 bench/py_compare.py 1000 10000 100000
clang++ -std=c++17 -O2 analysis/invariance_samples.cpp -o build/invariance_samples
./build/invariance_samples 20000 1000 > analysis/results/invariance_samples.csv
clang++ -std=c++17 -O3 -mcpu=native -DNDEBUG bench/bench.cpp -o build/bench && ./build/run_bench_v2.sh
python paper/make_figures.py && python3 paper/make_results.py && python3 paper/make_appendix.py
python -c "import typst; typst.compile('paper/main.typ', output='paper/saybrook_sort.pdf', root='.')"
python video/make_video.py saybrook_sort.mp4        # needs numpy, Pillow, ffmpeg
python3 analysis/provenance.py
```
