#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""DISPATCH -> RECEIVE -> VERIFY -> ACK -> CONTINUE for durable obligations of one work item.

Generalprobe QIKVRT_INTRINSIC_AUTONOMY_ACCEPTANCE_20261222_V1 (#765 7948667633),
revised for QIKVRT_GENERAL_REHEARSAL_PREMERGE_REVIEW_20261222_V1 (#765 7949193508).

Eligibility
    The comment contains the line ``QIKVRT_DISPATCH: claude`` and its GitHub
    ``author_association`` is OWNER, MEMBER or COLLABORATOR (on this personal
    repository every collaborator has push access). Bots never qualify.

Finding (1) - intent before effect, reconcile, bounded retry
    A dispatch INTENT {key, body, head, tree, attempt, intended_at} is CAS-pushed
    into the durable checkpoint BEFORE the repository_dispatch POST. The key
    sha256(issue|id|body|head|tree) is the stable identity of the obligation at
    that trusted main state. Every later pass reconciles: a verified run ->
    ACK; a failed run, or no run receipt in time -> re-dispatch with attempt+1
    (a new HEAD gives a new key) after a gap that doubles with every attempt.
    The new intent is stored before the dispatch, i.e. the timer is rearmed
    before the work. A superseded attempt cannot publish.

Finding (2) - RECEIVE binds payload to HEAD, TREE, durable intent, work item.

Finding (3)/(5) - VERIFY
    * run receipt: first line ``QIKVRT_DISPATCH_RUN_V1`` by github-actions[bot],
      header lines key / run_id / run_attempt / dispatch_attempt;
    * the run (API, exact attempt): claude.yml, event repository_dispatch,
      conclusion success, head_sha == intent HEAD, triggering actor
      github-actions[bot], created after the intent;
    * the receipt names one ``QIKVRT_DISPATCH_ANSWER_V1`` comment by id and
      SHA-256; that answer satisfies the predicate the obligation declares
      (``QIKVRT_EXPECT: answer`` default, ``digest`` or ``commit``). A commit
      lives on its own per-attempt branch with the intent HEAD as only parent;
    * the evidence RECORD itself is stored in the checkpoint with the ACK
      (one CAS-push); its SHA-256 is the ack's evidence digest.

Finding (4) - the model runs in a read-only job; a deterministic publisher job
    (``publish``) posts the answer, pushes only the obligation branch and writes
    the run receipt last.

Review of PR #791 at e17b5b04 (R1-R4), see docs/QIKVRT_ROUNDTRIP_PROTOCOL_V1.md
    R1  ``receive`` answers ALREADY_ANSWERED only if ``assess`` VERIFIES. An
        answer whose run failed after publication is adopted by a new receipt
        (RECONCILE) instead of being produced twice.
    R2  ``publish`` re-reads the durable intent (key AND attempt) and, for a
        commit, current main and the paths the obligation allows.
    R3  ``QIKVRT_EXPECT: digest`` has a predicate the verifier computes itself.
        For ``answer`` the evidence says ``provenance_only``. A commit is bound
        to its patch digest, run attempt and changed paths.
    R4  the dispatch attempt is part of payload, documents, commit and evidence.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_watchdog_checkpoint_ref as store  # noqa: E402
from tools import qikvrt_watchdog_readback as rb  # noqa: E402

DISPATCH_LINE = re.compile(r"(?m)^QIKVRT_DISPATCH: claude\s*$")
EXPECT_LINE = re.compile(r"(?m)^QIKVRT_EXPECT: (answer|digest|commit)\s*$")
ALLOW_LINE = re.compile(r"(?m)^QIKVRT_ALLOW_PATH: (\S+)\s*$")
DIGEST_LINE = "QIKVRT_DIGEST_ACK: "
SEMANTICS = {"answer": "provenance_only", "digest": "digest_recomputed_by_verifier",
             "commit": "commit_binding_and_paths_only"}
# Never writable through an obligation, whatever it allows.
PROTECTED = (".github/", ".git", "policy/", "state/", "AI", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
             "tools/qikvrt_autonomy_cycle.py", "tools/qikvrt_watchdog_")
RUN_MARKER = "QIKVRT_DISPATCH_RUN_V1"
ANSWER_MARKER = "QIKVRT_DISPATCH_ANSWER_V1"
KEY_LINE = "QIKVRT_DISPATCH_KEY: "
BOT = "github-actions[bot]"
TRUSTED_ASSOCIATIONS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
CLAUDE_WORKFLOW = ".github/workflows/claude.yml"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
# Widening waits (docs/QIKVRT_WIDENING_WAIT_V1.md): attempt n waits base * 2^(n-1). There is
# no last attempt, so no durable obligation is ever abandoned; n attempts span ~2^n * base.
RETRY_AFTER = timedelta(minutes=45)      # no receipt; exceeds the think + publish timeouts
FAILURE_RETRY_AFTER = timedelta(minutes=5)
FIRST_LOOK = timedelta(minutes=1)        # see next_look
MAX_DOUBLINGS = 20                       # arithmetic guard only (45 min * 2^20 is ~90 years)
# Missing model access is a precondition, not a fault of the obligation: identical calls cannot
# succeed until it changes, and widening would delay the resumption after it does by days.
# One preflight-only probe per hour (seconds, no model call) is the bounded resumption path
# (docs/QIKVRT_STORM_NOOP_CREDENTIAL_HOLD_20261223.md).
CREDENTIAL_PROBE_AFTER = timedelta(minutes=60)
CREDENTIAL_STEP = "Model credential present"
CREDENTIAL_HOLD = "HOLD_MODEL_CREDENTIAL_ABSENT"
MAX_ANSWER_BYTES = 60_000
MAX_PATCH_BYTES = 1_000_000
MAX_COMPARE_FILES = 300  # GitHub truncates the compare file list here


class CycleHold(RuntimeError):
    """Typed, non-terminal stop for one obligation or the whole pass."""


def idempotency_key(issue: int, identifier: int, body_sha256: str, head: str, tree: str) -> str:
    if not (HEX64.fullmatch(body_sha256) and HEX40.fullmatch(head) and HEX40.fullmatch(tree)):
        raise CycleHold("KEY_INPUT_INVALID")
    return rb._sha256(f"{issue}|{identifier}|{body_sha256}|{head}|{tree}".encode("ascii"))


def load_bodies(api: store.Api, repository: str, issue: int, max_pages: int = rb.MAX_PAGES) -> dict[int, dict[str, Any]]:
    """All comment bodies of the work item, read in full for this pass."""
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


def due_at(record: Mapping[str, Any], base: timedelta) -> datetime:
    return rb._time(record["intended_at"], "intended_at") + base * 2 ** min(record["attempt"] - 1, MAX_DOUBLINGS)


def next_look(record: Mapping[str, Any], due: datetime, now: datetime) -> datetime:
    """When to look at a dispatched run that has not been decided yet.

    GitHub reports no completion for a run started with the workflow token (0 of 500 observed on
    2026-12-23), so its end is never an event here. The run state is durable, hence a widening
    look loses nothing: 1, 2, 4, 8 ... minutes after the dispatch, at the latest when due."""
    elapsed = now - rb._time(record["intended_at"], "intended_at")
    return min(due, now + max(FIRST_LOOK, elapsed)) if due > now else now


def retry_due(record: Mapping[str, Any], base: timedelta, now: datetime) -> bool:
    return now >= due_at(record, base)


def run_title(key: str, attempt: int) -> str:
    """Must equal ``run-name`` in claude.yml; it binds a run without receipt to its intent."""
    return f"claude obligation {key} d{attempt}"


def _completed_runs(api: store.Api, record: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Native runs for exactly this key and attempt, if all of them have completed; else []."""
    try:
        runs = api.call("GET", "actions/workflows/claude.yml/runs?event=repository_dispatch&per_page=50")["workflow_runs"]
        mine = [run for run in runs if run.get("display_title") == run_title(record["key"], record["attempt"])
                and _run_bound(run, record, {"run_attempt": run.get("run_attempt"),
                                             "dispatch_attempt": record["attempt"]})]
    except (store.ApiError, KeyError, TypeError, AttributeError):
        return []
    return mine if mine and all(run.get("status") == "completed" for run in mine) else []


def ended_without_receipt(api: store.Api, record: Mapping[str, Any]) -> bool:
    """A native run for exactly this key and attempt has completed, yet no receipt exists.

    Only shortens the wait. It is never evidence for an effect, and an unreadable
    inventory simply leaves the longer no-receipt gap in force."""
    return bool(_completed_runs(api, record))


def credential_absent(api: store.Api, record: Mapping[str, Any]) -> bool:
    """Every completed run of this attempt stopped at the credential preflight, before admission.

    Unreadable jobs never classify a failure as missing access: the general path stays in force."""
    runs = _completed_runs(api, record)
    if not runs:
        return False
    try:
        for run in runs:
            jobs = api.call("GET", f"actions/runs/{int(run['id'])}/attempts/{int(run['run_attempt'])}/jobs")["jobs"]
            stopped = [job for job in jobs if any(
                step.get("name") == CREDENTIAL_STEP and step.get("conclusion") == "failure"
                for step in job.get("steps") or [])]
            if not stopped:
                return False
    except (store.ApiError, KeyError, TypeError, ValueError, AttributeError):
        return False
    return True


def _body_sha(entry: Mapping[str, Any]) -> str:
    return rb._sha256(entry["body"].encode("utf-8"))


def _lines(body: str) -> list[str]:
    return [line.rstrip() for line in body.split("\n")]


def eligible(entry: Mapping[str, Any]) -> bool:
    login = entry["user"]["login"]
    return (bool(DISPATCH_LINE.search(entry["body"])) and not login.endswith("[bot]")
            and entry.get("author_association") in TRUSTED_ASSOCIATIONS)


def expected_effect(entry: Mapping[str, Any]) -> str:
    match = EXPECT_LINE.search(entry["body"])
    return match.group(1) if match else "answer"


def _field(lines: list[str], name: str) -> str | None:
    values = [line[len(name) + 2:] for line in lines if line.startswith(name + ": ")]
    return values[0] if len(values) == 1 else None


def allowed_paths(entry: Mapping[str, Any]) -> list[str]:
    paths = ALLOW_LINE.findall(entry["body"])
    for path in paths:
        if path.startswith("/") or "\\" in path or any(part in {"", ".", ".."} for part in path.rstrip("/").split("/")):
            raise CycleHold("ALLOWED_PATH_INVALID")
    return paths


def path_permitted(path: str, allowed: list[str]) -> bool:
    if path.startswith(PROTECTED):
        return False
    return any(path.startswith(a) if a.endswith("/") else path == a for a in allowed)


def _header(body: str) -> list[str]:
    """Publisher-written part only: text after the first '---' line comes from the model."""
    lines = _lines(body)
    return lines[:lines.index("---")] if "---" in lines else lines


def _bot_documents(bodies: Mapping[int, Mapping[str, Any]], marker: str, key: str,
                   max_attempt: int) -> list[dict[str, Any]]:
    """Bot comments whose FIRST line is the marker and whose header binds key, run and attempt."""
    found = []
    for identifier, entry in sorted(bodies.items()):
        lines = _header(entry["body"])
        if entry["user"]["login"] != BOT or not lines or lines[0] != marker or f"{KEY_LINE}{key}" not in lines:
            continue
        numbers = [_field(lines, name) for name in ("run_id", "run_attempt", "dispatch_attempt")]
        if not all(n and n.isdigit() for n in numbers) or not 1 <= int(numbers[2]) <= max_attempt:
            continue
        found.append({"id": identifier, "run_id": int(numbers[0]), "run_attempt": int(numbers[1]),
                      "dispatch_attempt": int(numbers[2]), "body_sha256": _body_sha(entry), "lines": lines})
    return found


def _read_run(api: store.Api, document: Mapping[str, Any]) -> Any:
    return api.call("GET", f"actions/runs/{document['run_id']}/attempts/{document['run_attempt']}")


def _run_bound(run: Mapping[str, Any], record: Mapping[str, Any], document: Mapping[str, Any]) -> bool:
    """The run is the natively dispatched one; says nothing about its conclusion."""
    try:
        created = rb._time(run.get("created_at"), "run_created_at")
    except rb.ReadbackHold:
        return False
    return (run.get("path") == CLAUDE_WORKFLOW and run.get("event") == "repository_dispatch"
            and run.get("head_sha") == record["head"] and run.get("run_attempt") == document["run_attempt"]
            and (run.get("triggering_actor") or {}).get("login") == BOT
            and (document["dispatch_attempt"] < record["attempt"]
                 or created >= rb._time(record["intended_at"], "intended_at")))


def _commit_effect(api: store.Api, key: str, record: Mapping[str, Any], answer: Mapping[str, Any],
                   allowed: list[str]) -> Any:
    branch, claimed, patch = (_field(answer["lines"], n) for n in ("effect_branch", "effect_commit", "patch_sha256"))
    if (not branch or branch != effect_branch(key, answer["dispatch_attempt"], answer["run_id"], answer["run_attempt"])
            or not HEX40.fullmatch(claimed or "") or not HEX64.fullmatch(patch or "")):
        return "EFFECT_COMMIT_MISSING"
    try:
        ref = api.call("GET", f"git/ref/heads/{branch}")
        commit_sha = store._sha((ref.get("object") or {}).get("sha"))
        commit = api.call("GET", f"git/commits/{commit_sha}")
        files = api.call("GET", f"compare/{record['head']}...{commit_sha}").get("files")
    except store.ApiError:
        return "EFFECT_COMMIT_MISSING"
    lines = _lines(str(commit.get("message", "")))
    parents = [p.get("sha") for p in commit.get("parents", [])]
    if (commit_sha != claimed or parents != [record["head"]]
            or not set(commit_lines(key, answer, patch)) <= set(lines)):
        return "EFFECT_COMMIT_NOT_BOUND"
    if not isinstance(files, list) or not 0 < len(files) < MAX_COMPARE_FILES:
        return "EFFECT_PATHS_UNVERIFIABLE"
    paths = sorted({f[n] for f in files for n in ("filename", "previous_filename") if f.get(n)})
    if not all(path_permitted(path, allowed) for path in paths):
        return "EFFECT_PATH_NOT_ALLOWED"
    return {"kind": "commit", "branch": branch, "commit": commit_sha, "patch_sha256": patch, "paths": paths,
            "tree": store._sha((commit.get("tree") or {}).get("sha"))}


def effect_branch(key: str, dispatch_attempt: int, run_id: int, run_attempt: int) -> str:
    """One branch per attempt and run: a retry can never collide with an unadopted predecessor."""
    return f"qikvrt/obligation/{key[:16]}-d{dispatch_attempt}-r{run_id}.{run_attempt}"


def commit_lines(key: str, run: Mapping[str, Any], patch_sha256: str) -> list[str]:
    return [f"{KEY_LINE}{key}", f"run_id: {run['run_id']}", f"run_attempt: {run['run_attempt']}",
            f"dispatch_attempt: {run['dispatch_attempt']}", f"patch_sha256: {patch_sha256}"]


def digest_ack(identifier: int, body_sha256: str, head: str) -> str:
    return f"{DIGEST_LINE}{identifier} {body_sha256} {head}"


def _answer_effects(api: store.Api, *, identifier: int, record: Mapping[str, Any], obligation: Mapping[str, Any],
                    bodies: Mapping[int, Mapping[str, Any]], answer: Mapping[str, Any]) -> Any:
    """Obligation-specific predicate on one published answer: effects, or a failure reason."""
    kind = expected_effect(obligation)
    effects = [{"kind": "answer", "id": answer["id"], "body_sha256": answer["body_sha256"],
                "run_id": answer["run_id"], "run_attempt": answer["run_attempt"],
                "dispatch_attempt": answer["dispatch_attempt"]}]
    if kind == "digest":
        content = _lines(bodies[answer["id"]]["body"])[len(answer["lines"]) + 1:]
        claims = [line for line in content if line.startswith(DIGEST_LINE)]
        if claims != [digest_ack(identifier, _body_sha(obligation), record["head"])]:
            return "EFFECT_PREDICATE_FAILED"
    if kind == "commit":
        effect = _commit_effect(api, record["key"], record, answer, allowed_paths(obligation))
        if isinstance(effect, str):
            return effect
        effects.append(effect)
    return effects


def assess(api: store.Api, *, issue: int, identifier: int, record: Mapping[str, Any],
           obligation: Mapping[str, Any], bodies: Mapping[int, Mapping[str, Any]],
           now: datetime) -> dict[str, Any]:
    """VERIFIED (with evidence), RETRY (with reason) or WAIT for one dispatched obligation.

    A receipt of an earlier attempt may still verify, but its failure never
    counts against the current attempt."""
    key, failures, waiting = record["key"], [], None
    answers = {str(a["id"]): a for a in _bot_documents(bodies, ANSWER_MARKER, key, record["attempt"])}
    for receipt in _bot_documents(bodies, RUN_MARKER, key, record["attempt"]):
        current = receipt["dispatch_attempt"] == record["attempt"]
        reason = None
        try:
            run = _read_run(api, receipt)
        except store.ApiError:
            waiting = "RUN_UNREADABLE" if current else waiting
            continue
        if _run_bound(run, record, receipt) and run.get("status") != "completed":
            waiting = "RUN_STILL_COMPLETING"
            continue
        answer = answers.get(_field(receipt["lines"], "answer_id"))
        if not _run_bound(run, record, receipt) or run.get("conclusion") != "success":
            reason = "RUN_NOT_BOUND_OR_NOT_SUCCESSFUL"
        elif answer is None or answer["body_sha256"] != _field(receipt["lines"], "answer_sha256"):
            reason = "ANSWER_MISSING_OR_AMBIGUOUS"
        else:
            same_run = (answer["run_id"], answer["run_attempt"]) == (receipt["run_id"], receipt["run_attempt"])
            try:
                if not same_run and not _run_bound(_read_run(api, answer), record, answer):
                    reason = "ANSWER_RUN_NOT_BOUND"
            except store.ApiError:
                waiting = "RUN_UNREADABLE" if current else waiting
                continue
            if reason is None:
                effects = _answer_effects(api, identifier=identifier, record=record, obligation=obligation,
                                          bodies=bodies, answer=answer)
                reason = effects if isinstance(effects, str) else None
        if reason is not None:
            if current:
                failures.append(reason)
            continue
        kind = expected_effect(obligation)
        evidence = {"schema": "qikvrt_dispatch_effect_evidence_v3", "issue": issue, "obligation": identifier,
                    "obligation_body_sha256": record["body_sha256"], "expected_effect": kind,
                    "semantics": SEMANTICS[kind], "key": key, "attempt": record["attempt"],
                    "receipt_attempt": receipt["dispatch_attempt"], "head": record["head"], "tree": record["tree"],
                    "intended_at": record["intended_at"],
                    "run": {"id": receipt["run_id"], "attempt": receipt["run_attempt"], "path": run["path"],
                            "event": run["event"], "conclusion": run["conclusion"], "head_sha": run["head_sha"],
                            "created_at": run["created_at"], "triggering_actor": BOT},
                    "run_receipt": {"id": receipt["id"], "body_sha256": receipt["body_sha256"]},
                    "effects": effects}
        return {"state": "VERIFIED", "evidence": evidence, "evidence_sha256": rb._sha256(rb._canonical(evidence))}
    if not failures and waiting is None and credential_absent(api, record):
        due = rb._time(record["intended_at"], "intended_at") + CREDENTIAL_PROBE_AFTER
        return {"state": "RETRY" if now >= due else "BACKOFF", "reason": CREDENTIAL_HOLD, "due_at": rb._iso(due)}
    if not failures and waiting is None and not retry_due(record, RETRY_AFTER, now) \
            and ended_without_receipt(api, record):
        failures.append("RUN_ENDED_WITHOUT_RECEIPT")
    if failures:
        return {"state": "RETRY" if retry_due(record, FAILURE_RETRY_AFTER, now) else "BACKOFF",
                "reason": failures[-1]}
    if retry_due(record, RETRY_AFTER, now):
        return {"state": "RETRY", "reason": waiting or "NO_RUN_RECEIPT_IN_TIME"}
    return {"state": "WAIT", "reason": waiting or "AWAITING_RUN"}


def adoptable(api: store.Api, *, identifier: int, record: Mapping[str, Any], obligation: Mapping[str, Any],
              bodies: Mapping[int, Mapping[str, Any]]) -> dict[str, Any] | None:
    """Oldest published answer that satisfies the predicate although its run did not finish the receipt."""
    for answer in _bot_documents(bodies, ANSWER_MARKER, record["key"], record["attempt"]):
        try:
            run = _read_run(api, answer)
        except store.ApiError:
            continue
        if run.get("status") == "completed" and _run_bound(run, record, answer) and not isinstance(
                _answer_effects(api, identifier=identifier, record=record, obligation=obligation,
                                bodies=bodies, answer=answer), str):
            return answer
    return None


def plan(api: store.Api, *, issue: int, checkpoint: Mapping[str, Any], bodies: Mapping[int, Mapping[str, Any]],
         head: str, tree: str, now: datetime, max_dispatches: int = 1) -> dict[str, Any]:
    """Decision step on a loaded checkpoint: acks, new intents, holds, successor."""
    verified, holds, retry, alarms = [], {}, set(), []
    for key_id, record in sorted(checkpoint["dispatched"].items(), key=lambda item: int(item[0])):
        if checkpoint["pending"].get(key_id) != record["body_sha256"]:
            continue
        obligation = bodies.get(int(key_id))
        if obligation is None or _body_sha(obligation) != record["body_sha256"]:
            holds[key_id] = "OBLIGATION_NOT_FOUND_OR_CHANGED"
            continue
        outcome = assess(api, issue=issue, identifier=int(key_id), record=record, obligation=obligation,
                         bodies=bodies, now=now)
        if outcome["state"] == "VERIFIED":
            verified.append({"id": int(key_id), "body_sha256": record["body_sha256"], **outcome})
        else:
            holds[key_id] = outcome["reason"]
            if outcome["state"] == "RETRY":
                retry.add(key_id)
            elif "due_at" in outcome:
                alarms.append(rb._time(outcome["due_at"], "due_at"))
            else:
                alarms.append(due_at(record, FAILURE_RETRY_AFTER) if outcome["state"] == "BACKOFF"
                              else next_look(record, due_at(record, RETRY_AFTER), now))
    acked_now = {str(v["id"]) for v in verified}
    candidates = []
    for key_id, digest in sorted(checkpoint["pending"].items(), key=lambda item: int(item[0])):
        entry = bodies.get(int(key_id))
        if key_id in acked_now or entry is None or _body_sha(entry) != digest or not eligible(entry):
            continue
        if expected_effect(entry) == "commit":
            try:
                reason = None if allowed_paths(entry) else "COMMIT_OBLIGATION_WITHOUT_ALLOWED_PATHS"
            except CycleHold as exc:
                reason = str(exc)
            if reason:  # holds this obligation only, never the whole pass
                holds[key_id] = reason
                continue
        previous = checkpoint["dispatched"].get(key_id)
        if previous is None or previous["body_sha256"] != digest:
            candidates.append((key_id, digest, 1))
        elif key_id in retry:
            candidates.append((key_id, digest, previous["attempt"] + 1))
    intents = [{"id": int(key_id), "record": {
        "key": idempotency_key(issue, int(key_id), digest, head, tree), "body_sha256": digest,
        "head": head, "tree": tree, "attempt": attempt, "intended_at": rb._iso(now)}}
        for key_id, digest, attempt in candidates[:max_dispatches]]
    alarms += [next_look(intent["record"], due_at(intent["record"], RETRY_AFTER), now) for intent in intents]
    if len(candidates) > max_dispatches:
        alarms.append(now)  # further work is ready: continue at once, not on a clock
    successor = int(candidates[max_dispatches][0]) if len(candidates) > max_dispatches else None
    return {"verified": verified, "intents": intents, "holds": holds, "successor": successor,
            "wake_at": rb._iso(min(alarms)) if alarms else None}


def cycle(api: store.Api, *, repository: str, issue: int, local: Path, head: str, tree: str,
          now: datetime, max_dispatches: int = 1) -> dict[str, Any]:
    """Reconcile, ACK with stored evidence and intent in ONE CAS-push; only then dispatch."""
    pulled = store.pull(api, repository=repository, issue=issue, local=local)
    if not pulled["present"]:
        raise CycleHold("CHECKPOINT_ABSENT")
    bodies = load_bodies(api, repository, issue)
    with rb.checkpoint_lock(local):
        checkpoint = rb.load_checkpoint(local, repository, issue)
        decision = plan(api, issue=issue, checkpoint=checkpoint, bodies=bodies, head=head, tree=tree,
                        now=now, max_dispatches=max_dispatches)
        for item in decision["verified"]:
            key = str(item["id"])
            del checkpoint["pending"][key]
            checkpoint["acked"][key] = {"body_sha256": item["body_sha256"], "evidence_sha256": item["evidence_sha256"]}
            checkpoint["evidence"][key] = item["evidence"]
        for intent in decision["intents"]:
            checkpoint["dispatched"][str(intent["id"])] = intent["record"]
        rb.save_checkpoint(local, rb.validate_checkpoint(checkpoint, repository, issue))
    persisted = store.push(api, repository=repository, issue=issue, local=local, expected=pulled["commit"])
    dispatched, holds = [], dict(decision["holds"])
    for intent in decision["intents"]:
        record = intent["record"]
        try:
            api.call("POST", "dispatches", {"event_type": "claude", "client_payload": {
                "issue": issue, "obligation": intent["id"], "body_sha256": record["body_sha256"],
                "head": record["head"], "tree": record["tree"], "key": record["key"],
                "attempt": record["attempt"]}})
            dispatched.append({"id": intent["id"], "key": record["key"], "attempt": record["attempt"]})
        except store.ApiError:
            holds[str(intent["id"])] = "DISPATCH_NOT_CONFIRMED_INTENT_DURABLE"
    return {"schema": "qikvrt_autonomy_cycle_receipt_v2", "state": "CYCLE_PERSISTED", "observed_at": rb._iso(now),
            "commit": persisted["commit"], "head": head, "tree": tree,
            "verified": [{"id": v["id"], "evidence_sha256": v["evidence_sha256"]} for v in decision["verified"]],
            "dispatched": dispatched, "holds": holds, "successor": decision["successor"],
            "wake_at": decision["wake_at"], "effect_ack_done": False}


def admitted_intent(api: store.Api, *, repository: str, issue: int, identifier: int, key: str,
                    attempt: int) -> tuple[dict[str, Any], dict[int, dict[str, Any]], dict[str, Any]]:
    """Fence: exactly this key and attempt is still the durable, pending, unchanged obligation."""
    _, checkpoint = store.read_checkpoint(api, repository=repository, issue=issue)
    record = (checkpoint or {}).get("dispatched", {}).get(str(identifier))
    if (record is None or record["key"] != key
            or checkpoint["pending"].get(str(identifier)) != record["body_sha256"]):
        raise CycleHold("NO_DURABLE_INTENT_FOR_KEY")
    if record["attempt"] != attempt:
        raise CycleHold("DISPATCH_ATTEMPT_SUPERSEDED")
    bodies = load_bodies(api, repository, issue)
    entry = bodies.get(identifier)
    if entry is None or _body_sha(entry) != record["body_sha256"]:
        raise CycleHold("OBLIGATION_NOT_FOUND_OR_CHANGED")
    if not eligible(entry):
        raise CycleHold("OBLIGATION_NOT_ELIGIBLE")
    return record, bodies, entry


def receive(api: store.Api, *, repository: str, payload: Any, main_head: str, main_tree: str,
            work_item: int, now: datetime | None = None) -> dict[str, Any]:
    """Receiver-side admission in the read-only job: the payload is only a pointer."""
    fields = {"issue", "obligation", "body_sha256", "head", "tree", "key", "attempt"}
    if not isinstance(payload, Mapping) or set(payload) != fields:
        raise CycleHold("PAYLOAD_FIELDS_INVALID")
    issue, identifier, attempt = payload["issue"], payload["obligation"], payload["attempt"]
    if any(type(n) is not int or n <= 0 for n in (issue, identifier, attempt)):
        raise CycleHold("PAYLOAD_IDS_INVALID")
    if issue != work_item:
        raise CycleHold("PAYLOAD_NOT_TRUSTED_WORK_ITEM")
    key = idempotency_key(issue, identifier, str(payload["body_sha256"]), str(payload["head"]), str(payload["tree"]))
    if key != payload["key"]:
        raise CycleHold("PAYLOAD_KEY_MISMATCH")
    if payload["head"] != main_head or payload["tree"] != main_tree:
        raise CycleHold("PAYLOAD_NOT_CURRENT_MAIN_HEAD_AND_TREE")
    record, bodies, entry = admitted_intent(api, repository=repository, issue=issue, identifier=identifier,
                                            key=key, attempt=attempt)
    effect = expected_effect(entry)
    common = {"key": key, "issue": issue, "obligation": identifier, "effect": effect, "attempt": attempt,
              "head": payload["head"], "tree": payload["tree"]}
    outcome = assess(api, issue=issue, identifier=identifier, record=record, obligation=entry, bodies=bodies,
                     now=now or datetime.now(timezone.utc))
    if outcome["state"] == "VERIFIED":
        return {"state": "ALREADY_ANSWERED", **common}
    if outcome["reason"] in {"RUN_STILL_COMPLETING", "RUN_UNREADABLE"}:
        raise CycleHold("PRIOR_RUN_UNDECIDED:" + outcome["reason"])
    if adoptable(api, identifier=identifier, record=record, obligation=entry, bodies=bodies):
        return {"state": "RECONCILE", **common}
    task = {
        "answer": "Die erwartete Wirkung ist eine Antwort; aendere keine Dateien ausser qikvrt-dispatch/answer.md. ",
        "digest": "Die erwartete Wirkung ist eine Digest-Quittung: berechne die SHA-256 der Datei "
                  "qikvrt-input/obligation.txt selbst mit sha256sum und schreibe genau eine eigene Zeile der Form "
                  f"'{DIGEST_LINE}{identifier} <sha256> {payload['head']}' in deine Antwort. ",
        "commit": "Die erwartete Wirkung ist eine Codeaenderung: aendere die Dateien direkt im Arbeitsverzeichnis, "
                  "ausschliesslich unter " + ", ".join(allowed_paths(entry)) + ". Committe nicht. ",
    }[effect]
    prompt = (
        f"Du bist der Claude-Knoten von QIK-VRT, nativ aus dem Workflow aufgerufen (keine Chat-Sitzung). "
        f"Bearbeite ausschliesslich die Verpflichtung in Kommentar {identifier} von Issue #{issue} "
        f"(main HEAD {payload['head']}, TREE {payload['tree']}). Ihr unveraenderter Rohtext liegt in "
        f"qikvrt-input/obligation.txt. "
        f"Du hast nur Leserechte; schreibe nichts nach GitHub. Schreibe deine Antwort als Markdown in die Datei "
        f"qikvrt-dispatch/answer.md im Arbeitsverzeichnis (hoechstens {MAX_ANSWER_BYTES} Bytes): was du "
        f"tatsaechlich ausgefuehrt und geprueft hast, ohne Behauptungen darueber hinaus. {task}"
    )
    return {"state": "ACCEPTED", **common, "prompt": prompt, "obligation_text": entry["body"]}


def _apply_and_commit(git: list[str], head: str, patch_path: Path, allowed: list[str], message: str) -> str:
    def output(*args: str) -> str:
        return subprocess.run(git + list(args), check=True, capture_output=True, text=True).stdout
    subprocess.run(git + ["checkout", "-q", "--detach", head], check=True)
    subprocess.run(git + ["apply", "--index", str(patch_path)], check=True)
    fields = output("diff", "--cached", "--raw", "-z", "--no-renames", head).split("\0")[:-1]
    changes = list(zip(fields[::2], fields[1::2]))
    if not changes:
        raise CycleHold("PATCH_WITHOUT_EFFECT")
    for meta, path in changes:
        if meta.split()[1] not in {"100644", "100755", "000000"}:
            raise CycleHold("PATCH_FILE_MODE_REFUSED")
        if not path_permitted(path, allowed):
            raise CycleHold("PATCH_PATH_NOT_ALLOWED")
    subprocess.run(git + ["-c", "user.name=github-actions[bot]",
                          "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                          "commit", "-q", "-m", message], check=True)
    return output("rev-parse", "--verify", "HEAD^{commit}").strip()


def publish(api: store.Api, *, repository: str, issue: int, identifier: int, key: str, attempt: int, run_id: int,
            run_attempt: int, answer_path: Path, patch_path: Path, workdir: Path, token: str,
            reconcile: bool = False) -> dict[str, Any]:
    """Deterministic, scoped publisher: optional obligation branch, answer comment, run receipt LAST."""
    if not HEX64.fullmatch(key) or min(identifier, attempt, run_id, run_attempt) < 1:
        raise CycleHold("PUBLISH_INPUT_INVALID")
    record, bodies, entry = admitted_intent(api, repository=repository, issue=issue, identifier=identifier,
                                            key=key, attempt=attempt)
    effect, head = expected_effect(entry), record["head"]
    run = {"run_id": run_id, "run_attempt": run_attempt, "dispatch_attempt": attempt}
    bound = "".join(f"{line}\n" for line in (f"{KEY_LINE}{key}", f"run_id: {run_id}", f"run_attempt: {run_attempt}",
                                             f"dispatch_attempt: {attempt}", f"head: {head}", f"effect: {effect}"))
    result: dict[str, Any] = {}
    if reconcile:
        adopted = adoptable(api, identifier=identifier, record=record, obligation=entry, bodies=bodies)
        if adopted is None:
            raise CycleHold("NOTHING_TO_RECONCILE")
        answer_id, answer_sha = adopted["id"], adopted["body_sha256"]
        result["adopted"] = True
    else:
        if not answer_path.is_file() or not 0 < answer_path.stat().st_size <= MAX_ANSWER_BYTES:
            raise CycleHold("ANSWER_MISSING_OR_OVERSIZE")
        answer, extra = answer_path.read_text(encoding="utf-8"), ""
        if effect == "commit":
            if not patch_path.is_file() or not 0 < patch_path.stat().st_size <= MAX_PATCH_BYTES:
                raise CycleHold("PATCH_MISSING_OR_OVERSIZE")
            try:
                main_now = store._sha(api.call("GET", "git/ref/heads/main")["object"]["sha"])
            except (store.ApiError, KeyError, TypeError):
                raise CycleHold("PUBLISH_MAIN_UNREADABLE") from None
            if main_now != head:
                raise CycleHold("PUBLISH_MAIN_MOVED")
            patch_sha = rb._sha256(patch_path.read_bytes())
            branch, git = effect_branch(key, attempt, run_id, run_attempt), ["git", "-C", str(workdir)]
            commit = _apply_and_commit(git, head, patch_path, allowed_paths(entry), "qikvrt obligation effect\n\n"
                                       + "\n".join(commit_lines(key, run, patch_sha)) + "\n")
            url = f"https://x-access-token:{token}@github.com/{repository}.git"
            subprocess.run(git + ["push", "-q", url, f"HEAD:refs/heads/{branch}"], check=True)
            extra = f"effect_branch: {branch}\neffect_commit: {commit}\npatch_sha256: {patch_sha}\n"
            result["branch"] = branch
        body = (f"{ANSWER_MARKER}\n\nMaschinelle Antwort des nativ aufgerufenen Claude-Knotens (claude.yml, "
                f"repository_dispatch), veröffentlicht durch den deterministischen Publisher. Keine persönliche "
                f"Erklärung, keine Writer-Zulassung, kein EFFECT_ACK.\n\n{bound}{extra}\n---\n\n{answer}")
        answered = api.call("POST", f"issues/{issue}/comments", {"body": body}) or {}
        answer_id = answered.get("id")
        # The stored bytes decide, not the bytes sent.
        stored = api.call("GET", f"issues/comments/{answer_id}") if type(answer_id) is int else {}
        if not isinstance(stored.get("body"), str):
            raise CycleHold("ANSWER_READBACK_FAILED")
        answer_sha = _body_sha(stored)
    result["answer_comment"] = answer_id
    posted = api.call("POST", f"issues/{issue}/comments", {"body": (
        f"{RUN_MARKER}\n\nMaschineller Laufbeleg (claude.yml, repository_dispatch). Keine persönliche "
        f"Erklärung, keine Writer-Zulassung, kein EFFECT_ACK.\n\n{bound}answer_id: {answer_id}\n"
        f"answer_sha256: {answer_sha}\n")})
    result["run_receipt_comment"] = (posted or {}).get("id")
    return {"state": "PUBLISHED", **result}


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
    accept.add_argument("--main-tree", required=True)
    accept.add_argument("--work-item", type=int, required=True)
    pub = commands.add_parser("publish")
    pub.add_argument("--repository", required=True)
    pub.add_argument("--issue", type=int, required=True)
    pub.add_argument("--key", required=True)
    pub.add_argument("--run-id", type=int, required=True)
    pub.add_argument("--run-attempt", type=int, required=True)
    pub.add_argument("--obligation", type=int, required=True)
    pub.add_argument("--attempt", type=int, required=True)
    pub.add_argument("--reconcile", action="store_true")
    pub.add_argument("--answer", type=Path, required=True)
    pub.add_argument("--patch", type=Path, required=True)
    pub.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        api = store.GhApi(args.repository)
        now = datetime.now(timezone.utc)
        if args.command == "cycle":
            result = cycle(api, repository=args.repository, issue=args.issue, local=args.local,
                           head=store._sha(args.head), tree=store._sha(args.tree), now=now)
        elif args.command == "receive":
            result = receive(api, repository=args.repository, payload=json.loads(args.payload_file.read_bytes()),
                             main_head=store._sha(args.main_head), main_tree=store._sha(args.main_tree),
                             work_item=args.work_item)
        else:
            result = publish(api, repository=args.repository, issue=args.issue, identifier=args.obligation,
                             key=args.key, attempt=args.attempt, run_id=args.run_id, run_attempt=args.run_attempt,
                             reconcile=args.reconcile,
                             answer_path=args.answer, patch_path=args.patch, workdir=args.workdir,
                             token=os.environ.get("GH_TOKEN", ""))
    except (CycleHold, store.RefStoreHold, rb.ReadbackHold, store.ApiError, ValueError,
            subprocess.CalledProcessError) as exc:
        result = {"state": "HOLD", "reason": f"{type(exc).__name__}:{str(exc)[:200]}", "effect_ack_done": False}
    sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    return 0 if result["state"] != "HOLD" else rb.HOLD_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
