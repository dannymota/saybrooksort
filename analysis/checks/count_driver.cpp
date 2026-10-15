// Comparison-counting driver for the probabilistic checks (fast path).
// Built on saybrook.hpp, which makes exactly the same less() calls and RNG draws as
// saybrook.py (tests/xcheck.py); analysis/checks/invariance.py re-verifies this on
// every input family it uses before trusting the driver.
//
// usage: count_driver <keys-file> <seed0> <nseeds> K N0 ALPHA NBMAX GMAX PROBE
// keys-file: first token "int" or "str", then n, then n keys (whitespace separated;
// strings must not contain whitespace).
// Output: one line per seed "seed comparisons rng_draws transfers msort_groups".
// Every run is checked to be the stable sorted permutation; exits 3 otherwise.
#include "../../saybrook.hpp"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

static unsigned long long CMP = 0;

template <class Key, class Less>
static int run(size_t n, Less less, const std::vector<uint32_t>& ref, uint64_t seed0, uint64_t ns,
               const saybrook::Params& p, const std::vector<Key>& keys) {
  for (uint64_t s = seed0; s < seed0 + ns; s++) {
    std::vector<Key> a = keys;
    CMP = 0;
    saybrook::Sorter<Key, Less> so(less, s, p);
    so.sort(a.data(), n);
    const auto& it = so.items();
    for (size_t i = 0; i < n; i++)
      if (it[i].id != ref[i]) { fprintf(stderr, "NOT STABLE-SORTED seed=%llu at %zu\n", (unsigned long long)s, i); return 3; }
    printf("%llu %llu %llu %llu %llu\n", (unsigned long long)s, CMP, (unsigned long long)so.rng.draws,
           (unsigned long long)so.transfers, (unsigned long long)so.msort_groups);
  }
  return 0;
}

int main(int argc, char** argv) {
  if (argc < 10) { fprintf(stderr, "usage: %s keys seed0 nseeds K N0 ALPHA NBMAX GMAX PROBE\n", argv[0]); return 2; }
  std::ifstream in(argv[1]);
  std::string type; size_t n; in >> type >> n;
  uint64_t seed0 = strtoull(argv[2], 0, 10), ns = strtoull(argv[3], 0, 10);
  saybrook::Params p; p.K = atoi(argv[4]); p.N0 = atoi(argv[5]); p.ALPHA = atoi(argv[6]);
  p.NBMAX = atoi(argv[7]); p.GMAX = atoi(argv[8]); p.PROBE = atoi(argv[9]) != 0;
  std::vector<uint32_t> ref(n);
  for (size_t i = 0; i < n; i++) ref[i] = (uint32_t)i;
  if (type == "int") {
    std::vector<long long> keys(n);
    for (size_t i = 0; i < n; i++) in >> keys[i];
    std::stable_sort(ref.begin(), ref.end(), [&](uint32_t a, uint32_t b) { return keys[a] < keys[b]; });
    auto less = [](long long a, long long b) { ++CMP; return a < b; };
    return run<long long>(n, less, ref, seed0, ns, p, keys);
  } else {
    // indirect mode, as saybrook::sort does for non-trivially-copyable T: sort 32-bit
    // indices, compare the caller's strings (identical less() sequence to direct mode)
    std::vector<std::string> strs(n);
    for (size_t i = 0; i < n; i++) in >> strs[i];
    std::stable_sort(ref.begin(), ref.end(), [&](uint32_t a, uint32_t b) { return strs[a] < strs[b]; });
    const std::vector<std::string>* S = &strs;
    auto less = [S](uint32_t a, uint32_t b) { ++CMP; return (*S)[a] < (*S)[b]; };
    std::vector<uint32_t> idx(n);
    for (size_t i = 0; i < n; i++) idx[i] = (uint32_t)i;
    return run<uint32_t>(n, less, ref, seed0, ns, p, idx);
  }
}
