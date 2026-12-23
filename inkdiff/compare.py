"""Assemble an auditable, deterministic comparison, independent of presentation."""

from __future__ import annotations

from collections import Counter

from .markdown import parse
from .matching import match_blocks, match_sections
from .text import edits, signals


def _section_ref(sections, index):
    if index is None:
        return None
    section = sections[index]
    return {
        "index": index,
        "title": section.title,
        "path": list(section.path),
        "level": section.level,
        "line": section.line,
    }


def _block_ref(sections, position):
    if position is None:
        return None
    section, index = position
    block = sections[section].blocks[index]
    return {
        "section": section,
        "path": list(sections[section].path),
        "index": index,
        "line": block.line,
        "end": block.end,
        "text": block.text,
    }


def _block_change(old, new, source, target, moved):
    before, after = _block_ref(old, source), _block_ref(new, target)
    left = before["text"] if before else ""
    right = after["text"] if after else ""
    if source is None:
        kind, flags = new[target[0]].blocks[target[1]].kind, ["added"]
    else:
        kind = old[source[0]].blocks[source[1]].kind
        flags = ["removed"] if not after else ["edited"] if left != right else []
    if moved:
        flags.append("moved")
    if not flags:
        return None
    return {
        "kind": kind,
        "before": before,
        "after": after,
        "changes": flags,
        "signals": signals(
            left,
            right,
            kind == "code",
            policy=kind in {"paragraph", "item", "quote", "table"},
        ),
        "edits": edits(left, right),
    }


def _section_changes(before, after, moved):
    if before is None:
        return ["added"]
    if after is None:
        return ["removed"]
    changes = []
    if before["title"] != after["title"]:
        changes.append("renamed")
    if before["level"] != after["level"]:
        changes.append("level")
    if moved:
        changes.append("moved")
    return changes


def compare(
    before: str, after: str, *, before_label: str = "Before", after_label: str = "After"
) -> dict:
    """Return a versioned, JSON-compatible review of two Markdown strings."""
    old, new = parse(before), parse(after)
    sections, moved_sections = match_sections(old, new)
    blocks, moved_blocks = match_blocks(old, new, sections)
    previous_section = {j: i for i, j in sections.items()}
    previous_block = {b: a for a, b in blocks.items()}

    entries = []
    order = [(previous_section.get(j), j) for j in range(len(new))]
    order.extend((i, None) for i in range(len(old)) if i not in sections)
    for i, j in order:
        left, right = _section_ref(old, i), _section_ref(new, j)
        changes = _section_changes(left, right, i in moved_sections)
        pairs = []
        if right:
            for y in range(len(new[j].blocks)):
                pairs.append((previous_block.get((j, y)), (j, y)))
        if left:
            pairs.extend(((i, x), None) for x in range(len(old[i].blocks)) if (i, x) not in blocks)
        events = []
        for source, target in pairs:
            event = _block_change(old, new, source, target, source in moved_blocks)
            if event:
                events.append(event)
        if not changes and not events:
            continue
        old_title = left["title"] if left else ""
        new_title = right["title"] if right else ""
        cues = signals(old_title, new_title)
        tags = set(cues)
        if changes:
            tags.add("structure")
        for event in events:
            tags.update(event["signals"])
            if "moved" in event["changes"]:
                tags.add("structure")
        entries.append(
            {
                "before": left,
                "after": right,
                "changes": changes,
                "edits": edits(old_title, new_title),
                "signals": cues,
                "tags": sorted(tags),
                "blocks": events,
            }
        )

    block_counts = Counter(
        flag for entry in entries for event in entry["blocks"] for flag in event["changes"]
    )
    summary = {
        "sections": len(entries),
        "blocks": sum(len(entry["blocks"]) for entry in entries),
        "block_changes": {
            key: block_counts[key] for key in ("added", "removed", "edited", "moved")
        },
        "tags": {
            tag: sum(tag in entry["tags"] for entry in entries)
            for tag in ("structure", "numbers", "links", "code")
        },
    }
    if policy_count := sum("policy" in entry["tags"] for entry in entries):
        summary["tags"]["policy"] = policy_count
    title = next((s.title for s in new if s.level == 1), "")
    return {
        "schema_version": 1,
        "title": title,
        "before_label": before_label,
        "after_label": after_label,
        "changed": bool(entries),
        "summary": summary,
        "sections": entries,
    }
