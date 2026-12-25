"""Read Markdown destinations and GitHub-style anchors without rendering source."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from html import unescape
import re
from unicodedata import category

from .markdown import _FENCE, _ITEM, parse
from .terminal import printable
from .text import _code_spans, _destination_end


@dataclass(frozen=True)
class Heading:
    path: tuple[str, ...]
    line: int
    stem: str


@dataclass
class Document:
    anchors: set[str]
    links: list[tuple[int, str, str]]
    # Only unambiguous generated headings can establish section identity.
    headings: dict[str, Heading]
    link_lines: dict[int, str]
    # Map occurrence index to the one-based column of a literal inline URL.
    inline_columns: dict[int, int]
    # Complete parsed inline links, including the original label syntax.
    inline_tokens: dict[int, str]
    safe_text: bool


_QUOTE = re.compile(r"^(?: {0,3}>[ \t]?)+")
_LITERAL = re.compile(
    r"<!--.*?(?:-->|\Z)|<(pre|code|script|style)\b[^<>]*>.*?(?:</\1\s*>|\Z)",
    re.I | re.S,
)
_LABEL = r"\[((?:\\.|[^\[\]\\]){0,999})\]"
_DEFINITION = re.compile(r"^ {0,3}" + _LABEL + r":[ \t]*")
_REFERENCE = re.compile(_LABEL)
_ANGLE = re.compile(r"<((?:\\.|[^<>\\])*)>")
_SPACE = re.compile(r"[ \t]*")
_TITLE = re.compile(r'''(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\))[ \t]*''')
_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])|&(?:#\d{1,7}|#[xX][a-fA-F0-9]{1,6}|[a-zA-Z]\w{1,31});")
_TAG = re.compile(r'''<(/?[a-zA-Z][\w:-]*)(?=[\s/>])((?:[^"'<>]|"[^"]*"|'[^']*')*)>''')
_ATTR = re.compile(
    r'''\s+([a-zA-Z_:][\w:.-]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?'''
)
_HEADING_ID = re.compile(r"(?:^|\s)\{:?\s*#([^\s{}]+)\s*\}$")
_EMPHASIS = re.compile(r"(?<!\w)_{1,3}(?=\S)|(?<=\S)_{1,3}(?!\w)")


def _expand(value):
    return _ESCAPE.sub(lambda m: m[1] or unescape(m[0]), value)


def _prose(lines):
    """Keep original line coordinates, including through unclosed fences."""
    lines = lines.copy()
    closer = None
    for i, line in enumerate(lines):
        line = _QUOTE.sub("", line)
        if closer:
            if closer.fullmatch(line):
                closer = None
            lines[i] = ""
            continue
        if line.startswith(("    ", "\t")):
            lines[i] = ""
            continue
        fence = _FENCE.match(_ITEM.sub("", line))
        if fence and not (fence[1][0] == "`" and "`" in fence[2]):
            closer = re.compile(r"^ {0,3}" + fence[1][0] + "{" + str(len(fence[1])) + r",}[ \t]*$")
            lines[i] = ""
        else:
            lines[i] = line
    return "\n".join(lines)


def _mask_code(text):
    """Hide inline code without changing character offsets or line numbers."""
    parts = []
    start = 0
    for left, right in _code_spans(text):
        parts.append(text[start:left.start()])
        parts.append(re.sub(r"[^\n]", " ", text[left.start():right.end()]))
        start = right.end()
    return "".join(parts) + text[start:]


def _destination(line, pos, *, inline):
    start = _SPACE.match(line, pos).end()
    angle = _ANGLE.match(line, start)
    if angle:
        value, end = angle[1], angle.end()
    else:
        end = _destination_end(line, start)
        value = line[start:end]
        if not value or value.startswith("<"):
            return None
    next_pos = _SPACE.match(line, end).end()
    if next_pos > end and (title := _TITLE.match(line, next_pos)):
        next_pos = title.end()
    if inline:
        if not line.startswith(")", next_pos):
            return None
        next_pos += 1
    elif next_pos != len(line):
        return None
    return _expand(value), next_pos


def _label(text):
    return " ".join(text.casefold().split())


def _definitions(lines):
    definitions = {}
    for i, line in enumerate(lines):
        match = _DEFINITION.match(line)
        if not match or not (key := _label(match[1])):
            continue
        row, pos = i, match.end()
        if pos == len(line) and i + 1 < len(lines):
            row, pos = i + 1, 0
        if value := _destination(lines[row], pos, inline=False):
            definitions.setdefault(key, value[0])
            lines[i] = lines[row] = ""
    return definitions


def _suffix(line, start, close, definitions):
    pos = close + 1
    if line.startswith("(", pos):
        if dest := _destination(line, pos + 1, inline=True):
            return dest
    if not definitions:
        return None
    ref = _REFERENCE.match(line, pos)
    if ref and ref[1]:
        key = _label(ref[1])
    elif close - start <= 1000:
        key = _label(line[start+1:close])
    else:
        return None
    if key in definitions:
        return definitions[key], ref.end() if ref else pos
    return None


def _attributes(text):
    # Parse left-to-right so href inside a quoted title, data-href or a
    # duplicate attribute cannot accidentally supply another destination.
    attrs = {}
    pos = 0
    while attr := _ATTR.match(text, pos):
        value = next((s for s in attr.groups()[1:] if s is not None), "")
        attrs.setdefault(attr[1].lower(), unescape(value))
        pos = attr.end()
    return attrs if text[pos:].strip() in ("", "/") else {}


def _links(line, definitions, anchors=None, following=""):
    # A stack keeps the image in [![alt](picture)](page) separate from its
    # enclosing link. Consume each matched destination and optional title once.
    stack = []
    pos = 0
    while pos < len(line):
        char = line[pos]
        if char == "\\":
            pos += 2
            continue
        if char == "<" and (tag := _TAG.match(line, pos)):
            name = tag[1].lower()
            attrs = _attributes(tag[2])
            if anchors is not None and not name.startswith("/"):
                if attrs.get("id"):
                    anchors.add(attrs["id"])
                if name == "a" and attrs.get("name"):
                    anchors.add(attrs["name"])
            if name == "a" and attrs.get("href"):
                yield pos, tag.end(), "link", attrs["href"].strip(), None
            elif name == "img" and attrs.get("src"):
                yield pos, tag.end(), "image", attrs["src"].strip(), None
            pos = tag.end()
            continue
        if char == "[" or line.startswith("![", pos):
            image = char == "!"
            pos += int(image)
            stack.append((pos, "image" if image else "link"))
        elif char == "]" and stack:
            start, kind = stack.pop()
            # A single newline and indentation may follow the opening '('.
            # Offsets beyond this line count characters used on the next one.
            text = line
            if following and line.startswith("(", pos+1) and _SPACE.match(line, pos+2).end() == len(line):
                text += following
            if dest := _suffix(text, start, pos, definitions):
                yield pos + 1, dest[1], kind, dest[0], start
                pos = dest[1]
                continue
        pos += 1


def _slug(title, definitions):
    # Keep the displayed labels and code contents, without destination text.
    parts, start = [], 0
    for pos, end, _, _, _ in _links(_mask_code(title), definitions):
        parts.append(title[start:pos])
        start = end
    text = _TAG.sub("", "".join(parts) + title[start:])
    text = _expand(_EMPHASIS.sub("", text)).strip().lower().replace(" ", "-")
    return "".join(ch for ch in text if ch in "-_" or category(ch)[0] in "LMN")


def read_document(markdown: str) -> Document:
    normalized = markdown.removeprefix("\ufeff").replace("\r\n", "\n")
    original = normalized.replace("\r", "\n").split("\n")
    text = _prose(original)
    # Restrict matching backticks to their paragraph. Preserve the original
    # headings separately so code such as `--help` contributes to the slug.
    masked = "\n\n".join(_mask_code(p) for p in text.split("\n\n"))
    # Find comments and literal HTML regions after hiding inline examples.
    # Also remove those regions from the text passed to the heading reader.
    parts, start = [], 0
    for match in _LITERAL.finditer(masked):
        parts.extend((text[start:match.start()], "\n" * match[0].count("\n")))
        start = match.end()
    headings = "".join(parts) + text[start:]
    masked = _LITERAL.sub(lambda m: "\n" * m[0].count("\n"), masked).split("\n")
    definitions = _definitions(masked)
    anchors, links = set(), []
    link_lines, inline_columns, inline_tokens = {}, {}, {}
    for number, line in enumerate(masked, 1):
        if "[" in line or "<" in line:
            following = masked[number] if number < len(masked) else ""
            for start, end, kind, destination, opening in _links(line, definitions, anchors, following):
                raw = link_lines[number] = original[number - 1]
                if (kind == "link" and opening is not None and end <= len(line)
                        and line.startswith("(", start) and "#" in destination):
                    inline_tokens[len(links)] = line[opening:end]
                # The parser strips quotes, comments and inline examples. Only
                # trust offsets if the line survived intact, including escapes.
                if raw == line and line[start:end] == f"({destination})":
                    inline_columns[len(links)] = start + 2
                links.append((number, kind, destination))
                if end > len(line):
                    masked[number] = following[end - len(line):]

    # Reserve generated anchor IDs independently of explicit custom anchors.
    taken, generated = {}, {}
    paths = [()]
    for heading in parse(headings)[1:]:
        explicit = _HEADING_ID.search(heading.title)
        title = heading.title[:explicit.start()] if explicit else heading.title
        base = _slug(title, definitions)
        paths.append(paths[heading.parent] + (base,))
        if explicit:
            anchors.add(explicit[1])
            continue
        slug = base
        while slug in taken:
            taken[base] += 1
            slug = f"{base}-{taken[base]}"
        taken[slug] = 0
        generated[slug] = (paths[-1], Heading(heading.path, heading.line, base))
    # Count normalized paths so formatting alone cannot distinguish two
    # otherwise identical branches. Explicit aliases may shadow any slug.
    counts = Counter(paths)
    unique = {slug: heading for slug, (path, heading) in generated.items()
              if slug not in anchors and counts[path] == 1 and all(path)}
    return Document(anchors.union(taken), links, unique, link_lines, inline_columns, inline_tokens,
                    printable(normalized) == normalized)
