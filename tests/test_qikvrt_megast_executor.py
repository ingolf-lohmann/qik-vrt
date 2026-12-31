#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Lifecycle of the virtual Mega ST executor against an in-memory Git ref store."""
import base64
import copy
import datetime as dt
import hashlib
import itertools
import json
import shutil
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from tools import qikvrt_megast_executor as M

B = M.backlog
T0 = dt.datetime(2026, 12, 24, 8, 0, tzinfo=dt.timezone.utc)
MAIN = "a" * 40
IMAGES = ["1" * 40, "2" * 40]
DIGEST = "sha256:" + "d" * 64
ITEMS = B.selector.load(str(M.ROOT / "docs/QIKVRT_BACKLOG.json"))


class Memory:
    """Commits plus one ref with exact-predecessor swap; optionally loses a race."""

    def __init__(self):
        self.commits, self.ref, self.runs, self.images, self.unrelated = {}, None, {}, list(IMAGES), set()
        self.race, self.refuse, self.paused = None, 0, []
        self.pause = self.paused.append

    def head(self):
        return self.ref

    def load(self, commit):
        return copy.deepcopy(self.commits[commit])

    def store(self, state, parent):
        name = hashlib.sha1(M.canonical([state, parent])).hexdigest()
        self.commits[name] = copy.deepcopy(dict(state))
        return name

    def swap(self, before, after):
        if self.race:
            self.ref, self.race = self.race, None
        self.refuse -= 1
        if self.ref == before and self.refuse < 0:
            self.ref = after

    def call(self, method, path, body=None):
        if path.startswith("actions/workflows/"):
            return {"workflow_runs": [{"head_sha": s, "conclusion": "success", "head_branch": "main"} for s in self.images]}
        if path.startswith("compare/"):
            return {"status": "diverged" if path[8:48] in self.unrelated else "ahead"}
        if path.startswith("actions/runs/"):
            return {"status": self.runs.get(int(path.rsplit("/", 1)[1]), "in_progress")}
        raise AssertionError(path)


def item(name="E1", **more):
    return {**{"id": name, "title": name, "priority": 1, "status": "open", "authorization": "granted",
               "capability": "needs_megast", "gate": "none", "blocked_by": [],
               "runner_handler": "m68k_program_conformance"}, **more}


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.control = Memory()

    def claim(self, run=1, attempt=1, now=T0, items=None):
        return {**M.claim(self.control, items or [item()], run_id=run, attempt=attempt, main_head=MAIN, now=now),
                "repository": "o/r"}

    def verification(self, plan, state="DONE"):
        results = {}
        for name, digest in plan["items"].items():
            receipt = {"item_id": name, "item_digest": digest, "state": state,
                       "cause": "C", "decision": {}, "findings": {}}
            good = state == "DONE"
            evidence = dict(origin=good, context=good, decision=good, effect={"same": good}, verified=good)
            results[name] = {"receipt": receipt, "evidence": evidence, "state": state,
                             "effect_ack": M.effect_protocol(receipt, evidence, f"megast:o/r:{plan['epoch']}")}
        return {"control": plan["control"], "epoch": plan["epoch"], "image": {"digest": DIGEST},
                "results": results}

    def test_claim_execute_release_makes_the_receipt_durable_and_then_rests(self):
        plan = self.claim()
        self.assertEqual((plan["work"], plan["epoch"], plan["images"]), (True, 1, IMAGES))
        done = M.release(self.control, plan, self.verification(plan), [item()], T0)
        self.assertEqual((done["done"], done["successor"], done["failures"]), (["E1"], False, 0))
        before = self.control.ref
        idle = self.claim(run=2)
        self.assertEqual((idle["work"], idle["reason"]), (False, "NOTHING_EXECUTABLE"))
        self.assertEqual(self.control.ref, before)  # an idle tick writes nothing

    def test_every_nonempty_completion_subset_has_exactly_its_own_causes(self):
        # Exhaust the three-parent join, partial verification, withheld gates and clock-only work.
        parents = ["A", "B", "C"]
        for bits in itertools.product((False, True), repeat=3):
            self.control = Memory()
            items = [item(k) for k in parents] + [item("join", blocked_by=parents),
                     item("manual", blocked_by=parents, gate="human_production"),
                     item("clock", blocked_by=parents, activation="clock")]
            plan = self.claim(items=items)
            v = self.verification(plan)
            completed = {k for k, done in zip(parents, bits) if done}
            v["results"] = {k: v["results"][k] for k in completed}
            released = M.release(self.control, plan, v, items, T0)
            state = self.control.load(released["control"])
            self.assertEqual(set(state.get("discovery", {}).get("causes", {})), completed)
            if completed:
                ready = state["discovery"]["frontier"]["ready"]
                self.assertEqual(set(ready), {"join"} if all(bits) else set(parents) - completed)
                self.assertTrue(released["successor"])

    def test_joint_completion_reopens_only_admissible_work(self):
        items = [item("A"), item("B"), item("C", blocked_by=["A", "B"]),
                 item("P", blocked_by=["A"], gate="human_production"), item("D", blocked_by=["C"])]
        plan = self.claim(items=items)
        v = self.verification(plan)
        released = M.release(self.control, plan, v, items, T0)
        state = self.control.load(released["control"])
        scan = state["discovery"]
        self.assertTrue(released["successor"])
        self.assertEqual(scan["frontier"]["ready"], ["C"])
        self.assertEqual(scan["frontier"]["open"], ["C", "D", "P"])
        self.assertEqual({k: x["enabled"] for k, x in scan["causes"].items()}, {"A": ["C"], "B": ["C"]})
        self.assertEqual(scan, M.discover_after_release(items, {}, state["receipts"], T0, plan["control"], MAIN, 1))
        with self.assertRaises(M.Hold):
            M.release(self.control, plan, v, items, T0)
        self.assertEqual(list(self.claim(run=2, items=items)["items"]), ["C"])

    def test_empty_scan_is_durable_and_later_catalog_change_is_seen(self):
        plan = self.claim()
        released = M.release(self.control, plan, self.verification(plan), [item()], T0)
        state = self.control.load(released["control"])
        self.assertEqual(state["discovery"]["frontier"]["open"], [])
        self.assertFalse(released["successor"])
        self.assertFalse(self.claim(run=2)["work"])
        self.assertEqual(self.control.ref, released["control"])
        plan = self.claim(run=3, items=[item(), item("new", blocked_by=["E1"])])
        self.assertEqual(list(plan["items"]), ["new"])

    def test_discovery_fault_leaves_original_claim_recoverable(self):
        plan = self.claim()
        with patch.object(M, "discovery_frontier", side_effect=RuntimeError("crash")):
            with self.assertRaises(RuntimeError):
                M.release(self.control, plan, self.verification(plan), [item()], T0)
        self.assertEqual(self.control.ref, plan["control"])
        self.assertEqual(self.control.load(self.control.ref)["receipts"], {})
        new = self.claim(run=2, now=T0 + M.LEASE)
        self.assertEqual(new["reason"], "RESUMED")
        released = M.release(self.control, new, self.verification(new), [item()], T0 + M.LEASE)
        self.assertIn("E1", self.control.load(released["control"])["discovery"]["causes"])

    def test_unverified_or_substituted_result_cannot_create_discovery(self):
        plan = self.claim()
        for field in ("receipt", "evidence", "effect_ack"):
            v = self.verification(plan)
            v["results"]["E1"][field] = {}
            with self.assertRaises(M.Hold):
                M.release(self.control, plan, v, [item()], T0)
            self.assertEqual(self.control.ref, plan["control"])
        with self.assertRaises(M.Hold):
            M.release(self.control, plan, self.verification(plan), [item(title="changed")], T0)
        released = M.release(self.control, plan, self.verification(plan, "ATTEMPTED"), [item()], T0)
        self.assertNotIn("discovery", self.control.load(released["control"]))

    def test_discovery_and_done_lose_the_same_cas(self):
        plan = self.claim()
        self.control.race = "b" * 40
        with self.assertRaisesRegex(M.Hold, "CONTROL_CAS_LOST"):
            M.release(self.control, plan, self.verification(plan), [item()], T0)
        self.assertEqual(self.control.ref, "b" * 40)
        self.assertFalse(self.control.load(plan["control"])["receipts"])

    def test_write_rejects_forged_predecessor_before_store(self):
        plan = self.claim()
        before = plan["control"]
        actual = self.control.load(before)
        forged = copy.deepcopy(actual)
        forged["epoch"] += 1
        successor = copy.deepcopy(forged)
        successor["epoch"] += 1
        count = len(self.control.commits)
        with self.assertRaisesRegex(M.Hold, "PREDECESSOR_MISMATCH"):
            M.write(self.control, before, successor, forged)
        self.assertEqual(len(self.control.commits), count)
        self.assertEqual(self.control.head(), before)

    def test_write_rejects_missing_predecessor_and_false_bootstrap(self):
        plan = self.claim()
        before = plan["control"]
        actual = self.control.load(before)
        count = len(self.control.commits)
        with self.assertRaisesRegex(M.Hold, "^SUCCESSION_REFUSED: PREDECESSOR_NOT_READ$"):
            M.write(self.control, before, actual, None)
        with self.assertRaisesRegex(M.Hold, "BOOTSTRAP_REF_EXISTS"):
            M.write(self.control, None, actual, None)
        self.assertEqual(len(self.control.commits), count)
        self.assertEqual(self.control.head(), before)

    def test_only_one_owner_while_the_lease_is_active(self):
        self.claim(run=1)
        self.assertEqual(self.claim(run=2)["reason"], "ACTIVE_LEASE")

    def test_a_dead_owner_is_succeeded_before_the_lease_ends_and_is_fenced_off(self):
        old = self.claim(run=1)
        self.control.runs[1] = "completed"  # runner died: finished without release
        new = self.claim(run=2)
        self.assertEqual((new["work"], new["epoch"], new["recovered_from_epoch"]), (True, 2, 1))
        self.assertEqual(new["items"], old["items"])
        with self.assertRaisesRegex(M.Hold, "STALE_FENCING_EPOCH"):
            M.release(self.control, old, self.verification(old), [item()], T0)
        self.assertEqual(M.release(self.control, new, self.verification(new), [item()], T0)["done"], ["E1"])

    def test_the_successor_continues_the_interrupted_unit_not_a_replacement(self):
        old = self.claim(run=1)
        self.control.runs[1] = "completed"
        # Between crash and recovery main moved on: a replanning successor would bind a new unit.
        new = M.claim(self.control, [item()], run_id=2, attempt=1, main_head="f" * 40, now=T0)
        self.assertEqual((new["reason"], new["recovered_from_epoch"]), ("RESUMED", old["epoch"]))
        self.assertEqual((new["items"], new["main_head"], new["images"]), (old["items"], old["main_head"], old["images"]))
        with self.assertRaisesRegex(M.Hold, "STALE_FENCING_EPOCH"):
            M.release(self.control, old, self.verification(old), [item()], T0)

    def test_a_unit_that_keeps_crashing_is_resumed_a_bounded_number_of_times(self):
        reasons = []
        for run in range(1, 8):
            plan = M.claim(self.control, [item()], run_id=run, attempt=1, main_head=MAIN, now=T0)
            self.control.runs[run] = "completed"
            reasons.append(plan["reason"])
        self.assertEqual(reasons[0], "CLAIMED")
        self.assertEqual(reasons[1:1 + M.MAX_DIRECT_SUCCESSORS], ["RESUMED"] * M.MAX_DIRECT_SUCCESSORS)
        self.assertNotIn("RESUMED", reasons[1 + M.MAX_DIRECT_SUCCESSORS:2 + M.MAX_DIRECT_SUCCESSORS])

    def test_an_unreachable_owner_is_succeeded_when_its_lease_expires(self):
        self.claim(run=1)
        self.assertFalse(self.claim(run=2, now=T0 + M.LEASE - dt.timedelta(seconds=1))["work"])
        self.assertTrue(self.claim(run=2, now=T0 + M.LEASE)["work"])

    def test_a_rerun_of_the_same_run_recovers_its_own_older_attempt(self):
        self.claim(run=1, attempt=1)
        self.assertEqual(self.claim(run=1, attempt=1)["reason"], "ACTIVE_LEASE")
        self.assertEqual(self.claim(run=1, attempt=2)["epoch"], 2)

    def test_a_lost_race_never_owns_the_unit(self):
        rival = self.control.store({"schema": M.SCHEMA, "epoch": 7, "phase": "IDLE", "failures": 0, "receipts": {}}, None)
        self.control.race = rival
        with self.assertRaisesRegex(M.Hold, "CONTROL_CAS_LOST"):
            self.claim()
        self.assertEqual(self.control.ref, rival)

    def test_failures_dispatch_a_bounded_number_of_successors_and_never_lose_the_unit(self):
        successors = []
        for run in range(1, 6):
            plan = self.claim(run=run)
            self.assertTrue(plan["work"])
            successors.append(M.release(self.control, plan, None, [item()], T0)["successor"])
        self.assertEqual(successors, [True, True, False, False, False])

    def test_an_unverified_attempt_is_not_repeated_because_time_passed_and_never_abandoned(self):
        plan = self.claim()
        M.release(self.control, plan, self.verification(plan, "ATTEMPTED"), [item()], T0)
        for days in (0, 1, 8, 400):
            idle = self.claim(run=2 + days, now=T0 + dt.timedelta(days=days))
            self.assertEqual((idle["work"], idle["reason"]), (False, "NOTHING_EXECUTABLE"))
        self.assertEqual(M.read(self.control)[1]["phase"], "OPEN")
        with patch.object(M, "woken", return_value={"E1"}):             # its premise has changed
            self.assertTrue(self.claim(run=9)["work"])

    def test_partial_progress_cannot_spend_global_failure_budget(self):
        items = [item("A"), item("B"), item("C", blocked_by=["A"]), item("D", blocked_by=["B"])]
        # Shared carrier had already exhausted the no-progress budget.
        initial = self.control.store({"schema": M.SCHEMA, "epoch": 5, "phase": "OPEN",
                                      "failures": M.MAX_DIRECT_SUCCESSORS, "receipts": {}}, None)
        self.control.ref = initial
        plan = self.claim(items=items)
        verification = self.verification(plan)
        del verification["results"]["A"]  # container interrupted; B has an independently verified receipt
        verification["interrupted"] = {"commit": IMAGES[0], "reason": "INTERRUPTED"}
        released = M.release(self.control, plan, verification, items, T0)
        self.assertEqual(released["failures"], 0)
        self.assertTrue(released["successor"])
        state = self.control.load(released["control"])
        self.assertEqual(state["receipts"]["B"]["state"], "DONE")
        self.assertNotIn("A", state["receipts"])
        self.assertEqual(state["execution_interruption"]["missing_receipts"], ["A"])
        self.assertEqual(state["execution_interruption"]["received"], ["B"])
        self.assertEqual(state["discovery"]["causes"]["B"]["enabled"], ["D"])
        plan = self.claim(run=2, items=items)
        self.assertEqual(set(plan["items"]), {"D"})     # A left no result: it follows alone, after all others
        M.release(self.control, plan, self.verification(plan), items, T0)
        self.assertEqual(set(self.claim(run=3, items=items)["items"]), {"A"})

    def test_editing_an_obligation_makes_it_due_again(self):
        plan = self.claim()
        M.release(self.control, plan, self.verification(plan), [item()], T0)
        self.assertTrue(self.claim(run=2, items=[item(title="changed")])["work"])

    def test_host_bound_gated_and_unauthorized_items_are_never_selected(self):
        for more in ({"capability": "needs_host"}, {"capability": "needs_production_credential"},
                     {"gate": "human_production"}, {"authorization": "owner_decision_required"},
                     {"runner_handler": "unknown"}, {"blocked_by": ["X"]}):
            with self.subTest(more):
                self.assertFalse(self.claim(items=[item(**more)])["work"])
        self.assertIsNone(self.control.ref)

    def test_images_must_come_from_commits_contained_in_main(self):
        self.control.unrelated = {IMAGES[0]}
        self.assertEqual(self.claim()["images"], [IMAGES[1]])
        self.control = Memory()
        self.control.images = []
        with self.assertRaisesRegex(M.Hold, "NO_QUALIFIED_MEGAST_IMAGE"):
            self.claim()
        self.assertIsNone(self.control.ref)

    def test_a_transient_refusal_neither_loses_nor_duplicates_the_state(self):
        self.control.refuse = 2
        self.assertTrue(self.claim()["work"])
        self.assertEqual(self.control.paused, [5, 30])
        self.control = Memory()
        self.control.refuse = 9
        with self.assertRaisesRegex(M.Hold, "CONTROL_CAS_LOST"):
            self.claim()

    def test_only_transient_github_errors_are_repeated(self):
        def failing(message, times):
            left = [times]

            def action():
                left[0] -= 1
                if left[0] >= 0:
                    raise RuntimeError(message)
                return "ok"
            return action
        for code in ("403", "429", "502", "AMBIGUOUS_TRANSPORT"):
            waits = []
            self.assertEqual(M.patiently(failing(f"REST GET x: {code}; no automatic retry", 3), waits.append), "ok")
            self.assertEqual(waits, [5, 30, 60])
        waits = []
        with self.assertRaisesRegex(M.Hold, "GITHUB_UNAVAILABLE"):
            M.patiently(failing("REST GET x: 422; no automatic retry", 1), waits.append)
        self.assertEqual(waits, [])
        with self.assertRaises(M.Hold):
            M.patiently(failing("REST GET x: 403; no automatic retry", 99), waits.append)
        self.assertGreater(sum(waits), 217)  # the refusal observed on 24.12. lasted 216 s

    def test_malformed_durable_state_fails_closed(self):
        self.control.ref = self.control.store({"schema": "x"}, None)
        with self.assertRaisesRegex(M.Hold, "CONTROL_STATE_INVALID"):
            self.claim()


class Succession(unittest.TestCase):
    """Owner 30.12.2026: a later epoch is admitted only if it keeps what its predecessors verified, and an
    interruption removes no open obligation. Until then the ledger found a loss afterwards; the write took it."""
    setUp, claim, verification = Lifecycle.setUp, Lifecycle.claim, Lifecycle.verification

    @staticmethod
    def state(epoch, phase="OPEN", **receipts):
        body = {"schema": M.SCHEMA, "epoch": epoch, "phase": phase, "failures": 0,
                "receipts": {name: {"state": state, "item_digest": digest} for name, (state, digest) in receipts.items()}}
        if phase == "CLAIMED":
            body.update(holder={}, unit={}, lease_expires_at=M.iso(T0))
        return M.valid_state(body)

    def test_every_way_the_executor_moves_its_state_is_admitted(self):
        kept = {"A": ("DONE", "d1"), "B": ("ATTEMPTED", "d1")}
        rest, held = self.state(4, **kept), self.state(5, "CLAIMED", **kept)
        for before, after in (
                (None, self.state(1, "CLAIMED")),                                                 # the first claim
                (rest, held),                                                                     # a claim
                (self.state(4, "IDLE", **kept), held),
                (self.state(4, "CLAIMED", **kept), held),                                         # a dead owner succeeded
                (self.state(4, "CLAIMED", **kept), self.state(5, **kept)),                        # its lease returned
                (held, self.state(5, A=("DONE", "d1"), B=("DONE", "d1"), C=("ATTEMPTED", "d1"))),  # a release
                (held, self.state(5, "IDLE", **kept)),
                (rest, self.state(5, "CLAIMED", A=("ATTEMPTED", "d2"), B=("ATTEMPTED", "d1")))):   # A was edited
            self.assertEqual(M.succession(before, after), [], (before, after))

    def test_a_successor_that_takes_something_back_is_named(self):
        kept = {"A": ("DONE", "d1"), "B": ("ATTEMPTED", "d1")}
        rest, held = self.state(4, **kept), self.state(5, "CLAIMED", **kept)
        for after, faults in (
                (self.state(3, **kept), ["EPOCH_WENT_BACK"]),
                (self.state(6, "CLAIMED", **kept), ["EPOCH_NOT_SUCCESSIVE"]),
                (self.state(6, **kept), ["EPOCH_NOT_SUCCESSIVE"]),
                (self.state(4, "CLAIMED", **kept), ["EPOCH_NOT_SUCCESSIVE"]),                      # a claim without a new epoch
                (self.state(5, "CLAIMED", A=("ATTEMPTED", "d1"), B=("ATTEMPTED", "d1")), ["FULFILMENT_WITHDRAWN A"]),
                (self.state(5, "CLAIMED", B=("ATTEMPTED", "d1")), ["FULFILMENT_WITHDRAWN A"]),
                (self.state(5, "CLAIMED", A=("DONE", "d1")), ["RECEIPT_REMOVED B"]),
                (self.state(3, "CLAIMED"), ["EPOCH_WENT_BACK", "FULFILMENT_WITHDRAWN A", "RECEIPT_REMOVED B"])):
            self.assertEqual(M.succession(rest, after), faults, after)
        self.assertEqual(M.succession(held, self.state(5, A=("ATTEMPTED", "d1"), B=("DONE", "d1"))), ["FULFILMENT_WITHDRAWN A"])
        self.assertEqual(M.succession(None, self.state(2, "CLAIMED")), ["EPOCH_NOT_SUCCESSIVE"])

    def test_the_state_is_not_stored_when_the_successor_takes_something_back(self):
        for run, items in ((1, [item()]), (2, [item(), item("E2")])):
            plan = self.claim(run=run, items=items)
            M.release(self.control, plan, self.verification(plan), items, T0)
        head, good = M.read(self.control)
        self.assertEqual((good["epoch"], {k: v["state"] for k, v in good["receipts"].items()}), (2, {"E1": "DONE", "E2": "DONE"}))
        stored = dict(self.control.commits)
        for change in (lambda s: s["receipts"]["E1"].update(state="ATTEMPTED"), lambda s: s["receipts"].clear(),
                       lambda s: s.update(epoch=s["epoch"] - 1), lambda s: s.update(epoch=s["epoch"] + 2)):
            bad = copy.deepcopy(good)
            change(bad)
            with self.assertRaisesRegex(M.Hold, "SUCCESSION_REFUSED: "):
                M.write(self.control, head, bad, good)
            self.assertEqual((self.control.ref, self.control.commits), (head, stored))            # nothing stored, nothing moved
        with self.assertRaisesRegex(M.Hold, "SUCCESSION_REFUSED: PREDECESSOR_NOT_READ"):
            M.write(self.control, head, good, None)                                              # unjudged is refused as well
        self.assertEqual((self.control.ref, self.control.commits), (head, stored))
        self.assertTrue(self.claim(run=3, items=[item(), item("E2"), item("E3")])["work"])        # and the executor goes on

    def test_the_real_paths_keep_every_fulfilled_obligation_across_claims_crashes_and_edits(self):
        items = [item(), item("E2")]
        plan = self.claim(items=items)
        M.release(self.control, plan, self.verification(plan), items, T0)
        first = M.read(self.control)[1]["receipts"]
        self.assertEqual({k: v["state"] for k, v in first.items()}, {"E1": "DONE", "E2": "DONE"})
        edited = [item(), item("E2", title="edited")]
        dead = self.claim(run=2, items=edited)                                                    # E2 is a new obligation
        self.assertEqual(list(dead["items"]), ["E2"])
        self.control.runs[2] = "completed"                                                        # its owner dies
        heir = self.claim(run=3, items=edited)
        self.assertEqual((heir["reason"], heir["epoch"]), ("RESUMED", 3))
        M.release(self.control, heir, self.verification(heir, state="ATTEMPTED"), edited, T0)
        last = M.read(self.control)[1]["receipts"]
        self.assertEqual(last["E1"], first["E1"])                                                 # untouched through all of it
        self.assertEqual((last["E2"]["state"], last["E2"]["item_digest"] != first["E2"]["item_digest"]), ("ATTEMPTED", True))

    def test_a_returned_lease_raises_the_epoch_and_keeps_every_receipt(self):
        items = [item(), item("E2")]
        plan = self.claim(items=items)
        M.release(self.control, plan, self.verification(plan), items, T0)
        kept = M.read(self.control)[1]["receipts"]
        run, heir = 2, self.claim(run=2, items=[*items, item("E3")])
        while heir["work"]:                                # its owner dies each time; E3 has left the backlog meanwhile
            self.control.runs[run], run = "completed", run + 1
            heir = self.claim(run=run, items=items)
        self.assertEqual((heir["reason"], heir["epoch"]), ("ABANDONED_LEASE_RETURNED", run))
        state = M.read(self.control)[1]
        self.assertEqual((state["phase"], state["epoch"], state["receipts"]), ("IDLE", run, kept))

    def test_the_ledger_finds_afterwards_what_the_write_refuses_before(self):
        ledger = (M.ROOT / "tools/qikvrt_megast_effect_management.py").read_text()
        for fault in ("EPOCH_NOT_SUCCESSIVE", "EPOCH_WENT_BACK", "FULFILMENT_WITHDRAWN"):
            self.assertIn(f'"{fault}"', ledger)


class Activation(unittest.TestCase):
    def fake(self, broken):
        self.calls = []

        def run(*arguments, **_):
            self.calls.append(arguments)
            if arguments[0] == "pull" and arguments[-1].endswith(broken):
                raise M.Hold("DOCKER_FAILED")
            if arguments[0] == "image":
                return json.dumps([M.IMAGE + "@" + DIGEST])
            if arguments[0] == "run":
                (self.folder / "execution.json").write_text(json.dumps({"epoch": 1, "receipts": []}))
            return ""
        return run

    def test_the_next_qualified_image_succeeds_a_broken_one(self):
        with tempfile.TemporaryDirectory() as d:
            self.folder = Path(d)
            result = M.execute({"images": IMAGES}, M.ROOT, self.folder, run=self.fake(IMAGES[0]))
        self.assertEqual(result["image"]["commit"], IMAGES[1])
        self.assertEqual(result["image"]["rejected_predecessors"][0]["commit"], IMAGES[0])
        started = next(c for c in self.calls if c[0] == "run")
        self.assertIn(f"{M.IMAGE}@{DIGEST}", started)  # started by digest, not by tag
        for option in ("--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", f"--volume={M.ROOT}:/work:ro"):
            self.assertIn(option, started)

    def test_without_any_working_image_nothing_is_reported_as_executed(self):
        with tempfile.TemporaryDirectory() as d:
            self.folder = Path(d)
            with self.assertRaisesRegex(M.Hold, "NO_MEGAST_ACTIVATED"):
                M.execute({"images": IMAGES}, M.ROOT, self.folder, run=self.fake("0"[:0]))
            self.assertFalse((self.folder / "execution.json").exists())


@unittest.skipUnless(shutil.which("gcc"), "native C compiler required")
class DecisionAndVerification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.program = [str(M.build(M.ROOT / M.KERNEL, Path(cls.folder.name) / "k", ["gcc"]))]

    def test_every_input_is_admitted_only_if_all_conditions_hold(self):
        for bits in itertools.product((0, 1), repeat=6):
            for fence in ((1, 1), (2, 1), (1, 2), (0, 0)):
                d = M.decide(self.program, [*bits, *fence])
                admitted = d["D0"] == 0 and d["D4"] == 1
                self.assertEqual(admitted, all(bits) and fence == (1, 1), (bits, fence))
                self.assertNotEqual(d["D4"], 4)  # executing never claims EFFECT_ACK_DONE
                if bits[0] and not (bits[1] and bits[2]):
                    self.assertEqual(d["D0"], 3)

    def test_malformed_inputs_are_refused(self):
        for bad in ([1] * 7, [1] * 9, [2] + [1] * 7, ["x"] + [1] * 7, ["-1"] + [1] * 7, [1] * 7 + ["99999999999"]):
            with self.assertRaises(M.Hold):
                M.decide(self.program, bad)

    def executed(self, **change):
        control = Memory()
        real = [i for i in ITEMS if i["id"] == "E1"]
        plan = {**M.claim(control, real, run_id=1, attempt=1, main_head=MAIN, now=T0), "repository": "o/r"}
        outcome = B.HANDLERS["m68k_program_conformance"](real[0], {"compiler": ["gcc"], "runner": []})
        receipt = {"item_id": "E1", "item_digest": plan["items"]["E1"], "inputs": [1] * 8,
                   "decision": {"arch": "MC68000_FAMILY", "D0": 0, "D4": 1}, "state": "DONE",
                   "cause": outcome["cause"], "findings": outcome["findings"], "observed_at": M.iso(T0)}
        receipt.update(change)
        return control, plan, {"epoch": 1, "receipts": [receipt], "image": {"commit": IMAGES[0], "digest": DIGEST}}

    def verdict(self, control, plan, execution, digest=DIGEST):
        result = M.verify(control, plan, execution, M.ROOT, digest_of=lambda _: digest)["results"]["E1"]
        self.assertEqual(result["state"] == "DONE", result["effect_ack"]["state"] == "EFFECT_ACK_DONE")
        return result["state"]

    def test_foreign_or_duplicate_execution_receipts_stop_the_verification(self):
        control, plan, execution = self.executed()
        own = execution["receipts"][0]
        for receipts in ([own, own], [own, dict(own, item_id="NOT_IN_THIS_UNIT")]):
            with self.assertRaisesRegex(M.Hold, "EXECUTION_RECEIPT_IDENTITY_MISMATCH"):
                M.verify(control, plan, dict(execution, receipts=receipts), M.ROOT, digest_of=lambda _: DIGEST)
        self.assertEqual(self.verdict(control, plan, execution), "DONE")    # the unit's own receipt still counts

    def test_a_reobserved_effect_is_done_and_a_general_done_is_never_claimed(self):
        control, plan, execution = self.executed()
        self.assertEqual(self.verdict(control, plan, execution), "DONE")
        self.assertIs(M.verify(control, plan, execution, M.ROOT, digest_of=lambda _: DIGEST)["general_effect_ack_done"], False)

    def test_verified_job_handoff_releases_the_scan_in_the_same_commit(self):
        control, plan, execution = self.executed()
        result = M.verify(control, plan, execution, M.ROOT, digest_of=lambda _: DIGEST)
        released = M.release(control, plan, json.loads(M.canonical(result)),
                             [it for it in ITEMS if it["id"] == "E1"], T0)
        state = json.loads(M.canonical(control.load(released["control"])))
        self.assertTrue(M.verify_discovery(state, plan["control"], MAIN))
        self.assertEqual(list(state["discovery"]["causes"]), ["E1"])
        self.assertEqual(state["discovery"]["frontier"]["ready"], [])
        self.assertFalse(released["successor"])

    def test_forged_or_foreign_results_are_not_done(self):
        good = self.executed()[2]["receipts"][0]
        cases = {"not run on the machine": {"decision": {"arch": "NON_M68K", "D0": 0, "D4": 1}},
                 "refused decision": {"decision": {"arch": "MC68000_FAMILY", "D0": 1, "D4": 0}},
                 "other inputs": {"inputs": [1] * 7 + [2]},
                 "other obligation": {"item_digest": "0" * 64},
                 "other effect": {"findings": {**good["findings"], "decision_table_sha256": "0" * 64}},
                 "missing effect": {"findings": {}}, "only attempted": {"state": "ATTEMPTED"}}
        for name, change in cases.items():
            with self.subTest(name):
                self.assertEqual(self.verdict(*self.executed(**change)), "ATTEMPTED")
        self.assertEqual(self.verdict(*self.executed(), digest="sha256:" + "0" * 64), "ATTEMPTED")

    def test_verification_is_fenced_by_epoch(self):
        control, plan, execution = self.executed()
        control.runs[1] = "completed"
        M.claim(control, [item()], run_id=2, attempt=1, main_head=MAIN, now=T0)
        with self.assertRaisesRegex(M.Hold, "STALE_FENCING_EPOCH"):
            M.verify(control, plan, execution, M.ROOT, digest_of=lambda _: DIGEST)


class IdleClassification(unittest.TestCase):
    """Owner reviews 25.12.2026 19:09 and 19:15: acceptance and falsification regressions."""
    NOW = dt.datetime(2026, 12, 25, 18, 0, tzinfo=dt.timezone.utc)
    H = "origin_tls_diagnosis"            # an allow-listed runner handler
    DEVICE = {"id": "owner-device", "authorized": True, "reachable": False,
              "capabilities": ["needs_owner_device_session"]}

    @staticmethod
    def it(i, **kw):
        base = {"id": i, "title": i, "priority": 1, "status": "open", "authorization": "granted",
                "capability": "needs_host", "gate": "none", "blocked_by": []}
        base.update(kw)
        return base

    def done(self, *items, **extra):
        return {i["id"]: dict({"schema": M.backlog.RECEIPT_SCHEMA, "item_id": i["id"], "state": "DONE",
                               "item_digest": M.backlog.item_digest(i), "attempts": 1,
                               "observed_at": "2026-12-25T17:00:00Z"}, **extra) for i in items}

    def ids(self, items, receipts=None, nodes=()):
        return [r["id"] for r in M.ready_items(items, receipts or {}, self.NOW, nodes=list(nodes))]

    def idle(self, items, receipts=None, nodes=(), bindings=()):
        return M.classify_idle(items, receipts or {}, self.NOW, nodes=list(nodes), bindings=list(bindings))

    def row(self, items, ident, **kw):
        return {o["id"]: o for o in self.idle(items, **kw)["obligations"]}[ident]

    # acceptance criteria (19:09)
    def test_nothing_open(self):
        self.assertEqual(self.idle([self.it("A", status="done")])["state"], "NO_OPEN_OBLIGATIONS")

    def test_multistage_prerequisites_are_resolved_recursively_to_the_final_carrier(self):
        items = [self.it("O2", runner_handler=self.H),
                 self.it("R3", capability="needs_provider", establishes="needs_host"),
                 self.it("R3b", capability="needs_owner_session", establishes="needs_provider")]
        row = self.row(items, "O2")
        self.assertEqual((row["recovery_chain"], row["carrier"]), (["R3", "R3b"], "capability:needs_owner_session"))

    def test_cyclic_dependencies_are_detected_and_never_selected(self):
        items = [self.it("A", capability="needs_b", establishes="needs_a"),
                 self.it("B", capability="needs_a", establishes="needs_b")]
        self.assertEqual(self.idle(items)["cycles"], ["A", "B"])
        self.assertEqual(self.ids(items), [])

    def test_an_executable_recovery_is_actually_selected(self):
        items = [self.it("O2", runner_handler=self.H),
                 self.it("R3", capability="needs_unproxied_vantage", runner_handler=self.H, establishes="needs_host")]
        self.assertEqual(self.ids(items), ["R3"])

    def test_after_the_prerequisite_is_established_the_dependent_continues_in_the_same_tick(self):
        o2 = self.it("O2", runner_handler=self.H)
        r3 = self.it("R3", capability="needs_unproxied_vantage", runner_handler=self.H, establishes="needs_host")
        self.assertEqual(self.ids([o2, r3], self.done(r3)), ["O2"])

    def test_fulfilled_obligations_are_not_executed_again(self):
        r3 = self.it("R3", capability="needs_unproxied_vantage", runner_handler=self.H)
        self.assertEqual(self.ids([r3], self.done(r3)), [])

    def test_an_established_capability_never_relaxes_gate_authorization_or_handler(self):
        r3 = self.it("R3", capability="needs_unproxied_vantage", runner_handler=self.H, establishes="needs_host")
        for dependent in (self.it("G", gate="human_production", runner_handler=self.H),
                          self.it("U", authorization="requested", runner_handler=self.H), self.it("N")):
            with self.subTest(dependent["id"]):
                self.assertEqual(self.ids([dependent, r3], self.done(r3)), [])

    # falsification regressions (19:15)
    def test_F01_an_unreachable_node_is_not_classified_as_human_intervention(self):
        row = self.row([self.it("R3.2", capability="needs_owner_device_session")], "R3.2", nodes=[self.DEVICE])
        self.assertEqual(row["carrier_class"], "CAPABILITY_UNREACHABLE")
        row = self.row([self.it("R3.4", capability="needs_provider")], "R3.4", nodes=[self.DEVICE])
        self.assertEqual(row["carrier_class"], "CAPABILITY_UNRESOLVED")       # existence of a path is open

    def test_F02_a_newly_reachable_authorized_node_resumes_the_same_work_unit(self):
        item = self.it("R3.2", capability="needs_owner_device_session", runner_handler=self.H)
        self.assertEqual(self.ids([item], nodes=[self.DEVICE]), [])
        self.assertEqual(self.ids([item], nodes=[dict(self.DEVICE, reachable=True)]), ["R3.2"])
        self.assertEqual(M.backlog.item_digest(item), M.backlog.item_digest(dict(item)))   # same unit, same digest

    def test_F03_a_missing_capability_yields_one_causally_bound_recovery_obligation(self):
        items = [self.it("O2", runner_handler=self.H), self.it("O6", runner_handler=self.H)]
        first = self.idle(items)["proposed_recovery"]
        self.assertEqual([(r["id"], r["cause"], r["establishes"]) for r in first],
                         [("REC:O2:needs_host", "O2", "needs_host"), ("REC:O6:needs_host", "O6", "needs_host")])
        self.assertEqual(self.idle(items)["proposed_recovery"], first)      # deterministic, never multiplied

    def test_F04_dynamic_nodes_respect_authorization_and_the_writer_lease(self):
        item = self.it("R3.2", capability="needs_owner_device_session", runner_handler=self.H)
        self.assertEqual(self.ids([item], nodes=[dict(self.DEVICE, reachable=True, authorized=False)]), [])
        self.assertEqual(self.ids([dict(item, gate="human_production")], nodes=[dict(self.DEVICE, reachable=True)]), [])
        # selection only: the exclusive lease is asserted in test_only_one_owner_while_the_lease_is_active

    def test_F05_an_actual_human_intervention_is_fully_accounted(self):
        r = self.it("R3.3", capability="needs_unproxied_vantage", runner_handler=self.H)
        other = self.it("Z", capability="needs_provider")
        result = self.idle([r, other], self.done(r, human_intervention=True))
        self.assertEqual(result["human_interventions"], ["R3.3"])
        proved = self.row([self.it("Y", capability="needs_owner_device_session",
                                   human_required_proof="recorded proof")], "Y", nodes=[self.DEVICE])
        self.assertEqual(proved["carrier_class"], "HUMAN_INTERVENTION_REQUIRED")   # only with recorded proof

    def test_F06_a_missing_capability_never_loses_the_continuation_obligation(self):
        items = [self.it("O2", runner_handler=self.H)]
        before = self.idle(items, nodes=[])
        self.assertEqual([o["id"] for o in before["obligations"]], ["O2"])     # still open and listed
        host = {"id": "s1", "authorized": True, "reachable": True, "capabilities": ["needs_host"]}
        self.assertEqual(self.ids(items, nodes=[host]), ["O2"])                # and taken up when possible

    def test_reachability_of_an_observed_node_is_the_state_of_its_observation(self):
        n1 = self.it("N1", capability="needs_unproxied_vantage", runner_handler=self.H)
        o2 = self.it("O2", runner_handler=self.H)
        node = {"id": "s1", "authorized": True, "reachable": True,             # a stale hand-kept flag
                "capabilities": ["needs_host"], "observed_by": "N1"}
        self.assertEqual(self.ids([o2, n1], nodes=[node]), ["N1"])              # flag ignored: observe first
        self.assertEqual(self.ids([o2, n1], self.done(n1), nodes=[node]), ["O2"])  # observed reachable: continue

    def test_an_unchanged_diagnosis_is_not_repeated(self):
        n1 = self.it("N1", capability="needs_unproxied_vantage", runner_handler=self.H)
        attempt = {"N1": {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": "N1", "state": "ATTEMPTED",
                          "item_digest": M.backlog.item_digest(n1), "attempts": 3, "mechanism": "m",
                          "observed_at": M.iso(self.NOW - dt.timedelta(days=30))}}
        self.assertEqual(self.ids([n1], attempt), [])                           # thirty days are no reason
        self.assertEqual([r["id"] for r in M.ready_items([n1], attempt, self.NOW, nodes=[], woken=["N1"])], ["N1"])
        # an edited kernel is no changed outside; it counts only for what the claim cannot read itself
        self.assertEqual(M.ready_items([n1], attempt, self.NOW, nodes=[], mechanism="another"), [])
        with patch.object(M, "MACHINE_BOUND", frozenset({self.H})):
            self.assertEqual([r["id"] for r in M.ready_items([n1], attempt, self.NOW, nodes=[], mechanism="another")], ["N1"])

    def test_real_backlog_routes_the_host_obligations_to_their_recovery(self):
        items = M.backlog.selector.load(str(Path(__file__).resolve().parents[1] / "docs/QIKVRT_BACKLOG.json"))
        o1 = next(i for i in items if i["id"] == "O1")           # DONE since 24.12. (Mega ST receipt)
        rows = {o["id"]: o for o in M.classify_idle(items, self.done(o1), self.NOW, bindings=[])["obligations"]}
        # without bindings R3.4 falls back to the device route, which R3.3 now establishes
        self.assertEqual(rows["O2"]["recovery_chain"], ["R3", "R3.6", "R3.5", "R3.4", "R3.3", "R3.2"])
        self.assertNotEqual(rows["O2"]["carrier_class"], "HUMAN_INTERVENTION_REQUIRED")
        # with the registry's existing bindings (26.12.2026) both are recoverable through an authorized peer
        idle = M.classify_idle(items, self.done(o1), self.NOW)
        rows = {o["id"]: o for o in idle["obligations"]}
        self.assertEqual(rows["O2"]["carrier_class"], "INTRINSIC_RECOVERABLE")
        self.assertEqual(rows["R3.4"]["carrier_class"], "INTRINSIC_RECOVERABLE")
        self.assertEqual(rows["R3.4"]["recovery_chain"], [])
        proposed = [p["id"] for p in idle["proposed_recovery"]]
        self.assertIn("Q:linux-host-mtls:codex", proposed)
        self.assertIn("Q:ionos-provider-binding:codex", proposed)

    # Interruption without loss and exclusive writer admission: see
    # test_a_dead_owner_is_succeeded_before_the_lease_ends_and_is_fenced_off and
    # test_only_one_owner_while_the_lease_is_active above; this change leaves both paths untouched.



class RecursiveBindingRecovery(unittest.TestCase):
    """Owner 26.12.2026: a binding missing on one node is not missing in the mesh."""
    NOW = dt.datetime(2026, 12, 26, 1, 0, tzinfo=dt.timezone.utc)
    RUNNER = {"id": "github-actions-runner", "authorized": True, "reachable": True,
              "capabilities": ["needs_unproxied_vantage", "needs_cross_client_tool", "needs_megast"]}
    PEER = {"id": "codex", "authorized": True, "reachable": False, "capabilities": []}
    STRANGER = {"id": "stranger", "authorized": False, "reachable": True, "capabilities": []}
    DEVICE = {"id": "owner-device", "authorized": True, "reachable": False,
              "capabilities": ["needs_owner_device_session"]}

    def binding(self, holders, enumerated=True):
        b = {"id": "prov", "establishes": "needs_authenticated_provider_access", "operation": "read inventory",
             "holders": holders}
        if enumerated:
            b["peers_enumerated_evidence"] = "refs/heads/communication/* listed"
        return b

    def nodes(self):
        return [self.RUNNER, self.PEER, self.STRANGER, self.DEVICE]

    def reply(self, binding, node, holds, in_place=True, digest=None):
        holder = next(h for h in binding["holders"] if h["node"] == node)
        digest = digest or M.backlog.item_digest(M.backlog.recovery_item(binding, holder))
        return {f"Q:{binding['id']}:{node}": {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": f"Q:{binding['id']}:{node}",
                                              "state": "DONE", "run_id": 7, "item_digest": digest,
                                              "findings": {"holds": holds, "can_execute_in_place": in_place}}}

    def state(self, b, receipts=None):
        return M.binding_state(b, self.nodes(), receipts or {})

    def test_five_states_are_distinguished(self):
        local = {"node": "github-actions-runner", "state": "NOT_HELD"}
        ask = {"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"}
        device = {"node": "owner-device", "state": "UNQUERIED"}
        b = self.binding([local, ask, device])
        st = self.state(b)
        self.assertEqual((st["local"], st["system_wide"]), ("UNAVAILABLE_LOCALLY", "RECOVERY_EXECUTABLE"))
        self.assertEqual(st["queries"], ["Q:prov:codex"])
        self.assertEqual(self.state(b, self.reply(b, "codex", True))["system_wide"], "AVAILABLE_ON_AUTHORIZED_PEER")
        self.assertEqual(self.state(b, self.reply(b, "codex", False))["system_wide"], "UNKNOWN_SYSTEM_WIDE")
        closed = self.binding([local, ask])
        self.assertEqual(self.state(closed, self.reply(closed, "codex", False))["system_wide"],
                         "EXHAUSTED_SYSTEM_WIDE_VERIFIED")
        unenumerated = self.binding([local, ask], enumerated=False)
        self.assertEqual(self.state(unenumerated, self.reply(unenumerated, "codex", False))["system_wide"],
                         "UNKNOWN_SYSTEM_WIDE")

    def test_a_host_carriers_missing_channel_becomes_an_object_of_recovery(self):
        # Owner 27.12.2026: after the networked peer (codex) answers no, a host-bound
        # holder with no channel leaves the binding UNKNOWN_SYSTEM_WIDE and unaskable --
        # the system waits on a precondition from outside. Giving that carrier its own
        # channel makes the binding RECOVERY_EXECUTABLE: the missing connectivity is
        # itself the delivered obligation, with no HOLDS asserted until the carrier answers.
        host = {"id": "original-linux-user-session", "authorized": True, "reachable": False,
                "capabilities": ["needs_host"]}
        nodes = [self.RUNNER, self.PEER, host]
        local = {"node": "github-actions-runner", "state": "NOT_HELD"}
        codex = {"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"}
        before = self.binding([local, codex, {"node": "original-linux-user-session", "state": "UNQUERIED"}])
        st = M.binding_state(before, nodes, self.reply(before, "codex", False))
        self.assertEqual(st["system_wide"], "UNKNOWN_SYSTEM_WIDE")
        self.assertEqual(st["unaskable"], ["original-linux-user-session"])
        self.assertEqual(st["queries"], [])
        after = self.binding([local, codex,
                              {"node": "original-linux-user-session", "state": "UNQUERIED",
                               "channel": "communication/original-linux-session"}])
        st = M.binding_state(after, nodes, self.reply(after, "codex", False))
        self.assertEqual(st["system_wide"], "RECOVERY_EXECUTABLE")
        self.assertEqual(st["unaskable"], [])
        self.assertIn("Q:prov:original-linux-user-session", st["queries"])

    def test_real_register_gives_the_original_linux_carrier_a_channel(self):
        reg = json.loads(M.backlog.REGISTRY_PATH.read_text(encoding="utf-8"))
        host = [(b["id"], h) for b in reg["bindings"] for h in b["holders"]
                if h["node"] == "original-linux-user-session"]
        self.assertTrue(host)
        self.assertTrue(all(h.get("channel") == "communication/original-linux-session" for _, h in host))
        self.assertEqual(M.queries_document(), M.QUERIES_PATH.read_text(encoding="utf-8"))

    def test_the_documented_reply_path_is_the_one_that_is_read(self):
        doc = (M.ROOT / "runtime/self-host/ORIGINAL_ADAPTER_IAC.md").read_text(encoding="utf-8")
        self.assertIn(f"`{M.backlog.REPLY_DIR}/<binding>.json`", doc)
        self.assertNotIn(f"/{M.backlog.REPLY_DIR}/", doc)

    def test_the_original_host_answers_by_its_handover(self):
        it = next(i for i in M.all_items() if i["id"] == "Q:linux-host-mtls:original-linux-user-session")
        delivery = it["runner_args"]["delivery"]
        self.assertIn(f"name: {delivery['job']}\n", (M.ROOT / ".github/workflows" / delivery["workflow"]).read_text())
        self.assertIn(f"- name: {delivery['verified_step']}\n        if: success() && steps.host.outputs.hold == ''\n",
                      (M.ROOT / ".github/workflows" / delivery["workflow"]).read_text())
        # "hold": green without host contact, booked as delivered in epoch 78 on 28.12.2026
        for conclusions, state in ((["success"], "DONE"), (["failure", "success"], "ATTEMPTED"),
                                   (["hold"], "ATTEMPTED"), (["hold", "success"], "ATTEMPTED"), (["no steps"], "ATTEMPTED"),
                                   (["skipped", "success"], "DONE"), (["skipped"], "ATTEMPTED"), ([], "ATTEMPTED")):
            def get(path):
                path = path.removeprefix("repos/o/r/")
                if path.startswith("actions/workflows/"):
                    self.assertIn("branch=main&status=completed", path)
                    return {"workflow_runs": [{"id": n, "head_sha": "h"} for n in range(len(conclusions))]}
                if path.startswith("actions/runs/"):
                    c = conclusions[int(path.split("/")[2])]
                    job = {"id": 1, "name": delivery["job"], "conclusion": "success" if c in ("hold", "no steps") else c}
                    if c != "no steps":
                        job["steps"] = [{"name": delivery["verified_step"], "conclusion": "skipped" if c == "hold" else c}]
                    return {"jobs": [{"id": 9, "name": "test", "conclusion": "success"}, job]}
                return []
            out = M.backlog.handle_peer_binding_readback(it, {"repository": "o/r", "api": get})
            self.assertEqual(out["state"], state, conclusions)
            receipt = {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": it["id"], "state": "ATTEMPTED", "attempts": 10,
                       "item_digest": M.backlog.item_digest(it), "observed_at": M.iso(self.NOW)}
            api = type("Api", (), {"call": lambda self, method, path, body=None: get(path)})()
            self.assertEqual(M.woken(api, [it], {it["id"]: receipt}, self.NOW), {it["id"]} if state == "DONE" else set())

    def test_holding_without_in_place_execution_is_its_own_finding(self):
        # review 26.12.2026 00:22: holds=true, can_execute_in_place=false was read as NOT_HELD and,
        # with all holders enumerated, as EXHAUSTED_SYSTEM_WIDE_VERIFIED
        b = self.binding([{"node": "github-actions-runner", "state": "NOT_HELD"},
                          {"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"}])
        st = self.state(b, self.reply(b, "codex", True, in_place=False))
        self.assertEqual(st["system_wide"], "UNKNOWN_SYSTEM_WIDE")
        self.assertEqual(st["held_not_executable_in_place"], ["codex"])
        self.assertEqual(st["executor"], [])

    def test_a_stale_answer_is_ignored(self):
        # review 26.12.2026 00:22: a stored DONE receipt was taken by its Q: id alone
        b = self.binding([{"node": "github-actions-runner", "state": "NOT_HELD"},
                          {"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"}])
        stale_yes = self.reply(b, "codex", True, digest="1" * 64)
        stale_no = self.reply(b, "codex", False, digest="2" * 64)
        self.assertEqual(self.state(b, stale_yes)["system_wide"], "RECOVERY_EXECUTABLE")   # no delegation
        self.assertEqual(self.state(b, stale_no)["system_wide"], "RECOVERY_EXECUTABLE")    # no exhaustion
        changed = dict(b, operation="a different question")                               # question changed
        self.assertEqual(self.state(changed, self.reply(b, "codex", True))["system_wide"], "RECOVERY_EXECUTABLE")
        item = {"id": "R3.4", "title": "t", "priority": 1, "status": "open", "authorization": "granted",
                "capability": "needs_authenticated_provider_access", "gate": "none", "blocked_by": []}
        idle = M.classify_idle([item], stale_yes, self.NOW, nodes=self.nodes(), bindings=[b])
        self.assertFalse([p for p in idle["proposed_recovery"] if p["id"].startswith("DELEGATE:")])

    def test_second_observation_compares_in_place_executability(self):
        # the cause only carries `holds`; an answer that loses in-place execution between
        # execute and verify must not become a DONE receipt that triggers a delegation
        b = self.binding([{"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"}])
        item = M.backlog.recovery_item(b, b["holders"][0])

        def ctx(holds, in_place):
            raw = json.dumps({"schema": M.backlog.REPLY_SCHEMA, "binding": b["id"], "peer": "codex",
                              "query_sha256": item["runner_args"]["query_sha256"],
                              "holds": holds, "can_execute_in_place": in_place}).encode()
            return {"peer_refs": lambda channel: [("r", "1" * 40)], "peer_file": lambda commit, path: raw}

        for first in ((True, True), (True, False), (False, False)):
            receipt = M.backlog.handle_peer_binding_readback(item, ctx(*first))
            for second in ((True, True), (True, False), (False, False)):
                self.assertEqual(M.backlog.reobserve(item, receipt, ctx(*second))["same"], first == second)

    def test_peer_readback_uses_the_reader_of_the_machine_it_runs_on(self):
        # productive runs 51874475980: the image has no gh client, so all peer readbacks
        # ended as HANDLER_FAULT although the Mega ST hands its own reader over
        b = self.binding([{"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"}])
        item = M.backlog.recovery_item(b, b["holders"][0])
        reply = json.dumps({"schema": M.backlog.REPLY_SCHEMA, "binding": b["id"], "peer": "codex",
                            "query_sha256": item["runner_args"]["query_sha256"], "holds": True,
                            "can_execute_in_place": True}).encode()

        def api(status):
            def call(path):
                self.assertIn("repos/o/r/", path)
                if "matching-refs" in path:
                    return [{"ref": "refs/heads/communication/codex-other", "object": {"sha": "2" * 40}},
                            {"ref": "refs/heads/communication/codex/x", "object": {"sha": "1" * 40}}]
                self.assertTrue(path.endswith("ref=" + "1" * 40))
                if status != 200:
                    raise urllib.error.HTTPError(path, status, "x", {}, None)
                return {"content": base64.b64encode(reply).decode()}
            return call

        with patch.object(M.backlog.subprocess, "run", side_effect=FileNotFoundError("gh")):
            run = lambda status: M.backlog.handle_peer_binding_readback(item, {"repository": "o/r", "api": api(status)})
            self.assertEqual(run(200)["cause"], "PEER_HOLDS_BINDING")
            self.assertEqual(run(404)["cause"], "NO_BOUND_REPLY_ON_CHANNEL")
            with self.assertRaises(urllib.error.HTTPError):   # quota is not "no answer"
                run(403)

    def test_projection_only_reads_and_names_the_executors_own_choice(self):
        item = {"id": "Z", "title": "t", "priority": 1, "status": "open", "authorization": "granted",
                "capability": "needs_megast", "gate": "none", "blocked_by": [], "runner_handler": "node_readback"}
        state = {"schema": M.SCHEMA, "epoch": 3, "phase": "IDLE", "failures": 0, "receipts": {}}
        before = json.dumps(state)
        seen = M.projection([item], state, "c" * 40, "a" * 40, self.NOW, nodes=self.nodes(), bindings=[])
        self.assertEqual(seen["ready"], [i["id"] for i in M.ready_items([item], {}, self.NOW, nodes=self.nodes())])
        self.assertEqual(seen["next_step"]["item_digest"], M.backlog.item_digest(item))
        self.assertFalse(seen["authority"] or seen["scheduler"] or seen["grants_execution"])
        self.assertEqual(json.dumps(state), before)
        self.assertIsNone(M.projection([], None, None, "a" * 40, self.NOW, nodes=[], bindings=[])["next_step"])

    def view_item(self, name, **more):
        return {"id": name, "title": name, "priority": 1, "status": "open", "authorization": "granted",
                "capability": "needs_megast", "gate": "none", "blocked_by": [], "runner_handler": "node_readback", **more}

    def test_projection_places_every_open_item_once_and_names_what_it_waits_for(self):
        items = [self.view_item(f"A{n:02}") for n in range(12)]                       # more than one run takes
        items += [self.view_item("W"), self.view_item("C", activation="clock"),
                  self.view_item("B", gate="human_production"), self.view_item("D", status="done")]
        receipt = {"item_digest": M.backlog.item_digest(items[12]), "state": "ATTEMPTED", "attempts": 2,
                   "observed_at": M.iso(self.NOW), "cause": "X", "run_id": 1}
        state = {"schema": M.SCHEMA, "epoch": 3, "phase": "IDLE", "failures": 0, "receipts": {"W": receipt}}
        seen = M.projection(items, state, "c" * 40, "a" * 40, self.NOW, nodes=self.nodes(), bindings=[])
        waiting = {w["id"]: w for w in seen["waiting"]}
        self.assertEqual((waiting["W"]["not_before"], waiting["W"]["waits_for"]), (None, "CHANGED_PREMISE"))
        self.assertEqual((waiting["C"]["clock_only"], waiting["C"]["not_before"]), (True, None))
        placed = seen["ready"] + list(waiting) + [o["id"] for o in seen["open"]["obligations"]]
        self.assertEqual(sorted(placed), sorted(it["id"] for it in items if it["status"] == "open"))
        self.assertEqual(len(M.ready_items(items, {}, self.NOW, nodes=self.nodes())), M.backlog.MAX_ITEMS_PER_RUN)

    def test_acceptance_is_never_met_by_missing_evidence_and_liveness_names_the_stall(self):
        # Owner, 29 December 2026: open work, nothing executable and no proven need for a human is a case
        # for the liveness of the system; the view shows it and decides nothing.
        ack = lambda state: {"state": state, "responsibility_protocol": {
            "protocol_hash": "sha256:" + "1" * 64, "input_hash": "sha256:" + "2" * 64, "evidence_refs": ["sha256:" + "3" * 64, 7]}}
        done = self.view_item("D", status="done")
        asked = self.view_item("Q:binding:silent-node")
        blocked = self.view_item("B", gate="human_production")
        receipts = {"D": {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": "D",
                          "item_digest": M.backlog.item_digest(done), "state": "DONE", "attempts": 1, "epoch": 5,
                          "observed_at": M.iso(self.NOW), "cause": "X", "run_id": 1, "main_head": "m" * 40,
                          "mechanism": "sha256:" + "4" * 64, "effect_ack": ack("EFFECT_ACK_DONE")},
                    "Q:binding:silent-node": {"item_digest": M.backlog.item_digest(asked), "state": "ATTEMPTED", "attempts": 9,
                                              "observed_at": M.iso(self.NOW), "cause": "NO_BOUND_REPLY_ON_CHANNEL", "run_id": 2}}
        state = {"schema": M.SCHEMA, "epoch": 6, "phase": "IDLE", "failures": 0, "receipts": receipts}
        before = json.dumps(state)
        seen = M.projection([done, asked, blocked], state, "c" * 40, "a" * 40, self.NOW, nodes=self.nodes(), bindings=[])
        self.assertEqual(json.dumps(state), before)
        live = seen["liveness"]
        self.assertEqual(live["state"], "OPEN_NOTHING_EXECUTABLE_NO_HUMAN_NEED_PROVEN")
        self.assertTrue(live["unresolved_liveness_case"] and live["continuation_required"])
        self.assertEqual((live["executable"], live["proven_human_interventions"]), (0, 0))
        self.assertEqual(live["asked_nodes_without_any_answer"], {"silent-node": {"questions": 1, "attempts": 9}})
        accepted = seen["acceptance"]
        self.assertFalse(accepted["done"])
        self.assertEqual(set(accepted["conditions"]), set(M.ACCEPTANCE))
        self.assertTrue(all(c["state"] == "NOT_VERIFIED" for c in accepted["conditions"].values()))
        self.assertEqual(seen["receipts"]["D"]["evidence"], {
            "item_digest": M.backlog.item_digest(done), "main_head": "m" * 40, "mechanism": "sha256:" + "4" * 64, "epoch": 5,
            "eap_state": "EFFECT_ACK_DONE", "eap_protocol_hash": "sha256:" + "1" * 64,
            "eap_input_hash": "sha256:" + "2" * 64, "eap_evidence_refs": ["sha256:" + "3" * 64], "eap_evidence_refs_total": 1})
        many = {**receipts["D"], "effect_ack": {"state": "EFFECT_ACK_DONE", "responsibility_protocol": {
            "evidence_refs": [f"sha256:{i:064x}" for i in range(20)]}}}
        cut = M.projection([done], {**state, "receipts": {"D": many}}, "c" * 40, "a" * 40, self.NOW, nodes=self.nodes(),
                           bindings=[])["receipts"]["D"]["evidence"]
        self.assertEqual((len(cut["eap_evidence_refs"]), cut["eap_evidence_refs_total"]), (16, 20), "a cut list says so")
        self.assertEqual(live["requests_without_reply_by_cause"], {"NO_BOUND_REPLY_ON_CHANNEL": 1})
        # A node that answered one question is not "without any answer"; its open question is still counted.
        other, gate = self.view_item("Q:other:silent-node"), self.view_item("G")
        mixed = {**receipts,
                 "Q:other:silent-node": {"item_digest": M.backlog.item_digest(other), "state": "DONE", "attempts": 1,
                                         "observed_at": M.iso(self.NOW), "cause": "PEER_HOLDS_BINDING", "run_id": 3},
                 "G": {"item_digest": M.backlog.item_digest(gate), "state": "ATTEMPTED", "attempts": 2,
                       "observed_at": M.iso(self.NOW), "cause": "HOLDER_ACTIVE_NO_BOUND_REPLY", "run_id": 4}}
        told = M.projection([done, asked, other, gate, blocked], {**state, "receipts": mixed}, "c" * 40, "a" * 40, self.NOW,
                            nodes=self.nodes(), bindings=[])["liveness"]
        self.assertEqual(told["asked_nodes_without_any_answer"], {})
        self.assertEqual(told["requests_without_reply_by_cause"], {"HOLDER_ACTIVE_NO_BOUND_REPLY": 1, "NO_BOUND_REPLY_ON_CHANNEL": 1})
        self.assertIsNone(seen["receipts"]["Q:binding:silent-node"]["evidence"]["eap_state"])
        self.assertEqual((seen["control"]["admission"], seen["control"]["lease"]), ("COMPARE_AND_SWAP_ON_CONTROL_COMMIT", None))

        # Everything done and every effect bound: the two conditions this view can carry become VERIFIED,
        # and the predicate as a whole still does not, because three have no evidence source here.
        # The receipt is one as `manage` stores it: the engine's own protocol for this obligation and evidence.
        proof = {"verified": True, "origin": True, "context": True, "decision": True, "effect": {"same": True}}
        handoff = {"item_id": "D", "item_digest": M.backlog.item_digest(done), "state": "DONE", "cause": "X", "decision": {}, "findings": {}}
        real = {**receipts["D"], "evidence": proof, "effect_ack": M.effect_protocol(handoff, proof, "megast:owner/repository:5")}
        self.assertTrue(M.stored_completion(real))
        full = M.projection([done], {**state, "receipts": {"D": real}}, "c" * 40, "a" * 40, self.NOW,
                            nodes=self.nodes(), bindings=[])
        verified = {name for name, c in full["acceptance"]["conditions"].items() if c["state"] == "VERIFIED"}
        self.assertEqual(verified, {"EAP_VERIFIED", "ALL_OBLIGATIONS_FULFILLED"})
        self.assertFalse(full["acceptance"]["done"])
        self.assertEqual((full["liveness"]["state"], full["liveness"]["unresolved_liveness_case"]), ("NOTHING_OPEN", False))
        # Done in the backlog is not proven (two independent reviews of pull request 1061, 29 December 2026). No
        # condition is verified by an entry of an author, by a receipt for an earlier wording, or by one that is
        # no receipt of the executor; and none by a receipt that only says EFFECT_ACK_DONE.
        proven = lambda receipt: {name for name, c in M.projection(
            [done], {**state, "receipts": {"D": receipt} if receipt else {}}, "c" * 40, "a" * 40, self.NOW, nodes=self.nodes(),
            bindings=[])["acceptance"]["conditions"].items() if c["state"] == "VERIFIED"}
        self.assertEqual(proven(real), {"EAP_VERIFIED", "ALL_OBLIGATIONS_FULFILLED"})
        self.assertEqual(proven(None), set(), "entered as done by an author, no receipt")
        self.assertEqual(proven({**real, "item_digest": "0" * 64}), set(), "the receipt is for an earlier wording")
        self.assertEqual(proven({k: v for k, v in real.items() if k != "schema"}), set(), "not a receipt of the executor")
        fulfilled_only = {"ALL_OBLIGATIONS_FULFILLED"}
        protocol = real["effect_ack"]["responsibility_protocol"]
        other = M.effect_protocol({**handoff, "item_id": "E"}, proof, "megast:owner/repository:5")
        earlier = M.effect_protocol(handoff, proof, "megast:owner/repository:4")
        unverified = M.effect_protocol(handoff, {**proof, "verified": False}, "megast:owner/repository:5")
        for why, receipt in {
                "the fitting digest and the word EFFECT_ACK_DONE, no protocol": {**real, "effect_ack": {"state": "EFFECT_ACK_DONE", "ordinary_release": True}},
                "no effect record": {**real, "effect_ack": None},
                "a protocol changed after it was sealed": {**real, "effect_ack": {**real["effect_ack"], "responsibility_protocol": {**protocol, "input_id": protocol["input_id"] + "x"}}},
                "a protocol of another obligation": {**real, "effect_ack": other},
                "a protocol of another epoch": {**real, "effect_ack": earlier},
                "evidence changed after the protocol named it": {**real, "evidence": {**proof, "effect": {"same": True, "extra": 1}}},
                "evidence that does not say verified": {**real, "evidence": {**proof, "verified": False}},
                "a protocol that says CONTINUE under a receipt that says DONE": {**real, "effect_ack": {**unverified, "state": "EFFECT_ACK_DONE", "ordinary_release": True}},
                "no ordinary release": {**real, "effect_ack": {**real["effect_ack"], "ordinary_release": False}},
                "no evidence": {k: v for k, v in real.items() if k != "evidence"}}.items():
            with self.subTest(why=why):
                self.assertFalse(M.stored_completion(receipt))
                self.assertEqual(proven(receipt), fulfilled_only)
        self.assertFalse(M.stored_completion({**real, "state": "ATTEMPTED"}))
        entered = M.projection([done], {**state, "receipts": {}}, "c" * 40, "a" * 40, self.NOW, nodes=self.nodes(), bindings=[])
        self.assertEqual(entered["fulfilled"]["by_commit"], 1)
        self.assertIn("1 of 1 done; 1 of them entered as done without a receipt",
                      entered["acceptance"]["conditions"]["ALL_OBLIGATIONS_FULFILLED"]["basis"])
        empty = M.projection([], None, None, "a" * 40, self.NOW, nodes=[], bindings=[])
        self.assertFalse(empty["acceptance"]["done"])
        self.assertEqual(empty["acceptance"]["conditions"]["ALL_OBLIGATIONS_FULFILLED"]["state"], "NOT_VERIFIED")

    def test_a_held_lease_is_shown_with_its_holder_and_end(self):
        item = self.view_item("Z")
        later = M.iso(self.NOW + dt.timedelta(minutes=5))
        state = {"schema": M.SCHEMA, "epoch": 7, "phase": "CLAIMED", "failures": 0, "receipts": {},
                 "lease_expires_at": later, "holder": {"run_id": 42, "run_attempt": 1}, "unit": {"id": "Z"}}
        seen = M.projection([item], state, "c" * 40, "a" * 40, self.NOW, nodes=self.nodes(), bindings=[])
        self.assertEqual(seen["control"]["lease"], {"holder_run_id": 42, "holder_run_attempt": 1, "expires_at": later, "unit": "Z"})
        self.assertEqual((seen["liveness"]["state"], seen["liveness"]["unresolved_liveness_case"]), ("EXECUTING", False))

    def test_page_for_humans_only_shows_the_projection(self):
        hostile = self.view_item("X", title="</script><script>alert(1)</script>")
        seen = M.projection([hostile], None, None, "a" * 40, self.NOW, nodes=self.nodes(), bindings=[])
        template = M.VIEW_PATH.read_text(encoding="utf-8")
        page = M.render_view(seen)
        self.assertEqual(page.count("</script>"), template.count("</script>"))        # data cannot leave its slot
        embedded = page.split('id="projection">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(embedded), json.loads(json.dumps(seen)))
        for forbidden in ("fetch(", "XMLHttpRequest", "innerHTML", "setInterval", "setTimeout", "localStorage",
                          "WebSocket", "EventSource", "<form", "<button", "src="):
            self.assertNotIn(forbidden, template)
        with self.assertRaises(M.Hold):
            M.render_view(seen, "no slot")

    def test_unauthorized_holder_never_counts(self):
        b = self.binding([{"node": "stranger", "state": "HOLDS", "channel": "communication/stranger"}])
        self.assertEqual(self.state(b)["system_wide"], "UNKNOWN_SYSTEM_WIDE")
        self.assertEqual(M.backlog.capability_queries({"nodes": self.nodes(), "bindings": [
            self.binding([{"node": "stranger", "state": "UNQUERIED", "channel": "communication/stranger"}])]}), [])

    def test_exhaustion_requires_nonempty_and_definite_holder_states(self):
        for holders in ([], [{"node": "codex", "state": "INDETERMINATE"}]):
            with self.subTest(holders=holders):
                st = self.state(self.binding(holders))
                self.assertEqual(st["system_wide"], "UNKNOWN_SYSTEM_WIDE")

    def test_declared_capability_requires_accounting_not_assumed_possession(self):
        candidate = {"id": "candidate", "authorized": True, "reachable": False,
                     "capabilities": ["needs_authenticated_provider_access"]}
        nodes = self.nodes() + [candidate]
        b = self.binding([{"node": "codex", "state": "NOT_HELD"}])
        st = M.binding_state(b, nodes, {})
        self.assertEqual(st["system_wide"], "UNKNOWN_SYSTEM_WIDE")
        self.assertEqual(st["unaccounted_relevant_nodes"], ["candidate"])
        self.assertEqual(st["executor"], [])
        self.assertEqual(st["queries"], [])
        b["holders"].append({"node": "candidate", "state": "NOT_HELD"})
        self.assertEqual(M.binding_state(b, nodes, {})["system_wide"],
                         "EXHAUSTED_SYSTEM_WIDE_VERIFIED")

    def obligation(self, **kw):
        it = {"id": "R3.4", "title": "t", "priority": 1, "status": "open", "authorization": "granted",
              "capability": "needs_authenticated_provider_access", "gate": "none", "blocked_by": []}
        it.update(kw)
        return it

    def test_recursion_resolves_through_peer_and_continues(self):
        b = self.binding([{"node": "github-actions-runner", "state": "NOT_HELD"},
                          {"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"},
                          {"node": "owner-device", "state": "UNQUERIED"}])
        device_route = {"id": "R3.3", "title": "t", "priority": 2, "status": "open", "authorization": "granted",
                        "capability": "needs_owner_device_session", "gate": "none", "blocked_by": [],
                        "establishes": "needs_authenticated_provider_access"}
        items = [self.obligation(), device_route]
        idle = M.classify_idle(items, {}, self.NOW, nodes=self.nodes(), bindings=[b])
        row = {o["id"]: o for o in idle["obligations"]}["R3.4"]
        self.assertEqual(row["carrier_class"], "INTRINSIC_RECOVERABLE")   # not the device route
        self.assertEqual(row["recovery_chain"], [])
        self.assertIn("Q:prov:codex", [p["id"] for p in idle["proposed_recovery"]])
        self.assertEqual(idle["state"], "OPEN_PREREQUISITE_RECOVERABLE")
        after = M.classify_idle(items, self.reply(b, "codex", True), self.NOW, nodes=self.nodes(), bindings=[b])
        row = {o["id"]: o for o in after["obligations"]}["R3.4"]
        self.assertEqual(row["carrier_class"], "INTRINSIC_EXECUTABLE")
        delegate = [p for p in after["proposed_recovery"] if p["id"].startswith("DELEGATE:")]
        self.assertEqual(delegate[0]["action"], "run the operation in place on codex")
        self.assertEqual(delegate[0]["for"], ["R3.4"])

    def test_human_needs_proof_and_verified_exhaustion(self):
        open_b = self.binding([{"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"}])
        item = self.obligation(human_required_proof="recorded")
        row = {o["id"]: o for o in M.classify_idle([item], {}, self.NOW, nodes=self.nodes(),
                                                     bindings=[open_b])["obligations"]}["R3.4"]
        self.assertNotEqual(row["carrier_class"], "HUMAN_INTERVENTION_REQUIRED")
        row = {o["id"]: o for o in M.classify_idle([item], self.reply(open_b, "codex", False), self.NOW,
                                                     nodes=self.nodes(), bindings=[open_b])["obligations"]}["R3.4"]
        self.assertEqual(row["carrier_class"], "HUMAN_INTERVENTION_REQUIRED")
        row = {o["id"]: o for o in M.classify_idle([self.obligation()], self.reply(open_b, "codex", False), self.NOW,
                                                     nodes=self.nodes(), bindings=[open_b])["obligations"]}["R3.4"]
        self.assertNotEqual(row["carrier_class"], "HUMAN_INTERVENTION_REQUIRED")   # exhaustion alone is not enough

    def test_synthesized_obligations_are_runner_work_and_deterministic(self, path=None):
        items = M.backlog.recovery_items()
        self.assertTrue(items)
        self.assertEqual(items, M.backlog.recovery_items())
        for it in items:
            self.assertTrue(M.backlog.runner_executable(it), it["id"])
            self.assertEqual(it["runner_handler"], "peer_binding_readback")
        ids = [it["id"] for it in M.all_items()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_published_queries_match_the_registry_and_ask_for_no_credential(self):
        self.assertEqual((M.ROOT / "state/autonomy/CAPABILITY_QUERIES_V1.json").read_text(encoding="utf-8"),
                         M.queries_document())
        for q in json.loads(M.queries_document())["queries"]:
            self.assertIn("credential values", q["forbidden"])
            self.assertNotIn("holds", q)

    def test_readback_counts_only_a_bound_reply(self):
        b = self.binding([{"node": "codex", "state": "UNQUERIED", "channel": "communication/codex"}])
        q = M.backlog.capability_query(b, b["holders"][0])
        item = {"id": q["id"], "runner_args": {"binding": "prov", "peer": "codex", "channel": "communication/codex",
                                                "query_sha256": q["query_sha256"]}}
        good = {"schema": M.backlog.REPLY_SCHEMA, "binding": "prov", "peer": "codex",
                "query_sha256": q["query_sha256"], "holds": True, "can_execute_in_place": True, "evidence": "x"}
        files = {"c1": json.dumps(dict(good, query_sha256="0" * 64)).encode(), "c2": json.dumps(good).encode()}
        ctx = {"peer_refs": lambda ch: [("refs/heads/communication/codex/a", "c1"), ("refs/heads/communication/codex/b", "c2")],
               "peer_file": lambda commit, path: files.get(commit)}
        out = M.backlog.handle_peer_binding_readback(item, ctx)
        self.assertEqual((out["state"], out["cause"], out["findings"]["commit"]), ("DONE", "PEER_HOLDS_BINDING", "c2"))
        none = M.backlog.handle_peer_binding_readback(item, {"peer_refs": lambda ch: [("r", "c1")],
                                                             "peer_file": lambda c, p: files["c1"]})
        self.assertEqual((none["state"], none["cause"]), ("ATTEMPTED", "NO_BOUND_REPLY_ON_CHANNEL"))


class HolderChannelRecovery(unittest.TestCase):
    """Owner 26.12.2026 14:21: NoReply^n does not imply HumanRequired; the absent reply is
    the subject of recovery. A holder that cannot write its branch channel answers on a
    declared comment channel bound to its exact identity."""
    CHANNEL = {"issue": 765, "user_id": 371222110, "app": "chatgpt-codex-connector"}

    def setUp(self):
        holder = {"node": "codex", "state": "UNQUERIED", "channel": "communication/codex",
                  "comment_channel": self.CHANNEL}
        self.binding = {"id": "prov", "establishes": "needs_authenticated_provider_access",
                        "operation": "read inventory", "holders": [holder]}
        self.item = M.backlog.recovery_item(self.binding, holder)
        self.args = self.item["runner_args"]

    def reply(self, **over):
        body = {"schema": M.backlog.REPLY_SCHEMA, "binding": "prov", "peer": "codex",
                "query_sha256": self.args["query_sha256"], "holds": False, "can_execute_in_place": False,
                "evidence": "SSO lives in the owner's original Firefox profile"}
        body.update(over)
        return "Antwort\n```json\n" + json.dumps(body) + "\n```\n"

    def comment(self, body, user_id=371222110, app="chatgpt-codex-connector", n=1):
        return {"id": n, "html_url": f"https://x/{n}", "body": body, "user": {"id": user_id},
                "performed_via_github_app": {"slug": app} if app else None,
                "created_at": "2026-12-26T14:00:00Z"}

    def read(self, comments):
        ctx = {"peer_refs": lambda ch: [], "peer_file": lambda c, p: None,
               "peer_comments": lambda issue: comments}
        return M.backlog.handle_peer_binding_readback(self.item, ctx)

    def test_query_names_the_comment_channel_and_changes_its_digest(self):
        plain = M.backlog.capability_query(self.binding, {"node": "codex", "channel": "communication/codex"})
        self.assertNotEqual(plain["query_sha256"], self.args["query_sha256"])
        self.assertEqual(self.args["comment_channel"], self.CHANNEL)

    def test_f17_repeated_silence_never_claims_a_human(self):
        for _ in range(10):
            out = self.read([])
            self.assertEqual(out["state"], "ATTEMPTED")
            self.assertIs(out["findings"]["human_required"], False)

    def test_f18_active_holder_without_answer_is_a_channel_finding(self):
        out = self.read([self.comment("unrelated report")])
        self.assertEqual(out["cause"], "HOLDER_ACTIVE_NO_BOUND_REPLY")
        self.assertEqual(out["findings"]["comment_channel"]["holder_comments"], 1)

    def test_f20_a_late_bound_answer_is_taken_automatically(self):
        out = self.read([self.comment("first"), self.comment(self.reply(), n=2)])
        self.assertEqual((out["state"], out["cause"], out["findings"]["comment_id"]),
                         ("DONE", "PEER_DOES_NOT_HOLD_BINDING", 2))

    def test_f22_no_one_else_can_answer_for_the_holder(self):
        forged = [self.comment(self.reply(), user_id=1),                      # the Authority's own session
                  self.comment(self.reply(), app=None),                       # the right user, without the app
                  self.comment(self.reply(), app="other-app"),
                  self.comment(self.reply(query_sha256="0" * 64)),             # a stale question
                  self.comment(self.reply(peer="gemini"))]
        out = self.read(forged)
        self.assertEqual(out["state"], "ATTEMPTED")
        self.assertIs(out["findings"]["human_required"], False)

    def test_an_unreadable_comment_channel_is_not_an_absent_answer(self):
        def broken(issue):
            raise RuntimeError("HTTP 403 rate limit")
        with self.assertRaises(RuntimeError):
            M.backlog.handle_peer_binding_readback(self.item, {"peer_refs": lambda ch: [],
                                                               "peer_comments": broken})

    def test_registry_declares_the_channel_for_every_codex_holder(self):
        registry = json.loads(M.backlog.REGISTRY_PATH.read_text(encoding="utf-8"))
        holders = [h for b in registry["bindings"] for h in b["holders"] if h["node"] == "codex"]
        self.assertTrue(holders)
        # questions keep the channel their digests were bound to; an order names the app's number as well
        self.assertTrue(all(h.get("comment_channel") in (self.CHANNEL, {**self.CHANNEL, "app_id": 1144995}) for h in holders))
        self.assertEqual(M.queries_document(), M.QUERIES_PATH.read_text(encoding="utf-8"))


class SiteRouteBranch(unittest.TestCase):
    """Owner 26.12.2026 01:27: the site route extends the recovery graph; it does not
    replace re-attaching the original VPS, and DNS mutation stays gated."""
    NOW = dt.datetime(2026, 12, 26, 1, 30, tzinfo=dt.timezone.utc)
    HOST = "raumzeitterminal.de"
    EDGE = ["162.159.143.30", "172.66.3.26"]

    def run_handler(self, current, valid):
        item = {"id": "S2", "runner_args": {"host": self.HOST, "expected_edge_ipv4": self.EDGE}}
        def probe(address, host):
            return ({"address": address, "tls": {"valid_for_host": True}} if address in valid
                    else {"address": address, "tls_error": "SSLError: tlsv1 alert internal error"})
        ctx = {"dig": lambda name, rtype: current if rtype == "A" else [], "sni_probe": probe}
        return M.backlog.handle_tls_fault_localization(item, ctx)

    def test_fault_domain_is_localized_not_assumed(self):
        out = self.run_handler(["217.160.0.52"], set(self.EDGE))
        self.assertEqual(out["cause"], "FAULT_AT_CURRENT_DNS_TARGETS_EXPECTED_EDGE_SERVES_VALID_TLS")
        self.assertEqual([p["address"] for p in out["findings"]["probes"]], ["162.159.143.30", "172.66.3.26", "217.160.0.52"])
        self.assertEqual(self.run_handler(["217.160.0.52"], set())["cause"], "FAULT_AT_CURRENT_TARGETS_AND_EXPECTED_EDGE")
        self.assertEqual(self.run_handler(self.EDGE, set(self.EDGE))["cause"], "CURRENT_TARGETS_SERVE_VALID_TLS")
        self.assertEqual(self.run_handler(["217.160.0.52"], {"162.159.143.30"})["state"], "ATTEMPTED")

    def test_real_backlog_places_the_site_branch(self):
        items = M.all_items()
        o1 = next(i for i in items if i["id"] == "O1")
        done = {"O1": {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": "O1", "state": "DONE",
                       "item_digest": M.backlog.item_digest(o1), "attempts": 1, "observed_at": "2026-12-24T12:00:00Z"}}
        self.assertIn("S2", [r["id"] for r in M.ready_items(items, done, self.NOW)] + [
            r["id"] for r in M.ready_items([i for i in items if i["id"] == "S2"], {}, self.NOW)])
        idle = M.classify_idle(items, done, self.NOW)
        rows = {o["id"]: o for o in idle["obligations"]}
        self.assertNotIn("S1", rows)       # runner work now: the request is published, its bound result is read
        self.assertIn("S1", [r["id"] for r in M.ready_items(items, done, self.NOW, limit=None)])
        self.assertEqual(rows["S3"]["missing"], "blocked_by:S1,S3.1,V1")       # a report alone proves no connection
        self.assertEqual(rows["S5"]["carrier_class"], "POLICY_GATE")          # no DNS mutation admitted
        self.assertIn("Q:ionos-dns-api-key:codex", [p["id"] for p in idle["proposed_recovery"]])
        self.assertIn("R3.4", rows)                                            # the VPS obligation remains




class ExternalChangeWake(unittest.TestCase):
    """26.12.2026: REL1 was read 07:41:29, the Owner published the release 07:45:50, and the
    back-off of the second attempt held the readback until 09:41:29 although nothing was missing."""

    NOW = dt.datetime(2026, 12, 26, 8, 50, tzinfo=dt.timezone.utc)
    TAG = "v2026.12.26-repository-source-1.0.0"

    def rel1(self):
        items = M.backlog.selector.load(str(Path(__file__).resolve().parents[1] / "docs/QIKVRT_BACKLOG.json"))
        return next(i for i in items if i["id"] == "REL1")

    def receipt(self, it, **findings):
        return {"REL1": {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": "REL1", "state": "ATTEMPTED",
                         "cause": "RELEASE_NOT_PUBLISHED", "item_digest": M.backlog.item_digest(it),
                         "attempts": 8, "observed_at": "2026-12-26T07:41:29Z",
                         "findings": {"tag": self.TAG, "published": False, **findings}}}

    class Api:
        def __init__(self, release=None, fail=None):
            self.release, self.fail, self.paths = release, fail, []

        def call(self, method, path, body=None):
            self.paths.append((method, path))
            if self.fail:
                raise self.fail
            if self.release is None:
                raise RuntimeError(f"REST GET {path}: HTTP 404; no automatic retry")
            return self.release

    def test_a_published_release_ends_the_backoff(self):
        it = self.rel1()
        receipts = self.receipt(it)
        self.assertNotIn("REL1", [r["id"] for r in M.ready_items([it], receipts, self.NOW)])   # back-off alone
        api = self.Api({"id": 498167766, "draft": False})
        wake = M.woken(api, [it], receipts, self.NOW)
        self.assertEqual(wake, {"REL1"})
        self.assertEqual(api.paths, [("GET", f"releases/tags/{self.TAG}")])                 # one read, no write
        self.assertIn("REL1", [r["id"] for r in M.ready_items([it], receipts, self.NOW, woken=wake)])

    def test_no_change_keeps_the_backoff(self):
        it = self.rel1()
        receipts = self.receipt(it)
        for api in (self.Api(None), self.Api({"id": 1, "draft": True}),
                    self.Api(fail=RuntimeError("REST GET x: HTTP 403; quota")), self.Api(fail=M.Hold("GITHUB_UNAVAILABLE"))):
            self.assertEqual(M.woken(api, [it], receipts, self.NOW), set())

    def test_no_probe_for_done_changed_or_already_due_items(self):
        it = self.rel1()
        api = self.Api({"id": 1, "draft": False})
        done = self.receipt(it); done["REL1"]["state"] = "DONE"
        stale = self.receipt(it); stale["REL1"]["item_digest"] = "0" * 64
        seen_published = self.receipt(it, published=True)
        blind = self.receipt(it); blind["REL1"]["observed"] = False                          # due anyway
        for receipts in (done, stale, seen_published, blind):
            self.assertEqual(M.woken(api, [it], receipts, self.NOW), set())
        self.assertEqual(api.paths, [])
        other = item("E1")
        self.assertEqual(M.woken(api, [other], {"E1": dict(self.receipt(it)["REL1"], item_id="E1",
                                                            item_digest=M.backlog.item_digest(other))}, self.NOW), set())

    def test_a_corrected_description_ends_the_backoff(self):
        items = M.backlog.selector.load(str(M.ROOT / "docs/QIKVRT_BACKLOG.json"))
        it = next(i for i in items if i["id"] == "REL3")
        receipt = dict(self.receipt(it, published=True)["REL1"], item_id="REL3", cause="RELEASE_DESCRIPTION_MISMATCH")
        for body, wake in (("see " + it["runner_args"]["description_names"], {"REL3"}), ("chat", set()), (None, set())):
            self.assertEqual(M.woken(self.Api({"draft": False, "body": body}), [it], {"REL3": receipt}, self.NOW), wake)

    def test_the_wake_never_bypasses_done(self):
        self.assertFalse(M.due({"item_digest": "d", "state": "DONE"}, "d", woken=True, mechanism="another"))

    def test_the_release_event_wakes_the_executor(self):
        wf = (Path(__file__).resolve().parents[1] / ".github/workflows/qikvrt_backlog_executor.yml").read_text()
        self.assertIn("  release:\n    types: [published, edited]\n", wf)


class PeerAnswerWake(unittest.TestCase):
    """27.12.2026: five bound replies arrived at 01:36:25Z; the back-off held their readback until 07:56:45Z."""

    NOW = dt.datetime(2026, 12, 27, 2, 0, tzinfo=dt.timezone.utc)

    def question(self, **more):
        args = {"binding": "b", "peer": "codex", "channel": "communication/codex", "query_sha256": "q1",
                "comment_channel": {"issue": 765, "user_id": 7, "app": "peer-app"}, **more}
        return item("Q:b:codex", runner_handler="peer_binding_readback", runner_args=args)

    def receipts(self, it):
        return {it["id"]: {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": it["id"], "state": "ATTEMPTED",
                           "cause": "HOLDER_ACTIVE_NO_BOUND_REPLY", "item_digest": M.backlog.item_digest(it),
                           "attempts": 10, "observed_at": "2026-12-26T23:24:45Z", "findings": {}}}

    def comment(self, user=7, app="peer-app", **reply):
        body = {"schema": M.backlog.REPLY_SCHEMA, "binding": "b", "peer": "codex", "query_sha256": "q1",
                "holds": False, "can_execute_in_place": False, **reply}
        return {"id": 1, "user": {"id": user}, "performed_via_github_app": {"slug": app},
                "updated_at": "2026-12-27T01:36:25Z", "body": "```json\n" + json.dumps(body) + "\n```"}

    class Api:
        def __init__(self, comments=(), commit="2026-11-01T00:00:00Z", fail=False):
            self.comments, self.commit, self.fail, self.paths = list(comments), commit, fail, []

        def call(self, method, path, body=None):
            self.paths.append(path)
            if self.fail:
                raise RuntimeError(f"REST {method} {path}: 403; no automatic retry")
            if path.startswith("issues/"):
                return self.comments
            if path.startswith("git/matching-refs/"):
                return [{"ref": "refs/heads/communication/codex/x", "object": {"sha": "c"}},
                        {"ref": "refs/heads/communication/codex-other", "object": {"sha": "foreign"}}]
            assert path == "git/commits/c", path
            return {"committer": {"date": self.commit}}

    def test_a_bound_reply_ends_the_backoff(self):
        it = self.question(); receipts = self.receipts(it)
        self.assertEqual(M.ready_items([it], receipts, self.NOW), [])
        api = self.Api([self.comment()])
        wake = M.woken(api, [it], receipts, self.NOW)
        self.assertEqual(wake, {it["id"]})
        self.assertEqual(api.paths, ["issues/765/comments?since=2026-12-26T23:09:45Z&per_page=100"])
        self.assertEqual([r["id"] for r in M.ready_items([it], receipts, self.NOW, woken=wake)], [it["id"]])

    def test_a_foreign_or_unbound_reply_keeps_it(self):
        it = self.question()
        for wrong in ({"user": 8}, {"app": "other"}, {"query_sha256": "q2"}, {"binding": "c"}, {"holds": "no"}):
            self.assertEqual(M.woken(self.Api([self.comment(**wrong)]), [it], self.receipts(it), self.NOW), set(), wrong)

    def test_a_new_commit_on_the_peers_branch_channel_ends_it(self):
        it = self.question()
        self.assertEqual(M.woken(self.Api(commit="2026-12-27T01:00:00Z"), [it], self.receipts(it), self.NOW), {it["id"]})
        self.assertEqual(M.woken(self.Api(commit="2099-01-01T00:00:00Z"), [it], self.receipts(it), self.NOW), set())

    def test_many_questions_share_their_reads_and_a_refusal_is_not_repeated(self):
        items = [self.question(binding=name) for name in "abcde"]
        for n, it in enumerate(items):
            it["id"] = f"Q:{n}"
        receipts = {k: v for it in items for k, v in self.receipts(it).items()}
        for api, reads in ((self.Api(), 3), (self.Api(fail=True), 1)):
            self.assertEqual(M.woken(api, items, receipts, self.NOW), set())
            self.assertEqual(len(api.paths), reads)

    def test_the_reply_event_wakes_only_for_the_declared_channel(self):
        wf = (M.ROOT / ".github/workflows/qikvrt_backlog_executor.yml").read_text()
        channels = {json.dumps(h["comment_channel"], sort_keys=True) for b in
                    json.loads((M.ROOT / "state/autonomy/EXECUTION_CAPABILITIES_V1.json").read_text())["bindings"]
                    for h in b["holders"] if h.get("comment_channel")}
        accounts: dict[int, list[dict]] = {}
        for channel in map(json.loads, sorted(channels)):
            self.assertEqual(channel["issue"], 765)
            accounts.setdefault(channel["user_id"], []).append(channel)
        self.assertEqual(len(accounts), 2)      # every account needs its own condition in the workflow
        for user_id, declared in accounts.items():
            condition = f"github.event.comment.user.id == {user_id}"
            if all("app_id" in c for c in declared):   # a session of the Owner's account is told apart by the app GitHub records
                self.assertEqual(len({c["app_id"] for c in declared}), 1)
                condition += f" && github.event.comment.performed_via_github_app.id == {declared[0]['app_id']}"
            self.assertEqual(wf.count(condition), 2, declared)   # the job, and the queue that others must not occupy
        self.assertEqual(wf.count("(github.event.issue.number == 765 && ("), 2)
        self.assertIn("  issue_comment:\n    types: [created, edited]\n", wf)


class PeerOperation(unittest.TestCase):
    """27.12.2026: codex holds the site binding, but nothing asked it to run S1."""

    def setUp(self):
        self.items = M.backlog.selector.load(str(M.ROOT / "docs/QIKVRT_BACKLOG.json"))
        self.s1 = next(i for i in self.items if i["id"] == "S1")
        self.args = self.s1["runner_args"]

    def read(self, **change):
        reply = {"schema": M.backlog.REPLY_SCHEMA, "binding": self.args["binding"], "peer": "codex",
                 "query_sha256": self.args["query_sha256"], "holds": True, "can_execute_in_place": True,
                 "evidence": "e", "result": {f: [] for f in self.args["fields"]}, **change}
        channel = self.args["comment_channel"]
        comment = {"id": 5, "user": {"id": channel["user_id"]}, "performed_via_github_app": {"slug": channel["app"]},
                   "body": "```json\n" + json.dumps(reply) + "\n```"}
        return M.backlog.handle_peer_binding_readback(self.s1, {
            "repository": "o/r", "peer_refs": lambda _: [], "peer_comments": lambda _: [comment]})

    def test_the_published_request_and_the_awaited_digest_are_the_same(self):
        requests = M.backlog.operation_requests(self.items)
        self.assertEqual([r["id"] for r in requests], ["CL1", "GATE1", "GATE2", "GATE1.1", "GATE1.2", "GATE2.1", "G5.1", "WS1", "WS1.1", "WS1.2", "WS2.1", "R3.C", "S1", "S3.1"])
        for request in requests:
            item = next(i for i in self.items if i["id"] == request["id"])
            self.assertEqual(request["query_sha256"], item["runner_args"]["query_sha256"])
        self.assertEqual(json.loads(M.QUERIES_PATH.read_text())["operations"], requests)
        self.assertEqual(M.QUERIES_PATH.read_text(), M.queries_document())

    def test_only_a_complete_result_of_the_holder_counts(self):
        out = self.read()
        self.assertEqual((out["state"], out["cause"]), ("DONE", "PEER_REPORTED_RESULT"))
        self.assertEqual(set(out["findings"]["result"]), set(self.args["fields"]))
        short = {f: [] for f in self.args["fields"][1:]}
        for wrong in ({"result": None}, {"result": short}, {"holds": False}, {"can_execute_in_place": False},
                      {"query_sha256": "0" * 64}, {"result": {f: "x" * 4000 for f in self.args["fields"]}}):
            self.assertEqual(self.read(**wrong)["state"], "ATTEMPTED", wrong)

    def test_exact_checkpoint_reply_requires_values_not_just_fields(self):
        item = next(i for i in self.items if i["id"] == "R3.C")
        a = item["runner_args"]
        good = {"schema": B.REPLY_SCHEMA, "binding": a["binding"], "peer": a["peer"],
                "query_sha256": a["query_sha256"], "holds": True, "can_execute_in_place": True,
                "result": dict(a["expected_result"])}
        def read(reply, *, peer=371222110, tested=item):
            comment = {"id": 5, "user": {"id": peer}, "performed_via_github_app": {"slug": "chatgpt-codex-connector"},
                       "body": "```json\n" + json.dumps(reply) + "\n```"}
            return B.handle_peer_binding_readback(tested, {"repository": "o/r",
                "peer_refs": lambda _: [], "peer_comments": lambda _: [comment]})
        self.assertEqual(read(good)["state"], "DONE")
        for field in a["fields"]:
            with self.subTest(field=field):
                missing = dict(good["result"])
                del missing[field]
                self.assertEqual(read(dict(good, result=missing))["state"], "ATTEMPTED")
                self.assertEqual(read(dict(good, result=dict(good["result"], **{field: "wrong"})))["state"], "ATTEMPTED")
        for invalid in (dict(good, result=dict(good["result"], checkpoint_readback_verified=False)),
                        dict(good, result=dict(good["result"], checkpoint_readback_verified=1)),
                        dict(good, result=dict(good["result"], mismatches=False)),
                        dict(good, holds=False), dict(good, can_execute_in_place=False),
                        dict(good, query_sha256="0" * 64)):
            self.assertEqual(read(invalid)["state"], "ATTEMPTED")
        self.assertEqual(read(good, peer=123)["state"], "ATTEMPTED")
        # A delivery marker or malformed pin contract cannot replace the readback.
        for invalid in ({}, None, {"not_a_field": True}):
            modified = dict(item, runner_args=dict(a, expected_result=invalid, delivery={"workflow": "x"}))
            self.assertEqual(read(good, tested=modified)["state"], "ATTEMPTED")
            with self.assertRaises(ValueError):
                B.operation_requests([modified])
        # Changed expected evidence invalidates the question AND prior receipt.
        changed = dict(item, runner_args=dict(a, expected_result=dict(a["expected_result"], files_verified=254)))
        self.assertNotEqual(B.operation_requests([changed])[0]["query_sha256"], a["query_sha256"])
        self.assertNotEqual(B.item_digest(changed), B.item_digest(item))
        self.assertTrue(B.runner_executable(item))
        self.assertTrue(B.selector.is_actionable(item, B.selector._by_id(self.items)))

    def test_an_answer_of_one_executor_does_not_exhaust_the_original_session(self):
        # Owner 27.12.2026: codex answering no leaves the original Linux session as a holder.
        # Since that carrier now has its own channel (communication/original-linux-session),
        # the binding is RECOVERY_EXECUTABLE -- the obligation is delivered to it -- not an
        # UNKNOWN_SYSTEM_WIDE wait on an unaskable holder.
        nodes = M.load_nodes()
        for name in ("linux-host-mtls", "ionos-dns-api-key"):
            binding = next(b for b in M.load_bindings() if b["id"] == name)
            no = {f"Q:{name}:codex": {"state": "DONE", "item_digest": M.backlog.item_digest(
                M.backlog.recovery_item(binding, binding["holders"][1])), "findings": {"holds": False, "can_execute_in_place": False}}}
            state = M.binding_state(binding, nodes, no)
            self.assertEqual((state["system_wide"], state["unaskable"]), ("RECOVERY_EXECUTABLE", []))
            self.assertIn(f"Q:{name}:original-linux-user-session", state["queries"])



class ProgressInvariant(unittest.TestCase):
    """Owner 27.12.2026: a blocked obligation never holds the Mega ST -- through claim() itself."""

    def setUp(self):
        self.control = Memory()

    def state(self, receipts):
        self.control.ref = self.control.store({"schema": M.SCHEMA, "epoch": 70, "phase": "OPEN", "failures": 0,
                                               "receipts": receipts}, None)

    @staticmethod
    def attempted(it, at, attempts=1):
        return {"item_id": it["id"], "item_digest": B.item_digest(it), "state": "ATTEMPTED", "cause": "HOLD",
                "attempts": attempts, "observed_at": M.iso(at), "findings": {}, "mechanism": M.MECHANISM}

    def claim(self, items, now, changed=()):
        with patch.object(M, "woken", return_value=set(changed)):
            return M.claim(self.control, items, run_id=9, attempt=1, main_head=MAIN, now=now)

    def test_due_retries_above_the_limit_cannot_starve_an_untried_item(self):
        blocked = [item(f"A{i:02d}", priority=i) for i in range(B.MAX_ITEMS_PER_RUN + 3)]
        fresh = item("Z", priority=999)
        self.state({it["id"]: self.attempted(it, T0 - dt.timedelta(days=30)) for it in blocked})
        self.state({it["id"]: dict(self.attempted(it, T0), mechanism="another") for it in blocked})
        plan = self.claim(blocked + [fresh], T0)
        self.assertTrue(plan["work"])
        self.assertIn("Z", plan["items"])
        self.assertEqual(len(plan["items"]), B.MAX_ITEMS_PER_RUN)

    def test_retries_take_turns_across_windows(self):
        blocked = [item(f"A{i:02d}", priority=i) for i in range(B.MAX_ITEMS_PER_RUN + 3)]
        old = T0 - dt.timedelta(days=30)
        receipts = {it["id"]: self.attempted(it, old + dt.timedelta(minutes=i)) for i, it in enumerate(blocked)}
        # the low-priority ones waited longest: they come first now
        receipts["A12"]["observed_at"] = receipts["A11"]["observed_at"] = M.iso(old - dt.timedelta(days=1))
        self.state(receipts)
        plan = M.ready_items(blocked, receipts, T0, mechanism="another")
        plan = {"items": [it["id"] for it in plan]}
        self.assertIn("A12", plan["items"]); self.assertIn("A11", plan["items"])
        self.assertNotIn("A10", plan["items"])  # the most recently tried one waits for the next window

    def test_an_unchanged_premise_holds_its_obligation_and_never_counts_as_done(self):
        held = item("H")
        self.state({"H": self.attempted(held, T0)})
        plan = self.claim([held, item("W", priority=5)], T0)
        self.assertEqual(list(plan["items"]), ["W"])
        self.assertEqual(self.control.load(self.control.ref)["receipts"]["H"]["state"], "ATTEMPTED")

    def test_the_executor_loads_by_path_without_being_registered(self):
        # The selector's tests load this file by path, outside sys.modules. A @dataclass under
        # postponed annotations cannot be built there: 11 routing tests failed (#1015 review).
        import importlib.util
        spec = importlib.util.spec_from_file_location("megast_by_path", M.__file__)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        adapter = module.EFFECT_ADAPTERS["release_description"]
        self.assertEqual(adapter.readback_cause, "RELEASE_DESCRIPTION_PUBLICLY_VISIBLE")
        with self.assertRaises(AttributeError):
            adapter.apply = None    # an admitted adapter stays immutable

    def test_fresh_independent_work_does_not_wait_for_optional_external_wake_probe(self):
        blocked = item("A")
        self.state({"A": self.attempted(blocked, T0)})
        with patch.object(M, "woken", side_effect=AssertionError("independent work waited on external probe")):
            plan = M.claim(self.control, [blocked, item("B")], run_id=9, attempt=1, main_head=MAIN, now=T0)
        self.assertEqual(list(plan["items"]), ["B"])
        self.assertTrue(self.control.load(self.control.ref)["probes_owed"])     # but the event is not lost

    def test_a_woken_retry_goes_ahead_of_due_retries_at_the_same_digest(self):
        blocked = [item(f"A{i:02d}", priority=i) for i in range(B.MAX_ITEMS_PER_RUN + 1)]
        late = item("W", priority=999)
        old = T0 - dt.timedelta(days=30)
        self.state({it["id"]: self.attempted(it, old) for it in blocked + [late]})
        with patch.object(M, "woken", return_value={"W"}):
            plan = M.claim(self.control, blocked + [late], run_id=9, attempt=1, main_head=MAIN, now=T0)
        self.assertIn("W", plan["items"])

    def test_dependents_of_a_blocked_item_stay_blocked_in_the_claim(self):
        a, c = item("A"), item("C", priority=0, blocked_by=["A"])
        self.state({"A": self.attempted(a, T0 - dt.timedelta(days=30))})
        plan = self.claim([a, c], T0, {"A"})
        self.assertEqual(list(plan["items"]), ["A"])

    def test_the_lease_still_admits_one_owner(self):
        self.state({})
        self.claim([item("A")], T0)
        self.assertEqual(self.claim([item("B")], T0)["reason"], "ACTIVE_LEASE")


class PublishedProjection(unittest.TestCase):
    """Audit 27.12.2026: the pages showed 33 obligations, the executor answered for 41."""

    NOW = dt.datetime(2026, 12, 27, 20, 0, tzinfo=dt.timezone.utc)

    def seen(self, receipts=None, now=None):
        state = {"epoch": 71, "phase": "OPEN", "receipts": receipts or {}}
        return M.projection(M.all_items(), state, "c" * 40, "m" * 40, now or self.NOW)

    def test_the_inventory_counts_the_derived_questions(self):
        items = M.all_items()
        question = next(i for i in items if i["id"].startswith("Q:"))
        receipt = {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": question["id"], "state": "ATTEMPTED", "cause": "C", "attempts": 1,
                   "item_digest": M.backlog.item_digest(question), "observed_at": M.iso(self.NOW), "findings": {}, "run_id": 1}
        count = self.seen({question["id"]: receipt})["inventory"]
        self.assertEqual((count["total"], count["attempted"]), (len(items), 1))
        self.assertEqual(count["derived"], sum(i["id"].startswith("Q:") for i in items))
        self.assertGreater(count["derived"], 0)
        self.assertEqual(count["done"] + count["open"], count["total"])
        self.assertEqual(self.seen({question["id"]: dict(receipt, item_digest="old")})["inventory"]["attempted"], 0)

    def test_readings_and_commits_never_count_as_effects(self):
        items = M.all_items()
        question = next(i for i in items if i["id"].startswith("Q:"))
        reading = next(i for i in items if i.get("runner_handler") and i["status"] != "done" and not i["id"].startswith("Q:"))
        receipts = {i["id"]: {"schema": M.backlog.RECEIPT_SCHEMA, "item_id": i["id"], "state": "DONE", "attempts": 1,
                              "item_digest": M.backlog.item_digest(i), "observed_at": "2026-12-28T00:00:00Z"}
                    for i in (question, reading)}
        seen = self.seen(receipts)
        self.assertEqual({k: seen["fulfilled"][k] for k in ("executor_effects", "executor_questions", "executor_readings")},
                         {"executor_effects": 0, "executor_questions": 1, "executor_readings": 1})
        self.assertEqual(sum(seen["fulfilled"].values()), seen["inventory"]["done"])
        self.assertLessEqual(M.EFFECT_HANDLERS, set(M.backlog.HANDLERS))

    def test_it_is_written_once_per_change_and_only_to_its_own_ref(self):
        out = Memory()
        wait = {"work": False, "reason": "NOTHING_EXECUTABLE", "run_id": 1}
        first = M.publish(out, self.seen(), wait)
        self.assertEqual(first["result"], "PUBLISHED")
        self.assertEqual(out.load(out.ref)["decision"], wait)
        later = M.publish(out, self.seen(now=self.NOW + dt.timedelta(minutes=5)), {**wait, "run_id": 2})
        self.assertEqual(later, {"result": "UNCHANGED", "commit": first["commit"]})
        self.assertEqual(M.publish(out, self.seen(), {"work": True, "reason": "SELECTED", "run_id": 3})["result"], "PUBLISHED")
        self.assertEqual((M.ProjectionRef.ref, M.Control.ref), (M.PROJECTION_REF, M.CONTROL_REF))
        self.assertNotEqual(M.PROJECTION_REF, M.CONTROL_REF)

    def test_a_lost_race_is_no_failure_and_overwrites_nothing(self):
        out = Memory()
        out.race = "newer"
        self.assertEqual(M.publish(out, self.seen(), {"work": False, "reason": "R", "run_id": 1})["result"], "SUPERSEDED")
        self.assertEqual(out.ref, "newer")


if __name__ == "__main__":
    unittest.main()
