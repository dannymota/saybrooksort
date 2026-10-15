// Element types, iterator kinds and modes: std::string / big structs (indirect mode),
// payload records (stability), deque iterators, raw arrays, floating point, unsigned and
// narrow keys, stateful functors, std::greater, direct-vs-indirect comparison-sequence identity,
// Sorter reuse.
#include "common.hpp"
#include <array>
#include <deque>
#include <memory>

using namespace tst;

template <class C, class Less>
static void expect_stable(C v, Less less, uint64_t seed, const saybrook::Params& p, const char* what) {
  C ref = v;
  std::stable_sort(ref.begin(), ref.end(), less);
  saybrook::sort(v.begin(), v.end(), less, seed, p);
  bool ok = v.size() == ref.size() && std::equal(v.begin(), v.end(), ref.begin());
  TCHECK(ok, "%s: mismatch vs std::stable_sort (n=%zu)", what, (size_t)v.size());
}

struct StrRec { std::string s; uint32_t pos; bool operator==(const StrRec& o) const { return s == o.s && pos == o.pos; } };
struct Big64 { int64_t key; uint32_t pos; char pad[52]; bool operator==(const Big64& o) const { return key == o.key && pos == o.pos && std::memcmp(pad, o.pad, sizeof pad) == 0; } };
struct Exact32 { int64_t key; uint32_t pos; uint32_t a, b, c, d, e; bool operator==(const Exact32& o) const { return std::memcmp(this, &o, sizeof *this) == 0; } };
static_assert(sizeof(Exact32) == 32 && std::is_trivially_copyable_v<Exact32>, "direct-mode boundary type");
struct Exact36 { int64_t key; uint32_t pos; uint32_t a[6]; bool operator==(const Exact36& o) const { return std::memcmp(this, &o, sizeof *this) == 0; } };
static_assert(sizeof(Exact36) > 32, "indirect boundary");
struct alignas(16) Al16 { int32_t key; uint32_t pos; bool operator==(const Al16& o) const { return key == o.key && pos == o.pos; } };
struct NonTrivCopy {  // not trivially copyable, small -> indirect
  int key; uint32_t pos; std::shared_ptr<int> tag;
  bool operator==(const NonTrivCopy& o) const { return key == o.key && pos == o.pos && *tag == *o.tag; }
};
struct MoveOnly {
  int key; uint32_t pos; std::unique_ptr<int> p;
};

static void strings() {
  std::mt19937_64 r(3);
  for (size_t n : {0, 1, 2, 3, 13, 14, 15, 33, 100, 1000, 5000, 30000}) {
    for (int dist : {3, 50, 1000000}) {
      std::vector<StrRec> v(n);
      for (size_t i = 0; i < n; i++) {
        std::string s = std::to_string(r() % dist);
        if (r() % 4 == 0) s += std::string(40 + r() % 30, 'x');  // heap-allocated strings too
        v[i] = StrRec{s, (uint32_t)i};
      }
      auto less = [](const StrRec& a, const StrRec& b) { return a.s < b.s; };
      expect_stable(v, less, n, saybrook::Params(), "string-records");
      expect_stable(v, less, n + 1, mkp(3, 2, 1, 4, 2, true), "string-records/K3");
      std::deque<StrRec> d(v.begin(), v.end());
      expect_stable(d, less, n + 2, mkp(14, 13, 1, 4096, 2, false), "deque<string-records>");
      std::vector<std::string> plain(n); for (size_t i = 0; i < n; i++) plain[i] = v[i].s;
      auto ref = plain; std::stable_sort(ref.begin(), ref.end());
      saybrook::sort(plain.begin(), plain.end());
      TCHECK(plain == ref, "vector<string> default sort (n=%zu)", n);
    }
  }
}

static void bigs() {
  std::mt19937_64 r(4);
  for (size_t n : {0, 2, 15, 100, 1000, 20000}) {
    std::vector<Big64> v(n);
    for (size_t i = 0; i < n; i++) { v[i].key = (int64_t)(r() % 37); v[i].pos = (uint32_t)i; for (auto& c : v[i].pad) c = (char)r(); }
    auto less = [](const Big64& a, const Big64& b) { return a.key < b.key; };
    expect_stable(v, less, 9, saybrook::Params(), "Big64");
    expect_stable(v, less, 9, mkp(5, 4, 1, 16, 3, true), "Big64/K5");
    std::deque<Big64> d(v.begin(), v.end());
    expect_stable(d, less, 10, saybrook::Params(), "deque<Big64>");

    std::vector<Exact32> e(n);
    for (size_t i = 0; i < n; i++) e[i] = Exact32{(int64_t)(r() % 11), (uint32_t)i, (uint32_t)r(), (uint32_t)r(), (uint32_t)r(), (uint32_t)r(), (uint32_t)r()};
    expect_stable(e, [](const Exact32& a, const Exact32& b) { return a.key < b.key; }, 11, saybrook::Params(), "Exact32(direct)");
    std::vector<Exact36> f(n);
    for (size_t i = 0; i < n; i++) { f[i].key = (int64_t)(r() % 11); f[i].pos = (uint32_t)i; for (auto& z : f[i].a) z = (uint32_t)r(); }
    expect_stable(f, [](const Exact36& a, const Exact36& b) { return a.key < b.key; }, 12, saybrook::Params(), "Exact36(indirect)");
    std::vector<Al16> g(n);
    for (size_t i = 0; i < n; i++) g[i] = Al16{(int32_t)(r() % 7), (uint32_t)i};
    expect_stable(g, [](const Al16& a, const Al16& b) { return a.key < b.key; }, 13, mkp(14, 13, 1, 64, 2, true), "Al16");
    std::vector<NonTrivCopy> h(n);
    for (size_t i = 0; i < n; i++) h[i] = NonTrivCopy{(int)(r() % 9), (uint32_t)i, std::make_shared<int>((int)i)};
    expect_stable(h, [](const NonTrivCopy& a, const NonTrivCopy& b) { return a.key < b.key; }, 14, saybrook::Params(), "NonTrivCopy(indirect)");
  }
}

static void move_only() {
  std::mt19937_64 r(5);
  for (size_t n : {0, 1, 2, 50, 3000}) {
    std::vector<MoveOnly> v(n);
    for (size_t i = 0; i < n; i++) v[i] = MoveOnly{(int)(r() % 13), (uint32_t)i, std::make_unique<int>((int)i)};
    saybrook::sort(v.begin(), v.end(), [](const MoveOnly& a, const MoveOnly& b) { return a.key < b.key; });
    bool ok = true;
    for (size_t i = 0; i < n; i++) {
      ok &= v[i].p && *v[i].p == (int)v[i].pos;
      if (i) ok &= v[i - 1].key < v[i].key || (v[i - 1].key == v[i].key && v[i - 1].pos < v[i].pos);
    }
    TCHECK(ok, "move-only elements (n=%zu)", n);
  }
}

static void arithmetic() {
  std::mt19937_64 r(6);
  for (size_t n : {0, 1, 2, 3, 31, 32, 33, 449, 10007, 70000}) {
    std::vector<double> d(n); for (auto& x : d) x = (double)(r() % 1000) / 7.0 - 50;
    expect_stable(d, std::less<double>(), 1, saybrook::Params(), "double");
    std::vector<float> f(n); for (auto& x : f) x = (float)(r() % 100) - 0.0f; if (n > 3) { f[0] = -0.0f; f[1] = 0.0f; }
    expect_stable(f, [](float a, float b) { return a < b; }, 2, saybrook::Params(), "float(+-0)");
    std::vector<uint8_t> u8(n); for (auto& x : u8) x = (uint8_t)r();
    expect_stable(u8, std::less<uint8_t>(), 3, saybrook::Params(), "uint8");
    std::vector<int8_t> i8(n); for (auto& x : i8) x = (int8_t)r();
    expect_stable(i8, std::greater<int8_t>(), 4, saybrook::Params(), "int8/greater");
    std::vector<uint64_t> u64(n); for (auto& x : u64) x = r();
    expect_stable(u64, std::less<>(), 5, saybrook::Params(), "uint64/less<>");
    std::vector<long double> ld(n); for (auto& x : ld) x = (long double)(r() % 50);
    expect_stable(ld, std::less<long double>(), 6, saybrook::Params(), "long double");
    std::vector<char> ch(n); for (auto& x : ch) x = (char)('a' + r() % 26);
    expect_stable(ch, std::less<char>(), 7, mkp(16, 15, 1, 4096, 1, true), "char/K16");
    std::vector<bool> vb(n); for (size_t i = 0; i < n; i++) vb[i] = r() & 1;
    std::vector<bool> vbr = vb; std::stable_sort(vbr.begin(), vbr.end());
    saybrook::sort(vb.begin(), vb.end());
    TCHECK(vb == vbr, "vector<bool> (proxy iterator) n=%zu", n);
    // raw array via pointers
    std::unique_ptr<int[]> raw(new int[n ? n : 1]);
    for (size_t i = 0; i < n; i++) raw[i] = (int)(r() % 100);
    std::vector<int> rr(raw.get(), raw.get() + n); std::stable_sort(rr.begin(), rr.end());
    saybrook::sort(raw.get(), raw.get() + n);
    TCHECK(std::equal(rr.begin(), rr.end(), raw.get()), "raw int array n=%zu", n);
    // std::array of pairs<int,int> (not trivially copyable in libc++? -> whichever mode) sorted by first
    std::vector<std::pair<int, int>> pr(n); for (size_t i = 0; i < n; i++) pr[i] = {(int)(r() % 10), (int)i};
    expect_stable(pr, [](const std::pair<int, int>& a, const std::pair<int, int>& b) { return a.first < b.first; }, 8, saybrook::Params(), "pair<int,int>");
    std::vector<std::array<int, 3>> ar(n); for (size_t i = 0; i < n; i++) ar[i] = {(int)(r() % 10), (int)i, 0};
    expect_stable(ar, [](const std::array<int, 3>& a, const std::array<int, 3>& b) { return a[0] < b[0]; }, 9, saybrook::Params(), "array<int,3>");
  }
}

// Stateful functor (copied by the sorter) and a function pointer comparator.
struct CountingLess { uint64_t* c; bool operator()(int64_t a, int64_t b) const { ++*c; return a < b; } };
static bool fp_less(const int64_t& a, const int64_t& b) { return a < b; }

struct ExplicitBool { int v; explicit operator bool() const { return v != 0; } };

static void comparator_kinds() {
  {  // comparators whose return type is not bool (Compare only needs contextual conversion)
    std::mt19937_64 r(77);
    for (size_t n : {2, 3, 6, 40, 3000}) {
      std::vector<std::pair<int, int>> t(n);
      for (size_t i = 0; i < n; i++) t[i] = {(int)(r() % 8), (int)i};
      expect_stable(t, [](const std::pair<int, int>& a, const std::pair<int, int>& b) { return a.first & ~b.first & 4; }, 1, saybrook::Params(), "int-returning comparator (flag & ~flag)");
      std::vector<int64_t> v(n); for (auto& x : v) x = (int64_t)(r() % 50);
      expect_stable(v, [](int64_t a, int64_t b) { return 2 * (a < b); }, 2, mkp(14, 13, 1, 64, 2, false), "int-returning comparator 2*(a<b)");
      {  // explicit-bool return type: not accepted by libc++ debug stable_sort, so compare with a bool wrapper
        auto w = v, ref = v;
        std::stable_sort(ref.begin(), ref.end());
        saybrook::sort(w.begin(), w.end(), [](int64_t a, int64_t b) { return ExplicitBool{a < b ? 7 : 0}; }, 3);
        TCHECK(w == ref, "explicit-bool-returning comparator n=%zu", n);
      }
      std::vector<std::string> s(n); for (auto& x : s) x = std::to_string(r() % 20);
      expect_stable(s, [](const std::string& a, const std::string& b) { return (int)(a < b) * -3; }, 4, saybrook::Params(), "int-returning comparator (indirect)");
    }
  }

  std::mt19937_64 r(7);
  for (size_t n : {2, 40, 5000}) {
    std::vector<int64_t> v(n); for (auto& x : v) x = (int64_t)(r() % 100);
    uint64_t c = 0;
    expect_stable(v, CountingLess{&c}, 1, saybrook::Params(), "functor");
    expect_stable(v, &fp_less, 1, saybrook::Params(), "function pointer");
    std::function<bool(int64_t, int64_t)> sf = [](int64_t a, int64_t b) { return a < b; };
    expect_stable(v, sf, 1, saybrook::Params(), "std::function");
    expect_stable(v, [](int64_t a, int64_t b) { return a / 10 > b / 10; }, 1, saybrook::Params(), "coarse descending");
  }
}

// Direct and indirect mode must make the identical sequence of less() calls (spec: C++17 API).
static void direct_vs_indirect_sequence() {
  std::mt19937_64 r(8);
  for (size_t n : {2, 3, 14, 15, 100, 2000, 30000}) {
    for (int dist : {2, 30, 1 << 30}) {
      std::vector<int64_t> keys(n); for (auto& x : keys) x = (int64_t)(r() % dist);
      std::vector<std::pair<uint32_t, uint32_t>> s1, s2;
      std::vector<Rec> a = make_recs(keys);
      saybrook::Params p = (n % 2) ? saybrook::Params() : mkp(14, 13, 2, 4096, 2, true);
      saybrook::sort(a.begin(), a.end(), [&](const Rec& x, const Rec& y) { s1.push_back({x.pos, y.pos}); return x.key < y.key; }, 77, p);
      std::vector<BigRec> b(n); for (size_t i = 0; i < n; i++) { b[i].key = keys[i]; b[i].pos = (uint32_t)i; }
      saybrook::sort(b.begin(), b.end(), [&](const BigRec& x, const BigRec& y) { s2.push_back({x.pos, y.pos}); return x.key < y.key; }, 77, p);
      TCHECK(s1 == s2, "direct vs indirect comparison sequence differs (n=%zu dist=%d: %zu vs %zu calls)", n, dist, s1.size(), s2.size());
      bool same = true; for (size_t i = 0; i < n; i++) same &= a[i].pos == b[i].pos;
      TCHECK(same, "direct vs indirect output differs (n=%zu)", n);
    }
  }
}

// One Sorter object reused for several sorts of different sizes (vectors shrink/grow).
static void sorter_reuse() {
  auto less = [](int64_t a, int64_t b) { return a < b; };
  saybrook::Sorter<int64_t, decltype(less)> s(less, 5, mkp(14, 13, 1, 4096, 2, true));
  std::mt19937_64 r(9);
  for (size_t n : {100000, 3, 50000, 0, 1, 2, 777, 120000, 10}) {
    std::vector<int64_t> v(n); for (auto& x : v) x = (int64_t)(r() % 1000);
    auto ref = v; std::stable_sort(ref.begin(), ref.end());
    s.sort(v.data(), n);
    TCHECK(v == ref, "Sorter reuse n=%zu", n);
  }
  // free function saybrook_sort on a pointer
  std::vector<int64_t> v(5000); for (auto& x : v) x = (int64_t)(r() % 50);
  auto ref = v; std::stable_sort(ref.begin(), ref.end());
  saybrook::saybrook_sort(v.data(), v.size(), less);
  TCHECK(v == ref, "saybrook_sort pointer API");
}

// Every input family, deque iterators, payload records (stability through the iterator path).
static void deque_families() {
  auto fams = all_families();
  for (auto& f : fams) {
    for (size_t n : {0, 1, 2, 17, 500, 4097, 25000}) {
      auto keys = f.second(n, n + 3);
      std::deque<Rec> d; for (size_t i = 0; i < n; i++) d.push_back(Rec{keys[i], (uint32_t)i, chk_of(keys[i], (uint32_t)i)});
      std::vector<Rec> ref(d.begin(), d.end()); ref = stable_ref(ref);
      saybrook::sort(d.begin(), d.end(), [](const Rec& a, const Rec& b) { return a.key < b.key; }, n * 7, mkp(14, 13, 1, 4096, 2, true));
      std::vector<Rec> out(d.begin(), d.end());
      TCHECK(same_recs(out, ref), "deque<Rec> family %s n=%zu", f.first.c_str(), n);
    }
  }
}

// Reverse iterators and sub-ranges (direct and indirect mode).
static void reverse_and_subranges() {
  std::mt19937_64 r(10);
  for (size_t n : {0, 1, 2, 3, 40, 3000, 20000}) {
    std::vector<Rec> v(n); for (size_t i = 0; i < n; i++) { int64_t k = (int64_t)(r() % 17); v[i] = Rec{k, (uint32_t)i, chk_of(k, (uint32_t)i)}; }
    auto less = [](const Rec& a, const Rec& b) { return a.key < b.key; };
    std::vector<Rec> w = v, ref = v;
    std::stable_sort(ref.rbegin(), ref.rend(), less);
    saybrook::sort(w.rbegin(), w.rend(), less, 3, mkp(14, 13, 1, 4096, 2, true));
    TCHECK(same_recs(w, ref), "reverse_iterator direct n=%zu", n);
    std::vector<std::string> s(n); for (auto& x : s) x = std::to_string(r() % 50) + std::string(r() % 40, 'z');
    auto sr = s; std::stable_sort(sr.rbegin(), sr.rend());
    saybrook::sort(s.rbegin(), s.rend());
    TCHECK(s == sr, "reverse_iterator indirect n=%zu", n);
    if (n >= 3) {  // strict sub-range; elements outside must be untouched
      std::vector<Rec> x = v, xr = v;
      size_t b = n / 3, e = n - n / 4;
      std::stable_sort(xr.begin() + b, xr.begin() + e, less);
      saybrook::sort(x.begin() + b, x.begin() + e, less, 4);
      TCHECK(same_recs(x, xr), "sub-range direct n=%zu", n);
    }
  }
}

int main() {
  strings(); std::printf("  strings done\n");
  bigs(); std::printf("  bigs done\n");
  move_only(); std::printf("  move-only done\n");
  arithmetic(); std::printf("  arithmetic done\n");
  comparator_kinds(); std::printf("  comparator kinds done\n");
  direct_vs_indirect_sequence(); std::printf("  direct/indirect identity done\n");
  sorter_reuse(); std::printf("  sorter reuse done\n");
  deque_families(); std::printf("  deque families done\n");
  reverse_and_subranges(); std::printf("  reverse iterators / sub-ranges done\n");
  return finish("t_types");
}
