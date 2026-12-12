// One element in each state, and the summary page.
#import "/lib.typ" as proofmark
#set page(width: 12cm, height: auto, margin: (x: 2cm, y: 1cm))
#set math.equation(numbering: "(1)")

#let verified = $abs(hat(S) - S) <= E$
#let changed = $a + b$
#let statement = [Every $x$ satisfies $x = x$.]
#let theorem(body) = figure(kind: "theorem", supplement: [Theorem], caption: [Reflexivity], body)
#let reviewed(content) = (formula: proofmark.fingerprint(content), statement: "s", by: "Test")
#let entry(name, ..fields) = (
  declarations: ((name: "Paper." + name, kind: "Theorem", statement: "forall x, x = x", source: "Paper.v#L1"),),
  statement: "s", proved: true, ..fields.named(),
)
#let certificate = (prover: "Rocq (test)", typst: "test", entries: (
  verified: entry("verified", reviewed: reviewed(verified)),
  changed: entry("changed", reviewed: (formula: "0000000000000000", statement: "s")),
  never: entry("never"),
  admitted: entry("admitted", proved: false, axioms: ("Paper.admitted",)),
  theorem: entry("theorem", reviewed: reviewed(theorem(statement))),
))
#show: proofmark.setup.with(certificate, summary: true)

Verified:
#math.equation(block: true, verified.body) <verified>
Formula changed since review:
$ a + b $ <changed>
Never reviewed, on two lines:
$ sum_(i = 1)^n x_i \ <= c $ <never>
Not proved:
$ y $ <admitted>
#theorem(statement) <theorem>
Not linked:
$ z $ <unlinked>
