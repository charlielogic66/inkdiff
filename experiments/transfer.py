"""Probe substitution cues on two other documentation snapshots.

Use one local source tree per process. Running this against the pre-change
checkout and again against the current code keeps the comparator independent
of the experiment driver. Never output input text or paths.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from inkdiff import compare

from .run import OPPOSITES, documents, excerpts

SNAPSHOTS = {
    "poetry": ("2.1.3", "84eeadc21f92a04d46ea769e3e39d7c902e44136"),
    "pydantic": ("v2.11.7", "5f033e46c54fea1b59b6894d6527daf49475e690"),
}

# Freeze the second vocabulary before looking at either snapshot's scores.
# Run both directions. These are stress tests of lexical coverage, not claims
# that the two words are antonyms in every sentence.
NEW_PAIRS = (
    ("increase", "decrease"), ("start", "stop"), ("open", "close"),
    ("accept", "reject"), ("add", "remove"), ("hide", "show"),
    ("allow", "deny"), ("save", "discard"),
)
NEW_WORDS = {x: y for a, b in NEW_PAIRS for x, y in ((a, b), (b, a))}
GROUPS = {"known_words": OPPOSITES, "other_words": NEW_WORDS}
MEASURES = ("trials", "hits", "direction", "deletion", "addition", "inline_code")


def trial(text, match, replacement):
    """Create a paired case and three controls, all from the same excerpt."""
    left, right = text[:match.start()], text[match.end():]
    token = match[0]
    edited = left + replacement + right
    if token == replacement:
        raise ValueError("No token changed.")

    def policy(original, change):
        return [
            event["signals"]["policy"]
            for section in compare(original, change)["sections"]
            for event in section["blocks"] if "policy" in event["signals"]
        ]

    signals = policy(text, edited)
    old_code = left + "`" + token + "`" + right
    new_code = left + "`" + replacement + "`" + right
    return {
        "trials": 1,
        "hits": int(bool(signals)),
        "direction": int(any(
            token in s["removed"] and replacement in s["added"]
            for s in signals
        )),
        "deletion": int(bool(policy(text, left + right))),
        "addition": int(bool(policy(text, text + " Extra term " + replacement + "."))),
        "inline_code": int(bool(policy(old_code, new_code))),
    }


def sample(contexts, words):
    pattern = re.compile(r"\b(?:" + "|".join(words) + r")\b")
    totals = Counter({key: 0 for key in MEASURES})
    for text in contexts:
        match = pattern.search(text)
        if match:
            totals.update(trial(text, match, words[match[0]]))
    return dict(totals)


def study(repo, version, head):
    docs = list(documents(repo, head))
    contexts = sorted({x for doc in docs for x in excerpts(doc) if not re.search(r"[\[\]/]|://", x)})
    return {
        "version": version, "revision": head,
        "distinct_docs": len(docs), "eligible_excerpts": len(contexts),
        "groups": {name: sample(contexts, group) for name, group in GROUPS.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for project in SNAPSHOTS:
        parser.add_argument("--" + project, type=Path, required=True)
    args = parser.parse_args()
    results = {k: study(getattr(args, k), *pin) for k, pin in SNAPSHOTS.items()}
    print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
