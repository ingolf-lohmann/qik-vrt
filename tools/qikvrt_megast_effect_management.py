#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""EMP for the Mega ST: manage open and fulfilled effect obligations.

EAP acknowledges one observed effect. EMP answers what EAP cannot: is every
admitted obligation still accounted for, across crashes and successors? It
folds the complete history of the executor's state ref, commit by commit, into
a ledger with its own durable ref. An obligation is one item in one exact
version (its digest). It stays OPEN until a verified EAP protocol for exactly
this obligation is found; it must be fulfilled at most once and never be
executed again afterwards. The executor's own word is not used: each stored
protocol is verified again.

It also gives the verdict on rehearsals of the intrinsic continuation. This
needs the provenance of the runs, read from GitHub: who and what started them.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_megast_executor as megast  # noqa: E402

SCHEMA = "qikvrt_megast_effect_management_v1"
LEDGER_REF = "refs/qikvrt/megast-effect-management/ledger"
MESSAGE = "qikvrt megast effect management"
BOT = "github-actions[bot]"
MAX_COMMITS = 400


class LedgerRef(megast.Control):
    ref, message = LEDGER_REF, MESSAGE


class ReadOnly:
    """The live executor state for the stale-owner probe; any write is refused."""

    def __init__(self, control: Any):
        self.head, self.load = control.head, control.load

    def store(self, *_: Any) -> str:
        raise AssertionError("STALE_OWNER_REACHED_THE_WRITE")


def empty() -> dict[str, Any]:
    return {"schema": SCHEMA, "through": None, "epoch": 0, "obligations": {}, "claims": {}, "violations": []}


def history(control: Any, through: str | None) -> list[tuple[str, dict[str, Any]]]:
    """States after `through`, oldest first; a rewritten history is not accepted."""
    found, commit = [], control.head()
    while commit is not None and commit != through:
        if len(found) >= MAX_COMMITS:
            raise megast.Hold("EMP_HISTORY_TOO_LONG")
        found.append((commit, megast.valid_state(control.load(commit))))
        parents = control.parents(commit)
        if len(parents) > 1:
            raise megast.Hold("EMP_HISTORY_NOT_LINEAR")
        commit = parents[0] if parents else None
    if commit != through:
        raise megast.Hold("EMP_HISTORY_REWRITTEN")
    return found[::-1]


def fulfilled(receipt: Mapping[str, Any]) -> bool:
    """A DONE receipt counts only with an intact EAP protocol for this very item."""
    from src import qikvrt_effect_ack as eap
    try:
        protocol = eap.ResponsibilityProtocol.from_dict(receipt["effect_ack"]["responsibility_protocol"])
        eap.verify_protocol(protocol)
    except (KeyError, TypeError, ValueError, eap.ProtocolIntegrityError):
        return False
    return (receipt["state"] == "DONE" and protocol.state is eap.EffectState.EFFECT_ACK_DONE
            and protocol.input_id.endswith(f":{receipt['epoch']}:{receipt['item_id']}"))


def fold(ledger: Mapping[str, Any], states: Sequence[tuple[str, Mapping[str, Any]]]) -> dict[str, Any]:
    book = json.loads(json.dumps(ledger))
    obligations, claims, violations = book["obligations"], book["claims"], book["violations"]
    for commit, state in states:
        epoch = state["epoch"]
        if state["phase"] == "CLAIMED":
            if epoch != book["epoch"] + 1:
                violations.append({"commit": commit, "kind": "EPOCH_NOT_SUCCESSIVE", "epoch": epoch})
            unit = state["unit"]
            before = unit.get("recovered_from_epoch")
            claims[str(epoch)] = {"commit": commit, "holder": state["holder"], "main_head": unit["main_head"],
                                  "items": unit["items"], "recovered_from_epoch": before}
            if state.get("discovery_required"):
                claims[str(epoch)]["discovery_required"] = True
            for name, digest in unit["items"].items():
                entry = obligations.setdefault(f"{name}@{digest}", {
                    "item_id": name, "state": "OPEN", "epochs": [], "interrupted_epochs": [], "fulfilled_epoch": None})
                if entry["state"] == "FULFILLED":
                    violations.append({"commit": commit, "kind": "EXECUTED_AFTER_FULFILMENT", "item": name})
                entry["epochs"].append(epoch)
                if before is not None and before in entry["epochs"]:
                    entry["interrupted_epochs"].append(before)
        else:
            claim = claims.get(str(epoch), {})
            if claim.get("discovery_required") or state.get("discovery_required"):
                if not megast.verify_discovery(state, claim.get("commit"), claim.get("main_head")):
                    violations.append({"commit": commit, "kind": "INVALID_COMPLETION_DISCOVERY", "epoch": epoch})
                elif state.get("discovery"):
                    claim["discovery_digest"] = state["discovery_digest"]
            if epoch < book["epoch"]:
                violations.append({"commit": commit, "kind": "EPOCH_WENT_BACK", "epoch": epoch})
            for name, receipt in state["receipts"].items():
                entry = obligations.setdefault(f"{name}@{receipt['item_digest']}", {
                    "item_id": name, "state": "OPEN", "epochs": [receipt["epoch"]], "interrupted_epochs": [], "fulfilled_epoch": None})
                if receipt["state"] != "DONE":
                    continue
                if not fulfilled(receipt):
                    violations.append({"commit": commit, "kind": "DONE_WITHOUT_VALID_EAP", "item": name})
                elif entry["state"] != "FULFILLED":     # also one taken for superseded: its receipt proves it lives
                    entry.update(state="FULFILLED", fulfilled_epoch=receipt["epoch"], observed_at=receipt["observed_at"],
                                 protocol_hash=receipt["effect_ack"]["responsibility_protocol"]["protocol_hash"])
                elif entry["fulfilled_epoch"] != receipt["epoch"]:
                    violations.append({"commit": commit, "kind": "FULFILLED_TWICE", "item": name})
        lost = [key for key, entry in obligations.items() if entry["state"] == "FULFILLED"
                and state["receipts"].get(entry["item_id"], {}).get("item_digest") == key.partition("@")[2]
                and state["receipts"][entry["item_id"]]["state"] != "DONE"]
        violations += [{"commit": commit, "kind": "FULFILMENT_WITHDRAWN", "item": key} for key in lost]
        book["epoch"], book["through"] = max(book["epoch"], epoch), commit
    return book


def rejudge(control: Any, ledger: Mapping[str, Any]) -> dict[str, Any]:
    """Withdraw a recorded FULFILLED_TWICE whose obligation the ledger never saw fulfilled.

    Until 27.12.2026 the synthesized questions (Q:...) counted as superseded, and their first
    fulfilment (epoch 39) was recorded as a second one. The receipt is read again from its
    commit; the withdrawn entry stays visible. Every other violation stands."""
    book = json.loads(json.dumps(ledger))
    kept = []
    for found in book["violations"]:
        if found["kind"] == "FULFILLED_TWICE":
            receipt = control.load(found["commit"])["receipts"].get(found["item"], {})
            entry = book["obligations"].get(f"{found['item']}@{receipt.get('item_digest')}")
            if entry and entry["fulfilled_epoch"] is None and fulfilled(receipt):
                entry.update(state="FULFILLED", fulfilled_epoch=receipt["epoch"], observed_at=receipt["observed_at"],
                             protocol_hash=receipt["effect_ack"]["responsibility_protocol"]["protocol_hash"])
                book.setdefault("withdrawn_violations", []).append({**found, "reason": "FIRST_FULFILMENT"})
                continue
        kept.append(found)
    book["violations"] = kept
    return book


def refuses_stale_owner(control: Any, claim: Mapping[str, Any], epoch: int) -> bool:
    """Let the dead owner's release run against the live state: it must be fenced off."""
    try:
        megast.release(ReadOnly(control), {"control": claim["commit"], "epoch": epoch}, None, [], megast.now_utc())
    except megast.Hold as exc:
        return str(exc) == "STALE_FENCING_EPOCH"
    return False


def rehearse(control: Any, book: Mapping[str, Any], entry: Mapping[str, Any]) -> dict[str, Any]:
    """Verdict on one rehearsal obligation. Every gate is read from GitHub or the ledger."""
    gates = dict.fromkeys(("interrupted", "owner_killed", "same_unit", "fenced_succession", "stale_owner_refused",
                           "succeeded_by_repository", "fulfilled_once",
                           "no_violation"), False)
    root: str | None = None
    if entry["interrupted_epochs"]:
        first, last = entry["interrupted_epochs"][0], entry["epochs"][-1]
        old, new = book["claims"][str(first)], book["claims"][str(entry["epochs"][entry["epochs"].index(first) + 1])]
        owner = control.call("GET", f"actions/runs/{old['holder']['run_id']}")
        successor = control.call("GET", f"actions/runs/{new['holder']['run_id']}")
        origin = new["holder"].get("origin")
        starter = control.call("GET", f"actions/runs/{origin}") if origin else {}
        # Persons and AI clients act as a user account; only a workflow of this repository is the bot.
        by_sentinel = (successor["event"] == "workflow_dispatch"
                       and successor["triggering_actor"]["login"] == successor["actor"]["login"] == BOT
                       and str(starter.get("path", "")).startswith(".github/workflows/qikvrt_megast_sentinel.yml")
                       and starter["triggering_actor"]["login"] == BOT
                       and starter["display_title"] == f"Mega ST sentinel for run {old['holder']['run_id']}")
        by_clock = successor["event"] == "workflow_run" and starter.get("event") == "schedule"
        gates.update(
            interrupted=True,
            owner_killed=owner["status"] == "completed" and owner["conclusion"] == "cancelled",
            same_unit=(old["items"], old["main_head"]) == (new["items"], new["main_head"]),
            fenced_succession=new["recovered_from_epoch"] == first and last > first,
            stale_owner_refused=refuses_stale_owner(control, old, first),
            succeeded_by_repository=by_sentinel or by_clock)
        started_by = old["holder"].get("origin")
        if owner["event"] == "workflow_run" and started_by:
            root = control.call("GET", f"actions/runs/{started_by}")["event"]
        else:
            root = owner["event"]
    gates["fulfilled_once"] = entry["state"] == "FULFILLED" and entry["epochs"][-1] == entry["fulfilled_epoch"]
    gates["no_violation"] = not book["violations"]
    recovered = all(gates.values())
    verdict = ("NOT_VERIFIED" if not recovered else
               "INTRINSIC_CONTINUATION_VERIFIED" if root == "schedule" else "RECOVERY_WITHOUT_INTERVENTION_VERIFIED")
    return {"verdict": verdict, "root_event": root, "gates": gates, "epochs": entry["epochs"]}


def replay_discovery(control, commit, state):
    """Read the actual predecessor and recompute the frontier without today's catalog."""
    parents = control.parents(commit)
    if len(parents) != 1:
        return False
    ref = parents[0]
    claim = control.load(ref)
    try:
        scan = state["discovery"]
        items, nodes, bindings = state["discovery_inputs"]
        if (claim["phase"] != "CLAIMED" or claim["epoch"] != state["epoch"]
                or not megast.verify_discovery(state, ref, claim["unit"]["main_head"])
                or claim.get("discovery_catalog", scan["catalog"]) != scan["catalog"]):
            return False
        for name in scan["causes"]:
            r = state["receipts"][name]
            if (r["observed_at"] != scan["observed_at"] or r["item_digest"] != claim["unit"]["items"][name]
                    or r["run_id"] != claim["holder"]["run_id"] or not fulfilled(r)):
                return False
        return scan == megast.discover_after_release(
            items, claim["receipts"], state["receipts"], megast.parse_time(scan["observed_at"]),
            ref, claim["unit"]["main_head"], state["epoch"], nodes=nodes, bindings=bindings)
    except (KeyError, ValueError, TypeError, AttributeError):
        return False


def manage(control: Any, ledger: Any, current: Mapping[str, str], rehearsals: Sequence[str] = ()) -> dict[str, Any]:
    before = ledger.head()
    book = empty() if before is None else ledger.load(before)
    if book.get("schema") != SCHEMA:
        raise megast.Hold("EMP_LEDGER_INVALID")
    states = history(control, book["through"])
    following = fold(rejudge(control, book), states)
    for commit, state in states:
        if state.get("discovery"):
            if not replay_discovery(control, commit, state):
                following["violations"].append({"commit": commit, "kind": "DISCOVERY_REPLAY_FAILED"})
            else:
                following["claims"][str(state["epoch"])]["discovery_replayed_at"] = commit
    # An edited obligation is a new one; what was open of the old version is superseded, not lost.
    alive = {f"{name}@{digest}" for name, digest in current.items()}
    for key, entry in following["obligations"].items():
        if entry["state"] != "FULFILLED":
            entry["state"] = "OPEN" if key in alive else "SUPERSEDED"
    verdicts = dict(book.get("rehearsals", {}))
    for name in rehearsals:
        key = f"{name}@{current[name]}"
        if key in following["obligations"] and verdicts.get(key, {}).get("verdict", "NOT_VERIFIED") == "NOT_VERIFIED":
            verdicts[key] = rehearse(control, following, following["obligations"][key])
    following["rehearsals"] = verdicts
    if following != book:
        commit = ledger.store(following, before)
        ledger.swap(before, commit)
        if ledger.head() != commit:
            raise megast.Hold("EMP_LEDGER_CAS_LOST")
    entries = following["obligations"]
    return {"state": "EMP_VIOLATION" if following["violations"] else "EMP_CONSISTENT", "through": following["through"],
            "open": sorted(k for k, e in entries.items() if e["state"] == "OPEN"),
            "fulfilled": sorted(k for k, e in entries.items() if e["state"] == "FULFILLED"),
            "violations": following["violations"], "rehearsals": verdicts, "general_effect_ack_done": False}


def main() -> int:
    repository = os.environ["GITHUB_REPOSITORY"]
    items = megast.all_items(ROOT)      # the synthesized questions are obligations as well
    current = {it["id"]: megast.backlog.item_digest(it) for it in items}
    rehearsals = [it["id"] for it in items if it.get("runner_handler") == "falsification_probe"]
    try:
        result = manage(megast.Control(repository), LedgerRef(repository), current, rehearsals)
    except megast.Hold as exc:
        print(json.dumps({"state": "HOLD", "reason": str(exc)}), file=sys.stderr)
        return 1
    text = json.dumps(result, indent=2, sort_keys=True)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            print(f"```json\n{text}\n```", file=stream)
    return 1 if result["violations"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
