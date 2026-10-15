// Compile probe: the header under -fno-exceptions (common in embedded/game/Google-style builds).
// Observed (portability defect): "cannot use 'throw' with exceptions disabled".
#include "../../saybrook.hpp"
#include <vector>
int main() { std::vector<int> v = {3, 1, 2}; saybrook::sort(v.begin(), v.end()); return v[0]; }
