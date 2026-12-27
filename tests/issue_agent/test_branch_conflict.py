# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.issue_agent import branch_conflict as subject  # noqa: E402


class BranchConflictTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        self.commit({"a.txt": "one\n", "SHA256SUMS.txt": "one\n"})
        self.git("branch", "issue-agent/1")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, text=True).stdout

    def commit(self, files):
        for name, text in files.items():
            (self.repo / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    def test_only_unresolvable_conflicts_are_named_and_nothing_is_changed(self):
        self.commit({"a.txt": "main\n", "SHA256SUMS.txt": "main\n"})
        self.git("checkout", "-q", "issue-agent/1")
        self.commit({"SHA256SUMS.txt": "branch\n"})
        self.assertEqual(subject.conflicts("issue-agent/1", "main", str(self.repo)), [])
        self.commit({"a.txt": "branch\n"})
        before = self.git("for-each-ref"), self.git("status", "--porcelain")
        self.assertEqual(subject.conflicts("issue-agent/1", "main", str(self.repo)), ["a.txt"])
        self.assertEqual((self.git("for-each-ref"), self.git("status", "--porcelain")), before)
        with self.assertRaises(RuntimeError):
            subject.conflicts("missing", "main", str(self.repo))

    def test_resume_checks_before_it_dispatches(self):
        text = (ROOT / ".github/workflows/issue-agent-backlog-resume.yml").read_text(encoding="utf-8")
        self.assertLess(text.index("scripts/issue_agent/branch_conflict.py"), text.index("/dispatches"))
        self.assertIn("reason=branch_conflict", text)


if __name__ == "__main__":
    unittest.main()
