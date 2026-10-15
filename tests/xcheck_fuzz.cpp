// Batch differential driver for tests/fuzz_xcheck.py (extends tests/xcheck.cpp).
//
//   xcheck_fuzz batch <cases.txt>      run every case of a batch file, one output line per case
//   xcheck_fuzz probe <name>           run one C++-only API/parameter probe (see probe())
//
// Batch file: a count, then for each case
//   id seed K N0 ALPHA NBMAX GMAX PROBE ktype mode n  key_0 .. key_{n-1}
// ktype: i = int64, d = double (strtod: accepts nan/inf), s = string (hex-encoded bytes, "x" prefix).
// mode : 0 a<b   1 a>b   2 (a>>3)<(b>>3)   3 hash-random (inconsistent)   4 |a|<|b|   5 (a mod 7)<(b mod 7)
//        6 len(a)<len(b) (strings only)
//
// Output line per case:
//   id  cmp draws transfers msort_groups hash   stl_cmp stl_hash   ind_cmp ind_hash
// where the first group comes from saybrook::Sorter (direct items), "stl" from saybrook::sort on a trivially
// copyable record (direct mode), "ind" from saybrook::sort on a non-trivially-copyable record (indirect mode).
// hash = FNV-1a over the output permutation of original indices (identity for n < 2, as in xcheck.cpp).
#include "../saybrook.hpp"
#include <cinttypes>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static uint64_t mix64(uint64_t z) {
  z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
  z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
  return z ^ (z >> 31);
}
static int64_t floormod7(int64_t a) { int64_t r = a % 7; return r < 0 ? r + 7 : r; }

static bool lessv(int64_t a, int64_t b, int mode) {
  switch (mode) {
    case 0: return a < b;
    case 1: return a > b;
    case 2: return (a >> 3) < (b >> 3);
    case 3: return (mix64((uint64_t)a * 0x9E3779B97F4A7C15ull + (uint64_t)b) >> 63) != 0;
    case 4: return (a < 0 ? -a : a) < (b < 0 ? -b : b);
    case 5: return floormod7(a) < floormod7(b);
  }
  std::fprintf(stderr, "bad int mode %d\n", mode); std::exit(3);
}
static bool lessv(double a, double b, int mode) {
  switch (mode) {
    case 0: return a < b;
    case 1: return a > b;
  }
  std::fprintf(stderr, "bad double mode %d\n", mode); std::exit(3);
}
static bool lessv(const std::string& a, const std::string& b, int mode) {
  switch (mode) {
    case 0: return a < b;
    case 1: return a > b;
    case 6: return a.size() < b.size();
  }
  std::fprintf(stderr, "bad string mode %d\n", mode); std::exit(3);
}

struct Fnv {
  uint64_t h = 1469598103934665603ull;
  void add(uint64_t i) { h ^= i; h *= 1099511628211ull; }
};
static uint64_t identity_hash(size_t n) { Fnv f; for (size_t i = 0; i < n; i++) f.add(i); return f.h; }

template <class T>
struct Rec { T key; uint32_t id; };                          // trivially copyable for T = int64/double/pointer
template <class T>
struct Big { T key; uint32_t id; std::string pad; };         // never trivially copyable -> indirect mode

// Run all three entry points on keys (given as values of type V; strings are sorted through pointers).
template <class V, class KeyOf>
static void run_case(unsigned long long id, const std::vector<V>& keys, int mode, uint64_t seed, saybrook::Params p,
                     KeyOf keyof) {
  size_t n = keys.size();
  using KT = decltype(keyof(keys[0]));
  // 1. Sorter, direct items.
  unsigned long long c1 = 0, draws = 0, transfers = 0, msg = 0, h1;
  {
    std::vector<KT> a(n);
    for (size_t i = 0; i < n; i++) a[i] = keyof(keys[i]);
    auto less = [&](const KT& x, const KT& y) { ++c1; return lessv(*x, *y, mode); };
    saybrook::Sorter<KT, decltype(less)> s(less, seed, p);
    s.sort(a.data(), n);
    draws = s.rng.draws; transfers = s.transfers; msg = s.msort_groups;
    if (n < 2) h1 = identity_hash(n);
    else {
      Fnv f; for (auto& it : s.items()) f.add(it.id); h1 = f.h;
      for (size_t i = 0; i < n; i++)
        if (a[i] != s.items()[i].key) { std::fprintf(stderr, "case %llu: write-back mismatch\n", id); std::exit(4); }
    }
  }
  // 2. saybrook::sort, direct mode (trivially copyable record).
  unsigned long long c2 = 0, h2;
  {
    static_assert(std::is_trivially_copyable_v<Rec<KT>> && sizeof(Rec<KT>) <= 32, "record must take direct mode");
    std::vector<Rec<KT>> r(n);
    for (size_t i = 0; i < n; i++) r[i] = Rec<KT>{keyof(keys[i]), (uint32_t)i};
    saybrook::sort(r.begin(), r.end(), [&](const Rec<KT>& x, const Rec<KT>& y) { ++c2; return lessv(*x.key, *y.key, mode); },
                   seed, p);
    Fnv f; for (auto& x : r) f.add(x.id); h2 = f.h;
  }
  // 3. saybrook::sort, indirect mode (non-trivially-copyable record holding the key by value).
  unsigned long long c3 = 0, h3;
  {
    std::vector<Big<V>> r(n);
    for (size_t i = 0; i < n; i++) { r[i].key = keys[i]; r[i].id = (uint32_t)i; r[i].pad = "p" + std::to_string(i); }
    saybrook::sort(r.begin(), r.end(), [&](const Big<V>& x, const Big<V>& y) { ++c3; return lessv(x.key, y.key, mode); },
                   seed, p);
    Fnv f;
    for (auto& x : r) {
      f.add(x.id);
      if (x.pad != "p" + std::to_string(x.id)) { std::fprintf(stderr, "case %llu: indirect payload corrupted\n", id); std::exit(4); }
    }
    h3 = f.h;
  }
  std::printf("%llu %llu %llu %llu %llu %llu %llu %llu %llu %llu\n", id, c1, draws, transfers, msg,
              (unsigned long long)h1, c2, (unsigned long long)h2, c3, (unsigned long long)h3);
}

static int hexval(char c) { return c <= '9' ? c - '0' : (c | 32) - 'a' + 10; }

static int batch(const char* path) {
  FILE* f = std::fopen(path, "r");
  if (!f) { std::perror(path); return 2; }
  unsigned long long ncases;
  if (std::fscanf(f, "%llu", &ncases) != 1) return 2;
  static char tok[1 << 16];
  for (unsigned long long cs = 0; cs < ncases; cs++) {
    unsigned long long id, seed, N0, ALPHA, NBMAX, GMAX, n; long K; int PROBE, mode; char kt[4];
    if (std::fscanf(f, "%llu %llu %ld %llu %llu %llu %llu %d %3s %d %llu", &id, &seed, &K, &N0, &ALPHA, &NBMAX, &GMAX, &PROBE,
                    kt, &mode, &n) != 11) { std::fprintf(stderr, "bad header in case %llu\n", cs); return 2; }
    saybrook::Params p; p.K = (int)K; p.N0 = N0; p.ALPHA = ALPHA; p.NBMAX = NBMAX; p.GMAX = GMAX; p.PROBE = PROBE != 0;
    if (kt[0] == 'i') {
      std::vector<int64_t> v(n);
      for (auto& x : v) { long long y; if (std::fscanf(f, "%lld", &y) != 1) return 2; x = y; }
      run_case(id, v, mode, seed, p, [](const int64_t& x) { return &x; });
    } else if (kt[0] == 'd') {
      std::vector<double> v(n);
      for (auto& x : v) { if (std::fscanf(f, "%65535s", tok) != 1) return 2; x = std::strtod(tok, nullptr); }
      run_case(id, v, mode, seed, p, [](const double& x) { return &x; });
    } else {
      std::vector<std::string> v(n);
      for (auto& x : v) {
        if (std::fscanf(f, "%65535s", tok) != 1 || tok[0] != 'x') return 2;
        size_t L = std::strlen(tok + 1) / 2; x.resize(L);
        for (size_t i = 0; i < L; i++) x[i] = (char)(hexval(tok[1 + 2 * i]) * 16 + hexval(tok[2 + 2 * i]));
      }
      run_case(id, v, mode, seed, p, [](const std::string& x) { return &x; });
    }
    std::fflush(stdout);
  }
  std::fclose(f);
  return 0;
}

// ---------------------------------------------------------------- C++-only probes ---
// Each prints one line "probe <name>: OK|FAIL ..." (or crashes, which the Python side records).
static std::vector<int64_t> rnd_keys(size_t n, uint64_t seed, int64_t range) {
  std::vector<int64_t> v(n); uint64_t z = seed;
  for (auto& x : v) { z += 0x9E3779B97F4A7C15ull; x = (int64_t)(mix64(z) % (uint64_t)range); }
  return v;
}

static int probe(const std::string& name) {
  if (name == "int_returning_less") {
    // [alg.sorting]/2: the comparator's result only has to be *contextually convertible* to bool.
    std::vector<int64_t> v = rnd_keys(2000, 1, 50), w = v;
    saybrook::sort(v.begin(), v.end(), [](int64_t a, int64_t b) -> int { return a < b ? 2 : 0; });
    std::stable_sort(w.begin(), w.end());
    std::printf("probe %s: %s\n", name.c_str(), v == w ? "OK" : "FAIL (output not sorted)");
    return v == w ? 0 : 1;
  }
  if (name == "nbmax_2pow17") {
    // NBMAX is documented as "a power of two"; 2^17 blocks overflow the uint16 block ids.
    size_t n = 14 * 131072 + 100;
    std::vector<int64_t> v = rnd_keys(n, 2, 1ll << 40), w = v;
    saybrook::Params p; p.ALPHA = 1; p.NBMAX = 131072; p.PROBE = false;
    saybrook::sort(v.begin(), v.end(), [](int64_t a, int64_t b) { return a < b; }, 7, p);
    std::sort(w.begin(), w.end());
    std::printf("probe %s: %s\n", name.c_str(), v == w ? "OK" : "FAIL (output not sorted)");
    return v == w ? 0 : 1;
  }
  if (name == "k17" || name == "k2" || name == "k1") {
    int K = name == "k17" ? 17 : name == "k2" ? 2 : 1;
    std::vector<int64_t> v = rnd_keys(300, 3, 1000), w = v;
    saybrook::Params p; p.K = K; p.N0 = 4;
    try {
      saybrook::sort(v.begin(), v.end(), [](int64_t a, int64_t b) { return a < b; }, 7, p);
    } catch (const std::exception& e) { std::printf("probe %s: OK (rejected: %s)\n", name.c_str(), e.what()); return 0; }
    std::sort(w.begin(), w.end());
    std::printf("probe %s: FAIL (K=%d accepted without validation; output %s)\n", name.c_str(), K, v == w ? "sorted" : "NOT sorted");
    return 1;
  }
  if (name == "alpha0") {
    std::vector<int64_t> v = rnd_keys(200, 4, 1000), w = v;
    saybrook::Params p; p.ALPHA = 0; p.NBMAX = 64; p.N0 = 13; p.PROBE = false;
    saybrook::sort(v.begin(), v.end(), [](int64_t a, int64_t b) { return a < b; }, 7, p);
    std::sort(w.begin(), w.end());
    std::printf("probe %s: %s\n", name.c_str(), v == w ? "OK" : "FAIL (output not sorted)");
    return v == w ? 0 : 1;
  }
  std::printf("probe %s: unknown\n", name.c_str());
  return 2;
}

int main(int argc, char** argv) {
  if (argc >= 3 && std::strcmp(argv[1], "batch") == 0) return batch(argv[2]);
  if (argc >= 3 && std::strcmp(argv[1], "probe") == 0) return probe(argv[2]);
  std::fprintf(stderr, "usage: %s batch <file> | probe <name>\n", argv[0]);
  return 2;
}
