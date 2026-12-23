from base64 import b64encode
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from inkdiff import compare
from inkdiff.html import render_html
from inkdiff.terminal import render_text

ROOT = Path(__file__).resolve().parents[1]


class PageAudit(HTMLParser):
    def __init__(self):
        super().__init__()
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        self.nodes.append((tag, dict(attrs)))


class Rendering(TestCase):
    def test_literal_markdown_and_filenames_cannot_inject_active_content(self):
        attack = '</style></script><img src=x onerror="alert(1)"><script>bad()</script>'
        source = "# " + attack + "\n[alert](javascript:alert(1))\n\n```\n" + attack + "\n```"
        page = render_html(compare("", source, before_label=attack, after_label=attack))
        parser = PageAudit()
        parser.feed(page)
        self.assertIn("&lt;img src=x", page)
        self.assertNotIn(attack, page)
        self.assertEqual(sum(tag == "script" for tag, _ in parser.nodes), 1)
        for tag, attrs in parser.nodes:
            self.assertNotIn(tag, {"iframe", "img", "object", "embed"})
            self.assertNotIn("src", attrs)
            self.assertFalse(any(key.startswith("on") for key in attrs))
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#section-"))

    def test_browser_policy_pins_assets(self):
        page = render_html(compare("Old", "New"))
        self.assertIn("default-src 'none'", page)
        for tag in ("style", "script"):
            source = re.search(f"<{tag}>(.*?)</{tag}>", page, re.S)[1]
            digest = b64encode(sha256(source.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'", page)

    def test_html_inline_edits_and_unique_navigation(self):
        text = "A long note."
        page = render_html(
            compare("# Notes\n" + text + "\n# Notes\nOld", "# Notes\nA short note.\n# Notes\nNew")
        )
        self.assertIn("<del>long</del><ins>short</ins>", page)
        self.assertEqual(page.count('id="section-1"'), 1)
        self.assertEqual(page.count('href="#section-2"'), 1)
        self.assertIn('data-view="split"', page)

    def test_empty_html_has_no_orphan_links(self):
        page = render_html(compare("stable", "stable"))
        self.assertIn("No editorial changes", page)
        self.assertNotIn('<a href="#', page)

    def test_terminal_color_and_escape_handling(self):
        report = compare("", "# \u202e\x1b[2J\n\x1b[31mAlert", after_label="\x1b[0m")
        plain = render_text(report)
        self.assertNotIn("\x1b", plain)
        self.assertNotIn("\u202e", plain)
        self.assertIn("\\x1b[31mAlert", plain)
        self.assertIn("\x1b[", render_text(report, color=True))

    def test_summary_only_keeps_signal_labels(self):
        report = compare("Limit 45", "Limit 50")
        summary = render_text(report, summary_only=True)
        self.assertNotIn("Limit", summary)
        self.assertIn("numbers", summary)
        self.assertIn("Preamble", summary)


class CommandLine(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.old, self.new = self.directory / "one.md", self.directory / "two.md"
        self.old.write_text("# Café\nPay 1", encoding="utf-8-sig")
        self.new.write_text("# Café\nPay 2", encoding="utf-8")

    def cli(self, *options, status=0):
        result = subprocess.run(
            [sys.executable, "-m", "inkdiff", *map(str, options)],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_default_success_and_check_status(self):
        plain = self.cli(self.old, self.new).stdout
        self.assertIn("Café", plain)
        self.assertNotIn("\033", plain)
        self.assertEqual(self.cli(self.old, self.new, "--check", status=1).stdout, plain)
        self.assertIn("No editorial changes", self.cli(self.new, self.new, "--check").stdout)

    def test_json_stdout_omits_absolute_paths(self):
        output = self.cli(self.old, self.new, "-f", "json").stdout
        report = json.loads(output)
        self.assertNotIn(str(self.directory), output)
        self.assertEqual(report["before_label"], self.old.name)
        self.assertEqual(report["title"], "Café")
        self.assertEqual(report["summary"]["tags"]["numbers"], 1)

    def test_html_saved_even_if_check_finds_changes(self):
        out = self.directory / "review.html"
        result = self.cli(self.old, self.new, "--check", "--format", "html", "-o", out, status=1)
        self.assertEqual(result.stdout, "")
        self.assertTrue(out.read_text(encoding="utf-8").startswith("<!doctype html>"))

    def test_refuse_input_overwrite_and_aliases(self):
        alias = self.directory / "alias.md"
        alias.hardlink_to(self.old)
        for out in [self.old, self.new, alias]:
            result = self.cli(self.old, self.new, "-o", out, status=2)
            self.assertIn("overwrite", result.stderr)
        self.assertIn("Pay 1", self.old.read_text(encoding="utf-8"))

    def test_bad_utf8_and_missing_path(self):
        self.new.write_bytes(b"\xff")
        self.assertIn("UTF-8", self.cli(self.old, self.new, status=2).stderr)
        self.new.unlink()
        self.assertIn(self.new.name, self.cli(self.old, self.new, status=2).stderr)

    def test_bad_options_and_output_error(self):
        self.cli(self.old, self.new, "--summary", "-f", "json", status=2)
        self.cli(self.old, self.new, "-f", "yaml", status=2)
        self.cli(self.old, self.new, "-o", self.directory, status=2)

    def test_public_examples(self):
        for example in ("field-guide", "handbook", "reflow"):
            a, b = (ROOT / "examples" / f"{example}-v{version}.md" for version in (1, 2))
            report = json.loads(self.cli(a, b, "-f", "json").stdout)
            self.assertEqual(report["changed"], example != "reflow")
