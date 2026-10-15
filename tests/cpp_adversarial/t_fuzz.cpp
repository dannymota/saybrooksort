// Combined random fuzzer: random size (log-uniform), input family, valid Params, element
// type / mode (direct Rec, indirect BigRec, deque<Rec>, std::string), comparator behaviour
// (consistent, inconsistent, throwing at a random call). Checks the matching contract:
//   consistent   -> equals std::stable_sort
//   inconsistent -> permutation of the input, within the Theorem W bound
//   throwing     -> exception propagates, range unchanged
//   t_fuzz [iterations] [seed]
#include "common.hpp"
#include <deque>

using namespace tst;

struct Thrown {};

static saybrook::Params random_params(std::mt19937_64& r) {
  if (r() % 3 == 0) return saybrook::Params();
  int K = 3 + (int)(r() % 14);
  const size_t N0s[] = {0, 1, 2, (size_t)K - 1, (size_t)K, 13, 32, 64, 200};
  const size_t ALPHAs[] = {1, 1, 2, 3, 8, 16, 64, 256};
  const size_t NBMAXs[] = {1, 2, 3, 4, 8, 16, 64, 1024, 4096, 65536};
  const size_t GMAXs[] = {0, 1, 2, 3, 4, 8, 16, 32, 64, 1000};
  return mkp(K, N0s[r() % 9], ALPHAs[r() % 8], NBMAXs[r() % 10], GMAXs[r() % 10], (r() & 1) != 0);
}

template <class C, class Get>
static bool range_equals(const C& c, const std::vector<Rec>& v, Get get) {
  if ((size_t)c.size() != v.size()) return false;
  size_t i = 0;
  for (auto& x : c) { Rec y = get(x); if (y.key != v[i].key || y.pos != v[i].pos || y.chk != v[i].chk) return false; ++i; }
  return true;
}

int main(int argc, char** argv) {
  long iters = argc > 1 ? std::atol(argv[1]) : 20000;
  uint64_t seed0 = argc > 2 ? std::strtoull(argv[2], nullptr, 10) : 1;
  std::mt19937_64 r(seed0);
  auto fams = all_families();
  long n_cons = 0, n_incons = 0, n_throw = 0;
  for (long it = 0; it < iters; it++) {
    double lg = (double)(r() % 1000) / 1000.0 * std::log(50000.0);
    size_t n = (size_t)std::exp(lg) - 1 + (r() % 3);
    auto& fam = fams[r() % fams.size()];
    std::vector<int64_t> keys = fam.second(n, r());
    std::vector<Rec> orig = make_recs(keys);
    saybrook::Params p = random_params(r);
    uint64_t seed = r();
    int mode = (int)(r() % 4);        // 0 direct vector<Rec>, 1 indirect vector<BigRec>, 2 deque<Rec>, 3 vector<string>
    int behaviour = (int)(r() % 3);   // 0 consistent, 1 inconsistent, 2 throwing
    uint64_t calls = 0, throw_at = 1 + r() % (std::max<size_t>(n, 2) * 20);
    std::mt19937_64 cr(r());
    auto decide = [&](int64_t ak, uint32_t ap, int64_t bk, uint32_t bp) -> bool {
      ++calls;
      if (behaviour == 2 && calls == throw_at) throw Thrown{};
      if (behaviour == 1) {
        switch (ap % 3) { case 0: return (cr() & 1) != 0; case 1: return ak <= bk; default: return ((uint64_t)bk - (uint64_t)ak) % 3 == 1; }
      }
      (void)ap; (void)bp;
      return ak < bk;
    };
    std::vector<Rec> out; bool threw = false;
    try {
      if (mode == 0) {
        std::vector<Rec> v = orig;
        try { saybrook::sort(v.begin(), v.end(), [&](const Rec& a, const Rec& b) { return decide(a.key, a.pos, b.key, b.pos); }, seed, p); }
        catch (const Thrown&) { threw = true; TCHECK(same_recs(v, orig), "fuzz it=%ld: direct range modified after throw", it); }
        out = v;
      } else if (mode == 1) {
        std::vector<BigRec> v(n);
        for (size_t i = 0; i < n; i++) { v[i].key = orig[i].key; v[i].pos = orig[i].pos; v[i].chk = orig[i].chk; std::memset(v[i].pad, (int)(i & 0x7f), sizeof v[i].pad); }
        try { saybrook::sort(v.begin(), v.end(), [&](const BigRec& a, const BigRec& b) { return decide(a.key, a.pos, b.key, b.pos); }, seed, p); }
        catch (const Thrown&) { threw = true; }
        out.resize(n);
        for (size_t i = 0; i < n; i++) {
          out[i] = Rec{v[i].key, v[i].pos, v[i].chk};
          bool pad_ok = true; for (char c : v[i].pad) pad_ok &= c == (char)(v[i].pos & 0x7f);
          TCHECK(pad_ok, "fuzz it=%ld: BigRec payload corrupted", it);
        }
        if (threw) TCHECK(same_recs(out, orig), "fuzz it=%ld: indirect range modified after throw", it);
      } else if (mode == 2) {
        std::deque<Rec> d(orig.begin(), orig.end());
        try { saybrook::sort(d.begin(), d.end(), [&](const Rec& a, const Rec& b) { return decide(a.key, a.pos, b.key, b.pos); }, seed, p); }
        catch (const Thrown&) { threw = true; }
        out.assign(d.begin(), d.end());
        if (threw) TCHECK(same_recs(out, orig), "fuzz it=%ld: deque range modified after throw", it);
      } else {
        // strings encode (key, pos); compare on the key prefix only
        std::vector<std::string> v(n);
        char buf[64];
        for (size_t i = 0; i < n; i++) { std::snprintf(buf, sizeof buf, "%020lld|%010u|%u|", (long long)orig[i].key, orig[i].pos, orig[i].chk); v[i] = std::string(buf) + std::string(orig[i].pos % 50, 'x'); }
        auto parse = [&](const std::string& s) { return Rec{std::atoll(s.c_str()), (uint32_t)std::strtoul(s.c_str() + 21, nullptr, 10), (uint32_t)std::strtoul(s.c_str() + 32, nullptr, 10)}; };
        auto keyless = [&](const std::string& a, const std::string& b) { Rec x = parse(a), y = parse(b); return decide(x.key, x.pos, y.key, y.pos); };
        try { saybrook::sort(v.begin(), v.end(), keyless, seed, p); }
        catch (const Thrown&) { threw = true; }
        out.resize(n);
        for (size_t i = 0; i < n; i++) out[i] = parse(v[i]);
        if (threw) TCHECK(same_recs(out, orig), "fuzz it=%ld: string range modified after throw", it);
      }
    } catch (const std::exception& e) {
      fail("fuzz it=%ld: unexpected exception %s", it, e.what());
      continue;
    }
    if (behaviour == 2 && !threw) behaviour = 0;  // throw point beyond the actual number of calls
    if (threw) { ++n_throw; continue; }
    if (behaviour == 0) {
      ++n_cons;
      TCHECK(same_recs(out, stable_ref(orig)), "fuzz it=%ld: mismatch vs stable_sort (mode %d n=%zu fam=%s K=%d N0=%zu ALPHA=%zu NBMAX=%zu GMAX=%zu PROBE=%d)",
             it, mode, n, fam.first.c_str(), p.K, p.N0, p.ALPHA, p.NBMAX, p.GMAX, (int)p.PROBE);
    } else {
      ++n_incons;
      TCHECK(is_perm_of(out, orig), "fuzz it=%ld: not a permutation (mode %d n=%zu)", it, mode, n);
    }
    TCHECK(n < 2 || (double)calls <= bound_W(n), "fuzz it=%ld: %" PRIu64 " comparisons above W bound (n=%zu)", it, calls, n);
  }
  std::printf("  fuzz: %ld consistent, %ld inconsistent, %ld throwing\n", n_cons, n_incons, n_throw);
  return finish("t_fuzz");
}
