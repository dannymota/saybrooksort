"""Is the C++ less() call *sequence* identical to the Python one, or only the multiset?

saybrook.py's docstring and design/spec.md say the C++ header performs "the identical sequence of
comparisons"; spec 'C++17 API' says the 8-way interleaving "does not change the set of comparisons".
This logs every less(a, b) call (keys = a random permutation, so a call is identified by its
argument pair) in both implementations and compares them as sequences and as multisets.
"""
import os
import random
import subprocess
from collections import Counter

from det_common import Saybrook, update_results, compile_cpp, SCRATCH, HERE


def main():
    b = compile_cpp(os.path.join(HERE, "det_trace.cpp"), os.path.join(SCRATCH, "det_trace"))
    rows = []
    for n in (14, 33, 100, 200, 1000, 20000):
        keys = list(range(n)); random.Random(1).shuffle(keys)
        kf = os.path.join(SCRATCH, "trace_keys_%d.txt" % n)
        open(kf, "w").write(" ".join(map(str, keys)))
        calls = []
        S = Saybrook(lambda a, c: (calls.append((a, c)), a < c)[1], seed=2026)
        S.sort(keys)
        out = subprocess.check_output([b, kf]).decode().split("\n")
        cc = [tuple(map(int, l.split())) for l in out if l.strip()]
        first = next((i for i, (p, q) in enumerate(zip(calls, cc)) if p != q), None)
        rows.append(dict(n=n, py_calls=len(calls), cpp_calls=len(cc), sequence_identical=(calls == cc),
                         multiset_identical=(Counter(calls) == Counter(cc)), first_differing_call_index=first))
        print(rows[-1])
    update_results("7_python_cpp_call_order", dict(
        claim="saybrook.py docstring / spec: C++ performs the identical *sequence* of comparisons",
        rows=rows,
        verdict=("multiset (and count) identical for every n; sequence differs once an admission round has >= 8 "
                 "members (8-way interleaved lower_bound in saybrook.hpp admit()) -- only observable with a "
                 "stateful/inconsistent comparator")))


if __name__ == "__main__":
    main()
