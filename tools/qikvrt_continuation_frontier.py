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


def resumption_condition(item, index):
    """Machine-checkable resumption condition with four INDEPENDENT axes.

    Each axis is read from its own backlog field only; none is derived from or
    hidden by another:

    * AUTHORIZATION_REQUIRED           -- authorization != granted
    * PREDECESSOR_PENDING              -- a blocked_by predecessor is not done
    * EXECUTION_CAPABILITY_UNAVAILABLE -- capability != in_session
    * HUMAN_DECISION_REQUIRED          -- the item itself declares
                                          gate=human_production

    A missing capability (even needs_production_credential) is never turned
    into a human duty here, and an open predecessor never hides a declared
    human gate. Whether a declared human_production gate is a genuine,
    non-delegated decision or only stands in for a missing technical binding
    is a property of the backlog entry, not something this frontier infers.
    """
    unmet = sorted(dep for dep in item.get("blocked_by", [])
                   if (index.get(dep) or {}).get("status") != "done")
    capability = item.get("capability", "in_session")
    axes = {
        "AUTHORIZATION_REQUIRED": item.get("authorization") != "granted",
        "PREDECESSOR_PENDING": bool(unmet),
        "EXECUTION_CAPABILITY_UNAVAILABLE": capability != "in_session",
        "HUMAN_DECISION_REQUIRED": item.get("gate", "none") == "human_production",
    }
    resumes_when = []
    if axes["PREDECESSOR_PENDING"]:
        resumes_when.append("predecessors_done")
    if axes["EXECUTION_CAPABILITY_UNAVAILABLE"]:
        resumes_when.append("capability_available")
    if axes["AUTHORIZATION_REQUIRED"]:
        resumes_when.append("authorization_granted")
    if axes["HUMAN_DECISION_REQUIRED"]:
        resumes_when.append("declared_human_decision_at_execution_time")
    # Predecessors and capabilities clear by themselves; a missing authorization
    # or a declared human decision does not.
    auto = not (axes["AUTHORIZATION_REQUIRED"] or axes["HUMAN_DECISION_REQUIRED"])
    cond = {"axes": axes, "conditions": [k for k, v in axes.items() if v],
            "resumes_when": resumes_when or ["immediately"], "auto_resumable": auto}
    if unmet:
        cond["predecessors"] = unmet
    if axes["EXECUTION_CAPABILITY_UNAVAILABLE"]:
        cond["capability"] = capability
    return cond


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
    ap.add_argument("--no-receipts", action="store_true",
                    help="ignore the executor's durable receipts (JSON status only)")
    args = ap.parse_args(argv[1:])
    items, source, done = backlog.load(args.backlog), "DISABLED", []
    if not args.no_receipts:   # the selector's one source: a fulfilled item is never shown as a hold
        receipts, source = backlog.durable_receipts()
        if receipts is not None:
            items, done = backlog.with_receipts(items, receipts)
    frontier = dict(qualify(items), receipts_source=source, done_by_durable_receipt=done)
    if args.json:
        print(json.dumps(frontier, indent=2, ensure_ascii=False))
        return 0
    print(f"dispatch: {frontier['dispatch']}  "
          f"global_terminated: {frontier['global_terminated']}")
    print(f"  receipts: {source} done={done}")
    print(f"  eligible ({len(frontier['eligible'])}):")
    for e in frontier["eligible"]:
        print(f"    - {e['id']}: {e['title']}")
    print(f"  holds ({len(frontier['holds'])}):")
    for h in frontier["holds"]:
        human = " [needs human]" if h["needs_human"] else ""
        print(f"    - {h['id']}: resumes_when={','.join(h['resumption_condition']['resumes_when'])}{human}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
