// Inconsistent / invalid comparators: must terminate, output a permutation of the input,
// never hand the comparator a non-element, and stay within the Theorem W comparison bound
// (2 n log2 n + 17 n). Runs under ASan/UBSan, so any UB aborts the run.
#include "common.hpp"
#include <deque>

using namespace tst;

struct Ctx { std::mt19937_64 rng{1}; uint64_t t = 0; };

using Cmp = bool (*)(Ctx&, const Rec&, const Rec&);

static uint64_t mix(uint64_t x) { x ^= x >> 33; x *= 0xff51afd7ed558ccdull; x ^= x >> 33; x *= 0xc4ceb9fe1a85ec53ull; x ^= x >> 33; return x; }

static const std::vector<std::pair<const char*, Cmp>>& comparators() {
  static const std::vector<std::pair<const char*, Cmp>> v = {
      {"random_bits", [](Ctx& c, const Rec&, const Rec&) { return (c.rng() & 1) != 0; }},
      {"always_true", [](Ctx&, const Rec&, const Rec&) { return true; }},
      {"always_false", [](Ctx&, const Rec&, const Rec&) { return false; }},
      {"less_equal", [](Ctx&, const Rec& a, const Rec& b) { return a.key <= b.key; }},
      {"rps_nontransitive", [](Ctx&, const Rec& a, const Rec& b) { return ((uint64_t)b.key - (uint64_t)a.key) % 3 == 1; }},
      {"hash_tournament", [](Ctx&, const Rec& a, const Rec& b) { return (mix((uint64_t)a.pos * 1000003u + b.pos) & 1) != 0; }},
      {"antisym_hash", [](Ctx&, const Rec& a, const Rec& b) { uint64_t lo = std::min(a.pos, b.pos), hi = std::max(a.pos, b.pos); bool w = mix(lo * 7919u + hi) & 1; return a.pos < b.pos ? w : !w; }},
      {"time_flip", [](Ctx& c, const Rec& a, const Rec& b) { ++c.t; return ((c.t / 97) & 1) ? a.key < b.key : b.key < a.key; }},
      {"pos_first_arg_older", [](Ctx&, const Rec& a, const Rec& b) { return a.pos > b.pos; }},  // consistent but "reverse stable"
      {"mostly_true", [](Ctx& c, const Rec&, const Rec&) { return (c.rng() % 16) != 0; }},
      {"mostly_false", [](Ctx& c, const Rec&, const Rec&) { return (c.rng() % 16) == 0; }},
      {"noisy_less", [](Ctx& c, const Rec& a, const Rec& b) { return (c.rng() % 50 == 0) ? !(a.key < b.key) : a.key < b.key; }},
      {"nan_like", [](Ctx&, const Rec& a, const Rec& b) { if (a.key % 5 == 0 || b.key % 5 == 0) return false; return a.key < b.key; }},
      {"mod_cycle", [](Ctx&, const Rec& a, const Rec& b) { return ((uint64_t)a.key + 1) % 7 == (uint64_t)b.key % 7; }},
  };
  return v;
}

static void run_one(const std::vector<int64_t>& keys, Cmp cmp, const char* name, uint64_t seed, const saybrook::Params& p) {
  std::vector<Rec> orig = make_recs(keys), v = orig;
  Ctx ctx; ctx.rng.seed(seed * 3 + 1);
  Guard G; G.reset(&orig);
  auto less = [&](const Rec& a, const Rec& b) {
    ++G.calls;
    if (!G.valid(a.key, a.pos, a.chk) || !G.valid(b.key, b.pos, b.chk)) ++G.bad_args;
    if (a.pos == b.pos) ++G.self_calls;
    return cmp(ctx, a, b);
  };
  saybrook::sort(v.begin(), v.end(), less, seed, p);
  TCHECK(is_perm_of(v, orig), "%s: output is not a permutation (n=%zu seed=%" PRIu64 ")", name, keys.size(), seed);
  TCHECK(G.bad_args == 0, "%s: %" PRIu64 " invalid comparator args (n=%zu)", name, G.bad_args, keys.size());
  TCHECK(G.self_calls == 0, "%s: %" PRIu64 " self-comparisons (n=%zu)", name, G.self_calls, keys.size());
  TCHECK(keys.size() < 2 || (double)G.calls <= bound_W(keys.size()),
         "%s: %" PRIu64 " comparisons > Theorem W bound %.0f (n=%zu K=%d N0=%zu ALPHA=%zu NBMAX=%zu GMAX=%zu)", name, G.calls,
         bound_W(keys.size()), keys.size(), p.K, p.N0, p.ALPHA, p.NBMAX, p.GMAX);
}

// NaN doubles through the plain operator< path (direct mode, double keys), and indirect strings
static void nan_doubles() {
  std::mt19937_64 r(2);
  for (size_t n : {2, 3, 15, 33, 500, 20000, 200000}) {
    for (int frac : {2, 10, 1000}) {
      std::vector<double> v(n);
      for (auto& x : v) x = (r() % frac == 0) ? std::nan("") : (double)(r() % 100);
      std::vector<double> o = v;
      saybrook::sort(v.begin(), v.end());
      // permutation check via bit patterns
      auto bits = [](const std::vector<double>& a) { std::vector<uint64_t> b(a.size()); for (size_t i = 0; i < a.size(); i++) std::memcpy(&b[i], &a[i], 8); std::sort(b.begin(), b.end()); return b; };
      TCHECK(bits(v) == bits(o), "NaN doubles: not a permutation (n=%zu)", n);
      // with NaNs removed, the non-NaN... no ordering guarantee; just require completion
    }
  }
  // indirect mode + inconsistent comparator
  for (size_t n : {2, 100, 5000}) {
    std::vector<std::string> s(n); for (size_t i = 0; i < n; i++) s[i] = std::to_string(i);
    auto o = s; std::mt19937_64 rr(n);
    saybrook::sort(s.begin(), s.end(), [&](const std::string&, const std::string&) { return (rr() & 1) != 0; });
    auto a = s, b = o; std::sort(a.begin(), a.end()); std::sort(b.begin(), b.end());
    TCHECK(a == b, "indirect random comparator: not a permutation (n=%zu)", n);
  }
}

int main(int argc, char** argv) {
  bool full = argc > 1 && std::strcmp(argv[1], "full") == 0;
  std::vector<saybrook::Params> cfgs = {
      saybrook::Params(), mkp(14, 13, 1, 4096, 32, true), mkp(3, 2, 1, 4, 2, false), mkp(14, 13, 1, 8, 1, false),
      mkp(16, 15, 1, 2, 64, true), mkp(5, 4, 3, 64, 0, false), mkp(14, 1000, 256, 4096, 32, false),
  };
  std::vector<size_t> sizes = {0, 1, 2, 3, 4, 13, 14, 15, 16, 31, 32, 33, 64, 100, 449, 1000, 3000, 10000};
  if (full) { sizes.push_back(100000); sizes.push_back(400000); }
  auto fams = all_families();
  long cases = 0;
  for (auto& c : comparators()) {
    for (size_t ci = 0; ci < cfgs.size(); ci++) {
      for (size_t n : sizes) {
        if (cfgs[ci].N0 >= 1000 && n > 3000) continue;  // O(n^2) base case only for small n
        for (size_t fi = 0; fi < fams.size(); fi += (full ? 1 : 5)) {
          auto keys = fams[fi].second(n, n + fi);
          run_one(keys, c.second, c.first, 31 * n + fi + ci, cfgs[ci]);
          ++cases;
        }
      }
    }
  }
  std::printf("  inconsistent comparator cases: %ld\n", cases);
  nan_doubles();
  return finish("t_inconsistent");
}
