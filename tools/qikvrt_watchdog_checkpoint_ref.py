#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Durable watchdog checkpoint as a Git ref in the existing Authority.

Persists the checkpoint of ``tools/qikvrt_watchdog_readback.py`` under exactly
``refs/qikvrt/watchdog-readback/<issue>/checkpoint`` (C01-C07 of
QIKVRT_WATCHDOG_DURABLE_STORE_REVIEW_20261222_V1, #765 comment 7947980129):

C01 identity      the commit holds one ``checkpoint.json`` whose schema,
                  repository and issue are validated on every read.
C02 durability    the ref lives in the Authority, not on a runner.
C03 atomicity     exact-OID CAS through the existing GraphQL ``updateRefs``
                  operation of ``qikvrt_autonomous_self_heal.GitHubREST``
                  (``beforeOid`` = the read-back predecessor, all zeros for
                  the first version). A fast-forward check alone would
                  accept a ref reset to an ancestor; ``beforeOid`` does not.
C04 isolation     any other ref name is refused before a request is made;
                  this module never touches heads, tags or the PR-continuation
                  control ref, and grants no writer admission.
C05 monotony      a write is refused unless every comment and every pending
                  obligation of the predecessor is still present, as pending
                  or as acknowledged with the same digest; a pending digest
                  may only change together with an observed newer revision
                  of that comment, and every pending digest must equal its
                  comment's current digest.
C06 reentry       an ambiguous or failed ref update is decided only by reading
                  the ref back; it is never retried blindly.
C07 ack           only the digest- and evidence-bound ``ack`` moves an
                  obligation from pending to acked; acked entries carry the
                  SHA-256 of the independent verification evidence.

Crash-safe sequence (peer review 7948154035): ``observe`` = PULL -> COMMENTS
-> CAS-PUSH I, so obligations are durable before any processing; then the
watchdog's own PROCESS and VERIFY; then ``ack`` = re-PULL -> ACK (digest and
evidence bound) -> CAS-PUSH II. A crash between the phases leaves the
obligation pending in the Authority; an effect that already happened must be
recognised by the processing step's own readback, never repeated blindly.

C08 (continuation without any chat node) needs the scheduled watchdog wiring
and is not provided here. Nothing here is an EFFECT_ACK.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping, Protocol

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_watchdog_readback as rb  # noqa: E402

REF_PATTERN = re.compile(r"^refs/qikvrt/watchdog-readback/[1-9][0-9]{0,9}/checkpoint$")
SHA = re.compile(r"^[0-9a-f]{40}$")
FILE_NAME = "checkpoint.json"
MESSAGE_PREFIX = "qikvrt watchdog-readback checkpoint"


class RefStoreHold(RuntimeError):
    """Typed, non-terminal stop."""


class ApiError(RuntimeError):
    def __init__(self, status: int | None, message: str = ""):
        super().__init__(f"{status}: {message}")
        self.status = status


ZERO = "0" * 40


class Api(Protocol):
    def call(self, method: str, path: str, body: Mapping[str, Any] | None = None) -> Any: ...
    def update_ref_exact(self, name: str, before: str, after: str, operation_id: str) -> None: ...


class GhApi:
    """Minimal ``gh api`` transport bound to one repository; one request, no retry."""

    def __init__(self, repository: str):
        if not rb.REPOSITORY.fullmatch(repository):
            raise RefStoreHold("REPOSITORY_INVALID")
        self.repository = repository

    def call(self, method, path, body=None):
        command = ["gh", "api", "-X", method, f"repos/{self.repository}/{path}", "--include"]
        data = None
        if body is not None:
            command += ["--input", "-"]
            data = json.dumps(body).encode("utf-8")
        try:
            result = subprocess.run(command, input=data, capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            raise ApiError(None, "transport") from None
        head, _, payload = result.stdout.partition(b"\r\n\r\n")
        match = re.match(rb"HTTP/[0-9.]+ ([0-9]{3})", head)
        status = int(match.group(1)) if match else None
        if result.returncode or status is None or status >= 400:
            raise ApiError(status, payload[:200].decode("utf-8", "replace"))
        return json.loads(payload) if payload.strip() else None

    def update_ref_exact(self, name, before, after, operation_id):
        """One existing updateRefs transaction; any failure is decided by readback."""
        if not REF_PATTERN.fullmatch(name):
            raise RefStoreHold("CHECKPOINT_REF_REFUSED")
        from tools import qikvrt_autonomous_self_heal as self_heal
        try:
            self_heal.GitHubREST(self.repository).atomic_refs(
                [{"name": name, "beforeOid": before, "afterOid": after}], operation_id=operation_id)
        except self_heal.SelfHealBlock as exc:
            raise ApiError(None, str(exc)) from None


def ref_name(issue: int) -> str:
    name = f"refs/qikvrt/watchdog-readback/{issue}/checkpoint"
    if type(issue) is not int or not REF_PATTERN.fullmatch(name):
        raise RefStoreHold("CHECKPOINT_REF_REFUSED")
    return name


def _ref_path(name: str) -> str:
    if not REF_PATTERN.fullmatch(name):
        raise RefStoreHold("CHECKPOINT_REF_REFUSED")
    return name[len("refs/"):]


def _sha(value: Any) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise RefStoreHold("CHECKPOINT_SHA_INVALID")
    return value


def read_ref(api: Api, name: str) -> str | None:
    try:
        ref = api.call("GET", f"git/ref/{_ref_path(name)}")
    except ApiError as exc:
        if exc.status == 404:
            return None
        raise RefStoreHold("CHECKPOINT_REF_READ_UNAVAILABLE") from None
    if not isinstance(ref, Mapping) or ref.get("ref") != name or (ref.get("object") or {}).get("type") != "commit":
        raise RefStoreHold("CHECKPOINT_REF_INVALID")
    return _sha(ref["object"].get("sha"))


def read_checkpoint(api: Api, *, repository: str, issue: int) -> tuple[str | None, dict[str, Any] | None]:
    """Return (commit, checkpoint) of the durable ref, or (None, None) if absent."""
    name = ref_name(issue)
    commit_sha = read_ref(api, name)
    if commit_sha is None:
        return None, None
    try:
        commit = api.call("GET", f"git/commits/{commit_sha}")
        tree = api.call("GET", f"git/trees/{_sha((commit.get('tree') or {}).get('sha'))}")
        entries = tree.get("tree") if isinstance(tree, Mapping) else None
        if (not isinstance(entries, list) or len(entries) != 1 or entries[0].get("path") != FILE_NAME
                or entries[0].get("type") != "blob" or tree.get("truncated")):
            raise RefStoreHold("CHECKPOINT_TREE_INVALID")
        blob = api.call("GET", f"git/blobs/{_sha(entries[0].get('sha'))}")
    except ApiError:
        raise RefStoreHold("CHECKPOINT_OBJECT_READ_UNAVAILABLE") from None
    if not str(commit.get("message", "")).startswith(f"{MESSAGE_PREFIX} {repository}#{issue}"):
        raise RefStoreHold("CHECKPOINT_COMMIT_BINDING_MISMATCH")
    if blob.get("encoding") != "base64":
        raise RefStoreHold("CHECKPOINT_BLOB_INVALID")
    try:
        value = json.loads(base64.b64decode(blob.get("content", ""), validate=False))
    except (ValueError, UnicodeError):
        raise RefStoreHold("CHECKPOINT_BLOB_INVALID") from None
    try:
        return commit_sha, rb.validate_checkpoint(value, repository, issue)
    except rb.ReadbackHold as exc:
        raise RefStoreHold(str(exc)) from None


def check_monotony(previous: Mapping[str, Any] | None, current: Mapping[str, Any]) -> None:
    """C05: nothing the predecessor knew or still owed may disappear or drift."""
    for key, digest in current["pending"].items():
        if current["comments"][key]["body_sha256"] != digest:
            raise RefStoreHold("CHECKPOINT_PENDING_DIGEST_UNBOUND")
    if previous is None:
        return
    if not set(previous["comments"]) <= set(current["comments"]):
        raise RefStoreHold("CHECKPOINT_COMMENT_LOST")
    for key, digest in previous["pending"].items():
        now = current["pending"].get(key)
        if now is not None:
            if now != digest and not (
                    rb._time(current["comments"][key]["updated_at"], "updated_at")
                    > rb._time(previous["comments"][key]["updated_at"], "updated_at")):
                raise RefStoreHold("CHECKPOINT_PENDING_DIGEST_CHANGED_WITHOUT_REVISION")
            continue
        acked = current["acked"].get(key)
        if not isinstance(acked, Mapping) or acked.get("body_sha256") != digest:
            raise RefStoreHold("CHECKPOINT_PENDING_LOST")
    for key, record in previous.get("dispatched", {}).items():
        now = current.get("dispatched", {}).get(key)
        if now is None or now["attempt"] < record["attempt"]:
            raise RefStoreHold("CHECKPOINT_DISPATCH_RECORD_LOST")
    if not set(previous.get("evidence", {})) <= set(current.get("evidence", {})):
        raise RefStoreHold("CHECKPOINT_EVIDENCE_LOST")


def write_checkpoint(api: Api, *, repository: str, issue: int, expected: str | None,
                     checkpoint: Mapping[str, Any]) -> dict[str, Any]:
    """CAS-write one checkpoint version; readback decides every ambiguous outcome."""
    name = ref_name(issue)
    current = rb.validate_checkpoint(json.loads(json.dumps(checkpoint)), repository, issue)
    observed, previous = read_checkpoint(api, repository=repository, issue=issue)
    if observed != expected:
        raise RefStoreHold("CHECKPOINT_CAS_CONFLICT")
    check_monotony(previous, current)
    data = rb._canonical(current) + b"\n"
    if expected is not None and previous is not None and rb._canonical(previous) + b"\n" == data:
        # observe(s) = s: an unchanged checkpoint writes no object and moves no ref
        # (docs/QIKVRT_STORM_NOOP_CREDENTIAL_HOLD_20261223.md). The CAS readback above already
        # bound `expected` to the current ref, so the existing version is the persisted one.
        return {"state": "CHECKPOINT_UNCHANGED", "ref": name, "commit": expected, "parent": expected,
                "body_sha256": rb._sha256(data), "effect_ack_done": False}
    try:
        blob = api.call("POST", "git/blobs", {"content": base64.b64encode(data).decode("ascii"),
                                              "encoding": "base64"})
        tree = api.call("POST", "git/trees", {"tree": [{"path": FILE_NAME, "mode": "100644", "type": "blob",
                                                        "sha": _sha(blob.get("sha"))}]})
        commit = api.call("POST", "git/commits", {
            "message": f"{MESSAGE_PREFIX} {repository}#{issue}\n\nschema {rb.CHECKPOINT_SCHEMA}\n"
                       f"body sha256 {rb._sha256(data)}\n",
            "tree": _sha(tree.get("sha")), "parents": [] if expected is None else [expected]})
    except ApiError:
        raise RefStoreHold("CHECKPOINT_OBJECT_WRITE_UNAVAILABLE") from None
    new = _sha(commit.get("sha"))
    try:
        api.update_ref_exact(name, expected or ZERO, new, f"qikvrt-watchdog-checkpoint-{issue}-{new[:16]}")
    except ApiError:
        pass  # C06: the ref readback below is the only decision
    after = read_ref(api, name)
    if after == new:
        return {"state": "CHECKPOINT_PERSISTED", "ref": name, "commit": new, "parent": expected,
                "body_sha256": rb._sha256(data), "effect_ack_done": False}
    if after == expected:
        raise RefStoreHold("CHECKPOINT_UPDATE_NOT_APPLIED")
    raise RefStoreHold("CHECKPOINT_CAS_CONFLICT")


def pull(api: Api, *, repository: str, issue: int, local: Path) -> dict[str, Any]:
    """Make the durable checkpoint the local working copy (under the local lock)."""
    with rb.checkpoint_lock(local):
        commit, value = read_checkpoint(api, repository=repository, issue=issue)
        if value is not None:
            rb.save_checkpoint(local, value)
        elif local.exists():
            local.unlink()
        return {"state": "CHECKPOINT_PULLED", "commit": commit, "present": value is not None}


def push(api: Api, *, repository: str, issue: int, local: Path, expected: str | None) -> dict[str, Any]:
    """Persist the local working copy with CAS against the commit it was pulled from."""
    with rb.checkpoint_lock(local):
        value = rb.load_checkpoint(local, repository, issue)
        return write_checkpoint(api, repository=repository, issue=issue, expected=expected, checkpoint=value)


def observe(api: Api, *, repository: str, issue: int, local: Path, directory: Path,
            now: Any, fetch: Any = None) -> dict[str, Any]:
    """Phases PULL -> COMMENTS -> CAS-PUSH I: obligations are durable before processing.

    Returns the durable pending set. A crash after this point leaves every
    obligation in the Authority; nothing has been processed or acknowledged.
    """
    pulled = pull(api, repository=repository, issue=issue, local=local)
    kwargs = {} if fetch is None else {"fetch": fetch}
    receipt = rb.readback_comments(repository=repository, issue=issue, checkpoint_path=local,
                                   directory=directory, now=now, **kwargs)
    persisted = push(api, repository=repository, issue=issue, local=local, expected=pulled["commit"])
    return {"state": "OBLIGATIONS_PERSISTED", "commit": persisted["commit"], "pending": receipt["pending"],
            "declared": receipt["declared"], "received": receipt["received"],
            "reverified": receipt["reverified"], "effect_ack_done": False}


def acknowledge_durably(api: Api, *, repository: str, issue: int, local: Path, identifier: int,
                        body_sha256: str, evidence_sha256: str) -> dict[str, Any]:
    """Phases ACK -> CAS-PUSH II, after PROCESS and VERIFY produced the evidence.

    Re-pulls first, so an ack is always applied to the current durable state;
    a lost race is a typed HOLD and the obligation stays pending.
    """
    pulled = pull(api, repository=repository, issue=issue, local=local)
    if not pulled["present"]:
        raise RefStoreHold("CHECKPOINT_ABSENT")
    rb.acknowledge(repository=repository, issue=issue, checkpoint_path=local, identifier=identifier,
                   body_sha256=body_sha256, evidence_sha256=evidence_sha256)
    persisted = push(api, repository=repository, issue=issue, local=local, expected=pulled["commit"])
    return {"state": "ACK_PERSISTED", "commit": persisted["commit"], "id": identifier,
            "body_sha256": body_sha256, "evidence_sha256": evidence_sha256, "effect_ack_done": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("operation", choices=("pull", "push", "observe", "ack"))
    parser.add_argument("--repository", required=True)
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--local", type=Path, required=True)
    parser.add_argument("--expected", help="commit returned by pull; omit only for the first version")
    parser.add_argument("--directory", type=Path, help="observe: page receipts")
    parser.add_argument("--id", type=int, help="ack: comment id")
    parser.add_argument("--body-sha256", help="ack: digest of the processed comment body")
    parser.add_argument("--evidence-sha256", help="ack: digest of the independent verification evidence")
    args = parser.parse_args(argv)
    api = GhApi(args.repository)
    try:
        if args.operation == "observe":
            from datetime import datetime, timezone
            result = observe(api, repository=args.repository, issue=args.issue, local=args.local,
                             directory=args.directory or args.local.parent / "pages",
                             now=datetime.now(timezone.utc))
        elif args.operation == "ack":
            result = acknowledge_durably(api, repository=args.repository, issue=args.issue, local=args.local,
                                         identifier=args.id, body_sha256=args.body_sha256,
                                         evidence_sha256=args.evidence_sha256)
        elif args.operation == "pull":
            result = pull(api, repository=args.repository, issue=args.issue, local=args.local)
        else:
            result = push(api, repository=args.repository, issue=args.issue, local=args.local,
                          expected=_sha(args.expected) if args.expected else None)
    except (RefStoreHold, rb.ReadbackHold) as exc:
        result = {"state": "HOLD", "reason": str(exc), "effect_ack_done": False}
    sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    return 0 if result["state"] != "HOLD" else rb.HOLD_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
