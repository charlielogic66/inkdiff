"""Offline checks of sampling, matched findings and temporary Git trees."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from inkdiff.gitreview import _git
from .run import PROJECTS, batches, evidence, hits, observe, revision, sample, study


class Sampler(TestCase):
    def test_links_and_anchors(self):
        docs = {
            "docs/a.md": (
                "See [API](./b.md#api-tips).\n"
                "Another [use](b.md#api-tips).\n"
                "[Page](b.md)\n"
                "\n~~~md\n[Other](b.md#unused)\n~~~\n"
                "    [Example](b.md#unused)\n"
                "![Image](b.md#unused)\n"
                "[Self](a.md)\n"
                "[External](/docs/b.md#unused)\n"
                "[Missing](c.md)\n"
                "[Duplicate](b.md#repeat)\n"
                "[Broken](b.md#missing)\n"
            ),
            "docs/b.md": "# API tips\n## Unused\n## Repeat\n## Repeat\n",
        }
        cases = sample(docs)
        self.assertEqual([(c.line, c.target, c.heading_line) for c in cases],
                         [(1, "docs/b.md", 1), (3, "docs/b.md", 0)])
        self.assertEqual(cases[0].html, '<a href="./b.md#api-tips">API</a>')

    def test_batches_keep_sources_unchanged_even_in_cycles(self):
        cases = sample({"a.md": "[B](b.md)\n[C](c.md)", "b.md": "[A](a.md)",
                        "c.md": "[B](b.md)"})
        groups = list(batches(cases))
        self.assertEqual(len(cases), 4)
        self.assertCountEqual([c for batch in groups for c in batch], cases)
        for batch in groups:
            self.assertFalse({c.source for c in batch} & {c.target for c in batch})

    def test_no_credit_for_unrelated_alert(self):
        cases = sample({"a.md": "[B](b.md#api)", "b.md": "# API"})
        alert = dict(source="a.md", line=1, target="b.md", fragment="api",
                     kind="link", reason="missing-file")
        self.assertEqual(hits([alert, alert], cases, "missing-file"), 1)
        for key in alert:
            self.assertEqual(hits([{**alert, key: None}], cases, "missing-file"), 0)
        self.assertEqual(hits([alert], cases, "missing-file", (2,)), 0)

    def test_source_evidence_never_expands_arbitrary_includes(self):
        alert = dict(source="a.md", target="b.md", fragment="api", reason="missing-anchor")
        docs = {"b.md": '--8<-- "c.md"\n'}
        self.assertEqual(evidence(alert, docs), "other-anchor")
        docs["c.md"] = "# API"
        self.assertEqual(evidence(alert, docs), "included-heading")
        self.assertEqual(evidence(alert, {"b.md": "# Heading {: #api }"}), "explicit-id")
        self.assertEqual(evidence({**alert, "source": "tests/a.md"}, docs), "test-tree")


class Study(TestCase):
    @skipUnless(shutil.which("git"), "Needs Git")
    def test_only_temporary_repository_is_modified(self):
        with TemporaryDirectory() as temp:
            repo = Path(temp) / "bare input"
            repo.mkdir()
            _git(repo, "init", "--bare", "--template=", "--object-format=sha1")
            tree = _git(repo, "mktree").decode().strip()
            root = _git(repo, "-c", "user.name=Fixture", "-c", "user.email=ink@example.invalid",
                        "commit-tree", tree, "-m", "empty").decode().strip()
            base = revision(repo, root, {
                "docs/a.md": "Read [more](b.md#title).\n[Debt](missing.md)\n",
                "docs/b.md": "# Title\n",
            })
            head = revision(repo, base, {"docs/b.md": None})
            self.assertEqual(observe(repo, base, head)["new_unchanged_source"], 1)
            inventory = _git(repo, "count-objects")
            index = (repo / "index").read_bytes()
            result = study(repo, "docs/", [("base", base)])
            self.assertEqual(_git(repo, "count-objects"), inventory)
            self.assertEqual((repo / "index").read_bytes(), index)
            self.assertNotIn("docs/", json.dumps(result))
            self.assertNotIn(str(repo), json.dumps(result))
            counts = result["controlled"]
            for key in ("links", "anchors", "prose", "deletion_new", "restoration_fixed",
                        "shift_existing", "heading_new", "html_new", "wrapped_new"):
                self.assertEqual(counts[key], 1, key)
            self.assertEqual(counts["shift_new"], 0)

    def test_figure_matches_full_and_filtered_runs(self):
        from .figure import ROOT, render, totals
        self.assertEqual((ROOT / "warnings.svg").read_text(encoding="utf-8"), render())
        self.assertEqual(totals("before.json"), [5, 7, 19, 35])
        self.assertEqual(totals("after.json"), [5, 7, 21, 0])
        self.assertEqual(totals("after.json", exclude_tests=True), [5, 7, 0, 0])

    def test_pins_and_denominators(self):
        for name in ("before.json", "after.json"):
            study_data = json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))
            for key, (_, releases) in PROJECTS.items():
                data = study_data["projects"][key]
                self.assertEqual(data["versions"], dict(releases))
                self.assertEqual(len(data["intervals"]), len(releases) - 1)
                for row in data["intervals"]:
                    self.assertEqual(row["new"], sum(row["new_evidence"].values()))
                    self.assertEqual(row["new"], sum(row["new_reasons"].values()))
                counts = data["controlled"]
                self.assertLessEqual(counts["heading_new"], counts["anchors"])
                self.assertLessEqual(counts["wrapped_new"], counts["prose"])
                self.assertLessEqual(counts["shift_new"] + counts["shift_existing"], counts["links"])
