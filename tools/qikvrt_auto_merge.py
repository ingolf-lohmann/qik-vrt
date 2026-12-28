#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Execute the Owner's standing rule OWNER-CONFLICT-FREE-GREEN-MERGE-20261028.

"Conflict-free and green" is merged without asking again. The rule existed since 28 October 2026, but the
review gate did not know it and nothing executed it (docs/QIKVRT_AUTO_MERGE_V1.md).
decide() is read-only and used twice: by the gate, which publishes the status, and by the executor, which
merges through the integration queue. The ruleset of main stays in force; nothing here bypasses it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_integration_queue as queue  # noqa: E402

RULE_FILE = "state/authorization/delegations/OWNER_AUTONOMOUS_REPOSITORY_CONTINUATION_V2.json"
RULE_ID = "OWNER-CONFLICT-FREE-GREEN-MERGE-20261028"
BASIS = "OWNER_STANDING_MERGE_RULE"
STATUS = "QIKVRT required code-owner review"
REQUIRED_CHECK = "test"
ACTIONS_APP = 15368
# What decides about merging is not merged by that very rule: these stay with an explicit approval.
EXPLICIT = ("policy/", "state/authorization/", ".github/CODEOWNERS", "LICENSE", "AI", "AI_CONTEXT.json",
            "tools/qikvrt_required_review_gate.py", "tools/qikvrt_auto_merge.py",
            ".github/workflows/qikvrt_required_review_gate.yml", ".github/workflows/qikvrt_auto_merge.yml",
            ".github/workflows/qikvrt_goldkelch_ruleset_authority_effect.yml")


def explicit_only(path: str) -> bool:
    return any(path == e or (e.endswith("/") or e == "LICENSE") and path.startswith(e) for e in EXPLICIT)


def rule(root: Path = ROOT) -> dict[str, Any]:
    """The Owner's own words, bound by digest; a withdrawn or altered rule authorizes nothing."""
    record = json.loads((root / RULE_FILE).read_text(encoding="utf-8"))["conditional_merge_decision"]
    source, allowed = record["source_instruction"], record["authorizes"]
    if (record.get("decision_id") != RULE_ID or record.get("state") != "ACTIVE"
            or hashlib.sha256(source["text"].encode("utf-8")).hexdigest() != source["sha256"]
            or allowed.get("conflict_free_green_test_pull_request_merge") is not True
            or allowed.get("repeated_owner_authorization_required") is not False):
        raise ValueError("STANDING_RULE_NOT_ACTIVE")
    return record


def _pages(call: Callable[..., Any], path: str, key: str | None = None) -> list[Any]:
    out: list[Any] = []
    for page in range(1, 11):
        data = call("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        items = data[key] if key else data
        out += items
        if len(items) < 100:
            return out
    raise ValueError("INVENTORY_TOO_LARGE")


def decide(call: Callable[..., Any], repository: str, number: int, *, root: Path = ROOT) -> dict[str, Any]:
    """Read-only. Every condition is observed on the exact head; anything unknown is not granted."""
    record = rule(root)
    pr = call("GET", f"pulls/{number}")
    head = pr["head"]["sha"]

    def answer(state: str, reason: str) -> dict[str, Any]:
        return {"gate_state": state, "first_blocker": None if state == "success" else reason, "detail": reason,
                "review_basis": BASIS, "independent_native_approval": False, "pr_number": number, "head_sha": head,
                "decision_id": RULE_ID, "instruction_sha256": record["source_instruction"]["sha256"]}

    if pr["state"] != "open" or pr["draft"] or pr["base"]["ref"] != "main":
        return answer("pending", "NOT_AN_OPEN_READY_MAIN_PULL_REQUEST")
    if (pr["head"].get("repo") or {}).get("full_name") != repository:
        return answer("pending", "FOREIGN_REPOSITORY")
    if any(r["state"] == "CHANGES_REQUESTED" and r.get("commit_id") == head and r["user"]["type"] == "User"
           for r in _pages(call, f"pulls/{number}/reviews")):
        return answer("pending", "CHANGES_REQUESTED")
    paths = [p for f in _pages(call, f"pulls/{number}/files") for p in (f["filename"], f.get("previous_filename")) if p]
    if not paths or len(paths) < pr["changed_files"]:
        return answer("pending", "CHANGED_PATHS_INCOMPLETE")
    if protected := sorted(p for p in paths if explicit_only(p)):
        return answer("pending", f"EXPLICIT_APPROVAL_FOR {protected[0]}")
    main = call("GET", "git/ref/heads/main")["object"]["sha"]
    if call("GET", f"compare/{main}...{head}").get("behind_by") != 0:
        return answer("pending", "BEHIND_MAIN")
    if pr.get("mergeable") is not True:
        return answer("pending", "NOT_CONFLICT_FREE" if pr.get("mergeable") is False else "MERGEABILITY_UNKNOWN")
    runs = [r for r in _pages(call, f"commits/{head}/check-runs?filter=latest", "check_runs") if r["app"]["id"] == ACTIONS_APP]
    if waiting := sorted(r["name"] for r in runs if r["status"] != "completed"):
        return answer("pending", f"CHECK_RUNNING {waiting[0]}")
    if red := sorted(r["name"] for r in runs if r["conclusion"] not in {"success", "skipped", "neutral"}):
        return answer("pending", f"CHECK_NOT_GREEN {red[0]}")
    if (tested := test_state(runs)) != "SUCCESS":
        return answer("pending", tested)
    return answer("success", BASIS)


def test_state(check_runs: list[Mapping[str, Any]]) -> str:
    """The required test on one exact head, whoever started it: SUCCESS, or why not.

    GitHub's ruleset ignores a test the repository starts itself (workflow_dispatch), although it is the same
    test of the same commit. The gate therefore observes it directly, for every kind of approval."""
    found = [r for r in check_runs if r["name"] == REQUIRED_CHECK and r["app"]["id"] == ACTIONS_APP]
    if any(r["status"] == "completed" and r["conclusion"] not in {"success", "cancelled"} for r in found):
        return "REQUIRED_TEST_NOT_GREEN"
    if any(r["status"] == "completed" and r["conclusion"] == "success" for r in found):
        return "SUCCESS"
    return "REQUIRED_TEST_RUNNING" if found else "REQUIRED_TEST_MISSING"


def _status(call: Callable[..., Any], head: str) -> str | None:
    """The newest status of the gate; only the gate writes it."""
    return next((s["state"] for s in call("GET", f"commits/{head}/statuses?per_page=100") if s["context"] == STATUS), None)


# What a merge owes the new main. A merge with GITHUB_TOKEN raises no push event, so the run that merged starts
# these itself, and a run that ended after its merge and before them left them undone (a timeout, a lost
# runner, a merge whose answer never arrived). The debt is therefore read from the repository and not from a
# run's memory: a main without any run of its own test still owes all three. The test is started last. While it
# is missing a later run starts the others again; each of them admits one owner and does nothing twice.
FOLLOW_UPS = ("qikvrt_self_development.yml", "qikvrt_backlog_executor.yml", "qikvrt_ci.yml")


def resume(call: Callable[..., Any], origin: str = "") -> dict[str, Any]:
    """Start what the current main is still owed. Nothing is started for a main that has its test run."""
    main = call("GET", "git/ref/heads/main")["object"]["sha"]
    if call("GET", f"actions/workflows/{FOLLOW_UPS[-1]}/runs?head_sha={main}&per_page=1").get("total_count") != 0:
        return {"state": "NOTHING_OWED", "main": main, "started": []}
    started: list[str] = []
    for workflow in FOLLOW_UPS:
        body: dict[str, Any] = {"ref": "main"}
        if workflow == "qikvrt_backlog_executor.yml" and origin:
            body["inputs"] = {"origin": origin}
        call("POST", f"actions/workflows/{workflow}/dispatches", body)
        started.append(workflow)
    return {"state": "RESUMED", "main": main, "started": started}


def execute(api: Any, repository: str, *, root: Path = ROOT, wait: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """At most one merge per run: afterwards main has moved and every other subject must be observed anew."""
    call, seen = api.call, {}
    main = call("GET", "git/ref/heads/main")["object"]["sha"]
    # base.sha follows main only when the head is synchronised, so this keeps the many old ones out without a request.
    ready = [p["number"] for p in sorted(_pages(call, "pulls?state=open&base=main"), key=lambda p: p["number"])
             if not p["draft"] and p["base"]["sha"] == main and (p["head"].get("repo") or {}).get("full_name") == repository]
    for number in ready:
        decision = decide(call, repository, number, root=root)
        seen[str(number)] = decision["detail"]
        if decision["gate_state"] != "success":
            continue
        head = decision["head_sha"]
        if other := queue.foreign_lease(api, number):   # the gate would refuse; do not wait for it
            seen[str(number)] = f"WAITS_FOR_LEASE_OF_PR_{other}"
            continue
        if _status(call, head) != "success":
            call("POST", "actions/workflows/qikvrt_required_review_gate.yml/dispatches", {"ref": "main", "inputs": {"pr": str(number)}})
            for _ in range(20):
                wait(15)
                if _status(call, head) == "success":
                    break
            else:
                seen[str(number)] = "GATE_DID_NOT_ANSWER"
                continue
        try:
            queue.transact(api, lambda s, now: queue.enqueue(s, now, number))
            turn = queue.take_turn(api, number, main)
            if turn != "LEASE_HELD":
                seen[str(number)] = turn
                continue
            current = queue._main(api)
            contains = queue._contains(api, current, head)
            queue.transact(api, lambda s, now: queue.bind(s, now, number, head, current, contains))
            merged = queue.promote(api, number, head)
        except (queue.QueueHold, queue.ApiError) as exc:
            # A refusal by the ruleset is an answer, not an obstacle to go around; the place is given back.
            unconfirmed = queue.UNOBSERVED in str(exc)
            seen[str(number)] = f"{'MERGE_UNCONFIRMED' if unconfirmed else 'MERGE_REFUSED'} {str(exc)[:300]}"
            try:
                queue.transact(api, lambda s, now: queue.release(s, now, number))
            except (queue.QueueHold, queue.ApiError):
                pass
            if unconfirmed:
                # Whether main has moved is not known: nothing else is merged in this run and the merge is
                # not sent again. The next run reads the pull request and main, and resume() what is owed.
                return {"state": "MERGE_UNCONFIRMED", "pull_request": number, "head": head, "seen": seen}
            continue
        return {"state": "MERGED", "pull_request": number, "head": head, "seen": seen, "decision_id": RULE_ID,
                **{k: merged[k] for k in ("merge_commit", "tree")}}
    return {"state": "NOTHING_READY", "seen": seen}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("decide", "execute", "resume"))
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", "ingolf-lohmann/qik-vrt"))
    parser.add_argument("--pr", type=int)
    args = parser.parse_args(argv)
    api = queue.GhApi(args.repository, str(ROOT))
    once = api.call
    api.call = lambda *request: queue.patient(lambda: once(*request))   # type: ignore[method-assign]
    try:
        result = (decide(api.call, args.repository, args.pr) if args.command == "decide" else
                  resume(api.call, os.environ.get("GITHUB_RUN_ID", "")) if args.command == "resume" else
                  execute(api, args.repository))
    except (queue.QueueHold, queue.ApiError, KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError) as exc:
        print(f"HOLD AUTO_MERGE {args.command}: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as stream:
            print(f"merged={'true' if result.get('state') == 'MERGED' else 'false'}", file=stream)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
