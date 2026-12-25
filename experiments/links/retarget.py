"""Audit surviving fragments in releases and replay known heading displacements."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from inkdiff import __version__, compare_links
from inkdiff.gitreview import _git
from inkdiff.linkpatch import render_patch
from .run import HEADING, PROJECTS, batches, documents, prose, revision, sample, scratch


def perturb(docs, batch, mode):
    """Construct the expected line mapping independently of Inkdiff's parser."""
    edits, locations = {}, {}
    for target in sorted({c.target for c in batch}):
        text = docs[target]
        lines = text.splitlines(keepends=True)
        numbers = sorted({c.heading_line for c in batch if c.target == target})
        if mode == "same-parent":
            for number in reversed(numbers):
                lines.insert(number - 1, lines[number - 1].rstrip() + "\n\n")
        else:
            start = next(n for n, line in prose(text) if line.startswith("# "))
            if start >= min(numbers):
                raise ValueError("Expected linked subheadings after a top-level heading.")
            block = ["# Additional examples\n", "\n"]
            for number in numbers:
                title = HEADING.fullmatch(lines[number - 1].rstrip())[1]
                if mode == "unrelated":
                    title = f"Additional example {number}"
                locations[target, number] = (start + len(block), number + 2 + 2 * len(numbers))
                block.extend([f"## {title}\n", "\n"])
            lines[start - 1:start - 1] = block
        edits[target] = "".join(lines)
    return edits, locations


def key(row):
    return row["source"], row["line"], row["target"], row["fragment"]


def expected(case):
    return case.source, case.line, case.target, case.fragment


def check_suggestion(row, case, positions):
    new_line, displaced_line = positions[case.target, case.heading_line]
    destination = case.markup.partition("](")[2][:-1]
    return (
        row["kind"] == "link" and row["reason"] == "retargeted-anchor"
        and row["before"]["line"] == case.heading_line
        and row["after"]["line"] == new_line
        and row["suggested_line"] == displaced_line
        and row["suggested_fragment"] == case.fragment + "-1"
        and row["destination"] == destination
        and row["suggested_destination"] == destination + "-1"
    )


def patched(repo, report, batch):
    """Inspect Git's actual patch result in the disposable index."""
    patch, skipped = render_patch(repo, report)
    if not patch:
        return dict(patched=0, review_only=skipped, remaining=len(report["retargeted"]))
    _git(repo, "read-tree", report["after_commit"])
    _git(repo, "apply", "--cached", "--check", "-", data=patch.encode())
    _git(repo, "apply", "--cached", "-", data=patch.encode())
    tree = _git(repo, "write-tree").strip().decode()
    docs = documents(repo, tree, *sorted({c.source for c in batch}))
    corrected = sum(c.markup[:-1] + "-1)" in docs[c.source].splitlines()[c.line - 1]
                    for c in batch)
    repaired = _git(repo, "-c", "user.name=Inkdiff", "-c", "user.email=study@example.invalid",
                    "commit-tree", tree, "-p", report["after_commit"], "-m", "Verify patch")
    rerun = compare_links(repo, report["before_commit"], repaired.strip().decode())
    if rerun["new"]:
        raise ValueError("The patch introduced a broken link.")
    manual = Counter(key(row) for row in report["retargeted"] if not row["destination_column"])
    if Counter(map(key, rerun["retargeted"])) != manual or sum(manual.values()) != skipped:
        raise ValueError("Residual findings differ from the unpatchable occurrences.")
    return dict(patched=corrected, review_only=skipped, remaining=len(rerun["retargeted"]))


def controlled(repo, head, docs):
    cases = [case for case in sample(docs) if case.fragment]
    if not cases:
        raise ValueError("No eligible heading links.")
    counts = Counter(links=len(cases), headings=len({(c.target, c.fragment) for c in cases}),
                     sources=len({c.source for c in cases}), targets=len({c.target for c in cases}))
    for batch in batches(cases):
        edits, positions = perturb(docs, batch, "displaced")
        moved = revision(repo, head, edits)
        report = compare_links(repo, head, moved)
        findings = {key(row): row for row in report["retargeted"]}
        counts["batches"] += 1
        counts["all_retargeted"] += len(report["retargeted"])
        counts["verified_positions"] += sum(
            positions.get((r["target"], r["before"]["line"])) ==
            (r["after"]["line"], r["suggested_line"]) and
            r["suggested_fragment"] == r["fragment"] + "-1"
            for r in report["retargeted"]
        )
        counts["new_broken"] += report["summary"]["new"]
        counts["detected"] += sum(expected(c) in findings for c in batch)
        counts["correct_suggestion"] += sum(
            check_suggestion(findings[expected(c)], c, positions)
            for c in batch if expected(c) in findings
        )
        counts.update(patched(repo, report, batch))

        for mode in ("unrelated", "same-parent"):
            edits, _ = perturb(docs, batch, mode)
            control = compare_links(repo, head, revision(repo, head, edits))
            flagged = {key(row) for row in control["retargeted"]}
            counts[mode] += sum(expected(c) in flagged for c in batch)

        # Preserve the exact destination and label while editing adjacent prose.
        sources = {name: docs[name].splitlines(keepends=True) for name in {c.source for c in batch}}
        for c in batch:
            line = sources[c.source][c.line - 1]
            sources[c.source][c.line - 1] = line.rstrip() + " More details.\n"
        modified = revision(repo, moved, {k: "".join(v) for k, v in sources.items()})
        changed = compare_links(repo, head, modified)
        flagged = {key(row) for row in changed["retargeted"]}
        counts["edited_line"] += sum(expected(c) in flagged for c in batch)
    return dict(counts)


def study(repo, directory, releases):
    intervals = []
    for (base_tag, base), (head_tag, head) in zip(releases, releases[1:]):
        result = compare_links(repo, base, head)
        if (result["before_commit"], result["after_commit"]) != (base, head):
            raise ValueError("Release pin mismatch.")
        intervals.append(dict(base=base_tag, head=head_tag, **result["summary"]))
    head = releases[-1][1]
    docs = documents(repo, head, directory)
    with TemporaryDirectory() as temp:
        scratch(Path(temp), repo)
        counts = controlled(Path(temp), head, docs)
    return {"versions": dict(releases), "intervals": intervals, "controlled": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in PROJECTS:
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    projects = {key: study(getattr(args, key), *cfg) for key, cfg in PROJECTS.items()}
    print(json.dumps({"inkdiff_version": __version__, "projects": projects},
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
