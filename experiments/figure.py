"""Validate aggregate counts and render the substitution study without dependencies."""
from __future__ import annotations

import json
from pathlib import Path

from .run import PROJECTS
from .transfer import GROUPS, SNAPSHOTS

ROOT = Path(__file__).parent


def read(stem):
    return json.loads((ROOT / f"{stem}.json").read_text(encoding="utf-8"))


def require(condition):
    if not condition:
        raise ValueError("Mismatched snapshots or inconsistent counts.")


def substitutions():
    old = read("baseline")["projects"]
    new = read("revised")["projects"]
    before = read("transfer-before")
    after = read("transfer-after")
    require(old.keys() == new.keys() == PROJECTS.keys())
    require(before.keys() == after.keys() == SNAPSHOTS.keys())
    for key, versions in PROJECTS.items():
        a, b = old[key], new[key]
        require(a["versions"] == b["versions"] == dict(versions))
        require(a["eligible_excerpts"] == b["eligible_excerpts"])
        for project in (a, b):
            intervals = [(row["base"], row["head"]) for row in project["intervals"]]
            require(intervals == [(a[0], b[0]) for a, b in zip(versions, versions[1:])])
            for row in project["intervals"]:
                summary = row["summary"]
                require(sum(summary["statuses"].values()) == summary["files"])
                require(0 <= summary["editorial_files"] <= summary["files"])
                require(all(0 <= n <= summary["editorial_files"] for n in row["tagged_files"].values()))
            for probe in project["probes"].values():
                require(0 <= probe["hits"] <= probe["trials"] <= project["eligible_excerpts"])
                require(0 <= probe["control_hits"] <= probe["trials"])
        for tag, probe in a["probes"].items():
            require(probe["trials"] == b["probes"][tag]["trials"])
    for key, (version, revision) in SNAPSHOTS.items():
        a, b = before[key], after[key]
        require(a["version"] == b["version"] == version)
        require(a["revision"] == b["revision"] == revision)
        require(a["eligible_excerpts"] == b["eligible_excerpts"])
        for group in GROUPS:
            require(a["groups"][group]["trials"] == b["groups"][group]["trials"])
            for counts in (a["groups"][group], b["groups"][group]):
                require(0 <= counts["direction"] <= counts["hits"])
                require(all(0 <= n <= counts["trials"] for n in counts.values()))

    def total(data, key, group=None):
        if group is None:
            return sum(d["probes"]["opposite"][key] for d in data.values())
        return sum(d["groups"][group][key] for d in data.values())

    yield ("Development", "Original pairs", total(old, "hits"), total(new, "hits"), total(old, "trials"))
    for group, words in (("known_words", "Original pairs"), ("other_words", "Additional pairs")):
        yield ("New projects", words, total(before, "hits", group),
               total(after, "hits", group), total(after, "trials", group))


def render():
    rows = list(substitutions())
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 385" role="img" aria-labelledby="title desc">',
        '<title id="title">How often did word substitutions trigger the policy cue?</title>',
        '<desc id="desc">' + " ".join(
            f"{label}, {group}. Baseline {x} of {n}. Revised {y} of {n}."
            for label, group, x, y, n in rows
        ) + '</desc>',
        '<rect width="900" height="385" rx="16" fill="#f6f4eb"/>',
        '<g fill="#143f38" font-family="Arial, sans-serif">',
        '<text x="32" y="35" font-size="13" letter-spacing="2" font-weight="bold">INKDIFF   /   CONTROLLED EDITS</text>',
        '<text x="32" y="78" font-family="Georgia, serif" font-size="31">Which substitutions triggered the policy cue?</text>',
        '<g font-size="14" fill="#34564d" font-weight="bold">',
        '<text x="32" y="124">Documents</text><text x="210" y="124">Words</text>',
        '<text x="457" y="124" text-anchor="end">Baseline</text>',
        '<text x="500" y="124">Revised detector</text>',
        '<text x="866" y="124" text-anchor="end">Hits / trials</text></g>',
    ]
    for i, (project, words, old, new, n) in enumerate(rows):
        y = 170 + 58 * i
        require(n > 0)
        lines.extend([
            f'<path d="M32 {y-32}h836" stroke="#c9d2c8"/>',
            '<g font-size="18">',
            f'<text x="32" y="{y}">{project}</text><text x="210" y="{y}">{words}</text>',
            f'<text x="457" y="{y}" text-anchor="end">{old} / {n}</text>',
            f'<rect x="500" y="{y-16}" width="245" height="18" rx="4" fill="#dce3db"/>',
            f'<rect x="500" y="{y-16}" width="{245*new/n:.3f}" height="18" rx="4" fill="#16715e"/>',
            f'<text x="866" y="{y}" text-anchor="end" font-weight="bold">{new} / {n}</text></g>',
        ])
    lines.extend([
        '<path d="M32 312h836" stroke="#c9d2c8"/>',
        '<g fill="#34564d" font-size="15">',
        '<text x="32" y="338">Development uses MkDocs and uv. The other two rows use Poetry and Pydantic.</text>',
        '<text x="32" y="361">Each trial swaps one word in an excerpt. The bar shows the share with a policy cue.</text>',
        '</g></g></svg>',
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(render(), end="")
