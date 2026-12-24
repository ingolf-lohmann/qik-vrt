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
        self.assertEqual(f["holds"][0]["resumption_condition"]["resumes_when"],
                         "owner_normative_decision")

    def test_capability_block_is_auto_resumable_when_the_capability_returns(self):
        f = cf.qualify([_item("H", capability="needs_host")])
        cond = f["holds"][0]["resumption_condition"]
        self.assertTrue(cond["auto_resumable"])
        self.assertEqual(cond["capability"], "needs_host")
        self.assertFalse(f["holds"][0]["needs_human"])
        self.assertIn("H", f["liveness"]["auto_resumable_holds"])

    def test_production_credential_capability_still_faces_a_human_gate(self):
        f = cf.qualify([_item("C", capability="needs_production_credential")])
        cond = f["holds"][0]["resumption_condition"]
        self.assertTrue(cond["human_gate_after_capability"])
        self.assertFalse(cond["auto_resumable"])
        self.assertTrue(f["holds"][0]["needs_human"])

    def test_dependency_block_resumes_autonomously_when_predecessors_finish(self):
        items = [_item("A1", status="open"), _item("A2", blocked_by=["A1"])]
        f = cf.qualify(items)
        holds = {h["id"]: h for h in f["holds"]}
        self.assertIn("A2", holds)
        cond = holds["A2"]["resumption_condition"]
        self.assertEqual(cond["resumes_when"], "predecessors_done")
        self.assertEqual(cond["predecessors"], ["A1"])
        self.assertTrue(cond["auto_resumable"])
        self.assertEqual([e["id"] for e in f["eligible"]], ["A1"])

    def test_open_predecessors_never_hide_a_human_gate(self):
        # Shape of O2 -> O3 in the real backlog: the successor is human_production.
        items = [_item("O2", capability="needs_host"),
                 _item("O3", gate="human_production", blocked_by=["O2"]),
                 _item("O8", authorization="pending", blocked_by=["O2"]),
                 _item("O9", capability="needs_production_credential", blocked_by=["O2"])]
        holds = {h["id"]: h for h in cf.qualify(items)["holds"]}
        for gated in ("O3", "O8", "O9"):
            cond = holds[gated]["resumption_condition"]
            self.assertEqual(cond["resumes_when"], "predecessors_done")
            self.assertFalse(cond["auto_resumable"], gated)
            self.assertTrue(holds[gated]["needs_human"], gated)
        self.assertEqual(holds["O3"]["resumption_condition"]["then"]["reason"], "human_production_gate")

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


if __name__ == "__main__":
    unittest.main()
