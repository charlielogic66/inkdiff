"""Compare committed Markdown without a checkout or a path-based blob lookup."""

from __future__ import annotations

from collections import Counter
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess

from .compare import compare

TAGS = ("structure", "numbers", "links", "code", "policy")
STATUSES = ("added", "deleted", "renamed", "modified")
_SUFFIXES = (b".md", b".markdown", b".mdown", b".mkd", b".mdx")
_OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def _git(repo, *args, data=b""):
    # A caller may be running inside another checkout's hook. Never let its
    # exported repository variables redirect --repo. For partial clones, fail
    # on missing local objects instead of prompting or fetching over a network.
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env.pop(key, None)
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    try:
        proc = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(repo), *args],
            input=data, capture_output=True, env=env, check=False,
        )
    except FileNotFoundError as exc:
        raise ValueError("Git is required for --git and --links. Install Git and check your PATH.") from exc
    if proc.returncode:
        why = proc.stderr.decode("utf-8", "replace").strip()
        raise ValueError(why or f"Git {args[0]} failed with status {proc.returncode}")
    return proc.stdout


def _resolve(repo, revision):
    if not revision or revision.startswith("-"):
        raise ValueError(f"Invalid Git revision {revision!r}")
    result = _git(repo, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
    oid = result.strip()
    if not _OID.fullmatch(oid):
        raise ValueError(f"Expected one commit for {revision!r}")
    return oid.decode("ascii")


def _side(mode, name, oid):
    # Only regular file blobs (including executable files). Never follow
    # symlinks or traverse a submodule. Check each side of a rename separately.
    if mode not in (b"100644", b"100755") or not name.lower().endswith(_SUFFIXES):
        return None, None
    if not _OID.fullmatch(oid):
        raise ValueError("Invalid Git blob identifier")
    try:
        return name.decode("utf-8"), oid
    except UnicodeDecodeError as exc:
        raise ValueError(f"Non-UTF-8 Markdown path {name!r}") from exc


def _changes(raw):
    # The -z protocol separates paths with NUL even for embedded newlines and
    # tabs. Never use a path as an argument, revision expression or output name.
    fields = iter(raw.split(b"\0"))
    for meta in fields:
        if not meta:
            break
        old_mode, new_mode, old_id, new_id, action = meta[1:].split()
        source = next(fields)
        dest = next(fields) if action.startswith(b"R") else source
        before, a = _side(old_mode, source, old_id)
        after, b = _side(new_mode, dest, new_id)
        if before is None and after is None:
            continue
        if before is None:
            status = "added"
        elif after is None:
            status = "deleted"
        elif before != after:
            status = "renamed"
        else:
            status = "modified"
        yield status, before, after, a, b


def _blobs(repo, names, *, keep_bom=False):
    """Read distinct blobs in one subprocess, respecting the byte-count framing."""
    if not names:
        return {}
    payload = b"".join(oid + b"\n" for oid in names)
    stream = BytesIO(_git(repo, "cat-file", "--batch", data=payload))
    texts = {}
    for oid, name in names.items():
        header = stream.readline().split()
        if len(header) != 3 or header[:2] != [oid, b"blob"]:
            raise ValueError(f"Missing local Git blob for {name!r}")
        size = int(header[2])
        body = stream.read(size)
        if len(body) != size or stream.read(1) != b"\n":
            raise ValueError(f"Incomplete Git blob for {name!r}")
        try:
            texts[oid] = body.decode("utf-8" if keep_bom else "utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"{name!r} is not UTF-8 (byte {exc.start})") from exc
    return texts


def _diff(repo, before, after):
    raw = _git(
        repo, "diff-tree", "-r", "--no-commit-id", "--no-abbrev", "--raw", "-z",
        "--no-ext-diff", "--no-textconv", "--no-color", "--ignore-submodules=all",
        "-M50%", "-l400", before, after, "--",
    )
    return sorted(_changes(raw), key=lambda item: item[2] or item[1])


def compare_git(repo: str | Path, base: str, head: str) -> dict:
    """Compare two local Git commits. Paths are relative to the repository root."""
    before, after = _resolve(repo, base), _resolve(repo, head)
    changes = _diff(repo, before, after)
    names = {}
    for _, old, new, a, b in changes:
        if a:
            names[a] = old
        if b:
            names[b] = new
    texts = _blobs(repo, names)
    files, statuses, tags = [], Counter(), Counter()
    editorial = sections = blocks = 0
    for status, old, new, a, b in changes:
        review = compare(
            texts.get(a, ""), texts.get(b, ""),
            before_label=old or "(absent)", after_label=new or "(absent)",
        )
        statuses[status] += 1
        editorial += review["changed"]
        sections += review["summary"]["sections"]
        blocks += review["summary"]["blocks"]
        tags.update(review["summary"]["tags"])
        files.append(dict(status=status, before_path=old, after_path=new, report=review))
    return {
        "kind": "git",
        "schema_version": 1,
        "before_commit": before,
        "after_commit": after,
        "changed": bool(editorial or len(files) > statuses["modified"]),
        "summary": {
            "files": len(files),
            "editorial_files": editorial,
            "statuses": {key: statuses[key] for key in STATUSES},
            "sections": sections,
            "blocks": blocks,
            "tags": {key: tags[key] for key in TAGS},
        },
        "files": files,
    }
