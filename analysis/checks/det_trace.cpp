// Prints every less(a, b) call made by saybrook.hpp (seed 2026, default Params) as "a b" lines.
// usage: det_trace <keys.txt>      (used by det_sequence_order.py)
#include "saybrook.hpp"
#include <cstdio>
int main(int argc, char** argv) {
  if (argc < 2) return 2;
  FILE* f = fopen(argv[1], "r"); std::vector<long long> v; long long x;
  while (fscanf(f, "%lld", &x) == 1) v.push_back(x);
  fclose(f);
  auto less = [](long long a, long long b) { printf("%lld %lld\n", a, b); return a < b; };
  saybrook::Sorter<long long, decltype(less)> s(less, 2026);
  s.sort(v.data(), v.size());
}
