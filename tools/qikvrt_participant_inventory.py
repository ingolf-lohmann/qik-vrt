#!/usr/bin/env python3
"""Participant inventory for the shared-reference framework (issue #924, unit A).

Read-only enumeration of every admitted cognition and automated node that
participates in QIK-VRT, with -- per participant -- the SEPARATELY measured
status of shared-reference delivery, receipt and application. Shared storage or
mere listing is not application; a participant counts as having applied the
shared reference only when an independent application receipt says so.

REUSE_BEFORE_CREATE: it reads the EXISTING registries rather than inventing a
roster -- registry/NODEMESH_INDEX.json (mesh nodes) and .github/CODEOWNERS
(owning participants). It creates no participant, mutates nothing, and admits
nothing; it only reports who may participate and where each stands.
"""
from __future__ import annotations

import json
import re
from typing import Any, Mapping, Sequence

# Participants the project treats as natural persons (vs artificial cognitions /
# automated bots). Everything else owning code is reported UNKNOWN-kind, never
# silently assumed, because kind affects how a receipt is weighed.
_NATURAL = frozenset({"ingolf-lohmann"})
_ARTIFICIAL_HINT = re.compile(r"(bot|copilot|agent|gpt|claude|executor)", re.IGNORECASE)
_CODEOWNER_TOKEN = re.compile(r"@([A-Za-z0-9][-A-Za-z0-9_/]*(?:\[bot\])?)")


def _kind_of(identity: str) -> str:
    if identity in _NATURAL:
        return "NATURAL"
    if _ARTIFICIAL_HINT.search(identity):
        return "ARTIFICIAL"
    return "UNKNOWN"


def nodes_from_mesh(index: Mapping[str, Any]) -> list[dict[str, Any]]:
    out = []
    for node in (index.get("nodes") or []):
        if not isinstance(node, Mapping):
            continue
        out.append({"id": node.get("guid") or node.get("id"), "kind": "NODE", "source": "NODEMESH_INDEX",
                    "mesh_status": node.get("effective_status", "UNKNOWN")})
    return out


def participants_from_codeowners(codeowners_text: str) -> list[dict[str, Any]]:
    seen, out = set(), []
    for identity in _CODEOWNER_TOKEN.findall(codeowners_text or ""):
        if identity in seen:
            continue
        seen.add(identity)
        out.append({"id": identity, "kind": _kind_of(identity), "source": "CODEOWNERS", "mesh_status": None})
    return out


def _reference_status(participant_id: str, receipts_by_participant: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Delivery, receipt and application are three SEPARATE measurements; a
    participant with no independent application receipt is UNKNOWN, never assumed
    applied merely because it is listed."""
    r = (receipts_by_participant or {}).get(participant_id)
    if not isinstance(r, Mapping):
        return {"delivered": False, "received": False, "applied": False, "state": "UNKNOWN"}
    delivered, received, applied = bool(r.get("delivered")), bool(r.get("received")), bool(r.get("applied"))
    state = "APPLIED" if applied else ("RECEIVED" if received else ("DELIVERED" if delivered else "PENDING"))
    return {"delivered": delivered, "received": received, "applied": applied, "state": state}


def build_inventory(mesh_index: Mapping[str, Any] | None, codeowners_text: str | None,
                    receipts_by_participant: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Merge the existing registries into one deduplicated participant inventory,
    each entry carrying its separately measured shared-reference status."""
    merged: dict[str, dict[str, Any]] = {}
    for entry in nodes_from_mesh(mesh_index or {}) + participants_from_codeowners(codeowners_text or ""):
        pid = entry.get("id")
        if not pid:
            continue
        if pid in merged:  # same participant from several registries -> keep all sources
            merged[pid]["sources"].append(entry["source"])
            if entry.get("mesh_status") and not merged[pid].get("mesh_status"):
                merged[pid]["mesh_status"] = entry["mesh_status"]
            continue
        merged[pid] = {"id": pid, "kind": entry["kind"], "sources": [entry["source"]],
                       "mesh_status": entry.get("mesh_status"),
                       "reference": _reference_status(pid, receipts_by_participant or {})}
    participants = sorted(merged.values(), key=lambda p: str(p["id"]))
    applied = [p["id"] for p in participants if p["reference"]["applied"]]
    return {"schema": "qikvrt_participant_inventory_v1", "n_participants": len(participants),
            "n_applied": len(applied), "participants": participants,
            "all_applied": bool(participants) and len(applied) == len(participants)}


def _read_json(path: str) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return ""


def main(argv: Sequence[str]) -> int:
    root = argv[0] if argv else "."
    inventory = build_inventory(_read_json(f"{root}/registry/NODEMESH_INDEX.json"),
                                _read_text(f"{root}/.github/CODEOWNERS"))
    print(json.dumps(inventory, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
