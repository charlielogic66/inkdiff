# Inkdiff

Review a Markdown revision by section. Find the changed meeting time, the link that now points somewhere else, and the paragraph that moved intact to the appendix.

[Download the example HTML report](https://github.com/charlielogic66/inkdiff/releases/latest/download/inkdiff.html) · [Get the Python wheel](https://github.com/charlielogic66/inkdiff/releases/latest)

![Reviewing changes in the field guide](docs/preview.png)

Inkdiff reads two local UTF-8 files. It groups changes under their headings, ignores soft line wrapping, and shows source line numbers for both drafts. Use the terminal for a quick pass, save a standalone HTML review, or read the same findings as JSON.

**Python 3.10+ · Standard library at runtime · No network access**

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

The default format is `text`. Use `-f` or `--format` to choose `text`, `json`, or `html`. Output goes to standard output unless you pass `-o` or `--output`. An existing output file is replaced. Both input paths and aliases of them are protected. Text sent to a terminal uses color unless `--no-color` or the `NO_COLOR` environment variable is set. Use `--summary` with text only.

| Exit code | Meaning |
| --- | --- |
| `0` | Report produced. With `--check`, the two drafts agree under Inkdiff’s comparison rules. |
| `1` | `--check` found changes. The report is still written. |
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

The suite exercises the parser, matching, value extraction, HTML escaping and content policy, terminal rendering, and the command as a subprocess. It uses only the Python standard library.
