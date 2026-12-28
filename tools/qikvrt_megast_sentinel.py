#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Watch exactly one Mega ST owner run and succeed it if it dies.

The claim job starts this as a run of its own, so it survives whatever kills the
owner. It looks at the owner with widening gaps. When the owner has ended and
the durable state still names it as holder, the lease was never returned: that
is the stall, and the executor is activated once more. The successor then
continues the same unit with a higher epoch. The sentinel cannot write the
state; it holds no content right. If it is lost itself, the next event recovers
the unit (claim sees the lease of a finished run).

It ends with its owner (Owner, 28 December 2026: no waiting for dates). It never
waits for an obligation; what is ready is started by the release job itself.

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
LOOKS = (15, 30, 60, 120, 240)      # seconds between looks; the last one repeats
LONGEST_OWNER = 3 * 3600            # above the sum of the owner's job timeouts (75 + 4 * 15 minutes)
MOST_STALLS = megast.MAX_DIRECT_SUCCESSORS + megast.backlog.MAX_ITEMS_PER_RUN   # in a row without any result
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
    if state["failures"] >= MOST_STALLS:    # every item has been alone by now: more of the same changes nothing
        return {"state": "HELD_FOR_THE_NEXT_EVENT", "owner": owner, "epoch": state["epoch"], "crash_injected": crashed}
    control.call("POST", f"actions/workflows/{EXECUTOR}/dispatches", {"ref": "main", "inputs": {"origin": str(own_run)}})
    return {"state": "STALL_DETECTED_SUCCESSOR_STARTED", "owner": owner, "epoch": state["epoch"],
            "owner_conclusion": run.get("conclusion"), "crash_injected": crashed}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--owner", type=int, required=True)
    parser.add_argument("--attempt", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        items = megast.all_items(ROOT)
        control = megast.Control(os.environ["GITHUB_REPOSITORY"])
        control.patience = megast.OUTWAIT
        result = watch(control, items, owner=args.owner, attempt=args.attempt,
                       own_run=int(os.environ["GITHUB_RUN_ID"]))
    except megast.Hold as exc:
        print(json.dumps({"state": "HOLD", "reason": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
