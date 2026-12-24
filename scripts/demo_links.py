"""Build the standalone link review from a fictional field station handbook."""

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


def build(repo, output):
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
    for message, files in (("Station handbook", BASE), ("Update the visitor guide", CHANGES)):
        for name, body in files.items():
            path = repo / name
            if body is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body.encode())
        git("add", "--all")
        git("commit", "--no-gpg-sign", "-qm", message)

    return subprocess.call(
        [sys.executable, "-m", "inkdiff", "--links", "HEAD^", "HEAD", "--repo", str(repo),
         "-f", "html", "-o", str(output.absolute())],
        env=env, cwd=ROOT,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=Path("links.html"))
    with TemporaryDirectory() as directory:
        raise SystemExit(build(Path(directory), parser.parse_args().output))
