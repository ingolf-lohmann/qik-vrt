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
    Overlapping windows, ID deduplication, a complete second pass over every
    page and a content digest per comment make the readback idempotent and
    detect changes on any page and later edits. The checkpoint is replaced
    atomically only after a complete readback, so an interrupted run resumes
    from the previous checkpoint. New and edited comments stay ``pending``
    across restarts until ``ack`` removes them, bound to their body digest:
    reception is never mistaken for processing.

``control-plane``
    Observes an existing private Authority control plane read-only
    through one O_NOFOLLOW descriptor (SQLite ``mode=ro&immutable=1``,
    ``PRAGMA query_only``), so a path swap, a concurrent write or new side
    files between the checks are a HOLD. It reuses the sink's own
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
import contextlib
import fcntl
import hashlib
import time
import json
import os
import re
import sqlite3
import stat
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
            "high_water": None, "comments": {}, "pending": {}, "acked": {}, "dispatched": {}, "evidence": {}}


def validate_checkpoint(value: Any, repository: str, issue: int) -> dict[str, Any]:
    """Schema and subject binding of a checkpoint, wherever it was stored."""
    if (not isinstance(value, dict) or value.get("schema") != CHECKPOINT_SCHEMA
            or value.get("repository") != repository or value.get("issue") != issue
            or not isinstance(value.get("comments"), dict)):
        raise ReadbackHold("CHECKPOINT_BINDING_MISMATCH")
    if value.get("high_water") is not None:
        _time(value["high_water"], "checkpoint_high_water")
    for key, entry in value["comments"].items():
        if (not key.isdigit() or not isinstance(entry, dict)
                or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("body_sha256", "")))):
            raise ReadbackHold("CHECKPOINT_ENTRY_INVALID")
    pending = value.setdefault("pending", {})
    if not isinstance(pending, dict) or any(
            not key.isdigit() or key not in value["comments"]
            or not re.fullmatch(r"[0-9a-f]{64}", str(digest)) for key, digest in pending.items()):
        raise ReadbackHold("CHECKPOINT_PENDING_INVALID")
    acked = value.setdefault("acked", {})
    if not isinstance(acked, dict) or any(
            not key.isdigit() or key not in value["comments"] or not isinstance(entry, dict)
            or set(entry) != {"body_sha256", "evidence_sha256"}
            or not all(re.fullmatch(r"[0-9a-f]{64}", str(item)) for item in entry.values())
            for key, entry in acked.items()):
        raise ReadbackHold("CHECKPOINT_ACKED_INVALID")
    dispatched = value.setdefault("dispatched", {})
    if not isinstance(dispatched, dict) or any(
            not key.isdigit() or key not in value["comments"] or not isinstance(entry, dict)
            or set(entry) != {"key", "body_sha256", "head", "tree", "attempt", "intended_at"}
            or not re.fullmatch(r"[0-9a-f]{64}", str(entry["key"]))
            or not re.fullmatch(r"[0-9a-f]{64}", str(entry["body_sha256"]))
            or not re.fullmatch(r"[0-9a-f]{40}", str(entry["head"]))
            or not re.fullmatch(r"[0-9a-f]{40}", str(entry["tree"]))
            or type(entry["attempt"]) is not int or entry["attempt"] < 1
            for key, entry in dispatched.items()):
        raise ReadbackHold("CHECKPOINT_DISPATCHED_INVALID")
    for entry in dispatched.values():
        _time(entry["intended_at"], "dispatch_intended_at")
    evidence = value.setdefault("evidence", {})
    if not isinstance(evidence, dict) or any(
            key not in acked or not isinstance(record, dict)
            or _sha256(_canonical(record)) != acked[key]["evidence_sha256"]
            for key, record in evidence.items()):
        raise ReadbackHold("CHECKPOINT_EVIDENCE_INVALID")
    return value


def load_checkpoint(path: Path, repository: str, issue: int) -> dict[str, Any]:
    if not path.exists():
        return _empty_checkpoint(repository, issue)
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError, UnicodeError):
        raise ReadbackHold("CHECKPOINT_UNREADABLE") from None
    return validate_checkpoint(value, repository, issue)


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


def _declared_marker(body: str) -> str | None:
    """Only a marker that is the whole first line declares the comment's identity;
    markers quoted elsewhere are references."""
    first = body.split("\n", 1)[0].strip()
    return first if MARKER.fullmatch(first) else None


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
            "markers": sorted(set(MARKER.findall(body))),
            "declared_marker": _declared_marker(body)}


def _readback_comments_unlocked(*, repository: str, issue: int, checkpoint_path: Path, directory: Path,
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
    pages: list[list[Any]] = []
    complete = False
    requests = 0
    for page in range(1, MAX_PAGES + 1):
        entries = fetch(f"{prefix}&page={page}", directory / f"{page}.json")
        requests += 1
        if not isinstance(entries, list) or len(entries) > PAGE_SIZE:
            raise ReadbackHold("COMMENT_PAGE_INVALID")
        pages.append(entries)
        for entry in entries:
            comment = _validate_comment(entry, repository, issue)
            if comment["id"] in seen:
                raise ReadbackHold("COMMENT_DUPLICATED_ACROSS_PAGES")
            seen[comment["id"]] = comment
        if len(entries) < PAGE_SIZE:
            complete = True
            break
    if not complete:
        raise ReadbackHold("COMMENT_READBACK_BUDGET_EXCEEDED")
    # Second full pass: an insertion, deletion or edit on ANY page during the
    # collection changes some page, so every page is re-read and compared.
    for page, entries in enumerate(pages, start=1):
        recheck = fetch(f"{prefix}&page={page}", directory / f"recheck-{page}.json")
        requests += 1
        if recheck != entries:
            raise ReadbackHold("COMMENTS_CHANGED_DURING_COLLECTION")
    extra = fetch(f"{prefix}&page={len(pages) + 1}", directory / f"recheck-{len(pages) + 1}.json")
    requests += 1
    if extra != []:
        raise ReadbackHold("COMMENTS_CHANGED_DURING_COLLECTION")

    known = checkpoint["comments"]
    received, reverified, unchanged = [], [], []
    for identifier in sorted(seen):
        comment = seen[identifier]
        previous = known.get(str(identifier))
        record = {key: comment[key] for key in ("id", "author", "created_at", "updated_at", "body_sha256",
                                                "markers", "declared_marker")}
        if previous is None:
            received.append(record)
        elif previous["body_sha256"] != comment["body_sha256"]:
            reverified.append({**record, "previous_body_sha256": previous["body_sha256"]})
        else:
            unchanged.append(identifier)
    pending = dict(checkpoint["pending"])
    acked = dict(checkpoint["acked"])
    for record in received + reverified:
        pending[str(record["id"])] = record["body_sha256"]
        acked.pop(str(record["id"]), None)
    comments = dict(known)
    for identifier, comment in seen.items():
        comments[str(identifier)] = {"body_sha256": comment["body_sha256"], "updated_at": comment["updated_at"],
                                     "markers": comment["markers"], "declared_marker": comment["declared_marker"]}
    high_water = checkpoint["high_water"]
    if seen:
        newest = max(comment["updated"] for comment in seen.values())
        if high_water is None or newest > _time(high_water, "checkpoint_high_water"):
            high_water = _iso(newest)
    declared: dict[str, list[dict[str, Any]]] = {}
    for identifier in sorted(comments, key=int):
        marker = comments[identifier].get("declared_marker")
        if marker:
            declared.setdefault(marker, []).append({"id": int(identifier),
                                                    "body_sha256": comments[identifier]["body_sha256"]})
    markers: dict[str, list[dict[str, Any]]] = {}
    for identifier in sorted(comments, key=int):
        for marker in comments[identifier]["markers"]:
            markers.setdefault(marker, []).append({"id": int(identifier),
                                                   "body_sha256": comments[identifier]["body_sha256"]})
    save_checkpoint(checkpoint_path, {"schema": CHECKPOINT_SCHEMA, "repository": repository, "issue": issue,
                                      "high_water": high_water, "comments": comments, "pending": pending,
                                      "acked": acked, "dispatched": dict(checkpoint["dispatched"]),
                                      "evidence": dict(checkpoint["evidence"])})
    return {"schema": COMMENT_SCHEMA, "state": "READBACK_COMPLETE", "repository": repository, "issue": issue,
            "observed_at": _iso(now), "path": "ISSUE_COMMENT_LIST", "since": query.get("since"),
            "page_requests": requests, "received": received, "reverified": reverified,
            "unchanged_count": len(unchanged), "high_water": high_water, "markers": markers, "declared": declared,
            "pending": [{"id": int(key), "body_sha256": digest, "markers": comments[key]["markers"]}
                        for key, digest in sorted(pending.items(), key=lambda item: int(item[0]))],
            "effect_ack_done": False}


def _acknowledge_unlocked(*, repository: str, issue: int, checkpoint_path: Path, identifier: int,
                          body_sha256: str, evidence_sha256: str) -> dict[str, Any]:
    """Remove one pending obligation only after its processing, bound to its digest.

    The readback checkpoint records reception; an obligation stays pending
    across restarts until this explicit, digest-bound acknowledgement.
    """
    checkpoint = load_checkpoint(checkpoint_path, repository, issue)
    key = str(identifier)
    if not isinstance(evidence_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
        raise ReadbackHold("ACK_EVIDENCE_REQUIRED")
    if key not in checkpoint["pending"]:
        raise ReadbackHold("ACK_NOT_PENDING")
    if checkpoint["pending"][key] != body_sha256:
        raise ReadbackHold("ACK_DIGEST_MISMATCH")
    del checkpoint["pending"][key]
    checkpoint["acked"][key] = {"body_sha256": body_sha256, "evidence_sha256": evidence_sha256}
    save_checkpoint(checkpoint_path, checkpoint)
    return {"schema": COMMENT_SCHEMA, "state": "ACKNOWLEDGED", "id": identifier,
            "body_sha256": body_sha256, "evidence_sha256": evidence_sha256,
            "pending_count": len(checkpoint["pending"]),
            "effect_ack_done": False}


LOCK_TIMEOUT_SECONDS = 30


@contextlib.contextmanager
def checkpoint_lock(checkpoint_path: Path, timeout: float = LOCK_TIMEOUT_SECONDS):
    """Serialise every read-modify-write of one checkpoint (readback and ack).

    An exclusive flock on a sibling lock file; held across load, compute and
    atomic replace, so concurrent calls cannot lose updates. Not acquired in
    time -> typed HOLD, nothing written.
    """
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = checkpoint_path.with_name(checkpoint_path.name + ".lock")
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        deadline, gap = time.monotonic() + timeout, 0.01
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise ReadbackHold("CHECKPOINT_LOCKED") from None
                time.sleep(min(gap, left))  # widening wait, last probe at the deadline
                gap *= 2
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def readback_comments(*, checkpoint_path: Path, lock_timeout: float = LOCK_TIMEOUT_SECONDS,
                      **kwargs: Any) -> dict[str, Any]:
    """Serialised list readback; see _readback_comments_unlocked."""
    with checkpoint_lock(checkpoint_path, lock_timeout):
        return _readback_comments_unlocked(checkpoint_path=checkpoint_path, **kwargs)


def acknowledge(*, checkpoint_path: Path, lock_timeout: float = LOCK_TIMEOUT_SECONDS,
                **kwargs: Any) -> dict[str, Any]:
    """Serialised, digest-bound acknowledgement; see _acknowledge_unlocked."""
    with checkpoint_lock(checkpoint_path, lock_timeout):
        return _acknowledge_unlocked(checkpoint_path=checkpoint_path, **kwargs)


SIDE_FILE_SUFFIXES = ("-wal", "-shm", "-journal")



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
    # One descriptor binds every check to the same inode (no path swap between
    # checks); immutable=1 makes SQLite take no locks and create no side files.
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_UNREACHABLE"}
    try:
        def identity() -> tuple[str, int, int, int, int, tuple[str, ...]]:
            status = os.fstat(fd)
            data = os.pread(fd, status.st_size, 0)
            side = tuple(suffix for suffix in SIDE_FILE_SUFFIXES if Path(f"{path}{suffix}").exists())
            return _sha256(data), status.st_size, status.st_mtime_ns, status.st_dev, status.st_ino, side

        def same_inode() -> bool:
            linked, opened = os.lstat(path), os.fstat(fd)
            return (linked.st_dev, linked.st_ino) == (opened.st_dev, opened.st_ino)

        before = identity()
        if not same_inode():
            return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_PATH_SWAPPED"}
        if before[5]:
            # A WAL, shared-memory or hot rollback journal means the main file
            # alone is not the logical state.
            return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_SIDE_FILES_PRESENT"}
        header = os.pread(fd, 100, 0)
        if len(header) < 100 or header[:16] != b"SQLite format 3\x00":
            return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_NOT_SQLITE"}
        if header[18] != 1 or header[19] != 1:
            # Even mode=ro on a WAL database creates -wal/-shm files (measured).
            return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_JOURNAL_MODE_UNQUALIFIED",
                    "journal_mode": "wal" if header[18] == 2 else "unknown"}
        try:
            db = sqlite3.connect(f"file:/proc/self/fd/{fd}?mode=ro&immutable=1", uri=True, timeout=2)
            try:
                db.execute("PRAGMA query_only=ON")
                if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                    return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_SCHEMA_UNSUPPORTED"}
                state = transition.AuthorityControlPlane.state(db)
            finally:
                db.close()
        except (sqlite3.Error, transition.TransitionError):
            if not same_inode():
                return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_PATH_SWAPPED"}
            return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_STATE_INVALID_OR_UNREADABLE"}
        # immutable=1 reads without locks, so a concurrent writer is detected
        # here: any change of bytes, size, mtime, inode or side files is a HOLD.
        if not same_inode():
            return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_PATH_SWAPPED"}
        if identity() != before:
            return {**base, "state": "HOLD", "reason": "CONTROL_PLANE_CHANGED_DURING_OBSERVATION"}
    finally:
        os.close(fd)
    binding = state["binding"]
    return {**base, "state": "OBSERVED", "phase": state["phase"],
            "authority_epoch": state["authority_epoch"], "revision": state["revision"],
            "control_plane_epoch_sha256": _sha256(state["control_plane_epoch"].encode("ascii")),
            "fence_sha256": _sha256(state["fence"].encode("ascii")),
            "state_sha256": _sha256(transition.canonical_json_bytes(state)),
            "binding": {key: binding[key] for key in ("node_id", "repository", "head", "tree")},
            "sink_file_sha256": before[0], "read_mode": "FD_BOUND_IMMUTABLE"}


# ---------------------------------------------------------------------------
# K7 (amended 2026-12-23, QIKVRT_K7_FILESYSTEM_PURITY_AMENDMENT_20261223_V1):
# non-perturbing observation = equal (HEAD, journal frontier, lease, D_FS) before
# and after, AND no mutation event in the protected directories during the
# observation (transient mutations that are undone before the second digest are
# still violations). D_FS is computed through O_NOFOLLOW read-only descriptors.
# ---------------------------------------------------------------------------
K7_SCHEMA = "qikvrt_k7_observation_v1"
FS_DIGEST_SCHEMA = "qikvrt_sealed_fs_digest_v1"


def sealed_fs_digest(directory: Path) -> dict[str, Any]:
    """Deterministic digest of a protected directory: every entry (recursive,
    symlinks not followed) with type/mode, size, inode, mtime_ns and, for regular
    files, SHA-256 of the bytes read through a read-only O_NOFOLLOW descriptor."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ReadbackHold("K7_PROTECTED_DIRECTORY_REQUIRED")
    entries = []
    for path in sorted(root.rglob("*"), key=lambda item: str(item.relative_to(root))):
        info = os.lstat(path)
        entry = {"path": str(path.relative_to(root)), "mode": info.st_mode, "size": info.st_size,
                 "inode": info.st_ino, "mtime_ns": info.st_mtime_ns}
        if stat.S_ISREG(info.st_mode):
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            try:
                opened = os.fstat(fd)
                if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                    raise ReadbackHold("K7_ENTRY_SWAPPED_DURING_DIGEST")
                digest = hashlib.sha256()
                while True:
                    chunk = os.read(fd, 1 << 20)
                    if not chunk:
                        break
                    digest.update(chunk)
                entry["sha256"] = digest.hexdigest()
            finally:
                os.close(fd)
        entries.append(entry)
    body = {"schema": FS_DIGEST_SCHEMA, "entries": entries}
    return {"schema": FS_DIGEST_SCHEMA, "digest": _sha256(_canonical(body)), "entries": entries}


class MutationWatch:
    """Linux inotify watch on protected directories for the duration of an
    observation. Reports create/delete/modify/attribute/move/close-write events,
    so a mutation that is undone before the closing digest is still seen.
    Reads (open/access) are not reported. Unavailable -> typed HOLD (K7 then
    cannot be established, it is never assumed)."""

    MASK = 0x2 | 0x4 | 0x8 | 0x40 | 0x80 | 0x100 | 0x200 | 0x400 | 0x800  # MODIFY ATTRIB CLOSE_WRITE MOVED_FROM/TO CREATE DELETE DELETE_SELF MOVE_SELF

    def __init__(self, directories):
        import ctypes
        import ctypes.util
        self._libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
        self._fd = self._libc.inotify_init1(os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
        if self._fd < 0:
            raise ReadbackHold("K7_MUTATION_WATCH_UNAVAILABLE")
        self.watched = []
        for directory in directories:
            for path in [Path(directory)] + sorted(p for p in Path(directory).rglob("*") if p.is_dir() and not p.is_symlink()):
                if self._libc.inotify_add_watch(self._fd, os.fsencode(str(path)), self.MASK) < 0:
                    os.close(self._fd)
                    raise ReadbackHold("K7_MUTATION_WATCH_UNAVAILABLE")
                self.watched.append(str(path))

    def drain(self) -> list[dict[str, Any]]:
        import struct
        events = []
        while True:
            try:
                data = os.read(self._fd, 65536)
            except BlockingIOError:
                return events
            offset = 0
            while offset + 16 <= len(data):
                wd, mask, cookie, length = struct.unpack_from("iIII", data, offset)
                name = data[offset + 16:offset + 16 + length].split(b"\0", 1)[0].decode("utf-8", "replace")
                events.append({"mask": mask, "name": name})
                offset += 16 + length

    def close(self) -> None:
        os.close(self._fd)


def k7_observe(directories, observe, *, logical_state=None) -> dict[str, Any]:
    """Run ``observe()`` under the amended K7 and return the observation with a
    K7 record. ``logical_state`` returns the (HEAD, journal frontier, lease)
    tuple, compared before/after when given. Verdicts:
      K7_ESTABLISHED      states equal, digests equal, no mutation event;
      K7_VIOLATED         a protected digest/state changed or a mutation event
                          occurred while no other writer was attributable;
    The caller decides whether a concurrent writer could explain a change; this
    function never attributes events, so any event means NOT established."""
    directories = [Path(d) for d in directories]
    before = {str(d): sealed_fs_digest(d)["digest"] for d in directories}
    logical_before = logical_state() if logical_state else None
    watch = MutationWatch(directories)
    try:
        result = observe()
        events = watch.drain()
    finally:
        watch.close()
    after_full = {str(d): sealed_fs_digest(d) for d in directories}
    after = {key: value["digest"] for key, value in after_full.items()}
    logical_after = logical_state() if logical_state else None
    established = before == after and not events and logical_before == logical_after
    return {"schema": K7_SCHEMA, "verdict": "K7_ESTABLISHED" if established else "K7_VIOLATED_OR_UNDECIDABLE",
            "fs_digest_before": before, "fs_digest_after": after,
            "logical_state_equal": logical_before == logical_after,
            "mutation_events": events[:50], "mutation_event_count": len(events),
            "observation": result, "effect_ack_done": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    comments = commands.add_parser("comments")
    comments.add_argument("--repository", required=True)
    comments.add_argument("--issue", type=int, required=True)
    comments.add_argument("--checkpoint", type=Path, required=True)
    comments.add_argument("--directory", type=Path, required=True)
    comments.add_argument("--overlap-seconds", type=int, default=DEFAULT_OVERLAP_SECONDS)
    ack = commands.add_parser("ack")
    ack.add_argument("--repository", required=True)
    ack.add_argument("--issue", type=int, required=True)
    ack.add_argument("--checkpoint", type=Path, required=True)
    ack.add_argument("--id", type=int, required=True)
    ack.add_argument("--body-sha256", required=True)
    ack.add_argument("--evidence-sha256", required=True,
                     help="SHA-256 of the independent verification evidence of the processed effect")
    plane = commands.add_parser("control-plane")
    plane.add_argument("--control-plane", type=Path)
    plane.add_argument("--k7", action="store_true",
                       help="run under amended K7: sealed filesystem digest before/after + mutation watch")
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
    elif args.command == "ack":
        try:
            result = acknowledge(repository=args.repository, issue=args.issue, checkpoint_path=args.checkpoint,
                                 identifier=args.id, body_sha256=args.body_sha256,
                                 evidence_sha256=args.evidence_sha256)
        except ReadbackHold as exc:
            result = {"schema": COMMENT_SCHEMA, "state": "HOLD", "reason": str(exc), "effect_ack_done": False}
    else:
        configured = args.control_plane or (Path(os.environ["QIKVRT_CONTROL_PLANE"])
                                            if os.environ.get("QIKVRT_CONTROL_PLANE") else None)
        if args.k7 and configured is not None and configured.exists():
            result = k7_observe([configured.parent], lambda: observe_control_plane(configured, now=now))
            if result["verdict"] != "K7_ESTABLISHED":
                result = {**result, "state": "HOLD", "reason": "K7_NOT_ESTABLISHED"}
            else:
                result = {**result, "state": result["observation"]["state"]}
        else:
            result = observe_control_plane(configured, now=now)
    sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    return 0 if result["state"] in {"READBACK_COMPLETE", "OBSERVED", "ACKNOWLEDGED"} else HOLD_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
