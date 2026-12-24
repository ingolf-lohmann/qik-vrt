#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Lifecycle of the virtual Mega ST executor against an in-memory Git ref store."""
import copy
import datetime as dt
import hashlib
import itertools
import json
import shutil
import tempfile
import unittest
from pathlib import Path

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
        self.race = None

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
        if self.ref == before:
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
        return {"control": plan["control"], "epoch": plan["epoch"], "image": {"digest": DIGEST},
                "results": {name: {"receipt": {"cause": "C", "decision": {}, "findings": {}}, "evidence": {},
                                   "effect_ack": {}, "state": state} for name in plan["items"]}}

    def test_claim_execute_release_makes_the_receipt_durable_and_then_rests(self):
        plan = self.claim()
        self.assertEqual((plan["work"], plan["epoch"], plan["images"]), (True, 1, IMAGES))
        done = M.release(self.control, plan, self.verification(plan), [item()], T0)
        self.assertEqual((done["done"], done["successor"], done["failures"]), (["E1"], False, 0))
        before = self.control.ref
        idle = self.claim(run=2)
        self.assertEqual((idle["work"], idle["reason"]), (False, "NOTHING_EXECUTABLE"))
        self.assertEqual(self.control.ref, before)  # an idle tick writes nothing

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

    def test_an_unverified_attempt_waits_longer_each_time_but_is_never_abandoned(self):
        now, gaps = T0, []
        for run in range(1, 12):
            plan = self.claim(run=run, now=now)
            self.assertTrue(plan["work"])
            M.release(self.control, plan, self.verification(plan, "ATTEMPTED"), [item()], now)
            receipt = M.read(self.control)[1]["receipts"]["E1"]
            gap = dt.timedelta(hours=1)
            while not M.due(receipt, receipt["item_digest"], now + gap):
                gap += dt.timedelta(hours=1)
            gaps.append(gap / dt.timedelta(hours=1))
            now += gap
        self.assertEqual(gaps, [1, 2, 4, 8, 16, 32, 64, 128, 168, 168, 168])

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

    def test_malformed_durable_state_fails_closed(self):
        self.control.ref = self.control.store({"schema": "x"}, None)
        with self.assertRaisesRegex(M.Hold, "CONTROL_STATE_INVALID"):
            self.claim()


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

    def test_a_reobserved_effect_is_done_and_a_general_done_is_never_claimed(self):
        control, plan, execution = self.executed()
        self.assertEqual(self.verdict(control, plan, execution), "DONE")
        self.assertIs(M.verify(control, plan, execution, M.ROOT, digest_of=lambda _: DIGEST)["general_effect_ack_done"], False)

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


class QuotaWait(unittest.TestCase):
    """QUOTA_WAIT is non-terminal: the execute evidence is persisted and verify
    resumes next cycle without re-executing (N_Execute stays 1)."""
    def setUp(self):
        self.control = Memory()

    def claim(self, run=1, now=T0):
        return {**M.claim(self.control, [item()], run_id=run, attempt=1, main_head=MAIN, now=now), "repository": "o/r"}

    def _results(self, plan, state):
        return {"control": plan["control"], "epoch": plan["epoch"], "image": {"digest": DIGEST},
                "results": {name: {"receipt": {"item_id": name, "item_digest": plan["items"][name], "inputs": [1] * 8,
                                               "decision": {"arch": "MC68000_FAMILY", "D0": 0, "D4": 1},
                                               "state": "DONE", "cause": "C", "findings": {}},
                                   "evidence": {}, "effect_ack": {}, "state": state} for name in plan["items"]}}

    def test_quota_is_non_terminal_persists_evidence_and_continues(self):
        plan = self.claim()
        out = M.release(self.control, plan, self._results(plan, "QUOTA_WAIT"), [item()], T0)
        self.assertEqual(out["quota_pending"], ["E1"])
        self.assertEqual(out["failures"], 0)          # a quota wait is not a failure
        self.assertTrue(out["successor"])             # work remains -> continue
        state = M.read(self.control)[1]
        self.assertIn("E1", state.get("pending", {}))
        self.assertNotIn("E1", state["receipts"])     # no receipt yet

    def test_next_claim_resumes_with_the_persisted_execute_receipt(self):
        plan = self.claim()
        M.release(self.control, plan, self._results(plan, "QUOTA_WAIT"), [item()], T0)
        resumed = self.claim(run=2)
        self.assertIn("E1", resumed.get("resume", {}))
        self.assertEqual(resumed["resume"]["E1"]["state"], "DONE")  # reused -> no re-execute

    def test_quota_then_success_completes_and_clears_pending(self):
        plan = self.claim()
        M.release(self.control, plan, self._results(plan, "QUOTA_WAIT"), [item()], T0)
        plan2 = self.claim(run=2)
        done = M.release(self.control, plan2, self._results(plan2, "DONE"), [item()], T0)
        self.assertEqual(done["done"], ["E1"])
        self.assertEqual(M.read(self.control)[1].get("pending", {}), {})


if __name__ == "__main__":
    unittest.main()
