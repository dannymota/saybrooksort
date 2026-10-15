"""Write analysis/results/PROVENANCE.md: SHA-256 of the implementation and harness files, and the
modification time of every result file, so each number in the paper can be tied to a code version.

    python3 analysis/provenance.py
"""
import datetime
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = ["saybrook.py", "saybrook.hpp", "inputs.py", "bench/bench.cpp", "bench/baselines.hpp", "bench/inputs.hpp",
        "bench/py_compare.py", "analysis/exact.py", "analysis/kappa_driver.cpp", "analysis/invariance_samples.cpp",
        "video/traced.py", "video/render.py", "paper/make_figures.py", "paper/make_results.py", "paper/proofs.typ"]


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()


def mtime(p):
    return datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(ROOT, p))).strftime("%Y-%m-%d %H:%M:%S")


lines = ["# Provenance", "", f"Generated {datetime.datetime.now():%Y-%m-%d %H:%M:%S}.", "", "## Code (SHA-256)", "",
         "| file | sha256 | modified |", "|---|---|---|"]
for p in CODE:
    if os.path.exists(os.path.join(ROOT, p)):
        lines.append(f"| `{p}` | `{sha(p)[:16]}…` | {mtime(p)} |")
lines += ["", "## Results", "", "| file | modified | sha256 |", "|---|---|---|"]
rd = os.path.join(ROOT, "analysis", "results")
for f in sorted(os.listdir(rd)):
    if f.endswith((".json", ".csv", ".txt")):
        p = os.path.join("analysis", "results", f)
        lines.append(f"| `{p}` | {mtime(p)} | `{sha(p)[:16]}…` |")
for p in ["saybrook_sort.mp4", "paper/saybrook_sort.pdf"]:
    if os.path.exists(os.path.join(ROOT, p)):
        lines.append(f"| `{p}` | {mtime(p)} | `{sha(p)[:16]}…` |")
lines += ["", "Comparison counts depend only on the code and the seed, not on machine load. Wall-clock files record the",
          "load average per configuration (`bench_v2*.csv`) or at the start of the run (`bench_env.txt`)."]
open(os.path.join(rd, "PROVENANCE.md"), "w").write("\n".join(lines) + "\n")
print("wrote analysis/results/PROVENANCE.md")
