// Shared helpers for the adversarial C++ test suite of saybrook.hpp.
#pragma once
#include "../../saybrook.hpp"
#include "../../bench/inputs.hpp"

#include <algorithm>
#include <cinttypes>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <numeric>
#include <random>
#include <string>
#include <utility>
#include <vector>

namespace tst {

inline long g_fail = 0, g_checks = 0;
inline int g_max_report = 25;

inline void fail(const char* fmt, ...) {
  ++g_fail;
  if (g_fail <= g_max_report) {
    va_list ap; va_start(ap, fmt);
    std::fprintf(stderr, "FAIL: "); std::vfprintf(stderr, fmt, ap); std::fprintf(stderr, "\n");
    va_end(ap);
  }
}
#define TCHECK(cond, ...) do { ++::tst::g_checks; if (!(cond)) ::tst::fail(__VA_ARGS__); } while (0)

inline int finish(const char* name) {
  std::printf("[%s] checks=%ld failures=%ld -> %s\n", name, g_checks, g_fail, g_fail ? "FAIL" : "PASS");
  return g_fail ? 1 : 0;
}

// Theorem W bound (spec): C(n) <= 2 n log2 n + 17 n for every input/seed/comparator.
inline double bound_W(size_t n) { return n < 2 ? 0.0 : 2.0 * n * std::log2((double)n) + 17.0 * n; }

// Record used for stability checks: sorted by key only; pos = original index.
struct Rec { int64_t key; uint32_t pos; uint32_t chk; };  // 16 bytes, trivially copyable -> direct mode
static_assert(std::is_trivially_copyable_v<Rec> && sizeof(Rec) <= 32, "Rec must use direct mode");

// Big record: forces indirect mode (sizeof > 32).
struct BigRec { int64_t key; uint32_t pos; uint32_t chk; char pad[40]; };
static_assert(sizeof(BigRec) > 32, "BigRec must use indirect mode");

inline uint32_t chk_of(int64_t key, uint32_t pos) {
  uint64_t h = (uint64_t)key * 0x9E3779B97F4A7C15ull ^ ((uint64_t)pos * 0xC2B2AE3D27D4EB4Full);
  h ^= h >> 29; return (uint32_t)h;
}

inline std::vector<Rec> make_recs(const std::vector<int64_t>& keys) {
  std::vector<Rec> v(keys.size());
  for (size_t i = 0; i < keys.size(); i++) v[i] = Rec{keys[i], (uint32_t)i, chk_of(keys[i], (uint32_t)i)};
  return v;
}

// Validating comparator: every argument must be a genuine input element (no garbage,
// no stale/uninitialized memory), never the same element twice in one call, and the
// call count is recorded.
struct Guard {
  const std::vector<Rec>* orig = nullptr;
  uint64_t calls = 0, bad_args = 0, self_calls = 0;
  void reset(const std::vector<Rec>* o) { orig = o; calls = bad_args = self_calls = 0; }
  bool valid(int64_t key, uint32_t pos, uint32_t chk) const {
    return pos < orig->size() && (*orig)[pos].key == key && chk == chk_of(key, pos);
  }
};

inline std::vector<Rec> stable_ref(std::vector<Rec> v) {
  std::stable_sort(v.begin(), v.end(), [](const Rec& a, const Rec& b) { return a.key < b.key; });
  return v;
}

inline bool same_recs(const std::vector<Rec>& a, const std::vector<Rec>& b, size_t* where = nullptr) {
  if (a.size() != b.size()) { if (where) *where = (size_t)-1; return false; }
  for (size_t i = 0; i < a.size(); i++)
    if (a[i].key != b[i].key || a[i].pos != b[i].pos || a[i].chk != b[i].chk) { if (where) *where = i; return false; }
  return true;
}

// Output must be a permutation of the input (each original pos exactly once, intact payload).
inline bool is_perm_of(const std::vector<Rec>& out, const std::vector<Rec>& orig) {
  if (out.size() != orig.size()) return false;
  std::vector<char> seen(orig.size(), 0);
  for (auto& r : out) {
    if (r.pos >= orig.size() || seen[r.pos]) return false;
    if (orig[r.pos].key != r.key || orig[r.pos].chk != r.chk) return false;
    seen[r.pos] = 1;
  }
  return true;
}

// ---------------------------------------------------------------- inputs ---
using Gen = std::function<std::vector<int64_t>(size_t, uint64_t)>;

inline std::vector<std::pair<std::string, Gen>> all_families() {
  auto fams = inputs::families();
  std::vector<std::pair<std::string, Gen>> v;
  // NOTE: bench/inputs.hpp generators nearly_sorted (r() % n) and sorted_tail (n - k underflow)
  // have UB at n == 0, so n == 0 is handled here.
  for (auto& f : fams) { auto g = f.second; v.push_back({f.first, [g](size_t n, uint64_t s) { return n == 0 ? std::vector<int64_t>() : g(n, s); }}); }
  v.push_back({"dup2", [](size_t n, uint64_t s) { std::mt19937_64 r(s); std::vector<int64_t> a(n); for (auto& x : a) x = (int64_t)(r() & 1); return a; }});
  v.push_back({"bands14", [](size_t n, uint64_t) { std::vector<int64_t> a(n); for (size_t i = 0; i < n; i++) a[i] = (int64_t)(13 - (i % 14)) * (int64_t)n + (int64_t)i; return a; }});
  v.push_back({"wide_random", [](size_t n, uint64_t s) { std::mt19937_64 r(s); std::vector<int64_t> a(n); for (auto& x : a) x = (int64_t)r(); return a; }});
  v.push_back({"extremes", [](size_t n, uint64_t s) { std::mt19937_64 r(s); std::vector<int64_t> a(n); const int64_t ex[] = {INT64_MIN, INT64_MAX, 0, -1, 1, INT64_MIN + 1, INT64_MAX - 1}; for (auto& x : a) x = ex[r() % 7]; return a; }});
  v.push_back({"sorted_last_out", [](size_t n, uint64_t) { std::vector<int64_t> a(n); for (size_t i = 0; i < n; i++) a[i] = (int64_t)i + 1; if (n) a[n - 1] = 0; return a; }});
  v.push_back({"desc_one_eq", [](size_t n, uint64_t) { std::vector<int64_t> a(n); for (size_t i = 0; i < n; i++) a[i] = (int64_t)(n - i); if (n >= 2) a[n - 1] = a[n - 2]; return a; }});
  v.push_back({"desc_then_up", [](size_t n, uint64_t) { std::vector<int64_t> a(n); for (size_t i = 0; i < n; i++) a[i] = (int64_t)(n - i); if (n >= 2) a[n - 1] = (int64_t)n + 5; return a; }});
  v.push_back({"one_distinct", [](size_t n, uint64_t s) { std::vector<int64_t> a(n, 3); if (n) a[s % n] = 1; return a; }});
  v.push_back({"zigzag", [](size_t n, uint64_t) { std::vector<int64_t> a(n); for (size_t i = 0; i < n; i++) a[i] = (i & 1) ? (int64_t)(n - i) : (int64_t)i; return a; }});
  v.push_back({"mod_k", [](size_t n, uint64_t s) { std::vector<int64_t> a(n); size_t k = 3 + s % 14; for (size_t i = 0; i < n; i++) a[i] = (int64_t)(i % k); return a; }});
  return v;
}

// --------------------------------------------------------------- driver ---
// Sorts Rec records with saybrook::sort (direct mode) using a validating comparator and
// checks: equals std::stable_sort, every comparator argument is a genuine element,
// no self-comparisons, comparison count <= Theorem W bound.
struct RunResult { uint64_t calls; bool ok; };

inline RunResult check_direct(const std::vector<int64_t>& keys, uint64_t seed, const saybrook::Params& p, const char* tag) {
  std::vector<Rec> orig = make_recs(keys);
  std::vector<Rec> v = orig;
  Guard G; G.reset(&orig);
  auto less = [&G](const Rec& a, const Rec& b) {
    ++G.calls;
    if (!G.valid(a.key, a.pos, a.chk) || !G.valid(b.key, b.pos, b.chk)) ++G.bad_args;
    if (a.pos == b.pos) ++G.self_calls;
    return a.key < b.key;
  };
  saybrook::sort(v.begin(), v.end(), less, seed, p);
  auto ref = stable_ref(orig);
  size_t where = 0;
  bool ok = true;
  if (!same_recs(v, ref, &where)) {
    ok = false;
    fail("%s: output != stable_sort (n=%zu seed=%" PRIu64 " K=%d N0=%zu ALPHA=%zu NBMAX=%zu GMAX=%zu PROBE=%d) first diff at %zu",
         tag, keys.size(), seed, p.K, p.N0, p.ALPHA, p.NBMAX, p.GMAX, (int)p.PROBE, where);
  }
  ++g_checks;
  if (G.bad_args) { ok = false; fail("%s: comparator received %" PRIu64 " invalid args (n=%zu seed=%" PRIu64 ")", tag, G.bad_args, keys.size(), seed); }
  if (G.self_calls) { ok = false; fail("%s: comparator called with the same element %" PRIu64 " times (n=%zu)", tag, G.self_calls, keys.size()); }
  if ((double)G.calls > bound_W(keys.size()) + 1e-9 && keys.size() >= 2) {
    ok = false; fail("%s: %" PRIu64 " comparisons > 2n log2 n + 17n = %.0f (n=%zu)", tag, G.calls, bound_W(keys.size()), keys.size());
  }
  return {G.calls, ok};
}

// Params outside the documented ranges (K 3..16, ALPHA >= 1, NBMAX power of two >= 1).
inline bool params_documented_invalid(const saybrook::Params& p) {
  return p.K < 3 || p.K > 16 || p.ALPHA < 1 || p.NBMAX < 1;
}

// Like check_direct, but a std::invalid_argument is accepted for parameters outside the
// documented ranges, provided the caller's range is left untouched. Valid params must sort.
inline void check_direct_or_reject(const std::vector<int64_t>& keys, uint64_t seed, const saybrook::Params& p, const char* tag) {
  try {
    check_direct(keys, seed, p, tag);
  } catch (const std::invalid_argument& e) {
    ++g_checks;
    if (!params_documented_invalid(p))
      fail("%s: valid params rejected (%s) K=%d N0=%zu ALPHA=%zu NBMAX=%zu GMAX=%zu", tag, e.what(), p.K, p.N0, p.ALPHA, p.NBMAX, p.GMAX);
    // range-unchanged check
    std::vector<Rec> orig = make_recs(keys), v = orig;
    try { saybrook::sort(v.begin(), v.end(), [](const Rec& a, const Rec& b) { return a.key < b.key; }, seed, p); } catch (const std::invalid_argument&) {}
    ++g_checks;
    if (!same_recs(v, orig)) fail("%s: range modified by a rejected call", tag);
  }
}

inline saybrook::Params mkp(int K, size_t N0, size_t ALPHA, size_t NBMAX, size_t GMAX, bool PROBE) {
  saybrook::Params p; p.K = K; p.N0 = N0; p.ALPHA = ALPHA; p.NBMAX = NBMAX; p.GMAX = GMAX; p.PROBE = PROBE; return p;
}

}  // namespace tst
