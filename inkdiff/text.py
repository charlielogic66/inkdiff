"""Inline edits and literal review cues. No URL resolution or network access."""

from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher

_VALUE = r"(?:\d+(?:[.,:]\d+)*|\.\d+)(?:[eE][+-]?\d+)?%?"
_TOKEN = re.compile(_VALUE + r"|[^\W\d_]+(?:['’][^\W\d_]+)*|[ \t]+|.", re.S)
_NUMBER = re.compile(r"(?<![\w.])[-+−]?" + _VALUE)
_POLICY = re.compile(
    r"\b(?:(?:must|should|ca|could|wo|would|do|does|did|is|are|was|were|has|have|had)n't|"
    r"must|shall|should|may|can|cannot|required|mandatory|optional|recommended|"
    r"allowed|prohibited|forbidden|not|no|never|without|only|except|unless)\b"
)
_MAY_DATE = re.compile(r"\b(?:may\s+\d{1,4}|\d{1,2}\s+may)\b")
_WORD = re.compile(r"\w+(?:'\w+)?")
# Unlike modal verbs, these words need a paired replacement in the same
# context. Simply adding "before" or "enabled" is common in ordinary edits.
_PAIRS = (
    ("before", "after"), ("above", "below"), ("earlier", "later"),
    ("higher", "lower"), ("more", "less"), ("minimum", "maximum"),
    ("older", "newer"), ("first", "last"), ("inside", "outside"),
    ("public", "private"), ("read", "write"), ("start", "stop"),
    ("enable", "disable"), ("enabled", "disabled"), ("enables", "disables"),
    ("enabling", "disabling"), ("include", "exclude"), ("includes", "excludes"),
    ("including", "excluding"), ("included", "excluded"),
    ("allow", "deny"), ("allows", "denies"), ("allowing", "denying"),
    ("accept", "reject"), ("accepts", "rejects"), ("accepted", "rejected"),
    ("increase", "decrease"), ("increases", "decreases"), ("increased", "decreased"),
    ("add", "remove"), ("added", "removed"), ("install", "uninstall"),
    ("installed", "uninstalled"), ("open", "close"), ("keep", "discard"),
)
_OPPOSITE = {a: b for pair in _PAIRS for a, b in (pair, pair[::-1])}
_TICKS = re.compile(r"`+")
_DESTINATION = re.compile(
    r"(?P<inline>\]\([ \t]*)|(?P<definition>^\[[^\]\n]+\]:[ \t]*)"
    r"|(?P<auto><(?:https?://|mailto:)[^<>\s]+>)|(?P<bare>https?://[^<>\s]+)",
    re.I | re.M,
)


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text)


def edits(before: str, after: str) -> list[dict]:
    """Produce a stream that reconstructs each normalized side without offsets."""
    if before == after:
        return [{"op": "equal", "text": before}] if before else []
    left, right = tokens(before), tokens(after)
    matcher = SequenceMatcher(None, left, right, autojunk=max(len(left), len(right)) > 600)
    chunks = []
    for op, i, stop_i, j, stop_j in matcher.get_opcodes():
        if op == "equal":
            chunks.append({"op": "equal", "text": "".join(left[i:stop_i])})
        else:
            if i < stop_i:
                chunks.append({"op": "delete", "text": "".join(left[i:stop_i])})
            if j < stop_j:
                chunks.append({"op": "insert", "text": "".join(right[j:stop_j])})
    return chunks


def _destination_end(text: str, start: int) -> int:
    depth = 0
    pos = start
    while pos < len(text):
        ch = text[pos]
        if ch == "\\" and pos + 1 < len(text):
            pos += 2
            continue
        if ch == "(":
            depth += 1
        if ch == ")":
            if not depth:
                break
            depth -= 1
        if ch.isspace():
            break
        pos += 1
    return pos


def _code_spans(text: str):
    spans = list(_TICKS.finditer(text))
    by_size = {}
    closing = {}
    for tick in reversed(spans):
        size = len(tick[0])
        if size in by_size:
            closing[tick.start()] = by_size[size]
        by_size[size] = tick
    pos = 0
    for tick in spans:
        if tick.start() < pos or tick.start() not in closing:
            continue
        closer = closing[tick.start()]
        yield tick, closer
        pos = closer.end()


def _inline_code(text: str) -> tuple[list[str], str]:
    code, prose = [], []
    pos = 0
    for tick, closer in _code_spans(text):
        code.append(text[tick.end() : closer.start()])
        prose.append(text[pos : tick.start()])
        pos = closer.end()
    prose.append(text[pos:])
    return code, " ".join(prose)


def _links(text: str) -> tuple[list[str], str]:
    links, prose = [], []
    pos = 0
    while match := _DESTINATION.search(text, pos):
        if match["auto"]:
            start, end = match.start() + 1, match.end() - 1
        elif match["bare"]:
            start = match.start()
            url = match[0].rstrip(".,;:!?")
            excess = max(0, url.count(")") - url.count("("))
            trailing = len(url) - len(url.rstrip(")"))
            end = start + len(url) - min(excess, trailing)
        else:
            start = match.end()
            if text.startswith("<", start) and (end := text.find(">", start + 1)) != -1:
                start += 1
            else:
                end = _destination_end(text, start)
        if end > start:
            links.append(text[start:end])
        prose.append(text[pos:start])
        pos = max(match.end(), end)
    prose.append(text[pos:])
    return links, " ".join(prose)


def _subtract(left: list[str], right: list[str]) -> list[str]:
    remaining = Counter(right)
    result = []
    for item in left:
        if remaining[item]:
            remaining[item] -= 1
        else:
            result.append(item)
    return result


def _policy_terms(before: str, after: str) -> tuple[list[str], list[str]]:
    def words(text):
        folded = text.casefold().replace("’", "'")
        return _WORD.findall(_MAY_DATE.sub(" ", folded))

    left, right = words(before), words(after)
    old = {i for i, term in enumerate(left) if _POLICY.fullmatch(term)}
    new = {i for i, term in enumerate(right) if _POLICY.fullmatch(term)}
    if set(right).intersection(_OPPOSITE[t] for t in left if t in _OPPOSITE):
        matcher = SequenceMatcher(None, left, right, autojunk=max(len(left), len(right)) > 600)
        for change, i, stop_i, j, stop_j in matcher.get_opcodes():
            # Use single-word replacements beside an unchanged anchor. Don't
            # connect unrelated terms across insertions and removed clauses.
            if change != "replace" or stop_i != i + 1 or stop_j != j + 1:
                continue
            if _OPPOSITE.get(left[i]) != right[j]:
                continue
            prior = i and j and left[i-1] == right[j-1]
            following = stop_i < len(left) and stop_j < len(right) and left[stop_i] == right[stop_j]
            if prior or following:
                old.add(i)
                new.add(j)
    return [left[i] for i in sorted(old)], [right[i] for i in sorted(new)]


def signals(before: str, after: str, fenced: bool = False, *, policy: bool = False) -> dict:
    """Show the values gained and lost in this block, preserving multiplicity."""
    if before == after:
        return {}
    if fenced:
        return {"code": True}
    old_code, old_prose = _inline_code(before)
    new_code, new_prose = _inline_code(after)
    old_links, old_words = _links(old_prose)
    new_links, new_words = _links(new_prose)
    result = {}
    checks = [
        ("links", old_links, new_links),
        ("numbers", _NUMBER.findall(old_words), _NUMBER.findall(new_words)),
    ]
    if policy and before and after:
        checks.append(("policy", *_policy_terms(old_words, new_words)))
    for key, left, right in checks:
        if left != right:
            result[key] = {"removed": _subtract(left, right), "added": _subtract(right, left)}
            if Counter(left) == Counter(right):
                result[key]["reordered"] = True
    if old_code != new_code:
        result["code"] = True
    return result
