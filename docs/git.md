# Reviewing Git documentation changes

## Choose the revisions

Run the command from your project directory. Supply two revisions in order. Both must resolve to local commits, including when using annotated tags. The comparison covers the two complete trees and includes documentation outside your current subdirectory. It leaves staged and unstaged edits alone.

```sh
inkdiff --git HEAD~1 HEAD --summary
inkdiff --git v1.0.0 v1.1.0 -f html -o release-review.html
inkdiff --git HEAD^ HEAD --repo /path/to/checkout -f json
```

To see only work since the branch split, resolve the common ancestor explicitly.

```sh
base=$(git merge-base main HEAD) && inkdiff --git "$base" HEAD --summary
```

Use a trusted local checkout with Git 2.30 or newer. Both commits, their trees and changed file contents must be available locally. Check your checkout depth if a parent or tag is missing. The command never checks out a revision. It disables lazy network retrieval, replacement objects, external diff drivers and text conversion.

## Understand the file list

Git supplies a recursive list of changed paths, including additions, modifications, deletions and renames. Inkdiff reads regular files ending in `.md`, `.markdown`, `.mdown`, `.mkd` or `.mdx`, ignoring case. MDX uses the same [lightweight Markdown reader](method.md) and JSX has no special interpretation. Symlinks and submodule contents are excluded. Names and document text must be valid UTF-8. A malformed Markdown input aborts the comparison with exit code 2.

Git estimates renames at 50% similarity. Expensive inexact matching is limited by Git's `-l400` setting. Heavy rewrites can appear as a deletion and an addition, and detection can vary with Git version. Moving a Markdown file out of scope appears as a deletion. Moving one into scope appears as an addition. A changed executable bit, line endings or line wrapping can lead to a listed file with no editorial changes.

Inkdiff compares each file independently. A paragraph transferred between separate files appears as a removal and an addition. The tool batches reads by object ID and keeps the complete report and changed documents in memory. Use resource limits around very large comparisons. Reports contain changed text from both revisions, including deletions and file names.

## Read the HTML offline

The [example review](https://github.com/charlielogic66/inkdiff/releases/latest/download/git-review.html) shows a fictional field station manual. Try the following checks.

1. Choose **Policy**. A visitor who previously had permission to bring an observer is now told they must not do so. Check the nearby text before deciding whether the revision is intentional.
2. Choose **All**. Search for `contact.md` to find a path that became `station/desk.md`. The rename is listed even though every sentence stayed the same.
3. Clear the search and select **Only files with editorial changes**. This removes the path-only rename and the reformatted notes. The counts in the header stay fixed.
4. Choose **Split** to see each block side by side. Press **J** or **K** to move between visible files and **/** to focus search. Printing includes only currently visible changes. With scripting disabled, the file index and inline cards remain available.

## Gate a review in CI

Write a report to a fresh path. Expect exit status 1 on a selected finding and 2 on an input or output error. The two checks below are alternatives.

```sh
inkdiff --git HEAD^ HEAD --check -f html -o all-changes.html
inkdiff --git HEAD^ HEAD --fail-on policy --fail-on numbers -f json -o values.json
```

- With no check option, a successful report exits 0.
- `--check` covers editorial changes, additions, deletions and renames. A rewrapped file alone exits 0. Adding an empty Markdown file exits 1.
- `--fail-on` accepts `policy`, `numbers`, `code`, `links`, `structure` and `paths`. Multiple selections match any selected cue. Only `paths` requires Git mode. It detects additions, deletions and renames. `structure` covers structural changes inside documents.
- The report always contains all changes. A cue is a reason for review. A clean result can miss a changed meaning, especially when rewritten paragraphs no longer pair.

## JSON contract

```python
from inkdiff import compare_git

result = compare_git(".", "HEAD^", "HEAD")
for file in result["files"]:
    for section in file["report"]["sections"]:
        if "policy" in section["tags"]:
            heading = section["after"] or section["before"]
            print(file["after_path"] or file["before_path"], heading["line"])
```

The Git envelope contains `kind: "git"`, `schema_version: 1`, the full object IDs `before_commit` and `after_commit`, the Boolean `changed` used by `--check`, a `summary`, and a `files` array sorted by destination path or source path for deletions.

| Summary key | Unit |
| --- | --- |
| `files` | Changed Markdown paths, counting a rename once |
| `editorial_files` | Number of nested reports with `changed` true |
| `statuses` | File counts keyed by `added`, `modified`, `deleted`, `renamed` |
| `sections`, `blocks` | Sums of affected sections and blocks across files |
| `tags` | Section counts per review tag, including zero counts. Categories can overlap. |

Each file includes `before_path`, `after_path`, `status` and `report`. Absent paths are null. Paths are repository-relative. The [nested report](output.md) compares a missing document as an empty string. Escape untrusted path and content strings when building a viewer. Never treat a report path as an output destination without separate validation.
