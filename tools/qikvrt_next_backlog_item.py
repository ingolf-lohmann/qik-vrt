#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT backlog selector (read-only).

After one item is finished, the autonomy loop asks this selector for the next
one. It returns the next ACTIONABLE item for autonomous execution (an
assistant-eligible, unblocked, open item) and, separately, the next owner-gated
item. It never executes or mutates anything; it only reads the backlog and
decides what comes next.

Invariant: only items with actor == "assistant" AND gate == "none" are eligible
for autonomous execution. Owner-gated items (credentialed, production, host, or
cross-client) are surfaced for the human, never auto-run. This keeps the loop
self-advancing within an authorized session without becoming an unattended
writer or crossing a production boundary.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_BACKLOG = os.path.join(ROOT, "docs", "QIKVRT_BACKLOG.json")


def load(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("schema") != "qikvrt_backlog_v1":
        raise ValueError("unexpected backlog schema")
    return data["items"]


def _by_id(items):
    return {it["id"]: it for it in items}


def is_actionable(item, index):
    if item.get("status") != "open":
        return False
    for dep in item.get("blocked_by", []):
        d = index.get(dep)
        if d is None or d.get("status") != "done":
            return False
    return True


def is_assistant_eligible(item):
    return item.get("actor") == "assistant" and item.get("gate", "none") == "none"


def _rank(item):
    return (item.get("priority", 1_000_000), str(item.get("id")))


def select(items):
    index = _by_id(items)
    actionable = [it for it in items if is_actionable(it, index)]
    assistant = sorted((it for it in actionable if is_assistant_eligible(it)), key=_rank)
    owner = sorted((it for it in actionable if not is_assistant_eligible(it)), key=_rank)
    next_assistant = assistant[0] if assistant else None
    next_owner = owner[0] if owner else None
    if next_assistant:
        dispatch = "assistant_may_proceed"
    elif next_owner:
        dispatch = "requires_owner"
    else:
        dispatch = "backlog_complete"
    return {
        "schema": "qikvrt_backlog_selection_v1",
        "dispatch": dispatch,
        "next_assistant_item": next_assistant,
        "next_owner_item": next_owner,
        "counts": {
            "open": sum(1 for it in items if it.get("status") == "open"),
            "actionable_assistant": len(assistant),
            "actionable_owner": len(owner),
            "done": sum(1 for it in items if it.get("status") == "done"),
        },
        "invariant": "Only assistant+gate:none items are auto-executable; owner-gated items are surfaced, never auto-run.",
    }


def main(argv):
    ap = argparse.ArgumentParser(description="QIK-VRT backlog selector (read-only).")
    ap.add_argument("--backlog", default=DEFAULT_BACKLOG)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv[1:])
    sel = select(load(args.backlog))
    if args.json:
        print(json.dumps(sel, indent=2, ensure_ascii=False))
        return 0
    print(f"dispatch: {sel['dispatch']}")
    na = sel["next_assistant_item"]
    no = sel["next_owner_item"]
    if na:
        print(f"  next (autonomous): {na['id']} — {na['title']}")
    else:
        print("  next (autonomous): none")
    if no:
        print(f"  next (owner-gated): {no['id']} — {no['title']} [gate={no.get('gate')}]")
    print(f"  counts: {sel['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
