"""Prepare a static playground and four self-contained example reports."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from demo_links import ROOT, build


def example_manual():
    contact = "# Station desk\n\nRadio the duty officer on channel four.\n"
    first = {
        "README.md": "# Field station\n\nVisitors may bring one observer.\n",
        "docs/safety.md": "# Safety\n\nStay on the path and\ncarry a lamp.\n",
        "station/contact.md": contact,
        "guide.md": (ROOT / "examples/field-guide-v1.md").read_text(encoding="utf-8"),
    }
    changes = {
        "README.md": "# Field station\n\nVisitors must not bring an observer.\n",
        "docs/safety.md": "# Safety\n\nStay on the path and carry a lamp.\n",
        "station/contact.md": None,
        "station/desk.md": contact,
        "guide.md": (ROOT / "examples/field-guide-v2.md").read_text(encoding="utf-8"),
        "docs/archive.md": "# Archive\n\nReturn signed logs to the station desk.\n",
    }
    return [("Write the field manual", first), ("Revise visitor instructions", changes)]


def site(destination):
    destination = destination.resolve()
    destination.mkdir(parents=True)
    for file in ("index.html", "playground.css", "anchor.js", "playground.js"):
        shutil.copyfile(ROOT / "web" / file, destination / file)
    shutil.copyfile(ROOT / "LICENSE", destination / "LICENSE.txt")
    (destination / ".nojekyll").touch()
    for file, options in (
        ("links.html", {}),
        ("retargeted.html", dict(retargeted=True)),
        ("git-review.html", dict(mode="--git", revisions=example_manual())),
    ):
        with TemporaryDirectory() as repo:
            if build(Path(repo), destination / file, **options):
                raise SystemExit(f"Could not build {file}")
    subprocess.run(
        [sys.executable, "-m", "inkdiff", "examples/field-guide-v1.md", "examples/field-guide-v2.md",
         "-f", "html", "-o", destination / "inkdiff.html"],
        cwd=ROOT, check=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    site(parser.parse_args().destination)
