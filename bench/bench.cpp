// Benchmark driver: wall-clock and comparison counts for Saybrook sort vs libc++ std::sort and
// std::stable_sort and merge sort with binary-insertion leaves (msbi32 / msbi128), on every input
// family and six element types.
//
// Method: for each (type, family, n) we use DRAWS independent inputs; for each input we run REPS
// rounds, and in every round each algorithm sorts a fresh copy, in a rotating order (interleaved
// timing). We report the median and interquartile range over all draws x rounds, the 1-minute load
// average before and after the configuration, and the comparison count on the first input.
// Every stable algorithm's output is checked against std::stable_sort; std::sort's output is checked
// for sortedness.
//
//   clang++ -std=c++17 -O3 -mcpu=native -DNDEBUG bench/bench.cpp -o build/bench
//   ./build/bench [--types int64,double,record,string,strptr,argsort] [--families a,b] [--draws 1..3] n1 n2 ...
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <set>
#include <string>
#include <vector>

#include "../saybrook.hpp"
#include "baselines.hpp"
#include "inputs.hpp"

using inputs::Vec;

struct Record { uint64_t key; uint64_t payload; };

template <class T> T make(int64_t k, size_t i);
template <> int64_t make<int64_t>(int64_t k, size_t) { return k; }
template <> double make<double>(int64_t k, size_t) { return (double)k * 0.5 + 0.25; }
template <> Record make<Record>(int64_t k, size_t i) { return Record{(uint64_t)(k + (int64_t(1) << 40)), (uint64_t)i}; }
template <> std::string make<std::string>(int64_t k, size_t) {
  char buf[48]; std::snprintf(buf, sizeof buf, "saybrook-%016llx", (unsigned long long)(k + (int64_t(1) << 40))); return buf;
}
template <class T> struct KeyLess { bool operator()(const T& a, const T& b) const { return a < b; } };
template <> struct KeyLess<Record> { bool operator()(const Record& a, const Record& b) const { return a.key < b.key; } };

static double load1() { double l[3]; return getloadavg(l, 3) > 0 ? l[0] : -1.0; }

template <class T> struct Alg {
  const char* name;
  std::function<void(std::vector<T>&)> run;                                                // timed
  std::function<void(std::vector<T>&, std::function<bool(const T&, const T&)>)> run_cmp;   // counted
  bool stable;
};

template <class T, class Less>
std::vector<Alg<T>> algorithms(Less kl, bool arithmetic) {
  using CF = std::function<bool(const T&, const T&)>;
  std::vector<Alg<T>> v = {
      {"saybrook", [kl](std::vector<T>& a) { saybrook::sort(a.begin(), a.end(), kl, 2026); },
       [](std::vector<T>& a, CF c) { saybrook::sort(a.begin(), a.end(), c, 2026); }, true},
      {"saybrook_flat", [kl](std::vector<T>& a) { saybrook::Params p; p.NBMAX = 1; saybrook::sort(a.begin(), a.end(), kl, 2026, p); },
       [](std::vector<T>& a, CF c) { saybrook::Params p; p.NBMAX = 1; saybrook::sort(a.begin(), a.end(), c, 2026, p); }, true},
      {"std::sort", [kl](std::vector<T>& a) { std::sort(a.begin(), a.end(), kl); },
       [](std::vector<T>& a, CF c) { std::sort(a.begin(), a.end(), c); }, false},
      {"std::stable_sort", [kl](std::vector<T>& a) { std::stable_sort(a.begin(), a.end(), kl); },
       [](std::vector<T>& a, CF c) { std::stable_sort(a.begin(), a.end(), c); }, true},
      {"msbi32", [kl](std::vector<T>& a) { baselines::msbi_sort(a.begin(), a.end(), kl, 32); },
       [](std::vector<T>& a, CF c) { baselines::msbi_sort(a.begin(), a.end(), c, 32); }, true},
      {"msbi128", [kl](std::vector<T>& a) { baselines::msbi_sort(a.begin(), a.end(), kl, 128); },
       [](std::vector<T>& a, CF c) { baselines::msbi_sort(a.begin(), a.end(), c, 128); }, true},
  };
  if constexpr (std::is_arithmetic_v<T>) {
    if (arithmetic)  // default comparator: enables libc++'s branchless fast paths
      v.push_back({"std::sort(default)", [](std::vector<T>& a) { std::sort(a.begin(), a.end()); },
                   [](std::vector<T>& a, CF c) { std::sort(a.begin(), a.end(), c); }, false});
  }
  return v;
}

template <class T, class Less, class Eq>
void bench_config(const char* tname, const std::string& fname, size_t n, const std::vector<std::vector<T>>& bases,
                  Less kl, Eq same, bool arithmetic) {
  int reps = n <= 10000 ? 31 : n <= 200000 ? 15 : n <= 2000000 ? 11 : 5;
  auto algs = algorithms<T>(kl, arithmetic);
  std::vector<std::vector<double>> ts(algs.size());
  double l0 = load1();
  for (const auto& base : bases) {
    std::vector<T> ref = base;
    std::stable_sort(ref.begin(), ref.end(), kl);
    for (int r = 0; r < reps; ++r)
      for (size_t k = 0; k < algs.size(); ++k) {
        size_t a = (k + (size_t)r) % algs.size();  // rotate the order every round
        std::vector<T> v = base;
        auto t0 = std::chrono::steady_clock::now();
        algs[a].run(v);
        auto t1 = std::chrono::steady_clock::now();
        bool ok = algs[a].stable ? same(v, ref) : std::is_sorted(v.begin(), v.end(), kl);
        if (!ok) { std::fprintf(stderr, "WRONG: %s %s %s n=%zu\n", algs[a].name, tname, fname.c_str(), n); std::exit(1); }
        ts[a].push_back(std::chrono::duration<double, std::milli>(t1 - t0).count());
      }
  }
  double l1 = load1();
  for (size_t a = 0; a < algs.size(); ++a) {
    auto& t = ts[a];
    std::sort(t.begin(), t.end());
    double med = t[t.size() / 2], q1 = t[t.size() / 4], q3 = t[(3 * t.size()) / 4];
    uint64_t c = 0;
    { std::vector<T> v = bases[0]; algs[a].run_cmp(v, [&c, kl](const T& x, const T& y) { ++c; return kl(x, y); }); }
    std::printf("%s,%s,%zu,%s,%.4f,%.3f,%.3f,%.3f,%llu,%.4f,%zu,%.2f,%.2f\n", tname, fname.c_str(), n, algs[a].name, med,
                med * 1e6 / double(n), q1 * 1e6 / double(n), q3 * 1e6 / double(n), (unsigned long long)c, double(c) / double(n),
                t.size(), l0, l1);
    std::fflush(stdout);
  }
}

static const uint64_t DRAW_SEEDS[] = {12345, 23456, 34567};

template <class T>
void bench_type(const char* tname, const std::vector<size_t>& sizes, const std::set<std::string>& fams, int draws) {
  for (size_t n : sizes)
    for (auto& [fname, gen] : inputs::families()) {
      if (!fams.empty() && !fams.count(fname)) continue;
      std::vector<std::vector<T>> bases;
      for (int d = 0; d < draws; d++) {
        Vec keys = gen(n, DRAW_SEEDS[d]);
        std::vector<T> b(n);
        for (size_t i = 0; i < n; i++) b[i] = make<T>(keys[i], i);
        bases.push_back(std::move(b));
      }
      auto same = [](const std::vector<T>& a, const std::vector<T>& b) {
        if constexpr (std::is_same_v<T, Record>) {
          if (a.size() != b.size()) return false;
          for (size_t i = 0; i < a.size(); i++) if (a[i].key != b[i].key || a[i].payload != b[i].payload) return false;
          return true;
        } else {
          return a == b;
        }
      };
      bench_config(tname, fname, n, bases, KeyLess<T>(), same, std::is_arithmetic_v<T>);
    }
}

// Pointers to ~40-char strings with a long shared prefix, compared through the pointer.
void bench_strptr(const std::vector<size_t>& sizes, const std::set<std::string>& fams, int draws) {
  for (size_t n : sizes)
    for (auto& [fname, gen] : inputs::families()) {
      if (!fams.empty() && !fams.count(fname)) continue;
      std::vector<std::vector<std::string>> pools;
      for (int d = 0; d < draws; d++) {
        Vec keys = gen(n, DRAW_SEEDS[d]);
        std::vector<std::string> pool(n);
        for (size_t i = 0; i < n; i++) {
          char buf[64]; std::snprintf(buf, sizeof buf, "residential-college/saybrook/%016llx", (unsigned long long)(keys[i] + (int64_t(1) << 40)));
          pool[i] = buf;
        }
        pools.push_back(std::move(pool));
      }
      std::vector<std::vector<const std::string*>> bases;
      for (auto& pool : pools) { std::vector<const std::string*> b(n); for (size_t i = 0; i < n; i++) b[i] = &pool[i]; bases.push_back(b); }
      bench_config("strptr", fname, n, bases, [](const std::string* a, const std::string* b) { return *a < *b; },
                   [](const std::vector<const std::string*>& a, const std::vector<const std::string*>& b) { return a == b; }, false);
    }
}

// argsort: sort 32-bit indices by an external int64 key table (random access per comparison).
// All draws share the first draw's key table (the comparator captures one table).
void bench_argsort(const std::vector<size_t>& sizes, const std::set<std::string>& fams, int draws) {
  for (size_t n : sizes)
    for (auto& [fname, gen] : inputs::families()) {
      if (!fams.empty() && !fams.count(fname)) continue;
      Vec keys = gen(n, DRAW_SEEDS[0]);
      std::vector<uint32_t> b(n);
      for (size_t i = 0; i < n; i++) b[i] = (uint32_t)i;
      std::vector<std::vector<uint32_t>> bases(draws, b);
      const int64_t* K = keys.data();
      bench_config("argsort", fname, n, bases, [K](uint32_t a, uint32_t b) { return K[a] < K[b]; },
                   [](const std::vector<uint32_t>& a, const std::vector<uint32_t>& b) { return a == b; }, false);
    }
}

static std::set<std::string> split(const char* s) {
  std::set<std::string> out; std::string cur;
  for (const char* p = s; ; ++p) { if (*p == ',' || *p == 0) { if (!cur.empty()) out.insert(cur); cur.clear(); if (!*p) break; } else cur += *p; }
  return out;
}

int main(int argc, char** argv) {
  std::vector<size_t> sizes; std::set<std::string> types = {"int64", "double", "record", "string", "strptr", "argsort"}, fams;
  int draws = 3;
  for (int i = 1; i < argc; ++i) {
    if (!std::strcmp(argv[i], "--types") && i + 1 < argc) types = split(argv[++i]);
    else if (!std::strcmp(argv[i], "--families") && i + 1 < argc) fams = split(argv[++i]);
    else if (!std::strcmp(argv[i], "--draws") && i + 1 < argc) draws = std::max(1, std::min(3, atoi(argv[++i])));
    else sizes.push_back(std::strtoull(argv[i], nullptr, 10));
  }
  if (sizes.empty()) sizes = {1000, 100000, 1000000};
  std::printf("type,family,n,algorithm,median_ms,ns_per_elem,ns_q1,ns_q3,comparisons,cmp_per_elem,samples,load_before,load_after\n");
  if (types.count("int64")) bench_type<int64_t>("int64", sizes, fams, draws);
  if (types.count("double")) bench_type<double>("double", sizes, fams, draws);
  if (types.count("record")) bench_type<Record>("record", sizes, fams, draws);
  if (types.count("string")) bench_type<std::string>("string", sizes, fams, draws);
  if (types.count("strptr")) bench_strptr(sizes, fams, draws);
  if (types.count("argsort")) bench_argsort(sizes, fams, draws);
}
