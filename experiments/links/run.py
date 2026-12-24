"""Compare public releases, then break existing links in disposable Git trees."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import posixpath
import re
from tempfile import TemporaryDirectory

from inkdiff import __version__, compare_links
from inkdiff.gitreview import _blobs, _git
from ..run import PROJECTS as PREVIOUS

PROJECTS = {
    "mkdocs": ("docs/", PREVIOUS["mkdocs"]),
    "uv": ("docs/", PREVIOUS["uv"]),
    "mdbook": ("guide/src/", [
        ("v0.4.40", "94b922d27aea47183ebf270e2f6f32561d960852"),
        ("v0.4.52", "f6dd0a4a13dfbf02a31ad8494e671fcddf832e48"),
    ]),
}


def documents(repo, commit, *paths):
    records = _git(repo, "ls-tree", "-rz", commit, "--", *paths)
    files = {}
    for record in filter(None, records.split(b"\0")):
        meta, path = record.split(b"\t", 1)
        mode, kind, oid = meta.split()
        if mode == b"100644" and kind == b"blob" and path.endswith(b".md"):
            files[path.decode()] = oid
    texts = _blobs(repo, {oid: name for name, oid in files.items()})
    return {name: texts[oid] for name, oid in files.items()}


# Sample from the source directly, without consulting the checker or its parser.
LINK = re.compile(
    r"(?<![!\\])\[([A-Za-z0-9][A-Za-z0-9 ._/-]*)\]"
    r"\(([A-Za-z0-9_./-]+\.md)(?:#([a-z0-9-]+))?\)"
)
HEADING = re.compile(r"#{1,6} ([A-Za-z0-9]+(?: [A-Za-z0-9]+)*) *")


def prose(text):
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        if fence:
            if re.fullmatch(r" *" + fence[0] + "{" + str(len(fence)) + r",} *", line):
                fence = None
        elif opening := re.match(r" *(`{3,}|~{3,})", line):
            fence = opening[1]
        elif not line.startswith(("    ", "\t")) and not re.search(r"[`<>]", line):
            yield number, line


@dataclass(frozen=True)
class Case:
    source: str
    line: int
    target: str
    fragment: str
    heading_line: int
    markup: str
    html: str


def sample(docs):
    headings = {}
    for path, text in docs.items():
        for number, line in prose(text):
            if heading := HEADING.fullmatch(line):
                key = (path, heading[1].lower().replace(" ", "-"))
                headings[key] = number if key not in headings else 0
    selected = {}
    for path, text in sorted(docs.items()):
        for number, line in prose(text):
            links = list(LINK.finditer(line))
            if len(links) != 1:
                continue
            link = links[0]
            label, relative, fragment = link.groups("")
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), relative))
            if relative.startswith("/") or target == path or target not in docs:
                continue
            heading_line = headings.get((target, fragment), 0)
            if fragment and not heading_line:
                continue
            href = relative + ("#" + fragment if fragment else "")
            case = Case(path, number, target, fragment, heading_line,
                        link[0], f'<a href="{href}">{label}</a>')
            selected.setdefault((path, target, fragment), case)
    return list(selected.values())


def batches(cases):
    """Keep each batch's sources intact while changing its targets."""
    pending = list(cases)
    while pending:
        batch, remaining = [], []
        sources, targets = set(), set()
        for case in pending:
            if case.source in targets or case.target in sources:
                remaining.append(case)
            else:
                batch.append(case)
                sources.add(case.source)
                targets.add(case.target)
        yield batch
        pending = remaining


def scratch(path, repo):
    """Share input objects read-only. Only the temporary repo gets an index."""
    objects = _git(repo, "rev-parse", "--git-path", "objects").decode().rstrip("\n")
    _git(path, "init", "--quiet", "--bare", "--template=", "--object-format=sha1")
    (path / "objects/info/alternates").write_text(str((repo / objects).resolve()) + "\n")


def revision(repo, parent, edits):
    """Commit replacements (or None for deletion) without a working directory."""
    _git(repo, "read-tree", parent)
    records = []
    for name, text in sorted(edits.items()):
        if text is None:
            entry = b"0 " + b"0" * 40
        else:
            oid = _git(repo, "hash-object", "-w", "--stdin", data=text.encode()).strip()
            entry = b"100644 " + oid
        records.append(entry + b"\t" + name.encode() + b"\0")
    _git(repo, "update-index", "-z", "--index-info", data=b"".join(records))
    tree = _git(repo, "write-tree").strip().decode()
    commit = _git(repo, "-c", "user.name=Inkdiff", "-c", "user.email=study@example.invalid",
                  "-c", "commit.gpgSign=false", "commit-tree", tree, "-p", parent,
                  "-m", "Temporary link experiment")
    return commit.strip().decode()


def hits(rows, cases, reason, offsets=(0,)):
    found = {(r["source"], r["line"], r["target"], r["fragment"], r["reason"])
             for r in rows if r["kind"] == "link"}
    return sum(any((c.source, c.line + n, c.target, c.fragment, reason) in found
                   for n in offsets) for c in cases)


def variants(repo, head, docs, cases, *, wrap):
    lines = {path: docs[path].splitlines(keepends=True) for path in {c.source for c in cases}}
    for c in cases:
        original = lines[c.source][c.line - 1]
        replacement = c.markup.replace("](", "](\n") if wrap else c.html
        lines[c.source][c.line - 1] = original.replace(c.markup, replacement, 1)
    base = revision(repo, head, {k: "".join(v) for k, v in lines.items()})
    after = revision(repo, base, {c.target: None for c in cases})
    return compare_links(repo, base, after)["new"]


def trials(repo, head, docs):
    cases = sample(docs)
    if not cases:
        raise ValueError("No eligible links.")
    # For line wrapping, use just one plain prose line per source to avoid
    # introducing extra list indentation or shifting other selected lines.
    first = {}
    for c in cases:
        line = docs[c.source].splitlines()[c.line - 1]
        if re.match(r"^[A-Za-z]", line) and "|" not in line:
            first.setdefault(c.source, c)
    counts = Counter(links=len(cases), prose=len(first), sources=len({c.source for c in cases}),
                     targets=len({c.target for c in cases}))
    for batch in batches(cases):
        remove = {c.target: None for c in batch}
        deleted = revision(repo, head, remove)
        report = compare_links(repo, head, deleted)
        counts["deletion_new"] += hits(report["new"], batch, "missing-file")
        restored = compare_links(repo, deleted, head)
        counts["restoration_fixed"] += hits(restored["fixed"], batch, "missing-file")

        # Same broken links, now two lines lower. They should not retrigger CI.
        moved = revision(repo, deleted, {c.source: "\n\n" + docs[c.source] for c in batch})
        report = compare_links(repo, deleted, moved)
        for group in ("existing", "new"):
            counts["shift_" + group] += hits(report[group], batch, "missing-file", (2,))

        anchors = [c for c in batch if c.fragment]
        counts["anchors"] += len(anchors)
        if anchors:
            lines = {c.target: docs[c.target].splitlines(keepends=True) for c in anchors}
            for target, number in {(c.target, c.heading_line) for c in anchors}:
                lines[target][number - 1] = lines[target][number - 1].replace(" ", " Revised ", 1)
            renamed = revision(repo, head, {k: "".join(v) for k, v in lines.items()})
            report = compare_links(repo, head, renamed)
            counts["heading_new"] += hits(report["new"], anchors, "missing-anchor")

        html = variants(repo, head, docs, batch, wrap=False)
        counts["html_new"] += hits(html, batch, "missing-file")
        wrapped = [c for c in batch if first.get(c.source) == c]
        if wrapped:
            rows = variants(repo, head, docs, wrapped, wrap=True)
            counts["wrapped_new"] += hits(rows, wrapped, "missing-file", (0, 1))
    return dict(counts)


def evidence(row, docs):
    """Group new warnings by observable source features, without rendering."""
    if row["source"].startswith("tests/"):
        return "test-tree"
    target = docs.get(row["target"], "")
    if row["reason"] == "missing-anchor":
        fragment = row["fragment"]
        if re.search(r"^#{1,6} .*\{:?\s*#" + re.escape(fragment) + r"\s*\} *$", target, re.M):
            return "explicit-id"
        if include := re.fullmatch(r'--8<-- "([^"]+)"', target.strip()):
            included = docs.get(include[1], "")
            if any(h[1].lower().replace(" ", "-") == fragment
                   for _, line in prose(included) if (h := HEADING.fullmatch(line))):
                return "included-heading"
        if re.search(r"^::: mkdocs-click$", target, re.M):
            return "generated-page"
        return "other-anchor"
    if target and row["destination"].partition("#")[0].endswith(".md/"):
        return "slash-after-file"
    if re.fullmatch(r"\(https?://.+\)", row["destination"]):
        return "parenthesized-url"
    return "other-path"


def observe(repo, base, head, *, exclude_tests=False):
    options = {"exclude_sources": ["tests"]} if exclude_tests else {}
    report = compare_links(repo, base, head, **options)
    if (report["before_commit"], report["after_commit"]) != (base, head):
        raise ValueError("Release pin mismatch.")
    changed = _git(repo, "diff-tree", "-r", "-z", "--name-only", "--no-renames",
                   "--no-ext-diff", "--no-textconv", base, head).split(b"\0")
    docs = documents(repo, head)
    return {
        **report["summary"],
        "new_reasons": dict(Counter(row["reason"] for row in report["new"])),
        "new_evidence": dict(Counter(evidence(row, docs) for row in report["new"])),
        "new_unchanged_source": sum(row["source"].encode() not in changed
                                    for row in report["new"]),
    }


def study(repo, directory, releases, *, exclude_tests=False):
    intervals = []
    for (a, old), (b, new) in zip(releases, releases[1:]):
        row = {"base": a, "head": b, **observe(repo, old, new)}
        if exclude_tests:
            row["excluding_tests"] = observe(repo, old, new, exclude_tests=True)
        intervals.append(row)
    head = releases[-1][1]
    docs = documents(repo, head, directory)
    with TemporaryDirectory() as tmp:
        scratch(Path(tmp), repo)
        controlled = trials(Path(tmp), head, docs)
    return {"versions": dict(releases), "intervals": intervals,
            "documents": len(docs), "controlled": controlled}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exclude-tests", action="store_true",
                        help="Also repeat release scans excluding tests/ as a source.")
    for key in PROJECTS:
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    projects = {key: study(getattr(args, key), *config, exclude_tests=args.exclude_tests)
                for key, config in PROJECTS.items()}
    print(json.dumps({"inkdiff_version": __version__, "projects": projects},
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
