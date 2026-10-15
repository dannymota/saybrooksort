// Targeted probes for suspected defects in saybrook.hpp. Each probe runs in-process when
// selected by name (so a crash in one does not hide the others):
//   t_bugprobes <probe>      probes: intcmp nbmax64k nbmax128k alpha0 k17 k2 k1 rawstring items_n1 indirect_moves
//                                    inputs_n0 (bench/inputs.hpp, not the sorter)
//   t_bugprobes all          runs the probes that do not crash the process
// Exit status 0 = expected behaviour, 1 = defect observed.
#include "common.hpp"

using namespace tst;

// (1) A comparator whose return type is int (truthy values other than 1). Compare
// requirements only demand contextual conversion to bool; PREC used to compute
// less(l, r) ^ sw on the raw return value (fixed by static_cast<bool>; kept as a regression probe).
static int probe_intcmp() {
  struct Task { int prio; uint32_t pos; };
  const int URGENT = 4;
  // "a is urgent and b is not" -- returns int (URGENT or 0), a valid strict weak order
  auto urgent_first = [](const Task& a, const Task& b) { return a.prio & ~b.prio & URGENT; };
  std::vector<Task> v;
  for (uint32_t i = 0; i < 6; i++) v.push_back(Task{(i % 2) ? URGENT : 0, i});
  auto ref = v;
  std::stable_sort(ref.begin(), ref.end(), urgent_first);
  saybrook::sort(v.begin(), v.end(), urgent_first);
  bool ok = true;
  std::printf("intcmp: stable_sort  :"); for (auto& t : ref) std::printf(" (%d,#%u)", t.prio, t.pos); std::printf("\n");
  std::printf("intcmp: saybrook::sort:"); for (auto& t : v) std::printf(" (%d,#%u)", t.prio, t.pos); std::printf("\n");
  for (size_t i = 0; i < v.size(); i++) ok &= v[i].pos == ref[i].pos;
  // minimal scalar form: int keys, comparator returning 2*(a<b)
  std::vector<int> a = {1, 0};
  saybrook::sort(a.begin(), a.end(), [](int x, int y) { return 2 * (x < y); }, 2026, mkp(14, 32, 256, 4096, 32, false));
  std::printf("intcmp: {1,0} with less = 2*(x<y), PROBE off -> {%d,%d}\n", a[0], a[1]);
  ok &= a[0] == 0 && a[1] == 1;
  std::printf("intcmp: %s\n", ok ? "OK" : "DEFECT (wrong order with int-returning comparator)");
  return ok ? 0 : 1;
}

// (2) Block ids are stored as uint16 (blk), but NBMAX is not validated: with NBMAX > 65536
// and enough Saybrook members, block indices wrap.
static int probe_nbmax(size_t NBMAX, size_t n) {
  std::vector<int64_t> keys = inputs::random_perm(n, 1);
  auto p = mkp(14, 13, 1, NBMAX, 32, false);
  std::vector<int64_t> v = keys, ref = keys;
  std::sort(ref.begin(), ref.end());
  saybrook::sort(v.begin(), v.end(), std::less<int64_t>(), 1, p);
  bool ok = v == ref;
  size_t s = n / 14, nb = 1; while (nb * 2 <= NBMAX && (s + 1) / (nb * 2) >= 1) nb *= 2;
  std::printf("nbmax: n=%zu NBMAX=%zu ALPHA=1 -> top-level nb=%zu : %s\n", n, NBMAX, nb, ok ? "sorted OK" : "DEFECT (output not sorted)");
  return ok ? 0 : 1;
}

// (3) ALPHA = 0 is accepted; nb then grows to NBMAX regardless of s and the splitter ranks
// r_h = h(s+1)/nb - 1 underflow to SIZE_MAX (out-of-bounds read of A).
static int probe_alpha0() {
  std::vector<int64_t> v = inputs::random_perm(40, 3), ref = v;
  std::sort(ref.begin(), ref.end());
  saybrook::sort(v.begin(), v.end(), std::less<int64_t>(), 1, mkp(14, 13, 0, 4096, 32, false));
  bool ok = v == ref;
  std::printf("alpha0: %s\n", ok ? "OK" : "DEFECT (wrong output)");
  return ok ? 0 : 1;
}

// (4) K outside 3..16 must be rejected (the Python reference raises ValueError).
static int probe_k(int K) {
  std::vector<int64_t> v = inputs::random_perm(200, 4), ref = v;
  std::sort(ref.begin(), ref.end());
  saybrook::sort(v.begin(), v.end(), std::less<int64_t>(), 1, mkp(K, 0, 256, 4096, 32, false));
  bool ok = v == ref;
  std::printf("K=%d: returned normally, %s\n", K, ok ? "sorted (no validation, no error)" : "DEFECT (wrong output)");
  return ok ? 0 : 1;
}

// (5) The public pointer API saybrook_sort<T>() / Sorter<T> has no trivially-copyable
// requirement, but memcpy/memmove Items. With std::string this duplicates owning pointers.
static int probe_rawstring() {
  std::vector<std::string> s;
  for (int i = 0; i < 100; i++) s.push_back(std::string(40, char('a' + (i * 7) % 26)) + std::to_string(i));  // heap strings
  auto ref = s; std::stable_sort(ref.begin(), ref.end());
  saybrook::saybrook_sort(s.data(), s.size(), std::less<std::string>());
  bool ok = s == ref;
  std::printf("rawstring: returned; %s\n", ok ? "sorted" : "DEFECT (wrong output)");
  return ok ? 0 : 1;
}

// (6) Sorter::items() (the documented way to read the permutation, used by tests/xcheck.cpp)
// is not refreshed when n < 2: it is empty for a fresh Sorter and stale after reuse.
static int probe_items_n1() {
  auto less = [](int a, int b) { return a < b; };
  saybrook::Sorter<int, decltype(less)> s(less, 1);
  int a[3] = {3, 1, 2}; s.sort(a, 3);
  int b[1] = {9}; s.sort(b, 1);
  size_t stale = s.items().size();
  saybrook::Sorter<int, decltype(less)> f(less, 1);
  f.sort(b, 1);
  bool ok = stale == 1 && f.items().size() == 1;
  std::printf("items_n1: after reuse with n=1 items().size()=%zu; fresh sorter n=1 items().size()=%zu : %s\n", stale,
              f.items().size(), ok ? "OK" : "DEFECT (items() not the permutation of the last sort)");
  return ok ? 0 : 1;
}

// (7) Indirect mode: spec says "apply the permutation with one move per element"; count moves.
static int probe_indirect_moves() {
  static long mc = 0, ma = 0;
  struct M { int k; char pad[40]; M() : k(0) {} M(int x) : k(x) {} M(const M& o) : k(o.k) {} M(M&& o) noexcept : k(o.k) { ++mc; }
             M& operator=(const M& o) { k = o.k; return *this; } M& operator=(M&& o) noexcept { k = o.k; ++ma; return *this; } };
  std::vector<M> v; for (int i = 0; i < 1000; i++) v.emplace_back((i * 7919) % 1000);
  mc = ma = 0;
  saybrook::sort(v.begin(), v.end(), [](const M& x, const M& y) { return x.k < y.k; });
  std::printf("indirect_moves: n=1000 -> %ld move-constructions + %ld move-assignments (spec: one move per element), extra buffer of n elements\n", mc, ma);
  return (mc + ma) <= 1000 + 1000 / 2 ? 0 : 1;
}

// Out-of-range Params must be rejected up front (std::invalid_argument) without touching the
// range; anything else (crash, silent wrong output) is a defect.
template <class F>
static int expect_reject_or_ok(const char* name, F f) {
  try { return f(); }
  catch (const std::invalid_argument& e) { std::printf("%s: rejected with std::invalid_argument(\"%s\") : OK\n", name, e.what()); return 0; }
}

// (8) bench/inputs.hpp generators at n = 0: nearly_sorted divides by n, sorted_tail computes
// n - k with k = 1 (size_t underflow) and writes out of bounds.
static int probe_inputs_n0() {
  auto a = inputs::nearly_sorted(0, 1);
  auto b = inputs::sorted_tail(0, 1);
  std::printf("inputs_n0: sizes %zu %zu : OK\n", a.size(), b.size());
  return 0;
}

int main(int argc, char** argv) {
  std::string w = argc > 1 ? argv[1] : "all";
  if (w == "inputs_n0") return probe_inputs_n0();
  if (w == "intcmp") return probe_intcmp();
  if (w == "nbmax64k") return expect_reject_or_ok("nbmax64k", [] { return probe_nbmax(65536, 14 * 131072 + 100); });
  if (w == "nbmax128k") return expect_reject_or_ok("nbmax128k", [] { return probe_nbmax(131072, 14 * 262144 + 100); });
  if (w == "alpha0") return expect_reject_or_ok("alpha0", [] { return probe_alpha0(); });
  if (w == "k17") return expect_reject_or_ok("k17", [] { return probe_k(17); });
  if (w == "k2") return expect_reject_or_ok("k2", [] { return probe_k(2); });
  if (w == "k1") return expect_reject_or_ok("k1", [] { return probe_k(1); });
  if (w == "rawstring") return probe_rawstring();
  if (w == "items_n1") return probe_items_n1();
  if (w == "indirect_moves") return probe_indirect_moves();
  int bad = 0;
  bad += probe_intcmp();
  bad += expect_reject_or_ok("nbmax64k", [] { return probe_nbmax(65536, 14 * 131072 + 100); });
  bad += expect_reject_or_ok("nbmax128k", [] { return probe_nbmax(131072, 14 * 262144 + 100); });
  bad += expect_reject_or_ok("k2", [] { return probe_k(2); });
  bad += probe_items_n1();
  bad += probe_indirect_moves();
  return bad ? 1 : 0;
}
