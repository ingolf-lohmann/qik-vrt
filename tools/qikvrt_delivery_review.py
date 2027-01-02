#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The delivery review format is wired into the repository, not remembered by a session.

Owner, 2 January 2027, 15:47 CET: which format applies is answered by the repository itself.
policy/DELIVERY_REVIEW_FORMAT_V1.json is the one source; this tool applies it.

    python3 -B tools/qikvrt_delivery_review.py check                  every marked review keeps the format
    python3 -B tools/qikvrt_delivery_review.py artifacts --base REF   the artifact table of a pass against REF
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


def artifact_rows(base: str, root: pathlib.Path = ROOT) -> list[str]:
    listed = subprocess.run(["git", "diff", "--name-status", f"{base}...HEAD"], cwd=root, capture_output=True,
                            text=True, check=True).stdout.splitlines()
    rows = []
    for line in listed:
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
    commands.add_parser("check")
    table = commands.add_parser("artifacts")
    table.add_argument("--base", required=True)
    ns = parser.parse_args(argv)
    if ns.command == "artifacts":
        print("\n".join(artifact_rows(ns.base)))
        return 0
    rules, bad = policy(), 0
    for path in reviews():
        for problem in problems(path.read_text(encoding="utf-8"), rules):
            print(f"{path.relative_to(ROOT).as_posix()}: {problem}")
            bad += 1
    print("PASS delivery reviews keep the format" if not bad else f"BLOCK {bad} deviation(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
