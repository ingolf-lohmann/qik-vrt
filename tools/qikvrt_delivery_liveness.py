#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
"""Detect delivery-liveness violations at the external acceptance boundary.

The finding (2027-01-02, established by the Product Owner's acceptance test, not
by the repository nor by the Authority instance): every *local* check was green
(CI, review gate, axiom audit), yet a deliverable never reached its user-facing
acceptance surface (a published deep link serving the specified page). Local
conformance is not acceptance. A pipeline that only verifies local steps is
blind to end-to-end liveness, so an unchanged external result across repeated
observations registers as silence instead of as the alarm it is.

This detector turns that silence into a detected condition. It is a pure
function over observations; a workflow or a reviewing cognition supplies the
observations (e.g. the HTTP status of the deep link, or whether the bound PR has
merged) and acts on the verdict. Never infer acceptance from local green.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ACCEPTED = "ACCEPTED"
PROGRESSING = "PROGRESSING"
LIVENESS_VIOLATION = "DELIVERY_LIVENESS_VIOLATION"


@dataclass(frozen=True)
class Observation:
    """One observation of a deliverable at its external acceptance boundary.

    `accepted` is the external acceptance criterion itself (e.g. the deep link
    returns 200 and serves the specified content). `acceptance_signal` is the
    raw measured external signal (e.g. "HTTP 404"); a change in it is evidence of
    progress. `local_green` records that local checks passed — it is retained for
    transparency and is deliberately **never** treated as acceptance or progress.
    """

    at: str
    accepted: bool
    acceptance_signal: str
    local_green: bool = False


def evaluate(observations: list[Observation], *, min_stall: int = 3) -> dict[str, Any]:
    """Classify a deliverable's liveness from its observation history.

    - ACCEPTED: the latest observation meets the external acceptance criterion.
    - LIVENESS_VIOLATION: not accepted, and the external `acceptance_signal` has
      not changed across the last `min_stall` observations. This holds even when
      every one of those observations has `local_green=True` — that is precisely
      the blind spot this detector exists to catch.
    - PROGRESSING: otherwise (too few observations, or the signal changed).
    """
    if min_stall < 2:
        raise ValueError("min_stall must be at least 2")
    if not observations:
        return {"state": PROGRESSING, "reason": "no observations yet", "stalled": 0,
                "acceptance_signal": None, "local_green_while_stalled": 0}
    latest = observations[-1]
    if latest.accepted:
        return {"state": ACCEPTED, "reason": "external acceptance criterion met",
                "stalled": 0, "acceptance_signal": latest.acceptance_signal,
                "local_green_while_stalled": 0}
    # Count the trailing run of observations that share the latest external
    # signal and are all unaccepted.
    run = 0
    for obs in reversed(observations):
        if obs.accepted or obs.acceptance_signal != latest.acceptance_signal:
            break
        run += 1
    green_while_stalled = sum(
        1 for obs in observations[-run:] if obs.local_green
    ) if run else 0
    if run >= min_stall:
        return {
            "state": LIVENESS_VIOLATION,
            "reason": (
                f"external acceptance signal {latest.acceptance_signal!r} unchanged "
                f"across {run} observations and never accepted; local green does not "
                f"count as acceptance"
            ),
            "stalled": run,
            "acceptance_signal": latest.acceptance_signal,
            "local_green_while_stalled": green_while_stalled,
        }
    return {"state": PROGRESSING, "reason": "external signal too recent or changing",
            "stalled": run, "acceptance_signal": latest.acceptance_signal,
            "local_green_while_stalled": green_while_stalled}
