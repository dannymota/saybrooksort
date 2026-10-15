// Differential tests: saybrook::sort vs std::stable_sort on {key, original index} records.
// Every comparator argument is validated (genuine element, never compared with itself) and
// the comparison count is checked against the Theorem W bound.
//
//   t_diff [quick|full]
#include "common.hpp"
#include <set>

using namespace tst;

static bool g_full = false;

static void sizes_0_to_2000() {
  auto fams = all_families();
  std::vector<std::pair<const char*, saybrook::Params>> cfgs = {
      {"default", saybrook::Params()},
      {"tiny-K3", mkp(3, 2, 1, 4, 2, true)},
      {"K14-alpha1-nb4096", mkp(14, 13, 1, 4096, 32, true)},
      {"K14-alpha4-nb64-noprobe", mkp(14, 13, 4, 64, 3, false)},
  };
  const size_t NMAX = 2000;
  for (size_t ci = 0; ci < cfgs.size(); ci++) {
    for (size_t fi = 0; fi < fams.size(); fi++) {
      // default config: every n for every family; others: every n for a rotating subset unless full
      size_t step = (ci == 0 || g_full) ? 1 : 3;
      for (size_t n = (fi + ci) % step; n <= NMAX; n += step) {
        auto keys = fams[fi].second(n, n * 31 + fi);
        check_direct(keys, 1000003ull * n + ci, cfgs[ci].second, (std::string("n0..2000/") + cfgs[ci].first + "/" + fams[fi].first).c_str());
      }
    }
  }
}

static void special_sizes() {
  auto fams = all_families();
  std::set<size_t> sizes;
  for (int e = 1; e <= (g_full ? 18 : 16); e++) { size_t p = size_t(1) << e; sizes.insert(p - 1); sizes.insert(p); sizes.insert(p + 1); }
  for (size_t N0 : {13, 14, 15, 31, 32, 33, 64, 100}) for (int d = -2; d <= 2; d++) sizes.insert(N0 + d);
  for (int K = 3; K <= 16; K++) for (size_t m : {1, 2, 3, 13, 14, 15, 32, 33, 100, 511, 512, 513}) for (int d = -1; d <= 1; d++) sizes.insert(K * m + d);
  // default-param block-count transitions: nb doubles when (s+1) >= 512 nb, s = floor(n/14)
  for (size_t nb = 1; nb <= (g_full ? 64u : 16u); nb *= 2) {
    size_t s = 512 * nb - 1;
    for (int d = -15; d <= 15; d += 3) sizes.insert(14 * s + d);
  }
  sizes.erase((size_t)-1);
  int cnt = 0;
  for (size_t n : sizes) {
    for (size_t fi = 0; fi < fams.size(); fi++) {
      if (!g_full && n > 20000 && fi % 3 != n % 3) continue;
      auto keys = fams[fi].second(n, 7 + n + fi);
      check_direct(keys, 99 + n, saybrook::Params(), (std::string("special/") + fams[fi].first).c_str());
      // K-matched parameters
      for (int K : {3, 7, 14, 16}) {
        if (!g_full && (n > 5000 || (fi % 4 != (size_t)K % 4))) continue;
        check_direct(keys, 5 + K, mkp(K, K - 1, 1, 16, 4, (n & 1) != 0), (std::string("special-K/") + fams[fi].first).c_str());
      }
      ++cnt;
    }
  }
  std::printf("  special sizes: %zu sizes, %d (size,family) pairs\n", sizes.size(), cnt);
}

static void params_sweep() {
  std::mt19937_64 r(12345);
  auto fams = all_families();
  const size_t N0s[] = {0, 1, 2, 3, 13, 14, 32, 100, 400};
  const size_t ALPHAs[] = {1, 2, 3, 16, 256, 100000};
  const size_t NBMAXs[] = {0, 1, 2, 3, 4, 8, 64, 4096, 65536};
  const size_t GMAXs[] = {0, 1, 2, 3, 4, 8, 16, 32, 64, 1000};
  long cases = 0;
  for (int K = 3; K <= 16; K++)
    for (size_t N0 : N0s)
      for (size_t ALPHA : ALPHAs)
        for (size_t NBMAX : NBMAXs)
          for (size_t GMAX : GMAXs) {
            int reps = g_full ? 2 : 1;
            for (int rep = 0; rep < reps; rep++) {
              if (!g_full && (r() % 3) != 0) continue;
              size_t n = r() % 1500;
              if (r() % 10 == 0) n = r() % 12000;
              auto& f = fams[r() % fams.size()];
              auto keys = f.second(n, r());
              check_direct_or_reject(keys, r(), mkp(K, N0, ALPHA, NBMAX, GMAX, (r() & 1) != 0), (std::string("params/") + f.first).c_str());
              ++cases;
            }
          }
  std::printf("  params sweep: %ld cases\n", cases);
}

static void many_seeds() {
  auto fams = all_families();
  int S = g_full ? 200 : 40;
  for (size_t n : {33, 449, 3001, 9000}) {
    for (size_t fi = 0; fi < fams.size(); fi++) {
      auto keys = fams[fi].second(n, fi);
      for (int s = 0; s < S; s++) {
        uint64_t seed = (uint64_t)s * 0x9E3779B97F4A7C15ull ^ (s & 1 ? ~0ull : 0ull);
        check_direct(keys, seed, s % 2 ? saybrook::Params() : mkp(14, 13, 2, 4096, 2, false), (std::string("seeds/") + fams[fi].first).c_str());
      }
    }
  }
  // special seeds
  for (uint64_t seed : {0ull, 1ull, ~0ull, 0x8000000000000000ull, 0x9E3779B97F4A7C15ull, 0x61C8864680B583EBull}) {
    for (size_t n : {2, 3, 15, 100, 5000}) {
      auto keys = inputs::random_perm(n, seed);
      check_direct(keys, seed, saybrook::Params(), "seeds/special");
    }
  }
}

// all permutations (n <= 8), all words over {0,1,2} (n <= 10), all binary words (n=14..18)
static void exhaustive() {
  std::vector<std::pair<const char*, saybrook::Params>> cfgs = {
      {"K3", mkp(3, 2, 1, 4, 2, true)}, {"K3-noprobe", mkp(3, 2, 1, 4, 2, false)},
      {"K4-gmax1", mkp(4, 3, 1, 2, 1, false)}, {"K14", mkp(14, 13, 1, 8, 2, false)},
      {"K5-nbmax2", mkp(5, 4, 1, 2, 0, false)},
  };
  long cases = 0;
  for (auto& c : cfgs) {
    for (size_t n = 0; n <= 8; n++) {
      std::vector<int64_t> p(n); std::iota(p.begin(), p.end(), 0);
      do { for (uint64_t seed : {1ull, 2ull}) { check_direct(p, seed, c.second, c.first); ++cases; } } while (std::next_permutation(p.begin(), p.end()));
    }
    for (size_t n = 0; n <= (g_full ? 11u : 9u); n++) {
      size_t total = 1; for (size_t i = 0; i < n; i++) total *= 3;
      for (size_t w = 0; w < total; w++) {
        std::vector<int64_t> k(n); size_t x = w; for (size_t i = 0; i < n; i++) { k[i] = (int64_t)(x % 3); x /= 3; }
        check_direct(k, n + w, c.second, c.first); ++cases;
      }
    }
  }
  auto c14 = mkp(14, 13, 1, 8, 2, false);
  for (size_t n = 14; n <= (g_full ? 20u : 17u); n++) {
    for (size_t w = 0; w < (size_t(1) << n); w++) {
      std::vector<int64_t> k(n); for (size_t i = 0; i < n; i++) k[i] = (int64_t)((w >> i) & 1);
      check_direct(k, w, c14, "K14-binary"); ++cases;
    }
  }
  std::printf("  exhaustive: %ld cases\n", cases);
}

int main(int argc, char** argv) {
  g_full = argc > 1 && std::strcmp(argv[1], "full") == 0;
  std::printf("t_diff (%s)\n", g_full ? "full" : "quick");
  sizes_0_to_2000(); std::printf("  sizes 0..2000 done (failures so far %ld)\n", g_fail);
  special_sizes();   std::printf("  special sizes done (failures so far %ld)\n", g_fail);
  params_sweep();    std::printf("  params sweep done (failures so far %ld)\n", g_fail);
  many_seeds();      std::printf("  many seeds done (failures so far %ld)\n", g_fail);
  exhaustive();      std::printf("  exhaustive done (failures so far %ld)\n", g_fail);
  return finish("t_diff");
}
