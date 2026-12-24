"""Check the link viewer's static content, offline policy and reproducible example."""

from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from inkdiff.links_view import render_links
from tests.test_output import PageAudit, ROOT


def report(**groups):
    rows = {key: groups.get(key, []) for key in ("new", "existing", "fixed")}
    return {
        "before_commit": "a" * 40,
        "after_commit": "b" * 40,
        "summary": {"after_files": 2, "after_links": 3, **{k: len(v) for k, v in rows.items()}},
        **rows,
    }


ISSUE = dict(source="guide/visit.md", line=12, destination="../station.md#opening",
             target="station.md", fragment="opening", kind="link", reason="missing-anchor")


class LinkViewer(TestCase):
    def test_all_findings_readable_in_static_markup(self):
        image = dict(ISSUE, line=6, destination="map.svg", target="guide/map.svg",
                     fragment="", kind="image", reason="missing-file")
        old = dict(ISSUE, line=2, destination="../../old.md", target="../old.md",
                   fragment="", reason="outside-repo")
        page = render_links(report(new=[ISSUE], existing=[image], fixed=[old]))
        first, second, last = re.findall("<article .+?</article>", page, re.S)
        self.assertIn("Source in head", first)
        self.assertIn("guide/visit.md:12", first)
        self.assertIn("station.md<mark>#opening</mark>", first)
        self.assertIn("Pre-existing", second)
        self.assertIn("Image destination", second)
        self.assertIn("guide/map.svg", second)
        self.assertIn("Source in base", last)
        self.assertIn("guide/visit.md:2", last)
        self.assertIn("No longer reported", last)
        self.assertNotIn("What to check", last)
        self.assertNotIn("hidden", first + second + last)

    def test_escaped_links_and_constant_hash_pinned_assets(self):
        bad = '</script></style><img src=x onerror="alert(1)"><script>alert(1)</script>'
        item = dict(ISSUE, source="\u202e\n\t" + bad, destination="javascript:alert(1)",
                    target=bad, fragment=bad)
        page = render_links(report(new=[item]))
        self.assertIn(r"\u202e\n\t&lt;/script&gt;", page)
        self.assertIn("javascript:alert(1)", page)
        self.assertNotIn(bad, page)
        parser = PageAudit()
        parser.feed(page)
        ids = [attrs["id"] for _, attrs in parser.nodes if "id" in attrs]
        self.assertEqual(len(ids), len(set(ids)))
        for tag, attrs in parser.nodes:
            self.assertNotIn(tag, {"iframe", "img", "object", "embed"})
            self.assertTrue({"src", "href"}.isdisjoint(attrs))
            self.assertFalse(any(key.startswith("on") for key in attrs))
        self.assertIn("default-src 'none'", page)
        for tag in ("style", "script"):
            asset, = re.findall(f"<{tag}>(.*?)</{tag}>", page, re.S)
            self.assertIn(f"<{tag}>{asset}</{tag}>", render_links(report()))
            digest = b64encode(sha256(asset.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'", page)

    def test_empty_and_fixed_only(self):
        page = render_links(report())
        self.assertIn("No broken local links detected", page)
        self.assertNotIn('id="search"', page)
        fixed = render_links(report(fixed=[ISSUE]))
        self.assertIn("Source in base", fixed)
        self.assertNotIn("No broken local links detected", fixed)

    @skipUnless(shutil.which("git"), "Demo needs Git")
    def test_demo_outputs_match_in_separate_repositories(self):
        with TemporaryDirectory() as temp:
            first, second = (Path(temp) / name for name in ("one.html", "two.html"))
            command = [sys.executable, str(ROOT / "scripts/demo_links.py"), "-o"]
            for dest in (first, second):
                subprocess.run([*command, dest.name], cwd=temp, check=True, capture_output=True)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            page = first.read_text(encoding="utf-8")
            for key, expected in (("new", 6), ("existing", 1), ("fixed", 2)):
                self.assertEqual(page.count(f'data-state="{key}"'), expected)
            self.assertNotIn(temp, page)
            self.assertIn("README.md:7", page)
            self.assertIn("guide/survey.md:9", page)
            self.assertEqual(page.count("<mark>#camera-loans</mark>"), 2)
            result = subprocess.run([*command, first], cwd=temp, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"overwrite", result.stderr)
            self.assertEqual(first.read_bytes(), second.read_bytes())
