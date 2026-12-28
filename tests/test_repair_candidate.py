#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Self-repair (Owner, 28.12.2026, 12:11): the executor itself takes a persisted candidate of the bound peer
from its source to a pull request -- recognized, qualified, written under the lease. A comment alone grants
nothing; the text is never executed; main, workflows and authorizations are out of its reach."""
import base64
import datetime as dt
import hashlib
import json
import unittest
from unittest.mock import patch

import yaml

from tools import qikvrt_megast_executor as M

B = M.backlog
PATH, OLD = "tools/qikvrt_megast_sentinel.py", "a\nb\nc\nd\n"
NOW = dt.datetime(2026, 12, 28, 12, 0, tzinfo=dt.timezone.utc)


def diff(path=PATH, old="b", new="B"):
    return (f"diff --git a/{path} b/{path}\nindex 1111111..2222222 100644\n--- a/{path}\n+++ b/{path}\n"
            f"@@ -1,3 +1,3 @@\n a\n-{old}\n+{new}\n c\n")


def block(text, declared=None):
    return f"<details><summary>1 · SHA-256 {declared or hashlib.sha256(text.encode()).hexdigest()}</summary>\n\n```diff\n{text}```\n</details>\n"


class Hub:
    """What GitHub answers, and every write it was asked for."""

    def __init__(self, body, files=None, **comment):
        self.files, self.pulls, self.writes, self.main = dict(files or {PATH: OLD}), [], [], "m" * 40
        self.comment = {"user": {"id": 371222110}, "performed_via_github_app": {"slug": "chatgpt-codex-connector"},
                        "issue_url": "https://api.github.com/repos/o/r/issues/765", "body": body, **comment}
        self.api = self

    def __call__(self, path):
        return self.call("GET", path.removeprefix("repos/o/r/"))

    def call(self, method, path, body=None):
        if method != "GET":
            self.writes.append((method, path, body))
            if path == "pulls":
                self.pulls.append({"number": 7, "state": "open", "merged_at": None, "head": {"sha": "c" * 40}, "base": {"ref": "main"}})
            return {"sha": {"git/trees": "t" * 40, "git/commits": "c" * 40}.get(path, "b" * 40), "number": 7}
        if path.startswith("issues/comments/"):
            return self.comment
        if path == "git/ref/heads/main":
            return {"object": {"sha": self.main}}
        if path.startswith("git/commits/"):
            return {"tree": {"sha": "0" * 40}}
        if path.startswith("contents/"):
            name, ref = path[9:].split("?ref=")
            text = self.result if ref == "c" * 40 else self.files[name]
            return {"content": base64.b64encode(text.encode()).decode(), "sha": B.git_blob(text.encode())}
        if path.startswith("pulls?head=o:qikvrt-repair/"):
            return self.pulls
        if path == "pulls/7":
            return self.pulls[0]
        raise AssertionError(path)

    result = OLD.replace("b", "B")

    def head(self):
        return "control"


ITEM = {"id": "RC1", "runner_handler": "repair_candidate", "runner_args": {"comment_id": 5}}
CTX = {"repository": "o/r"}


def read(hub):
    return B.handle_repair_candidate(ITEM, {**CTX, "api": hub})


class Recognition(unittest.TestCase):
    def test_a_bound_exact_connectable_candidate_is_prepared(self):
        out = read(Hub(block(diff())))
        self.assertEqual((out["state"], out["cause"]), ("ATTEMPTED", "EFFECT_PREPARED"))
        f = out["findings"]
        self.assertEqual(f["branch"], "qikvrt-repair/" + f["patch_sha256"][:16])
        self.assertEqual(f["result_blobs"], {PATH: B.git_blob(Hub.result.encode())})

    def test_identity_another_author_app_or_issue_binds_nothing(self):
        for wrong in ({"user": {"id": 1}}, {"performed_via_github_app": None}, {"performed_via_github_app": {"slug": "x"}},
                      {"issue_url": "https://api.github.com/repos/o/r/issues/1"},
                      {"issue_url": "https://api.github.com/repos/x/r/issues/765"}):
            self.assertEqual(read(Hub(block(diff()), **wrong))["cause"], "REPAIR_SOURCE_NOT_BOUND", wrong)

    def test_integrity_a_block_counts_only_with_its_declared_digest(self):
        out = read(Hub(block(diff(), declared="0" * 64)))
        self.assertEqual(out["cause"], "REPAIR_CANDIDATE_NOT_QUALIFIED")
        self.assertEqual(out["findings"]["rejected"][0]["reason"], "DIGEST_MISMATCH")
        # 28.12.2026: the first block of comment 8148240555 was persisted damaged, the second one whole
        out = read(Hub(block(diff(new="X"), declared="0" * 64) + block(diff())))
        self.assertEqual((out["cause"], len(out["findings"]["rejected"])), ("EFFECT_PREPARED", 1))

    def test_admission_only_the_kernel_and_its_tests(self):
        for path in (".github/workflows/qikvrt_backlog_executor.yml", "policy/x.json", "state/authorization/x.json", "AI",
                     "SHA256SUMS.txt", "tools/qikvrt_auto_merge.py", "tools/qikvrt_required_review_gate.py",
                     "docs/QIKVRT_BACKLOG.json", "tests/../AI", "tests/x.sh"):
            self.assertFalse(B.repairable(path), path)
            out = read(Hub(block(diff(path)), {path: OLD}))
            self.assertEqual(out["findings"]["rejected"][0]["reason"], "PATH_NOT_REPAIRABLE", path)
        for path in (*B.REPAIR_PATHS, "tests/test_qikvrt_megast_executor.py"):
            self.assertTrue(B.repairable(path))

    def test_only_plain_changes_of_existing_text(self):
        whole = diff()
        for broken in (whole.replace("index 1111111..2222222 100644", "new file mode 100644\nindex 0000000..2222222"),
                       whole.replace("100644", "100755"), whole.replace("--- a/" + PATH, "--- /dev/null"),
                       whole.replace("@@ -1,3 +1,3 @@", "@@ -1,4 +1,3 @@"), whole + "Binary files differ\n",
                       whole.replace(" b/" + PATH, " b/tests/test_x.py", 1), whole[:-1]):
            self.assertIsNone(B.parse_patch(broken), broken)

    def test_connection_exact_text_or_nothing(self):
        hunks = B.parse_patch(diff())[PATH]
        self.assertEqual(B.apply_patch(OLD, hunks), Hub.result)
        self.assertEqual(B.apply_patch("x\ny\n" + OLD, hunks), "x\ny\n" + Hub.result)      # moved, still exactly its lines
        self.assertEqual(B.apply_patch(Hub.result, hunks, reverse=True), OLD)
        self.assertEqual(B.apply_patch(OLD + OLD, hunks), Hub.result + OLD)                 # where it says
        for other in ("a\nb\nC\nd\n", "x\n" + OLD + OLD, "a\nb\nc"):                         # changed, ambiguous, no final newline
            self.assertIsNone(B.apply_patch(other, hunks), other)
        self.assertEqual(read(Hub(block(diff()), {PATH: "a\nb\nC\n"}))["cause"], "REPAIR_CANDIDATE_NOT_CONNECTABLE")

    def test_one_pull_request_per_candidate_and_a_closed_one_is_not_reopened(self):
        hub = Hub(block(diff()))
        hub.pulls = [{"number": 7, "state": "open", "merged_at": None}]
        self.assertEqual(read(hub)["cause"], "REPAIR_PULL_REQUEST_OPEN")
        hub.pulls[0]["state"] = "closed"
        self.assertEqual(read(hub)["cause"], "REPAIR_PULL_REQUEST_CLOSED_UNMERGED")

    def test_done_is_the_candidate_found_in_main_whoever_put_it_there(self):
        hub = Hub(block(diff()), {PATH: Hub.result})
        out = read(hub)
        self.assertEqual((out["state"], out["cause"]), ("DONE", "REPAIR_INTEGRATED_IN_MAIN"))
        self.assertIsNone(out["findings"]["integrated"][0]["pull_request"])
        hub.pulls = [{"number": 7, "state": "closed", "merged_at": "t", "merge_commit_sha": "s"}]
        done = read(hub)["findings"]["integrated"][0]
        self.assertEqual((done["pull_request"], done["merge_commit"]), (7, "s"))
        mine = {"findings": read(hub)["findings"], "applied": {"confirmed": True, "pull_request": 7, "patch_sha256": done["patch_sha256"]}}
        self.assertTrue(M.repair_candidate_attributed(mine))
        self.assertFalse(M.repair_candidate_attributed({**mine, "applied": {**mine["applied"], "pull_request": 8}}))
        self.assertFalse(M.repair_candidate_attributed({"findings": out["findings"]}))     # put there by somebody else


class Integration(unittest.TestCase):
    def setUp(self):
        self.hub = Hub(block(diff()))
        self.receipt = dict(read(self.hub), item_id="RC1")
        self.plan = {"repository": "o/r", "control": "control", "epoch": 9}
        self.state = {"holder": {"run_id": 3}, "lease_expires_at": M.iso(NOW + dt.timedelta(minutes=60))}
        self.made = {PATH: Hub.result.encode(), "SHA256SUMS.txt": b"sums\n"}

    def apply(self, made="default", now=NOW):
        with patch.object(M, "materialize", return_value=self.made if made == "default" else made):
            M.apply_repair_candidate(self.hub, self.plan, self.state, ITEM, self.receipt, now)
        return self.receipt

    def test_the_lease_holder_writes_objects_one_branch_and_one_pull_request(self):
        receipt = self.apply()
        self.assertEqual([(m, p) for m, p, _ in self.hub.writes], [("POST", "git/blobs")] * 2 + [
            ("POST", "git/trees"), ("POST", "git/commits"), ("POST", "git/refs"), ("POST", "pulls"),
            ("POST", "actions/workflows/qikvrt_ci.yml/dispatches"),                      # its tests, on its branch
            ("POST", "actions/workflows/qikvrt_requested_review_executor.yml/dispatches")])
        self.assertEqual([body for _, _, body in self.hub.writes[6:]],
                         [{"ref": receipt["findings"]["branch"]}, {"ref": "main", "inputs": {"pr": "7"}}])
        ref, pull = self.hub.writes[4][2], self.hub.writes[5][2]
        self.assertEqual(ref, {"ref": "refs/heads/" + receipt["findings"]["branch"], "sha": "c" * 40})
        self.assertEqual((pull["head"], pull["base"]), (receipt["findings"]["branch"], "main"))
        self.assertEqual(self.hub.writes[3][2]["parents"], ["m" * 40])
        self.assertEqual({e["path"] for e in self.hub.writes[2][2]["tree"]}, {PATH, "SHA256SUMS.txt"})
        self.assertEqual((receipt["cause"], receipt["applied"]["confirmed"], receipt["applied"]["pull_request"]), (M.EFFECT_APPLIED, True, 7))
        self.assertFalse(any("heads/main" in json.dumps(body) for _, _, body in self.hub.writes))

    def test_nothing_is_written_when_the_preparation_no_longer_holds(self):
        cases = {"other candidate": lambda: self.hub.comment.update(body=block(diff(new="Z"))),
                 "main moved under it": lambda: self.hub.files.update({PATH: "a\nb\nc\nd\ne\n"}),
                 "another control state": lambda: setattr(self.hub, "head", lambda: "other"),
                 "base not found": lambda: setattr(self, "made", None),
                 "more than the candidate and the integrity files": lambda: self.made.update({".github/workflows/x.yml": b"x"}),
                 "pull request exists": lambda: self.hub.pulls.append({"number": 7, "state": "open", "merged_at": None})}
        for name, change in cases.items():
            with self.subTest(name):
                self.setUp()
                change()
                self.assertEqual(self.apply()["cause"], "EFFECT_PREPARATION_OUTDATED")
                self.assertEqual(self.hub.writes, [])

    def test_no_write_without_enough_lease(self):
        self.assertEqual(self.apply(now=NOW + dt.timedelta(minutes=55))["cause"], "EFFECT_LEASE_MARGIN_INSUFFICIENT")
        self.assertEqual(self.hub.writes, [])

    def test_a_branch_that_is_not_the_candidate_is_not_confirmed(self):
        self.hub.result = "something else\n"
        receipt = self.apply()
        self.assertEqual((receipt["cause"], receipt["applied"]["confirmed"]), ("EFFECT_UNCONFIRMED", False))
        self.assertEqual(len(self.hub.writes), 6)       # and no tests are started for it

    def test_the_effect_runs_only_through_the_fenced_cycle(self):
        self.assertIs(M.EFFECT_ADAPTERS["repair_candidate"].apply, M.apply_repair_candidate)
        self.assertEqual(M.EFFECT_ADAPTERS["repair_candidate"].readback_cause, "REPAIR_INTEGRATED_IN_MAIN")
        source = (M.ROOT / "tools/qikvrt_megast_executor.py").read_text()
        self.assertEqual(source.count("apply_repair_candidate("), 1)        # its definition; called by apply_effect only


class Wiring(unittest.TestCase):
    def test_the_source_is_the_registrys_one_peer_channel(self):
        registry = json.loads((M.ROOT / "state/autonomy/EXECUTION_CAPABILITIES_V1.json").read_text())
        channels = {json.dumps(h["comment_channel"], sort_keys=True) for b in registry["bindings"] for h in b["holders"] if h.get("comment_channel")}
        self.assertEqual(channels, {json.dumps(B.REPAIR_SOURCE, sort_keys=True)})

    def test_only_the_release_job_may_open_a_pull_request_and_no_job_reads_candidate_text_as_code(self):
        text = (M.ROOT / ".github/workflows/qikvrt_backlog_executor.yml").read_text()
        jobs = yaml.safe_load(text)["jobs"]
        self.assertEqual({name for name, job in jobs.items() if job["permissions"].get("pull-requests") == "write"}, {"release"})
        for name in ("execute", "verify"):
            self.assertEqual(set(jobs[name]["permissions"].values()), {"read"})
        self.assertNotIn("github.event.comment.body", text)

    def test_the_obligation_names_a_source_not_a_patch(self):
        rc1 = next(i for i in M.all_items() if i["id"] == "RC1")
        self.assertEqual((rc1["runner_handler"], set(rc1["runner_args"])), ("repair_candidate", {"comment_id"}))


if __name__ == "__main__":
    unittest.main()
