#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Read-only receipt readback and control-plane observation for the reflexive watchdog.

Two bounded, side-effect-free observations that need no writer admission:

``comments``
    Reads the comments of one work item through the paginated list endpoint
    (``issues/<n>/comments?since=``), never through the single-comment
    endpoint, whose GET was observed to fail from fetch services while the
    list returned the same comment (2026-12-22, comment 7945976966).
    Overlapping windows, ID deduplication, a stable first-page check and a
    content digest per comment make the readback idempotent and detect later
    edits. The checkpoint is replaced atomically only after a complete
    readback, so an interrupted run resumes from the previous checkpoint.

``control-plane``
    Observes an existing private Authority control plane read-only
    (SQLite ``mode=ro``, ``PRAGMA query_only``). It reuses the sink's own
    path and state validation from ``qikvrt_authority_transition``. It never
    creates, initialises, repairs or writes a sink, never inserts an
    observation record (unlike ``AuthorityControlPlane.observe``) and never
    emits the fence or the control-plane epoch, only their digests. A sink in
    WAL mode, or with -wal/-shm/-journal side files, is a HOLD decided from the
    file header before any connection, because opening a WAL database even
    with mode=ro creates side files.

Every failure is a typed HOLD; nothing here is a writer admission, a takeover
or an EFFECT_ACK.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

COMMENT_SCHEMA = "qikvrt_work_comment_readback_v1"
CHECKPOINT_SCHEMA = "qikvrt_work_comment_checkpoint_v1"
CONTROL_PLANE_SCHEMA = "qikvrt_control_plane_observation_v1"
PAGE_SIZE = 100
MAX_PAGES = 20
DEFAULT_OVERLAP_SECONDS = 600
MARKER = re.compile(r"\bQIKVRT_[A-Z0-9_]+_V[0-9]+\b")
REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
HOLD_EXIT = 20

Fetch = Callable[[str, Path], Any]


class ReadbackHold(RuntimeError):
    """Typed, non-terminal stop; the checkpoint stays unchanged."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _time(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ReadbackHold(f"{label.upper()}_INVALID")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise ReadbackHold(f"{label.upper()}_INVALID") from None
    return parsed.replace(tzinfo=timezone.utc)


def _default_fetch(endpoint: str, destination: Path) -> Any:
    """One GET through the existing watchdog transport (gh api, no retry)."""
    from tools import qikvrt_reflexive_repository_watchdog as watchdog
    try:
        return watchdog._readback_page(endpoint, destination, allow_list=True)
    except watchdog.ReflexiveWatchdogBlock as exc:
        raise ReadbackHold("COMMENT_LIST_TRANSPORT_UNAVAILABLE") from exc


def _empty_checkpoint(repository: str, issue: int) -> dict[str, Any]:
    return {"schema": CHECKPOINT_SCHEMA, "repository": repository, "issue": issue,
            "high_water": None, "comments": {}}


def load_checkpoint(path: Path, repository: str, issue: int) -> dict[str, Any]:
    if not path.exists():
        return _empty_checkpoint(repository, issue)
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError, UnicodeError):
        raise ReadbackHold("CHECKPOINT_UNREADABLE") from None
    if (not isinstance(value, dict) or value.get("schema") != CHECKPOINT_SCHEMA
            or value.get("repository") != repository or value.get("issue") != issue
            or not isinstance(value.get("comments"), dict)):
        raise ReadbackHold("CHECKPOINT_BINDING_MISMATCH")
    if value["high_water"] is not None:
        _time(value["high_water"], "checkpoint_high_water")
    for key, entry in value["comments"].items():
        if (not key.isdigit() or not isinstance(entry, dict)
                or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("body_sha256", "")))):
            raise ReadbackHold("CHECKPOINT_ENTRY_INVALID")
    return value


def save_checkpoint(path: Path, value: Mapping[str, Any]) -> None:
    """Atomic replace in the same directory; a crash leaves the old checkpoint."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    data = _canonical(value) + b"\n"
    with open(temporary, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def _validate_comment(entry: Any, repository: str, issue: int) -> dict[str, Any]:
    if not isinstance(entry, Mapping):
        raise ReadbackHold("COMMENT_ENTRY_INVALID")
    identifier = entry.get("id")
    body = entry.get("body")
    user = entry.get("user")
    if (type(identifier) is not int or identifier <= 0 or not isinstance(body, str)
            or entry.get("issue_url") != f"https://api.github.com/repos/{repository}/issues/{issue}"
            or not isinstance(user, Mapping) or not isinstance(user.get("login"), str)):
        raise ReadbackHold("COMMENT_ENTRY_INVALID")
    _time(entry.get("created_at"), "comment_created_at")
    updated = _time(entry.get("updated_at"), "comment_updated_at")
    return {"id": identifier, "author": user["login"], "created_at": entry["created_at"],
            "updated_at": entry["updated_at"], "updated": updated,
            "body_sha256": _sha256(body.encode("utf-8")),
            "markers": sorted(set(MARKER.findall(body)))}


def readback_comments(*, repository: str, issue: int, checkpoint_path: Path, directory: Path,
                      now: datetime, fetch: Fetch = _default_fetch,
                      overlap_seconds: int = DEFAULT_OVERLAP_SECONDS) -> dict[str, Any]:
    """Complete, idempotent list readback of one work item's comments."""
    if not REPOSITORY.fullmatch(repository) or type(issue) is not int or issue <= 0:
        raise ReadbackHold("READBACK_SUBJECT_INVALID")
    if type(overlap_seconds) is not int or overlap_seconds < 0:
        raise ReadbackHold("OVERLAP_INVALID")
    checkpoint = load_checkpoint(checkpoint_path, repository, issue)
    query: dict[str, Any] = {"per_page": PAGE_SIZE}
    if checkpoint["high_water"] is not None:
        since = _time(checkpoint["high_water"], "checkpoint_high_water") - timedelta(seconds=overlap_seconds)
        query["since"] = _iso(since)
    prefix = f"repos/{repository}/issues/{issue}/comments?{urlencode(query)}"
    seen: dict[int, dict[str, Any]] = {}
    first_page = None
    complete = False
    requests = 0
    for page in range(1, MAX_PAGES + 1):
        entries = fetch(f"{prefix}&page={page}", directory / f"{page}.json")
        requests += 1
        if not isinstance(entries, list) or len(entries) > PAGE_SIZE:
            raise ReadbackHold("COMMENT_PAGE_INVALID")
        if first_page is None:
            first_page = entries
        for entry in entries:
            comment = _validate_comment(entry, repository, issue)
            if comment["id"] in seen:
                raise ReadbackHold("COMMENT_DUPLICATED_ACROSS_PAGES")
            seen[comment["id"]] = comment
        if len(entries) < PAGE_SIZE:
            recheck = fetch(f"{prefix}&page=1", directory / "first-page-readback.json")
            requests += 1
            if recheck != first_page:
                raise ReadbackHold("COMMENTS_CHANGED_DURING_COLLECTION")
            complete = True
            break
    if not complete:
        raise ReadbackHold("COMMENT_READBACK_BUDGET_EXCEEDED")

    known = checkpoint["comments"]
    received, reverified, unchanged = [], [], []
    for identifier in sorted(seen):
        comment = seen[identifier]
        previous = known.get(str(identifier))
        record = {key: comment[key] for key in ("id", "author", "created_at", "updated_at", "body_sha256", "markers")}
        if previous is None:
            received.append(record)
        elif previous["body_sha256"] != comment["body_sha256"]:
            reverified.append({**record, "previous_body_sha256": previous["body_sha256"]})
        else:
            unchanged.append(identifier)
    comments = dict(known)
    for identifier, comment in seen.items():
        comments[str(identifier)] = {"body_sha256": comment["body_sha256"], "updated_at": comment["updated_at"],
                                     "markers": comment["markers"]}
    high_water = checkpoint["high_water"]
    if seen:
        newest = max(comment["updated"] for comment in seen.values())
        if high_water is None or newest > _time(high_water, "checkpoint_high_water"):
            high_water = _iso(newest)
    markers: dict[str, list[dict[str, Any]]] = {}
    for identifier in sorted(comments, key=int):
        for marker in comments[identifier]["markers"]:
            markers.setdefault(marker, []).append({"id": int(identifier),
                                                   "body_sha256": comments[identifier]["body_sha256"]})
    save_checkpoint(checkpoint_path, {"schema": CHECKPOINT_SCHEMA, "repository": repository, "issue": issue,
                                      "high_water": high_water, "comments": comments})
    return {"schema": COMMENT_SCHEMA, "state": "READBACK_COMPLETE", "repository": repository, "issue": issue,
            "observed_at": _iso(now), "path": "ISSUE_COMMENT_LIST", "since": query.get("since"),
            "page_requests": requests, "received": received, "reverified": reverified,
            "unchanged_count": len(unchanged), "high_water": high_water, "markers": markers,
            "effect_ack_done": False}


QUALIFIED_JOURNAL_MODES = {"delete"}
SIDE_FILE_SUFFIXES = ("-wal", "-shm", "-journal")


def _file_identity(path: Path) -> tuple[str, int, int, tuple[str, ...]]:
    """Main-file digest plus the set of SQLite side files next to it."""
    data = path.read_bytes()
    status = path.stat()
    side = tuple(suffix for suffix in SIDE_FILE_SUFFIXES if Path(f"{path}{suffix}").exists())
    return _sha256(data), status.st_size, status.st_mtime_ns, side


def observe_control_plane(path: Path | None, *, now: datetime) -> dict[str, Any]:
    """Read-only observation of an existing sink; HOLD on anything unclear."""
    base = {"schema": CONTROL_PLANE_SCHEMA, "observed_at": _iso(now), "mutation": False,
            "init_attempted": False, "writer_admission_used": False, "effect_ack_done": False}
    if path is None:
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_BINDING_UNKNOWN"}
    from tools import qikvrt_authority_transition as transition
    path = path.absolute()
    if not path.exists():
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_UNREACHABLE"}
    try:
        transition.private_path(path, existing=True)
    except (transition.TransitionError, OSError):
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_PATH_UNTRUSTED"}
    before = _file_identity(path)
    if before[3]:
        # A WAL, shared-memory or hot rollback journal means the main file alone
        # is not the logical state; only the qualified rollback mode is observed.
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_SIDE_FILES_PRESENT"}
    # Decide the journal mode from the header bytes BEFORE opening: even a
    # mode=ro connection to a WAL database creates -wal/-shm files (measured).
    header = path.read_bytes()[:100]
    if len(header) < 100 or header[:16] != b"SQLite format 3\x00":
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_NOT_SQLITE"}
    if header[18] != 1 or header[19] != 1:
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_JOURNAL_MODE_UNQUALIFIED",
                "journal_mode": "wal" if header[18] == 2 else "unknown"}
    try:
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            db.execute("PRAGMA query_only=ON")
            if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_SCHEMA_UNSUPPORTED"}
            journal = str(db.execute("PRAGMA journal_mode").fetchone()[0]).lower()
            if journal not in QUALIFIED_JOURNAL_MODES:
                return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_JOURNAL_MODE_UNQUALIFIED",
                        "journal_mode": journal}
            state = transition.AuthorityControlPlane.state(db)
        finally:
            db.close()
    except (sqlite3.Error, transition.TransitionError):
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_STATE_INVALID_OR_UNREADABLE"}
    if _file_identity(path) != before:
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_CHANGED_DURING_OBSERVATION"}
    binding = state["binding"]
    return {**base, "state": "OBSERVED", "phase": state["phase"],
            "authority_epoch": state["authority_epoch"], "revision": state["revision"],
            "control_plane_epoch_sha256": _sha256(state["control_plane_epoch"].encode("ascii")),
            "fence_sha256": _sha256(state["fence"].encode("ascii")),
            "state_sha256": _sha256(transition.canonical_json_bytes(state)),
            "binding": {key: binding[key] for key in ("node_id", "repository", "head", "tree")},
            "sink_file_sha256": before[0]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    comments = commands.add_parser("comments")
    comments.add_argument("--repository", required=True)
    comments.add_argument("--issue", type=int, required=True)
    comments.add_argument("--checkpoint", type=Path, required=True)
    comments.add_argument("--directory", type=Path, required=True)
    comments.add_argument("--overlap-seconds", type=int, default=DEFAULT_OVERLAP_SECONDS)
    plane = commands.add_parser("control-plane")
    plane.add_argument("--control-plane", type=Path)
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    if args.command == "comments":
        try:
            result = readback_comments(repository=args.repository, issue=args.issue,
                                       checkpoint_path=args.checkpoint, directory=args.directory,
                                       now=now, overlap_seconds=args.overlap_seconds)
        except ReadbackHold as exc:
            result = {"schema": COMMENT_SCHEMA, "state": "HOLD", "reason": str(exc),
                      "checkpoint_unchanged": True, "effect_ack_done": False}
    else:
        configured = args.control_plane or (Path(os.environ["QIKVRT_CONTROL_PLANE"])
                                            if os.environ.get("QIKVRT_CONTROL_PLANE") else None)
        result = observe_control_plane(configured, now=now)
    sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    return 0 if result["state"] in {"READBACK_COMPLETE", "OBSERVED"} else HOLD_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
