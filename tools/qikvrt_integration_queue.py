#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Serialized integration queue for main: one exclusive integration admission at a time.

Why: every merge regenerates the integrity files, so every open pull request conflicts the moment
main moves. With CI qualification (~20 min) as long as the merge cadence of parallel sessions,
whoever turns green first wins and everyone else starts over (observed 23./24.12.2026: five lost
qualifications in a row). GitHub's native merge queue is not available for repositories owned by
a user account. This queue serializes main promotion instead (docs/QIKVRT_INTEGRATION_QUEUE.md).

Model. One branch, qikvrt/integration-queue, points at a commit whose message is the canonical
JSON state {queue: [...], lease: {...} | null, epoch}. Every change is a new commit whose parent is
the state it was derived from, published fast-forward-only: two writers derived from the same
state cannot both succeed (CAS); the loser re-reads. History stays readable. Every state commit
carries the empty tree, so no path ever changes and no push-triggered workflow starts.
Transport: sessions publish with a plain `git push` (no force), which is the only write their
proxy admits; workflows may use the REST Git Data API. Both are fast-forward-only.

Protocol for a session that wants to merge pull request N:
  enqueue N  ->  admit (only the queue head is granted, FIFO, no self-grant out of order)
  ->  bring N up to the lease base (current main) and push  ->  bind N HEAD
  ->  wait for every gate at HEAD  ->  promote N HEAD  (merge exactly HEAD, read back
      T_promoted == T_qualified, release)
While a lease is live and bound to another PR, `gate` refuses every other PR: nobody else promotes
main. Development on other branches continues. A lease expires after LEASE_SECONDS (renewable once,
for a CI run still in progress); the next PR in FIFO order is then admitted, so no PR starves.
NO_SELF_GRANT: admission depends only on queue order and lease state, never on the caller.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import time
from typing import Any, Callable, Mapping

SCHEMA = "qikvrt_integration_queue_v1"
REF = "heads/qikvrt/integration-queue"
QUEUE_IDENTITY = ("QIK-VRT integration queue", "integration-queue@qik-vrt.invalid")
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"   # git hash-object -t tree /dev/null
LEASE_SECONDS = 45 * 60
MAX_RENEWALS = 1
CAS_ATTEMPTS = 5
STATUS_CONTEXT = "QIKVRT integration admission"
UNOBSERVED = "MERGE_OUTCOME_NOT_OBSERVED"   # the request got no answer and the pull request does not show the merge
SHA = re.compile(r"^[0-9a-f]{40}$")


class QueueHold(RuntimeError):
    """A typed refusal; the state is unchanged."""


class PromotedHold(QueueHold):
    """The merge happened; what was to be read afterwards was not read, or did not match."""

    def __init__(self, reason: str, merge_commit: str):
        super().__init__(f"{reason}:{merge_commit}")
        self.merge_commit = merge_commit


class ApiError(RuntimeError):
    def __init__(self, status: int | None, message: str = ""):
        super().__init__(f"{status}: {message}")
        self.status = status


def until_reset() -> float | None:
    """Seconds until the exhausted hourly allowance renews. Asking for it costs nothing of the allowance."""
    done = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.core"], capture_output=True, timeout=60)
    core = json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else {}
    if core.get("remaining", 1) or "reset" not in core:
        return None
    return max(0.0, core["reset"] - time.time()) + random.uniform(5, 60)   # not all waiting runs at once


def patient(request: Callable[[], Any], *, reset: Callable[[], float | None] = until_reset,
            wait: Callable[[float], None] = time.sleep) -> Any:
    """Honour GitHub's hourly limit instead of failing on it: wait for the announced reset, then ask once more.

    A refused request had no effect, so asking again repeats none. Any other refusal passes through."""
    for attempt in range(3):
        try:
            return request()
        except RuntimeError as exc:
            pause = reset() if attempt < 2 and "API rate limit exceeded" in str(exc) else None
            if pause is None:
                raise
            print(f"GitHub's hourly allowance is used up; continuing in {pause:.0f} s", file=sys.stderr, flush=True)
            wait(pause)


class GhApi:
    """`gh api` transport bound to one repository; one request, no retry. Writes by `git push`."""

    def __init__(self, repository: str, git_dir: str = "."):
        self.repository = repository
        self.git_dir = git_dir

    def publish(self, parent: str | None, message: str) -> str:
        """Create the state commit locally and push it without force: a moved branch rejects it."""
        # A runner has no git identity; commit-tree then fails with
        # "empty ident name" (auto-merge of #914, 2026-12-25 11:27 UTC).
        # The state commit names the queue itself, the same on every node.
        env = dict(os.environ, GIT_AUTHOR_NAME=QUEUE_IDENTITY[0], GIT_AUTHOR_EMAIL=QUEUE_IDENTITY[1],
                   GIT_COMMITTER_NAME=QUEUE_IDENTITY[0], GIT_COMMITTER_EMAIL=QUEUE_IDENTITY[1])

        def git(*args: str, data: bytes | None = None) -> str:
            done = subprocess.run(["git", "-C", self.git_dir, *args], input=data, capture_output=True,
                                  timeout=120, env=env)
            if done.returncode:
                raise ApiError(422 if b"rejected" in done.stderr or b"non-fast-forward" in done.stderr
                               or b"fetch first" in done.stderr else None, done.stderr[-200:].decode("utf-8", "replace"))
            return done.stdout.decode().strip()
        if parent:
            git("fetch", "-q", "origin", f"refs/{REF}")
        tree = git("hash-object", "-t", "tree", "-w", "--stdin", data=b"")
        commit = git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", message)
        git("push", "-q", "origin", f"{commit}:refs/{REF}")
        return commit

    def call(self, method: str, path: str, body: Mapping[str, Any] | None = None) -> Any:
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


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def _iso(value: dt.datetime) -> str:
    return value.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _time(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def _sha(value: Any, label: str) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise QueueHold(f"{label.upper()}_INVALID")
    return value


def _canonical(state: Mapping[str, Any]) -> str:
    return json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def empty_state() -> dict[str, Any]:
    return {"schema": SCHEMA, "epoch": 0, "queue": [], "lease": None}


# ---------------------------------------------------------------------------------------- storage

def read(api: Any) -> tuple[str | None, dict[str, Any]]:
    """The current state commit and state; (None, empty) before the first write."""
    try:
        ref = api.call("GET", f"git/ref/{REF}")
    except ApiError as exc:
        if exc.status == 404:
            return None, empty_state()
        raise
    commit = _sha(ref["object"]["sha"], "queue_commit")
    message = api.call("GET", f"git/commits/{commit}")["message"]
    try:
        state = json.loads(message)
    except ValueError:
        raise QueueHold("QUEUE_STATE_UNREADABLE") from None
    if not isinstance(state, dict) or state.get("schema") != SCHEMA:
        raise QueueHold("QUEUE_STATE_SCHEMA")
    return commit, state


def _write(api: Any, parent: str | None, state: Mapping[str, Any]) -> str:
    """Publish `state` as the child of `parent`; fast-forward only, so a concurrent writer fails."""
    if hasattr(api, "publish"):
        return _sha(api.publish(parent, _canonical(state)), "state_commit")
    body = {"message": _canonical(state), "tree": EMPTY_TREE, "parents": [parent] if parent else []}
    commit = _sha(api.call("POST", "git/commits", body)["sha"], "state_commit")
    if parent is None:
        api.call("POST", "git/refs", {"ref": f"refs/{REF}", "sha": commit})
    else:
        api.call("PATCH", f"git/refs/{REF}", {"sha": commit, "force": False})
    return commit


def transact(api: Any, change: Callable[[dict[str, Any], dt.datetime], dict[str, Any]]) -> dict[str, Any]:
    """Read, derive, publish with CAS; re-derive from the new state after a lost race."""
    for _ in range(CAS_ATTEMPTS):
        parent, state = read(api)
        result = change(json.loads(_canonical(state)), _now())
        new = result["state"]
        if _canonical(new) == _canonical(state):
            return {**result, "commit": parent, "written": False}   # observe(s) = s: no write
        new["epoch"] = int(state["epoch"]) + 1
        try:
            commit = _write(api, parent, new)
        except ApiError as exc:
            if exc.status in (409, 422):
                continue                                         # lost the CAS: re-read
            raise
        return {**result, "commit": commit, "written": True}
    raise QueueHold("QUEUE_CAS_CONTENDED")


# ---------------------------------------------------------------------------------- pure decisions

def _pr_open(api: Any, pr: int) -> bool:
    data = api.call("GET", f"pulls/{pr}")
    return data.get("state") == "open" and not data.get("merged")


def _live(lease: Mapping[str, Any] | None, now: dt.datetime) -> bool:
    return bool(lease) and _time(lease["expires_at"]) > now


def enqueue(state: dict[str, Any], now: dt.datetime, pr: int, is_open: Callable[[int], bool] | None = None) -> dict[str, Any]:
    if any(entry["pr"] == pr for entry in state["queue"]) or (state["lease"] or {}).get("pr") == pr:
        position = 0 if (state["lease"] or {}).get("pr") == pr else state["queue"].index(next(e for e in state["queue"] if e["pr"] == pr)) + 1
        return {"state": state, "result": "ALREADY_QUEUED", "position": position}
    if is_open is not None:
        state["queue"] = [e for e in state["queue"] if is_open(e["pr"])]
    state["queue"].append({"pr": pr, "enqueued_at": _iso(now)})
    return {"state": state, "result": "ENQUEUED", "position": len(state["queue"])}


def foreign_lease(api: Any, pr: int) -> int | None:
    """The pull request that currently holds main, if it is another one.

    A place whose pull request is no longer open holds nobody back: a run that ended between its merge and
    the return of the place would otherwise stop every other merge until the place expires."""
    lease = read(api)[1]["lease"]
    if not _live(lease, _now()) or lease["pr"] == pr:
        return None
    try:
        return lease["pr"] if _pr_open(api, lease["pr"]) else None
    except ApiError:
        return lease["pr"]                  # not known to be closed: the place stands


def take_turn(api: Any, pr: int, main: str) -> str:
    """LEASE_HELD if this queued pull request has the lease or gets it now; otherwise whom it waits for.

    Never grants the lease to somebody else on the way. Without a live lease, one that conflicts with main
    cannot use its turn (25 December 2026: #930 held up #920); it keeps its place. So does one that waits
    for the Owner's explicit approval (29 December 2026: #1034)."""
    if other := foreign_lease(api, pr):
        return f"WAITS_FOR_LEASE_OF_PR_{other}"
    state = read(api)[1]
    lease = state["lease"] or {}
    if lease.get("pr") == pr and _live(lease, _now()):
        return "LEASE_HELD"

    def passes(number: int) -> bool:
        return number != pr and (_pr_conflicted(api, number) or _awaits_owner(api, number))
    order = [e["pr"] for e in state["queue"]] + ([lease["pr"]] if lease else [])   # expired: to the back
    first = next((n for n in order if _pr_open(api, n) and not passes(n)), None)
    if first != pr:
        return f"WAITS_BEHIND_PR_{first}"
    granted = transact(api, lambda s, now: admit(s, now, main, lambda n: _pr_open(api, n), passes))
    return "LEASE_HELD" if (granted.get("lease") or {}).get("pr") == pr else "LEASE_REFUSED"


def _awaits_owner(api: Any, pr: int) -> bool:
    """True when only the Owner can let this one through and has not yet: it keeps its place and holds nobody.

    28 to 29 December 2026: #1034 changes policy/, which the standing rule never merges, and stood first
    without a conflict. For 8 hours 39 minutes nothing reached main, six pull requests with a green gate
    included. Once its gate is success it is an ordinary entry again. What cannot be read is not passed."""
    import pathlib
    root = str(pathlib.Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from tools.qikvrt_auto_merge import STATUS, explicit_only   # late: that module imports this one
    try:
        files = api.call("GET", f"pulls/{pr}/files?per_page=100")
        if not isinstance(files, list) or len(files) >= 100:
            return False
        if not any(explicit_only(p) for f in files for p in (f.get("filename"), f.get("previous_filename")) if p):
            return False
        head = api.call("GET", f"pulls/{pr}")["head"]["sha"]
        statuses = api.call("GET", f"commits/{head}/statuses?per_page=100")
        return next((s["state"] for s in statuses if s["context"] == STATUS), None) != "success"
    except (ApiError, KeyError, TypeError, AttributeError):
        return False


def _pr_conflicted(api: Any, pr: int, wait: Callable[[float], None] = time.sleep) -> bool:
    """After every move of main GitHub works this out anew and says null meanwhile: ask again, then assume no conflict."""
    for _ in range(5):
        mergeable = api.call("GET", f"pulls/{pr}").get("mergeable", True)
        if mergeable is not None:
            return mergeable is False
        wait(3)
    return False


def admit(state: dict[str, Any], now: dt.datetime, main: str, is_open: Callable[[int], bool],
          passes: Callable[[int], bool] = lambda pr: False) -> dict[str, Any]:
    """Grant the lease to the FIFO head once no live lease exists. Never depends on the caller.

    `passes` names entries that cannot merge now; the next one goes first and they keep their places."""
    lease = state["lease"]
    if lease and _live(lease, now) and is_open(lease["pr"]):
        return {"state": state, "result": "LEASE_HELD", "lease": lease}
    if lease and is_open(lease["pr"]):
        state["queue"].append({"pr": lease["pr"], "enqueued_at": _iso(now)})   # expired: to the back
    state["lease"] = None
    kept: list[Any] = []
    while state["queue"]:
        entry = state["queue"].pop(0)
        if is_open(entry["pr"]):
            if passes(entry["pr"]):
                kept.append(entry)
                continue
            state["queue"] = kept + state["queue"]
            state["lease"] = {"pr": entry["pr"], "base": main, "head": None, "granted_at": _iso(now),
                              "expires_at": _iso(now + dt.timedelta(seconds=LEASE_SECONDS)), "renewals": 0}
            return {"state": state, "result": "ADMITTED", "lease": state["lease"]}
    state["queue"] = kept
    return {"state": state, "result": "QUEUE_EMPTY", "lease": None}


def _holder(state: Mapping[str, Any], now: dt.datetime, pr: int) -> dict[str, Any]:
    lease = state["lease"]
    if not lease or lease["pr"] != pr:
        raise QueueHold("NOT_LEASE_HOLDER")
    if not _live(lease, now):
        raise QueueHold("LEASE_EXPIRED")
    return lease


def bind(state: dict[str, Any], now: dt.datetime, pr: int, head: str, main: str, contains_base: bool) -> dict[str, Any]:
    lease = _holder(state, now, pr)
    if main != lease["base"]:
        lease["base"] = main      # main moved before binding (e.g. a direct merge): rebase target
    if not contains_base:
        raise QueueHold("HEAD_DOES_NOT_CONTAIN_LEASE_BASE")
    lease["head"] = _sha(head, "head")
    return {"state": state, "result": "BOUND", "lease": lease}


def renew(state: dict[str, Any], now: dt.datetime, pr: int) -> dict[str, Any]:
    lease = _holder(state, now, pr)
    if lease["renewals"] >= MAX_RENEWALS:
        raise QueueHold("LEASE_RENEWAL_EXHAUSTED")
    lease["renewals"] += 1
    lease["expires_at"] = _iso(now + dt.timedelta(seconds=LEASE_SECONDS))
    return {"state": state, "result": "RENEWED", "lease": lease}


def release(state: dict[str, Any], now: dt.datetime, pr: int) -> dict[str, Any]:
    if (state["lease"] or {}).get("pr") == pr:
        state["lease"] = None
        return {"state": state, "result": "RELEASED"}
    before = len(state["queue"])
    state["queue"] = [entry for entry in state["queue"] if entry["pr"] != pr]
    return {"state": state, "result": "DEQUEUED" if len(state["queue"]) < before else "NOT_PRESENT"}


def gate(state: Mapping[str, Any], now: dt.datetime, pr: int, head: str, main: str) -> dict[str, Any]:
    """ADMITTED only for the live lease holder, at its bound head, on an unchanged lease base."""
    lease = state.get("lease")
    if not lease:
        return {"admitted": False, "reason": "NO_LEASE"}
    if lease["pr"] != pr:
        return {"admitted": False, "reason": f"LEASE_HELD_BY_PR_{lease['pr']}"}
    if not _live(lease, now):
        return {"admitted": False, "reason": "LEASE_EXPIRED"}
    if lease.get("head") != head:
        return {"admitted": False, "reason": "HEAD_NOT_BOUND"}
    if lease["base"] != main:
        return {"admitted": False, "reason": "MAIN_MOVED_SINCE_ADMISSION"}
    return {"admitted": True, "reason": "ADMITTED"}


# ------------------------------------------------------------------------------------- live effects

def _main(api: Any) -> str:
    return _sha(api.call("GET", "git/ref/heads/main")["object"]["sha"], "main")


def _contains(api: Any, base: str, head: str) -> bool:
    data = api.call("GET", f"compare/{base}...{head}")
    return data.get("status") in ("ahead", "identical") and int(data.get("behind_by", 1)) == 0


def post_status(api: Any, head: str, verdict: Mapping[str, Any]) -> None:
    api.call("POST", f"statuses/{head}", {"state": "success" if verdict["admitted"] else "pending",
                                          "context": STATUS_CONTEXT, "description": verdict["reason"][:140]})


def promote(api: Any, pr: int, head: str) -> dict[str, Any]:
    """Merge exactly `head` while admitted; read back T_promoted == T_qualified; release."""
    _, state = read(api)
    main = _main(api)
    verdict = gate(state, _now(), pr, head, main)
    if not verdict["admitted"]:
        raise QueueHold(verdict["reason"])
    promoted, answer = None, "no answer"
    try:
        promoted = (api.call("PUT", f"pulls/{pr}/merge", {"sha": head, "merge_method": "merge"}) or {}).get("sha")
    except ApiError as exc:
        if exc.status is not None and 400 <= exc.status < 500 and exc.status != 408:
            raise                               # a refusal is an answer: nothing was merged
        answer = str(exc.status)
    if not (isinstance(promoted, str) and SHA.match(promoted)):
        # No answer, a failing server, or an answer that names no commit: the merge may have happened.
        # It is read and never sent again.
        try:
            seen = api.call("GET", f"pulls/{pr}")
        except ApiError:
            seen = {}
        if seen.get("merged") is not True or not SHA.match(str(seen.get("merge_commit_sha"))):
            raise QueueHold(f"{UNOBSERVED}:{answer}")
        promoted = seen["merge_commit_sha"]
    # From here on the merge is a fact. Nothing below may report it as refused.
    try:
        t_promoted = api.call("GET", f"git/commits/{promoted}")["tree"]["sha"]
        t_qualified = api.call("GET", f"git/commits/{head}")["tree"]["sha"]
    except (ApiError, KeyError, TypeError):
        t_promoted = t_qualified = None
    try:
        released = transact(api, lambda s, now: release(s, now, pr))["result"]
    except (QueueHold, ApiError):
        released = "NOT_RELEASED"               # the place of a merged pull request holds nobody back
    if t_promoted is None:
        raise PromotedHold("TREE_NOT_READ_AFTER_PROMOTION", promoted)
    if t_promoted != t_qualified:
        raise PromotedHold("TREE_MISMATCH_AFTER_PROMOTION", promoted)
    return {"result": "PROMOTED", "merge_commit": promoted, "tree": t_promoted, "release": released}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repository", default="ingolf-lohmann/qik-vrt")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("admit")
    for name in ("enqueue", "renew", "release"):
        sub.add_parser(name).add_argument("--pr", type=int, required=True)
    for name in ("bind", "gate", "promote"):
        command = sub.add_parser(name)
        command.add_argument("--pr", type=int, required=True)
        command.add_argument("--head", required=True)
        if name == "gate":
            command.add_argument("--post-status", action="store_true")
    args = parser.parse_args(argv)
    api = GhApi(args.repository)
    try:
        if args.command == "status":
            commit, state = read(api)
            out = {"commit": commit, "state": state}
        elif args.command == "enqueue":
            out = transact(api, lambda s, now: enqueue(s, now, args.pr, lambda n: _pr_open(api, n)))
        elif args.command == "admit":
            main_head = _main(api)
            out = transact(api, lambda s, now: admit(s, now, main_head, lambda n: _pr_open(api, n)))
        elif args.command == "bind":
            main_head = _main(api)
            contains = _contains(api, main_head, _sha(args.head, "head"))
            out = transact(api, lambda s, now: bind(s, now, args.pr, args.head, main_head, contains))
        elif args.command == "renew":
            out = transact(api, lambda s, now: renew(s, now, args.pr))
        elif args.command == "release":
            out = transact(api, lambda s, now: release(s, now, args.pr))
        elif args.command == "gate":
            _, state = read(api)
            out = gate(state, _now(), args.pr, _sha(args.head, "head"), _main(api))
            if args.post_status:
                try:
                    post_status(api, args.head, out)
                except ApiError as exc:          # a session proxy refuses status writes
                    out["status_posted"] = False
                    out["status_refusal"] = str(exc)[:120]
        else:
            out = promote(api, args.pr, _sha(args.head, "head"))
    except (QueueHold, ApiError) as exc:
        print(json.dumps({"state": "HOLD", "reason": str(exc)}))
        return 1
    print(json.dumps({k: v for k, v in out.items() if k != "state"} | (
        {"queue": out["state"]["queue"], "lease": out["state"]["lease"]} if isinstance(out.get("state"), dict) else {}),
        indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
