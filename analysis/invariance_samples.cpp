// Samples for the input-invariance figure: comparison counts of Saybrook sort (plain
// configuration, probe off) over many seeds on each input family, and of libc++
// std::sort / std::stable_sort on the same inputs (deterministic per input).
//   clang++ -std=c++17 -O2 analysis/invariance_samples.cpp -o build/invariance_samples
//   ./build/invariance_samples 20000 1000 > analysis/results/invariance_samples.csv
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include "../saybrook.hpp"
#include "../bench/inputs.hpp"

int main(int argc, char** argv) {
  size_t n = argc > 1 ? strtoull(argv[1], 0, 10) : 20000;
  int seeds = argc > 2 ? atoi(argv[2]) : 1000;
  printf("family,algorithm,seed,comparisons\n");
  for (auto& [fname, gen] : inputs::families()) {
    inputs::Vec keys = gen(n, 12345);
    auto ref = keys; std::stable_sort(ref.begin(), ref.end());
    saybrook::Params p; p.PROBE = false;
    for (int s = 0; s < seeds; s++) {
      unsigned long long c = 0; auto a = keys;
      saybrook::sort(a.begin(), a.end(), [&c](int64_t x, int64_t y) { ++c; return x < y; }, 1000 + s, p);
      if (a != ref) { fprintf(stderr, "WRONG\n"); return 1; }
      printf("%s,saybrook,%d,%llu\n", fname.c_str(), s, c);
    }
    { unsigned long long c = 0; auto a = keys; std::sort(a.begin(), a.end(), [&c](int64_t x, int64_t y) { ++c; return x < y; });
      printf("%s,std::sort,0,%llu\n", fname.c_str(), c); }
    { unsigned long long c = 0; auto a = keys; std::stable_sort(a.begin(), a.end(), [&c](int64_t x, int64_t y) { ++c; return x < y; });
      printf("%s,std::stable_sort,0,%llu\n", fname.c_str(), c); }
  }
}
