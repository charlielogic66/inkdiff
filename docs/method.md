# How Inkdiff pairs revisions

Inkdiff compares two complete strings in memory. The result describes editorial changes. It cannot reconstruct the raw input files or prove what the author intended.

## 1. Read the source

The reader strips an initial UTF-8 byte order mark and normalizes CRLF and CR line endings. It tracks one-based source lines before unwrapping prose.

- ATX headings with one to six hashes and Setext underlines open sections. Heading text and hierarchy matter. Equivalent heading markers, optional closing hashes, and blank lines between blocks are ignored.
- A synthetic section at index zero owns the preamble. Each real section owns only the blocks immediately under its heading. Descendant headings have their own entries. A stack tracks parentage even when a level is skipped.
- A paragraph’s soft wraps become spaces. Leading and trailing line whitespace is trimmed, while spaces within a line remain. Two trailing spaces or a final backslash before a continuation mark an explicit line break.
- Simple list markers start items. Quote lines, pipe-leading table rows, reference definitions and thematic rules form separate blocks. A dash underline following ordinary prose takes precedence as a Setext heading.
- At least three backticks or tildes open a fenced block. A closing run must use the same character, be at least as long, and have only trailing whitespace. The block keeps its delimiters, language tag, indentation and line breaks. An unclosed fence consumes the rest of the file.

## 2. Pair headings

Every pairing is one-to-one. First, reserve sections with equal paths and equal bodies, then equal titles and equal bodies. The exact body key includes direct blocks and direct child titles. For remaining repeated paths, prefer overlapping content. Pair remaining equal paths, followed by case-insensitive titles. Occurrence order resolves exact ties.

For unmatched sections, compare the multiset of body words and direct child titles. Overlap is twice the shared token count divided by the combined token count. Repetitions count. Empty bodies provide no evidence. Also compare case-folded heading text using Python’s sequence matcher. A nearby candidate has the same heading level and a corresponding parent.

A candidate qualifies at 60% content overlap, or when nearby with at least 76% title similarity, or when nearby with 50% title similarity and 36% content overlap. Greedy pairing favors content, then title similarity and proximity. A matched heading can be renamed, re-leveled and moved in one revision. These thresholds are implementation choices and may evolve.

## 3. Pair blocks and identify moves

1. Reserve exact pairs of the same block kind inside each matched section. For duplicates, pair in document order.
2. Compare the remaining exact blocks across sections. A unique source and destination qualify as a move. Rules are excluded. Ambiguous duplicates stay unmatched at this stage.
3. Within each matched section, compare remaining blocks of the same kind using the sequence similarity of case-folded tokens without whitespace. Greedily accept scores of at least 48%, preferring the higher score and then the smaller position change. Unmatched blocks become additions or removals.

For both sibling headings and blocks within a section, place original indexes in revised order. One longest increasing subsequence represents the items that can stay in place. Items outside it receive move labels. Inserting a new item in front of an existing run leaves the run stationary. Several minimal explanations of a swap may exist. The choice is deterministic.

A section with a new parent counts as moved. Its descendants do not all receive a move label if their own parent stays paired. A block moved across sections appears once, at its destination. An edited block can receive a move label within its section. A paragraph rewritten during a cross-section transfer will typically produce separate removal and addition events.

## 4. Highlight edits

Inline edits use a sequence matcher over words, numeric literals, punctuation and whitespace. For sequences longer than 600 tokens the matcher may discount highly repetitive tokens when choosing anchors. Every displayed edit still reconstructs both normalized sides.

Value cues are local to a single paired heading or block. Repeated values cancel one occurrence at a time. A pure reordering of the same values is marked explicitly. The reader recognizes ordinary inline and image destinations, reference definitions, angle-bracket links and bare HTTP(S) URLs. It removes matched code spans and destinations before scanning prose for numeric literals. Times, decimal numbers, percentages and scientific notation are treated as strings. Changes to inline code or fenced blocks get a code cue.

## 5. Review obligations and exceptions

“Members may request access” and “Members may **not** request access” differ by one word. The **Policy** filter surfaces the added `not` beside the sentence. It compares the ordered sequence of English markers in paired, edited paragraphs, list items, quotations and table rows. The cue needs a before and after statement. Whole-block additions and deletions, headings and reference definitions are excluded.

The vocabulary covers `must`, `shall`, `should`, `may`, `can`, `cannot`, `required`, `mandatory`, `optional`, `recommended`, `allowed`, `prohibited`, `forbidden`, `not`, `no`, `never`, `without`, `only`, `except`, `unless` and common negative contractions such as `can't`. The scan ignores code spans, recognized link destinations and numeric dates such as `May 12` or `2 May`. It folds case and converts curly apostrophes to straight ones. A change from `must` to `MUST` still appears in the text diff.

A second rule checks 35 word pairs in [the source vocabulary](../inkdiff/text.py). Examples include `before` ↔ `after`, `include` ↔ `exclude` and `enabled` ↔ `disabled`. The reader aligns case-folded words without punctuation. Only a one-word replacement next to an unchanged word qualifies. A lone occurrence of `include`, a new clause with `exclude` and a change to an inline code sample do not qualify. Adjacent changes can hide a reversal. In “may include” → “must exclude,” the modal edit still registers, but the two adjacent replacements prevent independent pairing of the verbs.

The first vocabulary missed the direct reversals in a controlled experiment. We used these results when choosing the second rule. Treat those examples as development data. See [the experiment](../experiments/README.md) for the comparison and its limits.

Read the full sentence before acting. A reference to the month of May can still match, and changing the target of an obligation can leave the marker sequence untouched. For example, “Staff must approve refunds” and “Managers must approve refunds” have the same marker. A heavily rewritten rule that no longer pairs can also escape this filter.

## Link matching changes

The separate [repository link audit](links.md) reads both complete Git trees. It pairs links independently of the editorial section and paragraph heuristics above.

- **0.4.0** added detection of repeated headings that take another section's anchor. The source path, use line text and parsed destination had to match. Inkdiff suggested a replacement only when it could identify the original heading path uniquely.
- **0.5.0** adds a second way to recognize an unchanged link. If the prose around an inline link changes, Inkdiff compares the exact Markdown from the opening bracket through the closing parenthesis. The whole link must occur once in each version of that file. These findings are [for manual review](retargeted.md#when-the-surrounding-text-changes). The text, HTML and JSON reports distinguish them from changes eligible for a patch.

The [original study](../experiments/links/retarget.md) tested unchanged sources and ambiguous headings. The [0.5 comparison](../experiments/links/prose.md) tested edits around each link and checked which suggestions entered the patches.

## Limits

- The reader is intentionally smaller than a full Markdown implementation. Indented code, deeply nested containers, HTML blocks, YAML front matter, escaped syntax, multiline link definitions and extension-specific tables may be classified as prose. Quote wrapping and list indentation changes can affect grouping or disappear during normalization.
- Destination extraction is heuristic. Reference usages are not resolved against definitions. Link titles and label changes still appear in the text. There is no reachability check. Numbers are literal cues and have no unit conversion, locale interpretation or factual validation.
- A split, merged or heavily rewritten paragraph can appear as a removal and one or more additions. Repeated headings, boilerplate and short similar titles can produce a plausible but unintended pairing. Verify important matches against their source lines.
- Candidate matching can be quadratic in unmatched sections or blocks. Sequence matching also has expensive repetitive cases. Keep this tool for ordinary document-sized revisions. For untrusted bulk workloads, enforce size and resource limits outside the process.
