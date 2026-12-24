"""Compare local Markdown link failures in two immutable Git trees."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote

from .gitreview import _blobs, _diff, _git, _resolve, _side
from .linkparse import read_document

_EXTERNAL = re.compile(r"(?:[a-zA-Z][a-zA-Z0-9+.\-]*:|//)")


@dataclass
class _Tree:
    files: set[str] = field(default_factory=set)
    folders: set[str] = field(default_factory=lambda: {"."})
    documents: dict[str, bytes] = field(default_factory=dict)


def _tree(repo, revision):
    tree = _Tree()
    raw = _git(repo, "ls-tree", "--full-tree", "-r", "-t", "-z", revision)
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, _, oid = meta.split()
        source, blob = _side(mode, name, oid)
        if source:
            tree.documents[source] = blob
        # Non-UTF-8 assets cannot match decoded Unicode paths. The surrogate
        # escapes stay in the membership index and never enter a report.
        path = name.decode("utf-8", "surrogateescape")
        if mode == b"040000":
            tree.folders.add(path)
        elif mode in (b"100644", b"100755"):
            tree.files.add(path)
    return tree


def _resolve_link(source, destination):
    # Split *before* decoding so %23 and %3F can name literal path characters.
    if not destination or _EXTERNAL.match(destination):
        return None
    url, _, fragment = destination.partition("#")
    path = unquote(url.partition("?")[0])
    if not path:
        target = source
    elif path.startswith("/"):
        target = posixpath.normpath(path.lstrip("/"))
    else:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
    return target, unquote(fragment), path.endswith("/")


def _prefixes(paths):
    if isinstance(paths, str):
        paths = [paths]
    result = []
    for path in paths:
        if (not isinstance(path, str) or not path or path.startswith("/") or ".." in path.split("/")
                or "\\" in path or "\0" in path or posixpath.normpath(path) == "." or _EXTERNAL.match(path)):
            raise ValueError(f"Expected a repository-relative file or directory for --exclude-source: {path!r}")
        normalized = posixpath.normpath(path)
        if normalized not in result:
            result.append(normalized)
    return result


def _scan(tree, documents, exclusions):
    broken = []
    count = skipped = 0
    for source, oid in sorted(tree.documents.items()):
        if any(source == path or source.startswith(path + "/") for path in exclusions):
            skipped += 1
            continue
        for line, kind, destination in documents[oid].links:
            local = _resolve_link(source, destination)
            if local is None:
                continue
            count += 1
            target, fragment, directory = local
            if target == ".." or target.startswith("../"):
                reason = "outside-repo"
            elif target in tree.folders:
                continue
            elif target not in tree.files or directory:
                reason = "missing-file"
            elif fragment and target in tree.documents:
                if fragment in documents[tree.documents[target]].anchors:
                    continue
                reason = "missing-anchor"
            else:
                continue
            broken.append(dict(source=source, line=line, kind=kind, destination=destination,
                               target=target, fragment=fragment, reason=reason))
    return count, skipped, broken


def _classify(before, after, renames):
    # Match occurrences in document order. Renaming a source, inserting lines
    # or changing the link label alone should not fail CI. A second broken use
    # of the same destination should.
    def key(issue, source):
        target = issue["target"]
        if target == issue["source"]:
            target = source
        return source, issue["kind"], target, issue["fragment"]

    unmatched = defaultdict(deque)
    for index, issue in enumerate(before):
        source = issue["source"]
        unmatched[key(issue, renames.get(source, source))].append(index)
    matched = set()
    new, existing = [], []
    for issue in after:
        candidates = unmatched.get(key(issue, issue["source"]))
        if candidates:
            matched.add(candidates.popleft())
            existing.append(issue)
        else:
            new.append(issue)
    fixed = [item for index, item in enumerate(before) if index not in matched]
    return dict(new=new, existing=existing, fixed=fixed)


def compare_links(repo: str | Path, base: str, head: str, *, exclude_sources=()) -> dict:
    """Audit both complete commits and separate newly broken links from old ones."""
    exclusions = _prefixes(exclude_sources)
    before, after = _resolve(repo, base), _resolve(repo, head)
    left = _tree(repo, before)
    right = left if before == after else _tree(repo, after)
    names = {oid: path for tree in (left, right) for path, oid in tree.documents.items()}
    documents = {oid: read_document(text) for oid, text in _blobs(repo, names).items()}
    old_count, old_skipped, old = _scan(left, documents, exclusions)
    new_count, new_skipped, current = _scan(right, documents, exclusions)
    renames = {}
    if old and current and left.documents.keys() - right.documents.keys():
        renames = {a: b for status, a, b, _, _ in _diff(repo, before, after) if status == "renamed"}
    groups = _classify(old, current, renames)
    return {
        "kind": "links",
        "schema_version": 1,
        "before_commit": before,
        "after_commit": after,
        "exclude_sources": exclusions,
        "changed": bool(groups["new"]),
        "summary": {
            "before_files": len(left.documents) - old_skipped,
            "after_files": len(right.documents) - new_skipped,
            "before_excluded": old_skipped, "after_excluded": new_skipped,
            "before_links": old_count, "after_links": new_count,
            **{key: len(rows) for key, rows in groups.items()},
        },
        **groups,
    }
