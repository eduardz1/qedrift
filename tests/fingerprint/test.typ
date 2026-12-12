// Fingerprints ignore layout and labels but notice any change of content.
#import "/lib.typ": fingerprint

#let same(a, b, why) = assert.eq(fingerprint(a), fingerprint(b), message: why)
#let differ(a, b, why) = assert.ne(fingerprint(a), fingerprint(b), message: why)

// Layout only.
#same($a + b$, $a+b$, "spaces")
#same($a + b = c$, $a + b \
  & = c$, "line breaks and alignment points")
#same($x^2$, math.equation(block: true, $x^2$.body), "inline and block")
#same($(a + b) c$, $(a+b)c$, "spaces around groups")

// Labels and grouping.
#let theorem(body, caption: [Title]) = figure(kind: "theorem", supplement: [Theorem], caption: caption, body)
#same(theorem[A $x$ <inner> B], theorem[A $x$ B], "labels inside a statement")
#same(theorem[#[A #[nested]] text], theorem[A #[nested] text], "nested sequences")

// Content.
#differ($a + b$, $a - b$, "operator")
#differ($hat(S)$, $S$, "accent")
#differ($x_1$, $x^1$, "subscript or superscript")
#differ($bold(E)$, $E$, "bold")
#differ($a b$, $a + b$, "inserted operator")
#differ($frac(a, b)$, $frac(b, a)$, "argument order")
#differ($a <= b$, $a < b$, "relation")
#differ(theorem[A $x$ B], theorem[A $y$ B], "formula in a statement")
#differ(theorem[For all $x$.], theorem[For some $x$.], "prose of a statement")
#differ(theorem(caption: [One])[A], theorem(caption: [Two])[A], "caption of a statement")
