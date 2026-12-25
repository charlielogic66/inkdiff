# Check for broken and retargeted local links

A heading can change in one file and break a link in a second file that nobody touched. `--links` checks the Markdown sources in **both complete Git trees**. It compares the failures, so a branch can be checked even when the project already has broken links.

A link can also keep working while landing under a different heading. When a new **Setup** section takes an old section's anchor, **Retargeted** shows both heading paths and suggests the fragment that restores the original path. [Try the example and review a patch](retargeted.md).

```sh
inkdiff --links HEAD^ HEAD --summary
inkdiff --links HEAD^ HEAD
inkdiff --links HEAD^ HEAD -f html -o links.html
```

Use two local commits or tags. Add `--repo PATH` to select a checkout. The default is the repository containing the current directory. The text report lists source lines, reasons and destinations. The [browser walkthrough](link-review.md) shows how to find all the sources affected by one heading rename.

For a different question, `inkdiff --git HEAD^ HEAD --fail-on links` flags editorial changes to destinations, including external URLs. It can flag an edit from one working URL to another. Choose `--links` to check whether local targets resolve.

## Gate a branch

This example compares a branch to its merge base with `main`, skips outgoing links in test fixtures and saves the full result. Choose a new output path for each run. A shallow checkout must contain both revisions and the history Git needs to find their merge base.

```sh
base=$(git merge-base main HEAD) && \
  inkdiff --links "$base" HEAD --exclude-source tests --exclude-source docs/fixtures.md \
    --fail-on broken-links -f json -o branch-links.json
```

| Exit | Meaning |
| --- | --- |
| 0 | Report written. With a gate enabled, no selected finding was detected. |
| 1 | At least one selected finding. The report is still written. |
| 2 | Usage or input/output error, such as missing objects, invalid Markdown encoding or an existing output file. |

In this mode `--check` and `--fail-on broken-links` both select new failures only. Use `--fail-on retargeted-links` to select surviving links that changed sections, or repeat `--fail-on` to select both groups. Without a gate, even a report with new failures exits 0. To inventory current problems, compare `HEAD HEAD` and inspect **Pre-existing**. That comparison always has zero new failures and zero retargeted links.

```sh
inkdiff --links HEAD^ HEAD --fail-on broken-links --fail-on retargeted-links
```

### Exclude only the sources you name

Repeat `--exclude-source PATH` for a file or directory relative to the repository root. Use forward slashes. Matching is literal, case-sensitive and limited to whole path components. For example, `tests` skips `tests/demo.md` and keeps `tests-extra/demo.md`. There is no glob expansion in Inkdiff. A path may be absent in either revision. Check the echoed paths and excluded document counts to catch a typo.

Each exclusion applies separately to both commits. Excluded files can still be targets, including for links to specific headings. Inkdiff still reads and parses their Markdown. Moving a source across the filter boundary can create a new or fixed finding.

## Interpret the groups

Each broken **occurrence** belongs to one group. Two uses of one reference count twice. An unused definition contributes nothing.

| Group | Location shown | Meaning |
| --- | --- | --- |
| `new` | Head | An unmatched failure, including a previously working link whose target disappeared |
| `existing` | Head | A corresponding failure already occurred in the base |
| `fixed` | Base | The failure disappeared, possibly because the link or its source was removed |

The match key consists of the source path, link or image kind, resolved target path and decoded fragment. Labels, line numbers, queries and the failure reason do not participate. Thus adding a paragraph above a broken link keeps it in **Existing**. Creating the missing target file while its requested anchor is still absent also leaves the link broken. Changing a typo to a different broken destination can produce one fixed and one new entry.

Repeated matches pair in document order. Adding a duplicate can make the last occurrence look new. Inkdiff follows [Git's source rename detection](git.md#understand-the-file-list) and adjusts self-links to a renamed source. A change to the directory of a relative link can change its resolved target. A heavy rewrite may prevent Git from pairing the old and new source paths.

The separate `retargeted` group contains links that resolved successfully in both trees. These have stricter [matching rules](retargeted.md#when-inkdiff-suggests-a-fix). Each reported line points to the use in the head commit. In 0.5, a unique unchanged inline link surrounded by edited prose can produce a **Review only** finding. The `retargeted-links` gate includes these findings. Patch output excludes them. See the [prose edit study](../experiments/links/prose.md) for examples and limitations.

## What the checker can resolve

| Reason | Check |
| --- | --- |
| `missing-file` | The path must name a regular tracked file or a tree directory. A trailing slash requires a directory. Symlinks and submodules are out of scope and cannot satisfy the check. |
| `missing-anchor` | The file exists and is Markdown, but the requested fragment has no matching heading or explicit anchor. |
| `outside-repo` | Resolving parent directories would climb above the repository root. |
| `retargeted-anchor` | The generated anchor still exists. Its previous heading path now has a different anchor in the same file. |

### Paths and URLs

Inkdiff uses the [GitHub convention for relative paths](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#relative-links). Paths start in the source file's directory. A leading `/` starts at the repository root. A fragment alone points to the source document. There is no implicit extension, index file or generated route. The checker accepts tracked directories and files such as images, PDFs and source code. It checks fragments only on Markdown files.

Inkdiff separates the fragment and drops the query for lookup before decoding UTF-8 percent escapes once. For example, `../Guide%20%231.md?raw=1#caf%C3%A9` looks for a file named `Guide #1.md` and an anchor named `café`. A plus sign stays a plus sign. File names and fragments match exactly, including case.

Schemes such as `https:`, `mailto:`, `data:` and `file:`, and protocol-relative destinations beginning with `//`, are skipped. No URL is fetched. Check accidental punctuation carefully. In `[site](<(https://example.org)>)`, the extra parentheses are part of the [Markdown destination](https://spec.commonmark.org/0.31.2/#link-destination). The opening parenthesis prevents a [scheme match](https://www.rfc-editor.org/rfc/rfc3986#section-4.1). This can produce a missing-file warning. Write `[site](https://example.org)` for the external link.

### Link syntax and anchors

- The scanner recognizes inline Markdown links and images, balanced parentheses, escaped punctuation, angle-bracket destinations and optional titles. A destination can start on the line immediately following the opening `(`. The reported line is the line of the link's opening bracket.
- Full, collapsed and shortcut [reference links](https://spec.commonmark.org/0.31.2/#reference-link) use the first matching definition, with case folding and normalized whitespace. A definition's destination can appear on the following line. Each use reports its own line. Undefined references are treated as prose.
- Simple single-line [HTML start tags](https://html.spec.whatwg.org/multipage/syntax.html#attributes-2) can contribute `a href`, `img src`, `id` and `a name`. Quoted and plain attribute values work. The first occurrence of an attribute wins. Markdown inside a recognized attribute is skipped.
- ATX and Setext headings receive approximate [GitHub section IDs](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#section-links). The checker lowercases text, preserves letters, marks, numbers, hyphens and underscores, and turns each space into a hyphen. It drops common formatting and link destinations. Repeated headings get the next free suffix, such as `setup-1` and `setup-2`. Simple trailing [attribute lists](https://python-markdown.github.io/extensions/attr_list/#block-level) such as `{#stable}` and `{: #stable }` override the generated ID.
- Fences, lines indented by four spaces or a tab, matched backtick spans, HTML comments and simple `pre`, `code`, `script` and `style` regions are skipped when scanning links.

This is a source check. Complex nesting, wrapped labels, multiline HTML, malformed markup, code in lists, front matter and custom slug rules can yield false alarms or missed links. Includes, templates, generated sections and site redirects require separate verification in the published site. A heading can retain the same ID while changing meaning. A passing check says nothing about external availability or whether a link conveys the right information.

## Python and JSON

```python
from inkdiff import compare_links

report = compare_links(".", "HEAD^", "HEAD", exclude_sources=["tests"])
for row in report["new"]:
    print(row["source"], row["line"], row["reason"], row["destination"])
for row in report["retargeted"]:
    print(row["source"], row["line"], row["before"]["path"], row["after"]["path"],
          row["suggested_destination"], row["patchable"], row["patch_reason"])
```

The Python return value is the JSON report. The top level contains `kind` equal to `"links"`, `schema_version` equal to `1`, full commit IDs in `before_commit` and `after_commit`, and the normalized `exclude_sources` list. The Boolean `changed` is true exactly when `new` is nonempty.

- `summary` contains `before_files` and `after_files` for audited Markdown sources, `before_excluded` and `after_excluded` for skipped sources, and `before_links` and `after_links` for local occurrences checked. `new`, `existing`, `fixed` and `retargeted` give the lengths of the corresponding top-level arrays. Reports before 0.4 omit both `retargeted` fields.
- Each array contains rows ordered by source path and source line. The one-based `line` points to the use. The `source` and `target` paths are repository-relative. An outside target retains leading `..` components. The `destination` preserves percent encoding and query text after Markdown or HTML unescaping. `fragment` is decoded without the leading hash, or an empty string. `kind` is `link` or `image`. The `reason` values are listed above.
- Each [retargeted row](retargeted.md#read-the-json) adds `before`, `after`, `suggested_fragment`, `suggested_destination`, `suggested_line`, `destination_column` and `confidence`. Since 0.5, `source_match`, `patchable` and `patch_reason` describe the evidence and patch decision. A report with only retargeted links has `changed: false`. Read `summary.retargeted` to check for these findings.

For example, this finding comes from the [field station report](link-review.md).

```json
{
  "source": "README.md",
  "line": 7,
  "kind": "link",
  "destination": "guide/equipment.md#camera-loans",
  "target": "guide/equipment.md",
  "fragment": "camera-loans",
  "reason": "missing-anchor"
}
```

## Repository requirements

Use a trusted local Git checkout. Inkdiff reads [recursive tree listings](https://git-scm.com/docs/git-ls-tree) from the root and batches distinct Markdown blobs by object ID. It leaves staged and unstaged files alone. Markdown file names and contents must be UTF-8. Regular files ending in `.md`, `.markdown`, `.mdown`, `.mkd` and `.mdx` are scanned, ignoring suffix case. MDX receives no JSX evaluation. Keep both complete trees and their Markdown blobs available locally. Large comparisons can consume substantial memory.

Treat reports as potentially sensitive. They can contain deleted paths, headings, destinations and query parameters from either revision. Patches include nearby source lines. Escape those values in custom viewers and keep them separate from commands and filesystem operations.
