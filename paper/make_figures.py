"""Figures for the paper (SVG, light theme, print).  <venv>/bin/python paper/make_figures.py

Palette: the validated reference categorical order (slot 1 blue = Saybrook, which is
also Saybrook College's colour; 2 orange; 3 aqua; 4 yellow; 5 magenta; 6 green).
"""
import csv
import json
import math
import os
import sys
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "analysis"))
OUT = os.path.join(ROOT, "paper", "figures")
RES = os.path.join(ROOT, "analysis", "results")

C = {"saybrook": "#2a78d6", "timsort": "#eb6834", "std::sort": "#1baf7a", "std::stable_sort": "#eda100",
     "msbi32": "#e87ba4", "msbi128": "#008300"}
LABEL = {"saybrook": "Saybrook sort", "timsort": "TimSort (CPython)", "std::sort": "std::sort (libc++)",
         "std::stable_sort": "std::stable_sort (libc++)", "msbi32": "merge sort + bin. insertion (32)",
         "msbi128": "merge sort + bin. insertion (128)"}
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "svg.fonttype": "none", "lines.linewidth": 2.0,
})


def lf(n):
    return math.lgamma(n + 1) / math.log(2)


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name), bbox_inches="tight")
    if os.environ.get("PREVIEW_DIR"):
        fig.savefig(os.path.join(os.environ["PREVIEW_DIR"], name.replace(".svg", ".png")), bbox_inches="tight", dpi=150)
    plt.close(fig)
    print("wrote", name)


# ---------------------------------------------------------------- 1. comparisons vs n
def fig_comparisons():
    acc = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(RES, "kappa_curve.csv"))):
        n = int(r["n"]); acc[(r["algorithm"], n)].append(float(r["comparisons"]))
    from exact import make
    Cx = make()
    nx = sorted({int(round(10 ** (3 + i / 40))) for i in range(0, 121)})
    kx = [(Cx(n) - lf(n)) / n for n in nx]
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    ax.plot(nx, kx, color=C["saybrook"], lw=1.1, ls="--", label="Saybrook sort, exact recurrence (flat)")
    for key in ["saybrook", "timsort", "msbi32", "msbi128"]:
        ns = sorted(n for (a, n) in acc if a == key)
        ks = [(sum(acc[(key, n)]) / len(acc[(key, n)]) - lf(n)) / n for n in ns]
        ax.plot(ns, ks, color=C[key], marker="o", ms=4.5, label=LABEL[key] + (" (measured)" if key == "saybrook" else ""))
    ax.axhline(0, color=MUTED, lw=1.0, ls=":")
    ax.text(1.05e3, 0.004, "information-theoretic bound  log₂ n!", color=MUTED, fontsize=7.5, va="bottom")
    ax.set_xscale("log")
    ax.set_xlabel("n (random permutations; 5 inputs per n, Saybrook 10 seeds each)")
    ax.set_ylabel("(comparisons − log₂ n!) / n")
    ax.set_ylim(-0.01, 0.2)
    ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0), fontsize=7.5)
    save(fig, "comparisons.svg")


# ---------------------------------------------------------------- 2. input invariance
def fig_invariance():
    d = defaultdict(list)
    n = 20000
    for r in csv.DictReader(open(os.path.join(RES, "invariance_samples.csv"))):
        d[(r["family"], r["algorithm"])].append(int(r["comparisons"]) / n)
    fams = ["random", "random_dups", "few_unique", "all_equal", "sorted", "reversed", "nearly_sorted",
            "sorted+tail", "organ_pipe", "sawtooth", "random_runs", "interleaved8", "outward", "block_shuffled"]
    fig, ax = plt.subplots(figsize=(6.6, 2.9))
    xs = range(len(fams))
    sb = [d[(f, "saybrook")] for f in fams]
    bp = ax.boxplot(sb, positions=list(xs), widths=0.5, whis=(0, 100), patch_artist=True, showfliers=False,
                    medianprops=dict(color=C["saybrook"], lw=1.2), boxprops=dict(facecolor=C["saybrook"], edgecolor=C["saybrook"]),
                    whiskerprops=dict(color=C["saybrook"]), capprops=dict(color=C["saybrook"]))
    ax.plot([], [], color=C["saybrook"], lw=6, label="Saybrook sort (1,000 seeds per input; min–max)")
    for key, mk in (("std::sort", "o"), ("std::stable_sort", "D")):
        ax.scatter(list(xs), [d[(f, key)][0] for f in fams], color=C[key], marker=mk, s=22, zorder=3,
                   edgecolor="white", linewidth=0.6, label=LABEL[key])
    ax.set_xticks(list(xs))
    ax.set_xticklabels([f.replace("_", " ") for f in fams], rotation=40, ha="right")
    ax.set_ylabel("comparisons / n   (n = 20,000)")
    ax.legend(loc="upper left", fontsize=7.5, ncol=3, bbox_to_anchor=(0, 1.16))
    m = sum(map(sum, sb)) / sum(map(len, sb))
    ax.annotate(f"Saybrook: {m:.3f} ± 0.005 on every input", xy=(8, m), xytext=(8.6, 39), fontsize=7.5, color=INK,
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.7))
    save(fig, "invariance.svg")


# ---------------------------------------------------------------- 3. deterministic deals
def fig_ablation():
    det = json.load(open(os.path.join(RES, "deterministic.json")))["3_doob_ablation"]
    tab = det["ratio_to_random_deal_vs_n"]
    fig, ax = plt.subplots(figsize=(4.6, 2.5))
    keys = list(tab.keys()) if isinstance(tab, dict) else []
    colors = [C["timsort"], C["std::sort"], C["std::stable_sort"], C["msbi32"]]
    for k, col in zip(keys, colors):
        v = tab[k]
        if isinstance(v, dict):
            pts = sorted((int(float(a)), float(b)) for a, b in v.items() if _isnum(b))
        else:
            continue
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=col, marker="o", ms=4, label=k.replace("_", " "))
    ax.axhline(1.0, color=C["saybrook"], lw=2.0, label="random deal (Saybrook sort)")
    ax.set_xscale("log")
    ax.set_xlabel("n")
    ax.set_ylabel("comparisons relative to random deal")
    ax.legend(fontsize=7.2, loc="upper left")
    save(fig, "ablation.svg")


def _isnum(x):
    try:
        float(x); return True
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------- 4. wall clock
def fig_walltime():
    v2 = os.path.join(RES, "bench_v2.csv")
    path = v2 if os.path.exists(v2) and os.path.getsize(v2) > 200 else os.path.join(RES, "bench_v1_superseded.csv")
    if not os.path.exists(path):
        print("no bench data yet"); return
    rows = [r for r in csv.DictReader(open(path)) if r["family"] == "random"]
    types = [t for t in ["int64", "record", "strptr", "argsort", "string", "double"] if any(r["type"] == t for r in rows)]
    algs = ["saybrook", "std::sort", "std::stable_sort", "msbi32", "std::sort(default)"]
    cols = 3
    nrows = math.ceil(len(types) / cols)
    fig, axes = plt.subplots(nrows, cols, figsize=(7.0, 2.2 * nrows), squeeze=False)
    TT = {"int64": "int64", "record": "16-byte record", "strptr": "pointer to string", "argsort": "argsort (index → key table)",
          "string": "std::string", "double": "double"}
    for k, t in enumerate(types):
        ax = axes[k // cols][k % cols]
        for a in algs:
            pts = sorted((int(r["n"]), float(r["ns_per_elem"]), float(r.get("ns_q1") or r["ns_per_elem"]),
                          float(r.get("ns_q3") or r["ns_per_elem"])) for r in rows if r["type"] == t and r["algorithm"] == a)
            if not pts:
                continue
            key = "std::sort" if a == "std::sort(default)" else a
            xs = [p[0] for p in pts]
            ax.plot(xs, [p[1] for p in pts], color=C[key], marker="o" if a != "std::sort(default)" else None, ms=3.5,
                    lw=1.6 if a != "std::sort(default)" else 1.2, ls="-" if a != "std::sort(default)" else "--",
                    label=LABEL[a] if a in LABEL else "std::sort, default comparator")
            ax.fill_between(xs, [p[2] for p in pts], [p[3] for p in pts], color=C[key], alpha=0.15, lw=0)
        ax.set_xscale("log")
        ax.set_title(TT[t], fontsize=8.5, color=INK, loc="left")
        ax.set_ylim(bottom=0)
        if k % cols == 0: ax.set_ylabel("ns per element")
        if k // cols == nrows - 1: ax.set_xlabel("n (random input)")
    for k in range(len(types), nrows * cols):
        axes[k // cols][k % cols].axis("off")
    hs, ls = [], []
    for ax in axes.flat:
        for h, l in zip(*ax.get_legend_handles_labels()):
            if l not in ls: hs.append(h); ls.append(l)
    fig.legend(hs, ls, loc="upper center", ncol=3, fontsize=7.5, bbox_to_anchor=(0.5, 1.07))
    fig.tight_layout()
    save(fig, "walltime.svg")


if __name__ == "__main__":
    fig_comparisons()
    fig_invariance()
    fig_ablation()
    fig_walltime()
