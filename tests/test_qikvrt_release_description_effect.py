#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""REL2: one admitted effect, prepared, confirmed, made under the lease and read back publicly."""
import base64
import copy
import datetime as dt
import hashlib
import re
import unittest
from unittest.mock import patch

from tools import qikvrt_megast_effect_management as E
from tools import qikvrt_megast_executor as M
from tests.test_qikvrt_megast_executor import DIGEST, IMAGES, MAIN, Memory

B = M.backlog
T0 = dt.datetime(2026, 12, 28, 3, 0, tzinfo=dt.timezone.utc)
OLD, NOTES = "old text\r\nof the chat", b"# notes\n"


class GitHub(Memory):
    """The control ref of the lifecycle tests plus one release."""

    def __init__(self, args):
        super().__init__()
        self.args, self.patches, self.fail, self.also = args, [], None, {}
        self.release = {"id": 7, "tag_name": args["tag"], "target_commitish": args["commit"], "name": "n", "draft": False,
                        "prerelease": False, "published_at": "p", "assets": [], "body": OLD, "html_url": "https://github.com/x"}
        self.api = self     # apply_effect writes through control.api, without a retry

    def call(self, method, path, body=None):
        path = path.removeprefix("repos/o/r/")
        if method == "PATCH":
            self.patches.append((path, body))
            if self.fail != "refused":
                self.release.update(body, **self.also)
            if self.fail:
                raise RuntimeError("REST PATCH: AMBIGUOUS_TRANSPORT; no automatic retry")
            return copy.deepcopy(self.release)
        if path in (f"releases/tags/{self.args['tag']}", "releases/7", "releases/latest"):
            return copy.deepcopy(self.release)
        if path == f"git/ref/tags/{self.args['tag']}":
            return {"object": {"type": "commit", "sha": self.args["commit"]}}
        if path == f"git/commits/{self.args['commit']}":
            return {"tree": {"sha": self.args["tree"]}}
        if path == f"contents/{self.args['notes']}?ref={self.args['commit']}":
            return {"content": base64.b64encode(NOTES).decode()}
        return super().call(method, path, body)

    def page(self, url):    # the public page renders the stored description
        return re.sub(r"\((https://github.com)(\S+?)\)", r'<a href="\2">', self.release["body"])


class OneEffect(unittest.TestCase):
    def setUp(self):
        self.item = copy.deepcopy(next(i for i in M.all_items() if i["id"] == "REL2"))
        self.item["runner_args"].update(notes_blob=hashlib.sha1(b"blob %d\0" % len(NOTES) + NOTES).hexdigest(),
                                        replaces_sha256=B._text_sha256(OLD))
        self.hub, self.now, self.run = GitHub(self.item["runner_args"]), T0, 0
        self.ctx = {"repository": "o/r", "api": lambda p: self.hub.call("GET", p), "page": self.hub.page}
        patcher = patch.object(B, "_public_page", self.hub.page)
        patcher.start()
        self.addCleanup(patcher.stop)

    def verified(self, between=lambda: None):
        """claim, execute, verify of one epoch"""
        self.run += 1
        plan = dict(M.claim(self.hub, [self.item], run_id=self.run, attempt=1, main_head=MAIN, now=self.now), repository="o/r")
        self.assertTrue(plan["work"], plan)
        out = B.HANDLERS[self.item["runner_handler"]](self.item, self.ctx)
        receipt = {"item_id": "REL2", "item_digest": B.item_digest(self.item), **out, "observed_at": M.iso(self.now),
                   "decision": {"arch": "MC68000_FAMILY", "D0": 0, "D4": 1},
                   "inputs": M.admission_inputs(self.item, identity=True, lease=True, presented=plan["epoch"], current=plan["epoch"])}
        between()
        with patch.object(M, "all_items", lambda root=None: [self.item]):
            verification = M.verify(self.hub, plan, {"epoch": plan["epoch"], "receipts": [receipt],
                                                     "image": {"commit": IMAGES[0], "digest": DIGEST}},
                                    M.ROOT, digest_of=lambda _: DIGEST, context=self.ctx)
        return plan, verification

    def epoch(self, between=lambda: None, late=dt.timedelta(0)):
        plan, verification = self.verified(between)
        verification = M.apply_effect(self.hub, plan, verification, [self.item], self.now + late)
        released = M.release(self.hub, plan, verification, [self.item], self.now)
        return released, self.hub.load(self.hub.ref)["receipts"]["REL2"]

    def test_the_whole_chain_ends_in_a_publicly_verified_effect_without_a_push(self):
        released, receipt = self.epoch()
        self.assertEqual(self.hub.patches, [("releases/7", {"body": B.release_description(self.item["runner_args"], "o/r")})])
        self.assertEqual((receipt["state"], receipt["cause"], released["done"]), ("ATTEMPTED", M.EFFECT_APPLIED, []))
        self.assertTrue(released["successor"])      # the executor continues by itself, without a back-off
        self.assertEqual(receipt["applied"]["before_body"], OLD)
        self.assertEqual(M.fulfilled([self.item], {"REL2": receipt})["executor_effects"], 0)    # not before the readback
        released, receipt = self.epoch()
        self.assertEqual((receipt["state"], receipt["cause"]), ("DONE", "RELEASE_DESCRIPTION_PUBLICLY_VISIBLE"))
        self.assertEqual((released["done"], released["successor"], len(self.hub.patches)), (["REL2"], False, 1))
        self.assertTrue(E.fulfilled(receipt))
        self.assertEqual(M.fulfilled([self.item], {"REL2": receipt}),
                         {"executor_effects": 1, "executor_questions": 0, "executor_readings": 0, "by_commit": 0})

    def test_persistent_http_525_does_not_block_independent_effect_cycle_or_its_successor(self):
        # Existing handlers + actual claim/verify/apply/release/EMP code; injected provider 525,
        # not live deployment. A -> C is blocked; REL2 -> D must progress in two successor epochs.
        a = copy.deepcopy(next(i for i in M.all_items() if i["id"] == "V1"))
        a.update(activation="event", priority=0)
        d = copy.deepcopy(next(i for i in M.all_items() if i["id"] == "REL3"))
        d.update(id="D", blocked_by=["REL2"], priority=2)
        c = dict(d, id="C", blocked_by=[a["id"]])
        items = [a, self.item, c, d]
        self.ctx["public_json"] = lambda url: {"status": 525}
        patcher = patch.object(B, "_public_json", lambda *args: {"status": 525})
        patcher.start()
        self.addCleanup(patcher.stop)
        claims, states, history = [], [], []
        for epoch in range(1, 4):
            plan = dict(M.claim(self.hub, items, run_id=epoch, attempt=1,
                                main_head=MAIN, now=self.now), repository="o/r")
            claims.append(set(plan["items"]))
            history.append((plan["control"], self.hub.load(plan["control"])))
            receipts = []
            for name in plan["items"]:
                i = next(i for i in items if i["id"] == name)
                out = B.HANDLERS[i["runner_handler"]](i, self.ctx)
                receipts.append({"item_id": name, "item_digest": B.item_digest(i), **out,
                    "decision": {"arch": "MC68000_FAMILY", "D0": 0, "D4": 1},
                    "inputs": M.admission_inputs(i, identity=True, lease=True, presented=epoch, current=epoch)})
            with patch.object(M, "all_items", return_value=items):
                v = M.verify(self.hub, plan, {"epoch": epoch, "receipts": receipts,
                             "image": {"commit": IMAGES[0], "digest": DIGEST}}, M.ROOT,
                             digest_of=lambda _: DIGEST, context=self.ctx)
            v = M.apply_effect(self.hub, plan, v, items, self.now)
            result = M.release(self.hub, plan, v, items, self.now)
            states.append(self.hub.load(result["control"]))
            history.append((result["control"], states[-1]))
            if epoch < 3:
                self.assertTrue(result["successor"])
            self.now += dt.timedelta(days=30)  # time is no reason to repeat A
        self.assertEqual(claims, [{"V1", "REL2"}, {"REL2"}, {"D"}])
        final = states[-1]["receipts"]
        self.assertTrue(all(host["status"] == 525 for host in final["V1"]["findings"]["hosts"].values()))
        self.assertEqual(final["V1"]["state"], "ATTEMPTED")
        self.assertEqual(final["V1"]["attempts"], 1)
        self.assertNotIn("C", final)
        self.assertEqual(final["REL2"]["state"], "DONE")
        self.assertEqual(final["D"]["state"], "DONE")
        self.assertEqual(final["REL2"]["effect_ack"]["state"], "EFFECT_ACK_DONE")
        self.assertEqual(len(self.hub.patches), 1)
        # The event that led to D may have been about A: one successor asks, finds HTTP 525 again and ends.
        self.assertTrue(result["successor"])
        with patch.object(M, "_Once", side_effect=lambda control: control):
            self.assertFalse(M.claim(self.hub, items, run_id=4, attempt=1, main_head=MAIN, now=self.now)["work"])
        self.assertEqual(states[1]["discovery"]["causes"]["REL2"]["enabled"], ["D"])
        self.assertTrue(E.fulfilled(final["REL2"]))
        self.assertTrue(E.fulfilled(final["D"]))
        ledger = E.fold(E.empty(), history)
        self.assertEqual(ledger["violations"], [])
        self.assertEqual(ledger["obligations"][f"V1@{B.item_digest(a)}"]["state"], "OPEN")
        self.assertEqual(ledger["obligations"][f"REL2@{B.item_digest(self.item)}"]["fulfilled_epoch"], 2)
        self.assertEqual(ledger["obligations"][f"D@{B.item_digest(d)}"]["fulfilled_epoch"], 3)

    def test_ambiguous_post_write_readback_is_preserved_instead_of_losing_the_receipt(self):
        plan, v = self.verified()
        original = self.hub.call
        def fail_after_patch(method, path, body=None):
            if method == "GET" and path.endswith("releases/7") and self.hub.patches:
                raise RuntimeError("HTTP 525")
            return original(method, path, body)
        with patch.object(self.hub, "call", side_effect=fail_after_patch):
            out = M.apply_effect(self.hub, plan, v, [self.item], self.now)
        released = M.release(self.hub, plan, out, [self.item], self.now)
        r = self.hub.load(released["control"])["receipts"]["REL2"]
        self.assertEqual(r["cause"], "EFFECT_UNCONFIRMED")
        self.assertIn("HTTP 525", r["applied"]["readback_error"])
        self.assertFalse(r["applied"]["confirmed"])
        self.assertEqual(r["state"], "ATTEMPTED")
        # No blind write retry when the observed body proves the change already exists.
        self.now += dt.timedelta(days=1)
        self.assertEqual(self.epoch()[1]["state"], "DONE")
        self.assertEqual(len(self.hub.patches), 1)

    def test_corrupted_preparation_protocol_cannot_authorize_an_effect(self):
        plan, v = self.verified()
        v["results"]["REL2"]["effect_ack"]["responsibility_protocol"]["input_id"] = "wrong-subject"
        M.apply_effect(self.hub, plan, v, [self.item], self.now)
        self.assertEqual(self.hub.patches, [])

    def test_the_same_state_made_by_somebody_else_is_no_effect_of_the_executor(self):
        self.hub.release["body"] = B.release_description(self.item["runner_args"], "o/r")
        _, receipt = self.epoch()
        self.assertEqual((receipt["state"], self.hub.patches), ("DONE", []))
        self.assertEqual(M.fulfilled([self.item], {"REL2": receipt})["executor_effects"], 0)

    def test_nothing_is_overwritten_that_somebody_changed(self):
        edit = lambda: self.hub.release.update(body="by the Owner")
        for kwargs in ({"between": edit}, {}):      # after the preparation, and before it
            _, receipt = self.epoch(**kwargs)
            self.assertEqual((receipt["state"], self.hub.patches), ("ATTEMPTED", []))
            self.now += dt.timedelta(days=1)
        self.assertEqual(receipt["cause"], "RELEASE_DESCRIPTION_CHANGED_BY_OTHERS")

    def test_a_change_between_confirmation_and_write_stops_the_write(self):
        plan, verification = self.verified()
        self.hub.release["body"] = "by the Owner"
        out = M.apply_effect(self.hub, plan, verification, [self.item], self.now)
        self.assertEqual((out["results"]["REL2"]["receipt"]["cause"], self.hub.patches), ("EFFECT_PREPARATION_OUTDATED", []))

    def test_only_the_confirmed_owner_of_a_living_lease_writes(self):
        self.epoch(late=M.LEASE - M.EFFECT_MARGIN)
        self.now += dt.timedelta(days=1)
        plan, verification = self.verified()
        stale = dict(plan, epoch=plan["epoch"] - 1)
        unconfirmed = copy.deepcopy(verification)
        unconfirmed["results"]["REL2"]["evidence"]["prepared"] = False
        gated = dict(self.item, gate="human_production")
        M.apply_effect(self.hub, stale, verification, [self.item], self.now)
        M.apply_effect(self.hub, plan, unconfirmed, [self.item], self.now)
        M.apply_effect(self.hub, plan, verification, [gated], self.now)
        M.apply_effect(self.hub, plan, verification, [dict(self.item, authorization="denied")], self.now)
        self.assertEqual(self.hub.patches, [])

    def test_wrong_notes_or_another_release_are_never_prepared(self):
        for change, cause in (({"notes_blob": "0" * 40}, "RELEASE_NOTES_MISMATCH"), ({"tree": "0" * 40}, "RELEASE_SUBJECT_MISMATCH"),
                              ({"tag": "v2.13.4-node"}, "RELEASE_NOT_ADMITTED_FOR_CORRECTION")):
            other = dict(self.item, runner_args={**self.item["runner_args"], **change})
            self.assertEqual(B.handle_release_description(other, self.ctx)["cause"], cause)

    def test_an_ambiguous_write_is_decided_by_readback_and_never_repeated(self):
        self.hub.fail = "ambiguous"
        self.assertEqual(self.epoch()[1]["cause"], M.EFFECT_APPLIED)
        self.assertEqual((self.epoch()[1]["state"], len(self.hub.patches)), ("DONE", 1))

    def test_a_refused_write_or_a_side_effect_is_not_confirmed(self):
        self.hub.fail = "refused"
        released, receipt = self.epoch()
        self.assertEqual((receipt["cause"], released["successor"]), ("EFFECT_UNCONFIRMED", False))
        self.hub.fail, self.hub.also = None, {"name": "changed too"}
        self.now += dt.timedelta(days=1)
        self.assertEqual(self.epoch()[1]["cause"], "EFFECT_UNCONFIRMED")
        self.now += dt.timedelta(days=1)
        self.assertEqual(M.fulfilled([self.item], {"REL2": self.epoch()[1]})["executor_effects"], 0)

    def test_a_page_that_does_not_show_it_yet_is_no_public_effect(self):
        self.epoch()
        self.ctx["page"] = lambda _: "cached"
        released, receipt = self.epoch()
        self.assertEqual((receipt["cause"], receipt["state"], released["successor"]),
                         ("RELEASE_DESCRIPTION_NOT_YET_VISIBLE", "ATTEMPTED", False))
        self.assertTrue(receipt["applied"]["confirmed"])

    def test_the_workflow_got_no_new_right(self):
        wf = (M.ROOT / ".github/workflows/qikvrt_backlog_executor.yml").read_text()
        rights = {job: sorted(re.findall(r"^      ([a-z-]+): write", text, re.M)) for job, text in
                  re.findall(r"(?ms)^  ([a-z]+):\n(.*?)(?=^  [a-z]+:\n|\Z)", wf.split("\njobs:\n", 1)[1])}
        self.assertEqual(rights, {"claim": ["actions", "contents"], "execute": [], "verify": [],
                                  # 28.12.2026, 12:11 (Owner): release opens the pull request of a qualified repair candidate
                                  # (tests/test_repair_candidate.py). No other job got a right, and it merges nothing.
                                  "release": ["actions", "contents", "pull-requests"], "manage": ["contents"]})
        self.assertEqual(M.EFFECT_HANDLERS, {"release_description", "repair_candidate"})
        self.assertEqual([i["id"] for i in M.all_items() if i.get("runner_handler") in M.EFFECT_HANDLERS], ["RC1", "REL2"])


if __name__ == "__main__":
    unittest.main()
