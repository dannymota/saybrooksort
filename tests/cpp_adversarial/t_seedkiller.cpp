// Seed-aware adversarial input. The top-level college labels depend only on (n, seed, K):
// the probe draws nothing and the deal happens before any other comparison. With the fixed
// default seed (2026) anyone can recompute them and build an input in which every admission
// cohort lands in a single gap ("oversize groups", spec: probability <= 2.6e-15 n), pushing
// the comparison count far above the input-invariant law. Checks: output still correct, and
// still within the Theorem W bound; reports the blow-up.
#include "common.hpp"

using namespace tst;

static std::vector<uint8_t> top_labels(size_t n, uint64_t seed, int K) {  // replica of Sorter::deal
  saybrook::Rng rng(seed);
  size_t q = n / K, r = n % K, t[16], N[16] = {0};
  for (int c = 0; c < K; c++) t[c] = q + ((size_t)c >= K - r ? 1 : 0);
  std::vector<uint8_t> L(n);
  size_t i = 0;
  while (i < n) {
    uint64_t x = rng.next64();
    for (int k = 0; k < 16; k++) { unsigned v = (unsigned)((x >> (4 * k)) & 15); if (v < (unsigned)K) { L[i++] = (uint8_t)v; N[v]++; if (i == n) break; } }
  }
  size_t excess = 0; for (int c = 0; c < K; c++) excess += N[c] > t[c] ? N[c] - t[c] : 0;
  int d = 0;
  while (excess > 0) {
    size_t p = rng.bounded(n); unsigned c = L[p];
    if (N[c] > t[c]) { while (N[d] >= t[d]) d++; L[p] = (uint8_t)d; N[c]--; N[d]++; excess--; }
  }
  return L;
}

struct Res { uint64_t cmp, msort_groups; bool ok; };

static Res run(const std::vector<int64_t>& keys, uint64_t seed) {
  uint64_t c = 0;
  auto less = [&c](int64_t a, int64_t b) { ++c; return a < b; };
  saybrook::Sorter<int64_t, decltype(less)> s(less, seed, saybrook::Params());
  std::vector<int64_t> v = keys, ref = keys;
  s.sort(v.data(), v.size());
  std::sort(ref.begin(), ref.end());
  return {c, s.msort_groups, v == ref};
}

int main() {
  const uint64_t SEED = 2026;  // saybrook::sort's default seed
  const int K = 14;
  for (size_t n : {100000, 1000000, 4000000}) {
    auto L = top_labels(n, SEED, K);
    std::mt19937_64 r(n);
    std::vector<int64_t> killer(n);
    // Saybrook + Branford on top; college c >= 2 in a band below college c-1: each cohort falls
    // entirely into block 0, gap 0 of the current list.
    for (size_t i = 0; i < n; i++)
      killer[i] = (L[i] <= 1 ? (int64_t)K * 1000000000000LL : (int64_t)(K - L[i]) * 1000000000000LL) + (int64_t)(r() % 1000000000000ULL);
    std::vector<int64_t> rnd = inputs::random_perm(n, 1);
    Res a = run(rnd, SEED), b = run(killer, SEED), c = run(killer, SEED + 1);
    double lf = std::lgamma((double)n + 1) / std::log(2.0);
    std::printf("n=%zu  random input/seed 2026: C/n=%.3f msort_groups=%llu | killer/seed 2026: C/n=%.3f msort_groups=%llu (%.2fx) | killer/seed 2027: C/n=%.3f msort_groups=%llu | W bound/n=%.1f  log2(n!)/n=%.3f\n",
                n, (double)a.cmp / n, (unsigned long long)a.msort_groups, (double)b.cmp / n, (unsigned long long)b.msort_groups,
                (double)b.cmp / a.cmp, (double)c.cmp / n, (unsigned long long)c.msort_groups, bound_W(n) / n, lf / n);
    TCHECK(a.ok && b.ok && c.ok, "seedkiller: wrong output n=%zu", n);
    TCHECK((double)b.cmp <= bound_W(n), "seedkiller: Theorem W bound exceeded n=%zu", n);
  }
  return finish("t_seedkiller");
}
