// Prints "<comparisons> <rng draws> <hash of output permutation>" for tests/xcheck.py.
// usage: xcheck keys.txt seed K N0 ALPHA NBMAX GMAX PROBE
#include "../saybrook.hpp"
#include <cstdio>
#include <cstdlib>
static unsigned long long CMP = 0;
int main(int argc, char** argv) {
  if (argc < 9) return 2;
  FILE* f = fopen(argv[1], "r"); std::vector<long long> v; long long x;
  while (fscanf(f, "%lld", &x) == 1) v.push_back(x);
  fclose(f);
  uint64_t seed = strtoull(argv[2], 0, 10);
  saybrook::Params p; p.K = atoi(argv[3]); p.N0 = atoi(argv[4]); p.ALPHA = atoi(argv[5]);
  p.NBMAX = atoi(argv[6]); p.GMAX = atoi(argv[7]); p.PROBE = atoi(argv[8]);
  auto less = [](long long a, long long b) { ++CMP; return a < b; };
  saybrook::Sorter<long long, decltype(less)> s(less, seed, p);
  std::vector<long long> a = v; s.sort(a.data(), a.size());
  unsigned long long h = 1469598103934665603ull;
  if (v.size() < 2) { for (size_t i = 0; i < v.size(); i++) { h ^= i; h *= 1099511628211ull; } }  // trivial input: identity
  else for (auto& it : s.items()) { h ^= it.id; h *= 1099511628211ull; }
  printf("%llu %llu %llu\n", CMP, (unsigned long long)s.rng.draws, h);
}
