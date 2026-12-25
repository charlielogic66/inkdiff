# Find the links that broke when a heading changed

A field station renamed **Camera loans** to **Camera reservations**. The handbook and survey instructions still link to the old heading. Neither source file changed, so a review limited to edited lines would miss both broken links.

[Download the example report](https://github.com/charlielogic66/inkdiff/releases/latest/download/links.html) and open it locally. The example uses two commits from a fictional handbook.

![Inkdiff shows six newly broken links. The selected link starts on line 7 of README.md and points to the missing camera-loans anchor.](links.png)

## Trace one failure to both sources

1. Start with **New**. Select `README.md:7`. The file `guide/equipment.md` exists. The highlight marks the missing fragment `#camera-loans`.
2. Select **Find this target**. Inkdiff searches all findings for `guide/equipment.md#camera-loans`. Choose the second result, `guide/survey.md:9`. The link there starts with `equipment.md` because the source is already in `guide/`. Both links resolve to the same target.
3. In this example, both sources need the fragment `#camera-reservations` if the new heading stays. The [example changes](../scripts/demo_links.py) establish which heading replaced the original. On your branch, check the target commit before editing. The viewer offers checks and leaves the files untouched.
4. Clear the search, return to **New** and choose **Missing file**. Two links point to `station/contact.md`, which moved to `station/desk.md`. The third is an image at `guide/access.md:6`. Its target, `maps/boardwalk.svg`, was never added.
5. Switch to **Outside repository**. The link in `guide/safety.md` climbs two directories from `guide/`. Check both the parent directories and the intended file before changing the path.

## Read the totals

The head commit contains 19 local links across seven Markdown files. Each broken occurrence counts once, even when two links share a target.

| Filter | Example | Where to look |
| --- | --- | --- |
| New | 6 | The head commit has two missing anchors, three missing files and one path outside the repository. |
| Retargeted | 0 | No surviving links switched sections in this example. [See a case where one did](retargeted.md). |
| Pre-existing | 1 | The link to `station/warden.md` was already broken. The line number refers to the head commit. |
| Fixed | 2 | The base commit lacked the species list and photo archive. In general, a finding can also disappear if someone removes the link. The viewer shows the original line in the base commit. |
| All | 9 | All groups together, including the two historical findings. |

The viewer starts with the first nonempty group. Status, reason and search filters work together. The totals stay fixed. The counter beside the arrows shows your position among matches.

- Press **/** to search for a source, line number, link destination or resolved target. **Find this target** resets the status and reason filters and fills in the search field.
- Use **J** and **K** or the arrow buttons to move between matches. On a narrow screen the list sits below the selected finding.
- **Print report** prints every matching finding. With JavaScript disabled you can read and print the complete report.
- The HTML includes file paths and destinations from both commits. It displays destinations as text and never opens them.

## Reproduce the report

From the Inkdiff checkout with Python and Git available, choose a fresh output path.

```sh
python3 scripts/demo_links.py -o links.html
```

The script creates the two commits in a temporary repository, runs the regular CLI and removes the repository. For a report on your own branch, run the installed command in that checkout.

```sh
inkdiff --links HEAD^ HEAD -f html -o branch-links.html
```

See [the command, scope and JSON schema](links.md) for supported Markdown syntax, limits and CI exit codes.
