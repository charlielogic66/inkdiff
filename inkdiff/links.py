"""Compare local Markdown link failures in two immutable Git trees."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
import posixpath
import re
from urllib.parse import quote, unquote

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


def _excluded(source, exclusions):
    return any(source == path or source.startswith(path + "/") for path in exclusions)


def _scan(tree, documents, exclusions):
    broken = []
    count = skipped = 0
    for source, oid in sorted(tree.documents.items()):
        if _excluded(source, exclusions):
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


def _shifted_anchors(before, after):
    """A generated ID survived, but its former heading now has a different ID."""
    restored = {h.path: (slug, h) for slug, h in after.headings.items()}
    for slug, old in before.headings.items():
        current = after.headings.get(slug)
        if not current or current.path == old.path or old.path not in restored:
            continue
        # A literal "Setup-1" can collide with the second "Setup". Never
        # infer a duplicate-heading shift just from the numeric suffix.
        if current.stem != old.stem or current.path[-1] != old.path[-1]:
            continue
        replacement, original = restored[old.path]
        if original.stem != old.stem:
            continue
        yield slug, dict(
            before=dict(path=list(old.path), line=old.line),
            after=dict(path=list(current.path), line=current.line),
            suggested_fragment=replacement, suggested_line=original.line,
        )


def _uses(doc):
    lines = Counter((doc.link_lines[line], destination)
                    for line, kind, destination in doc.links if kind == "link")
    counts = Counter(doc.inline_tokens.values())
    # Count all parsed occurrences, even ones whose source offsets could not
    # be verified. Never disambiguate a repeated link by order or distance.
    unique = {token for index, token in doc.inline_tokens.items()
              if counts[token] == 1 and index in doc.inline_columns}
    return lines, unique


def _safe_path(name):
    # Avoid quoting rules for ambiguous Git filenames in unified headers.
    return (name.isprintable() and not name.endswith(" ") and '"' not in name
            and "\\" not in name and all(part.casefold() not in {"", ".", "..", ".git"}
                                          for part in name.split("/")))


def _patch_reason(source, doc, index, match):
    if match == "unique-inline":
        return "edited-context"
    if index not in doc.inline_columns:
        return "unverified-span"
    if not _safe_path(source):
        return "unsafe-path"
    if not doc.safe_text:
        return "unsafe-text"
    return None


def _retargeted(left, right, documents, exclusions):
    shifts = {}
    for target, oid in right.documents.items():
        old_oid = left.documents.get(target)
        if old_oid and old_oid != oid:
            for slug, shift in _shifted_anchors(documents[old_oid], documents[oid]):
                shifts[target, slug] = shift
    if not shifts:
        return []

    rows = []
    for source, oid in sorted(right.documents.items()):
        if source not in left.documents or _excluded(source, exclusions):
            continue
        before, after = documents[left.documents[source]], documents[oid]
        if before is not after:
            old_uses, old_tokens = _uses(before)
            new_uses, new_tokens = _uses(after)
            paired = old_tokens & new_tokens
        for index, (line, kind, destination) in enumerate(after.links):
            if kind != "link" or "#" not in destination:
                continue
            local = _resolve_link(source, destination)
            if not local:
                continue
            target, fragment, directory = local
            shift = shifts.get((target, fragment))
            if directory or not shift:
                continue
            # Prefer an exact line, even if it moved. A unique intact link
            # in rewritten prose warrants review, but the intent may differ.
            match = "unchanged-line"
            if before is not after:
                key = after.link_lines[line], destination
                if old_uses[key] != new_uses[key]:
                    if after.inline_tokens.get(index) not in paired:
                        continue
                    match = "unique-inline"
            reason = _patch_reason(source, after, index, match)
            suggested = destination.partition("#")[0] + "#" + quote(shift["suggested_fragment"])
            rows.append(dict(source=source, line=line, kind=kind, destination=destination,
                             target=target, fragment=fragment, reason="retargeted-anchor",
                             source_match=match, confidence="high" if match == "unchanged-line" else "review",
                             patchable=reason is None, patch_reason=reason, suggested_destination=suggested,
                             destination_column=after.inline_columns.get(index), **shift))
    return rows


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
    """Audit broken local links and surviving links to displaced headings."""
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
    groups["retargeted"] = _retargeted(left, right, documents, exclusions)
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
