from unittest import TestCase

from inkdiff import compare
from inkdiff.html import render_html
from inkdiff.terminal import render_text


class PolicyCues(TestCase):
    def test_opposite_substitutions_are_bidirectional_and_contextual(self):
        for left, right in [("before", "after"), ("enable", "disable"), ("public", "private")]:
            for old, new in [(left, right), (right, left)]:
                with self.subTest(old=old, new=new):
                    draft = "Use the {} setting for every account."
                    review = compare(draft.format(old.upper()), draft.format(new))
                    signal = review["sections"][0]["blocks"][0]["signals"]["policy"]
                    self.assertEqual(signal, {"removed": [old], "added": [new]})

    def test_opposite_and_modal_cues_preserve_sentence_order(self):
        report = compare(
            "Before the build, you may now include images.",
            "After the build, you must now exclude images.",
        )
        changes = report["sections"][0]["blocks"][0]["signals"]["policy"]
        self.assertEqual(changes["removed"], ["before", "may", "include"])
        self.assertEqual(changes["added"], ["after", "must", "exclude"])

    def test_even_opposites_require_a_local_substitution(self):
        for old, new in [
            ("Enable logging for this group.", "Enable logging and disable alerts for this group."),
            ("Update the setting before release.", "Update the setting after final approval."),
            ("Keep this setting at the default.", "Keep this setting at the public default."),
            ("Use the flag `enable`", "Use the flag `disable`"),
            ("Read the [guide](/before).", "Read the [guide](/after)."),
        ]:
            with self.subTest(old=old):
                self.assertNotIn("policy", compare(old, new)["summary"]["tags"])

    def test_changed_obligation_surfaces_in_all_views(self):
        review = compare("# Sending\nUsers MUST send receipts.", "# Sending\nUsers may send receipts.")
        section = review["sections"][0]
        self.assertEqual(section["tags"], ["policy"])
        self.assertEqual(review["summary"]["tags"]["policy"], 1)
        self.assertEqual(
            section["blocks"][0]["signals"]["policy"], {"removed": ["must"], "added": ["may"]}
        )
        self.assertIn("policy  must → may", render_text(review))
        self.assertIn("policy", render_text(review, summary_only=True))
        page = render_html(review)
        self.assertIn('data-filter="policy"', page)
        self.assertIn('data-tags="policy"', page)
        self.assertIn("must → may", page)

    def test_negation_and_counting_once_per_section(self):
        for prefix in ("", "- ", "> ", "| "):
            with self.subTest(prefix=prefix):
                before = f"{prefix}You may send receipts.\n\nPeople can read the archive."
                after = f"{prefix}You may not send receipts.\n\nPeople can’t read the archive."
                review = compare(before, after)
                self.assertEqual(review["summary"]["tags"]["policy"], 1)
                first, second = review["sections"][0]["blocks"]
                self.assertEqual(first["signals"]["policy"], {"removed": [], "added": ["not"]})
                self.assertEqual(
                    second["signals"]["policy"], {"removed": ["can"], "added": ["can't"]}
                )

    def test_reordering_and_repeated_markers(self):
        original = "You may read and must sign."
        revised = "You must read and may sign."
        change = compare(original, revised)["sections"][0]["blocks"][0]
        self.assertTrue(change["signals"]["policy"]["reordered"])
        original = "You may read and may sign."
        change = compare(original, revised)["sections"][0]["blocks"][0]
        self.assertEqual(change["signals"]["policy"], {"removed": ["may"], "added": ["must"]})

    def test_ignored_contexts(self):
        for before, after in (
            ("", "You must leave."),
            ("You must leave.", ""),
            ("# You must leave\nStable", "# You may leave\nStable"),
            ("You MUST sign.", "You must sign."),
            ("You shouldn’t sign.", "You shouldn't sign."),
            ("Line up in May 2026.", "Line up in June 2026."),
            ("Line up on 2 May.", "Line up on 2 June."),
            ("See [terms](../must).", "See [terms](../may)."),
            ("See https://example.org/required.", "See https://example.org/optional."),
            ("Use `option = required` here.", "Use `option = allowed` here."),
            ("~~~\noption = required\n~~~", "~~~\noption = optional\n~~~"),
            ("The mustard was unopened.", "The canary was unopened."),
        ):
            with self.subTest(before=before):
                report = compare(before, after)
                self.assertNotIn("policy", report["summary"]["tags"])
                for section in report["sections"]:
                    self.assertNotIn("policy", section["tags"])
