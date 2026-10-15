// Large-n correctness (default params) and block-count saturation (NBMAX reached).
//   t_large san    -> 1e6 all families, 5e6 subset, NBMAX saturation  (for sanitizer builds)
//   t_large quick  -> 1e6 + 5e6 all families, 2e7 subset, NBMAX saturation
//   t_large full   -> quick + 2e7 all families + n = 29.4e6 (default nb reaches NBMAX = 4096)
#include "common.hpp"
#include <chrono>

using namespace tst;

static void one(const std::vector<int64_t>& keys, const saybrook::Params& p, uint64_t seed, const char* tag) {
  auto t0 = std::chrono::steady_clock::now();
  std::vector<Rec> v = make_recs(keys);
  std::vector<Rec> ref = stable_ref(v);
  uint64_t calls = 0;
  saybrook::sort(v.begin(), v.end(), [&calls](const Rec& a, const Rec& b) { ++calls; return a.key < b.key; }, seed, p);
  size_t where = 0;
  bool ok = same_recs(v, ref, &where);
  TCHECK(ok, "%s: n=%zu mismatch vs stable_sort at %zu (K=%d ALPHA=%zu NBMAX=%zu)", tag, keys.size(), where, p.K, p.ALPHA, p.NBMAX);
  TCHECK((double)calls <= bound_W(keys.size()), "%s: comparisons above Theorem W bound", tag);
  double lf = std::lgamma((double)keys.size() + 1) / std::log(2.0);
  double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
  std::printf("  %-34s n=%-9zu C/n=%8.4f (C-log2 n!)/n=%7.4f %s  [%.1fs]\n", tag, keys.size(), (double)calls / keys.size(),
              ((double)calls - lf) / keys.size(), ok ? "ok" : "FAIL", secs);
  std::fflush(stdout);
}

int main(int argc, char** argv) {
  std::string mode = argc > 1 ? argv[1] : "quick";
  auto fams = all_families();
  std::vector<size_t> all_sizes = {1000000};
  if (mode != "san") all_sizes.push_back(5000000);
  if (mode == "full") all_sizes.push_back(20000000);
  for (size_t n : all_sizes)
    for (auto& f : fams) one(f.second(n, n ^ 0x55), saybrook::Params(), 2026, f.first.c_str());
  std::vector<size_t> subset_sizes;
  if (mode == "san") subset_sizes = {5000000};
  else if (mode == "quick") subset_sizes = {20000000};
  for (size_t n : subset_sizes)
    for (const char* name : {"random", "random_dups", "few_unique", "sorted+tail", "nearly_sorted", "organ_pipe", "wide_random"})
      for (auto& f : fams) if (f.first == name) one(f.second(n, 17), saybrook::Params(), 99, (std::string("subset/") + name).c_str());
  if (mode == "full") {  // default parameters reach nb = NBMAX = 4096 at n >= 14 * (2^21 - 1)
    size_t n = 14 * ((size_t(1) << 21) - 1) + 50;
    one(inputs::random_perm(n, 5), saybrook::Params(), 1, "nb=4096 default params");
    one(inputs::random_dups(n, 6), saybrook::Params(), 2, "nb=4096 default params dups");
  }
  // NBMAX saturation at moderate n: ALPHA small so nb hits NBMAX early (top level and in recursion)
  for (size_t NBMAX : {2, 4, 4096, 8192, 65536}) {
    for (size_t ALPHA : {1, 2, 16}) {
      for (size_t n : {200000, 1000000}) {
        if (NBMAX >= 8192 && n < 1000000) continue;
        for (const char* name : {"random", "random_dups", "all_equal", "sorted+tail", "interleaved8"})
          for (auto& f : fams) if (f.first == name) {
            char tag[96]; std::snprintf(tag, sizeof tag, "sat NBMAX=%zu ALPHA=%zu %s", NBMAX, ALPHA, name);
            one(f.second(n, n + NBMAX), mkp(14, 32, ALPHA, NBMAX, 32, true), NBMAX * 7 + ALPHA, tag);
          }
      }
    }
  }
  // other K values at large n
  for (int K : {3, 4, 8, 15, 16}) {
    char tag[64]; std::snprintf(tag, sizeof tag, "K=%d random", K);
    one(inputs::random_perm(1000000, K), mkp(K, 32, 256, 4096, 32, true), K, tag);
    std::snprintf(tag, sizeof tag, "K=%d GMAX=1 ALPHA=1 dups", K);
    one(inputs::random_dups(300000, K), mkp(K, K - 1, 1, 4096, 1, false), K, tag);
  }
  return finish("t_large");
}
