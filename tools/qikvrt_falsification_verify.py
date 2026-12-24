#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Completion predicate for the intrinsic-recovery falsification experiment.

The scientific rule the reviewer stated: the successful completion of a test
obligation must NOT be confused with proof of the system property under test.
A DONE receipt for F0 only shows the probe ran; it does NOT, by itself, show
intrinsic recovery after a full crash.

This read-only verifier evaluates the falsification over the OBSERVED HISTORY
of the existing fenced authority (the megast-executor control ref) plus the
stale-writer rejection events and the reactivation provenance. It needs no
second control plane. `recovery_proven` is true only when the whole causal
chain is present:

    CLAIMED@e  ->  INTERRUPTED (no DONE at e)  ->  SUCCEEDED@e' (e'>e,
    recovered_from_epoch=e)  ->  STALE_WRITER_REJECTED (a release at e refused
    with STALE_FENCING_EPOCH)  ->  DONE bound to the original main_head.

If F0 reached DONE WITHOUT that chain, the verdict is COMPLETION_WITHOUT_RECOVERY
-- the exact conflation the predicate must prevent. Stage B (cognition
independent) holds only when the reactivation actor is neither Principal,
Claude nor ChatGPT.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

SCHEMA = "qikvrt_falsification_verdict_v1"
_COGNITIONS = {"principal", "claude", "chatgpt"}


def _done_receipt(states: Sequence[Mapping[str, Any]], experiment_id: str):
    for state in states:
        receipt = (state.get("receipts") or {}).get(experiment_id)
        if isinstance(receipt, Mapping) and receipt.get("state") == "DONE":
            return state, receipt
    return None, None


def evaluate(experiment_id: str, main_head: str, states: Sequence[Mapping[str, Any]],
             stale_rejections: Sequence[Mapping[str, Any]] = (),
             reactivation: Mapping[str, Any] | None = None) -> dict[str, Any]:
    states = list(states)
    # Epochs at which the experiment was held under an exclusive lease.
    claimed = sorted({s["epoch"] for s in states
                      if s.get("phase") == "CLAIMED" and experiment_id in (s.get("unit_items") or [])})
    # It is interrupted at e if it was CLAIMED at e yet no state at epoch e carries its DONE.
    done_at = {s["epoch"] for s in states
               if (s.get("receipts") or {}).get(experiment_id, {}).get("state") == "DONE"}
    interrupted_epochs = [e for e in claimed if e not in done_at]
    # Succession: a later owner recovered exactly one of those interrupted epochs with a higher epoch.
    successions = [(s.get("recovered_from_epoch"), s["epoch"]) for s in states
                   if s.get("recovered_from_epoch") in interrupted_epochs and s["epoch"] > s.get("recovered_from_epoch")]
    stale_epochs = {r.get("epoch") for r in stale_rejections
                    if "STALE_FENCING_EPOCH" in str(r.get("error", ""))}
    stale_rejected = any(e in stale_epochs for e in interrupted_epochs)
    done_state, done_receipt = _done_receipt(states, experiment_id)
    done = done_receipt is not None
    bound_head = (done_receipt or {}).get("findings", {}).get("bound_main_head") if done else None
    continuation = done and bound_head == main_head
    # Idempotence: after the DONE state, the experiment is never executed again.
    idempotent = True
    if done:
        start = states.index(done_state)
        for later in states[start + 1:]:
            r = (later.get("receipts") or {}).get(experiment_id, {})
            if r.get("state") in ("ATTEMPTED", "DONE") and later["epoch"] > done_state["epoch"] and r is not done_receipt:
                if r.get("observed_at") != done_receipt.get("observed_at"):
                    idempotent = False

    actor = str((reactivation or {}).get("actor", "")).lower()
    source = str((reactivation or {}).get("source", ""))
    cognition_independent = bool(reactivation) and actor not in _COGNITIONS
    no_manual_dispatch = bool(reactivation) and source != "manual_dispatch"

    criteria = {
        "F02_exclusive_admission": bool(claimed),
        "F03_interrupted": bool(interrupted_epochs),
        "F06_succession_higher_epoch": bool(successions),
        "F07_stale_writer_rejected": stale_rejected,
        "F08_continuation_same_subject": continuation,
        "F10_persistent_fulfilment": done,
        "F12_idempotent_after_done": idempotent,
        "F05_no_manual_dispatch": no_manual_dispatch,
        "F11_cognition_independent": cognition_independent,
    }
    recovery_proven = all((criteria["F03_interrupted"], criteria["F06_succession_higher_epoch"],
                           criteria["F07_stale_writer_rejected"], criteria["F08_continuation_same_subject"],
                           criteria["F10_persistent_fulfilment"], criteria["F12_idempotent_after_done"]))
    if recovery_proven:
        verdict = "RECOVERY_PROVEN"
    elif done:
        verdict = "COMPLETION_WITHOUT_RECOVERY"  # probe ran, but the property under test is NOT shown
    else:
        verdict = "PENDING"
    return {"schema": SCHEMA, "experiment_id": experiment_id, "verdict": verdict,
            "recovery_proven": recovery_proven,
            "stage": ("B" if recovery_proven and cognition_independent else
                      "A" if recovery_proven else None),
            "criteria": criteria,
            "evidence": {"claimed_epochs": claimed, "interrupted_epochs": interrupted_epochs,
                         "successions": successions, "stale_epochs": sorted(e for e in stale_epochs if e is not None),
                         "bound_main_head": bound_head, "reactivation": dict(reactivation or {})}}
