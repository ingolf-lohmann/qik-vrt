#!/usr/bin/env python3
"""Bind the shared-reference inventory and participation ledger to the EXISTING
EAP/EMP receipt sources (issue #924 implementation).

The earlier shared-reference units took receipts as injected data. This binds
them to the real receipts the running system already produces: an EAP delivery
receipt (qikvrt_eap_mirror_client.verify_receipt) establishes DELIVERED +
RECEIVED for its principal; an EMP / effect receipt (state EFFECT_ACK_DONE,
effect_ack_done) establishes APPLIED. Delivery is never application, and the
issuer is the EAP ledger principal -- never the participant itself -- so a
participant cannot self-certify through its own submission.

The receipt source is INJECTED (a sequence of already-read EAP/EMP receipts), so
this runs against the live qikvrt_eap_mirror_client.Client in production and
against stubs in tests, with no second control plane and no network coupling in
the module itself. Read-only mapping; it records participation only when a
durable sink is provided.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence

import qikvrt_participant_inventory as inventory_tool
import qikvrt_shared_reference_admission as admission
import qikvrt_shared_reference_walk as walk


def participant_status_from_eap(eap_receipts: Sequence[Mapping[str, Any]],
                                emp_receipts: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, bool]]:
    """Per-participant delivery/receipt/application derived from the real
    receipts. The three are measured SEPARATELY: an EAP receipt can mark
    delivered/received without ever marking applied; only an EMP effect receipt
    marks applied."""
    status: dict[str, dict[str, bool]] = {}

    def slot(principal: str) -> dict[str, bool]:
        return status.setdefault(principal, {"delivered": False, "received": False, "applied": False})

    for r in eap_receipts:
        s = slot(r.get("principal"))
        if r.get("durable_persisted") is True:
            s["delivered"] = True
        if r.get("independent_sqlite_readback") is True:
            s["received"] = True
    for e in emp_receipts:
        if e.get("effect_ack_done") is True:
            slot(e.get("principal"))["applied"] = True
    return status


def enrich_inventory(mesh_index: Mapping[str, Any] | None, codeowners_text: str | None,
                     eap_receipts: Sequence[Mapping[str, Any]],
                     emp_receipts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The participant inventory with each participant's REAL shared-reference
    status from the EAP/EMP receipts, rather than UNKNOWN placeholders."""
    return inventory_tool.build_inventory(mesh_index, codeowners_text,
                                          participant_status_from_eap(eap_receipts, emp_receipts))


def _emp_for(principal: str, request_id: Any, work_unit_id: Any,
             emp_receipts: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """Match an EMP effect receipt by COMPLETE causal identity -- principal AND the
    exact request_id AND the exact work_unit_id of the obligation being acted on --
    never by principal alone (issue #928 review defect 2). Matching by principal
    alone let an unrelated completed effect of the same participant satisfy the
    application condition (cross-obligation replay); the full-identity match closes
    that. request_id/work_unit_id must be present to match at all (fail-closed)."""
    if not request_id or not work_unit_id:
        return None
    for e in emp_receipts:
        if (e.get("principal") == principal and e.get("request_id") == request_id
                and e.get("work_unit_id") == work_unit_id and e.get("effect_ack_done") is True):
            return e
    return None


def record_applications(eap_receipts: Sequence[Mapping[str, Any]],
                        emp_receipts: Sequence[Mapping[str, Any]], *,
                        binding: Mapping[str, Any], ctx: Mapping[str, Any], effect_kind: str = "MERGE",
                        record_sink: Callable[[Mapping[str, Any]], None] | None = None) -> list[dict[str, Any]]:
    """For each EAP receipt, build the shared-reference receipt from the real
    EAP (+ matching EMP) evidence and walk the canonical admission path, recording
    the traversal. `binding` supplies the rule/authority/work-unit the receipt is
    checked against. Returns the per-participant walk results."""
    results = []
    for r in eap_receipts:
        principal = r.get("principal")
        emp = _emp_for(principal, r.get("request_id"), binding["work_unit_id"], emp_receipts)
        receipt = admission.from_eap_receipt(
            r, emp, participant_id=principal, participant_kind=binding.get("participant_kind", "ARTIFICIAL"),
            rule_version=binding["rule_version"], rule_digest=binding["rule_digest"],
            authority_head=binding["authority_head"], authority_tree=binding["authority_tree"],
            work_unit_id=binding["work_unit_id"], issued_at=binding["issued_at"],
            source_refs=binding.get("source_refs", ["AI", "AI_CONTEXT.json"]))
        results.append(walk.walk_admission({"id": principal, "kind": receipt["participant_kind"]},
                                           effect_kind, receipt, ctx, record_sink=record_sink))
    return results


def records_from_client(client: Any, digests: Sequence[str]) -> list[dict[str, Any]]:
    """Live path: read EAP records for the given digests from the existing
    qikvrt_eap_mirror_client.Client. Not exercised in the sandbox (needs the live
    EAP service); the mapping functions above are what the tests verify."""
    return [client.call("/api/eap/records/" + d) for d in digests]
