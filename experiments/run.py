"""Audit pinned release snapshots and replay one controlled edit per excerpt.

Run from the source tree. Inputs are local Git object databases. Successful
runs print only aggregate data and public revision identifiers.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from inkdiff import __version__, compare, compare_git
from inkdiff.gitreview import _git, _blobs

PROJECTS = {
    "mkdocs": [
        ("1.4.3", "3d1b0113c2e3785c59f263c1bff9a76382dc883e"),
        ("1.5.3", "00b648f0884244a139f034554b59a032113176f6"),
        ("1.6.1", "bb7e8b62185b11d9f59bb7f50b13c15134f62f8a"),
    ],
    "uv": [
        ("0.6.0", "591f38c25e577d29bb4fd0dde7cdb614f3129bfc"),
        ("0.7.0", "62bca8c34ca5bd192dffc923552e80056588e05b"),
        ("0.8.0", "0b23572941e271086485227f7c2b5c440062660f"),
        ("0.9.0", "39b6886536b20a239453b9abce590bbadd99a314"),
    ],
}
TAGS = ("numbers", "links", "code", "policy", "structure")
# These mutations are defined against raw text, independently of the parser,
# diff aligner or signal extractor. Only one token is changed per trial.
OPPOSITES = {
    "before": "after", "after": "before", "enabled": "disabled", "disabled": "enabled",
    "enable": "disable", "disable": "enable", "include": "exclude", "exclude": "include",
}
RULES = (
    ("negation", "policy", re.compile(r"\b(?:must|should|can|could|will|would|may) (?!(?:not|never)\b)(?=[a-z])", re.I),
     lambda m: m[0] + "not "),
    ("number", "numbers", re.compile(r"(?<![\w.])\d{1,4}(?!\w|\.\d)"),
     lambda m: str(int(m[0]) + 1)),
    ("link", "links", re.compile(r"(?<=\]\()[^\s()<>]{1,250}(?=\))"),
     lambda m: m[0] + "-revision"),
    ("opposite", "policy", re.compile(r"\b(?:" + "|".join(OPPOSITES) + r")\b"),
     lambda m: OPPOSITES[m[0]]),
    ("wrap", "unchanged", re.compile(r"(?<=[A-Za-z]) (?=[a-z])"),
     lambda m: "\n"),
)


def documents(repo, end):
    """Read only regular Markdown files in the last revision's docs directory."""
    entries = _git(repo, "ls-tree", "-rz", end, "--", "docs/").split(b"\0")
    blobs = {}
    for entry in filter(None, entries):
        meta, path = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        if mode in (b"100644", b"100755") and kind == b"blob" and path.lower().endswith(b".md"):
            blobs[oid] = path.decode()
    if not blobs:
        raise ValueError("No Markdown documents in the pinned docs directory.")
    return _blobs(repo, blobs).values()


def excerpts(text):
    """Conservative, independent sampler of prose and inline-link contexts."""
    fence = None
    paragraph = []
    for line in [*text.splitlines(), ""]:
        if fence:
            if re.fullmatch(r"\s*" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = None
            continue
        opening = re.match(r"^\s*(`{3,}|~{3,})", line)
        if not line.strip() or opening:
            if paragraph:
                value = " ".join(paragraph)
                if (60 <= len(value) <= 600 and re.match(r"^[A-Za-z]", value)
                        and not re.search(r"[`<>]|https?://(?![^\s]*\))", value)):
                    yield value
                paragraph.clear()
            if opening:
                fence = opening[1]
        else:
            paragraph.append(line.strip())


def mutations(text):
    for name, tag, pattern, replacement in RULES:
        # For every trial except a link edit, avoid candidate text that includes
        # Markdown link markup or identifiers resembling file names and URLs.
        if name != "link" and re.search(r"[\[\]/]|://", text):
            continue
        m = pattern.search(text)
        if m:
            yield name, tag, text[:m.start()] + replacement(m) + text[m.end():]


def score(before, after, tag):
    review = compare(before, after)
    return int(not review["changed"] if tag == "unchanged"
               else bool(review["summary"]["tags"].get(tag)))


def probes(docs):
    contexts = sorted({x for doc in docs for x in excerpts(doc)})
    results = {name: {"target": tag, "trials": 0, "hits": 0, "control_hits": 0}
               for name, tag, _, _ in RULES}
    for text in contexts:
        for name, tag, edited in mutations(text):
            item = results[name]
            item["trials"] += 1
            item["hits"] += score(text, edited, tag)
            # An unrelated prefix keeps existing cue values in place. For wrap
            # tests the same prefix is a real edit that should remain visible.
            item["control_hits"] += score(text, "For context, " + text, tag)
    return {"eligible_excerpts": len(contexts), "probes": results}


def observe(review):
    files = review["files"]
    active = [entry for entry in files if entry["report"]["changed"]]
    cues = [set(k for k, n in entry["report"]["summary"]["tags"].items() if n) for entry in active]
    # Path-only events can matter independently of editorial changes.
    events = Counter()
    for entry in files:
        events.update(entry["report"]["summary"]["block_changes"])
    return {
        "summary": review["summary"],
        "block_events": dict(events),
        "tagged_files": {k: sum(k in tags for tags in cues) for k in TAGS},
        "policy_only_files": sum(tags == {"policy"} for tags in cues),
        "untagged_editorial_files": sum(not tags for tags in cues),
        "modified_without_editorial": sum(f["status"] == "modified" and not f["report"]["changed"]
                                         for f in files),
    }


def study(repo, releases):
    intervals = []
    for (label_a, a), (label_b, b) in zip(releases, releases[1:]):
        review = compare_git(repo, a, b)
        if review["before_commit"] != a or review["after_commit"] != b:
            raise ValueError("Revision mismatch.")
        intervals.append({"base": label_a, "head": label_b, **observe(review)})
    docs = list(documents(repo, releases[-1][1]))
    return {"versions": dict(releases), "intervals": intervals,
            "distinct_docs": len(docs), **probes(docs)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for project in PROJECTS:
        parser.add_argument("--" + project, type=Path, required=True)
    args = parser.parse_args()
    payload = {"inkdiff_version": __version__, "projects": {
        key: study(getattr(args, key), releases) for key, releases in PROJECTS.items()
    }}
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
