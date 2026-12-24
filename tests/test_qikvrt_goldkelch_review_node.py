#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Goldkelch review node: exact-head eligibility, strict verdicts, credential isolation."""
import importlib.util
import json
import pathlib
import re
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("node", ROOT / "tools/qikvrt_goldkelch_review_node.py")
N = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(N)
H, B = "a" * 40, "b" * 40


def pr(**k):
    v = {"state": "open", "draft": False, "user": {"login": "ingolf-lohmann"},
         "head": {"sha": H, "repo": {"full_name": "o/r"}}, "base": {"sha": B, "repo": {"full_name": "o/r"}}}
    v.update(k)
    return v


def status(state="success", at="2026-12-24T16:00:00Z", login="github-actions[bot]"):
    return {"id": 1, "context": N.TECHNICAL_STATUS_CONTEXT, "state": state, "created_at": at, "creator": {"login": login}}


class Eligibility(unittest.TestCase):
    def test_principal_pr_with_technical_success_is_eligible(self):
        self.assertEqual(N.eligible(pr(), [status()], []), (True, "ELIGIBLE"))

    def test_blocked_cases(self):
        cases = {
            "NOT_PRINCIPAL_AUTHORED": (pr(user={"login": "someone"}), [status()], []),
            "NOT_OPEN_READY": (pr(draft=True), [status()], []),
            "FOREIGN_HEAD_REPOSITORY": (pr(head={"sha": H, "repo": {"full_name": "fork/r"}}), [status()], []),
            "TECHNICAL_DISPOSITION_NOT_SUCCESS": (pr(), [status("failure")], []),
            "ALREADY_REVIEWED_AT_HEAD": (pr(), [status()], [{"user": {"login": "Goldkelch"}, "commit_id": H, "state": "APPROVED"}]),
        }
        for reason, args in cases.items():
            with self.subTest(reason):
                self.assertEqual(N.eligible(*args), (False, reason))

    def test_latest_trusted_technical_status_decides(self):
        late_fail = [status("success", "2026-12-24T15:00:00Z"), status("failure", "2026-12-24T16:00:00Z")]
        self.assertFalse(N.eligible(pr(), late_fail, [])[0])
        forged = [status("success", login="someone")]
        self.assertFalse(N.eligible(pr(), forged, [])[0])

    def test_review_on_an_older_head_does_not_block_a_new_head(self):
        old = [{"user": {"login": "Goldkelch"}, "commit_id": B, "state": "APPROVED"}]
        self.assertTrue(N.eligible(pr(), [status()], old)[0])


class Verdict(unittest.TestCase):
    def raw(self, **k):
        v = {"schema": N.VERDICT_SCHEMA, "head": H, "verdict": "APPROVE", "summary": "ok.", "findings": []}
        v.update(k)
        return json.dumps(v)

    def test_valid_verdict_and_payload_bound_to_head(self):
        p = N.review_payload(N.parse_verdict(self.raw(), H), H, "https://run")
        self.assertEqual((p["commit_id"], p["event"]), (H, "APPROVE"))
        self.assertTrue(p["body"].startswith(N.MARKER.format(head=H)))

    def test_invalid_verdicts_never_become_reviews(self):
        bad = {"VERDICT_NOT_JSON": "nope", "VERDICT_SCHEMA": self.raw(schema="x"),
               "VERDICT_HEAD_MISMATCH": self.raw(head=B), "VERDICT_VALUE": self.raw(verdict="MERGE"),
               "VERDICT_CHANGES_WITHOUT_FINDINGS": self.raw(verdict="REQUEST_CHANGES"),
               "VERDICT_SUMMARY": self.raw(summary=" ")}
        for reason, raw in bad.items():
            with self.subTest(reason), self.assertRaisesRegex(N.NodeError, reason):
                N.parse_verdict(raw, H)

    def test_submission_readback(self):
        N.confirm_submission({"user": {"login": "Goldkelch"}, "commit_id": H, "state": "APPROVED"}, H, "APPROVE")
        for review in ({"user": {"login": "ingolf-lohmann"}, "commit_id": H, "state": "APPROVED"},
                       {"user": {"login": "Goldkelch"}, "commit_id": B, "state": "APPROVED"},
                       {"user": {"login": "Goldkelch"}, "commit_id": H, "state": "COMMENTED"}):
            with self.assertRaises(N.NodeError):
                N.confirm_submission(review, H, "APPROVE")


class Workflow(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / ".github/workflows/qikvrt_goldkelch_review_node.yml").read_text()
        self.wf = yaml.safe_load(self.text)

    def test_goldkelch_credential_only_in_submit_and_review_tools_read_only(self):
        jobs = self.wf["jobs"]
        for name, job in jobs.items():
            dumped = json.dumps(job)
            self.assertEqual("QIKVRT_GOLDKELCH_REVIEW_TOKEN" in dumped, name == "submit", name)
        self.assertNotIn("write", json.dumps({k: v for k, v in jobs["review"]["permissions"].items() if k != "id-token"}))
        self.assertNotIn("write", json.dumps(jobs["submit"]["permissions"]))
        args = jobs["review"]["steps"][2]["with"]["claude_args"]
        self.assertNotRegex(args, r"Edit|Bash\((?!git (diff|log|show):)")

    def test_never_merges_or_dismisses_and_is_pinned_and_unscheduled(self):
        self.assertNotRegex(self.text, r"/merge|dismissals|schedule:|cron:")
        for use in re.findall(r"(?m)^\s*(?:-\s*)?uses: (\S+)", self.text):
            self.assertRegex(use, r"@[0-9a-f]{40}$")
        self.assertIn("contains(fromJSON('[\"cancelled\",\"skipped\"]'), github.event.workflow_run.conclusion)",
                      self.wf["jobs"]["select"]["if"])


if __name__ == "__main__":
    unittest.main()
