#!/usr/bin/env python3
"""Continuation frontier: reconcile the existing obligation inventory against the
durable execution receipts, so obligations already fulfilled are never offered
for re-execution and genuinely pending ones are billed accurately.

This is a READ-ONLY reconciliation. It reuses the existing backlog inventory
(docs/QIKVRT_BACKLOG.json) and the durable Mega-ST executor receipts in the
fenced control ref (state.json, schema qikvrt_megast_executor_state_v1). It
executes nothing and mutates nothing.

Eligibility is billed as four SEPARATE properties (never collapsed):

    Eligible(o) = Authorized(o) & Capable(o) & GatesPassed(o) & Pending(o)

A missing technical capability (e.g. needs_unproxied_vantage from a proxied
sandbox) is reported as a capability gap, NOT as a missing authorization and
NOT as a completed obligation.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from typing import Any, Mapping, Sequence

REPO = "ingolf-lohmann/qik-vrt"
CONTROL_REF = "refs/qikvrt/megast-executor/control"
BACKLOG_PATH = "docs/QIKVRT_BACKLOG.json"
HUMAN_PRODUCTION_GATE = "human_production"
# Capabilities an authorized native executor can discharge without a human or an
# out-of-band vantage. The rest need a capable node / host / credential / human.
NATIVE_CAPABILITIES = frozenset({"in_session", "needs_megast", "needs_cross_client_tool"})


def receipts_from_state(state: Mapping[str, Any]) -> dict[str, str]:
    """Map obligation id -> durable receipt state from a megast executor state."""
    receipts = (state or {}).get("receipts") or {}
    return {k: (v.get("state") if isinstance(v, Mapping) else v) for k, v in receipts.items()}


def reconcile(items: Sequence[Mapping[str, Any]], receipts: Mapping[str, str],
              merged_obligations: Sequence[str] = ()) -> dict[str, Any]:
    """Classify each catalogued obligation against verified effects.

    DONE  := a DONE durable receipt, or satisfaction through a merged PR effect.
    Everything else is PENDING, and each pending obligation is billed with its
    four properties so a capability gap is never mistaken for completion."""
    merged = set(merged_obligations)
    done: list[str] = []
    pending: list[dict[str, Any]] = []
    for item in items:
        oid = item.get("id")
        receipt = receipts.get(oid)
        # Done is the UNION of both truth sources, each of which can be stale on
        # its own: the authored catalog status, a DONE durable receipt, or a
        # merged-PR effect. Honouring only one re-offers fulfilled obligations.
        if item.get("status") == "done" or receipt == "DONE" or oid in merged:
            done.append(oid)
            continue
        capability, gate = item.get("capability"), item.get("gate")
        billing = {
            "authorized": item.get("authorization", "granted") == "granted",
            "gates_passed": gate != HUMAN_PRODUCTION_GATE,
            "capable_in_session": capability in NATIVE_CAPABILITIES,
            "pending": True,
        }
        pending.append({"id": oid, "capability": capability, "gate": gate,
                        "receipt": receipt, "billing": billing})
    executable = [p["id"] for p in pending if p["billing"]["authorized"]
                  and p["billing"]["gates_passed"] and p["billing"]["capable_in_session"]]

    def _reason(p: Mapping[str, Any]) -> str:
        if not p["billing"]["authorized"]:
            return "OWNER_DECISION_REQUIRED"
        if not p["billing"]["gates_passed"]:
            return "HUMAN_PRODUCTION_GATE"
        return "CAPABILITY_GAP_" + str(p["capability"]).upper()

    blocked = [{"id": p["id"], "reason": _reason(p)} for p in pending if p["id"] not in executable]
    return {"done": done, "pending": [p["id"] for p in pending],
            "intrinsically_executable_frontier": executable,
            "blocked_pending": blocked, "detail": pending}


def _gh_json(path: str) -> Any:
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _load_live() -> tuple[list[Mapping[str, Any]], dict[str, str]]:
    control = _gh_json(f"repos/{REPO}/git/{CONTROL_REF}")
    csha = control["object"]["sha"]
    state = json.loads(base64.b64decode(_gh_json(f"repos/{REPO}/contents/state.json?ref={csha}")["content"]))
    backlog = json.loads(base64.b64decode(_gh_json(f"repos/{REPO}/contents/{BACKLOG_PATH}")["content"]))
    items = backlog if isinstance(backlog, list) else backlog.get("items", [])
    return items, receipts_from_state(state)


def main(argv: Sequence[str]) -> int:
    merged = [a for a in argv if a and not a.startswith("-")]
    items, receipts = _load_live()
    print(json.dumps(reconcile(items, receipts, merged), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
