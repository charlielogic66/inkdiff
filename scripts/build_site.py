"""Prepare a static playground and five self-contained example reports."""
import argparse
import base64
import hashlib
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


def write_playground(output):
    """Inline trusted local assets so a partial asset outage cannot break the UI."""
    web = ROOT / "web"
    html = (web / "index.html").read_text(encoding="utf-8")

    def insert(tag, content):
        nonlocal html
        if html.count(tag) != 1:
            raise ValueError(f"Missing or duplicated template marker {tag}")
        html = html.replace(tag, content)

    def digest(text):
        value = hashlib.sha256(text.encode("utf-8")).digest()
        return "'sha256-" + base64.b64encode(value).decode("ascii") + "'"

    css = (web / "playground.css").read_text(encoding="utf-8")
    if "</style" in css.lower():
        raise ValueError("Unsafe style end tag")
    insert('<link rel="stylesheet" href="./playground.css">', f"<style>{css}</style>")
    insert("style-src 'self'", "style-src " + digest(css))

    # Preserve classic script boundaries and run only after the DOM exists.
    scripts, hashes = [], []
    for file in ("anchor.js", "playground.js"):
        script = (web / file).read_text(encoding="utf-8")
        if "</script" in script.lower():
            raise ValueError(f"Unsafe script end tag in {file}")
        insert(f'<script defer src="./{file}"></script>', "")
        scripts.append(f"<script>{script}</script>")
        hashes.append(digest(script))
    insert("script-src 'self'", "script-src " + " ".join(hashes))
    insert("</body>", "\n".join(scripts) + "\n</body>")
    if "<script defer src=" in html or '<link rel="stylesheet"' in html:
        raise ValueError("Unbundled asset in the playground")
    output.write_text(html, encoding="utf-8", newline="\n")


def site(destination):
    destination = destination.resolve()
    destination.mkdir(parents=True)
    write_playground(destination / "index.html")
    shutil.copyfile(ROOT / "LICENSE", destination / "LICENSE.txt")
    (destination / ".nojekyll").touch()
    for file, options in (
        ("links.html", {}),
        ("retargeted.html", dict(retargeted=True)),
        ("edited-context.html", dict(edited_context=True)),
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
