// Standalone wrapper to compile-check paper/proofs.typ:
//   <venv>/bin/python -c "import typst; typst.compile('paper/proofs_check.typ', output='build/proofs.pdf', root='.')"
#import "lib.typ": *
#set page(paper: "us-letter", margin: 1in)
#set text(size: 10.5pt)
#set heading(numbering: "1.1")
#set math.equation(numbering: "(1)")
#include "proofs.typ"
