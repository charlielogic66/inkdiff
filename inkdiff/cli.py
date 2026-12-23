"""Command line entry point. File errors are distinct from review findings."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys

from . import __version__, compare, compare_git
from .gitreview import TAGS
from .terminal import printable, render_text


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
    return any(
        stats["files"] > stats["statuses"]["modified"]
        if tag == "paths" else stats["tags"].get(tag, 0) > 0
        for tag in args.fail_on or ()
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="inkdiff",
        description="Review two Markdown drafts or all Markdown files between Git commits.",
        epilog="Returns 0 on success, 1 for selected changes, and 2 for usage or input errors.",
        allow_abbrev=False,
    )
    parser.add_argument("before", help="original Markdown file or Git base revision")
    parser.add_argument("after", help="revised Markdown file or Git head revision")
    parser.add_argument("--git", action="store_true", help="compare two local Git commits")
    parser.add_argument("--repo", type=Path, help="repository for --git (default: current directory)")
    parser.add_argument(
        "-f",
        "--format",
        choices=("text", "json", "html"),
        default="text",
        help="report format (defaults to text)",
    )
    parser.add_argument("-o", "--output", type=Path, help="write to a new file instead of stdout")
    parser.add_argument("--summary", action="store_true", help="only list sections or files (text)")
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument(
        "--check", action="store_true", help="exit 1 on editorial changes or Git path changes"
    )
    checks.add_argument(
        "--fail-on", action="append", choices=(*TAGS, "paths"),
        help="exit 1 for this finding (repeat to match any selected category)",
    )
    parser.add_argument("--no-color", action="store_true", help="disable terminal colors")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    if args.summary and args.format != "text":
        parser.error("--summary requires --format text")
    if not args.git and (args.repo is not None or "paths" in (args.fail_on or ())):
        parser.error("--repo and --fail-on paths require --git")
    try:
        if args.git:
            report = compare_git(args.repo or Path.cwd(), args.before, args.after)
        else:
            before, after = Path(args.before), Path(args.after)
            report = compare(
                _read(before), _read(after), before_label=before.name, after_label=after.name,
            )
        if args.format == "json":
            output = json.dumps(report, ensure_ascii=False, indent=2)
        elif args.format == "html":
            if args.git:
                from .overview import render_git_html as render_html
            else:
                from .html import render_html
            output = render_html(report)
        else:
            tty = sys.stdout.isatty() and not args.output
            renderer = render_text
            if args.git:
                from .overview import render_git_text

                renderer = render_git_text
            output = renderer(
                report,
                summary_only=args.summary,
                color=tty and not args.no_color and "NO_COLOR" not in os.environ,
                width=shutil.get_terminal_size().columns if tty else 90,
            )
        if args.output:
            _write(args.output, output + "\n")
        elif not sys.stdout.isatty() and hasattr(sys.stdout, "buffer"):
            # Redirected reports always use UTF-8, including on legacy locales.
            sys.stdout.buffer.write((output + "\n").encode("utf-8"))
            sys.stdout.buffer.flush()
        else:
            print(output)
    except BrokenPipeError:
        # A reader such as head may close the pipe during a large review.
        # Suppress a second exception when the interpreter flushes at exit.
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        return 0
    except (OSError, ValueError) as exc:
        parser.error(printable(str(exc)))
    return int(_check(report, args))
