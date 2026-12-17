# Proofmark

[![GitLab CI](https://gitlab.inria.fr/eocchipi/proofmark/badges/main/pipeline.svg)](https://gitlab.inria.fr/eocchipi/proofmark/-/pipelines)

[Source](https://gitlab.inria.fr/eocchipi/proofmark) · [Issues](https://gitlab.inria.fr/eocchipi/proofmark/-/issues) · [GitHub mirror](https://github.com/eduardz1/proofmark)

Proofmark links labelled equations, theorems and algorithms in a Typst
manuscript to Rocq declarations. Rocq checks the proof. A human checks
whether the formal statement expresses the claim in the manuscript.
Proofmark tracks when that review needs to be repeated.

| Mark | Meaning |
|---|---|
| filled green check | proved, reviewed, and neither the formula nor the formal statement changed since |
| outlined amber check | proved, but the formula or the formal statement changed since the last review (or never reviewed) |
| dashed grey ring | not proved: missing, admitted, or relying on an axiom outside the allowlist |

## Try it

With Guix, run the small [worked example](cli/tests/fixture) from this
repository. The example includes one intentionally unlinked display.

```sh
git clone https://gitlab.inria.fr/eocchipi/proofmark.git
cd proofmark
guix shell -m manifest.scm
export PYTHONPATH="$PWD/cli/src"
cd cli/tests/fixture
python3 -m proofmark check --allow-pending
typst compile --root ../../.. main.typ example.pdf
python3 -m proofmark review
```

The example starts with four pending links. Compare the displays with the
Rocq statements before accepting any. After review, try changing a plus
sign in the display and recompiling the PDF. An amber mark will appear
without running Rocq. Use `proofmark check --frozen` in CI to check both
sides against the committed certificate.

## Install from source

Use a Git submodule inside the document root to pin the Typst code and
CLI together. Run these commands from your document repository.

```sh
git submodule add https://gitlab.inria.fr/eocchipi/proofmark.git packages/proofmark
uv tool install ./packages/proofmark/cli
```

Commit the submodule pointer and .gitmodules. Other contributors can
run `git submodule update --init`. To run directly from the pinned
source, use `uv run --project packages/proofmark/cli proofmark --help`.
The CLI needs Python 3.11+, Typst and Rocq. Tests use Typst 0.15 and
Rocq 9.2. No Typst Universe or PyPI publication is required.

## How a link is made

There is no mapping file. A label is linked to the declarations of the
formal *paper module* whose name is the label with `-`, `:` and `.` replaced
by `_`. A suffix `__part` attaches more declarations to the same label:

```typst
$
  abs(hat(vb(S)) - vb(S)) <= vb(E)_S := vb(E)_"loc" + vb(E)_"asm".
$ <global-assembly-envelope>
```

```coq
(* Paper.v *)
Definition global_assembly_envelope__E_S h u t := E_loc t + E_asm h u t.
Theorem global_assembly_envelope op u h t : ... ->
  mag (sub (computed op t) (reference t)) <= global_assembly_envelope__E_S h u t.
Proof. intros. apply global_assembly; assumption. Qed.
```

Restating each result in the paper module, in the paper's terms, keeps the
comparison short: a reviewer reads the display and a few lines of Rocq side by
side.

## What keeps the two sides in step

- **Formula fingerprint**: computed by Typst from the typeset content of the
  display (or the body and caption of a figure). Spacing and line breaks are
  ignored, so reflowing a formula keeps its review.
- **Statement fingerprint**: computed by the tool from the declaration's type
  (theorems) or definition (definitions), printed with all implicit arguments
  and fully qualified names. It also covers every definition and inductive
  type in the development that the statement refers to, found by walking
  kernel terms, transitively. Proof changes do not affect it.
- **Review**: `proofmark review` shows the display source and the formal
  statement side by side (with diffs since the previous review) and records
  both fingerprints. A change on either side invalidates the review.
- **Orphans**: a paper-module declaration with no matching label fails the check,
  so deleting or renaming a display requires changing the formal side too.

The tool writes everything to a certificate (`proofmark.json`) that you commit.
The document reads it and needs no prover: on typst.app, editing a linked
formula turns its mark amber immediately, because Typst computes the formula
fingerprint itself.

## Use in a document

```typst
#import "/packages/proofmark/lib.typ" as proofmark
#show: proofmark.setup.with(
  json("proofmark.json"),
  marks: true,          // false for submission
  summary: true,        // append a table of formal statements
  link: "https://gitlab.example.org/me/paper/-/blob/main/",  // optional
)
```

Marks are drawn in the page foreground (which `setup` replaces), so they do
not change the layout. `kinds` restricts which figure kinds can be linked;
`side`, `gutter` and `size` place the marks.

## The tool

The `proofmark` command is a Python package in [cli](cli) (Python 3.11 or
later; Pygments 2.18 or later for syntax highlighting, optional) and needs
Typst and the prover on the `PATH`. Run it
with uv, or install it:

```sh
uv run --project path/to/proofmark/cli proofmark check
uv tool install path/to/proofmark/cli        # then simply: proofmark check
PYTHONPATH=path/to/proofmark/cli/src python3 -m proofmark check   # without uv
```

Configure it with a `proofmark.toml` next to the document:

```toml
document = "main.typ"
root = "."
certificate = "proofmark.json"

[rocq]
directory = "rocq"
logical-path = "Hawen"
modules = ["Paper"]
allowed-axioms = "rocq/allowed-axioms.txt"
prelude = ["From Stdlib Require Import Reals.", "Open Scope R_scope."]
# jobs = 8   # Rocq processes at once (default: number of CPUs, at most 8)
```

```sh
proofmark check            # build, refresh the certificate, report; exit 1 on problems
proofmark check --frozen   # in CI: also fail if the committed certificate is stale
proofmark review           # review pending links interactively
proofmark review LABEL...  # review given links again
proofmark status           # report without the prover
```

`review` shows each pair framed, with the Typst source numbered from its file
and both sides syntax-highlighted, and diffs against the last review when one
exists. Colors are used on a terminal; `--color always|never` and `NO_COLOR`
override that.

Under the source of a display equation, `review` also shows it as one line of
text (`‖Ŝ − S‖_F / ‖S‖_F ≤ b / (‖Ŝ‖_F − b)`), read from the MathML of Typst's
HTML export, which runs alongside the check. For this `setup` tags labelled
display equations, only when the tool compiles with `--input
proofmark-render`; documents are otherwise unaffected. The text follows the
MathML structure and the Unicode character database, with no symbol tables of
its own. Figures (theorems, algorithms) are shown as source only, since HTML
export may drop their layout. HTML export is experimental in Typst: if it
fails, the review says so and goes on without the text, which is never part of
a fingerprint.

Below the formal statement, `review` lists the definitions of the development
that it uses (directly or through other definitions), in the order they are
mentioned, so that the statement can be read without opening the sources.
Accepting a pair accepts the definitions shown with it. The certificate
records each accepted definition, and later reviews show a definition again
only if it changes, with a diff. Definitions that are linked to labels
themselves are only named: their own review covers them.

`check` compiles a copy of the development under `.proofmark/` (only changed
modules) and loads [describe.v](cli/src/proofmark/describe.v), an Ltac2 script that walks
kernel terms: it reports each declaration's kind, type, body (when
transparent, by a single delta step) and the global references they contain,
in a small line protocol. Only `Print Assumptions` output is read as text, and
an unexpected format is an error. Declarations and their lines come from the
`.glob` files.

Typst and Rocq run at the same time. On the Rocq side `Print Assumptions`
dominates (it walks every proof a theorem depends on, the standard library
included) and is split across `jobs` processes. A check then takes about as long
as one `typst compile` of the document. If the tools come from an environment
manager such as `guix shell` or `nix shell`, enter that environment once rather
than wrapping each command: starting it can take longer than the check itself.

### Upgrading Typst or Rocq

A new Typst version may typeset the same source into a different content
tree, which changes fingerprints. Each review records the Typst version and the
display's source text; when the version differs and the source text is
byte-for-byte the reviewed one, `check` refreshes the fingerprint and keeps the
review (it says so). Any edit to the display still requires a review. Use the
same Typst version locally, in CI and on typst.app, so that the document and
the certificate agree; `proofmark status` reports any disagreement.

A new Rocq version may print terms differently and so ask for reviews again;
`review --all` shows them all.

## Tests

The Typst package is tested with [Tytanic](https://github.com/typst-community/tytanic)
(`tt`, 0.4.1, which embeds Typst 0.15.1), from this directory:

```sh
tt run        # all tests
tt update     # regenerate reference images after an intended visual change
```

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

The tool is tested with the standard library's `unittest`, from `cli`:

```sh
uv run python -m unittest discover -s tests -v
```

The parsing and status tests need nothing else. The end-to-end tests (skipped
without `typst` and `rocq` on the `PATH`) review a small fixture document and
Rocq project in [cli/tests/fixture](cli/tests/fixture), then edit either side: a
formula, a reflowed formula, the prose of a statement, a definition and an
inductive type used by statements, a proof, an `Admitted`, a renamed label, a
Typst upgrade. They also check that the document computes the same statuses as
the tool.

## Limits

- A review is a human judgement that the statement means what the display
  says. The tool flags changes to tracked inputs. It cannot assess the meaning of surrounding prose or the quality of a review.
- Definitions from outside the development (the standard library, Flocq) are
  identified by name and prover version, not by content.
- The prover backend is Rocq; another prover needs a backend class that lists
  the paper module's declarations and prints statements, dependencies and
  assumptions.
- A Typst plugin cannot run a prover: plugins cannot use WASI, and the WebAssembly
  interpreter Typst uses does not appear to support the GC extension that OCaml
  compiles to. Checking therefore happens outside the document.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.
Copyright 2026 Eduard Occhipinti. The Typst package and CLI are free software
under the [GNU General Public License](LICENSE), version 3 or any later
version, without warranty.
