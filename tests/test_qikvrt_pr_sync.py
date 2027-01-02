# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""The queue cannot stall on conflicts that regeneration resolves (Owner 26.12.2026 10:25)."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import qikvrt_integration_queue as queue
from tools import qikvrt_pr_sync as S

ROOT = Path(__file__).resolve().parents[1]
ENV = ["-c", "user.name=t", "-c", "user.email=t@t"]


def git(cwd, *args):
    return subprocess.run(["git", *ENV, "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


class Pure(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(S.os.environ, QIKVRT_SYNC_APP="true", GH_TOKEN="test-installation")
        env.start()
        self.addCleanup(env.stop)

    def test_no_sync_without_publisher(self):
        for flag, token in (("false", "workflow"), ("true", ""), ("", "workflow")):
            with mock.patch.dict(S.os.environ, QIKVRT_SYNC_APP=flag, GH_TOKEN=token):
                api = mock.Mock()
                with self.assertRaisesRegex(S.SyncHold, "PUBLICATION_APP_UNAVAILABLE"):
                    S.step(api, "o/r", ROOT)
                self.assertFalse(api.mock_calls)

    def test_order_puts_the_lease_holder_first(self):
        state = {"lease": {"pr": 7}, "queue": [{"pr": 3}, {"pr": 7}, {"pr": 5}]}
        self.assertEqual(S.order(state), [7, 3, 5])
        self.assertEqual(S.order({"lease": None, "queue": [{"pr": 3}]}), [3])

    def test_only_generated_conflicts_are_resolved_here(self):
        self.assertEqual(S.classify([]), "CLEAN")
        self.assertEqual(S.classify(["SHA256SUMS.txt", "REPOSITORY_FILE_MANIFEST.json"]), "GENERATED_ONLY")
        self.assertEqual(S.classify(["SHA256SUMS.txt", "tools/x.py"]), "SUBSTANTIVE")

    def test_merge_tree_output_is_parsed(self):
        out = "ee0b\nSHA256SUMS.txt\nREPOSITORY_FILE_MANIFEST.json\n\nAuto-merging SHA256SUMS.txt\nCONFLICT (content): x\n"
        self.assertEqual(S.conflicted_paths(out), ["REPOSITORY_FILE_MANIFEST.json", "SHA256SUMS.txt"])

    def test_the_others_come_from_one_list_without_queued_and_foreign_ones(self):
        main = "m" * 40
        prs = {n: {"number": n, "state": "open", "draft": False, "mergeable": None,
                   "head": {"repo": {"full_name": "o/r"}, "ref": f"b{n}", "sha": f"{n}" * 40},
                   "base": {"sha": "old"}} for n in (3, 4, 5, 9)}
        prs[4]["base"]["sha"] = main                                 # already current: not a candidate
        prs[9]["head"]["repo"]["full_name"] = "fork/r"               # foreign: never pushed to

        def call(method, path):
            self.assertTrue(path.startswith("pulls?"), path)         # the list suffices: no request per pull request
            return list(prs.values())
        self.assertEqual([p["number"] for p in S.others(call, "o/r", [3])], [5, 4])

    def run_step(self, prs, *, lease=None, queued=(), facts=None, decided=None, checks=None, outcomes=None):
        """prs: number -> base; everything else has a plain default."""
        main, state = "a" * 40, {"lease": lease, "queue": [{"pr": n} for n in queued]}
        rows = {n: {"number": n, "state": "open", "draft": False, "base": {"sha": main if base == "main" else "old"},
                    "head": {"repo": {"full_name": "o/r"}, "ref": f"b{n}", "sha": f"{n:040d}"}} for n, base in prs.items()}
        calls = []

        class Api:
            def call(self, method, path, body=None):
                calls.append((method, path, body) if method == "POST" else (method, path))
                if path.startswith("pulls?"):
                    return list(rows.values())
                if path.startswith("pulls/"):
                    return rows[int(path.split("/")[1])]
                if "/check-runs" in path:
                    return {"check_runs": (checks or {}).get(int(path.split("/")[1]), [])}
                return {}
        plain = {"synced": False, "age": 60, "files": ["tools/x.py"]}
        with mock.patch.object(S.queue, "_main", lambda api: main), mock.patch.object(S.queue, "read", lambda api: (None, state)):
            out = S.step(Api(), "o/r", ROOT, sync=lambda root, a, pr, m, r: dict((outcomes or {}).get(pr["number"], {"state": "SYNCHRONIZED", "head": "c"})),
                         facts=lambda root, pr: {**plain, **(facts or {}).get(pr["number"], {})},
                         decide=lambda call, repo, n: {"detail": (decided or {}).get(n, "BEHIND_MAIN")})
        return out, calls

    def test_nobody_is_brought_up_beside_one_that_is_under_test_and_may_land(self):
        for detail in ("CHECK_RUNNING test", S.BASIS):
            for queued in ((), (3,)):
                out, calls = self.run_step({3: "old", 4: "old", 9: "main"}, queued=queued, decided={9: detail})
                self.assertEqual((out["state"], out["seen"]["waits_for"]), ("WAITS_FOR_THE_ONE_UNDER_TEST", 9))
                self.assertFalse([c for c in calls if c[0] != "GET"])

    def test_no_duplicate_dispatch(self):
        result, calls = self.run_step({4: "old"})
        self.assertEqual(result["trigger"], "APP_SYNCHRONIZE")
        self.assertFalse(any(c[0] == "POST" for c in calls))

    def test_one_that_cannot_land_or_takes_too_long_holds_nobody_up(self):
        for facts, detail in (({}, "CHECK_NOT_GREEN test"), ({}, "EXPLICIT_APPROVAL_FOR policy/x"), ({9: {"age": S.IN_FLIGHT + 1}}, "CHECK_RUNNING test")):
            self.assertEqual(self.run_step({3: "old", 4: "old", 9: "main"}, facts=facts, decided={9: detail})[0]["pull_request"], 4)

    def test_the_lease_holder_comes_first_and_alone(self):
        lease = {"pr": 3, "expires_at": "2999-01-01T00:00:00Z"}
        self.assertEqual(self.run_step({3: "old", 9: "main"}, lease=lease, decided={9: "CHECK_RUNNING test"})[0]["pull_request"], 3)
        self.assertEqual(self.run_step({3: "main", 4: "old"}, lease=lease)[0]["seen"]["waits_for"], 3)

    def test_outside_the_queue_rest_those_the_automatic_merge_may_not_merge_and_those_tested_red(self):
        red, green = [{"status": "completed", "conclusion": "failure"}], [{"status": "completed", "conclusion": "success"}]
        facts = {9: {"files": ["policy/x.json"]}, 8: {"synced": True}, 7: {"synced": True, "age": S.REST + 1}}
        out, _ = self.run_step({9: "old", 8: "old", 7: "old"}, facts=facts, checks={8: red, 7: red})
        self.assertEqual(out["pull_request"], 7)                    # a day later it is tried again
        self.assertEqual([out["seen"][n]["reason"].split()[0] for n in ("9", "8")], ["NEEDS_EXPLICIT_APPROVAL", "TESTED_RED_WITHIN_24_HOURS"])
        self.assertEqual(self.run_step({8: "old"}, facts=facts, checks={8: green})[0]["pull_request"], 8)   # green but overtaken
        self.assertEqual(self.run_step({8: "old"}, checks={8: red})[0]["pull_request"], 8)                  # its author changed it
        self.assertEqual(self.run_step({9: "old"}, facts=facts, queued=(9,))[0]["pull_request"], 9)         # queueing asks for it

    def test_one_run_synchronizes_the_first_that_can_be_and_never_waits(self):
        class Api:
            calls = []

            def call(self, method, path, body=None):
                self.calls.append((method, path))
                if path == "git/ref/heads/main":
                    return {"object": {"sha": "a" * 40}}
                if path == f"git/ref/{queue.REF}":
                    raise queue.ApiError(404, "none")
                if path.startswith("pulls?"):
                    return [self.call("GET", f"pulls/{n}") for n in (1, 2, 3)]
                n = int(path.split("/")[1]) if path.startswith("pulls/") else 0
                return {"number": n, "state": "open", "draft": False, "base": {"sha": "old"},
                        "head": {"repo": {"full_name": "o/r"}, "ref": f"b{n}", "sha": str(n) * 40}}
        outcomes = {3: {"state": "LEFT_TO_AUTHOR", "conflicts": ["tools/x.py"]},
                    2: {"state": "SYNCHRONIZED", "head": "c" * 40}}
        api = Api()
        result = S.step(api, "o/r", ROOT, sync=lambda root, a, pr, main, regen: dict(outcomes[pr["number"]]),
                        facts=lambda root, pr: {"synced": False, "age": 0, "files": []})
        self.assertEqual((result["state"], result["pull_request"]), ("SYNCHRONIZED", 2))
        self.assertEqual(result["seen"]["3"]["state"], "LEFT_TO_AUTHOR")
        self.assertNotIn("1", result["seen"])
        self.assertEqual(result["trigger"], "APP_SYNCHRONIZE")
        self.assertFalse(any(method == "POST" for method, _ in api.calls))

    def test_regeneration_uses_the_preloaded_main_generator(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(S.integrity, "generate") as generate:
            root = Path(folder)
            (root / "tools").mkdir()
            (root / "tools/qikvrt_integrity.py").write_text("raise SystemExit(1)")
            S.regenerate_integrity(root)
            generate.assert_called_once_with(root)

    def test_scoped_app_token_binds_checkout_and_update_branch(self):
        workflow = (ROOT / ".github/workflows/qikvrt_pr_sync.yml").read_text()
        self.assertIn("permission-contents: write", workflow)
        self.assertIn("permission-pull-requests: write", workflow)
        self.assertIn("repositories: qik-vrt", workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertNotIn("github.token", workflow)
        self.assertNotIn("actions: write", workflow)
        for key in ("token", "GH_TOKEN"):
            self.assertIn(key + ": ${{ steps.publisher.outputs.token }}", workflow)

    def test_workflow_is_serialized_and_pushes_without_force(self):
        text = (ROOT / ".github/workflows/qikvrt_pr_sync.yml").read_text(encoding="utf-8")
        self.assertIn("group: qikvrt-pr-sync", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn('workflows: ["QIKVRT CI", "QIK-VRT backlog executor", "QIKVRT watchdog periodic wakeup"]', text)
        # the automatic merge wakes the backlog executor after each merge; that completion reaches this
        auto = (ROOT / ".github/workflows/qikvrt_auto_merge.yml").read_text(encoding="utf-8")
        self.assertIn("actions/workflows/qikvrt_backlog_executor.yml/dispatches", auto)
        source = (ROOT / "tools/qikvrt_pr_sync.py").read_text(encoding="utf-8")
        self.assertNotIn("--force", source)
        self.assertNotIn('"+refs/heads', source)


class Repository(unittest.TestCase):
    """Against a real bare remote; update-branch is played by a merge in the remote."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.remote, self.work = base / "remote.git", base / "work"
        git(base, "init", "-q", "--bare", str(self.remote))
        git(base, "clone", "-q", str(self.remote), str(self.work))
        for name in S.GENERATED:
            (self.work / name).write_text("base\n")
        (self.work / "tools").mkdir()
        (self.work / "tools/a.py").write_text("A = 1\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "base")
        git(self.work, "branch", "-M", "main")
        git(self.work, "push", "-q", "origin", "main")
        git(self.work, "checkout", "-q", "-b", "pr")
        (self.work / "tools/b.py").write_text("B = 1\n")
        (self.work / "SHA256SUMS.txt").write_text("pr\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "pr")
        git(self.work, "push", "-q", "origin", "pr")
        git(self.work, "checkout", "-q", "main")
        (self.work / "SHA256SUMS.txt").write_text("main\n")
        (self.work / "tools/c.py").write_text("C = 1\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "main moves")
        git(self.work, "push", "-q", "origin", "main")
        self.main = git(self.work, "rev-parse", "main")

    def tearDown(self):
        self.tmp.cleanup()

    def api(self, late=()):
        """late: answers GitHub still gives for the head before it names the real one."""
        remote, work = self.remote, self.work
        puts, late = [], list(late)

        class Api:
            def call(self, method, path, body=None):
                if method == "PUT":
                    puts.append(body["expected_head_sha"])
                    assert git(remote, "rev-parse", "pr") == body["expected_head_sha"]
                    with tempfile.TemporaryDirectory() as t:     # GitHub's merge, played in a clone
                        git(Path(t), "clone", "-q", "-b", "pr", str(remote), "c")
                        git(Path(t) / "c", "merge", "-q", "--no-edit", "origin/main")
                        git(Path(t) / "c", "push", "-q", "origin", "HEAD:pr")
                    return {}
                return {"head": {"sha": late.pop(0) if late else git(remote, "rev-parse", "pr")}}
        return Api(), puts

    def pr(self):
        return {"number": 1, "head": {"ref": "pr", "sha": git(self.remote, "rev-parse", "pr")}}

    def test_generated_only_conflict_is_synchronized_by_pushing_generated_files_only(self):
        api, puts = self.api()
        regen = lambda root: (Path(root) / "SHA256SUMS.txt").write_text("regenerated\n")
        out = S.synchronize(self.work, api, self.pr(), self.main, regen, wait=lambda s: None)
        self.assertEqual(out["state"], "SYNCHRONIZED")
        head = git(self.remote, "rev-parse", "pr")
        self.assertEqual(out["head"], head)
        self.assertEqual(git(self.remote, "merge-base", "--is-ancestor", self.main, head), "")
        self.assertEqual(git(self.remote, "show", f"{head}:SHA256SUMS.txt"), "regenerated")
        self.assertEqual(git(self.remote, "show", f"{head}:tools/b.py"), "B = 1")
        self.assertEqual(len(puts), 1)
        for commit in git(self.remote, "rev-list", f"{puts[0]}~1..{puts[0]}", f"{head}~1..{head}").split():
            changed = git(self.remote, "diff-tree", "--no-commit-id", "--name-only", "-r", commit).split()
            self.assertTrue(set(changed) <= set(S.GENERATED), changed)

    def test_a_late_answer_naming_the_old_head_is_not_taken_for_the_merge(self):
        pr = self.pr()
        api, puts = self.api(late=[pr["head"]["sha"]] * 2)
        regen = lambda root: (Path(root) / "SHA256SUMS.txt").write_text("regenerated\n")
        out = S.synchronize(self.work, api, pr, self.main, regen, wait=lambda s: None)
        head = git(self.remote, "rev-parse", "pr")
        self.assertEqual((out["state"], out["head"]), ("SYNCHRONIZED", head))
        self.assertEqual(git(self.remote, "merge-base", "--is-ancestor", self.main, head), "")
        self.assertEqual(git(self.remote, "show", f"{head}:SHA256SUMS.txt"), "regenerated")

    def test_a_substantive_conflict_is_left_to_the_author_untouched(self):
        git(self.work, "checkout", "-q", "pr")
        (self.work / "tools/c.py").write_text("C = 2\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "conflict")
        git(self.work, "push", "-q", "origin", "pr")
        before = git(self.remote, "rev-parse", "pr")
        api, puts = self.api()
        out = S.synchronize(self.work, api, self.pr(), self.main, lambda root: None, wait=lambda s: None)
        self.assertEqual((out["state"], out["conflicts"]), ("LEFT_TO_AUTHOR", ["SHA256SUMS.txt", "tools/c.py"]))
        self.assertEqual((git(self.remote, "rev-parse", "pr"), puts), (before, []))

    def test_only_generated_files_may_be_committed(self):
        with self.assertRaisesRegex(S.SyncHold, "ONLY_GENERATED_FILES_MAY_CHANGE"):
            S._commit_generated(self.work, "pr", git(self.remote, "rev-parse", "pr"),
                                lambda: ((self.work / "SHA256SUMS.txt").write_text("z\n"),
                                         git(self.work, "rm", "-q", "--cached", "tools/b.py")), "m")


if __name__ == "__main__":
    unittest.main()
