#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Sentinel, effect management and the rehearsal of the intrinsic continuation."""
import copy
from pathlib import Path
import datetime as dt
import shutil
import unittest

import yaml

from tests.test_qikvrt_megast_executor import DIGEST, IMAGES, MAIN, T0, Memory
from tools import qikvrt_megast_effect_management as E
from tools import qikvrt_megast_executor as M
from tools import qikvrt_megast_sentinel as S

B = M.backlog
WORKFLOWS = M.ROOT / ".github/workflows"
CLOCK, OWNER, SENTINEL, SUCCESSOR = 100, 101, 102, 103
PROBE = {"id": "R1", "title": "R1", "priority": 1, "status": "open", "authorization": "granted",
         "capability": "needs_megast", "gate": "none", "blocked_by": [], "runner_handler": "falsification_probe",
         "runner_args": {"crash_once": True, "round": 1}}


class GitHub(Memory):
    """The ref store plus runs; time passes only by pausing."""

    def __init__(self):
        super().__init__()
        self.parent, self.info, self.posts, self.slept, self.after = {}, {}, [], 0, []

    def store(self, state, parent):
        name = super().store(state, parent)
        self.parent[name] = parent
        return name

    def parents(self, commit):
        return [self.parent[commit]] if self.parent[commit] else []

    def run(self, number, event, login, **more):
        self.info[number] = {"id": number, "event": event, "status": "in_progress", "conclusion": None, "run_attempt": 1,
                             "actor": {"login": login}, "triggering_actor": {"login": login}, "path": "x",
                             "display_title": "", "step": "none", **more}

    def call(self, method, path, body=None):
        parts = path.split("?")[0].split("/")
        if method == "POST":
            self.posts.append((path, body))
            if parts[-1] == "force-cancel":
                self.info[int(parts[2])].update(status="completed", conclusion="cancelled")
            return {}
        if path.startswith("actions/runs/"):
            run = self.info[int(parts[2])]
            if parts[-1] == "jobs":
                return {"jobs": [{"name": "execute", "steps": [{"name": "Activate the virtual Mega ST and execute inside it",
                                                                "status": run["step"]}]}]}
            return run
        return super().call(method, path, body)

    def wait(self, seconds):
        self.slept += seconds
        if self.after:
            self.after.pop(0)()


class Rehearsal(unittest.TestCase):
    def setUp(self):
        self.github, self.ledger = GitHub(), GitHub()
        self.items = [PROBE]

    def claim(self, run, origin=None, clock=False, now=T0):
        return {**M.claim(self.github, self.items, run_id=run, attempt=1, main_head=MAIN, now=now, origin=origin, clock=clock),
                "repository": "o/r"}

    def finish(self, plan, state="DONE"):
        """Execute natively, verify by the real verifier's protocol and release."""
        receipts = {}
        for name, digest in plan["items"].items():
            outcome = B.handle_falsification_probe({}, {})
            receipt = {"item_id": name, "item_digest": digest, "decision": {}, "state": "DONE",
                       "cause": outcome["cause"], "findings": outcome["findings"]}
            good = state == "DONE"
            evidence = {"origin": good, "context": good, "decision": good, "effect": {"same": good}, "verified": good}
            receipts[name] = {"receipt": receipt, "evidence": evidence, "state": state,
                              "effect_ack": M.effect_protocol(receipt, evidence, f"megast:o/r:{plan['epoch']}")}
        return M.release(self.github, plan, {"control": plan["control"], "epoch": plan["epoch"], "image": {"digest": DIGEST},
                                             "results": receipts}, self.items, T0)

    def manage(self):
        current = {it["id"]: B.item_digest(it) for it in self.items}
        return E.manage(self.github, self.ledger, current, ["R1"])

    def watch(self):
        return S.watch(self.github, self.items, owner=OWNER, attempt=1, own_run=SENTINEL, pause=self.github.wait)

    def crash_and_recover(self, event="workflow_run", origin=CLOCK, successor=E.BOT):
        self.github.run(CLOCK, "schedule", "ingolf-lohmann")
        self.github.run(OWNER, event, "ingolf-lohmann", step="in_progress")
        self.github.run(SENTINEL, "workflow_dispatch", E.BOT, path=".github/workflows/qikvrt_megast_sentinel.yml@main",
                        display_title=f"Mega ST sentinel for run {OWNER}")
        self.claim(OWNER, origin=origin, clock=event == "workflow_run")
        seen = self.watch()
        self.assertEqual(seen["state"], "STALL_DETECTED_SUCCESSOR_STARTED")
        self.assertTrue(seen["crash_injected"])
        dispatch = [body for path, body in self.github.posts if path.endswith("qikvrt_backlog_executor.yml/dispatches")]
        self.assertEqual(dispatch, [{"ref": "main", "inputs": {"origin": str(SENTINEL)}}])
        self.github.run(SUCCESSOR, "workflow_dispatch", successor, status="completed", conclusion="success")
        plan = self.claim(SUCCESSOR, origin=int(dispatch[0]["inputs"]["origin"]))
        self.assertEqual(plan["reason"], "RESUMED")
        self.finish(plan)
        return self.manage()

    def test_the_whole_chain_started_by_the_clock_is_intrinsic(self):
        result = self.crash_and_recover()
        verdict = next(iter(result["rehearsals"].values()))
        self.assertEqual(verdict["verdict"], "INTRINSIC_CONTINUATION_VERIFIED", verdict)
        self.assertEqual((result["state"], len(result["fulfilled"]), result["open"]), ("EMP_CONSISTENT", 1, []))
        self.assertFalse(self.claim(200, clock=True)["work"])  # never executed again

    def test_emp_checks_the_same_clock_chain_for_missing_or_tampered_discovery(self):
        result = self.crash_and_recover()
        self.assertEqual(next(iter(result["rehearsals"].values()))["root_event"], "schedule")
        history = E.history(self.github, None)
        commit, state = history[-1]
        self.assertEqual(state["discovery"]["causes"]["R1"]["enabled"], [])
        self.assertTrue(E.replay_discovery(self.github, commit, state))
        rebuilt = copy.deepcopy(state)
        rebuilt["discovery"]["frontier"]["ready"] = ["invented"]
        rebuilt["discovery_digest"] = M.sha256(M.canonical(rebuilt["discovery"]))
        self.assertFalse(E.replay_discovery(self.github, commit, rebuilt))
        rebuilt = copy.deepcopy(state)
        rebuilt["discovery_inputs"][0][0]["title"] = "another catalog"
        self.assertFalse(E.replay_discovery(self.github, commit, rebuilt))
        for change in ("missing", "result", "receipt", "claim"):
            corrupt = copy.deepcopy(state)
            if change == "missing":
                del corrupt["discovery"], corrupt["discovery_required"]
            if change == "result":
                corrupt["discovery"]["frontier"]["ready"].append("invented")
            if change == "receipt":
                corrupt["receipts"]["R1"]["cause"] = "changed"
            if change == "claim":
                corrupt["discovery"]["claim"] = "0"*40
                corrupt["discovery_digest"] = M.sha256(M.canonical(corrupt["discovery"]))
            book = E.fold(E.empty(), history[:-1] + [(commit, corrupt)])
            self.assertIn("INVALID_COMPLETION_DISCOVERY", [v["kind"] for v in book["violations"]])

    def test_a_chain_started_by_a_merge_is_only_a_recovery_without_intervention(self):
        verdict = next(iter(self.crash_and_recover(event="push", origin=None)["rehearsals"].values()))
        self.assertEqual((verdict["verdict"], verdict["root_event"]), ("RECOVERY_WITHOUT_INTERVENTION_VERIFIED", "push"))

    def test_a_successor_started_by_a_user_account_is_not_accepted(self):
        verdict = next(iter(self.crash_and_recover(successor="ingolf-lohmann")["rehearsals"].values()))
        self.assertEqual(verdict["verdict"], "NOT_VERIFIED")
        self.assertFalse(verdict["gates"]["succeeded_by_repository"])

    def test_the_clock_may_succeed_instead_of_a_lost_sentinel_but_a_merge_may_not(self):
        for event, expected in (("schedule", "INTRINSIC_CONTINUATION_VERIFIED"), ("workflow_dispatch", "NOT_VERIFIED")):
            self.setUp()
            self.github.run(CLOCK, "schedule", "ingolf-lohmann")
            self.github.run(OWNER, "workflow_run", "ingolf-lohmann", status="completed", conclusion="cancelled")
            self.claim(OWNER, origin=CLOCK, clock=True)
            self.github.run(200, event, "ingolf-lohmann")
            self.github.run(SUCCESSOR, "workflow_run", "ingolf-lohmann")
            self.finish(self.claim(SUCCESSOR, origin=200))
            self.assertEqual(next(iter(self.manage()["rehearsals"].values()))["verdict"], expected)

    def test_completion_without_a_crash_proves_no_recovery(self):
        self.github.run(OWNER, "push", "ingolf-lohmann")
        self.finish(self.claim(OWNER))
        verdict = next(iter(self.manage()["rehearsals"].values()))
        self.assertEqual(verdict["verdict"], "NOT_VERIFIED")
        self.assertTrue(verdict["gates"]["fulfilled_once"])

    def test_no_successor_when_the_owner_returned_its_lease(self):
        self.items = [{**PROBE, "runner_args": {}}]
        self.github.run(OWNER, "push", "ingolf-lohmann")
        plan = self.claim(OWNER)

        def end():
            self.finish(plan)
            self.github.info[OWNER].update(status="completed", conclusion="cancelled")  # a person stopped it
        self.github.after = [lambda: None, end]
        self.assertEqual(self.watch()["state"], "LEASE_RETURNED")
        self.assertEqual(self.github.posts, [])

    def test_a_real_crash_is_detected_with_widening_looks_and_a_crash_loop_slows_down(self):
        self.items = [{**PROBE, "runner_args": {}}]
        self.github.run(OWNER, "push", "ingolf-lohmann")
        self.claim(OWNER)
        self.github.after = [lambda: None] * 6 + [lambda: self.github.info[OWNER].update(status="completed", conclusion="failure")]
        self.assertEqual(self.watch()["state"], "STALL_DETECTED_SUCCESSOR_STARTED")
        self.assertEqual(self.github.slept, 15 + 30 + 60 + 120 + 240 * 3)
        state = M.read(self.github)[1]
        self.github.ref = self.github.store({**state, "failures": 4}, self.github.ref)
        self.github.slept = 0
        self.watch()
        self.assertEqual(self.github.slept, 480)

    def test_a_resumed_unit_is_never_killed_again(self):
        unit = {"items": {"R1": "x"}, "recovered_from_epoch": None}
        self.assertTrue(S.marked_for_crash(unit, self.items))
        self.assertFalse(S.marked_for_crash({**unit, "recovered_from_epoch": 6}, self.items))
        self.assertFalse(S.marked_for_crash({"items": {"X": "x"}, "recovered_from_epoch": None}, self.items))
        for change in ({"runner_args": {"crash_once": "yes"}}, {"runner_handler": "origin_tls_diagnosis"}):
            self.assertFalse(S.marked_for_crash(unit, [{**PROBE, **change}]))

    def test_a_clock_obligation_is_admitted_by_the_clock_only(self):
        self.items = [{**PROBE, "activation": "clock"}]
        self.assertFalse(self.claim(1)["work"])
        self.assertTrue(self.claim(1, clock=True)["work"])

    def test_open_obligations_stay_accounted_for_and_edited_ones_are_superseded(self):
        self.github.run(OWNER, "push", "ingolf-lohmann")
        self.finish(self.claim(OWNER), "ATTEMPTED")
        self.assertEqual(len(self.manage()["open"]), 1)
        self.items = [{**PROBE, "title": "edited"}]
        result = self.manage()
        self.assertEqual((result["open"], result["violations"]), ([], []))
        self.assertEqual([e["state"] for e in self.ledger.load(self.ledger.ref)["obligations"].values()], ["SUPERSEDED"])

    def test_violations_are_found_and_the_ledger_is_incremental(self):
        self.crash_and_recover()
        first = self.ledger.ref
        self.manage()
        self.assertEqual(self.ledger.ref, first)  # nothing new, nothing written
        good = M.read(self.github)[1]
        for kind, change in {
                "EXECUTED_AFTER_FULFILMENT": {"phase": "CLAIMED", "epoch": 3, "holder": {"run_id": 9}, "lease_expires_at": "x",
                                              "unit": {"items": {"R1": B.item_digest(PROBE)}, "main_head": MAIN, "images": IMAGES}},
                "FULFILLED_TWICE": self.again(good), "FULFILMENT_WITHDRAWN": self.withdrawn(good),
                "EPOCH_WENT_BACK": {**good, "epoch": 1}}.items():
            with self.subTest(kind):
                book = E.fold(self.ledger.load(first), [("c" * 40, {**good, **change})])
                self.assertIn(kind, [v["kind"] for v in book["violations"]])

    def test_the_first_fulfilment_of_a_superseded_entry_is_no_second_one(self):
        """27.12.2026, epoch 39: five first answers were recorded as FULFILLED_TWICE."""
        self.crash_and_recover()
        good, commit = M.read(self.github)[1], self.github.ref
        key = f"R1@{B.item_digest(PROBE)}"
        book = self.ledger.load(self.ledger.ref)
        book["obligations"][key].update(state="SUPERSEDED", fulfilled_epoch=None)
        self.assertEqual(E.fold(book, [(commit, good)])["violations"], [])
        wrong = {"commit": commit, "item": "R1", "kind": "FULFILLED_TWICE"}
        other = {"commit": commit, "item": "R1", "kind": "FULFILMENT_WITHDRAWN"}
        again = E.rejudge(self.github, {**book, "violations": [wrong, other]})
        self.assertEqual(again["violations"], [other])                          # nothing else is forgiven
        self.assertEqual(again["withdrawn_violations"], [{**wrong, "reason": "FIRST_FULFILMENT"}])
        self.assertEqual(again["obligations"][key]["fulfilled_epoch"], good["receipts"]["R1"]["epoch"])
        real = {**self.ledger.load(self.ledger.ref), "violations": [wrong]}      # fulfilled before: it stands
        self.assertEqual(E.rejudge(self.github, real)["violations"], [wrong])

    def test_the_ledger_knows_the_synthesized_questions(self):
        self.assertIn("megast.all_items(ROOT)", Path(E.__file__).read_text())

    def again(self, good):
        receipt = copy.deepcopy(good["receipts"]["R1"])
        evidence = dict.fromkeys(("origin", "context", "decision", "verified"), True)
        receipt.update(epoch=5, effect_ack=M.effect_protocol(receipt, evidence, "megast:o/r:5"))
        return {**good, "epoch": 5, "receipts": {"R1": receipt}}

    def withdrawn(self, good):
        return {**good, "receipts": {"R1": {**good["receipts"]["R1"], "state": "ATTEMPTED"}}}

    def test_a_done_receipt_without_an_intact_protocol_does_not_fulfil(self):
        self.finish(self.claim(OWNER))
        good = M.read(self.github)[1]
        for field, value in (("effect_ack", {}), ("epoch", 4), ("item_id", "R9")):
            receipt = {**good["receipts"]["R1"], field: value}
            self.assertFalse(E.fulfilled(receipt), field)
        forged = copy.deepcopy(good["receipts"]["R1"])
        forged["effect_ack"]["responsibility_protocol"]["responsibility_owner"] = "someone"
        self.assertFalse(E.fulfilled(forged))
        self.assertTrue(E.fulfilled(good["receipts"]["R1"]))

    def stayed(self, outcome="ATTEMPTED", conclusion="success", seconds=10 ** 6, items=None, failures=None, attempts=None):
        """An owner ends properly; then the sentinel stays. Time passes only by pausing."""
        self.setUp()
        self.items = items or [{**PROBE, "runner_args": {}}]
        self.github.run(OWNER, "push", "ingolf-lohmann", status="completed", conclusion=conclusion)
        self.finish(self.claim(OWNER), outcome)
        if attempts:
            state = M.read(self.github)[1]
            state["receipts"]["R1"]["attempts"] = attempts
            self.github.ref = self.github.store(state, self.github.ref)
        if failures:
            self.github.ref = self.github.store({**M.read(self.github)[1], "failures": failures}, self.github.ref)
        return lambda: S.stay(self.github, self.items, owner=OWNER, attempt=1, own_run=SENTINEL, seconds=seconds,
                              pause=self.github.wait, now=lambda: T0 + dt.timedelta(seconds=self.github.slept))

    def test_the_sentinel_stays_and_starts_the_executor_when_the_next_obligation_is_due(self):
        stay = self.stayed()
        self.assertEqual(M.read(self.github)[1]["phase"], "OPEN")          # never IDLE while something is open
        self.assertEqual(stay()["state"], "DUE_WORK_STARTED")
        self.assertTrue(60 <= self.github.slept <= 90, self.github.slept)       # first retry: one minute, not earlier
        self.assertEqual(self.github.posts, [("actions/workflows/qikvrt_backlog_executor.yml/dispatches",
                                              {"ref": "main", "inputs": {"origin": str(SENTINEL)}})])

    def test_the_sentinel_leaves_when_there_is_nothing_to_guard(self):
        stay = self.stayed("DONE")
        self.assertEqual(M.read(self.github)[1]["phase"], "IDLE")
        self.assertEqual(stay()["state"], "BACKLOG_EMPTY")
        self.assertEqual(self.stayed(conclusion="cancelled")()["state"], "STOPPED_BY_CANCELLATION")   # a person's stop
        self.assertEqual(self.github.posts, [])
        stay = self.stayed(attempts=7)
        self.github.after = [lambda: None, lambda: self.claim(SUCCESSOR, now=T0 + dt.timedelta(hours=2))]
        self.assertEqual(stay()["state"], "NEWER_OWNER")
        self.assertEqual(self.github.posts, [])

    def test_the_sentinel_hands_over_before_its_own_time_ends(self):
        self.assertEqual(self.stayed(seconds=2000, attempts=9)()["state"], "HANDED_OVER")
        self.assertEqual(self.github.posts, [("actions/workflows/qikvrt_megast_sentinel.yml/dispatches",
                                              {"ref": "main", "inputs": {"owner_run": str(OWNER), "owner_attempt": "1"}})])

    def test_a_tick_without_due_work_replaces_a_missing_sentinel(self):
        self.stayed()
        real, sentinels = self.github.call, []

        def call(method, path, body=None):
            if path.startswith("actions/workflows/qikvrt_megast_sentinel.yml/runs"):
                return {"workflow_runs": sentinels}
            return real(method, path, body)
        self.github.call = call
        self.assertEqual(M.unguarded(self.github, self.items, T0), (OWNER, 1))
        sentinels.append({"status": "completed"})
        self.assertEqual(M.unguarded(self.github, self.items, T0), (OWNER, 1))
        sentinels.append({"status": "in_progress"})
        self.assertIsNone(M.unguarded(self.github, self.items, T0))          # one stands: no second one
        self.stayed("DONE")
        self.assertIsNone(M.unguarded(self.github, self.items, T0))          # nothing open, nothing to guard

    def test_a_failing_unit_is_not_restarted_in_a_tight_loop(self):
        self.assertEqual(self.stayed(failures=7)()["state"], "DUE_WORK_STARTED")
        self.assertGreaterEqual(self.github.slept, 3600)

    def test_a_rewritten_history_is_not_accepted(self):
        self.crash_and_recover()
        self.github.ref = self.github.store({**M.read(self.github)[1], "failures": 1}, None)
        with self.assertRaisesRegex(M.Hold, "EMP_HISTORY_REWRITTEN"):
            self.manage()


class Wiring(unittest.TestCase):
    def test_the_sentinel_is_a_run_of_its_own_and_cannot_write_the_state(self):
        text = (WORKFLOWS / "qikvrt_megast_sentinel.yml").read_text()
        data = yaml.safe_load(text)
        self.assertEqual(data["jobs"]["watch"]["permissions"], {"actions": "write", "contents": "read"})
        self.assertEqual(list(data[True]), ["workflow_dispatch"])
        self.assertEqual(data["run-name"], "Mega ST sentinel for run ${{ inputs.owner_run }}")
        executor = yaml.safe_load((WORKFLOWS / "qikvrt_backlog_executor.yml").read_text())
        steps = executor["jobs"]["claim"]["steps"]
        start = next(s for s in steps if s.get("name", "").startswith("Start the sentinel"))
        self.assertIn("qikvrt_megast_sentinel.yml/dispatches", start["run"])
        self.assertEqual(start["if"], "steps.claim.outputs.work == 'true'")
        self.assertEqual(steps[1]["env"]["QIKVRT_ROOT_EVENT"], "${{ github.event.workflow_run.event }}")
        self.assertGreater(data["jobs"]["watch"]["timeout-minutes"] * 60,
                           S.LONGEST_OWNER + S.LOOKS[-1] + 3600 + sum(M.OUTWAIT))  # looks, slowest retry, one refusal
        self.assertGreater(data["jobs"]["watch"]["timeout-minutes"] * 60, S.STAY + sum(M.OUTWAIT))

    def test_a_clock_tick_outwaits_an_exhausted_hour(self):
        self.assertGreaterEqual(sum(M.OUTWAIT), 3600)
        executor = yaml.safe_load((WORKFLOWS / "qikvrt_backlog_executor.yml").read_text())
        self.assertGreater(executor["jobs"]["claim"]["timeout-minutes"] * 60, sum(M.OUTWAIT) + 600)
        source = (M.ROOT / "tools/qikvrt_megast_executor.py").read_text()
        self.assertLess(source.index("control.patience = OUTWAIT"), source.index("control.head()  # waits here"))
        self.assertLess(source.index("control.head()  # waits here"), source.index("result = claim(control, items"))

    def test_both_rehearsals_are_isolated_and_read_only(self):
        items = {it["id"]: it for it in B.selector.load(str(M.ROOT / "docs/QIKVRT_BACKLOG.json"))}
        self.assertNotIn("activation", items["R1"])
        self.assertEqual((items["R2"]["activation"], items["R2"]["blocked_by"]), ("clock", ["R1"]))
        for name in ("R1", "R2"):
            self.assertEqual((items[name]["runner_handler"], items[name]["gate"]), ("falsification_probe", "none"))


if __name__ == "__main__":
    unittest.main()
