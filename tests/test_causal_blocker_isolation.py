#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Liveness (Owner, 28.12.2026): Blocked(A), B independent of A, Ready(B) => B is executed.

A fails here in every way it can: a refusing server, a fault, a hang, a machine that dies under it, a
run that vanishes. B, and D that follows from B, must be fulfilled in each case; C, which depends on A,
must not run; and what only one lease may do stays with the one lease."""
import contextlib
import io
import json
import multiprocessing
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import qikvrt_megast_executor as M
from tests.test_qikvrt_megast_executor import DIGEST, MAIN, Memory

B = M.backlog
GOOD = {"state": "DONE", "cause": "OK", "findings": {"commit": "c", "tree": "t", "release_id": 1}}
OPEN = {"state": "ATTEMPTED", "cause": "HTTP_525", "findings": {}}


def item(name, handler="good", **more):
    return {**{"id": name, "title": name, "priority": 1, "status": "open", "authorization": "granted",
               "capability": "needs_megast", "gate": "none", "blocked_by": [], "runner_handler": handler}, **more}


def hang(*_):
    while True:
        try:
            time.sleep(60)
        except Exception:   # a handler that swallows everything it can
            pass


def die(*_):
    os._exit(9)     # no exception, no cleanup: what an OOM kill leaves


HANDLERS = {**B.HANDLERS, "good": lambda i, c: GOOD, "http525": lambda i, c: OPEN, "hang": hang, "die": die,
            "fault": lambda i, c: 1 / 0, "huge": lambda i, c: {**GOOD, "findings": {"x": "y" * 100_000}}}


class Chain(unittest.TestCase):
    """claim -> execute -> verify -> release with the real functions; only machine, registry and network are replaced."""

    def setUp(self):
        self.control, self.now, self.run_id, self.started = Memory(), M.now_utc().replace(microsecond=0), 0, []   # `inside` checks the lease by the clock
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        admitted = {"arch": "MC68000_FAMILY", "D0": 0, "D4": 1}
        for target, name, value in ((B, "HANDLERS", HANDLERS), (M, "machine_identity", lambda root: {"ok": True}),
                                    (M, "build", lambda source, output, compiler: Path(__file__)), (M, "decide", lambda c, i: admitted),
                                    (M, "ITEM_LIMIT", 0.3), (M, "all_items", lambda root=None: self.items)):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def docker(self, *arguments, timeout=None):
        if arguments[0] == "image":
            return json.dumps([M.IMAGE + "@" + DIGEST])
        if arguments[0] == "run":
            plan = json.loads((self.folder / "plan.json").read_bytes())
            self.started.append(list(plan["items"]))
            machine = multiprocessing.get_context("fork").Process(
                target=M.inside, args=(plan, M.ROOT, self.folder / "execution.json"))
            machine.start()
            machine.join()
            if machine.exitcode:
                raise M.Hold(f"DOCKER_FAILED: exit {machine.exitcode}")
        return ""

    def claim(self, clock=False):
        self.run_id += 1
        return {**M.claim(self.control, self.items, run_id=self.run_id, attempt=1, main_head=MAIN, now=self.now, clock=clock),
                "repository": "o/r"}

    def epoch(self, *, vanish=False):
        plan = self.claim()
        if not plan["work"]:
            return plan
        if vanish:      # the whole run is gone, with everything it held
            self.control.runs[self.run_id] = "completed"
            self.started.append(list(plan["items"]))
            return plan
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                execution = M.fitting(M.execute(plan, M.ROOT, self.folder, run=self.docker))
                verification = M.fitting(M.verify(self.control, plan, execution, M.ROOT, digest_of=lambda _: DIGEST))
            except M.Hold:
                verification = None
        return M.release(self.control, plan, verification, self.items, self.now)

    def receipts(self):
        return self.control.load(self.control.ref)["receipts"]

    def state(self, name):
        return self.receipts().get(name, {}).get("state")

    def family(self, handler):
        return [item("A", handler), item("B"), item("C", blocked_by=["A"]), item("D", blocked_by=["B"])]

    def test_whatever_happens_to_A_its_neighbour_is_fulfilled_and_what_follows_from_it_runs(self):
        for handler, cause in (("http525", "HTTP_525"), ("fault", "HANDLER_FAULT"), ("hang", "HANDLER_TIMEOUT"),
                               ("die", "EXECUTION_INTERRUPTED"), ("huge", "FINDINGS_TOO_LARGE")):
            with self.subTest(handler):
                self.control, self.started, self.items = Memory(), [], self.family(handler)
                for _ in range(8):          # no time passes
                    released = self.epoch()
                    if not released.get("successor"):
                        break
                self.assertEqual([self.state(k) for k in "ABCD"], ["ATTEMPTED", "DONE", None, "DONE"])
                self.assertEqual(self.receipts()["A"]["cause"], cause)
                blind = handler in ("fault", "hang", "die")     # nothing observed: again, but alone, last and bounded
                self.assertEqual([unit for unit in self.started[1:] if "A" in unit], [["A"]] * (2 if blind else 0))
                done = max(k for k, unit in enumerate(self.started) if "D" in unit)
                self.assertTrue(all(k > done for k, unit in enumerate(self.started) if unit == ["A"]))
                self.assertEqual(M.resting_phase(self.items, self.receipts()), "OPEN")  # nothing is declared done for it

    def test_a_result_finished_before_the_machine_died_survives_byte_for_byte_and_is_not_repeated(self):
        self.items = [item("B", priority=0), item("K", "die"), item("Z", priority=2)]
        released = self.epoch()
        receipt = self.receipts()["B"]
        self.assertEqual((receipt["state"], receipt["findings"], receipt["effect_ack"]["state"]),
                         ("DONE", GOOD["findings"], "EFFECT_ACK_DONE"))
        self.assertEqual((self.state("K"), self.state("Z"), released["successor"]), ("ATTEMPTED", None, True))
        self.epoch()
        self.assertEqual((self.started, self.state("Z")), ([["B", "K", "Z"], ["Z"]], "DONE"))
        self.assertEqual(self.receipts()["B"], receipt)

    def test_what_a_dead_machine_left_behind_is_never_done_without_the_second_look(self):
        self.items = [item("B", priority=0), item("K", "die")]
        with patch.object(B, "reobserve", lambda *_: {"same": False}):
            self.epoch()
        self.assertEqual(self.state("B"), "ATTEMPTED")

    def test_a_run_that_vanishes_again_and_again_costs_its_neighbours_a_bounded_number_of_epochs(self):
        self.items = [item("A", "die", priority=0), item("B"), item("E")]
        for _ in range(12):
            next_plan = M.claim(_copy(self.control), self.items, run_id=99, attempt=1, main_head=MAIN, now=self.now)
            self.epoch(vanish="A" in next_plan.get("items", {}))
            if self.state("B") == self.state("E") == "DONE":
                break
        self.assertEqual((self.state("B"), self.state("E")), ("DONE", "DONE"))
        self.assertLessEqual(len(self.started), 6)

    def test_a_unit_without_any_result_parts_and_only_the_culprit_stays_alone(self):
        self.items = [item("A", priority=0), item("B"), item("E")]
        judge = M.verify

        def broken(control, plan, *rest, **more):
            if "A" in plan["items"]:
                raise M.Hold("cannot be judged")
            return judge(control, plan, *rest, **more)
        successors = []
        with patch.object(M, "verify", broken):
            for _ in range(6):
                successors.append(self.epoch()["successor"])
                if not successors[-1]:
                    break
        self.assertEqual([self.state(k) for k in "ABE"], [None, "DONE", "DONE"])
        self.assertEqual(self.started, [["A", "B", "E"], ["A"], ["B"], ["E"], ["A"]])
        self.assertEqual(successors, [True, True, True, True, False])    # bounded: afterwards the next event
        self.assertEqual(self.control.load(self.control.ref)["unresolved"]["A"]["count"], 3)
        self.assertTrue(self.epoch()["done"])       # the cause is gone: the next event fulfils it
        self.assertEqual((self.state("A"), self.control.load(self.control.ref)["unresolved"]), ("DONE", {}))

    def test_one_that_cannot_be_judged_does_not_take_the_judgement_of_the_others(self):
        self.items = self.family("good")
        look = B.reobserve

        def reobserve(it, receipt, context):
            if it["id"] == "A":
                raise SystemError("broken judge") if self.kind == "fault" else TimeoutError() if self.kind == "slow" else KeyError("x")
            return look(it, receipt, context)
        for self.kind in ("fault", "slow", "key"):
            self.control = Memory()
            with patch.object(B, "reobserve", reobserve):
                self.epoch()
            self.assertEqual([self.state(k) for k in "AB"], [None, "DONE"])

    def test_results_too_large_together_are_split_not_lost(self):
        self.items = [item(f"I{k}") for k in range(6)]
        large = {**GOOD, "findings": {**GOOD["findings"], "x": "y" * 15_000}}
        with patch.dict(HANDLERS, good=lambda i, c: large):
            for _ in range(12):
                if not self.epoch().get("successor"):
                    break
        self.assertEqual({self.state(i["id"]) for i in self.items}, {"DONE"})
        raw = M.canonical(M.fitting({"results": {str(k): "z" * 20_000 for k in range(9)}}))
        self.assertLessEqual(len(raw) * 4 / 3, M.MAX_HANDOFF)

    def test_the_server_comes_back_and_its_chain_continues_by_itself(self):
        self.items = self.family("public_service_readback")
        self.items[0]["runner_args"] = {"hosts": ["h"], "manifest_sha256": "m", "source_head": "s"}
        up = {"status": 200, "body": {"schema": "qikvrt-self-host-terminal/v1", "state": "NATIVE_TEMDD_READY",
                                      "manifest_sha256": "m", "subject": {"head": "s"}}}
        with patch.object(B, "_public_json", lambda url, timeout=20: {"status": 525}):
            while self.epoch().get("successor"):
                pass
            self.assertEqual([self.state(k) for k in "ABCD"], ["ATTEMPTED", "DONE", None, "DONE"])
            self.assertEqual(self.epoch()["reason"], "NOTHING_EXECUTABLE")
        with patch.object(B, "_public_json", lambda url, timeout=20: up):       # same instant
            self.assertTrue(self.epoch()["successor"])
            self.epoch()
        self.assertEqual([self.state(k) for k in "ABCD"], ["DONE"] * 4)

    def test_the_shared_prerequisites_still_stop_everything(self):
        self.items = self.family("http525")
        with patch.object(M, "machine_identity", lambda root: {"ok": False}):   # no qualified machine
            self.epoch()
        self.assertEqual(self.receipts(), {})
        self.control = Memory()
        plan = self.claim()
        self.assertEqual(self.claim()["reason"], "ACTIVE_LEASE")                # one writer
        execution = M.execute(plan, M.ROOT, self.folder, run=self.docker)
        foreign = M.verify(self.control, plan, execution, M.ROOT, digest_of=lambda _: "sha256:" + "0" * 64)
        self.assertEqual({r["state"] for r in foreign["results"].values()}, {"ATTEMPTED"})  # another image proves nothing
        self.now += M.LEASE
        self.claim()
        for step in (lambda: M.verify(self.control, plan, execution, M.ROOT, digest_of=lambda _: DIGEST),
                     lambda: M.release(self.control, plan, None, self.items, self.now)):
            with self.assertRaisesRegex(M.Hold, "STALE_FENCING_EPOCH"):
                step()

    def test_a_hanging_container_is_killed_before_the_next_step(self):
        self.items, calls = [item("B")], []

        def run(*arguments, timeout=None):
            calls.append((arguments[0], timeout))
            if arguments[0] == "run":
                self.docker(*arguments)
                raise subprocess.TimeoutExpired("docker", timeout)
            return self.docker(*arguments)
        result = M.execute(self.claim(), M.ROOT, self.folder, run=run)
        self.assertEqual([c[0] for c in calls], ["pull", "image", "run", "kill"])
        self.assertEqual((calls[2][1], result["receipts"][0]["state"]), (M.CONTAINER_LIMIT, "DONE"))
        self.assertLess(M.UNIT_BUDGET + 120 + 30, M.CONTAINER_LIMIT)

    def test_peer_work_without_a_carrier_is_named_and_the_real_backlog_has_none(self):
        self.items = [item("P", None, capability="needs_site_provider_access")]
        view = {"state": "OPEN_WAITING", "proposed_recovery": [{"id": "DELEGATE:P:needs_site_provider_access"}]}
        with patch.object(M, "classify_idle", lambda *a, **k: view):
            self.assertEqual(self.epoch()["reason"], "PEER_OPERATION_WITHOUT_CARRIER")
        real = json.loads((M.ROOT / "docs/QIKVRT_BACKLOG.json").read_text())["items"]
        self.assertIn("V1", next(i for i in real if i["id"] == "S3")["blocked_by"])     # HTTP 525 is what S3 waits for


def _copy(control):
    twin = Memory()
    twin.__dict__.update({k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
                          for k, v in control.__dict__.items()})
    return twin


if __name__ == "__main__":
    unittest.main()
