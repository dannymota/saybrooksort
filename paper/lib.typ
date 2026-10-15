// Shared helpers for the Saybrook sort paper (Typst).
#let thm-counter = counter("thm")

#let _env(kind, name, body, fill: none) = {
  thm-counter.step()
  block(width: 100%, inset: (x: 0pt, y: 3pt), breakable: true)[
    #text(weight: "bold")[#kind #context thm-counter.display()]#if name != none [ #text(weight: "bold")[(#name)]]. #h(2pt)
    #if kind == "Theorem" or kind == "Lemma" or kind == "Corollary" { emph(body) } else { body }
  ]
}

#let theorem(name: none, body) = _env("Theorem", name, body)
#let lemma(name: none, body) = _env("Lemma", name, body)
#let corollary(name: none, body) = _env("Corollary", name, body)
#let definition(name: none, body) = _env("Definition", name, body)
#let remark(name: none, body) = _env("Remark", name, body)

#let proof(body) = block(width: 100%, inset: (y: 2pt), breakable: true)[
  _Proof._ #body #h(1fr) $square$
]

// Notation shortcuts
#let prec = $prec$
#let lb = $"LB"$
#let E = $bb(E)$
#let Pr = $bb(P)$
