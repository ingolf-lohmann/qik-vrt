# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A failed run becomes a task only with an acceptance test that is red on main for the recorded reason."""
import datetime as dt
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_failure_tasks as subject
from tools import qikvrt_self_development as chain

TOOL = '''import argparse
import json
from tools import lib


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out")
    parser.parse_args()
    try:
        lib.fetch()
    except (OSError, ValueError) as exc:
        print(json.dumps({"state": "BLOCK", "reason": str(exc)}))
        return 2
    return 0
'''
LIB = "class Refused(RuntimeError):\n    pass\n\n\ndef fetch():\n    return 1\n\n\ndef twice(x):\n    return x\n"
CLOCK = "2026-12-26T10:04:02.1234567Z "
CRASHED = """##[group]Run set -euo pipefail
\x1b[36;1mpython3 -B -m tools.tool \\\x1b[0m
\x1b[36;1m  --check --out "$RUNNER_TEMP/x.json" > "$RUNNER_TEMP/log"\x1b[0m
Traceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  File "/home/runner/work/qik-vrt/qik-vrt/tools/tool.py", line 20, in <module>
    raise SystemExit(main())
                     ^^^^^^
  File "/home/runner/work/qik-vrt/qik-vrt/tools/tool.py", line 12, in main
    lib.fetch()
  File "/home/runner/work/qik-vrt/qik-vrt/tools/lib.py", line 6, in fetch
    raise Refused("HTTP 403")
tools.lib.Refused: HTTP 403
##[error]Process completed with exit code 1.
"""


def stamped(text):
    return "".join(CLOCK + line for line in text.splitlines(keepends=True))


class Derivation(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = pathlib.Path(directory.name)
        for path, text in {"tools/tool.py": TOOL, "tools/lib.py": LIB, "tests/test_lib.py": "", "tests/__init__.py": ""}.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)
        (self.root / subject.REPLAY).parent.mkdir(parents=True)
        shutil.copy(ROOT / subject.REPLAY, self.root / subject.REPLAY)

    def record(self, log=CRASHED):
        return {"crash": subject.crash(subject.plain(stamped(log))), "workflow": "w.yml", "run": 7, "at": "2026-12-26T10:04:02Z"}

    def replay(self, tool):
        task = subject.build(self.root, self.record())
        (self.root / "tools/tool.py").write_text(tool)
        return subject.acceptance(self.root, task["acceptance"])

    def test_the_log_names_tool_call_exception_and_arguments(self):
        self.assertEqual(self.record()["crash"], {"module": "tools.tool", "callee_module": "tools.lib", "callee": "fetch",
                                                  "exception": "tools.lib.Refused", "argv": ["--check", "--out", "placeholder"]})

    def test_a_crash_becomes_a_task_that_is_red_on_main(self):
        tasks, rest = subject.derive(self.root, [self.record()])
        self.assertEqual((len(tasks), rest), (1, []))
        task = tasks[0]
        self.assertEqual((task["allowed_paths"], task["focus"]), (["tools/tool.py"], {"tools/tool.py": ["main"]}))
        self.assertIn("written lib.Refused", task["goal"])
        self.assertEqual(task, subject.build(self.root, json.loads(json.dumps(task["derived"]))))      # same on every machine

    def test_only_a_named_and_unsuccessful_end_is_accepted(self):
        named = TOOL.replace("(OSError, ValueError)", "(OSError, ValueError, lib.Refused)")
        self.assertTrue(self.replay(named)[0])
        for wrong, reason in ((TOOL, "ESCAPED"), (named.replace("return 2", "return 0"), "HIDDEN"),
                              (named.replace("str(exc)", "'failed'"), "UNNAMED"),
                              (TOOL.replace("lib.fetch()", "pass"), "NOT_REPLAYABLE")):
            green, output = self.replay(wrong)
            self.assertFalse(green)
            self.assertIn(reason, output)

    def test_a_replay_reaches_neither_network_nor_programs(self):
        for call in ('__import__("socket").create_connection(("127.0.0.1", 9), 1)', '__import__("subprocess").run(["gh", "api", "x"])',
                     '__import__("subprocess").run(["git", "push"])'):
            self.assertIn("NOT_REPLAYABLE", self.replay(TOOL.replace("    try:\n        lib", f"    {call}\n    try:\n        lib"))[1])

    def test_what_cannot_be_replayed_or_is_repaired_is_named_and_not_a_task(self):
        gone = self.record()
        gone["crash"] = {**gone["crash"], "callee": "vanished"}
        self.assertEqual(subject.derive(self.root, [gone])[0], [])
        self.assertIn("NOT_REPLAYABLE", subject.derive(self.root, [gone])[1][0]["result"])
        (self.root / "tools/tool.py").write_text(TOOL.replace("ValueError)", "ValueError, lib.Refused)"))
        self.assertEqual(subject.derive(self.root, [self.record()]), ([], [{"subject": "tools.tool", "result": "FIXED_ON_MAIN"}]))

    def test_the_chain_never_derives_a_change_of_itself_or_of_the_merge_rule(self):
        for tool in ("qikvrt_self_development", "qikvrt_failure_tasks", "qikvrt_auto_merge", "qikvrt_required_review_gate"):
            with self.assertRaisesRegex(ValueError, "PATH_NEEDS_A_PERSON"):
                subject.build(ROOT, {**self.record(), "crash": {**self.record()["crash"], "module": f"tools.{tool}"}})

    def test_a_red_test_becomes_a_task_only_with_the_tool_it_fails_in(self):
        log = ("ERROR: test_twice (tests.test_lib.T.test_twice)\n----\nTraceback (most recent call last):\n"
               '  File "/home/runner/work/qik-vrt/qik-vrt/tests/test_lib.py", line 5, in test_twice\n'
               '  File "/home/runner/work/qik-vrt/qik-vrt/tools/lib.py", line 10, in twice\nTypeError: x\n')
        found = subject.red_test(subject.plain(stamped(log)))
        self.assertEqual(found, {"test": "tests.test_lib.T.test_twice", "path": "tools/lib.py", "function": "twice"})
        (self.root / "tests/test_lib.py").write_text("import unittest\nfrom tools import lib\n\n\nclass T(unittest.TestCase):\n"
                                                     "    def test_twice(self):\n        self.assertEqual(lib.twice(2), 4)\n")
        tasks, _ = subject.derive(self.root, [{"red_test": found, "workflow": "w.yml", "run": 7, "at": "x"}])
        self.assertEqual((tasks[0]["allowed_paths"], tasks[0]["focus"]), (["tools/lib.py"], {"tools/lib.py": ["twice"]}))
        self.assertIsNone(subject.red_test(log.replace("tools/lib.py", "lib/x.py")))   # an assertion alone names no culprit

    def test_causes_are_counted_and_an_exhausted_allowance_is_no_task(self):
        logs = {1: CRASHED, 2: "gh: API rate limit exceeded for installation\n", 3: "BLOCK LIFECYCLE_API_403\n", 4: "", 5: CRASHED}

        def call(path):
            if path.startswith("actions/runs?"):
                self.assertIn("branch=main&status=failure", path)
                return {"total_count": 9, "workflow_runs": [{"id": i, "path": ".github/workflows/w.yml", "created_at": "x"} for i in logs]}
            return {"jobs": [{"id": int(path.split("/")[2]), "conclusion": "failure"}, {"id": 99, "conclusion": "success"}]}
        seen = subject.observe(call, lambda job: stamped(logs[job]), dt.datetime(2026, 12, 26, tzinfo=dt.timezone.utc))
        self.assertEqual(seen["causes"], {"w.yml: CRASH": 2, "w.yml: GITHUB_ALLOWANCE_EXHAUSTED": 1,
                                          "w.yml: NAMED LIFECYCLE_API_403": 1, "w.yml: NO_LOG": 1})
        self.assertEqual([r["run"] for r in seen["records"]], [1])          # the same crash once, the newest run

    def test_a_step_over_its_limit_is_named(self):
        for line in ("##[error]The action 'Run actions/checkout@3d3c42e' has timed out after 5 minutes.\n",
                     "##[error]The action has timed out.\n",
                     "##[error]The job running on runner GitHub Actions 7 has exceeded the maximum execution time of 100 minutes.\n"):
            self.assertEqual(subject.cause(line), "TIMED_OUT", line)
        # only GitHub's own word about a step or a job: a program that reports a timeout keeps its own cause
        self.assertEqual(subject.cause("System.TimeoutException: The operation has timed out.\n"), "NOT_NAMED_IN_THE_LOG")
        self.assertEqual(subject.cause("BLOCK the peer has timed out\n"), "NAMED the peer has timed out")
        self.assertEqual(subject.cause(CRASHED.replace("HTTP 403", "the request has timed out")), "CRASH")

    HUNG = "##[error]The action 'Run actions/checkout' has timed out after 5 minutes.\n"

    def standing(self, runs, success=None, unreadable=False):
        """runs: newest first, (id, created_at, main, log). success: when the workflow last succeeded."""
        asked = []

        def call(path):
            if path.startswith("actions/runs?"):
                return {"total_count": len(runs), "workflow_runs": [
                    {"id": i, "path": ".github/workflows/m.yml", "created_at": at, "head_sha": main} for i, at, main, _ in runs]}
            if path.startswith("actions/workflows/"):
                asked.append(path)
                if unreadable:
                    raise chain.Hold("actions/workflows/m.yml: HTTP 502")
                return {"workflow_runs": [{"created_at": success}] if success else []}
            return {"jobs": [{"id": int(path.split("/")[2]), "conclusion": "failure"}]}
        logs = {i: text for i, _, _, text in runs}
        seen = subject.observe(call, lambda job: logs[job], dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc))
        return seen, asked

    def row(self, *marks, main="a" * 40):
        """One failure per mark, newest first: H hung, R allowance exhausted; five minutes apart, newest at 11:20."""
        logs = {"H": self.HUNG, "R": "gh: API rate limit exceeded\n"}
        count = len(marks)
        return [(count - k, f"2026-12-28T11:{20 - 5 * k:02d}:00Z", main, logs[mark]) for k, mark in enumerate(marks)]

    def test_the_same_failure_on_the_same_main_three_times_in_a_row_is_a_standstill(self):
        seen, asked = self.standing(self.row("H", "H", "H"))
        self.assertEqual(seen["standstills"], [{"workflow": "m.yml", "cause": "TIMED_OUT", "main": "a" * 40, "state": "STANDSTILL",
                                                "failures_in_a_row": 3, "since": "2026-12-28T11:10:00Z", "runs": [3, 2, 1]}])
        self.assertEqual(asked, ["actions/workflows/m.yml/runs?branch=main&status=success&per_page=1"])

    def test_the_row_is_counted_from_the_newest_failure_back_to_the_first_difference_or_success(self):
        seen, _ = self.standing(self.row("H", "H", "H", "R", "H"))                 # an older, different failure ends the row
        self.assertEqual((seen["standstills"][0]["failures_in_a_row"], seen["standstills"][0]["runs"]), (3, [5, 4, 3]))
        seen, _ = self.standing(self.row("H", "H", "H", "H"), success="2026-12-28T11:07:00Z")      # so does a success
        self.assertEqual((seen["standstills"][0]["failures_in_a_row"], seen["standstills"][0]["since"]), (3, "2026-12-28T11:10:00Z"))

    def test_changed_conditions_or_a_success_since_are_no_standstill(self):
        three = self.row("H", "H", "H")
        self.assertEqual(self.standing(three, success="2026-12-28T11:17:00Z")[0]["standstills"], [])   # it worked in between
        self.assertEqual(self.standing(three[:2])[0]["standstills"], [])                              # twice is not yet a row
        moved = [three[0], (2, "2026-12-28T11:15:00Z", "b" * 40, self.HUNG), three[2]]
        seen, asked = self.standing(moved)
        self.assertEqual((seen["standstills"], asked), ([], []))                                      # main moved, and no read
        self.assertEqual(self.standing(self.row("H", "R", "H"))[0]["standstills"], [])                # another cause
        unknown = [(i, at, None, text) for i, at, _, text in three]
        self.assertEqual(self.standing(unknown)[1], [])                                               # an unknown subject is not "unchanged"
        self.assertEqual(self.standing(unknown)[0]["standstills"], [])

    def test_a_standstill_that_cannot_be_measured_is_said_and_costs_nothing_else(self):
        seen, _ = self.standing(self.row("H", "H", "H"), unreadable=True)
        self.assertEqual(seen["standstills"], [{"workflow": "m.yml", "cause": "TIMED_OUT", "main": "a" * 40, "state": "NOT_MEASURED",
                                                "reason": "actions/workflows/m.yml: HTTP 502"}])
        self.assertEqual(seen["causes"], {"m.yml: TIMED_OUT": 3})

    def test_the_chain_hands_the_standstill_on_to_its_report(self):
        runs = self.row("H", "H", "H")

        def call(repository, method, path):
            if path.startswith("actions/runs?"):
                return {"total_count": 3, "workflow_runs": [
                    {"id": i, "path": ".github/workflows/m.yml", "created_at": at, "head_sha": main} for i, at, main, _ in runs]}
            return {"workflow_runs": []} if path.startswith("actions/workflows/") else {"jobs": [{"id": 1, "conclusion": "failure"}]}
        tasks, seen = chain.from_failures(call, "o/r", dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc), log=lambda r, j: self.HUNG)
        self.assertEqual((tasks, seen["standstills"][0]["state"], seen["standstills"][0]["runs"]), ([], "STANDSTILL", [3, 2, 1]))

    def test_an_unreadable_log_says_why(self):
        def call(path):
            return {"total_count": 1, "workflow_runs": [{"id": 1, "path": "a.yml", "created_at": "x"}]} if "?branch" in path \
                else {"jobs": [{"id": 1234567, "conclusion": "failure"}]}

        def log(job):
            raise chain.Hold(f"job {job}: HTTP 410")
        self.assertEqual(subject.observe(call, log, dt.datetime(2026, 12, 26, tzinfo=dt.timezone.utc))["causes"],
                         {"a.yml: LOG_NOT_READABLE job #: HTTP 410": 1})

    def test_the_stored_log_is_read_without_the_credential(self):
        asked = []

        class Opener:
            def open(self, request, timeout):
                asked.append(request)
                raise urllib.error.HTTPError(request.full_url, 302, "Found", {"Location": "https://store.example/log"}, None)

        def store(request, timeout):
            asked.append(request)
            return io.BytesIO(b"text")
        with mock.patch.dict("os.environ", {"GH_TOKEN": "secret"}), mock.patch.object(chain.urllib.request, "urlopen", store):
            self.assertEqual(chain.stored_log("o/r", 5, opener=Opener()), "text")
        self.assertEqual([r.get_header("Authorization") for r in asked], ["Bearer secret", None])

    def test_reading_is_bounded_per_workflow(self):
        read = []

        def call(path):
            if path.startswith("actions/runs?"):
                return {"total_count": 100, "workflow_runs": [{"id": i, "path": "a.yml" if i < 90 else "b.yml", "created_at": "x"} for i in range(100)]}
            read.append(path)
            return {"jobs": []}
        subject.observe(call, lambda job: "", dt.datetime(2026, 12, 26, tzinfo=dt.timezone.utc))
        self.assertEqual(len(read), 2 * subject.PER_WORKFLOW)


class InTheChain(Derivation):
    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def test_selected_verified_published_and_restored_from_its_own_branch(self):
        (self.root / "docs").mkdir()
        (self.root / chain.TASKS).write_text(json.dumps({"schema": chain.SCHEMA, "tasks": []}))
        (self.root / "tools/qikvrt_integrity.py").write_text("")
        for name in chain.GENERATED:
            (self.root / name).write_text("old\n")
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        base = self.git("rev-parse", "HEAD")
        task = subject.derive(self.root, [self.record()])[0][0]
        chosen = chain.select(self.root, {}, 0, derived=[task])
        self.assertEqual((chosen["task"]["id"], chosen["tasks"]), (task["id"], {task["id"]: "OPEN"}))
        later = subject.build(self.root, {**task["derived"], "run": 8, "at": "later"})
        self.assertEqual(chain.branch(self.root, later), chain.branch(self.root, task))   # seen again is not new work
        (self.root / "tools/tool.py").write_text(TOOL.replace("ValueError)", "ValueError, lib.Refused)"))
        with tempfile.TemporaryDirectory() as directory:
            patch, bare = pathlib.Path(directory) / "change.patch", pathlib.Path(directory) / "bare"
            patch.write_text(self.git("diff", "--binary") + "\n")
            self.git("checkout", "-q", ".")
            receipt = chain.verify(self.root, patch, task)
            self.git("reset", "-q", "--hard")
            subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
            self.git("remote", "add", "origin", str(bare))
            bodies = []

            def call(repository, method, path, payload=None):
                bodies.append(payload)
                return [] if method == "GET" else {"number": 5}
            out = chain.publish(self.root, patch, task, receipt, {}, repository="o/r", run="https://github.com/o/r/actions/runs/1", call=call)
            self.assertIn("actions/runs/7", next(b["body"] for b in bodies if b and "body" in b))
            self.git("reset", "-q", "--hard", base)
            self.assertEqual(chain.restore(self.root, out["branch"]), task)
            self.git("push", "-q", "origin", f"{out['head']}:refs/heads/qikvrt-self/f-other")
            self.assertIsNone(chain.restore(self.root, "qikvrt-self/f-other"))            # a record counts only on its own branch

    def test_unreadable_failures_stop_no_other_work(self):
        def refuse(*_):
            raise chain.Hold("403")
        self.assertEqual(chain.from_failures(refuse, "o/r", dt.datetime.now(dt.timezone.utc)), ([], {"state": "NOT_MEASURED", "reason": "403"}))

    def test_the_model_job_hands_over_no_task(self):
        text = (ROOT / ".github/workflows/qikvrt_self_development.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("QIKVRT_DERIVED: ${{ needs.select.outputs.derived }}"), 2)
        self.assertNotIn("QIKVRT_DERIVED", text.split("\n  propose:\n")[1].split("\n  verify:\n")[0])


if __name__ == "__main__":
    unittest.main()
