#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only backlog selector (three-axis) and the real backlog."""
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


def I(id, authorization="granted", capability="in_session", gate="none",
      status="open", prio=1, blocked_by=None):
    return {"id": id, "authorization": authorization, "capability": capability, "gate": gate,
            "status": status, "priority": prio, "blocked_by": blocked_by or [], "title": id}


class TestSelector(unittest.TestCase):
    def test_all_axes_clear_is_auto(self):
        r = sel.select(items(I("A")))
        self.assertEqual(r["dispatch"], "assistant_may_proceed")
        self.assertEqual(r["next_auto_item"]["id"], "A")

    def test_human_production_gate_surfaced_precisely(self):
        r = sel.select(items(I("O", gate="human_production")))
        self.assertEqual(r["dispatch"], "human_production_gate")
        self.assertIsNone(r["next_auto_item"])

    def test_capability_block_is_not_owner_decision(self):
        r = sel.select(items(I("O", capability="needs_unproxied_vantage")))
        self.assertEqual(r["dispatch"], "blocked_capability:needs_unproxied_vantage")

    def test_owner_decision_distinct_from_capability(self):
        r = sel.select(items(I("O", authorization="owner_decision_required")))
        self.assertEqual(r["dispatch"], "requires_owner_decision")

    def test_blocked_by_open_dependency(self):
        r = sel.select(items(I("A", prio=5, blocked_by=["X"]), I("X", capability="needs_host")))
        # A blocked (X open); X actionable but capability-blocked -> surfaced
        self.assertIsNone(r["next_auto_item"])
        self.assertEqual(r["next_surfaced_item"]["id"], "X")

    def test_dependency_done_unblocks_auto(self):
        r = sel.select(items(I("A", prio=5, blocked_by=["X"]), I("X", status="done")))
        self.assertEqual(r["next_auto_item"]["id"], "A")

    def test_priority_order_among_auto(self):
        r = sel.select(items(I("A2", prio=2), I("A1", prio=1)))
        self.assertEqual(r["next_auto_item"]["id"], "A1")

    def test_backlog_complete(self):
        r = sel.select(items(I("A", status="done")))
        self.assertEqual(r["dispatch"], "backlog_complete")


class TestRealBacklog(unittest.TestCase):
    def setUp(self):
        with open(sel.DEFAULT_BACKLOG, encoding="utf-8") as fh:
            self.items = json.load(fh)["items"]
        self.ix = {it["id"]: it for it in self.items}

    def test_selects_without_error(self):
        d = sel.select(self.items)["dispatch"]
        self.assertTrue(
            d in ("assistant_may_proceed", "human_production_gate",
                  "requires_owner_decision", "backlog_complete")
            or d.startswith("blocked_capability:"),
            f"unexpected dispatch: {d}")

    def test_dns_cutover_is_human_production_gated(self):
        self.assertEqual(self.ix["O3"]["gate"], "human_production")

    def test_tls_diagnosis_is_capability_not_owner_decision(self):
        # Honors the critique: O1 is NOT a new owner normative decision.
        self.assertEqual(self.ix["O1"]["authorization"], "granted")
        self.assertEqual(self.ix["O1"]["capability"], "needs_unproxied_vantage")
        self.assertEqual(self.ix["O1"]["gate"], "none")

    def test_cross_client_is_capability_blocked(self):
        self.assertEqual(self.ix["O4"]["authorization"], "granted")
        self.assertEqual(self.ix["O4"]["capability"], "needs_cross_client_tool")


if __name__ == "__main__":
    unittest.main()
