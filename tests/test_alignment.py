from itertools import permutations
import json
from pathlib import Path
from unittest import TestCase

from inkdiff import compare

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def example(name):
    return compare(*[(EXAMPLES / f"{name}-v{v}.md").read_text(encoding="utf-8") for v in (1, 2)])


class Alignment(TestCase):
    def test_demo_counts_and_output_roundtrip(self):
        report = example("field-guide")
        self.assertEqual(json.loads(json.dumps(report)), report)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["title"], "Tidepool field guide")
        self.assertEqual(
            report["summary"],
            {
                "sections": 7,
                "blocks": 10,
                "block_changes": {"edited": 5, "added": 2, "removed": 1, "moved": 2},
                "tags": {"structure": 6, "numbers": 2, "links": 2, "code": 1},
            },
        )

    def test_no_changes(self):
        for report in [compare("", ""), compare("\n\n", " "), example("reflow")]:
            self.assertFalse(report["changed"])
            self.assertEqual(report["sections"], [])
            self.assertEqual(sum(report["summary"]["tags"].values()), 0)

    def test_code_spaces_and_hard_breaks_are_changes(self):
        self.assertTrue(compare("a  \nb", "a b")["changed"])
        result = compare("~~~\n  abc\n~~~", "~~~\nabc\n~~~")
        self.assertEqual(result["sections"][0]["tags"], ["code"])

    def test_add_remove_empty_heading(self):
        addition = compare("", "# Draft")
        self.assertEqual(addition["sections"][0]["changes"], ["added"])
        self.assertEqual(addition["summary"]["blocks"], 0)
        self.assertIsNone(compare("# Draft", "")["sections"][0]["after"])

    def test_insertion_does_not_move_later_sections_or_blocks(self):
        result = compare("# A\nfirst\n\nlast\n# B", "# Start\n# A\nfirst\n\nextra\n\nlast\n# B")
        self.assertEqual([e["changes"] for e in result["sections"]], [["added"], []])
        self.assertEqual(result["summary"]["block_changes"]["moved"], 0)

    def test_parent_rename_and_child_heading_level(self):
        result = compare("# Intro\n## Methods\nData", "# Approach\n### Methods\nData")
        self.assertEqual([e["changes"] for e in result["sections"]], [["renamed"], ["level"]])

    def test_heading_rename_numbers_and_changed_body(self):
        result = compare("# Phase 1\nCheck the blue gate.", "# Phase 2\nCheck the front gate.")
        self.assertEqual(result["summary"]["sections"], 1)
        entry = result["sections"][0]
        self.assertEqual(entry["tags"], ["numbers", "structure"])
        self.assertEqual(entry["signals"]["numbers"], {"removed": ["1"], "added": ["2"]})
        self.assertEqual(entry["blocks"][0]["changes"], ["edited"])

    def test_reparent_only_marks_subtree_root(self):
        result = compare("# A\n## B\n### C\n# D", "# A\n# D\n## B\n### C")
        self.assertEqual(result["summary"]["sections"], 1)
        self.assertEqual(result["sections"][0]["changes"], ["moved"])
        self.assertEqual(result["sections"][0]["before"]["path"], ["A", "B"])

    def test_duplicate_headings_both_edited_and_swapped(self):
        result = compare(
            "# Note\nBlue sky today\n# Note\nDark clouds now",
            "# Note\nDark clouds later\n# Note\nBlue sky tomorrow",
        )
        self.assertEqual([e["before"]["index"] for e in result["sections"]], [2, 1])
        self.assertEqual(result["summary"]["block_changes"]["edited"], 2)

    def test_one_duplicate_section_removed_and_sibling_edited(self):
        many = "# Note\nBlue sky today\n# Note\nDark clouds now"
        one = "# Note\nDark clouds later"
        self.assertEqual(compare(many, one)["sections"][0]["before"]["index"], 2)
        self.assertEqual(compare(one, many)["sections"][1]["before"]["index"], 1)
        for report in [compare(many, one), compare(one, many)]:
            self.assertEqual(report["summary"]["block_changes"]["edited"], 1)

    def test_duplicate_content_one_occurrence_removed(self):
        events = example("handbook")["sections"]
        deletions = [
            block for e in events for block in e["blocks"] if block["changes"] == ["removed"]
        ]
        self.assertEqual(len(deletions), 1)
        self.assertEqual(
            deletions[0]["before"]["path"], ["Workshop handbook", "Bindery", "Cleanup"]
        )
        self.assertEqual(deletions[0]["before"]["line"], 22)

    def test_cross_section_move_once_at_destination(self):
        result = compare("# A\nSome text\n# B", "# A\n# B\nSome text")
        self.assertEqual(result["summary"]["sections"], 1)
        event = result["sections"][0]["blocks"][0]
        self.assertEqual(event["changes"], ["moved"])
        self.assertEqual(event["before"]["path"], ["A"])
        self.assertEqual(event["after"]["path"], ["B"])

    def test_repeated_cross_section_ambiguity(self):
        result = compare("# A\nsame\n# B\nsame\n# C", "# A\n# B\n# C\nsame")
        self.assertEqual(
            result["summary"]["block_changes"], {"added": 1, "removed": 2, "edited": 0, "moved": 0}
        )

    def test_moved_and_edited_overlap(self):
        result = compare("A\n\nTake one stone.\n\nC", "Take two stones.\n\nA\n\nC")
        self.assertEqual(result["summary"]["blocks"], 1)
        self.assertEqual(result["sections"][0]["blocks"][0]["changes"], ["edited", "moved"])

    def test_no_false_positives_in_all_four_block_permutations(self):
        original = "A\n\nB\n\nC\n\nD"
        for order in permutations("ABCD"):
            report = compare(original, "\n\n".join(order))
            changes = report["summary"]["block_changes"]
            self.assertEqual(changes["moved"], report["summary"]["blocks"])
            self.assertEqual(report["changed"], order != tuple("ABCD"))
            self.assertLess(changes["moved"], 4)

    def test_entirely_new_section_is_not_a_rename(self):
        result = compare(
            "# Poster\n[Gallery](https://poster.test)", "# Safety\n[Handbook](https://safe.example)"
        )
        self.assertEqual([e["changes"] for e in result["sections"]], [["added"], ["removed"]])
