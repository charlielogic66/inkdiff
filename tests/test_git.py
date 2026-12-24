"""Use temporary local repositories so object reads and filenames are exercised."""

from base64 import b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipIf, skipUnless
from unittest.mock import patch

from inkdiff import compare_git
from inkdiff.overview import render_git_html, render_git_text
from tests.test_output import PageAudit, ROOT


@skipUnless(shutil.which("git"), "Git integration tests need Git")
class GitFixture(TestCase):
    mode = "--git"

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "test repo"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
             "-c", "core.autocrlf=false", "-c", "core.hooksPath=disabled-hooks", *args],
            cwd=self.repo, check=True, capture_output=True, env=self.env,
        ).stdout.decode().strip()

    def write(self, name, body):
        file = self.repo / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(body if isinstance(body, bytes) else body.encode())
        return file

    def commit(self):
        self.git("add", "--all")
        self.git("commit", "--allow-empty", "--no-gpg-sign", "-qm", "Test fixture")
        return self.git("rev-parse", "HEAD")

    def cli(self, *args, status=0):
        proc = subprocess.run(
            [sys.executable, "-m", "inkdiff", self.mode, "HEAD^", "HEAD",
             "--repo", str(self.repo), *map(str, args)],
            cwd=ROOT, capture_output=True, encoding="utf-8", env=self.env,
        )
        self.assertEqual(proc.returncode, status, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        return proc


class GitReview(GitFixture):
    def test_git_tree_inventory_uses_commits_and_batched_blobs(self):
        self.write("docs/Old.md", "Unchanged text.")
        self.write("changelog.MARKDOWN", "First second\nthird.")
        self.write("docs/old note.md", "Retired.")
        self.write("limits.md", "Editors may request up to 10 copies.")
        before = self.commit()
        self.git("tag", "base")
        (self.repo / "docs/Old.md").rename(self.repo / "docs/New.md")
        (self.repo / "docs/old note.md").unlink()
        self.write("changelog.MARKDOWN", "First second third.\n")
        self.write("docs/café.mdx", "\ufeff# Fresh\n\nMore text\n")
        self.write("module.txt", b"\xff\x00")
        limits = self.write("limits.md", "Editors must request up to 12 copies.")
        after = self.commit()
        limits.write_text("Dirty worktree contents.", encoding="utf-8")
        self.git("add", "limits.md")
        limits.unlink()
        with patch.dict(os.environ, {"GIT_DIR": "unrelated/.git"}):
            with patch("inkdiff.gitreview.subprocess.run", wraps=subprocess.run) as spawn:
                review = compare_git(self.repo / "docs", "base", "HEAD")
        self.assertEqual(spawn.call_count, 4)
        self.assertEqual((review["before_commit"], review["after_commit"]), (before, after))
        self.assertTrue(review["changed"])
        summary = review["summary"]
        self.assertEqual(summary["files"], 5)
        self.assertEqual(summary["editorial_files"], 3)
        self.assertEqual(summary["statuses"], dict(added=1, deleted=1, modified=2, renamed=1))
        self.assertEqual(summary["tags"]["numbers"], 1)
        self.assertEqual(summary["tags"]["policy"], 1)
        self.assertEqual(summary["blocks"], 3)
        self.assertEqual(summary["sections"], 3)
        self.assertNotIn("Dirty", json.dumps(review))
        self.assertNotIn(str(self.repo), json.dumps(review))
        files = {f["after_path"] or f["before_path"]: f for f in review["files"]}
        self.assertIsNone(files["docs/old note.md"]["after_path"])
        self.assertIsNone(files["docs/café.mdx"]["before_path"])
        self.assertEqual(files["docs/New.md"]["before_path"], "docs/Old.md")
        self.assertFalse(files["docs/New.md"]["report"]["changed"])
        self.assertFalse(files["changelog.MARKDOWN"]["report"]["changed"])
        self.assertEqual(files["docs/café.mdx"]["report"]["title"], "Fresh")
        self.assertEqual(json.loads(self.cli("-f", "json").stdout), review)

    def test_reflow_and_same_commit(self):
        self.write("a.md", "Old line\ncontinued")
        self.commit()
        self.write("a.md", "Old line continued")
        self.commit()
        self.assertIn("no editorial changes", self.cli("--check", "--summary").stdout)
        report = compare_git(self.repo, "HEAD", "HEAD")
        self.assertFalse(report["changed"])
        self.assertEqual(report["files"], [])
        self.assertIn("No Markdown files changed", render_git_html(report))

    def test_path_only_events_do_not_count_as_prose(self):
        first = self.write("first.md", "Contents")
        self.commit()
        first.rename(self.repo / "renamed.md")
        self.write("placeholder.md", "")
        self.commit()
        self.cli("--check", status=1)
        self.cli("--fail-on", "paths", status=1)
        self.cli("--fail-on", "structure")
        review = compare_git(self.repo, "HEAD^", "HEAD")
        self.assertTrue(review["changed"])
        self.assertEqual(review["summary"]["editorial_files"], 0)

    def test_rename_entering_and_leaving_markdown_scope(self):
        first = self.write("first.md", "First")
        second = self.write("other.txt", "Second")
        self.commit()
        first.rename(self.repo / "first.txt")
        second.rename(self.repo / "other.md")
        self.commit()
        files = compare_git(self.repo, "HEAD^", "HEAD")["files"]
        self.assertEqual([item["status"] for item in files], ["deleted", "added"])

    def test_selective_exit_status_and_new_outputs(self):
        self.write("rules.md", "Editors may submit their own entries.")
        self.commit()
        self.write("rules.md", "Editors must not submit their own entries.")
        self.commit()
        self.cli("--fail-on", "numbers")
        self.cli("--fail-on", "paths")
        page = self.repo.parent / "review.html"
        self.cli("-f", "html", "-o", page, "--fail-on", "links", "--fail-on", "policy", status=1)
        data = page.read_bytes()
        self.assertIn(b"must", data)
        self.assertIn(b"policy", data)
        self.assertIn("overwrite", self.cli("-o", page, status=2).stderr)
        self.assertEqual(page.read_bytes(), data)
        self.cli("--check", "--fail-on", "policy", status=2)
        self.cli("--summary", "-f", "json", status=2)

    def test_unresolvable_refs_and_invalid_data(self):
        self.commit()
        self.write("broken.md", b"\xff")
        self.commit()
        for ref in ("--help", "", "HEAD:broken.md", "missing", "HEAD..HEAD"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                compare_git(self.repo, ref, "HEAD")
        output = self.repo / "result.html"
        self.assertIn("UTF-8", self.cli("-o", output, status=2).stderr)
        self.assertFalse(output.exists())

    @skipIf(os.name == "nt", "POSIX filenames and symlinks")
    def test_no_symlink_traversal(self):
        old = self.write("one.md", "old")
        self.commit()
        old.unlink()
        destination = self.repo.parent / "private.txt"
        destination.write_text("outside contents", encoding="utf-8")
        old.symlink_to(destination)
        (self.repo / "pointer.md").symlink_to(destination)
        self.commit()
        review = compare_git(self.repo, "HEAD^", "HEAD")
        self.assertEqual([f["status"] for f in review["files"]], ["deleted"])
        self.assertNotIn("outside", json.dumps(review))
        output = self.repo / "dangling"
        output.symlink_to(self.repo.parent / "missing")
        self.cli("-o", output, status=2)
        self.assertFalse(output.exists())

    @skipIf(os.name == "nt", "POSIX filename characters")
    def test_untrusted_names_and_markup_are_literal(self):
        self.commit()
        name = '--flag\t:a\n\x1b[2J<img src=x>.md'
        self.write(name, "# <script>alert(1)</script>\n\nChange\n")
        self.write("other.md", "# Duplicate\n")
        self.commit()
        review = compare_git(self.repo, "HEAD^", "HEAD")
        self.assertEqual(review["files"][0]["after_path"], name)
        text = render_git_text(review)
        self.assertNotIn("\x1b", text)
        self.assertIn(r"--flag\t:a\n\x1b[2J", text)
        html = render_git_html(review)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<img", html)
        parser = PageAudit()
        parser.feed(html)
        ids = [node["id"] for _, node in parser.nodes if "id" in node]
        self.assertEqual(len(ids), len(set(ids)))
        for _, attrs in parser.nodes:
            if "href" in attrs:
                self.assertIn(attrs["href"][1:], ids)
        for tag in ("style", "script"):
            asset = re.search(f"<{tag}>(.*?)</{tag}>", html, re.S)[1].encode()
            self.assertIn(f"{tag}-src 'sha256-{b64encode(sha256(asset).digest()).decode()}'", html)
