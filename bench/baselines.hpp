// Baseline: stable top-down merge sort with binary-insertion leaves of size <= LEAF
// (the classical comparison-efficient stable sort; cf. Edelkamp-Weiss-Wild 2020, Thm 9.1).
// Ping-pong buffers: each level merges from one buffer into the other, no copy-back per merge.
#pragma once
#include <cstddef>
#include <iterator>
#include <utility>
#include <vector>

namespace baselines {

template <class T, class Less>
void bins_leaf(T* a, size_t n, Less& less) {  // stable binary insertion
  for (size_t i = 1; i < n; i++) {
    T x = std::move(a[i]);
    size_t lo = 0, len = i;  // upper_bound: first position with x < a[pos]
    while (len > 0) {
      size_t half = len >> 1;
      if (less(x, a[lo + half])) len = half;
      else { lo += half + 1; len -= half + 1; }
    }
    for (size_t j = i; j > lo; j--) a[j] = std::move(a[j - 1]);
    a[lo] = std::move(x);
  }
}

template <class T, class Less>
void merge_into(T* src, size_t mid, size_t n, T* dst, Less& less) {
  size_t i = 0, j = mid, w = 0;
  while (i < mid && j < n) {
    if (less(src[j], src[i])) dst[w++] = std::move(src[j++]);
    else dst[w++] = std::move(src[i++]);
  }
  while (i < mid) dst[w++] = std::move(src[i++]);
  while (j < n) dst[w++] = std::move(src[j++]);
}

// Sorts the n items of a; the result ends in a (into_b = false) or in b (into_b = true).
template <class T, class Less>
void msbi_rec(T* a, T* b, size_t n, size_t leaf, bool into_b, Less& less) {
  if (n <= leaf) {
    bins_leaf(a, n, less);
    if (into_b) for (size_t k = 0; k < n; k++) b[k] = std::move(a[k]);
    return;
  }
  size_t mid = n / 2;
  msbi_rec(a, b, mid, leaf, !into_b, less);            // halves end in the other buffer
  msbi_rec(a + mid, b + mid, n - mid, leaf, !into_b, less);
  if (into_b) merge_into(a, mid, n, b, less);
  else merge_into(b, mid, n, a, less);
}

template <class RandomIt, class Less>
void msbi_sort(RandomIt first, RandomIt last, Less less, size_t leaf = 32) {
  using T = typename std::iterator_traits<RandomIt>::value_type;
  size_t n = (size_t)std::distance(first, last);
  if (n < 2) return;
  std::vector<T> a(std::make_move_iterator(first), std::make_move_iterator(last)), b(n);
  msbi_rec(a.data(), b.data(), n, leaf, false, less);
  std::move(a.begin(), a.end(), first);
}

}  // namespace baselines
