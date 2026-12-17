# Contributing to Proofmark

Use [GitLab issues](https://gitlab.inria.fr/eocchipi/proofmark/-/issues)
for questions, bug reports and proposals. Include a small public example
and the versions of Typst, Rocq and Python. Remove any unpublished material.
Submit merge requests against main on GitLab. GitHub is a read-only mirror.

Run the integration suite from the repository root.

```sh
guix shell -m manifest.scm -- env PYTHONPATH=cli/src python3 -m unittest discover -s cli/tests -v
tt run
```

The Typst suite uses Tytanic 0.4.1. CI pins the Linux download by SHA-256.
When changing the review rules, add a regression case for edits that
invalidate a review and one for edits that preserve it. Check the shared
status cases and both sides of the certificate format. Explain any visual
reference updates in the merge request. The maintainer reviews changes
and publishes releases. Support is provided on a best-effort basis.
