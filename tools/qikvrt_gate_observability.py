#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
"""Name the state the reflexive watchdog's resource-allocation model could not see.

The #1119 deadlock was not a writer cycle and not a stale writer lease. It was a
divergence between two gates: the integration queue's own ``gate()`` reported
ADMITTED (lease live, head bound, base unchanged), while GitHub's *required*
code-owner-review status was never established at the PR's synced head, because
the gate workflow only runs under ``github.ref == 'refs/heads/main'``. Every
local instrument was green; the merge was refused forever without an outside
actor.

This detector is read-only and models exactly that state, so it can be observed
instead of only felt as an acceptance-test failure. It does not merge, dispatch,
mutate refs, or treat its own verdict as gate success.
"""
from __future__ import annotations

import argparse
import json
import sys

OK = "OK"
PROGRESSING = "PROGRESSING"                       # a run is still establishing the head status
GATE_OBSERVABILITY_DEADLOCK = "GATE_OBSERVABILITY_DEADLOCK"

_REQUIRED_SUCCESS = "success"


def classify(queue_admits: bool, head_required_status: str, head_check_active: bool) -> dict:
    """Classify the queue-gate / head-status divergence.

    queue_admits:         the integration queue's own gate() says ADMITTED.
    head_required_status: GitHub's combined required-review status *at the exact
                          PR head* ("success" / "pending" / "failure" / "").
    head_check_active:    a run is still in progress at that head (the status may
                          yet move on its own).
    """
    status = (head_required_status or "").strip().lower()
    if status == _REQUIRED_SUCCESS:
        return {"state": OK, "reason": "required status established at head"}
    if not queue_admits:
        # The queue itself is still holding; ordinary, not the blind-spot state.
        return {"state": OK, "reason": "queue does not admit yet; no divergence"}
    if head_check_active:
        # A run may still post the status; this is genuine progress, not a deadlock.
        return {"state": PROGRESSING, "reason": "status not yet posted; a run is active at head"}
    # Queue says go, the required status at the exact head is not success, and
    # nothing is running to move it. Only an outside actor will change this.
    return {
        "state": GATE_OBSERVABILITY_DEADLOCK,
        "reason": "queue admits but required status at PR head is not success and no run is active; "
                  "local checks can all be green while the merge stays refused",
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--queue-admits", action="store_true")
    p.add_argument("--head-status", default="")
    p.add_argument("--head-active", action="store_true")
    a = p.parse_args(argv)
    out = classify(a.queue_admits, a.head_status, a.head_active)
    print(json.dumps(out, indent=1, sort_keys=True))
    return 0 if out["state"] != GATE_OBSERVABILITY_DEADLOCK else 2


if __name__ == "__main__":
    sys.exit(main())
