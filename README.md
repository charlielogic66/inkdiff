# Inkdiff

Review Markdown changes across a Git branch or between two drafts. Find the sentence where *may* became *must not*, trace a moved paragraph, and see when a link changed behind an unchanged label.

[Download the Git review](https://github.com/charlielogic66/inkdiff/releases/latest/download/git-review.html) · [Single-document review](https://github.com/charlielogic66/inkdiff/releases/latest/download/inkdiff.html) · [Python wheel](https://github.com/charlielogic66/inkdiff/releases/latest)

![Reviewing six changed files and an edited obligation in the Git viewer](docs/preview.png)

Python 3.10+ · Standard library at runtime · Git required only for repository comparisons

## Review a branch

Inside a local checkout with the [command installed](#install-the-command), compare the latest commit with its parent. This reads committed blobs directly. The index and working files can contain unrelated edits.

```sh
inkdiff --git HEAD^ HEAD --summary
inkdiff --git HEAD^ HEAD -f html -o changes.html
```

Open the HTML file locally. Select **Policy** to review changed obligations, exceptions and selected reversals such as *enable* → *disable*. Select **Numbers** to check quantities and deadlines, or search for the original wording across files. The filter counts describe changed sections. The four totals at the top count file statuses.

To review a topic branch from its common ancestor with `main`, use a merge base. This example exits with status 1 only for detected policy or link changes and writes every finding to JSON.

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

## Use it in a review

| Task | Command |
| --- | --- |
| Scan the affected sections | `inkdiff old.md new.md --summary` |
| Read the full changes | `inkdiff old.md new.md` |
| Save a browser review | `inkdiff old.md new.md -f html -o review.html` |
| Export structured findings | `inkdiff old.md new.md -f json -o review.json` |
| Return a status for editorial changes | `inkdiff old.md new.md --check` |

The default format is `text`. Use `-f` or `--format` to choose `text`, `json`, or `html`. Output goes to standard output unless you pass `-o` or `--output`. **Since 0.2, output paths must be new.** Choose a fresh path for each run. Existing files, hard links and symlinks are protected. Text sent to a terminal uses color unless `--no-color` or the `NO_COLOR` environment variable is set. Use `--summary` with text only.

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

- [Review guide](docs/guide.md) walks through actual findings and the browser controls.
- [Comparison method](docs/method.md) explains matching decisions, supported syntax and known limitations.
- [JSON and Python contract](docs/output.md) defines the versioned result.

## Test locally

```sh
python3 -m unittest discover -v
```

The suite exercises the parser, matching, value extraction, HTML escaping and content policy, terminal rendering, and the command as a subprocess. Git integration tests create isolated temporary repositories and are skipped when Git is unavailable.
