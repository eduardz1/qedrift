#import "../../../lib.typ" as qedrift
#set math.equation(numbering: "(1)")
#show: qedrift.setup.with(json("qedrift.json"), summary: true)

$
  "double"(n) := n + n
$ <double-def>

$
  "even"("double"(n)) = "true"
$ <double-even>

$
  "double"(n) = 2 n
$ <relation-ok>

#figure(kind: "theorem", supplement: [Theorem], caption: [Areas])[
  A square of side $w$ has the area of a $w times w$ rectangle.
] <area-theorem>

$
  x
$ <unlinked>
