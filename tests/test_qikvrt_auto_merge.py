# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The Owner's standing rule: conflict-free and green is merged once; everything unknown is not."""
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_auto_merge as subject
from tools import qikvrt_integration_queue as queue

REPO, HEAD, MAIN = "ingolf-lohmann/qik-vrt", "a" * 40, "b" * 40


def check(name="test", conclusion="success", status="completed", app=15368):
    return {"name": name, "status": status, "conclusion": conclusion, "app": {"id": app}}


class Fake:
    def __init__(self, **over):
        self.pr = {"number": 7, "state": "open", "draft": False, "mergeable": True, "changed_files": 1,
                   "base": {"ref": "main", "sha": MAIN}, "head": {"sha": HEAD, "repo": {"full_name": REPO}}, "merged": False}
        self.files, self.checks, self.reviews = [{"filename": "tools/x.py"}], [check(), check("s1"), check("idle", "skipped")], []
        self.behind, self.gate, self.refuse, self.calls, self.commits, self.ref = 0, None, None, [], {}, None
        for key, value in over.items():
            setattr(self, key, value)

    def call(self, method, path, body=None):
        self.calls.append((method, path))
        route = path.split("?")[0]
        if method == "GET":
            return {"pulls": lambda: [self.pr], "pulls/7": lambda: self.pr, "pulls/7/reviews": lambda: self.reviews,
                    "pulls/7/files": lambda: self.files, "git/ref/heads/main": lambda: {"object": {"sha": MAIN}},
                    f"compare/{MAIN}...{HEAD}": lambda: {"behind_by": self.behind, "status": "ahead"},
                    f"commits/{HEAD}/check-runs": lambda: {"check_runs": self.checks},
                    f"commits/{HEAD}/statuses": lambda: [{"context": subject.STATUS, "state": self.gate}] if self.gate else [],
                    f"git/ref/{queue.REF}": self._ref, **{f"git/commits/{c}": lambda m=m: {"message": m, "tree": {"sha": "t"}}
                                                          for c, m in self.commits.items()},
                    f"git/commits/{HEAD}": lambda: {"tree": {"sha": "t"}}, f"git/commits/{'c' * 40}": lambda: {"tree": {"sha": "t"}}}[route]()
        if route.endswith("gate.yml/dispatches"):
            self.gate = "success"
            return None
        if method == "PUT" and route == "pulls/7/merge":
            if self.refuse:
                raise queue.ApiError(405, self.refuse)
            self.assert_body = body
            return {"sha": "c" * 40}
        raise AssertionError((method, path))

    def _ref(self):
        if self.ref is None:
            raise queue.ApiError(404, "missing")
        return {"object": {"sha": self.ref}}

    def publish(self, parent, message):
        self.ref = f"{len(self.commits) + 1:040x}"
        self.commits[self.ref] = message
        return self.ref


class RequiredTest(unittest.TestCase):
    """Merging on green means something only if green ran the tests (26 December 2026: 65 modules were missing)."""

    @staticmethod
    def listed(make, variable):
        return set(re.search(rf"(?m)^{variable} = (.*)$", make).group(1).split())

    def test_every_module_runs_somewhere(self):
        make = (subject.ROOT / "Makefile").read_text(encoding="utf-8")
        flows = "".join(p.read_text(encoding="utf-8") for p in (subject.ROOT / ".github/workflows").glob("*.yml"))
        own, scripts = self.listed(make, "OWN_WORKFLOW_TESTS"), self.listed(make, "SCRIPT_TESTS")
        named = set(re.findall(r"tests[./](test_[A-Za-z0-9_]+)", make))
        rest = set(subprocess.run(["make", "-s", "--no-print-directory", "remaining-tests"], cwd=subject.ROOT, check=True,
                                  capture_output=True, text=True).stdout.split())
        modules = {p.stem for p in (subject.ROOT / "tests").glob("test_*.py")}
        self.assertEqual(modules - named - own - scripts, rest)
        self.assertIn("test_qikvrt_auto_merge", rest)
        self.assertEqual({m for m in own if not re.search(rf"\btests[./]{m}\b", flows)}, set())
        self.assertLessEqual(len(own), 8)   # an exception is added deliberately, not by accident


class Decision(unittest.TestCase):
    def test_conflict_free_and_green_is_covered_by_the_owners_own_words(self):
        out = subject.decide(Fake().call, REPO, 7)
        self.assertEqual((out["gate_state"], out["review_basis"], out["head_sha"]), ("success", subject.BASIS, HEAD))
        self.assertFalse(out["independent_native_approval"])

    def test_every_missing_or_unknown_condition_stays_pending(self):
        base = Fake().pr
        cases = {"NOT_AN_OPEN": {"pr": {**base, "draft": True}}, "FOREIGN": {"pr": {**base, "head": {"sha": HEAD, "repo": {"full_name": "x/y"}}}},
                 "NOT_CONFLICT_FREE": {"pr": {**base, "mergeable": False}}, "MERGEABILITY_UNKNOWN": {"pr": {**base, "mergeable": None}},
                 "BEHIND_MAIN": {"behind": 1}, "CHECK_RUNNING s1": {"checks": [check(), check("s1", None, "in_progress")]},
                 "CHECK_NOT_GREEN s1": {"checks": [check(), check("s1", "failure")]}, "REQUIRED_TEST_MISSING": {"checks": [check("s1")]},
                 "CHANGED_PATHS_INCOMPLETE": {"files": []},
                 "CHANGES_REQUESTED": {"reviews": [{"state": "CHANGES_REQUESTED", "commit_id": HEAD, "user": {"type": "User"}}]}}
        for reason, over in cases.items():
            with self.subTest(reason):
                out = subject.decide(Fake(**over).call, REPO, 7)
                self.assertEqual(out["gate_state"], "pending")
                self.assertTrue(out["detail"].startswith(reason), out["detail"])

    def test_required_test_is_observed_whoever_started_it(self):
        for runs, state in (([], "REQUIRED_TEST_MISSING"), ([check(conclusion=None, status="queued")], "REQUIRED_TEST_RUNNING"),
                            ([check(conclusion="failure")], "REQUIRED_TEST_NOT_GREEN"), ([check(app=1)], "REQUIRED_TEST_MISSING"),
                            ([check(), check(conclusion="failure")], "REQUIRED_TEST_NOT_GREEN"), ([check()], "SUCCESS")):
            self.assertEqual(subject.test_state(runs), state)

    def test_what_decides_about_merging_keeps_its_explicit_approval(self):
        for path in ("policy/a.json", ".github/CODEOWNERS", "AI", "LICENSE.md", "LICENSES/x.txt", "tools/qikvrt_auto_merge.py",
                     ".github/workflows/qikvrt_required_review_gate.yml", "state/authorization/delegations/x.json"):
            with self.subTest(path):
                self.assertTrue(subject.decide(Fake(files=[{"filename": path}]).call, REPO, 7)["detail"].startswith("EXPLICIT_APPROVAL_FOR"))
        moved = [{"filename": "docs/x", "previous_filename": "policy/a.json"}]
        self.assertEqual(subject.decide(Fake(files=moved).call, REPO, 7)["gate_state"], "pending")
        self.assertFalse(subject.explicit_only("tools/AI_x.py"))

    def test_withdrawn_or_altered_rule_authorizes_nothing(self):
        original = json.loads((ROOT / subject.RULE_FILE).read_text())
        for change in ({"state": "REVOKED"}, {"source_instruction": {"text": "anything", "sha256": "0"}}):
            with self.subTest(change), tempfile.TemporaryDirectory() as directory:
                target = pathlib.Path(directory) / subject.RULE_FILE
                target.parent.mkdir(parents=True)
                target.write_text(json.dumps({"conditional_merge_decision": {**original["conditional_merge_decision"], **change}}))
                with self.assertRaisesRegex(ValueError, "STANDING_RULE_NOT_ACTIVE"):
                    subject.decide(Fake().call, REPO, 7, root=pathlib.Path(directory))


class AfterTheMerge(unittest.TestCase):
    def test_everything_a_push_would_have_started_is_started(self):
        """A merge with GITHUB_TOKEN raises no push event; without this main has no test run of its own."""
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/qikvrt_auto_merge.yml").read_text(encoding="utf-8")
        for workflow in ("qikvrt_self_development.yml", "qikvrt_backlog_executor.yml", "qikvrt_ci.yml"):
            step = next(s for s in text.split("      - name: ") if f"{workflow}/dispatches" in s)
            self.assertIn("steps.merge.outputs.merged == 'true'", step)
            self.assertIn("-f ref=main", step)


class OneSlot(unittest.TestCase):
    def test_only_the_merge_step_may_hold_the_single_slot_for_long(self):
        """The workflow runs one at a time and never cancels the running one. A step that hangs holds
        every later merge back (28.12.2026: checkout hung for 36 minutes, run 52280218496)."""
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/qikvrt_auto_merge.yml").read_text(encoding="utf-8")
        self.assertIn("cancel-in-progress: false", text)
        steps = text.split("    steps:\n", 1)[1].split("\n      - ")
        self.assertEqual(len(steps), 5)
        for step in steps:
            limited = "\n        timeout-minutes: 5\n" in "\n" + step
            self.assertEqual(limited, "qikvrt_auto_merge.py execute" not in step, step.splitlines()[0])


class Execution(unittest.TestCase):
    def test_gate_first_then_one_head_bound_merge_through_the_queue(self):
        api = Fake()
        out = subject.execute(api, REPO, wait=lambda s: None)
        self.assertEqual((out["state"], out["pull_request"], out["merge_commit"]), ("MERGED", 7, "c" * 40))
        self.assertEqual(api.assert_body, {"sha": HEAD, "merge_method": "merge"})
        writes = [c for c in api.calls if c[0] != "GET"]
        self.assertEqual([w[1].rsplit("/", 1)[-1] for w in writes], ["dispatches", "merge"])
        self.assertIsNone(queue.read(api)[1]["lease"])

    def test_refusal_by_the_ruleset_is_named_and_the_place_given_back(self):
        api = Fake(refuse='Required status check "test" is expected.', gate="success")
        out = subject.execute(api, REPO, wait=lambda s: None)
        self.assertEqual(out["state"], "NOTHING_READY")
        self.assertIn("is expected", out["seen"]["7"])
        state = queue.read(api)[1]
        self.assertEqual((state["lease"], state["queue"]), (None, []))

    def test_outdated_or_silent_gate_merges_nothing(self):
        old = Fake()
        old.pr["base"]["sha"] = "d" * 40
        self.assertEqual(subject.execute(old, REPO, wait=lambda s: None), {"state": "NOTHING_READY", "seen": {}})
        silent = Fake()
        real = silent.call
        with mock.patch.object(silent, "call", lambda m, p, b=None: None if m == "POST" else real(m, p, b)):
            self.assertEqual(subject.execute(silent, REPO, wait=lambda s: None)["seen"]["7"], "GATE_DID_NOT_ANSWER")

    def test_someone_elses_place_in_the_queue_is_respected(self):
        api = Fake(gate="success")
        queue.transact(api, lambda s, now: queue.enqueue(s, now, 3))
        with mock.patch.object(queue, "_pr_open", return_value=True), mock.patch.object(queue, "_pr_conflicted", return_value=False):
            self.assertEqual(subject.execute(api, REPO, wait=lambda s: None)["seen"]["7"], "WAITS_BEHIND_PR_3")

    def test_a_conflicted_pull_request_keeps_its_place_but_holds_nobody_up(self):
        api = Fake(gate="success")
        queue.transact(api, lambda s, now: queue.enqueue(s, now, 3))
        with mock.patch.object(queue, "_pr_open", return_value=True), \
                mock.patch.object(queue, "_pr_conflicted", side_effect=lambda a, n: n == 3):
            self.assertEqual(subject.execute(api, REPO, wait=lambda s: None)["state"], "MERGED")
        self.assertEqual([e["pr"] for e in queue.read(api)[1]["queue"]], [3])


if __name__ == "__main__":
    unittest.main()
