# Which wording changes does Inkdiff catch?

Changing “run the checker before release” to “run the checker after release” reverses the order of two tasks. Neither sentence needs a word like *must* or *never*. The first policy detector missed all **55** such substitutions in our development cases.

The revised detector checks for paired word replacements in the same context. In two other projects it marked **33 of 33** substitutions from the original vocabulary and **20 of 23** from eight additional pairs. Three substitutions still passed without a policy cue. Review the complete diff when a missed instruction would matter.

![Policy cue results for original and additional pairs](coverage.svg)

## How much of an actual release does a policy filter show?

We compared every tracked Markdown change between consecutive **selected** tags of [MkDocs](https://github.com/mkdocs/mkdocs) and [uv](https://github.com/astral-sh/uv). Each row counts files for one interval. “Editorial” means that Inkdiff recorded at least one section or block change. The other columns count files with a given cue. A file can contribute to several columns.

| Release interval | Git files | Editorial | Structure | Code | Links | Numbers | Policy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MkDocs 1.4.3 → 1.5.3 | 14 | 14 | 5 | 11 | 13 | 4 | 1 |
| MkDocs 1.5.3 → 1.6.1 | 15 | 15 | 6 | 12 | 8 | 7 | 1 |
| uv 0.6.0 → 0.7.0 | 49 | 49 | 31 | 42 | 29 | 19 | 9 |
| uv 0.7.0 → 0.8.0 | 54 | 53 | 25 | 41 | 31 | 16 | 10 |
| uv 0.8.0 → 0.9.0 | 53 | 53 | 35 | 39 | 30 | 12 | 5 |
| **File comparisons** | **185** | **184** | **102** | **145** | **111** | **58** | **26** |

The policy filter selected 26 files and 118 of 2,717 changed sections. Sixteen files had editorial changes with **no cue of any kind**. Restricting review to the five cue categories would miss those files. The same path can recur in multiple intervals, so 185 is a count of comparisons.

Both detectors returned the same aggregate counts on these five intervals. We have no human labels of consequential edits for these releases. These counts describe review workload. They cannot establish how many real mistakes a team would catch.

## Controlled edits on the development documents

We used the last snapshot of each project for controlled tests. Across 19 distinct MkDocs and 73 uv Markdown documents under `docs/`, the [sampler](run.py) found 1,040 distinct excerpts after deduplication within each project. It skips fences, joins soft wraps and selects 60–600 character excerpts starting with an ASCII letter. It excludes backticks and angle brackets. Non-link trials also exclude square brackets and slashes. For each test it changes the first eligible occurrence, at most once per excerpt. The same excerpt can support several tests.

| Controlled change | Success criterion | Baseline | Revised |
| --- | --- | ---: | ---: |
| Insert *not* after a modal verb | Policy cue | 286/286 | 286/286 |
| Replace a word with its paired opposite | Policy cue | 0/55 | 55/55 |
| Increment a short integer | Numbers cue | 13/13 | 13/13 |
| Append a suffix to a link destination | Links cue | 294/294 | 294/294 |
| Replace one prose space with a newline | No editorial change | 648/648 | 648/648 |

Each trial had a paired control that added a neutral prefix to the same excerpt. No control triggered its target cue. All 648 controls for the wrap exercise remained visible as editorial changes. Only 13 excerpts qualified for the integer probe, so its coverage is especially limited.

**The 55 substitution trials informed the implementation.** The original vocabulary was *before/after*, *enable/disable*, *enabled/disabled* and *include/exclude*, in both directions. The revised [text module](../inkdiff/text.py) aligns words in matched prose, checks a small list of opposites and requires an adjacent unchanged word. The 55/55 result measures the regression fix.

## Testing the change on two other projects

The [transfer script](transfer.py) used the same sampling rules on [Poetry 2.1.3](https://github.com/python-poetry/poetry/tree/2.1.3/docs) and [Pydantic v2.11.7](https://github.com/pydantic/pydantic/tree/v2.11.7/docs). These projects were kept out of the development pass. From 101 distinct Markdown documents, 459 excerpts survived the prose filters. We tested one substitution per eligible excerpt per vocabulary.

| Project | Original pairs | Additional pairs | Control cues |
| --- | ---: | ---: | ---: |
| Poetry | 11/11 | 10/11 | 0/66 |
| Pydantic | 22/22 | 10/12 | 0/102 |

The baseline returned no policy cues for these 56 substitutions. Every revised hit identified both the outgoing and incoming word. Each substitution had three controls, deleting the source word alone, appending the counterpart without removing the original, and swapping only inside inline code. The controls test how narrowly the detector applies a cue. They do not measure precision on naturally occurring edits.

The additional pairs were *increase/decrease*, *start/stop*, *open/close*, *accept/reject*, *add/remove*, *hide/show*, *allow/deny* and *save/discard*. Several of these are already in the revised detector's vocabulary. The experiment tests coverage of a separately specified list in new documents. It provides no evidence that the detector can infer an arbitrary antonym, understand a clause or identify a change of meaning in another language.

Results are descriptive for the specified snapshots and edits. The unit is an excerpt mutation, multiple mutations can share a paragraph, and paragraphs share documents. Treating them as independent random samples would exaggerate the evidence.

## Reproduce the results

Use Python 3.10 or newer, Git and a shell with `tar`. Run from a full Inkdiff checkout containing [the baseline commit](https://github.com/charlielogic66/inkdiff/commit/60e0cfcf32a0a4defd7cfe56e4377af9f733ccd2). The download step below fetches the selected public tags into a new temporary directory. The study itself reads local blobs without checking out or executing any project files. It writes aggregate counts and public identifiers only.

```sh
set -eu
work=$(mktemp -d)

fetch_study_tags() {
  directory="$1"
  repository="$2"
  shift 2
  git init --quiet --bare "$work/$directory"
  git -C "$work/$directory" fetch --depth=1 "https://github.com/$repository.git" "$@"
}

fetch_study_tags mkdocs mkdocs/mkdocs tag 1.4.3 tag 1.5.3 tag 1.6.1
fetch_study_tags uv astral-sh/uv tag 0.6.0 tag 0.7.0 tag 0.8.0 tag 0.9.0
fetch_study_tags poetry python-poetry/poetry tag 2.1.3
fetch_study_tags pydantic pydantic/pydantic tag v2.11.7
```

Each study resolves pinned commit IDs. The old comparator runs in an isolated source directory with the same transfer driver. Use the same shell for this step.

```sh
mkdir "$work/old"
git archive 60e0cfcf32a0a4defd7cfe56e4377af9f733ccd2 inkdiff experiments | tar -x -C "$work/old"
cp experiments/transfer.py "$work/old/experiments/"

run_study() {
  python3 -B -m experiments.run --mkdocs "$work/mkdocs" --uv "$work/uv" > "$work/$1.json"
  python3 -B -m experiments.transfer --poetry "$work/poetry" --pydantic "$work/pydantic" > "$work/$2.json"
}

(cd "$work/old" && run_study baseline transfer-before)
run_study revised transfer-after
for name in baseline revised transfer-before transfer-after
do
  cmp "$work/$name.json" "experiments/$name.json"
done
python3 -B -m experiments.figure > "$work/coverage.svg"
cmp "$work/coverage.svg" experiments/coverage.svg
python3 -B -m unittest experiments.test_run
```

Check the [baseline](baseline.json), [revision](revised.json), [transfer baseline](transfer-before.json) and [transfer revision](transfer-after.json) for per-project denominators and hashes. The original documents stay in their respective upstream repositories.
