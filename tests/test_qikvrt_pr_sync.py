# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""The queue cannot stall on conflicts that regeneration resolves (Owner 26.12.2026 10:25)."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import qikvrt_integration_queue as queue
from tools import qikvrt_pr_sync as S

ROOT = Path(__file__).resolve().parents[1]
ENV = ["-c", "user.name=t", "-c", "user.email=t@t"]


def git(cwd, *args):
    return subprocess.run(["git", *ENV, "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


class Pure(unittest.TestCase):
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

    def test_candidates_follow_the_queue_then_the_rest_and_skip_current_ones(self):
        main = "m" * 40
        prs = {n: {"number": n, "state": "open", "draft": False, "mergeable": None,
                   "head": {"repo": {"full_name": "o/r"}, "ref": f"b{n}", "sha": f"{n}" * 40},
                   "base": {"sha": "old"}} for n in (3, 4, 5, 9)}
        prs[4]["base"]["sha"] = main                                 # already current: not a candidate
        prs[9]["head"]["repo"]["full_name"] = "fork/r"               # foreign: never pushed to

        def call(method, path):
            if path.startswith("pulls?"):
                return list(prs.values())
            return prs[int(path.split("/")[1])]
        got = [p["number"] for p in S.candidates(call, "o/r", {"lease": {"pr": 5}, "queue": [{"pr": 3}]}, main)]
        self.assertEqual(got, [5, 3])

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
                    return [{"number": n} for n in (1, 2, 3)]
                n = int(path.split("/")[1]) if path.startswith("pulls/") else 0
                return {"number": n, "state": "open", "draft": False, "base": {"sha": "old"},
                        "head": {"repo": {"full_name": "o/r"}, "ref": f"b{n}", "sha": str(n) * 40}}
        outcomes = {1: {"state": "LEFT_TO_AUTHOR", "conflicts": ["tools/x.py"]},
                    2: {"state": "SYNCHRONIZED", "head": "c" * 40}}
        api = Api()
        result = S.step(api, "o/r", ROOT, sync=lambda root, a, pr, main, regen: dict(outcomes[pr["number"]]))
        self.assertEqual((result["state"], result["pull_request"]), ("SYNCHRONIZED", 2))
        self.assertEqual(result["seen"]["1"]["state"], "LEFT_TO_AUTHOR")
        self.assertIn(("POST", "actions/workflows/qikvrt_ci.yml/dispatches"), api.calls)
        self.assertNotIn("3", result["seen"])                       # one pull request per run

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

    def api(self):
        remote, work = self.remote, self.work
        puts = []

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
                return {"head": {"sha": git(remote, "rev-parse", "pr")}}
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
