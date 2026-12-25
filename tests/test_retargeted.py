"""Only a surviving anchor with an identifiable former section earns a suggestion."""

import json
import os
import subprocess
import sys
from unittest import skipIf

from inkdiff import compare_links
from tests.test_git import GitFixture
from tests.test_output import ROOT


def guide(*names, title="Setup"):
    return "".join(f"# {name}\n## {title}\nInstall on {name}.\n" for name in names)


BASE = guide("Linux", "macOS")
HEAD = guide("Windows", "Linux", "macOS")
LINK = "[Set up on macOS](guide.md#setup-1)\n"


class Retargeting(GitFixture):
    mode = "--links"

    def shift(self, source=LINK, *, before=BASE, after=HEAD):
        self.write("README.md", source)
        self.write("guide.md", before)
        self.commit()
        self.write("guide.md", after)
        self.commit()
        return compare_links(self.repo, "HEAD^", "HEAD")

    def test_surviving_fragment_original_branch_and_opt_in_gate(self):
        report = self.shift()
        self.assertFalse(report["changed"])
        self.assertEqual(report["new"] + report["existing"] + report["fixed"], [])
        self.assertEqual(report["summary"]["retargeted"], 1)
        self.assertEqual(report["retargeted"], [dict(
            source="README.md", line=1, kind="link", destination="guide.md#setup-1",
            target="guide.md", fragment="setup-1", reason="retargeted-anchor",
            before=dict(path=["macOS", "Setup"], line=5),
            after=dict(path=["Linux", "Setup"], line=5), confidence="high",
            suggested_fragment="setup-2", suggested_line=8,
            suggested_destination="guide.md#setup-2", destination_column=19,
        )])
        self.assertEqual(json.loads(self.cli("-f", "json", "--check").stdout), report)
        text = self.cli("--fail-on", "retargeted-links", status=1).stdout
        for value in ("README.md:1", "macOS / Setup", "Linux / Setup", "guide.md#setup-2"):
            self.assertIn(value, text)
        self.cli("--fail-on", "broken-links", "--fail-on", "retargeted-links", status=1)
        summary = self.cli("--summary", "--fail-on", "broken-links").stdout
        self.assertIn("Retargeted links  1", summary)
        self.assertNotIn("README.md", summary)
        self.cli("--exclude-source", "README.md", "--fail-on", "retargeted-links")
        self.cli("--exclude-source", "guide.md", "--fail-on", "retargeted-links", status=1)
        self.assertFalse(compare_links(self.repo, "HEAD", "HEAD")["retargeted"])
        self.mode = "--git"
        self.cli("--fail-on", "retargeted-links", status=2)
        self.cli("-f", "patch", status=2)

    def test_ambiguous_removed_shadowed_and_literal_headings(self):
        cases = {
            "same": (BASE, BASE.replace("Install", "Run")),
            "removed": (BASE, guide("Windows", "Linux")),
            "duplicate base": (BASE + guide("macOS"), HEAD),
            "duplicate landing": (BASE, HEAD + guide("Linux")),
            "formatted duplicate suggestion": (BASE, HEAD + guide("**macOS**")),
            "explicit base": (BASE + '<a name="setup-1">', HEAD),
            "explicit landing": (BASE, HEAD + "# Landing {#setup-1}"),
            "explicit suggestion": (BASE, HEAD + '<span id="setup-2">'),
            "literal suffix": (BASE, "# Setup-1\n" + BASE),
            "parent renamed": (BASE, HEAD.replace("macOS", "Mac")),
            "explicit instead of generated": (BASE, guide("Windows", "Linux") +
                                               "# macOS\n## Setup {#setup-2}\n"),
        }
        for name, (before, after) in cases.items():
            self.write(name + "/README.md", LINK)
            self.write(name + "/guide.md", before)
        self.commit()
        for name, (_, after) in cases.items():
            self.write(name + "/guide.md", after)
        self.commit()
        report = compare_links(self.repo, "HEAD^", "HEAD")
        self.assertEqual(report["summary"]["before_links"], len(cases))
        self.assertEqual(report["retargeted"] + report["new"] + report["existing"], [])
        self.assertEqual(self.cli("-f", "patch").stdout, "")

    def test_missing_fragment_remains_a_broken_link(self):
        report = self.shift(after=guide("macOS"))
        self.assertEqual(report["retargeted"], [])
        self.assertEqual(report["new"][0]["reason"], "missing-anchor")
        self.cli("--fail-on", "retargeted-links")
        self.cli("--fail-on", "broken-links", "--fail-on", "retargeted-links", status=1)

    def test_changed_or_new_uses_are_not_inferred(self):
        self.write("guide.md", BASE)
        for name in ("repaired", "relabelled", "duplicated", "moved", "removed"):
            self.write(name + ".md", LINK)
        self.write("ref.md", "[macOS][a]\n\n[a]: guide.md#setup\n")
        self.commit()
        self.write("guide.md", HEAD)
        self.write("new.md", LINK)
        self.write("repaired.md", LINK.replace("setup-1", "setup-2"))
        self.write("relabelled.md", LINK.replace("macOS", "Linux"))
        self.write("duplicated.md", LINK + LINK)
        self.write("ref.md", "[macOS][a]\n\n[a]: guide.md#setup-1\n")
        self.write("moved.md", "# See also\n\n" + LINK)
        (self.repo / "removed.md").unlink()
        self.commit()
        report = compare_links(self.repo, "HEAD^", "HEAD")
        self.assertEqual([(r["source"], r["line"]) for r in report["retargeted"]], [("moved.md", 3)])

    def test_self_links_setext_and_encoded_fragments(self):
        def page(*names):
            return ("[self](#caf%C3%A9)\n\n" +
                    "".join(f"{name}\n===\n\nCafé\n---\n\n" for name in names))
        use = "[here](./guide.md?lang=fr#caf%C3%A9-1)\n"
        report = self.shift(use, before=page("Linux", "macOS"), after=page("macOS", "Linux"))
        self.assertEqual([r["suggested_destination"] for r in report["retargeted"]],
                         ["./guide.md?lang=fr#caf%C3%A9", "#caf%C3%A9-1"])
        self.assertEqual(report["retargeted"][0]["before"]["line"], 12)

    def test_markup_in_headings_escaped_in_browser_and_terminal(self):
        label = 'macOS <img src="x" onerror="go()">\x1b[2J'
        self.shift(before=guide("Linux", label), after=guide("Windows", "Linux", label))
        html = self.cli("-f", "html").stdout
        for value in ('data-state="retargeted"', "Retargeted anchor", "Linux / Setup",
                      "macOS &lt;img", "guide.md#setup-2", "High confidence"):
            self.assertIn(value, html)
        self.assertNotIn("<img", html)
        self.assertNotIn("\x1b", self.cli().stdout)

    def test_inline_patch_applies_to_exact_bytes_and_resolves_findings(self):
        raw = ("\ufeff[Linux](guide.md#setup) [macOS](guide.md#setup-1)\r\n"
               "Unrelated #setup-1\r\n" + LINK.rstrip())
        name = "install notes.md"
        self.write(name, raw)
        self.shift()
        patch = self.repo.parent / "edits.patch"
        self.cli("-f", "patch", "-o", patch, "--fail-on", "retargeted-links", status=1)
        self.cli("-f", "patch", "-o", patch, status=2)
        self.assertEqual((self.repo / name).read_bytes(), raw.encode())
        self.assertIn(b"\\ No newline at end of file", patch.read_bytes())
        self.git("apply", "--check", str(patch))
        self.git("apply", str(patch))
        expected = raw.replace("#setup-1)", "#setup-2)").replace("#setup)", "#setup-1)")
        self.assertEqual((self.repo / name).read_bytes(), expected.encode())
        self.commit()
        fixed = compare_links(self.repo, "HEAD^^", "HEAD")
        self.assertFalse(fixed["retargeted"] + fixed["new"])

    def test_unverified_offsets_are_review_only(self):
        body = (
            "[macOS][m]\n\n[m]: guide.md#setup-1\n"
            "<a href='guide.md#setup-1'>macOS</a>\n"
            "[macOS](\n guide.md#setup-1)\n"
            "[macOS](guide.md#setup-1 \"title\")\n"
            "`[sample](guide.md#setup-1)` [real](guide.md#setup-1)\n"
            "![image](guide.md#setup-1)\n"
            "<!-- [sample](guide.md#setup-1) --> [real](guide.md#setup-1)\n"
        )
        report = self.shift(body)
        self.assertEqual([r["line"] for r in report["retargeted"]], [1, 4, 5, 7, 8, 10])
        self.assertTrue(all(r["destination_column"] is None for r in report["retargeted"]))
        patch = self.cli("-f", "patch")
        self.assertEqual(patch.stdout, "")
        self.assertIn("skipped 6", patch.stderr)

    @skipIf(os.name == "nt", "POSIX filenames")
    def test_patch_skips_ambiguous_path_and_control_bytes(self):
        self.write("bad\nname.md", LINK)
        self.write("other.md", LINK + "\x1b[2J")
        self.shift()
        patch = self.cli("-f", "patch")
        self.assertIn("skipped 2", patch.stderr)
        self.assertNotIn("\x1b", patch.stdout)
        self.assertNotIn("bad", patch.stdout)
        self.assertIn("+++ b/README.md", patch.stdout)

    def test_reproducible_demo(self):
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/demo_links.py"), "--retargeted",
                               "-f", "json"], cwd=self.repo, check=True, capture_output=True)
        report = json.loads(proc.stdout)
        self.assertEqual(report["new"], [])
        row, = report["retargeted"]
        self.assertEqual(row["suggested_destination"], "guide.md#setup-2")
