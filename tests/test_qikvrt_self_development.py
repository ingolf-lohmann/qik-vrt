# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The credential-free producer: only a bounded, red-to-green, twice observed change is published."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_local_model as model
from tools import qikvrt_self_development as chain

TEST = "import pathlib, sys\nsys.exit('return 2' not in pathlib.Path('tools/x.py').read_text())\n"


class Fixture(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root, self.out = pathlib.Path(directory.name) / "repo", pathlib.Path(directory.name) / "out"
        self.out.mkdir()
        for path, text in {"tools/x.py": "import os\n\n\ndef f():\n    return 1\n\n\ndef g():\n    return 9\n",
                           "tools/y.py": "Y = 1\n", "self_development/acceptance/t.py": TEST,
                           "tools/qikvrt_integrity.py": "",
                           chain.TASKS: json.dumps({"schema": chain.SCHEMA, "tasks": [
                               {"id": "T", "title": "t", "goal": "f returns 2", "allowed_paths": ["tools/x.py"],
                                "importance": 3, "importance_reason": "r",
                                "acceptance_test": "self_development/acceptance/t.py"}]}),
                           **{g: "old\n" for g in chain.GENERATED}}.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
        self.task = chain.load(self.root)[0]

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True).stdout

    def patch(self, changes, name="change.patch"):
        for path, text in changes.items():
            (self.root / path).write_text(text)
        self.git("add", "-A")
        out = self.out / name
        out.write_text(self.git("diff", "--cached", "--binary", "HEAD"))
        self.git("reset", "-q", "--hard")
        return out

    def good(self):
        return self.patch({"tools/x.py": (self.root / "tools/x.py").read_text().replace("return 1", "return 2")})


def reply(search="    return 1", replace="    return 2", path="tools/x.py"):
    return json.dumps({"explanation": "e", "edits": [{"path": path, "search": search, "replace": replace}]})


class Proposal(Fixture):
    def test_refused_and_red_rounds_are_undone_until_one_is_green(self):
        base = (self.root / "tools/x.py").read_bytes()
        replies = ["no json", reply(search="    return"), reply(replace="    return 3"), reply()]
        seen = []

        def ask(messages):
            self.assertEqual((self.root / "tools/x.py").read_bytes(), base)   # every round starts from the base
            seen.append(messages[-1]["content"])
            return replies[len(seen) - 1]
        result = model.propose(self.root, self.task, ask)
        self.assertEqual((result["state"], result["changed"], len(result["rounds"])), ("PROPOSED", ["tools/x.py"], 4))
        self.assertIn("SEARCH_TEXT_OCCURS_2_TIMES", seen[2])
        self.assertIn("return 2", (self.root / "tools/x.py").read_text())

    def test_without_a_green_round_nothing_remains(self):
        base = (self.root / "tools/x.py").read_bytes()
        result = model.propose(self.root, self.task, lambda messages: reply(replace="    return 3"))
        self.assertEqual((result["state"], len(result["rounds"])), ("HOLD", model.MAX_ROUNDS))
        self.assertEqual((self.root / "tools/x.py").read_bytes(), base)

    def test_paths_outside_the_task_are_refused_even_if_the_task_allows_them(self):
        for path in ("tools/y.py", "../x.py", "/etc/passwd", "self_development/acceptance/t.py"):
            with self.subTest(path=path), self.assertRaises(model.ProposalHold):
                model.apply_edits(self.root, json.loads(reply(path=path))["edits"], ["tools/x.py"])
        for path in ("tests/a.py", ".github/workflows/a.yml", "policy/a.json", "tools/qikvrt_self_development.py", "AI"):
            self.assertFalse(model.permitted(path, [path]), path)

    def test_acceptance_sees_no_credential(self):
        with mock.patch.dict("os.environ", {"GH_TOKEN": "x", "ANTHROPIC_API_KEY": "x", "ACTIONS_RUNTIME_TOKEN": "x"}):
            green, output = model.acceptance(self.root, [sys.executable, "-c", "import os; print(sorted(k for k in os.environ if 'TOKEN' in k or 'KEY' in k))"])
        self.assertEqual((green, output.strip()), (True, "[]"))

    def test_excerpt_is_byte_exact_and_names_must_exist(self):
        text = (self.root / "tools/x.py").read_text()
        shown = model.excerpt(text, ["f"])
        self.assertIn("def f():\n    return 1\n", shown)
        self.assertNotIn("def g", shown)
        with self.assertRaises(model.ProposalHold):
            model.excerpt(text, ["missing"])


class Chain(Fixture):
    def test_select_takes_red_unpublished_tasks_only(self):
        name = chain.branch(self.root, self.task)
        self.assertEqual(chain.select(self.root, {}, 7)["task"]["branch"], name)
        self.assertIsNone(chain.select(self.root, {}, 7, refresh_only=True)["task"])   # a main move starts no task
        for state in ("closed", "none"):    # a closed pull request is a decision, not an outdated one
            self.assertEqual(chain.select(self.root, {name: state}, 0),
                             {"tasks": {"T": "PUBLISHED_" + state.upper()}, "task": None, "more": False, "ranking": []})
        (self.root / "tools/x.py").write_text("def f():\n    return 2\n")
        self.assertEqual(chain.select(self.root, {name: "open"}, 0), {"tasks": {"T": "FULFILLED"}, "task": None, "more": False, "ranking": []})

    def test_outdated_pull_request_is_brought_to_the_new_main_without_a_model(self):
        opened = lambda r, m, path, p=None: [] if m == "GET" else {"number": 5, "html_url": "u"}
        first, _ = self.published(opened)
        name = first["branch"]
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertEqual(chain.select(self.root, {name: "open"}, 0)["tasks"], {"T": "PUBLISHED_OPEN"})
        (self.root / "tools/y.py").write_text("Y = 2\n")            # main moves on
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "main moves")
        main = self.git("rev-parse", "HEAD").strip()
        chosen = chain.select(self.root, {name: "open"}, 0)
        self.assertEqual(chosen["tasks"], {"T": "BEHIND_MAIN"})
        self.assertEqual(chain.select(self.root, {name: "open"}, 0, refresh_only=True)["task"]["branch"], name)
        self.assertTrue(chain.applies(self.root, chosen["task"]["refresh"]))
        patch = self.out / "refresh.patch"
        patch.write_text(chosen["task"]["refresh"])
        receipt = chain.verify(self.root, patch, self.task)
        self.git("reset", "-q", "--hard")
        calls = []

        def call(repository, method, path, payload=None):
            calls.append((method, path.split("?")[0]))
            return [{"state": "open", "number": 5}] if method == "GET" else {}
        again = chain.publish(self.root, patch, self.task, receipt, {}, repository="o/r", run="r", call=call)
        self.assertEqual((again["state"], again["pull_request"]), ("PULL_REQUEST_UPDATED", 5))
        self.assertNotIn(("POST", "pulls"), calls)
        parents = self.git("rev-list", "--parents", "-n1", again["head"]).split()[1:]
        self.assertEqual(parents, [first["head"], main])              # fast-forward of the same pull request
        self.assertEqual(self.git("diff", "--name-only", main, again["head"]).split(),
                         ["self_development/retained/T.json", "tools/x.py"])
        self.git("reset", "-q", "--hard", main)
        self.assertEqual(chain.select(self.root, {name: "open"}, 0)["tasks"], {"T": "PUBLISHED_OPEN"})

    def test_order_follows_importance_times_measured_urgency(self):
        tasks = [{"id": i, "importance": n, "importance_reason": "r", **({"signal": s} if s else {})}
                 for i, n, s in (("A", 3, None), ("B", 5, "w"), ("C", 3, "v"), ("D", 5, None), ("E", 1, "w"))]
        ranked = chain.rank(tasks, {"w": 444, "v": 7})
        self.assertEqual([(t["id"], t["priority"]["score"]) for t in ranked], [("B", 25), ("C", 9), ("D", 5), ("E", 5), ("A", 3)])
        self.assertEqual([chain.urgency(n) for n in (None, 0, 1, 5, 20, 100, 444)], [0, 0, 1, 2, 3, 4, 4])
        # The same tasks, a calm repository: importance alone decides.
        self.assertEqual([t["id"] for t in chain.rank(tasks, {"w": 0, "v": 0})], ["B", "D", "A", "C", "E"])

    def test_a_new_assessment_does_not_make_published_work_new(self):
        name = chain.branch(self.root, self.task)
        self.assertEqual(chain.branch(self.root, dict(self.task, importance=5, importance_reason="x", signal="w")), name)
        self.assertNotEqual(chain.branch(self.root, dict(self.task, goal="another")), name)

    def test_a_hard_task_gives_way_after_a_failed_attempt(self):
        conclusions = lambda *c: lambda *_: {"workflow_runs": [{"conclusion": x} for x in c]}
        self.assertEqual(chain.failed_in_a_row(conclusions("failure", "cancelled", "failure", "success", "failure"), "o/r"), 2)
        self.assertEqual(chain.failed_in_a_row(conclusions("success"), "o/r"), 0)
        data = json.loads((self.root / chain.TASKS).read_text())
        data["tasks"].append(dict(data["tasks"][0], id="U", importance=5))
        (self.root / chain.TASKS).write_text(json.dumps(data))
        self.assertEqual([chain.select(self.root, {}, n)["task"]["id"] for n in (0, 1, 2)], ["U", "T", "U"])

    def test_unmeasured_urgency_is_said_not_invented(self):
        def refuse(*_):
            raise chain.Hold("403")
        self.assertEqual(chain.measured_failures(refuse, "o/r", [{"signal": "w"}, {}], chain.dt.datetime(2026, 12, 25)), {"w": None})
        text = chain.table(json.dumps([t["priority"] for t in chain.rank(
            [{"id": "A", "importance": 2, "importance_reason": "r", "signal": "w"}], {"w": None})]))
        self.assertIn("nicht gemessen", text)

    def test_closed_pull_request_is_never_reopened(self):
        with self.assertRaisesRegex(chain.Hold, "PULL_REQUEST_WAS_CLOSED"):
            self.published(lambda r, m, path, p=None: [{"state": "closed", "number": 5}])

    def test_verify_binds_red_green_and_patch(self):
        patch = self.good()
        self.assertEqual(chain.verify(self.root, patch, self.task)["state"], "VERIFIED")

    def test_verify_refuses_foreign_paths_new_files_modes_and_red_changes(self):
        base = (self.root / "tools/x.py").read_text()
        cases = {"foreign": {"tools/x.py": base.replace("return 1", "return 2"), "tools/y.py": "Y = 2\n"},
                 "new": {"tools/new.py": "1\n"}, "test": {"self_development/acceptance/t.py": ""},
                 "red": {"tools/x.py": base + "# no\n"}}
        for name, changes in cases.items():
            patch = self.patch(changes, name)
            with self.subTest(name), self.assertRaises(chain.Hold):
                chain.verify(self.root, patch, self.task)
            self.git("reset", "-q", "--hard")
            self.git("clean", "-qfd")

    def published(self, call):
        patch = self.good()
        receipt = chain.verify(self.root, patch, self.task)
        self.git("reset", "-q", "--hard")
        bare = self.root.parent / "bare.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        self.git("remote", "add", "origin", str(bare))
        result = chain.publish(self.root, patch, self.task, receipt, {"model_sha256": "a" * 64, "rounds": [1],
                               "explanation": "```x"}, repository="o/r", run="https://run", call=call)
        return result, subprocess.run(["git", "-C", str(bare), "rev-parse", result["branch"]], capture_output=True,
                                      text=True).stdout.strip()

    def test_publish_opens_the_pull_request_and_starts_its_checks_but_never_merges(self):
        calls = []

        def call(repository, method, path, payload=None):
            if method == "GET":
                return []
            calls.append((method, path, payload))
            return {"number": 5, "html_url": "u"}
        result, remote = self.published(call)
        self.assertEqual((result["state"], result["head"]), ("PULL_REQUEST_OPEN", remote))
        self.assertEqual([c[1] for c in calls], ["pulls", "actions/workflows/qikvrt_ci.yml/dispatches",
                                                 "actions/workflows/qikvrt_requested_review_executor.yml/dispatches"])
        self.assertEqual(calls[1][2], {"ref": result["branch"]})
        self.assertNotIn("```x", calls[0][2]["body"])
        # The repair brings its own permanent acceptance, bound to the faulty code it replaces (#991).
        kept = json.loads(self.git("show", f"{remote}:self_development/retained/T.json"))
        self.assertEqual(kept["acceptance"], ["-B", "self_development/acceptance/t.py"])
        self.assertEqual(kept["faulty"], {"tools/x.py": self.git("rev-parse", f"{remote}~1:tools/x.py").strip()})

    def test_landing_waits_for_all_checks_and_starts_the_merge_once(self):
        def runs(*items):
            return {"check_runs": [{"name": n, "status": s, "conclusion": c, "app": {"id": 15368}} for n, s, c in items]}
        observed = [runs(("test", "in_progress", None)), runs(("test", "completed", "success"), ("s1", "in_progress", None)),
                    runs(("test", "completed", "success"), ("s1", "completed", "success"))]
        prs = [{"state": "open", "head": {"sha": "h"}}] * 4 + [{"state": "closed", "merged": True, "head": {"sha": "h"}}]
        posts = []

        def call(repository, method, path, payload=None):
            if method == "POST":
                posts.append(path)
                return {}
            if path.startswith(("git/", "compare/")):
                return {"object": {"sha": "m"}, "behind_by": 0}
            return prs.pop(0) if path.startswith("pulls/") else observed.pop(0)
        out = chain.land(call, "o/r", {"pull_request": 5, "head": "h"}, wait=lambda s: None)
        self.assertEqual((out["state"], posts), ("MERGED", ["actions/workflows/qikvrt_auto_merge.yml/dispatches"]))
        def red(repository, method, path, payload=None, behind=0):
            if path.startswith("pulls/"):
                return {"state": "open", "head": {"sha": "h"}}
            return {"object": {"sha": "m"}, "behind_by": behind, **runs(("test", "completed", "failure"))}
        self.assertEqual(chain.land(red, "o/r", {"pull_request": 5, "head": "h"}, wait=lambda s: None)["state"], "TEST_RED")
        # 25 December 2026: the chain waited for D3 although main had moved and it could no longer merge.
        moved = chain.land(lambda *a: red(*a, behind=1), "o/r", {"pull_request": 5, "head": "h"}, wait=self.fail)
        self.assertEqual(moved["state"], "MAIN_MOVED")

    def test_a_moved_main_continues_the_chain_even_after_the_last_task(self):
        import os
        for state, again in (("MAIN_MOVED", "true"), ("MERGED", "false"), ("TEST_RED", "false")):
            with tempfile.TemporaryDirectory() as directory:
                here = pathlib.Path(directory)
                (here / "published.json").write_text('{"pull_request": 5, "head": "h"}', encoding="utf-8")
                env = {"GITHUB_REPOSITORY": "o/r", "GITHUB_OUTPUT": str(here / "out")}
                with mock.patch.dict(os.environ, env), mock.patch.object(chain, "land", return_value={"state": state}), \
                        mock.patch.object(chain.integration, "transact") as released, \
                        mock.patch("builtins.print", wraps=print):
                    self.assertEqual(chain.main(["land", "--directory", directory]), 0)
                self.assertEqual((here / "out").read_text(encoding="utf-8"), f"again={again}\n")
                self.assertEqual(released.called, state == "TEST_RED")
        text = (chain.ROOT / ".github/workflows/qikvrt_self_development.yml").read_text(encoding="utf-8")
        self.assertIn("if: needs.select.outputs.more == 'true' || steps.land.outputs.again == 'true'", text)

    def test_refused_pull_request_keeps_the_branch_and_names_the_reason(self):
        def call(repository, method, path, payload=None):
            if method == "GET":
                return []
            raise chain.Hold("GitHub Actions is not permitted to create or approve pull requests")
        result, remote = self.published(call)
        self.assertEqual((result["state"], remote), ("BRANCH_PUBLISHED_PR_REFUSED", result["head"]))
        self.assertIn("not permitted", result["reason"])

    def test_publish_refuses_a_patch_that_was_not_verified(self):
        patch = self.good()
        receipt = chain.verify(self.root, patch, self.task)
        self.git("reset", "-q", "--hard")
        with self.assertRaises(chain.Hold):
            chain.publish(self.root, self.patch({"tools/x.py": "def f():\n    return 2\n"}, "other"), self.task, receipt, {},
                          repository="o/r", run="r", call=None)


class Repository(unittest.TestCase):
    def test_tasks_are_valid(self):
        self.assertTrue(chain.load(ROOT))

    def test_a_move_of_main_wakes_the_chain_to_refresh_only(self):
        # Owner 26.12.2026 10:13: 83a7559 moved main outside the chain at 08:41:56Z; nothing intrinsic
        # followed until the watchdog, whose runs were 4-7 hours apart
        text = (ROOT / ".github/workflows/qikvrt_self_development.yml").read_text(encoding="utf-8")
        self.assertIn('workflows: ["QIKVRT watchdog periodic wakeup", "QIKVRT CI"]', text)
        self.assertIn("QIKVRT_REFRESH_ONLY: ${{ github.event_name == 'workflow_run' && "
                      "github.event.workflow_run.name == 'QIKVRT CI' }}", text)
        ci = (ROOT / ".github/workflows/qikvrt_ci.yml").read_text(encoding="utf-8")
        self.assertIn("\nname: QIKVRT CI\n", "\n" + ci)

    def test_workflow_separates_model_and_write_access(self):
        text = (ROOT / ".github/workflows/qikvrt_self_development.yml").read_text(encoding="utf-8")
        jobs = {name: text[text.index(f"\n  {name}:\n"):] for name in ("select", "propose", "verify", "publish")}
        for name, following in (("select", "propose"), ("propose", "verify"), ("verify", "publish")):
            part = jobs[name][:jobs[name].index(f"\n  {following}:\n")]
            self.assertNotIn("write", part.split("steps:")[0].split("permissions:")[1])
            if name != "select":                      # reads the state of its own pull requests
                self.assertNotIn("github.token", part)
        self.assertIn("contents: write", jobs["publish"])
        for forbidden in ("secrets.", "schedule:", "push:", "/merge", "pull_request:"):
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
