"""Quick, offline checks of the controlled trial and counting units."""

from unittest import TestCase

from inkdiff import compare

from .run import excerpts, mutations, observe, probes


class Sampling(TestCase):
    def setUp(self):
        self.body = "Authors should enable the chapter before creating 14 entries in the summary."
        self.link = "See [notes](refs/doc.md) for the full list of editorial comments and new material."

    def test_excerpts_and_code(self):
        doc = f"# Header\n\n{self.body}\n\n~~~sh\n{self.body}\n~~~\n\n{self.link}"
        self.assertEqual(list(excerpts(doc)), [self.body, self.link])
        self.assertEqual(probes([doc, doc])["eligible_excerpts"], 2)
        self.assertEqual(list(excerpts("~~~md\n" + self.body)), [])

    def test_single_mutation(self):
        changes = {key: text for key, _, text in mutations(self.body)}
        self.assertEqual(changes["number"], self.body.replace("14", "15"))
        self.assertEqual(changes["opposite"], self.body.replace("enable", "disable"))
        self.assertEqual(changes["negation"], self.body.replace("should", "should not"))
        self.assertEqual(changes["wrap"].replace("\n", " "), self.body)
        self.assertEqual(list(mutations(self.link)), [
            ("link", "links", self.link.replace("doc.md", "doc.md-revision"))
        ])

    def test_probe_controls(self):
        results = probes([self.body, self.link])["probes"]
        for name, values in results.items():
            with self.subTest(name=name):
                self.assertEqual(values["trials"], 1)
                self.assertEqual(values["control_hits"], 0)
        self.assertEqual(results["wrap"]["hits"], 1)
        self.assertEqual(results["negation"]["hits"], 1)


class Counting(TestCase):
    def test_file_counts_do_not_add_tags(self):
        text = "# A\n\nUse 2 copies.\n\n# B\n\nDo 2 reviews before merging."
        counted = observe({
            "summary": {},
            "files": [
                {"status": "modified", "report": compare(text, text.replace("2", "3"))},
                {"status": "modified", "report": compare("One case", "One\ncase")},
                {"status": "renamed", "report": compare(text, text)},
            ],
        })
        self.assertEqual(counted["tagged_files"]["numbers"], 1)
        self.assertEqual(counted["block_events"]["edited"], 2)
        self.assertEqual(counted["modified_without_editorial"], 1)


class Transfer(TestCase):
    def test_direction_and_three_controls(self):
        from .transfer import sample
        counts = sample(["Run the checker before opening the document."], {"before": "after"})
        self.assertEqual(counts, {
            "trials": 1, "hits": 1, "direction": 1,
            "addition": 0, "deletion": 0, "inline_code": 0,
        })

    def test_pins_counts_and_figure_are_consistent(self):
        from .figure import ROOT, render
        self.assertEqual((ROOT / "coverage.svg").read_text(encoding="utf-8"), render())
