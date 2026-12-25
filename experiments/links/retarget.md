# When a working link jumps to the wrong section

This study measured Inkdiff 0.4. The [follow-up comparison](prose.md) retests the missed cases in 0.5.

The [release study](README.md#what-the-warnings-mean) found **zero retargeted links** in six comparisons of MkDocs, uv and mdBook. Those scans checked 7,153 local link occurrences at the head revisions, including many without a heading fragment. No real warning was available to evaluate, and the result cannot establish how often this problem occurs.

We then made known changes to the three final snapshots. **Inkdiff detected all 72 selected links** when an earlier heading took their original anchor. **It detected none of the 72** when we also added a sentence to each referring line. The label and URL stayed identical. Version 0.4 required the entire referring line to match.

## What changed in the target files?

The [experiment](retarget.py) reuses the [72 simple cross-document heading links](README.md#how-we-sampled-and-scored-links) selected independently of the link checker. They come from 37 referring files and point to 52 sections across 24 files. We grouped them into six batches so no file being edited was also a selected referring file.

For each batch we inserted a new top-level section with copies of the chosen subheadings before the first original top-level heading. Each copied heading took the original fragment. The original heading remained at its former place in the outline and gained the suffix `-1`. This produces a working link to the wrong section, so the broken-link check alone raised no new warning.

| Project | Selected links | Distinct sections | Detected | Exact suggestions | Correct after patch |
| --- | ---: | ---: | ---: | ---: | ---: |
| MkDocs | 6 | 5 | 6 | 6 | 6 |
| uv | 64 | 45 | 64 | 64 | 64 |
| mdBook | 2 | 2 | 2 | 2 | 2 |
| **Total** | **72** | **52** | **72** | **72** | **72** |

We matched the source file, source line, target and fragment. For each suggestion we also checked the original heading line, the line now receiving the link, the new line of the original heading, and the exact outgoing and replacement destinations. After applying each patch, we read the corresponding line from the resulting Git tree and checked for the expected link.

Two other controls produced no warning on any selected link. Inserting unrelated headings preserved the original targets. Duplicating the title under the same parent created two indistinguishable heading paths. Inkdiff withheld suggestions for those ambiguous paths.

## What did the patches leave for review?

Other links elsewhere in the repositories pointed at the same sections. Across the six temporary comparisons, Inkdiff reported **164 occurrences**, including the selected links. A link can recur across batches. We verified the original, displaced and replacement heading positions and the suggested fragment for all 164 findings.

Git checked and applied the six patches to disposable indexes. Comparing each patched tree with its unmodified release left **53 occurrences** for manual review, exactly the ones without a verified inline destination column. The patches resolved the other 111 without introducing new broken links. The selected inline examples are easier to patch than the full set of uses. They also share targets, and 64 of the 72 come from uv. These results describe the chosen edits and sources.

## Reproduce the comparison

Start with the [bare-repository download step](README.md#reproduce-both-runs). Continue in the same shell from a checkout containing [the measured checker](https://github.com/charlielogic66/inkdiff/commit/f0f8cfbdf5b6d056cbd5206ec84ecc5fd9dcb8c8). The command below runs offline using the same input commits. It compares only [aggregate results](retarget.json) and public identifiers. The temporary indexes and objects are separate from the input repositories.

```sh
replay="$work/retarget"
mkdir "$replay"
git archive f0f8cfbdf5b6d056cbd5206ec84ecc5fd9dcb8c8 inkdiff experiments | tar -x -C "$replay"
cp experiments/links/retarget.py "$replay/experiments/links/"
(cd "$replay" && python3 -B -m experiments.links.retarget \
  --mkdocs "$work/mkdocs" --uv "$work/uv" --mdbook "$work/mdbook") > "$work/retarget.json"
cmp "$work/retarget.json" experiments/links/retarget.json
```
