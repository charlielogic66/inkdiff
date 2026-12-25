"""Regression checks use real commit objects and the public interface."""

import json
import os
import subprocess
from unittest import TestCase, skipIf
from unittest.mock import patch

from inkdiff import compare_links
from inkdiff.linkparse import read_document
from tests.test_git import GitFixture


class Markdown(TestCase):
    def test_split_after_opening_parenthesis_preserves_source_lines(self):
        doc = read_document(
            '[name]( \n  guide.md#setup "see [example](ignore)") [next](two.md)\n'
            '![picture](\n<image 1.png>) [more](\n three.md)\n'
            '[unfinished](\n\nignored.md)'
        )
        self.assertEqual(doc.links, [
            (1, "link", "guide.md#setup"), (2, "link", "two.md"),
            (3, "image", "image 1.png"), (4, "link", "three.md"),
        ])

    def test_html_attributes_and_markdown_do_not_double_count(self):
        doc = read_document(
            """<A title=" href='other' > [x](no)" HREF = "page&amp;1.md" href="dup" name="top">
<img data-src="ignored" alt=" [y](none)" src='pic 1.png' /> </a>
<a href=next.md>next</a> <img SRC=logo.svg> <i href=none name=other></i>
<a data-href="miss" title=" href='nested'"></a> <img srcset="miss">
\\<a href="literal"> [doc](ok.md "<img src='title.png'>") <a href="unterminated>
<a href="malformed" +> <a
 href="multiline">
"""
        )
        self.assertEqual(doc.links, [
            (1, "link", "page&1.md"), (2, "image", "pic 1.png"),
            (3, "link", "next.md"), (3, "image", "logo.svg"), (5, "link", "ok.md"),
        ])
        self.assertEqual(doc.anchors, {"top"})

    def test_html_in_literal_regions(self):
        doc = read_document(
            "`<a href='ignored'>`\n\n```html\n<img src=ignored>\n```\n"
            "<!-- <img src=ignored> -->\n<pre>\n<a href='ignored'>\n</pre>\n"
            "<script>let x = '<a href=ignored>'</script>\n<code>[x](ignored)</code>\n"
            "<a id='section' href='#other'>more</a>"
        )
        self.assertEqual(doc.links, [(12, "link", "#other")])
        self.assertEqual(doc.anchors, {"section"})

    def test_explicit_heading_ids_override_automatic_slugs(self):
        doc = read_document(
            "### [`read`](#module_read) {: #module_read }\n\n"
            "Other name {#Other}\n=====\n\n"
            "## Name ### { #one-two }\n\nNot a heading {#ignored}"
        )
        self.assertEqual(doc.anchors, {"module_read", "Other", "one-two"})
        self.assertEqual(doc.links, [(1, "link", "#module_read")])

    def test_inline_syntax_and_escaped_brackets(self):
        doc = read_document(
            r'\[escaped](no) [a [label]](a(b(c)).md "see [example](ignore)") '
            r"![x](<pic 1.jpg> 'Figure') [a](some\(name\).md) [a](a&amp;b) "
            r"[![badge](p.png)](d.md) [bad](unclosed"
        )
        self.assertEqual(doc.links, [
            (1, "link", "a(b(c)).md"), (1, "image", "pic 1.jpg"), (1, "link", "some(name).md"),
            (1, "link", "a&b"), (1, "image", "p.png"), (1, "link", "d.md"),
        ])

    def test_used_references_only_first_definition_and_use_line(self):
        doc = read_document(
            '[Text][ A b ] and ![a  B][]\n[A B] and [unknown]\n\n'
            '[a B]:\n <abc (old).md> "Title"\n[a b]: second\n'
            '[unused]: other.md\n\n[x][other]\n\n[OTHER]: icon.png\n'
        )
        self.assertEqual(doc.links, [
            (1, "link", "abc (old).md"), (1, "image", "abc (old).md"),
            (2, "link", "abc (old).md"), (9, "link", "icon.png"),
        ])

    def test_code_comments_and_fences(self):
        doc = read_document(
            "\ufeff# Start\r\n`` [no](inline) ` one ``\n\n"
            "    [no](indent)\n\t[no](tab)\n\n"
            "````md\n# Hidden\n```\n[no](fenced)\n````\n"
            "> ~~~\n> [no](quoted)\n> ~~~\n"
            "<!-- [no](comment)\n# Hidden too\n--> [yes](seen)\n"
            "`code\n[no](span)`\n\n~~~\n[no](unclosed)\n"
        )
        self.assertEqual(doc.links, [(17, "link", "seen")])
        self.assertEqual(doc.anchors, {"start"})

    def test_duplicate_slug_collisions_and_visible_text(self):
        doc = read_document(
            "# _Café_ & **Tea**!\n# Café  Tea\n# Café  Tea-1\n# Café  Tea\n"
            "# See [Quick Start](doc.md) and `--get_id` ###\n\n"
            "Привет, 世界\n==========\n\n"
            "<a name='alias'></a> <span id=\"example\"></span> `<a name='ignored'>`\n"
        )
        self.assertEqual(doc.anchors, {
            "café--tea", "café--tea-1", "café--tea-1-1", "café--tea-2",
            "see-quick-start-and---get_id", "привет-世界", "alias", "example",
        })


class LinkReview(GitFixture):
    mode = "--links"

    def test_exclude_only_sources_preserving_anchor_checks_in_both_trees(self):
        self.write("tests/fixture.md", "# Known\n[ignored](no)")
        self.write("home.md", "[anchor](tests/fixture.md#known)\n[page](tests/fixture.md)")
        self.write("skip.md", "[other](missing)")
        self.commit()
        self.write("tests/fixture.md", "# Updated\n[ignored](missing)")
        self.write("tests/sub/demo.md", "[ignored](missing)")
        self.write("tests-extra/note.md", "[included](missing)")
        self.commit()
        report = compare_links(self.repo, "HEAD^", "HEAD",
                               exclude_sources=["./tests/", "skip.md", "tests"])
        self.assertEqual(report["exclude_sources"], ["tests", "skip.md"])
        self.assertEqual(report["summary"], dict(before_files=1, after_files=2,
                         before_excluded=2, after_excluded=3, before_links=2, after_links=3,
                         new=2, existing=0, fixed=0, retargeted=0))
        self.assertEqual([i["source"] for i in report["new"]], ["home.md", "tests-extra/note.md"])
        self.assertEqual(report["new"][0]["reason"], "missing-anchor")
        args = ("--exclude-source", "tests", "--exclude-source", "skip.md")
        self.assertEqual(json.loads(self.cli(*args, "-f", "json").stdout), report)
        self.assertIn("Excluded sources  2 → 3  ·  tests, skip.md", self.cli(*args, "--summary").stdout)
        self.cli(*args, "--check", status=1)
        self.cli(*args, "--exclude-source", "home.md", "--exclude-source", "tests-extra", "--check")

    def test_reject_ambiguous_exclusions(self):
        for path in ("", ".", "/", "../a", "sub/../a", "/tests", "C:\\test", "https://host"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "repository-relative"):
                compare_links(self.repo, "HEAD", "HEAD", exclude_sources=[path])
        self.cli("--exclude-source", "../tests", status=2)
        self.mode = "--git"
        self.cli("--exclude-source", "tests", status=2)

    def test_parentheses_inside_angle_destination_are_literal(self):
        self.commit()
        self.write("index.md", "[ok](<https://example.invalid>) [typo](<(https://example.invalid)>)")
        self.commit()
        report = compare_links(self.repo, "HEAD^", "HEAD")
        self.assertEqual(report["summary"]["after_links"], 1)
        self.assertEqual(report["new"][0]["destination"], "(https://example.invalid)")

    def test_html_and_markdown_uses_share_the_same_graph(self):
        self.write("index.md", "[old](page.md#old) [ok](page.md#kept)")
        self.write("page.md", "# Name {#kept}")
        self.commit()
        self.write("index.md", "<a href='page.md#old'>old</a> <a href='page.md#kept'>ok</a> "
                   "<img src='badge.png'> <a href='https://example.invalid'>web</a>")
        self.write("page.md", "# Name {#next}")
        self.commit()
        report = compare_links(self.repo, "HEAD^", "HEAD")
        self.assertEqual(report["summary"]["after_links"], 3)
        self.assertEqual([r["fragment"] for r in report["existing"]], ["old"])
        self.assertEqual([r["reason"] for r in report["new"]], ["missing-anchor", "missing-file"])

    def test_unchanged_sources_across_complete_trees(self):
        source = self.write("guide/start.MDX",
                            "[use](../api.md#setup)\n![pic][icon]\n\n[icon]: /img.png\n")
        asset = self.write("img.png", b"\xff\x00")
        self.write("api.md", "Setup\n====\n")
        before = self.commit()
        asset.unlink()
        self.write("api.md", "# Installation\n")
        after = self.commit()
        self.write("img.png", "not committed")
        self.write("api.md", "# Setup\n")
        source.unlink()
        self.git("add", "--all")
        with patch("inkdiff.gitreview.subprocess.run", wraps=subprocess.run) as spawn:
            report = compare_links(self.repo / "guide", "HEAD^", "HEAD")
        self.assertEqual(spawn.call_count, 5)
        self.assertEqual((report["before_commit"], report["after_commit"]), (before, after))
        self.assertEqual(report["kind"], "links")
        self.assertEqual(report["schema_version"], 1)
        self.assertTrue(report["changed"])
        self.assertEqual(report["summary"], dict(before_files=2, after_files=2,
                         before_excluded=0, after_excluded=0,
                         before_links=2, after_links=2, new=2, existing=0, fixed=0, retargeted=0))
        self.assertEqual(report["new"], [
            dict(source="guide/start.MDX", line=1, kind="link", destination="../api.md#setup",
                 target="api.md", fragment="setup", reason="missing-anchor"),
            dict(source="guide/start.MDX", line=2, kind="image", destination="/img.png",
                 target="img.png", fragment="", reason="missing-file"),
        ])
        self.assertEqual(json.loads(self.cli("-f", "json").stdout), report)
        self.assertNotIn(str(self.repo), json.dumps(report))

    def test_existing_new_and_fixed_count_occurrences_not_lines(self):
        self.write("a.md", "[a](bad)\n[b](fixed.md)\n[c](gone)")
        self.commit()
        self.write("a.md", "\n\n[new label](./bad?raw)\n[a](bad)\n[b](fixed.md)")
        self.write("fixed.md", "Added")
        self.commit()
        report = compare_links(self.repo, "HEAD^", "HEAD")
        self.assertEqual([row["line"] for row in report["existing"]], [3])
        self.assertEqual([row["line"] for row in report["new"]], [4])
        self.assertEqual([row["line"] for row in report["fixed"]], [2, 3])
        same = compare_links(self.repo, "HEAD", "HEAD")
        self.assertEqual(len(same["existing"]), 2)
        self.assertEqual(same["new"] + same["fixed"], [])
        self.assertFalse(same["changed"])

    def test_renamed_source_and_moved_target(self):
        source = self.write("index.md", "[a](#ghost) [b](/gone.md) [c](/page.md)")
        page = self.write("page.md", "Page")
        self.commit()
        source.rename(self.repo / "home.md")
        page.rename(self.repo / "renamed.md")
        self.commit()
        report = compare_links(self.repo, "HEAD^", "HEAD")
        self.assertEqual([row["target"] for row in report["new"]], ["page.md"])
        self.assertEqual([row["source"] for row in report["existing"]], ["home.md"] * 2)
        self.assertFalse(report["fixed"])

    def test_encoded_paths_and_fragments_opaque_assets_and_external_urls(self):
        self.commit()
        self.write("a/docs.mkd",
                   "[A](../d%23%3F%20%25.markdown?q=yes#caf%C3%A9) [B](#quick-start)\n"
                   "[C](../pic+1.png#v) [D](../) [E](/a) [F](../a/./docs.mkd#alias)\n"
                   "[G](https://example.invalid) [H](//host.invalid/a) ![I](data:image/png,test)\n"
                   "[J](mailto:test@example.invalid) [K](javascript:alert(1)) [L](file:///tmp)\n"
                   "[M](%2e%2e/%2e%2e/secret) [N](../pic+1.png/) [O](../d%23%3F%20%25.markdown#gone)\n"
                   "# Quick Start\n<a name=alias></a>")
        self.write("pic+1.png", b"\xff")
        self.write("d#? %.markdown", "# Café")
        self.commit()
        report = compare_links(self.repo, "HEAD^", "HEAD")
        self.assertEqual(report["summary"]["after_links"], 9)
        self.assertEqual([(row["reason"], row["target"]) for row in report["new"]], [
            ("outside-repo", "../secret"), ("missing-file", "pic+1.png"),
            ("missing-anchor", "d#? %.markdown"),
        ])

    def test_gate_writes_first_and_ignores_old_or_resolved_failures(self):
        self.write("index.md", "[old](old.md)")
        self.commit()
        self.write("index.md", "[old](old.md) [new](new.md)")
        self.commit()
        target = self.repo.parent / "report.json"
        self.cli("--fail-on", "broken-links", "-f", "json", "-o", target, status=1)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["summary"]["new"], 1)
        self.cli("-o", target, status=2)
        text = self.cli("--check", status=1).stdout
        self.assertIn("index.md:1  missing-file", text)
        self.assertIn("1 new", self.cli("--summary").stdout)
        self.assertNotIn("index.md:", self.cli("--summary").stdout)
        self.write("new.md", "# Resolved")
        self.commit()
        self.cli("--fail-on", "broken-links")
        self.assertIn("0 new  ·  1 existing  ·  1 fixed", self.cli("--check").stdout)
        self.cli("--git", status=2)
        self.cli("--fail-on", "links", status=2)
        self.mode = "--git"
        self.cli("--fail-on", "broken-links", status=2)

    def test_invalid_unchanged_document_aborts_report(self):
        self.write("invalid.md", b"\xff")
        self.commit()
        self.commit()
        self.assertIn("UTF-8", self.cli("--check", status=2).stderr)

    @skipIf(os.name == "nt", "POSIX filenames and symlinks")
    def test_no_symlink_traversal_or_terminal_escape(self):
        self.commit()
        private = self.repo.parent / "private"
        private.write_text("hidden contents", encoding="utf-8")
        (self.repo / "symlink.md").symlink_to(private)
        self.write("untrusted\n\x1b[2J.md", "[a](symlink.md) [b](bad\x1bfile)")
        self.commit()
        output = self.cli().stdout
        self.assertNotIn("\x1b", output)
        self.assertIn(r"untrusted\n\x1b[2J.md", output)
        self.assertIn(r"bad\x1bfile", output)
        self.assertIn("missing-file", output)
        self.assertNotIn("hidden contents", output)
