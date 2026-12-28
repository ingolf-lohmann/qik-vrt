#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Bring the queued pull request whose turn it is back onto main, without a session.

Every merge regenerates the integrity files, so every waiting pull request then conflicts with
main in exactly those files. The automatic merge passes a conflicting one by and keeps its place,
but nothing brought it back: without a session it waited for ever (28.12.2026, #1032).

This does for it what docs/QIKVRT_INTEGRATION_QUEUE.md asks of a session, with the existing parts:
the place in the queue, the one lease, the fenced writer, the test of the exact head. It merges
main into the head, regenerates the derived integrity files and nothing else, and publishes that
strict fast-forward through the fence. It never merges into main, grants no approval and repairs
no conflict in a file somebody wrote: that one is named and left to its author.

    plan     read-only: whose turn it is and who is behind main
    build    no token: the candidate commit of the first one that can be built
    publish  the lease, the fenced publication, the test of the new head
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import qikvrt_auto_merge as rule  # noqa: E402  (read only: what the standing rule would say)
from tools import qikvrt_fenced_branch_request as fenced  # noqa: E402
from tools import qikvrt_integration_queue as queue  # noqa: E402

DERIVED = ("REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt")
# What the build step executes from the merged tree. A candidate that changes it is not run here.
GENERATOR = ("tools/qikvrt_integrity.py", "tools/qikvrt_subprocess.py", "tools/__init__.py")
REQUESTS = "qikvrt/requests/requalify"      # refs/qikvrt/requests/requalify/<pr>/<author's head>-<run>
MAX_ROUNDS = 3                              # attempts for one head of its author without a merge
# What bringing a pull request onto main cannot change. Such a one neither gets nor holds the turn here;
# it keeps its place and merges as before once its premise is met (28.12.2026: #1030 held the lease for
# 45 minutes although the standing rule may not merge a change of policy/).
NOT_MINE_TO_MOVE = ("EXPLICIT_APPROVAL_FOR", "CHANGES_REQUESTED", "NOT_AN_OPEN_READY_MAIN_PULL_REQUEST",
                    "FOREIGN_REPOSITORY", "CHANGED_PATHS_INCOMPLETE")
PLAN_NEEDS, PUBLISH_NEEDS = 40, 80          # requests of the hourly allowance that must be left before starting
TEST = "qikvrt_ci.yml"
IDENTITY = ("QIK-VRT requalification", "requalification@qik-vrt.invalid")


class Stop(RuntimeError):
    """Nothing was written; the message says why."""


def select(state: Mapping[str, Any], live: bool, facts: Callable[[int], Mapping[str, Any]]) -> dict[str, Any]:
    """Whose turn it is, and who may be brought onto main for it. Pure.

    With a live lease only its holder is looked at: everybody else waits for it anyway. Without one
    the queue's own order decides, an expired holder last. The first open entry that is already on
    main has the turn and nothing is done. Stale entries before it are the candidates, in order:
    the first that can be built gets the turn, the others keep their places. Entries behind are
    left alone: they would be stale again after that merge. An entry that waits for something
    this cannot change (`waits_for`) is passed by and keeps its place, on main or not."""
    lease = state.get("lease") or None
    places = {e["pr"]: e["enqueued_at"] for e in state.get("queue", [])}
    holder = lease["pr"] if lease and live else None
    order = [holder] if holder else list(places) + ([lease["pr"]] if lease else [])
    candidates: list[dict[str, Any]] = []
    passed: dict[str, str] = {}
    for pr in order:
        fact = facts(pr)
        if not fact["open"]:
            continue
        if fact.get("waits_for"):
            passed[str(pr)] = fact["waits_for"]
        elif fact["behind"] == 0:
            if not candidates:
                return {"action": "NOTHING", "reason": f"ON_MAIN_AND_ITS_TURN #{pr}", "passed": passed}
            break
        elif fact["rounds"] >= MAX_ROUNDS:
            passed[str(pr)] = f"{fact['rounds']}_ATTEMPTS_FOR_THIS_HEAD_WITHOUT_MERGE; a new head by its author readmits it"
        else:
            candidates.append({"pr": pr, "branch": fact["branch"], "head": fact["head"], "anchor": fact["anchor"],
                               "enqueued_at": places.get(pr), "holds_lease": pr == holder})
    if not candidates:
        return {"action": "NOTHING", "reason": "NOBODY_TO_REQUALIFY", "passed": passed}
    return {"action": "REQUALIFY", "candidates": candidates, "passed": passed}


def allowance() -> int | None:
    """What is left of GitHub's hourly allowance; asking costs nothing of it. None: not measured."""
    try:
        done = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.core.remaining"], capture_output=True,
                              text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return int(done.stdout) if done.returncode == 0 and done.stdout.strip().isdigit() else None


def afford(needed: int, left: Callable[[], int | None] = allowance) -> None:
    """The allowance is a resource of its own: with too little left nothing is begun, so no request is
    spent on work that could not be finished. Its renewal is the condition for continuing; the next
    completed test run or clock tick looks again. Not measured is not a reason to stop."""
    remaining = left()
    if remaining is not None and remaining < needed:
        raise Stop(f"ALLOWANCE_TOO_LOW {remaining} left, {needed} needed; continues after its renewal")


def author_head(api: Any, head: str) -> str:
    """The newest commit of the head that is not a requalification: the head its author made."""
    sha = head
    for _ in range(MAX_ROUNDS + 2):
        commit = api.call("GET", f"git/commits/{sha}")
        if (commit.get("author") or {}).get("email") != IDENTITY[1] or not commit.get("parents"):
            return sha
        sha = commit["parents"][0]["sha"]
    return sha


def plan(api: Any, now: Any = None, decide: Callable[..., Mapping[str, Any]] = rule.decide) -> dict[str, Any]:
    """Read-only and cheap when there is nothing to do: the repository's hourly allowance is small."""
    state = queue.read(api)[1]
    live = queue._live(state.get("lease"), now or queue._now())

    def facts(pr: int) -> dict[str, Any]:
        data = api.call("GET", f"pulls/{pr}")
        head = data["head"]
        fact: dict[str, Any] = {"open": data.get("state") == "open" and not data.get("merged"), "branch": head["ref"],
                                "head": head["sha"], "behind": None, "rounds": 0, "anchor": None}
        if not fact["open"]:
            return fact
        behind = api.call("GET", f"compare/main...{head['sha']}").get("behind_by")
        if isinstance(behind, bool) or not isinstance(behind, int):
            raise Stop(f"NOT_MEASURED how far #{pr} is behind main")
        fact["behind"] = behind
        if behind == 0 and live:
            return fact                          # the holder on main: its own test and the merge decide
        said = str(decide(api.call, api.repository, pr)["detail"])
        if said.startswith(NOT_MINE_TO_MOVE):
            return {**fact, "waits_for": said}
        if behind:
            fact["anchor"] = author_head(api, head["sha"])
            # the prefix also matches longer numbers: only this one's, and only for this head of its author
            found = api.call("GET", f"git/matching-refs/{REQUESTS}/{pr}") or []
            fact["rounds"] = sum(1 for r in found if str(r.get("ref", "")).startswith(f"refs/{REQUESTS}/{pr}/{fact['anchor'][:12]}-"))
        return fact
    chosen = select(state, live, facts)
    return {**chosen, "main": queue._main(api)} if chosen["action"] == "REQUALIFY" else chosen


def _git(repo: Path, *args: str, check: bool = True, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    # A runner has no git identity, and a merge asks for one even when it commits nothing.
    done = subprocess.run(["git", "-C", str(repo), "-c", f"user.name={IDENTITY[0]}", "-c", f"user.email={IDENTITY[1]}", *args],
                          capture_output=True, text=True, timeout=600,
                          env=None if env is None else dict(env))
    if check and done.returncode:
        raise Stop(f"GIT_FAILED {args[0]}: {done.stderr.strip()[-200:]}")
    return done


def build(repo: Path, work: Path, head: str, main: str,
          generate: Sequence[str] = (sys.executable, "-I", "-B", "tools/qikvrt_integrity.py", "generate")) -> str:
    """The candidate: head and main merged, the derived files regenerated, nothing else touched.

    Built in a work tree of its own, so the checkout this tool runs from stays main's. Needs no
    token and gets none: the generator runs with an empty environment, and only if the candidate
    did not change it. Raises Stop, having created no commit, whenever a person must look."""
    if _git(repo, "diff", "--quiet", f"{main}...{head}", "--", *GENERATOR, check=False).returncode:
        raise Stop("CANDIDATE_CHANGES_THE_GENERATOR")
    _git(repo, "worktree", "remove", "--force", str(work), check=False)
    _git(repo, "worktree", "add", "-q", "--detach", str(work), head)
    try:
        merged = _git(work, "merge", "--no-commit", "--no-ff", "-q", main, check=False)
        conflicts = _git(work, "diff", "--name-only", "--diff-filter=U").stdout.split()
        if foreign := sorted(set(conflicts) - set(DERIVED)):
            raise Stop(f"CONFLICT_NEEDS_ITS_AUTHOR {foreign[0]}")
        if merged.returncode and not conflicts:
            raise Stop(f"MERGE_FAILED {merged.stderr.strip()[-160:]}")
        if conflicts:
            _git(work, "checkout", "--theirs", "--", *conflicts)    # any side: regenerated below
        _git(work, "add", "-A")
        before = _git(work, "write-tree").stdout.strip()
        clean = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(work), "LC_ALL": "C.UTF-8"}
        made = subprocess.run(list(generate), cwd=work, capture_output=True, text=True, timeout=900, env=clean)
        if made.returncode:
            raise Stop(f"GENERATOR_FAILED {(made.stderr or made.stdout).strip()[-160:]}")
        _git(work, "add", "-A")
        tree = _git(work, "write-tree").stdout.strip()
        if outside := sorted(set(_git(work, "diff", "--name-only", before, tree).stdout.split()) - set(DERIVED)):
            raise Stop(f"GENERATOR_WROTE_OUTSIDE_THE_DERIVED_FILES {outside[0]}")
        who = dict(clean, GIT_AUTHOR_NAME=IDENTITY[0], GIT_AUTHOR_EMAIL=IDENTITY[1],
                   GIT_COMMITTER_NAME=IDENTITY[0], GIT_COMMITTER_EMAIL=IDENTITY[1])
        message = f"requalify: merge main {main[:8]}; derived integrity files regenerated"
        return _git(work, "commit-tree", tree, "-p", head, "-p", main, "-m", message, env=who).stdout.strip()
    finally:
        _git(repo, "worktree", "remove", "--force", str(work), check=False)


def build_first(repo: Path, work: Path, chosen: Mapping[str, Any], make: Callable[..., str] = build) -> dict[str, Any]:
    """The first candidate in order that can be built has the turn; the others keep their places."""
    passed = dict(chosen.get("passed") or {})
    for entry in chosen["candidates"]:
        try:
            candidate = make(repo, work, entry["head"], chosen["main"])
        except Stop as exc:
            passed[str(entry["pr"])] = str(exc)[:200]
            continue
        return {"action": "REQUALIFY", **entry, "candidate": candidate, "main": chosen["main"], "passed": passed}
    return {"action": "NOTHING", "reason": "NO_CANDIDATE_COULD_BE_BUILT", "passed": passed}


def give_back(state: dict[str, Any], pr: int, enqueued_at: str | None) -> dict[str, Any]:
    """A turn that came to nothing costs no place: the holder returns to the front with its old entry."""
    if (state["lease"] or {}).get("pr") == pr:
        state["queue"].insert(0, {"pr": pr, "enqueued_at": enqueued_at or state["lease"]["granted_at"]})
        state["lease"] = None
    return {"state": state, "result": "GIVEN_BACK"}


def publish(api: Any, rest: Any, chosen: Mapping[str, Any], run_id: int,
            push: Callable[[str, str], None], run: Callable[..., dict[str, Any]] = fenced.run) -> dict[str, Any]:
    """Take the turn, publish through the fence, start the test of the new head. In that order.

    The lease first: without it somebody else's merge would make the new head stale while it is
    tested. Every attempt leaves a request ref named after the head its author made, so attempts
    for that head are counted (MAX_ROUNDS) and a new head by the author starts at zero."""
    pr, branch, passed = chosen["pr"], chosen["branch"], chosen.get("passed") or {}
    took = False
    if not chosen["holds_lease"]:
        granted = queue.transact(api, lambda s, now: queue.admit(s, now, chosen["main"], lambda n: queue._pr_open(api, n),
                                                                  lambda n: str(n) in passed))
        if (granted.get("lease") or {}).get("pr") != pr:
            raise Stop(f"TURN_NOT_GRANTED the lease is with #{(granted.get('lease') or {}).get('pr')}")
        took = granted.get("result") == "ADMITTED"
    request_ref = f"refs/{REQUESTS}/{pr}/{chosen['anchor'][:12]}-{run_id}"
    try:
        push(chosen["candidate"], request_ref)
        result = run(rest, {"target_branch": branch, "expected_head": chosen["head"],
                            "candidate_head": chosen["candidate"], "request_ref": request_ref}, run_id)
    except (fenced.RequestBlocked, RuntimeError, queue.ApiError) as exc:
        if took:
            try:
                queue.transact(api, lambda s, now: give_back(s, pr, chosen.get("enqueued_at")))
            except (queue.QueueHold, queue.ApiError):
                pass                                   # the lease then simply expires
        raise Stop(f"NOT_PUBLISHED {type(exc).__name__} {str(exc)[:200]}") from exc
    # Published with the repository's token, so no push event follows: the test is asked for by name.
    api.call("POST", f"actions/workflows/{TEST}/dispatches", {"ref": branch})
    return {"state": "REQUALIFIED", "pull_request": pr, "branch": branch, "previous_head": chosen["head"],
            "head": result["head"], "main": chosen["main"], "request_ref": request_ref, "test_requested": True,
            "passed": passed}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("plan", "build", "publish"))
    parser.add_argument("--file", type=Path, required=True, help="the plan: written by plan, narrowed by build")
    parser.add_argument("--work", type=Path, help="build: an empty path outside the checkout for the work tree")
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", "ingolf-lohmann/qik-vrt"))
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            afford(PLAN_NEEDS)
            result = plan(queue.GhApi(args.repository, str(ROOT)))
        else:
            result = json.loads(args.file.read_text(encoding="utf-8"))
            if result.get("action") == "REQUALIFY" and args.command == "build":
                if args.work is None:
                    parser.error("build needs --work")
                for entry in result["candidates"]:      # main and the heads the plan names, with their history
                    _git(ROOT, "fetch", "-q", "origin", entry["head"])
                result = build_first(ROOT, args.work, result)
            elif result.get("action") == "REQUALIFY":
                def push(commit: str, ref: str) -> None:
                    _git(ROOT, "push", "-q", "origin", f"{commit}:{ref}")
                afford(PUBLISH_NEEDS)
                rest = fenced._load("qikvrt_autonomous_self_heal").GitHubREST(args.repository)
                result = publish(queue.GhApi(args.repository, str(ROOT)), rest, result,
                                 int(os.environ["GITHUB_RUN_ID"]), push)
    except Stop as exc:
        # A stop is an answer and not a defect: nothing was published, the next run looks again.
        result = {"action": "NOTHING", "state": "HOLD", "reason": str(exc)[:300]}
    except (queue.QueueHold, queue.ApiError, KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError) as exc:
        if "rate limit" in str(exc).lower():
            # Used up while this ran: no further request, no failed run. The renewal is the condition to continue.
            result = {"action": "NOTHING", "state": "HOLD", "reason": "ALLOWANCE_USED_UP; continues after its renewal"}
            args.file.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")
            print(json.dumps(result, sort_keys=True))
            return 0
        print(f"HOLD REQUALIFY {args.command}: {type(exc).__name__} {str(exc)[:300]}", file=sys.stderr)
        return 2
    args.file.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
