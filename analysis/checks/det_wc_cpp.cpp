// Worst-case / robustness driver for saybrook.hpp (C++ side of analysis/checks/det_worst_case.py).
// usage:
//   wc_cpp file  <keys.txt> <seed> <PROBE> <ALPHA> <NBMAX>         consistent comparator a<b on int64 keys
//   wc_cpp rand  <n> <p_permille> <seed> <cseed> <ALPHA> <NBMAX> <PROBE>   comparator answers Bernoulli(p) (inconsistent)
//   wc_cpp nan   <n> <nan_permille> <seed> <ALPHA> <NBMAX> <PROBE>          doubles with NaNs, comparator a<b
//   wc_cpp cyc   <n> <seed> <ALPHA> <NBMAX> <PROBE>                         intransitive (u-v) mod 3 == 1
//   wc_cpp replay <answers.bin> <n> <seed> <ALPHA> <NBMAX> <PROBE>          comparator replays a recorded answer
//                 sequence (bytes 0/1) -- e.g. the Python greedy adversary; prints an extra field:
//                 1 if exactly all answers were consumed (identical call sequence), else 0
//   wc_cpp pairs <triples.bin> <n> <seed> <ALPHA> <NBMAX> <PROBE>           comparator answers by (a,b) pair from a
//                 recorded list of int64 triples (a, b, answer), occurrences of a repeated pair in recorded order;
//                 extra field: 1 if every call found its pair and every recorded triple was used exactly once
// prints: <comparisons> <n> <perm_ok> <sorted_ok> <stable_ok>   (sorted/stable only meaningful for 'file')
#include "saybrook.hpp"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <algorithm>

static unsigned long long CMP = 0;
static uint64_t sm(uint64_t& z) { z += 0x9E3779B97F4A7C15ull; uint64_t x = z; x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull; x = (x ^ (x >> 27)) * 0x94D049BB133111EBull; return x ^ (x >> 31); }

template <class T, class L>
static void run(std::vector<T>& v, L less, uint64_t seed, saybrook::Params p, bool check_sorted) {
  size_t n = v.size();
  saybrook::Sorter<T, L> s(less, seed, p);
  std::vector<T> a = v; s.sort(a.data(), n);
  bool perm = true, sorted_ok = true, stable_ok = true;
  if (n >= 2) {
    std::vector<char> seen(n, 0);
    for (auto& it : s.items()) { if (it.id >= n || seen[it.id]) perm = false; else seen[it.id] = 1; }
    if (check_sorted) {
      const auto& it = s.items();
      for (size_t i = 1; i < n; i++) {
        if (it[i].key < it[i - 1].key) sorted_ok = false;
        if (!(it[i - 1].key < it[i].key) && it[i - 1].id > it[i].id) stable_ok = false;
      }
    }
  }
  printf("%llu %zu %d %d %d\n", CMP, n, (int)perm, (int)sorted_ok, (int)stable_ok);
}

int main(int argc, char** argv) {
  if (argc < 2) return 2;
  std::string mode = argv[1];
  saybrook::Params p;
  if (mode == "file") {
    FILE* f = fopen(argv[2], "r"); std::vector<long long> v; long long x;
    while (fscanf(f, "%lld", &x) == 1) v.push_back(x);
    fclose(f);
    uint64_t seed = strtoull(argv[3], 0, 10); p.PROBE = atoi(argv[4]); p.ALPHA = atoi(argv[5]); p.NBMAX = atoi(argv[6]);
    auto less = [](long long a, long long b) { ++CMP; return a < b; };
    run(v, less, seed, p, true);
  } else if (mode == "rand") {
    size_t n = strtoull(argv[2], 0, 10); double pr = atoi(argv[3]) / 1000.0; uint64_t seed = strtoull(argv[4], 0, 10);
    static uint64_t cs; cs = strtoull(argv[5], 0, 10); p.ALPHA = atoi(argv[6]); p.NBMAX = atoi(argv[7]); p.PROBE = atoi(argv[8]);
    std::vector<long long> v(n); for (size_t i = 0; i < n; i++) v[i] = (long long)i;
    uint64_t thr = (uint64_t)(pr * 18446744073709551615.0);
    auto less = [thr](long long, long long) { ++CMP; return sm(cs) < thr; };
    run(v, less, seed, p, false);
  } else if (mode == "nan") {
    size_t n = strtoull(argv[2], 0, 10); double fr = atoi(argv[3]) / 1000.0; uint64_t seed = strtoull(argv[4], 0, 10);
    p.ALPHA = atoi(argv[5]); p.NBMAX = atoi(argv[6]); p.PROBE = atoi(argv[7]);
    uint64_t z = 12345; std::vector<double> v(n);
    for (size_t i = 0; i < n; i++) { double u = (sm(z) >> 11) * 0x1.0p-53; v[i] = ((sm(z) >> 11) * 0x1.0p-53 < fr) ? NAN : u; }
    auto less = [](double a, double b) { ++CMP; return a < b; };
    run(v, less, seed, p, false);
  } else if (mode == "cyc") {
    size_t n = strtoull(argv[2], 0, 10); uint64_t seed = strtoull(argv[3], 0, 10); p.ALPHA = atoi(argv[4]); p.NBMAX = atoi(argv[5]); p.PROBE = atoi(argv[6]);
    std::vector<long long> v(n); for (size_t i = 0; i < n; i++) v[i] = (long long)i;
    auto less = [](long long a, long long b) { ++CMP; return (((a - b) % 3) + 3) % 3 == 1; };
    run(v, less, seed, p, false);
  } else if (mode == "replay") {
    FILE* f = fopen(argv[2], "rb"); fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    static std::vector<unsigned char> ans(sz); if (fread(ans.data(), 1, sz, f) != (size_t)sz) return 4; fclose(f);
    size_t n = strtoull(argv[3], 0, 10); uint64_t seed = strtoull(argv[4], 0, 10);
    p.ALPHA = atoi(argv[5]); p.NBMAX = atoi(argv[6]); p.PROBE = atoi(argv[7]);
    std::vector<long long> v(n); for (size_t i = 0; i < n; i++) v[i] = (long long)i;
    static bool overrun = false;
    auto less = [](long long, long long) { size_t k = CMP++; if (k >= ans.size()) { overrun = true; return false; } return ans[k] != 0; };
    run(v, less, seed, p, false);
    printf("%d\n", (int)(!overrun && CMP == ans.size()));
  } else if (mode == "pairs") {
    FILE* f = fopen(argv[2], "rb"); fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    size_t m = sz / 24; static std::vector<long long> tr(3 * m);
    if (fread(tr.data(), 8, 3 * m, f) != 3 * m) return 4; fclose(f);
    size_t n = strtoull(argv[3], 0, 10); uint64_t seed = strtoull(argv[4], 0, 10);
    p.ALPHA = atoi(argv[5]); p.NBMAX = atoi(argv[6]); p.PROBE = atoi(argv[7]);
    // order triple indices by (a, b, recorded position): one binary search per call
    static std::vector<uint32_t> ord(m); for (size_t i = 0; i < m; i++) ord[i] = (uint32_t)i;
    std::sort(ord.begin(), ord.end(), [](uint32_t x, uint32_t y) {
      if (tr[3 * x] != tr[3 * y]) return tr[3 * x] < tr[3 * y];
      if (tr[3 * x + 1] != tr[3 * y + 1]) return tr[3 * x + 1] < tr[3 * y + 1];
      return x < y; });
    static std::vector<unsigned char> used(m, 0); static bool missing = false;
    std::vector<long long> v(n); for (size_t i = 0; i < n; i++) v[i] = (long long)i;
    auto less = [](long long a, long long b) {
      ++CMP;
      auto it = std::lower_bound(ord.begin(), ord.end(), 0, [a, b](uint32_t x, int) {
        return tr[3 * x] < a || (tr[3 * x] == a && tr[3 * x + 1] < b); });
      while (it != ord.end() && tr[3 * *it] == a && tr[3 * *it + 1] == b && used[*it]) ++it;
      if (it == ord.end() || tr[3 * *it] != a || tr[3 * *it + 1] != b) { missing = true; return false; }
      used[*it] = 1; return tr[3 * *it + 2] != 0; };
    run(v, less, seed, p, false);
    bool all_used = true; for (size_t i = 0; i < m; i++) all_used &= used[i] != 0;
    printf("%d\n", (int)(!missing && all_used && CMP == m));
  } else return 2;
  return 0;
}
