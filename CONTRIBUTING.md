# Contributing to QEDrift

Use [GitLab issues](https://gitlab.inria.fr/eocchipi/qedrift/-/issues)
for questions, bug reports and proposals. Include a small public example
and the versions of Typst, Rocq and Python. Remove any unpublished material.
Submit merge requests against main on GitLab. GitHub is a read-only mirror.
The maintainer reviews changes and publishes releases. Support is provided
on a best-effort basis.

## Try the worked example

With Guix, run the small [worked example](cli/tests/fixture) from a
checkout. The example includes one intentionally unlinked display.

```sh
git clone https://gitlab.inria.fr/eocchipi/qedrift.git
cd qedrift
guix shell -m manifest.scm
export PYTHONPATH="$PWD/cli/src"
cd cli/tests/fixture
python3 -m qedrift check --allow-pending
typst compile --root ../../.. main.typ example.pdf
python3 -m qedrift review
```

The example starts with four pending links. Compare the displays with the
Rocq statements before accepting any. After review, try changing a plus
sign in the display and recompiling the PDF. An amber mark will appear
without running Rocq.

## Run from source

The `qedrift` command is the Python package in [cli](cli); Pygments 2.18 or
later is its only dependency and is optional (syntax highlighting).

```sh
uv run --project path/to/qedrift/cli qedrift check
uv tool install path/to/qedrift/cli
PYTHONPATH=path/to/qedrift/cli/src python3 -m qedrift check   # without uv
```

The Typst package lives at the repository root, where Typst Universe and the
tests expect it. `cli/src/qedrift/typst` holds symbolic links to its files
(`typst.toml`, its entrypoint and the other `.typ` files, `LICENSE`,
`README.md`); the build follows them, so the wheel carries copies. A test checks
that the links match the package. `uv run --project cli qedrift package @local`
installs the working tree as `@local/qedrift:<version>`.

## Tests

Run the integration suite from the repository root.

```sh
guix shell -m manifest.scm -- env PYTHONPATH=cli/src python3 -m unittest discover -s cli/tests -v
tt run
```

The Typst package is tested with [Tytanic](https://github.com/typst-community/tytanic)
(`tt`, 0.4.1, which embeds Typst 0.15.1). CI pins the Linux download by
SHA-256. `tt update` regenerates reference images after an intended visual
change.

- `fingerprint`: layout, spacing and labels do not change a fingerprint; any
  change of symbol, argument, relation, prose or caption does.
- `fingerprint-pinned`: fingerprints of typical formulas, pinned. It fails when
  a Typst release changes how content is represented, before marks change
  colour in users' documents.
- `status`: the status table in [tests/status/cases.json](tests/status/cases.json),
  shared with the tool's tests so that both implementations agree.
- `no-certificate`: the document compiles and records its elements without a
  certificate (a project not yet checked).
- `marks`, `margins`: reference images of every mark, the summary, and margin
  set-ups (automatic, relative, two-sided, right side, inside a list).

The tool is tested with the standard library's `unittest`. The parsing and
status tests need nothing else. The end-to-end tests (skipped without `typst`
and `rocq` on the `PATH`) review a small fixture document and Rocq project in
[cli/tests/fixture](cli/tests/fixture), then edit either side: a formula, a
reflowed formula, the prose of a statement, a definition and an inductive type
used by statements, a proof, an `Admitted`, a renamed label, a Typst upgrade.
They also check that the document computes the same statuses as the tool.

When changing the review rules, add a regression case for edits that
invalidate a review and one for edits that preserve it. Check the shared
status cases and both sides of the certificate format. Explain any visual
reference updates in the merge request.

## How the tool works

`check` compiles a copy of the development under `.qedrift/` (only changed
modules) and loads [describe.v](cli/src/qedrift/describe.v), an Ltac2 script
that walks kernel terms: it reports each declaration's kind, type, body (when
transparent, by a single delta step) and the global references they contain,
in a small line protocol. Only `Print Assumptions` output is read as text, and
an unexpected format is an error. Declarations and their lines come from the
`.glob` files.

Typst and Rocq run at the same time. On the Rocq side `Print Assumptions`
dominates (it walks every proof a theorem depends on, the standard library
included) and is split across `jobs` processes.

The one-line text that `review` prints under a display equation comes from the
MathML of Typst's HTML export, which runs alongside the check. For this
`setup` tags labelled display equations, only when the tool compiles with
`--input qedrift-render`; documents are otherwise unaffected. The text follows
the MathML structure and the Unicode character database, with no symbol tables
of its own. Figures (theorems, algorithms) are shown as source only, since HTML
export may drop their layout. HTML export is experimental in Typst: if it
fails, the review says so and goes on without the text, which is never part of
a fingerprint.

The certificate records each accepted definition. Definitions that are linked
to labels themselves are only named in a review: their own review covers them.

## Releases

The version appears in `cli/pyproject.toml` and `typst.toml`; keep them equal
(a test and the release workflow check it). The tool ships the Typst package of
its own version, so documents import `@local/qedrift:<version>` after
`qedrift package @local`.

1. Bump both versions on main and run the tests.
2. Tag the commit: `git tag -a vX.Y.Z -m "QEDrift X.Y.Z"` and push the tag to
   GitLab.
3. The GitLab push mirror forwards the tag to GitHub, where
   [publish.yml](.github/workflows/publish.yml) checks that the tag matches the
   version, builds the CLI and uploads it to PyPI through Trusted Publishing.
   GitHub is used because PyPI does not accept self-hosted GitLab as a trusted
   publisher.

PyPI never accepts the same version twice, so a broken release is fixed with a
new version. The mirror does not overwrite a tag that already exists on GitHub:
never move a published tag.
