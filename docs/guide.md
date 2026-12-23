# Review a field guide

A station editor has revised instructions for a shoreline survey. The old and new files are each about forty lines long. The review needs to establish when the team should meet, which link they should follow, and whether the instruction about frame numbers survived the edit.

## 1. Start with the outline

```sh
python3 -m inkdiff examples/field-guide-v1.md examples/field-guide-v2.md --summary
```

The heading path distinguishes sections with the same name. `L12 → L18` pairs the heading on line 12 of the original with the heading on line 18 of the revision. A dash denotes an absent side. A change in line number alone never establishes a move.

“Reading the reef” replaces “At the reef.” Its first paragraph is unchanged, and much of its second paragraph survives. Inkdiff pairs those sections and records the new title. Only one of the two sections in the neighboring swap needs a move label to explain the new ordering.

## 2. Check the values readers will act on

```sh
python3 -m inkdiff examples/field-guide-v1.md examples/field-guide-v2.md --format html --output report.html
```

Open the file locally. Use the numbered index to jump between sections.

- **Numbers** includes “Before you leave.” The meeting time moves from 07:30 to 06:45, and a pair now needs three jars. “Hand in the keys” adds an 18:00 deadline.
- **Links** includes an unchanged label, “tide table,” with a revised destination. Confirm the new station path independently. Inkdiff does not request the URL.
- **Code** reveals the quality setting in the archive command. Fenced code is treated as a literal block. Digits there stay out of the prose numbers filter.
- **Structure** includes the paragraph about writing down frame numbers. Its only change is a move from “Photographing a pool” to “Archive the survey.” Look at the source path beside the paragraph.

A filter keeps whole sections visible, including their other changes. The counts beside the filters describe sections. The totals at the top describe block changes across the entire report. They stay fixed during filtering.

## 3. Navigate and share

| Control | Action |
| --- | --- |
| **Inline** | Read struck-through deletions beside underlined insertions. |
| **Split** | Compare normalized old and new blocks side by side. On small screens the two sides stack. |
| **/** | Focus search. Search covers text in the change cards, including old wording and source locations. |
| **J** / **K** | Move forward or back one visible section when focus is outside search. |
| **Print report** | Print the currently visible review. Clear search and select **All** to include every affected section. |

The HTML file contains its styles and script. With JavaScript disabled, the full inline review and section links remain readable. Markdown is displayed as text. A link, image, raw HTML element or code fence in a draft cannot fetch a resource from the report. The report includes both versions of changed material and the two file names. It can reveal deleted content.

## 4. Try repeated headings

```sh
python3 -m inkdiff examples/handbook-v1.md examples/handbook-v2.md
```

Both workshops have “Cleanup” and “Booking” headings. Under “Bindery,” the revised draft contains one copy of the offcuts instruction. Inkdiff pairs the first occurrence and reports the second as removed. Also check the new heading level for “Booking.” It now sits under “Cleanup.”

## 5. Check a formatting-only revision

```sh
python3 -m inkdiff examples/reflow-v1.md examples/reflow-v2.md --check
```

This prints `No editorial changes.` and exits successfully. The two equivalent heading styles and the new line wrapping normalize to the same content. The lines inside the long tilde fence remain literal. Editing whitespace inside that fence produces a finding.

Use the original files for a final pass over indentation, rendered layout and other source-level formatting. Inkdiff deliberately omits unchanged content from its review.
