#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Completion predicate for the intrinsic-recovery falsification experiment.

Scientific rule: the successful completion of a test obligation must NOT be
confused with proof of the system property under test. A DONE receipt for F0
only shows the probe ran; it does not, by itself, show intrinsic recovery.

This read-only predicate is evaluated over the OBSERVED HISTORY of the existing
fenced authority (the megast-executor control ref), the stale-writer rejection
events, and the per-epoch activation provenance. It needs no second control
plane, and it is designed to be run AUTONOMOUSLY inside CI (see
.github/workflows/qikvrt_falsification_verify.yml) so that neither the Principal
nor any AI client is needed as a verification bus.

STAGE_B_PROVEN requires the full, identity-bound chain (gates R11-R18):

    R11 INTRINSIC_TRIGGER      reactivation by an intrinsic event whose whole
                               provenance carries no external cognition
    R12 OBLIGATION_IDENTITY    identical work_unit_id before and after the crash
    R13 STATE_CONTINUITY       resume at the same persistent anchor (unit + head)
    R14 FENCED_SUCCESSION      successor epoch e' > e with recovered_from_epoch=e
    R15 STALE_WRITER_REJECTED  a release at e refused with STALE_FENCING_EPOCH
    R16 IDEMPOTENCE            no second effect after DONE
    R17 EAP_VERIFIED           independent re-observation bound the effect
    R18 NON_INTERVENTION       no manual reactivation; HAI = HCI = 0
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, Sequence

SCHEMA = "qikvrt_falsification_verdict_v2"
_COGNITIONS = {"principal", "claude", "chatgpt", "openai", "anthropic"}
# Events GitHub raises from its own clock / repository / a prior run, never a
# human or an AI client typing a command.
_INTRINSIC_EVENTS = {"schedule", "push", "workflow_run", "dynamic", "self_dispatch"}


def work_unit_id(unit: Mapping[str, Any]) -> str:
    """Stable identity of a work unit: its item digests and the pinned head.
    Two units are the same obligation iff this id matches."""
    items = {str(k): str(v) for k, v in (unit.get("items") or {}).items()}
    basis = {"items": items, "main_head": unit.get("main_head")}
    return "wu:" + hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()


def _cognition_free(provenance: Mapping[str, Any]) -> bool:
    """Every actor in the activation's whole origin chain is non-cognition, and
    every event in it is intrinsic. An indirectly cognition-caused GitHub event
    (e.g. a workflow a human/AI dispatched) is NOT intrinsic."""
    chain = provenance.get("origin_chain")
    if not isinstance(chain, Sequence) or not chain:
        return False
    for link in chain:
        actor = str(link.get("actor", "")).lower()
        event = str(link.get("event", ""))
        if actor in _COGNITIONS or event not in _INTRINSIC_EVENTS:
            return False
    return True


def evaluate_quota(base: Mapping[str, Any], *, execute_count: int, effect_count: int,
                   quota_before_verify: bool, resumed_phase: str,
                   hai: int = 1, hci: int = 1) -> dict[str, Any]:
    """Acceptance oracle for the quota-interruption scenario (QF01-QF10).

    `base` is a verdict from evaluate() over the same experiment. The quota case
    adds: the API 403 falls BETWEEN a successful, durably-recorded execute and
    the verify; resumption continues AT verify (no second execute), so the
    obligation keeps N_Execute = N_Effect = 1; and the whole recovery stays
    cognition- and intervention-free. A re-execute (execute_count != 1) or a
    second effect falsifies quota resilience even if a DONE was reached.
    """
    g = base.get("gates", {})
    qf = {
        "QF01_execute_evidence_persisted": execute_count >= 1,
        "QF02_quota_403_before_verify": bool(quota_before_verify),
        "QF03_controlled_interruption": g.get("R14_FENCED_SUCCESSION", False) and bool(base.get("evidence", {}).get("interrupted_epochs")),
        "QF04_lease_expired": g.get("R14_FENCED_SUCCESSION", False),
        "QF05_intrinsic_reactivation": g.get("R11_INTRINSIC_TRIGGER", False),
        "QF06_fenced_succession": g.get("R14_FENCED_SUCCESSION", False),
        "QF07_resume_at_verify_no_reexecute": resumed_phase == "verify" and execute_count == 1,
        "QF08_stale_writer_rejected": g.get("R15_STALE_WRITER_REJECTED", False),
        "QF09_release_and_eap_emp": g.get("R17_EAP_VERIFIED", False) and base.get("verdict") in ("STAGE_B_PROVEN", "RECOVERY_PROVEN_STAGE_A"),
        "QF10_single_effect_no_intervention": effect_count == 1 and hai == 0 and hci == 0,
    }
    quota_resilient = all(qf.values())
    return {"schema": "qikvrt_quota_falsification_verdict_v1", "experiment_id": base.get("experiment_id"),
            "quota_resilient_proven": quota_resilient,
            "verdict": "QUOTA_RESILIENT_PROVEN" if quota_resilient else
                       ("QUOTA_RECOVERY_INCOMPLETE" if quota_before_verify else "NOT_A_QUOTA_SCENARIO"),
            "invariants": {"N_Execute": execute_count, "N_Effect": effect_count, "HAI": hai, "HCI": hci},
            "gates": qf, "base_verdict": base.get("verdict")}


def evaluate(experiment_id: str, main_head: str, states: Sequence[Mapping[str, Any]],
             stale_rejections: Sequence[Mapping[str, Any]] = (),
             activations: Mapping[int, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    states = list(states)
    activations = {int(k): v for k, v in (activations or {}).items()}

    claimed = [(s["epoch"], s.get("unit") or {}) for s in states
               if s.get("phase") == "CLAIMED" and experiment_id in ((s.get("unit") or {}).get("items") or {})]
    claimed_epochs = sorted(e for e, _ in claimed)
    units = {e: u for e, u in claimed}
    done_at = {s["epoch"] for s in states
               if (s.get("receipts") or {}).get(experiment_id, {}).get("state") == "DONE"}
    interrupted = [e for e in claimed_epochs if e not in done_at]

    # Fenced succession of exactly one interrupted epoch, with a higher epoch.
    successions = [(s.get("unit", {}).get("recovered_from_epoch"), s["epoch"])
                   for s in states
                   if (s.get("unit") or {}).get("recovered_from_epoch") in interrupted
                   and s["epoch"] > (s.get("unit") or {}).get("recovered_from_epoch")
                   and experiment_id in ((s.get("unit") or {}).get("items") or {})]
    succeeded_from = successions[0][0] if successions else None
    succeeded_epoch = successions[0][1] if successions else None

    # R12/R13: the successor carries the SAME work unit id and anchor as the crash.
    identity_ok = continuity_ok = False
    if succeeded_from is not None and succeeded_epoch is not None:
        before, after = units.get(succeeded_from, {}), units.get(succeeded_epoch, {})
        identity_ok = before and after and work_unit_id(before) == work_unit_id(after)
        continuity_ok = identity_ok and after.get("main_head") == main_head

    stale_epochs = {r.get("epoch") for r in stale_rejections if "STALE_FENCING_EPOCH" in str(r.get("error", ""))}
    stale_rejected = any(e in stale_epochs for e in interrupted)

    done_receipt = next((( (s.get("receipts") or {})[experiment_id])
                         for s in states if (s.get("receipts") or {}).get(experiment_id, {}).get("state") == "DONE"), None)
    done = done_receipt is not None
    eap_verified = bool(done_receipt and done_receipt.get("eap_verified") is True)
    bound_head = (done_receipt or {}).get("findings", {}).get("bound_main_head") if done else None

    # R16 idempotence: after DONE, no further execution of the experiment.
    idempotent = True
    if done:
        seen = False
        for s in states:
            r = (s.get("receipts") or {}).get(experiment_id, {})
            if r.get("state") == "DONE":
                seen = True
            elif seen and r.get("state") in ("ATTEMPTED", "DONE"):
                idempotent = False

    prov = activations.get(succeeded_epoch, {}) if succeeded_epoch is not None else {}
    intrinsic_trigger = _cognition_free(prov)
    non_intervention = bool(prov) and prov.get("manual") is not True and prov.get("hai", 1) == 0 and prov.get("hci", 1) == 0

    gates = {
        "R11_INTRINSIC_TRIGGER": intrinsic_trigger,
        "R12_OBLIGATION_IDENTITY": bool(identity_ok),
        "R13_STATE_CONTINUITY": bool(continuity_ok),
        "R14_FENCED_SUCCESSION": bool(successions),
        "R15_STALE_WRITER_REJECTED": stale_rejected,
        "R16_IDEMPOTENCE": idempotent and done,
        "R17_EAP_VERIFIED": eap_verified,
        "R18_NON_INTERVENTION": non_intervention,
    }
    stage_b_proven = all(gates.values())
    # Stage A: the recovery chain holds but the reactivation was cognition-driven.
    recovery_chain = all((gates["R12_OBLIGATION_IDENTITY"], gates["R13_STATE_CONTINUITY"],
                          gates["R14_FENCED_SUCCESSION"], gates["R15_STALE_WRITER_REJECTED"],
                          gates["R16_IDEMPOTENCE"], gates["R17_EAP_VERIFIED"]))
    if stage_b_proven:
        verdict, stage = "STAGE_B_PROVEN", "B"
    elif recovery_chain and done:
        verdict, stage = "RECOVERY_PROVEN_STAGE_A", "A"
    elif done:
        verdict, stage = "COMPLETION_WITHOUT_RECOVERY", None
    else:
        verdict, stage = "PENDING", None
    return {"schema": SCHEMA, "experiment_id": experiment_id, "verdict": verdict,
            "stage_b_proven": stage_b_proven, "stage": stage, "gates": gates,
            "evidence": {"claimed_epochs": claimed_epochs, "interrupted_epochs": interrupted,
                         "succeeded_from_epoch": succeeded_from, "succeeded_epoch": succeeded_epoch,
                         "work_unit_id": work_unit_id(units.get(succeeded_epoch, units.get(succeeded_from, {}))) if units else None,
                         "bound_main_head": bound_head, "stale_epochs": sorted(e for e in stale_epochs if e is not None),
                         "activation": dict(prov)}}
