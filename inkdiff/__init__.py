"""Inkdiff's public interface returns plain, JSON-compatible objects."""

from .compare import compare
from .gitreview import compare_git
from .links import compare_links

__all__ = ["compare", "compare_git", "compare_links"]
__version__ = "0.3.0"
