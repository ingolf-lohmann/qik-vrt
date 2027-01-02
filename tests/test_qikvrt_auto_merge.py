# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The Owner's standing rule: conflict-free and green is merged once; everything unknown is not."""
import json
import os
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
        # main as the repository leaves it after a merge of its own: its test run and the executor's wake exist
        self.tests_of_main, self.wakes, self.main_commit = 1, 1, {"author": {"login": "github-actions[bot]"}, "parents": [1, 2]}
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
                    "actions/workflows/qikvrt_ci.yml/runs": lambda: {"total_count": self.tests_of_main},
                    "actions/workflows/qikvrt_backlog_executor.yml/runs": lambda: {"total_count": self.wakes},
                    f"commits/{MAIN}": lambda: self.main_commit,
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
                     "tools/qikvrt_source_candidate.py", "src/qikvrt_effect_ack.py", "tools/qikvrt_integrity.py",
                     "tests/test_qikvrt_auto_merge.py", "tests/test_repair_candidate_preflight.py",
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
        for workflow in ("qikvrt_self_development.yml", "qikvrt_backlog_executor.yml", "qikvrt_workflow_executor.yml", "qikvrt_ci.yml"):
            step = next(s for s in text.split("      - name: ") if f"{workflow}/dispatches" in s)
            self.assertIn("steps.merge.outputs.merged == 'true'", step)
            self.assertIn("-f ref=main", step)


class OneSlot(unittest.TestCase):
    """The workflow runs one at a time and never cancels the running one: what holds its slot holds every merge."""

    TEXT = (Path(__file__).resolve().parents[1] / ".github/workflows/qikvrt_auto_merge.yml").read_text(encoding="utf-8")

    def steps(self):
        return self.TEXT.split("    steps:\n", 1)[1].split("\n      - ")

    @staticmethod
    def limit(step):
        found = re.search(r"(?m)^ {8}timeout-minutes: (\d+)", "\n" + step)
        return int(found.group(1)) if found else None

    @staticmethod
    def condition(step):
        found = re.search(r"(?m)^ {8}if: (.*)$", step)
        return found.group(1) if found else None

    def test_every_step_fails_on_its_own_limit_before_the_job_is_cancelled(self):
        """28.12.2026: a checkout hung for 36 minutes (run 52280218496). A step over its limit fails, and a
        failed run is read and named; a job over its limit is cancelled, and that is read by nobody."""
        self.assertIn("cancel-in-progress: false", self.TEXT)
        job = int(re.search(r"(?m)^ {4}timeout-minutes: (\d+)", self.TEXT).group(1))
        limits = [self.limit(step) for step in self.steps()]
        self.assertEqual(limits, [5, 75, 5, 5, 5, 5])
        self.assertIn("qikvrt_auto_merge.py execute", self.steps()[1])
        self.assertLessEqual(sum(limits) + 5, job)      # room for what GitHub does before and after the steps

    def test_what_follows_a_merge_runs_although_the_merge_step_ended_with_a_hold(self):
        checkout, merge, develop, wake, intake, test = self.steps()
        self.assertIsNone(self.condition(checkout))
        self.assertIsNone(self.condition(merge))                 # without the checkout there is nothing to run
        self.assertEqual(self.condition(develop), "${{ !cancelled() && steps.merge.outputs.merged == 'true' }}")
        self.assertEqual(self.condition(wake), "${{ !cancelled() && (steps.merge.outputs.merged == 'true' "
                                               "|| steps.merge.outputs.owed_executor == 'true' "
                                               "|| steps.merge.outputs.owed_ci == 'true') }}")
        for name in ("merged", "owed_executor", "owed_main"):       # what the step's own script decides on
            self.assertIn(f"          {name.upper()}: ${{{{ steps.merge.outputs.{name} }}}}\n", wake)
        self.assertEqual(self.condition(intake), "${{ !cancelled() && (steps.merge.outputs.merged == 'true' "
                                                 "|| steps.merge.outputs.owed_executor == 'true') }}")
        self.assertEqual(self.condition(test), "${{ !cancelled() && steps.wake.outcome != 'failure' && "
                                               "(steps.merge.outputs.merged == 'true' || steps.merge.outputs.owed_ci == 'true') }}")

    def decided(self, step, outputs, merge="success", wake=None):
        """The step's condition as this repository reads it: unset outputs are empty, no run is cancelled."""
        text = self.condition(step)[4:-3].replace("!cancelled()", "True").replace("&&", "and").replace("||", "or")
        text = re.sub(r"steps\.merge\.outputs\.(\w+)", lambda m: repr(outputs.get(m.group(1), "")), text)
        return eval(text.replace("steps.merge.outcome", repr(merge)).replace("steps.wake.outcome", repr(wake)), {})

    WAKE = f"api -X POST repos/{REPO}/actions/workflows/qikvrt_backlog_executor.yml/dispatches -f ref=main -f inputs[origin]=77"
    READ = f"api repos/{REPO}/git/ref/heads/main --jq .object.sha"

    def wake_step(self, outputs, now=MAIN, post_fails=False):
        """The wake step's own script, run as the runner runs it, with a gh that writes down what it is asked.
        now is the main it reads; an empty one cannot be read."""
        script = re.search(r"(?m)^ {8}run: \|\n((?: {10}.*(?:\n|$))+)", self.steps()[3]).group(1)
        script = "\n".join(line[10:] for line in script.splitlines())
        with tempfile.TemporaryDirectory() as folder:
            gh = Path(folder) / "gh"
            gh.write_text('#!/bin/sh\necho "$*" >> "$ASKED"\ncase "$*" in\n  *"-X POST"*) [ -z "$POST_FAILS" ] ;;\n'
                          '  *git/ref/heads/main*) [ -n "$NOW" ] && echo "$NOW" ;;\nesac\n', encoding="utf-8")
            gh.chmod(0o755)
            env = {"PATH": folder + os.pathsep + os.environ["PATH"], "ASKED": str(Path(folder) / "asked"), "NOW": now,
                   "POST_FAILS": "1" if post_fails else "", "GITHUB_REPOSITORY": REPO, "GITHUB_RUN_ID": "77",
                   "MERGED": outputs.get("merged", ""), "OWED_EXECUTOR": outputs.get("owed_executor", ""),
                   "OWED_MAIN": outputs.get("owed_main", "")}
            done = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, text=True, timeout=60)
            asked = Path(env["ASKED"])
            return done.returncode, asked.read_text(encoding="utf-8").splitlines() if asked.exists() else []

    def follow_ups(self, outputs, merge="success", now=MAIN, post_fails=False):
        """What one run starts after its merge step: the three conditions as written, the wake step's script as run."""
        _, _, develop, wake, _, test = self.steps()
        started, outcome = ["develop"] if self.decided(develop, outputs, merge) else [], "skipped"
        if self.decided(wake, outputs, merge):
            code, asked = self.wake_step(outputs, now, post_fails)
            outcome = "success" if code == 0 else "failure"
            started += ["wake"] if code == 0 and self.WAKE in asked else []
        return started + (["test"] if self.decided(test, outputs, merge, outcome) else [])

    def test_the_wake_step_asks_whether_main_moved_only_when_nothing_else_says_to_wake(self):
        self.assertNotRegex(self.TEXT, r"(?m)^\s*(shell|defaults):")      # the runner's own bash -e: a failed read ends the step
        new, only_the_test = "9" * 40, {"merged": "false", "owed_executor": "false", "owed_main": MAIN}
        self.assertEqual(self.wake_step({"merged": "true", "owed_executor": "false", "owed_main": MAIN}), (0, [self.WAKE]))
        self.assertEqual(self.wake_step({"owed_executor": "true", "owed_main": MAIN}), (0, [self.WAKE]))
        self.assertEqual(self.wake_step(only_the_test), (0, [self.READ]))                     # the same main: woken before
        self.assertEqual(self.wake_step(only_the_test, now=new), (0, [self.READ, self.WAKE]))  # another main: nobody woke it
        self.assertEqual(self.wake_step({"owed_main": MAIN}, now=new), (0, [self.READ, self.WAKE]))    # the run never said merged
        code, asked = self.wake_step(only_the_test, now="")
        self.assertEqual((code != 0, asked), (True, [self.READ]))                             # not read: the step fails, nothing starts
        code, asked = self.wake_step(only_the_test, now=new, post_fails=True)
        self.assertEqual((code != 0, asked), (True, [self.READ, self.WAKE]))

    def test_what_starts_after_the_merge_step_in_every_case_it_can_end_in(self):
        yes, no, new = "true", "false", "9" * 40
        nothing = {"owed_executor": no, "owed_ci": no, "owed_main": MAIN, "merged": no}
        both, only_the_test = {**nothing, "owed_executor": yes, "owed_ci": yes}, {**nothing, "owed_ci": yes}
        self.assertEqual(self.follow_ups(nothing), [])
        self.assertEqual(self.follow_ups({**nothing, "merged": yes}), ["develop", "wake", "test"])
        self.assertEqual(self.follow_ups({**nothing, "merged": yes}, merge="failure"), ["develop", "wake", "test"])   # merged, then a hold
        self.assertEqual(self.follow_ups({**nothing, "merged": yes}, post_fails=True), ["develop"])       # no evidence without the wake
        self.assertEqual(self.follow_ups(both), ["wake", "test"])
        self.assertEqual(self.follow_ups(both, post_fails=True), [])
        self.assertEqual(self.follow_ups({**both, "merged": yes}), ["develop", "wake", "test"])           # once each, for the new main
        self.assertEqual(self.follow_ups(only_the_test), ["test"])                                        # woken before; main is the same
        # However the merge step ends and however often the test request fails: the same main is not woken again
        # (fourth review, N4-1). No run of this workflow is a clock for the executor.
        self.assertEqual(self.follow_ups(only_the_test, merge="failure"), ["test"])
        without_a_word = {key: value for key, value in only_the_test.items() if key != "merged"}
        self.assertEqual(self.follow_ups(without_a_word, merge="failure"), ["test"])
        # main moved while the run worked, and its test must not be started without its wake, or that main would
        # count as paid: the run merged and ended before it could say so (third review, N3-1) ...
        self.assertEqual(self.follow_ups(without_a_word, merge="failure", now=new), ["wake", "test"])
        self.assertEqual(self.follow_ups(without_a_word, merge="failure", now=new, post_fails=True), [])
        # ... or another workflow merged with the repository's token meanwhile (fourth review, N4-3).
        self.assertEqual(self.follow_ups(only_the_test, now=new), ["wake", "test"])
        self.assertEqual(self.follow_ups(only_the_test, now=""), [])          # main not read: nothing starts, the next run reads again
        self.assertEqual(self.follow_ups({**only_the_test, "owed_main": ""}), ["wake", "test"])   # unknown what was read: towards the wake
        self.assertEqual(self.follow_ups({}, merge="failure"), [])            # nothing read, nothing started
        self.assertEqual(self.follow_ups({}, merge="skipped"), [])            # the checkout failed

    INTAKE = f"api -X POST repos/{REPO}/actions/workflows/qikvrt_workflow_executor.yml/dispatches -f ref=main -f inputs[task_mode]=executor"

    def intake_step(self, changed, now=MAIN, files_fail=False, workflow=None):
        """The intake step's own script, run as the runner runs it, against the push paths the workflow really has."""
        script = re.search(r"(?m)^ {8}run: \|\n((?: {10}.*(?:\n|$))+)", self.steps()[4]).group(1)
        script = "\n".join(line[10:] for line in script.splitlines())
        name = ".github/workflows/qikvrt_workflow_executor.yml"
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / name).parent.mkdir(parents=True)
            (Path(folder) / name).write_text((ROOT / name).read_text(encoding="utf-8") if workflow is None else workflow, encoding="utf-8")
            gh = Path(folder) / "gh"
            gh.write_text('#!/bin/sh\necho "$*" >> "$ASKED"\ncase "$*" in\n  *"-X POST"*) ;;\n'
                          '  *git/ref/heads/main*) [ -n "$NOW" ] && echo "$NOW" ;;\n'
                          '  *"commits/$NOW?"*) [ -z "$FILES_FAIL" ] && printf "%s" "$CHANGED" ;;\nesac\n', encoding="utf-8")
            gh.chmod(0o755)
            env = {"PATH": folder + os.pathsep + os.environ["PATH"], "ASKED": str(Path(folder) / "asked"), "NOW": now,
                   "CHANGED": "\n".join(changed), "FILES_FAIL": "1" if files_fail else "", "GITHUB_REPOSITORY": REPO}
            done = subprocess.run(["bash", "-e", "-c", script], env=env, cwd=folder, capture_output=True, text=True, timeout=60)
            asked = Path(env["ASKED"])
            return done.returncode, [a for a in (asked.read_text(encoding="utf-8").splitlines() if asked.exists() else []) if "POST" in a]

    def test_the_intake_is_woken_once_by_what_its_own_push_paths_name_and_by_nothing_else(self):
        """30.12.2026: #1065 changed the contract, the repository merged it, and the workflow reading it did not run."""
        of_1065 = ["REPOSITORY_FILE_MANIFEST.json", "SHA256SUMS.txt", "state/autonomy/WORKFLOW_EXECUTOR_MESH_CONTRACT_V1.json",
                   "tests/test_qikvrt_workflow_executor_mesh_contract.py", "tools/qikvrt_workflow_executor.py"]
        self.assertEqual(self.intake_step(of_1065), (0, [self.INTAKE]))
        self.assertEqual(self.intake_step(["personal/ingolf-lohmann/reminders/a/b.json"]), (0, [self.INTAKE]))     # a ** entry
        self.assertEqual(self.intake_step(["docs/AI", "AI_CONTEXT.json", "tools/x.py", "AI.md"]), (0, []))      # whole paths only
        self.assertEqual(self.intake_step([]), (0, []))

    def test_an_intake_that_cannot_be_judged_starts_nothing_and_is_a_failed_step(self):
        contract = ["state/autonomy/WORKFLOW_EXECUTOR_MESH_CONTRACT_V1.json"]
        for unread in ({"now": ""}, {"files_fail": True}, {"workflow": "on:\n  workflow_dispatch:\njobs:\n"}):
            code, posted = self.intake_step(contract, **unread)
            self.assertEqual((code != 0, posted), (True, []), unread)

    def test_a_failed_intake_step_does_not_hold_up_the_test_of_main(self):
        self.assertNotIn("        id:", self.steps()[4])        # no condition can name it
        self.assertLess(self.TEXT.index("qikvrt_workflow_executor.yml/dispatches"), self.TEXT.index("qikvrt_ci.yml/dispatches"))

    def test_the_test_of_main_is_the_evidence_and_is_started_last_and_not_after_a_failed_wake(self):
        """owed() reads the test run as the sign that the wake was given. That holds only in this order."""
        wake, test = self.TEXT.index("qikvrt_backlog_executor.yml/dispatches"), self.TEXT.index("qikvrt_ci.yml/dispatches")
        self.assertLess(self.TEXT.index("qikvrt_self_development.yml/dispatches"), wake)
        self.assertLess(wake, test)
        self.assertIn("        id: wake\n", self.steps()[3])
        self.assertIn("steps.wake.outcome != 'failure'", self.steps()[5])

    def test_the_tool_only_reads_what_is_owed_and_starts_none_of_it(self):
        """Who starts the executor stays written in the workflow, where the Owner's two guards read it."""
        source = (Path(__file__).resolve().parents[1] / "tools/qikvrt_auto_merge.py").read_text(encoding="utf-8")
        self.assertEqual((source.count("/dispatches"), source.count("qikvrt_required_review_gate.yml/dispatches")), (1, 1))
        self.assertEqual(source.count('"POST"'), 1)             # that one request; everything else it sends is a read or the merge

    def test_the_slot_is_shared_with_no_other_workflow(self):
        """Whatever holds the merge slot holds merges only: the executor, the synchronisation and the tests run on."""
        folder = Path(__file__).resolve().parents[1] / ".github/workflows"
        others = [f.name for f in folder.glob("*.yml") if f.name != "qikvrt_auto_merge.yml"
                  and re.search(r"(?m)^\s*group:\s*qikvrt-auto-merge", f.read_text(encoding="utf-8"))]
        self.assertEqual(others, [])


class Debt(unittest.TestCase):
    """What a merge owes the new main is read from the repository, so no ended run can take it along."""

    def reads(self, api):
        return [path for method, path in api.calls if method == "GET"]

    def test_a_main_with_its_test_run_is_owed_nothing_and_costs_one_read(self):
        api = Fake()
        self.assertEqual(subject.owed(api.call, MAIN), {"executor": False, "ci": False, "because": "MAIN_HAS_ITS_TEST_RUN"})
        self.assertEqual(self.reads(api), [f"actions/workflows/qikvrt_ci.yml/runs?branch=main&head_sha={MAIN}&per_page=1"])

    def test_a_merge_by_the_repository_without_its_test_run_is_owed_both(self):
        api = Fake(tests_of_main=0, wakes=0)
        self.assertEqual(subject.owed(api.call, MAIN), {"executor": True, "ci": True, "because": "MERGE_WITHOUT_ITS_TEST_RUN"})
        self.assertIn(f"actions/workflows/qikvrt_backlog_executor.yml/runs?head_sha={MAIN}&event=workflow_dispatch&per_page=1", self.reads(api))

    def test_the_executor_is_owed_once_per_main_however_often_the_test_cannot_be_started(self):
        api = Fake(tests_of_main=0, wakes=1)            # woken at this main already; the test still missing
        for _ in range(10):
            self.assertEqual((subject.owed(api.call, MAIN)["executor"], subject.owed(api.call, MAIN)["ci"]), (False, True))

    def test_what_a_person_pushed_owes_nothing(self):
        for commit in ({"author": {"login": "ingolf-lohmann"}, "parents": [1, 2]},      # merged by a person: a push event
                       {"author": {"login": subject.BOT}, "parents": [1]},              # no merge
                       {"author": None, "parents": [1, 2]}, {}):
            with self.subTest(commit=commit):
                api = Fake(tests_of_main=0, wakes=0, main_commit=commit)
                self.assertEqual(subject.owed(api.call, MAIN), {"executor": False, "ci": False, "because": "NOT_A_MERGE_BY_THE_REPOSITORY"})

    def test_an_unknown_count_starts_nothing(self):
        for api in (Fake(tests_of_main=None), Fake(tests_of_main=0, wakes=None), Fake(tests_of_main=0, wakes="0"),
                    Fake(tests_of_main=0, wakes=False)):
            debt = subject.owed(api.call, MAIN)
            self.assertEqual((debt["executor"], debt["ci"]), (False, False), debt)     # never the test without knowing of the wake

    def test_a_body_that_is_no_json_stops_no_merge_either(self):
        api = Fake(gate="success")
        real = api.call

        def call(method, path, body=None):
            if path.startswith("actions/workflows/qikvrt_ci.yml/runs"):
                raise ValueError("Expecting value: line 1 column 1 (char 0)")
            return real(method, path, body)
        with mock.patch.object(api, "call", call):
            out = subject.execute(api, REPO, wait=lambda s: None)
        self.assertEqual((out["state"], out["owed"]["because"][:23]), ("MERGED", "NOT_MEASURED ValueError"))

    def test_reading_the_debt_stops_no_merge_and_writes_nothing(self):
        api = Fake(tests_of_main=0, wakes=0)
        real = api.call

        def call(method, path, body=None):
            if path.startswith("actions/workflows/qikvrt_ci.yml/runs"):
                api.calls.append((method, path))
                raise queue.ApiError(502, "bad gateway")
            return real(method, path, body)
        with mock.patch.object(api, "call", call):
            out = subject.execute(api, REPO, wait=lambda s: None)
        self.assertEqual(out["state"], "MERGED")
        self.assertTrue(out["owed"]["because"].startswith("NOT_MEASURED ApiError"))
        self.assertEqual([path.rsplit("/", 1)[-1] for method, path in api.calls if method != "GET"], ["dispatches", "merge"])
        self.assertEqual([path for method, path in api.calls if method == "POST"],
                         ["actions/workflows/qikvrt_required_review_gate.yml/dispatches"])

    def outputs(self, api, code=0):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "out"
            with mock.patch.object(queue, "GhApi", return_value=api), mock.patch.dict("os.environ", {"GITHUB_OUTPUT": str(output)}), \
                    mock.patch("sys.stdout"), mock.patch("sys.stderr"):
                self.assertEqual(subject.main(["execute", "--repository", REPO]), code)
            return output.read_text(encoding="utf-8").split() if output.exists() else None

    @staticmethod
    def idle(**over):
        """Nothing to merge: the one pull request is a draft, so the run only reads what main is owed."""
        return Fake(pr={"number": 7, "state": "open", "draft": True, "base": {"ref": "main", "sha": MAIN},
                        "head": {"sha": HEAD, "repo": {"full_name": REPO}}}, **over)

    def test_the_debt_reaches_the_workflow_as_step_outputs(self):
        self.assertEqual(self.outputs(self.idle(tests_of_main=0, wakes=0)), ["owed_executor=true", "owed_ci=true", f"owed_main={MAIN}", "merged=false"])
        self.assertEqual(self.outputs(self.idle(tests_of_main=0, wakes=1)), ["owed_executor=false", "owed_ci=true", f"owed_main={MAIN}", "merged=false"])
        self.assertEqual(self.outputs(self.idle()), ["owed_executor=false", "owed_ci=false", f"owed_main={MAIN}", "merged=false"])
        self.assertEqual(self.outputs(Fake(gate="success")), ["owed_executor=false", "owed_ci=false", f"owed_main={MAIN}", "merged=true"])
        # main owes and the same run merges: each key once; the workflow starts everything once, for the new main
        self.assertEqual(self.outputs(Fake(tests_of_main=0, wakes=0, gate="success")), ["owed_executor=true", "owed_ci=true", f"owed_main={MAIN}", "merged=true"])
        self.assertEqual(self.outputs(Fake(tests_of_main=0, wakes=1, gate="success")), ["owed_executor=false", "owed_ci=true", f"owed_main={MAIN}", "merged=true"])

    def test_the_main_handed_over_is_the_one_the_debt_was_read_for_and_nothing_but_a_commit_id(self):
        """The wake step compares it with main as it is then (fifth review: both were right and untested)."""
        api, mains = self.idle(tests_of_main=0, wakes=1), iter([MAIN] + ["9" * 40] * 9)
        real = api.call

        def call(method, path, body=None):
            return {"object": {"sha": next(mains)}} if path == "git/ref/heads/main" else real(method, path, body)
        api.call = call
        self.assertEqual(self.outputs(api), ["owed_executor=false", "owed_ci=true", f"owed_main={MAIN}", "merged=false"])

        def said(debt):
            with tempfile.TemporaryDirectory() as folder, mock.patch.dict("os.environ", {"GITHUB_OUTPUT": str(Path(folder) / "out")}), \
                    mock.patch.object(queue, "GhApi"), mock.patch("sys.stdout"), mock.patch("sys.stderr"), \
                    mock.patch.object(subject, "execute", side_effect=lambda *a, hand_over, **k: hand_over(debt) or {"state": "IDLE"}):
                self.assertEqual(subject.main(["execute", "--repository", REPO]), 0)
                return (Path(folder) / "out").read_text(encoding="utf-8").splitlines()
        for other in ("b" * 39, "b" * 40 + "\n", "b" * 40 + "\nmerged=true", "B" * 40, "", None, True, 7):
            with self.subTest(main=other):      # whatever it is, it adds no line and names no commit
                self.assertEqual(said({"executor": False, "ci": True, "main": other})[:3],
                                 ["owed_executor=false", "owed_ci=true", "owed_main=true" if other is True else "owed_main=false"])
                self.assertEqual(len(said({"executor": False, "ci": True, "main": other})), 4)

    def test_the_debt_is_handed_over_before_anything_else_can_end_the_run(self):
        """A run that reads the debt and then fails on something unrelated still says what main is owed."""
        api = Fake(tests_of_main=0, wakes=0, gate="success")
        real = api.call

        def call(method, path, body=None):
            if path.startswith("pulls/7/files"):
                raise queue.ApiError(502, "bad gateway")
            return real(method, path, body)
        api.call = call
        self.assertEqual(self.outputs(api, code=2), ["owed_executor=true", "owed_ci=true", f"owed_main={MAIN}"])


HEAD8, MERGE7, MERGE8 = "e" * 40, "c" * 40, "f" * 40


class World(Fake):
    """Two ready pull requests on a main that moves when one is merged. `fate` is what happens to the merge of 7."""

    def __init__(self, fate, **over):
        super().__init__(gate="success", **over)
        self.fate, self.puts, self.main, self.blind = fate, [], MAIN, False
        self.prs = {7: self.pr, 8: {**self.pr, "number": 8, "head": {"sha": HEAD8, "repo": {"full_name": REPO}}}}

    def land(self, number, commit):
        self.prs[number] = {**self.prs[number], "state": "closed", "merged": True, "merge_commit_sha": commit}
        self.main, self.tests_of_main, self.wakes = commit, 0, 0      # a merge with GITHUB_TOKEN: nothing starts by itself

    def call(self, method, path, body=None):
        route = path.split("?")[0]
        if method == "PUT":
            self.calls.append((method, path))
            number = int(route.split("/")[1])
            self.puts.append(number)
            if self.prs[number]["head"]["sha"] != body["sha"] or self.main != MAIN:
                raise queue.ApiError(405, "not up to date with main")       # GitHub's strict policy
            if number == 8:
                self.land(8, MERGE8)
                return {"sha": MERGE8}
            if self.fate.startswith("refused"):
                raise queue.ApiError(405, self.fate)
            if self.fate != "lost":
                self.land(7, MERGE7)
            if self.fate == "answered":
                return {"sha": MERGE7}
            if self.fate == "applied, the pull request cannot be read":
                self.blind = True
            raise queue.ApiError({"applied, error after 200": 200, "applied, 502": 502}.get(self.fate), "transport")
        if method != "GET":
            return super().call(method, path, body)
        self.calls.append((method, path))
        if route == "pulls":
            return [p for p in self.prs.values() if p["state"] == "open"]
        if route == "git/ref/heads/main":
            return {"object": {"sha": self.main}}
        if route.startswith("pulls/") and route.count("/") == 1:
            if self.blind and route == "pulls/7":
                raise queue.ApiError(None, "transport")
            return self.prs[int(route.split("/")[1])]
        if route.startswith("compare/"):
            current = route.split("/")[1].split("...")[0] == MAIN == self.main
            return {"behind_by": 0, "status": "ahead"} if current else {"behind_by": 1, "status": "diverged"}
        if route in (f"commits/{MERGE7}", f"commits/{MERGE8}"):
            return {"author": {"login": "github-actions[bot]"}, "parents": [1, 2]}
        if route == f"git/commits/{MERGE7}" and self.fate == "answered" and getattr(self, "tree_unreadable", False):
            raise queue.ApiError(502, "bad gateway")
        if route in (f"git/commits/{HEAD8}", f"git/commits/{MERGE7}", f"git/commits/{MERGE8}"):
            return {"tree": {"sha": "t"}}
        for number in (7, 8):
            head = self.prs[number]["head"]["sha"]
            answers = {f"pulls/{number}/reviews": self.reviews, f"pulls/{number}/files": [{"filename": f"tools/x{number}.py"}],
                       f"commits/{head}/check-runs": {"check_runs": self.checks},
                       f"commits/{head}/statuses": [{"context": subject.STATUS, "state": "success"}]}
            if route in answers:
                return answers[route]
        self.calls.pop()
        return super().call(method, path, body)


class MergeRecovery(unittest.TestCase):
    """The one step without a short limit: its result may stay unknown. It is then read, never repeated, never lost."""

    def run_once(self, world):
        return subject.execute(world, REPO, wait=lambda s: None)

    def test_the_world_merges_seven_when_nothing_goes_wrong(self):
        world = World("answered")
        out = self.run_once(world)
        self.assertEqual((out["state"], out["pull_request"], out["merge_commit"], world.puts), ("MERGED", 7, MERGE7, [7]))

    def test_a_merge_that_happened_without_a_usable_answer_is_read_back_and_counts(self):
        for fate in ("applied, no answer", "applied, 502", "applied, error after 200"):
            with self.subTest(fate=fate):
                world = World(fate)
                out = self.run_once(world)
                self.assertEqual((out["state"], out["pull_request"], out["merge_commit"], out["tree"]), ("MERGED", 7, MERGE7, "t"))
                self.assertEqual(world.puts, [7])                       # sent once, and nothing else merged in this run
                self.assertIsNone(queue.read(world)[1]["lease"])
                self.assertIsNone(subject.unsettled(out))

    def test_an_unconfirmed_merge_is_not_sent_again_and_holds_nobody_back(self):
        world = World("lost")
        out = self.run_once(world)
        self.assertTrue(out["seen"]["7"].startswith(f"MERGE_UNCONFIRMED {queue.UNOBSERVED}"))
        self.assertEqual((out["state"], out["pull_request"], world.puts), ("MERGED", 8, [7, 8]))      # 8 is merged in the same run
        self.assertTrue(subject.unsettled(out).startswith("#7 MERGE_UNCONFIRMED"))                 # and the run is not green

    def test_the_commit_of_githubs_test_merge_on_an_open_pull_request_proves_no_merge(self):
        world = World("lost")
        world.prs[7] = {**world.prs[7], "merge_commit_sha": "9" * 40}      # every open pull request has one
        out = self.run_once(world)
        self.assertTrue(out["seen"]["7"].startswith("MERGE_UNCONFIRMED"), out["seen"])
        self.assertNotEqual(out.get("merge_commit"), "9" * 40)

    def test_a_merge_that_landed_unseen_lets_nothing_be_merged_onto_the_unknown_main(self):
        world = World("applied, the pull request cannot be read")
        out = self.run_once(world)
        self.assertEqual(out["state"], "NOTHING_READY")
        self.assertTrue(out["seen"]["7"].startswith("MERGE_UNCONFIRMED"))
        self.assertEqual(world.puts, [7])                               # 8 is behind the main that moved: never sent
        # the next run reads the debt of exactly this main: merged by the repository, no test run, no wake
        world.blind = False
        again = self.run_once(world)
        self.assertEqual((again["owed"]["executor"], again["owed"]["ci"], world.puts), (True, True, [7]))
        self.assertEqual(again["owed"]["because"], "MERGE_WITHOUT_ITS_TEST_RUN")

    def test_a_merge_whose_tree_cannot_be_read_is_reported_as_merged_with_a_hold(self):
        world = World("answered", tree_unreadable=True)
        out = self.run_once(world)
        self.assertEqual((out["state"], out["pull_request"], out["merge_commit"], out["tree"]), ("MERGED", 7, MERGE7, None))
        self.assertTrue(out["hold"].startswith("TREE_NOT_READ_AFTER_PROMOTION"))
        self.assertEqual(world.puts, [7])
        self.assertIsNone(queue.read(world)[1]["lease"])

    def test_a_refusal_stays_a_refusal_and_the_next_one_is_tried(self):
        world = World("refused: required status check is expected")
        out = self.run_once(world)
        self.assertTrue(out["seen"]["7"].startswith("MERGE_REFUSED"))
        self.assertEqual((out["state"], out["pull_request"]), ("MERGED", 8))
        self.assertIsNone(subject.unsettled(out))

    def finish(self, world):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "out"
            with mock.patch.object(queue, "GhApi", return_value=world), mock.patch.dict("os.environ", {"GITHUB_OUTPUT": str(output)}), \
                    mock.patch("sys.stdout") as stdout, mock.patch("sys.stderr") as stderr:
                code = subject.main(["execute", "--repository", REPO])
                said = ["".join(c.args[0] for c in stream.write.call_args_list if c.args) for stream in (stdout, stderr)]
            return code, output.read_text(encoding="utf-8").split(), said

    def test_a_run_with_an_unsettled_merge_still_hands_over_what_follows_and_then_fails(self):
        for world, merged in ((World("lost"), "true"), (World("answered", tree_unreadable=True), "true"),
                              (World("applied, the pull request cannot be read"), "false")):
            with self.subTest(fate=world.fate):
                code, lines, (_, errors) = self.finish(world)
                self.assertEqual(code, 2)
                self.assertTrue(errors.startswith("HOLD AUTO_MERGE execute: "), errors)
                self.assertEqual(lines, ["owed_executor=false", "owed_ci=false", f"owed_main={MAIN}", f"merged={merged}"])     # written before it fails

    def test_the_observer_names_such_a_run_after_its_hold_whichever_stream_arrives_first(self):
        from tools import qikvrt_failure_tasks
        code, _, (result, hold) = self.finish(World("lost"))
        self.assertEqual(code, 2)
        for log in (result + hold, hold + result):
            self.assertEqual(qikvrt_failure_tasks.cause(log)[:46], "NAMED AUTO_MERGE execute: #7 MERGE_UNCONFIRMED", log[-300:])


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
        out = subject.execute(old, REPO, wait=lambda s: None)
        self.assertEqual((out["state"], out["seen"]), ("NOTHING_READY", {}))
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
