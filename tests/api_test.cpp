#include "../saybrook.hpp"
#include <cstdio>
#include <random>
#include <string>
#include <deque>
int main() {
  std::mt19937_64 r(1);
  std::vector<int64_t> v(100000); for (auto& x : v) x = r() % 1000;
  auto ref = v; std::stable_sort(ref.begin(), ref.end());
  saybrook::sort(v.begin(), v.end()); printf("vector<int64> %s\n", v == ref ? "ok" : "FAIL");
  std::vector<std::string> s; for (int i = 0; i < 50000; i++) s.push_back(std::to_string(r() % 5000));
  auto rs = s; std::stable_sort(rs.begin(), rs.end());
  saybrook::sort(s.begin(), s.end()); printf("vector<string> %s\n", s == rs ? "ok" : "FAIL");
  std::deque<double> d; for (int i = 0; i < 30000; i++) d.push_back((double)(r() % 777) / 7);
  auto rd = d; std::stable_sort(rd.begin(), rd.end());
  saybrook::sort(d.begin(), d.end(), [](double a, double b) { return a < b; }, 99); printf("deque<double> %s\n", d == rd ? "ok" : "FAIL");
  struct Rec { int k; int pos; };
  std::vector<Rec> rv; for (int i = 0; i < 40000; i++) rv.push_back({int(r() % 50), i});
  auto rr = rv; std::stable_sort(rr.begin(), rr.end(), [](const Rec& a, const Rec& b) { return a.k < b.k; });
  saybrook::sort(rv.begin(), rv.end(), [](const Rec& a, const Rec& b) { return a.k < b.k; });
  bool ok = true; for (size_t i = 0; i < rv.size(); i++) ok &= rv[i].k == rr[i].k && rv[i].pos == rr[i].pos;
  printf("stable records %s\n", ok ? "ok" : "FAIL");
  int arr[7] = {5, 3, 9, 1, 1, 0, 7}; saybrook::sort(arr, arr + 7); printf("raw array:"); for (int x : arr) printf(" %d", x); printf("\n");
}
// (appended) indirect-mode checks: identical comparison sequence to direct mode, and
// strong guarantee when the comparator throws.
#include <stdexcept>
struct Big { int64_t k; char pad[40]; bool operator==(const Big& o) const { return k == o.k; } };
int indirect_checks() {
  std::mt19937_64 r(5);
  std::vector<int64_t> keys(20000); for (auto& x : keys) x = r() % 300;
  uint64_t c1 = 0, c2 = 0;
  std::vector<int64_t> a = keys;
  saybrook::sort(a.begin(), a.end(), [&](int64_t x, int64_t y) { ++c1; return x < y; }, 42);
  std::vector<Big> b(keys.size()); for (size_t i = 0; i < keys.size(); i++) b[i].k = keys[i];
  saybrook::sort(b.begin(), b.end(), [&](const Big& x, const Big& y) { ++c2; return x.k < y.k; }, 42);
  bool same = c1 == c2; for (size_t i = 0; i < a.size(); i++) same &= a[i] == b[i].k;
  printf("indirect == direct (comparisons %llu vs %llu, output) %s\n", (unsigned long long)c1, (unsigned long long)c2, same ? "ok" : "FAIL");
  std::vector<std::string> s; for (int i = 0; i < 5000; i++) s.push_back("s" + std::to_string(r() % 1000));
  auto orig = s; int calls = 0;
  try { saybrook::sort(s.begin(), s.end(), [&](const std::string& x, const std::string& y) { if (++calls == 30000) throw std::runtime_error("boom"); return x < y; }); }
  catch (const std::runtime_error&) { printf("throwing comparator: range unchanged %s\n", s == orig ? "ok" : "FAIL"); return 0; }
  printf("throwing comparator: did not throw?\n"); return 1;
}
static int _ind = indirect_checks();
// (appended) comparator returning int (bool-convertible), parameter validation, n < 2 items()
int more_checks() {
  int v[5] = {1, 0, 2, 4, 3};
  saybrook::sort(v, v + 5, [](int a, int b) -> int { return a < b ? 2 : 0; });
  bool ok = true; for (int i = 0; i < 5; i++) ok &= v[i] == i;
  std::mt19937_64 r(9); std::vector<int> w(5000); for (auto& x : w) x = int(r() % 100000);
  auto rw = w; std::stable_sort(rw.begin(), rw.end());
  saybrook::sort(w.begin(), w.end(), [](int a, int b) -> int { return a < b ? 7 : 0; });
  printf("int-returning comparator %s\n", ok && w == rw ? "ok" : "FAIL");
  int bad = 0;
  for (int k : {1, 2, 17}) { saybrook::Params p; p.K = k; try { saybrook::sort(w.begin(), w.end(), std::less<int>(), 1, p); } catch (const std::invalid_argument&) { bad++; } }
  { saybrook::Params p; p.ALPHA = 0; try { saybrook::sort(w.begin(), w.end(), std::less<int>(), 1, p); } catch (const std::invalid_argument&) { bad++; } }
  { saybrook::Params p; p.NBMAX = 131072; try { saybrook::sort(w.begin(), w.end(), std::less<int>(), 1, p); } catch (const std::invalid_argument&) { bad++; } }
  printf("invalid params rejected %s\n", bad == 5 ? "ok" : "FAIL");
  auto lt = [](int a, int b) { return a < b; };
  saybrook::Sorter<int, decltype(lt)> s(lt, 1); int a4[4] = {3, 1, 2, 0}; s.sort(a4, 4); int b1[1] = {9}; s.sort(b1, 1);
  printf("items() after n=1 %s\n", s.items().size() == 1 && s.items()[0].id == 0 ? "ok" : "FAIL");
  return 0;
}
static int _more = more_checks();
// (appended) pointer API with non-trivial types, non-default-constructible types,
// in-place permutation move count, entropy seeds.
struct NoDefault { int x, y; NoDefault(int a, int b) : x(a), y(b) {} };
struct Counted {
  static long moves; int64_t k; char pad[48];
  Counted(int64_t v = 0) : k(v) {}
  Counted(Counted&& o) noexcept : k(o.k) { ++moves; }
  Counted& operator=(Counted&& o) noexcept { k = o.k; ++moves; return *this; }
  Counted(const Counted&) = default; Counted& operator=(const Counted&) = default;
};
long Counted::moves = 0;
int pointer_and_type_checks() {
  std::vector<std::string> s = {std::string(30, 'b'), std::string(30, 'a'), std::string(30, 'c')};
  saybrook::saybrook_sort(s.data(), s.size(), std::less<std::string>());
  bool ok1 = s[0][0] == 'a' && s[1][0] == 'b' && s[2][0] == 'c';
  std::vector<NoDefault> v; std::mt19937_64 r(3); for (int i = 0; i < 3000; i++) v.emplace_back(int(r() % 500), i);
  saybrook::sort(v.begin(), v.end(), [](const NoDefault& a, const NoDefault& b) { return a.x < b.x; });
  bool ok2 = true; for (size_t i = 1; i < v.size(); i++) ok2 &= v[i - 1].x < v[i].x || (v[i - 1].x == v[i].x && v[i - 1].y < v[i].y);
  std::vector<Counted> c; for (int i = 0; i < 1000; i++) c.emplace_back(int64_t(r() % 100000));
  Counted::moves = 0;
  saybrook::sort(c.begin(), c.end(), [](const Counted& a, const Counted& b) { return a.k < b.k; }, 7);
  bool ok3 = Counted::moves <= 1000 + 1000 / 2 + 1; for (size_t i = 1; i < c.size(); i++) ok3 &= c[i - 1].k <= c[i].k;
  printf("pointer API with std::string %s; non-default-constructible %s; in-place permutation (%ld moves for n=1000) %s\n",
         ok1 ? "ok" : "FAIL", ok2 ? "ok" : "FAIL", Counted::moves, ok3 ? "ok" : "FAIL");
  printf("entropy seeds differ %s\n", saybrook::entropy_seed() != saybrook::entropy_seed() ? "ok" : "FAIL");
  return 0;
}
static int _ptr = pointer_and_type_checks();
