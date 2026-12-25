# Inkdiff

Catch Markdown links that still open but send readers to the wrong section. Inkdiff compares two Git commits or two drafts. It also finds broken links in untouched files, traces moved paragraphs and flags wording changes such as *may* becoming *must not*.

**[Try the Markdown link inspector](https://charlielogic66.github.io/inkdiff/)** · [Inspect a Git report](https://charlielogic66.github.io/inkdiff/retargeted.html) · [How matching works](docs/retargeted.md) · [Validation](experiments/links/prose.md)

## Try a fix in your browser

A guide has two **Setup** headings. A link to `#setup-1` opens the macOS instructions. Add Windows at the top and the same link opens the Linux section.

1. Open the [inspector](https://charlielogic66.github.io/inkdiff/) and choose **Apply & verify**. The selected link changes to `guide.md#setup-2`.
2. Check **Fix verified**. The old link in **Before** and the corrected link in **After** both lead to **macOS / Setup**.
3. Choose **Undo fix** to restore that occurrence, or **Export .md** to download the complete **Incoming links** draft. The download includes unresolved links and surrounding text.

[![The same fragment moved from macOS to Linux and the original section is now at setup-2](docs/playground.png)](https://charlielogic66.github.io/inkdiff/)

Paste two versions of one Markdown document and the links pointing to it, or open local UTF-8 files. Use simple `#` headings, inline links or one local fragment per line. The browser checks every fragment against those two drafts and ignores file paths. Ambiguous heading paths get no fix. Editing a corrected link yourself clears its undo record. Files stay in your browser, and downloads use UTF-8 with LF line endings.

Choose **Edited prose** to compare two versions of the referring page as well. Try removing the new words around the link. Once the incoming line matches the earlier one, **Review only** changes to **Retargeted** and you can test the fix.

## Review links in Git

The CLI checks repository paths and reference links. Try both cases below from the project directory. The first emits a patch for the unchanged link. In the [edited prose report](https://charlielogic66.github.io/inkdiff/edited-context.html), the writer also changed the text around the link. Inkdiff 0.5 can follow a unique, unchanged inline Markdown link through that edit. It marks the suggestion **Review only** and leaves the line out of the patch.

```sh
python3 scripts/demo_links.py --retargeted -f patch
python3 scripts/demo_links.py --edited-context -f text
```

In a [controlled replay](experiments/links/prose.md) of 72 links from MkDocs, uv and mdBook, 0.5 flagged **66 of 72** displaced links after a sentence was added around each one. Version 0.4 flagged none. The six missed links each occurred twice in the referring file. All 66 suggestions led to the intended heading and required manual review. The [earlier study](experiments/links/retarget.md) found no naturally occurring cases in six release comparisons, so these results describe the selected edits.

## Downloads

**[v0.5.0](https://github.com/charlielogic66/inkdiff/releases/tag/v0.5.0)** · [Python wheel](https://github.com/charlielogic66/inkdiff/releases/download/v0.5.0/inkdiff-0.5.0-py3-none-any.whl) · [Retargeted links](https://github.com/charlielogic66/inkdiff/releases/download/v0.5.0/retargeted.html) · [Edited prose](https://github.com/charlielogic66/inkdiff/releases/download/v0.5.0/edited-context.html) · [Link review](https://github.com/charlielogic66/inkdiff/releases/download/v0.5.0/links.html) · [Git review](https://github.com/charlielogic66/inkdiff/releases/download/v0.5.0/git-review.html) · [Single-document review](https://github.com/charlielogic66/inkdiff/releases/download/v0.5.0/inkdiff.html)

To use the inspector offline, [download the playground and all five reports](https://github.com/charlielogic66/inkdiff/releases/download/v0.5.0/inkdiff-playground.zip), unzip them together and open `index.html`. You can also open each report independently.

In the link review, a field station renamed **Camera loans** to **Camera reservations**. Select `README.md:7`, then **Find this target** to see both pages that still point to the old heading. The [walkthrough](docs/link-review.md) shows how to trace all six new failures.

![The offline link review shows the missing camera-loans heading and the source line that still links to it](docs/links.png)

Python 3.10+ · Standard library at runtime · Git required only for repository comparisons

## Check the links a branch broke

With the [command installed](#install-the-command), run these commands in a local Git checkout. Inkdiff checks both complete commits for missing files, missing Markdown anchors and paths that climb above the repository root. It never fetches URLs.

```sh
inkdiff --links HEAD^ HEAD --summary
inkdiff --links HEAD^ HEAD -f html -o links.html
```

**New** shows failures introduced since the base commit. **Pre-existing** keeps older failures visible even if line numbers changed. **Fixed** shows where failures disappeared, including links removed from the text.

To fail CI only for newly broken links, compare the branch with its merge base and save the report to a fresh path.

```sh
base=$(git merge-base main HEAD) && \
  inkdiff --links "$base" HEAD --check -f json -o branch-links.json
```

`--check` and `--fail-on broken-links` are equivalent in this mode. Use `--exclude-source tests` if test fixtures contain deliberately broken links. Inkdiff still checks links **to** those files. See the [link matching rules and JSON format](docs/links.md) for supported syntax, source filters and exit codes.

To gate on both groups, replace `--check` with `--fail-on broken-links --fail-on retargeted-links`. This also selects review-only findings. Use `-f patch` to inspect eligible edits separately. The [patch guide](docs/retargeted.md#review-a-branch) explains which links qualify and how to verify a patch before applying it.

### Which warnings need a fix?

Across six release comparisons of MkDocs, uv and mdBook, Inkdiff reported **33 new warnings**. Of these, 21 came from test fixtures and seven involved pages assembled during a documentation build. Inspect the built site before editing links to generated sections.

All 33 warnings came from edited files. To test unchanged pages separately, we left the referring pages alone and deliberately broke their targets. Inkdiff caught all 240 sampled links to deleted files and all 72 links to renamed headings. The [study and reproduction steps](experiments/links/README.md) explain the narrow sample and why these counts cannot predict accuracy on a published site.

## Review a branch

Use `--git` to review wording, structure and destination edits in changed Markdown files. Both repository modes read committed files directly. The index and working files can contain unrelated edits.

```sh
inkdiff --git HEAD^ HEAD --summary
inkdiff --git HEAD^ HEAD -f html -o changes.html
```

Open the HTML file locally. Select **Policy** to review changed obligations, exceptions and selected reversals such as *enable* → *disable*. Select **Numbers** to check quantities and deadlines, or search for the original wording across files. The filter counts describe changed sections. The four totals at the top count file statuses.

![Reviewing six changed files and an edited obligation in the Git viewer](docs/preview.png)

To review a topic branch from its common ancestor with `main`, use a merge base. This example exits with status 1 for detected policy or destination edits and writes every finding to JSON. Here `--fail-on links` can flag a URL change even if both destinations work.

```sh
base=$(git merge-base main HEAD) && \
  inkdiff --git "$base" HEAD -f json -o findings.json --fail-on policy --fail-on links
```

See [Git and CI workflows](docs/git.md) for file selection, rename detection, exit codes and the JSON contract.

## What can the policy filter miss?

We tested a simple failure case by changing a single word in existing documentation. An early version detected negation but missed all 55 development substitutions involving words such as *before* and *after*. We used those failures to add a rule for opposite words surrounded by unchanged text.

In new excerpts from Poetry and Pydantic, the revised rule detected all 33 edits using the original word pairs and **20 of 23** involving additional pairs. These counts measure controlled edits. The [study](experiments/README.md) separates those tests from observations of real release changes and explains why a clean filter still needs human review.

![Policy cue coverage for controlled word substitutions](experiments/coverage.svg)

## Try a revision

Run these commands from the project directory. The examples are included.

```sh
python3 -m inkdiff examples/field-guide-v1.md examples/field-guide-v2.md
python3 -m inkdiff examples/field-guide-v1.md examples/field-guide-v2.md -f html -o report.html
```

Open `report.html` in a browser. Choose **Numbers** to see the revised meeting time and the new deadline for returning the keys. Choose **Structure** to follow a paragraph from the photography instructions to the archive section. Switch to **Split** to read the old and new sentences separately.

The terminal report starts with the following counts.

```text
Inkdiff  field-guide-v1.md → field-guide-v2.md
7 sections  ·  10 blocks  ·  2 added  ·  1 removed  ·  5 edited  ·  2 moved
Sections to check   structure 6   numbers 2   links 2   code 1
```

A block can be edited and moved in the same revision. A single heading rename can be worth reviewing even when its block count is zero.

## Install the command

Running from the checkout needs no installation. For an `inkdiff` command available elsewhere, install the local project in a virtual environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
inkdiff --help
```

If you downloaded the v0.5.0 wheel, use `python -m pip install ./inkdiff-0.5.0-py3-none-any.whl` in the virtual environment from the directory containing the file.

## Use it in a review

| Task | Command |
| --- | --- |
| Check newly broken local links | `inkdiff --links HEAD^ HEAD --check` |
| Check broken and retargeted links | `inkdiff --links HEAD^ HEAD --fail-on broken-links --fail-on retargeted-links` |
| Preview eligible anchor changes | `inkdiff --links HEAD^ HEAD -f patch` |
| Inventory current local link failures | `inkdiff --links HEAD HEAD` |
| Summarize Markdown changes in a commit | `inkdiff --git HEAD^ HEAD --summary` |
| Scan the affected sections | `inkdiff old.md new.md --summary` |
| Read the full changes | `inkdiff old.md new.md` |
| Save a browser review | `inkdiff old.md new.md -f html -o review.html` |
| Export structured findings | `inkdiff old.md new.md -f json -o review.json` |
| Return a status for editorial changes | `inkdiff old.md new.md --check` |

The default format is `text`. Use `-f` or `--format` to choose `text`, `json` or `html`. Link checks also support `patch` for suggested anchor changes. Output goes to standard output unless you pass `-o` or `--output`. **Since 0.2, output paths must be new.** Choose a fresh path for each run. Existing files, hard links and symlinks are protected. Text sent to a terminal uses color unless `--no-color` or the `NO_COLOR` environment variable is set. Use `--summary` with text only.

| Exit code | Meaning |
| --- | --- |
| `0` | Report produced. With a check enabled, no selected finding was detected. |
| `1` | `--check` found changes or `--fail-on` matched. The report is still written. |
| `2` | Invalid arguments, unreadable input, invalid UTF-8, or a file output error. |

## What the examples cover

| Original and revision | Review exercise |
| --- | --- |
| [Field guide](examples/field-guide-v1.md) → [revised](examples/field-guide-v2.md) | Audit changed quantities, URLs and a shell command. Trace a moved paragraph, a reordered section and a rename. |
| [Workshop handbook](examples/handbook-v1.md) → [revised](examples/handbook-v2.md) | Review repeated headings in different branches, a duplicate paragraph, inline code and a link definition. |
| [Night notes](examples/reflow-v1.md) → [revised](examples/reflow-v2.md) | Verify a clean comparison after rewrapping prose and changing heading syntax. A long fence contains literal Markdown. |

## In Python

```python
from inkdiff import compare_links

audit = compare_links(".", "HEAD^", "HEAD", exclude_sources=["tests"])
for row in audit["new"]:
    print(row["source"], row["line"], row["reason"], row["destination"])
```

For an editorial comparison, pass both drafts as strings.

```python
from inkdiff import compare

report = compare("# Queue\nWait 12 minutes.", "# Queue\nWait 8 minutes.")
for section in report["sections"]:
    for block in section["blocks"]:
        if "numbers" in block["signals"]:
            print(block["signals"]["numbers"])
# {'removed': ['12'], 'added': ['8']}
```

## Boundaries

Inkdiff compares normalized Markdown source. The reader recognizes conventional headings, paragraphs, simple line-based blocks and fenced code. Matching is heuristic. A large rewrite can appear as a deletion and an addition, and repeated wording can make the original location ambiguous. Reports contain text from both drafts, including deleted material. Share them with the same care as the originals.

The link check covers inline and reference-style Markdown links and images, plus simple single-line HTML links and images. It approximates GitHub heading anchors. Custom slug rules, includes, generated routes and complex markup can cause missed links or false alarms. A working link can still lead to the wrong content.

- [Local link guide](docs/links.md) describes repository scope, anchor rules and the CI gate.
- [Review guide](docs/guide.md) walks through actual findings and the browser controls.
- [Comparison method](docs/method.md) explains matching decisions, supported syntax and known limitations.
- [JSON and Python contract](docs/output.md) defines the versioned result.

## Test locally

```sh
python3 -m unittest discover -v
```

The suite exercises the parser, matching, value extraction, HTML escaping and content policy, terminal rendering, and the command as a subprocess. Git integration tests cover unchanged sources, heading renames, deleted images, repeated failures and source exclusions. They create isolated temporary repositories and are skipped when Git is unavailable.

Rebuild the single-file playground and all five reports in a new directory with Python and Git. The example commits live in temporary repositories. The optional web tests use Node.js. Browser tests also need `playwright-core` and Chromium. Set `CHROME_PATH` to use an existing browser executable.

```sh
python3 scripts/build_site.py dist/site
node --test web/tests/anchor.cjs
INKDIFF_SITE=dist/site node --test web/tests/browser.cjs
```
