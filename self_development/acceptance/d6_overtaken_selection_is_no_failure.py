# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""D6: a selection that main has overtaken selects nothing; it is not a failure.

Runs 51902781232, 51907303433 and 51909362444 of 26 December 2026 ended red only because main moved meanwhile."""
import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tools import qikvrt_autonomous_self_heal as subject

HEAD, NEWER = "a" * 40, "b" * 40


class OvertakenSelection(unittest.TestCase):
    def select(self, base, claim):
        plan = {"state": "PLAN", "base_sha": base, "selected": {"pull_request": 7, "head_ref": "x", "head_sha": HEAD, "base_ref": "main"}}
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            env = {"GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "1", "GITHUB_OUTPUT": str(root / "out")}
            (root / "out").touch()
            with mock.patch.dict(os.environ, env), mock.patch.object(subject, "GitHubREST"), \
                    mock.patch.object(subject, "observe_pr_plan", return_value=plan), \
                    mock.patch.object(subject, "local_git", return_value=(HEAD + "\n").encode()), \
                    mock.patch.object(subject, "claim_pr_plan", claim), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = subject.main(["pr-select", "--output", str(root / "plan.json")])
            written = json.loads((root / "plan.json").read_text()) if (root / "plan.json").exists() else None
            return code, (root / "out").read_text(), written

    def test_main_moved(self):
        claim = mock.Mock(side_effect=AssertionError("nothing may be claimed on an old main"))
        code, output, written = self.select(NEWER, claim)
        self.assertEqual((code, output), (0, "found=false\n"))
        self.assertEqual((written["state"], written["selected"], written["base_sha"]), ("MAIN_MOVED", None, NEWER))
        claim.assert_not_called()

    def test_current_main_is_claimed_as_before(self):
        claim = mock.Mock(side_effect=lambda api, plan, run: {**plan, "state": "CLAIMED"})
        code, output, written = self.select(HEAD, claim)
        self.assertEqual((code, written["state"]), (0, "CLAIMED"))
        self.assertIn("found=true\n", output)
        self.assertIn("pr_number=7\n", output)
        claim.assert_called_once()

    def test_a_refused_claim_stays_a_failure(self):
        code, _, _ = self.select(HEAD, mock.Mock(side_effect=subject.SelfHealBlock("CLAIM_REJECTED")))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
