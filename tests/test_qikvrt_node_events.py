# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""What another node wrote is found by asking the refs (Owner, 2 January 2027, 16:49 CET)."""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import qikvrt_node_events as node_events  # noqa: E402

RULES = json.loads((ROOT / node_events.POLICY).read_text(encoding="utf-8"))


class TheRefIsTheEvent(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.git("init", "-q", "-b", "main")
        (self.root / "seed.txt").write_text("seed")
        self.commit("base", "Somebody", days_ago=3)
        self.now = dt.datetime.now(dt.timezone.utc)

    def git(self, *arguments, env=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments],
                              cwd=self.root, check=True, capture_output=True, text=True, env=env).stdout

    def commit(self, message, author, days_ago=0):
        import os
        when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        env = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_NAME": author,
               "GIT_AUTHOR_EMAIL": "a@example.invalid"}
        self.git("add", "-A", env=env)
        self.git("commit", "-q", "-m", message, env=env)

    def found(self, minutes=60):
        return node_events.events(self.root, self.now - dt.timedelta(minutes=minutes), "refs/heads", "refs/heads/main",
                                  RULES["nodes"])

    def test_a_write_of_minutes_ago_is_found_with_node_commit_and_paths(self):
        self.git("checkout", "-q", "-b", "codex/lean-counts")
        (self.root / "Counts.lean").write_text("-- six patterns, search bound\n")
        self.commit("lean: counts", "Codex")
        self.git("checkout", "-q", "main")
        found = self.found()
        self.assertEqual([(e["node"], e["refs"], e["paths"]) for e in found], [("codex", ["codex/lean-counts"], ["Counts.lean"])])
        hits = node_events.matching(self.root, found, ["search bound"])
        self.assertEqual(hits[0]["matching_paths"], ["Counts.lean"])
        self.assertEqual(node_events.matching(self.root, found, ["cosmic frequency"]), [])
        record = node_events.answer(found, "codex", [], None, self.now, self.now, 2, None)
        self.assertEqual(record["verdict"], "REPOSITORY_EVENT_FOUND")
        self.assertNotIn("acknowledgement", record)

    def test_without_a_moved_ref_the_answer_is_a_nack_and_not_a_guess(self):
        found = self.found()
        self.assertEqual(found, [])
        record = node_events.answer(found, "codex", ["Lean"], [], self.now, self.now, 1, "Codex wrote a Lean check")
        self.assertEqual(record["verdict"], "NO_REPOSITORY_EVENT")
        self.assertEqual((record["acknowledgement"]["state"], record["acknowledgement"]["reason"]),
                         ("EFFECT_NACK", "NO_EFFECT_CHECKABLE_RECEPTION"))
        self.assertIn("neither confirmed nor refuted", record["acknowledgement"]["meaning"])

    def test_the_node_follows_the_namespace_and_then_the_author(self):
        rules = RULES["nodes"]
        self.assertEqual(node_events.node_of("heads/codex/x", "Anybody", rules), "codex")
        self.assertEqual(node_events.node_of("heads/claude/x", "Anybody", rules), "claude")
        self.assertEqual(node_events.node_of("pull/7", "Codex", rules), "codex")
        self.assertEqual(node_events.node_of("qikvrt/pr-continuation/control", "x", rules), "authority-automation")
        self.assertEqual(node_events.node_of("heads/feature", "A Person", rules), "UNKNOWN")

    def test_the_policy_says_who_signals_whom_what_and_why(self):
        for signal in RULES["who_signals_whom_what_and_why"]:
            self.assertTrue(all(signal.get(key) for key in ("from", "to", "what", "why")), signal)
        self.assertIn("ref of the Authority", RULES["event"])
        self.assertTrue(any("before it answers" in rule for rule in RULES["rules"]))
        self.assertTrue(any("does not search by guessed words" in rule for rule in RULES["rules"]))


if __name__ == "__main__":
    unittest.main()
