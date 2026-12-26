#!/usr/bin/env python3
"""Shared-reference epistemic admission gate (issue #924).

QIK-VRT is the shared reference; each cognition -- natural, artificial, or an
automated node -- is a PARTICIPANT of the information processing, not its sole
authority. Before any AUTHORITATIVE effect (mutation, promotion, completion, or
effect-claim), a participant must present a machine-checkable
reference-application receipt that is:

  - independently issued (the participant's own assertion is not independent
    evidence -- NO_SELF_CERTIFICATION),
  - bound to the current authority HEAD/TREE (not a drifted or replayed one),
  - current with respect to the shared rule (version + content digest),
  - fresh, and bound to the causal work unit,
  - and actually APPLIED (delivery, receipt and application measured separately,
    never collapsed into one self-asserted flag).

This module EVALUATES such a receipt; it never grants one. It fails closed: a
missing, stale, manipulated, unbound, self-certified, not-applied or replayed
receipt blocks the authoritative effect. A read-only diagnosis/recovery path is
always admitted, so enforcement never deadlocks a participant that is only
observing or recovering (issue #924 point 4).

REUSE_BEFORE_CREATE: this is a read-only gate over the existing receipt/digest
and admission patterns (cf. qikvrt_eap_mirror_client.verify_receipt). It is not
a second control plane, writer, timer or host, and it holds the existing
invariants (single-writer/lease/fencing, exact-HEAD/TREE CAS, independent
review, NO_SELF_GRANT) rather than replacing them.
"""
from __future__ import annotations

import datetime
import hashlib
import json
from typing import Any, Mapping, Sequence

RECEIPT_SCHEMA = "qikvrt_shared_reference_application_v1"
# Effects that assert authority over the shared reference. These require a valid
# reference-application receipt. Everything else (pure observation, diagnosis,
# recovery planning) is read-only and always admitted.
AUTHORITATIVE_EFFECTS = frozenset({
    "MUTATION", "PROMOTION", "COMPLETION", "EFFECT_CLAIM", "MERGE", "PUBLICATION",
})
READ_ONLY_EFFECTS = frozenset({"OBSERVE", "DIAGNOSE", "RECOVER", "PLAN"})


class ReceiptLaunderingError(ValueError):
    """Raised when a shared-reference receipt cannot be established from authenticated
    EAP/EMP source evidence and a caller instead tries to supply the binding directly.
    Fail-closed: a receipt is never built from caller-asserted authority, work-unit or
    issuance that the independently-read-back event does not substantiate."""

_REQUIRED_FIELDS = ("schema", "participant_id", "participant_kind", "issuer_id",
                    "rule_version", "rule_digest", "authority_head", "authority_tree",
                    "source_refs", "issued_at", "work_unit_id",
                    "delivered", "received", "applied")
_PARTICIPANT_KINDS = frozenset({"NATURAL", "ARTIFICIAL", "NODE"})


def reference_rule_digest(rule: Mapping[str, Any]) -> str:
    """Content-addressed digest of the shared rule. Deterministic canonical JSON,
    identical bytes to the repo's canon but with no signature-library import, so
    this module loads on a minimal node (cf. the 2026-12-24 minimal-node fix)."""
    canonical = json.dumps(rule, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _parse_iso(value: Any) -> datetime.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=datetime.timezone.utc)


def verify_reference_application(receipt: Any, ctx: Mapping[str, Any]
                                 ) -> tuple[bool, str, dict[str, bool]]:
    """Evaluate one reference-application receipt against the live shared context.

    ctx carries the authoritative truth the receipt is checked against:
    authority_head, authority_tree, expected_rule_digest, min_rule_version,
    work_unit_id, now (datetime), max_age_seconds. Returns (admitted, verdict,
    gates); every gate fails closed."""
    gates = {g: False for g in ("PRESENT", "RULE_CURRENT", "AUTHORITY_BOUND", "FRESH",
                                "WORK_UNIT_BOUND", "APPLIED", "NO_SELF_CERTIFICATION",
                                "NOT_REPLAYED")}
    if not isinstance(receipt, Mapping):
        return False, "RECEIPT_ABSENT", gates
    if receipt.get("schema") != RECEIPT_SCHEMA or any(receipt.get(f) in (None, "") for f in _REQUIRED_FIELDS):
        return False, "RECEIPT_MALFORMED", gates
    if receipt.get("participant_kind") not in _PARTICIPANT_KINDS:
        return False, "RECEIPT_MALFORMED", gates
    gates["PRESENT"] = True

    # NO_SELF_CERTIFICATION: a participant cannot be its own independent evidence.
    if receipt.get("issuer_id") == receipt.get("participant_id"):
        return False, "SELF_CERTIFIED", gates
    gates["NO_SELF_CERTIFICATION"] = True

    # RULE_CURRENT: the receipt applied the current shared rule (version + digest).
    if (int(receipt.get("rule_version", -1)) < int(ctx.get("min_rule_version", 0))
            or receipt.get("rule_digest") != ctx.get("expected_rule_digest")):
        return False, "RULE_STALE_OR_FORGED", gates
    gates["RULE_CURRENT"] = True

    # AUTHORITY_BOUND / NOT_REPLAYED: bound to the current authority HEAD/TREE, so a
    # receipt made against a drifted or earlier authority state cannot be replayed.
    if receipt.get("authority_head") != ctx.get("authority_head") or receipt.get("authority_tree") != ctx.get("authority_tree"):
        return False, "AUTHORITY_DRIFT_OR_REPLAY", gates
    gates["AUTHORITY_BOUND"] = True
    gates["NOT_REPLAYED"] = True

    # FRESH: issued within the admitted window of the current decision.
    issued, now = _parse_iso(receipt.get("issued_at")), ctx.get("now") or datetime.datetime.now(datetime.timezone.utc)
    max_age = int(ctx.get("max_age_seconds", 3600))
    if issued is None or issued > now or (now - issued).total_seconds() > max_age:
        return False, "RECEIPT_STALE", gates
    gates["FRESH"] = True

    # WORK_UNIT_BOUND: causally bound to the obligation being acted on.
    if str(receipt.get("work_unit_id")) != str(ctx.get("work_unit_id")):
        return False, "WORK_UNIT_UNBOUND", gates
    gates["WORK_UNIT_BOUND"] = True

    # APPLIED: delivery, receipt and application are SEPARATE measurements; all
    # three must hold. A delivered-but-not-applied receipt is not application.
    if not (receipt.get("delivered") is True and receipt.get("received") is True and receipt.get("applied") is True):
        return False, "NOT_APPLIED", gates
    gates["APPLIED"] = True

    return True, "SHARED_REFERENCE_ADMITTED", gates


def authoritative_effect_admitted(effect_kind: str, receipt: Any, ctx: Mapping[str, Any]
                                  ) -> tuple[bool, str, dict[str, bool]]:
    """Gate an effect. Read-only effects are always admitted (no deadlock);
    authoritative effects require a valid reference-application receipt; an
    unknown effect kind fails closed."""
    if effect_kind in READ_ONLY_EFFECTS:
        return True, "READ_ONLY_ALWAYS_ADMITTED", {}
    if effect_kind not in AUTHORITATIVE_EFFECTS:
        return False, "UNKNOWN_EFFECT_KIND", {}
    return verify_reference_application(receipt, ctx)


def from_eap_receipt(eap_receipt: Mapping[str, Any], emp_receipt: Mapping[str, Any] | None,
                     *, participant_id: str, participant_kind: str, rule_version: int,
                     rule_digest: str, authority_head: str, authority_tree: str,
                     work_unit_id: str, issued_at: str, source_refs: Sequence[str]
                     ) -> dict[str, Any]:
    """Build a shared-reference receipt from the EXISTING EAP/EMP receipts rather
    than generic fields (issue #924 unit, REUSE_BEFORE_CREATE). The separation is
    enforced structurally: the EAP delivery receipt supplies DELIVERED (durably
    persisted) and RECEIVED (independent readback); only an EMP/effect receipt
    with effect_ack_done supplies APPLIED. A delivery receipt alone is never
    application. The issuer is the EAP principal/ledger, independent of the
    participant, so a participant cannot self-certify through its own submission.

    Anti-laundering (issue #928 review defect 1): the work-unit and issuance
    bindings are ESTABLISHED FROM the independently-read-back EAP event and the
    matching EMP effect receipt, never copied from caller fiat. The caller-supplied
    work_unit_id is an EXPECTATION checked against the authenticated evidence; a
    mismatch, or applied-without-authenticated-effect, is rejected fail-closed with
    ReceiptLaunderingError. authority_head/authority_tree are a separate measurement
    not carried by the EAP event; they are recorded for the gate, which re-checks
    them against the live authority context (AUTHORITY_BOUND) rather than trusting
    the caller, so they cannot be laundered into an admission either."""
    # The independently-read-back event is the authenticated source. Without it
    # there is no evidence to establish any binding from: fail closed.
    event = eap_receipt.get("durable_readback")
    eap_request_id = eap_receipt.get("request_id")
    if (not isinstance(event, Mapping) or not isinstance(eap_request_id, str) or not eap_request_id
            or not isinstance(event.get("payload_digest"), str)
            or not isinstance(event.get("ledger_digest"), str)
            or not isinstance(event.get("id"), str)):
        raise ReceiptLaunderingError("EAP receipt lacks an independently-read-back event; "
                                     "no authenticated evidence to establish a binding from")
    delivered = eap_receipt.get("durable_persisted") is True
    received = eap_receipt.get("independent_sqlite_readback") is True
    # APPLIED requires an EMP effect receipt bound by COMPLETE causal identity to the
    # same request as this EAP delivery (same principal + request_id), with the effect
    # actually acknowledged done. An EMP for another obligation (defect 2) or a caller
    # assertion never establishes application.
    applied = False
    authenticated_work_unit = None
    if emp_receipt is not None:
        if (emp_receipt.get("principal") != participant_id
                or emp_receipt.get("request_id") != eap_request_id):
            raise ReceiptLaunderingError(
                "EMP effect receipt does not bind the same principal+request as the EAP "
                "delivery; cross-obligation evidence cannot establish application")
        authenticated_work_unit = emp_receipt.get("work_unit_id")
        applied = emp_receipt.get("effect_ack_done") is True
    # The work-unit is taken FROM the authenticated effect when one exists. When no
    # effect receipt exists (delivery-only), the EAP event carries no work-unit, so a
    # work-unit claim cannot be authenticated and APPLIED stays false; the caller value
    # is recorded only as an unauthenticated expectation for the gate's WORK_UNIT_BOUND
    # check against the live context. A caller value that contradicts an authenticated
    # effect is laundering and is rejected.
    if authenticated_work_unit is not None:
        if work_unit_id is not None and str(work_unit_id) != str(authenticated_work_unit):
            raise ReceiptLaunderingError(
                f"caller work_unit_id {work_unit_id!r} contradicts the authenticated "
                f"effect work_unit_id {authenticated_work_unit!r}")
        bound_work_unit = authenticated_work_unit
        work_unit_authenticated = True
    else:
        bound_work_unit = work_unit_id
        work_unit_authenticated = False
    # The independent issuer is the EAP LEDGER (which durably persisted and
    # independently read the event back), never the submitting principal -- the
    # principal is the participant, so using it would be self-certification.
    issuer_id = eap_receipt.get("ledger_id") or event["id"].split(":", 1)[0] or "qikvrt-eap-ledger"
    return {"schema": RECEIPT_SCHEMA, "participant_id": participant_id,
            "participant_kind": participant_kind,
            "issuer_id": issuer_id,
            "rule_version": rule_version, "rule_digest": rule_digest,
            "authority_head": authority_head, "authority_tree": authority_tree,
            "source_refs": list(source_refs), "issued_at": issued_at,
            "work_unit_id": bound_work_unit, "work_unit_authenticated": work_unit_authenticated,
            # Authenticated provenance anchors, carried so any verifier can re-bind the
            # receipt to the independently-read-back event instead of trusting its fields.
            "eap_request_id": eap_request_id,
            "eap_ledger_event_id": event["id"],
            "eap_payload_digest": event["payload_digest"],
            "eap_ledger_digest": event["ledger_digest"],
            "delivered": delivered, "received": received, "applied": applied}


def classify_perspectives(contributions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Keep individual cognition outputs as PERSPECTIVE-BOUND contributions, never
    collapsing conflicts into a single 'truth'. Shared storage alone is not proof.
    Returns the distinct perspectives and whether they conflict, preserving origin
    and evidence kind for each (issue #924 point 3)."""
    perspectives = [{
        "participant_id": c.get("participant_id"),
        "claim": c.get("claim"),
        "evidence_kind": c.get("evidence_kind", "INTERPRETATION"),
        "source_ref": c.get("source_ref"),
    } for c in contributions]
    distinct_claims = {p["claim"] for p in perspectives}
    return {"perspectives": perspectives, "n_participants": len({p["participant_id"] for p in perspectives}),
            "conflict": len(distinct_claims) > 1, "collapsed_to_single_truth": False}
