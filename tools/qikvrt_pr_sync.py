#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Bring the next queued pull request up to main, so the queue cannot stall (Owner 26.12.2026 10:25).

Why. Every merge regenerates the integrity files, so every other open pull request conflicts the
moment main moves. The integration queue lets a conflicted pull request pass its turn; when all of
them conflict, nobody holds a turn and nothing merges: the goal runs away. Sessions brought their
own pull requests up to date by hand, and pull requests outside the self-development chain waited
for nobody.

What. One run brings at most one pull request up to date, in queue order (lease holder first).
A conflict confined to the generated integrity files is resolved by regenerating them; any other
conflict leaves the pull request to its author and the next one is taken. GitHub performs the merge
(update-branch, bound to the expected head); this run pushes only the generated files, fast-forward
only (a moved head refuses it: CAS against every other writer), and starts the tests. The automatic merge then decides as before. Nobody waits for a
lock held by anybody else: the run is serialized by its concurrency group, the queue lease expires,
and a pull request that cannot be synchronized is skipped, never waited for.

One at a time (27.12.2026). Until then every move of main brought the same stale pull requests up to
date one after the other, each with its full CI, and the next merge outdated them all again: 81 such
CI runs in eleven hours, more than 50 of them for five pull requests, three of which the automatic
merge may not even merge. Now nobody is brought up to date beside one that is under test and may land.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_integrity as integrity  # loaded from main before any PR checkout
from tools import qikvrt_integration_queue as queue  # noqa: E402
from tools.qikvrt_auto_merge import BASIS, decide, explicit_only  # noqa: E402

GENERATED = ("REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt")
IDENTITY = ("QIK-VRT pull request sync", "pr-sync@qik-vrt.invalid")
IN_FLIGHT, REST = 2 * 3600, 24 * 3600


class SyncHold(RuntimeError):
    pass


def order(state: Mapping[str, Any]) -> list[int]:
    """Queue order: the live or expired lease holder first, then FIFO."""
    lease = state.get("lease") or {}
    first = [lease["pr"]] if lease.get("pr") else []
    return first + [e["pr"] for e in state.get("queue", []) if e["pr"] not in first]


def behind(pr: Mapping[str, Any], main: str) -> bool:
    return pr["base"]["sha"] != main or pr.get("mergeable") is False


def others(call: Callable[[str, str], Any], repository: str, queued: Sequence[int]) -> list[dict[str, Any]]:
    """Open, same-repository, non-draft pull requests outside the queue, the newest first. One list, no single reads."""
    found, page = [], 1
    while True:
        rows = call("GET", f"pulls?state=open&base=main&per_page=100&page={page}") or []
        found += rows
        if len(rows) < 100 or page == 10:
            break
        page += 1
    return sorted((p for p in found if p["number"] not in queued and not p.get("draft")
                   and (p["head"].get("repo") or {}).get("full_name") == repository), key=lambda p: -p["number"])


def head_facts(root: Path, pr: Mapping[str, Any]) -> dict[str, Any]:
    """Who wrote the head, when, and which files the pull request changes: from git, without an API request."""
    head = pr["head"]["sha"]
    if _git(root, "cat-file", "-e", f"{head}^{{commit}}", check=False).returncode:
        _git(root, "fetch", "-q", "origin", head)
    author, when = _git(root, "log", "-1", "--format=%an%n%ct", head).stdout.split("\n")[:2]
    changed = _git(root, "diff", "--name-only", f"origin/main...{head}").stdout.split("\n")
    return {"synced": author == IDENTITY[0], "age": time.time() - int(when), "files": [f for f in changed if f]}


def in_flight(api: Any, repository: str, current: Sequence[Mapping[str, Any]], facts: Callable[[Mapping[str, Any]], Mapping[str, Any]],
              decide: Callable[..., Mapping[str, Any]]) -> int | None:
    """A pull request that is up to date, still under test or ready, and that the automatic merge may merge.

    Whoever is brought up to date beside it is outdated again by its merge, with all its tests. Bounded in time,
    so a pull request that never lands holds nobody up."""
    for pr in current:
        if facts(pr)["age"] < IN_FLIGHT and decide(api.call, repository, pr["number"])["detail"].startswith(("CHECK_RUNNING", BASIS)):
            return pr["number"]
    return None


def rests(call: Callable[[str, str], Any], pr: Mapping[str, Any], facts: Mapping[str, Any]) -> str | None:
    """Why a pull request outside the queue is not brought up to date now, if so."""
    if protected := [f for f in facts["files"] if explicit_only(f)]:
        return f"NEEDS_EXPLICIT_APPROVAL {protected[0]}"        # the automatic merge may not merge it; queueing it is the request
    if facts["synced"] and facts["age"] < REST:
        runs = call("GET", f"commits/{pr['head']['sha']}/check-runs?filter=latest&per_page=100")["check_runs"]
        if any(r["status"] == "completed" and r["conclusion"] not in ("success", "skipped", "neutral") for r in runs):
            return "TESTED_RED_WITHIN_24_HOURS"                 # nothing of its own has changed since
    return None


def conflicted_paths(merge_tree_output: str) -> list[str]:
    """`git merge-tree --write-tree --name-only`: the tree id, the conflicted paths, a blank line, messages."""
    paths = []
    for line in merge_tree_output.split("\n")[1:]:
        if not line:
            break
        paths.append(line)
    return sorted(set(paths))


def classify(conflicts: Sequence[str]) -> str:
    """GENERATED_ONLY when regeneration resolves every conflict; otherwise the author decides."""
    if not conflicts:
        return "CLEAN"
    return "GENERATED_ONLY" if all(path in GENERATED for path in conflicts) else "SUBSTANTIVE"


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, GIT_AUTHOR_NAME=IDENTITY[0], GIT_AUTHOR_EMAIL=IDENTITY[1],
               GIT_COMMITTER_NAME=IDENTITY[0], GIT_COMMITTER_EMAIL=IDENTITY[1])
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=600, env=env)
    if check and done.returncode:
        raise SyncHold(f"git {args[0]}: {done.stderr.strip()[-300:]}")
    return done


def synchronize(root: Path, api: Any, pr: Mapping[str, Any], main: str,
                regenerate: Callable[[Path], None], *, wait: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Bring one pull request up to main without ever pushing a change to a workflow file.

    The workflow token may not push commits that touch .github/workflows, and a local merge of main
    carries main's own workflow changes. So the merge itself is done by GitHub (update-branch);
    this run only ever pushes the three generated files: once to take main's versions (which makes
    the server merge clean), once to regenerate them on the merged head. Every push is fast-forward
    only, and update-branch is bound to the expected head: a writer who moved the head wins."""
    number, branch, head = pr["number"], pr["head"]["ref"], pr["head"]["sha"]
    _git(root, "fetch", "-q", "origin", head, main)
    probe = _git(root, "merge-tree", "--write-tree", "--name-only", head, main, check=False)
    conflicts = conflicted_paths(probe.stdout) if probe.returncode == 1 else []
    if probe.returncode not in (0, 1):
        raise SyncHold("MERGE_TREE_FAILED: " + probe.stderr.strip()[-200:])
    kind = classify(conflicts)
    if kind == "SUBSTANTIVE":
        return {"state": "LEFT_TO_AUTHOR", "conflicts": conflicts}
    if kind == "GENERATED_ONLY":
        head = _commit_generated(root, branch, head, lambda: _git(root, "checkout", main, "--", *GENERATED),
                                 f"sync: take main's generated files {main[:12]} before the update")
        if head.startswith("PUSH_REFUSED"):
            return {"state": "PUSH_REFUSED", "reason": head}
    try:
        api.call("PUT", f"pulls/{number}/update-branch", {"expected_head_sha": head})
    except queue.ApiError as exc:
        return {"state": "UPDATE_REFUSED", "reason": str(exc)[:300]}
    for _ in range(20):                      # GitHub merges asynchronously
        merged = api.call("GET", f"pulls/{number}")["head"]["sha"]
        # Just after the push above GitHub may still name the head from before it. Taken for the merge, it got
        # the integrity files and the real merge went to its tests without them (#976, #568, 26.12.2026).
        if merged not in (head, pr["head"]["sha"]):
            break
        wait(3)
    else:
        return {"state": "UPDATE_DID_NOT_LAND", "head": head}
    final = _commit_generated(root, branch, merged, lambda: regenerate(root),
                              f"sync: regenerate integrity after main {main[:12]}")
    if final.startswith("PUSH_REFUSED"):
        return {"state": "PUSH_REFUSED", "reason": final}
    return {"state": "SYNCHRONIZED", "head": final}


def _commit_generated(root: Path, branch: str, base: str, change: Callable[[], Any], message: str) -> str:
    """Apply `change` on `base`, commit only the generated files, push fast-forward; the new head."""
    _git(root, "fetch", "-q", "origin", base)
    _git(root, "checkout", "-q", "--detach", base)
    change()
    _git(root, "add", "--", *GENERATED)
    if not _git(root, "diff", "--cached", "--quiet", check=False).returncode:
        return base
    if extra := sorted(set(_git(root, "diff", "--cached", "--name-only").stdout.split()) - set(GENERATED)):
        raise SyncHold(f"ONLY_GENERATED_FILES_MAY_CHANGE: {extra}")
    _git(root, "commit", "-q", "-m", message)
    new = _git(root, "rev-parse", "HEAD").stdout.strip()
    pushed = _git(root, "push", "-q", "origin", f"{new}:refs/heads/{branch}", check=False)
    return new if not pushed.returncode else "PUSH_REFUSED " + pushed.stderr.strip()[-300:]


def regenerate_integrity(root: Path) -> None:
    # Never execute the candidate's Python with the publisher credentials.
    try:
        integrity.generate(root)
    except (OSError, RuntimeError) as exc:
        raise SyncHold("INTEGRITY_GENERATE_FAILED") from exc


def step(api: Any, repository: str, root: Path, *, sync: Callable[..., dict[str, Any]] = synchronize,
         facts: Callable[..., Mapping[str, Any]] = head_facts, decide: Callable[..., Mapping[str, Any]] = decide) -> dict[str, Any]:
    """One pull request per run and one under test at a time: the queue in its order, then the others."""
    main = queue._main(api)
    state = queue.read(api)[1]
    queued, seen = order(state), {}
    holder = state["lease"]["pr"] if queue._live(state.get("lease"), queue._now()) else None
    rest = others(api.call, repository, queued)
    known = lambda pr: facts(root, pr)

    def subjects() -> Iterator[dict[str, Any]]:
        waiting = False
        for number in queued:
            try:
                pr = api.call("GET", f"pulls/{number}")
            except queue.ApiError:
                continue
            if pr.get("state") != "open" or pr.get("draft") or (pr["head"].get("repo") or {}).get("full_name") != repository:
                continue
            if behind(pr, main):
                if number != holder and not waiting:
                    waiting = True
                    if other := in_flight(api, repository, [p for p in rest if p["base"]["sha"] == main], known, decide):
                        seen["waits_for"] = other
                        return
                yield pr
            elif number == holder or in_flight(api, repository, [pr], known, decide):
                seen["waits_for"] = number              # its turn, its tests: nobody is brought up beside it
                return
        if not waiting and (other := in_flight(api, repository, [p for p in rest if p["base"]["sha"] == main], known, decide)):
            seen["waits_for"] = other
            return
        for pr in rest:
            if pr["base"]["sha"] == main:
                continue
            if reason := rests(api.call, pr, known(pr)):
                seen[str(pr["number"])] = {"state": "RESTS", "reason": reason}
                continue
            yield pr

    for pr in subjects():
        number = pr["number"]
        outcome = sync(root, api, pr, main, regenerate_integrity)
        seen[str(number)] = outcome
        if outcome["state"] == "SYNCHRONIZED":
            # A GitHub App push starts pull_request.synchronize, including path-filtered gates.
            if os.environ.get("QIKVRT_SYNC_APP") == "true":
                return {"state": "SYNCHRONIZED", "pull_request": number, "head": outcome["head"],
                        "main": main, "seen": seen, "trigger": "APP_SYNCHRONIZE"}
            print("::warning::Publisher unavailable. Explicit CI cannot satisfy a pending PR approval.", file=sys.stderr)
            # The review executor is told which pull request: without a number it reads every open one (500 and more requests).
            for workflow, body in (("qikvrt_ci.yml", {"ref": pr["head"]["ref"]}),
                                   ("qikvrt_requested_review_executor.yml", {"ref": "main", "inputs": {"pr": str(number)}})):
                try:
                    api.call("POST", f"actions/workflows/{workflow}/dispatches", body)
                except queue.ApiError as exc:
                    outcome.setdefault("dispatch_refused", []).append(f"{workflow}: {exc}")
            return {"state": "SYNCHRONIZED", "pull_request": number, "head": outcome["head"], "main": main, "seen": seen}
    return {"state": "WAITS_FOR_THE_ONE_UNDER_TEST" if "waits_for" in seen else "NOTHING_TO_SYNC", "main": main, "seen": seen}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("step",))
    args = parser.parse_args(argv)
    repository = os.environ["GITHUB_REPOSITORY"]
    try:
        result = step(queue.GhApi(repository, str(ROOT)), repository, ROOT)
    except (SyncHold, queue.QueueHold, queue.ApiError) as exc:
        print(f"HOLD PR_SYNC: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
