"""Terminal output with explicit marks, even without color."""

import re
import textwrap

_CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def printable(text):
    return _CONTROLS.sub(lambda match: ascii(match[0])[1:-1], text)


def title(ref):
    return ref["title"] or "(untitled)"


def location(ref):
    if not ref:
        return "—"
    end = ref.get("end", ref["line"])
    span = f"–{end}" if end != ref["line"] else ""
    return f"L{ref['line']}{span}"


def path(ref):
    return " / ".join(s or "(untitled)" for s in ref["path"]) or "Preamble"


def counts(n, noun):
    return f"{n} {noun}{'' if n == 1 else 's'}"


def patch_note(entry):
    """Explain why a retargeted link does or does not appear in patch output."""
    if entry.get("patchable"):
        return "Patch available"
    reason = {
        "edited-context": "surrounding text changed",
        "unverified-span": "no verified inline destination",
        "unsafe-path": "unsupported file name",
        "unsafe-text": "control characters or CR-only lines",
    }.get(entry.get("patch_reason"))
    return f"Review only · {reason}" if reason else "Review only"


def render_links_text(report: dict, *, color=False, width=90, summary_only=False) -> str:
    def literal(value):
        return printable(value).replace("\t", r"\t").replace("\n", r"\n")

    totals = report["summary"]
    lines = [
        f"Inkdiff  Local links  {report['before_commit'][:12]} → {report['after_commit'][:12]}",
        f"Markdown files  {totals['before_files']} → {totals['after_files']}  ·  "
        f"Links checked  {totals['before_links']} → {totals['after_links']}",
        f"Broken links  {totals['new']} new  ·  {totals['existing']} existing  ·  {totals['fixed']} fixed",
        f"Retargeted links  {totals.get('retargeted', 0)}",
    ]
    if report.get("retargeted"):
        eligible = sum(bool(row.get("patchable")) for row in report["retargeted"])
        lines[-1] += f"  ·  {eligible} patchable  ·  {len(report['retargeted']) - eligible} review only"
    if report["exclude_sources"]:
        paths = ", ".join(literal(path) for path in report["exclude_sources"])
        lines.append(f"Excluded sources  {totals['before_excluded']} → {totals['after_excluded']}  ·  {paths}")
    if not summary_only:
        for group, label, style in (("new", "New", 31), ("retargeted", "Retargeted", 35),
                                    ("existing", "Existing", 33),
                                    ("fixed", "Fixed or removed · base revision", 32)):
            if not report.get(group):
                continue
            lines.extend(("", f"\033[1;{style}m{label}\033[0m" if color else label))
            for entry in report[group]:
                lines.append(f"{literal(entry['source'])}:{entry['line']}  {entry['reason']}  "
                             f"{entry['kind']} → {literal(entry['destination'])}")
                if group == "retargeted":
                    old, new = entry["before"], entry["after"]
                    confidence = "  ·  high confidence" if entry["confidence"] == "high" else ""
                    lines.extend((
                        f"    Base  {literal(path(old))}  ·  {location(old)}",
                        f"    Head  {literal(path(new))}  ·  {location(new)}",
                        f"    Suggested  {literal(entry['suggested_destination'])}  ·  L{entry['suggested_line']}",
                        f"    {patch_note(entry)}{confidence}",
                    ))
    return "\n".join(lines)


def movement(entry):
    before, after = entry["before"], entry["after"]
    if "moved" not in entry["changes"]:
        return ""
    if "kind" in entry:
        if before["path"] != after["path"]:
            return f"From {path(before)} · block {before['index'] + 1}"
        return f"Block {before['index'] + 1} → {after['index'] + 1}"
    if before["path"][:-1] != after["path"][:-1]:
        return f"From {path(before)}"
    return f"Section {before['index']} → {after['index']}"


def section_flags(entry):
    result = []
    for flag in entry["changes"]:
        if flag == "level":
            flag = f"H{entry['before']['level']} → H{entry['after']['level']}"
        result.append(flag)
    return result


def review_values(signals):
    for key in ("policy", "numbers", "links"):
        if key not in signals:
            continue
        data = signals[key]
        if data.get("reordered"):
            yield key, "Reordered"
        else:
            old = ", ".join(data["removed"]) or "—"
            new = ", ".join(data["added"]) or "—"
            yield key, f"{old} → {new}"


def render_text(report: dict, *, color=False, width=90, summary_only=False) -> str:
    def paint(text, style):
        safe = printable(text)
        return f"\033[{style}m{safe}\033[0m" if color else safe

    lines = [paint(f"Inkdiff  {report['before_label']} → {report['after_label']}", "1")]
    stats = report["summary"]
    if not report["changed"]:
        return "\n".join(lines + ["No editorial changes."])
    lines.append(
        "  ·  ".join(
            (
                counts(stats["sections"], "section"),
                counts(stats["blocks"], "block"),
                *(f"{n} {key}" for key, n in stats["block_changes"].items() if n),
            )
        )
    )
    lines.append("Sections to check   " + "   ".join(f"{k} {v}" for k, v in stats["tags"].items()))

    def write(prefix, text, color_code="0"):
        for line in text.split("\n"):
            chunks = textwrap.wrap(
                printable(line),
                max(20, width - len(prefix)),
                replace_whitespace=False,
                drop_whitespace=False,
                break_on_hyphens=False,
            ) or [""]
            lines.extend(paint(prefix + chunk, color_code) for chunk in chunks)

    def cues(event):
        if detail := movement(event):
            write("    ↳ ", detail, "36")
        for key, value in review_values(event["signals"]):
            write(f"    {key}  ", value, "33")

    for n, entry in enumerate(report["sections"], 1):
        before, after = entry["before"], entry["after"]
        heading = path(after or before)
        if "renamed" in entry["changes"]:
            heading = path(before) + " → " + heading
        lines.append("")
        write(f"{n:02}  ", heading, "1;36")
        flags = section_flags(entry)
        if summary_only:
            flags.extend(tag for tag in entry["tags"] if tag != "structure")
            if "structure" in entry["tags"] and not entry["changes"]:
                flags.append("blocks moved")
        elif "code" in entry["signals"]:
            flags.append("code")
        write("    ", "  ·  ".join([f"{location(before)} → {location(after)}", *flags]), "2")
        if summary_only:
            continue
        cues(entry)
        for event in entry["blocks"]:
            left, right = event["before"], event["after"]
            label = " + ".join(event["changes"]) + " " + event["kind"]
            if "code" in event["signals"] and event["kind"] != "code":
                label += " · inline code"
            lines.append("")
            write("    ", f"{location(left)} → {location(right)}  ·  {label}", "2")
            if event["changes"] == ["moved"]:
                write("    ↷ ", right["text"])
            else:
                if left:
                    write("    − ", left["text"], "31")
                if right:
                    write("    + ", right["text"], "32")
            cues(event)
    return "\n".join(lines)
