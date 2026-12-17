# QEDrift

[![GitLab CI](https://gitlab.inria.fr/eocchipi/qedrift/badges/main/pipeline.svg)](https://gitlab.inria.fr/eocchipi/qedrift/-/pipelines)
[![PyPI](https://img.shields.io/pypi/v/qedrift)](https://pypi.org/project/qedrift/)

[Source](https://gitlab.inria.fr/eocchipi/qedrift) · [Issues](https://gitlab.inria.fr/eocchipi/qedrift/-/issues) · [GitHub mirror](https://github.com/eduardz1/qedrift)

QEDrift links labelled equations, theorems and algorithms in a Typst
manuscript to Rocq declarations. Rocq checks the proof. A human checks
whether the formal statement expresses the claim in the manuscript.
QEDrift tracks when that review needs to be repeated.

| Mark | Meaning |
|---|---|
| filled green check | proved, reviewed, and neither the formula nor the formal statement changed since |
| outlined amber check | proved, but the formula or the formal statement changed since the last review (or never reviewed) |
| dashed grey ring | not proved: missing, admitted, or relying on an axiom outside the allowlist |

## Install

QEDrift has two halves: a Typst package that draws the marks and a
command-line tool that runs Rocq and records reviews. The tool needs
Python 3.11 or later, with Typst and Rocq on the `PATH` (tested with
Typst 0.15 and Rocq 9.2).

```sh
uv tool install qedrift        # or: pipx install qedrift
qedrift package @local         # install the Typst package of the same version
```

The Typst package is not on Typst Universe yet, so the tool carries it:
`qedrift package @local` installs it among Typst's local packages
(`~/.local/share/typst/packages/local` on Linux, or under
`TYPST_PACKAGE_PATH` when set), and documents import it as
`@local/qedrift:0.2.0`. Run it again after upgrading the tool. `qedrift package
DIR` copies it to `DIR/qedrift/0.2.0` instead, for example to upload to a
typst.app project, which cannot see local packages.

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
- **Statement fingerprint**: computed from the declaration's type (theorems)
  or definition (definitions), printed with all implicit arguments and fully
  qualified names. It also covers every definition and inductive type of the
  development that the statement refers to, transitively. Proof changes do
  not affect it.
- **Review**: `qedrift review` shows the display source and the formal
  statement side by side (with diffs since the previous review) and records
  both fingerprints. A change on either side invalidates the review.
- **Orphans**: a paper-module declaration with no matching label fails the check,
  so deleting or renaming a display requires changing the formal side too.

The tool writes everything to a certificate (`qedrift.json`) that you commit.
The document reads it and needs no prover: on typst.app, editing a linked
formula turns its mark amber immediately, because Typst computes the formula
fingerprint itself.

## Use in a document

```typst
#import "@local/qedrift:0.2.0" as qedrift
#show: qedrift.setup.with(
  json("qedrift.json"),
  marks: true,          // false for submission
  summary: true,        // append a table of formal statements
  link: "https://gitlab.example.org/me/paper/-/blob/main/",  // optional
)
```

Marks are drawn in the page foreground (which `setup` replaces), so they do
not change the layout. `kinds` restricts which figure kinds can be linked;
`side`, `gutter` and `size` place the marks.

## Check and review

Configure the tool with a `qedrift.toml` next to the document:

```toml
document = "main.typ"
root = "."
certificate = "qedrift.json"

[rocq]
directory = "rocq"
logical-path = "Hawen"
modules = ["Paper"]
allowed-axioms = "rocq/allowed-axioms.txt"
prelude = ["From Stdlib Require Import Reals.", "Open Scope R_scope."]
# jobs = 8   # Rocq processes at once (default: number of CPUs, at most 8)
```

```sh
qedrift check            # build, refresh the certificate, report; exit 1 on problems
qedrift check --allow-pending  # allow outstanding human reviews only
qedrift check --frozen   # in CI: also fail if the committed certificate is stale
qedrift review           # review pending links interactively
qedrift review LABEL...  # review given links again
qedrift status           # report without the prover
```

`review` shows each pair framed and syntax-highlighted, with diffs against the
last review. Under a display equation it also prints the formula as one line
of text (`‖Ŝ − S‖_F / ‖S‖_F ≤ b / (‖Ŝ‖_F − b)`), read from Typst's HTML
export. Below the formal statement it lists the definitions of the development
that the statement uses, so it can be read without opening the sources.
Accepting a pair accepts the definitions shown with it; later reviews show a
definition again only if it changes. Colors are used on a terminal;
`--color always|never` and `NO_COLOR` override that.

A check takes about as long as one `typst compile` of the document. If Typst
and Rocq come from `guix shell` or `nix shell`, enter that environment once
rather than wrapping each command.

### Upgrading Typst or Rocq

An upgrade keeps a review if its fingerprints are unchanged. If a
new Typst version changes the content tree, review affected displays
again. Identical source text in a display is insufficient because an
imported macro can change its meaning. Use the same Typst version in
your editor and in CI.

A new Rocq version may print terms differently and so ask for reviews again;
`review --all` shows them all.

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

See [CONTRIBUTING.md](CONTRIBUTING.md) to try the worked example from source,
run the tests, or learn how the tool works and how releases are made.
Copyright 2026 Eduard Occhipinti. The Typst package and CLI are free software
under the [GNU General Public License](LICENSE), version 3 or any later
version, without warranty.
