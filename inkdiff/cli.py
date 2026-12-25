"""Command line entry point. File errors are distinct from review findings."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys

from . import __version__, compare, compare_git, compare_links
from .gitreview import TAGS
from .terminal import printable, render_text

_LINK_GATES = {"broken-links": "new", "retargeted-links": "retargeted"}


def _read(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} is not UTF-8 (byte {exc.start})") from exc


def _write(path, output):
    # Exclusive creation covers hard links and dangling symlinks as well as
    # accidental reuse of a report path. Emit LF to preserve the HTML hashes.
    try:
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(output)
    except FileExistsError as exc:
        raise ValueError(f"Refusing to overwrite {path}. Choose a new output file.") from exc


def _check(report, args):
    if args.check:
        return report["changed"]
    stats = report["summary"]
    if args.links:
        return any(stats[_LINK_GATES[cue]] for cue in args.fail_on or ())
    return any(
        stats["files"] > stats["statuses"]["modified"]
        if tag == "paths" else stats["tags"].get(tag, 0) > 0
        for tag in args.fail_on or ()
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="inkdiff",
        description="Review Markdown drafts, compare commits, or check local links across a repository.",
        epilog="Returns 0 on success, 1 for selected findings, and 2 for usage or input errors.",
        allow_abbrev=False,
    )
    parser.add_argument("before", help="original Markdown file or Git base revision")
    parser.add_argument("after", help="revised Markdown file or Git head revision")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--git", action="store_true", help="review changed Markdown files in two commits")
    mode.add_argument("--links", action="store_true",
                      help="check local links in all Markdown files in two commits")
    parser.add_argument("--repo", type=Path, help="repository for --git or --links (default: current directory)")
    parser.add_argument("--exclude-source", action="append", metavar="PATH", default=[],
                        help="skip links from a repository-relative file or subtree (repeatable, --links only)")
    parser.add_argument(
        "-f",
        "--format",
        choices=("text", "json", "html", "patch"),
        default="text",
        help="report format (default text). With --links, patch suggests fixes on unchanged lines only",
    )
    parser.add_argument("-o", "--output", type=Path, help="write to a new file instead of stdout")
    parser.add_argument("--summary", action="store_true", help="short text report")
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument(
        "--check", action="store_true",
        help="exit 1 for editorial or path changes, or for new breakage with --links",
    )
    checks.add_argument(
        "--fail-on", action="append", choices=(*TAGS, "paths", *_LINK_GATES),
        help="exit 1 on any selected cue (repeatable). With --links use broken-links or retargeted-links",
    )
    parser.add_argument("--no-color", action="store_true", help="disable terminal colors")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    if args.summary and args.format != "text":
        parser.error("--summary requires --format text")
    if args.repo is not None and not (args.git or args.links):
        parser.error("--repo requires --git or --links")
    if args.exclude_source and not args.links:
        parser.error("--exclude-source requires --links")
    if args.format == "patch" and not args.links:
        parser.error("--format patch requires --links")
    cues = set(args.fail_on or ())
    if args.links and cues - _LINK_GATES.keys():
        parser.error("--links only accepts --fail-on broken-links or retargeted-links")
    for gate in _LINK_GATES:
        if not args.links and gate in cues:
            parser.error(f"--fail-on {gate} requires --links")
    if not args.git and "paths" in cues:
        parser.error("--fail-on paths requires --git")
    try:
        if args.links:
            report = compare_links(args.repo or Path.cwd(), args.before, args.after,
                                   exclude_sources=args.exclude_source)
        elif args.git:
            report = compare_git(args.repo or Path.cwd(), args.before, args.after)
        else:
            before, after = Path(args.before), Path(args.after)
            report = compare(
                _read(before), _read(after), before_label=before.name, after_label=after.name,
            )
        if args.format == "json":
            output = json.dumps(report, ensure_ascii=False, indent=2)
        elif args.format == "patch":
            from .linkpatch import render_patch

            output, skipped = render_patch(args.repo or Path.cwd(), report)
            if skipped:
                print(f"Inkdiff skipped {skipped} retargeted link{'s' if skipped != 1 else ''}. "
                      "Check the reason with -f text.",
                      file=sys.stderr)
        elif args.format == "html":
            if args.links:
                from .links_view import render_links as render_html
            elif args.git:
                from .overview import render_git_html as render_html
            else:
                from .html import render_html
            output = render_html(report)
        else:
            tty = sys.stdout.isatty() and not args.output
            renderer = render_text
            if args.links:
                from .terminal import render_links_text

                renderer = render_links_text
            elif args.git:
                from .overview import render_git_text

                renderer = render_git_text
            output = renderer(
                report,
                summary_only=args.summary,
                color=tty and not args.no_color and "NO_COLOR" not in os.environ,
                width=shutil.get_terminal_size().columns if tty else 90,
            )
        if args.format != "patch":
            output += "\n"
        if args.output:
            _write(args.output, output)
        elif not sys.stdout.isatty() and hasattr(sys.stdout, "buffer"):
            # Redirected reports always use UTF-8, including on legacy locales.
            sys.stdout.buffer.write(output.encode("utf-8"))
            sys.stdout.buffer.flush()
        else:
            print(output, end="")
    except BrokenPipeError:
        # A reader such as head may close the pipe during a large review.
        # Suppress a second exception when the interpreter flushes at exit.
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        return 0
    except (OSError, ValueError) as exc:
        parser.error(printable(str(exc)))
    return int(_check(report, args))
