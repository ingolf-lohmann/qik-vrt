#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only backlog selector and the real repository backlog."""
import importlib.util
import json
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_TOOL = os.path.join(_REPO, "tools", "qikvrt_next_backlog_item.py")
_spec = importlib.util.spec_from_file_location("qikvrt_next_backlog_item", _TOOL)
sel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sel)


def items(*it):
    return list(it)


def I(id, actor="assistant", gate="none", status="open", prio=1, blocked_by=None):
    return {"id": id, "actor": actor, "gate": gate, "status": status, "priority": prio,
            "blocked_by": blocked_by or [], "title": id}


class TestSelector(unittest.TestCase):
    def test_picks_assistant_before_owner(self):
        r = sel.select(items(I("O", actor="owner", prio=1), I("A", prio=2)))
        self.assertEqual(r["dispatch"], "assistant_may_proceed")
        self.assertEqual(r["next_assistant_item"]["id"], "A")
        self.assertEqual(r["next_owner_item"]["id"], "O")

    def test_blocked_item_not_actionable(self):
        r = sel.select(items(I("A", blocked_by=["X"]), I("X", status="open")))
        # A blocked by open X -> not actionable; X itself is actionable
        self.assertEqual(r["next_assistant_item"]["id"], "X")

    def test_blocker_done_unblocks(self):
        r = sel.select(items(I("A", prio=5, blocked_by=["X"]), I("X", status="done")))
        self.assertEqual(r["next_assistant_item"]["id"], "A")

    def test_owner_gate_never_autoexecutable(self):
        r = sel.select(items(I("O", actor="assistant", gate="human_production")))
        self.assertEqual(r["dispatch"], "requires_owner")
        self.assertIsNone(r["next_assistant_item"])
        self.assertEqual(r["next_owner_item"]["id"], "O")

    def test_priority_order(self):
        r = sel.select(items(I("A2", prio=2), I("A1", prio=1)))
        self.assertEqual(r["next_assistant_item"]["id"], "A1")

    def test_backlog_complete(self):
        r = sel.select(items(I("A", status="done"), I("O", actor="owner", status="done")))
        self.assertEqual(r["dispatch"], "backlog_complete")


class TestRealBacklog(unittest.TestCase):
    def test_real_backlog_loads_and_selects(self):
        data = sel.load(sel.DEFAULT_BACKLOG)
        self.assertTrue(data)
        r = sel.select(data)
        self.assertIn(r["dispatch"], ("assistant_may_proceed", "requires_owner", "backlog_complete"))

    def test_production_item_is_owner_gated(self):
        with open(sel.DEFAULT_BACKLOG, encoding="utf-8") as fh:
            data = json.load(fh)
        o3 = {it["id"]: it for it in data["items"]}["O3"]
        self.assertEqual(o3["actor"], "owner")
        self.assertEqual(o3["gate"], "human_production")


if __name__ == "__main__":
    unittest.main()
