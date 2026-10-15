// Comparison counts: Saybrook (saybrook.hpp) vs libc++ std::sort / std::stable_sort and a textbook
// top-down merge sort, all with a counting comparator lambda. Driven by det_baselines.py.
// usage: det_baselines <file.bin> <d|i> <nseeds>
//   file.bin: n raw float64 (d) or int64 (i) values
// prints one JSON object.
#include "saybrook.hpp"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

static unsigned long long CNT = 0;

struct NT {  // not trivially copy-assignable: libc++ stable_sort skips its 128-element insertion-sort leaves
  double k;
  NT() : k(0) {}
  NT(double x) : k(x) {}
  NT(const NT& o) : k(o.k) {}
  NT& operator=(const NT& o) { k = o.k; return *this; }
};

template <class T, class L>
static void tdmerge(T* a, T* s, size_t n, L& less) {
  if (n <= 1) return;
  size_t h = n / 2; tdmerge(a, s, h, less); tdmerge(a + h, s + h, n - h, less);
  size_t i = 0, j = h, w = 0;
  while (i < h && j < n) { if (less(a[j], a[i])) s[w++] = a[j++]; else s[w++] = a[i++]; }
  while (i < h) s[w++] = a[i++];
  while (j < n) s[w++] = a[j++];
  std::copy(s, s + n, a);
}

template <class T>
static void run(std::vector<T>& v, int nseeds) {
  size_t n = v.size();
  auto less = [](const T& a, const T& b) { ++CNT; return a < b; };
  // reference stable order
  std::vector<std::pair<T, size_t>> ref(n);
  for (size_t i = 0; i < n; i++) ref[i] = {v[i], i};
  std::stable_sort(ref.begin(), ref.end(), [](const std::pair<T, size_t>& a, const std::pair<T, size_t>& b) { return a.first < b.first; });
  printf("{\"n\": %zu, \"saybrook\": [", n);
  bool all_ok = true;
  for (int s = 0; s < nseeds; s++) {
    CNT = 0;
    saybrook::Sorter<T, decltype(less)> so(less, 1000 + s);
    std::vector<T> a = v; so.sort(a.data(), n);
    const auto& it = so.items();
    for (size_t i = 0; i < n; i++) if (it[i].id != ref[i].second) { all_ok = false; break; }
    printf("%s%llu", s ? ", " : "", CNT);
  }
  printf("], \"saybrook_stable_ok\": %s", all_ok ? "true" : "false");
  { CNT = 0; std::vector<T> a = v; std::sort(a.begin(), a.end(), less); printf(", \"std_sort\": %llu", CNT); }
  { CNT = 0; std::vector<T> a = v; std::stable_sort(a.begin(), a.end(), less); printf(", \"std_stable_sort\": %llu", CNT); }
  {
    std::vector<NT> a(n); for (size_t i = 0; i < n; i++) a[i] = NT((double)v[i]);
    CNT = 0; std::stable_sort(a.begin(), a.end(), [](const NT& x, const NT& y) { ++CNT; return x.k < y.k; });
    printf(", \"std_stable_sort_nontrivial\": %llu", CNT);
  }
  { CNT = 0; std::vector<T> a = v, s(n); tdmerge(a.data(), s.data(), n, less); printf(", \"topdown_mergesort\": %llu", CNT); }
  printf("}\n");
}

int main(int argc, char** argv) {
  if (argc < 4) return 2;
  FILE* f = fopen(argv[1], "rb"); if (!f) return 3;
  fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
  size_t n = sz / 8; int nseeds = atoi(argv[3]);
  if (argv[2][0] == 'd') { std::vector<double> v(n); if (fread(v.data(), 8, n, f) != n) return 4; fclose(f); run(v, nseeds); }
  else { std::vector<long long> v(n); if (fread(v.data(), 8, n, f) != n) return 4; fclose(f); run(v, nseeds); }
  return 0;
}
