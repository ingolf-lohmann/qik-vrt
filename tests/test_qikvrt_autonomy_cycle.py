# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""DISPATCH -> RECEIVE -> VERIFY -> ACK -> CONTINUE against a simulated Authority."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tests.test_qikvrt_watchdog_checkpoint_ref import FakeGitHub  # noqa: E402
from tools import qikvrt_autonomy_cycle as cyc  # noqa: E402
from tools import qikvrt_watchdog_checkpoint_ref as store  # noqa: E402
from tools import qikvrt_watchdog_readback as rb  # noqa: E402

REPO = "ingolf-lohmann/qik-vrt"
ISSUE = 765
HEAD, TREE = "a" * 40, "b" * 40
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


class Authority(FakeGitHub):
    def __init__(self):
        super().__init__()
        self.comments, self.permissions, self.runs, self.dispatches, self.heads = [], {}, {}, [], {}
        self.next_id = 1000

    def comment(self, login, body):
        self.next_id += 1
        stamp = f"2026-12-22T11:{self.next_id % 60:02d}:00Z"
        self.comments.append({"id": self.next_id, "body": body, "user": {"login": login},
                              "issue_url": f"https://api.github.com/repos/{REPO}/issues/{ISSUE}",
                              "created_at": stamp, "updated_at": stamp})
        return self.next_id

    def call(self, method, path, body=None):
        if method == "GET" and path.startswith(f"issues/{ISSUE}/comments?"):
            page = int(path.rsplit("page=", 1)[1])
            return self.comments[(page - 1) * 100:page * 100]
        if method == "GET" and path.startswith("collaborators/"):
            login = path.split("/")[1]
            if login not in self.permissions:
                raise store.ApiError(404)
            return {"permission": self.permissions[login]}
        if method == "POST" and path == "dispatches":
            self.dispatches.append(body)
            return None
        if method == "GET" and path.startswith("actions/runs/"):
            run = self.runs.get(int(path.rsplit("/", 1)[1]))
            if run is None:
                raise store.ApiError(404)
            return run
        if method == "GET" and path.startswith("git/ref/heads/"):
            name = path[len("git/ref/heads/"):]
            if name not in self.heads:
                raise store.ApiError(404)
            return {"ref": "refs/heads/" + name, "object": {"type": "commit", "sha": self.heads[name]}}
        return super().call(method, path, body)


class AutonomyCycleTests(unittest.TestCase):
    def setUp(self):
        self.api = Authority()
        self.api.permissions = {"RaumzeitTerminal": "write", "stranger": "read"}
        self.tmp = tempfile.TemporaryDirectory()
        self.local = pathlib.Path(self.tmp.name) / "cp.json"

    def tearDown(self):
        self.tmp.cleanup()

    def fetch(self, endpoint, destination):
        page = int(endpoint.rsplit("page=", 1)[1])
        since = endpoint.split("since=", 1)[1].split("&", 1)[0].replace("%3A", ":") if "since=" in endpoint else ""
        items = [c for c in self.api.comments if c["updated_at"] >= since]
        return items[(page - 1) * 100:page * 100]

    def observe(self):
        return store.observe(self.api, repository=REPO, issue=ISSUE, local=self.local,
                             directory=self.local.parent / f"p{len(self.api.calls)}", now=NOW, fetch=self.fetch)

    def cycle(self, **kwargs):
        return cyc.cycle(self.api, repository=REPO, issue=ISSUE, local=self.local, head=HEAD, tree=TREE,
                         now=NOW, **kwargs)

    def native_run(self, key, run_id=77, conclusion="success", head=HEAD, answer=True):
        self.api.runs[run_id] = {"path": ".github/workflows/claude.yml", "event": "repository_dispatch",
                                 "status": "completed", "conclusion": conclusion, "head_sha": head}
        if answer:
            self.api.comment("github-actions[bot]",
                             f"QIKVRT_DISPATCH_ANSWER_V1\nergebnis\n{cyc.KEY_LINE}{key}\n")
        self.api.comment("github-actions[bot]", f"{cyc.RUN_MARKER}\n\n{cyc.KEY_LINE}{key}\nrun_id: {run_id}\n")

    def test_full_chain_without_any_chat_node(self):
        obligation = self.api.comment("RaumzeitTerminal", "QIKVRT_TEST_OBLIGATION_V1\nQIKVRT_DISPATCH: claude\nprüfe X")
        self.observe()                                  # OBSERVE, CAS-PUSH I
        first = self.cycle()                            # DISPATCH, CAS-PUSH II
        self.assertEqual([d["id"] for d in first["dispatched"]], [obligation])
        payload = self.api.dispatches[0]["client_payload"]
        self.assertEqual((payload["obligation"], payload["head"], payload["tree"]), (obligation, HEAD, TREE))
        accepted = cyc.receive(self.api, repository=REPO, payload=payload, main_head=HEAD)   # RECEIVE
        self.assertEqual(accepted["state"], "ACCEPTED")
        self.assertIn(str(obligation), accepted["prompt"])
        self.native_run(payload["key"])                 # native workflow invocation
        self.observe()
        second = self.cycle()                           # VERIFY, ACK, CAS-PUSH II
        self.assertEqual([v["id"] for v in second["verified"]], [obligation])
        evidence = second["verified"][0]["evidence"]
        self.assertEqual((evidence["obligation"], evidence["key"], evidence["run"]["id"]),
                         (obligation, payload["key"], 77))
        _, durable = store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)
        self.assertNotIn(str(obligation), durable["pending"])
        self.assertEqual(durable["acked"][str(obligation)]["evidence_sha256"], second["verified"][0]["evidence_sha256"])
        self.assertEqual(len(self.api.dispatches), 1)   # no re-dispatch
        self.assertEqual(cyc.receive(self.api, repository=REPO, payload=payload, main_head=HEAD)["state"],
                         "ALREADY_ANSWERED")

    def test_receipts_and_unprivileged_authors_are_never_dispatched(self):
        self.api.comment("RaumzeitTerminal", "QIKVRT_SOME_RECEIPT_V1\nnur ein Beleg")
        self.api.comment("stranger", "QIKVRT_X_V1\nQIKVRT_DISPATCH: claude")
        self.api.comment("github-actions[bot]", "QIKVRT_Y_V1\nQIKVRT_DISPATCH: claude")
        self.observe()
        self.assertEqual(self.cycle()["dispatched"], [])
        self.assertEqual(self.api.dispatches, [])

    def test_failed_or_unbound_run_keeps_obligation_pending(self):
        obligation = self.api.comment("RaumzeitTerminal", "QIKVRT_T_V1\nQIKVRT_DISPATCH: claude")
        self.observe()
        self.cycle()
        key = self.api.dispatches[0]["client_payload"]["key"]
        self.native_run(key, conclusion="failure")
        self.observe()
        result = self.cycle()
        self.assertEqual(result["holds"], {str(obligation): "RUN_NOT_BOUND_OR_NOT_SUCCESSFUL"})
        _, durable = store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)
        self.assertIn(str(obligation), durable["pending"])

    def test_run_without_effect_is_not_verified(self):
        obligation = self.api.comment("RaumzeitTerminal", "QIKVRT_T_V1\nQIKVRT_DISPATCH: claude")
        self.observe()
        self.cycle()
        self.native_run(self.api.dispatches[0]["client_payload"]["key"], answer=False)
        self.observe()
        self.assertEqual(self.cycle()["holds"], {str(obligation): "EFFECT_MISSING"})

    def test_effect_commit_must_carry_the_key(self):
        obligation = self.api.comment("RaumzeitTerminal", "QIKVRT_T_V1\nQIKVRT_DISPATCH: claude")
        self.observe()
        self.cycle()
        key = self.api.dispatches[0]["client_payload"]["key"]
        tree = self.api._put("tree", {"tree": []})
        commit = self.api._put("commit", {"message": "unbound change", "tree": tree, "parents": []})
        self.api.heads[f"qikvrt/obligation/{key[:16]}"] = commit
        self.native_run(key)
        self.observe()
        self.assertEqual(self.cycle()["holds"], {str(obligation): "EFFECT_COMMIT_NOT_BOUND_TO_KEY"})

    def test_receiver_refuses_unbound_payloads(self):
        obligation = self.api.comment("RaumzeitTerminal", "QIKVRT_T_V1\nQIKVRT_DISPATCH: claude")
        self.observe()
        self.cycle()
        payload = dict(self.api.dispatches[0]["client_payload"])
        with self.assertRaisesRegex(cyc.CycleHold, "PAYLOAD_HEAD_NOT_CURRENT_MAIN"):
            cyc.receive(self.api, repository=REPO, payload=payload, main_head="c" * 40)
        with self.assertRaisesRegex(cyc.CycleHold, "PAYLOAD_KEY_MISMATCH"):
            cyc.receive(self.api, repository=REPO, payload={**payload, "key": "0" * 64}, main_head=HEAD)
        with self.assertRaisesRegex(cyc.CycleHold, "PAYLOAD_FIELDS_INVALID"):
            cyc.receive(self.api, repository=REPO, payload={**payload, "extra": 1}, main_head=HEAD)
        self.api.comments[0]["body"] += "\nnachträglich geändert"
        with self.assertRaisesRegex(cyc.CycleHold, "OBLIGATION_NOT_FOUND_OR_CHANGED"):
            cyc.receive(self.api, repository=REPO, payload=payload, main_head=HEAD)
        self.assertEqual(payload["obligation"], obligation)

    def test_successor_is_deterministic_and_bounded(self):
        ids = [self.api.comment("RaumzeitTerminal", f"QIKVRT_T{i}_V1\nQIKVRT_DISPATCH: claude") for i in range(3)]
        self.observe()
        result = self.cycle()
        self.assertEqual(([d["id"] for d in result["dispatched"]], result["successor"]), ([ids[0]], ids[1]))
        again = self.cycle()
        self.assertEqual(([d["id"] for d in again["dispatched"]], again["successor"]), ([ids[1]], ids[2]))

    def test_dispatch_record_cannot_be_dropped(self):
        self.api.comment("RaumzeitTerminal", "QIKVRT_T_V1\nQIKVRT_DISPATCH: claude")
        self.observe()
        self.cycle()
        commit, value = store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)
        value["dispatched"] = {}
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_DISPATCH_RECORD_LOST"):
            store.write_checkpoint(self.api, repository=REPO, issue=ISSUE, expected=commit, checkpoint=value)


if __name__ == "__main__":
    unittest.main()
