# Can Inkdiff follow a link through a prose edit?

Inkdiff 0.5 flagged **66 of 72** displaced links that 0.4 missed when we edited the sentence around each link. Every new suggestion pointed to the expected section. Inkdiff left all 66 for human review, and applying the generated patches changed none of the selected lines.

The six misses had something in common. Each complete Markdown link appeared twice in its referring file. Once the line changed, the checker could no longer pair the link with a unique occurrence in both versions.

## What changed?

Consider a link to a guide with a heading called **Setup**. An author adds another **Setup** earlier in the guide, under a different parent heading. The old destination still works but now lands in the new section. Meanwhile, an editor adds a sentence to the referring line.

```diff
-See [Setup](guide.md#setup).
+See [Setup](guide.md#setup). More details.
```

In this example, the original section now has the fragment `#setup-1`. Version 0.4 required the referring line to match exactly. Version 0.5 can also pair a unique, unchanged inline link on an edited line. An editor may have intended to point to the new section, so the [suggestion needs review](../../docs/retargeted.md#when-inkdiff-suggests-a-fix).

## Replay on existing documentation

We reused the [same 72 links](retarget.md#what-changed-in-the-target-files) from 37 referring documents across MkDocs, uv and mdBook. Each trial inserts earlier copies of linked headings under a new parent. The source conditions below run separately on the same links. They share 52 original target sections.

| Source condition | 0.4 detected | 0.5 detected | 0.5 exact suggestions | 0.5 lines changed by patch |
| --- | ---: | ---: | ---: | ---: |
| Original line unchanged | 72/72 | 72/72 | 72/72 | 72/72 |
| Append a sentence, as in the original study | 0/72 | 66/72 | 66/72 | 0/72 |
| Insert two words immediately before the link | 0/72 | 66/72 | 66/72 | 0/72 |

Both prose edits recovered **4/6** links in MkDocs, **60/64** in uv and **2/2** in mdBook. The script counts exact copies of each sampled Markdown link in the source text independently of the checker. Every recovered link occurred once. The checker classified each as `unique-inline` with `review` confidence and excluded it from patches for `edited-context`.

The [runner](prose.py) requires the correct source file, line, target path and fragment. It checks both destinations and all three heading line numbers against the known edits. To check patch behavior separately, it applies each nonempty patch to a disposable Git index and compares the actual selected lines to the expected text. Other occurrences in the same repository can still qualify for patching.

## When should the checker stay quiet?

We tested four controls for each link. The same heading displacement occurred in each comparison.

| Control | What it tests | 0.4 alerts | 0.5 alerts |
| --- | --- | ---: | ---: |
| Edit only the label | A writer may have changed the intended section | 0/72 | 0/72 |
| Add a query to the destination | The URL changed even though the local path and fragment match | 0/72 | 0/72 |
| Repeat the link on the revised line | Two possible occurrences in the head | 0/72 | 0/72 |
| Repeat the link in the base, then append a sentence to the single use in the head | Two possible occurrences in the base | 0/72 | 0/72 |

Each count records whether any retargeting alert matched that selected source line, target and fragment. The 288 controls test the checker's matching rules. Some ambiguous links still lead to the wrong section.

The original misses informed this change. The second prose edit changes the link's column but reuses the same examples. Across the [six unmodified release comparisons](README.md#what-the-warnings-mean), both checkers reported zero retargeted links among 7,153 local link occurrences. These observations cannot establish precision or recall on naturally occurring edits.

## Reproduce the results

Run the [bare-repository download step](README.md#reproduce-both-runs) first. Continue in the same shell with an Inkdiff checkout containing both checker commits and the original sampler. The following commands replay the same script offline against each version and compare the results byte for byte.

```sh
replay_prose() {
  label=$1
  checker=$2
  dest="$work/$label"
  mkdir "$dest"
  git archive 1ed921a616c10891a8234e1541ec28fe8a3f0363 experiments | tar -x -C "$dest"
  git archive "$checker" inkdiff | tar -x -C "$dest"
  cp experiments/links/prose.py "$dest/experiments/links/"
  (cd "$dest" && python3 -B -m experiments.links.prose \
    --mkdocs "$work/mkdocs" --uv "$work/uv" --mdbook "$work/mdbook") > "$work/$label.json"
  cmp "$work/$label.json" "experiments/links/$label.json"
}
replay_prose prose-before f0f8cfbdf5b6d056cbd5206ec84ecc5fd9dcb8c8
replay_prose prose b7650456562d22c2d19969354a08d0f965812c8b
python3 -B -m unittest experiments.links.test_prose
```

The [0.4 replay](prose-before.json), [0.5 replay](prose.json) and [original study](retarget.json) retain per-project counts and release identifiers.
