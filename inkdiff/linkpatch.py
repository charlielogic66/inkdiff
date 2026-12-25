"""Build review-only unified diffs against the exact audited Git blobs."""

from collections import defaultdict
from difflib import unified_diff

from .gitreview import _blobs
from .links import _tree
from .terminal import printable


def _safe_path(name):
    # Avoid quoting rules for ambiguous Git filenames in unified headers.
    return (name.isprintable() and not name.endswith(" ") and '"' not in name
            and "\\" not in name and all(part.casefold() not in {"", ".", "..", ".git"}
                                          for part in name.split("/")))


def _diff(source, text, rows):
    # Keep BOM, CRLF and the absence of a final newline exactly as committed.
    # Do not emit terminal controls or patch files with CR-only line endings.
    normalized = text.replace("\r\n", "\n")
    if printable(normalized) != normalized:
        return ""
    parts = text.split("\n")
    before = [part + "\n" for part in parts[:-1]]
    if parts[-1]:
        before.append(parts[-1])
    after = before.copy()
    # Right to left prevents cascading a replacement like #setup -> #setup-1
    # into the next edit of an original #setup-1 on the same line.
    for row in sorted(rows, key=lambda r: r["destination_column"], reverse=True):
        index = row["line"] - 1
        line = after[index]
        start = row["destination_column"] - 1 + int(index == 0 and line.startswith("\ufeff"))
        end = start + len(row["destination"])
        if line[start-2:end+1] != "](" + row["destination"] + ")":
            raise ValueError("Inline link does not match the audited source")
        after[index] = line[:start] + row["suggested_destination"] + line[end:]
    lines = unified_diff(before, after, "a/" + source, "b/" + source)
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                   for line in lines)


def render_patch(repo, report):
    """Return the patch text and count of retargeted links left for manual review."""
    groups = defaultdict(list)
    skipped = len(report["retargeted"])
    for row in report["retargeted"]:
        if row["destination_column"] and _safe_path(row["source"]):
            groups[row["source"]].append(row)
    if not groups:
        return "", skipped
    tree = _tree(repo, report["after_commit"])
    blobs = _blobs(repo, {tree.documents[name]: name for name in groups}, keep_bom=True)
    patches = []
    for name, rows in groups.items():
        if patch := _diff(name, blobs[tree.documents[name]], rows):
            patches.append(patch)
            skipped -= len(rows)
    return "".join(patches), skipped
