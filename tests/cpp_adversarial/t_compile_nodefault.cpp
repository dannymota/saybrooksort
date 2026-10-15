// Compile probe: a trivially copyable element type without a default constructor.
// std::sort / std::stable_sort accept it; saybrook::sort takes direct mode (trivially
// copyable, sizeof <= 32) and then needs Item to be default-constructible
// (A.resize(n), std::vector<Item> tree(nb)).
// Expected: compiles. Observed (defect): compile error.
#include "../../saybrook.hpp"
#include <algorithm>
#include <cstdio>
#include <type_traits>
#include <vector>

struct Point { int x, y; Point(int a, int b) : x(a), y(b) {} };
static_assert(std::is_trivially_copyable_v<Point> && !std::is_default_constructible_v<Point>, "probe premise");

int main() {
  std::vector<Point> v = {{3, 0}, {1, 1}, {2, 2}, {1, 3}};
  auto by_x = [](const Point& a, const Point& b) { return a.x < b.x; };
  std::stable_sort(v.begin(), v.end(), by_x);  // fine
  saybrook::sort(v.begin(), v.end(), by_x);    // defect: does not compile
  std::printf("%d %d %d %d\n", v[0].x, v[1].x, v[2].x, v[3].x);
}
