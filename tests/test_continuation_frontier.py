#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Continuation frontier: intrinsic activation that respects every gate.
Runnable without Node 24 / Python 3.12."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import qikvrt_continuation_frontier as cf


def _item(id, *, status="open", authorization="granted", capability="in_session",
          gate="none", blocked_by=None, priority=1):
    return {"id": id, "title": id, "status": status, "authorization": authorization,
            "capability": capability, "gate": gate, "blocked_by": blocked_by or [],
            "priority": priority}


class ContinuationFrontier(unittest.TestCase):
    def test_eligible_item_is_executed_not_held_and_requires_continuation(self):
        f = cf.qualify([_item("A")])
        self.assertEqual([e["id"] for e in f["eligible"]], ["A"])
        self.assertEqual(f["holds"], [])
        self.assertFalse(f["global_terminated"])
        self.assertTrue(f["continuation_required"])

    def test_human_production_gate_is_held_and_never_auto_resumable(self):
        f = cf.qualify([_item("P", gate="human_production")])
        self.assertEqual([h["id"] for h in f["holds"]], ["P"])
        hold = f["holds"][0]
        self.assertTrue(hold["needs_human"])
        self.assertFalse(hold["resumption_condition"]["auto_resumable"])
        self.assertIn("P", f["liveness"]["human_gated_holds"])
        self.assertNotIn("P", f["liveness"]["auto_resumable_holds"])

    def test_owner_decision_is_held_for_a_human(self):
        f = cf.qualify([_item("D", authorization="owner_decision_required")])
        self.assertTrue(f["holds"][0]["needs_human"])
        cond = f["holds"][0]["resumption_condition"]
        self.assertEqual(cond["conditions"], ["AUTHORIZATION_REQUIRED"])
        self.assertEqual(cond["resumes_when"], ["authorization_granted"])

    def test_capability_block_is_auto_resumable_when_the_capability_returns(self):
        f = cf.qualify([_item("H", capability="needs_host")])
        cond = f["holds"][0]["resumption_condition"]
        self.assertTrue(cond["auto_resumable"])
        self.assertEqual(cond["capability"], "needs_host")
        self.assertFalse(f["holds"][0]["needs_human"])
        self.assertIn("H", f["liveness"]["auto_resumable_holds"])

    def test_missing_capability_is_never_turned_into_a_human_duty(self):
        # A missing production credential is an EXECUTION_CAPABILITY_UNAVAILABLE
        # fact, not a human decision: it must not be derived into one.
        f = cf.qualify([_item("C", capability="needs_production_credential")])
        cond = f["holds"][0]["resumption_condition"]
        self.assertEqual(cond["conditions"], ["EXECUTION_CAPABILITY_UNAVAILABLE"])
        self.assertTrue(cond["auto_resumable"])
        self.assertFalse(f["holds"][0]["needs_human"])

    def test_dependency_block_resumes_autonomously_when_predecessors_finish(self):
        items = [_item("A1", status="open"), _item("A2", blocked_by=["A1"])]
        f = cf.qualify(items)
        holds = {h["id"]: h for h in f["holds"]}
        self.assertIn("A2", holds)
        cond = holds["A2"]["resumption_condition"]
        self.assertEqual(cond["resumes_when"], ["predecessors_done"])
        self.assertEqual(cond["conditions"], ["PREDECESSOR_PENDING"])
        self.assertEqual(cond["predecessors"], ["A1"])
        self.assertTrue(cond["auto_resumable"])
        self.assertEqual([e["id"] for e in f["eligible"]], ["A1"])

    def test_open_predecessors_never_hide_another_axis(self):
        # Shape of O2 -> O3 in the real backlog.
        items = [_item("O2", capability="needs_host"),
                 _item("O3", gate="human_production", blocked_by=["O2"]),
                 _item("O8", authorization="pending", blocked_by=["O2"]),
                 _item("O9", capability="needs_production_credential", blocked_by=["O2"])]
        holds = {h["id"]: h["resumption_condition"] for h in cf.qualify(items)["holds"]}
        self.assertEqual(holds["O3"]["conditions"], ["PREDECESSOR_PENDING", "HUMAN_DECISION_REQUIRED"])
        self.assertEqual(holds["O8"]["conditions"], ["AUTHORIZATION_REQUIRED", "PREDECESSOR_PENDING"])
        self.assertEqual(holds["O9"]["conditions"], ["PREDECESSOR_PENDING", "EXECUTION_CAPABILITY_UNAVAILABLE"])
        self.assertFalse(holds["O3"]["auto_resumable"])
        self.assertFalse(holds["O8"]["auto_resumable"])
        self.assertTrue(holds["O9"]["auto_resumable"])

    def test_the_four_axes_are_independent(self):
        import itertools
        for auth, pred, cap, human in itertools.product((False, True), repeat=4):
            items = [_item("Z", capability="needs_host")] if pred else []
            items.append(_item("X", authorization="pending" if auth else "granted",
                               blocked_by=["Z"] if pred else None,
                               capability="needs_host" if cap else "in_session",
                               gate="human_production" if human else "none"))
            f = cf.qualify(items)
            held = {h["id"]: h for h in f["holds"]}
            if not (auth or pred or cap or human):
                self.assertIn("X", [e["id"] for e in f["eligible"]])
                continue
            axes = held["X"]["resumption_condition"]["axes"]
            self.assertEqual(axes, {"AUTHORIZATION_REQUIRED": auth, "PREDECESSOR_PENDING": pred,
                                    "EXECUTION_CAPABILITY_UNAVAILABLE": cap,
                                    "HUMAN_DECISION_REQUIRED": human})
            self.assertEqual(held["X"]["needs_human"], auth or human)

    def test_local_hold_is_never_global_termination(self):
        f = cf.qualify([_item("A"), _item("P", gate="human_production")])
        self.assertFalse(f["global_terminated"])
        self.assertTrue(f["continuation_required"])
        self.assertEqual([e["id"] for e in f["eligible"]], ["A"])
        self.assertEqual([h["id"] for h in f["holds"]], ["P"])

    def test_global_termination_only_when_no_open_obligation_remains(self):
        f = cf.qualify([_item("A", status="done"), _item("B", status="done")])
        self.assertTrue(f["global_terminated"])
        self.assertFalse(f["continuation_required"])
        self.assertEqual(f["eligible"], [])
        self.assertEqual(f["holds"], [])

    def test_liveness_separates_auto_from_human_gated_holds(self):
        items = [_item("H", capability="needs_host"),
                 _item("P", gate="human_production"),
                 _item("A2", blocked_by=["Z"])]  # Z absent -> unmet dependency
        f = cf.qualify(items)
        self.assertEqual(set(f["liveness"]["auto_resumable_holds"]), {"H", "A2"})
        self.assertEqual(f["liveness"]["human_gated_holds"], ["P"])
        self.assertTrue(f["continuation_required"])


class DurableReceipts(unittest.TestCase):
    """The frontier and the selector must never disagree about a fulfilled item."""

    def run_main(self, *arguments, receipts):
        import contextlib, io, json, tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "backlog.json"
            path.write_text(json.dumps({"items": [_item("D", capability="needs_megast"), _item("H", capability="needs_host")]}))
            out = io.StringIO()
            with mock.patch.object(cf.backlog, "load", lambda p: json.loads(Path(p).read_text())["items"]), \
                    mock.patch.object(cf.backlog, "durable_receipts", lambda: receipts), \
                    mock.patch.object(cf.backlog, "with_receipts",
                                      lambda items, r: ([dict(i, status="done") if i["id"] in r else i for i in items], sorted(r))), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(cf.main(["x", "--backlog", str(path), "--json", *arguments]), 0)
            return json.loads(out.getvalue())

    def test_item_done_by_receipt_is_no_hold(self):
        f = self.run_main(receipts=(["D"], "ref@c"))
        self.assertEqual(([h["id"] for h in f["holds"]], f["done_by_durable_receipt"], f["receipts_source"]), (["H"], ["D"], "ref@c"))

    def test_unreadable_receipts_are_named(self):
        f = self.run_main(receipts=(None, "CONTROL_REF_UNREADABLE"))
        self.assertEqual((sorted(h["id"] for h in f["holds"]), f["receipts_source"]), (["D", "H"], "CONTROL_REF_UNREADABLE"))


if __name__ == "__main__":
    unittest.main()
