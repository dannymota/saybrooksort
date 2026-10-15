"""Re-run every probabilistic check in order and rebuild analysis/results/probabilistic.json.

    <venv>/bin/python analysis/checks/run_all.py          # ~15-25 min on 8 workers (SB_WORKERS)

Scripts (each writes its own section of the JSON):
  invariance.py           Theorem I (C++ fast path, 17 input families, KS/AD vs 'random') + probe cost
  balance.py              Theorem A (chi-square over all balanced labelings; K=14 marginals) + transfers
  balance_calibration.py  null calibration of the Theorem A chi-square z-scores
  exact_check.py          Theorem T (flat mean vs exact recurrence), Theorem K (blocked vs flat), Theorem V
  lemma_m.py              Lemma M (compositions, occupancy law, tails, member gaps) + per-round law
  blocks.py               Theorem B block-size law and tails, KL size bias, max collision group
  followup.py             blocked-minus-flat sweep, n=1e7 rerun, BALANCE replications, variance tails
  summarize.py            'claims' section: one verdict per claim with the key numbers
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for s in ["invariance.py", "balance.py", "balance_calibration.py", "exact_check.py", "lemma_m.py",
          "blocks.py", "followup.py", "summarize.py"]:
    print("==>", s, flush=True)
    subprocess.check_call([sys.executable, os.path.join(HERE, s)], cwd=HERE)
