from unittest import TestCase

from inkdiff.markdown import parse
from inkdiff.text import edits, signals


class BlockReader(TestCase):
    def test_parse_preamble_and_unicode(self):
        parts = parse("\ufeffPrélude\r\n\r\n# 漂流 ##\r\n   ### Section\r\n A line\n  next")
        self.assertEqual(parts[0].blocks[0].text, "Prélude")
        self.assertEqual(parts[2].path, ("漂流", "Section"))
        self.assertEqual(parts[2].line, 4)
        self.assertEqual(parts[2].parent, 1)
        block = parts[2].blocks[0]
        self.assertEqual((block.line, block.end, block.text), (5, 6, "A line next"))

    def test_optional_closing_hashes_and_non_headings(self):
        parts = parse("# A#\n##No\n####### No\n##\n### B ###")
        self.assertEqual([s.title for s in parts[1:]], ["A#", "", "B"])
        self.assertEqual(parts[1].blocks[0].text, "##No ####### No")

    def test_setext_spans_and_rule(self):
        parts = parse("Two\nlines\n===\n\nChild\n---\n\n---\n")
        self.assertEqual(parts[1].title, "Two lines")
        self.assertEqual(parts[2].path, ("Two lines", "Child"))
        self.assertEqual(parts[2].line, 5)
        self.assertEqual(parts[2].blocks[0].kind, "rule")

    def test_multiline_fence_closes_only_on_valid_marker(self):
        body = "~~~~ md\n# Sample\n~~~\n````\n~~~~ extra\n# Still inside\n  ~~~~~ "
        parts = parse(body + "\n# Outside\n")
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[1].title, "Outside")
        self.assertEqual(parts[0].blocks[0].text, body)
        self.assertEqual(parts[0].blocks[0].end, 7)

    def test_unclosed_fence_goes_to_eof(self):
        parts = parse("Intro\n```txt\n## example\n~~\n # no")
        self.assertEqual(len(parts), 1)
        self.assertEqual([b.kind for b in parts[0].blocks], ["paragraph", "code"])
        self.assertEqual(parts[0].blocks[1].line, 2)

    def test_split_adjacent_items_quotes_table_and_reference(self):
        parts = parse("- One\n  wrapped\n- Two\n1. Number\n> quote\n| row |\n[label]: /x")
        self.assertEqual(
            [b.kind for b in parts[0].blocks],
            ["item", "item", "item", "quote", "table", "reference"],
        )
        self.assertEqual(parts[0].blocks[0].text, "- One wrapped")

    def test_preserves_explicit_breaks(self):
        self.assertEqual(parse("one  \ntwo\\\nthree")[0].blocks[0].text, "one  \ntwo\\\nthree")


class ReviewSignals(TestCase):
    def test_link_with_parentheses_and_title(self):
        before = '[a](guide_(v2).md "read it") ![b](<img 2.jpg>)'
        after = '[a](guide_(v3).md "read it") ![b](<img 2.jpg>)'
        self.assertEqual(
            signals(before, after),
            {"links": {"removed": ["guide_(v2).md"], "added": ["guide_(v3).md"]}},
        )

    def test_plain_autolink_and_reference_definition(self):
        text = "[desk]: /hours#2023\n<mailto:t@example.org> (https://x.test/a(b))."
        self.assertEqual(
            signals("", text)["links"]["added"],
            ["/hours#2023", "mailto:t@example.org", "https://x.test/a(b)"],
        )

    def test_ignore_digit_and_url_inside_code(self):
        self.assertEqual(signals("`n=1`", "``use `https://x/2` here``"), {"code": True})
        self.assertEqual(signals("2", "3", fenced=True), {"code": True})

    def test_numeric_literals_and_order(self):
        self.assertEqual(
            signals("12:05 1,200 +0.5 −2 .5% 1.4e-3", "")["numbers"]["removed"],
            ["12:05", "1,200", "+0.5", "−2", ".5%", "1.4e-3"],
        )
        self.assertEqual(
            signals("3 then 4", "4 then 3")["numbers"],
            {"reordered": True, "removed": [], "added": []},
        )

    def test_repeated_destination_count(self):
        self.assertEqual(
            signals("[a](r) [b](r)", "[a](r)")["links"], {"removed": ["r"], "added": []}
        )

    def test_reconstruct_every_inline_side(self):
        for source, target in [
            ("a  b", "a b"),
            ("", "Étoile"),
            ("1.4", "20."),
            ("\n\n", ""),
            ("'x'\n\t0%", "😺\n☕"),
            ("a " * 700, "a " * 601),
        ]:
            chunks = edits(source, target)
            self.assertEqual("".join(c["text"] for c in chunks if c["op"] != "insert"), source)
            self.assertEqual("".join(c["text"] for c in chunks if c["op"] != "delete"), target)
