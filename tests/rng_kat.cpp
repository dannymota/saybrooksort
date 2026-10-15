// Prints a known-answer stream of the C++ generator for tests/test_rng.py.
#include "../saybrook.hpp"
#include <cstdio>
int main() {
  const uint64_t ms[] = {3ull, 14ull, (1ull << 63) + 1, ~0ull, (1ull << 32) + 7};
  for (uint64_t seed : {0ull, 1ull, 2026ull, ~0ull}) {
    saybrook::Rng r(seed);
    for (int i = 0; i < 200; i++) std::printf("%llu\n", (unsigned long long)r.next64());
    for (uint64_t m : ms) for (int i = 0; i < 500; i++) std::printf("%llu\n", (unsigned long long)r.bounded(m));
  }
}
