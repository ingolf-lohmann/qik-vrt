#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""A repair candidate posted on the work item, judged as data and never executed.

Owner, 28.12.2026: the step from a qualified repair to its integration has to be made by the
executor itself, as a narrow right derived from the candidate, never as a wider write permission.

A candidate is one comment of the admitted peer that carries exactly one unified diff and names
the SHA-256 of that diff in its own text. Everything else follows from the bytes:

    extract   the diff out of the comment (a fenced block: gzip + Base64, or the diff as text)
    parse     strict `git diff` format; renames, binaries, mode changes and links are refused
    qualify   every touched file on the exact tree still has the blob the diff was made from,
              the diff applies without any tolerance, and each result has the blob the diff names

Nothing here writes. The one writing step is `apply_source_candidate` in
tools/qikvrt_megast_executor.py, under the executor's lease.
"""
from __future__ import annotations

import base64
import binascii
import gzip
import hashlib
import io
import json
import re
from typing import Any, Callable, Mapping, Sequence

MAX_DIFF = 400_000          # bytes of one diff; a comment holds 65,536 characters
MAX_FILES = 40
BRANCH_PREFIX = "megast/candidate/"
BACKLOG = "docs/QIKVRT_BACKLOG.json"
READBACK_HANDLER = "source_candidate_readback"
# The handlers that prepare a change. tools/qikvrt_megast_executor.py has exactly one adapter for each.
EFFECT_HANDLERS = ("release_description", "source_candidate")

# Where a candidate may change files. Decided here and not in the backlog entry, which a candidate may touch.
ADMITTED = ("docs/", "evidence/", "src/", "tests/", "tools/")
# What decides about writing, merging or rights, and what the writing step itself runs or generates.
# Otherwise a candidate could change the rule that lets it pass (same reasoning as tools/qikvrt_auto_merge.py).
REFUSED = (".github/", "policy/", "state/", "AI", "AI_CONTEXT.json", "CLAUDE.md", "LICENSE",
           "REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt",
           "tools/__init__.py", "tools/qikvrt_source_candidate.py", "tools/qikvrt_integrity.py",
           "tools/qikvrt_subprocess.py", "tools/qikvrt_required_review_gate.py", "tools/qikvrt_auto_merge.py",
           "tools/qikvrt_integration_queue.py", "tools/qikvrt_writer_fence.py", "tools/qikvrt_pr_sync.py")

_FENCE = re.compile(r"^(`{3,}|~{3,})[^\n`]*\n(.*?)\n\1[ \t]*$", re.S | re.M)
_BASE64 = re.compile(r"[A-Za-z0-9+/=\s]+\Z")
_HEADER = re.compile(rb"diff --git a/(\S+) b/(\S+)\n")
_INDEX = re.compile(rb"index ([0-9a-f]{7,40})\.\.([0-9a-f]{7,40})(?: (\d{6}))?\n")
_HUNK = re.compile(rb"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_MODES = (b"100644", b"100755")


class Refused(ValueError):
    """The candidate is not taken, for the reason in the message. Never a fault of the executor."""


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract(body: str) -> bytes | None:
    """The single diff a comment carries and names by its SHA-256, or None: then it is no candidate."""
    found: list[bytes] = []
    for _, block in _FENCE.findall(body or ""):
        raw: bytes | None = None
        if block.startswith("diff --git "):
            raw = (block + "\n").encode("utf-8")
        elif len(block) > 60 and _BASE64.match(block):
            try:
                packed = base64.b64decode("".join(block.split()), validate=True)
                if packed[:2] == b"\x1f\x8b":
                    packed = gzip.GzipFile(fileobj=io.BytesIO(packed)).read(MAX_DIFF + 1)
                raw = packed if packed.startswith(b"diff --git ") else None
            except (binascii.Error, OSError, EOFError, ValueError):
                raw = None
        if raw is not None:
            found.append(raw)
    if len(found) != 1 or len(found[0]) > MAX_DIFF:
        return None     # none, several (which one?), or too large
    return found[0] if hashlib.sha256(found[0]).hexdigest() in body else None


def admitted(path: str) -> bool:
    if not path or path.startswith("/") or "\\" in path or any(p in ("", ".", "..") for p in path.split("/")):
        return False
    if any(path == r or (r.endswith("/") and path.startswith(r)) or (r == "LICENSE" and path.startswith(r))
           for r in REFUSED):
        return False
    return path.startswith(ADMITTED)


def parse(diff: bytes) -> list[dict[str, Any]]:
    """`git diff` output as a list of files with their hunks. Anything unusual is refused, not guessed."""
    lines = diff.splitlines(keepends=True)
    files: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        head = _HEADER.fullmatch(lines[i])
        if not head or head.group(1) != head.group(2):
            raise Refused("DIFF_HEADER_NOT_UNDERSTOOD")
        entry: dict[str, Any] = {"path": head.group(1).decode("utf-8"), "kind": "modify", "mode": None, "hunks": []}
        i += 1
        while i < len(lines) and not lines[i].startswith((b"--- ", b"diff --git ")):
            line = lines[i]
            if line.startswith(b"new file mode "):
                entry["kind"], entry["mode"] = "add", line[14:].strip()
            elif line.startswith(b"deleted file mode "):
                entry["kind"] = "delete"
            elif (index := _INDEX.fullmatch(line)):
                entry["before"], entry["after"] = index.group(1).decode(), index.group(2).decode()
                entry["mode"] = entry["mode"] or (index.group(3) or None)
            else:   # rename, copy, mode change, binary, similarity: none of them is taken
                raise Refused("DIFF_OPERATION_NOT_ADMITTED " + line[:40].decode("utf-8", "replace").strip())
            i += 1
        if "before" not in entry or (entry["mode"] is not None and entry["mode"] not in _MODES and entry["kind"] != "delete"):
            raise Refused("DIFF_WITHOUT_BLOB_IDENTITY_OR_WITH_SPECIAL_MODE")
        if i < len(lines) and lines[i].startswith(b"--- "):
            old, new = lines[i].rstrip(b"\n"), lines[i + 1].rstrip(b"\n") if i + 1 < len(lines) else b""
            want_old = b"--- /dev/null" if entry["kind"] == "add" else b"--- a/" + head.group(1)
            want_new = b"+++ /dev/null" if entry["kind"] == "delete" else b"+++ b/" + head.group(1)
            if (old, new) != (want_old, want_new):
                raise Refused("DIFF_FILE_NAMES_INCONSISTENT")
            i += 2
            while i < len(lines) and lines[i].startswith(b"@@"):
                at = _HUNK.match(lines[i])
                if not at:
                    raise Refused("DIFF_HUNK_HEADER_NOT_UNDERSTOOD")
                start, count = int(at.group(1)), int(at.group(2) or 1)
                added = int(at.group(4) or 1)
                body: list[tuple[bytes, bytes]] = []
                i += 1
                seen_old = seen_new = 0
                while i < len(lines) and (seen_old < count or seen_new < added or lines[i].startswith(b"\\")):
                    tag, rest = lines[i][:1], lines[i][1:]
                    if tag == b"\\":                       # "\ No newline at end of file": belongs to the line before
                        if not body:
                            raise Refused("DIFF_HUNK_BROKEN")
                        body[-1] = (body[-1][0], body[-1][1].removesuffix(b"\n"))
                    elif tag in (b" ", b"-", b"+"):
                        body.append((tag, rest))
                        seen_old += tag != b"+"
                        seen_new += tag != b"-"
                    else:
                        raise Refused("DIFF_HUNK_BROKEN")
                    i += 1
                if (seen_old, seen_new) != (count, added):
                    raise Refused("DIFF_HUNK_BROKEN")
                entry["hunks"].append({"start": start, "count": count, "lines": body})
        if not entry["hunks"] and entry["kind"] == "modify":
            raise Refused("DIFF_WITHOUT_CHANGE")
        files.append(entry)
    if not files or len(files) > MAX_FILES or len({f["path"] for f in files}) != len(files):
        raise Refused("DIFF_FILE_LIST_NOT_ADMITTED")
    return files


def apply(old: bytes, hunks: Sequence[Mapping[str, Any]]) -> bytes:
    """Exactly where the hunk says, exactly the lines it says. No offset, no tolerance."""
    source = old.splitlines(keepends=True)
    out: list[bytes] = []
    position = 0
    for hunk in hunks:
        start = hunk["start"] - 1 if hunk["count"] else hunk["start"]
        if start < position:
            raise Refused("DIFF_DOES_NOT_APPLY")
        out += source[position:start]
        position = start
        for tag, text in hunk["lines"]:
            if tag != b"+":
                if position >= len(source) or source[position] != text:
                    raise Refused("DIFF_DOES_NOT_APPLY")
                position += 1
            if tag != b"-":
                out.append(text)
    return b"".join(out + source[position:])


def effect_items(raw: bytes, effect_handlers: Sequence[str]) -> list[Any]:
    """The entries of the backlog that may change something. A candidate must leave them as they are."""
    return sorted((json.dumps(it, sort_keys=True) for it in json.loads(raw)["items"]
                   if it.get("runner_handler") in effect_handlers))


CARRIER_PIN = "runtime/self-host/CONTAINER_CARRIER.json"
CARRIER_CONSUMER = "tools/qikvrt_self_host_container.py"


def carrier_durably_pinned(tree: Mapping[str, tuple[str, str]], read_blob: Callable[[str], bytes]) -> bool:
    """True if the tree already pins the carrier to a durable, non-expiring release asset.

    The expired-original pin carries only an Actions artifact id; the durable successor
    (the historically successful repair) additionally names a release asset and tag.
    """
    here = tree.get(CARRIER_PIN)
    if here is None:
        return False
    try:
        pin = json.loads(read_blob(here[1]))
    except (ValueError, KeyError, TypeError):
        return False
    return bool(pin.get("release_asset_name")) and bool(pin.get("release_tag"))


def _carrier_necessity_probe(results: Mapping[str, "bytes | None"], tree: Mapping[str, tuple[str, str]],
                             read_blob: Callable[[str], bytes]) -> None:
    """One registered necessity probe: the carrier-retention class that produced PR #1104.

    If the authority tree already carries the durable release-asset carrier successor, a
    candidate introducing a *new* alternate carrier-acquisition path is not necessary.
    """
    new = results.get(CARRIER_CONSUMER)
    if new is None or not carrier_durably_pinned(tree, read_blob):
        return
    here = tree.get(CARRIER_CONSUMER)
    try:
        current = read_blob(here[1]) if here is not None else b""
    except (ValueError, KeyError, TypeError):
        current = b""
    if b"carrier-parts" in new and b"carrier-parts" not in current:
        raise Refused("REDUNDANT_REPAIR_CARRIER_ALREADY_DURABLE reuse the pinned release asset; "
                      "see HISTORICAL_SUCCESS_REUSE")


# Registry of necessity probes. The universal invariant below is class-independent;
# each probe encodes one already-observed redundant-repair signature (PR #1104 is the
# first). New classes append a probe; they never rewrite the invariant.
NECESSITY_PROBES: list[Callable[[Mapping[str, "bytes | None"], Mapping[str, tuple[str, str]],
                                 Callable[[str], bytes]], None]] = [_carrier_necessity_probe]


def reuse_preflight(results: Mapping[str, "bytes | None"], tree: Mapping[str, tuple[str, str]],
                    read_blob: Callable[[str], bytes], *, all_present: bool = False) -> None:
    """Universal REUSE_BEFORE_CREATE / HISTORICAL_SUCCESS_REUSE invariant.

    For every admitted candidate c:
        Admitted(c) => AuthorityChecked(c) and HistoryChecked(c) and NecessityVerified(c).

    - AuthorityChecked: `all_present` is True when the authority tree already holds every
      result (qualify() reports ON_MAIN); such a candidate changes nothing and is redundant.
    - HistoryChecked / NecessityVerified: each registered necessity probe refuses a candidate
      whose target defect is already remediated on the authority tree (historically successful
      repair present). PR #1104 is a regression instance of this invariant, not its definition.

    Pure function of results and tree; raises only Refused. Usable both at qualification time
    (from qualify()) and at candidate-creation time (via assert_not_redundant below), so a
    refusal prevents the wasted creation, not only the admission.
    """
    if all_present:
        raise Refused("REDUNDANT_REPAIR_ALREADY_ON_AUTHORITY every result already present on main")
    for probe in NECESSITY_PROBES:
        probe(results, tree, read_blob)


def assert_not_redundant(diff: bytes, tree: Mapping[str, tuple[str, str]],
                         read_blob: Callable[[str], bytes]) -> None:
    """Pre-creation guard: a cognition calls this BEFORE authoring/posting a repair candidate.

    Runs the same universal invariant that qualify() enforces at admission, so a redundant
    repair (e.g. the PR #1104 class) is stopped before it is ever created. Raises Refused.
    """
    verdict = qualify(diff, tree, read_blob)
    if verdict["state"] == "ON_MAIN":
        raise Refused("REDUNDANT_REPAIR_ALREADY_ON_AUTHORITY every result already present on main")
    if verdict["state"] == "REFUSED":
        raise Refused(verdict["reason"])


def qualify(diff: bytes, tree: Mapping[str, tuple[str, str]], read_blob: Callable[[str], bytes],
            effect_handlers: Sequence[str] = ()) -> dict[str, Any]:
    """Judge one diff against one exact tree (`path -> (mode, blob)`).

    QUALIFIED with the resulting contents, ON_MAIN if the tree already holds every result,
    or REFUSED with the first reason. A refusal is a pure function of diff and tree."""
    try:
        files = parse(diff)
        results: dict[str, bytes | None] = {}
        table: list[dict[str, Any]] = []
        present = 0
        for f in files:
            path, here = f["path"], tree.get(f["path"])
            if not admitted(path):
                raise Refused("PATH_NOT_ADMITTED " + path)
            zero = lambda value: set(value) == {"0"}
            if f["kind"] == "delete":
                if not zero(f["after"]):
                    raise Refused("DIFF_BLOB_IDENTITY_INCONSISTENT " + path)
                if here is None:
                    present += 1
                    continue
                if not here[1].startswith(f["before"]):
                    raise Refused("BASE_DRIFT " + path)
                results[path] = None
                table.append({"path": path, "mode": here[0], "before": here[1], "after": None})
                continue
            if here is not None and here[1].startswith(f["after"]) and not zero(f["after"]):
                present += 1                # this file already is what the candidate wants
                continue
            if f["kind"] == "add":
                if not zero(f["before"]):
                    raise Refused("DIFF_BLOB_IDENTITY_INCONSISTENT " + path)
                if here is not None:
                    raise Refused("BASE_DRIFT " + path)
                old, mode = b"", (f["mode"] or b"100644").decode()
            else:
                if here is None or not here[1].startswith(f["before"]) or here[0] not in ("100644", "100755"):
                    raise Refused("BASE_DRIFT " + path)
                old, mode = read_blob(here[1]), here[0]
                if blob_id(old) != here[1]:
                    raise Refused("BASE_BLOB_UNREADABLE " + path)
            new = apply(old, f["hunks"])
            if not blob_id(new).startswith(f["after"]):
                raise Refused("RESULT_IS_NOT_THE_NAMED_BLOB " + path)
            if path == BACKLOG and effect_handlers:
                try:
                    if effect_items(new, effect_handlers) != effect_items(old, effect_handlers):
                        raise Refused("BACKLOG_EFFECT_ENTRY_CHANGED")
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    if isinstance(exc, Refused):
                        raise
                    raise Refused("BACKLOG_NOT_READABLE_AFTER_CHANGE") from exc
            results[path] = new
            table.append({"path": path, "mode": mode, "before": here[1] if here else None, "after": blob_id(new)})
        reuse_preflight(results, tree, read_blob)
        if present == len(files):
            return {"state": "ON_MAIN", "files": len(files)}
        if present:
            raise Refused("PARTLY_ON_MAIN")      # neither the base nor the result: somebody else took a part of it
        return {"state": "QUALIFIED", "files": table, "contents": results}
    except Refused as exc:
        return {"state": "REFUSED", "reason": str(exc)[:160]}


def key(comment: int, patch_sha256: str) -> str:
    return f"{int(comment)}-{patch_sha256[:12]}"


def readback_item(comment: int, patch_sha256: str, files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The obligation that travels with the integration: read the result back on main, by the usual two jobs."""
    return {"id": f"CAND:{int(comment)}", "priority": 2, "status": "open", "authorization": "granted",
            "title": f"Übernahme des Reparaturkandidaten {int(comment)} auf main nachlesen (nur lesend)",
            "capability": "needs_megast", "gate": "none", "blocked_by": [], "runner_handler": READBACK_HANDLER,
            "runner_args": {"comment": int(comment), "patch_sha256": patch_sha256,
                            "files": {f["path"]: f["after"] for f in files if f["path"] != BACKLOG}},
            "notes": "Vom Executor mit der Übernahme eingetragen (tools/qikvrt_source_candidate.py)."}


def with_readback(backlog: bytes, item: Mapping[str, Any]) -> bytes:
    """The backlog with the readback obligation as its first entry; every other byte stays."""
    marker = b'"items": [\n'
    if backlog.count(marker) != 1:
        raise Refused("BACKLOG_LAYOUT_NOT_UNDERSTOOD")
    if any(it.get("id") == item["id"] for it in json.loads(backlog)["items"]):
        raise Refused("READBACK_ENTRY_EXISTS")
    line = b"    " + json.dumps(item, ensure_ascii=False).encode("utf-8") + b",\n"
    out = backlog.replace(marker, marker + line)
    json.loads(out)
    return out
