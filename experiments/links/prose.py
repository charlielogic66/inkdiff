"""Replay the adjacent-prose experiment on a local Inkdiff revision."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from inkdiff import __version__, compare_links
from inkdiff.gitreview import _git
from inkdiff.linkpatch import render_patch
from .retarget import check_suggestion, expected, key, perturb
from .run import PROJECTS, batches, documents, revision, sample, scratch


def edit_sources(docs, cases, mode):
    """Keep the source path and line number fixed in every comparison."""
    lines = {name: docs[name].splitlines(keepends=True) for name in {c.source for c in cases}}
    for c in cases:
        line = lines[c.source][c.line - 1]
        link = c.markup
        if mode == "append":
            # Same edit and source selection as the last trial in retarget.py.
            line = line.rstrip() + " More details.\n"
        else:
            replacement = {
                "prefix": "also see " + link,
                "label": link.replace("[", "[Updated ", 1),
                "query": link.replace("#", "?view=example#", 1),
                "duplicate": link + " or " + link,
            }[mode]
            line = line.replace(link, replacement, 1)
        lines[c.source][c.line - 1] = line
    return {name: "".join(body) for name, body in lines.items()}


def verify_patch(repo, report, batch, sources):
    """Apply all proposed edits, including ones outside the sampled links."""
    patch, _ = render_patch(repo, report)
    if not patch:
        return 0
    _git(repo, "read-tree", report["after_commit"])
    _git(repo, "apply", "--cached", "--check", "-", data=patch.encode())
    _git(repo, "apply", "--cached", "-", data=patch.encode())
    tree = _git(repo, "write-tree").strip().decode()
    patched = documents(repo, tree, *sorted({c.source for c in batch}))
    count = 0
    for c in batch:
        before = sources[c.source].splitlines()[c.line - 1]
        after = patched[c.source].splitlines()[c.line - 1]
        if before != after:
            if after != before.replace(c.markup, c.markup[:-1] + "-1)", 1):
                raise ValueError("The patch changed unexpected text on a selected line.")
            count += 1
    return count


def score(repo, report, batch, sources, positions, single):
    rows = {key(row): row for row in report["retargeted"]}
    pairs = [(c, rows[expected(c)]) for c in batch if expected(c) in rows]
    return {
        "detected": len(pairs),
        "detected_repeated": sum(c not in single for c, _ in pairs),
        "exact_suggestions": sum(check_suggestion(r, c, positions) for c, r in pairs),
        "review_only": sum(
            r.get("source_match") == "unique-inline" and r["confidence"] == "review"
            and r.get("patchable") is False and r.get("patch_reason") == "edited-context"
            for _, r in pairs
        ),
        "patched": verify_patch(repo, report, batch, sources),
    }


def controlled(repo, head, docs):
    cases = [c for c in sample(docs) if c.fragment]
    if not cases:
        raise ValueError("No sampled heading links.")
    single = {c for c in cases if docs[c.source].count(c.markup) == 1}
    scores = {name: Counter() for name in ("unchanged", "append", "prefix")}
    controls = Counter()
    for batch in batches(cases):
        edits, positions = perturb(docs, batch, "displaced")
        moved = revision(repo, head, edits)
        unchanged = compare_links(repo, head, moved)
        scores["unchanged"].update(score(repo, unchanged, batch, docs, positions, single))

        changed = {}
        for mode in ("append", "prefix", "label", "query", "duplicate"):
            sources = edit_sources(docs, batch, mode)
            changed[mode] = revision(repo, moved, sources)
            if mode in scores:
                report = compare_links(repo, head, changed[mode])
                scores[mode].update(score(repo, report, batch, sources, positions, single))

        # A duplicate on either side makes the source pairing ambiguous.
        repeated = revision(repo, head, edit_sources(docs, batch, "duplicate"))
        for name, base, after in (
            ("label", head, changed["label"]),
            ("query", head, changed["query"]),
            ("duplicate_head", head, changed["duplicate"]),
            ("duplicate_base", repeated, changed["append"]),
        ):
            result = compare_links(repo, base, after)
            flags = {key(row) for row in result["retargeted"]}
            controls[name] += sum(expected(c) in flags for c in batch)
    return {"links": len(cases), "single": len(single), "repeated": len(cases) - len(single),
            "control_alerts": dict(controls), **scores}


def study(repo, directory, releases):
    intervals = []
    for (a, base), (b, head) in zip(releases, releases[1:]):
        report = compare_links(repo, base, head)
        if (report["before_commit"], report["after_commit"]) != (base, head):
            raise ValueError("Release pin mismatch.")
        intervals.append(dict(base=a, head=b, after_links=report["summary"]["after_links"],
                              retargeted=len(report["retargeted"])))
    head = releases[-1][1]
    docs = documents(repo, head, directory)
    with TemporaryDirectory() as temp:
        scratch(Path(temp), repo)
        counts = controlled(Path(temp), head, docs)
    return {"versions": dict(releases), "intervals": intervals, "controlled": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for project in PROJECTS:
        parser.add_argument("--" + project, type=Path, required=True)
    args = parser.parse_args()
    projects = {key: study(getattr(args, key), *cfg) for key, cfg in PROJECTS.items()}
    print(json.dumps({"inkdiff_version": __version__, "projects": projects},
                     sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
