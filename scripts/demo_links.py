"""Build a local link review from two fictional commits in a temporary repo."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
BASE = {
    "README.md": """# North Sound Field Station

Read the [safety briefing](guide/safety.md) before leaving the station.

## Plan your visit

- [Borrow field equipment](guide/equipment.md#camera-loans)
- [Check the tide window](guide/survey.md#tides)
- [Find the observation hut](maps/hut.svg)
- [Review access rules](guide/access.md)
- [Download the species list](data/species.csv)
""",
    "guide/access.md": """# Visitor access

[Contact the desk](../station/contact.md) to arrange a pickup.
Read about [storm closures](safety.md#storm-closures).
""",
    "guide/equipment.md": """# Equipment

## Camera loans

Reserve a kit at the [desk](../station/contact.md).

## Binoculars

Use a strap on the [survey route](survey.md).
""",
    "guide/safety.md": """# Safety briefing

## Storm closures

Call the [warden](../station/warden.md) before setting out.
Read the [tide table](survey.md#tides).
""",
    "guide/survey.md": """# Shorebird survey

## Tides

Arrive two hours before high tide. Follow the [map](../maps/hut.svg).

## Photography

Check [camera availability](equipment.md#camera-loans) the previous day.
Submit images to the [archive](archive.md).
""",
    "station/contact.md": """# Front desk

Check the [visitor rules](../guide/access.md).
""",
    "maps/hut.svg": '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 20 L10 0 L20 20Z"/></svg>\n',
}
CHANGES = {
    "guide/equipment.md": BASE["guide/equipment.md"].replace("Camera loans", "Camera reservations"),
    "guide/access.md": BASE["guide/access.md"] + "\n![Boardwalk route](../maps/boardwalk.svg)\n",
    "guide/safety.md": BASE["guide/safety.md"] + "\n[Log a closure](../../station/log.md).\n",
    "guide/archive.md": "# Photo archive\n\nSee [photography rules](survey.md#photography).\n",
    "station/contact.md": None,
    "station/desk.md": BASE["station/contact.md"],
    "data/species.csv": "species,count\nDunlin,12\n",
}


def _guide(*platforms):
    return "".join(f"# {name}\n\n## Setup\n\nInstall on {name}.\n\n" for name in platforms)


def build(repo, output, *, retargeted=False, edited_context=False, fmt="html", revisions=None, mode="--links"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_DATE="2026-01-15T12:00:00Z", GIT_COMMITTER_DATE="2026-01-15T12:00:00Z")

    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=Station", "-c", "user.email=desk@example.invalid",
             "-c", "core.autocrlf=false", "-c", "core.hooksPath=disabled-hooks", *args],
            cwd=repo, env=env, check=True,
        )

    git("init", "-q")
    commits = (("Station handbook", BASE), ("Update the visitor guide", CHANGES))
    if retargeted or edited_context:
        link = "[Set up on macOS](guide.md#setup-1)"
        edits = {"guide.md": _guide("Windows", "Linux", "macOS")}
        if edited_context:
            edits["README.md"] = f"Before downloading, see {link} for prerequisites.\n"
        commits = (
            ("Write installation guide", {
                "README.md": link + "\n",
                "guide.md": _guide("Linux", "macOS"),
            }),
            ("Add Windows instructions", edits),
        )
    for message, files in (revisions or commits):
        for name, body in files.items():
            path = repo / name
            if body is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body.encode())
        git("add", "--all")
        git("commit", "--no-gpg-sign", "-qm", message)

    command = [sys.executable, "-m", "inkdiff", mode, "HEAD^", "HEAD", "--repo", str(repo),
               "-f", fmt]
    if output:
        command.extend(("-o", str(output.absolute())))
    return subprocess.call(command, env=env, cwd=ROOT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    example = parser.add_mutually_exclusive_group()
    example.add_argument("--retargeted", action="store_true", help="show a surviving link to the wrong section")
    example.add_argument("--edited-context", action="store_true", help="also edit prose surrounding the link")
    parser.add_argument("-f", "--format", choices=("html", "text", "json", "patch"), default="html")
    parser.add_argument("-o", "--output", type=Path, help="new file (default links.html for HTML, stdout otherwise)")
    args = parser.parse_args()
    if not args.output and args.format == "html":
        args.output = Path("links.html")
    with TemporaryDirectory() as directory:
        raise SystemExit(build(Path(directory), args.output, retargeted=args.retargeted,
                               edited_context=args.edited_context, fmt=args.format))
