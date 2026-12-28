#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""What the repository repaired by itself stays repaired: every accepted repair keeps its acceptance.

publish() of the self-development chain writes one record per task; the required test runs all of
them on every later state (tests/test_qikvrt_retained_acceptance.py). A record names the acceptance
and the blobs that were faulty before the repair. It holds when the acceptance is green on this
state and still red on the faulty code, so a test that no longer finds anything does not count.
Red alone is not detection (audit 27.12.2026, NEGATIVE_FAILURE_CAUSALITY): on the faulty code the
acceptance must name what it found, as failing test methods of its own (unittest FAIL/ERROR) or as
the derived-crash verdicts ESCAPED, HIDDEN or UNNAMED, and name the same thing again on a second run.
The faulty blobs are the only change against this state, where the same acceptance is green, so a
named, reproducible finding on the faulty code is caused by them. A timeout, an import or loader
failure, NOT_REPLAYABLE or a bare nonzero exit names nothing and is reported as blind.

Records are never changed or removed. A wrong one gets a successor: `succeeds` and `reason`, with an
acceptance that is itself red on the predecessor's faulty code. The history of the branch decides
whether something is missing, not the directory.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.qikvrt_local_model import acceptance  # noqa: E402

DIRECTORY = "self_development/retained"
SCHEMA = "qikvrt_retained_acceptance_v1"
# The gate that keeps repairs from being lost must itself survive its own loss: its verifier
# and the required test that runs it must stay present. The Makefile also names the test
# explicitly, so dropping it breaks the build instead of silently skipping the wildcard.
SELF = ("tools/qikvrt_retained_acceptance.py", "tests/test_qikvrt_retained_acceptance.py")


def unprotected(root: Path) -> list[str]:
    """The verifier and its required test, both added in this history, must still be present."""
    return [f"REMOVED {path}" for path in SELF if not (root / path).is_file()]


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def record(root: Path, task: Mapping[str, Any], changed: list[str], patch_sha256: str, run: str) -> dict[str, Any]:
    """For the repair about to be committed on HEAD; HEAD still holds the faulty code."""
    return {"schema": SCHEMA, "id": task["id"], "title": task["title"], "acceptance": list(task["acceptance"][1:]),
            "faulty": {path: git(root, "rev-parse", f"HEAD:{path}").strip() for path in changed},
            "patch_sha256": patch_sha256, "run": run}


def write(root: Path, entry: Mapping[str, Any]) -> str:
    path = f"{DIRECTORY}/{entry['id']}.json"
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(json.dumps(entry, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load(root: Path) -> dict[str, dict[str, Any]]:
    found = {}
    for path in sorted((root / DIRECTORY).glob("*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        if entry.get("schema") != SCHEMA or entry.get("id") != path.stem or not entry.get("acceptance") or not entry.get("faulty"):
            raise ValueError(f"RETAINED_RECORD_INVALID {path.name}")
        found[path.stem] = entry
    for entry in found.values():
        if "succeeds" in entry and (not entry.get("reason") or entry["succeeds"] not in found
                                    or entry["faulty"] != found[entry["succeeds"]]["faulty"]):
            raise ValueError(f"SUCCESSOR_INVALID {entry['id']}")
    for start in found:
        chain, cur = [], start
        while cur in found and "succeeds" in found[cur]:
            # a cycle would put every member of the loop into `succeeded`, so in_force()
            # would silently drop them all; a succession chain must terminate.
            if cur in chain:
                raise ValueError(f"SUCCESSOR_CYCLE {start}")
            chain.append(cur)
            cur = found[cur]["succeeds"]
    return found


def in_force(records: Mapping[str, Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    succeeded = {r["succeeds"] for r in records.values() if "succeeds" in r}
    return [r for key, r in records.items() if key not in succeeded]


def complete_history(root: Path) -> bool:
    try:
        return git(root, "rev-parse", "--is-shallow-repository").strip() == "false"
    except (subprocess.CalledProcessError, OSError):
        return False


def lost(root: Path) -> list[str]:
    """Every record this history ever added must still be there, byte for byte."""
    out = []
    names = git(root, "log", "--full-history", "--diff-filter=A", "--format=", "--name-only", "HEAD", "--", DIRECTORY).split("\n")
    for path in sorted({n for n in names if n.endswith(".json")}):
        first = git(root, "log", "--full-history", "--diff-filter=A", "--format=%H", "HEAD", "--", path).split()[-1]
        if not (root / path).is_file():
            out.append(f"REMOVED {path}")
        elif git(root, "hash-object", path).strip() != git(root, "rev-parse", f"{first}:{path}").strip():
            out.append(f"CHANGED {path}")
    return out


FINDING = re.compile(r"^(?:(?:FAIL|ERROR): (test\w*) \((?:[\w]+\.)*\w+\.test\w*\)|(ESCAPED|HIDDEN|UNNAMED) \S+)", re.M)


def finding(output: str) -> list[str]:
    """What an acceptance names as found: its failing test methods or a derived-crash verdict.
    A loader failure (unittest.loader._FailedTest) names a module that could not even be run."""
    if "unittest.loader._FailedTest" in output or output.strip() == "TIMEOUT":
        return []
    return sorted({m.group(1) or m.group(2) for m in FINDING.finditer(output)})


def regressed(root: Path, entry: Mapping[str, Any]) -> str:
    green, output = acceptance(root, [sys.executable, *entry["acceptance"]])
    return "" if green else f"{entry['id']} is lost again: {output.strip()[-400:]}"


def blind(root: Path, entries: list[Mapping[str, Any]]) -> list[str]:
    """Which acceptances no longer notice the fault they were accepted for?"""
    out = []
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / "copy"
        git(root, "worktree", "add", "-q", "--detach", str(copy), "HEAD")
        try:
            for entry in entries:
                for path, blob in entry["faulty"].items():
                    (copy / path).write_bytes(subprocess.run(["git", "-C", str(root), "cat-file", "blob", blob], check=True,
                                                             capture_output=True).stdout)
                for name in {a for a in entry["acceptance"] if a.endswith(".py")}:     # the test as it is here, committed or not
                    (copy / name).write_bytes((root / name).read_bytes())
                # Audit 27.12.2026 (NEGATIVE_FAILURE_CAUSALITY): red is detection only when it names
                # its finding, and names the same finding twice; see the module docstring.
                green, output = acceptance(copy, [sys.executable, *entry["acceptance"]])
                named = [] if green else finding(output)
                if green:
                    out.append(f"{entry['id']} is green on the faulty code")
                elif not named:
                    out.append(f"{entry['id']} is red on the faulty code without naming a finding: {output.strip()[-300:]}")
                elif finding(acceptance(copy, [sys.executable, *entry["acceptance"]])[1]) != named:
                    out.append(f"{entry['id']} names a different finding on a second run: {named}")
                git(copy, "checkout", "-q", "--", *entry["faulty"])
        finally:
            git(root, "worktree", "remove", "--force", str(copy))
    return out
