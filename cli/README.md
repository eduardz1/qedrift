# proofmark (command-line tool)

Checks the formal side of a [proofmark](../README.md) document: builds the Rocq
development, fingerprints the statements linked to labelled displays and writes
the certificate that the Typst package reads. See the package README for the
workflow and configuration.

Requires Python 3.11 or later, and `typst` and `rocq` on the `PATH`. Its one
dependency, Pygments, only highlights the review display: without it (for
example with `PYTHONPATH=src`) the tool works the same, uncolored.

```sh
uv run proofmark --help                     # from this directory
uv tool install ./packages/proofmark/cli    # or install the command
python3 -m unittest discover -s tests -v    # tests (PYTHONPATH=src without uv)
```
