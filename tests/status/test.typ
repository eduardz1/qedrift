// The status table is shared with the command-line tool's tests
// (cli/tests/test_proofmark.py), so that both implementations agree.
#import "/lib.typ": status

#for c in json("cases.json") {
  assert.eq(status(c.entry, c.live), c.status, message: c.case)
}
