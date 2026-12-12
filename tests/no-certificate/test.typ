// Without a certificate (a fresh project, or one never checked) the document
// compiles, draws no marks and still records every labelled element.
#import "/lib.typ" as proofmark
#show: proofmark.setup.with(none, summary: true)
#set math.equation(numbering: "(1)")

$ x + y $ <first>
#figure(kind: "theorem", supplement: [Theorem], caption: [T])[Text.] <second>
$ z $

#context {
  let records = query(<proofmark-probes>)
  assert.eq(records.len(), 1)
  let record = records.first().value
  assert.eq(record.map(r => r.label), ("first", "second"))
  assert.eq(record.map(r => r.kind), ("equation", "theorem"))
  assert(record.all(r => r.status == none))
}
