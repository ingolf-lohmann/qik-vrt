#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""V1: the domain counts as served only when anybody gets exactly the decided package from both names."""
import copy
import datetime as dt
import unittest
from unittest.mock import patch

from tools import qikvrt_megast_executor as M

B = M.backlog
NOW = dt.datetime(2026, 12, 28, 5, 0, tzinfo=dt.timezone.utc)


class PublicService(unittest.TestCase):
    def setUp(self):
        self.item = next(i for i in M.all_items() if i["id"] == "V1")
        a = self.item["runner_args"]
        good = {"status": 200, "body": {"schema": "qikvrt-self-host-terminal/v1", "state": "NATIVE_TEMDD_READY",
                                        "manifest_sha256": a["manifest_sha256"], "subject": {"head": a["source_head"]}}}
        self.replies = {f"https://{h}/api/terminal": copy.deepcopy(good) for h in a["hosts"]}
        self.ctx = {"public_json": self.replies.__getitem__}

    def read(self):
        return B.handle_public_service_readback(self.item, self.ctx)

    def test_both_names_with_the_decided_package_fulfil_it_and_claim_no_machine(self):
        out = self.read()
        self.assertEqual((out["state"], out["cause"]), ("DONE", "PUBLIC_DOMAIN_SERVES_THE_DECIDED_PACKAGE"))
        self.assertIs(out["findings"]["host_identity_proof"], False)
        self.assertTrue(B.reobserve(self.item, out, self.ctx)["same"])

    def test_everything_else_stays_open_with_its_cause(self):
        www = "https://www.raumzeitterminal.de/api/terminal"
        for change, both in (({"error": "SSLError: x"}, "NO_VALID_HTTPS_ANSWER"), ({"status": 404}, "ANOTHER_SERVICE_ANSWERS"),
                             ({"status": 200, "body": ["x"]}, "ANOTHER_SERVICE_ANSWERS")):
            good = dict(self.replies)
            self.replies[www] = change
            self.assertEqual((self.read()["state"], self.read()["cause"]), ("ATTEMPTED", "NAMES_ANSWER_DIFFERENTLY"))
            self.replies.update(dict.fromkeys(self.replies, change))
            self.assertEqual((self.read()["state"], self.read()["cause"]), ("ATTEMPTED", both))
            self.replies.update(good)
        for r in self.replies.values():
            r["body"]["state"] = "STARTING"
        self.assertEqual(self.read()["cause"], "TERMINAL_NOT_READY")
        for r in self.replies.values():
            r["body"]["manifest_sha256"] = "0" * 64
        self.assertEqual(self.read()["cause"], "ANOTHER_PACKAGE_IS_SERVED")

    def test_a_served_domain_ends_the_waiting_and_an_unchanged_one_does_not(self):
        receipt = {"schema": B.RECEIPT_SCHEMA, "item_id": "V1", "item_digest": B.item_digest(self.item), "state": "ATTEMPTED",
                   "attempts": 14, "observed_at": M.iso(NOW)}
        with patch.object(B, "_public_json", lambda url, timeout: self.replies[url]):
            self.assertEqual(M.woken(None, [self.item], {"V1": receipt}, NOW), {"V1"})
            self.replies.update(dict.fromkeys(self.replies, {"error": "x"}))
            self.assertEqual(M.woken(None, [self.item], {"V1": receipt}, NOW), set())

    def test_n1_waits_for_the_binding_nobody_supplies_yet(self):
        items = M.all_items()
        self.assertNotIn("N1", [i["id"] for i in M.ready_items(items, {}, NOW, limit=None)])
        self.assertIn("V1", [i["id"] for i in M.ready_items(items, {}, NOW, limit=None)])


if __name__ == "__main__":
    unittest.main()
