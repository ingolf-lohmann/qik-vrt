#!/usr/bin/env python3
"""Canonical shared-reference admission walk (issue #924, unit B).

One admission entry point that EVERY participant -- natural, artificial or node
-- traverses before an authoritative effect. The walk is:

  - reachable for all: a single public function, identical for every participant;
  - traceable (nachvollziehbar): it returns the full per-gate trace, so anyone
    can reconstruct exactly why admission passed or failed and no doubt remains;
  - safe (fail-closed): it never admits an authoritative effect without a valid,
    independently issued, authority-bound, applied reference receipt, and it
    cannot be walked around (the same gate for all, no bypass);
  - documented and persisted: every traversal -- pass OR fail -- is recorded as a
    content-addressed participation receipt, so participation in the QIK-VRT
    epistemic framework is durably on record and stays that way.

REUSE_BEFORE_CREATE: it composes the existing shared-reference gate; it adds no
control plane, writer, timer or host, and it only RECORDS traversals (append
only), never mutating authority. Persistence is injected (record_sink), so the
walk itself writes nothing unless a caller provides a durable sink.
"""
from __future__ import annotations

import datetime
import hashlib
import json
from typing import Any, Callable, Mapping

import qikvrt_shared_reference_admission as admission

PARTICIPATION_SCHEMA = "qikvrt_shared_reference_participation_v1"


def _record_digest(record: Mapping[str, Any]) -> str:
    body = {k: v for k, v in record.items() if k != "record_digest"}
    return "sha256:" + hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def walk_admission(participant: Mapping[str, Any], effect_kind: str, receipt: Any,
                   ctx: Mapping[str, Any],
                   record_sink: Callable[[Mapping[str, Any]], None] | None = None) -> dict[str, Any]:
    """Walk the admission path once. Returns a traceable participation record
    (admitted, verdict, full gate trace, bindings) and, if a durable record_sink
    is given, persists it. The same path for every participant; fail-closed."""
    # Bind the receipt to the participant actually walking: one cannot present
    # another participant's receipt (client-switch / receipt theft). Read-only
    # effects skip this (no receipt needed).
    if (effect_kind in admission.AUTHORITATIVE_EFFECTS and isinstance(receipt, Mapping)
            and receipt.get("participant_id") != participant.get("id")):
        admitted, verdict, gates = False, "PARTICIPANT_MISMATCH", {}
    else:
        admitted, verdict, gates = admission.authoritative_effect_admitted(effect_kind, receipt, ctx)
    record: dict[str, Any] = {
        "schema": PARTICIPATION_SCHEMA,
        "participant_id": participant.get("id"),
        "participant_kind": participant.get("kind"),
        "effect_kind": effect_kind,
        "authority_head": ctx.get("authority_head"),
        "authority_tree": ctx.get("authority_tree"),
        "rule_digest": ctx.get("expected_rule_digest"),
        "work_unit_id": ctx.get("work_unit_id"),
        "admitted": admitted,
        "verdict": verdict,
        "gate_trace": gates,
        "walked_at": (ctx.get("now") or datetime.datetime.now(datetime.timezone.utc)).isoformat(),
    }
    record["record_digest"] = _record_digest(record)
    if record_sink is not None:  # every traversal is recorded -- passes AND refusals
        record_sink(record)
    return record


def file_record_sink(path: str) -> Callable[[Mapping[str, Any]], None]:
    """An append-only JSONL participation ledger: durable, documented, and it
    keeps refusals too, so the full participation history stays reconstructable."""
    def sink(record: Mapping[str, Any]) -> None:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
    return sink


def enforce_authoritative_effect(effect_kind: str, prior_admission: tuple[bool, str],
                                 participant: Mapping[str, Any], shared_ref_receipt: Any,
                                 shared_ref_ctx: Mapping[str, Any],
                                 record_sink: Callable[[Mapping[str, Any]], None] | None = None
                                 ) -> dict[str, Any]:
    """Compose the shared-reference gate IN FRONT OF any existing authoritative
    admission (delegation, governance, review, ...). The effect is admitted only
    when BOTH the prior admission AND the shared-reference walk admit -- a
    fail-closed conjunction, so adding this gate can only ever tighten, never
    loosen, an existing path. Path-agnostic: the upstream decision is injected as
    `prior_admission`, so this wires onto any authoritative path without a second
    control plane. The traversal (pass or refusal) is recorded."""
    prior_ok, prior_verdict = bool(prior_admission[0]), prior_admission[1]
    walk = walk_admission(participant, effect_kind, shared_ref_receipt, shared_ref_ctx, record_sink=record_sink)
    admitted = prior_ok and walk["admitted"]
    verdict = ("AUTHORITATIVE_EFFECT_ADMITTED" if admitted
               else (prior_verdict if not prior_ok else "SHARED_REFERENCE_" + walk["verdict"]))
    return {"admitted": admitted, "verdict": verdict,
            "prior_admission": {"admitted": prior_ok, "verdict": prior_verdict},
            "shared_reference": walk}


def verify_participation_record(record: Mapping[str, Any]) -> bool:
    """A persisted participation record is tamper-evident: recomputing its digest
    must match, so a stored traversal cannot be silently altered after the fact."""
    return isinstance(record, Mapping) and record.get("schema") == PARTICIPATION_SCHEMA \
        and record.get("record_digest") == _record_digest(record)


def verify_ledger(path: str) -> dict[str, Any]:
    """Verify an append-only participation ledger end to end: every line parses,
    every record is tamper-evident, and the set of participants that actually
    APPLIED the shared reference is reported. Read-only."""
    total, intact, applied, broken = 0, 0, set(), []
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return {"ledger": path, "present": False, "total": 0, "intact": 0, "all_intact": False, "applied_participants": []}
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        total += 1
        try:
            rec = json.loads(line)
        except ValueError:
            broken.append(i)
            continue
        if verify_participation_record(rec):
            intact += 1
            if rec.get("admitted"):
                applied.add(rec.get("participant_id"))
        else:
            broken.append(i)
    return {"ledger": path, "present": True, "total": total, "intact": intact,
            "all_intact": total > 0 and intact == total, "broken_lines": broken,
            "applied_participants": sorted(applied)}


def main(argv: list[str]) -> int:
    """Operable entry point: the same admission path, reachable for every
    participant. `inventory` prints the participant roster; `verify-ledger <path>`
    audits a participation ledger. Read-only."""
    import qikvrt_participant_inventory as inventory_tool
    if argv and argv[0] == "verify-ledger" and len(argv) > 1:
        print(json.dumps(verify_ledger(argv[1]), indent=2, ensure_ascii=False))
        return 0
    root = argv[1] if len(argv) > 1 else "."
    inv = inventory_tool.build_inventory(
        inventory_tool._read_json(f"{root}/registry/NODEMESH_INDEX.json"),
        inventory_tool._read_text(f"{root}/.github/CODEOWNERS"))
    print(json.dumps(inv, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
