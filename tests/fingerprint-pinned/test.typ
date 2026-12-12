// Fingerprints pinned with Typst 0.15.1. If this fails after a Typst upgrade,
// the new release represents some content differently: reviews of affected
// displays are kept only while their source text is unchanged (see `check`),
// and users must use the same Typst version locally and on typst.app. Update
// the values here once the change is understood.
#import "/lib.typ": fingerprint
#import "cases.typ": cases

#let pinned = (
  attach: "665a477b275007e0",
  fraction: "585582c8665099bb",
  delimiters: "69de546e17079b37",
  sums: "040fa7bf3c5a83c6",
  cases: "48e407b55fca49cc",
  matrix: "3120554445843f20",
  operators: "1df77db71eb7d7f2",
  accents: "027e80563fc80576",
  roots: "2cc8afb638fefd8c",
  symbols: "71f214fb3cfdf253",
  text: "026abb94189833df",
  statement: "6e0959096e6270f1",
)

#assert.eq(pinned.keys().sorted(), cases.keys().sorted())
#for (name, content) in cases {
  assert.eq(fingerprint(content), pinned.at(name),
    message: "fingerprint of `" + name + "` changed with Typst " + str(sys.version))
}
