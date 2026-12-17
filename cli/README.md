# proofmark (command-line tool)

Checks the formal side of a [proofmark](https://gitlab.inria.fr/eocchipi/proofmark) document: builds the Rocq
development, fingerprints the statements linked to labelled displays and writes
the certificate that the Typst package reads. See the package README for the
workflow and configuration.

Requires Python 3.11 or later, and `typst` and `rocq` on the `PATH`. Its one
dependency, Pygments, only highlights the review display: without it (for
example with `PYTHONPATH=src`) the tool works the same, uncolored.

```sh
uv run proofmark --help                     # from this directory
uv tool install .    # or install the command
uv run python3 -m unittest discover -s tests -v    # tests (PYTHONPATH=src without uv)
```

Licensed under [GPL-3.0-or-later](https://gitlab.inria.fr/eocchipi/proofmark/-/blob/main/LICENSE).
