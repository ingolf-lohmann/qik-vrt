#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Continuation frontier: qualify the trigger graph for intrinsic activation.

This stabilizes the trigger graph on top of the existing, reused components:

* eligibility (the trigger graph itself) -- qikvrt_next_backlog_item.select():
  an obligation is auto-executable iff Authorized AND Capable AND GatesPassed
  (authorization=granted AND capability=in_session AND gate=none);
* native model binding + automatic return-flow -- qikvrt_autonomy_cycle.py:
  a durable dispatch INTENT is checkpointed BEFORE the effect, the native run
  receipt verifies the effect, and bounded retry reconciles -- reused here, not
  re-implemented.

What this module adds, and only this: for every open obligation it emits an
explicit, machine-checkable RESUMPTION CONDITION, and it states the liveness
contract precisely:

    (not A_Principal) and P_pending and Eligible(P)  =>  <> E_verified

Autonomous ACTIVATION (when an obligation is worked) is separate from
MUTATION AUTHORITY (what is permitted). A self-timed activation may resume an
obligation whose preconditions are met WITHOUT a renewed human clock-pulse --
but it never widens authority: a mandatory human gate (human_production, owner
normative decision, independent review / merge) is NEVER auto-satisfied; those
hold until a human/independent party clears them at execution time. A LOCAL
hold is never GLOBAL termination: the frontier is complete only when no open
obligation remains at all.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import qikvrt_next_backlog_item as backlog

SCHEMA = "qikvrt_continuation_frontier_v1"

# Mandatory human / independent gates: an autonomous activation may SELECT and
# PREPARE these, but never clear them itself -- they wait for a human or an
# independent party at execution time. Prior authorization never satisfies them.
_HUMAN_GATED = frozenset({"human_production_gate", "requires_owner_decision"})


def resumption_condition(item, index):
    """A machine-checkable condition under which this obligation becomes eligible
    again, and whether reaching it needs a human or clears autonomously."""
    reason = backlog.surface_reason(item)
    # Dependencies first: an item blocked only by predecessors is not actionable
    # yet; it resumes autonomously once they are done.
    unmet = [dep for dep in item.get("blocked_by", [])
             if (index.get(dep) or {}).get("status") != "done"]
    if unmet:
        # Finished predecessors never replace the item's own human gate: a
        # production change stays human-gated while it waits for them.
        human_after = (item.get("gate") == "human_production"
                       or item.get("authorization") != "granted"
                       or item.get("capability") == "needs_production_credential")
        return {"reason": "blocked_by_predecessors", "resumes_when": "predecessors_done",
                "predecessors": sorted(unmet), "auto_resumable": not human_after,
                "human_gate_after_predecessors": human_after}
    if reason == "human_production_gate":
        return {"reason": reason, "resumes_when": "human_production_release_at_execution_time",
                "auto_resumable": False}
    if reason == "requires_owner_decision":
        return {"reason": reason, "resumes_when": "owner_normative_decision",
                "auto_resumable": False}
    if reason.startswith("blocked_capability:"):
        capability = reason.split(":", 1)[1]
        # A needs_production_credential capability, even once technically present,
        # still faces the human_production gate at execution time; flag it so a
        # self-timed resumption cannot mistake capability for authority.
        human_after = capability == "needs_production_credential"
        return {"reason": reason, "resumes_when": "capability_available",
                "capability": capability, "auto_resumable": not human_after,
                "human_gate_after_capability": human_after}
    return {"reason": reason, "resumes_when": "immediately", "auto_resumable": True}


def qualify(items):
    index = backlog._by_id(items)
    selection = backlog.select(items)
    open_items = [it for it in items if it.get("status") == "open"]

    eligible, holds = [], []
    for it in open_items:
        actionable = backlog.is_actionable(it, index)
        if actionable and backlog.is_auto_executable(it):
            eligible.append({"id": it["id"], "title": it.get("title"),
                             "priority": it.get("priority")})
            continue
        cond = resumption_condition(it, index)
        holds.append({"id": it["id"], "title": it.get("title"),
                      "priority": it.get("priority"),
                      "resumption_condition": cond,
                      "needs_human": not cond["auto_resumable"]})

    eligible.sort(key=lambda e: (e.get("priority", 1_000_000), str(e["id"])))
    holds.sort(key=lambda h: (h.get("priority", 1_000_000), str(h["id"])))

    # Local hold is never global termination: the frontier terminates globally
    # only when NO open obligation remains at all.
    global_terminated = not open_items
    return {
        "schema": SCHEMA,
        "dispatch": selection["dispatch"],
        "eligible": eligible,
        "holds": holds,
        "global_terminated": global_terminated,
        "continuation_required": not global_terminated,
        "liveness": {
            "formula": "(not A_Principal) and P_pending and Eligible(P) => <> E_verified",
            "eligible_definition": "Authorized(P) and Capable(P) and GatesPassed(P)",
            "auto_resumable_holds": [h["id"] for h in holds if not h["needs_human"]],
            "human_gated_holds": [h["id"] for h in holds if h["needs_human"]],
            "note": ("A self-timed activation may resume an auto_resumable hold once its "
                     "precondition holds, without a renewed human clock-pulse. A human_gated "
                     "hold is never auto-cleared; it waits for a human/independent party at "
                     "execution time. No unattended writer widens authority or satisfies a "
                     "mandatory human gate."),
        },
        "counts": selection["counts"],
    }


def main(argv):
    ap = argparse.ArgumentParser(description="QIK-VRT continuation frontier (read-only).")
    ap.add_argument("--backlog", default=backlog.DEFAULT_BACKLOG)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv[1:])
    frontier = qualify(backlog.load(args.backlog))
    if args.json:
        print(json.dumps(frontier, indent=2, ensure_ascii=False))
        return 0
    print(f"dispatch: {frontier['dispatch']}  "
          f"global_terminated: {frontier['global_terminated']}")
    print(f"  eligible ({len(frontier['eligible'])}):")
    for e in frontier["eligible"]:
        print(f"    - {e['id']}: {e['title']}")
    print(f"  holds ({len(frontier['holds'])}):")
    for h in frontier["holds"]:
        human = " [needs human]" if h["needs_human"] else ""
        print(f"    - {h['id']}: resumes_when={h['resumption_condition']['resumes_when']}{human}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
