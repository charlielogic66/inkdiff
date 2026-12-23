"""A conservative block reader. Markdown input is never executed or rendered."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|$)")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_ITEM = re.compile(r"^ {0,3}(?:[-+*]|\d{1,9}[.)])[ \t]+")
_RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_REFERENCE = re.compile(r"^ {0,3}\[[^\]\n]+\]:[ \t]*")
_QUOTE = re.compile(r"^ {0,3}>")
_TABLE = re.compile(r"^ {0,3}\|")


@dataclass(frozen=True)
class Block:
    kind: str
    text: str
    line: int
    end: int


@dataclass
class Section:
    title: str
    level: int
    line: int
    parent: int | None
    path: tuple[str, ...]
    blocks: list[Block] = field(default_factory=list)
    children: list[str] = field(default_factory=list)


def _join(lines: list[str]) -> str:
    """Unwrap prose, keeping explicit Markdown line breaks visible."""
    chunks = []
    for index, line in enumerate(lines):
        chunks.append(line.strip())
        if index + 1 < len(lines):
            if line.endswith("  "):
                chunks.append("  \n")
            elif line.endswith("\\"):
                chunks.append("\n")
            else:
                chunks.append(" ")
    return "".join(chunks)


def parse(markdown: str) -> list[Section]:
    # Section zero owns only the prose before the first heading.
    sections = [Section("Preamble", 0, 1, None, ())]
    stack = [0]
    lines = markdown.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    pending: list[str] = []
    kind = "paragraph"

    def flush(end: int) -> None:
        nonlocal kind
        if pending:
            sections[-1].blocks.append(Block(kind, _join(pending), end - len(pending) + 1, end))
            pending.clear()
        kind = "paragraph"

    def heading(title: str, level: int, line: int) -> None:
        while sections[stack[-1]].level >= level:
            stack.pop()
        parent = stack[-1]
        sections[parent].children.append(title)
        stack.append(len(sections))
        sections.append(Section(title, level, line, parent, sections[parent].path + (title,)))

    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if not line.strip():
            flush(index - 1)
            continue
        fence = _FENCE.match(line)
        if fence and not (fence[1][0] == "`" and "`" in fence[2]):
            flush(index - 1)
            start = index
            closer = re.compile(r"^ {0,3}" + fence[1][0] + "{" + str(len(fence[1])) + r",}[ \t]*$")
            while index < len(lines):
                index += 1
                if closer.fullmatch(lines[index - 1]):
                    break
            code = "\n".join(lines[start - 1 : index])
            sections[-1].blocks.append(Block("code", code, start, index))
            continue
        atx = _ATX.match(line)
        if atx:
            flush(index - 1)
            title = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", atx[2] or "").strip()
            heading(title, len(atx[1]), index)
            continue
        underline = _SETEXT.match(line)
        if underline and pending and kind == "paragraph":
            heading(_join(pending), 1 if underline[1][0] == "=" else 2, index - len(pending))
            pending.clear()
            continue
        if _ITEM.match(line) and not _RULE.match(line):
            flush(index - 1)
            kind = "item"
        elif _REFERENCE.match(line) or _RULE.match(line) or _TABLE.match(line):
            flush(index - 1)
            kind = (
                "reference" if _REFERENCE.match(line) else "table" if _TABLE.match(line) else "rule"
            )
            pending.append(line)
            flush(index)
            continue
        elif _QUOTE.match(line):
            flush(index - 1)
            kind = "quote"
        pending.append(line)
    flush(index)
    return sections
