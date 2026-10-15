"""C++ side of check (1) under the strongest adversary.

The C++ header makes exactly the same sequence of less() calls as saybrook.py, so the answer
sequence produced by the Python greedy (inconsistent, cost-maximising) adversary can be replayed
verbatim into saybrook.hpp: if the call sequences are identical, the C++ run consumes exactly
the recorded answers and reports the same count.  The C++ driver is also built with
AddressSanitizer + UndefinedBehaviorSanitizer and run on the replayed adversary and on random-bit,
NaN and intransitive comparators (memory safety under inconsistent comparators).
"""
import json
import math
import os
import subprocess
import sys
from array import array

from det_common import Saybrook, update_results, compile_cpp, bound_W, SCRATCH, HERE
import det_worst_case as WC

sys.setrecursionlimit(10000)


def main():
    src = os.path.join(HERE, "det_wc_cpp.cpp")
    b_opt = compile_cpp(src, os.path.join(SCRATCH, "det_wc_cpp"))
    b_san = compile_cpp(src, os.path.join(SCRATCH, "det_wc_cpp_san"),
                        ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-g", "-O1"])
    rows = []
    for n, alpha in ((33, 256), (200, 256), (1000, 256), (7154, 256), (10000, 256), (100000, 256),
                     (10000, 1), (100000, 1)):
        seed = 2026
        ans = bytearray()
        triples = array("q")
        rec_g = make_recording_greedy(ans, triples)
        S = Saybrook(rec_g, seed=seed, ALPHA=alpha)
        S.sort(list(range(n)))
        C_py = S.cmp
        assert C_py == WC.make_W(ALPHA=alpha)(n), (n, alpha)
        path = os.path.join(SCRATCH, "greedy_ans_%d_%d.bin" % (n, alpha))
        with open(path, "wb") as f:
            f.write(bytes(ans))
        tpath = os.path.join(SCRATCH, "greedy_triples_%d_%d.bin" % (n, alpha))
        with open(tpath, "wb") as f:
            triples.tofile(f)
        res = {}
        for tag, b in (("pairs_opt", b_opt), ("pairs_asan_ubsan", b_san)):
            out = subprocess.run([b, "pairs", tpath, str(n), str(seed), str(alpha), "4096", "1"],
                                 capture_output=True, text=True)
            toks = out.stdout.split()
            res[tag] = dict(rc=out.returncode, C=int(toks[0]) if toks else None,
                            perm_ok=bool(int(toks[2])) if len(toks) > 2 else None,
                            consumed_exactly=bool(int(toks[5])) if len(toks) > 5 else None,
                            stderr_tail=out.stderr[-300:])
        for tag, b in (("seq_opt", b_opt),):
            out = subprocess.run([b, "replay", path, str(n), str(seed), str(alpha), "4096", "1"],
                                 capture_output=True, text=True)
            toks = out.stdout.split()
            res[tag] = dict(rc=out.returncode, C=int(toks[0]) if toks else None,
                            perm_ok=bool(int(toks[2])) if len(toks) > 2 else None,
                            consumed_exactly=bool(int(toks[5])) if len(toks) > 5 else None,
                            stderr_tail=out.stderr[-300:])
        rows.append(dict(n=n, ALPHA=alpha, C_py=C_py, C_over_nlogn=round(C_py / (n * math.log2(n)), 4),
                         within_bound=C_py <= bound_W(n), cpp=res,
                         pair_keyed_replay_identical=all(r["C"] == C_py and r["consumed_exactly"] and r["rc"] == 0
                                                         for t, r in res.items() if t.startswith("pairs")),
                         call_order_replay_identical=(res["seq_opt"]["C"] == C_py and res["seq_opt"]["consumed_exactly"])))
        print(rows[-1])
    san = []
    for args in (["rand", 100000, 500, 1, 2, 256, 4096, 1], ["rand", 100000, 100, 2, 3, 256, 4096, 0],
                 ["rand", 100000, 900, 3, 4, 1, 4096, 0], ["nan", 100000, 500, 1, 256, 4096, 1],
                 ["nan", 100000, 100, 2, 256, 4096, 0], ["cyc", 100000, 1, 256, 4096, 0], ["cyc", 50000, 2, 1, 4096, 0]):
        out = subprocess.run([b_san] + [str(a) for a in args], capture_output=True, text=True)
        toks = out.stdout.split()
        san.append(dict(args=args, rc=out.returncode, C=int(toks[0]) if toks else None,
                        perm_ok=bool(int(toks[2])) if len(toks) > 2 else None, stderr_tail=out.stderr[-300:]))
        print(san[-1])
    update_results("1b_cpp_adversary_replay_and_sanitizers", dict(
        note=("saybrook.hpp makes the same multiset of less() calls as saybrook.py (same count, RNG draws, output) "
              "but NOT in the same order (8-way interleaved searches/classification), so a call-order replay "
              "of a stateful comparator diverges; a replay keyed by the (a, b) argument pair reproduces the run."),
        greedy_replay=rows,
        all_pair_keyed_identical=all(r["pair_keyed_replay_identical"] for r in rows),
        call_order_replay_identical_ns=[r["n"] for r in rows if r["call_order_replay_identical"]],
        sanitizer_runs=san, sanitizers_clean=all(s["rc"] == 0 and s["perm_ok"] for s in san)))


def make_recording_greedy(ans, triples=None):
    """Same decision rules as det_worst_case.make_greedy, and records every answer."""
    gf = sys._getframe

    def less(u, v):
        f2 = gf(2)
        n2 = f2.f_code.co_name
        if n2 == "say":
            loc = f2.f_locals
            if "i" not in loc:
                r = False
            else:
                r = loc["i"] + 1 == loc["n"] - 1
            ans.append(1 if r else 0)
            if triples is not None:
                triples.extend((u, v, int(r)))
            return r
        x, y = f2.f_locals["x"], f2.f_locals["y"]
        f3 = gf(3)
        n3 = f3.f_code.co_name
        if n3 == "lower_bound":
            D = False
        elif n3 == "msort":
            l3 = f3.f_locals
            D = (l3["hi"] - l3["j"]) > (l3["mid"] - l3["i"])
        elif n3 == "say":
            l3 = f3.f_locals
            D = (l3["je"] - l3["j"]) > (l3["ie"] - l3["i"]) if "ie" in l3 else False
        else:
            raise RuntimeError(n3)
        r = (not D) if x[1] < y[1] else D
        ans.append(1 if r else 0)
        if triples is not None:
            triples.extend((u, v, int(r)))
        return r
    return less


if __name__ == "__main__":
    main()
