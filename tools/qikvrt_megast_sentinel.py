#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Watch exactly one Mega ST owner run and succeed it if it dies.

The claim job starts this as a run of its own, so it survives whatever kills the
owner. It looks at the owner with widening gaps. When the owner has ended and
the durable state still names it as holder, the lease was never returned: that
is the stall, and the executor is activated once more. The successor then
continues the same unit with a higher epoch. The sentinel cannot write the
state; it holds no content right. If it is lost itself, the clock takes over.

When the owner ended properly the sentinel stays (Owner, 26 December 2026: as
long as the backlog is not empty, idling is inadmissible). It sleeps until the
next obligation becomes due and activates the executor then. A newer owner has
its own sentinel; the older one leaves. Before its time runs out it hands over
to a fresh run of itself.

Someone who cancels an owner run normally stops it: the release job still
returns the lease, so there is no stall and no successor; the sentinel leaves too.

Rehearsal: for a unit with a falsification item marked "crash_once" the
sentinel kills the first owner during execution (force-cancel, no clean-up
runs). A resumed unit is never killed again.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_megast_executor as megast  # noqa: E402

EXECUTOR = "qikvrt_backlog_executor.yml"
SENTINEL = "qikvrt_megast_sentinel.yml"
STAY = 280 * 60                     # together with watching; the job may last 350 minutes
SLICE = 1800                        # look at least this often whether a newer owner took over
GRACE = 120                         # the release job starts a direct successor itself
LOOKS = (15, 30, 60, 120, 240)      # seconds between looks; the last one repeats
LONGEST_OWNER = 2 * 3600            # beyond this the clock decides (lease expiry)
CRASH_LOOKS = 100                   # every 4 s: how long an execute step is awaited
SETTLE_LOOKS = 5


def marked_for_crash(unit: Mapping[str, Any], items: Sequence[Mapping[str, Any]]) -> bool:
    return unit.get("recovered_from_epoch") is None and any(
        it["id"] in unit["items"] and it.get("runner_handler") == "falsification_probe"
        and (it.get("runner_args") or {}).get("crash_once") is True for it in items)


def executing(control: Any, run_id: int) -> str:
    """Status of the owner's execute step: none, in_progress or completed."""
    for job in control.call("GET", f"actions/runs/{run_id}/jobs?per_page=100")["jobs"]:
        if job["name"] == "execute":
            for step in job.get("steps") or []:
                if step["name"].startswith("Activate the virtual Mega ST"):
                    return step["status"]
    return "none"


def crash(control: Any, run_id: int, pause: Callable[[float], None]) -> bool:
    for _ in range(CRASH_LOOKS):
        status = executing(control, run_id)
        if status == "completed":
            return False
        if status == "in_progress":
            control.call("POST", f"actions/runs/{run_id}/force-cancel")
            return True
        pause(4)
    return False


def watch(control: Any, items: Sequence[Mapping[str, Any]], *, owner: int, attempt: int, own_run: int,
          pause: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    holder = {"run_id": owner, "run_attempt": attempt}

    def held() -> dict[str, Any] | None:
        _, state = megast.read(control)
        same = state is not None and state["phase"] == "CLAIMED" and all(state["holder"][k] == holder[k] for k in holder)
        return state if same else None

    state = held()
    if state is None:
        return {"state": "OWNER_ALREADY_SUCCEEDED_OR_RELEASED", "owner": owner}
    crashed = marked_for_crash(state["unit"], items) and crash(control, owner, pause)
    waited, looks = 0, 0
    while True:
        run = control.call("GET", f"actions/runs/{owner}")
        if run["status"] == "completed" or run.get("run_attempt", attempt) != attempt:
            break
        if waited >= LONGEST_OWNER:
            return {"state": "OWNER_STILL_RUNNING", "owner": owner, "crash_injected": crashed}
        gap = LOOKS[min(looks, len(LOOKS) - 1)]
        pause(gap)
        waited, looks = waited + gap, looks + 1
    state = held()
    if state is None:
        return {"state": "LEASE_RETURNED", "owner": owner, "crash_injected": crashed}
    # A unit that keeps killing its owners is retried ever more slowly.
    if state["failures"]:
        pause(min(60 * 2 ** (state["failures"] - 1), 3600))
        if held() is None:
            return {"state": "LEASE_RETURNED", "owner": owner, "crash_injected": crashed}
    control.call("POST", f"actions/workflows/{EXECUTOR}/dispatches", {"ref": "main", "inputs": {"origin": str(own_run)}})
    return {"state": "STALL_DETECTED_SUCCESSOR_STARTED", "owner": owner, "epoch": state["epoch"],
            "owner_conclusion": run.get("conclusion"), "crash_injected": crashed}


def stay(control: Any, items: Sequence[Mapping[str, Any]], *, owner: int, attempt: int, own_run: int, seconds: float,
         pause: Callable[[float], None] = time.sleep, now: Callable[[], Any] = megast.now_utc) -> dict[str, Any]:
    """No obligation may become due while nobody is there to run it. Grants nothing: the claim job admits and selects."""
    _, state = megast.read(control)
    if state is None:
        return {"state": "NO_STATE"}
    epoch, left = state["epoch"], seconds

    def succeeded() -> bool:
        return state["phase"] == "CLAIMED" or state["epoch"] != epoch

    def start(workflow: str, inputs: Mapping[str, str]) -> None:
        control.call("POST", f"actions/workflows/{workflow}/dispatches", {"ref": "main", "inputs": dict(inputs)})

    gap = GRACE
    while not succeeded():
        pause(gap)
        left -= gap
        _, state = megast.read(control)
        if succeeded():
            break
        receipts, moment = state["receipts"], now()
        if megast.resting_phase(items, receipts) == "IDLE":
            return {"state": "BACKLOG_EMPTY", "epoch": epoch}
        if control.call("GET", f"actions/runs/{owner}").get("conclusion") == "cancelled":
            return {"state": "STOPPED_BY_CANCELLATION", "epoch": epoch}
        if megast.ready_items(items, receipts, moment):
            if state["failures"]:       # a unit that keeps failing is retried ever more slowly
                pause(min(60 * 2 ** (state["failures"] - 1), 3600))
                _, state = megast.read(control)
                if succeeded():
                    break
            start(EXECUTOR, {"origin": str(own_run)})
            return {"state": "DUE_WORK_STARTED", "epoch": epoch}
        times = [w["not_before"] for w in megast.waiting_items(items, receipts, moment)
                 if w["not_before"] and not w["clock_only"]]
        if not times:
            return {"state": "NOTHING_WILL_BECOME_DUE", "epoch": epoch}
        if left <= 0:
            start(SENTINEL, {"owner_run": str(owner), "owner_attempt": str(attempt)})
            return {"state": "HANDED_OVER", "epoch": epoch, "next_due": min(times)}
        gap = max(5, min((megast.parse_time(min(times)) - moment).total_seconds() + 1, SLICE, left))
    return {"state": "NEWER_OWNER", "epoch": epoch}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--owner", type=int, required=True)
    parser.add_argument("--attempt", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        items, begun = megast.all_items(ROOT), time.monotonic()
        control = megast.Control(os.environ["GITHUB_REPOSITORY"])
        control.patience = megast.OUTWAIT
        result = watch(control, items, owner=args.owner, attempt=args.attempt,
                       own_run=int(os.environ["GITHUB_RUN_ID"]))
        if result["state"] in ("LEASE_RETURNED", "OWNER_ALREADY_SUCCEEDED_OR_RELEASED"):
            print(json.dumps(result, sort_keys=True), flush=True)
            result = stay(control, items, owner=args.owner, attempt=args.attempt, own_run=int(os.environ["GITHUB_RUN_ID"]),
                          seconds=STAY - (time.monotonic() - begun))
    except megast.Hold as exc:
        print(json.dumps({"state": "HOLD", "reason": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
