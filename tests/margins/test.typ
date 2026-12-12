// Marks stay in the margin for other page setups and on the right side.
#import "/lib.typ" as proofmark
#set math.equation(numbering: "(1)")
#let formula = $a = b$
#let certificate = (entries: (
  "eq-1": (declarations: (), statement: "s", proved: true,
           reviewed: (formula: proofmark.fingerprint(formula), statement: "s")),
  "eq-2": (declarations: (), statement: "s", proved: true),
  "eq-3": (declarations: (), statement: "s", proved: false),
  "eq-4": (declarations: (), statement: "s", proved: true),
))
#show: proofmark.setup.with(certificate, side: "right", size: 1em)

#set page(width: 10cm, height: 4cm, margin: auto)
Automatic margins.
#math.equation(block: true, formula.body) <eq-1>

#set page(margin: (inside: 1cm, outside: 2.5cm, y: 1cm))
Two-sided margins.
$ c = d $ <eq-2>

#set page(margin: 15%)
Relative margins, inside a list:
- $ e = f $ <eq-3>

#set page(margin: (inside: 1cm, outside: 2.5cm, y: 1cm))
Two-sided margins, odd page.
$ g = h $ <eq-4>
