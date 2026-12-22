#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""DISPATCH -> RECEIVE -> VERIFY -> ACK -> CONTINUE for durable obligations of one work item.

Generalprobe QIKVRT_INTRINSIC_AUTONOMY_ACCEPTANCE_20261222_V1 (#765 comment
7948667633). Runs after ``qikvrt_watchdog_checkpoint_ref.py observe`` (CAS-PUSH I)
inside the trusted-main job of ``qikvrt_watchdog_durable_obligations.yml``.

Eligibility (who may make QIK-VRT spend a cognitive call)
    A pending comment is dispatched only if it contains the line
    ``QIKVRT_DISPATCH: claude`` and its author holds write, maintain or admin
    permission on the repository (read live). Receipts never qualify.

DISPATCH
    ``repository_dispatch`` (event_type ``claude``) with obligation id, body
    SHA-256, exact main HEAD/TREE and an idempotency key
    ``sha256(issue|id|body_sha256|head|tree)``. The dispatch is recorded in the
    durable checkpoint; the receiver refuses a key it already answered.

RECEIVE / VERIFY (native workflow invocation, not chat activation)
    A dispatch is verified only if ALL hold, read independently via the API:
      * a ``QIKVRT_DISPATCH_RUN_V1`` receipt by ``github-actions[bot]`` names the
        key and a run id;
      * that run is ``.github/workflows/claude.yml``, event ``repository_dispatch``,
        conclusion ``success``, head_sha == the dispatched HEAD;
      * an effect bound to the key exists: a bot comment containing the line
        ``QIKVRT_DISPATCH_KEY: <key>``, and/or the branch
        ``qikvrt/obligation/<key[:16]>`` whose head commit message contains it.
    The evidence record (obligation, digests, run, effect ids and digests) is
    hashed; that hash is the ``evidence_sha256`` of the ACK. A CI pass alone is
    never evidence.

ACK / CONTINUE
    Verified obligations are acknowledged (digest- and evidence-bound) and the
    checkpoint is CAS-pushed (CAS-PUSH II). The successor is deterministic: the
    lowest-id eligible pending obligation not yet dispatched.

Missing capability (no permission, no run, no effect) is a typed HOLD that
leaves the obligation pending; HOLD is not liveness success. Nothing here is an
EFFECT_ACK in the sense of the Authority.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_watchdog_checkpoint_ref as store  # noqa: E402
from tools import qikvrt_watchdog_readback as rb  # noqa: E402

DISPATCH_LINE = re.compile(r"(?m)^QIKVRT_DISPATCH: claude\s*$")
RUN_MARKER = "QIKVRT_DISPATCH_RUN_V1"
KEY_LINE = "QIKVRT_DISPATCH_KEY: "
BOT_AUTHORS = frozenset({"github-actions[bot]"})
WRITE_PERMISSIONS = frozenset({"admin", "maintain", "write"})
CLAUDE_WORKFLOW = ".github/workflows/claude.yml"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")


class CycleHold(RuntimeError):
    """Typed, non-terminal stop for one obligation or the whole cycle."""


def idempotency_key(issue: int, identifier: int, body_sha256: str, head: str, tree: str) -> str:
    if not (HEX64.fullmatch(body_sha256) and HEX40.fullmatch(head) and HEX40.fullmatch(tree)):
        raise CycleHold("KEY_INPUT_INVALID")
    return rb._sha256(f"{issue}|{identifier}|{body_sha256}|{head}|{tree}".encode("ascii"))


def load_bodies(api: store.Api, repository: str, issue: int, max_pages: int = rb.MAX_PAGES) -> dict[int, dict[str, Any]]:
    """All comment bodies of the work item, read in full (no since-window) for this pass."""
    bodies: dict[int, dict[str, Any]] = {}
    for page in range(1, max_pages + 1):
        try:
            entries = api.call("GET", f"issues/{issue}/comments?per_page={rb.PAGE_SIZE}&page={page}")
        except store.ApiError:
            raise CycleHold("COMMENT_LIST_UNREADABLE") from None
        if not isinstance(entries, list) or len(entries) > rb.PAGE_SIZE:
            raise CycleHold("COMMENT_PAGE_INVALID")
        for entry in entries:
            rb._validate_comment(entry, repository, issue)
            if entry["id"] in bodies:
                raise CycleHold("COMMENT_DUPLICATED_ACROSS_PAGES")
            bodies[entry["id"]] = entry
        if len(entries) < rb.PAGE_SIZE:
            return bodies
    raise CycleHold("COMMENT_LIST_BUDGET_EXCEEDED")


def _body_sha(entry: Mapping[str, Any]) -> str:
    return rb._sha256(entry["body"].encode("utf-8"))


class Permissions:
    def __init__(self, api: store.Api):
        self.api, self.cache = api, {}

    def can_write(self, login: str) -> bool:
        if login not in self.cache:
            if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", login):
                self.cache[login] = False
            else:
                try:
                    value = self.api.call("GET", f"collaborators/{login}/permission")
                    self.cache[login] = (value or {}).get("permission") in WRITE_PERMISSIONS
                except store.ApiError:
                    self.cache[login] = False
        return self.cache[login]


def eligible(entry: Mapping[str, Any], permissions: Permissions) -> bool:
    return (bool(DISPATCH_LINE.search(entry["body"])) and entry["user"]["login"] not in BOT_AUTHORS
            and permissions.can_write(entry["user"]["login"]))


def _key_comments(bodies: Mapping[int, Mapping[str, Any]], key: str) -> list[Mapping[str, Any]]:
    line = re.compile(rf"(?m)^{re.escape(KEY_LINE)}{key}\s*$")
    return [entry for _, entry in sorted(bodies.items())
            if entry["user"]["login"] in BOT_AUTHORS and line.search(entry["body"])]


def _run_receipt(bodies: Mapping[int, Mapping[str, Any]], key: str) -> tuple[Mapping[str, Any], int] | None:
    for entry in _key_comments(bodies, key):
        if entry["body"].split("\n", 1)[0].strip() == RUN_MARKER:
            match = re.search(r"(?m)^run_id: ([1-9][0-9]{0,19})\s*$", entry["body"])
            if match:
                return entry, int(match.group(1))
    return None


def verify(api: store.Api, *, issue: int, identifier: int, record: Mapping[str, Any],
           bodies: Mapping[int, Mapping[str, Any]]) -> dict[str, Any]:
    """Independent effect verification for one dispatched obligation."""
    key = record["key"]
    receipt = _run_receipt(bodies, key)
    if receipt is None:
        raise CycleHold("RUN_RECEIPT_MISSING")
    receipt_comment, run_id = receipt
    try:
        run = api.call("GET", f"actions/runs/{run_id}")
    except store.ApiError:
        raise CycleHold("RUN_UNREADABLE") from None
    if (run.get("path") != CLAUDE_WORKFLOW or run.get("event") != "repository_dispatch"
            or run.get("status") != "completed" or run.get("conclusion") != "success"
            or run.get("head_sha") != record["head"]):
        raise CycleHold("RUN_NOT_BOUND_OR_NOT_SUCCESSFUL")
    effects: list[dict[str, Any]] = []
    for entry in _key_comments(bodies, key):
        if entry["id"] != receipt_comment["id"]:
            effects.append({"kind": "comment", "id": entry["id"], "body_sha256": _body_sha(entry)})
    branch = f"qikvrt/obligation/{key[:16]}"
    try:
        ref = api.call("GET", f"git/ref/heads/{branch}")
    except store.ApiError as exc:
        if exc.status != 404:
            raise CycleHold("EFFECT_BRANCH_UNREADABLE") from None
        ref = None
    if ref is not None:
        commit_sha = store._sha((ref.get("object") or {}).get("sha"))
        commit = api.call("GET", f"git/commits/{commit_sha}")
        if f"{KEY_LINE}{key}" not in str(commit.get("message", "")):
            raise CycleHold("EFFECT_COMMIT_NOT_BOUND_TO_KEY")
        effects.append({"kind": "commit", "branch": branch, "commit": commit_sha,
                        "tree": store._sha((commit.get("tree") or {}).get("sha"))})
    if not effects:
        raise CycleHold("EFFECT_MISSING")
    evidence = {"schema": "qikvrt_dispatch_effect_evidence_v1", "issue": issue, "obligation": identifier,
                "obligation_body_sha256": record["body_sha256"], "key": key, "head": record["head"],
                "tree": record["tree"], "run": {"id": run_id, "path": run["path"], "event": run["event"],
                                               "conclusion": run["conclusion"], "head_sha": run["head_sha"]},
                "run_receipt": {"id": receipt_comment["id"], "body_sha256": _body_sha(receipt_comment)},
                "effects": effects}
    return {"evidence": evidence, "evidence_sha256": rb._sha256(rb._canonical(evidence))}


def cycle(api: store.Api, *, repository: str, issue: int, local: Path, head: str, tree: str,
          now: datetime, max_dispatches: int = 1) -> dict[str, Any]:
    """One bounded pass; every change is persisted by one CAS-PUSH II."""
    pulled = store.pull(api, repository=repository, issue=issue, local=local)
    if not pulled["present"]:
        raise CycleHold("CHECKPOINT_ABSENT")
    bodies = load_bodies(api, repository, issue)
    permissions = Permissions(api)
    with rb.checkpoint_lock(local):
        checkpoint = rb.load_checkpoint(local, repository, issue)
        verified, holds, dispatched_now = [], {}, []
        # VERIFY + ACK for every dispatched, still pending obligation.
        for key_id, record in sorted(checkpoint["dispatched"].items(), key=lambda item: int(item[0])):
            if checkpoint["pending"].get(key_id) != record["body_sha256"]:
                continue
            try:
                result = verify(api, issue=issue, identifier=int(key_id), record=record, bodies=bodies)
            except CycleHold as exc:
                holds[key_id] = str(exc)
                continue
            rb._acknowledge_unlocked(repository=repository, issue=issue, checkpoint_path=local,
                                     identifier=int(key_id), body_sha256=record["body_sha256"],
                                     evidence_sha256=result["evidence_sha256"])
            checkpoint = rb.load_checkpoint(local, repository, issue)
            verified.append({"id": int(key_id), **result})
        # DISPATCH the lowest eligible pending obligations not yet dispatched for this body.
        candidates = []
        for key_id, digest in sorted(checkpoint["pending"].items(), key=lambda item: int(item[0])):
            entry = bodies.get(int(key_id))
            previous = checkpoint["dispatched"].get(key_id)
            if entry is None or _body_sha(entry) != digest or (previous and previous["body_sha256"] == digest):
                continue
            if eligible(entry, permissions):
                candidates.append((key_id, digest))
        for key_id, digest in candidates[:max_dispatches]:
            key = idempotency_key(issue, int(key_id), digest, head, tree)
            try:
                api.call("POST", "dispatches", {"event_type": "claude", "client_payload": {
                    "issue": issue, "obligation": int(key_id), "body_sha256": digest,
                    "head": head, "tree": tree, "key": key}})
            except store.ApiError:
                holds[key_id] = "DISPATCH_NOT_CONFIRMED"
                continue
            checkpoint["dispatched"][key_id] = {"key": key, "body_sha256": digest, "head": head, "tree": tree}
            dispatched_now.append({"id": int(key_id), "key": key})
        rb.save_checkpoint(local, checkpoint)
    persisted = store.push(api, repository=repository, issue=issue, local=local, expected=pulled["commit"])
    successor = candidates[max_dispatches][0] if len(candidates) > max_dispatches else None
    return {"schema": "qikvrt_autonomy_cycle_receipt_v1", "state": "CYCLE_PERSISTED", "observed_at": rb._iso(now),
            "commit": persisted["commit"], "head": head, "tree": tree, "verified": verified,
            "dispatched": dispatched_now, "holds": holds,
            "successor": None if successor is None else int(successor), "effect_ack_done": False}


def receive(api: store.Api, *, repository: str, payload: Any, main_head: str) -> dict[str, Any]:
    """Receiver-side validation inside claude.yml before any cognitive call.

    Re-derives everything from the Authority; the payload is only a pointer.
    Returns the bounded prompt, or a typed refusal (``state`` != ``ACCEPTED``).
    """
    fields = {"issue", "obligation", "body_sha256", "head", "tree", "key"}
    if not isinstance(payload, Mapping) or set(payload) != fields:
        raise CycleHold("PAYLOAD_FIELDS_INVALID")
    issue, identifier = payload["issue"], payload["obligation"]
    if type(issue) is not int or type(identifier) is not int or issue <= 0 or identifier <= 0:
        raise CycleHold("PAYLOAD_IDS_INVALID")
    key = idempotency_key(issue, identifier, str(payload["body_sha256"]), str(payload["head"]), str(payload["tree"]))
    if key != payload["key"]:
        raise CycleHold("PAYLOAD_KEY_MISMATCH")
    if payload["head"] != main_head:
        raise CycleHold("PAYLOAD_HEAD_NOT_CURRENT_MAIN")
    bodies = load_bodies(api, repository, issue)
    entry = bodies.get(identifier)
    if entry is None or _body_sha(entry) != payload["body_sha256"]:
        raise CycleHold("OBLIGATION_NOT_FOUND_OR_CHANGED")
    if not eligible(entry, Permissions(api)):
        raise CycleHold("OBLIGATION_NOT_ELIGIBLE")
    if _run_receipt(bodies, key) is not None:
        return {"state": "ALREADY_ANSWERED", "key": key}
    branch = f"qikvrt/obligation/{key[:16]}"
    prompt = (
        f"Du bist der Claude-Knoten von QIK-VRT, nativ aus dem Workflow aufgerufen (keine Chat-Sitzung). "
        f"Bearbeite ausschliesslich die Verpflichtung in Kommentar {identifier} von Issue #{issue} "
        f"(gespeicherter Body-SHA-256 {payload['body_sha256']}, main HEAD {payload['head']}, TREE {payload['tree']}). "
        f"Lies den Kommentar selbst. Aendere main nicht und gib keine Writer-Zulassung. "
        f"Ist eine Codeaenderung noetig, committe sie ausschliesslich auf den Branch {branch}; jede Commit-Message "
        f"enthaelt die Zeile '{KEY_LINE}{key}'. Antworte in Issue #{issue} mit genau einem Kommentar, dessen erste "
        f"Zeile QIKVRT_DISPATCH_ANSWER_V1 ist und der die Zeile '{KEY_LINE}{key}' enthaelt; nenne dort, was du "
        f"tatsaechlich ausgefuehrt und geprueft hast, und kennzeichne ihn als maschinellen Beleg."
    )
    return {"state": "ACCEPTED", "key": key, "issue": issue, "obligation": identifier, "branch": branch,
            "prompt": prompt}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("cycle")
    run.add_argument("--repository", required=True)
    run.add_argument("--issue", type=int, required=True)
    run.add_argument("--local", type=Path, required=True)
    run.add_argument("--head", required=True)
    run.add_argument("--tree", required=True)
    accept = commands.add_parser("receive")
    accept.add_argument("--repository", required=True)
    accept.add_argument("--payload-file", type=Path, required=True)
    accept.add_argument("--main-head", required=True)
    args = parser.parse_args(argv)
    try:
        api = store.GhApi(args.repository)
        if args.command == "cycle":
            result = cycle(api, repository=args.repository, issue=args.issue, local=args.local,
                           head=store._sha(args.head), tree=store._sha(args.tree), now=datetime.now(timezone.utc))
        else:
            result = receive(api, repository=args.repository, payload=json.loads(args.payload_file.read_bytes()),
                             main_head=store._sha(args.main_head))
    except (CycleHold, store.RefStoreHold, rb.ReadbackHold, ValueError) as exc:
        result = {"state": "HOLD", "reason": str(exc), "effect_ack_done": False}
    sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    return 0 if result["state"] not in {"HOLD"} else rb.HOLD_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
