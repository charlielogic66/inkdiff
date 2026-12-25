# When a working link opens the wrong section

A README links to the macOS instructions with `[Set up on macOS](guide.md#setup-1)`. The guide has a **Setup** heading for each operating system. Adding Windows at the top changes the generated IDs for Linux and macOS.

| Fragment | Base section | Head section |
| --- | --- | --- |
| `#setup` | Linux / Setup | Windows / Setup |
| `#setup-1` | macOS / Setup | Linux / Setup |
| `#setup-2` | — | macOS / Setup |

The README stayed the same. Its link still opens, but a Mac user now lands on Linux instructions.

## Try it with two temporary commits

Run from the Inkdiff checkout with Python and Git. The [example script](../scripts/demo_links.py) builds a temporary repository and runs the regular command. Choose a new file name for the HTML report.

```sh
python3 scripts/demo_links.py --retargeted -f text
python3 scripts/demo_links.py --retargeted -f html -o retargeted.html
python3 scripts/demo_links.py --retargeted -f patch
```

The text report includes one finding.

```text
Broken links  0 new  ·  0 existing  ·  0 fixed
Retargeted links  1

Retargeted
README.md:1  retargeted-anchor  link → guide.md#setup-1
    Base  macOS / Setup  ·  L9
    Head  Linux / Setup  ·  L9
    Suggested  guide.md#setup-2  ·  L15  ·  high confidence
```

In the offline HTML report, choose **Retargeted** and search for `macOS`. Check the original and current headings, then look at line 15 of the revised guide. The patch changes only the fragment.

```diff
--- a/README.md
+++ b/README.md
@@ -1 +1 @@
-[Set up on macOS](guide.md#setup-1)
+[Set up on macOS](guide.md#setup-2)
```

## Review a branch

From your own repository, compare the head with the local merge base. Keep the same pair of commits for the report and patch. Inkdiff reads the committed files and leaves the working tree and index alone.

```sh
base=$(git merge-base main HEAD) && \
  inkdiff --links "$base" HEAD -f html -o branch-links.html && \
  inkdiff --links "$base" HEAD -f patch -o anchors.patch
```

Review the changes before applying them. For a nonempty patch, `git apply --check anchors.patch` verifies whether it applies to your checkout. To accept the reviewed changes, run `git apply anchors.patch`. After committing the fix, compare against the same base again.

- The patch covers plain inline destinations such as `[label](path#fragment)` whose exact location is known. It preserves the path and query, percent-encodes the suggested fragment and targets the audited head content.
- Reference links, HTML, wrapped destinations, optional titles, escaped URLs and lines transformed while excluding examples or comments need manual review. Inkdiff also skips ambiguous file names, control characters and CR-only line endings. It reports how many retargeted uses it skipped on standard error. The patch is empty if no edits qualify.
- The patch covers only retargeted links. Check missing files and anchors in the full report. To gate CI on both groups, use `--fail-on broken-links --fail-on retargeted-links`. The existing `--check` gate still selects newly broken links only.

## When Inkdiff suggests a fix

1. The local link appears in the same source file with the same source line text and parsed destination in both commits. Its line number can move. A change in the number of identical uses makes that set ambiguous. Images and newly added links are outside this check.
2. The fragment resolves to a generated heading in the same target file in both commits. The landing section has the same title and slug stem, but a different path of ancestors.
3. The original heading path still exists exactly once in the head, under another generated ID. Inkdiff checks the full title path and requires unique paths even after applying its heading slug rules to each level. It skips empty stems and IDs shadowed by explicit anchors.

**High confidence** describes this exact structural match. A writer could have intended the link to follow the first section in a list. Check the surrounding prose. A change of meaning inside a stationary section, a renamed parent or a deleted branch can go undetected. If the fragment disappears, the ordinary [missing-anchor check](links.md#what-the-checker-can-resolve) applies.

## Read the JSON

Run `python3 scripts/demo_links.py --retargeted -f json`. The `retargeted` array holds this row alongside the separate groups for broken links.

```json
{
  "source": "README.md",
  "line": 1,
  "kind": "link",
  "destination": "guide.md#setup-1",
  "target": "guide.md",
  "fragment": "setup-1",
  "reason": "retargeted-anchor",
  "confidence": "high",
  "suggested_destination": "guide.md#setup-2",
  "destination_column": 19,
  "before": {"path": ["macOS", "Setup"], "line": 9},
  "after": {"path": ["Linux", "Setup"], "line": 9},
  "suggested_fragment": "setup-2",
  "suggested_line": 15
}
```

`before` and `after` describe the headings reached by the original fragment in each revision. `suggested_line` is the heading line in the head that restores the original path. `destination_column` is the one-based character position of a verified inline destination in the source line, excluding any UTF-8 BOM. It is `null` for other uses. See the [full link report contract](links.md#python-and-json) for common fields and counts.
