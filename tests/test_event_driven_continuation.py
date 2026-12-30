#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Progress (Owner, 28.12.2026, 11:50): an obligation runs again because its premise changed, never because
time passed. No event may be lost for that, and an attempt that observed nothing is not "unchanged"."""
import datetime as dt
import re
import unittest
from unittest.mock import patch

from tools import qikvrt_megast_executor as M
from tools import qikvrt_megast_sentinel as S
from tests import test_causal_blocker_isolation as chain
from tests.test_qikvrt_megast_executor import MAIN

B, item, WORKFLOWS = M.backlog, chain.item, M.ROOT / ".github/workflows"


class EventDriven(unittest.TestCase):
    """The real claim -> execute -> verify -> release; `world` is what the outside answers."""

    setUp, docker, claim, epoch, receipts, state = (getattr(chain.Chain, n) for n in
                                                    ("setUp", "docker", "claim", "epoch", "receipts", "state"))

    def outside(self, **world):
        self.world = {"A": "HTTP_525", **world}

        def look(it, _ctx):
            answer = self.world.get(it["id"], "OK")
            if answer == "FAULT":
                raise ConnectionError("nothing observed")
            return chain.GOOD if answer == "OK" else {"state": "ATTEMPTED", "cause": answer, "findings": {}}
        p = patch.dict(B.HANDLERS, {"look": look})
        p.start()
        self.addCleanup(p.stop)

    def run_out(self):
        """One event and all direct successors it causes; ends by itself."""
        for _ in range(20):
            if not self.epoch().get("successor"):
                return
        self.fail("the successors do not end")

    def test_time_alone_never_repeats_an_obligation(self):
        self.outside()
        self.items = [item("A", "look")]
        self.run_out()
        before = self.control.ref
        for days in (1, 7, 30, 400):
            self.now += dt.timedelta(days=days)
            self.assertEqual(self.epoch()["reason"], "NOTHING_EXECUTABLE")
        self.assertEqual((self.started, self.control.ref), ([["A"]], before))       # not executed, nothing written
        self.assertEqual(self.receipts()["A"]["attempts"], 1)

    def test_an_event_repeats_only_what_changed(self):
        self.outside(E="HTTP_404")
        self.items = [item("A", "look"), item("E", "look"), item("C", blocked_by=["A"])]
        self.run_out()
        self.world["E"] = "OK"
        self.run_out()                                                              # same instant, no time passed
        self.assertEqual(self.started, [["A", "E"], ["E"]])
        self.assertEqual([self.state(k) for k in "AEC"], ["ATTEMPTED", "DONE", None])
        self.world["A"] = "OK"
        self.run_out()                                                              # and what depends on it follows by itself
        self.assertEqual(self.started[2:], [["A"], ["C"]])

    def test_another_item_is_another_premise_and_an_edited_kernel_is_none_for_what_the_claim_can_read(self):
        self.outside()
        self.items = [item("A", "look")]
        self.run_out()
        with patch.object(M, "MECHANISM", "f" * 64):                                # the kernel was edited, the outside not
            self.run_out()
            self.assertEqual(len(self.started), 1)                                  # 28.12.2026: V1 ran once per merge
            with patch.object(M, "MACHINE_BOUND", frozenset({"look"})):             # what only the machine can run
                self.run_out()
                self.run_out()                                                      # once, not at every event
        self.assertEqual(len(self.started), 2)
        self.items = [item("A", "look", title="other")]
        self.run_out()
        self.assertEqual(len(self.started), 3)

    def test_an_attempt_that_observed_nothing_is_not_unchanged_but_stays_bounded(self):
        self.outside(A="FAULT")
        self.items = [item("A", "look")]
        self.run_out()
        self.assertEqual(len(self.started), M.MAX_DIRECT_SUCCESSORS)                # by itself, then it stops
        self.assertIs(self.receipts()["A"]["observed"], False)
        self.world["A"] = "OK"
        self.run_out()                                                              # the next event, whatever it is about
        self.assertEqual(self.state("A"), "DONE")

    def test_an_event_is_not_lost_when_the_claim_had_new_work(self):
        self.outside()
        self.items = [item("A", "look")]
        self.run_out()
        self.items.append(item("N"))                                                # one event brings new work ...
        self.world["A"] = "OK"                                                      # ... and A has changed meanwhile
        self.run_out()
        self.assertEqual(self.started, [["A"], ["N"], ["A"]])
        self.assertEqual(self.state("A"), "DONE")

    def test_the_productive_proof_rehearsed(self):
        """A stays blocked, L1 is fulfilled, its successor L2 follows without A; then rest without a date."""
        self.outside()
        self.items = [item("A", "look"), item("L1", "look"), item("L2", "look", blocked_by=["L1"]), item("S", blocked_by=["A"])]
        self.run_out()
        self.assertEqual(self.started, [["A", "L1"], ["L2"]])
        self.assertEqual([self.state(k) for k in ("A", "L1", "L2", "S")], ["ATTEMPTED", "DONE", "DONE", None])
        self.assertEqual(self.control.load(self.control.ref)["phase"], "OPEN")
        plan = M.projection(self.items, self.control.load(self.control.ref), self.control.ref, MAIN, self.now)
        self.assertEqual([(w["id"], w["not_before"], w["waits_for"]) for w in plan["waiting"]], [("A", None, "CHANGED_PREMISE")])

    def test_a_probe_that_fails_or_repeats_the_answer_admits_nothing(self):
        self.outside()
        self.items = [item("A", "look")]
        self.run_out()
        for answer in ("HTTP_525", "FAULT"):
            self.world["A"] = answer
            self.assertFalse(self.epoch()["work"])


class NoClock(unittest.TestCase):
    def test_no_clock_starts_the_executor_and_none_is_waited_for(self):
        executor, sentinel = ((WORKFLOWS / n).read_text() for n in ("qikvrt_backlog_executor.yml", "qikvrt_megast_sentinel.yml"))
        for text in (executor, sentinel):
            self.assertNotIn("schedule:", text)
            self.assertNotIn("workflow_run", text)
        for name in ("RETRY", "RETRY_MAX", "next_attempt", "unguarded"):
            self.assertFalse(hasattr(M, name), name)
        self.assertFalse(hasattr(S, "stay"))

    def test_no_other_scheduled_workflow_starts_it(self):
        starts = [p.name for p in WORKFLOWS.glob("*.yml") if "qikvrt_backlog_executor.yml/dispatches" in p.read_text()]
        self.assertEqual(sorted(starts), ["qikvrt_auto_merge.yml", "qikvrt_backlog_executor.yml",
                                          "qikvrt_workflow_executor.yml"])
        source = (WORKFLOWS / "qikvrt_workflow_executor.yml").read_text()
        self.assertNotRegex(source, r"(?m)^\s*(schedule|cron):")
        self.assertEqual(source.count("qikvrt_backlog_executor.yml/dispatches"), 1)
        inventory, wake = source.split("\n  wake-origin-readback:", 1)
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.task_mode == 'ionos-inventory-classify'",
                      inventory.split("\n  ionos-readonly:", 1)[1])
        self.assertIn("needs: ionos-readonly", wake)
        self.assertIn("needs.ionos-readonly.result == 'success' && needs.ionos-readonly.outputs.origin != ''", wake)
        self.assertIn("github.run_attempt == '1'", wake)
        self.assertNotIn("secrets.", wake)
        merge = (WORKFLOWS / "qikvrt_auto_merge.yml").read_text()
        self.assertRegex(merge, r"(?s)if: [^\n]*merged[^\n]*\n(?:(?!- name).)*qikvrt_backlog_executor.yml/dispatches")
        # No tool starts it past this reading: the merge executor's tool sends one kind of request only, to its gate.
        tool = (WORKFLOWS.parents[1] / "tools/qikvrt_auto_merge.py").read_text()
        self.assertEqual((tool.count("/dispatches"), tool.count("qikvrt_required_review_gate.yml/dispatches")), (1, 1))


if __name__ == "__main__":
    unittest.main()
