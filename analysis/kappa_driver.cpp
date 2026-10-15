// Comparison counts on one input read from stdin ("n k1 k2 ... kn"):
// Saybrook sort (mean over S seeds, probe on), merge sort + binary insertion (32 / 128),
// libc++ std::sort and std::stable_sort. Output: one CSV line per algorithm.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "../saybrook.hpp"
#include "../bench/baselines.hpp"

int main(int argc, char** argv) {
  int S = argc > 1 ? atoi(argv[1]) : 10;
  size_t n; if (scanf("%zu", &n) != 1) return 2;
  std::vector<long long> k(n); for (auto& x : k) if (scanf("%lld", &x) != 1) return 2;
  auto ref = k; std::stable_sort(ref.begin(), ref.end());
  auto count = [&](auto&& f) { unsigned long long c = 0; auto a = k; f(a, [&c](long long x, long long y) { ++c; return x < y; });
                               if (a != ref) { fprintf(stderr, "WRONG\n"); exit(1); } return c; };
  double sb = 0;
  for (int s = 0; s < S; s++) sb += (double)count([&](auto& a, auto cmp) { saybrook::sort(a.begin(), a.end(), cmp, 1000 + s); });
  printf("saybrook,%.3f\n", sb / S);
  printf("msbi32,%llu\n", count([](auto& a, auto cmp) { baselines::msbi_sort(a.begin(), a.end(), cmp, 32); }));
  printf("msbi128,%llu\n", count([](auto& a, auto cmp) { baselines::msbi_sort(a.begin(), a.end(), cmp, 128); }));
  printf("std::sort,%llu\n", count([](auto& a, auto cmp) { std::sort(a.begin(), a.end(), cmp); }));
  printf("std::stable_sort,%llu\n", count([](auto& a, auto cmp) { std::stable_sort(a.begin(), a.end(), cmp); }));
}
