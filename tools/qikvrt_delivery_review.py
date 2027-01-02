#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The delivery review format is wired into the repository, not remembered by a session.

Owner, 2 January 2027, 15:47 CET: which format applies is answered by the repository itself.
policy/DELIVERY_REVIEW_FORMAT_V1.json is the one source; this tool applies it.

    python3 -B tools/qikvrt_delivery_review.py check                  every marked review keeps the format
    python3 -B tools/qikvrt_delivery_review.py check --worktree       the same before the commit
    python3 -B tools/qikvrt_delivery_review.py artifacts --base SHA   the artifact table of the working tree against SHA
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
POLICY = pathlib.Path("policy/DELIVERY_REVIEW_FORMAT_V1.json")
GENERATED = ("REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt")
ROW = re.compile(r"^\| `([^`]+)` \| (neu|geändert) \| (\d+) \| `([0-9a-f]{64})` \|$")


def policy(root: pathlib.Path = ROOT) -> dict:
    return json.loads((root / POLICY).read_text(encoding="utf-8"))


def reviews(root: pathlib.Path = ROOT) -> list[pathlib.Path]:
    marker = policy(root)["marker"]
    return [path for path in sorted((root / "docs").glob("QIKVRT_*DELIVERY_REVIEW*.md"))
            if marker in path.read_text(encoding="utf-8")]


def problems(text: str, rules: dict) -> list[str]:
    found = []
    if rules["definition_of_done"] not in text:
        found.append("definition of done missing: " + rules["definition_of_done"])
    headings = [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]
    position = -1
    for section in rules["sections_in_order"]:
        index = next((i for i, heading in enumerate(headings) if heading.startswith(section) and i > position), None)
        if index is None:
            found.append(f"section missing or out of order: {section}")
        else:
            position = index
    body = text.split("\n## Artefakte", 1)[1] if "\n## Artefakte" in text else ""
    rows = [ROW.match(line) for line in body.splitlines() if line.startswith("| `")]
    if not rows:
        found.append("no artifact listed")
    if any(row is None for row in rows):
        found.append("artifact row not of the form | `path` | neu/geändert | bytes | `sha256` |")
    paths = [row.group(1) for row in rows if row]
    if len(paths) != len(set(paths)):
        found.append("artifact listed twice")
    return found


def _git(root: pathlib.Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *arguments], cwd=root, capture_output=True)


def listed_artifacts(text: str) -> dict[str, tuple[int, str]]:
    body = text.split("\n## Artefakte", 1)[1] if "\n## Artefakte" in text else ""
    rows = [ROW.match(line) for line in body.splitlines()]
    return {row.group(1): (int(row.group(3)), row.group(4)) for row in rows if row}


def delivery_problems(path: pathlib.Path, root: pathlib.Path = ROOT, worktree: bool = False) -> tuple[list[str], list[str]]:
    """Does the table state the delivery? Returns (problems, what could not be checked here).

    Found by an independent review of pull request 1124 on 2 January 2027: a table that only looks right
    was accepted with one artifact removed, with a false size and with a hash of 64 zeros. Therefore:
    every listed file is compared byte for byte, and the list is compared with what the pass changed.

    The pass is the commit that last wrote the review (or the working tree with worktree=True), measured
    against the commit named in the line "Basis: <sha>". Both stay the same after the merge into main.
    """
    relative = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8")
    listed, found, unchecked = listed_artifacts(text), [], []
    state = None
    if not worktree:
        done = _git(root, "log", "-1", "--format=%H", "--", relative)
        state = done.stdout.decode().strip() or None
        if state and _git(root, "diff", "--quiet", "HEAD", "--", relative).returncode != 0:
            found.append("the review differs from its last commit: check with --worktree or commit it")

    def content(name: str) -> bytes | None:
        if state is None:
            target = root / name
            return target.read_bytes() if target.is_file() else None
        shown = _git(root, "show", f"{state}:{name}")
        return shown.stdout if shown.returncode == 0 else None

    for name, (size, digest) in listed.items():
        data = content(name)
        if data is None:
            found.append(f"{name}: listed, not in the delivery")
        elif len(data) != size:
            found.append(f"{name}: {len(data)} bytes, listed {size}")
        elif hashlib.sha256(data).hexdigest() != digest:
            found.append(f"{name}: SHA-256 differs from the listed one")
    base = re.search(r"^Basis: ([0-9a-f]{40})$", text, re.M)
    if base is None:
        found.append("line 'Basis: <40 hex>' missing: the pass cannot be measured")
    elif _git(root, "cat-file", "-e", base.group(1) + "^{commit}").returncode != 0:
        unchecked.append("completeness: base commit not in this clone")
    else:
        against = [state] if state else []
        changed = _git(root, "diff", "--name-status", "--no-renames", base.group(1), *against).stdout.decode().splitlines()
        if state and _git(root, "merge-base", "--is-ancestor", base.group(1), state).returncode != 0:
            found.append("the base is not an ancestor of the pass")
        actual = {line.split("\t")[-1] for line in changed if not line.startswith("D")}
        if state is None:
            actual |= set(_git(root, "ls-files", "--others", "--exclude-standard").stdout.decode().splitlines())
        actual = actual - set(GENERATED) - {relative}
        for name in sorted(actual - set(listed)):
            found.append(f"{name}: changed in the pass, not listed")
        for name in sorted(set(listed) - actual):
            found.append(f"{name}: listed, not changed in the pass")
    return found, unchecked


def artifact_rows(base: str, root: pathlib.Path = ROOT) -> list[str]:
    listed = subprocess.run(["git", "diff", "--name-status", "--no-renames", base], cwd=root, capture_output=True,
                            text=True, check=True).stdout.splitlines()
    listed += ["A\t" + name for name in _git(root, "ls-files", "--others", "--exclude-standard").stdout.decode().splitlines()]
    rows = []
    for line in sorted(listed, key=lambda item: item.split("\t")[-1]):
        status, path = line.split("\t")[0], line.split("\t")[-1]
        if path in GENERATED or status.startswith("D"):
            continue
        data = (root / path).read_bytes()
        rows.append(f"| `{path}` | {'neu' if status == 'A' else 'geändert'} | {len(data)} | "
                    f"`{hashlib.sha256(data).hexdigest()}` |")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    checker = commands.add_parser("check")
    checker.add_argument("--worktree", action="store_true", help="measure the working tree instead of the last commit of the review")
    table = commands.add_parser("artifacts")
    table.add_argument("--base", required=True)
    ns = parser.parse_args(argv)
    if ns.command == "artifacts":
        print("\n".join(artifact_rows(ns.base)))
        return 0
    rules, bad = policy(), 0
    for path in reviews():
        delivery, unchecked = delivery_problems(path, worktree=ns.worktree)
        for note in unchecked:
            print(f"{path.relative_to(ROOT).as_posix()}: NOT CHECKED HERE: {note}")
        for problem in problems(path.read_text(encoding="utf-8"), rules) + delivery:
            print(f"{path.relative_to(ROOT).as_posix()}: {problem}")
            bad += 1
    print("PASS delivery reviews keep the format" if not bad else f"BLOCK {bad} deviation(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
