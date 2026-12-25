"""Offline checks for the matched controls and the published denominators."""
import json
from pathlib import Path
from unittest import TestCase

from tests.test_git import GitFixture
from .prose import edit_sources, study
from .run import sample


class Edits(TestCase):
    def test_label_destination_and_prose_change_independently(self):
        link = "[review](a.md#plan)"
        docs = {"a.md": "# Guide\n## Plan\n", "b.md": f"Please {link}.\n"}
        cases = sample(docs)
        for mode, text in {
            "append": f"Please {link}. More details.",
            "prefix": f"Please also see {link}.",
            "label": "Please [Updated review](a.md#plan).",
            "query": "Please [review](a.md?view=example#plan).",
            "duplicate": f"Please {link} or {link}.",
        }.items():
            with self.subTest(mode=mode):
                self.assertEqual(edit_sources(docs, cases, mode), {"b.md": text + "\n"})

    def test_published_counts_match_the_previous_sample(self):
        def read(name):
            data = Path(__file__).with_name(name).read_text(encoding="utf-8")
            return json.loads(data)["projects"]

        original, baseline, revised = map(read, ("retarget.json", "prose-before.json", "prose.json"))
        self.assertEqual(original.keys(), revised.keys())
        for project, previous in original.items():
            with self.subTest(project=project):
                before, after = baseline[project], revised[project]
                self.assertEqual(before["versions"], previous["versions"])
                self.assertEqual(after["versions"], before["versions"])
                self.assertEqual(after["intervals"], before["intervals"])
                old, new = before["controlled"], after["controlled"]
                self.assertEqual(old["links"], previous["controlled"]["links"])
                self.assertEqual(old["append"]["detected"], previous["controlled"]["edited_line"])
                self.assertEqual(new["links"], new["single"] + new["repeated"])
                self.assertEqual(new["links"], old["links"])
                for mode in ("append", "prefix"):
                    self.assertEqual(new[mode]["review_only"], new["single"])
                    self.assertEqual(new[mode]["exact_suggestions"], new["single"])
                    self.assertEqual(new[mode]["detected_repeated"], 0)
                    self.assertEqual(new[mode]["patched"], 0)
                for counts in (old, new):
                    self.assertEqual(sum(counts["control_alerts"].values()), 0)
                    self.assertEqual(counts["unchanged"]["patched"], counts["links"])


class Replay(GitFixture):
    def test_unique_and_repeated_links_in_the_same_document(self):
        self.write("docs/a.md", "# Guide\n## One\n## Two\n")
        self.write("docs/b.md", "See [A](a.md#one).\nSee [B](a.md#two).\nAgain [B](a.md#two).\n")
        head = self.commit()
        result = study(self.repo, "docs/", [("release", head)])
        counts = result["controlled"]
        self.assertEqual((counts["single"], counts["repeated"]), (1, 1))
        self.assertEqual(counts["unchanged"]["patched"], 2)
        for mode in ("append", "prefix"):
            self.assertEqual(counts[mode], dict(detected=1, detected_repeated=0,
                                                exact_suggestions=1, review_only=1, patched=0))
        self.assertEqual(counts["control_alerts"],
                         dict(label=0, query=0, duplicate_head=0, duplicate_base=0))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertNotIn("docs/", json.dumps(result))
