# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""A stale pull request whose turn it is comes back onto main by itself, and only that."""
from __future__ import annotations

import inspect
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from tools import qikvrt_fenced_branch_request as fenced
from tools import qikvrt_integration_queue as queue
from tools import qikvrt_requalify as R

# Stands in for tools/qikvrt_integrity.py: one derived file that names every other file.
GENERATOR = """import pathlib, subprocess
names = subprocess.check_output(["git", "ls-files"], text=True).split()
pathlib.Path("SHA256SUMS.txt").write_text("".join(sorted(n + "\\n" for n in names if n != "SHA256SUMS.txt")))
"""
RUN = ("python3", "-I", "-B", "tools/qikvrt_integrity.py")


def fact(behind=1, **more):
    return {"open": True, "branch": "b", "head": "h" * 40, "anchor": "f" * 40, "behind": behind, "rounds": 0, **more}


def state(queued, lease=None):
    return {"queue": [{"pr": n, "enqueued_at": f"t{n}"} for n in queued],
            "lease": lease and {"pr": lease, "granted_at": "g", "expires_at": "x"}}


class Repository(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.repo, self.work = Path(self.dir.name) / "repo", Path(self.dir.name) / "work"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("tools/qikvrt_integrity.py", GENERATOR)
        self.write("a.txt", "a\n")
        self.base = self.commit("base")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t.invalid", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message):
        subprocess.run(RUN, cwd=self.repo, check=True)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def branch(self, name, file, text):
        self.git("checkout", "-q", "-B", name, self.base)
        self.write(file, text)
        head = self.commit(name)
        self.git("checkout", "-q", "main")
        return head

    def advance_main(self, file, text):
        self.git("checkout", "-q", "main")
        self.write(file, text)
        return self.commit("main moves")


class BuildTests(Repository):
    def test_a_conflict_in_the_derived_files_only_is_resolved_by_regenerating_them(self):
        head, main = self.branch("pr", "b.txt", "b\n"), self.advance_main("c.txt", "c\n")
        candidate = R.build(self.repo, self.work, head, main, RUN)
        self.assertEqual(self.git("log", "-1", "--format=%P", candidate), f"{head} {main}")     # strict fast-forward
        self.assertEqual(self.git("show", f"{candidate}:SHA256SUMS.txt").split(), ["a.txt", "b.txt", "c.txt", "tools/qikvrt_integrity.py"])
        self.assertEqual(self.git("show", f"{candidate}:b.txt"), "b")
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), "main")                 # the checkout stays main's
        self.assertFalse(self.work.exists())

    def test_a_conflict_somebody_wrote_is_left_to_its_author(self):
        head, main = self.branch("pr", "a.txt", "theirs\n"), self.advance_main("a.txt", "ours\n")
        before = self.git("rev-list", "--all", "--count")
        with self.assertRaisesRegex(R.Stop, "CONFLICT_NEEDS_ITS_AUTHOR a.txt"):
            R.build(self.repo, self.work, head, main, RUN)
        self.assertEqual(self.git("rev-list", "--all", "--count"), before)
        self.assertFalse(self.work.exists())

    def test_a_candidate_that_changes_the_generator_is_not_run(self):
        head, main = self.branch("pr", "tools/qikvrt_integrity.py", GENERATOR + "print('x')\n"), self.advance_main("c.txt", "c\n")
        with self.assertRaisesRegex(R.Stop, "CANDIDATE_CHANGES_THE_GENERATOR"):
            R.build(self.repo, self.work, head, main, RUN)

    def test_a_generator_that_writes_elsewhere_yields_no_candidate(self):
        head, main = self.branch("pr", "b.txt", "b\n"), self.advance_main("c.txt", "c\n")
        with self.assertRaisesRegex(R.Stop, "GENERATOR_WROTE_OUTSIDE_THE_DERIVED_FILES a.txt"):
            R.build(self.repo, self.work, head, main, ("python3", "-c", "open('a.txt','w').write('changed')"))

    def test_the_generator_gets_no_token(self):
        head, main = self.branch("pr", "b.txt", "b\n"), self.advance_main("c.txt", "c\n")
        probe = ("python3", "-c", "import os,sys; sys.exit(1 if any('TOKEN' in k for k in os.environ) else 0)")
        import os
        os.environ["GH_TOKEN"] = "x"
        self.addCleanup(os.environ.pop, "GH_TOKEN", None)
        R.build(self.repo, self.work, head, main, probe)        # raises if the token is visible

    def test_it_builds_on_a_runner_without_a_git_identity(self):
        """The first run of the pull request's own test failed exactly here (28.12.2026, run 52345243022)."""
        import os
        head, main = self.branch("pr", "b.txt", "b\n"), self.advance_main("c.txt", "c\n")
        bare = {"HOME": self.dir.name, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        with unittest.mock.patch.dict(os.environ, bare):
            for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
                os.environ.pop(name, None)
            candidate = R.build(self.repo, self.work, head, main, RUN)
        self.assertEqual(self.git("log", "-1", "--format=%an <%ae>", candidate), "%s <%s>" % R.IDENTITY)

    def test_the_first_candidate_that_can_be_built_gets_the_turn(self):
        def make(repo, work, head, main):
            if head == "bad":
                raise R.Stop("CONFLICT_NEEDS_ITS_AUTHOR x")
            return "c" * 40
        chosen = {"main": "m", "passed": {"7": "old"}, "candidates": [
            {"pr": 1, "head": "bad", "branch": "one", "enqueued_at": "t1", "holds_lease": False},
            {"pr": 2, "head": "good", "branch": "two", "enqueued_at": "t2", "holds_lease": False}]}
        result = R.build_first(Path("."), Path("w"), chosen, make)
        self.assertEqual((result["pr"], result["candidate"]), (2, "c" * 40))
        self.assertEqual(result["passed"], {"7": "old", "1": "CONFLICT_NEEDS_ITS_AUTHOR x"})
        chosen["candidates"].pop()
        self.assertEqual(R.build_first(Path("."), Path("w"), chosen, make)["action"], "NOTHING")


class SelectTests(unittest.TestCase):
    def pick(self, st, live, facts):
        return R.select(st, live, lambda pr: facts[pr])

    def test_with_a_live_lease_only_its_holder_is_looked_at(self):
        result = self.pick(state([2, 3], lease=1), True, {1: fact(), 2: fact(), 3: fact()})
        self.assertEqual([(c["pr"], c["holds_lease"]) for c in result["candidates"]], [(1, True)])
        self.assertEqual(self.pick(state([2], lease=1), True, {1: fact(behind=0), 2: fact()})["action"], "NOTHING")

    def test_who_is_on_main_has_the_turn_and_nobody_behind_is_touched(self):
        result = self.pick(state([1, 2]), False, {1: fact(behind=0), 2: fact()})
        self.assertEqual((result["action"], result["reason"]), ("NOTHING", "ON_MAIN_AND_ITS_TURN #1"))

    def test_stale_ones_before_the_first_on_main_are_candidates_in_queue_order(self):
        facts = {1: fact(open=False), 2: fact(waits_for="EXPLICIT_APPROVAL_FOR policy/x.json"), 3: fact(),
                 4: fact(rounds=R.MAX_ROUNDS), 5: fact(), 6: fact(behind=0), 7: fact()}
        result = self.pick(state([1, 2, 3, 4, 5, 6, 7]), False, facts)
        self.assertEqual([(c["pr"], c["enqueued_at"], c["anchor"]) for c in result["candidates"]], [(3, "t3", "f" * 40), (5, "t5", "f" * 40)])
        self.assertEqual(result["passed"], {"2": "EXPLICIT_APPROVAL_FOR policy/x.json",
                                            "4": "3_ATTEMPTS_FOR_THIS_HEAD_WITHOUT_MERGE; a new head by its author readmits it"})

    def test_one_on_main_that_waits_for_an_approval_does_not_hold_the_turn(self):
        """28.12.2026: #1030 changes policy/ and may not be merged by the standing rule; #1031 behind it was green."""
        facts = {1: fact(behind=0, waits_for="EXPLICIT_APPROVAL_FOR policy/x.json"), 2: fact(), 3: fact(behind=0)}
        result = self.pick(state([1, 2, 3]), False, facts)
        self.assertEqual(([c["pr"] for c in result["candidates"]], result["passed"]), ([2], {"1": "EXPLICIT_APPROVAL_FOR policy/x.json"}))

    def test_an_expired_holder_comes_last(self):
        result = self.pick(state([2], lease=1), False, {1: fact(), 2: fact()})
        self.assertEqual([c["pr"] for c in result["candidates"]], [2, 1])


class Api:
    """The queue's state in memory; records what was asked for."""
    repository = "o/r"

    def __init__(self, st):
        self.state, self.calls, self.open = {"schema": queue.SCHEMA, "epoch": 1, **st}, [], {1, 2, 3}

    def call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path.startswith("pulls/"):
            return {"state": "open" if int(path.split("/")[1]) in self.open else "closed", "merged": False}
        return None


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.api = Api({"queue": [{"pr": n, "enqueued_at": f"2026-12-28T10:0{n}:00Z"} for n in (1, 2, 3)], "lease": None})
        def transact(api, change):
            result = change(self.api.state, queue._now())
            self.api.state = result["state"]
            return result
        patch = unittest.mock.patch.object(queue, "transact", transact)
        patch.start()
        self.addCleanup(patch.stop)
        self.pushed = []
        self.chosen = {"pr": 2, "branch": "two", "head": "a" * 40, "candidate": "b" * 40, "main": "c" * 40, "anchor": "d" * 40,
                       "enqueued_at": "2026-12-28T10:02:00Z", "holds_lease": False, "passed": {"1": "CONFLICT_NEEDS_ITS_AUTHOR x"}}

    def push(self, commit, ref):
        self.pushed.append((commit, ref))

    def test_lease_then_fenced_publication_then_the_test_of_the_new_head(self):
        seen = []
        def run(rest, request, run_id):
            seen.append((self.api.state["lease"]["pr"], request))
            return {"head": request["candidate_head"]}
        result = R.publish(self.api, object(), self.chosen, 77, self.push, run)
        self.assertEqual(seen[0][0], 2)                                         # the lease was held before the write
        self.assertEqual(seen[0][1], {"target_branch": "two", "expected_head": "a" * 40, "candidate_head": "b" * 40,
                                      "request_ref": "refs/qikvrt/requests/requalify/2/dddddddddddd-77"})
        self.assertEqual(self.pushed, [("b" * 40, "refs/qikvrt/requests/requalify/2/dddddddddddd-77")])
        self.assertEqual([e["pr"] for e in self.api.state["queue"]], [1, 3])      # the passed one kept its place
        self.assertEqual(self.api.calls[-1], ("POST", "actions/workflows/qikvrt_ci.yml/dispatches", {"ref": "two"}))
        self.assertEqual((result["state"], result["head"]), ("REQUALIFIED", "b" * 40))

    def test_a_refused_publication_costs_no_place_and_starts_no_test(self):
        def run(rest, request, run_id):
            raise fenced.RequestBlocked("WRITER_ADMISSION_REFUSED:CLAIM_REJECTED")
        with self.assertRaisesRegex(R.Stop, "NOT_PUBLISHED RequestBlocked WRITER_ADMISSION_REFUSED"):
            R.publish(self.api, object(), self.chosen, 77, self.push, run)
        self.assertIsNone(self.api.state["lease"])
        self.assertEqual(self.api.state["queue"][0], {"pr": 2, "enqueued_at": "2026-12-28T10:02:00Z"})
        self.assertEqual([e["pr"] for e in self.api.state["queue"]], [2, 1, 3])
        self.assertFalse([c for c in self.api.calls if c[0] == "POST"])

    def test_nothing_is_written_when_the_turn_is_somebody_elses(self):
        self.chosen["passed"] = {}                       # then #1 is first and gets the lease
        with self.assertRaisesRegex(R.Stop, "TURN_NOT_GRANTED the lease is with #1"):
            R.publish(self.api, object(), self.chosen, 77, self.push, lambda *a: self.fail("published"))
        self.assertEqual(self.pushed, [])

    def test_a_holder_of_the_lease_publishes_without_taking_it_again(self):
        self.api.state.update(lease={"pr": 2, "base": "c" * 40, "head": None, "granted_at": "g",
                                     "expires_at": "2099-01-01T00:00:00Z", "renewals": 0}, queue=[])
        self.chosen["holds_lease"] = True
        R.publish(self.api, object(), self.chosen, 78, self.push, lambda rest, request, run_id: {"head": "b" * 40})
        self.assertEqual(self.api.state["lease"]["pr"], 2)


class Reads:
    """Answers by path and records what was asked."""
    repository = "o/r"

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def call(self, method, path, body=None):
        self.asked.append((method, path))
        return self.answers[path]


def pull(ref, sha):
    return {"state": "open", "merged": False, "draft": False, "base": {"ref": "main"},
            "head": {"ref": ref, "sha": sha, "repo": {"full_name": "o/r"}}}


def stored(queued, lease=None):
    text = __import__("json").dumps({"schema": queue.SCHEMA, "epoch": 3, "lease": lease,
                                     "queue": [{"pr": n, "enqueued_at": f"t{n}"} for n in queued]})
    return {"git/ref/" + queue.REF: {"object": {"sha": "9" * 40}}, "git/commits/" + "9" * 40: {"message": text}}


class PlanTests(unittest.TestCase):
    def test_looking_costs_four_requests_when_the_holder_is_on_main(self):
        lease = {"pr": 5, "granted_at": "g", "expires_at": "2099-01-01T00:00:00Z"}
        answers = {**stored([], lease), "pulls/5": pull("five", "a" * 40), "compare/main..." + "a" * 40: {"behind_by": 0}}
        api = Reads(answers)
        self.assertEqual(R.plan(api, decide=lambda *a: self.fail("asked the rule")),
                         {"action": "NOTHING", "reason": "ON_MAIN_AND_ITS_TURN #5", "passed": {}})
        self.assertEqual(api.asked, [("GET", p) for p in answers])
        answers["compare/main..." + "a" * 40] = {}                    # not measured is not "on main"
        with self.assertRaisesRegex(R.Stop, "NOT_MEASURED how far #5 is behind main"):
            R.plan(Reads(answers))

    def test_attempts_are_counted_for_the_head_its_author_made_and_a_new_one_starts_at_zero(self):
        requalified, authors, newer = "b" * 40, "c" * 40, "e" * 40
        commits = {"git/commits/" + requalified: {"author": {"email": R.IDENTITY[1]}, "parents": [{"sha": authors}, {"sha": "m" * 40}]},
                   "git/commits/" + authors: {"author": {"email": "a@b.invalid"}, "parents": [{"sha": "0" * 40}]},
                   "git/commits/" + newer: {"author": {"email": "a@b.invalid"}, "parents": [{"sha": requalified}]}}
        refs = [{"ref": f"refs/{R.REQUESTS}/7/{authors[:12]}-{n}"} for n in (1, 2, 3)] + [{"ref": f"refs/{R.REQUESTS}/70/{authors[:12]}-9"}]
        answers = {**stored([7]), **commits, "pulls/7": pull("seven", requalified), "compare/main..." + requalified: {"behind_by": 2},
                   f"git/matching-refs/{R.REQUESTS}/7": refs, "git/ref/heads/main": {"object": {"sha": "f" * 40}}}
        behind = lambda *a: {"detail": "BEHIND_MAIN"}
        self.assertEqual(R.plan(Reads(answers), decide=behind)["passed"],
                         {"7": "3_ATTEMPTS_FOR_THIS_HEAD_WITHOUT_MERGE; a new head by its author readmits it"})
        answers.update({"pulls/7": pull("seven", newer), "compare/main..." + newer: {"behind_by": 2}})
        again = R.plan(Reads(answers), decide=behind)
        self.assertEqual([(c["pr"], c["anchor"]) for c in again["candidates"]], [(7, newer)])
        self.assertEqual(again["main"], "f" * 40)

    def test_what_requalifying_cannot_change_is_passed_by_on_main_or_not(self):
        answers = {**stored([1, 2]), "pulls/1": pull("one", "a" * 40), "compare/main..." + "a" * 40: {"behind_by": 0},
                   "pulls/2": pull("two", "b" * 40), "compare/main..." + "b" * 40: {"behind_by": 1}}
        said = {1: "EXPLICIT_APPROVAL_FOR policy/x.json", 2: "CHANGES_REQUESTED"}
        result = R.plan(Reads(answers), decide=lambda call, repository, pr: {"detail": said[pr]})
        self.assertEqual(result, {"action": "NOTHING", "reason": "NOBODY_TO_REQUALIFY", "passed": {str(k): v for k, v in said.items()}})

    def test_with_too_little_allowance_nothing_is_begun(self):
        with self.assertRaisesRegex(R.Stop, "ALLOWANCE_TOO_LOW 12 left, 40 needed; continues after its renewal"):
            R.afford(R.PLAN_NEEDS, lambda: 12)
        R.afford(R.PLAN_NEEDS, lambda: 40)
        R.afford(R.PLAN_NEEDS, lambda: None)      # not measured: the requests themselves will say


class BoundaryTests(unittest.TestCase):
    def test_it_never_merges_into_main_and_grants_nothing(self):
        source = inspect.getsource(R)
        for forbidden in ("/merge", "promote", "post_status", "reviews", "statuses", "heads/main\"", "+refs"):
            self.assertNotIn(forbidden, source, forbidden)
        pushes = [line.strip() for line in source.splitlines() if '"push"' in line]
        self.assertEqual(pushes, ['_git(ROOT, "push", "-q", "origin", f"{commit}:{ref}")'])     # one push, never forced
        self.assertEqual(R.DERIVED, ("REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt"))


if __name__ == "__main__":
    unittest.main()
