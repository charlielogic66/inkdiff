"""Command line entry point. File errors are distinct from review findings."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys

from . import __version__, compare
from .terminal import printable, render_text


def _read(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} is not UTF-8 (byte {exc.start})") from exc


def _write(path, output, inputs):
    # Avoid clobbering an input via an alias, symlink, or hard link.
    if path.exists() and any(path.samefile(source) for source in inputs):
        raise ValueError("output would overwrite an input file")
    path.write_text(output, encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="inkdiff",
        description="Review two Markdown revisions by section and paragraph.",
        epilog="Returns 0 on success, 1 for changes with --check, and 2 for usage or file errors.",
    )
    parser.add_argument("before", type=Path, help="original Markdown file, UTF-8")
    parser.add_argument("after", type=Path, help="revised Markdown file, UTF-8")
    parser.add_argument(
        "-f",
        "--format",
        choices=("text", "json", "html"),
        default="text",
        help="report format (defaults to text)",
    )
    parser.add_argument("-o", "--output", type=Path, help="write to this file instead of stdout")
    parser.add_argument("--summary", action="store_true", help="only list affected sections (text)")
    parser.add_argument(
        "--check", action="store_true", help="exit 1 if there are editorial changes"
    )
    parser.add_argument("--no-color", action="store_true", help="disable terminal colors")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    if args.summary and args.format != "text":
        parser.error("--summary requires --format text")
    try:
        report = compare(
            _read(args.before),
            _read(args.after),
            before_label=args.before.name,
            after_label=args.after.name,
        )
        if args.format == "json":
            output = json.dumps(report, ensure_ascii=False, indent=2)
        elif args.format == "html":
            from .html import render_html

            output = render_html(report)
        else:
            tty = sys.stdout.isatty() and not args.output
            output = render_text(
                report,
                summary_only=args.summary,
                color=tty and not args.no_color and "NO_COLOR" not in os.environ,
                width=shutil.get_terminal_size().columns if tty else 90,
            )
        if args.output:
            _write(args.output, output + "\n", (args.before, args.after))
        elif not sys.stdout.isatty() and hasattr(sys.stdout, "buffer"):
            # Redirected reports always use UTF-8, including on legacy locales.
            sys.stdout.buffer.write((output + "\n").encode("utf-8"))
        else:
            print(output)
    except BrokenPipeError:
        return 0
    except (OSError, ValueError) as exc:
        parser.error(printable(str(exc)))
    return int(args.check and report["changed"])
