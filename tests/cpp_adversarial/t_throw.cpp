// Strong exception guarantee: a comparator that throws at call #k (for every k on small
// inputs, sampled k on larger ones) must propagate the exception and leave the caller's range
// exactly as it was. Covers direct mode (vector, deque, raw pointer), indirect mode
// (std::string, big structs, deque<string>) and non-std exception types.
#include "common.hpp"
#include <deque>
#include <stdexcept>

using namespace tst;

struct Boom { uint64_t at; };

struct Big { int64_t key; uint32_t pos; char pad[44]; bool operator==(const Big& o) const { return key == o.key && pos == o.pos && std::memcmp(pad, o.pad, sizeof pad) == 0; } };

template <class C, class KeyLess>
static uint64_t count_calls(C v, KeyLess kl, uint64_t seed, const saybrook::Params& p) {
  uint64_t c = 0;
  saybrook::sort(v.begin(), v.end(), [&](const auto& a, const auto& b) { ++c; return kl(a, b); }, seed, p);
  return c;
}

// Returns number of throw points tested.
template <class C, class KeyLess>
static int throw_everywhere(const C& orig, KeyLess kl, uint64_t seed, const saybrook::Params& p, const char* what, int max_points) {
  uint64_t total = count_calls(orig, kl, seed, p);
  if (total == 0) return 0;
  std::vector<uint64_t> points;
  if ((uint64_t)max_points >= total) { for (uint64_t k = 1; k <= total; k++) points.push_back(k); }
  else {
    std::mt19937_64 r(seed ^ total);
    points = {1, 2, 3, total / 2, total - 1, total};
    while ((int)points.size() < max_points) points.push_back(1 + r() % total);
  }
  int tested = 0;
  for (uint64_t k : points) {
    if (k == 0 || k > total) continue;
    C v = orig;
    uint64_t c = 0; bool caught = false;
    try {
      saybrook::sort(v.begin(), v.end(), [&](const auto& a, const auto& b) { if (++c == k) throw Boom{k}; return kl(a, b); }, seed, p);
    } catch (const Boom& b) { caught = b.at == k; }
    TCHECK(caught, "%s: exception at call %" PRIu64 "/%" PRIu64 " not propagated", what, k, total);
    TCHECK(v.size() == orig.size() && std::equal(v.begin(), v.end(), orig.begin()), "%s: range modified after throw at call %" PRIu64 "/%" PRIu64 " (n=%zu)", what, k, total, (size_t)orig.size());
    // the range must still be sortable afterwards
    if (k == total) {
      C w = v; C ref = orig; std::stable_sort(ref.begin(), ref.end(), kl);
      saybrook::sort(w.begin(), w.end(), kl, seed + 1, p);
      TCHECK(std::equal(w.begin(), w.end(), ref.begin()), "%s: re-sort after throw failed", what);
    }
    ++tested;
  }
  return tested;
}

int main() {
  std::mt19937_64 r(11);
  long points = 0;
  std::vector<saybrook::Params> cfgs = {saybrook::Params(), mkp(3, 2, 1, 4, 2, true), mkp(14, 13, 1, 4096, 2, false), mkp(5, 4, 1, 8, 1, true)};
  for (size_t n : {2, 3, 5, 13, 14, 15, 29, 33, 64, 200, 1000, 20000}) {
    int maxp = n <= 64 ? 1000000 : (n <= 1000 ? 400 : 60);
    for (size_t ci = 0; ci < cfgs.size(); ci++) {
      const auto& p = cfgs[ci];
      // direct: int64 keys, with duplicates and sorted-ish probe-exercising inputs
      for (int shape = 0; shape < 4; shape++) {
        std::vector<int64_t> v(n);
        for (size_t i = 0; i < n; i++) v[i] = shape == 0 ? (int64_t)(r() % 5) : shape == 1 ? (int64_t)i : shape == 2 ? (int64_t)(n - i) : (int64_t)r();
        if (shape == 1 && n > 2) v[n - 1] = -1;  // probe runs to the end, then fails
        points += throw_everywhere(v, std::less<int64_t>(), 100 + n + ci, p, "vector<int64>", maxp);
        std::deque<int64_t> d(v.begin(), v.end());
        points += throw_everywhere(d, std::less<int64_t>(), 200 + n, p, "deque<int64>", maxp / 4 + 1);
      }
      // indirect: strings (some heap-allocated)
      std::vector<std::string> s(n);
      for (auto& x : s) { x = std::to_string(r() % 7); if (r() & 1) x += std::string(50, 'q'); }
      points += throw_everywhere(s, std::less<std::string>(), 300 + n, p, "vector<string>", maxp);
      std::deque<std::string> ds(s.begin(), s.end());
      points += throw_everywhere(ds, std::less<std::string>(), 400 + n, p, "deque<string>", maxp / 4 + 1);
      // indirect: big struct
      std::vector<Big> b(n);
      for (size_t i = 0; i < n; i++) { b[i].key = (int64_t)(r() % 9); b[i].pos = (uint32_t)i; for (auto& c : b[i].pad) c = (char)r(); }
      points += throw_everywhere(b, [](const Big& x, const Big& y) { return x.key < y.key; }, 500 + n, p, "vector<Big>", maxp / 2 + 1);
    }
  }
  // raw pointer range, throwing std::runtime_error
  {
    std::vector<int> v(3000); for (auto& x : v) x = (int)(r() % 100);
    auto orig = v; int c = 0; bool caught = false;
    try { saybrook::sort(v.data(), v.data() + v.size(), [&](int a, int b) { if (++c == 20000) throw std::runtime_error("x"); return a < b; }); }
    catch (const std::runtime_error&) { caught = true; }
    TCHECK(caught && v == orig, "raw pointer range strong guarantee");
  }
  std::printf("  throw points tested: %ld\n", points);
  return finish("t_throw");
}
