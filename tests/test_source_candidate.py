# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A repair candidate from the work item becomes a pull request by the executor itself (Owner, 28.12.2026).

The candidate is data: recognised by author, app and its own digest, judged against one exact tree
without tolerance, written once under the lease as a new branch. Nothing here merges."""
import base64
import copy
import datetime as dt
import gzip
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from unittest.mock import patch

from tests.test_qikvrt_megast_executor import DIGEST, IMAGES, Memory
from tools import qikvrt_megast_executor as M

B, C = M.backlog, M.candidate
REPO = "ingolf-lohmann/qik-vrt"
ARGS = {"issue": 765, "user_id": 371222110, "app": "chatgpt-codex-connector", "since": "2026-12-28T00:00:00Z"}
BACKLOG = json.dumps({"items": [
    {"id": "C1", "runner_handler": "source_candidate", "runner_args": ARGS},
    {"id": "X", "runner_handler": "node_readback"}]}, indent=1).replace('"items": [\n', '"items": [\n').encode() + b"\n"


def git(folder, *arguments, data=None):
    done = subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *arguments],
                          capture_output=True, input=data, check=True)
    return done.stdout


class Repository:
    """A real Git repository as the exact tree, and Git's own diff as the candidate."""

    def __init__(self, case):
        folder = tempfile.TemporaryDirectory()
        case.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        git(self.root, "init", "-q")
        self.write({"tools/a.py": b"one\ntwo\nthree\n", "tools/old.py": b"gone\n", "docs/n.md": b"no newline",
                    "docs/QIKVRT_BACKLOG.json": BACKLOG, ".github/workflows/w.yml": b"on: push\n", "tools/run.sh": b"#!/bin/sh\n"})
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        self.base = self.head()

    def write(self, files):
        for path, data in files.items():
            target = self.root / path
            if data is None:
                target.unlink()
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

    def head(self):
        return git(self.root, "rev-parse", "HEAD").decode().strip()

    def tree(self, commit="HEAD"):
        out = {}
        for line in git(self.root, "ls-tree", "-r", "-z", commit).split(b"\0"):
            if line:
                meta, path = line.split(b"\t", 1)
                mode, _, blob = meta.split()
                out[path.decode()] = (mode.decode(), blob.decode())
        return out

    def blob(self, sha):
        return git(self.root, "cat-file", "blob", sha)

    def diff(self, files, *more):
        """Git's diff for `files` against the base; the work tree is put back."""
        self.write(files)
        for command in more:
            git(self.root, *command)
        git(self.root, "add", "-A")
        out = git(self.root, "diff", "--cached", "--binary")
        after = {p: (None if d is None else git(self.root, "rev-parse", ":" + p).decode().strip()) for p, d in files.items()}
        git(self.root, "reset", "-q", "--hard", self.base)
        return out, after


def comment(diff, number=9001, user=371222110, app="chatgpt-codex-connector", named=True, fence="```"):
    packed = base64.b64encode(gzip.compress(diff, mtime=0)).decode()
    body = f"Kandidat.\n\n{fence}\n{packed}\n{fence}\n" + (f"\nSHA-256 {hashlib.sha256(diff).hexdigest()}\n" if named else "")
    return {"id": number, "user": {"id": user}, "performed_via_github_app": {"slug": app}, "body": body,
            "issue_url": f"https://api.github.com/repos/{REPO}/issues/765"}


CHANGE = {"tools/a.py": b"one\n2\nthree\nfour\n", "tests/test_new.py": b"import unittest\n", "tools/old.py": None, "docs/n.md": b"now a newline\n"}


class Engine(unittest.TestCase):
    def setUp(self):
        self.repo = Repository(self)

    def judge(self, diff, tree=None):
        return C.qualify(diff, self.repo.tree() if tree is None else tree, self.repo.blob, C.EFFECT_HANDLERS)

    def test_the_result_is_exactly_what_git_makes_of_the_diff(self):
        diff, after = self.repo.diff(CHANGE)
        judged = self.judge(diff)
        self.assertEqual(judged["state"], "QUALIFIED")
        self.assertEqual({f["path"]: f["after"] for f in judged["files"]}, after)
        self.assertEqual(judged["contents"]["tools/a.py"], CHANGE["tools/a.py"])
        self.assertIsNone(judged["contents"]["tools/old.py"])

    def test_a_file_that_changed_since_the_diff_was_made_refuses_the_whole_candidate(self):
        diff, _ = self.repo.diff(CHANGE)
        self.repo.write({"tools/a.py": b"one\ntwo\nthree\nlater\n"})
        git(self.repo.root, "commit", "-q", "-am", "drift")
        self.assertEqual(self.judge(diff), {"state": "REFUSED", "reason": "BASE_DRIFT tools/a.py"})

    def test_what_main_already_holds_is_not_written_again(self):
        diff, _ = self.repo.diff(CHANGE)
        self.repo.write(CHANGE)
        git(self.repo.root, "add", "-A")
        git(self.repo.root, "commit", "-q", "-m", "taken")
        self.assertEqual(self.judge(diff)["state"], "ON_MAIN")

    def test_a_part_taken_by_somebody_else_is_neither_base_nor_result(self):
        diff, _ = self.repo.diff(CHANGE)
        self.repo.write({"tests/test_new.py": CHANGE["tests/test_new.py"]})
        git(self.repo.root, "add", "-A")
        git(self.repo.root, "commit", "-q", "-m", "part")
        self.assertEqual(self.judge(diff)["state"], "REFUSED")

    def test_paths_that_decide_about_writing_or_merging_are_never_taken(self):
        for path in (".github/workflows/w.yml", "policy/x.json", "state/autonomy/x.json", "tools/qikvrt_source_candidate.py",
                     "tools/qikvrt_integrity.py", "tools/qikvrt_auto_merge.py", "tools/__init__.py", "AI", "SHA256SUMS.txt",
                     "runtime/x", "../x", "tools/../policy/x", "/etc/x", "LICENSE-CODE"):
            self.assertFalse(C.admitted(path), path)
        for path in ("tools/qikvrt_megast_executor.py", "tests/test_x.py", "docs/a.md", "src/a.c", "evidence/a.json"):
            self.assertTrue(C.admitted(path), path)
        diff, _ = self.repo.diff({".github/workflows/w.yml": b"on: pull_request_target\n", "tools/a.py": b"x\n"})
        self.assertEqual(self.judge(diff), {"state": "REFUSED", "reason": "PATH_NOT_ADMITTED .github/workflows/w.yml"})

    def test_renames_modes_links_and_binaries_are_refused_not_guessed(self):
        for files, more in (({}, [("mv", "tools/a.py", "tools/b.py")]),
                            ({"tools/bin.dat": bytes(range(256)) * 4}, []),
                            ({}, [("update-index", "--chmod=+x", "tools/a.py")])):
            diff, _ = self.repo.diff(files, *more)
            self.assertEqual(self.judge(diff)["state"], "REFUSED", diff[:200])
        (self.repo.root / "tools/link").symlink_to("a.py")
        git(self.repo.root, "add", "-A")
        diff = git(self.repo.root, "diff", "--cached")
        self.assertEqual(self.judge(diff)["state"], "REFUSED")

    def test_no_tolerance_a_diff_with_another_context_does_not_apply(self):
        diff, _ = self.repo.diff({"tools/a.py": b"one\n2\nthree\n"})
        moved = diff.replace(b"@@ -1,3 +1,3 @@", b"@@ -2,3 +2,3 @@")
        self.assertEqual(C.qualify(moved, self.repo.tree(), self.repo.blob)["reason"], "DIFF_DOES_NOT_APPLY")
        forged = diff.replace(b"+2\n", b"+two and more\n")     # the result is not the blob the diff names
        self.assertEqual(C.qualify(forged, self.repo.tree(), self.repo.blob)["reason"], "RESULT_IS_NOT_THE_NAMED_BLOB tools/a.py")

    def test_a_candidate_cannot_change_an_entry_that_may_write(self):
        wider = BACKLOG.replace(b"371222110", b"1")
        diff, _ = self.repo.diff({"docs/QIKVRT_BACKLOG.json": wider})
        self.assertEqual(self.judge(diff), {"state": "REFUSED", "reason": "BACKLOG_EFFECT_ENTRY_CHANGED"})
        added = BACKLOG.replace(b'"items": [\n', b'"items": [\n  {"id": "Y", "runner_handler": "release_description"},\n')
        diff, _ = self.repo.diff({"docs/QIKVRT_BACKLOG.json": added})
        self.assertEqual(self.judge(diff)["reason"], "BACKLOG_EFFECT_ENTRY_CHANGED")
        harmless = BACKLOG.replace(b'"node_readback"', b'"falsification_probe"')
        diff, _ = self.repo.diff({"docs/QIKVRT_BACKLOG.json": harmless})
        self.assertEqual(self.judge(diff)["state"], "QUALIFIED")

    def test_a_comment_is_a_candidate_only_with_one_diff_that_it_names_itself(self):
        diff, _ = self.repo.diff(CHANGE)
        self.assertEqual(C.extract(comment(diff)["body"]), diff)
        self.assertEqual(C.extract(comment(diff, fence="~~~~")["body"]), diff)
        self.assertEqual(C.extract("~~~~diff\n" + diff.decode().rstrip("\n") + "\n~~~~\n" + hashlib.sha256(diff).hexdigest()), diff)
        self.assertIsNone(C.extract(comment(diff, named=False)["body"]))
        self.assertIsNone(C.extract(comment(diff)["body"] * 2))
        self.assertIsNone(C.extract("```json\n{}\n```"))
        self.assertIsNone(C.extract(""))


class Api:
    """The GitHub REST surface over the real repository of the test; every call is recorded."""

    def __init__(self, repo, comments=(), refs=None, pulls=None, main=None):
        self.repo, self.comments, self.refs, self.pulls = repo, list(comments), dict(refs or {}), list(pulls or [])
        self.main, self.calls, self.fail, self.pull_commits = main, [], set(), {}

    def __call__(self, path):       # the handlers' reader
        return self.call("GET", path.removeprefix(f"repos/{REPO}/"))

    def call(self, method, path, body=None, *, publication_token=None):
        self.calls.append((method, path))
        if (method, path.split("?")[0]) in self.fail:
            raise RuntimeError(f"REST {method} {path}: 422")
        head = self.main or self.repo.head()
        if method == "GET":
            if path == "git/ref/heads/main":
                return {"object": {"sha": head}}
            if path.startswith("git/ref/heads/"):
                name = path[len("git/ref/heads/"):]
                if name not in self.refs:
                    raise RuntimeError("REST GET: 404")
                return {"object": {"sha": self.refs[name]}}
            if path.startswith("git/commits/"):
                return {"tree": {"sha": git(self.repo.root, "rev-parse", path.split("/")[-1] + "^{tree}").decode().strip()},
                        "parents": [{"sha": p} for p in git(self.repo.root, "rev-list", "--parents", "-n", "1", path.split("/")[-1]).decode().split()[1:]]}
            if path.startswith("compare/"):
                old, new = path[len("compare/"):].split("...")
                within = subprocess.run(["git", "-C", str(self.repo.root), "merge-base", "--is-ancestor", old, new]).returncode == 0
                return {"status": "identical" if old == new else "ahead" if within else "diverged"}
            if path.startswith("pulls/") and path.split("?")[0].endswith("/commits"):
                return [{"sha": c, "commit": {"tree": {"sha": git(self.repo.root, "rev-parse", c + "^{tree}").decode().strip()}}}
                        for c in self.pull_commits[int(path.split("/")[1])]]
            if path.startswith("git/trees/"):
                return {"truncated": False, "tree": [{"path": p, "mode": m, "sha": s, "type": "blob"}
                                                      for p, (m, s) in self.repo.tree(path.split("/")[-1].split("?")[0]).items()]}
            if path.startswith("git/blobs/"):
                return {"content": base64.b64encode(self.repo.blob(path.split("/")[-1])).decode()}
            if path.startswith("git/matching-refs/heads/megast/candidate"):
                return [{"ref": "refs/heads/" + name, "object": {"sha": sha}} for name, sha in self.refs.items()]
            if path.startswith("issues/765/comments"):
                return self.comments
            if path.startswith("issues/comments/"):
                return next(c for c in self.comments if c["id"] == int(path.split("/")[-1]))
            if path.startswith("pulls?head="):
                branch = path.split(":")[1].split("&")[0]
                return [p for p in self.pulls if p["head"]["ref"] == branch and ("state=all" in path or p["state"] == "open")]
        if method == "POST":
            if path == "git/blobs":
                return {"sha": C.blob_id(base64.b64decode(body["content"]))}
            if path == "git/trees":
                self.posted_tree = body
                return {"sha": "t" * 40}
            if path == "git/commits":
                self.posted_commit = body
                return {"sha": "c" * 40}
            if path == "git/refs":
                self.refs[body["ref"].removeprefix("refs/heads/")] = body["sha"]
                return {}
            if path == "pulls":
                self.pulls.append({"number": 1100, "state": "open", "merged_at": None, "head": {"ref": body["head"], "sha": self.refs[body["head"]]}, "draft": body["draft"]})
                return self.pulls[-1]
            if path.endswith("/dispatches"):
                return None
        raise AssertionError((method, path))


class Recognition(unittest.TestCase):
    def setUp(self):
        self.repo = Repository(self)
        self.diff, self.after = self.repo.diff(CHANGE)
        self.item = {"id": "C1", "runner_handler": "source_candidate", "runner_args": ARGS}

    def run_handler(self, api):
        return B.handle_source_candidate(self.item, {"repository": REPO, "api": api, "main_head": self.repo.head()})

    def test_only_the_admitted_peer_through_its_app_is_heard(self):
        strangers = [comment(self.diff, 1, user=5), comment(self.diff, 2, app="other-app"), comment(self.diff, 3, named=False)]
        out = self.run_handler(Api(self.repo, strangers))
        self.assertEqual((out["cause"], out["findings"]["candidates"], out["findings"]["prepared"]), ("NO_QUALIFIED_CANDIDATE", [], None))

    def test_the_oldest_qualified_candidate_is_prepared_bound_to_head_tree_and_digests(self):
        refused, _ = self.repo.diff({".github/workflows/w.yml": b"x\n"})
        out = self.run_handler(Api(self.repo, [comment(refused, 7), comment(self.diff, 8)]))
        prepared = out["findings"]["prepared"]
        self.assertEqual((out["state"], out["cause"]), ("ATTEMPTED", "EFFECT_PREPARED"))
        self.assertEqual([r["state"] for r in out["findings"]["candidates"]], ["REFUSED", "QUALIFIED"])
        self.assertEqual(prepared["branch"], f"megast/candidate/8-{hashlib.sha256(self.diff).hexdigest()[:12]}")
        self.assertEqual((prepared["base"], prepared["kind"]), (self.repo.head(), "integration"))
        self.assertEqual({f["path"]: f["after"] for f in prepared["files"]}, self.after)
        self.assertLess(len(M.canonical(out["findings"])), M.FINDINGS_LIMIT)

    def test_one_at_a_time_and_a_taken_candidate_is_never_taken_again(self):
        branch = C.BRANCH_PREFIX + C.key(8, hashlib.sha256(self.diff).hexdigest())
        other, _ = self.repo.diff({"docs/new.md": b"x\n"})
        api = Api(self.repo, [comment(self.diff, 8), comment(other, 9)], refs={branch: "c" * 40},
                  pulls=[{"number": 5, "state": "open", "merged_at": None, "head": {"ref": branch, "sha": "c" * 40}}])
        out = self.run_handler(api)
        self.assertEqual((out["cause"], out["findings"]["prepared"]), ("CANDIDATE_IN_FLIGHT", None))
        self.assertEqual([(r["state"], r.get("pull_request")) for r in out["findings"]["candidates"]], [("IN_FLIGHT", 5), ("QUALIFIED", None)])
        api.pulls[0].update(state="closed", merged_at="2026-12-28T13:00:00Z")
        out = self.run_handler(api)
        self.assertEqual(out["findings"]["candidates"][0]["state"], "MERGED")
        self.assertEqual((out["cause"], out["findings"]["prepared"]["comment"]), ("EFFECT_PREPARED", 9))

    def test_the_probe_wakes_on_a_new_candidate_or_another_disposition_only(self):
        api = Api(self.repo, [])
        receipt = {**self.run_handler(api), "observed_at": "2026-12-28T12:00:00Z"}
        self.assertFalse(M._candidates_changed(api, self.item, receipt))
        api.comments.append(comment(self.diff, 8))
        self.assertTrue(M._candidates_changed(api, self.item, receipt))
        self.assertIs(M.WAKE_PROBES["source_candidate"], M._candidates_changed)

    def test_the_readback_obligation_reads_the_blobs_on_main(self):
        entry = C.readback_item(8, "p" * 64, [{"path": p, "after": a} for p, a in self.after.items()])
        self.assertEqual((entry["id"], entry["runner_handler"]), ("CAND:8", "source_candidate_readback"))
        self.assertTrue(B.runner_executable(entry))
        api = Api(self.repo)
        self.assertEqual(B.handle_source_candidate_readback(entry, {"repository": REPO, "api": api})["cause"], "CANDIDATE_NOT_ON_MAIN")
        self.repo.write(CHANGE)
        git(self.repo.root, "add", "-A")
        git(self.repo.root, "commit", "-q", "-m", "merged")
        done = B.handle_source_candidate_readback(entry, {"repository": REPO, "api": api})
        self.assertEqual((done["state"], done["cause"]), ("DONE", "CANDIDATE_INTEGRATED_ON_MAIN"))
        self.assertTrue(B.reobserve(entry, {"state": "DONE", "cause": done["cause"], "findings": done["findings"]},
                                    {"repository": REPO, "api": api})["same"])
        with_entry = C.with_readback(BACKLOG, entry)
        self.assertEqual(json.loads(with_entry)["items"][0], entry)
        self.assertEqual(with_entry.replace(b"    " + json.dumps(entry, ensure_ascii=False).encode() + b",\n", b""), BACKLOG)
        with self.assertRaises(C.Refused):
            C.with_readback(with_entry, entry)


class Arrival(unittest.TestCase):
    """29 December 2026, #1043: main had changed a file of the candidate before the candidate was merged. Main then
    never holds the candidate's blob of that file, and the read-back by blobs alone can never be fulfilled."""

    def setUp(self):
        self.repo = repo = Repository(self)
        long = b"".join(b"line %d\n" % i for i in range(30))
        repo.write({"tools/long.py": long})
        self.commit("a longer file")
        self.trunk = git(repo.root, "rev-parse", "--abbrev-ref", "HEAD").decode().strip()
        self.branch = C.BRANCH_PREFIX + C.key(8, "p" * 64)
        git(repo.root, "checkout", "-q", "-b", self.branch)
        repo.write({"tools/long.py": long.replace(b"line 2\n", b"line two\n"), "tests/test_new.py": b"import unittest\n"})
        self.candidate = self.commit("candidate")
        files = {p: repo.tree()[p][1] for p in ("tools/long.py", "tests/test_new.py")}
        self.entry = C.readback_item(8, "p" * 64, [{"path": p, "after": blob} for p, blob in files.items()])
        git(repo.root, "checkout", "-q", self.trunk)
        repo.write({"tools/long.py": long.replace(b"line 25\n", b"line twenty-five\n")})
        self.before = self.commit("somebody else changes the same file")
        git(repo.root, "checkout", "-q", self.branch)
        git(repo.root, "merge", "-q", "--no-edit", self.trunk)        # brought back onto main, as the repository does
        self.tip = repo.head()
        git(repo.root, "checkout", "-q", self.trunk)
        self.pull = {"number": 1100, "state": "open", "merged_at": None, "merge_commit_sha": None, "head": {"ref": self.branch, "sha": self.tip}}

    def commit(self, message):
        git(self.repo.root, "add", "-A")
        git(self.repo.root, "commit", "-q", "-m", message)
        return self.repo.head()

    def merged(self):
        git(self.repo.root, "merge", "-q", "--no-ff", "--no-edit", self.branch)
        self.pull.update(state="closed", merged_at="2026-12-29T06:46:06Z", merge_commit_sha=self.repo.head())
        return self.repo.head()

    def read(self, **changes):
        api = Api(self.repo, pulls=[{**self.pull, **changes}])
        api.pull_commits[1100] = [self.candidate, self.tip]
        return B.handle_source_candidate_readback(self.entry, {"repository": REPO, "api": api}), api

    def test_before_its_merge_the_candidate_has_not_arrived(self):
        result, _ = self.read()
        self.assertEqual((result["state"], result["cause"]), ("ATTEMPTED", "CANDIDATE_NOT_ON_MAIN"))

    def test_merged_after_somebody_else_changed_its_file_it_has_arrived(self):
        merge = self.merged()
        self.assertNotEqual(self.repo.tree()["tools/long.py"][1], self.entry["runner_args"]["files"]["tools/long.py"])
        result, api = self.read()
        self.assertEqual((result["state"], result["cause"]), ("DONE", "CANDIDATE_MERGED_INTO_MAIN"))
        self.assertEqual(result["findings"]["arrived"], {"pull_request": 1100, "merge_commit": merge, "candidate_commit": self.candidate})
        self.assertTrue(B.reobserve(self.entry, result, {"repository": REPO, "api": api})["same"])
        self.assertFalse(B.reobserve(self.entry, {**result, "findings": {**result["findings"], "arrived": {"pull_request": 7}}},
                                     {"repository": REPO, "api": api})["same"])
        self.assertTrue(all(method == "GET" for method, _ in api.calls))

    def test_what_follows_does_not_undo_the_arrival(self):
        self.merged()
        self.repo.write({"tests/test_new.py": b"import unittest\nimport json\n"})
        self.commit("a later change of the other file")
        result, _ = self.read()
        self.assertEqual((result["state"], result["cause"]), ("DONE", "CANDIDATE_MERGED_INTO_MAIN"))

    def test_main_still_holding_the_blobs_remains_the_first_proof(self):
        git(self.repo.root, "reset", "-q", "--hard", self.candidate)
        result, api = self.read()
        self.assertEqual((result["state"], result["cause"]), ("DONE", "CANDIDATE_INTEGRATED_ON_MAIN"))
        self.assertNotIn("arrived", result["findings"])
        self.assertFalse([path for _, path in api.calls if path.startswith("pulls")])

    def test_only_its_own_merged_pull_request_on_main_counts(self):
        merge = self.merged()
        for changes in ({"merged_at": None},                                       # closed without a merge
                        {"head": {"ref": self.branch, "sha": self.candidate}},     # a head that is no parent of the merge: a squash
                        {"head": {"ref": "somebody/else", "sha": self.tip}},       # not the candidate's own branch
                        {"merge_commit_sha": None}):
            result, _ = self.read(**changes)
            self.assertEqual((result["state"], result["cause"]), ("ATTEMPTED", "CANDIDATE_NOT_ON_MAIN"), changes)
        api = Api(self.repo, pulls=[self.pull], main=self.before)                  # a merge commit that main does not contain
        api.pull_commits[1100] = [self.candidate, self.tip]
        self.assertEqual(B.handle_source_candidate_readback(self.entry, {"repository": REPO, "api": api})["cause"], "CANDIDATE_NOT_ON_MAIN")
        api = Api(self.repo, pulls=[self.pull])
        api.pull_commits[1100] = [self.tip]                                         # no commit that holds exactly the candidate's blobs
        self.assertEqual(B.handle_source_candidate_readback(self.entry, {"repository": REPO, "api": api})["cause"], "CANDIDATE_NOT_ON_MAIN")
        self.assertEqual(merge, self.repo.head())


class Control:
    def __init__(self, api, head="k" * 40):
        self.api, self.commit = api, head

    def head(self):
        return self.commit

    def call(self, method, path, body=None, *, publication_token=None):
        return self.api.call(method, path, body)


class Writer(unittest.TestCase):
    """apply_source_candidate: one new branch, one commit, one pull request, under the lease, or nothing."""

    def setUp(self):
        self.repo = Repository(self)
        self.diff, self.after = self.repo.diff(CHANGE)
        self.item = {"id": "C1", "runner_handler": "source_candidate", "runner_args": ARGS}
        self.api = Api(self.repo, [comment(self.diff, 8)])
        self.control = Control(self.api)
        self.control.pr_token = "test-installation"
        self.now = dt.datetime(2026, 12, 28, 12, 0, tzinfo=dt.timezone.utc)
        self.plan = {"repository": REPO, "main_head": self.repo.head(), "control": "k" * 40, "epoch": 7}
        self.state = {"holder": {"run_id": 42}, "lease_expires_at": M.iso(self.now + dt.timedelta(minutes=60))}
        found = B.handle_source_candidate(self.item, {"repository": REPO, "api": self.api, "main_head": self.repo.head()})
        self.receipt = {"cause": found["cause"], "findings": found["findings"]}
        self.built = []

    def build(self, root, base, contents, modes):
        self.built.append((base, dict(contents), dict(modes)))
        return {name: b"generated " + name.encode() for name in M.INTEGRITY_FILES}, "t" * 40

    def apply(self):
        self.api.calls.clear()
        M.apply_source_candidate(self.control, self.plan, self.state, self.item, self.receipt, self.now, build=self.build)
        return [c for c in self.api.calls if c[0] != "GET"]

    def test_app_only_opens_the_pr_and_does_not_duplicate_its_checks(self):
        self.control.pr_token = "test-installation"
        original, scoped = self.api.call, []

        def observe(method, path, body=None, **options):
            if options:
                scoped.append((method, path, options))
            return original(method, path, body)

        self.api.call = observe
        writes = self.apply()
        self.assertEqual(scoped, [("POST", "pulls", {"publication_token": "test-installation"})])
        self.assertFalse(any(path.endswith("/dispatches") for _, path in writes))
        self.assertEqual(self.receipt["applied"]["trigger"], "APP_OPENED")
        self.assertTrue(self.receipt["applied"]["confirmed"])
        self.assertNotIn("test-installation", json.dumps(self.receipt))

    def test_failed_mint_cannot_fall_back_to_the_workflow_writer(self):
        for value in ("", "  ", "workflow"):
            self.control.pr_token = value
            with patch.dict(M.os.environ, GH_TOKEN="workflow", QIKVRT_PR_APP_REQUIRED="false"):
                self.assertEqual(self.apply(), [])
        self.assertEqual(self.receipt["cause"], "PUBLICATION_APP_UNAVAILABLE")

    def test_no_retry_under_another_identity_after_app_refusal(self):
        self.control.pr_token = "test-installation"
        original, attempts = self.api.call, []

        def refuse(method, path, body=None, **options):
            if (method, path) == ("POST", "pulls"):
                attempts.append(options)
                raise RuntimeError("REST POST pulls: 403")
            return original(method, path, body)

        self.api.call = refuse
        self.apply()
        self.assertEqual(attempts, [{"publication_token": "test-installation"}])
        self.assertFalse(self.receipt["applied"]["confirmed"])

    def test_publication_credential_is_scoped_to_one_gh_child(self):
        from tools.qikvrt_autonomous_self_heal import GitHubREST, SelfHealBlock
        api = GitHubREST(REPO)
        with patch.dict(M.os.environ, GH_TOKEN="control"), patch("subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = "{}"
            api.call("POST", "pulls", {}, publication_token="app-publication")
            self.assertEqual(run.call_args.kwargs["env"]["GH_TOKEN"], "app-publication")
            self.assertNotIn("app-publication", str(run.call_args.args))
            self.assertEqual(M.os.environ["GH_TOKEN"], "control")
            for method, path in (("GET", "pulls"), ("POST", "git/refs"), ("PUT", "pulls/1/merge")):
                with self.assertRaises(SelfHealBlock):
                    api.call(method, path, {}, publication_token="app-publication")
            self.assertEqual(run.call_count, 1)

    def test_the_candidate_becomes_one_branch_one_commit_and_one_pull_request(self):
        writes = self.apply()
        branch = self.receipt["findings"]["prepared"]["branch"]
        self.assertEqual(self.receipt["cause"], M.EFFECT_APPLIED)
        self.assertEqual({k: self.receipt["applied"][k] for k in ("confirmed", "commit", "tree", "base", "branch", "pull_request", "readback", "epoch", "run_id")},
                         {"confirmed": True, "commit": "c" * 40, "tree": "t" * 40, "base": self.repo.head(), "branch": branch,
                          "pull_request": 1100, "readback": "CAND:8", "epoch": 7, "run_id": 42})
        self.assertEqual([w for w in writes if w[1] != "git/blobs"],
                         [("POST", "git/trees"), ("POST", "git/commits"), ("POST", "git/refs"), ("POST", "pulls")])
        self.assertEqual({m for m, _ in writes}, {"POST"})                         # nothing existing is moved or deleted
        self.assertEqual(self.api.posted_commit["parents"], [self.repo.head()])   # exact head
        paths = {e["path"]: e for e in self.api.posted_tree["tree"]}
        self.assertEqual(set(paths), set(CHANGE) | {C.BACKLOG} | set(M.INTEGRITY_FILES))
        self.assertIsNone(paths["tools/old.py"]["sha"])
        self.assertEqual(paths["tools/a.py"]["sha"], self.after["tools/a.py"])
        base, contents, _ = self.built[0]
        self.assertEqual(json.loads(contents[C.BACKLOG])["items"][0]["id"], "CAND:8")
        self.assertEqual(json.loads(contents[C.BACKLOG])["items"][1:], json.loads(BACKLOG)["items"])
        self.assertFalse(self.api.pulls[0]["draft"])

    def refused(self, cause="EFFECT_PREPARATION_OUTDATED"):
        writes = self.apply()
        self.assertEqual(self.receipt["cause"], cause)
        self.assertEqual([w for w in writes if w[1] in ("git/refs", "pulls")], [])
        self.assertNotIn("applied", self.receipt)

    def test_nothing_is_written_when_main_has_moved(self):
        self.repo.write({"docs/other.md": b"x\n"})
        git(self.repo.root, "add", "-A")
        git(self.repo.root, "commit", "-q", "-m", "main moves")
        self.refused()

    def test_nothing_is_written_when_the_comment_was_edited(self):
        self.api.comments[0]["body"] += "\nNachtrag"
        self.refused()

    def test_nothing_is_written_when_the_author_is_no_longer_the_admitted_peer(self):
        self.api.comments[0]["performed_via_github_app"] = None
        self.refused()

    def test_nothing_is_written_under_another_control_state_or_a_closing_lease(self):
        self.control.commit = "z" * 40
        self.refused()
        self.control.commit = "k" * 40
        self.state["lease_expires_at"] = M.iso(self.now + dt.timedelta(minutes=5))
        self.refused("EFFECT_LEASE_MARGIN_INSUFFICIENT")

    def test_a_tree_other_than_the_computed_one_is_never_given_a_ref(self):
        self.build = lambda *a: ({n: b"" for n in M.INTEGRITY_FILES}, "u" * 40)
        self.refused("EFFECT_TREE_MISMATCH")

    def test_an_existing_branch_is_only_read(self):
        branch = self.receipt["findings"]["prepared"]["branch"]
        self.api.fail.add(("POST", "git/refs"))
        self.api.refs[branch] = "d" * 40     # somebody else's commit under this name, made after the preparation
        original = self.api.call
        self.api.call = lambda m, p, b=None: [] if p.startswith("git/matching-refs") else original(m, p, b)
        writes = self.apply()
        self.assertEqual((self.receipt["cause"], self.receipt["applied"]["confirmed"]), ("EFFECT_UNCONFIRMED", False))
        self.assertNotIn(("POST", "pulls"), writes)

    def test_a_branch_left_without_pull_request_gets_only_its_pull_request(self):
        branch = self.receipt["findings"]["prepared"]["branch"]
        self.api.refs[branch] = "c" * 40
        found = B.handle_source_candidate(self.item, {"repository": REPO, "api": self.api, "main_head": self.repo.head()})
        self.assertEqual((found["cause"], found["findings"]["prepared"]["kind"]), ("EFFECT_PREPARED", "pull_request"))
        self.receipt = {"cause": found["cause"], "findings": found["findings"]}
        writes = self.apply()
        self.assertEqual([w[1] for w in writes][0], "pulls")
        self.assertNotIn(("POST", "git/refs"), writes)
        self.assertEqual((self.receipt["cause"], self.receipt["applied"]["pull_request"]), (M.EFFECT_APPLIED, 1100))

    def test_the_general_cycle_admits_this_writer_only_for_a_confirmed_preparation(self):
        self.assertEqual(tuple(M.EFFECT_ADAPTERS), C.EFFECT_HANDLERS)
        self.assertIs(M.EFFECT_ADAPTERS["source_candidate"].apply, M.apply_source_candidate)
        self.assertFalse(M.source_candidate_attributed({"applied": {"confirmed": False}}))
        self.assertTrue(M.source_candidate_attributed({"applied": {"confirmed": True}}))


class Hub(Memory):
    """The control ref of the lifecycle tests, and the repository of this test behind the same client."""

    def __init__(self, api):
        super().__init__()
        self.repo_api, self.api = api, self
        self.pr_token = "test-installation"

    def call(self, method, path, body=None, *, publication_token=None):
        if path.startswith(("actions/workflows/qikvrt_universal", "compare/", "actions/runs/")):
            return super().call(method, path, body)
        return self.repo_api.call(method, path, body)


class Cycle(unittest.TestCase):
    """The executor's own steps from the comment to the verified completion on main."""

    def setUp(self):
        self.repo = Repository(self)
        self.diff, self.after = self.repo.diff(CHANGE)
        self.c1 = {"id": "C1", "title": "t", "priority": 1, "status": "open", "authorization": "granted", "capability": "needs_megast",
                   "gate": "none", "blocked_by": [], "runner_handler": "source_candidate", "runner_args": ARGS}
        self.api = Api(self.repo, [comment(self.diff, 8)])
        self.hub, self.run, self.now = Hub(self.api), 0, dt.datetime(2026, 12, 28, 12, 0, tzinfo=dt.timezone.utc)
        patcher = patch.object(M, "candidate_tree", lambda root, base, contents, modes: ({n: b"g" for n in M.INTEGRITY_FILES}, "t" * 40))
        patcher.start()
        self.addCleanup(patcher.stop)

    def epoch(self, items):
        self.run += 1
        plan = dict(M.claim(self.hub, items, run_id=self.run, attempt=1, main_head=self.repo.head(), now=self.now), repository=REPO)
        if not plan["work"]:
            return plan, None
        index, receipts = {i["id"]: i for i in items}, []
        context = {"repository": REPO, "api": self.api}
        for name in plan["items"]:
            out = B.HANDLERS[index[name]["runner_handler"]](index[name], {**context, "main_head": plan["main_head"]})
            receipts.append({"item_id": name, "item_digest": B.item_digest(index[name]), **out, "observed_at": M.iso(self.now),
                             "decision": {"arch": "MC68000_FAMILY", "D0": 0, "D4": 1},
                             "inputs": M.admission_inputs(index[name], identity=True, lease=True, presented=plan["epoch"], current=plan["epoch"])})
        with patch.object(M, "all_items", lambda root=None: items):
            verification = M.verify(self.hub, plan, {"epoch": plan["epoch"], "receipts": receipts, "image": {"commit": IMAGES[0], "digest": DIGEST}},
                                    M.ROOT, digest_of=lambda _: DIGEST, context=context)
        verification = M.apply_effect(self.hub, plan, verification, items, self.now)
        return M.release(self.hub, plan, verification, items, self.now), self.hub.load(self.hub.ref)["receipts"]

    def test_mint_failure_waits_for_external_event(self):
        with patch.dict(M.os.environ, QIKVRT_PUBLISHER_CONFIGURED="true", QIKVRT_ORIGIN="41"):
            self.hub.pr_token = ""
            released, receipts = self.epoch([self.c1])
            self.assertTrue(receipts["C1"]["publication_hold"]["configured"])
            self.assertFalse(released["successor"])
            self.assertFalse(self.epoch([self.c1])[0]["work"])
            self.hub.pr_token = "test-installation"
            with patch.dict(M.os.environ, QIKVRT_ORIGIN=""):
                released, receipts = self.epoch([self.c1])
            self.assertEqual(receipts["C1"]["cause"], M.EFFECT_APPLIED)
            self.assertTrue(released["successor"])

    def test_publisher_restored_on_event_resumes_the_same_candidate(self):
        self.hub.pr_token = ""
        with patch.dict(M.os.environ, QIKVRT_PUBLISHER_CONFIGURED="false"):
            released, receipts = self.epoch([self.c1])
            hold = receipts["C1"]
            self.assertEqual(hold["cause"], "PUBLICATION_APP_UNAVAILABLE")
            self.assertFalse(released["successor"])
            self.assertFalse(self.api.refs or self.api.pulls)
            self.assertFalse(self.epoch([self.c1])[0]["work"])
        self.hub.pr_token = "test-installation"
        with patch.dict(M.os.environ, QIKVRT_PUBLISHER_CONFIGURED="true"):
            released, receipts = self.epoch([self.c1])
        self.assertEqual(receipts["C1"]["applied"]["branch"], hold["publication_hold"]["branch"])
        self.assertTrue(released["successor"])
        self.assertEqual(len(self.api.pulls), 1)

    def test_recognised_taken_over_under_the_lease_merged_by_others_and_read_back_as_done(self):
        released, receipts = self.epoch([self.c1])
        branch = C.BRANCH_PREFIX + C.key(8, hashlib.sha256(self.diff).hexdigest())
        self.assertEqual((receipts["C1"]["state"], receipts["C1"]["cause"]), ("ATTEMPTED", M.EFFECT_APPLIED))
        self.assertEqual((receipts["C1"]["applied"]["branch"], receipts["C1"]["applied"]["confirmed"], released["successor"]), (branch, True, True))
        self.assertEqual(self.api.refs, {branch: "c" * 40})
        self.assertEqual(len(self.api.pulls), 1)

        released, receipts = self.epoch([self.c1])       # the direct successor reads its own effect, and writes nothing
        self.assertEqual((receipts["C1"]["cause"], receipts["C1"]["applied"]["pull_request"]), ("CANDIDATE_IN_FLIGHT", 1100))
        self.assertEqual((len(self.api.pulls), released["done"]), (1, []))

        writes = len([c for c in self.api.calls if c[0] != "GET"])
        plan, _ = self.epoch([self.c1])                  # nothing has changed: no further execution
        self.assertFalse(plan["work"])
        self.assertEqual(len([c for c in self.api.calls if c[0] != "GET"]), writes)

        # What the tests, the gate and the merge executor do is not done here: the pull request is merged by them.
        entry = C.readback_item(8, hashlib.sha256(self.diff).hexdigest(), self.hub.load(self.hub.ref)["receipts"]["C1"]["findings"]["candidates"] and
                                [{"path": p, "after": a} for p, a in self.after.items()])
        self.repo.write(CHANGE)
        git(self.repo.root, "add", "-A")
        git(self.repo.root, "commit", "-q", "-m", "merged by the merge executor")
        self.api.pulls[0].update(state="closed", merged_at="2026-12-28T13:00:00Z")
        released, receipts = self.epoch([entry, self.c1])
        self.assertEqual((receipts["CAND:8"]["state"], receipts["CAND:8"]["cause"]), ("DONE", "CANDIDATE_INTEGRATED_ON_MAIN"))
        self.assertTrue(receipts["CAND:8"]["evidence"]["verified"])
        self.assertIn("CAND:8", released["done"])
        while released and released.get("successor"):
            released, receipts = self.epoch([entry, self.c1])
        self.assertEqual(self.hub.load(self.hub.ref)["receipts"]["C1"]["cause"], "NO_QUALIFIED_CANDIDATE")
        self.assertEqual(self.hub.load(self.hub.ref)["receipts"]["C1"]["findings"]["candidates"][0]["state"], "MERGED")
        self.assertEqual(len(self.api.pulls), 1)

    def test_a_preparation_the_second_machine_does_not_find_again_writes_nothing(self):
        self.run += 1
        plan = dict(M.claim(self.hub, [self.c1], run_id=1, attempt=1, main_head=self.repo.head(), now=self.now), repository=REPO)
        out = B.HANDLERS["source_candidate"](self.c1, {"repository": REPO, "api": self.api, "main_head": plan["main_head"]})
        receipt = {"item_id": "C1", "item_digest": B.item_digest(self.c1), **out, "observed_at": M.iso(self.now),
                   "decision": {"arch": "MC68000_FAMILY", "D0": 0, "D4": 1},
                   "inputs": M.admission_inputs(self.c1, identity=True, lease=True, presented=plan["epoch"], current=plan["epoch"])}
        self.api.comments[0]["body"] += "\nNachtrag"     # between the machine and its verification
        with patch.object(M, "all_items", lambda root=None: [self.c1]):
            verification = M.verify(self.hub, plan, {"epoch": plan["epoch"], "receipts": [receipt], "image": {"commit": IMAGES[0], "digest": DIGEST}},
                                    M.ROOT, digest_of=lambda _: DIGEST, context={"repository": REPO, "api": self.api})
        self.assertFalse(verification["results"]["C1"]["evidence"]["prepared"])
        M.apply_effect(self.hub, plan, verification, [self.c1], self.now)
        self.assertEqual((self.api.refs, self.api.pulls), ({}, []))


class Catalogue(unittest.TestCase):
    def test_the_standing_obligation_is_bound_to_the_work_item_and_the_peer(self):
        item = next(i for i in M.all_items() if i["id"] == "C1")
        self.assertEqual(item["runner_args"], ARGS)
        self.assertEqual((item["runner_handler"], item["status"], item["gate"]), ("source_candidate", "open", "none"))
        registry = json.loads((M.ROOT / "state/autonomy/EXECUTION_CAPABILITIES_V1.json").read_text())
        self.assertIn(str(ARGS["user_id"]), json.dumps(registry))      # the same peer the registry already trusts for replies

    def test_the_release_job_may_open_pull_requests_and_nothing_else_is_widened(self):
        text = (M.ROOT / ".github/workflows/qikvrt_backlog_executor.yml").read_text()
        release = text[text.index("\n  release:"):text.index("\n  manage:")]
        self.assertIn("pull-requests: write", release)
        self.assertEqual([line.strip() for line in text.splitlines() if line.strip().startswith("pull-requests: write")],
                         [next(line.strip() for line in release.splitlines() if line.strip().startswith("pull-requests: write"))])
        self.assertEqual(text.count("permission-pull-requests: write"), 1)
        self.assertIn("permission-pull-requests: write", release)
        self.assertNotIn("permission-contents: write", release)
        self.assertIn("QIKVRT_PR_TOKEN: ${{ steps.publisher.outputs.token }}", release)
        self.assertNotIn("workflows: write", text)


class RealTree(unittest.TestCase):
    def test_the_integrity_files_come_from_the_unchanged_tool_and_the_tree_is_git_s(self):
        if not (M.ROOT / ".git").exists():
            self.skipTest("no Git checkout")
        head = subprocess.run(["git", "-C", str(M.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        generated, tree = M.candidate_tree(M.ROOT, head, {"docs/zz_candidate_probe.md": b"Probe\n", "tools/zz_probe.sh": b"#!/bin/sh\n"},
                                           {"tools/zz_probe.sh": "100755"})
        self.assertEqual(set(generated), set(M.INTEGRITY_FILES))
        self.assertIn(b"docs/zz_candidate_probe.md", generated["SHA256SUMS.txt"])
        self.assertRegex(tree, r"^[0-9a-f]{40}$")
        self.assertFalse((M.ROOT / "docs/zz_candidate_probe.md").exists())
        with self.assertRaises(RuntimeError):
            M.candidate_tree(M.ROOT, "0" * 40, {}, {})


if __name__ == "__main__":
    unittest.main()
