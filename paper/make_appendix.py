"""Build paper/proofs_body.typ from paper/proofs.typ for the appendix:
drop the file's own top-level heading so its '==' sections become A.1, A.2, ... under 'Proofs'."""
import os, re
ROOT = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(ROOT, "proofs.typ")).read()
lines = src.split("\n")
out, dropped = [], False
for ln in lines:
    if not dropped and re.match(r"^= ", ln):
        dropped = True
        continue
    out.append(ln)
open(os.path.join(ROOT, "proofs_body.typ"), "w").write("\n".join(out))
print("proofs_body.typ written; dropped top heading:", dropped)
