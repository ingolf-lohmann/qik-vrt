# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A receipt wakes its own loop member without deciding a review."""
import json
import unittest
from unittest.mock import Mock

from tools import qikvrt_megast_executor as M


class LoopDelivery(unittest.TestCase):
    def setUp(self):
        self.items = {i["id"]: i for i in M.backlog.selector.load(str(M.ROOT / "docs/QIKVRT_BACKLOG.json"))}
        self.control = Mock()
        self.control.call.return_value = []

    def receipt(self, name, accepts=True, **changes):
        a = self.items[name]["runner_args"]
        data = {k: a[k] for k in ("peer", "binding", "query_sha256")}
        data.update(schema=M.backlog.ORDER_RECEIPT_SCHEMA, accepts=accepts, **a["order"])
        data.update(changes)
        return "```json\n" + json.dumps(data) + "\n```"

    def comment(self, body, number=1):
        channel = self.items["GATE1.2"]["runner_args"]["comment_channel"]
        return {"id": number, "body": body, "user": {"id": channel["user_id"]},
                "performed_via_github_app": {"slug": channel["app"], "id": channel["app_id"]}}

    def observe(self, item):
        result = M.backlog.handle_peer_binding_readback(item, {"api": self.control.call})
        return dict(result, item_digest=M.backlog.item_digest(item))

    def test_two_orders_one_event(self):
        body = self.receipt("GATE1.2") + "\n" + self.receipt("WS1.2")
        for name in ("GATE1.2", "WS1.2"):
            item = self.items[name]
            self.control.call.return_value = []
            before = self.observe(item)
            self.control.call.return_value = [self.comment(body)]
            self.assertTrue(M._loop_moved(self.control, item, before))
            after = self.observe(item)
            self.assertFalse(M._loop_moved(self.control, item, after))
            self.assertEqual(after["state"], "ATTEMPTED")
            self.assertEqual(before["cause"], after["cause"])
            self.assertEqual(before["findings"]["loop"], after["findings"]["loop"])
            states = M.orders([item], {name: after}, set())[name]["states"]
            self.assertEqual(states["HOLDER_ACK_VERIFIED"]["state"], "VERIFIED")
            for key in ("RESULT_RECEIVED", "EXECUTION_STARTED", "EFFECT_VERIFIED"):
                self.assertEqual(states[key]["state"], "NOT_VERIFIED")

    def test_wrong_channel_nonce_and_sibling(self):
        name = "GATE1.2"
        comment = self.comment(self.receipt(name))
        comment["performed_via_github_app"]["id"] = 0
        self.control.call.return_value = [comment, self.comment(self.receipt(name, nonce="wrong"))]
        self.assertNotIn("order_receipt", self.observe(self.items[name])["findings"])
        self.control.call.return_value = [self.comment(self.receipt(name))]
        self.assertNotIn("order_receipt", self.observe(self.items["GATE1.1"])["findings"])

    def test_decline_after_acceptance(self):
        name = "WS1.2"
        item = self.items[name]
        self.control.call.return_value = [self.comment(self.receipt(name))]
        before = self.observe(item)
        self.control.call.return_value.append(self.comment(self.receipt(name, False), 2))
        self.assertTrue(M._loop_moved(self.control, item, before))
        states = M.orders([item], {name: self.observe(item)}, set())[name]["states"]
        self.assertEqual(states["HOLDER_ACK_VERIFIED"]["state"], "NOT_VERIFIED")
        self.assertIn("DECLINED_BY_HOLDER", states["HOLDER_ACK_VERIFIED"]["basis"])
