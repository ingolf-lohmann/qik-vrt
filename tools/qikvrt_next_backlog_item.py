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
for autonomous execution. Items the host-independent Mega-ST executor admits
(its own runner_executable: granted, no gate, runner capability, allow-listed
handler) are routed to it as "megast_executor" instead of being held (#924); a
missing physical host never holds them. Owner-gated items (credentialed,
production, host) and anything the executor refuses are surfaced for the human,
never auto-run. The selector executes nothing; the executor's single writer
lease, receipts and retry timing stay where they are.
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


def is_auto_executable(item):
    """Three independent axes must ALL clear for autonomous in-session execution."""
    return (item.get("authorization") == "granted"
            and item.get("capability") == "in_session"
            and item.get("gate", "none") == "none")


_EXECUTOR = None


def _executor():
    """The backlog executor, loaded once; its admission rule is reused, never copied."""
    global _EXECUTOR
    if _EXECUTOR is None:
        import importlib.util
        import sys as _sys
        name = "qikvrt_backlog_executor_admission"
        spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", "qikvrt_backlog_executor.py"))
        module = importlib.util.module_from_spec(spec)
        _sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            _sys.modules.pop(name, None)
            raise
        _EXECUTOR = module
    return _EXECUTOR


def megast_routable(item):
    """True when the host-independent Mega-ST executor admits the item (#924).

    The decision is the executor's own runner_executable: granted authorization, no gate, a runner
    capability and an allow-listed handler. Dependencies are checked by is_actionable, durable receipts
    by overlay, retry timing and the single writer lease by the executor's claim -- this selector only
    routes, it never executes.
    """
    return bool(_executor().runner_executable(item))


def surface_reason(item):
    """Why an actionable item is NOT auto-executable -- one precise axis, never a blunt bucket."""
    if item.get("gate", "none") == "human_production":
        return "human_production_gate"
    if item.get("authorization") != "granted":
        return "requires_owner_decision"
    cap = item.get("capability", "in_session")
    if cap != "in_session":
        if megast_routable(item):
            return "routed_to_megast:" + cap
        return "blocked_capability:" + cap
    return "ready"


def unresolved_predecessors(items):
    """Open items that can never become actionable as the backlog stands: each names its cause."""
    index = _by_id(items)
    out = []
    for it in items:
        if it.get("status") != "open":
            continue
        causes = []
        for dep in it.get("blocked_by", []):
            d = index.get(dep)
            if d is None:
                causes.append(f"missing:{dep}")
            elif d.get("status") not in ("open", "done"):
                causes.append(f"non_terminal:{dep}={d.get('status')}")
        seen, stack = set(), list(it.get("blocked_by", []))
        while stack:
            dep = stack.pop()
            if dep == it["id"]:
                causes.append("cycle")
                break
            if dep in seen or dep not in index:
                continue
            seen.add(dep)
            stack.extend(index[dep].get("blocked_by", []))
        if causes:
            out.append({"id": it["id"], "causes": causes})
    return out


def _rank(item):
    return (item.get("priority", 1_000_000), str(item.get("id")))


def select(items):
    index = _by_id(items)
    actionable = [it for it in items if is_actionable(it, index)]
    auto = sorted((it for it in actionable if is_auto_executable(it)), key=_rank)
    pending = [it for it in actionable if not is_auto_executable(it)]
    routed = sorted((it for it in pending if megast_routable(it)), key=_rank)
    surfaced = sorted((it for it in pending if not megast_routable(it)), key=_rank)
    next_auto = auto[0] if auto else None
    next_megast = routed[0] if routed else None
    next_surfaced = surfaced[0] if surfaced else None
    if next_auto:
        dispatch = "assistant_may_proceed"
    elif next_megast:
        dispatch = "megast_executor"
    elif next_surfaced:
        dispatch = surface_reason(next_surfaced)
    elif any(it.get("status") == "open" for it in items):
        # Open obligations without an actionable one are a named hold, never completion: a missing
        # or non-terminal predecessor, or a dependency cycle (Owner 27.12.2026, progress invariant).
        dispatch = "blocked_unresolved_predecessors"
    else:
        dispatch = "backlog_complete"
    return {
        "schema": "qikvrt_backlog_selection_v2",
        "dispatch": dispatch,
        "next_auto_item": next_auto,
        "next_megast_item": next_megast,
        "routed": [{"id": it["id"], "title": it.get("title"), "reason": surface_reason(it)} for it in routed],
        "next_surfaced_item": next_surfaced,
        "next_surfaced_reason": surface_reason(next_surfaced) if next_surfaced else None,
        "unresolved": unresolved_predecessors(items) if dispatch == "blocked_unresolved_predecessors" else [],
        "surfaced": [{"id": it["id"], "title": it.get("title"), "reason": surface_reason(it)} for it in surfaced],
        "counts": {
            "open": sum(1 for it in items if it.get("status") == "open"),
            "actionable_auto": len(auto),
            "actionable_megast": len(routed),
            "actionable_surfaced": len(surfaced),
            "done": sum(1 for it in items if it.get("status") == "done"),
        },
        "invariant": ("Auto-execution requires authorization=granted AND capability=in_session AND gate=none, "
                      "in an authorized session. Items the Mega-ST executor admits (runner_executable) are routed "
                      "to it, never held. A human_production gate needs human authorization at execution "
                      "time; prior authorization alone never satisfies it. No unattended out-of-session writer."),
    }


CONTROL_REF = "refs/qikvrt/megast-executor/control"


def durable_receipts(root=ROOT, run=None):
    """Read the executor's durable receipts from the fenced control ref (read-only).

    This is the one existing obligation inventory: the selector reuses it
    instead of keeping a second status. Returns (receipts, source) where source
    names the exact control commit, or (None, reason) if it cannot be read --
    never a silent empty list, which would present fulfilled items as open.
    """
    import subprocess
    run = run or (lambda *a: subprocess.run(["git", "-C", root, *a], capture_output=True, text=True, timeout=60))
    fetched = run("fetch", "-q", "origin", f"+{CONTROL_REF}:{CONTROL_REF}")
    head = run("rev-parse", "--verify", "-q", CONTROL_REF)
    if head.returncode != 0:
        return None, "CONTROL_REF_UNREADABLE" + ("" if fetched.returncode == 0 else " (fetch failed)")
    shown = run("show", f"{CONTROL_REF}:state.json")
    try:
        state = json.loads(shown.stdout)
        receipts = list(state["receipts"].values())
    except (ValueError, KeyError, AttributeError, TypeError):
        return None, "CONTROL_STATE_INVALID"
    return receipts, f"{CONTROL_REF}@{head.stdout.strip()}"


def with_receipts(items, receipts):
    """Items with status=done where a DONE receipt binds the item's current digest."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("qikvrt_backlog_executor_overlay",
                                                  os.path.join(ROOT, "tools", "qikvrt_backlog_executor.py"))
    executor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(executor)
    return executor.overlay(items, receipts), sorted(executor.valid_done(items, receipts))


def main(argv):
    ap = argparse.ArgumentParser(description="QIK-VRT backlog selector (read-only).")
    ap.add_argument("--backlog", default=DEFAULT_BACKLOG)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-receipts", action="store_true",
                    help="ignore the executor's durable receipts (JSON status only)")
    args = ap.parse_args(argv[1:])
    items = load(args.backlog)
    receipts_source, receipt_done = "DISABLED", []
    if not args.no_receipts:
        receipts, receipts_source = durable_receipts()
        if receipts is not None:
            items, receipt_done = with_receipts(items, receipts)
    sel = select(items)
    sel["receipts_source"] = receipts_source
    sel["done_by_durable_receipt"] = receipt_done
    if args.json:
        print(json.dumps(sel, indent=2, ensure_ascii=False))
        return 0
    print(f"dispatch: {sel['dispatch']}")
    na = sel["next_auto_item"]
    ns = sel["next_surfaced_item"]
    if na:
        print(f"  next (autonomous): {na['id']} — {na['title']}")
    else:
        print("  next (autonomous): none")
    nm = sel["next_megast_item"]
    if nm:
        print(f"  next (Mega ST):    {nm['id']} — {nm['title']} [{surface_reason(nm)}]")
    if ns:
        print(f"  next (surfaced):   {ns['id']} — {ns['title']} [{sel['next_surfaced_reason']}]")
    for s in sel["surfaced"]:
        print(f"    - {s['id']}: {s['reason']}")
    print(f"  counts: {sel['counts']}")
    print(f"  receipts: {sel['receipts_source']} done={sel['done_by_durable_receipt']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
