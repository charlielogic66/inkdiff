"""One-to-one section and block alignment with deterministic tie breaks."""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter, defaultdict, deque
from difflib import SequenceMatcher

from .markdown import Section
from .text import tokens

Position = tuple[int, int]


def _stationary(order: list[int]) -> set[int]:
    """Find one longest increasing subsequence of unique original positions."""
    tails: list[int] = []
    prev: dict[int, int | None] = {}
    for index in order:
        pos = bisect_left(tails, index)
        prev[index] = tails[pos - 1] if pos else None
        tails[pos : pos + 1] = [index]
    kept = set()
    if tails:
        cursor = tails[-1]
        while cursor is not None:
            kept.add(cursor)
            cursor = prev[cursor]
    return kept


def _overlap(left: Counter, right: Counter) -> float:
    if not left or not right:
        return 0.0
    return 2 * (left & right).total() / (left.total() + right.total())


def _words(text: str) -> list[str]:
    return [word for word in tokens(text.casefold()) if not word.isspace()]


def _signature(section: Section) -> Counter:
    words = Counter()
    for block in section.blocks:
        words.update(token for token in _words(block.text) if any(ch.isalnum() for ch in token))
    # Heading-only containers still have useful evidence in their direct children.
    words.update(("child", title.casefold()) for title in section.children)
    return words


def match_sections(old: list[Section], new: list[Section]) -> tuple[dict[int, int], set[int]]:
    """Map old to new section indexes and return moved old indexes."""
    pairs = {0: 0}
    available = set(range(1, len(new)))

    def exact(key):
        buckets = defaultdict(deque)
        for j in sorted(available):
            buckets[key(new[j])].append(j)
        for i, section in enumerate(old):
            if i not in pairs and (choices := buckets.get(key(section))):
                pairs[i] = choices.popleft()
                available.remove(pairs[i])

    def body(section):
        return tuple((b.kind, b.text) for b in section.blocks), tuple(section.children)

    # A repeated heading can exchange places with its namesake. Prefer its body
    # to occurrence number, while retaining ancestry as an additional cue.
    exact(lambda s: (s.path, body(s)))
    exact(lambda s: (s.title, body(s)))
    # When both copies of a repeated section changed, pair the most similar
    # bodies before falling back to occurrence order within the same path.
    repeats = defaultdict(list)
    for j in sorted(available):
        repeats[new[j].path].append(j)
    options = []
    memo = {}
    old_counts = Counter(s.path for i, s in enumerate(old) if i not in pairs)
    for i, a in enumerate(old):
        if i in pairs or max(old_counts[a.path], len(repeats[a.path])) < 2:
            continue
        words = _signature(a)
        for j in repeats[a.path]:
            if j not in memo:
                memo[j] = _signature(new[j])
            overlap = _overlap(words, memo[j])
            if overlap >= 0.5:
                options.append((-overlap, abs(i - j), i, j))
    for _, _, i, j in sorted(options):
        if i not in pairs and j in available:
            pairs[i] = j
            available.remove(j)

    exact(lambda s: s.path)
    exact(lambda s: s.title.casefold())

    signatures = {j: _signature(new[j]) for j in available}
    candidates = []
    for i, a in enumerate(old):
        if i in pairs:
            continue
        words = _signature(a)
        for j, right in signatures.items():
            b = new[j]
            content = _overlap(words, right)
            title = SequenceMatcher(None, a.title.casefold(), b.title.casefold()).ratio()
            near = pairs.get(a.parent) == b.parent and a.level == b.level
            if (
                content >= 0.60
                or (title >= 0.76 and near)
                or (title >= 0.5 and content >= 0.36 and near)
            ):
                score = 0.67 * content + 0.33 * title + 0.05 * near
                candidates.append((-score, abs(i - j), i, j))
    for _, _, i, j in sorted(candidates):
        if i not in pairs and j in available:
            pairs[i] = j
            available.remove(j)

    siblings = defaultdict(list)
    moved = set()
    for i, j in sorted(pairs.items(), key=lambda pair: pair[1]):
        if i == 0:
            continue
        if pairs.get(old[i].parent) != new[j].parent:
            moved.add(i)
        else:
            siblings[old[i].parent].append(i)
    for order in siblings.values():
        moved.update(set(order) - _stationary(order))
    return pairs, moved


def _block_score(left: list[str], right: list[str]) -> float:
    matcher = SequenceMatcher(None, left, right, autojunk=max(len(left), len(right)) > 600)
    if matcher.quick_ratio() < 0.48:
        return 0.0
    return matcher.ratio()


def match_blocks(
    old: list[Section], new: list[Section], sections: dict[int, int]
) -> tuple[dict[Position, Position], set[Position]]:
    """Reserve exact matches before applying fuzzy matching within sections."""
    pairs: dict[Position, Position] = {}
    unmatched = {(j, y) for j, section in enumerate(new) for y in range(len(section.blocks))}
    buckets = defaultdict(deque)
    for j, y in sorted(unmatched):
        block = new[j].blocks[y]
        buckets[(j, block.kind, block.text)].append((j, y))
    for i, j in sections.items():
        for x, block in enumerate(old[i].blocks):
            if choices := buckets.get((j, block.kind, block.text)):
                pairs[i, x] = choices.popleft()
                unmatched.remove(pairs[i, x])

    def remaining(document, include):
        values = defaultdict(list)
        for i, section in enumerate(document):
            for x, block in enumerate(section.blocks):
                if include((i, x)):
                    values[block.kind, block.text].append((i, x))
        return values

    left = remaining(old, lambda pos: pos not in pairs)
    right = remaining(new, unmatched.__contains__)
    for key, sources in left.items():
        destinations = right.get(key, [])
        if len(sources) == len(destinations) == 1 and key[0] != "rule":
            pairs[sources[0]] = destinations[0]
            unmatched.remove(destinations[0])

    moved = {a for a, b in pairs.items() if sections.get(a[0]) != b[0]}
    for i, j in sections.items():
        targets = {y: _words(b.text) for y, b in enumerate(new[j].blocks) if (j, y) in unmatched}
        candidates = []
        for x, a in enumerate(old[i].blocks):
            if (i, x) in pairs:
                continue
            source = _words(a.text)
            for y, target in targets.items():
                if a.kind != new[j].blocks[y].kind:
                    continue
                score = _block_score(source, target)
                if score >= 0.48:
                    candidates.append((-score, abs(x - y), x, y))
        for _, _, x, y in sorted(candidates):
            if (i, x) not in pairs and (j, y) in unmatched:
                pairs[i, x] = j, y
                unmatched.remove((j, y))
        local = [x for x in range(len(old[i].blocks)) if pairs.get((i, x), (None,))[0] == j]
        order = sorted(local, key=lambda x: pairs[i, x][1])
        moved.update((i, x) for x in set(order) - _stationary(order))
    return pairs, moved
