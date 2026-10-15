// Input families for benchmarks; mirrors inputs.py in spirit (same shapes, own RNG).
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <functional>
#include <numeric>
#include <random>
#include <string>
#include <utility>
#include <vector>

namespace inputs {

using Vec = std::vector<int64_t>;
using Gen = std::function<Vec(size_t, uint64_t)>;

inline Vec random_perm(size_t n, uint64_t s) { Vec a(n); std::iota(a.begin(), a.end(), 0); std::mt19937_64 r(s); std::shuffle(a.begin(), a.end(), r); return a; }
inline Vec random_dups(size_t n, uint64_t s) { std::mt19937_64 r(s); size_t m = std::max<size_t>(1, n / 8); Vec a(n); for (auto& x : a) x = r() % m; return a; }
inline Vec few_unique(size_t n, uint64_t s) { std::mt19937_64 r(s); Vec a(n); for (auto& x : a) x = r() % 16; return a; }
inline Vec all_equal(size_t n, uint64_t) { return Vec(n, 7); }
inline Vec sorted_asc(size_t n, uint64_t) { Vec a(n); std::iota(a.begin(), a.end(), 0); return a; }
inline Vec sorted_desc(size_t n, uint64_t) { Vec a(n); for (size_t i = 0; i < n; ++i) a[i] = int64_t(n - i); return a; }
inline Vec nearly_sorted(size_t n, uint64_t s) { if (n == 0) return {}; std::mt19937_64 r(s); Vec a = sorted_asc(n, s); for (size_t k = 0; k < std::max<size_t>(1, n / 100); ++k) std::swap(a[r() % n], a[r() % n]); return a; }
inline Vec sorted_tail(size_t n, uint64_t s) { if (n == 0) return {}; std::mt19937_64 r(s); size_t k = std::max<size_t>(1, n / 100); Vec a(n); for (size_t i = 0; i < n - k; ++i) a[i] = int64_t(i); for (size_t i = n - k; i < n; ++i) a[i] = int64_t(r() % n); return a; }
inline Vec organ_pipe(size_t n, uint64_t) { Vec a(n); size_t h = n / 2; for (size_t i = 0; i < h; ++i) a[i] = int64_t(i); for (size_t i = h; i < n; ++i) a[i] = int64_t(n - i); return a; }
inline Vec sawtooth(size_t n, uint64_t) { size_t w = std::max<size_t>(1, (size_t)std::sqrt((double)n)); Vec a(n); for (size_t i = 0; i < n; ++i) a[i] = int64_t(i % w); return a; }
inline Vec random_runs(size_t n, uint64_t s) { Vec a = random_perm(n, s); std::mt19937_64 r(s + 1); size_t w = 2 * std::max<size_t>(1, (size_t)std::sqrt((double)n)); for (size_t i = 0; i < n;) { size_t L = 1 + r() % w; size_t e = std::min(n, i + L); std::sort(a.begin() + i, a.begin() + e); i = e; } return a; }
inline Vec interleaved(size_t n, uint64_t s, size_t k = 8) {
  Vec v = random_perm(n, s + 1); std::vector<Vec> st(k);
  for (size_t i = 0; i < n; ++i) st[i % k].push_back(v[i]);
  for (auto& x : st) std::sort(x.begin(), x.end());
  std::vector<size_t> idx(k, 0), live; for (size_t i = 0; i < k; ++i) if (!st[i].empty()) live.push_back(i);
  std::mt19937_64 r(s); Vec out; out.reserve(n);
  while (!live.empty()) { size_t li = r() % live.size(), q = live[li]; out.push_back(st[q][idx[q]++]); if (idx[q] == st[q].size()) { live[li] = live.back(); live.pop_back(); } }
  return out;
}
inline Vec outward(size_t n, uint64_t s) { std::mt19937_64 r(s); Vec a; a.reserve(n); int64_t lo = 0, hi = 0; if (n) a.push_back(0); for (size_t i = 1; i < n; ++i) { if (r() & 1) { hi += 1 + r() % 3; a.push_back(hi); } else { lo -= 1 + r() % 3; a.push_back(lo); } } return a; }
inline Vec block_shuffled(size_t n, uint64_t s) { size_t w = std::max<size_t>(1, (size_t)std::sqrt((double)n)); std::vector<Vec> b; for (size_t i = 0; i < n; i += w) { Vec x; for (size_t j = i; j < std::min(n, i + w); ++j) x.push_back(int64_t(j)); b.push_back(x); } std::mt19937_64 r(s); std::shuffle(b.begin(), b.end(), r); Vec a; for (auto& x : b) a.insert(a.end(), x.begin(), x.end()); return a; }

inline std::vector<std::pair<std::string, Gen>> families() {
  return {
      {"random", random_perm}, {"random_dups", random_dups}, {"few_unique", few_unique},
      {"all_equal", all_equal}, {"sorted", sorted_asc}, {"reversed", sorted_desc},
      {"nearly_sorted", nearly_sorted}, {"sorted+tail", sorted_tail}, {"organ_pipe", organ_pipe},
      {"sawtooth", sawtooth}, {"random_runs", random_runs},
      {"interleaved8", [](size_t n, uint64_t s) { return interleaved(n, s, 8); }},
      {"outward", outward}, {"block_shuffled", block_shuffled},
  };
}

}  // namespace inputs
