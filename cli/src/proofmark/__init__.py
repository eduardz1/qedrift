"""Keep the labelled formulas of a Typst document in step with formal proofs."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("proofmark")
except PackageNotFoundError:  # run from a source tree without installation
    __version__ = "0+unknown"
