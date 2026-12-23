"""Inkdiff's public interface returns plain, JSON-compatible objects."""

from .compare import compare
from .gitreview import compare_git

__all__ = ["compare", "compare_git"]
__version__ = "0.2.0"
