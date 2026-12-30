#!/usr/bin/env python3
"""One interpretation of an authorized change of a pinned artifact.

A pin binds a path to exact bytes (sha256, size). When an authorized change
replaces those bytes, the repository records an append-only succession in
evidence/publication/succession/*.json. Every enforcement point asks this
module instead of re-implementing the rule:

* unchanged bytes satisfy the pin directly;
* changed bytes satisfy it only through a succession entry whose predecessor
  is exactly the pinned value, whose successor is exactly the current bytes,
  whose predecessor bytes are reconstructable from a stored copy, and which
  transfers no earlier acceptance (predecessor_pass_transferred false).

Historical evidence is never edited; the successor is a new subject.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
SUCCESSION_DIR = "evidence/publication/succession"
SHA256 = re.compile(r"[0-9a-f]{64}")
SHA1 = re.compile(r"[0-9a-f]{40}")


class SuccessionError(ValueError):
    pass


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def load(root: pathlib.Path = ROOT) -> list[dict[str, Any]]:
    """All succession entries, each validated in full; fail closed."""
    entries: list[dict[str, Any]] = []
    directory = root / SUCCESSION_DIR
    for record in sorted(directory.glob("*.json")) if directory.is_dir() else []:
        document = json.loads(record.read_text(encoding="utf-8"))
        if document.get("schema") != "qikvrt_artifact_succession_v1":
            raise SuccessionError(f"{record.name}: unknown schema")
        causes = document.get("cause_commits")
        if not causes or not all(isinstance(c, str) and SHA1.fullmatch(c) for c in causes):
            raise SuccessionError(f"{record.name}: cause commits required")
        if document.get("historical_evidence_modified") is not False:
            raise SuccessionError(f"{record.name}: historical evidence must stay unmodified")
        if not isinstance(document.get("authorization"), str) or not document["authorization"].strip():
            raise SuccessionError(f"{record.name}: authorization required")
        for entry in document.get("entries") or []:
            _validate_entry(root, record.name, entry)
            entries.append(dict(entry, succession_id=document.get("succession_id"),
                                cause_commits=list(causes)))
    seen = set()
    for entry in entries:
        key = (entry["path"], entry["predecessor"]["sha256"])
        if key in seen:
            raise SuccessionError(f"ambiguous succession for {entry['path']}")
        seen.add(key)
    return entries


def _validate_entry(root: pathlib.Path, name: str, entry: Any) -> None:
    if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
        raise SuccessionError(f"{name}: malformed entry")
    if entry.get("predecessor_pass_transferred") is not False:
        raise SuccessionError(f"{name}: {entry['path']}: acceptance must not be transferred")
    for side in ("predecessor", "successor"):
        value = entry.get(side)
        if (not isinstance(value, dict) or not SHA256.fullmatch(value.get("sha256") or "")
                or not isinstance(value.get("bytes"), int) or not SHA1.fullmatch(value.get("git_blob") or "")
                or not SHA1.fullmatch(value.get("commit") or "")):
            raise SuccessionError(f"{name}: {entry['path']}: incomplete {side}")
    if entry["predecessor"]["sha256"] == entry["successor"]["sha256"]:
        raise SuccessionError(f"{name}: {entry['path']}: succession without change")
    copy = entry["predecessor"].get("reconstruction_copy")
    if not isinstance(copy, str) or not copy.startswith(SUCCESSION_DIR + "/"):
        raise SuccessionError(f"{name}: {entry['path']}: predecessor must be reconstructable")
    data = (root / copy).read_bytes()
    if (_digest(data) != entry["predecessor"]["sha256"] or len(data) != entry["predecessor"]["bytes"]
            or _blob(data) != entry["predecessor"]["git_blob"]):
        raise SuccessionError(f"{name}: {entry['path']}: reconstruction copy does not match predecessor")


def satisfies(path: str, pinned_sha256: str, pinned_bytes: int | None = None,
              root: pathlib.Path = ROOT, data: bytes | None = None) -> dict[str, Any] | None:
    """Return {"state": "UNCHANGED"} or the succession entry; None if the pin is violated."""
    current = (root / path).read_bytes() if data is None else data
    if _digest(current) == pinned_sha256 and (pinned_bytes is None or len(current) == pinned_bytes):
        return {"state": "UNCHANGED", "path": path}
    for entry in load(root):
        if entry["path"] != path or entry["predecessor"]["sha256"] != pinned_sha256:
            continue
        if pinned_bytes is not None and entry["predecessor"]["bytes"] != pinned_bytes:
            continue
        if _digest(current) == entry["successor"]["sha256"] and len(current) == entry["successor"]["bytes"]:
            return dict(entry, state="SUCCEEDED")
    return None


def succeeded_paths(root: pathlib.Path = ROOT) -> dict[str, dict[str, Any]]:
    """Paths whose current bytes are an authorized successor, keyed by path."""
    result = {}
    for entry in load(root):
        data = (root / entry["path"]).read_bytes() if (root / entry["path"]).is_file() else b""
        if _digest(data) == entry["successor"]["sha256"]:
            result[entry["path"]] = entry
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("check",))
    parser.parse_args(argv)
    entries = load()
    current = succeeded_paths()
    stale = [e["path"] for e in entries if e["path"] not in current]
    print(json.dumps({"state": "PASS" if not stale else "SUCCESSOR_NOT_CURRENT",
                      "entries": len(entries), "current_successors": len(current),
                      "not_current": stale}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
