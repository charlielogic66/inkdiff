# Output contract · version 1

`inkdiff.compare(before: str, after: str, *, before_label: str = "Before", after_label: str = "After") -> dict` accepts Markdown strings. The command-line equivalent reads two UTF-8 files and uses their base names as labels. Both produce the same JSON-compatible shape. A report has no timestamp, generated identifier or absolute source path supplied by the CLI.

Use `schema_version` to select a parser. Consumers should ignore unknown fields and treat object key order as insignificant. The text and HTML layouts are presentation formats. For automation, read JSON. Repository comparisons use a [Git envelope](git.md#json-contract) with one of these reports per file.

```sh
python3 -m inkdiff examples/field-guide-v1.md examples/field-guide-v2.md --format json -o review.json
```

## Report

| Key | Type | Meaning |
| --- | --- | --- |
| `schema_version` | integer | Always `1` for this contract. |
| `before_label`, `after_label` | string | Names of the two inputs. |
| `title` | string | First level-one title in the revised file, or the empty string. |
| `changed` | boolean | True exactly when `sections` contains at least one entry. |
| `summary` | object | Counts described below. |
| `sections` | array | Affected sections in revised order, followed by removed sections in original order. |

The summary for the field guide example is shown below.

```json
{
  "sections": 7,
  "blocks": 10,
  "block_changes": {"added": 2, "removed": 1, "edited": 5, "moved": 2},
  "tags": {"structure": 6, "numbers": 2, "links": 2, "code": 1}
}
```

- `sections` counts section entries, including a preamble or a changed heading with no block findings. A section whose only change is sending a block elsewhere has no entry unless it also has a heading change.
- `blocks` counts block events once each. `block_changes` counts membership of each flag. An edited and moved event contributes to two counts.
- `tags` counts sections containing each review tag. Multiple findings under a single heading contribute just once to each applicable tag. The four original counters are present even when zero. The optional `policy` count appears only when positive in a single-document report. Use `summary["tags"].get("policy", 0)` in Python.

## Section entries

Each entry has `before`, `after`, `changes`, `edits`, `signals`, `tags` and `blocks`.

The two sides are section references. An added section has a null `before`, and a removed section has a null `after`. Each reference contains the following fields.

| Key | Meaning |
| --- | --- |
| `index` | Integer in file order. Zero is reserved for the preamble. The first real heading is one. |
| `title` | Heading text with heading markers removed. The preamble uses `"Preamble"`. An empty heading can have an empty title. |
| `path` | Array of ancestor titles followed by this title. Empty for the preamble. Paths may repeat. |
| `level` | Heading level, 1 through 6, or 0 for the preamble. |
| `line` | One-based starting line in that side’s source, or 1 for the preamble. |

`changes` is an array of structural flags. Values are `added`, `removed`, `renamed`, `level` and `moved`. A section with only body edits has an empty array. `edits` and `signals` apply to the heading itself. `tags` is the sorted union of signal names for the heading and its changed blocks, plus `structure` for a structural flag or moved block.

## Block events

`blocks` contains changed blocks in revised order, followed by local removals in original order. A move is recorded once in the destination. Each event has `kind`, `before`, `after`, `changes`, `edits` and `signals`.

- `kind` is one of `paragraph`, `item`, `quote`, `table`, `reference`, `rule` and `code`.
- Each present side has `section` (the section index), `path` (the section path), `index` (zero-based within that section), `line` and `end` (one-based inclusive source lines), and `text` (the normalized block). The absent side of an addition or removal is null.
- `changes` contains `added`, `removed`, `edited`, `moved`, or both `edited` and `moved`. Use membership tests. Only the combination of side, section index and block index identifies an original occurrence unambiguously.

## Inline edits and signals

The `edits` array contains ordered objects with `op` and `text`. Operations are `equal`, `delete` and `insert`. Concatenate all chunks except inserts to recover the old heading title or normalized block. Exclude deletes to recover the new side. An absent side reconstructs as an empty string.

```json
[
  {"op": "equal", "text": "Wait "},
  {"op": "delete", "text": "12"},
  {"op": "insert", "text": "8"},
  {"op": "equal", "text": " minutes."}
]
```

`signals` is an object. Absent keys mean no corresponding cue was detected. `code`, when present, is true. `links` and `numbers` contain arrays of literal strings named `removed` and `added`. When the same values appear in a different order, the arrays are empty and `reordered` is true. Use the normalized text for context.

```json
{"numbers": {"removed": ["12"], "added": ["8"]}}
```

Edited prose can also have a `policy` signal. It uses the same arrays and optional `reordered` flag, with lowercase English markers, normalized apostrophes and [paired word reversals](method.md#5-review-obligations-and-exceptions). For example, changing “Visitors must sign in” to “Visitors may sign in” gives the following object.

```json
{"policy": {"removed": ["must"], "added": ["may"]}}
```

The cue records a lexical change. See [the matching rules](method.md#5-review-obligations-and-exceptions) for exclusions and examples.

JSON contains untrusted source text. Escape it for the destination when building a viewer. No part of this contract requires submitting text to a service or fetching any referenced destination.
