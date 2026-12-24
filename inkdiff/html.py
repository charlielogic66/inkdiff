"""Render static escaped text with progressive filtering and print support."""

from base64 import b64encode
from hashlib import sha256
from html import escape

from .page import CSS, JS
from .terminal import (
    counts,
    location,
    movement,
    path,
    printable,
    review_values,
    section_flags,
    title,
)


def _safe(text):
    return escape(printable(text))


def _inline(event, hide=None):
    result = []
    for chunk in event["edits"]:
        op = chunk["op"]
        if op == hide:
            continue
        text = _safe(chunk["text"])
        if op == "equal":
            result.append(text)
        else:
            element = "ins" if op == "insert" else "del"
            result.append(f"<{element}>{text}</{element}>")
    return "".join(result)


def _details(event):
    result = []
    if move := movement(event):
        result.append(f'<p class="motion">↳ {_safe(move)}</p>')
    for key, value in review_values(event["signals"]):
        result.append(
            f'<p class="signal"><strong>{key.title()}</strong><code>{_safe(value)}</code></p>'
        )
    if event["signals"].get("code") and event.get("kind") != "code":
        result.append('<p class="signal"><strong>Inline code changed</strong></p>')
    return "".join(result)


def _source(event):
    return f'<span class="line">{location(event["before"])} → {location(event["after"])}</span>'


def _block(event):
    kind = event["kind"]
    changes = " + ".join(event["changes"])
    style = "diff code" if kind == "code" else "diff"
    return f"""
    <div class="block">
      <div class="rowhead {event['changes'][0]}">{changes} {kind} {_source(event)}</div>
      <div class="inline {style}">{_inline(event)}</div>
      <div class="split"><div class="{style}">{_inline(event, 'insert')}</div>
        <div class="{style}">{_inline(event, 'delete')}</div></div>
      {_details(event)}
    </div>"""


def _article(number, event):
    ref = event["after"] or event["before"]
    name = _safe(title(ref))
    if "renamed" in event["changes"]:
        name = _inline(event)
    flags = "".join(
        f'<span class="{_safe(flag)}">{_safe(flag.title())}</span>' for flag in section_flags(event)
    )
    chips = f'<div class="chips">{flags}</div>' if flags else ""
    parent = " / ".join(ref["path"][:-1])
    # Show ancestors for nested sections whose names may repeat.
    context = f" · {_safe(parent)}" if parent else ""
    return f"""
    <article id="section-{number}" data-tags="{' '.join(event['tags'])}">
      <div class="sectionhead">
        <div class="meta"><span class="sectionno">§ {number:02}{context}</span>{_source(event)}</div>
        <h2>{name}</h2>{chips}{_details(event)}
      </div>
      {''.join(_block(b) for b in event['blocks'])}
    </article>"""


def _navigation(entries):
    links = []
    for n, entry in enumerate(entries, 1):
        ref = entry["after"] or entry["before"]
        links.append(
            f'<a href="#section-{n}" title="{_safe(path(ref))}">'
            f"<span>{n:02}</span>{_safe(title(ref))}</a>"
        )
    return f"""
    <aside>
      <div class="subline"><div class="kicker">Sections</div>
        <span id="shown" role="status">{len(entries)}</span></div>
      <input class="js-only" id="search" type="search" aria-label="Search changes" placeholder="Search changes…">
      <nav aria-label="Affected sections">{''.join(links)}</nav>
      <p>Line numbers refer to the original and revised files. Moves appear at their destination.</p>
    </aside>"""


def _tools(stats):
    filters = [
        f'<button data-filter="all" aria-pressed="true">All <span>{stats["sections"]}</span></button>'
    ]
    for tag, count in stats["tags"].items():
        filters.append(
            f'<button data-filter="{tag}" aria-pressed="false">{tag.title()} <span>{count}</span></button>'
        )
    return f"""
    <div class="tools js-only">
      <div class="filters" role="group" aria-label="Filter sections">{''.join(filters)}</div>
      <div class="switch" role="group" aria-label="Comparison style">
        <button data-view="inline" aria-pressed="true">Inline</button>
        <button data-view="split" aria-pressed="false">Split</button>
      </div>
    </div>
    <div id="none" class="empty" hidden><h2>No matching sections</h2>
      <p>Clear the search or select a different filter.</p></div>"""


def _digest(source):
    return b64encode(sha256(source.encode()).digest()).decode()


def render_html(report: dict) -> str:
    """All active content is constant. No user Markdown enters CSS, JS or URLs."""
    stats, entries = report["summary"], report["sections"]
    labels = [_safe(report[key]) for key in ("before_label", "after_label")]
    heading = _safe(report["title"] or "Revision review")
    metrics = "".join(
        f'<div class="stat"><b>{stats["block_changes"][key]}</b>{key.title()}</div>'
        for key in ("edited", "added", "removed", "moved")
    )
    if entries:
        body = _navigation(entries) + "<main>" + _tools(stats)
        body += "".join(_article(n, entry) for n, entry in enumerate(entries, 1)) + "</main>"
    else:
        body = (
            '<main class="empty"><h2>No editorial changes</h2>'
            "<p>The section structure and normalized blocks match.</p></main>"
        )
    content = f"""  <div class="hero">
    <div><div class="eyebrow">Revision review &nbsp; / &nbsp; {counts(stats['sections'], 'section')} &nbsp; · &nbsp; {counts(stats['blocks'], 'block')}</div>
      <h1>{heading}</h1>
      <div class="files">{labels[0]}<span>→</span>{labels[1]}</div>
    </div>
    <div class="metrics" aria-label="Block changes">{metrics}</div>
  </div>
  <div class="{'layout' if entries else 'unchanged'}">{body}</div>
"""
    return _page(heading, content, CSS, JS, "Navigate")


def _page(heading, content, css, js, navigation, *,
          footer="Soft line wraps are ignored. A moved block can also be edited."):
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-{_digest(css)}'; script-src 'sha256-{_digest(js)}'">
<title>{heading} · Inkdiff</title>
<style>{css}</style>
</head><body>
<header><div class="wrap bar">
  <div class="brand">
    <svg viewBox="0 0 32 34" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 29 17 15M6 26 8 12 23 5 27 9 20 24Z"/><path d="M21 6 25 2 30 7 26 11M2 32H24"/><circle cx="16" cy="16" r="2.3" fill="currentColor"/></svg>Inkdiff
  </div>
  <div class="actions js-only"><span>J / K &nbsp; {navigation} &nbsp; · &nbsp; / &nbsp; Search</span>
    <button id="print">Print report</button></div>
</div></header>
<div class="wrap">
{content}
  <footer>Inkdiff &nbsp; · &nbsp; {_safe(footer)}</footer>
</div>
<script>{js}</script>
</body></html>"""
