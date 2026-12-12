// Formulas typical of a mathematics paper. Their fingerprints are pinned in
// test.typ: a new Typst release that changes how it represents typeset
// content fails that test before marks change colour in users' documents.
#let vb(x) = math.bold(math.upright(x))
#let theorem(body) = figure(kind: "theorem", supplement: [Theorem], caption: [Title], body)
#let cases = (
  attach: $x_i^2 + y_(i j)'$,
  fraction: $frac(a, b + c) + a / b$,
  delimiters: $abs(hat(vb(S)) - vb(S)) <= norm(vb(E))_F$,
  sums: $sum_(e in cal(I)_h) vb(R)_e^TT vb(S)_e vb(R)_e + product_(k=1)^n k$,
  cases: $h := cases(0 quad &"if" m <= 1, 1 quad &"if" m = 2)$,
  matrix: $mat(1, 2; 3, 4) vec(x, y)$,
  operators: $op("Reduce")_(i j) (vb(v)) + max(a, b) + sin x$,
  accents: $tilde(x) + dot(y) + overline(z) + arrow(v)$,
  roots: $sqrt(x) + root(3, y)$,
  symbols: $epsilon <= gamma(h, u) quad ==> quad forall x in RR, x^2 >= 0$,
  text: $E_"loc" + x "if" x > 0$,
  statement: theorem[Suppose $b < norm(hat(S))_F$. Then $S != 0$ and @eq holds.],
)
