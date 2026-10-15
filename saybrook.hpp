// Saybrook sort -- C++17 implementation (stable, Las Vegas, comparison-based).
//
// Random college assignment, then admission into a founding skeleton:
//   1. deal the n items uniformly at random, with exact quotas, into K = 14 colleges;
//   2. sort Saybrook (college 0) recursively -- the founding skeleton;
//   3. cut the key range into cache blocks at Saybrook quantiles;
//   4. per block: sort Branford (college 1) recursively and merge it 1:1 with the
//      Saybrook slice, then admit colleges 2..13 one round at a time (batched
//      binary search into the frozen list, stage by gap in the buffer, settle
//      same-gap groups by randomized binary insertion, comparison-free move-in).
//
// Makes the same comparisons (same multiset of less() calls) and RNG draws as
// saybrook.py for the same seed and Params, with the same output permutation
// (tests/xcheck.py); the 8-way interleaved searches change only the call order.
// See design/spec.md.
//
//   saybrook::sort(first, last);                       // operator<
//   saybrook::sort(first, last, less);                 // custom strict weak order
//   saybrook::sort(first, last, less, seed, params);
#pragma once
#include <cstdint>
#include <cstring>
#include <iterator>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <type_traits>
#include <vector>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <random>

#if defined(__cpp_exceptions) || defined(__EXCEPTIONS) || defined(_CPPUNWIND)
#define SAYBROOK_FAIL(E, msg) throw E(msg)
#else
#define SAYBROOK_FAIL(E, msg) std::abort()
#endif

namespace saybrook {

// 64x64 -> 128-bit multiply: returns the high word, stores the low word.
inline uint64_t mul_hi_lo(uint64_t a, uint64_t b, uint64_t* lo) {
#if defined(__SIZEOF_INT128__) && !defined(SAYBROOK_NO_INT128)
  __uint128_t p = (__uint128_t)a * b; *lo = (uint64_t)p; return (uint64_t)(p >> 64);
#else
  uint64_t a0 = (uint32_t)a, a1 = a >> 32, b0 = (uint32_t)b, b1 = b >> 32;
  uint64_t p00 = a0 * b0, p01 = a0 * b1, p10 = a1 * b0, p11 = a1 * b1;
  uint64_t mid = (p00 >> 32) + (uint32_t)p01 + (uint32_t)p10;
  *lo = (mid << 32) | (uint32_t)p00;
  return p11 + (p01 >> 32) + (p10 >> 32) + (mid >> 32);
#endif
}

// Default seed: fresh entropy per call, so an adversary cannot precompute the deal.
// Pass an explicit seed for reproducible runs; the output never depends on the seed.
inline uint64_t entropy_seed() {
  static std::atomic<uint64_t> ctr{0};
  uint64_t s = (uint64_t)std::chrono::high_resolution_clock::now().time_since_epoch().count() * 0x9E3779B97F4A7C15ull;
  s ^= (ctr.fetch_add(1, std::memory_order_relaxed) + 1) * 0xBF58476D1CE4E5B9ull;
#if defined(__cpp_exceptions) || defined(__EXCEPTIONS) || defined(_CPPUNWIND)
  try { std::random_device rd; s ^= ((uint64_t)rd() << 32) ^ (uint64_t)rd(); } catch (...) {}
#else
  std::random_device rd; s ^= ((uint64_t)rd() << 32) ^ (uint64_t)rd();
#endif
  return s;
}

struct Rng {  // xoshiro256** seeded by splitmix64
  uint64_t s[4]; uint64_t draws = 0;
  explicit Rng(uint64_t seed) {
    uint64_t z = seed;
    for (int i = 0; i < 4; i++) {
      z += 0x9E3779B97F4A7C15ull; uint64_t x = z;
      x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
      x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
      s[i] = x ^ (x >> 31);
    }
  }
  static inline uint64_t rotl(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }
  inline uint64_t next64() {
    uint64_t r = rotl(s[1] * 5, 7) * 9, t = s[1] << 17;
    s[2] ^= s[0]; s[3] ^= s[1]; s[1] ^= s[2]; s[0] ^= s[3]; s[2] ^= t; s[3] = rotl(s[3], 45);
    ++draws; return r;
  }
  inline uint64_t bounded(uint64_t m) {  // Lemire, unbiased
    uint64_t l, h = mul_hi_lo(next64(), m, &l);
    if (l < m) { uint64_t t = (0 - m) % m; while (l < t) h = mul_hi_lo(next64(), m, &l); }
    return h;
  }
};

struct Params { int K = 14; size_t N0 = 32, ALPHA = 256, NBMAX = 4096, GMAX = 32; bool PROBE = true; };

// Low-level engine on {T key; uint32 id} items, moved with memcpy/memmove. T must be trivially
// copyable and default-constructible; saybrook::sort() below handles every other type.
template <class T, class Less>
class Sorter {
  static_assert(std::is_trivially_copyable<T>::value, "saybrook::Sorter needs a trivially copyable T; use saybrook::sort()");
  static_assert(std::is_default_constructible<T>::value, "saybrook::Sorter needs a default-constructible T; use saybrook::sort()");

 public:
  struct Item { T key; uint32_t id; };
  Sorter(Less less, uint64_t seed, Params p = Params()) : rng(seed), less_(less), P_(p) {
    if (P_.K < 3 || P_.K > 16) SAYBROOK_FAIL(std::invalid_argument, "saybrook: K must be in 3..16");
    if (P_.ALPHA < 1) SAYBROOK_FAIL(std::invalid_argument, "saybrook: ALPHA must be >= 1");
    if (P_.NBMAX < 1 || P_.NBMAX > 65536) SAYBROOK_FAIL(std::invalid_argument, "saybrook: NBMAX must be in 1..65536");
    if (P_.N0 < (size_t)P_.K - 1) P_.N0 = P_.K - 1;
  }
  Rng rng;
  uint64_t transfers = 0, msort_groups = 0;

  template <class It>  // pointer or random-access iterator
  void sort(It a, size_t n) {
    if (n < 2) {  // nothing to do; keep items() consistent (identity permutation)
      A.resize(n);
      for (size_t i = 0; i < n; i++) A[i] = Item{a[i], (uint32_t)i};
      return;
    }
    if (n > std::numeric_limits<uint32_t>::max()) SAYBROOK_FAIL(std::length_error, "saybrook::sort: n >= 2^32 not supported");
    A.resize(n); B.resize(n); lab.resize(n); blk.resize(n); gap.resize(n); gB.resize(n); cntg.resize(n + 2);
    for (size_t i = 0; i < n; i++) A[i] = Item{a[i], (uint32_t)i};
    say(0, n, true);  // if less() throws here, the caller's range is untouched
    for (size_t i = 0; i < n; i++) a[i] = A[i].key;
  }
  const std::vector<Item>& items() const { return A; }

 private:
  Less less_; Params P_;
  std::vector<Item> A, B; std::vector<uint8_t> lab; std::vector<uint16_t> blk;
  std::vector<uint32_t> gap, gB, cntg;

  inline bool prec(const Item& x, const Item& y) {  // x before y in (key,id) order, one less() call
    bool sw = x.id < y.id;
    const Item& l = sw ? y : x; const Item& r = sw ? x : y;
    return static_cast<bool>(less_(l.key, r.key)) != sw;  // comparator may return any bool-convertible type
  }
  void shuffle(Item* a, size_t n) {
    for (size_t i = n; i-- > 1;) { size_t j = rng.bounded(i + 1); std::swap(a[i], a[j]); }
  }
  inline size_t lower_bound(const Item* arr, size_t first, size_t last, const Item& x) {
    size_t len = last - first;
    while (len > 0) {
      size_t half = len >> 1;
      size_t c = (size_t)prec(arr[first + half], x);
      first += (half + 1) & (0 - c); len = half - (c & ~len & 1);
    }
    return first;
  }
  void rbi(Item* a, size_t n) {  // shuffle + binary insertion
    shuffle(a, n);
    for (size_t i = 1; i < n; i++) {
      Item x = a[i]; size_t p = lower_bound(a, 0, i, x);
      if (p < i) { std::memmove((void*)(a + p + 1), (const void*)(a + p), (i - p) * sizeof(Item)); a[p] = x; }
    }
  }
  void msort(Item* a, Item* scr, size_t n) {
    if (n <= 1) return;
    size_t mid = n / 2; msort(a, scr, mid); msort(a + mid, scr + mid, n - mid);
    size_t i = 0, j = mid, w = 0;
    while (i < mid && j < n) { if (prec(a[j], a[i])) scr[w++] = a[j++]; else scr[w++] = a[i++]; }
    while (i < mid) scr[w++] = a[i++];
    while (j < n) scr[w++] = a[j++];
    std::memcpy((void*)a, (const void*)scr, n * sizeof(Item));
  }
  // Phase 1: assignment day. Fills lab[0..n) with a uniformly random balanced labeling; returns quotas.
  void deal(size_t n, size_t* t) {
    const int K = P_.K; size_t q = n / K, r = n % K;
    for (int c = 0; c < K; c++) t[c] = q + ((size_t)c >= K - r ? 1 : 0);
    uint8_t* L = lab.data(); size_t N[16] = {0};
    size_t i = 0;
    while (i < n) {
      uint64_t x = rng.next64();
      for (int k = 0; k < 16; k++) {
        unsigned v = (unsigned)((x >> (4 * k)) & 15);
        if (v < (unsigned)K) { L[i++] = (uint8_t)v; N[v]++; if (i == n) break; }
      }
    }
    size_t excess = 0;
    for (int c = 0; c < K; c++) excess += N[c] > t[c] ? N[c] - t[c] : 0;
    int d = 0;
    while (excess > 0) {  // BALANCE: uniformly random position; over-full -> lowest-indexed under-full college
      size_t p = rng.bounded(n); unsigned c = L[p];
      if (N[c] > t[c]) { while (N[d] >= t[d]) d++; L[p] = (uint8_t)d; N[c]--; N[d]++; excess--; transfers++; }
    }
  }
  std::vector<uint32_t> pool;

  void say(size_t lo, size_t hi, bool top) {
    const int K = P_.K; size_t n = hi - lo;
    if (n <= 1) return;
    Item* a = A.data() + lo; Item* b = B.data() + lo;
    if (top && P_.PROBE) {
      if (less_(a[1].key, a[0].key)) {
        size_t i = 1; while (i + 1 < n && less_(a[i + 1].key, a[i].key)) i++;
        if (i == n - 1) { std::reverse(a, a + n); return; }
      } else {
        size_t i = 1; while (i + 1 < n && !less_(a[i + 1].key, a[i].key)) i++;
        if (i == n - 1) return;
      }
    }
    if (n <= P_.N0) { rbi(a, n); return; }
    size_t t[16]; deal(n, t);
    size_t off[17]; off[0] = 0; for (int c = 0; c < K; c++) off[c + 1] = off[c] + t[c];
    { size_t w[16]; std::memcpy(w, off, sizeof(w)); const uint8_t* L = lab.data();
      for (size_t i = 0; i < n; i++) b[w[L[i]]++] = a[i]; }
    std::memcpy((void*)a, (const void*)b, n * sizeof(Item));
    size_t s = t[0];
    say(lo, lo + s, false);  // founding
    size_t nb = 1; while (nb * 2 <= P_.NBMAX && (s + 1) / (nb * 2) >= P_.ALPHA) nb *= 2;
    std::vector<size_t> r(nb + 1); r[0] = 0; for (size_t h = 1; h < nb; h++) r[h] = (h * (s + 1)) / nb - 1; r[nb] = s;
    int lg = 0; while ((size_t(1) << lg) < nb) lg++;
    std::vector<uint32_t> cnt(nb * K, 0);
    uint16_t* bl = blk.data();
    if (nb > 1) {
      std::vector<Item> tree(nb);
      size_t idx = 1;
      auto build = [&](auto&& self, size_t k) -> void { if (k >= nb) return; self(self, 2 * k); tree[k] = a[r[idx++]]; self(self, 2 * k + 1); };
      build(build, 1);
      for (size_t h = 0; h < nb; h++) cnt[h * K + 0] = (uint32_t)(r[h + 1] - r[h]);
      size_t i = s;
      for (; i + 8 <= n; i += 8) {
        size_t j[8]; for (int u = 0; u < 8; u++) j[u] = 1;
        for (int d = 0; d < lg; d++) for (int u = 0; u < 8; u++) j[u] = 2 * j[u] + (prec(tree[j[u]], a[i + u]) ? 1 : 0);
        for (int u = 0; u < 8; u++) bl[i + u] = (uint16_t)(j[u] - nb);
      }
      for (; i < n; i++) {
        const Item& x = a[i]; size_t j = 1;
        for (int d = 0; d < lg; d++) j = 2 * j + (prec(tree[j], x) ? 1 : 0);
        bl[i] = (uint16_t)(j - nb);
      }
      for (int c = 1; c < K; c++) for (size_t i = off[c]; i < off[c + 1]; i++) cnt[bl[i] * K + c]++;
      std::vector<size_t> st(nb * K); size_t acc = 0;
      for (size_t h = 0; h < nb; h++) for (int c = 0; c < K; c++) { st[h * K + c] = acc; acc += cnt[h * K + c]; }
      { size_t h = 0; for (size_t p = 0; p < s; p++) { while (h + 1 < nb && r[h + 1] <= p) h++; b[st[h * K]++] = a[p]; } }
      for (int c = 1; c < K; c++) for (size_t i = off[c]; i < off[c + 1]; i++) b[st[bl[i] * K + c]++] = a[i];
      std::memcpy((void*)a, (const void*)b, n * sizeof(Item));
    } else {
      for (int c = 0; c < K; c++) cnt[c] = (uint32_t)t[c];
      // block scatter is the identity when nb == 1 (layout already Saybrook, Branford, ...)
    }
    size_t base = 0;
    for (size_t h = 0; h < nb; h++) {
      size_t sa = cnt[h * K + 0], sb = cnt[h * K + 1];
      say(lo + base + sa, lo + base + sa + sb, false);  // Branford
      Item* x = a + base; Item* y = b + base;
      { size_t i = 0, j = sa, w = 0;  // Quadrangle merge
        if (h >= 1 && sa > 0) { y[w++] = x[i++]; }
        while (i < sa && j < sa + sb) { if (prec(x[j], x[i])) y[w++] = x[j++]; else y[w++] = x[i++]; }
        while (i < sa) y[w++] = x[i++];
        while (j < sa + sb) y[w++] = x[j++];
        std::memcpy((void*)x, (const void*)y, (sa + sb) * sizeof(Item)); }
      size_t P = sa + sb, lo0 = h >= 1 ? 1 : 0;
      for (int c = 2; c < K; c++) {
        size_t m = cnt[h * K + c];
        if (m) { admit(x, y, P, m, lo0); P += m; }
      }
      base += P;
    }
  }

  void admit(Item* x, Item* y, size_t P, size_t m, size_t lo0) {
    Item* cA = x + P; Item* cB = y + P;
    uint32_t* g = gap.data(); uint32_t* gb = gB.data(); uint32_t* cn = cntg.data();
    {  // 8-way interleaved, branch-free STL lower_bound (same comparisons as the scalar form)
      size_t k = 0;
      for (; k + 8 <= m; k += 8) {
        size_t f[8], l[8];
        for (int u = 0; u < 8; u++) { f[u] = lo0; l[u] = P - lo0; }
        // all eight lengths stay within 1 of each other: run full steps while all are > 0, then finish stragglers
        for (;;) {
          size_t mn = l[0]; for (int u = 1; u < 8; u++) mn = l[u] < mn ? l[u] : mn;
          if (mn == 0) break;
          for (int u = 0; u < 8; u++) {
            size_t half = l[u] >> 1;
            size_t c = (size_t)prec(x[f[u] + half], cA[k + u]);
            f[u] += (half + 1) & (0 - c);
            l[u] = half - (c & ~l[u] & 1);
          }
        }
        for (int u = 0; u < 8; u++) {
          while (l[u] > 0) {
            size_t half = l[u] >> 1;
            size_t c = (size_t)prec(x[f[u] + half], cA[k + u]);
            f[u] += (half + 1) & (0 - c);
            l[u] = half - (c & ~l[u] & 1);
          }
        }
        for (int u = 0; u < 8; u++) g[k + u] = (uint32_t)f[u];
      }
      for (; k < m; k++) g[k] = (uint32_t)lower_bound(x, lo0, P, cA[k]);
    }
    std::memset(cn, 0, (P + 2) * sizeof(uint32_t));
    for (size_t k = 0; k < m; k++) cn[g[k] + 1]++;
    for (size_t q = 1; q < P + 2; q++) cn[q] += cn[q - 1];
    for (size_t k = 0; k < m; k++) { uint32_t gg = g[k]; uint32_t pos = cn[gg]++; cB[pos] = cA[k]; gb[pos] = gg; }
    size_t k = 0;
    while (k < m) {
      size_t j = k + 1; while (j < m && gb[j] == gb[k]) j++;
      size_t G = j - k;
      if (G >= 2) {
        if (G <= P_.GMAX) rbi(cB + k, G);
        else { msort_groups++; shuffle(cB + k, G); msort(cB + k, cA + k, G); }
      }
      k = j;
    }
    // move-in: backward interleave into x[0 .. P+m)
    ptrdiff_t i = (ptrdiff_t)P - 1, kk = (ptrdiff_t)m - 1, w = (ptrdiff_t)(P + m) - 1;
    while (kk >= 0) {
      ptrdiff_t gg = gb[kk];
      if (i >= gg) { size_t c = (size_t)(i - gg + 1); std::memmove((void*)(x + w - c + 1), (const void*)(x + gg), c * sizeof(Item)); w -= c; i = gg - 1; }
      x[w--] = cB[kk--];
    }
  }
};


// STL-style entry points for random-access ranges.
//
// Direct mode (T trivially copyable, sizeof(T) <= 32): items are {T key; uint32 id}.
// Indirect mode (otherwise, e.g. std::string): the sorter permutes 32-bit indices and
// calls less() on the caller's own elements -- exactly the same sequence of less()
// calls as direct mode -- and the elements are moved into place only after sorting.
// Either way, if less() throws, the caller's range is left unchanged.
template <class RandomIt, class Less>
void sort(RandomIt first, RandomIt last, Less less, uint64_t seed = entropy_seed(), Params p = Params()) {
  using T = typename std::iterator_traits<RandomIt>::value_type;
  size_t n = (size_t)std::distance(first, last);
  if (n < 2) return;
  if constexpr (std::is_trivially_copyable_v<T> && std::is_default_constructible_v<T> && sizeof(T) <= 32) {
    Sorter<T, Less> s(less, seed, p);
    s.sort(first, n);
  } else {
    if (n > std::numeric_limits<uint32_t>::max()) SAYBROOK_FAIL(std::length_error, "saybrook::sort: n >= 2^32 not supported");
    auto ind = [&first, &less](uint32_t a, uint32_t b) { return less(first[a], first[b]); };
    std::vector<uint32_t> idx(n);
    std::iota(idx.begin(), idx.end(), 0u);
    Sorter<uint32_t, decltype(ind)> s(ind, seed, p);
    s.sort(idx.data(), n);
    // Apply the permutation in place by following its cycles: position i receives the element
    // that started at idx[i]; n + (#cycles) moves and one temporary.
    for (size_t i = 0; i < n; i++) {
      if (idx[i] == i) continue;
      T tmp = std::move(first[i]);
      size_t j = i;
      while (idx[j] != i) { size_t k = idx[j]; first[j] = std::move(first[k]); idx[j] = (uint32_t)j; j = k; }
      first[j] = std::move(tmp); idx[j] = (uint32_t)j;
    }
  }
}

// Pointer interface (same dispatch as saybrook::sort).
template <class T, class Less>
void saybrook_sort(T* a, size_t n, Less less, uint64_t seed = entropy_seed(), Params p = Params()) {
  saybrook::sort(a, a + n, less, seed, p);
}

template <class RandomIt>
void sort(RandomIt first, RandomIt last) {
  using T = typename std::iterator_traits<RandomIt>::value_type;
  saybrook::sort(first, last, [](const T& a, const T& b) { return a < b; });
}

}  // namespace saybrook
